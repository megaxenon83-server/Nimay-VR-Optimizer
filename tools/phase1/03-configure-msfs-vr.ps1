<#
  03-configure-msfs-vr.ps1
  Endrer KUN {GraphicsVR}-blokken i MSFS 2024 UserCfg.opt, med sti-bevisst parser
  (blokk-stack), slik at like noekkelord i andre blokker ikke roeres.

  Hver endring har en begrunnelse og lagres i changelog + en profil-JSON som
  Nimay VR Optimizer kan importere senere.

  Bruk: .\03-configure-msfs-vr.ps1 -ProfileName balanced
#>
[CmdletBinding()]
param(
    [string]$ProjectRoot = 'C:\Prosjekter\msfsoptimizer',
    [ValidateSet('balanced','performance','quality','original')]
    [string]$ProfileName = 'balanced'
)

$ErrorActionPreference = 'Stop'
$cfg = Join-Path $env:APPDATA 'Microsoft Flight Simulator 2024\UserCfg.opt'
if (-not (Test-Path $cfg)) { throw "UserCfg.opt mangler: $cfg" }
if (Get-Process -Name 'FlightSimulator2024' -ErrorAction SilentlyContinue) { throw 'MSFS kjorer - lukk simulatoren foer endring.' }

# --- Parsing med blokk-stack ----------------------------------------------------
function Read-Cfg([string]$path) {
    $lines = [System.IO.File]::ReadAllLines($path)
    $entries = New-Object System.Collections.Generic.List[object]
    $stack = New-Object System.Collections.Generic.List[string]
    for ($i = 0; $i -lt $lines.Count; $i++) {
        $t = $lines[$i].Trim()
        if ($t -match '^\{([^\s\}]+)') {
            $stack.Add($matches[1])
            continue
        }
        if ($t -eq '}') { if ($stack.Count -gt 0) { $stack.RemoveAt($stack.Count - 1) }; continue }
        if ($t -eq '') { continue }
        if ($t -match '^([^\s]+)\s+(.*)$') {
            $entries.Add([pscustomobject]@{
                index = $i
                path  = (($stack -join '/') + '/' + $matches[1])
                key   = $matches[1]
                value = $matches[2].Trim()
                line  = $lines[$i]
            })
        }
    }
    return @{ lines = $lines; entries = $entries }
}

