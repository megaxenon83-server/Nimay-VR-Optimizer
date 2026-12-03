"""Genererer app-ikonet: VR-briller + fly, i ett merke.

Kjores med:  py -3.12 tools/make_icon.py

Lager:
  assets/nimay.ico   - fler-storrelses Windows-ikon (16-256 px)
  assets/nimay.png   - 512 px PNG (til README og dokumentasjon)

Designet er bevisst enkelt med store former, fordi ikonet maa vaere lesbart
helt ned i 16x16 (oppgavelinje og filutforsker).
"""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets"
S = 1024          # arbeidsflate, skaleres ned til slutt
OUT.mkdir(exist_ok=True)

BG_TOP = (12, 20, 32)
BG_BOT = (6, 10, 16)
ACCENT = (58, 190, 255)
ACCENT_DIM = (24, 118, 170)
LENS = (10, 26, 40)
HULL = (238, 246, 252)


def lerp(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))  # type: ignore[return-value]


def rounded_mask(size: int, radius: int) -> Image.Image:
    m = Image.new("L", (size, size), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, size - 1, size - 1], radius=radius, fill=255)
    return m


def draw_background() -> Image.Image:
    img = Image.new("RGB", (S, S), BG_BOT)
    d = ImageDraw.Draw(img)
    for y in range(S):
        d.line([(0, y), (S, y)], fill=lerp(BG_TOP, BG_BOT, y / S))
    # svakt lys fra ovre venstre, gir dybde uten aa stjele oppmerksomhet
    glow = Image.new("RGB", (S, S), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([-S * 0.35, -S * 0.5, S * 0.75, S * 0.55], fill=(30, 90, 130))
    glow = glow.filter(ImageFilter.GaussianBlur(S * 0.10))
    img = Image.blend(img, Image.new("RGB", (S, S), (0, 0, 0)), 0.0)
    return Image.composite(img.point(lambda v: min(255, int(v * 1.25))), img, glow.convert("L").point(lambda v: v // 2))


def draw_goggles(base: Image.Image) -> None:
    """VR-brille: to linser med bro, ytre ramme i aksentfarge."""
    d = ImageDraw.Draw(base, "RGBA")
    cx, cy = S // 2, int(S * 0.600)
    w = int(S * 0.78)          # total bredde
    h = int(S * 0.34)          # total hoyde
    r = int(h * 0.42)
    x0, y0 = cx - w // 2, cy - h // 2
    x1, y1 = cx + w // 2, cy + h // 2

    # ytre ramme (glodende kant)
    for i, alpha in ((14, 40), (8, 70), (4, 120)):
        d.rounded_rectangle([x0 - i, y0 - i, x1 + i, y1 + i], radius=r + i,
                            outline=(*ACCENT, alpha), width=max(2, i))

    # hovedkropp
    d.rounded_rectangle([x0, y0, x1, y1], radius=r, fill=(18, 30, 44, 255))
    d.rounded_rectangle([x0, y0, x1, y1], radius=r, outline=(*ACCENT, 235), width=max(3, S // 190))

    # linser
    pad = int(h * 0.16)
    gap = int(w * 0.055)
    lens_w = (w - gap) // 2 - pad
    lens_h = h - pad * 2
    lr = int(lens_h * 0.34)
    left = [x0 + pad, y0 + pad, x0 + pad + lens_w, y0 + pad + lens_h]
    right = [x1 - pad - lens_w, y0 + pad, x1 - pad, y0 + pad + lens_h]
    for box in (left, right):
        d.rounded_rectangle(box, radius=lr, fill=(*LENS, 255))
        d.rounded_rectangle(box, radius=lr, outline=(*ACCENT_DIM, 190), width=max(2, S // 340))
        # refleks i linsen
        rx0, ry0, rx1, ry1 = box
        d.arc([rx0 + 10, ry0 + 8, rx1 - 10, ry1 + lens_h // 2], 200, 320,
              fill=(120, 210, 255, 90), width=max(3, S // 200))


def airplane_points(cx: float, cy: float, scale: float, angle_deg: float) -> list[tuple[float, float]]:
    """Sett-ovenfra-silhuett av et passasjerfly, med pilvinger.

    Punktene er definert for hoyre halvdel og speiles, slik at formen blir en
    lukket polygon uten selvkryss (som ga rare pigger i forste forsok).
    """
    right = [
        (0.000, -1.000),   # nese
        (0.075, -0.720),   # skrog
        (0.085, -0.100),   # vingerot, forkant
        (0.980, 0.460),    # h oyre vingetipp, forkant
        (0.980, 0.600),    # h oyre vingetipp, bakkant
        (0.100, 0.300),    # vingerot, bakkant
        (0.085, 0.620),    # skrog
        (0.330, 0.880),    # haleflate
        (0.330, 0.930),
        (0.080, 0.860),
        (0.000, 1.000),    # hale, senter
    ]
    left = [(-x, y) for x, y in reversed(right[:-1])]
    pts_all = right + left
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)
    out = []
    for x, y in pts_all:
        xr, yr = x * ca - y * sa, x * sa + y * ca
        out.append((cx + xr * scale, cy + yr * scale))
    return out


def draw_plane(base: Image.Image) -> None:
    d = ImageDraw.Draw(base, "RGBA")
    # flyet stiger opp mot hoyre, over brillen
    cx, cy = S * 0.585, S * 0.230
    scale = S * 0.195
    angle = -32
    pts = airplane_points(cx, cy, scale, angle)

    # myk glod bak flyet saa det lofter seg fra den morke bakgrunnen
    glow = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).polygon(pts, fill=(*ACCENT, 130))
    glow = glow.filter(ImageFilter.GaussianBlur(S * 0.022))
    base.alpha_composite(glow)

    d.polygon(pts, fill=(*HULL, 255))
    d.line(pts + [pts[0]], fill=(255, 255, 255, 235), width=max(2, S // 380))


def draw_contrail(base: Image.Image) -> None:
    """To tynne striper bak flyet som antyder fart."""
    trail = Image.new("RGBA", base.size, (0, 0, 0, 0))
    td = ImageDraw.Draw(trail)
    a = math.radians(-32)
    # retning bakover fra flyet
    bx, by = -math.sin(a), math.cos(a)
    start_x, start_y = S * 0.585 - bx * S * 0.12, S * 0.230 - by * S * 0.12
    for off, alpha in ((-0.030, 110), (0.030, 110), (0.0, 70)):
        px, py = -by * S * off, bx * S * off
        td.line([(start_x + px, start_y + py),
                 (start_x + px + bx * S * 0.30, start_y + py + by * S * 0.30)],
                fill=(*ACCENT, alpha), width=max(4, S // 110))
    trail = trail.filter(ImageFilter.GaussianBlur(S * 0.010))
    base.alpha_composite(trail)


def main() -> None:
    bg_img = draw_background().convert("RGBA")
    composite = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    composite.paste(bg_img, (0, 0))

    draw_goggles(composite)
    draw_contrail(composite)
    draw_plane(composite)

    # avrundet ytterkant
    mask = rounded_mask(S, int(S * 0.19))
    final = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    final.paste(composite, (0, 0), mask)

    png512 = final.resize((512, 512), Image.LANCZOS)
    png512.save(OUT / "nimay.png")

    sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)]
    final.save(OUT / "nimay.ico", sizes=sizes)
    print("skrev:", OUT / "nimay.ico")
    print("skrev:", OUT / "nimay.png")
    for s in (256, 64, 32, 16):
        final.resize((s, s), Image.LANCZOS).save(OUT / f"preview-{s}.png")
    print("skrev forhandsvisninger i", OUT)


if __name__ == "__main__":
    main()
