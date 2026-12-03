<#
  01-backup-baseline.ps1
  Nimay VR Optimizer - Fase 1, steg 1: sikkerhetskopi av ORIGINAL konfigurasjon.

  Kopierer alle filer som senere kan bli endret, verifiserer SHA-256, og skriver
  en maskinlesbar baseline.json som senere importeres i Nimay VR Optimizer.

  Endrer INGENTING. Kun lesing + kopiering.
#>
[CmdletBinding()]
param(
    [string]$ProjectRoot = 'C:\Prosjekter\msfsoptimizer',
    [string]$SimRoot     = 'E:\SteamLibrary\steamapps\common\MSFS2024'
)

$ErrorActionPreference = 'Stop'
$ProgressPreference    = 'SilentlyContinue'

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$cfgd  = Join-Path $env:APPDATA 'Microsoft Flight Simulator 2024'
$backupRoot = Join-Path $ProjectRoot "data\backups\baseline-$stamp"
New-Item -ItemType Directory -Force -Path $backupRoot | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $backupRoot 'sim') | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $backupRoot 'config') | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $backupRoot 'registry') | Out-Null

function Get-Sha256($p) { if (Test-Path -LiteralPath $p) { (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash } else { $null } }

# --- Hva som skal sikkerhetskopieres -------------------------------------------------
$files = @(
    @{ Src = Join-Path $cfgd 'UserCfg.opt';                  Sub = 'config'; Why = 'MSFS grafikk/VR-innstillinger (2D + GraphicsVR)' }
    @{ Src = Join-Path $cfgd 'FlightSimulator2024.CFG';      Sub = 'config'; Why = 'MSFS generell konfigurasjon' }
    @{ Src = Join-Path $cfgd 'SimConnect.xml';               Sub = 'config'; Why = 'SimConnect-tilgang for telemetri' }
    @{ Src = Join-Path $cfgd 'VFSTimings.csv';               Sub = 'config'; Why = 'MSFS intern timinglogg' }
    @{ Src = Join-Path $cfgd 'imgui.ini';                    Sub = 'config'; Why = 'Dev-mode UI-oppsett' }
    @{ Src = Join-Path $SimRoot 'nvngx_dlss.dll';            Sub = 'sim';    Why = 'ORIGINAL DLSS Super Resolution DLL' }
    @{ Src = Join-Path $SimRoot 'nvngx_dlssg.dll';           Sub = 'sim';    Why = 'ORIGINAL DLSS Frame Generation DLL' }
    @{ Src = Join-Path $SimRoot 'sl.interposer.dll';         Sub = 'sim';    Why = 'NVIDIA Streamline interposer' }
    @{ Src = Join-Path $SimRoot 'sl.dlss.dll';               Sub = 'sim';    Why = 'Streamline DLSS-plugin' }
    @{ Src = Join-Path $SimRoot 'sl.dlss_g.dll';             Sub = 'sim';    Why = 'Streamline DLSS-G-plugin' }
    @{ Src = 'C:\ProgramData\Virtual Desktop\StreamerSettings.json'; Sub = 'config'; Why = 'Virtual Desktop Streamer-innstillinger' }
    @{ Src = 'C:\ProgramData\NVIDIA Corporation\Drs\nvdrsdb0.bin';   Sub = 'config'; Why = 'NVIDIA driver 3D-profil-database' }
    @{ Src = 'C:\ProgramData\NVIDIA Corporation\Drs\nvdrsdb1.bin';   Sub = 'config'; Why = 'NVIDIA driver 3D-profil-database (bak)' }
)

$copied = @()
foreach ($f in $files) {
    if (-not (Test-Path -LiteralPath $f.Src)) {
        Write-Host ("  MANGLER  {0}" -f $f.Src) -ForegroundColor DarkYellow
        continue
    }
    $leaf = Split-Path $f.Src -Leaf
    # Unngå navnekollisjon mellom sim- og config-filer
    $destDir = Join-Path $backupRoot $f.Sub
    $dest = Join-Path $destDir $leaf
    Copy-Item -LiteralPath $f.Src -Destination $dest -Force
    $srcHash = Get-Sha256 $f.Src
    $dstHash = Get-Sha256 $dest
    $ok = ($srcHash -eq $dstHash)
    $ver = ''
    if ($leaf -match '\.dll$') { $ver = (Get-Item -LiteralPath $f.Src).VersionInfo.FileVersion }
    $copied += [pscustomobject]@{
        source    = $f.Src
        backup    = $dest
        reason    = $f.Why
        bytes     = (Get-Item -LiteralPath $dest).Length
        sha256    = $dstHash
        fileVersion = $ver
        verified  = $ok
    }
    $colour = if ($ok) { 'Green' } else { 'Red' }
    Write-Host ("  OK  {0}  ({1:N0} bytes)  {2}" -f $leaf, (Get-Item -LiteralPath $dest).Length, $f.Why) -ForegroundColor $colour
}

# --- Register: OpenXR-runtime og API-lag ---------------------------------------------
$regTargets = @(
    @{ Key = 'HKLM\SOFTWARE\Khronos\OpenXR\1'; Name = 'HKLM_OpenXR' },
    @{ Key = 'HKCU\SOFTWARE\Khronos\OpenXR\1'; Name = 'HKCU_OpenXR' }
)
foreach ($r in $regTargets) {
    $out = Join-Path $backupRoot ('registry\' + $r.Name + '.reg')
    $p = Start-Process -FilePath 'reg.exe' -ArgumentList @('export', $r.Key, $out, '/y') -Wait -PassThru -NoNewWindow
    if ($p.ExitCode -eq 0) { Write-Host ("  OK  reg export {0}" -f $r.Key) -ForegroundColor Green }
    else { Write-Host ("  (ingen nokkel) {0}" -f $r.Key) -ForegroundColor DarkYellow }
}

# --- System- og versjonsinventar -----------------------------------------------------
$os   = Get-CimInstance Win32_OperatingSystem
$cpu  = Get-CimInstance Win32_Processor | Select-Object -First 1
$gpu  = Get-CimInstance Win32_VideoController | Where-Object { $_.Name -match 'NVIDIA' } | Select-Object -First 1
$mem  = Get-CimInstance Win32_PhysicalMemory
$vram = & nvidia-smi --query-gpu=name,driver_version,memory.total,memory.used,temperature.gpu,power.draw,clocks.sm --format=csv,noheader 2>$null

$dlssDll = Join-Path $SimRoot 'nvngx_dlss.dll'
$dlssgDll = Join-Path $SimRoot 'nvngx_dlssg.dll'

# MSFS-bygg fra Steam-manifest
$acf = Get-Content 'E:\SteamLibrary\steamapps\appmanifest_2537590.acf' -Raw
$buildId = if ($acf -match '"buildid"\s+"(\d+)"') { $matches[1] } else { $null }

$inv = [ordered]@{
    schemaVersion = '1.0'
    capturedAtUtc = (Get-Date).ToUniversalTime().ToString('o')
    machine = [ordered]@{
        os            = $os.Caption
        osVersion     = $os.Version
        osBuild       = $os.BuildNumber
        cpu           = $cpu.Name
        cores         = $cpu.NumberOfCores
        threads       = $cpu.NumberOfLogicalProcessors
        ramTotalGB    = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB, 2)
        ramModules    = @($mem | ForEach-Object {
                            [ordered]@{ slot = $_.DeviceLocator; part = $_.PartNumber; sizeGB = [math]::Round($_.Capacity / 1GB, 0)
                                        ratedMTs = $_.Speed; configuredMTs = $_.ConfiguredClockSpeed }
                         })
        gpu           = $gpu.Name
        gpuDriver     = $gpu.DriverVersion
        gpuDriverDate = "$($gpu.DriverDate)"
        nvidiaSmi     = $vram
    }
    msfs = [ordered]@{
        installRoot  = $SimRoot
        steamBuildId = $buildId
        exe          = (Get-Item (Join-Path $SimRoot 'FlightSimulator2024.exe') -ErrorAction SilentlyContinue).VersionInfo.FileVersion
        userCfg      = (Join-Path $cfgd 'UserCfg.opt')
    }
    dlss = [ordered]@{
        srDll        = $dlssDll
        srVersion    = (Get-Item $dlssDll).VersionInfo.FileVersion
        srSha256     = (Get-Sha256 $dlssDll)
        fgDll        = $dlssgDll
        fgVersion    = (Get-Item $dlssgDll).VersionInfo.FileVersion
        fgSha256     = (Get-Sha256 $dlssgDll)
    }
    openXR = [ordered]@{
        hklmAvailableRuntimes = @(Get-ItemProperty 'HKLM:\SOFTWARE\Khronos\OpenXR\1\AvailableRuntimes' -ErrorAction SilentlyContinue |
                                   ForEach-Object { $_.PSObject.Properties | Where-Object Name -notmatch '^PS' | ForEach-Object { "$($_.Name)=$($_.Value)" } })
        hklmActiveRuntime     = (Get-ItemProperty 'HKLM:\SOFTWARE\Khronos\OpenXR\1' -ErrorAction SilentlyContinue).ActiveRuntime
        hkcuActiveRuntime     = (Get-ItemProperty 'HKCU:\SOFTWARE\Khronos\OpenXR\1' -ErrorAction SilentlyContinue).ActiveRuntime
        hklmImplicitLayers    = @(Get-ChildItem 'HKLM:\SOFTWARE\Khronos\OpenXR\1\ApiLayers\Implicit' -ErrorAction SilentlyContinue |
                                   ForEach-Object { $_.PSChildName })
    }
    virtualDesktop = [ordered]@{
        streamerVersion = (Get-Item 'C:\Program Files\Virtual Desktop Streamer\VirtualDesktop.Streamer.exe').VersionInfo.FileVersion
        settingsPath    = 'C:\ProgramData\Virtual Desktop\StreamerSettings.json'
        settingsRaw     = (Get-Content 'C:\ProgramData\Virtual Desktop\StreamerSettings.json' -Raw)
    }
    backup = [ordered]@{ root = $backupRoot; files = $copied }
}
$invPath = Join-Path $ProjectRoot 'data\inventory-baseline.json'
$inv | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $invPath -Encoding UTF8

Write-Host ''
Write-Host ("Sikkerhetskopi: {0}" -f $backupRoot) -ForegroundColor Cyan
Write-Host ("Inventar:      {0}" -f $invPath) -ForegroundColor Cyan
Write-Host ("Filer kopiert: {0}  (alle verifisert: {1})" -f $copied.Count, (($copied | Where-Object { -not $_.verified }).Count -eq 0)) -ForegroundColor Cyan
Write-Host ("DLSS SR original: {0}" -f $inv.dlss.srVersion)
Write-Host ("OpenXR aktiv runtime (HKCU): {0}" -f ($(if ($inv.openXR.hkcuActiveRuntime) { $inv.openXR.hkcuActiveRuntime } else { '<IKKE SATT>' })))
