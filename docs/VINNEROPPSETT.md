# Vinneroppsettet – hva som gir det klare bildet, og hvorfor

Dette er oppsettet som ble målt til **29,76 native FPS → 89,51 leverte bilder/s ved 90 Hz**
med **1 % low på 87,22** og **94 ms latens** (måling #6), og som du deretter bekreftet
subjektivt: *«aldri sett glass cockpit så klart og tydelig og skarpt tidligere … ingen
ghosting, ingen hakking … stabilt og jevnt»*.

Dokumentet forklarer hva hver brikke gjør, og hvilket bevis vi har. **Ikke alt er like
sikkert** – det står eksplisitt hva som er målt, hva som er mekanisme og hva som er
vurdering.

---

## 1. Den viktigste brikken: Glass Cockpit DLSS Fix 1.1.0

**Fil:** `E:\SteamLibrary\steamapps\common\MSFS2024\dxgi.dll` (standalone-varianten)

**Hva den gjør:** MSFS tegner PFD/ND/ECAM i samme bilde som resten av scenen. Når DLSS
skalerer opp, går instrumentene gjennom samme oppskalering som landskapet – det er derfor
tekst i cockpit blir myk og «smører seg ut» når du beveger hodet. Denne fiksen tegner
instrumentpanelene **på nytt etter** oppskaleringen, i full oppløsning.

**Bevis (hentet fra fiksens egen status mens simmen kjørte):**
```
status: Working: fixing 2 screens (DLSS 2560x1440 -> 2560x1440)
dlss: 310.9.16.0, calls=26686 upscales=26686
shader_found=1 screen_draws=9423 recorded=9412 overlay_frames=8672
```
Altså: shaderen er funnet, to skjermer oppdages, og 8 672 bilder er tegnet på nytt etter
oppskalering. Dette er den direkte årsaken til at tekst er skarp, og til at
cockpit-ghosting er borte – ikke DLSS-preset, ikke oppløsningen.

**Viktig forbehold:** dette er *den ene* største faktoren for lesbarhet, men jeg har ikke
kjørt en A/B-måling med og uten fiksen i VR. At den er lastet og arbeider er målt; at
forskjellen oppleves som «natt og dag» er din vurdering, og den stemmer med det fiksen
er laget for.

---

## 2. DLSS 4 Super Resolution 310.9.16 + preset K + Balanced

**Innstillinger:** `AntiAliasingVR=DLSS`, `DLSSModeVR=BALANCED`, DLSS SR `310.9.16.0`,
preset **K** satt i NVIDIA App (DLSS Override).

**Hva det gjør:** simmen rendrer internt i **1559×1670** og skalerer opp til
**2688×2880** per øye. `BALANCED` er valgt framfor `Performance` fordi instrumentene er
den delen av bildet som avslører seg selv når oppløsningen blir for lav – og fordi
oppskarpingen ikke lenger trenger å kompensere for cockpit (fiksen i §1 tar seg av det).

**Bevis:** modulversjonen er lest fra den kjørende prosessen (`310,9,16,0`), og DLSS
Opptaksmodus ble verifisert via NVIDIA App. Preset K er valgt fordi NVIDIA selv anbefaler
K for DLAA/Quality/Balanced, mens M anbefales for Performance – det er en anbefaling, ikke
en måling vi har gjort selv.

---

## 3. OFXR Bridge 3x: 30 native → 90 leverte

**Innstillinger:** `frame_multiplier=3`, `deep_pipeline=1`, `nr_enabled=0`,
`pacing=auto`, `triple_frame_gen=0`, overlay på.

**Hva det gjør:** simmen leverer ~30 ekte bilder/s. OFXR genererer to bilder mellom hvert
ekte par, og leverer 90/s til headsettet i takt med 90 Hz-panelet.

**Bevis:** OFXR-telemetri (`status.json`) viste `app_fps 29,8 / output_fps 90,4 /
display_hz 90,0` i samme sekund, og `multiplier: 3`. Gjennomsnitt over 105 sekunder:
`delivery_ratio 1,003` – altså 100,3 % av panelraten, ikke «nesten».
`output_fps_p1_low = 87,22` betyr at selv det dårligste sekundet leverte 87 bilder.

**Hvorfor 30 native er riktig her og ikke 60:** med 3x trenger du bare 30 ekte bilder for
å fylle 90 Hz. Lavere native gir lavere latens per ekte bilde og mer hodemonn for GPU-en,
men går du under ~28 blir interpolasjonen synlig. Målt 1 % low native er 28,72 – derfor er
dette punktet, ikke høyere, det riktige for dette kortet.

---

## 4. Stabile frametider: dynamisk oppløsning AV

**Innstillinger:** `DynamicSettingsVR=0`, `TargetFrameRateVR=30`, `ReprojectionMode=0`,
`ReflexVR=ON`, `FoveatedRendering=0`.

**Hva det gjør:** MSFS sin dynamiske oppløsningsskalering er slått av, så simmen bytter
ikke oppløsning midt i en sving. Det er denne typen bytte som kjennes som «hakking» selv
når gjennomsnitts-FPS ser fin ut. `TargetFrameRateVR=30` gir simmen et fast mål i stedet
for å jage høyest mulig tall.

**Bevis:** 0,1 % low native er 28,61 og 1 % low 28,72 – altså nesten identisk med
gjennomsnittet 29,76. Hadde oppløsningen hoppet, ville disse tallene vært langt lavere
(sammenlign måling #4: 1 % low 26,00 og 0,1 % low 22,76 med VRAM-press).

---

## 5. Virtual Desktop: 90 Hz, Ultra, HEVC 10-bit, SSW av

**Innstillinger:** 90 Hz, Ultra (2688×2880), HEVC 10-bit, SSW **av**, 350 Mbit,
auto-bitrate av.

**Hva det gjør:** HEVC 10-bit gir rene gradienter i mørke nattscener uten bånding, og
Ultra-oppløsningen gir OFXR nok piksler å interpolere i. **SSW må være av** når OFXR lager
bilder – to lag med interpolering oppå hverandre er nettopp det som gir «ghosting».

**Bevis:** målt strømforbruk ~147–420 Mbit/s avhengig av scene, og måling #5 viser hva som
skjer når codec/bitrate ikke holder: AV1 10-bit ga 1 % low på **11,8** native og 35,5
leverte – et sammenbrudd, ikke en variasjon.

**Forbehold:** at SSW er av er bekreftet i Virtual Desktop sine innstillinger, men jeg har
ikke målt SSW isolert. At «ingen ghosting» også skyldes dette er en *mekanisme*, ikke en
isolert måling.

---

## 6. Ren okt – reglene som holder tallene der de skal være

Disse er ikke «innstillinger» i spillet, men de er forskjellen mellom 90 bilder/s og
20 bilder/s på samme maskinvare:

| Regel | Hvorfor | Bevis |
|---|---|---|
| Én VR-inn/utgang per MSFS-prosess | andre VR-økt i samme prosess lekker VRAM | VRAM 12,3 → 14,5 GB, 0–6 FPS i ~4 min, deretter krasj; `nvngx_dlss.dll` forsvant fra prosessen |
| Minst 1,5 GB ledig VRAM før VR | MSFS varsler og begynner å bytte ut teksturer | med 142 MB ledig: «Resource usage exceeds GPU memory capacity», 1 % low 66 leverte |
| OFXR Bridge må kjøre **før** VR starter | uten registrert OpenXR-lag lastes ikke `XR_APILAYER_XRFrameBridge_diagnostic.dll` | etter PC-omstart: tomt `ApiLayers\Implicit`, ingen FG, ingen telemetri |
| Ingen OptiShade-kjerne samtidig som `dxgi.dll` | **tilbakekalt** – se note under | kart/meny ble et flatt panel i grå «void», men årsaken er ikke fastslått og OptiShade er sannsynligvis uskyldig |

> **A/B-test 2026-12-03 (kjøring 7 mot 8):** med og uten OptiShade-kjernen, samme
> scenario (ENGM 01L, parkert, dag, C172 G1000). Native 29,89 mot 29,74, levert 90,17 mot
> 90,51, latens 89,7 mot 88,6 ms, VRAM 11 359 mot 11 304 MB — alle avvik under 1,6 %.
> Kjernen koster altså ingenting i gjennomsnitt. Eneste forskjell: kjøring A hadde to
> dårlige sekund (min levert 72,1 mot 88,8), som ikke kan tilskrives OptiShade med én
> kjøring per tilstand. Se Fase 1-rapporten §7C.

> **Tilbakekalt 2026-12-02:** raden om OptiShade over var en sammenheng jeg antok, ikke
> en målt årsak. Simmen kjørte i VR med både `dxgi.dll` og OptiShade-kjernen lastet uten
> UI-feil, og bruker har brukt OptiShade uten problemer. UI-feilen oppsto etter en
> unormal sekvens med flere VR-av/på, «No headset is detected» og tvangslukking.
> OptiShade-kjernen står derfor på. **Merk:** målingene i Fase 1-rapporten §7 ble gjort
> uten OptiShade, så de må kontrolleres på nytt hvis OptiShade skal regnes som en del av
> oppsettet.


Verktøy: `tools/vr-klar.ps1` sjekker alle fire før hver måling.

---

## 7. Hva som IKKE er verifisert

- **VR-grafikkvalitet i `{GraphicsVR}`** (LOD, skyer, cockpit-oppdatering) er **ikke** en
  del av oppsettet slik det ble målt: simmen nullstiller blokken til `Preset VRMedium` ved
  oppstart. Skal du ha høyere LOD eller skyer, må det settes i spillets eget GUI – og da
  må ytelsen måles på nytt.
- **OptiShade-komponentene** (bildeeffekter, Glass Cockpit via OptiShade) er ikke testet.
  OptiShade-kjernen er aktiv, men det er ikke målt om den påvirker ytelsen.
- **Subjektiv kvalitet** er din vurdering, ikke en måling. Den er verdifull, men den er
  ikke reproduserbar i tall.

---

## 8. Reproduser oppsettet

1. `tools/vr-klar.ps1` → skal svare **KLAR**.
2. Start MSFS 2024, last en flytur med en glass-cockpit-fly (testet: Cessna 172 G1000).
3. Trykk **Ctrl+Tab** én gang.
4. Kontroller at `%LOCALAPPDATA%\ofxr-bridge\status.json` viser `multiplier: 3` og at
   `output_fps` ≈ 3 × `app_fps`.
5. Mål: `py -3.12 -m nimay_vr benchmark start --name "..."`.
6. Vil du tilbake til dette oppsettet senere: profilen **«Vinner 90Hz Ultra HEVC10»**
   (45 innstillinger) ligger i appens database.