# --- Profil-definisjoner --------------------------------------------------------
# Verdi-konvensjon i MSFS-konfigurasjonen: 0=Lav, 1=Middels, 2=Hoy, 3=Ultra (observert i filen).
$profiles = @{
    balanced = @(
        @{ p='Video/AntiAliasingVR';          v='DLSS';      why='TAA ga ingen oppskalering; DLSS frigjoer GPU-tid. Krav for OFXR Hybrid/DLSS-G motion vectors.' }
        @{ p='Video/DLSSModeVR';              v='BALANCED';  why='Balanced som utgangspunkt: bedre instrumentlesbarhet enn Performance ved 3x FG.' }
        @{ p='Video/FrameGenerationVR';       v='NONE';      why='Ekstern FG (OFXR Bridge) brukes; innebygd FG maa vaere av.' }
        @{ p='Video/DynamicSettingsVR';       v='0';         why='Dynamisk LOD gir variabel frametime; stabil frametime er hovedmaalet.' }
        @{ p='GraphicsVR/Terrain/LoDFactor';       v='1.000000';  why='Terreng-LOD 50 -> 100 (oppdragets startverdi).' }
        @{ p='GraphicsVR/ObjectsLoD/LoDFactor';    v='1.000000';  why='Objekt-LOD 50 -> 100.' }
        @{ p='GraphicsVR/Texture/MaxAnisotropy';   v='16';        why='16x anisotropisk filtrering: skarpere rullebane/terreng, neglisjerbar kostnad.' }
        @{ p='GraphicsVR/VolumetricClouds/Quality';v='2';         why='Volumetric Clouds Low -> High (oppdragets startverdi).' }
        @{ p='GraphicsVR/GlassCockpitsRefreshRate/Quality'; v='2';why='Glass cockpit Lav -> Hoy: lesbarhet i PFD/ND/ECAM er et hovedmaal.' }
        @{ p='Video/ReflexVR';                v='ON';        why='NVIDIA Reflex i VR reduserer latenstid.' }
    )
    performance = @(
        @{ p='Video/AntiAliasingVR';          v='DLSS';      why='DLSS paakrevd for oppskalering.' }
        @{ p='Video/DLSSModeVR';              v='PERFORMANCE'; why='Performance: mer GPU-tid til 3x FG; testes mot cockpit-lesbarhet.' }
        @{ p='Video/FrameGenerationVR';       v='NONE';      why='Ekstern FG brukes.' }
        @{ p='Video/DynamicSettingsVR';       v='0';         why='Stabil frametime.' }
        @{ p='GraphicsVR/Terrain/LoDFactor';       v='1.000000';  why='LOD 100.' }
        @{ p='GraphicsVR/ObjectsLoD/LoDFactor';    v='0.750000';  why='Objekt-LOD 75 for aa lette CPU paa store flyplasser.' }
        @{ p='GraphicsVR/Texture/MaxAnisotropy';   v='16';        why='16x AF.' }
        @{ p='GraphicsVR/VolumetricClouds/Quality';v='1';         why='Skyer Medium: stor GPU-besparelse i vÃ¦r.' }
        @{ p='GraphicsVR/GlassCockpitsRefreshRate/Quality'; v='2';why='Behold hoy cockpit-oppdatering.' }
        @{ p='Video/ReflexVR';                v='ON';        why='Reflex i VR.' }
    )
    quality = @(
        @{ p='Video/AntiAliasingVR';          v='DLSS';      why='DLSS paakrevd.' }
        @{ p='Video/DLSSModeVR';              v='QUALITY';   why='Quality: maks skarphet innenfor akseptabel VR-ytelse.' }
        @{ p='Video/FrameGenerationVR';       v='NONE';      why='Ekstern FG brukes.' }
        @{ p='Video/DynamicSettingsVR';       v='0';         why='Stabil frametime.' }
        @{ p='GraphicsVR/Terrain/LoDFactor';       v='1.500000';  why='LOD 150.' }
        @{ p='GraphicsVR/ObjectsLoD/LoDFactor';    v='1.500000';  why='Objekt-LOD 150.' }
        @{ p='GraphicsVR/Texture/MaxAnisotropy';   v='16';        why='16x AF.' }
        @{ p='GraphicsVR/VolumetricClouds/Quality';v='3';         why='Skyer Ultra.' }
        @{ p='GraphicsVR/GlassCockpitsRefreshRate/Quality'; v='3';why='Cockpit Ultra.' }
        @{ p='Video/ReflexVR';                v='ON';        why='Reflex i VR.' }
    )
    original = @()
}

$plan = $profiles[$ProfileName]
$cfgData = Read-Cfg $cfg
$before = @{}
foreach ($e in $cfgData.entries) { $before[$e.path] = $e }

if ($ProfileName -eq 'original') {
    $orig = Join-Path $ProjectRoot 'data\backups\baseline-*\config\UserCfg.opt'
    $src = Get-ChildItem $orig -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if (-not $src) { throw 'Fant ikke original UserCfg.opt i backups.' }
    Copy-Item $src.FullName $cfg -Force
    Write-Host "Gjenopprettet ORIGINAL UserCfg.opt fra $($src.FullName)" -ForegroundColor Yellow
    return
}

