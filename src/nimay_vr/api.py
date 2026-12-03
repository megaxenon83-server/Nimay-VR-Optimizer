"""Tjenestelag og lokalt API.

Ett sted samler alt DeepSeek (eller GUI-et) kan gjore:
  - lese sanntid og historikk
  - lese/endre alle stottede innstillinger
  - starte/stoppe benchmarks og optimalisering
  - handtere profiler, sikkerhetskopi og rollback
  - eksportere rapport

Eksponeres pa tre mater:
  1. WebBridge  - JS-bro for pywebview-vinduet
  2. HTTP-API   - 127.0.0.1 med token, for DeepSeek og andre verktoy
  3. CLI        - se cli.py
"""
from __future__ import annotations

import json
import os
import secrets
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import __version__, msfs, ofxr, paths
from .benchmark import SCENARIOS, BenchmarkManager
from .optimize import OptimizationSession, build_recommendations
from .settings import SettingsEngine
from .store import Store, compute_stats
from .telemetry import get_telemetry


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class AppService:
    def __init__(self) -> None:
        paths.ensure_dirs()
        self.store = Store()
        self.telemetry = get_telemetry(self.store)
        self.benchmarks = BenchmarkManager(self.store, self.telemetry)
        self.optimizer = OptimizationSession(self.store, self.telemetry, self.benchmarks)
        self.settings = SettingsEngine()
        self.token = self._load_token()

    # -- token -------------------------------------------------------------------
    def _load_token(self) -> str:
        try:
            if paths.TOKEN_PATH.exists():
                t = paths.TOKEN_PATH.read_text(encoding="utf-8").strip()
                if t:
                    return t
            t = secrets.token_urlsafe(32)
            paths.TOKEN_PATH.write_text(t, encoding="utf-8")
            return t
        except Exception:
            return secrets.token_urlsafe(32)

    # -- oversikt ----------------------------------------------------------------
    def overview(self) -> dict:
        avail = self.telemetry.availability()
        sim = msfs.sim_info()
        dlss = msfs.dlss_info()
        conflicts = self.settings.conflicts()
        benches = self.store.list_benchmarks(5)
        changes = self.store.list_changes(8)
        recs = build_recommendations(self.store, window=60)
        return {
            "app": {"name": "Nimay VR Optimizer", "version": __version__, "now": _now()},
            "availability": avail,
            "sim": sim,
            "dlss": dlss,
            "ofxr": {"tray": ofxr.tray_running(), "install": str(ofxr.install_path() or ""),
                     "status": ofxr.read_status(), "profiles": ofxr.profiles()},
            "virtual_desktop": _vd_summary(),
            "conflicts": conflicts,
            "hygiene": self.telemetry.hygiene(),
            "counts": {"benchmarks": len(benches), "changes": len(changes),
                       "profiles": len(self.store.list_profiles())},
            "recent_benchmarks": benches,
            "recent_changes": changes,
            "recommendations": recs[:4],
            "app_resources": self.telemetry.app_resource_usage(),
            "support": {
                "api_token_path": str(paths.TOKEN_PATH),
                "db_path": str(paths.DB_PATH),
                "backup_dir": str(paths.BACKUP_DIR),
            },
            "scenarios": SCENARIOS,
        }

    def status(self) -> dict:
        """Kort status for CLI/API."""
        avail = self.telemetry.availability()
        st = ofxr.read_status()
        return {
            "version": __version__,
            "telemetry_running": avail["telemetry_running"],
            "logging": avail["logging"],
            "msfs_running": bool(avail["msfs_pid"]),
            "vr_session": avail["vr_session"],
            "vr_runtime": avail["vr_runtime"],
            "ofxr_armed": avail["ofxr_armed"],
            "multiplier": avail["ofxr_multiplier"],
            "native_fps": st.get("app_fps"),
            "output_fps": st.get("output_fps"),
            "display_hz": st.get("display_hz"),
            "latency_ms": st.get("latency_ms"),
            "gpu": avail["gpu_name"],
            "gpu_nvml": avail["gpu_nvml"],
            "conflicts": len(self.settings.conflicts()),
            "benchmark_active": self.benchmarks.active_id,
            "optimizer_state": self.optimizer.state,
            "hygiene": self.telemetry.hygiene(),
        }

    # -- telemetri ---------------------------------------------------------------
    def telemetry_latest(self) -> dict:
        return self.telemetry.latest()

    def telemetry_series(self, limit: int = 300) -> dict:
        return self.telemetry.series(int(limit))

    def telemetry_availability(self) -> dict:
        return self.telemetry.availability()

    def logging_start(self, aircraft: str = "", airport: str = "", weather: str = "",
                      phase: str = "") -> dict:
        fid = self.telemetry.begin_logging(aircraft, airport, weather, phase)
        return {"ok": True, "flight_id": fid}

    def logging_stop(self, notes: str = "") -> dict:
        fid = self.telemetry.end_logging(notes)
        return {"ok": fid is not None, "flight_id": fid}

    # -- innstillinger -----------------------------------------------------------
    def settings_list(self) -> list[dict]:
        return [self._dto(d) for d in self.settings.definitions()]

    def _dto(self, d) -> dict:
        return {
            "id": d.id, "group": d.group, "label": d.label, "description": d.description,
            "kind": d.kind, "allowed": d.allowed, "minimum": d.minimum, "maximum": d.maximum,
            "default": d.default, "requires_restart": d.requires_restart, "impact": d.impact,
            "scope": d.scope, "current": d.current, "error": d.error,
            "rationale": d.rationale, "compatibility": d.compatibility,
            "persistent": getattr(d, "persistent", True),
        }

    def setting_get(self, setting_id: str) -> dict | None:
        for d in self.settings.definitions():
            if d.id == setting_id:
                return self._dto(d)
        return None

    def setting_set(self, setting_id: str, value: str, actor: str = "DeepSeek",
                    reason: str = "") -> dict:
        res = self.settings.set(setting_id, value, actor)
        if res.get("ok"):
            self.store.record_change(actor, "settings", setting_id, str(res.get("old")),
                                     str(res.get("new")), reason or "Endret via API",
                                     bool(res.get("verified")), res.get("backup"))
        return res

    def conflicts(self) -> list[dict]:
        return self.settings.conflicts()

    def hygiene(self) -> dict:
        """Oekt-hygiene: kan maalingen stole paa?"""
        return self.telemetry.hygiene()

    # -- VR-klar (forhaandssjekk) ------------------------------------------------
    def preflight(self, require_session: bool = False) -> dict:
        """Samlet forhaandssjekk: VRAM-konkurrenter, OFXR-lag, VD-tilkobling, hygiene.

        Alle sjekkene er begrunnet i faktiske feil som odela maalinger, se
        docs/FASE1-RAPPORT.md §7B.
        """
        from . import preflight as pf

        return pf.run(telemetry=self.telemetry, nvml=self.telemetry._nvml,
                      require_session=require_session)

    def preflight_kill(self) -> dict:
        """Stopper kjente VRAM-konkurrenter. Eksplisitt handling, aldri automatisk."""
        from . import preflight as pf

        result = pf.kill_competitors()
        result["after"] = pf.run(telemetry=self.telemetry, nvml=self.telemetry._nvml)
        return result

    def preflight_start_ofxr(self) -> dict:
        """Starter OFXR Bridge slik at OpenXR-laget blir registrert."""
        from . import preflight as pf

        return pf.start_ofxr_tray()

    def preflight_autostart(self) -> dict:
        """Autostart-oppforinger som starter kjente VRAM-konkurrenter."""
        from . import preflight as pf

        return {"ok": True, "entries": pf.detect_competitor_autostart()}

    def preflight_disable_autostart(self, name: str, kind: str) -> dict:
        """Deaktiverer én autostart-oppforing (reverserbart)."""
        from . import preflight as pf

        result = pf.disable_autostart(name, kind)
        if result.get("ok"):
            # Autostart-endringer skal kunne spores i historikken paa samme maate
            # som innstillingsendringer - de paavirker hva som skjer ved oppstart.
            self.store.record_change(
                "DeepSeek", "autostart", f"{kind}:{name}",
                str(result.get("previous")), str(result.get("now")),
                "VR-klar: autostart som startet VRAM-konkurrent", verified=True)
        return result

    def preflight_restore_autostart(self, name: str, kind: str) -> dict:
        """Setter en autostart-oppforing tilbake."""
        from . import preflight as pf

        result = pf.restore_autostart(name, kind)
        if result.get("ok"):
            self.store.record_change(
                "DeepSeek", "autostart", f"{kind}:{name}",
                "deaktivert", "gjenopprettet",
                "VR-klar: gjenopprettet autostart", verified=True)
        return result

    # -- benchmarks --------------------------------------------------------------
    def benchmark_start(self, name: str, scenario: str = "", aircraft: str = "",
                        airport: str = "", weather: str = "", force: bool = False) -> dict:
        return self.benchmarks.start(name, scenario, aircraft, airport, weather, force=force)

    def benchmark_stop(self, notes: str = "") -> dict:
        return self.benchmarks.stop(notes)

    def benchmark_results(self, limit: int = 50) -> list[dict]:
        return self.benchmarks.results(int(limit))

    def benchmark_compare(self, a: int, b: int) -> dict:
        return self.benchmarks.compare(int(a), int(b))

    # -- profiler ----------------------------------------------------------------
    def profiles_list(self) -> list[dict]:
        return self.store.list_profiles()

    def profile_save(self, name: str, description: str = "") -> dict:
        vals = {d.id: d.current for d in self.settings.definitions() if d.scope == "app"}
        self.store.save_profile(name, vals, description, source="user")
        return {"ok": True, "name": name, "settings": len(vals)}

    def profile_apply(self, name: str, actor: str = "DeepSeek") -> dict:
        prof = self.store.get_profile(name)
        if not prof:
            return {"ok": False, "error": f"Fant ikke profil '{name}'"}
        results = []
        for sid, val in prof["settings"].items():
            if val is None:
                continue
            d = next((x for x in self.settings.definitions() if x.id == sid), None)
            if not d or d.scope != "app":
                continue
            r = self.settings.set(sid, str(val), actor)
            if r.get("ok"):
                self.store.record_change(actor, "profile", sid, str(r.get("old")), str(val),
                                         f"Profil: {name}", True, r.get("backup"))
            results.append({"setting": sid, "ok": r.get("ok"), "error": r.get("error")})
        ok = all(r["ok"] for r in results) if results else False
        return {"ok": ok, "profile": name, "applied": len(results),
                "failed": [r for r in results if not r["ok"]]}

    def profile_compare(self, a: str, b: str) -> dict:
        pa, pb = self.store.get_profile(a), self.store.get_profile(b)
        if not pa or not pb:
            return {"ok": False, "error": "Fant ikke begge profiler"}
        keys = sorted(set(pa["settings"]) | set(pb["settings"]))
        diffs = [{"setting": k, "a": pa["settings"].get(k), "b": pb["settings"].get(k)}
                 for k in keys if pa["settings"].get(k) != pb["settings"].get(k)]
        return {"ok": True, "a": a, "b": b, "differences": diffs, "count": len(diffs)}

    # -- optimalisering ----------------------------------------------------------
    def recommendations(self) -> list[dict]:
        recs = build_recommendations(self.store, window=120)
        for r in recs:
            if r.get("setting"):
                self.store.add_recommendation(
                    r.get("severity", "info"), r["setting"], str(r.get("current")),
                    str(r.get("suggested")), r.get("rationale", ""),
                    r.get("expected", ""), r.get("verify", ""))
        return recs

    def optimize_start(self, **kw) -> dict:
        return self.optimizer.start(**kw)

    def optimize_stop(self) -> dict:
        return self.optimizer.stop()

    def optimize_status(self) -> dict:
        return self.optimizer.status()

    # -- historikk ---------------------------------------------------------------
    def history_changes(self, limit: int = 200) -> list[dict]:
        return self.store.list_changes(int(limit))

    def history_flights(self, limit: int = 100) -> list[dict]:
        return self.store.list_flights(int(limit))

    def history_flight_stats(self, flight_id: int) -> dict:
        return self.store.stats_for_flight(int(flight_id))

    # -- rollback ----------------------------------------------------------------
    def rollback_last(self) -> dict:
        ch = self.store.last_change()
        if not ch:
            return {"ok": False, "error": "Ingen endringer aa reversere"}
        return self._rollback(ch)

    def rollback_change(self, change_id: int) -> dict:
        ch = next((c for c in self.store.list_changes(500) if c["id"] == int(change_id)), None)
        if not ch:
            return {"ok": False, "error": f"Fant ikke endring {change_id}"}
        return self._rollback(ch)

    def _rollback(self, ch: dict) -> dict:
        sid = ch.get("setting")
        old = ch.get("old_value")
        if not sid or old is None:
            return {"ok": False, "error": "Endringen mangler nok informasjon til aa reverseres"}
        res = self.settings.set(sid, str(old), actor="DeepSeek-rollback")
        if res.get("ok"):
            self.store.record_change("DeepSeek-rollback", "rollback", sid,
                                     str(ch.get("new_value")), str(old),
                                     f"Reverserer endring {ch.get('id')}", True, res.get("backup"))
            self.store.set_change_kept(ch["id"], False)
        return res

    # -- sikkerhetskopi ----------------------------------------------------------
    def backup_create(self, label: str = "") -> dict:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        target = paths.BACKUP_DIR / f"manual-{stamp}{('-' + label) if label else ''}"
        target.mkdir(parents=True, exist_ok=True)
        copied = []
        for src in (paths.MSFS_USERCFG, paths.OFXR_INI, paths.VD_SETTINGS):
            if src and Path(src).exists():
                import shutil
                dst = target / Path(src).name
                shutil.copy2(src, dst)
                copied.append(str(dst))
        return {"ok": True, "path": str(target), "files": copied}

    def backups_list(self) -> list[dict]:
        out = []
        if paths.BACKUP_DIR.exists():
            for d in sorted(paths.BACKUP_DIR.iterdir(), reverse=True):
                if d.is_dir():
                    files = list(d.glob("*"))
                    out.append({"name": d.name, "path": str(d),
                                "files": len(files),
                                "when": datetime.fromtimestamp(d.stat().st_mtime).isoformat(timespec="seconds")})
        return out[:100]

    # -- rapport -----------------------------------------------------------------
    def report(self, save: bool = True) -> dict:
        ov = self.overview()
        benches = self.store.list_benchmarks(20)
        changes = self.store.list_changes(50)
        recs = self.recommendations()
        lines = [
            "# Nimay VR Optimizer - rapport",
            "",
            f"Generert: {_now()}  |  Versjon {__version__}",
            "",
            "## Miljo",
            f"- MSFS: {ov['sim'].get('exe_version')} (build {ov['sim'].get('steam_build_id')})",
            f"- DLSS SR: {ov['dlss'].get('sr_version')}   DLSS-G: {ov['dlss'].get('fg_version')}",
            f"- GPU: {ov['availability'].get('gpu_name')} (NVML: {ov['availability'].get('gpu_nvml')})",
            f"- OFXR: build {(ov['ofxr']['status'] or {}).get('build')}  multiplikator "
            f"{(ov['ofxr']['status'] or {}).get('multiplier')}",
            f"- VR-sesjon: {ov['availability'].get('vr_session')}  runtime "
            f"{ov['availability'].get('vr_runtime')}",
            "",
            "## Konflikter",
        ]
        lines += [f"- [{c['severity']}] {c['title']}: {c['detail']}" for c in ov["conflicts"]] or ["- Ingen"]
        lines += ["", "## Anbefalinger"]
        lines += [f"- [{r.get('severity')}] {r.get('title')}: {r.get('rationale')}" for r in recs] or ["- Ingen"]
        lines += ["", "## Benchmarks"]
        for b in benches:
            m = b.get("metrics") or {}
            lines.append(f"- #{b['id']} {b['name']} ({b.get('verdict')}): "
                         f"native {m.get('native_fps_avg')} / levert {m.get('output_fps_avg')} FPS, "
                         f"latenstid {m.get('latency_avg_ms')} ms")
        if not benches:
            lines.append("- Ingen")
        lines += ["", "## Endringshistorikk"]
        for c in changes[:30]:
            lines.append(f"- {c['ts_utc']} {c['setting']}: {c['old_value']} -> {c['new_value']} "
                         f"(beholdt={c['kept']}, verifisert={c['verified']})")
        if not changes:
            lines.append("- Ingen")
        text = "\n".join(lines)
        out = {"ok": True, "markdown": text}
        if save:
            paths.ensure_dirs()
            p = paths.REPORT_DIR / f"rapport-{datetime.now().strftime('%Y%m%d-%H%M%S')}.md"
            p.write_text(text, encoding="utf-8")
            out["path"] = str(p)
        return out

    # -- komponentstatus ---------------------------------------------------------
    def glass_status(self) -> dict:
        """Status for Glass Cockpit DLSS Fix: installert variant, ini, statusfil, logg."""
        out = {"installed": False, "variant": None, "ini": None, "status_text": None,
               "log_tail": [], "log_path": None}
        sim = paths.detect_sim_root()
        if not sim:
            return out
        dx = sim / "dxgi.dll"
        addon = sim / "glass-cockpit-dlss-fix.addon64"
        ini = sim / "glass-cockpit-dlss-fix.ini"
        stat = sim / "glass-cockpit-dlss-fix-status.txt"
        log = sim / "glass-cockpit-dlss-fix.log"
        if addon.exists():
            out.update(installed=True, variant="reshade-addon")
        elif dx.exists() and ini.exists():
            out.update(installed=True, variant="standalone (dxgi.dll)")
        if ini.exists():
            out["ini"] = str(ini)
        if stat.exists():
            try:
                out["status_text"] = stat.read_text(encoding="utf-8", errors="replace")
            except Exception:
                pass
        if log.exists():
            out["log_path"] = str(log)
            try:
                lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
                out["log_tail"] = lines[-40:]
            except Exception:
                pass
        return out

    def optishade_status(self) -> dict:
        """Er OptiShade installert, eller bare lastet ned?"""
        la = Path(os.environ.get("LOCALAPPDATA", ""))
        installed = None
        for cand in (la / "Programs" / "OptiShade", la / "OptiShade",
                     Path(r"C:\Program Files\OptiShade")):
            if cand.exists():
                installed = str(cand)
                break
        installer = paths.PROJECT_ROOT / "vendor" / "downloads" / "OptiShade-Installer-1.0.88.exe"
        return {
            "installed": bool(installed),
            "install_path": installed,
            "installer_downloaded": installer.exists(),
            "installer_path": str(installer) if installer.exists() else None,
            "installer_signed": False,
            "note": "Installasjonsprogrammet er usignert og krever interaktiv EULA-godkjenning. "
                    "Det maa derfor kjoeres av brukeren.",
        }

    # -- dispatch ----------------------------------------------------------------
    def dispatch(self, method: str, params: dict | None = None):
        params = params or {}
        fn = getattr(self, method, None)
        if fn is None or method.startswith("_"):
            raise KeyError(f"Ukjent metode: {method}")
        return fn(**params)

    def help(self) -> dict:
        methods = []
        for name in dir(self):
            if name.startswith("_") or name in ("token", "dispatch", "help"):
                continue
            fn = getattr(self, name)
            if callable(fn):
                import inspect
                try:
                    sig = str(inspect.signature(fn))
                except Exception:
                    sig = "(...)"
                methods.append({"method": name, "signature": sig})
        return {"ok": True, "version": __version__,
                "auth": "Send header 'X-Nimay-Token' eller ?token=",
                "methods": sorted(methods, key=lambda m: m["method"])}


