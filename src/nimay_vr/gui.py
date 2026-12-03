"""Windows-grensesnitt for Nimay VR Optimizer (pywebview + WebView2)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from . import __version__, paths
from .api import AppService, WebBridge, serve

WEB_DIR = Path(__file__).resolve().parent / "web"

# PyInstaller pakker datafiler under sys._MEIPASS
if not WEB_DIR.exists():
    _meipass = getattr(sys, "_MEIPASS", None)
    if _meipass:
        _alt = Path(_meipass) / "nimay_vr" / "web"
        if _alt.exists():
            WEB_DIR = _alt


def main(port: int = 7767, api: bool = True) -> int:
    paths.ensure_dirs()
    service = AppService()

    httpd = None
    if api:
        try:
            httpd = serve(service, port=port, background=True)
        except OSError as exc:
            print(f"Advarsel: HTTP-API startet ikke paa port {port}: {exc}", file=sys.stderr)

    try:
        import webview
    except ImportError:
        print("pywebview er ikke installert. Kjor: pip install pywebview", file=sys.stderr)
        return 2

    index = WEB_DIR / "index.html"
    if not index.exists():
        print(f"Mangler {index}", file=sys.stderr)
        return 3

    bridge = WebBridge(service)
    window = webview.create_window(
        f"Nimay VR Optimizer {__version__}",
        url=str(index),
        js_api=bridge,
        width=1440, height=920, min_size=(1080, 680),
        background_color="#0B0F14",
        text_select=False,
    )
    webview.start(gui="edgechromium", debug=False, private_mode=False)
    if httpd:
        httpd.shutdown()
    # WebView2-bakenden kan holde traader i live etter at vinduet er lukket.
    # Avslutt eksplisitt slik at appen faktisk stopper naar brukeren lukker den.
    os._exit(0)


if __name__ == "__main__":
    sys.exit(main())
