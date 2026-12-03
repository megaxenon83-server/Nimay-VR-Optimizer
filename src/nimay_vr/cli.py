"""Kommandolinje for Nimay VR Optimizer.

Snakker automatisk med en kjoerende Nimay-tjeneste (GUI eller `serve`) hvis den
finnes - ellers kjoerer den lokalt i denne prosessen.

Eksempler:
  vr-optimizer status
  vr-optimizer telemetry live
  vr-optimizer settings list
  vr-optimizer settings set msfs.Video.DLSSModeVR PERFORMANCE
  vr-optimizer benchmark start --name "Gate ENGM" --seconds 60
  vr-optimizer benchmark results
  vr-optimizer profile apply Balansert
  vr-optimizer optimize start --steps 3 --seconds 60
  vr-optimizer rollback
  vr-optimizer report
  vr-optimizer serve --port 7767
"""
from __future__ import annotations

import argparse
import json
import sys
import time

from . import __version__


def _out(data, as_json: bool) -> None:
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2, default=str))
        return
    if isinstance(data, str):
        print(data); return
    if isinstance(data, dict):
        for k, v in data.items():
            if isinstance(v, (dict, list)):
                print(f"{k}: {json.dumps(v, ensure_ascii=False, default=str)}")
            else:
                print(f"{k}: {v}")
        return
    if isinstance(data, list):
        if not data:
            print("(tomt)"); return
        if isinstance(data[0], dict):
            keys = list(data[0].keys())
            print(" | ".join(keys))
            for row in data:
                print(" | ".join(str(row.get(k, "")) for k in keys))
            return
    print(data)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="vr-optimizer", description="Nimay VR Optimizer CLI")
    p.add_argument("--json", action="store_true", help="Skriv JSON")
    p.add_argument("--port", type=int, default=7767, help="Port for kjoerende tjeneste")
    p.add_argument("--version", action="version", version=f"Nimay VR Optimizer {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status", help="Kort status")
    sub.add_parser("overview", help="Full oversikt")
    sub.add_parser("recommend", help="Anbefalinger basert paa maalinger")
    sub.add_parser("conflicts", help="Konfliktdeteksjon")
    sub.add_parser("ui", help="Aapne Windows-grensesnittet")

    t = sub.add_parser("telemetry", help="Sanntidsmaalinger")
    tsub = t.add_subparsers(dest="sub", required=True)
    tsub.add_parser("latest")
    live = tsub.add_parser("live")
    live.add_argument("--seconds", type=int, default=0, help="0 = til Ctrl+C")

    s = sub.add_parser("settings", help="Innstillinger")
    ssub = s.add_subparsers(dest="sub", required=True)
    ssub.add_parser("list")
    g = ssub.add_parser("get"); g.add_argument("id")
    st = ssub.add_parser("set"); st.add_argument("id"); st.add_argument("value")
    st.add_argument("--reason", default="")

    b = sub.add_parser("benchmark", help="Benchmark")
    bsub = b.add_subparsers(dest="sub", required=True)
    bs = bsub.add_parser("start")
    bs.add_argument("--name", required=True)
    bs.add_argument("--scenario", default="")
    bs.add_argument("--aircraft", default="")
    bs.add_argument("--airport", default="")
    bs.add_argument("--weather", default="")
    bs.add_argument("--seconds", type=int, default=60,
                    help="Varighet naar tjenesten ikke kjoerer (0 = start og returner)")
    bs.add_argument("--force", action="store_true",
                    help="Maal selv om oekten er forurenset (VR-vekslinger/lav VRAM)")
    bsub.add_parser("stop")
    br = bsub.add_parser("results"); br.add_argument("--limit", type=int, default=20)
    bc = bsub.add_parser("compare"); bc.add_argument("a", type=int); bc.add_argument("b", type=int)

    pr = sub.add_parser("profile", help="Profiler")
    psub = pr.add_subparsers(dest="sub", required=True)
    psub.add_parser("list")
    ps = psub.add_parser("save"); ps.add_argument("name"); ps.add_argument("--description", default="")
    pa = psub.add_parser("apply"); pa.add_argument("name")
    pc = psub.add_parser("compare"); pc.add_argument("a"); pc.add_argument("b")

    o = sub.add_parser("optimize", help="AI-optimalisering")
    osub = o.add_subparsers(dest="sub", required=True)
    os_ = osub.add_parser("start")
    os_.add_argument("--steps", type=int, default=3)
    os_.add_argument("--seconds", type=int, default=60)
    os_.add_argument("--scenario", default="")
    os_.add_argument("--aircraft", default="")
    os_.add_argument("--airport", default="")
    os_.add_argument("--weather", default="")
    os_.add_argument("--min-improvement", type=float, default=2.0)
    os_.add_argument("--wait", action="store_true", help="Folg til oekten er ferdig")
    osub.add_parser("stop")
    osub.add_parser("status")

    r = sub.add_parser("rollback", help="Reverser siste endring")
    r.add_argument("--change", type=int, default=0)

    sub.add_parser("report", help="Generer rapport")
    sub.add_parser("backup", help="Lag sikkerhetskopi")
    sub.add_parser("backups", help="List sikkerhetskopier")

    pf = sub.add_parser("preflight", help="VR-klar: forhaandssjekk for en VR-maaling")
    pf.add_argument("--measure", action="store_true",
                    help="Krev aktiv VR-sesjon (bruk rett for en maaling)")
    pf.add_argument("--kill", action="store_true",
                    help="Stopp kjente VRAM-konkurrenter (LLM-server, Android-emulator)")
    pf.add_argument("--start-ofxr", action="store_true",
                    help="Start OFXR Bridge slik at OpenXR-laget blir registrert")
    pf.add_argument("--autostart", action="store_true",
                    help="List autostart som starter VRAM-konkurrenter")
    pf.add_argument("--disable-autostart", metavar="NAVN",
                    help="Deaktiver en autostart-oppforing (reverserbart)")
    pf.add_argument("--restore-autostart", metavar="NAVN",
                    help="Sett en deaktivert autostart-oppforing tilbake")
    pf.add_argument("--autostart-kind", choices=["task", "run"], default="task",
                    help="Type oppforing for --disable-autostart/--restore-autostart")

    sv = sub.add_parser("serve", help="Start lokalt HTTP-API (holder tilstand)")
    sv.add_argument("--port", type=int, default=7767)
    return p


