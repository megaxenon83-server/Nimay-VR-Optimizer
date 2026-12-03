"""Sanntidsmåling for Nimay VR Optimizer.

Kilder:
  NVML              - GPU-bruk, VRAM, temperatur, klokkefrekvens, effekt
  psutil            - CPU (totalt + per kjerne), RAM
  OFXR status.json  - native FPS, levert VR-FPS, multiplikator, Hz, latenstid
  Prosessliste      - om MSFS kjorer

Viktig: Vi skiller eksplisitt mellom
  native_fps  = bilder spillet faktisk rendrer
  output_fps  = bilder headsettet faktisk faar levert
  multiplier  = hvor mange bilder OFXR lager per ekte bilde
Tall som ikke er tilgjengelige er None - aldri oppdiktet.
"""
from __future__ import annotations

import threading
import time
from collections import deque
from datetime import datetime, timezone

import psutil

from . import msfs, ofxr
from .nvml import get_nvml
from .store import Store, now_utc


class Telemetry:
    def __init__(self, store: Store | None = None, interval: float = 1.0,
                 history: int = 900) -> None:
        self.store = store
        self.interval = interval
        self._history: deque[dict] = deque(maxlen=history)
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._logging = False
        self._flight_id: int | None = None
        self._meta: dict = {}
        self._proc = psutil.Process()
        self._nvml = get_nvml()
        self._started_at: str | None = None
        self._sample_count = 0
        # Primer CPU-maaling slik at forste reelle verdi ikke er 0
        psutil.cpu_percent(interval=None, percpu=True)
        self._proc.cpu_percent(interval=None)
        # Oekt-hygiene: teller VR-inn/ut-vekslinger per MSFS-prosess.
        # Erfaringsgrunnlag: gjenntatte vekslinger gir VRAM-lekkasje og hakking.
        self._hygiene = {"msfs_pid": None, "toggles": 0, "last_session": False,
                         "session_started": None, "max_vram_mb": None}

    # -- livssyklus -------------------------------------------------------------
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="nimay-telemetry", daemon=True)
        self._thread.start()
        self._started_at = now_utc()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)
            self._thread = None

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    # -- logging ----------------------------------------------------------------
    def begin_logging(self, aircraft: str = "", airport: str = "", weather: str = "",
                      phase: str = "") -> int:
        if self.store is None:
            raise RuntimeError("Telemetry har ingen Store")
        if self._logging and self._flight_id:
            return self._flight_id
        fid = self.store.start_flight(aircraft, airport, weather, phase)
        self._flight_id = fid
        self._meta = {"aircraft": aircraft, "airport": airport, "weather": weather, "phase": phase}
        self._logging = True
        return fid

    def end_logging(self, notes: str = "") -> int | None:
        if self.store is None or self._flight_id is None:
            self._logging = False
            return None
        fid = self._flight_id
        self.store.end_flight(fid, notes)
        self._logging = False
        self._flight_id = None
        return fid

    @property
    def logging(self) -> bool:
        return self._logging

    @property
    def flight_id(self) -> int | None:
        return self._flight_id

    # -- sampling ---------------------------------------------------------------
    def _run(self) -> None:
        while not self._stop.is_set():
            t0 = time.perf_counter()
            try:
                sample = self._sample()
                with self._lock:
                    self._history.append(sample)
                    self._sample_count += 1
                if self._logging and self.store is not None:
                    self.store.add_sample(sample)
            except Exception:
                pass
            elapsed = time.perf_counter() - t0
            self._stop.wait(max(0.0, self.interval - elapsed))

    def _sample(self) -> dict:
        gpu = self._nvml.sample()
        st = ofxr.read_status()
        cpu_pct = psutil.cpu_percent(interval=None)
        per_core = psutil.cpu_percent(interval=None, percpu=True)
        vm = psutil.virtual_memory()
        app_cpu = self._proc.cpu_percent(interval=None)
        app_mem = self._proc.memory_info().rss / 1024 / 1024
        pid = msfs.sim_process_pid()
        has_session = bool(st.get("session"))
        self._update_hygiene(pid, has_session, gpu.vram_used_mb)
        return {
            "ts_utc": now_utc(),
            "flight_id": self._flight_id,
            "native_fps": st.get("app_fps"),
            "output_fps": st.get("output_fps"),
            "multiplier": st.get("multiplier"),
            "display_hz": st.get("display_hz"),
            "latency_ms": st.get("latency_ms"),
            "delivery_ratio": st.get("delivery_ratio"),
            "generating": st.get("generating"),
            "armed": st.get("armed"),
            "gpu_util": gpu.gpu_util_pct,
            "gpu_temp": gpu.temp_c,
            "gpu_clock": gpu.clock_sm_mhz,
            "gpu_power": gpu.power_w,
            "vram_used_mb": gpu.vram_used_mb,
            "vram_total_mb": gpu.vram_total_mb,
            "cpu_pct": cpu_pct,
            "ram_used_mb": round(vm.used / 1024 / 1024, 1),
            "extra": {
                "cpu_per_core": per_core,
                "msfs_pid": pid,
                "ofxr_build": st.get("build"),
                "ofxr_session": st.get("session"),
                "ofxr_stale": st.get("stale"),
                "app_cpu_pct": app_cpu,
                "app_mem_mb": round(app_mem, 1),
            },
        }

    # -- lesing -----------------------------------------------------------------
    def latest(self) -> dict:
        with self._lock:
            if not self._history:
                return {}
            s = dict(self._history[-1])
        s["ofxr"] = ofxr.read_status()
        return s

    def history(self, limit: int = 300) -> list[dict]:
        with self._lock:
            return list(self._history)[-limit:]

    def series(self, limit: int = 300) -> dict:
        """Kompakt serie for grafer i UI."""
        rows = self.history(limit)
        return {
            "ts": [r["ts_utc"] for r in rows],
            "native_fps": [r["native_fps"] for r in rows],
            "output_fps": [r["output_fps"] for r in rows],
            "gpu_util": [r["gpu_util"] for r in rows],
            "vram_used_mb": [r["vram_used_mb"] for r in rows],
            "latency_ms": [r["latency_ms"] for r in rows],
            "cpu_pct": [r["cpu_pct"] for r in rows],
        }

    def availability(self) -> dict:
        """Hva som faktisk kan males akkurat na - brukes til a unngaa falske data."""
        gpu = self._nvml.sample()
        st = ofxr.read_status()
        return {
            "gpu_nvml": self._nvml.available,
            "gpu_error": self._nvml.error,
            "gpu_name": gpu.name,
            "ofxr_status": st.get("available", False),
            "ofxr_fresh": bool(st.get("available") and not st.get("stale")),
            "ofxr_armed": st.get("armed"),
            "ofxr_multiplier": st.get("multiplier"),
            "vr_session": bool(st.get("session")),
            "vr_runtime": (st.get("session") or {}).get("runtime") if st.get("session") else None,
            "msfs_pid": msfs.sim_process_pid(),
            "telemetry_running": self.running,
            "logging": self._logging,
            "flight_id": self._flight_id,
            "sample_count": self._sample_count,
            "started_utc": self._started_at,
        }

    # -- oekt-hygiene -----------------------------------------------------------
    def _kv(self, key: str, default: str | None = None) -> str | None:
        try:
            return self.store.kv_get(key, default) if self.store else default
        except Exception:
            return default

    def _kv_set(self, key: str, value: str) -> None:
        try:
            if self.store:
                self.store.kv_set(key, value)
        except Exception:
            pass

    def _update_hygiene(self, pid: int | None, has_session: bool, vram_mb: float | None) -> None:
        h = self._hygiene
        if pid != h["msfs_pid"]:
            # Ny simulatorprosess = fersk oekt. Les lagret teller slik at
            # tjenesterestart ikke skjuler tidligere VR-vekslinger.
            h["msfs_pid"] = pid
            h["last_session"] = False
            h["session_started"] = None
            h["max_vram_mb"] = None
            h["toggles"] = int(self._kv(f"vr_toggles:{pid}", "0") or 0) if pid else 0
        if has_session and not h["last_session"]:
            h["toggles"] += 1
            h["session_started"] = now_utc()
            if pid:
                self._kv_set(f"vr_toggles:{pid}", str(h["toggles"]))
                self._kv_set(f"vr_session_started:{pid}", h["session_started"])
        h["last_session"] = has_session
        if vram_mb is not None:
            h["max_vram_mb"] = max(h["max_vram_mb"] or 0, vram_mb)

    def hygiene(self, free_vram_threshold_mb: float = 1500.0) -> dict:
        """Sier om maalingen kan stole paa, eller om oekten er forurenset.

        Bakgrunn (maalt i denne oekten): gjenntatte VR-inn/ut-vekslinger i samme
        MSFS-okt ga VRAM-vekst 12,3 -> 14,5 GB, 0-6 FPS i flere minutter og en
        APPCRASH. Derfor nekter benchmark-start en forurenset oekt.
        """
        gpu = self._nvml.sample()
        h = dict(self._hygiene)
        issues: list[dict] = []
        free = None
        if gpu.vram_total_mb and gpu.vram_used_mb:
            free = round(gpu.vram_total_mb - gpu.vram_used_mb, 1)
            if free < free_vram_threshold_mb:
                issues.append({
                    "code": "LOW_VRAM", "severity": "high",
                    "title": "Lite ledig VRAM",
                    "detail": f"Bare {free:.0f} MB ledig av {gpu.vram_total_mb:.0f} MB.",
                    "fix": "Lukk andre GPU-programmer, eller start MSFS paa nytt.",
                })
        if h["toggles"] >= 2:
            issues.append({
                "code": "VR_REENTRY", "severity": "high",
                "title": "VR er gatt inn flere ganger i samme oekt",
                "detail": f"{h['toggles']} VR-oekter i samme MSFS-prosess. "
                          "Erfaringsmessig gir det VRAM-lekkasje, hakking og lavere FPS.",
                "fix": "Start MSFS paa nytt for sammenlignbare maalinger.",
            })
        if not h["last_session"]:
            issues.append({
                "code": "NO_VR_SESSION", "severity": "medium",
                "title": "Ingen aktiv VR-sesjon",
                "detail": "Ingen leverte VR-bilder kan maales.",
                "fix": "Gaa inn i VR i MSFS.",
            })
        return {
            "ok": not [i for i in issues if i["severity"] == "high"],
            "issues": issues,
            "free_vram_mb": free,
            "max_vram_mb": h["max_vram_mb"],
            "vr_toggles": h["toggles"],
            "msfs_pid": h["msfs_pid"],
            "session_started": h["session_started"],
            "threshold_mb": free_vram_threshold_mb,
        }

    def app_resource_usage(self) -> dict:
        """Programmets eget ressursforbruk - skal vaere lavt."""
        try:
            return {
                "cpu_pct": self._proc.cpu_percent(interval=None),
                "mem_mb": round(self._proc.memory_info().rss / 1024 / 1024, 1),
                "threads": self._proc.num_threads(),
            }
        except Exception:
            return {"cpu_pct": None, "mem_mb": None, "threads": None}


_telemetry: Telemetry | None = None


def get_telemetry(store: Store | None = None) -> Telemetry:
    global _telemetry
    if _telemetry is None:
        _telemetry = Telemetry(store=store)
        _telemetry.start()
    elif store is not None and _telemetry.store is None:
        _telemetry.store = store
    return _telemetry
