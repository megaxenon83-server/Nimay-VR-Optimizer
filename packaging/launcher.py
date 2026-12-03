"""PyInstaller-inngangspunkt for Nimay VR Optimizer."""
from __future__ import annotations

import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()
    from nimay_vr.gui import main
    sys.exit(main())
