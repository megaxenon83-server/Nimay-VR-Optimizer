# Fase 2 – Leveranse: Nimay VR Optimizer 1.1.0

**Dato:** 2026-12-02 (1.0.0 levert 18:26, 1.1.0 levert 22:45)
**Status:** Bygget, installert og funksjonstestet på maskinen.

---

## 0. Nytt i 1.1.0 – «VR-klar»

Etter at Fase 1 ble ferdig målt, viste det seg at tre ting ødela VR-målinger *uten å gi
en feilmelding*: OFXR-laget var ikke registrert etter en PC-omstart, en LLM-server tok
9,5 GB VRAM, og Android-emulatoren startet på nytt fra en planlagt oppgave. 1.1.0 gjør
disse funnene til en førsteklasses funksjon i stedet for skript på siden.

### Hva den gjør

| Del | Innhold |
|---|---|
| Ny side «VR-klar» | 7 sjekker med blokker/advarsel, fargekoder og konkrete fiksetiltak |
| Sjekker | VRAM-konkurrenter, OFXR-tray, OFXR-lag i registeret, VD-tilkobling, VRAM-takhøyde, telemetri-ferskhet, økt-hygiene |
| Handlinger | «Sjekk på nytt», «Start OFXR Bridge», «Frigjør VRAM» (stopper konkurrenter) |
| Autostart | Finner planlagte oppgaver og Run-nøkler som starter konkurrentene, og kan **deaktivere/gjenopprette** dem reversibelt |
| CLI | `vr-optimizer preflight [--measure] [--kill] [--start-ofxr] [--autostart] [--disable-autostart NAVN] [--restore-autostart NAVN]` |
| API | `preflight`, `preflight_kill`, `preflight_start_ofxr`, `preflight_autostart`, `preflight_disable_autostart`, `preflight_restore_autostart` |
| Innstillingsregister | Feltet `persistent` skiller varige `{Video}`-verdier fra `{GraphicsVR}`, som simulatoren nullstiller ved oppstart. GUI merker dem «kun denne økta». |

### Testbevis (kjørt, ikke antatt)

```
py -3.12 tools/test_preflight.py   → Resultat: ALLE OK   (29 sjekker, 9 grupper)
py -3.12 tools/test_hygiene.py     → Resultat: ALLE OK   (10 sjekker)
```

Pakket app 1.1.0 (`NimayVROptimizer-Setup-1.1.0.exe`, installert på nytt):

```
vr-optimizer.cmd --version   → Nimay VR Optimizer 1.1.0
vr-optimizer.cmd preflight   → 7 av 7 OK, «Klar for VR-maaling», exit 0
```

Grensesnittet, fra den **pakkede** `NimayVROptimizer.exe` 1.1.0
(`docs/gui-vrklar.png`): status «Klar for VR-maaling», autostart-kortet viser
`NimayMusic2-Emulator` merket «deaktivert av appen» med «Gjenopprett»-knapp, og alle
sju sjekkene listet med data.

Knappene er testet ende-til-ende med ekte museklikk i det pakkede programmet:

| Handling | Resultat |
|---|---|
| «Gjenopprett» på autostart | oppgaven `Disabled` → `Ready`, lagret tilstand tømt |
| «Deaktiver» | oppgaven → `Disabled`, lagret `previous: Enabled` |
| «Frigjør VRAM» med en dekoy-prosess | prosessen stoppet, lista tom, status «Klar» |
| Dobbeltklikk på av/på-knapp | **én** handling (2,5 s sperre) – se under |

**Feil funnet og rettet under testen:** et raskt dobbeltklikk rakk å trykke *motstykket*
til knappen man trykket på (fordi knappen bytter plass etter handlingen), slik at
autostarten ble slått på igjen. Rettet med en 2,5 sekunders sperre per av/på-handling, og
verifisert: dobbeltklikk gir nå nøyaktig én endring.

### Begrensning som er dokumentert, ikke skjult

`preflight` sier «Oekt-hygiene ikke sjekket» når tjenesten ikke kjører, i stedet for å
gjette at økten er ren. `ready_to_measure` er bare sant når alle sjekkene svarer OK.

---

## 1. Hva som er levert

