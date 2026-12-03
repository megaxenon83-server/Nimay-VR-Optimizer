"""VR-klar: forhaandssjekk for en VR-maaling.

Alle sjekkene her er skrevet fordi de har odelagt en maaling i praksis, ikke fordi
de hores fornuftige ut:

* **OFXR-laget** - etter en PC-omstart var ``ApiLayers\\Implicit`` tom for OFXR.
  Da lastes ikke ``XR_APILAYER_XRFrameBridge_diagnostic.dll``, og MSFS kjorer
  uten frame generation og uten telemetri. Ingenting ser odelagt ut.
* **VRAM-konkurrenter** - en LLM-server tok 9,5 GB VRAM; med MSFS i VR ble det
  142 MB ledig, noe som ga ``Resource usage exceeds GPU memory capacity`` og
  1 % low pa 66 leverte bilder/s i stedet for 87.
* **Virtual Desktop-tilkobling** - uten ``VirtualDesktop.Server`` svarer MSFS
  ``Virtual Reality setup failed - No headset is detected``.
* **VRAM-takhoyde** - under 1500 MB ledig ga dokumentert stutter.
* **Oekt-hygiene** - to VR-inn/utganger i samme MSFS-prosess lekker VRAM
  (12,3 -> 14,5 GB, 0-6 FPS, APPCRASH).

Modulen er ren lesing med mindre ``kill_competitors()`` kalles eksplisitt.
"""
from __future__ import annotations

import json
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

from .paths import LOCAL, OFXR_STATUS

# Prosesser som beviselig har spist VRAM/RAM fra MSFS her pa maskinen.
VRAM_COMPETITORS = [
    ("strata-poly", "PolyStrata LLM-server", 9000),
    ("qemu-system-x86_64", "Android-emulator (qemu)", 800),
    ("qemu-system-x86_64-headless", "Android-emulator (qemu)", 800),
    ("emulator", "Android-emulator", 100),
]

OPENXR_LAYER_KEYS = [
    r"HKLM\SOFTWARE\Khronos\OpenXR\1\ApiLayers\Implicit",
    r"HKCU\SOFTWARE\Khronos\OpenXR\1\ApiLayers\Implicit",
]


@dataclass
class Check:
    """En enkelt forhaandssjekk."""

    id: str
    severity: str            # blocker | warning | info
    title: str
    detail: str
    fix: str = ""
    ok: bool = True
    data: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "id": self.id, "severity": self.severity, "title": self.title,
            "detail": self.detail, "fix": self.fix, "ok": self.ok, "data": self.data,
        }


