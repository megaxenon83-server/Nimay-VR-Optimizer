<#
  vr-klar.ps1 - gjor PC-en klar for en MSFS 2024 VR-maaling.

  Sjekker og rydder det som beviselig har odelagt maalinger:
    * VRAM-tyver (PolyStrata LLM-server, Android-emulator) -> stoppes
    * OFXR Bridge tray maa kjore FOR OpenXR-sesjonen, ellers registreres
      ikke API-laget og du far ingen frame generation (3x) og ingen telemetri
    * ledig VRAM maa vaere over terskelen (1500 MB) for aa unnga
      "Resource usage exceeds GPU memory capacity" og stutter

  Bruk:
    .\vr-klar.ps1              # rydd + rapport
    .\vr-klar.ps1 -NoKill      # bare rapport, stopp ingenting
    .\vr-klar.ps1 -Json        # maskinlesbar utskrift

  Skriptet stopper bare prosesser den kjenner igjen ved navn. Ingenting
  avinstalleres eller deaktiveres permanent.
#>
param(
    [switch]$NoKill,
    [switch]$Json
)

$ErrorActionPreference = 'Stop'

# Prosesser som har spist VRAM i praksis paa denne maskinen.
$vramHogs = @('strata-poly', 'qemu-system-x86_64', 'qemu-system-x86_64-headless', 'emulator')
$trayExe   = Join-Path $env:LOCALAPPDATA 'Programs\NimayVR\ofxr-bridge\OFXRBridgeTray.exe'
$statusJson = Join-Path $env:LOCALAPPDATA 'ofxr-bridge\status.json'
$preferred = "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"
$python = if (Test-Path $preferred) { $preferred } else { 'py' }

function Get-Vram {
    # Henter VRAM direkte fra NVML. Merk: appens hygiene.max_vram_mb er PEAK
    # bruk siden oektstart, ikke kortets totalstorrelse - den ma ikke brukes
    # til aa regne ut ledig VRAM. Vi skriver to tall uten anfoerselstegn fordi
    # PowerShell odelegger innebygde "..." naar man kaller python -c.
    $root = Split-Path (Split-Path $PSCommandPath -Parent) -Parent
    $env:PYTHONPATH = Join-Path $root 'src'
    $exe  = if (Test-Path $preferred) { $preferred } else { 'py' }
    $args = if (Test-Path $preferred) { @('-c', 'from nimay_vr.nvml import get_nvml; s=get_nvml().sample(); print(round(s.vram_used_mb), round(s.vram_total_mb))') } else { @('-3.12', '-c', 'from nimay_vr.nvml import get_nvml; s=get_nvml().sample(); print(round(s.vram_used_mb), round(s.vram_total_mb))') }
    try {
        $raw = (& $exe @args 2>$null) -join ' '
        $parts = $raw.Trim() -split '\s+'
        if ($parts.Count -lt 2) { throw 'uventet NVML-svar' }
        $used = [double]$parts[0]; $total = [double]$parts[1]
        return [pscustomobject]@{ UsedMB = $used; TotalMB = $total; FreeMB = $total - $used }
    } catch {
        $s = Get-Counter '\GPU Adapter Memory(*)\Dedicated Usage' -ErrorAction SilentlyContinue
        $used = ($s.CounterSamples | Where-Object { $_.CookedValue -gt 0 } | Select-Object -First 1).CookedValue
        if (-not $used) { return $null }
        return [pscustomobject]@{ UsedMB = [math]::Round($used / 1MB, 0); TotalMB = $null; FreeMB = $null }
    }
}

$report = [ordered]@{
    ok            = $false
    stopped       = @()
    tray_running  = $false
    layer_layers  = @()
    free_vram_mb  = $null
    hogs          = @()
    blockers      = @()
}

# 1) VRAM-tyver
$hogs = Get-Process -Name $vramHogs -ErrorAction SilentlyContinue
foreach ($h in $hogs) {
    $report.hogs += [pscustomobject]@{ name = $h.Name; pid = $h.Id; ram_gb = [math]::Round($h.WorkingSet64 / 1GB, 2) }
}
if (-not $NoKill) {
    foreach ($h in $hogs) {
        try { Stop-Process -Id $h.Id -Force -ErrorAction Stop; $report.stopped += "$($h.Name) ($($h.Id))" } catch { }
    }
    if ($report.stopped.Count) { Start-Sleep -Seconds 3 }
}

