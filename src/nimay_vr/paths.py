"""Alle filplasseringer Nimay VR Optimizer bruker, samlet på ett sted."""
from __future__ import annotations

import json
import os
from pathlib import Path

APP_NAME = "Nimay VR Optimizer"
APP_ID = "NimayVROptimizer"

LOCAL = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData/Local"))) / "NimayVR"
DATA_DIR = LOCAL / "data"
BACKUP_DIR = LOCAL / "backups"
LOG_DIR = LOCAL / "logs"
PROFILE_DIR = LOCAL / "profiles"
REPORT_DIR = LOCAL / "reports"
DB_PATH = DATA_DIR / "nimay.db"
TOKEN_PATH = DATA_DIR / "api_token.txt"
CONFIG_PATH = DATA_DIR / "app_config.json"

# --- MSFS 2024 -------------------------------------------------------------------
MSFS_USER_DIR = Path(os.environ["APPDATA"]) / "Microsoft Flight Simulator 2024"
MSFS_USERCFG = MSFS_USER_DIR / "UserCfg.opt"
MSFS_SIMCONNECT_XML = MSFS_USER_DIR / "SimConnect.xml"
MSFS_ROLLING_CACHE = MSFS_USER_DIR / "ROLLINGCACHE.CCC"

# Kandidater for installasjonsmappe, i prioritert rekkefølge.
SIM_ROOT_CANDIDATES = [
    Path(r"E:\SteamLibrary\steamapps\common\MSFS2024"),
    Path(r"D:\SteamLibrary\steamapps\common\MSFS2024"),
    Path(r"C:\SteamLibrary\steamapps\common\MSFS2024"),
    Path(r"C:\Program Files (x86)\Steam\steamapps\common\MSFS2024"),
    Path(r"E:\SteamLibrary\steamapps\common\Microsoft Flight Simulator 2024"),
    Path(r"C:\XboxGames\Microsoft Flight Simulator 2024\Content"),
]

# --- OFXR Bridge ------------------------------------------------------------------
OFXR_STATE_DIR = Path(os.environ.get("LOCALAPPDATA", "")) / "ofxr-bridge"
OFXR_INI = OFXR_STATE_DIR / "ofxr-bridge.ini"
OFXR_STATUS = OFXR_STATE_DIR / "status.json"
OFXR_PROFILE_DIR = OFXR_STATE_DIR / "Profiles"
OFXR_INSTALL_CANDIDATES = [
    LOCAL.parent / "Programs" / "NimayVR" / "ofxr-bridge",
    LOCAL.parent / "Programs" / "ofxr-bridge",
]

# --- Virtual Desktop --------------------------------------------------------------
VD_SETTINGS = Path(r"C:\ProgramData\Virtual Desktop\StreamerSettings.json")
VD_STREAMER = Path(r"C:\Program Files\Virtual Desktop Streamer\VirtualDesktop.Streamer.exe")
VD_XR_JSON = Path(r"C:\Program Files\Virtual Desktop Streamer\OpenXR\virtualdesktop-openxr.json")

# --- NVIDIA -------------------------------------------------------------------------
NVDRS_DIR = Path(r"C:\ProgramData\NVIDIA Corporation\Drs")
NVML_DLL = Path(r"C:\Windows\System32\nvml.dll")

# --- OpenXR --------------------------------------------------------------------------
OPENXR_HKCU = r"SOFTWARE\Khronos\OpenXR\1"

# Prosjektrot (kildekode) - to nivåer opp fra denne filen: src/nimay_vr/paths.py
PROJECT_ROOT = Path(__file__).resolve().parents[2]
VENDOR_DIR = PROJECT_ROOT / "vendor"
DLSS_VENDOR_DIR = VENDOR_DIR / "dlss"


def ensure_dirs() -> None:
    """Oppretter alle kataloger appen skriver til."""
    for d in (DATA_DIR, BACKUP_DIR, LOG_DIR, PROFILE_DIR, REPORT_DIR):
        d.mkdir(parents=True, exist_ok=True)


def detect_sim_root() -> Path | None:
    """Finner MSFS 2024-installasjonen. Override kan legges i app_config.json."""
    override = read_app_config().get("sim_root")
    if override and (Path(override) / "FlightSimulator2024.exe").exists():
        return Path(override)
    for c in SIM_ROOT_CANDIDATES:
        if (c / "FlightSimulator2024.exe").exists():
            return c
        # Noen installasjoner har exe i undermappe
        if c.exists():
            for exe in c.glob("*/FlightSimulator2024.exe"):
                return exe.parent
    return None


def read_app_config() -> dict:
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def write_app_config(cfg: dict) -> None:
    ensure_dirs()
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")


def human_bytes(n: float | int | None) -> str:
    if n is None:
        return "-"
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024.0:
            return f"{n:,.0f} {unit}" if unit == "B" else f"{n:,.1f} {unit}"
        n /= 1024.0
    return f"{n:,.1f} PB"
