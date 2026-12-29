"""Rectify the CON-02 hero onto a building plane through the solved camera: a metric elevation read
straight from the hero, gridded in MODEL coordinates (before herofit's _dx/_dy shift and ZS scale),
so feature positions can be typed into the build spec.

    python3 rectify.py --hero hero01.png --cam cam_matrix.json --plane front --at -0.55 --out front.png
planes: front (y = at, looking +Y), left (x = at, looking +X), right (x = at, looking -X), top (z = at)
cam_matrix.json is written from Blender (world_to_cam 4x4, lens, sensor, W, H, P with _dx/_dy/ZS).
"""
import argparse
import json

import numpy as np
from PIL import Image, ImageDraw

G = 0.05


def project(cam, pts):
    M = np.array(cam["world_to_cam"])
    p = np.c_[pts, np.ones(len(pts))] @ M.T
    f = cam["lens"] / cam["sensor"]
    u = 0.5 + p[:, 0] / -p[:, 2] * f
    v = 0.5 + p[:, 1] / -p[:, 2] * f * cam["W"] / cam["H"]
    return u * cam["W"], (1 - v) * cam["H"]


def rectify(hero, cam, plane, at, ppm=160, span=(-3.0, 3.0), height=(0.0, 2.4), zs=None):
    P = cam["P"]
    dx, dy, ZS = P.get("_dx", 0), P.get("_dy", 0), zs or P.get("ZS", 1)
    img = np.asarray(Image.open(hero).convert("RGB")).astype(np.float32)
    a = np.arange(span[0], span[1], 1 / ppm)
    if plane == "top":
        b = np.arange(span[0], span[1], 1 / ppm)[::-1]
    else:
        b = np.arange(height[0], height[1], 1 / ppm)[::-1]
    A, B = np.meshgrid(a, b)
    if plane == "front":  # A = model x, B = model z
        X, Y, Z = A + dx, np.full_like(A, at + dy), G + (B - G) * ZS
    elif plane == "left":  # A = model y (front -> back), B = z
        X, Y, Z = np.full_like(A, at + dx), A + dy, G + (B - G) * ZS
    elif plane == "right":  # A = model y back -> front
        X, Y, Z = np.full_like(A, at + dx), -A + dy, G + (B - G) * ZS
    else:  # top: A = x, B = y
        X, Y, Z = A + dx, B + dy, np.full_like(A, G + (at - G) * ZS)
    u, v = project(cam, np.c_[X.ravel(), Y.ravel(), Z.ravel()])
    ui = np.clip(np.round(u).astype(int), 0, img.shape[1] - 1)
    vi = np.clip(np.round(v).astype(int), 0, img.shape[0] - 1)
    out = img[vi, ui].reshape(*A.shape, 3).astype(np.uint8)
    return Image.fromarray(out), a, b


def grid(im, a, b, plane, ppm):
    d = ImageDraw.Draw(im)
    W, H = im.size
    for k in np.arange(np.ceil(a[0] * 10) / 10, a[-1], 0.1):
        x = int((k - a[0]) * ppm)
        major = abs(k * 2 - round(k * 2)) < 1e-6
        d.line([(x, 0), (x, H)], fill=(255, 0, 0) if major else (255, 140, 140), width=1)
        if major:
            d.text((x + 2, 2), f"{k:.1f}", fill=(255, 0, 0))
    bb = b[::-1]
    for k in np.arange(np.ceil(bb[0] * 10) / 10, bb[-1], 0.1):
        y = H - 1 - int((k - bb[0]) * ppm)
        major = abs(k * 2 - round(k * 2)) < 1e-6
        d.line([(0, y), (W, y)], fill=(0, 90, 255) if major else (140, 170, 255), width=1)
        if major:
            d.text((2, y - 12), f"{k:.1f}", fill=(0, 90, 255))
    return im


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--hero", required=True)
    ap.add_argument("--cam", required=True)
    ap.add_argument("--plane", required=True, choices=["front", "left", "right", "top"])
    ap.add_argument("--at", type=float, required=True)
    ap.add_argument("--ppm", type=int, default=160)
    ap.add_argument("--span", type=float, nargs=2, default=(-3.0, 3.0))
    ap.add_argument("--height", type=float, nargs=2, default=(0.0, 2.4))
    ap.add_argument("--out", required=True)
    ap.add_argument("--nogrid", action="store_true")
    a = ap.parse_args()
    cam = json.load(open(a.cam))
    im, xa, xb = rectify(a.hero, cam, a.plane, a.at, a.ppm, a.span, a.height)
    if not a.nogrid:
        im = grid(im, xa, xb, a.plane, a.ppm)
    im.save(a.out)
    print("saved", a.out, im.size)
