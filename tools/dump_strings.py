"""Dumper norske strenger fra en modul, med linjenummer og repr().

Brukes som arbeidsverktoy under oversettelsen:
    py -3.12 tools/dump_strings.py src/nimay_vr/settings.py
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

NORWEGIAN = re.compile(
    r"[æøåÆØÅ]|\b(ikke|kjorer|skal|naar|gjor|gjore|slik|endres|settes|headsett|menyen|"
    r"skrives|vises|kunne|lagrer|bor|vaere|paa|for|til|fra|som|det|den|dette|etter|ved|"
    r"hvis|men|ogsa|bare|alle|hver|maa|maling|innstilling|verdikt|last|skarphet|lesbarhet|"
    r"skygger|skyer|tekstur|trafikk|opplosning|vaer|natt|dag|parkert|stabil|flyt|rask|lav|"
    r"hoy|middels|ingen|oekten|okta|oekt|kjorer|stopper|starter|leser|skriver|verifiser)\b",
    re.IGNORECASE,
)


def main() -> int:
    path = Path(sys.argv[1])
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    seen: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if NORWEGIAN.search(node.value):
                seen.append((node.lineno, node.value))
    seen.sort()
    unique: dict[str, int] = {}
    for lineno, value in seen:
        unique.setdefault(value, lineno)
    print(f"# {path}: {len(unique)} unike norske strenger")
    for value, lineno in unique.items():
        print(f"{lineno}\t{value!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
