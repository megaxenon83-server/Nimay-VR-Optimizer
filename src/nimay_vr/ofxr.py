"""OFXR Bridge: konfigurasjon (INI) og sanntidsstatus (status.json).

status.json er den eneste datakilden som skiller mellom:
  app_fps     - bilder spillet faktisk rendrer (native)
  output_fps  - bilder headsettet faktisk far levert
  multiplier  - effektiv bildemultiplikator
  latency_ms  - rammetid gjennom pipelinen
Det er derfor denne appen kan rapportere ekte levert VR-FPS i stedet for
skrivebords-FPS.
"""
from __future__ import annotations

import configparser
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from .paths import OFXR_INI, OFXR_INSTALL_CANDIDATES, OFXR_STATE_DIR, OFXR_STATUS


# ---------------------------------------------------------------------------------
# Tray-prosess
# ---------------------------------------------------------------------------------
def tray_running() -> dict:
    """Finner OFXRBridgeTray.exe uten eksterne avhengigheter."""
    import subprocess
    try:
        out = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq OFXRBridgeTray.exe", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, timeout=10, creationflags=0x08000000,
        ).stdout
        pids = [int(m) for m in __import__("re").findall(r'"OFXRBridgeTray\.exe","(\d+)"', out)]
        return {"running": bool(pids), "pids": pids}
    except Exception as exc:
        return {"running": False, "pids": [], "error": str(exc)}


def install_path() -> Path | None:
    for c in OFXR_INSTALL_CANDIDATES:
        if (c / "OFXRBridgeTray.exe").exists():
            return c
    return None


def start_tray() -> dict:
    p = install_path()
    if not p:
        return {"ok": False, "error": "OFXR Bridge er ikke installert."}
    if tray_running()["running"]:
        return {"ok": True, "already_running": True}
    os.startfile(str(p / "OFXRBridgeTray.exe"))  # type: ignore[attr-defined]
    return {"ok": True, "started": True}


def stop_tray() -> dict:
    import subprocess
    info = tray_running()
    if not info["running"]:
        return {"ok": True, "already_stopped": True}
    subprocess.run(["taskkill", "/F", "/PID", *[str(p) for p in info["pids"]]],
                   capture_output=True, creationflags=0x08000000)
    time.sleep(1.0)
    return {"ok": True, "stopped": True}


# ---------------------------------------------------------------------------------
# status.json
# ---------------------------------------------------------------------------------
def read_status() -> dict:
    """Leser status.json. Returnerer alltid et objekt; 'available' sier om den finnes."""
    result: dict = {
        "available": False, "stale": True, "path": str(OFXR_STATUS),
        "armed": None, "paused": None, "multiplier": None, "generating": None,
        "app_fps": None, "output_fps": None, "display_hz": None, "latency_ms": None,
        "updated": None, "age_s": None, "build": None, "session": None,
        "expected_output_fps": None, "delivery_ratio": None,
    }
    try:
        raw = OFXR_STATUS.read_text(encoding="utf-8")
        d = json.loads(raw)
    except Exception:
        return result
    result.update(
        available=True,
        armed=d.get("armed"), paused=d.get("paused"), multiplier=d.get("multiplier"),
        generating=d.get("generating"), app_fps=d.get("app_fps"),
        output_fps=d.get("output_fps"), display_hz=d.get("display_hz"),
        latency_ms=d.get("latency_ms"), updated=d.get("updated"),
        build=(d.get("ofxr") or {}).get("build"), session=d.get("session"),
    )
    try:
        ts = datetime.fromisoformat(str(d.get("updated")).replace("Z", "+00:00"))
        age = (datetime.now(timezone.utc) - ts).total_seconds()
        result["age_s"] = round(age, 1)
        result["stale"] = age > 5
    except Exception:
        result["stale"] = True
    if result["app_fps"] and result["multiplier"]:
        exp = result["app_fps"] * result["multiplier"]
        result["expected_output_fps"] = round(exp, 1)
        if result["output_fps"]:
            result["delivery_ratio"] = round(result["output_fps"] / exp, 3) if exp else None
    return result


