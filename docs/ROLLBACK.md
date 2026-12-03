# Tilbakerulling (rollback) – Fase 1

Alle endringer i Fase 1 er reversible uten å reinstallasjon av MSFS 2024.
Rekkefølgen nedenfor er omvendt av endringsrekkefølgen.

## 1. Glass Cockpit DLSS Fix (standalone)
```powershell
Remove-Item 'E:\SteamLibrary\steamapps\common\MSFS2024\dxgi.dll' -Force
Remove-Item 'E:\SteamLibrary\steamapps\common\MSFS2024\glass-cockpit-dlss-fix.*' -Force -ErrorAction SilentlyContinue
```
Fjerner modifikasjonen fullstendig (det er kun én fil + dens egne logg/ini-filer).

## 2. MSFS 2024 `UserCfg.opt`
Gjenopprett originalen fra sikkerhetskopien:
```powershell
Copy-Item 'C:\Prosjekter\msfsoptimizer\data\backups\baseline-20261202-150022\config\UserCfg.opt' `
  "$env:APPDATA\Microsoft Flight Simulator 2024\UserCfg.opt" -Force
```
Alternativt, med skriptet:
```powershell
.\tools\phase1\03-configure-msfs-vr.ps1 -ProfileName original
```

## 3. OFXR Bridge
**a) Tilbake til forrige OFXR-konfigurasjon (3x → 2x, status.json av):**
```powershell
Copy-Item 'C:\Prosjekter\msfsoptimizer\data\backups\ofxr-ini-original.txt' `
  "$env:LOCALAPPDATA\ofxr-bridge\ofxr-bridge.ini" -Force
```
(Stopp `OFXRBridgeTray.exe` først, ellers overskrives filen ved avslutning.)

**b) Deaktivere OFXR helt:** høyreklikk tray-ikonet → **Disable**.
Framesgenerering lastes da ikke inn i nye spillprosesser.

**c) Avinstallere OFXR Bridge:**
```powershell
Get-Process OFXRBridgeTray -ErrorAction SilentlyContinue | Stop-Process -Force
Remove-Item "$env:LOCALAPPDATA\Programs\NimayVR\ofxr-bridge" -Recurse -Force
Remove-Item "$env:LOCALAPPDATA\ofxr-bridge" -Recurse -Force
```
Ingen globale registeroppføringer er lagt inn av OFXR (per-prosess aktivering), så
ingenting blir liggende igjen i systemet.

## 4. DLSS Super Resolution
```powershell
Copy-Item 'C:\Prosjekter\msfsoptimizer\data\backups\pre-dlss-swap-20261202-150433\nvngx_dlss.dll' `
  'E:\SteamLibrary\steamapps\common\MSFS2024\nvngx_dlss.dll' -Force
```
(gir tilbake 310.6.0.0). Kontroller at simulatoren ikke kjører mens du gjør dette.

## 5. VDXR som aktiv OpenXR-runtime
```powershell
Remove-ItemProperty -Path 'HKCU:\SOFTWARE\Khronos\OpenXR\1' -Name ActiveRuntime -ErrorAction SilentlyContinue
```
Fjerner *aktivering*, men beholder VDXR som tilgjengelig runtime. For å gjenopprette
nøyaktig utgangstilstanden (ingen nøkkel i det hele tatt):
```powershell
Remove-Item 'HKCU:\SOFTWARE\Khronos\OpenXR\1' -Recurse -Force -ErrorAction SilentlyContinue
```

## 6. Strømstyring
```powershell
powercfg /setactive 381b4222-f694-41f0-9685-ff5bb260df2e   # Balanced (utgangspunkt)
```

## 7. NVIDIA driverprofiler
Original 3D-profil-database er sikkerhetskopiert til
`data/backups/baseline-*/config/nvdrsdb0.bin` og `nvdrsdb1.bin`.
Gjenoppretting krever at NVIDIA-tjenestene er stoppet, og er derfor ikke automatisert her.
**Ingen** driverprofil er endret av Fase 1 – sikkerhetskopien er kun for sikkerhets skyld.

---

## Fullstendig tilbakestilling (alt på én gang)

```powershell
# 1. Stopp OFXR
Get-Process OFXRBridgeTray -ErrorAction SilentlyContinue | Stop-Process -Force
# 2. Fjern Glass Cockpit Fix
Remove-Item 'E:\SteamLibrary\steamapps\common\MSFS2024\dxgi.dll' -Force
# 3. Gjenopprett DLSS
Copy-Item 'C:\Prosjekter\msfsoptimizer\data\backups\pre-dlss-swap-*\nvngx_dlss.dll' `
  'E:\SteamLibrary\steamapps\common\MSFS2024\' -Force
# 4. Gjenopprett MSFS-konfigurasjon
Copy-Item 'C:\Prosjekter\msfsoptimizer\data\backups\baseline-*\config\UserCfg.opt' `
  "$env:APPDATA\Microsoft Flight Simulator 2024\UserCfg.opt" -Force
# 5. Gjenopprett OFXR-konfigurasjon
Copy-Item 'C:\Prosjekter\msfsoptimizer\data\backups\ofxr-ini-original.txt' `
  "$env:LOCALAPPDATA\ofxr-bridge\ofxr-bridge.ini" -Force
# 6. Fjern OpenXR-aktivering
Remove-ItemProperty 'HKCU:\SOFTWARE\Khronos\OpenXR\1' -Name ActiveRuntime -ErrorAction SilentlyContinue
# 7. Strømstyring
powercfg /setactive 381b4222-f694-41f0-9685-ff5bb260df2e
```

Etter dette er maskinen tilbake i utgangstilstanden fra 2026-12-02 (bortsett fra at
OFXR Bridge-programfilene og nedlastede verktøy ligger i `vendor/` og
`%LOCALAPPDATA%\Programs\NimayVR\`; de er inaktive og kan slettes manuelt).
