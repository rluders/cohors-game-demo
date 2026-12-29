"""Score a hero-camera render against the CON-02 hero: MAE and SSIM inside the hero mask, plus a sheet.

    python3 score.py --hero <hero01.png> --render <render.png> --mask <hero_mask.npy> [--sheet out.png] [--extra a.png b.png]
"""
import argparse

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view as sw
from PIL import Image


def ssim_map(a, b, k=7, step=2):
    A = sw(a, (k, k))[::step, ::step]
    B = sw(b, (k, k))[::step, ::step]
    ma, mb = A.mean((-1, -2)), B.mean((-1, -2))
    va, vb = A.var((-1, -2)), B.var((-1, -2))
    cov = ((A - ma[..., None, None]) * (B - mb[..., None, None])).mean((-1, -2))
    return ((2 * ma * mb + 1e-4) * (2 * cov + 9e-4)) / ((ma ** 2 + mb ** 2 + 1e-4) * (va + vb + 9e-4))


def score(hero, render, mask_npy, sheet=None, extra=()):
    H = Image.open(hero).convert("RGB")
    R = Image.open(render).convert("RGB").resize(H.size)
    h = np.asarray(H).astype(float) / 255
    r = np.asarray(R).astype(float) / 255
    m = np.load(mask_npy)
    mae = float(np.abs(h - r)[m].mean())
    k = 7
    s = ssim_map(h.mean(2), r.mean(2), k, 2)
    mm = m[k // 2::2, k // 2::2][: s.shape[0], : s.shape[1]]
    ss = float(s[mm].mean())
    print(f"MAE {mae:.4f}  SSIM {ss:.4f}  (1-MAE {1 - mae:.3f})")
    if sheet:
        tiles = [H, R] + [Image.open(e).convert("RGB") for e in extra]
        tiles = [t.resize((768, 512)) for t in tiles]
        cols = 2
        rows = (len(tiles) + 1) // 2
        S = Image.new("RGB", (768 * cols, 512 * rows), (40, 40, 40))
        for i, t in enumerate(tiles):
            S.paste(t, ((i % cols) * 768, (i // cols) * 512))
        S.save(sheet)
    return mae, ss


def edges(gray, thr):
    """Sobel magnitude > thr (gray in 0..1)."""
    g = np.pad(gray, 1, mode="edge")
    gx = (g[1:-1, 2:] - g[1:-1, :-2]) * 2 + (g[:-2, 2:] - g[:-2, :-2]) + (g[2:, 2:] - g[2:, :-2])
    gy = (g[2:, 1:-1] - g[:-2, 1:-1]) * 2 + (g[2:, :-2] - g[:-2, :-2]) + (g[2:, 2:] - g[:-2, 2:])
    return np.hypot(gx, gy) > thr


def dilate(m, r):
    out = m.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx * dx + dy * dy <= r * r:
                out |= np.roll(np.roll(m, dy, 0), dx, 1)
    return out


def edge_score(hero, clay, mask_npy, tol=2, out=None):
    """Geometry check that projection cannot fake: edges of an UNTEXTURED render from the hero camera
    vs the hero's edges. recall = hero edges matched by a model edge within tol px; precision = the
    reverse. F1 near 1 means every crease/panel/opening the hero draws exists in the mesh."""
    H = Image.open(hero).convert("L")
    C = Image.open(clay).convert("L").resize(H.size)
    m = dilate(np.load(mask_npy), 3)
    he = edges(np.asarray(H).astype(float) / 255, 0.35) & m
    ce = edges(np.asarray(C).astype(float) / 255, 0.12) & m
    rec = float((he & dilate(ce, tol)).sum() / max(he.sum(), 1))
    pre = float((ce & dilate(he, tol)).sum() / max(ce.sum(), 1))
    f1 = 2 * rec * pre / max(rec + pre, 1e-9)
    print(f"edges: recall {rec:.3f}  precision {pre:.3f}  F1 {f1:.3f}")
    if out:
        rgb = np.zeros((*he.shape, 3), np.uint8)
        rgb[he] = (255, 60, 60)
        rgb[ce] = (60, 220, 255)
        rgb[he & dilate(ce, tol)] = (255, 255, 255)
        Image.fromarray(rgb).resize((768, 512)).save(out)
    return rec, pre, f1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--hero", required=True)
    ap.add_argument("--render", required=True)
    ap.add_argument("--mask", required=True)
    ap.add_argument("--sheet")
    ap.add_argument("--extra", nargs="*", default=[])
    ap.add_argument("--clay", help="untextured hero-camera render for the edge (geometry) score")
    ap.add_argument("--edge-out")
    a = ap.parse_args()
    score(a.hero, a.render, a.mask, a.sheet, a.extra)
    if a.clay:
        edge_score(a.hero, a.clay, a.mask, out=a.edge_out)
