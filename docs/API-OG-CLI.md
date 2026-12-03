# API, CLI og MCP – Nimay VR Optimizer

Alt tre grensesnitt går mot samme tjenestelag (`nimay_vr.api.AppService`), så
funksjonaliteten er identisk uansett hvordan du styrer appen.

---

## 1. Arkitektur

```
CLI  ──┐
MCP  ──┼──► AppService ──► Store (SQLite) / SettingsEngine / Telemetry / Benchmark / Optimizer
GUI  ──┘         ▲
HTTP-API ────────┘
```

- `AppService` har én offentlig metode per operasjon og en `dispatch(method, params)`.
- Kommandoer snakker automatisk med en **kjørende tjeneste** hvis den svarer på
  `127.0.0.1:7767`. Det er nødvendig fordi hver CLI-kommando er en egen prosess:
  en benchmark som startes i én kommando må leves i tjenesteprosessen.

---

## 2. Autentisering

HTTP-API-et lytter **kun på 127.0.0.1**. Token genereres ved første kjøring og lagres i:

```
%LOCALAPPDATA%\NimayVR\data\api_token.txt
```

Send den som header `X-Nimay-Token: <token>` eller som `?token=<token>`.
`GET /health` krever ikke token.

---

## 3. HTTP-API

Start: `vr-optimizer serve --port 7767` (eller bare start GUI-et, som starter API-et selv).

| Endepunkt | Metode | Beskrivelse |
|---|---|---|
| `/health` | GET | Livssjekk, ingen auth |
| `/api/help` | GET | List alle metoder med signatur |
| `/api/call` | POST | `{"method":"...","params":{...}}` |
| `/api/<metode>` | GET | Kortform med query-parametre |

Eksempel:

```powershell
$t = Get-Content "$env:LOCALAPPDATA\NimayVR\data\api_token.txt" -Raw
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:7767/api/call `
  -Headers @{'X-Nimay-Token'=$t} -ContentType 'application/json' `
  -Body '{"method":"status","params":{}}'
```

### Metoder

| Metode | Parametre | Returnerer |
|---|---|---|
| `status` | – | Kort status |
| `overview` | – | Alt GUI-et trenger |
| `telemetry_latest` | – | Siste sample |
| `telemetry_series` | `limit` | Serier for grafer |
| `telemetry_availability` | – | Hva som faktisk kan måles |
| `logging_start` | `aircraft, airport, weather, phase` | `flight_id` |
| `logging_stop` | `notes` | `flight_id` |
| `settings_list` | – | Alle innstillinger |
| `setting_get` | `setting_id` | Én innstilling |
| `setting_set` | `setting_id, value, reason` | Resultat med `verified` |
| `conflicts` | – | Konflikter |
| `hygiene` | – | Økt-hygiene: kan målingen stoles på? |
| `benchmark_start` | `name, scenario, aircraft, airport, weather, force` | `benchmark_id` |
| `benchmark_stop` | `notes` | Metrics + `verdict` |
| `benchmark_results` | `limit` | Liste |
| `benchmark_compare` | `a, b` | Delta per måling |
| `profiles_list` | – | Profiler |
| `profile_save` | `name, description` | – |
| `profile_apply` | `name` | Resultat per innstilling |
| `profile_compare` | `a, b` | Forskjeller |
| `recommendations` | – | Regelbaserte anbefalinger |
| `optimize_start` | `max_steps, measure_seconds, scenario, aircraft, airport, weather, min_improvement_pct` | Status |
| `optimize_stop` | – | Status |
| `optimize_status` | – | Fremdrift + logg |
| `history_changes` | `limit` | Endringshistorikk |
| `history_flights` | `limit` | Flyturer |
| `rollback_last` / `rollback_change` | `change_id` | Resultat |
| `backup_create` / `backups_list` | – | Sikkerhetskopi |
| `report` | `save` | Markdown |
| `glass_status`, `optishade_status` | – | Komponentstatus |
| `preflight` | `require_session` | VR-klar: 7 sjekker med blocker/warning |
| `preflight_kill` | – | Stopper kjente VRAM-konkurrenter + ny status |
| `preflight_start_ofxr` | – | Starter OFXR Bridge (registrerer OpenXR-laget) |
| `preflight_autostart` | – | Autostart som starter VRAM-konkurrenter |
| `preflight_disable_autostart` | `name, kind` (`task`/`run`) | Reversibel deaktivering |
| `preflight_restore_autostart` | `name, kind` | Tilbake til slik den var |

