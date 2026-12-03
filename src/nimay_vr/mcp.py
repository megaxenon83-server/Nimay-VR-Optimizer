"""MCP-server (Model Context Protocol) over stdio for Nimay VR Optimizer.

Gjor det mulig for en MCP-klient (f.eks. DeepSeek Harness) aa styre appen
direkte med verktoykall, uten aa skrive HTTP-kode selv.

Kjor:  python -m nimay_vr.mcp
Protokoll: JSON-RPC 2.0, ett objekt per linje paa stdin/stdout.
"""
from __future__ import annotations

import json
import sys

from . import __version__
from .api import open_client

TOOLS = [
    {"name": "vr_status", "description": "Kort status: VR-sesjon, OFXR, multiplikator, konflikter.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "vr_telemetry", "description": "Siste maaling: native FPS, levert VR-FPS, GPU, VRAM, latenstid.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "vr_settings_list", "description": "Alle stottede innstillinger med naavaerende verdi og omfang.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "vr_setting_set", "description": "Endre en innstilling og verifiser at den faktisk ble satt.",
     "inputSchema": {"type": "object", "properties": {
         "setting_id": {"type": "string"}, "value": {"type": "string"},
         "reason": {"type": "string"}}, "required": ["setting_id", "value"]}},
    {"name": "vr_conflicts", "description": "Konfliktdeteksjon mellom komponenter.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "vr_benchmark_start", "description": "Start en maaling. Krever VR-sesjon for gyldig resultat.",
     "inputSchema": {"type": "object", "properties": {
         "name": {"type": "string"}, "scenario": {"type": "string"},
         "aircraft": {"type": "string"}, "airport": {"type": "string"},
         "weather": {"type": "string"}}, "required": ["name"]}},
    {"name": "vr_benchmark_stop", "description": "Stopp maaling og fa statistikk og verdikt.",
     "inputSchema": {"type": "object", "properties": {"notes": {"type": "string"}}}},
    {"name": "vr_benchmark_compare", "description": "Sammenlign to benchmarks side ved side.",
     "inputSchema": {"type": "object", "properties": {
         "a": {"type": "integer"}, "b": {"type": "integer"}}, "required": ["a", "b"]}},
    {"name": "vr_recommend", "description": "Regelbaserte anbefalinger fra faktiske maalinger.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "vr_optimize_start", "description": "Start automatisk optimalisering (nektes uten VR).",
     "inputSchema": {"type": "object", "properties": {
         "max_steps": {"type": "integer"}, "measure_seconds": {"type": "integer"},
         "min_improvement_pct": {"type": "number"}}}},
    {"name": "vr_optimize_stop", "description": "Stopp optimalisering etter innevaerende steg.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "vr_optimize_status", "description": "Fremdrift og logg for optimaliseringen.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "vr_rollback", "description": "Reverser siste innstillingsendring.",
     "inputSchema": {"type": "object", "properties": {"change_id": {"type": "integer"}}}},
    {"name": "vr_report", "description": "Generer markdown-rapport fra database og maalinger.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "vr_profiles", "description": "List, bruk eller lagre profiler.",
     "inputSchema": {"type": "object", "properties": {
         "action": {"type": "string", "enum": ["list", "apply", "save"]},
         "name": {"type": "string"}}}},
]

MAP = {
    "vr_status": ("status", {}),
    "vr_telemetry": ("telemetry_latest", {}),
    "vr_settings_list": ("settings_list", {}),
    "vr_conflicts": ("conflicts", {}),
    "vr_recommend": ("recommendations", {}),
    "vr_optimize_stop": ("optimize_stop", {}),
    "vr_optimize_status": ("optimize_status", {}),
    "vr_report": ("report", {"save": True}),
}


def _send(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _error(mid, code: int, message: str) -> None:
    _send({"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}})


def _result(mid, payload) -> None:
    _send({"jsonrpc": "2.0", "id": mid, "result": payload})


def _run_tool(client, name: str, args: dict) -> str:
    if name in MAP:
        method, base = MAP[name]
        params = dict(base)
        params.update({k: v for k, v in args.items() if v is not None})
        return json.dumps(client.dispatch(method, params), ensure_ascii=False, default=str)

    if name == "vr_setting_set":
        return json.dumps(client.dispatch("setting_set", args), ensure_ascii=False, default=str)
    if name == "vr_benchmark_start":
        return json.dumps(client.dispatch("benchmark_start", args), ensure_ascii=False, default=str)
    if name == "vr_benchmark_stop":
        return json.dumps(client.dispatch("benchmark_stop", args), ensure_ascii=False, default=str)
    if name == "vr_benchmark_compare":
        return json.dumps(client.dispatch("benchmark_compare", args), ensure_ascii=False, default=str)
    if name == "vr_optimize_start":
        return json.dumps(client.dispatch("optimize_start", args), ensure_ascii=False, default=str)
    if name == "vr_rollback":
        cid = args.get("change_id")
        method = "rollback_change" if cid else "rollback_last"
        params = {"change_id": cid} if cid else {}
        return json.dumps(client.dispatch(method, params), ensure_ascii=False, default=str)
    if name == "vr_profiles":
        action = args.get("action", "list")
        if action == "apply":
            return json.dumps(client.dispatch("profile_apply", {"name": args.get("name")}),
                              ensure_ascii=False, default=str)
        if action == "save":
            return json.dumps(client.dispatch("profile_save", {"name": args.get("name", "AI-profil")}),
                              ensure_ascii=False, default=str)
        return json.dumps(client.dispatch("profiles_list", {}), ensure_ascii=False, default=str)
    raise ValueError(f"Ukjent verktoy: {name}")


def main() -> int:
    client, remote = open_client()
    print(f"nimay-mcp: {'tjeneste' if remote else 'lokal'} klar", file=sys.stderr)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception:
            continue
        mid = msg.get("id")
        method = msg.get("method")
        params = msg.get("params") or {}

        if method == "initialize":
            _result(mid, {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "nimay-vr-optimizer", "version": __version__},
            })
        elif method == "notifications/initialized":
            continue
        elif method == "tools/list":
            _result(mid, {"tools": TOOLS})
        elif method == "tools/call":
            name = params.get("name")
            args = params.get("arguments") or {}
            try:
                text = _run_tool(client, name, args)
                _result(mid, {"content": [{"type": "text", "text": text}]})
            except Exception as exc:
                _result(mid, {"content": [{"type": "text", "text": f"Feil: {exc}"}],
                              "isError": True})
        elif method == "ping":
            _result(mid, {})
        elif mid is not None:
            _error(mid, -32601, f"Ukjent metode: {method}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
