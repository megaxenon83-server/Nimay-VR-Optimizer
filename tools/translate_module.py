"""Oversetter strenglitteraler i en Python-modul, trygt og repeterbart.

Viktig detalj: CPython oppgir col_offset/end_col_offset som *byte*-offsets i
UTF-8-kilden. Skriptet jobber derfor paa bytes, ikke paa en dekodet streng -
ellers forskyver norske tegn posisjonene og parenteser blir spist.

Noekler skrives translitterert (aa/oe/ae) og sammenlignes med en normalisert
versjon av den faktiske litteralen.

    py -3.12 tools/translate_module.py src/nimay_vr/settings.py
"""
from __future__ import annotations

import ast
import sys
import unicodedata
from pathlib import Path

from translate_data import PAIRS_BY_FILE


def strip(text: str) -> str:
    """Fjerner diakritiske tegn slik at aa/oe-varianter kan sammenlignes."""
    decomposed = unicodedata.normalize("NFKD", text)
    ascii_text = "".join(c for c in decomposed if not unicodedata.combining(c))
    return (ascii_text.replace("\u00e6", "ae")
            .replace("\u00f8", "o")
            .replace("\u00e5", "a"))


def main() -> int:
    if len(sys.argv) < 2:
        print("bruk: translate_module.py <fil>")
        return 2
    path = Path(sys.argv[1])
    pairs = PAIRS_BY_FILE.get(path.name)
    if not pairs:
        print(f"ingen noekler for {path.name}")
        return 2

    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)

    # Hopp over litteraler som er del av en f-streng: de kan ikke byttes ut
    # med repr() uten aa oedelegge anfoerselstegnene i f-strengen.
    in_fstring: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):
            for child in ast.walk(node):
                in_fstring.add(id(child))

    literals = []
    for node in ast.walk(tree):
        if id(node) in in_fstring:
            continue
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            literals.append((node.lineno, node.col_offset, node.end_lineno,
                             node.end_col_offset, node.value))

    data = source.encode("utf-8")
    line_starts = [0]
    for index, byte in enumerate(data):
        if byte == 0x0A:
            line_starts.append(index + 1)

    def byte_pos(lineno: int, col: int) -> int:
        return line_starts[lineno - 1] + col

    replacements: list[tuple[int, int, bytes]] = []
    used: set[int] = set()
    for key, english in pairs:
        norm_key = strip(key)
        # Alle forekomster, ikke bare den foerste: samme tekst kan staa flere steder.
        for idx, (l1, c1, l2, c2, value) in enumerate(literals):
            if idx in used:
                continue
            if norm_key in strip(value):
                replacements.append((byte_pos(l1, c1), byte_pos(l2, c2),
                                     repr(english).encode("utf-8")))
                used.add(idx)

    replacements.sort(key=lambda item: item[0], reverse=True)
    for start, end, new in replacements:
        data = data[:start] + new + data[end:]

    path.write_bytes(data)
    try:
        ast.parse(data.decode("utf-8"))
    except SyntaxError as exc:
        print(f"ADVARSEL: filen kompilerer ikke etter oversettelse: {exc}")
        return 1
    print(f"erstattet {len(replacements)} av {len(pairs)} noekler i {path.name}")
    leftover = [(l, v) for (l, c1, l2, c2, v) in literals
                if not strip(v).isascii() or any(w in strip(v).lower() for w in ("ikke", "kjorer", "skal"))]
    if leftover:
        print(f"mulig gjenstaende: {len(leftover)} litteraler")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