### VR-klar-sjekkene (`preflight`)

Hver sjekk finnes fordi den har odelagt en maaling i praksis (se
`docs/FASE1-RAPPORT.md` §7B):

| id | Blokkerer | Betyr |
|---|---|---|
| `vram_competitors` | ja | `strata-poly`/Android-emulator kjorer og tar VRAM/RAM |
| `ofxr_tray` | ja | OFXR Bridge kjorer ikke -> ingen frame generation |
| `ofxr_layer` | ja | OpenXR-laget er ikke registrert -> OFXR lastes ikke i MSFS |
| `vd_connection` | ja | `VirtualDesktop.Server` kjorer ikke -> MSFS: «No headset is detected» |
| `vram_headroom` | ja | Under 1500 MB ledig VRAM -> dokumentert stutter |
| `ofxr_status` | nei (advarsel) | `status.json` mangler eller er eldre enn 10 s |
| `session_hygiene` | ja | 2+ VR-inn/utganger i samme MSFS-prosess |

`require_session=true` legger til `vr_session` som blokker naar man faktisk skal maale.
Feltet `ready_to_measure` er sant bare naar alle sjekkene er OK.

---

## 4. CLI

```powershell
vr-optimizer status
vr-optimizer preflight                  # VR-klar: er maskinen klar for en maaling?
vr-optimizer preflight --measure        # samme, men krev aktiv VR-sesjon
vr-optimizer preflight --kill           # stopp VRAM-konkurrenter
vr-optimizer preflight --start-ofxr     # start OFXR Bridge (registrerer OpenXR-laget)
vr-optimizer preflight --autostart      # hva starter konkurrentene paa nytt?
vr-optimizer preflight --disable-autostart "NimayMusic2-Emulator" --autostart-kind task
vr-optimizer preflight --restore-autostart "NimayMusic2-Emulator" --autostart-kind task
vr-optimizer telemetry live --seconds 30
vr-optimizer settings list
vr-optimizer settings get msfs.Video.DLSSModeVR
vr-optimizer settings set msfs.Video.DLSSModeVR PERFORMANCE --reason "test"
vr-optimizer benchmark start --name "Gate ENGM" --seconds 60
vr-optimizer benchmark stop
vr-optimizer benchmark results
vr-optimizer benchmark compare 1 2
vr-optimizer profile list
vr-optimizer profile apply Balansert
vr-optimizer profile save "Min gate-profil"
vr-optimizer optimize start --steps 3 --seconds 60 --wait
vr-optimizer optimize stop
vr-optimizer rollback
vr-optimizer report
vr-optimizer backup
vr-optimizer serve --port 7767
vr-optimizer ui
```

`preflight` returnerer exit-kode 1 naar noe blokkerer, slik at den kan brukes som
portvakt i et skript. `--json` maa staa foran underkommandoen: `vr-optimizer --json preflight`.

Alle kommandoer støtter `--json` for maskinlesbar utdata.

---

## 5. MCP (for DeepSeek Harness)

```powershell
python -m nimay_vr.mcp
```

JSON-RPC 2.0 over stdio. Verktøy:

`vr_status`, `vr_telemetry`, `vr_settings_list`, `vr_setting_set`, `vr_conflicts`,
`vr_benchmark_start`, `vr_benchmark_stop`, `vr_benchmark_compare`, `vr_recommend`,
`vr_optimize_start`, `vr_optimize_stop`, `vr_optimize_status`, `vr_rollback`,
`vr_report`, `vr_profiles`.

Registrer i en MCP-konfigurasjon som:

