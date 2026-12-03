"""Anbefalingsmotor og automatisk optimaliseringssloyfe.

Anbefalingene er regelbaserte og bygger KUN paa faktiske maalinger.
Hver anbefaling forklarer hvorfor, forventet effekt og hvordan den verifiseres.

Optimaliseringssloyfen (AI-optimalisering) kjorer en kontrollert syklus:
  maal -> finn flaskehals -> foreslaa -> ta sikkerhetskopi -> endre -> verifiser
  -> maal paa nytt -> sammenlign -> behold eller reverser -> neste
med testbudsjett, tidsgrense og tydelig stoppmekanisme.
"""
from __future__ import annotations

import threading
import time
from datetime import datetime, timezone

from . import msfs, ofxr
from .benchmark import BenchmarkManager
from .settings import SettingsEngine
from .store import Store, compute_stats, now_utc


# ---------------------------------------------------------------------------------
# Anbefalinger
# ---------------------------------------------------------------------------------
def build_recommendations(store: Store, window: int = 120) -> list[dict]:
    """Analyserer de siste maalingene og returnerer konkrete anbefalinger."""
    rows = store.recent_samples(window)
    st = ofxr.read_status()
    recs: list[dict] = []
    if not rows:
        return [{
            "severity": "info", "setting": None, "title": "Ingen maalinger enna",
            "rationale": "Start logging eller en benchmark for aa faa grunnlag for anbefalinger.",
            "expected": "", "verify": "",
        }]

    stats = compute_stats(rows)
    engine = SettingsEngine()
    defs = {d.id: d for d in engine.definitions()}

    def current(sid: str) -> str | None:
        d = defs.get(sid)
        if not d:
            return None
        return d.current

    def add(sev, title, sid, suggested, why, expected, verify):
        recs.append({
            "severity": sev, "title": title, "setting": sid,
            "current": current(sid) if sid else None,
            "suggested": suggested, "rationale": why, "expected": expected, "verify": verify,
        })

    mult = st.get("multiplier") or 3
    hz = st.get("display_hz")
    native = stats.get("native_fps_avg")
    output = stats.get("output_fps_avg")
    ratio = stats.get("delivery_ratio_avg")
    gpu = stats.get("gpu_util_avg")
    vram = stats.get("vram_avg_mb")
    vram_total = None
    for r in reversed(rows):
        if r.get("vram_total_mb"):
            vram_total = r["vram_total_mb"]
            break
    p1 = stats.get("native_fps_p1_low")
    latency = stats.get("latency_avg_ms")

    # 1. Frame generation leverer ikke det den skal
    if output and native and mult:
        expected_out = native * mult
        if output < expected_out * 0.90:
            add("high", "Frame Generation leverer for faa bilder",
                "msfs.Video.DLSSModeVR", "PERFORMANCE" if current("msfs.Video.DLSSModeVR") != "PERFORMANCE" else "DLAA",
                f"Spillet gir {native:.1f} FPS, som med {mult}x skal gi ca. {expected_out:.0f} FPS, "
                f"men headsettet faar {output:.1f}. GPU rekker ikke aa generere alle bildene.",
                "Mer GPU-tid per bilde, hoyere levert FPS.",
                "Se at output_fps naermer seg native_fps x multiplikator i status.json.")

    # 2. GPU-bundet
    if gpu is not None and gpu >= 92:
        add("high", "GPU er flaskehalsen",
            "msfs.GraphicsVR.VolumetricClouds.Quality", "1",
            f"GPU-bruk er {gpu:.0f} %. Skyer er den storste enkeltkostnaden i vaer og horisont.",
            "Lavere GPU-frametime, mer hoderoom til 3x FG.",
            "GPU-bruk faller og output_fps stiger uten at native FPS faller.")
        add("medium", "Vurder lavere refleksjoner",
            "msfs.GraphicsVR.SSR.Quality", "0",
            "Skjermromsrefleksjoner koster GPU og er lite synlig i cockpit.",
            "Noen faa prosent lavere GPU-tid.", "Sammenlign GPU-frametime for/etter.")

    # 3. VRAM
    if vram and vram_total and vram / vram_total > 0.92:
        add("high", "VRAM er nesten full",
            "msfs.GraphicsVR.Texture.Quality", "1",
            f"{vram:.0f} av {vram_total:.0f} MB brukt ({vram/vram_total*100:.0f} %). "
            "Full VRAM gir stuttering og falne teksturer.",
            "Mer ledig VRAM, mindre stuttering.",
            "Folg vram_used_mb i sanntid og se etter fall i 1 % low.")

    # 4. CPU-bundet
    cpu = stats.get("cpu_pct_avg")
    if cpu is not None and gpu is not None and cpu > 60 and gpu < 80:
        add("high", "CPU er flaskehalsen",
            "msfs.GraphicsVR.Traffic.AircraftTrafficQuantity", "1",
            f"CPU {cpu:.0f} % mens GPU bare {gpu:.0f} %. Trafikk og LOD koster mest CPU.",
            "Mer stabil frametime, saerlig paa store flyplasser.",
            "Sammenlign native_fps_p1_low for/etter.")
        add("medium", "Vurder lavere objekt-LOD",
            "msfs.GraphicsVR.ObjectsLoD.LoDFactor", "0.750000",
            "Objekt-LOD er tungt for CPU paa store flyplasser.",
            "Faerre CPU-topper ved innflyging.", "Se p99 frametime.")

    # 5. Stuttering
    if native and p1:
        dip = (native - p1) / native * 100
        if dip > 25:
            add("medium", "Ustabil framerate (stuttering)",
                "msfs.GraphicsVR.OffscreenTerrainPreCaching.Quality", "1",
                f"1 % low er {p1:.1f} mot snitt {native:.1f} FPS - et fall paa {dip:.0f} %. "
                "Dette oppleves som hakkete flyt selv om snittet er bra.",
                "Jevnere frametime, saerlig ved innflyging.",
                "Sammenlign p99 frametime og subjektiv jevnhet.")

    # 6. Latenstid
    if latency and latency > 55:
        add("medium", "Hoy latenstid",
            "ofxr.tray.deep_pipeline", "0",
            f"Rammelatenstid er {latency:.0f} ms. 'Foretrekk FPS' gir jevnere flyt men mer forsinkelse.",
            "Lavere forsinkelse, mulig noe mindre jevn levering.",
            "Folg latency_ms og subjektiv folelse av etterslep.")

    # 7. Cockpit-lesbarhet
    aa = current("msfs.Video.AntiAliasingVR")
    dlss_mode = current("msfs.Video.DLSSModeVR")
    if aa == "DLSS" and dlss_mode in ("PERFORMANCE", "ULTRA_PERFORMANCE"):
        glass = current("glass.enabled")
        if glass != "1":
            add("high", "Cockpit kan bli uskarpt",
                "glass.enabled", "1",
                f"DLSS {dlss_mode} med Glass Cockpit Fix av gir smoring paa PFD/ND/ECAM.",
                "Skarp og lesbar instrumentering uten ytelseskostnad.",
                "Sjekk at PFD-tall er stabile under bevegelse.")

    # 8. Konfigurasjonsfeil
    if current("ofxr.ofxr.nr_enabled") == "1":
        add("high", "Neural Rendering er pa",
            "ofxr.ofxr.nr_enabled", "0",
            "DLSS 5 Neural Rendering er utenfor oppdragets omfang og kan gi ustabilitet.",
            "Fjerner en mulig krasj- og artefaktkilde.", "Bekreft at innstillingen er 0.")

    if not recs:
        recs.append({
            "severity": "info", "title": "Ingen tydelig flaskehals funnet",
            "setting": None,
            "rationale": "Maalingene viser ikke noe entydig problem. Prov et lengre "
                         "scenario eller en mer krevende flyplass for aa avdekke marginer.",
            "expected": "", "verify": "",
        })
    return recs