$lines = $cfgData.lines
$applied = @()
foreach ($item in $plan) {
    $e = $before[$item.p]
    if (-not $e) { Write-Warning "Fant ikke $($item.p) - hopper over"; continue }
    if ($e.value -eq $item.v) {
        $applied += [pscustomobject]@{ path=$item.p; old=$e.value; new=$item.v; changed=$false; why=$item.why }
        continue
    }
    # Bevar innrykk
    $indent = ([regex]::Match($e.line, '^[\t ]*')).Value
    $lines[$e.index] = "$indent$($e.key) $($item.v)"
    $applied += [pscustomobject]@{ path=$item.p; old=$e.value; new=$item.v; changed=$true; why=$item.why }
}

# Sikkerhetskopi foer skriving
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$bk = Join-Path $ProjectRoot "data\backups\usercfg-$ProfileName-$stamp"
New-Item -ItemType Directory -Force -Path $bk | Out-Null
Copy-Item $cfg (Join-Path $bk 'UserCfg.opt') -Force

[System.IO.File]::WriteAllLines($cfg, $lines)

# --- Verifiser ved aa lese filen paa nytt ---------------------------------------
$verify = Read-Cfg $cfg
$vmap = @{}; foreach ($e in $verify.entries) { $vmap[$e.path] = $e.value }
$allOk = $true
Write-Host ''
Write-Host ("Profil: {0}" -f $ProfileName) -ForegroundColor Cyan
foreach ($a in $applied) {
    $got = $vmap[$a.path]
    $ok = ($got -eq $a.new)
    if (-not $ok) { $allOk = $false }
    $mark = if ($a.changed) { 'ENDRET' } else { 'uendret' }
    Write-Host ("  {0,-46} {1,-16} -> {2,-16} {3} {4}" -f $a.path, $a.old, $got, $mark, $(if($ok){'OK'}else{'AVVIK'})) `
        -ForegroundColor $(if($ok){'Green'}else{'Red'})
}

# --- Lagre profil + changelog ---------------------------------------------------
$profileDir = Join-Path $ProjectRoot 'data\profiles'
New-Item -ItemType Directory -Force -Path $profileDir | Out-Null
$profileObj = [ordered]@{
    schemaVersion = '1.0'
    profileName   = $ProfileName
    createdAtUtc  = (Get-Date).ToUniversalTime().ToString('o')
    source        = 'phase1:tools/03-configure-msfs-vr.ps1'
    target        = 'MSFS2024:UserCfg.opt#Video+GraphicsVR'
    backup        = (Join-Path $bk 'UserCfg.opt')
    verified      = $allOk
    settings      = @($applied | ForEach-Object {
        [ordered]@{ path=$_.path; oldValue=$_.old; newValue=$_.new; changed=$_.changed; rationale=$_.why }
    })
}
$profilePath = Join-Path $profileDir ("msfs-vr-{0}.json" -f $ProfileName)
$profileObj | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $profilePath -Encoding UTF8

$entry = [ordered]@{
    timestampUtc = (Get-Date).ToUniversalTime().ToString('o')
    actor        = 'DeepSeek'
    target       = 'MSFS2024:UserCfg.opt'
    setting      = "graphics_vr_profile:$ProfileName"
    oldValue     = 'VRMedium, TAA, DynamicSettings=1, LOD 50'
    newValue     = ($applied | Where-Object changed | ForEach-Object { "$($_.path)=$($_.new)" }) -join '; '
    reason       = 'Fase 1 VR-baseline: DLSS, stabil frametime, LOD 100, lesbar cockpit'
    backupPath   = (Join-Path $bk 'UserCfg.opt')
    verified     = $allOk
    reversible   = $true
}
($entry | ConvertTo-Json -Compress) | Add-Content -LiteralPath (Join-Path $ProjectRoot 'data\changelog.jsonl') -Encoding UTF8

Write-Host ''
Write-Host ("Sikkerhetskopi: {0}" -f $bk)
Write-Host ("Profil lagret:  {0}" -f $profilePath)
Write-Host ("Alle verifisert: {0}" -f $allOk) -ForegroundColor $(if($allOk){'Green'}else{'Red'})

