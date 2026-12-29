"""Cuts an orthographic sheet (ortho.png) into one picture per view."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


def label(mask: np.ndarray) -> np.ndarray:
    """Connected components (4 neighbours) of a boolean picture; 0 is background."""
    h, w = mask.shape
    ids = np.arange(h * w).reshape(h, w)
    pairs = np.concatenate([np.stack([ids[:, 1:][m], ids[:, :-1][m]], 1) for m in [mask[:, 1:] & mask[:, :-1]]]
                           + [np.stack([ids[1:][m], ids[:-1][m]], 1) for m in [mask[1:] & mask[:-1]]])
    root = np.arange(h * w)
    while True:
        low = np.minimum(root[pairs[:, 0]], root[pairs[:, 1]])
        new = root.copy()
        np.minimum.at(new, root[pairs[:, 0]], low)
        np.minimum.at(new, root[pairs[:, 1]], low)
        new = new[new]
        if np.array_equal(new, root):
            break
        root = new
    out = np.zeros(h * w, np.int32)
    flat = mask.ravel()
    out[flat] = np.unique(root[flat], return_inverse=True)[1] + 1
    return out.reshape(h, w)


def silhouette(im: Image.Image) -> np.ndarray:
    """Everything that differs from the plain background, without holes and without thin ground lines."""
    a = np.asarray(im.convert("RGB")).astype(np.float32)
    border = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])
    far = np.linalg.norm(a - np.median(border, axis=0), axis=2) > 24
    tall = far.copy()  # keep only pixels in vertical runs of 6 or more: a ground line is thinner
    for up in range(1, 6):
        tall[up:] &= far[:-up]
        tall[:up] = False
    keep = tall.copy()
    for down in range(1, 6):
        keep[:-down] |= tall[down:]
    m = Image.fromarray((keep * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))
    framed = Image.new("L", (m.width + 2, m.height + 2))
    framed.paste(m, (1, 1))
    ImageDraw.floodfill(framed, (0, 0), 128)
    return (np.asarray(framed)[1:-1, 1:-1] != 128)


def panels(path: Path) -> list[Image.Image]:
    """The views in the top row of the sheet, from left to right, each alone on the plain background."""
    im = Image.open(path).convert("RGB")
    solid = silhouette(im)
    rows = np.flatnonzero(np.diff(np.concatenate([[0], solid.any(1).astype(np.int8), [0]])))
    bands = [(a, b) for a, b in rows.reshape(-1, 2) if b - a > 0.08 * im.height]
    if not bands:
        return []
    top, bottom = bands[0]
    parts = label(solid[top:bottom])
    count = np.bincount(parts.ravel())
    boxes = {}
    for i in range(1, len(count)):
        if count[i] > 60:
            y, x = np.nonzero(parts == i)
            boxes[i] = [x.min(), y.min(), x.max() + 1, y.max() + 1]
    # Views are the large parts. Small ones (an antenna, a scale figure) belong to a view only when they overlap it.
    big = sorted((i for i in boxes if count[i] > 0.12 * count[1:].max()), key=lambda i: boxes[i][0])
    paper = tuple(int(v) for v in np.median(np.asarray(im)[:4].reshape(-1, 3), axis=0))
    out = []
    for b in big:
        x0, _, x1, _ = boxes[b]
        mine = np.isin(parts, [b] + [i for i in boxes if i not in big and boxes[i][0] >= x0 - 2 and boxes[i][2] <= x1 + 2])
        y, x = np.nonzero(mine)
        box = (x.min(), y.min() + top, x.max() + 1, y.max() + 1 + top)
        only = Image.fromarray((mine[y.min():y.max() + 1, x.min():x.max() + 1] * 255).astype(np.uint8))
        side = int(max(only.size) * 1.12)
        canvas = Image.new("RGB", (side, side), paper)
        canvas.paste(im.crop(tuple(int(v) for v in box)), ((side - only.width) // 2, (side - only.height) // 2), only)
        out.append(canvas)
    return out


def extra(path: Path, views: int) -> Image.Image | None:
    """The largest single picture outside the first `views` views: the weapon, or the view from above."""
    im = Image.open(path).convert("RGB")
    parts = label(silhouette(im))
    count = np.bincount(parts.ravel())
    boxes = {}
    for i in np.argsort(-count):
        if i and count[i] > 0.002 * parts.size and len(boxes) < 14:
            y, x = np.nonzero(parts == i)
            boxes[i] = (int(x.min()), int(y.min()), int(x.max()) + 1, int(y.max()) + 1)
    if not boxes:
        return None
    first = min(b[1] for b in boxes.values())
    line = first + max(b[3] - b[1] for b in boxes.values() if b[1] < first + 0.12 * im.height)
    row = sorted((i for i, b in boxes.items() if b[1] < line - 0.05 * im.height), key=lambda i: boxes[i][0])
    rest = [i for i in boxes if i not in row[:views]]
    if not rest:
        return None
    best = max(rest, key=lambda i: count[i])
    box = boxes[best]
    only = Image.fromarray((parts[box[1]:box[3], box[0]:box[2]] == best).astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(3))
    side = int(max(only.size) * 1.12)
    canvas = Image.new("RGB", (side, side), tuple(int(v) for v in np.median(np.asarray(im)[:4].reshape(-1, 3), axis=0)))
    canvas.paste(im.crop(box), ((side - only.width) // 2, (side - only.height) // 2), only)
    return canvas


def split(folder: Path) -> list[str]:
    """Write the views of refs/ortho.png to factory/panels/, each also mirrored, and the largest other picture
    as extra.png: a weapon or the view from above. Repeated only when the sheet changed. Returns the views."""
    sheet, target = folder / "refs/ortho.png", folder / "factory/panels"
    if not sheet.exists():
        return []
    done = sorted(target.glob("view-?.png"))
    if not done or done[0].stat().st_mtime < sheet.stat().st_mtime:
        target.mkdir(parents=True, exist_ok=True)
        for old in target.glob("view-*.png"):
            old.unlink()
        for n, im in enumerate(panels(sheet), 1):
            im.save(target / f"view-{n}.png")
            im.transpose(Image.FLIP_LEFT_RIGHT).save(target / f"view-{n}-mirrored.png")
        done = sorted(target.glob("view-?.png"))
    more = target / "extra.png"
    if not more.exists() or more.stat().st_mtime < sheet.stat().st_mtime:
        picture = extra(sheet, min(len(done), 4))
        if picture:
            picture.save(more)
    return [p.relative_to(folder).as_posix() for p in done]
