#!/usr/bin/env python3
"""Compose the R-16 review sheet of one production pass (system python, Pillow).

    python3 review_sheet.py O-CLN-BLD-04 ai [--out sheet.png] [--web]

Top row: hero image | model through the hero camera. Bottom: q34, right, rear, left, game camera.
--web also writes website/public/assets/previews/<id>/<tag>-review.webp and <tag>.webp (poster).
"""
import argparse
import os
import re

from PIL import Image, ImageDraw

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
CACHE = os.path.expanduser("~/.cache/cohors-look")


def hero(aid):
    d = os.path.join(REPO, "art-production/buildings", aid.lower(), "chatgpt")
    fs = sorted(f for f in os.listdir(d) if re.search(r"-hero01-1\.png$", f))
    if fs:
        return os.path.join(d, fs[-1])
    return os.path.join(os.path.dirname(d), "views", "hero-con01.png")  # provisional hero from CON-01


def sheet(aid, tag):
    d = os.path.join(CACHE, aid.lower(), tag)
    W = 1536
    S = Image.new("RGB", (W, 512 + 20 + 256 + 20), (34, 34, 34))
    dr = ImageDraw.Draw(S)
    S.paste(Image.open(hero(aid)).convert("RGB").resize((768, 512)), (0, 20))
    S.paste(Image.open(os.path.join(d, "herocam.png")).convert("RGB").resize((768, 512)), (768, 20))
    dr.text((6, 4), f"{aid} hero reference", fill=(255, 230, 0))
    dr.text((774, 4), f"model ({tag}) through the hero camera", fill=(255, 230, 0))
    for i, v in enumerate(("q34", "right", "rear", "left", "game")):
        x = i * (W // 5)
        S.paste(Image.open(os.path.join(d, f"{v}.png")).convert("RGB").resize((W // 5, 256 * (W // 5) // 384)), (x, 552))
        dr.text((x + 6, 536), v, fill=(255, 230, 0))
    return S


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("aid")
    ap.add_argument("tag")
    ap.add_argument("--out")
    ap.add_argument("--web", action="store_true")
    a = ap.parse_args()
    S = sheet(a.aid, a.tag)
    out = a.out or os.path.join(CACHE, a.aid.lower(), a.tag, "sheet.png")
    S.save(out)
    if a.web:
        p = os.path.join(REPO, "website/public/assets/previews", a.aid.lower())
        os.makedirs(p, exist_ok=True)
        S.save(os.path.join(p, f"{a.tag}-review.webp"), "WEBP", quality=82)
        Image.open(os.path.join(CACHE, a.aid.lower(), a.tag, "q34.png")).convert("RGB").save(
            os.path.join(p, f"{a.tag}.webp"), "WEBP", quality=82)
    print(out)
