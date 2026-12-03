"""Lesing og skriving av Microsoft Flight Simulator 2024-konfigurasjon.

UserCfg.opt er en blokkstruktur:

    {Video
        AntiAliasingVR DLSS
        {Nested
            Key Value
        }
    }

Vi parser med en blokk-stack slik at like nøkkelnavn i ulike blokker ikke kolliderer.
Bare verdier som faktisk endres skrives tilbake, og innrykk/linjeslutt bevares.
"""
from __future__ import annotations

import ctypes
import hashlib
import os
import re
import shutil
from ctypes import byref, c_uint, c_void_p, POINTER, Structure
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .paths import DLSS_VENDOR_DIR, MSFS_USERCFG, detect_sim_root


# ---------------------------------------------------------------------------------
# Filversjon fra Windows versjonsressurs (uten eksterne avhengigheter)
# ---------------------------------------------------------------------------------
def file_version(path: str | Path) -> str | None:
    """Returnerer FileVersion fra en Windows PE-fil, eller None."""
    path = str(path)
    try:
        size = ctypes.windll.version.GetFileVersionInfoSizeW(path, None)
        if not size:
            return None
        buf = ctypes.create_string_buffer(size)
        if not ctypes.windll.version.GetFileVersionInfoW(path, 0, size, buf):
            return None
        r = c_void_p()
        ln = c_uint()
        if not ctypes.windll.version.VerQueryValueW(buf, "\\", byref(r), byref(ln)):
            return None
        # VS_FIXEDFILEINFO
        class VS_FIXEDFILEINFO(Structure):
            _fields_ = [
                ("dwSignature", c_uint), ("dwStrucVersion", c_uint),
                ("dwFileVersionMS", c_uint), ("dwFileVersionLS", c_uint),
                ("dwProductVersionMS", c_uint), ("dwProductVersionLS", c_uint),
                ("dwFileFlagsMask", c_uint), ("dwFileFlags", c_uint),
                ("dwFileOS", c_uint), ("dwFileType", c_uint),
                ("dwFileSubtype", c_uint), ("dwFileDateMS", c_uint), ("dwFileDateLS", c_uint),
            ]
        info = ctypes.cast(r, POINTER(VS_FIXEDFILEINFO)).contents
        ms, ls = info.dwFileVersionMS, info.dwFileVersionLS
        return f"{ms >> 16}.{ms & 0xFFFF}.{ls >> 16}.{ls & 0xFFFF}"
    except Exception:
        return None


_hash_cache: dict[str, tuple[int, int, str]] = {}


def sha256(path: str | Path) -> str | None:
    """SHA-256 med cache paa (mtime, storrelse).

    Uten cache ble 65 MB DLSS-DLL-er hashet hvert 4. sekund av GUI-ets
    oversiktsvisning, som ga maalbar CPU-bruk i appen selv.
    """
    try:
        key = str(path)
        st = os.stat(key)
        cached = _hash_cache.get(key)
        if cached and cached[0] == st.st_mtime_ns and cached[1] == st.st_size:
            return cached[2]
        h = hashlib.sha256()
        with open(key, "rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        digest = h.hexdigest()
        _hash_cache[key] = (st.st_mtime_ns, st.st_size, digest)
        return digest
    except Exception:
        return None


# ---------------------------------------------------------------------------------
# UserCfg.opt
# ---------------------------------------------------------------------------------
@dataclass
class CfgEntry:
    index: int
    path: str
    key: str
    value: str
    indent: str


class UserCfg:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path or MSFS_USERCFG)
        self.lines: list[str] = []
        self.entries: list[CfgEntry] = []
        self.newline = "\r\n"
        self.trailing_newline = True
        self.load()

    def load(self) -> None:
        raw = self.path.read_bytes()
        if raw.startswith(b"\xef\xbb\xbf"):
            text = raw.decode("utf-8-sig")
        else:
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                text = raw.decode("cp1252", errors="replace")
        self.newline = "\r\n" if "\r\n" in text else "\n"
        self.trailing_newline = text.endswith(("\n", "\r"))
        self.lines = text.splitlines()
        self._parse()

    def _parse(self) -> None:
        entries: list[CfgEntry] = []
        stack: list[str] = []
        for i, line in enumerate(self.lines):
            t = line.strip()
            if not t:
                continue
            m = re.match(r"^\{([^\s\}]+)", t)
            if m:
                stack.append(m.group(1))
                continue
            if t == "}":
                if stack:
                    stack.pop()
                continue
            m = re.match(r"^(\S+)\s+(.*)$", t)
            if m:
                indent = re.match(r"^[\t ]*", line).group(0)
                entries.append(CfgEntry(i, "/".join(stack + [m.group(1)]), m.group(1), m.group(2).strip(), indent))
        self.entries = entries

    def get(self, path: str) -> str | None:
        for e in self.entries:
            if e.path == path:
                return e.value
        return None

    def by_prefix(self, prefix: str) -> dict[str, str]:
        return {e.path: e.value for e in self.entries if e.path.startswith(prefix)}

    def set(self, path: str, value: str) -> tuple[bool, str | None]:
        """Setter én verdi. Returnerer (endret, gammel verdi). Ukjent sti gir (False, None)."""
        for e in self.entries:
            if e.path == path:
                old = e.value
                if old == str(value):
                    return False, old
                self.lines[e.index] = f"{e.indent}{e.key} {value}"
                e.value = str(value)
                return True, old
        return False, None

    def save(self, backup: bool = True) -> str | None:
        """Skriver filen. Returnerer sti til sikkerhetskopi dersom laget."""
        bk = None
        if backup and self.path.exists():
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
            from .paths import BACKUP_DIR
            target = BACKUP_DIR / f"UserCfg-{stamp}.opt"
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(self.path, target)
            bk = str(target)
        text = self.newline.join(self.lines)
        if self.trailing_newline:
            text += self.newline
        self.path.write_text(text, encoding="utf-8", newline="")
        self.load()
        return bk