def _print_preflight(result: dict) -> None:
    """Menneskelesbar utskrift av VR-klar-sjekken."""
    print("=== VR-KLAR ===")
    for check in result.get("checks", []):
        mark = "OK  " if check.get("ok") else ("STOPP" if check.get("severity") == "blocker" else "ADVARSEL")
        print(f"[{mark:7}] {check.get('title')}")
        if check.get("detail"):
            print(f"          {check.get('detail')}")
        if not check.get("ok") and check.get("fix"):
            print(f"          Fiks: {check.get('fix')}")
    print()
    print(result.get("summary", ""))
    if not result.get("ok"):
        print("Blokkere: " + ", ".join(b.get("title", "") for b in result.get("blockers", [])))


def _inline_benchmark(call, args, as_json: bool) -> int:
    r = call("benchmark_start", {"name": args.name, "scenario": args.scenario,
                                 "aircraft": args.aircraft, "airport": args.airport,
                                 "weather": args.weather,
                                 "force": getattr(args, "force", False)})
    if not r.get("ok"):
        _out(r, True); return 1
    print(f"Benchmark #{r['benchmark_id']} startet. Maaler i {args.seconds} s ...")
    end = time.time() + args.seconds
    while time.time() < end:
        time.sleep(1)
        left = int(end - time.time())
        if left % 10 == 0 and left > 0:
            print(f"  {left} s igjen ...")
    res = call("benchmark_stop", {})
    _out(res, as_json)
    return 0 if res.get("ok") else 2


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    as_json = args.json

    if args.cmd == "ui":
        from .gui import main as gui_main
        return gui_main()

    if args.cmd == "serve":
        from .api import AppService, serve
        service = AppService()
        print(f"Nimay VR Optimizer API: http://127.0.0.1:{args.port}")
        print(f"Token: {service.token}")
        print("Trykk Ctrl+C for aa stoppe.")
        try:
            serve(service, port=args.port, background=False)
        except KeyboardInterrupt:
            pass
        return 0

    from .api import open_client
    client, remote = open_client(port=args.port)

    def call(method: str, params: dict | None = None):
        return client.dispatch(method, params)

    if args.cmd == "status":     _out(call("status"), as_json); return 0
    if args.cmd == "overview":   _out(call("overview"), as_json); return 0
    if args.cmd == "recommend":  _out(call("recommendations"), as_json); return 0
    if args.cmd == "conflicts":  _out(call("conflicts"), as_json); return 0

    if args.cmd == "preflight":
        if args.kill:
            _out(call("preflight_kill"), as_json); return 0
        if args.start_ofxr:
            _out(call("preflight_start_ofxr"), as_json); return 0
        if args.autostart:
            entries = call("preflight_autostart", {}).get("entries", [])
            if as_json:
                _out(entries, as_json)
            elif not entries:
                print("Ingen autostart-oppforinger som starter kjente VRAM-konkurrenter.")
            else:
                print("Autostart som starter VRAM-konkurrenter:")
                for e in entries:
                    flag = " (deaktivert av appen)" if e.get("disabled_by_app") else ""
                    print(f"  {e['kind']:4} {e['name']} [{e.get('state')}]{flag}")
                    print(f"       {e.get('command')}")
                print("\nDeaktiver med: vr-optimizer preflight --disable-autostart \"<navn>\" "
                      "--autostart-kind task|run")
            return 0
        if args.disable_autostart:
            _out(call("preflight_disable_autostart",
                      {"name": args.disable_autostart, "kind": args.autostart_kind}), as_json)
            return 0
        if args.restore_autostart:
            _out(call("preflight_restore_autostart",
                      {"name": args.restore_autostart, "kind": args.autostart_kind}), as_json)
            return 0
        result = call("preflight", {"require_session": args.measure})
        if as_json:
            _out(result, as_json)
        else:
            _print_preflight(result)
        return 0 if result.get("ok") else 1

    if args.cmd == "telemetry":
        if args.sub == "latest":
            _out(call("telemetry_latest"), as_json); return 0
        limit = args.seconds; start = time.time()
        try:
            while True:
                s = call("telemetry_latest") or {}
                print(f"{s.get('ts_utc','')}  native={s.get('native_fps')}  "
                      f"levert={s.get('output_fps')}  x{s.get('multiplier')}  "
                      f"Hz={s.get('display_hz')}  lat={s.get('latency_ms')}ms  "
                      f"GPU={s.get('gpu_util')}%  VRAM={s.get('vram_used_mb')}MB  "
                      f"CPU={s.get('cpu_pct')}%")
                time.sleep(1)
                if limit and (time.time() - start) >= limit:
                    break
        except KeyboardInterrupt:
            pass
        return 0

    if args.cmd == "settings":
        if args.sub == "list":
            rows = [{"id": d["id"], "group": d["group"], "current": d["current"],
                     "scope": d["scope"], "impact": d["impact"]} for d in call("settings_list")]
            _out(rows, as_json); return 0
        if args.sub == "get":
            _out(call("setting_get", {"setting_id": args.id}), as_json); return 0
        if args.sub == "set":
            _out(call("setting_set", {"setting_id": args.id, "value": args.value,
                                      "reason": args.reason}), as_json); return 0

    if args.cmd == "benchmark":
        if args.sub == "start":
            if remote or args.seconds <= 0:
                _out(call("benchmark_start", {"name": args.name, "scenario": args.scenario,
                                              "aircraft": args.aircraft, "airport": args.airport,
                                              "weather": args.weather,
                                              "force": args.force}), as_json)
                if remote:
                    print("Benchmark kjorer i tjenesten. Stopp med: vr-optimizer benchmark stop")
                return 0
            return _inline_benchmark(call, args, as_json)
        if args.sub == "stop":
            _out(call("benchmark_stop", {}), as_json); return 0
        if args.sub == "results":
            _out(call("benchmark_results", {"limit": args.limit}), as_json); return 0
        if args.sub == "compare":
            _out(call("benchmark_compare", {"a": args.a, "b": args.b}), as_json); return 0

    if args.cmd == "profile":
        if args.sub == "list":
            _out([{"name": p["name"], "builtin": p["builtin"], "settings": len(p["settings"])}
                  for p in call("profiles_list")], as_json); return 0
        if args.sub == "save":
            _out(call("profile_save", {"name": args.name, "description": args.description}),
                 as_json); return 0
        if args.sub == "apply":
            _out(call("profile_apply", {"name": args.name}), as_json); return 0
        if args.sub == "compare":
            _out(call("profile_compare", {"a": args.a, "b": args.b}), as_json); return 0

    if args.cmd == "optimize":
        if args.sub == "start":
            r = call("optimize_start", {"max_steps": args.steps, "measure_seconds": args.seconds,
                                        "scenario": args.scenario, "aircraft": args.aircraft,
                                        "airport": args.airport, "weather": args.weather,
                                        "min_improvement_pct": args.min_improvement})
            _out(r, as_json)
            if not r.get("ok"):
                return 2
            if args.wait:
                last = None
                while True:
                    st = call("optimize_status")
                    if st.get("current_step") and st["current_step"] != last:
                        last = st["current_step"]; print(f"  {last}")
                    if not st.get("running"):
                        print(json.dumps(st, ensure_ascii=False, indent=2, default=str))
                        break
                    time.sleep(2)
            return 0
        if args.sub == "stop":
            _out(call("optimize_stop"), as_json); return 0
        if args.sub == "status":
            _out(call("optimize_status"), as_json); return 0

    if args.cmd == "rollback":
        _out(call("rollback_change", {"change_id": args.change}) if args.change
             else call("rollback_last"), as_json); return 0
    if args.cmd == "report":
        res = call("report", {"save": True})
        if as_json:
            _out(res, True)
        else:
            print(res["markdown"])
            if res.get("path"):
                print(f"\nLagret: {res['path']}")
        return 0
    if args.cmd == "backup":
        _out(call("backup_create"), as_json); return 0
    if args.cmd == "backups":
        _out(call("backups_list"), as_json); return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
