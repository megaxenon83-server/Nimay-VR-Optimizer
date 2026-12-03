# VR-økt-hygiene: hvorfor ytelsen forverres når du går ut og inn av VR

Dette er ikke en teori. Det er målt i denne økten, og det er derfor Nimay VR
Optimizer nå **nekter** å starte en benchmark på en forurenset økt.

---

## Symptomet

Du går inn i VR, ut, og inn igjen i **samme MSFS-økt** — uten å restarte
simulatoren eller Virtual Desktop. Etter noen slike vekslinger:

- bildestrømmen henger etter og hakker
- FPS faller og kommer seg ikke
- noen ganger krasjer simulatoren

## Målingene bak

| Observasjon | Verdi |
|---|---|
| VRAM etter to vekslinger | 12,3 GB → **14,5 GB** |
| VRAM i en fersk, sunn sesjon | **12,1 GB** |
| FPS like etter en veksling | **0–6 FPS i ~4 minutter**, deretter normal |
| Krasj under veksling | **APPCRASH `c0000005`** i `FlightSimulator2024.exe` |
| DLSS-modul etter veksling | `nvngx_dlss.dll` **forsvant** fra prosessen |

## Mekanismen, i den rekkefølgen den biter

1. **Nye swapchains per sesjon.** Hver VR-inngang oppretter en ny OpenXR-sesjon
   med egne present-buffere. Ved 2688×2880 × 2 øyne er det 1,5–2 GB GPU-minne som
   skal allokeres og frigjøres. Skjer frigjøringen delvis eller forsinket, blir
   blokkene liggende.

2. **Frame generation allokerer per sesjon.** OFXR lager egne output- og
   lease-targets for 3x/4x (deres changelog nevner eksplisitt «distinct leased
   direct runtime destinations» og egne VRAM-reduksjoner for 3X/4X). Ved ny
   sesjon kan gamle køer fortsatt være bundet.

3. **VRAM-fragmentering.** WDDM defragmenterer ikke. Når ledig VRAM kryper under
   ~1 GB, begynner driveren å page til systemminnet. Hver page-in koster
   millisekunder — det er hakkingen du hører og føler.

4. **Fokus/pause-desync.** MSFS pauser renderingen når det mister fokus, men
   XR-kompositoren fortsetter å polle. Ved retur må pacingen resynkroniseres, og
   du får en burst av sene frames.

5. **DLSS/NGX re-initialiseres.** Vi målte at `nvngx_dlss.dll` forsvant fra
   prosessen etter en veksling. Modellen må lastes og kompileres på nytt — det
   er de 0–6 FPS-ene i flere minutter.

## Protokoll for sammenlignbare målinger

1. **Én VR-sesjon per benchmark.** Skal du endre en VR-innstilling, restart MSFS
   (og helst VD-strømmen) i stedet for å togle Ctrl+Tab.
2. **Sjekk ledig VRAM** før måling. Under ~1,5 GB er resultatet ikke
   sammenlignbart.
3. **Ikke bytt codec/oppløsning midt i en økt.**

## Slik håndhever verktøyet det

`vr-optimizer status` viser:

```json
"hygiene": {
  "ok": true,
  "issues": [],
  "free_vram_mb": 3347.5,
  "vr_toggles": 1,
  "msfs_pid": 49596
}
```

`vr-optimizer benchmark start` **nekter** når:

- `vr_toggles >= 2` — VR er gått inn flere ganger i samme MSFS-prosess
  (`VR_REENTRY`)
- ledig VRAM < 1500 MB (`LOW_VRAM`)

Nekten returnerer årsaken og en anbefalt handling. Vil du måle likevel:

```powershell
vr-optimizer benchmark start --name "..." --force
```

Telleren lagres i databasen per MSFS-prosess-id, så den overlever restart av
tjenesten.

## Tester

`tools/test_hygiene.py` verifiserer deterministisk at:

- forurenset økt (`toggles=3`) gir `VR_REENTRY` og at benchmark nektes
- `force=true` slipper gjennom
- ren økt (`toggles=1`, nok VRAM) slipper gjennom
- manglende VR-sesjon gir `NO_VR_SESSION`