# ---------------------------------------------------------------------------------
# Simulatorinformasjon
# ---------------------------------------------------------------------------------
VR_KEYS = [
    "Video/AntiAliasingVR", "Video/DLSSModeVR", "Video/FrameGenerationVR",
    "Video/NBFramesToGenerateVR", "Video/DynamicSettingsVR", "Video/TargetFrameRateVR",
    "Video/FoveatedRendering", "Video/FoveatedRenderingScale", "Video/PrimaryScalingVR",
    "Video/SecondaryScalingVR", "Video/SharpenAmountVR", "Video/ReflexVR",
    "Video/ReprojectionMode", "Video/WorldScalePercentVR",
    "GraphicsVR/Preset", "GraphicsVR/Terrain/LoDFactor", "GraphicsVR/ObjectsLoD/LoDFactor",
    "GraphicsVR/Texture/Quality", "GraphicsVR/Texture/MaxAnisotropy",
    "GraphicsVR/VolumetricClouds/Quality", "GraphicsVR/VolumetricClouds/Enabled",
    "GraphicsVR/Shadows/Size", "GraphicsVR/HeightFieldShadows/Size",
    "GraphicsVR/GlassCockpitsRefreshRate/Quality", "GraphicsVR/SSAO/Quality",
    "GraphicsVR/SSR/Quality", "GraphicsVR/MotionBlur/Enabled", "GraphicsVR/DOF/Enabled",
    "GraphicsVR/RaytracedShadows/Enabled", "GraphicsVR/OffscreenTerrainPreCaching/Quality",
    "GraphicsVR/ReflectionProbe/Size", "GraphicsVR/Procedural/TreesQuality",
    "GraphicsVR/Buildings/Quality", "GraphicsVR/Traffic/AircraftTrafficQuantity",
    "GraphicsVR/Traffic/ParkedAircraftQuantity", "GraphicsVR/Traffic/RoadQuality",
]


def vr_snapshot() -> dict[str, str | None]:
    cfg = UserCfg()
    return {k: cfg.get(k) for k in VR_KEYS}


def sim_info() -> dict:
    sim = detect_sim_root()
    info: dict = {
        "sim_root": str(sim) if sim else None,
        "exe_version": None,
        "steam_build_id": None,
        "user_cfg": str(MSFS_USERCFG),
        "user_cfg_exists": MSFS_USERCFG.exists(),
        "process": None,
    }
    if sim:
        exe = sim / "FlightSimulator2024.exe"
        if exe.exists():
            info["exe_version"] = file_version(exe)
        acf = sim.parents[1] / "appmanifest_2537590.acf"
        if acf.exists():
            m = re.search(r'"buildid"\s+"(\d+)"', acf.read_text(encoding="utf-8", errors="replace"))
            if m:
                info["steam_build_id"] = m.group(1)
    pid = sim_process_pid()
    if pid:
        info["process"] = pid
    return info


def sim_process_pid() -> int | None:
    """PID til FlightSimulator2024.exe dersom den kjorer."""
    import subprocess
    try:
        out = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq FlightSimulator2024.exe", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, timeout=10, creationflags=0x08000000,
        ).stdout
        m = re.search(r'"FlightSimulator2024\.exe","(\d+)"', out)
        return int(m.group(1)) if m else None
    except Exception:
        return None


# ---------------------------------------------------------------------------------
# DLSS
# ---------------------------------------------------------------------------------
def dlss_info() -> dict:
    sim = detect_sim_root()
    out = {
        "sim_root": str(sim) if sim else None,
        "sr_path": None, "sr_version": None, "sr_sha256": None,
        "fg_path": None, "fg_version": None, "fg_sha256": None,
        "available_vendor": [],
    }
    if sim:
        sr = sim / "nvngx_dlss.dll"
        fg = sim / "nvngx_dlssg.dll"
        if sr.exists():
            out.update(sr_path=str(sr), sr_version=file_version(sr), sr_sha256=sha256(sr))
        if fg.exists():
            out.update(fg_path=str(fg), fg_version=file_version(fg), fg_sha256=sha256(fg))
    if DLSS_VENDOR_DIR.exists():
        out["available_vendor"] = sorted([p.name for p in DLSS_VENDOR_DIR.iterdir() if p.is_dir()])
    return out


def install_dlss(version: str) -> dict:
    """Bytter nvngx_dlss.dll til en versjon som ligger i vendor/dlss/<version>/.

    Tar sikkerhetskopi av gjeldende DLL foran byttet. Krever at simulatoren er lukket.
    """
    if sim_process_pid():
        return {"ok": False, "error": "MSFS kjorer. Lukk simulatoren for du bytter DLSS-DLL."}
    sim = detect_sim_root()
    if not sim:
        return {"ok": False, "error": "Fant ikke MSFS-installasjonen."}
    src = DLSS_VENDOR_DIR / version / "nvngx_dlss.dll"
    if not src.exists():
        return {"ok": False, "error": f"Fant ikke {src}"}
    dst = sim / "nvngx_dlss.dll"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    from .paths import BACKUP_DIR
    bk_dir = BACKUP_DIR / f"dlss-{stamp}"
    bk_dir.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        shutil.copy2(dst, bk_dir / "nvngx_dlss.dll")
    old = file_version(dst) if dst.exists() else None
    shutil.copy2(src, dst)
    return {
        "ok": True,
        "old_version": old,
        "new_version": file_version(dst),
        "backup": str(bk_dir / "nvngx_dlss.dll"),
        "sha256": sha256(dst),
    }
