"Structured settings registry.\n\nEvery setting carries a name, description, current value, allowed values, default, expected performance effect, compatibility requirements and whether a restart is needed.\n\nThree scopes:\n  app      - the app can read, change and verify the value\n  gui-only - the value can be read, but must be changed in another program's GUI\n  physical - can only be changed physically (headset/BIOS), shown explicitly"
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import msfs, ofxr
from .paths import BACKUP_DIR, MSFS_USERCFG, VD_SETTINGS, detect_sim_root


@dataclass
class SettingDef:
    id: str
    group: str
    label: str
    description: str
    kind: str = "string"          # string | int | float | bool | enum
    allowed: list[str] | None = None
    minimum: float | None = None
    maximum: float | None = None
    default: str | None = None
    requires_restart: bool = False
    impact: str = "low"           # high | medium | low | none
    scope: str = "app"            # app | gui-only | physical
    target: str = ""              # f.eks. "Video/AntiAliasingVR" eller "tray/frame_generation"
    rationale: str = ""
    compatibility: str = ""
    persistent: bool = True       # False = simulatoren nullstiller verdien selv
    # intern
    current: str | None = None
    error: str | None = None
    extra: dict = field(default_factory=dict)


# ---------------------------------------------------------------------------------
# MSFS 2024 (UserCfg.opt)
# ---------------------------------------------------------------------------------
_MSFS = [
    ("Video/AntiAliasingVR", "Anti-aliasing (VR)", "enum", ["TAA", "DLSS", "FSR", "NONE"], True, "high",
     'DLSS upscales and frees GPU time. Required for OFXR Hybrid/DLSS-G (motion vectors).'),
    ("Video/DLSSModeVR", 'DLSS quality mode (VR)', "enum",
     ["AUTO", "DLAA", "QUALITY", "BALANCED", "PERFORMANCE", "ULTRA_PERFORMANCE"], True, "high",
     'Lower mode means higher performance and a softer image. Performance/Quality is tested against the cockpit.'),
    ("Video/FrameGenerationVR", 'Built-in frame generation', "enum", ["NONE", "DLSSG", "FSR3"], True, "high",
     'Must be NONE when OFXR Bridge is in use, otherwise you get double generation.'),
    ("Video/DynamicSettingsVR", 'Dynamic settings (VR)', "bool", None, True, "high",
     'Adjusts LOD dynamically and produces variable frame time. Off for stable pacing.'),
    ("Video/TargetFrameRateVR", 'Target FPS (VR)', "int", None, True, "low",
     'Only relevant with dynamic settings enabled.'),
    ("Video/FoveatedRendering", "Foveated rendering", "bool", None, False, "high",
     'Fixed foveated rendering can save a lot of GPU time. Quest 3 has no eye tracking.'),
    ("Video/FoveatedRenderingScale", "Foveated scale", "float", None, False, "medium",
     'How large a central area is rendered at full resolution.'),
    ("Video/PrimaryScalingVR", 'Primary render scaling (VR)', "float", None, True, "high",
     'Above 1.0 is supersampling. Costs a lot of GPU time.'),
    ("Video/SecondaryScalingVR", 'Secondary render scaling (VR)', "float", None, True, "medium", ""),
    ("Video/SharpenAmountVR", 'Sharpness (VR)', "float", None, False, "low",
     'Compensates for DLSS softness. Too high produces ugly edges.'),
    ("Video/ReflexVR", "NVIDIA Reflex (VR)", "enum", ["ON", "OFF"], False, "medium",
     'Reduces latency. Prefer on.'),
    ("GraphicsVR/Terrain/LoDFactor", 'Terrain LOD', "float", None, True, "high",
     'Heavy CPU load. LoDFactor 1.0 means LOD 100.'),
    ("GraphicsVR/ObjectsLoD/LoDFactor", 'Object LOD', "float", None, True, "high",
     'Heavy CPU load, especially at large airports.'),
    ("GraphicsVR/Texture/Quality", 'Texture quality', "int", None, True, "medium",
     'High quality costs VRAM, not frame time, as long as VRAM is sufficient.'),
    ("GraphicsVR/Texture/MaxAnisotropy", 'Anisotropic filtering', "int", None, False, "low",
     '16x gives a sharper runway and terrain at minimal cost.'),
    ("GraphicsVR/VolumetricClouds/Quality", 'Volumetric clouds', "int", None, False, "high",
     'One of the largest GPU costs in demanding weather.'),
    ("GraphicsVR/VolumetricClouds/Enabled", 'Volumetric clouds on/off', "bool", None, False, "high", ""),
    ("GraphicsVR/Shadows/Size", 'Shadow map', "int", None, False, "medium", ""),
    ("GraphicsVR/HeightFieldShadows/Size", 'Terrain shadows', "int", None, False, "medium", ""),
    ("GraphicsVR/GlassCockpitsRefreshRate/Quality", 'Glass cockpit refresh', "int", None, False, "medium",
     'Higher is more readable, but costs GPU time.'),
    ("GraphicsVR/SSAO/Quality", "Ambient occlusion", "int", None, False, "low", ""),
    ("GraphicsVR/SSR/Quality", 'Screen-space reflections', "int", None, False, "medium", ""),
    ("GraphicsVR/MotionBlur/Enabled", "Motion blur", "bool", None, False, "low",
     'Should be off in VR.'),
    ("GraphicsVR/DOF/Enabled", "Depth of field", "bool", None, False, "low", 'Should be off in VR.'),
    ("GraphicsVR/RaytracedShadows/Enabled", 'Ray-traced shadows', "bool", None, False, "high",
     'Costs a lot of GPU time. Off while testing.'),
    ("GraphicsVR/OffscreenTerrainPreCaching/Quality", 'Terrain pre-caching', "int", None, True, "medium",
     'Reduces stuttering but uses VRAM/CPU.'),
    ("GraphicsVR/ReflectionProbe/Size", 'Reflection probe', "int", None, False, "medium", ""),
    ("GraphicsVR/Procedural/TreesQuality", 'Trees', "int", None, False, "medium", ""),
    ("GraphicsVR/Buildings/Quality", 'Buildings', "int", None, False, "medium", ""),
    ("GraphicsVR/Traffic/AircraftTrafficQuantity", 'Aircraft traffic', "int", None, False, "high",
     'Heavy CPU load at large airports.'),
    ("GraphicsVR/Traffic/ParkedAircraftQuantity", 'Parked aircraft', "int", None, False, "medium", ""),
    ("GraphicsVR/Traffic/RoadQuality", 'Road traffic', "int", None, False, "low", ""),
]