| Del | Status |
|---|---|
| Windows-grensesnitt (14 seksjoner) | Ferdig, verifisert med skjermbilde fra pakket `.exe` |
| VR-klar-forhåndssjekk | **Ny i 1.1.0** – 7 sjekker, 3 handlinger, reversibel autostart |
| Sanntidsmåling (NVML + `status.json` + psutil) | Ferdig |
| Innstillingsregister | 55 innstillinger i 8 grupper, med verifisert les/skriv |
| Konfliktdeteksjon | Ferdig (dobbel FG, Neural Rendering, motion vectors, duplikate fikser) |
| SQLite-historikk | 7 tabeller: turer, samples, endringer, benchmarks, profiler, anbefalinger |
| Benchmark-system | Ferdig, med verdikt og advarsler |
| Profiler | 8 innebygde + egne, bruk og sammenligning |
| Anbefalingsmotor | 8 regelbaserte analyser fra faktiske målinger |
| AI-optimalisering | Sløyfe med budsjett, stoppekriterier og automatisk reversering |
| Rollback + sikkerhetskopi | Ferdig |
| CLI | 15 kommandoer, `--json` på alle |
| HTTP-API | 36 metoder, token, kun `127.0.0.1` |
| MCP-server | 15 verktøy over stdio (JSON-RPC 2.0) |
| Installasjonsfil | `NimayVROptimizer-Setup-1.1.0.exe` (12,9 MB) |
| Dokumentasjon | README, API/CLI/MCP-referanse, Fase 1-rapport, vinneroppsett, rollback |


---

## 2. Testbevis (faktisk kjørt, ikke antatt)

### 2.1 CLI og tjenestelag
```
vr-optimizer status
  → version 1.0.0, telemetry_running True, ofxr_armed True,
    multiplier 3, gpu "NVIDIA GeForce RTX 4080", gpu_nvml True
```

### 2.2 Benchmark — nekter å godkjenne ugyldig måling
Benchmark #1 («Test gate ENGM») ble startet, samlet 12 samples, og stoppet:
```
verdict: "utilstrekkelig"
warnings:
  - Bare 12 samples (minst 20 anbefalt).
  - Ingen/for faa maalinger av faktisk levert VR-FPS.
  - Native FPS ble ikke maalt - OFXR rapporterte ingen app_fps.
```
Dette er ønsket oppførsel: systemet erklærer ikke en måling som gyldig uten
data som faktisk beviser noe.

### 2.3 AI-optimalisering — nekter uten VR
```
vr-optimizer optimize start --steps 2
  → ok: false
    error: "Ingen aktiv VR-sesjon. AI-optimalisering krever en ekte VR-sesjon
            slik at faktisk levert VR-FPS kan maales."
```
Samme svar uansett budsjett. Ingen gjetting, ingen simulerte tall.

### 2.4 MCP
```
initialize   → {"protocolVersion":"2024-11-05","serverInfo":{...}}
tools/list   → 15 verktøy med inputSchema
tools/call   → vr_status returnerte full status som JSON
```

### 2.5 Grensesnitt
Skjermbilde fra den **pakkede** `NimayVROptimizer.exe`
(`docs/gui-oversikt.png`) viser ekte data: GPU, MSFS-build 26385953,
DLSS 310.9.16.0, DLSS-G 310.6.0.0, OFXR build 1185, 0 konflikter, og
anbefalingen «VRAM er nesten full» beregnet fra NVML.

Fra 1.1.0 er det 14 seksjoner; den nye er `docs/gui-vrklar.png` (VR-klar).

### 2.6 Eget ressursforbruk — målt og forbedret
Første måling viste **70,1 % CPU** for appen selv. Årsak: oversiktsvisningen
hashet 65 MB DLSS-DLL-er hvert 4. sekund. Etter caching av SHA-256 på
(mtime, størrelse):

| | Før | Etter |
|---|---|---|
| CPU (én kjerne) | 70,1 % | **2,5 %** |
| Minne | 130 MB | 135 MB |

Kravet var «skal ikke påvirke Flight Simulator merkbart» — det er nå målt oppfylt.

### 2.7 Installasjon
```
NimayVROptimizer-Setup-1.1.0.exe /VERYSILENT  → exit 0
installert: %LOCALAPPDATA%\Programs\NimayVR\NimayVROptimizer
vr-optimizer.cmd --version     → Nimay VR Optimizer 1.1.0
vr-optimizer.cmd preflight     → 7 av 7 OK, exit 0
nimay-mcp.cmd <<initialize>>   → virker
```