def _vd_summary() -> dict:
    try:
        raw = json.loads(paths.VD_SETTINGS.read_text(encoding="utf-8"))
        return {
            "settings_path": str(paths.VD_SETTINGS),
            "preferred_codec": raw.get("PreferredCodec"),
            "openxr_runtime": raw.get("OpenXRRuntime"),
            "last_connect": raw.get("LastConnectDate"),
            "streamer_version": msfs.file_version(paths.VD_STREAMER) if paths.VD_STREAMER.exists() else None,
            "note": "Disse verdiene er numeriske enums fra Virtual Desktop og maa bekreftes i GUI.",
        }
    except Exception as exc:
        return {"error": str(exc), "settings_path": str(paths.VD_SETTINGS)}


# ---------------------------------------------------------------------------------
# WebView-bro
# ---------------------------------------------------------------------------------
class WebBridge:
    def __init__(self, service: AppService) -> None:
        self.service = service

    def call(self, method: str, params: dict | None = None):
        try:
            return {"ok": True, "result": self.service.dispatch(method, params)}
        except Exception as exc:
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    def help(self):
        return self.service.help()


# ---------------------------------------------------------------------------------
# HTTP-API
# ---------------------------------------------------------------------------------
def make_handler(service: AppService):
    class Handler(BaseHTTPRequestHandler):
        server_version = f"NimayVROptimizer/{__version__}"

        def _send(self, code: int, payload: dict) -> None:
            body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _authorized(self, query: dict) -> bool:
            token = self.headers.get("X-Nimay-Token") or (query.get("token") or [None])[0]
            return bool(token) and token == service.token

        def log_message(self, fmt, *args):  # demp logging
            pass

        def do_GET(self) -> None:
            u = urlparse(self.path)
            q = parse_qs(u.query)
            if u.path == "/health":
                self._send(200, {"ok": True, "version": __version__})
                return
            if not self._authorized(q):
                self._send(401, {"ok": False, "error": "Ugyldig eller manglende token"})
                return
            if u.path in ("/api/help", "/help"):
                self._send(200, service.help())
                return
            method = u.path.strip("/").replace("api/", "").replace("/", "_")
            params = {k: v[0] for k, v in q.items() if k != "token"}
            try:
                self._send(200, {"ok": True, "result": service.dispatch(method, params)})
            except Exception as exc:
                self._send(400, {"ok": False, "error": str(exc)})

        def do_POST(self) -> None:
            u = urlparse(self.path)
            q = parse_qs(u.query)
            if not self._authorized(q):
                self._send(401, {"ok": False, "error": "Ugyldig eller manglende token"})
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
                payload = json.loads(self.rfile.read(length) or b"{}")
            except Exception:
                self._send(400, {"ok": False, "error": "Ugyldig JSON"})
                return
            method = payload.get("method") or u.path.strip("/").replace("api/", "")
            params = payload.get("params") or {}
            try:
                self._send(200, {"ok": True, "result": service.dispatch(method, params)})
            except Exception as exc:
                self._send(400, {"ok": False, "error": str(exc)})

    return Handler


