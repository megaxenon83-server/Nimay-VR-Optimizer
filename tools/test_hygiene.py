"""Deterministisk test av oekt-hygiene og benchmark-nekting.

Kjor: py -3.12 tools/test_hygiene.py
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nimay_vr.benchmark import BenchmarkManager        # noqa: E402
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

    print("1. Forurenset oekt: 3 VR-inn/ut-vekslinger i samme MSFS-prosess")
    tel._hygiene = {"msfs_pid": 4242, "toggles": 3, "last_session": True,
                    "session_started": "2026-12-02T17:00:00Z", "max_vram_mb": 14500}
    h = tel.hygiene()
    codes = [i["code"] for i in h["issues"]]
    check("hygiene.ok er False", h["ok"] is False)
    check("VR_REENTRY rapporteres", "VR_REENTRY" in codes, str(codes))
    check("antall vekslinger er 3", h["vr_toggles"] == 3)

    bm = BenchmarkManager(store, tel)
    res = bm.start("Test forurenset")
    check("benchmark nektes", res.get("ok") is False)
    check("nekten forklarer hvorfor", "ren nok" in (res.get("error") or ""), res.get("error", ""))
    check("hygiene folger med svaret", "hygiene" in res)

    print("2. Samme oekt med force=true skal slippe gjennom")
    res2 = bm.start("Test tvang", force=True)
    check("benchmark starter med force", res2.get("ok") is True, str(res2.get("error", "")))
    if res2.get("ok"):
        bm.stop("test")

    print("3. Ren oekt: 1 sesjon, nok ledig VRAM")
    tel._hygiene = {"msfs_pid": 4243, "toggles": 1, "last_session": True,
                    "session_started": "2026-12-02T17:00:00Z", "max_vram_mb": 12000}
    h2 = tel.hygiene()
    check("hygiene ok", h2["ok"] is True, str([i["code"] for i in h2["issues"]]))
    res3 = bm.start("Test ren")
    check("benchmark starter", res3.get("ok") is True, str(res3.get("error", "")))
    if res3.get("ok"):
        r = bm.stop("test")
        check("stop gir metrics", "metrics" in r)

    print("4. Ingen VR-sesjon")
    tel._hygiene = {"msfs_pid": 4244, "toggles": 0, "last_session": False,
                    "session_started": None, "max_vram_mb": None}
    h3 = tel.hygiene()
    check("NO_VR_SESSION rapporteres", "NO_VR_SESSION" in [i["code"] for i in h3["issues"]])

    print()
    print(f"Resultat: {'ALLE OK' if fails == 0 else str(fails) + ' FEIL'}")
    return 0 if fails == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
