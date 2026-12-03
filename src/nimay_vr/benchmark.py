"""Repeterbart benchmark-system.

En benchmark er en tidsavgrenset måling knyttet til en flytur i databasen.
Den lagrer scenario, fly, flyplass, vær, aktive innstillinger og alle målinger.

Prinsipp: en benchmark erklæres ALDRI som bedre bare fordi den viser hoyere
generert FPS. Vi sammenligner native FPS, levert FPS, frametime-persentiler,
forsinkelse, GPU-bruk, VRAM og dropped frames separat, og krever gyldig data.
"""
from __future__ import annotations

from datetime import datetime, timezone

from . import msfs, ofxr
from .settings import SettingsEngine
from .store import Store, compute_stats, now_utc
from .telemetry import Telemetry

SCENARIOS = [
    "Parkert ved gate paa stor flyplass",
    "Taxi og takeoff",
    "Flyging over tett bebygd omraade",
    "Cruise",
    "Innflyging og landing",
    "Krevende vaer",
    "Glasscockpit-tungt fly",
]

MIN_SAMPLES = 20           # under dette er maalingen for kort
MIN_VR_SAMPLES = 20        # antall samples med faktisk levert VR-FPS


class BenchmarkManager:
    def __init__(self, store: Store, telemetry: Telemetry) -> None:
        self.store = store
        self.telemetry = telemetry
        self.active_id: int | None = None
        self.active_name: str | None = None
        self._started: str | None = None

    # -- start/stopp ------------------------------------------------------------
    def start(self, name: str, scenario: str = "", aircraft: str = "", airport: str = "",
              weather: str = "", notes: str = "", force: bool = False) -> dict:
        if self.active_id is not None:
            return {"ok": False, "error": f"Benchmark '{self.active_name}' kjorer allerede (id {self.active_id})"}

        # Oekt-hygiene: en forurenset oekt (VRAM-lekkasje etter VR-vekslinger)
        # gir maalinger som ikke kan sammenlignes. Nekt med mindre force er satt.
        hygiene = self.telemetry.hygiene()
        if not force and not hygiene["ok"]:
            blocking = [i for i in hygiene["issues"] if i["severity"] == "high"]
            return {
                "ok": False,
                "error": "Oekten er ikke ren nok til en sammenlignbar maaling: "
                         + "; ".join(i["title"] for i in blocking),
                "hygiene": hygiene,
                "hint": "Start MSFS paa nytt, eller bruk force=true for aa maale likevel.",
            }

        settings = self._capture_settings()
        fid = self.telemetry.begin_logging(aircraft=aircraft, airport=airport, weather=weather,
                                           phase=scenario)
        bid = self.store.start_benchmark(name, scenario, aircraft, airport, weather, settings)
        self.active_id = bid
        self.active_name = name
        self._started = now_utc()
        return {"ok": True, "benchmark_id": bid, "flight_id": fid, "name": name,
                "started_utc": self._started, "settings_captured": len(settings)}

    def stop(self, notes: str = "") -> dict:
        if self.active_id is None:
            return {"ok": False, "error": "Ingen aktiv benchmark"}
        bid = self.active_id
        fid = self.telemetry.end_logging(notes)
        self.active_id = None
        self.active_name = None

        rows = self.store.samples_for_flight(fid) if fid else []
        stats = compute_stats(rows)
        vr_rows = [r for r in rows if r.get("output_fps") is not None]

        warnings: list[str] = []
        if len(rows) < MIN_SAMPLES:
            warnings.append(f"Bare {len(rows)} samples (minst {MIN_SAMPLES} anbefalt).")
        if len(vr_rows) < MIN_VR_SAMPLES:
            warnings.append(
                "Ingen/for faa maalinger av faktisk levert VR-FPS. "
                "Sjekk at OFXR status.json er aktiv og at en VR-sesjon kjorte."
            )
        if stats.get("native_fps_avg") is None:
            warnings.append("Native FPS ble ikke maalt - OFXR rapporterte ingen app_fps.")

        verdict = "gyldig" if not warnings else "utilstrekkelig"
        self.store.finish_benchmark(bid, stats, flight_id=fid, notes=notes,
                                    verdict=verdict)
        return {
            "ok": not warnings,
            "benchmark_id": bid,
            "flight_id": fid,
            "verdict": verdict,
            "warnings": warnings,
            "metrics": stats,
            "vr_samples": len(vr_rows),
            "total_samples": len(rows),
        }

    # -- resultater -------------------------------------------------------------
    def results(self, limit: int = 50) -> list[dict]:
        return self.store.list_benchmarks(limit)

    def get(self, bench_id: int) -> dict | None:
        return self.store.get_benchmark(bench_id)

    def compare(self, a_id: int, b_id: int) -> dict:
        a = self.store.get_benchmark(a_id)
        b = self.store.get_benchmark(b_id)
        if not a or not b:
            return {"ok": False, "error": "Fant ikke en eller begge benchmarks"}
        ma, mb = a.get("metrics", {}), b.get("metrics", {})

        def pct(key: str) -> float | None:
            va, vb = ma.get(key), mb.get(key)
            if va in (None, 0) or vb is None:
                return None
            return round((vb - va) / abs(va) * 100.0, 2)

        keys = ["native_fps_avg", "output_fps_avg", "native_fps_p1_low", "output_fps_p1_low",
                "latency_avg_ms", "gpu_util_avg", "vram_avg_mb", "cpu_pct_avg",
                "delivery_ratio_avg", "latency_p95_ms"]
        deltas = {k: {"a": ma.get(k), "b": mb.get(k), "pct": pct(k)} for k in keys}
        return {
            "ok": True, "a": {"id": a_id, "name": a["name"], "when": a["started_utc"],
                              "verdict": a.get("verdict")},
            "b": {"id": b_id, "name": b["name"], "when": b["started_utc"],
                  "verdict": b.get("verdict")},
            "deltas": deltas,
            "note": "Sammenligningen viser bade ekte og genererte bilder separat. "
                    "Hoyere output_fps alene er ikke bevis paa bedre opplevelse.",
        }

    # -- innstillinger ----------------------------------------------------------
    def _capture_settings(self) -> dict:
        try:
            engine = SettingsEngine()
            out = {}
            for d in engine.definitions():
                if d.scope == "app":
                    out[d.id] = d.current
            dlss = msfs.dlss_info()
            out["_dlss_sr_version"] = dlss.get("sr_version")
            out["_dlss_fg_version"] = dlss.get("fg_version")
            st = ofxr.read_status()
            out["_ofxr_multiplier_live"] = st.get("multiplier")
            out["_ofxr_build"] = st.get("build")
            sim = msfs.sim_info()
            out["_msfs_build"] = sim.get("steam_build_id")
            out["_msfs_exe"] = sim.get("exe_version")
            # OptiShade/ReShade og Glass Cockpit-variant: to grafikklag som kan
            # lastes samtidig, og som derfor maa staa i maalingen for at en
            # A/B-sammenligning skal vaere etterprovbar.
            try:
                from .paths import detect_sim_root

                root = detect_sim_root()
                if root:
                    out["_optishade_core"] = (root / "winmm.dll").exists()
                    out["_reshade_dll"] = (root / "ReShade64.dll").exists()
                    out["_glass_dxgi"] = (root / "dxgi.dll").exists()
                    out["_glass_addon"] = (root / "glass-cockpit-dlss-fix.addon64").exists()
                    preset = root / "OptiShadeData" / "Presets" / "My look.ini"
                    if preset.exists():
                        text = preset.read_text(encoding="utf-8", errors="replace")
                        active = ""
                        for line in text.splitlines():
                            if line.lower().startswith("techniques="):
                                active = line.split("=", 1)[1].strip()
                        out["_reshade_techniques"] = active
            except Exception:
                pass
            return out
        except Exception:
            return {}