# ---------------------------------------------------------------------------------
# Hjelpere (testbare uten maskinvare)
# ---------------------------------------------------------------------------------
def _ps_json(script: str, timeout: float = 20.0) -> list | dict | None:
    """Kjorer PowerShell og tolker JSON-utskriften. None ved feil."""
    exe = "powershell.exe"
    for cand in (r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe", "pwsh.exe"):
        if Path(cand).exists() or cand == "pwsh.exe":
            exe = cand
            break
    try:
        out = subprocess.run(
            [exe, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-Command", script],
            capture_output=True, text=True, timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        text = (out.stdout or "").strip()
        if not text:
            return None
        return json.loads(text)
    except Exception:
        return None


def classify_competitor(process_name: str | None) -> tuple[str, str, int] | None:
    """Returnerer (navn, beskrivelse, antatt MB) hvis prosessen er en kjent tyv."""
    if not process_name:
        return None
    name = process_name.lower()
    if not name.endswith(".exe"):
        name += ".exe"
    for proc, desc, mb in VRAM_COMPETITORS:
        if name == proc.lower() or name == (proc.lower() + ".exe"):
            return (proc, desc, mb)
    return None


def layer_present(registered_paths: list[str], marker: str = "FrameBridge") -> list[str]:
    """Filtrerer registrerte OpenXR-lagstier paa et merke (case-insensitive)."""
    marker = marker.lower()
    return [p for p in registered_paths if marker in str(p).lower() or "ofxrbridge" in str(p).lower()]


def parse_status_age_s(updated_iso: str | None, now: float | None = None) -> float | None:
    """Alder paa status.json i sekunder. None hvis tidspunktet ikke kan leses."""
    if not updated_iso:
        return None
    from datetime import datetime, timezone

    try:
        text = str(updated_iso).replace("Z", "+00:00")
        stamp = datetime.fromisoformat(text)
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        now = now if now is not None else time.time()
        return round(now - stamp.timestamp(), 1)
    except Exception:
        return None


# ---------------------------------------------------------------------------------
# Selve sjekkene
# ---------------------------------------------------------------------------------
def _check_processes() -> tuple[Check, list[dict]]:
    script = (
        "Get-Process | Where-Object { $_.Name -match 'strata-poly|qemu-system|emulator' } | "
        "Select-Object Name, Id, @{n='ram_mb';e={[int]($_.WorkingSet64/1MB)}} | ConvertTo-Json -Compress"
    )
    raw = _ps_json(script)
    rows: list[dict] = []
    if isinstance(raw, dict):
        rows = [raw]
    elif isinstance(raw, list):
        rows = raw
    found = []
    for r in rows:
        info = classify_competitor(r.get("Name"))
        if info:
            found.append({
                "name": info[0], "label": info[1], "pid": r.get("Id"),
                "ram_mb": r.get("ram_mb"), "expected_vram_mb": info[2],
            })
    if found:
        names = ", ".join(f"{f['name']} (pid {f['pid']}, ~{f['expected_vram_mb']} MB VRAM)" for f in found)
        try:
            autostart = [a for a in detect_competitor_autostart() if not a.get("disabled_by_app")]
        except Exception:
            autostart = []
        extra = ""
        if autostart:
            extra = (" De starter automatisk igjen: "
                     + ", ".join(f"{a['name']} ({a['kind']})" for a in autostart)
                     + ". Deaktiver autostarten for at de skal holde seg borte.")
        return (
            Check(
                id="vram_competitors", severity="blocker",
                title="VRAM-konkurrenter kjorer",
                detail=f"Disse tar skjermkortminne fra MSFS: {names}.{extra}",
                fix="Stopp dem for maalingen (knappen 'Frigjor VRAM', eller vr-klar.ps1).",
                ok=False, data={"processes": found, "autostart": autostart},
            ),
            found,
        )
    return (
        Check(id="vram_competitors", severity="info", title="Ingen kjente VRAM-konkurrenter",
              detail="Fant ingen av de kjente prosessene som har spist VRAM tidligere.", ok=True),
        [],
    )


def _check_ofxr_layer() -> Check:
    script = (
        "$paths = @(); "
        "foreach ($k in @("
        "'HKLM:\\SOFTWARE\\Khronos\\OpenXR\\1\\ApiLayers\\Implicit',"
        "'HKCU:\\SOFTWARE\\Khronos\\OpenXR\\1\\ApiLayers\\Implicit')) { "
        "  if (Test-Path $k) { $item = Get-Item $k; "
        "    foreach ($n in $item.Property) { $paths += [string]$n } } }; "
        "$paths | ConvertTo-Json -Compress"
    )
    raw = _ps_json(script)
    paths: list[str] = []
    if isinstance(raw, str):
        paths = [raw]
    elif isinstance(raw, list):
        paths = [str(p) for p in raw]
    hits = layer_present(paths)
    if hits:
        return Check(
            id="ofxr_layer", severity="info", title="OFXR-laget er registrert",
            detail=f"{len(hits)} OpenXR-lag peker paa OFXR Bridge.",
            ok=True, data={"layers": hits, "all_layers": paths},
        )
    return Check(
        id="ofxr_layer", severity="blocker", title="OFXR-laget er ikke registrert",
        detail="Uten registrert OpenXR-lag lastes ikke XR_APILAYER_XRFrameBridge_Diagnostic.dll. "
               "Da far du verken 3x frame generation eller telemetri - uten feilmelding.",
        fix="Start OFXR Bridge (OFXRBridgeTray.exe). Laget registreres automatisk.",
        ok=False, data={"all_layers": paths},
    )


def _check_ofxr_tray() -> Check:
    script = (
        "Get-Process -Name OFXRBridgeTray -ErrorAction SilentlyContinue | "
        "Select-Object Id | ConvertTo-Json -Compress"
    )
    raw = _ps_json(script)
    procs: list[dict] = []
    if isinstance(raw, dict):
        procs = [raw]
    elif isinstance(raw, list):
        procs = [p for p in raw if isinstance(p, dict)]
    if procs:
        return Check(id="ofxr_tray", severity="info", title="OFXR Bridge kjorer",
                     detail=f"{len(procs)} tray-prosess(er) aktiv.", ok=True,
                     data={"pids": [p.get("Id") for p in procs]})
    return Check(
        id="ofxr_tray", severity="blocker", title="OFXR Bridge kjorer ikke",
        detail="OFXR maa kjore for frame generation, og maa ha registrert OpenXR-laget for VR starter.",
        fix="Start OFXR Bridge (snarvei i Start-menyen eller Startup).",
        ok=False,
    )


def _check_status_json(max_age_s: float = 10.0) -> Check:
    if not Path(OFXR_STATUS).exists():
        return Check(
            id="ofxr_status", severity="warning", title="Ingen OFXR-telemetri",
            detail=f"{OFXR_STATUS} finnes ikke. Levert VR-FPS kan ikke maales.",
            fix="Start OFXR Bridge og gaa inn i VR.", ok=False,
        )
    try:
        data = json.loads(Path(OFXR_STATUS).read_text(encoding="utf-8"))
    except Exception:
        return Check(id="ofxr_status", severity="warning", title="OFXR-status uleselig",
                     detail="Filen finnes, men kunne ikke tolkes.", ok=False)
    age = parse_status_age_s(data.get("updated"))
    fresh = age is not None and age <= max_age_s
    session = data.get("session") or None
    ok = fresh
    check = Check(
        id="ofxr_status", severity="info" if ok else "warning",
        title="OFXR-telemetri er fersk" if ok else "OFXR-telemetri er utdatert",
        detail=(f"Oppdatert {age:.0f} s siden." if age is not None else "Tidsstempel kunne ikke leses.")
               + (f" Sesjon: {session.get('process')} ({session.get('runtime')})." if session else " Ingen sesjon."),
        fix="" if ok else "Start OFXR Bridge; status.json skal oppdateres hvert sekund.",
        ok=ok,
        data={"age_s": age, "multiplier": data.get("multiplier"),
              "app_fps": data.get("app_fps"), "output_fps": data.get("output_fps"),
              "display_hz": data.get("display_hz"), "session": session},
    )
    return check


def _check_vd() -> Check:
    script = (
        "$s = Get-Process -Name VirtualDesktop.Server -ErrorAction SilentlyContinue; "
        "$t = Get-Process -Name VirtualDesktop.Streamer -ErrorAction SilentlyContinue; "
        "[pscustomobject]@{ server = [bool]$s; streamer = [bool]$t } | ConvertTo-Json -Compress"
    )
    raw = _ps_json(script) or {}
    server = bool(raw.get("server")) if isinstance(raw, dict) else False
    streamer = bool(raw.get("streamer")) if isinstance(raw, dict) else False
    if server:
        return Check(id="vd_connection", severity="info", title="Virtual Desktop har headset",
                     detail="VirtualDesktop.Server kjorer, altsaa er et headset tilkoblet.",
                     ok=True, data={"server": True, "streamer": streamer})
    return Check(
        id="vd_connection", severity="blocker", title="Headsettet er ikke tilkoblet",
        detail="VirtualDesktop.Server kjorer ikke. MSFS vil svare «Virtual Reality setup failed - "
               "No headset is detected»." if streamer else "Virtual Desktop Streamer kjorer ikke i det hele tatt.",
        fix="Ta paa headsettet, start Virtual Desktop og koble til denne PC-en.",
        ok=False, data={"server": False, "streamer": streamer},
    )


def _check_vram(nvml_sample) -> Check:
    if not nvml_sample or not nvml_sample.vram_total_mb or nvml_sample.vram_used_mb is None:
        return Check(id="vram_headroom", severity="warning", title="VRAM ukjent",
                     detail="NVML svarte ikke, kan ikke beregne ledig VRAM.", ok=False)
    free = nvml_sample.vram_total_mb - nvml_sample.vram_used_mb
    ok = free >= 1500
    return Check(
        id="vram_headroom", severity="info" if ok else "blocker",
        title="Nok ledig VRAM" if ok else "Lite ledig VRAM",
        detail=f"{free:.0f} MB ledig av {nvml_sample.vram_total_mb:.0f} MB "
               f"(terskel 1500 MB).",
        fix="" if ok else "Stopp andre GPU-programmer eller start MSFS paa nytt.",
        ok=ok,
        data={"free_mb": round(free), "used_mb": round(nvml_sample.vram_used_mb),
              "total_mb": round(nvml_sample.vram_total_mb)},
    )


def _check_hygiene(hygiene: dict | None) -> Check:
    if not hygiene:
        # Kalles fra CLI uten tjeneste: vi KAN ikke vite om oekten er ren.
        # Da sier vi det, i stedet for aa gjette at den er det.
        return Check(
            id="session_hygiene", severity="info", title="Oekt-hygiene ikke sjekket",
            detail="Tjenesten kjorer ikke, saa VR-vekslinger og VRAM-topp er ukjent.",
            fix="Start Nimay VR Optimizer (eller bruk --port mot en kjorende tjeneste).",
            ok=True, data={"skipped": True},
        )
    issues = hygiene.get("issues") or []
    high = [i for i in issues if i.get("severity") == "high"]
    toggles = hygiene.get("vr_toggles")
    if high:
        return Check(
            id="session_hygiene", severity="blocker", title="Oekten er forurenset",
            detail="; ".join(i.get("title", "") for i in high) + ".",
            fix="Start MSFS paa nytt for sammenlignbare maalinger.",
            ok=False, data={"issues": issues, "vr_toggles": toggles},
        )
    return Check(
        id="session_hygiene", severity="info", title="Oekten er ren",
        detail=f"{toggles} VR-inn/utgang(er) i denne MSFS-prosessen."
               + ("" if toggles == 1 else " (0 = ikke i VR ennaa)"),
        ok=True, data={"issues": issues, "vr_toggles": toggles},
    )


# ---------------------------------------------------------------------------------
# Offentlig API
# ---------------------------------------------------------------------------------
def run(telemetry=None, nvml=None, require_session: bool = False) -> dict:
    """Kjorer alle sjekkene og returnerer en samlet vurdering.

    ``require_session=True`` brukes naar man skal MAALE: da er «ingen VR-sesjon»
    en blokkering. Ved oppstart av appen er det bare informasjon.
    """
    checks: list[Check] = []

    proc_check, _ = _check_processes()
    checks.append(proc_check)
    checks.append(_check_ofxr_tray())
    checks.append(_check_ofxr_layer())
    checks.append(_check_vd())

    sample = None
    hygiene = None
    if nvml is None or telemetry is None:
        from .nvml import get_nvml

        nvml = nvml or get_nvml()
    try:
        sample = nvml.sample()
    except Exception:
        sample = None
    checks.append(_check_vram(sample))
    checks.append(_check_status_json())

    if telemetry is not None:
        try:
            hygiene = telemetry.hygiene()
        except Exception:
            hygiene = None
    checks.append(_check_hygiene(hygiene))

    if require_session:
        active = bool((_check_status_json().data or {}).get("session"))
        if not active:
            checks.append(Check(
                id="vr_session", severity="blocker", title="Ingen aktiv VR-sesjon",
                detail="Det finnes ingen leverte VR-bilder aa maale.",
                fix="Gaa inn i VR i MSFS (Ctrl+Tab).", ok=False,
            ))

    blockers = [c for c in checks if not c.ok and c.severity == "blocker"]
    warnings = [c for c in checks if not c.ok and c.severity == "warning"]
    return {
        "ok": not blockers,
        "ready_to_measure": not blockers and not warnings and all(c.ok for c in checks),
        "require_session": require_session,
        "blockers": [c.to_dict() for c in blockers],
        "warnings": [c.to_dict() for c in warnings],
        "checks": [c.to_dict() for c in checks],
        "summary": ("Klar for VR-maaling" if not blockers and not warnings
                    else ("Klar, men med forbehold" if not blockers else "Ikke klar")),
    }


def kill_competitors(wait_s: float = 6.0) -> dict:
    """Stopper kjente VRAM-konkurrenter og venter til de faktisk er borte.

    Viktig: uten aa vente rekker man aa ta et "etter"-bilde mens prosessen
    fortsatt lever - det ble gjort feil under utviklingen, og ga en rapport som
    sa at problemet var der selv etter at det var lost.
    """
    script = (
        "$stopped = @(); "
        "Get-Process | Where-Object { $_.Name -match 'strata-poly|qemu-system|^emulator$' } | "
        "ForEach-Object { $stopped += [pscustomobject]@{ name = $_.Name; pid = $_.Id }; "
        "  Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue }; "
        "$stopped | ConvertTo-Json -Compress"
    )
    raw = _ps_json(script)
    rows: list[dict] = []
    if isinstance(raw, dict):
        rows = [raw]
    elif isinstance(raw, list):
        rows = [r for r in raw if isinstance(r, dict)]

    deadline = time.time() + wait_s
    remaining: list[dict] = []
    while time.time() < deadline:
        still = _ps_json(
            "Get-Process | Where-Object { $_.Name -match 'strata-poly|qemu-system|^emulator$' } | "
            "Select-Object Name, Id | ConvertTo-Json -Compress")
        if isinstance(still, dict):
            still = [still]
        remaining = [r for r in (still or []) if isinstance(r, dict)]
        if not remaining:
            break
        time.sleep(0.4)
    return {"ok": not remaining, "stopped": rows, "count": len(rows),
            "remaining": remaining}


def tray_path() -> Path | None:
    """Sti til OFXR Bridge-tray hvis den er installert."""
    for cand in (
        LOCAL / "Programs" / "NimayVR" / "ofxr-bridge" / "OFXRBridgeTray.exe",
        LOCAL / "Programs" / "ofxr-bridge" / "OFXRBridgeTray.exe",
    ):
        if cand.exists():
            return cand
    return None


# ---------------------------------------------------------------------------------
# Autostart som starter VRAM-konkurrenter
# ---------------------------------------------------------------------------------
# Bevis (2026-12-02): PolyStrata-LLM-serveren startet fra HKCU\...\Run og tok
# 9,5 GB VRAM; Android-emulatoren startet fra en planlagt oppgave og tok ~0,8 GB
# VRAM + 4,8 GB RAM. Begge kom tilbake etter at de ble stoppet manuelt, saa det er
# autostarten - ikke prosessen - som maa haandteres.
# Merk: oppgaven \NimayMusic2-Emulator byttet handling fra emulator.exe direkte
# til en .cmd-wrapper i lopet av kvelden, derfor matcher vi baade navn og
# kommandolinje, ikke bare exe-stien.
AUTOSTART_PATTERNS = ["strata-poly", "inkling", "polystrata", "emulator",
                      "qemu-system", "nimayapi"]

AUTOSTART_DB = LOCAL / "data" / "autostart-disabled.json"


def _load_disabled() -> dict:
    try:
        return json.loads(AUTOSTART_DB.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_disabled(data: dict) -> None:
    AUTOSTART_DB.parent.mkdir(parents=True, exist_ok=True)
    AUTOSTART_DB.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")


def detect_competitor_autostart() -> list[dict]:
    """Finner planlagte oppgaver og Run-oppforinger som starter kjente VRAM-tyver."""
    matches = "|".join(AUTOSTART_PATTERNS)
    script = (
        f"$pat = '{matches}'; $out = @(); "
        "Get-ScheduledTask -ErrorAction SilentlyContinue | ForEach-Object { "
        "  $t = $_; "
        "  foreach ($a in $t.Actions) { "
        "    $line = ([string]$a.Execute + ' ' + [string]$a.Arguments); "
        "    if ($line -match $pat -or [string]$t.TaskName -match $pat) { $out += [pscustomobject]@{ "
        "      kind='task'; name=$t.TaskName; path=$t.TaskPath; state=[string]$t.State; "
        "      command=$line.Trim() }; break } } }; "
        "$run = Get-ItemProperty 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Run' -ErrorAction SilentlyContinue; "
        "if ($run) { foreach ($p in $run.PSObject.Properties) { "
        "  if ($p.Name -notmatch '^PS' -and (([string]$p.Value) -match $pat -or [string]$p.Name -match $pat)) { $out += [pscustomobject]@{ "
        "    kind='run'; name=$p.Name; path='HKCU\\Run'; state='Enabled'; "
        "    command=[string]$p.Value } } } }; "
        "$out | ConvertTo-Json -Compress"
    )
    raw = _ps_json(script)
    rows: list[dict] = []
    if isinstance(raw, dict):
        rows = [raw]
    elif isinstance(raw, list):
        rows = [r for r in raw if isinstance(r, dict)]
    disabled = _load_disabled()
    for row in rows:
        key = f"{row.get('kind')}:{row.get('name')}"
        row["disabled_by_app"] = key in disabled
    return rows


def disable_autostart(name: str, kind: str) -> dict:
    """Deaktiverer én autostart-oppforing og lagrer verdien for gjenoppretting."""
    name_sql = str(name).replace("'", "''")
    if kind == "task":
        # Disable-ScheduledTask stopper ikke en instans som allerede kjorer, saa
        # vi stopper den ogsaa. Ellers ser det ut som om deaktiveringen ikke virket.
        script = (
            f"$t = Get-ScheduledTask -TaskName '{name_sql}' -ErrorAction SilentlyContinue; "
            "if (-not $t) { [pscustomobject]@{ ok=$false; error='oppgaven finnes ikke' } | ConvertTo-Json -Compress; exit }; "
            "$prev = if ([string]$t.State -eq 'Disabled') { 'Disabled' } else { 'Enabled' }; "
            f"Disable-ScheduledTask -TaskName '{name_sql}' | Out-Null; "
            f"if ([string]$t.State -eq 'Running') {{ Stop-ScheduledTask -TaskName '{name_sql}' -ErrorAction SilentlyContinue }}; "
            "Start-Sleep -Milliseconds 400; "
            f"$t2 = Get-ScheduledTask -TaskName '{name_sql}'; "
            "[pscustomobject]@{ ok=$true; previous=$prev; now=[string]$t2.State } | ConvertTo-Json -Compress"
        )
    elif kind == "run":
        script = (
            "$p = 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Run'; "
            f"$v = (Get-ItemProperty $p -Name '{name_sql}' -ErrorAction SilentlyContinue).'{name_sql}'; "
            "if (-not $v) { [pscustomobject]@{ ok=$false; error='verdien finnes ikke' } | ConvertTo-Json -Compress; exit }; "
            f"Remove-ItemProperty -Path $p -Name '{name_sql}' -Force; "
            "[pscustomobject]@{ ok=$true; previous=$v; now='fjernet' } | ConvertTo-Json -Compress"
        )
    else:
        return {"ok": False, "error": f"ukjent type: {kind}"}

    raw = _ps_json(script)
    result = raw if isinstance(raw, dict) else {"ok": False, "error": "PowerShell svarte ikke"}
    if result.get("ok"):
        # Task-state kan vaere Running/Ready/Disabled; for gjenoppretting er det
        # bare Enabled vs Disabled som betyr noe.
        prev = str(result.get("previous") or "")
        if kind == "task" and prev.lower() != "disabled":
            result["previous"] = "Enabled"
        disabled = _load_disabled()
        disabled[f"{kind}:{name}"] = {"kind": kind, "name": name,
                                      "previous": result.get("previous")}
        _save_disabled(disabled)
        result["stored"] = str(AUTOSTART_DB)
        result["effective"] = str(result.get("now", "")).lower() in ("disabled", "fjernet")
    return result


def restore_autostart(name: str, kind: str) -> dict:
    """Setter en autostart-oppforing tilbake slik den var."""
    disabled = _load_disabled()
    key = f"{kind}:{name}"
    if key not in disabled:
        return {"ok": False, "error": "ingen lagret tilstand for denne oppforingen"}
    name_sql = str(name).replace("'", "''")
    if kind == "task":
        script = (f"Enable-ScheduledTask -TaskName '{name_sql}' | Out-Null; "
                  "[pscustomobject]@{ ok=$true } | ConvertTo-Json -Compress")
    else:
        value = str((disabled[key].get("previous") or "")).replace("'", "''")
        script = (
            "$p = 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Run'; "
            f"Set-ItemProperty -Path $p -Name '{name_sql}' -Value '{value}'; "
            "[pscustomobject]@{ ok=$true } | ConvertTo-Json -Compress"
        )
    raw = _ps_json(script)
    result = raw if isinstance(raw, dict) else {"ok": False, "error": "PowerShell svarte ikke"}
    if result.get("ok"):
        disabled.pop(key, None)
        _save_disabled(disabled)
    return result


def start_ofxr_tray() -> dict:
    """Starter OFXR Bridge-tray slik at OpenXR-laget blir registrert."""
    path = tray_path()
    if not path:
        return {"ok": False, "error": "OFXRBridgeTray.exe er ikke installert"}
    try:
        subprocess.Popen([str(path)], cwd=str(path.parent),
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        for _ in range(20):
            time.sleep(0.3)
            check = run()
            if any(c["id"] == "ofxr_tray" and c["ok"] for c in check["checks"]):
                return {"ok": True, "path": str(path), "checks": check["checks"]}
        return {"ok": True, "path": str(path), "note": "startet, men ikke bekreftet ennaa"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
