"""SQLite-lager for Nimay VR Optimizer.

Tabeller: flights, samples, changes, benchmarks, profiles, recommendations, kv.
All skriving gar gjennom én las fordi telemetritraden og API-et deler tilkobling.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

from .paths import DB_PATH, ensure_dirs

SCHEMA = """
CREATE TABLE IF NOT EXISTS flights (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_utc TEXT NOT NULL,
    ended_utc TEXT,
    aircraft TEXT, airport TEXT, weather TEXT, phase TEXT, notes TEXT
);
CREATE TABLE IF NOT EXISTS samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    flight_id INTEGER,
    ts_utc TEXT NOT NULL,
    native_fps REAL, output_fps REAL, multiplier INTEGER, display_hz REAL,
    latency_ms REAL, delivery_ratio REAL,
    gpu_util REAL, gpu_temp REAL, gpu_clock REAL, gpu_power REAL,
    vram_used_mb REAL, vram_total_mb REAL,
    cpu_pct REAL, ram_used_mb REAL, extra TEXT
);
CREATE INDEX IF NOT EXISTS ix_samples_flight ON samples(flight_id);
CREATE TABLE IF NOT EXISTS changes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc TEXT NOT NULL, actor TEXT, target TEXT, setting TEXT,
    old_value TEXT, new_value TEXT, reason TEXT,
    verified INTEGER, backup_path TEXT, kept INTEGER,
    before_benchmark INTEGER, after_benchmark INTEGER
);
CREATE TABLE IF NOT EXISTS benchmarks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL, started_utc TEXT, ended_utc TEXT,
    scenario TEXT, aircraft TEXT, airport TEXT, weather TEXT,
    settings_json TEXT, metrics_json TEXT, notes TEXT, verdict TEXT, flight_id INTEGER
);
CREATE TABLE IF NOT EXISTS profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL, created_utc TEXT, source TEXT,
    description TEXT, settings_json TEXT, builtin INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS recommendations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc TEXT NOT NULL, severity TEXT, setting TEXT,
    current_value TEXT, suggested_value TEXT, rationale TEXT, expected TEXT,
    verify TEXT, applied INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT);
