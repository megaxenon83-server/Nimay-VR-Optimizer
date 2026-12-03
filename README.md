# Nimay VR Optimizer

<img src="assets/nimay.png" width="128" alt="Nimay VR Optimizer">

A control center for **Microsoft Flight Simulator 2024 in VR** on Windows.
It logs performance, manages settings, analyses bottlenecks, runs repeatable
benchmarks, and gives an AI assistant documented control through API, CLI and MCP.

Open source under the MIT licence - copy it, change it, use it however you like.

Built and tested on: RTX 4080 · i5-13600K · 48 GB DDR5 · Meta Quest 3 ·
Virtual Desktop + VDXR · OFXR Bridge (3x frame generation) · DLSS 4.

---

## The idea

VR performance work is mostly guesswork unless you remove it. This project started as
"make MSFS 2024 smooth in VR" and ended as a tool that refuses to report a number it
cannot back up.

Three principles came out of that:

1. **Measure what the headset actually receives.** Not the game's own FPS counter, but
   the frames the runtime delivered (`output_fps`), side by side with the real frames
   the GPU rendered (`app_fps`).
2. **Refuse dirty sessions.** A measurement taken after two VR entries in one process
   is not a measurement. The benchmark says no, and explains why.
3. **Write down the negative results.** What did not work is as valuable as what did.

## Start

```powershell
# from the extracted installer, or from source:
$env:PYTHONPATH = "src"
py -3.12 -m nimay_vr ui          # the window
py -3.12 -m nimay_vr preflight   # is this machine ready to measure?
```

## What the app does

| Area | Contents |
|---|---|
| VR Ready | Pre-flight check: VRAM hogs, OFXR layer, headset, session hygiene, autostart |
| Overview | Live status, system versions, conflicts, recommendations, recent benchmarks |
| Live | Native FPS, delivered VR FPS, multiplier, latency, charts, logging |
| MSFS 2024 | 55 settings with verified read/write |
| Virtual Desktop | Status and target configuration (changed in the headset) |
| DLSS | Version, DLL swap with backup |
| OFXR Bridge | Settings plus live `status.json` |
| Glass Cockpit | Status, ini settings, log from the fix |
| OptiShade | Installation state and guidance (see limitations) |
| Benchmark | Start/stop, results, side-by-side comparison |
| Profiles | Built-in and your own, apply and compare |
| AI optimization | Measure → bottleneck → change → measure again → keep or revert |
| History | Every change and every flight |
| Backups | Create, list, roll back |

## What the app does not do

As important as what it does. These were tested, not guessed:

- **OptiShade/ReShade effects do not reach the VR frames.** ReShade 6.8 loads as an
  OpenXR layer and connects to VDXR, but the only surface it processes is the desktop
  window (`vr=0`, `Stereo FALSE`). Effects work on the monitor, not in the headset.
- **VR graphics settings (`{GraphicsVR}`) only persist as `Preset Custom`.** Save them
  under a named preset (for example `VRMedium`) and the simulator re-applies that preset
  on startup, overwriting everything.
- **`TargetFrameRateVR` does not control frame rate.** With OFXR 3x on a 90 Hz panel,
  runtime pacing feeds the app `90 / 3 = 30` frames per second. Raising the target adds
  no frames.
- **No frame-time percentiles.** `1 % low` and P95/P99 are computed from 1-second
  samples, not per frame (that needs ETW/PresentMon).
- **Requires Windows + MSFS 2024 + Virtual Desktop + OFXR.** This is not a general VR
  optimizer.

## Build from source

```powershell
py -3.12 -m pip install pywebview psutil pyinstaller
py -3.12 -m PyInstaller --noconfirm --clean NimayVROptimizer.spec
iscc installer\nimay.iss          # optional: build the installer
```

Run without building:

```powershell
$env:PYTHONPATH = "src"
py -3.12 -m nimay_vr ui
py -3.12 -m nimay_vr preflight
py -3.12 tools\test_preflight.py
py -3.12 tools\test_hygiene.py
```

## Layout

```
src/nimay_vr/       the application (settings, telemetry, benchmark, API, CLI, MCP)
src/nimay_vr/web/   the user interface (plain HTML/CSS/JS)
tools/              helper scripts and tests
docs/               reports, references and rollback
installer/          Inno Setup script
packaging/          PyInstaller launcher
```

## Documentation

- [Phase 1 report](docs/FASE1-RAPPORT.md) - measurements, A/B tests, troubleshooting
- [Winning setup](docs/VINNEROPPSETT.md) - what produces the clear image, and why
- [API / CLI / MCP](docs/API-OG-CLI.md) - full reference
- [Session hygiene](docs/VR-OKT-HYGIENE.md) - why one VR entry per session
- [Rollback](docs/ROLLBACK.md) - step by step
- [Release notes 1.1.0](docs/RELEASE-1.1.0.md)

Some of these reports are still in Norwegian. The measurements and commands are exact;
translation is tracked as an open issue.

## Licence

MIT - see [LICENSE](LICENSE). You may copy, modify, publish and use this commercially,
as long as the licence text travels with it. No warranty.

This project does **not** redistribute third-party DLLs. Glass Cockpit DLSS Fix,
OFXR Bridge, OptiShade and Virtual Desktop are installed by the user, and carry their
own licences.
