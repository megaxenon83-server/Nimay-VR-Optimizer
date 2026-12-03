<#
  verify-after-os-update.ps1
  Kjor denne naar Quest 3 har fullfort en HorizonOS-oppdatering.
  Sjekker alt Nimay VR Optimizer er avhengig av, og sier tydelig hva som
  eventuelt maa rettes opp. Endrer ingenting.
#>
[CmdletBinding()]
param([string]$HeadsetIp = '192.168.50.61')

$ErrorActionPreference = 'Continue'
$ok = 0; $warn = 0; $fail = 0
function Result($status, $text) {
    $colour = switch ($status) { 'OK' { 'Green' } 'WARN' { 'Yellow' } 'FEIL' { 'Red' } default { 'Gray' } }
    Write-Host ("  [{0,-4}] {1}" -f $status, $text) -ForegroundColor $colour
    switch ($status) { 'OK' { $script:ok++ } 'WARN' { $script:warn++ } 'FEIL' { $script:fail++ } }
}

Write-Host "`n=== 1. Headsett ===" -ForegroundColor Cyan
$ping = Test-Connection -ComputerName $HeadsetIp -Count 1 -Quiet -ErrorAction SilentlyContinue
if ($ping) { Result 'OK' "Headsett svarer paa $HeadsetIp" } else { Result 'WARN' "Headsett svarer ikke paa $HeadsetIp (kan vaere av, oppdaterer, eller paa annet nett)" }

Write-Host "`n=== 2. ADB / utviklermodus ===" -ForegroundColor Cyan
$adb = "$env:LOCALAPPDATA\Programs\SideQuest\resources\platform-tools\adb.exe"
if (-not (Test-Path $adb)) { $adb = 'C:\Prosjekter\msfsoptimizer\vendor\tools\platform-tools\adb.exe' }
if (Test-Path $adb) {
    $dev = & $adb devices 2>&1 | Out-String
    if ($dev -match 'unauthorized') { Result 'WARN' "ADB: enhet unauthorized - godkjenn dialogen i headsettet, eller slaa utviklermodus av/på i Meta Horizon-appen" }
    elseif ($dev -match '\sdevice\s*$' -or $dev -match '\sdevice\r?\n') { Result 'OK' "ADB: enhet autorisert" }
    else { Result 'WARN' "ADB: ingen enhet funnet (utviklermodus av, eller kabel ikke tilkoblet)" }
} else { Result 'WARN' 'ADB (platform-tools) ikke funnet paa PC' }

Write-Host "`n=== 3. SideQuest ===" -ForegroundColor Cyan
if (Test-Path "$env:LOCALAPPDATA\Programs\SideQuest\SideQuest.exe") {
    Result 'OK' 'SideQuest er installert paa PC (upaaavirket av headsett-OS)'
} else { Result 'WARN' 'SideQuest ikke funnet paa PC' }

Write-Host "`n=== 4. OpenXR-runtime ===" -ForegroundColor Cyan
$rt = (Get-ItemProperty 'HKCU:\SOFTWARE\Khronos\OpenXR\1' -ErrorAction SilentlyContinue).ActiveRuntime
if ($rt -and (Test-Path -LiteralPath $rt)) { Result 'OK' "Aktiv runtime: $rt" }
elseif ($rt) { Result 'FEIL' "ActiveRuntime peker paa manglende fil: $rt" }
else { Result 'FEIL' 'Ingen aktiv OpenXR-runtime i HKCU - VDXR er ikke satt' }

Write-Host "`n=== 5. Virtual Desktop ===" -ForegroundColor Cyan
$vd = Get-Process VirtualDesktop.Streamer -ErrorAction SilentlyContinue
if ($vd) {
    Result 'OK' "VD Streamer kjorer (PID $($vd.Id))"
    $sess = Get-NetTCPConnection -ErrorAction SilentlyContinue | Where-Object {
        $_.OwningProcess -eq $vd.Id -and $_.State -eq 'Established' -and $_.RemoteAddress -match '^(192\.168\.|10\.|172\.)'
    }
    if ($sess) { Result 'OK' "Aktiv sesjon med headsett: $($sess.RemoteAddress -join ', ')" }
    else { Result 'WARN' 'Ingen aktiv VD-sesjon - aapne Virtual Desktop i headsettet' }
} else { Result 'FEIL' 'VD Streamer kjorer ikke' }

Write-Host "`n=== 6. OFXR Bridge ===" -ForegroundColor Cyan
$tray = Get-Process OFXRBridgeTray -ErrorAction SilentlyContinue
if ($tray) { Result 'OK' "OFXR tray kjorer ($($tray.Count) prosess(er))" } else { Result 'WARN' 'OFXR tray kjorer ikke' }
$sj = "$env:LOCALAPPDATA\ofxr-bridge\status.json"
if (Test-Path $sj) {
    try {
        $s = Get-Content $sj -Raw | ConvertFrom-Json
        Result 'OK' ("status.json: armed={0} multiplier={1} build={2}" -f $s.armed, $s.multiplier, $s.ofxr.build)
        if ($s.multiplier -ne 3) { Result 'WARN' "Multiplikator er $($s.multiplier), forventet 3" }
    } catch { Result 'WARN' 'status.json kunne ikke leses' }
} else { Result 'WARN' 'status.json mangler (status-eksport av?)' }

Write-Host "`n=== 7. DLSS og sim ===" -ForegroundColor Cyan
$sim = 'E:\SteamLibrary\steamapps\common\MSFS2024'
foreach ($f in 'nvngx_dlss.dll', 'nvngx_dlssg.dll', 'dxgi.dll') {
    $p = Join-Path $sim $f
    if (Test-Path $p) { Result 'OK' "$f : $((Get-Item $p).VersionInfo.FileVersion)" }
    else { Result 'WARN' "$f mangler i sim-mappen" }
}

Write-Host "`n=== Oppsummering ===" -ForegroundColor Cyan
Write-Host ("  OK: {0}   Advarsler: {1}   Feil: {2}" -f $ok, $warn, $fail)
if ($fail -gt 0) { Write-Host "  -> Rett opp FEIL-punktene foer VR-testing." -ForegroundColor Red }
elseif ($warn -gt 0) { Write-Host "  -> Advarslene er typisk 'headsett ikke tilkoblet akkurat na'." -ForegroundColor Yellow }
else { Write-Host "  -> Alt klart for VR-testing." -ForegroundColor Green }