# 2) OFXR Bridge tray
$tray = Get-Process -Name OFXRBridgeTray -ErrorAction SilentlyContinue
if (-not $tray -and (Test-Path $trayExe)) {
    if (-not $NoKill) {
        Start-Process -FilePath $trayExe -WorkingDirectory (Split-Path $trayExe) | Out-Null
        Start-Sleep -Seconds 6
        $tray = Get-Process -Name OFXRBridgeTray -ErrorAction SilentlyContinue
    }
}
$report.tray_running = [bool]$tray

# 3) API-lag-registrering (OpenXR implicit layers)
foreach ($p in @(
        'HKLM:\SOFTWARE\Khronos\OpenXR\1\ApiLayers\Implicit',
        'HKCU:\SOFTWARE\Khronos\OpenXR\1\ApiLayers\Implicit')) {
    if (-not (Test-Path $p)) { continue }
    $k = Get-Item $p
    foreach ($name in $k.Property) {
        $v = $k.GetValue($name)
        if ($name -match 'XRFrameBridge|OFXRBridge') { $report.layer_layers += $name }
    }
}
if ($report.layer_layers.Count -eq 0) {
    $report.blockers += 'OFXR API-lag er ikke registrert - start OFXRBridgeTray.exe for VR'
}

# 4) Ledig VRAM
$v = Get-Vram
if ($v) {
    $report.free_vram_mb = $v.FreeMB
    $report.vram_used_mb = $v.UsedMB
    $report.vram_total_mb = $v.TotalMB
    if ($v.FreeMB -ne $null -and $v.FreeMB -lt 1500) {
        $report.blockers += "Bare $($v.FreeMB) MB ledig VRAM (terskel 1500 MB)"
    }
}

# 5) Virtual Desktop + OFXR-status
$vdStreamer = Get-Process -Name 'VirtualDesktop.Streamer' -ErrorAction SilentlyContinue
$report.vd_streamer = [bool]$vdStreamer
$vdServer = Get-Process -Name 'VirtualDesktop.Server' -ErrorAction SilentlyContinue
$report.vd_server = [bool]$vdServer
if (-not $vdServer) {
    $report.blockers += 'Virtual Desktop Server kjorer ikke - headset er ikke tilkoblet (ta paa headsetet og start Virtual Desktop)'
}
if (Test-Path $statusJson) {
    try {
        $j = Get-Content $statusJson -Raw | ConvertFrom-Json
        # updated er UTC med 'Z' - DateTimeOffset unngaar dobbel tidssoneforskyvning
        $age = [math]::Round(((Get-Date).ToUniversalTime() - [System.DateTimeOffset]::Parse($j.updated).UtcDateTime).TotalSeconds, 0)
        $report.ofxr = [ordered]@{ armed = $j.armed; multiplier = $j.multiplier; session = $j.session; age_s = $age }
    } catch { }
}

$report.ok = ($report.blockers.Count -eq 0)

if ($Json) {
    $report | ConvertTo-Json -Depth 5
    exit 0
}

Write-Host "=== VR-KLAR ===" -ForegroundColor Cyan
if ($report.stopped.Count) { Write-Host ("Stoppet:      " + ($report.stopped -join ', ')) -ForegroundColor Yellow }
else { Write-Host "Stoppet:      ingen VRAM-tyver funnet" }
Write-Host ("OFXR tray:    " + $(if ($report.tray_running) { 'kjorer' } else { 'IKKE kjorende' }))
Write-Host ("API-lag:      " + $(if ($report.layer_layers.Count) { "$($report.layer_layers.Count) registrert" } else { 'MANGLER' }))
Write-Host ("VRAM:         " + $report.vram_used_mb + " MB brukt av " + $report.vram_total_mb + " MB (" + $report.free_vram_mb + " MB ledig)")
Write-Host ("VD Streamer:  " + $(if ($report.vd_streamer) { 'kjorer' } else { 'ikke kjorende' }))
Write-Host ("VD Server:    " + $(if ($report.vd_server) { 'kjorer (headset tilkoblet)' } else { 'ikke kjorende (headset ikke tilkoblet)' }))
if ($report.ofxr) {
    Write-Host ("OFXR status:  armed=" + $report.ofxr.armed + " mult=" + $report.ofxr.multiplier + " session=" + $report.ofxr.session + " alder=" + $report.ofxr.age_s + "s")
}
Write-Host ''
if ($report.ok) {
    Write-Host "KLAR: ingen blokkere. Start MSFS, gaa inn i VR, og start maalingen." -ForegroundColor Green
} else {
    Write-Host "IKKE KLAR:" -ForegroundColor Red
    $report.blockers | ForEach-Object { Write-Host "  - $_" -ForegroundColor Red }
}
exit $(if ($report.ok) { 0 } else { 1 })
