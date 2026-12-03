# Nimay VR Optimizer 1.1.1

A control center for **Microsoft Flight Simulator 2024 in VR** on Windows - measurement,
settings management, benchmarks, and a pre-flight check that tells you why a measurement
cannot be trusted.

Built and tested on: RTX 4080 · i5-13600K · 48 GB DDR5 · Meta Quest 3 ·
Virtual Desktop + VDXR · OFXR Bridge 3x frame generation · DLSS 4 (310.9.16).

---

## Highlights in 1.1.1

### Six new MCP tools: VR readiness for agents

The MCP server now exposes the pre-flight check, so an AI agent can verify the machine
before it measures instead of discovering a dirty session afterwards.

| Tool | Purpose |
|---|---|
| `vr_preflight` | VRAM hogs, OFXR layer, headset, VRAM headroom, telemetry freshness, session hygiene |
| `vr_preflight_kill` | Stop known VRAM hogs and return the new state |
| `vr_preflight_autostart` | List autostart entries that relaunch them |
| `vr_preflight_disable_autostart` | Disable one entry, reversibly |
| `vr_preflight_restore_autostart` | Restore it |
| `vr_preflight_start_ofxr` | Start the OFXR tray so its OpenXR layer gets registered |

The server now carries 22 tools. Every one of them maps to a method in the same service
the CLI and the GUI use - there is no separate code path.

### English interface

The web UI and this README are now English. Remaining Norwegian text is tracked in
[issue #1](https://github.com/megaxenon83-server/Nimay-VR-Optimizer/issues/1).

### New icon

VR headset plus an airliner, generated from `tools/make_icon.py` and embedded in the
executable, the installer and the README.

---

## Measured, not guessed

Five valid VR runs are documented, with native rate, delivered rate, 1 % low, latency,
GPU and VRAM. The winning configuration delivered **29.85 native → 90.04 frames/s** at
**90 Hz**, with 1 % low at **86.8** and **90.9 ms** latency - then confirmed by the user
in the headset: a clear glass cockpit, no ghosting, no stutter.

## Honest limitations

- **OptiShade/ReShade effects do not reach the VR frames.** ReShade 6.8 loads as an
  OpenXR layer and connects to VDXR, but the only surface it processes is the desktop
  window (`vr=0`, `Stereo FALSE`). Effects work on the monitor, not in the headset.
- **`{GraphicsVR}` only persists as `Preset Custom`.** Save under a named preset and the
  simulator re-applies it on startup, overwriting your values.
- **`TargetFrameRateVR` does not control frame rate.** With OFXR 3x at 90 Hz, pacing
  feeds the app `90 / 3 = 30` frames per second.
- **No frame-time percentiles.** `1 % low` and P95/P99 come from 1-second samples.
- **The installer is unsigned.** Windows will warn; that is expected.
- **Requires** Windows, MSFS 2024, Virtual Desktop and OFXR Bridge.

## Install

Download `NimayVROptimizer-Setup-1.1.1.exe` and run it. Per-user install, no admin.

## Licence

MIT. Copy, modify, publish, use commercially - just keep the licence text.