# ---------------------------------------------------------------------------------
# Automatisk optimalisering
# ---------------------------------------------------------------------------------
class OptimizationSession:
    """Kontrollert optimaliseringssloyfe med budsjett og stop-kriterier."""

    def __init__(self, store: Store, telemetry, benchmarks: BenchmarkManager) -> None:
        self.store = store
        self.telemetry = telemetry
        self.bm = benchmarks
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.state = "idle"          # idle | running | stopping | stopped | error
        self.log: list[dict] = []
        self.current_step = ""
        self.config: dict = {}
        self.steps_done = 0
        self.kept = 0
        self.reverted = 0

    # -- offentlig API -----------------------------------------------------------
    def start(self, max_steps: int = 3, measure_seconds: int = 60,
              scenario: str = "", aircraft: str = "", airport: str = "",
              weather: str = "", min_improvement_pct: float = 2.0) -> dict:
        if self.state in ("running", "stopping"):
            return {"ok": False, "error": "En okt kjorer allerede"}
        if not self.telemetry.running:
            return {"ok": False, "error": "Telemetri kjorer ikke"}
        avail = self.telemetry.availability()
        if not avail.get("vr_session"):
            return {
                "ok": False,
                "error": "Ingen aktiv VR-sesjon. AI-optimalisering krever en ekte VR-sesjon "
                         "slik at faktisk levert VR-FPS kan maales.",
                "availability": avail,
            }
        self._stop.clear()
        self.state = "running"
        self.log = []
        self.steps_done = 0
        self.kept = 0
        self.reverted = 0
        self.config = {"max_steps": max_steps, "measure_seconds": measure_seconds,
                       "scenario": scenario, "aircraft": aircraft, "airport": airport,
                       "weather": weather, "min_improvement_pct": min_improvement_pct}
        self._thread = threading.Thread(target=self._run, name="nimay-optimize", daemon=True)
        self._thread.start()
        return {"ok": True, "state": self.state, "config": self.config}

    def stop(self) -> dict:
        if self.state != "running":
            return {"ok": True, "state": self.state}
        self.state = "stopping"
        self._stop.set()
        return {"ok": True, "state": "stopping", "message": "Stopper etter innevaerende steg"}

    def status(self) -> dict:
        return {
            "state": self.state, "current_step": self.current_step,
            "steps_done": self.steps_done, "kept": self.kept, "reverted": self.reverted,
            "config": self.config, "log": self.log[-60:],
            "running": self.state in ("running", "stopping"),
        }

    # -- intern ------------------------------------------------------------------
    def _log(self, kind: str, message: str, **extra) -> None:
        entry = {"ts": now_utc(), "kind": kind, "message": message}
        entry.update(extra)
        self.log.append(entry)

    def _measure(self, label: str) -> dict:
        self.current_step = f"Maaler: {label}"
        r = self.bm.start(name=label, scenario=self.config["scenario"],
                          aircraft=self.config["aircraft"], airport=self.config["airport"],
                          weather=self.config["weather"])
        if not r.get("ok"):
            return {"ok": False, "error": r.get("error")}
        end = time.time() + self.config["measure_seconds"]
        while time.time() < end and not self._stop.is_set():
            time.sleep(1.0)
        res = self.bm.stop(notes=f"Auto: {label}")
        return res

    def _run(self) -> None:
        engine = SettingsEngine()
        try:
            self._log("start", "Optimaliseringsokt startet", config=self.config)
            base = self._measure("Basislinje")
            if not base.get("ok"):
                self._log("abort", "Basislinje kunne ikke maales", detail=base)
                self.state = "error"
                return
            last = base
            self._log("measure", "Basislinje ferdig", metrics=base.get("metrics"))

            for step in range(1, int(self.config["max_steps"]) + 1):
                if self._stop.is_set():
                    self._log("stop", "Stoppet av bruker")
                    break
                self.steps_done = step
                recs = build_recommendations(self.store, window=max(30, self.config["measure_seconds"]))
                actionable = [r for r in recs if r.get("setting") and r.get("suggested")
                              and r.get("severity") in ("high", "medium")]
                if not actionable:
                    self._log("done", "Ingen flere handlingsbare anbefalinger")
                    break
                rec = actionable[0]
                sid, new_val = rec["setting"], rec["suggested"]
                self.current_step = f"Endrer {sid} -> {new_val}"
                self._log("propose", f"{rec['title']}: {sid} {rec.get('current')} -> {new_val}",
                          why=rec.get("rationale"))

                before = engine.set(sid, new_val, actor="optimaliseringsmotoren")
                if not before.get("ok"):
                    self._log("skip", f"Kunne ikke endre {sid}", detail=before)
                    continue
                change_id = self.store.record_change(
                    "optimaliseringsmotoren", before.get("setting", sid), sid,
                    str(before.get("old")), str(before.get("new")), rec.get("rationale", ""),
                    bool(before.get("verified")), before.get("backup"))
                self._log("applied", f"{sid} satt til {new_val}", change_id=change_id)

                after = self._measure(f"Steg {step}: {sid}={new_val}")
                if not after.get("ok"):
                    self._log("revert", "Ny maaling ugyldig - reverserer", change_id=change_id)
                    engine.set(sid, str(before.get("old")), actor="optimaliseringsmotoren")
                    self.store.set_change_kept(change_id, False)
                    self.reverted += 1
                    continue

                better, detail = self._is_better(last.get("metrics", {}), after.get("metrics", {}))
                if better:
                    self.store.set_change_kept(change_id, True)
                    self.kept += 1
                    self._log("keep", f"Beholdt {sid}={new_val}", detail=detail)
                    last = after
                else:
                    revert = engine.set(sid, str(before.get("old")), actor="optimaliseringsmotoren")
                    self.store.set_change_kept(change_id, False)
                    self.reverted += 1
                    self._log("revert", f"Reverserte {sid} (ingen forbedring)", detail=detail,
                              revert_ok=revert.get("ok"))

            self.state = "stopped"
            self.current_step = ""
            self._log("finish", f"Ferdig: {self.kept} beholdt, {self.reverted} reversert")
        except Exception as exc:
            self.state = "error"
            self.current_step = ""
            self._log("error", f"Uventet feil: {exc}")

    def _is_better(self, a: dict, b: dict) -> tuple[bool, dict]:
        """Sammenligner to maalesett. Krever forbedring i levert FPS eller latenstid
        uten at native FPS eller 1 % low blir vesentlig darligere."""
        thr = float(self.config.get("min_improvement_pct", 2.0)) / 100.0
        out_a, out_b = a.get("output_fps_avg"), b.get("output_fps_avg")
        low_a, low_b = a.get("native_fps_p1_low"), b.get("native_fps_p1_low")
        lat_a, lat_b = a.get("latency_avg_ms"), b.get("latency_avg_ms")
        detail = {"before": {k: a.get(k) for k in ("output_fps_avg", "native_fps_avg",
                                                   "native_fps_p1_low", "latency_avg_ms")},
                  "after": {k: b.get(k) for k in ("output_fps_avg", "native_fps_avg",
                                                  "native_fps_p1_low", "latency_avg_ms")}}
        if not out_a or not out_b:
            detail["reason"] = "Mangler levert VR-FPS i en av maalingene"
            return False, detail
        out_gain = (out_b - out_a) / out_a
        low_penalty = 0.0 if not (low_a and low_b) else (low_b - low_a) / low_a
        lat_gain = 0.0 if not (lat_a and lat_b) else (lat_a - lat_b) / lat_a
        detail["output_gain_pct"] = round(out_gain * 100, 2)
        detail["p1_low_change_pct"] = round(low_penalty * 100, 2)
        detail["latency_gain_pct"] = round(lat_gain * 100, 2)
        ok = (out_gain >= thr and low_penalty > -0.05) or (lat_gain >= thr and out_gain > -0.02)
        detail["reason"] = ("Forbedring over terskel" if ok else
                            "Forbedring under terskel eller 1 % low ble darligere")
        return ok, detail