# OFXR Bridge
_OFXR = [
    ("tray/frame_generation", "Frame generator", "enum",
     ["ofxr", "hybrid", "dlssg", "rife", "fsr"], False, "high",
     "ofxr = NVIDIA OFA optical flow. hybrid = the game's motion vectors (requires DLSS). dlssg = NVIDIA DLSS-G. rife = neural interpolation (requires the RIFE runtime)."),
    ("ofxr/frame_multiplier", 'Frame multiplier', "enum", ["2", "3", "4"], False, "high",
     '3x is the primary configuration. Requires the game to hold about 1/3 of the headset refresh rate.'),
    ("tray/deep_pipeline", 'Prefer FPS over latency', "bool", None, False, "medium",
     '1 gives steadier delivery, 0 gives lower latency.'),
    ("tray/triple_frame_gen", 'Legacy 3x flag (DLSS-G)', "bool", None, False, "low",
     'Used by the DLSS-G path at 3x. Otherwise 0.'),
    ("tray/pacing", 'Frame pacing', "enum", ["auto", "off"], False, "medium", 'auto is recommended.'),
    ("ofxr/status_json", 'Export status.json', "bool", None, False, "none",
     'Required for Nimay VR Optimizer to read delivered VR FPS.'),
    ("ofxr/benchmark_csv", "Benchmark-CSV", "bool", None, False, "none", ""),
    ("ofxr/nr_enabled", "DLSS 5 Neural Rendering", "bool", None, False, "medium",
     'Should be OFF for this mission.'),
    ("tray/overlay_enabled", 'Overlay in headset', "bool", None, False, "low",
     'Useful for seeing status in VR while testing.'),
    ("tray/crash_debug", 'Crash debug', "bool", None, False, "none", 'Only when troubleshooting.'),
]


def _bool_str(v: str | None) -> str | None:
    if v is None:
        return None
    return "1" if str(v).strip() in ("1", "true", "True", "on", "ON") else "0"


