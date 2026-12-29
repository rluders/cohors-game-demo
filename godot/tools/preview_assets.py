#!/usr/bin/env python3
"""Copy candidate models into assets/preview/, so the game can be looked at before they are approved.

The folder is ignored by Git: nothing unapproved is ever committed through it. The game prefers an approved asset
in assets/, then a preview, then the greybox. Run it again when art-production/ changes; --clear removes the folder.

With --art it makes the pictures of the game (portraits, unit pictures, textures, menu and loading) from the hero and
reference art instead and writes them to assets/, which is committed. Use it only when that art is approved.

Needs Pillow and numpy.
"""
import argparse
import json
import os
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "art-production"
WEB = ROOT / "website/public/assets"
ASSETS = ROOT / "godot/assets"
OUT = ASSETS / "preview"

FACTIONS = ("h-dom", "o-cln")
NUMBERS = {"bld": range(1, 7), "unit": range(1, 8)}
ON_FOOT = (1, 2, 3, 7)
TEXTURE_SIZE = 512
PORTRAIT_SIZE = 192
SPRITE_HEIGHT = 512
# Texture name: (environment brief, row, column) on its material board.
TEXTURES = {
    "dirt": (1, 0, 0),
    "dirt_rocks": (1, 0, 1),
    "grass": (7, 0, 1),
    "gravel": (1, 0, 3),
    "rock": (7, 0, 2),
    "sand": (5, 0, 1),
    "shallows": (5, 1, 1),
    "water": (5, 1, 2),
    "ancient": (8, 0, 1),
    "ore": (3, 0, 3),
}
# Picture name: (interface brief, part of the mockup without its blank controls).
PICTURES = {"menu": ("ui-menu-01", (530, 0, 1536, 1024)), "loading": ("ui-load-01", None)}
# Left edges and top edges of the tiles on a 1536x1024 board, inside their borders.
BOARD_X, BOARD_Y, TILE = (24, 410, 792, 1170), (112, 532), 344


def newest(folder: Path, view: str) -> Path | None:
    """The latest image of a view; superseded ones live in a subfolder and are not considered."""
    found = sorted(folder.glob(f"chatgpt/*-{view}-1.png"))
    return found[-1] if found else None


def tileable(image: Image.Image, blend: float = 0.2) -> Image.Image:
    """Fold each edge over the opposite one, so that the texture repeats without a seam."""
    pixels = np.asarray(image.convert("RGB")).astype(np.float32)
    # Even out the lighting first: the repeat of a bright corner is more visible than any seam.
    low = np.asarray(image.convert("RGB").filter(ImageFilter.GaussianBlur(image.width / 6))).astype(np.float32)
    pixels = np.clip(pixels - (low - low.mean(axis=(0, 1))) * 0.8, 0, 255)
    for axis in (0, 1):
        pixels = np.moveaxis(pixels, axis, 0)
        width = int(len(pixels) * blend)
        ramp = np.linspace(0, 1, width, dtype=np.float32)[:, None, None]
        head, tail = pixels[:width], pixels[-width:]
        pixels = np.concatenate([tail * (1 - ramp) + head * ramp, pixels[width:-width]])
        pixels = np.moveaxis(pixels, 0, axis)
    return Image.fromarray(pixels.astype(np.uint8))


