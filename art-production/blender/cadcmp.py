#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "pillow", "scipy", "opencv-python-headless"]
# ///
"""Compare a model's orthographic clay render with a CAD elevation (cad01..cad05 references).

    ./cadcmp.py --cad cad01.png --model front.png --out cmp_front.png [--json result.json]

CAD: black line art on white. Its silhouette is everything not reachable from the border through
white. Model: RGBA render (transparent background, Workbench clay, pad included). Both are scaled
uniformly by the pad width (the widest, lowest element on every elevation) and bottom-aligned.
Prints silhouette IoU, height ratio (model / CAD) and line F1 (CAD ink vs model creases, 3 px).
"""
import argparse
import json

import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as ndi


def cad_silhouette(path):
    g = np.asarray(Image.open(path).convert("L")).astype(np.uint8)
    ink = g < 150
    closed = ndi.binary_closing(ink, np.ones((5, 5)), iterations=1)
    lab, n = ndi.label(~closed)
    border = set(np.unique(np.r_[lab[0], lab[-1], lab[:, 0], lab[:, -1]])) - {0}
    bg = np.isin(lab, list(border))
    sil = ~bg
    lab2, n2 = ndi.label(sil)  # keep big parts only (drop stray marks)
    if n2:
        sizes = ndi.sum(sil, lab2, range(1, n2 + 1))
        keep = np.isin(lab2, 1 + np.flatnonzero(sizes > 0.002 * sil.size))
        sil = keep
    return sil, ink & ndi.binary_dilation(sil, iterations=3)


def model_silhouette(path):
    im = np.asarray(Image.open(path).convert("RGBA"))
    sil = im[..., 3] > 127
    g = cv2.cvtColor(im[..., :3], cv2.COLOR_RGB2GRAY)
    g = np.where(sil, g, 255).astype(np.uint8)
    edges = cv2.Canny(g, 20, 60) > 0
    edges |= sil ^ ndi.binary_erosion(sil, iterations=1)
    return sil, edges


def bbox(m):
    ys, xs = np.nonzero(m)
    return xs.min(), ys.min(), xs.max() + 1, ys.max() + 1


def align(src, s, dx, dy, shape, sy=None):
    M = np.float32([[s, 0, dx], [0, sy or s, dy]])
    return cv2.warpAffine(src.astype(np.uint8), M, (shape[1], shape[0]), flags=cv2.INTER_NEAREST) > 0


def compare(cad, model, out=None, tol=3, stretch=False):
    """stretch: fit height separately (AI elevations distort proportions; layout still holds)."""
    cs, ci = cad_silhouette(cad)
    ms, me = model_silhouette(model)
    cx0, cy0, cx1, cy1 = bbox(cs)
    mx0, my0, mx1, my1 = bbox(ms)
    s = (cx1 - cx0) / (mx1 - mx0)
    dx = (cx0 + cx1) / 2 - s * (mx0 + mx1) / 2
    sy = (cy1 - cy0) / (my1 - my0) if stretch else s
    dy = cy1 - sy * my1
    ms2, me2 = align(ms, s, dx, dy, cs.shape, sy), align(me, s, dx, dy, cs.shape, sy)
    inter, union = (cs & ms2).sum(), (cs | ms2).sum()
    iou = inter / union
    hr = ((my1 - my0) * s) / (cy1 - cy0)  # before any stretch
    rec = (ci & ndi.binary_dilation(me2, iterations=tol)).sum() / max(ci.sum(), 1)
    pre = (me2 & ndi.binary_dilation(ci, iterations=tol)).sum() / max(me2.sum(), 1)
    f1 = 2 * rec * pre / max(rec + pre, 1e-9)
    r = {"iou": round(float(iou), 4), "height_ratio": round(float(hr), 4),
         "line_recall": round(float(rec), 3), "line_precision": round(float(pre), 3), "line_f1": round(float(f1), 3)}
    if out:
        H, W = cs.shape
        a = np.full((H, W, 3), 255, np.uint8)  # silhouette diff
        a[cs & ~ms2] = (230, 60, 60)
        a[ms2 & ~cs] = (60, 120, 230)
        a[cs & ms2] = (200, 200, 200)
        b = np.zeros((H, W, 3), np.uint8)  # lines
        b[ci] = (255, 60, 60)
        b[me2] = (60, 220, 255)
        b[ci & ndi.binary_dilation(me2, iterations=tol)] = (255, 255, 255)
        Image.fromarray(np.concatenate([a, b], 1)).save(out)
    print(json.dumps(r))
    return r


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--cad", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--out")
    ap.add_argument("--json")
    ap.add_argument("--stretch", action="store_true")
    a = ap.parse_args()
    r = compare(a.cad, a.model, a.out, stretch=a.stretch)
    if a.json:
        json.dump(r, open(a.json, "w"))