```json
{
  "mcpServers": {
    "nimay-vr": {
      "command": "python",
      "args": ["-m", "nimay_vr.mcp"],
      "env": { "PYTHONPATH": "C:\\Prosjekter\\msfsoptimizer\\src" }
    }
  }
}
```

---

## 6. Arbeidsflyt for en ny DeepSeek-økt

Dette er den tiltenkte måten å overta arbeidet uten å lese kildekoden:

1. **Orientering**
   `vr-optimizer status` og `vr-optimizer conflicts`
   → viser om VR-sesjon er aktiv, OFXR-multiplikator, GPU og konflikter.
2. **Grunnlag**
   `vr-optimizer recommend`
   → anbefalinger beregnet fra de siste målingene (ikke gjetting).
3. **Basislinje**
   `vr-optimizer benchmark start --name "Basis" --seconds 90` … `benchmark stop`
   → lagrer metrics og setter verdikt `gyldig` eller `utilstrekkelig`.
4. **Endre én ting**
   `vr-optimizer settings set <id> <verdi> --reason "..."`
   → returnerer `verified: true/false`. Ikke gå videre uten `verified`.
5. **Mål på nytt**
   `vr-optimizer benchmark start --name "Etter <endring>" --seconds 90` … `stop`
6. **Sammenlign**
   `vr-optimizer benchmark compare <basis> <etter>`
7. **Behold eller reverser**
   Bedre → la stå. Dårligere → `vr-optimizer rollback`.

**Regler som gjelder:**

- Optimalisering **nekter** å kjøre uten aktiv VR-sesjon. Det er med vilje:
  uten ekte leverte VR-bilder finnes det ikke grunnlag for å si at noe er bedre.
- En benchmark blir merket `utilstrekkelig` hvis den er kortere enn 20 samples
  eller mangler levert VR-FPS.
- Sammenlign native FPS, levert FPS, 1 % low, latenstid og VRAM **hver for seg**.
  Høyere generert FPS alene er ikke bevis på bedre opplevelse.
- Innstillinger med `scope: physical` eller `gui-only` kan ikke endres av appen og
  avvises med en forklaring i stedet for å late som det virket.
- **Økt-hygiene:** `benchmark_start` nekter når VR er gått inn flere ganger i samme
  MSFS-prosess (`vr_toggles >= 2`) eller når ledig VRAM er under 1500 MB. Årsaken er
  målt: gjentatte VR-vekslinger gir VRAM-lekkasje (12,3 → 14,5 GB), 0–6 FPS i flere
  minutter og i ett tilfelle APPCRASH. Bruk `force: true` for å måle likevel, og les
  [VR-OKT-HYGIENE.md](VR-OKT-HYGIENE.md) før du gjør det.

---

## 7. Datamodell (SQLite)

`%LOCALAPPDATA%\NimayVR\data\nimay.db`

| Tabell | Innhold |
|---|---|
| `flights` | Flyturer med fly, flyplass, vær, fase |
| `samples` | Ett sample per sekund: FPS, frametime-proxy, GPU, VRAM, CPU, latenstid |
| `changes` | Hver innstillingsendring: før, etter, begrunnelse, verifisert, beholdt |
| `benchmarks` | Målinger med scenario, innstillinger, metrics og verdikt |
| `profiles` | Profiler med innstillingssett |
| `recommendations` | Genererte anbefalinger |
| `kv` | Intern nøkkel/verdi |

**Merk om presisjon:** `1 % low`, P95 og P99 beregnes fra **1-sekunds samples**,
ikke per frame. Det er merket i alle svar (`metric_note`) og i UI-et. For ekte
frame-time-percentiler kreves ETW/PresentMon-data, som ikke er integrert.

---

## 8. Sikkerhet

- API-et binder kun til `127.0.0.1` og krever token.
- Alle endringer sikkerhetskopieres og logges med aktør, før/etter og verifisering.
- `rollback` skriver gammel verdi tilbake og verifiserer at den står der.
- Appen endrer aldri innstillinger den ikke har en verifisert skriver for.
