<#
  02-configure-ofxr.ps1
  Konfigurerer OFXR Bridge for MSFS 2024 + RTX 4080 + Virtual Desktop/VDXR + Quest 3.
  Primaerkonfigurasjon: 3x Frame Generation, NVIDIA OFA (OpticalFlow -> NVIDIA).

  Skriver til %LOCALAPPDATA%\ofxr-bridge\ofxr-bridge.ini mens tray-appen er stoppet,
  starter den deretter paa nytt og VERIFISERER at verdiene ble beholdt.
  Alle endringer logges til data\changelog.jsonl.
#>
[CmdletBinding()]
param(
    [string]$ProjectRoot = 'C:\Prosjekter\msfsoptimizer',
    [int]$Multiplier = 3,
    [string]$FrameGeneration = 'ofxr',   # ofxr | hybrid | dlssg | rife | fsr
    [switch]$EnableDiagnostics
)

$ErrorActionPreference = 'Stop'
$ofxrDir = Join-Path $env:LOCALAPPDATA 'ofxr-bridge'
$ini     = Join-Path $ofxrDir 'ofxr-bridge.ini'
$exe     = Join-Path $env:LOCALAPPDATA 'Programs\NimayVR\ofxr-bridge\OFXRBridgeTray.exe'
if (-not (Test-Path $ini)) { throw "OFXR-konfigurasjon mangler: $ini (har tray-appen kjort?)" }

# --- 1. Stopp tray slik at den ikke overskriver ini ved avslutning ---------------
$procs = Get-Process OFXRBridgeTray -ErrorAction SilentlyContinue
if ($procs) {
    Write-Host ("Stopper OFXR tray ({0} prosesser)..." -f $procs.Count)
    Stop-Process -Id $procs.Id -Force
    Start-Sleep -Milliseconds 1500
}

# --- 2. Enkel, seksjonsbevisst INI-editor ---------------------------------------
function Set-IniValue {
    param([string[]]$Lines, [string]$Section, [string]$Key, [string]$Value)
    $out = New-Object System.Collections.Generic.List[string]
    $inSection = $false; $found = $false; $headerSeen = $false
    for ($i = 0; $i -lt $Lines.Count; $i++) {
        $line = $Lines[$i]
        if ($line -match '^\s*\[(.+?)\]\s*$') {
            $name = $matches[1]
            if ($inSection -and -not $found) { $out.Add("$Key=$Value"); $found = $true }
            $inSection = ($name -eq $Section)
            if ($inSection) { $headerSeen = $true }
            $out.Add($line); continue
        }
        if ($inSection -and $line -match '^\s*([^=]+?)\s*=(.*)$' -and $matches[1].Trim() -eq $Key) {
            $out.Add("$Key=$Value"); $found = $true; continue
        }
        $out.Add($line)
    }
    if ($inSection -and -not $found) { $out.Add("$Key=$Value"); $found = $true }
    if (-not $headerSeen) { $out.Add("[$Section]"); $out.Add("$Key=$Value") }
    return $out.ToArray()
}

$lines = [System.IO.File]::ReadAllLines($ini)
function Get-IniValue([string[]]$Lines, [string]$Section, [string]$Key) {
    $inSection = $false
    foreach ($l in $Lines) {
        if ($l -match '^\s*\[(.+?)\]\s*$') { $inSection = ($matches[1] -eq $Section); continue }
        if ($inSection -and $l -match '^\s*([^=]+?)\s*=(.*)$' -and $matches[1].Trim() -eq $Key) { return $matches[2].Trim() }
    }
    return $null
}
$changes = New-Object System.Collections.Generic.List[object]
function Apply($sec, $key, $val) {
    $old = Get-IniValue -Lines $script:lines -Section $sec -Key $key
    $script:lines = Set-IniValue -Lines $script:lines -Section $sec -Key $key -Value $val
    $script:changes.Add([pscustomobject]@{ section = $sec; key = $key; old = $old; new = $val })
}

# --- 3. Globale standarder -------------------------------------------------------
Apply 'ofxr'   'enabled'          '1'
Apply 'ofxr'   'status_json'      '1'                       # eksporterer ekte levert VR-FPS
Apply 'ofxr'   'benchmark_csv'    '1'
Apply 'ofxr'   'frame_multiplier' "$Multiplier"
Apply 'ofxr'   'prefer_fps'       '1'
Apply 'ofxr'   'nr_enabled'       '0'                       # DLSS 5 Neural Rendering: AV (ikke i scope)
Apply 'ofxr'   'diagnostics'      "$(if($EnableDiagnostics){1}else{0})"