---

## 3. Kjente begrensninger (med vilje, dokumentert)

1. **Persentiler er basert på 1-sekunds samples**, ikke per frame. `1 % low`,
   P95 og P99 er derfor merket `metric_note: "Beregnet fra 1-sekunds samples"`.
   Ekte frame-time-percentiler krever ETW/PresentMon, som ikke er integrert.
2. **SimConnect-redistributable mangler** på maskinen (`SimConnect.dll` finnes
   ikke, bare `SimConnect_internal.dll`). Fly, flyplass og vær registreres
   derfor manuelt i benchmark-skjemaet i stedet for automatisk.
3. **MSFS `{GraphicsVR}` overskrives av simulatoren** ved oppstart – nå bevist, ikke
   bare antatt (se Fase 1-rapporten §4.5). Appen skriver verdiene og verifiserer dem,
   men feltet `persistent: false` og merket «kun denne økta» gjør det tydelig at de må
   settes i spillets eget GUI for å vare.
4. **OptiShade** kan ikke installeres automatisk: usignert, interaktivt
   installasjonsprogram med EULA. Kjernen er aktiv, men de valgfrie komponentene
   (bildeeffekter, Glass Cockpit via OptiShade) er ikke installert.
   **Rettelse 2026-12-02:** en tidligere versjon av dette dokumentet sa at
   OptiShade-kjernen var deaktivert fordi den ødela MSFS-UI-en sammen med Glass
   Cockpit Fix. Det var en **ubekreftet sammenheng**, ikke en målt årsak. Bruker
   har brukt OptiShade uten UI-feil, og simmen kjørte fint med begge lagene
   lastet. Kjernen er satt tilbake.
   **A/B-målt 2026-12-03:** med og uten kjernen er forskjellen under 1,6 % på alle
   nøkkeltall. Se Fase 1-rapporten §7C.
5. **VR-målinger finnes** (fem gyldige kjøringer, se Fase 1 §7), men de er gjort på én
   maskin med én flyplass: ENGM 01L, parkert, natt, Cessna 172 G1000. Andre fly,
   flyplasser og værforhold er ikke målt.
6. **`preflight` avhenger av PowerShell** for prosess-, register- og oppgavespørringer.
   Svarer PowerShell ikke, blir de sjekkene «advarsel» i stedet for «OK» – appen
   påstår aldri at noe er verifisert når det ikke er det.

---

## 4. Filplasseringer

| Hva | Sti |
|---|---|
| Kildekode | `C:\Prosjekter\msfsoptimizer` |
| Installasjonsfil | `C:\Prosjekter\msfsoptimizer\dist-installer\NimayVROptimizer-Setup-1.1.0.exe` |
| Installert program | `%LOCALAPPDATA%\Programs\NimayVR\NimayVROptimizer` |
| Database og data | `%LOCALAPPDATA%\NimayVR\data` |
| Sikkerhetskopier | `%LOCALAPPDATA%\NimayVR\backups` |
| API-token | `%LOCALAPPDATA%\NimayVR\data\api_token.txt` |
| Deaktivert autostart | `%LOCALAPPDATA%\NimayVR\data\autostart-disabled.json` |
| Dokumentasjon | `docs\` (API-OG-CLI.md, FASE1-RAPPORT.md, VINNEROPPSETT.md, ROLLBACK.md, denne) |

---

## 5. Neste steg

Fase 1 er ferdig målt og verifisert, så det som gjenstår er videre arbeid – ikke
blokkeringer:

1. **Flere scenarier.** Dagens tall gjelder ENGM 01L, parkert, natt, Cessna 172 G1000.
   Neste naturlige målinger: i lufta over by, innflyging, og et tyngre glass-cockpit-fly.
2. **OptiShade-isolasjon.** Test OptiShade-kjernen *uten* `dxgi.dll` for å bekrefte om
   det var kombinasjonen som ødela UI-en (Fase 1 §7B pkt. 4).
3. **BIOS/XMP** for DDR5 — den mest sannsynlige forbedringen av 1 % low, og det eneste
   som gjenstår som krever deg fysisk.
4. **PresentMon/ETW** hvis det skal måles ekte frame-time-percentiler i stedet for
   1-sekunds samples.