def cut_out(path: Path) -> Image.Image:
    """Remove the plain studio background and the soft shadow on it."""
    image = Image.open(path).convert("RGB")
    pixels = np.asarray(image).astype(np.int16)
    red, blue = pixels[..., 0], pixels[..., 2]
    value = pixels.mean(axis=2)
    smooth = np.asarray(image.convert("L").filter(ImageFilter.GaussianBlur(1))).astype(np.int16)
    slope = np.abs(np.gradient(smooth)[0]) + np.abs(np.gradient(smooth)[1])
    # Background and shadow are neutral and smooth. The ceramic is warm, everything else has edges.
    plain = (np.abs(red - blue) < 7) & (slope < 4) & (value > 95)
    fill = Image.fromarray(np.where(plain, 255, 0).astype(np.uint8))
    fill = fill.filter(ImageFilter.MinFilter(3))
    ImageDraw.floodfill(fill, (4, 4), 128)
    # Gaps enclosed by the figure, such as between the legs: the same colour as the backdrop, over some area.
    background = pixels[4:40, 4:40].reshape(-1, 3).mean(axis=0)
    near = np.abs(pixels - background).max(axis=2) < 34
    mask = np.asarray(fill).copy()
    seeds = np.argwhere((mask == 255) & near)
    for y, x in seeds[:: max(1, len(seeds) // 4000)]:
        if fill.getpixel((int(x), int(y))) == 255:
            before = np.asarray(fill) == 128
            trial = fill.copy()
            ImageDraw.floodfill(trial, (int(x), int(y)), 128)
            if ((np.asarray(trial) == 128) & ~before).sum() > 900:
                fill = trial
            else:
                ImageDraw.floodfill(fill, (int(x), int(y)), 0)
    gone = Image.fromarray(np.where(np.asarray(fill) == 128, 255, 0).astype(np.uint8)).filter(ImageFilter.MaxFilter(5))
    alpha = Image.eval(gone, lambda v: 255 - v).filter(ImageFilter.GaussianBlur(0.8))
    image.putalpha(alpha)
    return image.crop(Image.eval(alpha, lambda v: 255 if v > 128 else 0).getbbox())


def portrait(figure: Image.Image, is_person: bool) -> Image.Image:
    """A square for the interface: head and shoulders of a person, everything of the rest."""
    width, height = figure.size
    if is_person:
        side = int(height * 0.42)
        head = figure.crop((0, 0, width, int(height * 0.12))).getchannel("A").getbbox()
        middle = (head[0] + head[2]) // 2
        figure = figure.crop((middle - side // 2, -int(side * 0.04), middle - side // 2 + side, int(side * 0.96)))
    else:
        side = int(max(width, height) * 1.06)
        square = Image.new("RGBA", (side, side))
        square.alpha_composite(figure, ((side - width) // 2, (side - height) // 2))
        figure = square
    return figure.resize((PORTRAIT_SIZE, PORTRAIT_SIZE), Image.LANCZOS)


def save(image: Image.Image, relative: str) -> None:
    target = ASSETS / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    image.save(target, quality=90, method=6)


def copy(source: Path, relative: str) -> None:
    target = OUT / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    # Unchanged files keep their time stamp, so Godot does not import them again.
    if not target.exists() or target.read_bytes() != source.read_bytes():
        shutil.copyfile(source, target)


def factory_model(name: str) -> Path | None:
    """The newest export of the asset factory (art-production/pipeline) that was not refused and is not out of date."""
    for record in ART.glob(f"*/{name}/factory/manifest.json"):
        for version in json.loads(record.read_text())["versions"]:  # newest first
            path = ROOT / version["dir"] / f"{name}.glb"
            usable = version["status"] in ("approved", "to_review") and not version["stale"]
            if version["stage"] == "export" and usable and path.exists():
                return path
    return None


def model(kind: str, faction: str, number: int) -> list[str]:
    name = f"{faction}-{kind}-{number:02}"
    if path := factory_model(name):
        copy(path, f"models/{name}/{name}.glb")
        return []
    # The current pipeline writes ai.glb; lowpoly.glb is from the one before it.
    for source in ("ai", "lowpoly"):
        path = WEB / f"models/{name}/{source}.glb"
        if path.exists():
            copy(path, f"models/{name}/{name}.glb")
            return []
    return [f"{name}: model"]


def building_art(faction: str, number: int) -> list[str]:
    name = f"{faction}-bld-{number:02}"
    hero = newest(ART / "buildings" / name, "hero01") or WEB / f"previews/{name}/hero01.webp"
    if not hero.exists():
        return [f"{name}: portrait"]
    save(portrait(cut_out(hero), False), f"portraits/{name}.webp")
    return []


def unit_art(faction: str, number: int) -> list[str]:
    name, is_person = f"{faction}-unit-{number:02}", number in ON_FOOT
    folder = ART / ("characters" if is_person else "vehicles") / name
    # Units drawn on this machine keep their hero in refs/; a figure that is modelled without its weapon has one with it.
    drawn = [f for f in (folder / "refs/hero-with-staff.png", folder / "refs/hero.png") if f.exists()]
    hero = newest(folder, "hero01") or (drawn[0] if drawn else None)
    if hero is None:
        return [f"{name}: portrait and picture"]
    figure = cut_out(hero)
    save(portrait(figure, is_person), f"portraits/{name}.webp")
    # Stands in for the model until there is one.
    figure.thumbnail((SPRITE_HEIGHT * 2, SPRITE_HEIGHT), Image.LANCZOS)
    save(figure, f"sprites/{name}.webp")
    return []


def texture(name: str) -> list[str]:
    brief, row, column = TEXTURES[name]
    board = newest(ART / f"concept-art/env-rb-{brief:02}", "mat01")
    if board is None:
        return [f"{name}: texture"]
    x, y = BOARD_X[column], BOARD_Y[row]
    tile = tileable(Image.open(board).crop((x, y, x + TILE, y + TILE)))
    save(tile.resize((TEXTURE_SIZE, TEXTURE_SIZE), Image.LANCZOS), f"textures/{name}.webp")
    return []


def picture(name: str) -> list[str]:
    brief, box = PICTURES[name]
    source = newest(ART / "ui" / brief, "con01")
    if source is None:
        return [f"{name}: picture"]
    save(Image.open(source).convert("RGB").crop(box), f"pictures/{name}.webp")
    return []


def run(job: tuple) -> list[str]:
    return job[0](*job[1:])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--clear", action="store_true", help="remove the previews and stop")
    parser.add_argument("--art", action="store_true", help="write the approved 2D art to assets/ instead")
    options = parser.parse_args()
    if options.clear:
        shutil.rmtree(OUT, ignore_errors=True)
        return 0
    if options.art:
        jobs = [(make, faction, number) for make, kind in ((building_art, "bld"), (unit_art, "unit")) for faction in FACTIONS for number in NUMBERS[kind]]
        jobs += [(texture, name) for name in TEXTURES] + [(picture, name) for name in PICTURES]
    else:
        jobs = [(model, kind, faction, number) for kind in ("bld", "unit") for faction in FACTIONS for number in NUMBERS[kind]]
    with ProcessPoolExecutor(max_workers=max(1, min(6, (os.cpu_count() or 2) // 2))) as pool:
        missing = [entry for entries in pool.map(run, jobs) for entry in entries]
    for entry in missing:
        print(f"missing  {entry}")
    print(f"{len(jobs) - len(missing)} of {len(jobs)} done, in {(ASSETS if options.art else OUT).relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
