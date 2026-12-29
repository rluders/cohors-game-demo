"""Solve the CON-02 hero camera from the building pad (known square footprint).

The hero is a perspective render of the building on a square pad of known size. The pad's outer
silhouette (lower envelope, left/right corner columns, the visible start of the back edges) pins a
pinhole camera: focal length, azimuth, elevation, distance, look-at target and pad thickness.

    python3 camsolve.py --hero <hero01.png> --pad 6.0 --out cam.json [--debug dbg.png]

cam.json holds the Blender camera (location, rotation_euler, lens, sensor_width, resolution) in
the kit frame (metres, Z up, front faces -Y, pad top at z = pad_top). Apply it in Blender with
apply_camera(json_path). Uses numpy + Pillow only.
"""
import argparse
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:  # Pillow is absent inside Blender; apply_camera() needs neither
    from PIL import Image, ImageDraw
    from blueprint import _dilate, _erode, _fill_holes  # noqa: E402
except ImportError:
    Image = ImageDraw = None

SENSOR = 36.0


def silhouette(path):
    im = np.asarray(Image.open(path).convert("RGB")).astype(float)
    bg = np.median(np.concatenate([im[:4].reshape(-1, 3), im[:, :4].reshape(-1, 3)]), 0)
    m = _fill_holes(np.abs(im - bg).sum(2) > 30)
    return _erode(_dilate(m, 1), 1), im


def features(m):
    H, W = m.shape
    cols = np.where(m.any(0))[0]
    xl, xr = cols.min(), cols.max()
    low = np.array([np.where(m[:, x])[0].max() if m[:, x].any() else -1 for x in range(W)])
    top = np.array([np.where(m[:, x])[0].min() if m[:, x].any() else -1 for x in range(W)])
    xf = cols[np.argmax(low[cols])]  # lowest point = front pad corner (bottom)
    f = {
        "left_col": (xl + 2, top[xl + 2], low[xl + 2]),
        "right_col": (xr - 2, top[xr - 2], low[xr - 2]),
        "front": (xf, low[xf]),
        # lower envelope samples on the two front edges (bottom edge of the pad side faces)
        "env_fl": [(x, low[x]) for x in np.linspace(xl + 15, xf - 15, 25).astype(int)],
        "env_fr": [(x, low[x]) for x in np.linspace(xf + 15, xr - 15, 40).astype(int)],
    }
    # upper silhouette just inboard of the side corners = the back pad edges (until the building)
    span = xr - xl
    f["back_l"] = [(x, top[x]) for x in np.linspace(xl + 8, xl + 0.07 * span, 10).astype(int)]
    f["back_r"] = [(x, top[x]) for x in np.linspace(xr - 0.07 * span, xr - 8, 10).astype(int)]
    return f


def camera(p, W, H):
    """p = (lens_mm, az_deg, el_deg, dist, tx, ty, tz). Returns (R world->cam, C, f_px)."""
    lens, az, el, dist, tx, ty, tz = p
    a, e = math.radians(az), math.radians(el)
    v = np.array([-math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)])  # target->cam
    t = np.array([tx, ty, tz])
    C = t + v * dist
    fwd = -v
    right = np.cross(fwd, [0, 0, 1.0])
    right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    R = np.stack([right, up, -fwd])  # rows: cam x, cam y, cam z (camera looks down -z)
    fpx = lens / SENSOR * W
    return R, C, fpx


def project(P, p, W, H):
    R, C, f = camera(p, W, H)
    X = (np.atleast_2d(P) - C) @ R.T
    x = W / 2 + f * X[:, 0] / -X[:, 2]
    y = H / 2 - f * X[:, 1] / -X[:, 2]
    return np.stack([x, y], 1)


def seg_dist(pts, a, b):
    """Distance of 2-D points to the infinite line a-b."""
    d = (b - a) / (np.linalg.norm(b - a) + 1e-9)
    n = np.array([-d[1], d[0]])
    return np.abs((pts - a) @ n)


def residual(q, f, s, W, H):
    p, T = q[:7], q[7]
    h = s / 2
    # pad corners: top z=0, bottom z=-T; order L(-x,+y?) — kit frame: front = -Y
    # camera az ~ front-left 3/4: left corner (-h,+h)? decide by projection: use all and match by x
    tops = np.array([[-h, -h, 0], [h, -h, 0], [h, h, 0], [-h, h, 0]], float)
    bots = tops - [0, 0, T]
    pt, pb = project(tops, p, W, H), project(bots, p, W, H)
    il, ir = np.argmin(pt[:, 0]), np.argmax(pt[:, 0])
    ifr = np.argmax(pb[:, 1])
    r = []
    xl, ytl, ybl = f["left_col"]
    xr, ytr, ybr = f["right_col"]
    r += [(pt[il][0] - xl) / 3, (pt[il][1] - ytl) / 3, (pb[il][1] - ybl) / 3]
    r += [(pt[ir][0] - xr) / 3, (pt[ir][1] - ytr) / 3, (pb[ir][1] - ybr) / 3]
    r += list((pb[ifr] - np.array(f["front"])) / 3)
    r += list(seg_dist(np.array(f["env_fl"], float), pb[il], pb[ifr]) / 6)
    r += list(seg_dist(np.array(f["env_fr"], float), pb[ifr], pb[ir]) / 6)
    iback = [i for i in range(4) if i not in (il, ir, ifr)][0]
    r += list(seg_dist(np.array(f["back_l"], float), pt[il], pt[iback]) / 6)
    r += list(seg_dist(np.array(f["back_r"], float), pt[ir], pt[iback]) / 6)
    return np.array(r)