# ---------------------------------------------------------------------------------
# ofxr-bridge.ini
# ---------------------------------------------------------------------------------
class OfxrIni:
    """Leser/skriver ofxr-bridge.ini uten å oedelegge ukjente noekler."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path or OFXR_INI)
        self.lines: list[str] = []
        if self.path.exists():
            self.lines = self.path.read_text(encoding="utf-8", errors="replace").splitlines()

    def get(self, section: str, key: str) -> str | None:
        in_sec = False
        for line in self.lines:
            s = line.strip()
            if s.startswith("[") and s.endswith("]"):
                in_sec = (s[1:-1].strip() == section)
                continue
            if in_sec and "=" in line:
                k, v = line.split("=", 1)
                if k.strip() == key:
                    return v.strip()
        return None

    def set(self, section: str, key: str, value: str) -> tuple[bool, str | None]:
        out: list[str] = []
        in_sec = False
        found_key = False
        header_seen = False
        for line in self.lines:
            s = line.strip()
            if s.startswith("[") and s.endswith("]"):
                if in_sec and not found_key:
                    out.append(f"{key}={value}")
                    found_key = True
                in_sec = (s[1:-1].strip() == section)
                header_seen = header_seen or in_sec
                out.append(line)
                continue
            if in_sec and "=" in line:
                k = line.split("=", 1)[0].strip()
                if k == key:
                    old = line.split("=", 1)[1].strip()
                    out.append(f"{key}={value}")
                    found_key = True
                    self.lines = out
                    return (old != str(value)), old
            out.append(line)
        if in_sec and not found_key:
            out.append(f"{key}={value}")
        elif not header_seen:
            out.append(f"[{section}]")
            out.append(f"{key}={value}")
        self.lines = out
        return True, None

    def save(self, backup: bool = True) -> str | None:
        bk = None
        if backup and self.path.exists():
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
            from .paths import BACKUP_DIR
            d = BACKUP_DIR / f"ofxr-ini-{stamp}"
            d.mkdir(parents=True, exist_ok=True)
            target = d / "ofxr-bridge.ini"
            target.write_text(self.path.read_text(encoding="utf-8", errors="replace"), encoding="utf-8")
            bk = str(target)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("\n".join(self.lines) + "\n", encoding="utf-8")
        return bk

    def snapshot(self) -> dict[str, str]:
        """Viktige noekler for visning."""
        keys = [
            ("tray", "backend"), ("tray", "frame_generation"), ("tray", "triple_frame_gen"),
            ("tray", "deep_pipeline"), ("tray", "pacing"), ("tray", "overlay_enabled"),
            ("tray", "crash_debug"), ("tray", "diagnostics"),
            ("ofxr", "enabled"), ("ofxr", "frame_multiplier"), ("ofxr", "status_json"),
            ("ofxr", "benchmark_csv"), ("ofxr", "nr_enabled"), ("ofxr", "prefer_fps"),
            ("ofxr", "motion_vectors"), ("ofxr", "diagnostics"),
        ]
        out = {}
        for sec, k in keys:
            v = self.get(sec, k)
            if v is not None:
                out[f"{sec}/{k}"] = v
        for route in ("ofxr_new", "hybrid", "dlssg", "rife", "fsr", "ofxr_djules", "ofxr_fidelityfx"):
            v = self.get(f"route.{route}", "frame_multiplier")
            if v is not None:
                out[f"route.{route}/frame_multiplier"] = v
        return out


def profiles() -> list[dict]:
    """Per-spill-profiler OFXR har lagret."""
    out = []
    from .paths import OFXR_PROFILE_DIR
    if OFXR_PROFILE_DIR.exists():
        for p in sorted(OFXR_PROFILE_DIR.glob("*")):
            if p.is_file():
                out.append({"name": p.stem, "path": str(p), "size": p.stat().st_size})
    return out