"""


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Store:
    def __init__(self, path: Path | None = None) -> None:
        ensure_dirs()
        self.path = Path(path or DB_PATH)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.executescript(SCHEMA)
            self._conn.commit()
        self._seed_builtin_profiles()

    # -- generisk --------------------------------------------------------------
    def _exec(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        with self._lock:
            cur = self._conn.execute(sql, params)
            self._conn.commit()
            return cur

    def _all(self, sql: str, params: tuple = ()) -> list[dict]:
        with self._lock:
            cur = self._conn.execute(sql, params)
            return [dict(r) for r in cur.fetchall()]

    def _one(self, sql: str, params: tuple = ()) -> dict | None:
        rows = self._all(sql, params)
        return rows[0] if rows else None

    # -- kv ---------------------------------------------------------------------
    def kv_set(self, key: str, value: str) -> None:
        self._exec("INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                   (key, value))

    def kv_get(self, key: str, default: str | None = None) -> str | None:
        row = self._one("SELECT value FROM kv WHERE key=?", (key,))
        return row["value"] if row else default

    # -- flights ----------------------------------------------------------------
    def start_flight(self, aircraft: str = "", airport: str = "", weather: str = "", phase: str = "") -> int:
        cur = self._exec(
            "INSERT INTO flights(started_utc, aircraft, airport, weather, phase) VALUES(?,?,?,?,?)",
            (now_utc(), aircraft, airport, weather, phase))
        return int(cur.lastrowid)

    def end_flight(self, flight_id: int, notes: str = "") -> None:
        self._exec("UPDATE flights SET ended_utc=?, notes=? WHERE id=?", (now_utc(), notes, flight_id))

    def list_flights(self, limit: int = 100) -> list[dict]:
        return self._all("SELECT * FROM flights ORDER BY id DESC LIMIT ?", (limit,))

    # -- samples ----------------------------------------------------------------
    def add_sample(self, s: dict) -> None:
        self._exec(
            """INSERT INTO samples(flight_id, ts_utc, native_fps, output_fps, multiplier, display_hz,
                   latency_ms, delivery_ratio, gpu_util, gpu_temp, gpu_clock, gpu_power,
                   vram_used_mb, vram_total_mb, cpu_pct, ram_used_mb, extra)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (s.get("flight_id"), s.get("ts_utc") or now_utc(), s.get("native_fps"), s.get("output_fps"),
             s.get("multiplier"), s.get("display_hz"), s.get("latency_ms"), s.get("delivery_ratio"),
             s.get("gpu_util"), s.get("gpu_temp"), s.get("gpu_clock"), s.get("gpu_power"),
             s.get("vram_used_mb"), s.get("vram_total_mb"), s.get("cpu_pct"), s.get("ram_used_mb"),
             json.dumps(s.get("extra") or {})))

    def samples_for_flight(self, flight_id: int) -> list[dict]:
        return self._all("SELECT * FROM samples WHERE flight_id=? ORDER BY id", (flight_id,))

    def recent_samples(self, limit: int = 300) -> list[dict]:
        rows = self._all("SELECT * FROM samples ORDER BY id DESC LIMIT ?", (limit,))
        return list(reversed(rows))

    # -- changes ----------------------------------------------------------------
    def record_change(self, actor: str, target: str, setting: str, old: str | None, new: str | None,
                      reason: str, verified: bool, backup_path: str | None = None,
                      kept: bool | None = None) -> int:
        cur = self._exec(
            """INSERT INTO changes(ts_utc, actor, target, setting, old_value, new_value, reason,
                   verified, backup_path, kept) VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (now_utc(), actor, target, setting, old, new, reason, int(bool(verified)), backup_path,
             None if kept is None else int(bool(kept))))
        return int(cur.lastrowid)

    def set_change_kept(self, change_id: int, kept: bool) -> None:
        self._exec("UPDATE changes SET kept=? WHERE id=?", (int(bool(kept)), change_id))

    def list_changes(self, limit: int = 200) -> list[dict]:
        return self._all("SELECT * FROM changes ORDER BY id DESC LIMIT ?", (limit,))

    def last_change(self) -> dict | None:
        return self._one("SELECT * FROM changes ORDER BY id DESC LIMIT 1")

    # -- benchmarks -------------------------------------------------------------
    def start_benchmark(self, name: str, scenario: str = "", aircraft: str = "", airport: str = "",
                        weather: str = "", settings: dict | None = None) -> int:
        cur = self._exec(
            """INSERT INTO benchmarks(name, started_utc, scenario, aircraft, airport, weather, settings_json)
               VALUES(?,?,?,?,?,?,?)""",
            (name, now_utc(), scenario, aircraft, airport, weather,
             json.dumps(settings or {}, ensure_ascii=False)))
        return int(cur.lastrowid)

    def finish_benchmark(self, bench_id: int, metrics: dict, flight_id: int | None = None,
                         notes: str = "", verdict: str | None = None) -> None:
        self._exec(
            """UPDATE benchmarks SET ended_utc=?, metrics_json=?, flight_id=?, notes=?, verdict=? WHERE id=?""",
            (now_utc(), json.dumps(metrics, ensure_ascii=False), flight_id, notes, verdict, bench_id))

    def list_benchmarks(self, limit: int = 100) -> list[dict]:
        rows = self._all("SELECT * FROM benchmarks ORDER BY id DESC LIMIT ?", (limit,))
        for r in rows:
            for k in ("settings_json", "metrics_json"):
                try:
                    r[k.replace("_json", "")] = json.loads(r[k]) if r[k] else {}
                except Exception:
                    r[k.replace("_json", "")] = {}
        return rows

    def get_benchmark(self, bench_id: int) -> dict | None:
        row = self._one("SELECT * FROM benchmarks WHERE id=?", (bench_id,))
        if row:
            for k in ("settings_json", "metrics_json"):
                try:
                    row[k.replace("_json", "")] = json.loads(row[k]) if row[k] else {}
                except Exception:
                    row[k.replace("_json", "")] = {}
        return row

    # -- profiles ---------------------------------------------------------------
    def save_profile(self, name: str, settings: dict, description: str = "",
                     source: str = "user", builtin: bool = False) -> None:
        self._exec(
            """INSERT INTO profiles(name, created_utc, source, description, settings_json, builtin)
               VALUES(?,?,?,?,?,?)
               ON CONFLICT(name) DO UPDATE SET settings_json=excluded.settings_json,
                   description=excluded.description, created_utc=excluded.created_utc, source=excluded.source""",
            (name, now_utc(), source, description, json.dumps(settings, ensure_ascii=False), int(builtin)))

    def list_profiles(self) -> list[dict]:
        rows = self._all("SELECT * FROM profiles ORDER BY builtin DESC, name")
        for r in rows:
            try:
                r["settings"] = json.loads(r.pop("settings_json") or "{}")
            except Exception:
                r["settings"] = {}
        return rows

    def get_profile(self, name: str) -> dict | None:
        row = self._one("SELECT * FROM profiles WHERE name=?", (name,))
        if row:
            row["settings"] = json.loads(row.pop("settings_json") or "{}")
        return row

    def delete_profile(self, name: str) -> bool:
        cur = self._exec("DELETE FROM profiles WHERE name=? AND builtin=0", (name,))
        return cur.rowcount > 0

    def _seed_builtin_profiles(self) -> None:
        builtins = {
            "Original": ("Innstillingene for Fase 1 startet (TAA, dynamiske innstillinger, LOD 50).",
                         {"msfs.Video.AntiAliasingVR": "TAA", "msfs.Video.DynamicSettingsVR": "1",
                          "msfs.GraphicsVR.Terrain.LoDFactor": "0.500000",
                          "msfs.GraphicsVR.ObjectsLoD.LoDFactor": "0.500000"}),
            "Beste optimaliserte": ("Valgt konfigurasjon etter Fase 1 (DLSS Balanced, LOD 100, 3x OFXR).",
                                    {"msfs.Video.AntiAliasingVR": "DLSS", "msfs.Video.DLSSModeVR": "BALANCED",
                                     "msfs.Video.DynamicSettingsVR": "0",
                                     "msfs.GraphicsVR.Terrain.LoDFactor": "1.000000",
                                     "msfs.GraphicsVR.ObjectsLoD.LoDFactor": "1.000000",
                                     "ofxr.ofxr.frame_multiplier": "3"}),
            "Maksimal flyt": ("Lavest mulig GPU/CPU-last for stabil frametime.",
                              {"msfs.Video.DLSSModeVR": "PERFORMANCE", "msfs.Video.DynamicSettingsVR": "0",
                               "msfs.GraphicsVR.Terrain.LoDFactor": "0.750000",
                               "msfs.GraphicsVR.ObjectsLoD.LoDFactor": "0.750000",
                               "msfs.GraphicsVR.VolumetricClouds.Quality": "1",
                               "ofxr.ofxr.frame_multiplier": "3"}),
            "Balansert": ("Beste kombinasjon av ytelse, skarphet og grafikk.",
                          {"msfs.Video.DLSSModeVR": "BALANCED", "msfs.Video.DynamicSettingsVR": "0",
                           "msfs.GraphicsVR.Terrain.LoDFactor": "1.000000",
                           "msfs.GraphicsVR.ObjectsLoD.LoDFactor": "1.000000",
                           "msfs.GraphicsVR.VolumetricClouds.Quality": "2",
                           "ofxr.ofxr.frame_multiplier": "3"}),
            "Maksimal bildekvalitet": ("Hoyere grafikkvalitet innenfor akseptabel VR-ytelse.",
                                       {"msfs.Video.DLSSModeVR": "QUALITY", "msfs.Video.DynamicSettingsVR": "0",
                                        "msfs.GraphicsVR.Terrain.LoDFactor": "1.500000",
                                        "msfs.GraphicsVR.ObjectsLoD.LoDFactor": "1.500000",
                                        "msfs.GraphicsVR.VolumetricClouds.Quality": "3",
                                        "ofxr.ofxr.frame_multiplier": "3"}),
            "Store flyplasser": ("Redusert CPU-last for krevende flyplasser.",
                                 {"msfs.GraphicsVR.Traffic.AircraftTrafficQuantity": "1",
                                  "msfs.GraphicsVR.Traffic.ParkedAircraftQuantity": "1",
                                  "msfs.GraphicsVR.ObjectsLoD.LoDFactor": "0.750000",
                                  "msfs.Video.DLSSModeVR": "PERFORMANCE"}),
            "Cruise": ("Utnytter ledig kapasitet til bedre grafikk.",
                       {"msfs.Video.DLSSModeVR": "QUALITY",
                        "msfs.GraphicsVR.Terrain.LoDFactor": "1.500000",
                        "msfs.GraphicsVR.VolumetricClouds.Quality": "3"}),
            "Stabil reserveprofil": ("Enkel konfigurasjon uten avanserte grafikkmodifikasjoner.",
                                     {"msfs.Video.AntiAliasingVR": "DLSS", "msfs.Video.DLSSModeVR": "PERFORMANCE",
                                      "msfs.Video.DynamicSettingsVR": "0",
                                      "msfs.GraphicsVR.Terrain.LoDFactor": "0.750000",
                                      "msfs.GraphicsVR.ObjectsLoD.LoDFactor": "0.750000",
                                      "ofxr.ofxr.frame_multiplier": "2"}),
        }
        for name, (desc, settings) in builtins.items():
            if not self.get_profile(name):
                self.save_profile(name, settings, desc, source="builtin", builtin=True)

    # -- recommendations ----------------------------------------------------------
    def add_recommendation(self, severity: str, setting: str, current: str | None, suggested: str,
                           rationale: str, expected: str = "", verify: str = "") -> int:
        cur = self._exec(
            """INSERT INTO recommendations(ts_utc, severity, setting, current_value, suggested_value,
                   rationale, expected, verify) VALUES(?,?,?,?,?,?,?,?)""",
            (now_utc(), severity, setting, current, suggested, rationale, expected, verify))
        return int(cur.lastrowid)

    def list_recommendations(self, limit: int = 50) -> list[dict]:
        return self._all("SELECT * FROM recommendations ORDER BY id DESC LIMIT ?", (limit,))

    # -- statistikk ----------------------------------------------------------------
    def stats_for_flight(self, flight_id: int) -> dict:
        rows = self.samples_for_flight(flight_id)
        return compute_stats(rows)


def percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    vs = sorted(values)
    k = (len(vs) - 1) * (p / 100.0)
    lo, hi = int(k), min(int(k) + 1, len(vs) - 1)
    return round(vs[lo] + (vs[hi] - vs[lo]) * (k - lo), 2)


def compute_stats(rows: list[dict]) -> dict:
    """Statistikk fra samples. MERK: 1-sekunds samples, ikke per-frame.

    '1 % low' her er 1-persentilen av sekundgjennomsnitt, ikke ekte frame-time
    1 % low. Det merkes tydelig i UI og rapport.
    """
    def col(key: str) -> list[float]:
        return [float(r[key]) for r in rows if r.get(key) is not None]

    native = col("native_fps")
    output = col("output_fps")
    lat = col("latency_ms")
    gpu = col("gpu_util")
    vram = col("vram_used_mb")
    cpu = col("cpu_pct")
    dr = col("delivery_ratio")
    out = {
        "sample_count": len(rows),
        "duration_s": len(rows),
        "native_fps_avg": round(sum(native) / len(native), 2) if native else None,
        "native_fps_min": round(min(native), 2) if native else None,
        "native_fps_max": round(max(native), 2) if native else None,
        "output_fps_avg": round(sum(output) / len(output), 2) if output else None,
        "output_fps_min": round(min(output), 2) if output else None,
        "output_fps_max": round(max(output), 2) if output else None,
        "latency_avg_ms": round(sum(lat) / len(lat), 2) if lat else None,
        "latency_p95_ms": percentile(lat, 95),
        "latency_p99_ms": percentile(lat, 99),
        "gpu_util_avg": round(sum(gpu) / len(gpu), 1) if gpu else None,
        "vram_avg_mb": round(sum(vram) / len(vram), 1) if vram else None,
        "cpu_pct_avg": round(sum(cpu) / len(cpu), 1) if cpu else None,
        "delivery_ratio_avg": round(sum(dr) / len(dr), 3) if dr else None,
        "native_fps_p1_low": percentile(native, 1),
        "native_fps_p01_low": percentile(native, 0.1),
        "native_fps_p95": percentile(native, 95),
        "output_fps_p1_low": percentile(output, 1),
        "output_fps_p95": percentile(output, 95),
        "metric_note": "Beregnet fra 1-sekunds samples. Ikke frame-time-basert.",
    }
    return out
