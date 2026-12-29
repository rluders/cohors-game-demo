#!/usr/bin/env python3
"""Cut the elevation panels of an orthographic sheet (ort01 / CAD elevations) into the square,
black-background, common-scale views that Pixal3DMultiViewConditioning expects.

    python prep_views.py SHEET.png OUTDIR --map front=0,left=1,back=2 [--mirror left] [--preview]

Panels are found automatically in the sheet's top row (columns of non-background pixels
separated by gaps). --map assigns panel indices (left to right, 0-based) to rig views
(front 0 deg, left = camera on +X, back, right = camera on -X; see nodes_trellis2._VIEW_AZIMUTHS).
In the rig's "left" image the object's front is on the image's LEFT; in "right" it is on the RIGHT.
--mirror flips a panel horizontally (AI sheets sometimes draw a side mirrored).

Everything keeps the sheet's pixel scale (one scale for all views, as the rig requires): the
largest view extent fills 1/1.1 of the 1024 frame. Each view is centred on its own bounding box.
Scale bars, ground lines and the 1.8 m human silhouette are removed (thin rows, small components).
Writes OUTDIR/<view>.png and OUTDIR/views.json (panel boxes, scale), plus _preview.png.
"""
from __future__ import annotations

import argparse
import json
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

S = 1024
PAD = 1.1


def bg_mask(a: np.ndarray, thr: float) -> np.ndarray:
    """True where the pixel differs from the sheet background (median of the border)."""
    border = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])
    bg = np.median(border, axis=0)
    return np.linalg.norm(a.astype(np.float32) - bg, axis=2) > thr


def runs(profile: np.ndarray, min_gap: int, min_len: int) -> list[tuple[int, int]]:
    out, start, gap = [], None, 0
    for i, v in enumerate(profile):
        if v:
            if start is None:
                start = i
            gap = 0
        elif start is not None:
            gap += 1
            if gap >= min_gap:
                if i - gap - start + 1 >= min_len:
                    out.append((start, i - gap + 1))
                start, gap = None, 0
    if start is not None and len(profile) - start >= min_len:
        out.append((start, len(profile) - gap))
    return out


def components(m: np.ndarray) -> np.ndarray:
    """4-connected labels (BFS); fine for masks downsampled to a few hundred px."""
    lab = np.zeros(m.shape, np.int32)
    n = 0
    H, W = m.shape
    for y, x in zip(*np.nonzero(m)):
        if lab[y, x]:
            continue
        n += 1
        q = deque([(y, x)])
        lab[y, x] = n
        while q:
            cy, cx = q.popleft()
            for ny, nx in ((cy + 1, cx), (cy - 1, cx), (cy, cx + 1), (cy, cx - 1)):
                if 0 <= ny < H and 0 <= nx < W and m[ny, nx] and not lab[ny, nx]:
                    lab[ny, nx] = n
                    q.append((ny, nx))
    return lab


def fill_holes(m: np.ndarray) -> np.ndarray:
    im = Image.fromarray((~m).astype(np.uint8) * 255)
    big = Image.new("L", (im.width + 2, im.height + 2), 255)
    big.paste(im, (1, 1))
    ImageDraw.floodfill(big, (0, 0), 128)
    outside = np.asarray(big)[1:-1, 1:-1] == 128
    return ~outside


def clean(m: np.ndarray, ds: int = 4) -> np.ndarray:
    """Drop thin horizontal lines (ground line, scale bar) and small parts (human silhouette)."""
    m = m.copy()
    H, W = m.shape
    # rows that are a long thin line: >60 % filled but the rows 6 px above/below are mostly empty
    fill = m.mean(1)
    for y in range(H):
        if fill[y] > 0.6:
            above = fill[max(0, y - 6)]
            below = fill[min(H - 1, y + 6)]
            if min(above, below) < 0.35:
                m[y] = False
    small = m[::ds, ::ds]
    lab = components(small)
    if lab.max() == 0:
        return m
    sizes = np.bincount(lab.ravel())
    sizes[0] = 0
    keep = sizes >= 0.04 * sizes.max()
    keep_small = keep[lab]
    keep_full = np.repeat(np.repeat(keep_small, ds, 0), ds, 1)[:H, :W]
    return fill_holes(m & keep_full)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("sheet", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--map", required=True, help="front=0,left=1,back=2[,right=3]")
    ap.add_argument("--mirror", default="", help="comma list of views to flip horizontally")
    ap.add_argument("--thr", type=float, default=28.0)
    ap.add_argument("--row", default="top", help="'top' (elevation row) or y0:y1 in px")
    ap.add_argument("--boxes", help="explicit panel boxes x0:y0:x1:y1;... instead of detection")
    a = ap.parse_args()

    img = Image.open(a.sheet).convert("RGB")
    arr = np.asarray(img)
    m = bg_mask(arr, a.thr)
    if a.boxes:
        boxes = [tuple(int(v) for v in b.split(":")) for b in a.boxes.split(";")]
    else:
        if a.row == "top":
            rows = runs(m.mean(1) > 0.004, min_gap=12, min_len=40)
            y0, y1 = rows[0]
        else:
            y0, y1 = (int(v) for v in a.row.split(":"))
        cols = runs(m[y0:y1].mean(0) > 0.004, min_gap=10, min_len=40)
        boxes = []
        for x0, x1 in cols:
            sub = m[y0:y1, x0:x1]
            ys = np.nonzero(sub.any(1))[0]
            boxes.append((x0, y0 + ys[0], x1, y0 + ys[-1] + 1))
    views = dict(kv.split("=") for kv in a.map.split(","))
    mirror = set(filter(None, a.mirror.split(",")))
    crops = {}
    for name, idx in views.items():
        x0, y0, x1, y1 = boxes[int(idx)]
        cm = clean(m[y0:y1, x0:x1])
        ys, xs = np.nonzero(cm)
        bb = (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)
        rgb = arr[y0:y1, x0:x1][bb[1]:bb[3], bb[0]:bb[2]]
        alpha = cm[bb[1]:bb[3], bb[0]:bb[2]]
        if name in mirror:
            rgb, alpha = rgb[:, ::-1], alpha[:, ::-1]
        crops[name] = (rgb, alpha)
    ext = max(max(r.shape[0], r.shape[1]) for r, _ in crops.values())
    scale = S / (ext * PAD)
    a.out.mkdir(parents=True, exist_ok=True)
    prev = Image.new("RGB", (256 * len(crops), 256))
    for i, (name, (rgb, alpha)) in enumerate(crops.items()):
        h, w = alpha.shape
        nw, nh = max(1, round(w * scale)), max(1, round(h * scale))
        tile = Image.fromarray(np.ascontiguousarray(rgb)).resize((nw, nh), Image.LANCZOS)
        am = Image.fromarray(np.ascontiguousarray(alpha).astype(np.uint8) * 255).resize((nw, nh), Image.LANCZOS)
        canvas = Image.new("RGB", (S, S), (0, 0, 0))
        canvas.paste(tile, ((S - nw) // 2, (S - nh) // 2), am)
        canvas.save(a.out / f"{name}.png")
        prev.paste(canvas.resize((256, 256)), (i * 256, 0))
    prev.save(a.out / "_preview.png")
    (a.out / "views.json").write_text(json.dumps({
        "sheet": str(a.sheet), "boxes": [list(map(int, b)) for b in boxes], "map": views,
        "mirror": sorted(mirror), "px_extent": int(ext), "scale": scale, "pad": PAD}, indent=2) + "\n")
    print("panels", [list(map(int, b)) for b in boxes], "->", list(crops))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
