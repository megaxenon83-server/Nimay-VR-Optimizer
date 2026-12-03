"""Model Context Protocol (MCP) server over stdio.

Exposes the service as MCP tools so an AI agent can read status, change settings,
run benchmarks and check VR readiness without shelling out to the CLI.

Protocol: JSON-RPC 2.0, one JSON object per line, MCP revision 2024-11-05.
"""
from __future__ import annotations

import json
import sys

from . import __version__
from .api import open_client

TOOLS = [
    {"name": "vr_status", "description": "Short status: VR session, OFXR, multiplier, conflicts.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "vr_telemetry", "description": "Latest sample: native FPS, delivered VR FPS, GPU, VRAM, latency.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "vr_settings_list", "description": "All supported settings with current value and scope.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "vr_setting_set", "description": "Change one setting and verify that it was actually applied.",
     "inputSchema": {"type": "object", "properties": {
         "setting_id": {"type": "string"}, "value": {"type": "string"},
         "reason": {"type": "string"}}, "required": ["setting_id", "value"]}},
    {"name": "vr_conflicts", "description": "Detect components that cannot be active at the same time.",
     "inputSchema": {"type": "object", "properties": {}}},

    # VR readiness: run this before measuring. Each check exists because it has
    # broken a measurement in practice (see docs/FASE1-RAPPORT.md).
    {"name": "vr_preflight", "description":
        "VR readiness check: VRAM hogs, OFXR layer registration, headset connection, VRAM headroom, "
        "telemetry freshness and session hygiene. Returns blockers, warnings and a ready flag.",
     "inputSchema": {"type": "object", "properties": {
         "require_session": {"type": "boolean",
                             "description": "Also require an active VR session (use before measuring)"}}}},
    {"name": "vr_preflight_kill", "description":
        "Stop known VRAM hogs (LLM server, Android emulator) and return the new readiness state.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "vr_preflight_autostart", "description":
        "List autostart entries (scheduled tasks and Run keys) that relaunch known VRAM hogs.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "vr_preflight_disable_autostart", "description":
        "Disable one autostart entry reversibly and remember its previous state.",
     "inputSchema": {"type": "object", "properties": {
         "name": {"type": "string"}, "kind": {"type": "string", "enum": ["task", "run"]}},
         "required": ["name", "kind"]}},
    {"name": "vr_preflight_restore_autostart", "description":
        "Restore a previously disabled autostart entry.",
     "inputSchema": {"type": "object", "properties": {
         "name": {"type": "string"}, "kind": {"type": "string", "enum": ["task", "run"]}},
         "required": ["name", "kind"]}},
    {"name": "vr_preflight_start_ofxr", "description":
        "Start the OFXR Bridge tray so its OpenXR API layer gets registered.",
     "inputSchema": {"type": "object", "properties": {}}},

    {"name": "vr_benchmark_start", "description":
        "Start a measurement. A valid result requires an active VR session.",
     "inputSchema": {"type": "object", "properties": {
         "name": {"type": "string"}, "scenario": {"type": "string"},
         "aircraft": {"type": "string"}, "airport": {"type": "string"},
         "weather": {"type": "string"}, "force": {"type": "boolean"}}, "required": ["name"]}},
    {"name": "vr_benchmark_stop", "description": "Stop the measurement and get statistics plus a verdict.",
     "inputSchema": {"type": "object", "properties": {"notes": {"type": "string"}}}},
    {"name": "vr_benchmark_compare", "description": "Compare two benchmarks side by side.",
     "inputSchema": {"type": "object", "properties": {
         "a": {"type": "integer"}, "b": {"type": "integer"}}, "required": ["a", "b"]}},
    {"name": "vr_recommend", "description": "Rule-based recommendations derived from real measurements.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "vr_optimize_start", "description":
        "Start automatic optimisation (refuses to run without VR data).",
     "inputSchema": {"type": "object", "properties": {
         "max_steps": {"type": "integer"}, "measure_seconds": {"type": "integer"},
         "min_improvement_pct": {"type": "number"}}}},
    {"name": "vr_optimize_stop", "description": "Stop optimisation after the current step.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "vr_optimize_status", "description": "Progress and log for the optimisation run.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "vr_rollback", "description": "Revert the last settings change.",
     "inputSchema": {"type": "object", "properties": {"change_id": {"type": "integer"}}}},
    {"name": "vr_report", "description": "Generate a markdown report from the database and measurements.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "vr_profiles", "description": "List, apply or save profiles.",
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
    # Preflight tools map straight onto AppService methods of the same name.
    "vr_preflight": ("preflight", {}),
    "vr_preflight_kill": ("preflight_kill", {}),
    "vr_preflight_autostart": ("preflight_autostart", {}),
    "vr_preflight_disable_autostart": ("preflight_disable_autostart", {}),
    "vr_preflight_restore_autostart": ("preflight_restore_autostart", {}),
    "vr_preflight_start_ofxr": ("preflight_start_ofxr", {}),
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
            return json.dumps(client.dispatch("profile_save", {"name": args.get("name", "AI profile")}),
                              ensure_ascii=False, default=str)
        return json.dumps(client.dispatch("profiles_list", {}), ensure_ascii=False, default=str)
    raise ValueError(f"Unknown tool: {name}")


def main() -> int:
    client, remote = open_client()
    print(f"nimay-mcp: {'service' if remote else 'local'} ready", file=sys.stderr)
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
                _result(mid, {"content": [{"type": "text", "text": f"Error: {exc}"}],
                              "isError": True})
        elif method == "ping":
            _result(mid, {})
        elif mid is not None:
            _error(mid, -32601, f"Unknown method: {method}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
