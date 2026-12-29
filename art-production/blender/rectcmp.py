"""Overlay a clay render's edges (cyan) on the rectified hero, per plane, gridded in model metres.
    python3 rectcmp.py --hero hero01.png --clay clay_herocam.png --cam cam_matrix.json --out-prefix /path/rc
"""
import argparse
import json

import numpy as np
from PIL import Image

import rectify
import score

PLANES = {  # plane, at, span, height
    "front": ("front", -0.55, (-3.0, 3.0), (0.0, 2.3)),
    "left": ("left", -2.5, (-0.9, 2.9), (0.0, 2.3)),
    "top": ("top", 1.75, (-3.0, 3.0), None),
}


def run(hero, clay, cam, prefix, ppm=160, planes=None):
    cam = json.load(open(cam))
    X0 = cam["P"].get("X0", -2.5)
    out = []
    for name, (pl, at, span, height) in PLANES.items():
        if planes and name not in planes:
            continue
        if name == "left":
            at = X0
        h, a, b = rectify.rectify(hero, cam, pl, at, ppm, span, height or (0, 1))
        c, _, _ = rectify.rectify(clay, cam, pl, at, ppm, span, height or (0, 1))
        e = score.edges(np.asarray(c.convert("L")).astype(float) / 255, 0.12)
        arr = np.asarray(h).copy()
        arr[e] = (0, 255, 255)
        im = rectify.grid(Image.fromarray(arr), a, b, pl, ppm)
        p = f"{prefix}_{name}.png"
        im.save(p)
        out.append(p)
    print("\n".join(out))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--hero", required=True)
    ap.add_argument("--clay", required=True)
    ap.add_argument("--cam", required=True)
    ap.add_argument("--out-prefix", required=True)
    ap.add_argument("--planes", nargs="*")
    a = ap.parse_args()
    run(a.hero, a.clay, a.cam, a.out_prefix, planes=a.planes)