Apply 'tray'   'backend'              'nvidia'
Apply 'tray'   'frame_generation'     $FrameGeneration
Apply 'tray'   'triple_frame_gen'     "$(if($FrameGeneration -eq 'dlssg' -and $Multiplier -eq 3){1}else{0})"
Apply 'tray'   'deep_pipeline'        '1'                   # preferer FPS over latency
Apply 'tray'   'pacing'               'auto'
Apply 'tray'   'overlay_enabled'      '1'                   # noedvendig for aa se status i headset
Apply 'tray'   'overlay_position'     'elliott_bottom'
Apply 'tray'   'diagnostics'          "$(if($EnableDiagnostics){1}else{0})"

# 3x paa den valgte NVIDIA-ruten
$routeMap = @{ ofxr='route.ofxr_new'; hybrid='route.hybrid'; dlssg='route.dlssg'; rife='route.rife'; fsr='route.fsr' }
$route = $routeMap[$FrameGeneration]
if ($route) { Apply $route 'frame_multiplier' "$Multiplier" }

# Benchmark-logging skal ikke starte av seg selv
Apply 'benchmark' 'enabled' '0'

# --- 4. Skriv og restart ---------------------------------------------------------
[System.IO.File]::WriteAllLines($ini, $lines)
Write-Host "Skrev $ini"

Start-Process -FilePath $exe -WorkingDirectory (Split-Path $exe)
Start-Sleep -Seconds 5

# --- 5. Verifiser at tray beholdt verdiene --------------------------------------
$after = Get-Content $ini
function Get-IniValue([string[]]$Lines, [string]$Section, [string]$Key) {
    $inSection = $false
    foreach ($l in $Lines) {
        if ($l -match '^\s*\[(.+?)\]\s*$') { $inSection = ($matches[1] -eq $Section); continue }
        if ($inSection -and $l -match '^\s*([^=]+?)\s*=(.*)$' -and $matches[1].Trim() -eq $Key) { return $matches[2].Trim() }
    }
    return $null
}

$checks = @(
    @{ S='ofxr';                  K='status_json';      E='1' },
    @{ S='ofxr';                  K='frame_multiplier'; E="$Multiplier" },
    @{ S='tray';                  K='frame_generation'; E=$FrameGeneration },
    @{ S='tray';                  K='backend';          E='nvidia' },
    @{ S='ofxr';                  K='nr_enabled';       E='0' },
    @{ S='route.ofxr_new';        K='frame_multiplier'; E="$Multiplier" }
)
$allOk = $true
foreach ($c in $checks) {
    $v = Get-IniValue $after $c.S $c.K
    $ok = ($v -eq $c.E); if (-not $ok) { $allOk = $false }
    Write-Host ("  {0,-22} {1,-18} = {2,-6} (forventet {3}) {4}" -f $c.S, $c.K, $v, $c.E, $(if($ok){'OK'}else{'AVVIK'})) -ForegroundColor $(if($ok){'Green'}else{'Red'})
}

$entry = [ordered]@{
    timestampUtc = (Get-Date).ToUniversalTime().ToString('o')
    actor        = 'DeepSeek'
    target       = 'OFXRBridge:ofxr-bridge.ini'
    setting      = 'frame_generation_profile'
    oldValue     = 'backend=nvidia, frame_generation=ofxr, frame_multiplier=2, status_json=0'
    newValue     = "backend=nvidia, frame_generation=$FrameGeneration, frame_multiplier=$Multiplier, status_json=1, deep_pipeline=1, nr_enabled=0"
    reason       = '3x FG som primarkonfigurasjon + status.json telemetri for Nimay VR Optimizer'
    verified     = $allOk
    reversible   = $true
    backupPath   = (Join-Path $ProjectRoot 'data\backups\ofxr-ini-original.txt')
}
($entry | ConvertTo-Json -Compress) | Add-Content -LiteralPath (Join-Path $ProjectRoot 'data\changelog.jsonl') -Encoding UTF8
Write-Host ("Alle verifisert: {0}" -f $allOk)
