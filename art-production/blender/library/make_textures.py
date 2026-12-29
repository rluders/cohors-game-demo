#!/usr/bin/env python3
"""Build the Clan tileable texture set from the CON-04 material board (system python + PIL).

Crops the worn half of each swatch, makes it seamless (offset by half + feathered blend), and
writes 512 px PNGs to art-production/library/clan/textures/. Boxes are pixels of the board.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[3]
BOARD = ROOT / "art-production/buildings/o-cln-bld-04/chatgpt/20261223T193125Z-mat01-1.png"
OUT = ROOT / "art-production/library/clan/textures"
S = 512

TILES = {  # name: (box, seamless)
    "stone": ((212, 135, 368, 480), True),
    "iron": ((596, 338, 706, 470), True),
    "wood": ((880, 250, 1050, 402), True),
    "bone": ((1352, 140, 1512, 480), True),
    "grass": ((788, 550, 955, 740), True),
    "soil": ((968, 760, 1132, 895), True),
    "rope": ((405, 650, 575, 697), False),
    "banner": ((18, 543, 372, 905), False),
}


def seamless(im: Image.Image) -> Image.Image:
    a = np.asarray(im).astype(np.float32)
    h, w = a.shape[:2]
    b = np.roll(np.roll(a, h // 2, 0), w // 2, 1)
    y = np.abs(np.linspace(-1, 1, h))[:, None]
    x = np.abs(np.linspace(-1, 1, w))[None, :]
    m = np.clip(np.maximum(x, y) * 1.6 - 0.6, 0, 1)[..., None]  # 1 near edges -> use rolled copy
    return Image.fromarray((a * (1 - m) + b * m).astype(np.uint8))


def pad_tiles() -> Image.Image:
    """Flagstone pad: 4 x 4 bevelled tiles per texture repeat (1 repeat = 2.5 m -> 0.625 m tiles)."""
    stone = Image.open(OUT / "stone.png").convert("RGB")
    base = Image.blend(stone, Image.new("RGB", stone.size, (78, 74, 72)), 0.55)
    d = ImageDraw.Draw(base)
    n, t = 4, S // 4
    for i in range(n + 1):
        d.line([(i * t, 0), (i * t, S)], fill=(28, 26, 25), width=6)
        d.line([(0, i * t), (S, i * t)], fill=(28, 26, 25), width=6)
    hl = Image.new("L", (S, S), 0)
    dh = ImageDraw.Draw(hl)
    for i in range(n):
        for j in range(n):
            dh.rectangle([i * t + 4, j * t + 4, i * t + t - 4, j * t + 9], fill=60)
    return Image.composite(Image.new("RGB", (S, S), (150, 145, 140)), base, hl.filter(ImageFilter.GaussianBlur(2)))


def amber() -> Image.Image:
    """Glow pane: deep orange edges, bright core, faint diamond (as on the hero casks and lamps)."""
    y, x = np.mgrid[0:S, 0:S] / (S - 1) * 2 - 1
    core = np.clip(1 - (np.abs(x) * 0.9 + np.abs(y) * 0.6), 0, 1)
    diamond = np.clip(1 - (np.abs(x) + np.abs(y)) * 2.2, 0, 1) * 0.35
    k = np.clip(core * 0.85 + diamond, 0, 1)[..., None]
    lo, hi = np.array([150, 45, 5]), np.array([255, 205, 80])
    return Image.fromarray((lo * (1 - k) + hi * k).astype(np.uint8))


# kit material -> (base texture, target mean sRGB colour sampled from the hero)
VARIANTS = {  # hero-sampled means, x0.7 for woods/iron: the hero is painted with baked shading, our render adds light
    "dwood": ("wood", (62, 44, 32)), "cwood": ("wood", (100, 64, 38)), "lwood": ("wood", (125, 82, 48)),
    "wood": ("wood", (100, 64, 38)), "plank": ("wood", (82, 58, 42)),
    "ciron": ("iron", (72, 68, 66)), "iron": ("iron", (72, 68, 66)), "dark": ("iron", (40, 36, 34)),
    "copper": ("iron", (150, 92, 52)), "rust": ("iron", (110, 64, 38)),
    "stone": ("stone", (114, 106, 99)), "brick": ("brick", (86, 78, 72)), "pad": ("pad", (84, 80, 78)),
    "padline": ("pad", (50, 47, 46)), "bone": ("bone", (204, 182, 146)), "rope": ("rope", (150, 104, 60)),
    "banner": ("banner", (118, 40, 32)), "leather": ("banner", (90, 60, 40)),
    "grass": ("grass", (96, 112, 36)), "soil": ("soil", (80, 62, 46)),
    "amber": ("amber", None), "fire": ("amber", None),
}


def variants():
    """One texture per kit material, recoloured so its mean matches the hero sample."""
    d = OUT / "mat"
    d.mkdir(exist_ok=True)
    for name, (base, target) in VARIANTS.items():
        im = Image.open(OUT / f"{base}.png").convert("RGB")
        if target:
            a = np.asarray(im).astype(np.float32)
            a *= np.array(target, np.float32) / a.reshape(-1, 3).mean(0)
            im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
        im.save(d / f"{name}.png")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    board = Image.open(BOARD).convert("RGB")
    for name, (box, sm) in TILES.items():
        im = board.crop(box).resize((S, S), Image.LANCZOS)
        if sm:
            im = seamless(im)
        im.save(OUT / f"{name}.png")
    pad_tiles().save(OUT / "pad.png")
    amber().save(OUT / "amber.png")
    # dark brick for the front wall: stone darkened
    st = Image.open(OUT / "stone.png")
    Image.blend(st, Image.new("RGB", st.size, (35, 32, 30)), 0.55).save(OUT / "brick.png")
    variants()
    print("textures:", sorted(p.name for p in OUT.glob("*.png")))


if __name__ == "__main__":
    sys.exit(main())