class SettingsEngine:
    'Reads and writes every supported setting, and verifies after writing.'

    def __init__(self) -> None:
        self._cfg: msfs.UserCfg | None = None
        self._ini: ofxr.OfxrIni | None = None

    # -- lazily lastet state ---------------------------------------------------
    def cfg(self) -> msfs.UserCfg:
        if self._cfg is None:
            self._cfg = msfs.UserCfg()
        return self._cfg

    def ini(self) -> ofxr.OfxrIni:
        if self._ini is None:
            self._ini = ofxr.OfxrIni()
        return self._ini

    def reload(self) -> None:
        self._cfg = None
        self._ini = None

    # -- definisjoner ----------------------------------------------------------
    def definitions(self) -> list[SettingDef]:
        defs: list[SettingDef] = []
        for path, label, kind, allowed, restart, impact, why in _MSFS:
            # Maalt 2026-12-02: MSFS re-appliserer den navngitte VR-profilen
            # ("Preset VRMedium") ved oppstart og skriver over hele {GraphicsVR}.
            # Verdiene der er derfor oektbaserte, mens {Video} bestaar.
            session_only = path.startswith("GraphicsVR/")
            note = why or label
            if session_only:
                note = (note + " " if note != label else "") + (
                    "NOTE: the simulator resets {GraphicsVR} on startup - the value must be set in the game's own GUI to persist.")
            defs.append(SettingDef(
                id=f"msfs.{path.replace('/', '.')}", group="MSFS 2024", label=label,
                description=note, kind=kind, allowed=allowed, default=None,
                requires_restart=restart, impact=impact, scope="app", target=path,
                rationale=why, persistent=not session_only,
            ))
        for tgt, label, kind, allowed, restart, impact, why in _OFXR:
            sec, key = tgt.split("/", 1)
            defs.append(SettingDef(
                id=f"ofxr.{sec}.{key}", group="OFXR Bridge", label=label, description=why or label,
                kind=kind, allowed=allowed, requires_restart=restart, impact=impact,
                scope="app", target=tgt, rationale=why,
            ))
        defs.append(SettingDef(
            id="dlss.sr_version", group="DLSS", label="DLSS Super Resolution-versjon",
            description="Bytter nvngx_dlss.dll. Tar sikkerhetskopi og verifiserer hash.",
            kind="enum", scope="app", impact="high", requires_restart=True,
            allowed=msfs.dlss_info().get("available_vendor") or None,
            rationale="Nyere DLSS 4 gir bedre bildekvalitet per ytelse.",
        ))
        defs.append(SettingDef(
            id="dlss.preset", group="DLSS", label="DLSS-preset",
            description='Set in the NVIDIA App (DLSS Override) and cannot be written safely from here.',
            kind="enum", allowed=["J", "K", "L", "M"], scope="gui-only", impact="medium",
            rationale='Preset does not affect cockpit ghosting; the Glass Cockpit Fix does.',
        ))
        defs.append(SettingDef(
            id="glass.enabled", group="Glass Cockpit Fix", label="Fiks aktiv",
            description='Toggles the Glass Cockpit DLSS Fix (Ctrl+Shift+F9 in the sim).',
            kind="bool", scope="app", impact="none", target="enabled",
            rationale='Removes DLSS ghosting on PFD/ND/ECAM.',
        ))
        defs.append(SettingDef(
            id="glass.line_smoothing", group="Glass Cockpit Fix", label="Linjeutjevning (%)",
            description="0 = skarpest, 50 = mykest. Standard 35.",
            kind="int", minimum=0, maximum=50, scope="app", impact="none",
            target="line_smoothing", rationale='Smooths stair-steps on thin diagonal lines.',
        ))
        defs.append(SettingDef(
            id="vd.openxr_runtime", group="Virtual Desktop", label="OpenXR-runtime",
            description='VDXR must be selected. Changed in Virtual Desktop Streamer.',
            kind="string", scope="gui-only", impact="high",
            rationale="VDXR gir lavest overhead sammen med OFXR.",
        ))
        defs.append(SettingDef(
            id="vd.refresh_rate", group="Virtual Desktop", label="Oppdateringsfrekvens",
            description='90 Hz primarily; 72/80 Hz as fallback when unstable.',
            kind="enum", allowed=["72", "80", "90", "120"], scope="physical", impact="high",
            rationale='Must exceed or match what OFXR delivers.',
        ))
        defs.append(SettingDef(
            id="vd.graphics_quality", group="Virtual Desktop", label="VR Graphics Quality",
            description="High / Ultra / Godlike. Changed in the headset's VD menu.",
            kind="enum", allowed=["High", "Ultra", "Godlike"], scope="physical", impact="high",
            rationale='Godlike gives the best sharpness but costs more GPU time.',
        ))
        defs.append(SettingDef(
            id="vd.ssw", group="Virtual Desktop", label="SSW (Synchronous Spacewarp)",
            description='Must be OFF when OFXR Bridge is in use.',
            kind="enum", allowed=["off", "on"], scope="physical", impact="high",
            rationale="OFXR-dokumentasjonen krever at VR-programvarens egen interpolering er av.",
        ))
        defs.append(SettingDef(
            id="vd.sharpening", group="Virtual Desktop", label="Sharpening (%)",
            description="50 % starting point. Changed in the headset's VD menu.",
            kind="int", minimum=0, maximum=100, scope="physical", impact="low",
            rationale='Compensates for video compression.',
        ))
        defs.append(SettingDef(
            id="nvidia.power_mode", group="NVIDIA", label="Power management mode",
            description='Prefer maximum performance is set in NVIDIA Control Panel / NVIDIA App.',
            kind="enum", allowed=["Prefer maximum performance", "Optimal power"],
            scope="gui-only", impact="medium",
            rationale="Hindrer nedklokking mellom bilder.",
        ))
        defs.append(SettingDef(
            id="nvidia.low_latency", group="NVIDIA", label="Low Latency Mode",
            description='Ultra gives the lowest latency but can produce unstable frame time. Set in the NVIDIA App.',
            kind="enum", allowed=["Off", "On", "Ultra"], scope="gui-only", impact="medium",
            rationale='Reflex in the game covers much of this.',
        ))
        defs.append(SettingDef(
            id="system.hags", group="Windows", label="Hardware Accelerated GPU Scheduling",
            description="Kontrolleres i Windows-innstillinger (Skjerm > Grafikk).",
            kind="enum", allowed=["on", "off"], scope="gui-only", impact="medium",
            rationale="Kan redusere latenstid; effekten varierer.",
        ))
        defs.append(SettingDef(
            id="quest.refresh_rate", group="Quest 3", label='Headset refresh rate',
            description="Velges fysisk i headsettet (Innstillinger > System).",
            kind="enum", allowed=["72", "80", "90", "120"], scope="physical", impact="high",
            rationale='Quest 3 has no eye tracking; fixed foveated rendering is the alternative.',
        ))
        self._fill_current(defs)
        return defs

    # -- lesing ---------------------------------------------------------------
    def _fill_current(self, defs: list[SettingDef]) -> None:
        cfg = self.cfg()
        ini = self.ini()
        dlss = msfs.dlss_info()
        _gp = _glass_ini_path()
        glass = _read_kv_ini(_gp) if _gp else None
        for d in defs:
            try:
                if d.id.startswith("msfs."):
                    d.current = cfg.get(d.target)
                elif d.id.startswith("ofxr."):
                    sec, key = d.target.split("/", 1)
                    v = ini.get(sec, key)
                    d.current = _bool_str(v) if d.kind == "bool" else v
                elif d.id == "dlss.sr_version":
                    d.current = dlss.get("sr_version")
                elif d.id == "dlss.preset":
                    d.current = None
                    d.error = "Styres av NVIDIA App"
                elif d.id.startswith("glass."):
                    d.current = glass.get(d.target) if glass else None
                    if glass is None:
                        d.error = 'Glass Cockpit Fix is not installed'
                elif d.id == "vd.openxr_runtime":
                    d.current = _vd_runtime()
                elif d.id.startswith("vd."):
                    d.current = None
                    d.error = "Leses i headsettet"
                elif d.id.startswith("quest."):
                    d.current = None
                    d.error = "Kun fysisk tilgang"
                else:
                    d.current = None
                    d.error = "Styres utenfor appen"
            except Exception as exc:
                d.error = str(exc)

    # -- skriving -------------------------------------------------------------
    def set(self, setting_id: str, value: str, actor: str = "DeepSeek") -> dict:
        defs = {d.id: d for d in self.definitions()}
        d = defs.get(setting_id)
        if not d:
            return {"ok": False, "error": f"Unknown setting: {setting_id}"}
        if d.scope == "physical":
            return {"ok": False, "error": f"'{d.label}' can only be changed physically.",
                    "scope": "physical", "instruction": d.description}
        if d.scope == "gui-only":
            return {"ok": False, "error": f"'{d.label}' must be changed in {d.group}.",
                    "scope": "gui-only", "instruction": d.description}
        if d.allowed and str(value) not in [str(a) for a in d.allowed]:
            return {"ok": False, "error": f"Invalid value '{value}'. Allowed: {d.allowed}"}

        old = d.current
        try:
            if setting_id == "dlss.sr_version":
                res = msfs.install_dlss(str(value))
                self.reload()
                return {"ok": res.get("ok", False), "setting": setting_id, "old": res.get("old_version"),
                        "new": res.get("new_version"), "verified": res.get("ok", False),
                        "restart_required": True, "detail": res}

            if setting_id.startswith("msfs."):
                cfg = self.cfg()
                changed, prev = cfg.set(d.target, str(value))
                if prev is None:
                    return {"ok": False, "error": f"Could not find {d.target} in UserCfg.opt"}
                if changed:
                    bk = cfg.save(backup=True)
                else:
                    bk = None
                verified = msfs.UserCfg().get(d.target) == str(value)
                self.reload()
                return {"ok": verified, "setting": setting_id, "old": prev, "new": str(value),
                        "verified": verified, "backup": bk, "restart_required": d.requires_restart}

            if setting_id.startswith("ofxr."):
                sec, key = d.target.split("/", 1)
                ini = self.ini()
                was_running = ofxr.tray_running()["running"]
                if was_running:
                    ofxr.stop_tray()
                changed, prev = ini.set(sec, key, str(value))
                bk = ini.save(backup=True) if changed else None
                if was_running:
                    ofxr.start_tray()
                readback = ofxr.OfxrIni().get(sec, key)
                verified = str(readback) == str(value)
                self.reload()
                return {"ok": verified, "setting": setting_id, "old": prev, "new": str(value),
                        "verified": verified, "backup": bk, "restart_required": False,
                        "note": "OFXR tray ble restartet" if was_running else ""}

            if setting_id.startswith("glass."):
                path = _glass_ini_path()
                if not path:
                    return {"ok": False, "error": 'glass-cockpit-dlss-fix.ini does not exist'}
                ini = _read_kv_ini(path)
                prev = ini.get(d.target)
                ini[d.target] = str(value)
                _write_kv_ini(path, ini)
                verified = _read_kv_ini(path).get(d.target) == str(value)
                return {"ok": verified, "setting": setting_id, "old": prev, "new": str(value),
                        "verified": verified, "restart_required": False}
        except Exception as exc:
            return {"ok": False, "error": str(exc), "setting": setting_id}

        return {"ok": False, "error": 'No writer implemented for this setting.'}

    # -- masseoperasjoner ------------------------------------------------------
    def set_many(self, values: dict[str, str], actor: str = "DeepSeek") -> list[dict]:
        return [self.set(k, v, actor) for k, v in values.items()]

    # -- konfliktdeteksjon -----------------------------------------------------
    def conflicts(self) -> list[dict]:
        """Finner reelle konflikter mellom installerte komponenter."""
        out: list[dict] = []
        sim = detect_sim_root()
        ini = self.ini()
        cfg = self.cfg()

        fg = ini.get("tray", "frame_generation")
        mult = ini.get("ofxr", "frame_multiplier")
        ofxr_on = ini.get("ofxr", "enabled") == "1"
        msfs_fg = cfg.get("Video/FrameGenerationVR")

        if ofxr_on and msfs_fg and msfs_fg.upper() != "NONE":
            out.append({"severity": "high", "code": "DOUBLE_FRAMEGEN",
                        "title": "Double frame generation",
                        "detail": f"MSFS has FrameGenerationVR={msfs_fg} while OFXR is active.",
                        "fix": 'Set msfs.Video.FrameGenerationVR to NONE.'})

        if ini.get("ofxr", "nr_enabled") == "1":
            out.append({"severity": "high", "code": "NEURAL_RENDERING",
                        "title": "DLSS 5 Neural Rendering is enabled",
                        "detail": "Neural Rendering er utenfor oppdragets omfang og kan gi ustabilitet.",
                        "fix": 'Set ofxr.ofxr.nr_enabled to 0.'})

        aa = cfg.get("Video/AntiAliasingVR")
        needs_mv = fg in ("hybrid", "dlssg", "fsr")
        if needs_mv and aa != "DLSS":
            out.append({"severity": "high", "code": "MOTION_VECTORS",
                        "title": "Mangler motion vectors",
                        "detail": f"OFXR-ruten '{fg}' requires DLSS, but AntiAliasingVR={aa}.",
                        "fix": 'Set msfs.Video.AntiAliasingVR to DLSS.'})

        if sim:
            # OptiShade bruker winmm.dll + ReShade64.dll + OptiScaler.ini som sin
            # egen laster. Den skal ikke flagges som fremmed injektor.
            optishade_core = all((sim / n).exists() for n in ("winmm.dll", "ReShade64.dll", "OptiScaler.ini"))
            known = {
                "dxgi.dll": "Glass Cockpit Fix (standalone) eller ReShade/OptiScaler",
                "version.dll": "ReShade / OptiScaler / DLSS Enabler",
                "winmm.dll": "OptiShade (Fusion Engine) eller RTX40MFG-Unlock",
                "dlssg_to_fsr3_amd_is_better.dll": "dlssg-to-fsr3 (annen frame generator)",
                "dlss-enabler.dll": "DLSS Enabler (annen frame generator)",
                "OptiScaler.ini": "OptiScaler",
                "renodx-dlss.addon64": "RenoDX DLSS add-on",
            }
            present = [n for n in known if (sim / n).exists()]
            glass_standalone = (sim / "dxgi.dll").exists() and _glass_ini_path() is not None
            glass_addon = (sim / "glass-cockpit-dlss-fix.addon64").exists()
            if glass_standalone and glass_addon:
                out.append({"severity": "high", "code": "GLASS_DUPLICATE",
                            "title": "To varianter av Glass Cockpit Fix",
                            "detail": "Bade dxgi.dll (standalone) og glass-cockpit-dlss-fix.addon64 finnes.",
                            "fix": "Delete dxgi.dll from the sim folder to use OptiShade's add-on."})
            risky = []
            for n in present:
                if n == "winmm.dll" and optishade_core:
                    continue
                if n in ("dlssg_to_fsr3_amd_is_better.dll", "dlss-enabler.dll",
                         "winmm.dll", "renodx-dlss.addon64"):
                    risky.append(n)
            if risky:
                out.append({"severity": "medium", "code": "OTHER_INJECTORS",
                            "title": "Andre injektorer i sim-mappen",
                            "detail": "Funnet: " + ", ".join(f"{n} ({known[n]})" for n in risky),
                            "fix": 'Verify that no other frame generator is active alongside OFXR.'})

        if ofxr_on and mult not in ("2", "3", "4"):
            out.append({"severity": "medium", "code": "MULTIPLIER",
                        "title": "Ugyldig multiplikator",
                        "detail": f"frame_multiplier={mult}", "fix": 'Set to 3.'})
        return out


# ---------------------------------------------------------------------------------
# Hjelpere
# ---------------------------------------------------------------------------------
def _glass_ini_path() -> Path | None:
    sim = detect_sim_root()
    if not sim:
        return None
    p = sim / "glass-cockpit-dlss-fix.ini"
    return p if p.exists() else None


def _read_kv_ini(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if "=" in line and not line.strip().startswith(("#", ";")):
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def _write_kv_ini(path: Path, values: dict[str, str]) -> None:
    path.write_text("\n".join(f"{k}={v}" for k, v in values.items()) + "\n", encoding="utf-8")


def _vd_runtime() -> str | None:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"SOFTWARE\Khronos\OpenXR\1") as k:
            val, _ = winreg.QueryValueEx(k, "ActiveRuntime")
        p = Path(str(val))
        if "virtualdesktop" in p.name.lower():
            return "VDXR"
        if "steamvr" in str(p).lower():
            return "SteamVR"
        return p.name
    except Exception:
        return None


def list_settings() -> list[dict]:
    engine = SettingsEngine()
    return [asdict(d) for d in engine.definitions()]


def get_setting(setting_id: str) -> dict | None:
    for d in list_settings():
        if d["id"] == setting_id:
            return d
    return None
