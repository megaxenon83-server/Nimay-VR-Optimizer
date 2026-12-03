# Nimay VR Optimizer 1.1.0

**Kontrollsenter for Microsoft Flight Simulator 2024 i VR** – sanntidsmåling, innstillinger,
benchmarks og en før-og-etter-sjekk som faktisk sier hvorfor en måling ikke er til å stole på.

Bygget og testet på: RTX 4080 · i5-13600K · 48 GB DDR5 · Meta Quest 3 ·
Virtual Desktop + VDXR · OFXR Bridge 3x frame generation · DLSS 4 (310.9.16).

---

## Høydepunkter

### 🎯 Målt, ikke gjettet
Fem gyldige VR-kjøringer ligger i dokumentasjonen, med native rate, levert rate,
1 % low, latens, GPU og VRAM. Vinneroppsettet leverte **29,85 native → 90,04 bilder/s**
ved **90 Hz**, med 1 % low på **86,8** og **90,9 ms** latens – og ble deretter bekreftet
av bruker i headsettet: klart glass cockpit, ingen ghosting, ingen hakking.

### ✅ VR-klar: sjekken som forklarer hvorfor
En egen side som sjekker det som beviselig har ødelagt målinger:

| Sjekk | Hvorfor |
|---|---|
| VRAM-konkurrenter | En LLM-server tok 9,5 GB VRAM og ga 142 MB ledig |
| OFXR-laget registrert | Etter en PC-omstart lastet ikke frame generation i det hele tatt |
| Headsett tilkoblet | Uten VD-server svarer MSFS «No headset is detected» |
| VRAM-takhøyde | Under 1,5 GB ledig ga dokumentert stutter |
| Telemetri fersk | Gamle tall er ikke nåtid |
| Økt-hygiene | To VR-inn/utganger i samme prosess lekker VRAM |

Pluss **reversibel** håndtering av autostart som starter konkurrentene på nytt.

### 📊 Benchmark med verdikt
Hver kjøring lagrer øyeblikksbilde av alle aktive innstillinger, og gir
`gyldig` / `utilstrekkelig` med begrunnelse. En forurenset økt blir nektet, ikke
stille godtatt.

### 🧠 AI-optimalisering
Mål → finn flaskehals → endring → ny måling → behold eller reverser. Med budsjett,
stoppekriterier og automatisk tilbakerulling.

### 🔌 Tre grensesnitt
CLI (15 kommandoer), HTTP-API (36 metoder, token, kun `127.0.0.1`) og MCP-server
(15 verktøy) – slik at både du og en agent kan styre oppsettet.

---

## Nytt i 1.1.0

- **VR-klar** med 7 sjekker, 3 handlinger og reversibel autostart
- `preflight` i CLI og API, med exit-kode 1 når noe blokkerer
- Innstillinger merket `persistent: false` når simulatoren nullstiller dem
- Nye ikon: VR-briller + fly

## Dokumentasjonen er en del av leveransen

- **[Fase 1-rapporten](docs/FASE1-RAPPORT.md)** – alle målinger, A/B-tester,
  feilsøkingen og det som ikke er verifisert
- **[Vinneroppsettet](docs/VINNEROPPSETT.md)** – hva som gir det klare bildet, og hvorfor
- **[API/CLI/MCP](docs/API-OG-CLI.md)** – full referanse
- **[Tilbakerulling](docs/ROLLBACK.md)** – steg for steg

## Ærlige begrensninger

- OptiShade/ReShade-effekter når **ikke** VR-bildene (kun skrivebordsvinduet)
- `{GraphicsVR}` overlever bare når profilen lagres som `Preset Custom`
- `TargetFrameRateVR` styrer ikke bildefrekvensen – OFXR-pacing gjør det
- `1 % low` er beregnet fra 1-sekunds samples, ikke per bilde
- Windows + MSFS 2024 + Virtual Desktop + OFXR kreves

## Installasjon

Last ned `NimayVROptimizer-Setup-1.1.0.exe` og kjør. Per-bruker installasjon, ingen
admin. Windows vil advare fordi filen er usignert – det er den.

## Lisens

MIT. Kopier, endre, publiser, bruk kommersielt – bare ta med lisensavtalen.
