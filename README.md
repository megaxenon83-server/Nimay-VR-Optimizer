# Nimay VR Optimizer

<img src="assets/nimay.png" width="128" alt="Nimay VR Optimizer">

Kontrollsenter for **Microsoft Flight Simulator 2024 i VR** på Windows.
Logger ytelse, administrerer innstillinger, analyserer flaskehalser, kjører
repeterbare benchmarks og gir en AI-assistent full, dokumentert styring gjennom
API, CLI og MCP.

Åpen kildekode under MIT-lisens – kopier, endre og bruk som du vil.

Bygget for dette oppsettet: RTX 4080 · i5-13600K · 48 GB DDR5 · Meta Quest 3 ·
Virtual Desktop + VDXR · OFXR Bridge (3x frame generation) · DLSS 4.

---

## Kort om prinsippene

- **Ingen oppdiktede tall.** Alt som vises er lest fra NVML, OFXR `status.json`,
  MSFS-konfigurasjon eller databasen. Mangler en kilde, vises `–`.
- **Ekte levert VR-FPS**, ikke skrivebords-FPS. `status.json` skiller mellom
  spillets egne bilder (`app_fps`) og det headsettet faktisk får (`output_fps`).
- **Verifiserte endringer.** Hver innstilling leses tilbake etter skriving.
  Ingenting rapporteres som endret uten at verdien faktisk står der.
- **Nekter å gjette.** Automatisk optimalisering krever en aktiv VR-sesjon.
- **Alt kan reverseres.** Sikkerhetskopi før endring, og `rollback` skriver
  gammel verdi tilbake og verifiserer.

---

## Start

```powershell
# Kildekode (utvikling)
$env:PYTHONPATH = 'C:\Prosjekter\msfsoptimizer\src'
python -m nimay_vr ui          # grensesnitt
python -m nimay_vr status      # CLI
python -m nimay_vr serve       # HTTP-API for DeepSeek
python -m nimay_vr.mcp         # MCP-server
```

```powershell
# Installert utgave
NimayVROptimizer.exe           # GUI (starter API paa 127.0.0.1:7767)
vr-optimizer status            # CLI
```

Se [docs/API-OG-CLI.md](docs/API-OG-CLI.md) for full API-, CLI- og MCP-referanse.

---

## Hva appen gjør

| Område | Innhold |
|---|---|
| VR-klar | Forhåndssjekk før VR: VRAM-konkurrenter, OFXR-lag, headsett, økt-hygiene, autostart |
| Oversikt | Sanntidsstatus, systemversjoner, konflikter, anbefalinger, siste benchmarks |
| Sanntid | Native FPS, levert VR-FPS, multiplikator, latenstid, grafer, logging |
| MSFS 2024 | 32 innstillinger med verifisert les/skriv |
| Virtual Desktop | Status og målkonfigurasjon (endres i headsett) |
| DLSS | Versjon, bytte av DLL med sikkerhetskopi |
| OFXR Bridge | 10 innstillinger + live `status.json` |
| Glass Cockpit | Status, ini-innstillinger, logg fra fiksen |
| OptiShade | Installasjonsstatus og veiledning |
| Benchmark | Start/stopp, resultater, side-ved-side-sammenligning |
| Profiler | 8 innebygde + egne, bruk og sammenlign |
| AI-optimalisering | Mål → flaskehals → endring → ny måling → behold/reverser |
| Historikk | Alle endringer og flyturer |
| Sikkerhetskopier | Lag, list, rollback |

---

## Prosjektstruktur

```
src/nimay_vr/
  paths.py        filplasseringer
  nvml.py         GPU-telemetri via NVML (ctypes)
  msfs.py         UserCfg.opt-parser, DLSS-versjoner, DLL-bytte
  ofxr.py         OFXR-ini og status.json
  settings.py     innstillingsregister + konfliktdeteksjon
  store.py        SQLite
  telemetry.py    1 Hz sampler
  benchmark.py    målinger og statistikk
  optimize.py     anbefalinger + optimaliseringssløyfe
  api.py          tjenestelag, HTTP-API, WebView-bro
  cli.py          kommandolinje
  gui.py          pywebview-vindu
  mcp.py          MCP-server (stdio)
  web/            HTML/CSS/JS-grensesnitt
tools/phase1/     Fase 1-skript (sikkerhetskopi, OFXR, MSFS-profil)
tools/            verifisering og hjelpeverktøy
docs/             rapporter og dokumentasjon
data/             inventar, endringslogg, profiler, sikkerhetskopier
vendor/           nedlastede verktøy og DLSS-katalog
packaging/        PyInstaller- og Inno Setup-oppsett
```

