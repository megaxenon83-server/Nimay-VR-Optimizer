"""Test av VR-klar-sjekken (preflight).

To lag:
  1. Ren logikk som kan testes deterministisk uten maskinvare.
  2. En levende sjekk mot denne PC-en - den skal ikke feile, men skal vise at
     sjekkene faktisk svarer med data (og den hoppes over hvis PowerShell ikke
     svarer).

Kjor: py -3.12 tools/test_preflight.py
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nimay_vr import preflight as pf                   # noqa: E402
from nimay_vr.store import Store                      # noqa: E402
from nimay_vr.telemetry import Telemetry              # noqa: E402

fails = 0


def check(label: str, cond: bool, detail: str = "") -> None:
    global fails
    ok = "OK  " if cond else "FEIL"
    if not cond:
        fails += 1
    print(f"  [{ok}] {label}" + (f"  ({detail})" if detail else ""))


def main() -> int:
    tmp = Path(tempfile.mkdtemp())
    store = Store(tmp / "test.db")
    tel = Telemetry(store=store)

    print("1. Klassifisering av VRAM-konkurrenter")
    check("strata-poly gjenkjennes", pf.classify_competitor("strata-poly") is not None)
    check("strata-poly.exe gjenkjennes", pf.classify_competitor("strata-poly.exe") is not None)
    check("qemu-system-x86_64 gjenkjennes", pf.classify_competitor("qemu-system-x86_64") is not None)
    check("emulator gjenkjennes", pf.classify_competitor("emulator") is not None)
    check("msedge gjenkjennes IKKE", pf.classify_competitor("msedge") is None)
    check("FlightSimulator2024 gjenkjennes IKKE",
          pf.classify_competitor("FlightSimulator2024") is None)
    check("tomt navn gir None", pf.classify_competitor(None) is None)

    print("2. OpenXR-lag: bare OFXR-lag skal telle")
    layers = [
        r"C:\Program Files\Virtual Desktop Streamer\openxr-oculus-compatibility.json",
        r"C:\Users\x\AppData\Local\ofxr-bridge\RuntimeLayer\v1185\XR_APILAYER_XRFrameBridge_diagnostic.json",
    ]
    hits = pf.layer_present(layers)
    check("finner OFXR-laget", len(hits) == 1, str(hits))
    check("teller ikke VD-laget", all("virtual desktop" not in h.lower() for h in hits))
    check("tom liste gir tomt treff", pf.layer_present([]) == [])
    check("u relevant lag gir tomt treff",
          pf.layer_present([r"C:\x\openxr-oculus-compatibility.json"]) == [])

    print("3. Alder paa OFXR status.json")
    from datetime import datetime, timezone
    now = datetime(2026, 12, 2, 20, 0, 0, tzinfo=timezone.utc).timestamp()
    age = pf.parse_status_age_s("2026-12-02T20:00:00.000Z", now=now)
    check("samme tidspunkt gir 0 s", age == 0, str(age))
    age2 = pf.parse_status_age_s("2026-12-02T19:59:30.000Z", now=now)
    check("30 s gammel", age2 == 30, str(age2))
    check("ugyldig tidsstempel gir None", pf.parse_status_age_s("tull") is None)
    check("tomt tidsstempel gir None", pf.parse_status_age_s(None) is None)

    print("4. Hygiene som ikke er tilgjengelig skal ikke se ut som en feil")
    tel._hygiene = {"msfs_pid": None, "toggles": 0, "last_session": False,
                    "session_started": None, "max_vram_mb": None}
    skipped = pf._check_hygiene(None)
    check("manglende telemetri er ok=True", skipped.ok is True)
    check("manglende telemetri er merket skipped", skipped.data.get("skipped") is True)
    check("manglende telemetri er ikke en blokker", skipped.severity == "info")

    print("5. Hygiene med to VR-okter skal blokkere")
    tel._hygiene = {"msfs_pid": 4242, "toggles": 2, "last_session": True,
                    "session_started": "2026-12-02T17:00:00Z", "max_vram_mb": 14000}
    dirty = pf._check_hygiene(tel.hygiene())
    check("to okter gir ok=False", dirty.ok is False)
    check("to okter er en blokker", dirty.severity == "blocker")

    print("6. VRAM-takhoyde")
    class Gpu:
        vram_total_mb = 16376.0
        vram_used_mb = 16000.0
    low = pf._check_vram(Gpu())
    check("1,4 GB ledig under terskel gir blokk", low.ok is False and low.severity == "blocker")

    class Gpu2:
        vram_total_mb = 16376.0
        vram_used_mb = 8000.0
    high = pf._check_vram(Gpu2())
    check("8 GB ledig er ok", high.ok is True)
    check("NVML som ikke svarer gir advarsel, ikke krasj",
          pf._check_vram(None).severity == "warning")

    print("7. Autostart-database (deaktiverte oppforinger)")
    pf.AUTOSTART_DB = tmp / "autostart-disabled.json"
    pf._save_disabled({"task:Demo": {"kind": "task", "name": "Demo", "previous": "Enabled"}})
    loaded = pf._load_disabled()
    check("lagres og leses tilbake", "task:Demo" in loaded)
    pf._save_disabled({})
    check("tom database leses som tom", pf._load_disabled() == {})

    print("8. Levende sjekk mot denne PC-en")
    # Nullstill hygienetilstanden fra steg 5, slik at den levende sjekken viser
    # maskinens faktiske status og ikke testens egen forurensning.
    tel._hygiene = {"msfs_pid": None, "toggles": 0, "last_session": False,
                    "session_started": None, "max_vram_mb": None}
    live = pf.run(telemetry=tel, require_session=False)
    check("run() returnerer checks", isinstance(live.get("checks"), list) and len(live["checks"]) >= 6)
    ids = [c["id"] for c in live["checks"]]
    for expected in ("ofxr_tray", "ofxr_layer", "vd_connection", "vram_headroom", "ofxr_status"):
        check(f"sjekken '{expected}' finnes", expected in ids)
    check("oppsummering er satt", bool(live.get("summary")), str(live.get("summary")))
    check("ok er en boolsk verdi", isinstance(live.get("ok"), bool))
    print(f"       (status paa denne PC-en: {live['summary']})")

    print("9. require_session legger til sesjonskrav")
    live2 = pf.run(telemetry=tel, require_session=True)
    ids2 = [c["id"] for c in live2["checks"]]
    has_session = any(c["id"] == "ofxr_status" and (c.get("data") or {}).get("session")
                      for c in live2["checks"])
    check("vr_session-sjekk legges til naar det ikke er sesjon",
          ("vr_session" in ids2) or has_session,
          "sesjon aktiv" if has_session else "ingen sesjon")

    print()
    print("Resultat: " + ("ALLE OK" if fails == 0 else f"{fails} FEIL"))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