def nelder_mead(fun, x0, step, iters=6000, tol=1e-10):
    n = len(x0)
    pts = [np.array(x0, float)] + [np.array(x0, float) + np.eye(n)[i] * step[i] for i in range(n)]
    vals = [fun(p) for p in pts]
    for _ in range(iters):
        o = np.argsort(vals)
        pts, vals = [pts[i] for i in o], [vals[i] for i in o]
        if abs(vals[-1] - vals[0]) < tol:
            break
        c = np.mean(pts[:-1], 0)
        xr = c + (c - pts[-1]); fr = fun(xr)
        if fr < vals[0]:
            xe = c + 2 * (c - pts[-1]); fe = fun(xe)
            pts[-1], vals[-1] = (xe, fe) if fe < fr else (xr, fr)
        elif fr < vals[-2]:
            pts[-1], vals[-1] = xr, fr
        else:
            xc = c + 0.5 * (pts[-1] - c); fc = fun(xc)
            if fc < vals[-1]:
                pts[-1], vals[-1] = xc, fc
            else:
                pts = [pts[0] + 0.5 * (q - pts[0]) for q in pts]
                vals = [fun(q) for q in pts]
    i = int(np.argmin(vals))
    return pts[i], vals[i]


def solve(hero, pad, debug=None):
    m, im = silhouette(hero)
    H, W = m.shape
    f = features(m)
    cost = lambda q: float((residual(q, f, pad, W, H) ** 2).sum()) + (0 if 0.03 < q[7] < 0.4 else 1e6) + (0 if 15 < q[0] < 400 else 1e6)
    best = None
    for lens in (35, 50, 85, 135):
        for az in (20, 30, 40):
            for el in (28, 35, 42):
                d = lens / 50 * 15
                x, v = nelder_mead(cost, [lens, az, el, d, 0, 0, 1.0, 0.1], [10, 5, 5, 3, 0.5, 0.5, 0.5, 0.05], 3000)
                if best is None or v < best[1]:
                    best = (x, v)
    x, v = nelder_mead(cost, best[0], [2, 1, 1, 0.5, 0.1, 0.1, 0.1, 0.01], 8000)
    res = residual(x, f, pad, W, H)
    rms = float(np.sqrt((res ** 2).mean()))
    R, C, fpx = camera(x[:7], W, H)
    lens, az, el = x[0], x[1], x[2]
    out = {
        "lens": float(lens), "sensor_width": SENSOR, "resolution": [W, H],
        "az": float(az), "el": float(el), "dist": float(x[3]), "target": [float(t) for t in x[4:7]],
        "location": [float(c) for c in C], "pad_thickness": float(x[7]), "rms_weighted": rms,
    }
    if debug:
        dbg = Image.fromarray(im.astype(np.uint8))
        d = ImageDraw.Draw(dbg)
        h = pad / 2
        for z in (0, -x[7]):
            sq = np.array([[-h, -h, z], [h, -h, z], [h, h, z], [-h, h, z], [-h, -h, z]], float)
            pp = project(sq, x[:7], W, H)
            d.line([tuple(q) for q in pp], fill=(255, 0, 255) if z == 0 else (0, 255, 0), width=2)
        for k in ("env_fl", "env_fr", "back_l", "back_r"):
            for q in f[k]:
                d.ellipse([q[0] - 3, q[1] - 3, q[0] + 3, q[1] + 3], outline=(255, 255, 0))
        dbg.save(debug)
    return out


def apply_camera(json_path, cam=None, z_offset=0.0):
    """Inside Blender: set the scene camera to the solved hero camera. The solve puts the pad top
    at z=0; pass z_offset = the model's pad-top height (kit G) to line them up."""
    import bpy
    from mathutils import Vector

    c = json.load(open(json_path))
    sc = bpy.context.scene
    cam = cam or sc.camera
    if "matrix_world" in c:  # refined camera (herofit.refine_camera): exact matrix, z_offset baked in
        from mathutils import Matrix
        base = json.load(open(c["base"]))
        cam.data.type, cam.data.sensor_fit = "PERSP", "HORIZONTAL"
        cam.data.sensor_width = base["sensor_width"]
        sc.render.resolution_x, sc.render.resolution_y = base["resolution"]
        sc.render.resolution_percentage = 100
        cam.matrix_world = Matrix(c["matrix_world"])
        cam.data.lens = c["lens"]
        return cam
    cam.data.type = "PERSP"
    cam.data.lens = c["lens"]
    cam.data.sensor_fit = "HORIZONTAL"
    cam.data.sensor_width = c["sensor_width"]
    sc.render.resolution_x, sc.render.resolution_y = c["resolution"]
    sc.render.resolution_percentage = 100
    t = Vector(c["target"]) + Vector((0, 0, z_offset))
    cam.location = Vector(c["location"]) + Vector((0, 0, z_offset))
    cam.rotation_euler = (t - cam.location).to_track_quat("-Z", "Y").to_euler()
    return cam


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--hero", required=True)
    ap.add_argument("--pad", type=float, default=6.0)
    ap.add_argument("--out", required=True)
    ap.add_argument("--debug")
    a = ap.parse_args()
    r = solve(a.hero, a.pad, a.debug)
    json.dump(r, open(a.out, "w"), indent=1)
    print(json.dumps(r))
