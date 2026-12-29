#!/usr/bin/env python3
"""Make the pictures and numbers an art critique needs, for one model on the review board.

    python3 evidence.py "<item id>"        or        python3 evidence.py --file <model.glb> --refs <folder with front.png ...>
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO = Path(__file__).resolve().parents[4]
BOARD = os.environ.get("COHORS_FACTORY_BOARD_URL", "http://localhost:3030")
OUT = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "cohors-critique"
SIDES = ("front", "right", "back", "left")
BACK, CELL = (38, 42, 50), 480


def board_item(item_id):
    with urllib.request.urlopen(f"{BOARD}/api/items/{urllib.parse.quote(item_id, safe='')}", timeout=60) as r:
        return json.load(r)["item"]


def inside(path):
    p = (REPO / path).resolve()
    if not p.is_relative_to(REPO) or not p.is_file():
        sys.exit(f"not a file of this project: {path}")
    return p


def reference(path):
    """A reference with its mask as alpha; a plain background is keyed when there is no mask."""
    im = Image.open(path).convert("RGB")
    mask = path.with_name(path.stem + "_mask.png")
    if mask.is_file():
        alpha = Image.open(mask).convert("L").resize(im.size)
    else:
        a = np.asarray(im).astype(float)
        border = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])
        alpha = Image.fromarray(((np.linalg.norm(a - np.median(border, 0), axis=2) > 26) * 255).astype(np.uint8))
    im.putalpha(alpha)
    return im


def fit(im, size=CELL):
    """Crop to the object and scale it to the same height, feet on the same line."""
    box = im.getchannel("A").point(lambda v: 255 if v > 100 else 0).getbbox()
    cell = Image.new("RGBA", (size, size))
    if box:
        im = im.crop(box)
        k = min(size * 0.94 / im.width, size * 0.94 / im.height)
        im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
        cell.paste(im, ((size - im.width) // 2, size - im.height - round(size * 0.03)))
    return cell


def solid(im):
    out = Image.new("RGB", im.size, BACK)
    out.paste(im, mask=im.getchannel("A"))
    return out


def grey(im):
    out = im.convert("RGB").convert("L").convert("RGBA")
    out.putalpha(im.getchannel("A"))
    return solid(out)


def black(im):
    out = Image.new("RGB", im.size, (225, 225, 225))
    out.paste((0, 0, 0), mask=im.getchannel("A").point(lambda v: 255 if v > 100 else 0))
    return out


def sheet(rows, path):
    font = ImageFont.load_default(20)
    wide = max(sum(c.width for c in cells) for _, cells in rows)
    out = Image.new("RGB", (wide, sum(max(c.height for c in cells) + 28 for _, cells in rows)), (20, 22, 27))
    d, y = ImageDraw.Draw(out), 0
    for title, cells in rows:
        d.text((8, y + 3), title, font=font, fill=(235, 235, 235))
        x = 0
        for c in cells:
            out.paste(c, (x, y + 28))
            x += c.width
        y += max(c.height for c in cells) + 28
    out.save(path)


def pixels(im):
    a = np.asarray(im).astype(float)
    return a[a[..., 3] > 200][:, :3]


def light(rgb):
    return rgb @ np.array([0.2126, 0.7152, 0.0722])


def spread(rgb):
    lo, hi = np.percentile(light(rgb), (5, 95))
    return hi - lo


def height_of(item):
    """Stages before the game mesh have no true size yet: take the height of the profile."""
    try:
        with urllib.request.urlopen(f"{BOARD}/api/factory/assets/{item['asset_id']}", timeout=20) as r:
            return float(json.load(r)["profile"].get("height", 0))
    except (OSError, ValueError, KeyError):
        return 0.0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("item", nargs="?")
    ap.add_argument("--file")
    ap.add_argument("--refs")
    a = ap.parse_args()
    refs, height = {}, 0.0
    if a.item:
        item = board_item(a.item)
        if item["kind"] != "model":
            sys.exit(f"this item is a {item['kind']}: open its files directly: {[item['path']] + [m['path'] for m in item['media']]}")
        model, name = inside(item["path"]), item["asset_id"] + "-" + item["slot"]
        refs = {r["label"].split()[0].lower(): inside(r["path"]) for r in item["refs"]}
        if item["slot"] in ("F01-GEN", "F02-INS"):
            height = height_of(item)
    elif a.file:
        model, name = inside(a.file), Path(a.file).stem
    else:
        ap.error("give an item id or --file")
    if a.refs:
        folder = (REPO / a.refs).resolve()
        refs |= {s: inside(folder / f"{s}.png") for s in (*SIDES, "hero") if (folder / f"{s}.png").is_file()}
    found = re.search(r"[a-z]-[a-z]{3}-(unit|bld)-\d\d", str(model).lower())  # for the shader and effects of the game
    asset = found[0] if found else ""
    out = OUT / re.sub(r"[^A-Za-z0-9-]+", "-", name)
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    godot = os.environ.get("COHORS_FACTORY_GODOT", "godot")
    run = subprocess.run([godot, "--path", str(REPO / "godot"), "--screen", "0", "--windowed", "--resolution", "640x360", "--script", "res://tools/critique_shots.gd", "--", str(model), str(out), str(height), asset],
                         capture_output=True, text=True, timeout=120)
    size = next((l for l in run.stdout.splitlines() if l.startswith("SIZE")), None)
    if not size:
        sys.exit("Godot made no pictures:\n" + (run.stdout + run.stderr)[-1500:])

    side = {s: fit(Image.open(out / f"side-{s}.png").convert("RGBA")) for s in SIDES}
    game = [fit(Image.open(out / f"game-{s}.png").convert("RGBA")) for s in SIDES]
    ref = {s: fit(reference(refs[s])) for s in SIDES if s in refs}
    blank = Image.new("RGBA", (CELL, CELL))
    rows = [("References: front, right, back, left", [solid(ref.get(s, blank)) for s in SIDES])] if ref else []
    sheet(rows + [("Model, the same sides", [solid(side[s]) for s in SIDES])], out / "1-compare.png")
    sheet([("Camera of the match: front, right, back, left", [solid(g) for g in game]), ("Without colour", [grey(g) for g in game]),
           ("Silhouette", [black(g) for g in game])], out / "2-form.png")
    big = [("The hero picture, and the model from the front of the match", [solid(fit(reference(refs["hero"]), 960)), solid(fit(Image.open(out / "game-front.png").convert("RGBA"), 960))])] if "hero" in refs else \
          [("The model from the front of the match", [solid(fit(Image.open(out / "game-front.png").convert("RGBA"), 960))])]
    sheet(big, out / "3-close.png")
    zooms = [Image.open(out / f"zoom-{z}.png").convert("RGB") for z in (18, 38, 60)]
    scale = max(1, 1400 // sum(z.width for z in zooms))
    sheet([("True size on a 1080 line screen, zoom 18, 38 and 60 m", zooms),
           (f"The same, {scale} times larger", [z.resize((z.width * scale, z.height * scale), Image.NEAREST) for z in zooms])], out / "4-game.png")

    print("PICTURES")
    for p in sorted(out.glob("[1-4]-*.png")):
        print(" ", p)
    print("MEASUREMENTS\n ", size.lower())
    for s in ref:
        x, y = (np.asarray(i.getchannel("A")) > 100 for i in (ref[s], side[s]))
        r, m = pixels(ref[s]), pixels(side[s])
        print(f"  {s}: outline match {(x & y).sum() / max(1, (x | y).sum()):.2f}, colour distance {np.abs(r.mean(0) - m.mean(0)).mean():.0f}, "
              f"contrast range {spread(m):.0f} (reference {spread(r):.0f})")
    ground = light(np.asarray(zooms[2])[0, 0].astype(float))
    print(f"  against the ground: {light(pixels(game[0])).mean() - ground:+.0f} in brightness")


if __name__ == "__main__":
    main()
