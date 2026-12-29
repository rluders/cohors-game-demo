#!/usr/bin/env python3
"""Comparison sheet: reference crops (top row) vs rendered views (bottom row).
Usage: sheet.py <component-dir> <render-dir> <out.png>"""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw


def main(cdir, rdir, out):
    cdir, rdir = Path(cdir), Path(rdir)
    refs = sorted(cdir.glob("*.png"))
    refs = [p for p in refs if p.name == "hero.png"] + [p for p in refs if p.name != "hero.png"]
    renders = [rdir / f"{n}.png" for n in ("q34", "front", "side", "rear", "top") if (rdir / f"{n}.png").exists()]
    t = 300
    cols = max(len(refs), len(renders))
    sheet = Image.new("RGB", (t * cols, 2 * t + 40), (30, 30, 30))
    d = ImageDraw.Draw(sheet)
    for row, items in enumerate((refs, renders)):
        for i, p in enumerate(items):
            im = Image.open(p).convert("RGB")
            im.thumbnail((t - 8, t - 8))
            sheet.paste(im, (i * t + 4, row * (t + 20) + 20))
            d.text((i * t + 4, row * (t + 20) + 4), ("ref " if row == 0 else "model ") + p.stem, fill=(255, 255, 255))
    sheet.save(out)


if __name__ == "__main__":
    main(*sys.argv[1:4])
