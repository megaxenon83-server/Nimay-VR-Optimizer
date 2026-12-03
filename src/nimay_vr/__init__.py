"""
Nimay VR Optimizer
==================
Kontrollsenter for Microsoft Flight Simulator 2024 i VR.

Pakken inneholder:
  paths      - alle filplasseringer appen bruker
  nvml       - GPU-telemetri direkte fra NVIDIA NVML
  msfs       - lesing/skriving av MSFS 2024-konfigurasjon og DLSS-versjoner
  ofxr       - OFXR Bridge-konfigurasjon og status.json
  settings   - strukturert innstillingsregister med les/skriv/verifiser
  store      - SQLite-historikk (flyturer, samples, endringer, benchmarks, profiler)
  telemetry  - samtidsmaling og statistikk
  benchmark  - repeterbare benchmark-kjoringer
  optimize   - anbefalingsmotor og automatisk optimaliseringssloyfe
  api        - lokalt HTTP-API for DeepSeek
  cli        - kommandolinje
  gui        - Windows-grensesnitt (pywebview/WebView2)
"""

__version__ = "1.1.1"
__all__ = ["__version__"]