def serve(service: AppService, host: str = "127.0.0.1", port: int = 7767,
          background: bool = True):
    httpd = ThreadingHTTPServer((host, port), make_handler(service))
    if background:
        t = threading.Thread(target=httpd.serve_forever, name="nimay-api", daemon=True)
        t.start()
        return httpd
    httpd.serve_forever()
    return httpd


# ---------------------------------------------------------------------------------
# Klient: bruker kjoerende tjeneste naar den finnes, ellers lokal prosess
# ---------------------------------------------------------------------------------
class HttpProxy:
    """Sender kall til en kjoerende Nimay-tjeneste over HTTP.

    Noedvendig fordi hver CLI-kommando er en egen prosess: en benchmark som
    startes i én kommando maa leves i tjenesteprosessen, ikke i CLI-prosessen.
    """

    def __init__(self, token: str, host: str = "127.0.0.1", port: int = 7767) -> None:
        self.token = token
        self.host = host
        self.port = port

    def _url(self, path: str = "/api/call") -> str:
        return f"http://{self.host}:{self.port}{path}"

    def dispatch(self, method: str, params: dict | None = None):
        import urllib.error
        import urllib.request
        body = json.dumps({"method": method, "params": params or {}}).encode()
        req = urllib.request.Request(
            self._url(), data=body, method="POST",
            headers={"Content-Type": "application/json", "X-Nimay-Token": self.token})
        with urllib.request.urlopen(req, timeout=60) as resp:
            payload = json.loads(resp.read() or b"{}")
        if not payload.get("ok"):
            raise RuntimeError(payload.get("error", "ukjent feil fra tjenesten"))
        return payload.get("result")

    def alive(self) -> bool:
        import urllib.request
        try:
            with urllib.request.urlopen(self._url("/health"), timeout=2) as resp:
                return resp.status == 200
        except Exception:
            return False


def open_client(port: int = 7767):
    """Returnerer (klient, er_ekstern). Bruker kjoerende tjeneste hvis den svarer."""
    token = ""
    try:
        if paths.TOKEN_PATH.exists():
            token = paths.TOKEN_PATH.read_text(encoding="utf-8").strip()
    except Exception:
        pass
    if token:
        proxy = HttpProxy(token, port=port)
        if proxy.alive():
            return proxy, True
    return AppService(), False
