"""Inngangspunkt: `python -m nimay_vr` (CLI) eller `python -m nimay_vr ui` (GUI)."""
from __future__ import annotations

import sys


def main() -> int:
    argv = sys.argv[1:]
    if not argv or argv[0] in ("ui", "gui", "window"):
        from .gui import main as gui_main
        return gui_main()
    from .cli import main as cli_main
    return cli_main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