---

## Krav

- Windows 10/11, Python 3.12
- `pip install pywebview psutil`
- WebView2 Runtime (følger med Windows 11)
- For VR-målinger: Virtual Desktop + VDXR, OFXR Bridge med `status.json`-eksport

---

## Fase-status

**Fase 1** er ferdig, målt og verifisert: fem gyldige VR-kjøringer, vinneroppsett
90 Hz / Ultra / HEVC 10-bit med 29,85 native og 90,04 leverte bilder/s, bekreftet av
bruker i headsettet (klart bilde, ingen ghosting, ingen hakking). Se
[docs/FASE1-RAPPORT.md](docs/FASE1-RAPPORT.md) og
[docs/VINNEROPPSETT.md](docs/VINNEROPPSETT.md).

**Fase 2** er dette programmet. Versjon 1.1.0 legger til **VR-klar**: en
forhåndssjekk som fanger opp det som beviselig har ødelagt målinger
(VRAM-konkurrenter, manglende OFXR-lag, headsett som ikke er tilkoblet, forurenset
økt), med reversibel håndtering av autostart.

Se også [docs/ROLLBACK.md](docs/ROLLBACK.md) for full tilbakerulling av Fase 1.

---

## Hva appen ikke gjør

Like viktig som det den gjør. Disse er dokumentert fordi de ble testet, ikke gjettet:

- **OptiShade/ReShade-effekter når ikke VR-bildene.** ReShade 6.8 laster som
  OpenXR-lag og kobler seg til VDXR, men den eneste overflaten den behandler er
  skrivebordsvinduet (`vr=0`, `Stereo FALSE`). Effektene virker på skjermen, ikke i
  headsettet. Se `docs/FASE1-RAPPORT.md`.
- **VR-grafikkinnstillinger (`{GraphicsVR}`) overlever bare som `Preset Custom`.**
  Lagrer du profilen som en navngitt preset (f.eks. `VRMedium`), re-appliserer
  simulatoren den ved oppstart og overskriver alt.
- **`TargetFrameRateVR` styrer ikke bildefrekvensen.** Med OFXR 3x på 90 Hz mater
  runtime-pacing appen med `90 / 3 = 30` bilder/s. Å heve målet gir ingen flere bilder.
- **Ingen frame-time-percentiler.** `1 % low` og P95/P99 er beregnet fra
  1-sekunds samples, ikke per bilde (krever ETW/PresentMon).
- **Krever Windows + MSFS 2024 + Virtual Desktop + OFXR.** Appen er ikke en
  generell VR-optimaliserer.

## Bygge fra kildekode

```powershell
py -3.12 -m pip install pywebview psutil pyinstaller
py -3.12 -m PyInstaller --noconfirm --clean NimayVROptimizer.spec
iscc installer\nimay.iss          # valgfritt: lager installasjonsfil
```

Kjør uten å bygge:

```powershell
$env:PYTHONPATH = "src"
py -3.12 -m nimay_vr ui            # grensesnitt
py -3.12 -m nimay_vr preflight     # sjekk at maskinen er klar for VR
py -3.12 tools\test_preflight.py   # tester
```

## Lisens

MIT – se [LICENSE](LICENSE). Du kan kopiere, endre, publisere og bruke dette
kommersielt, så lenge lisensavtalen følger med. Ingen garanti.

Prosjektet distribuerer **ikke** tredjeparts-DLL-er. Glass Cockpit DLSS Fix,
OFXR Bridge, OptiShade og Virtual Desktop installeres av brukeren selv, og har
sine egne lisenser.

