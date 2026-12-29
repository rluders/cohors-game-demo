"""Fit a kit-built model to the CON-02 hero inside Blender (no CUDA, no differentiable renderer).

With the hero camera solved (camsolve.py), the hero silhouette and the model silhouette are directly
comparable pixel for pixel. herofit tunes a small parameter vector with Nelder-Mead, using
silhouette IoU (plus an optional edge term) from Workbench renders.

Stage A (`fit_mass`): global affine of the building (pad excluded): sx, sy, sz, dx, dy.
Stage B (`fit_params`): the building script's own named parameters (build(**P)), when it exposes them.

    import herofit
    herofit.setup("/path/hero_mask.npy")   # camera already applied
    best = herofit.fit_mass(obj)
"""
import math

import bpy
import numpy as np

_S = {}


def _sobel(g):
    p = np.pad(g, 1, mode="edge")
    gx = (p[1:-1, 2:] - p[1:-1, :-2]) * 2 + (p[:-2, 2:] - p[:-2, :-2]) + (p[2:, 2:] - p[2:, :-2])
    gy = (p[2:, 1:-1] - p[:-2, 1:-1]) * 2 + (p[2:, :-2] - p[:-2, :-2]) + (p[2:, 2:] - p[:-2, 2:])
    return np.hypot(gx, gy)


def _dt(m, cap=10):
    """Approximate distance (px, capped) to the nearest True pixel, by repeated 4-neighbour dilation."""
    d = np.full(m.shape, cap, np.float32)
    cur = m.copy()
    d[cur] = 0
    for i in range(1, cap):
        nxt = cur.copy()
        nxt[1:] |= cur[:-1]
        nxt[:-1] |= cur[1:]
        nxt[:, 1:] |= cur[:, :-1]
        nxt[:, :-1] |= cur[:, 1:]
        d[nxt & ~cur] = i
        cur = nxt
    return d


def setup(mask_npy, scale=0.5, edges_npy=None, hero_png=None):
    """hero_png enables the edge term (creases and panel lines must line up, not just the outline)."""
    _S["ref"] = np.load(mask_npy)
    _S["edges"] = np.load(edges_npy) if edges_npy else None
    _S["scale"] = scale
    _S["hero_dt"] = None
    if hero_png:
        img = bpy.data.images.load(hero_png, check_existing=True)
        w, h = img.size
        px = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)[::-1, :, :3].mean(2)
        step = round(1 / scale)
        g = px[::step, ::step]
        m = _S["ref"][::step, ::step][: g.shape[0], : g.shape[1]]
        e = (_sobel(g) > 0.35) & m
        _S["hero_e"] = e
        _S["hero_dt"] = _dt(e)


def edge_cost(gray, alpha):
    """Symmetric capped chamfer distance between model clay edges and hero edges, 0 (perfect) .. 1."""
    if _S.get("hero_dt") is None:
        return 0.0
    he, hd = _S["hero_e"], _S["hero_dt"]
    H, W = min(he.shape[0], gray.shape[0]), min(he.shape[1], gray.shape[1])
    me = (_sobel(gray[:H, :W]) > 0.12) & alpha[:H, :W]
    if not me.any():
        return 1.0
    pre = hd[:H, :W][me].mean() / 10
    rec = _dt(me)[he[:H, :W]].mean() / 10
    return float(0.5 * (pre + rec))


def silhouette(scale=None):
    sc = bpy.context.scene
    scale = scale or _S.get("scale", 0.5)
    keep = (sc.render.engine, sc.render.film_transparent, sc.render.resolution_percentage)
    try:
        sc.render.engine = "BLENDER_WORKBENCH"
    except TypeError:
        pass
    sc.render.film_transparent = True
    sc.render.resolution_percentage = int(scale * 100)
    sc.render.filepath = "/tmp/_herofit.png"
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load("/tmp/_herofit.png", check_existing=False)
    w, h = img.size
    px = np.array(img.pixels[:]).reshape(h, w, 4)[::-1]
    a = px[:, :, 3] > 0.1
    _S["last_gray"] = px[:, :, :3].mean(2)
    bpy.data.images.remove(img)
    sc.render.engine, sc.render.film_transparent, sc.render.resolution_percentage = keep
    return a


def iou(a):
    step = round(1 / _S["scale"])
    r = _S["ref"][::step, ::step][: a.shape[0], : a.shape[1]]
    return float((a & r).sum() / max(1, (a | r).sum()))


def nelder_mead(fun, x0, step, iters=200, tol=1e-5, log=None):
    n = len(x0)
    pts = [np.array(x0, float)] + [np.array(x0, float) + np.eye(n)[i] * step[i] for i in range(n)]
    vals = [fun(p) for p in pts]
    for it in range(iters):
        o = np.argsort(vals)
        pts, vals = [pts[i] for i in o], [vals[i] for i in o]
        if log and it % 10 == 0:
            log(it, vals[0], pts[0])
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


def _pad_mask(obj, pad_mats=("kit_pad", "kit_padline")):
    me = obj.data
    idx = {i for i, m in enumerate(me.materials) if m and m.name in pad_mats}
    pad_v = set()
    for p in me.polygons:
        if p.material_index in idx:
            pad_v.update(p.vertices)
    m = np.zeros(len(me.vertices), bool)
    m[list(pad_v)] = True
    return m


def fit_mass(obj, base_z=0.05, iters=120):
    """Stage A: scale/offset the building (not the pad) to maximise hero silhouette IoU."""
    me = obj.data
    co = np.zeros(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    pad = _pad_mask(obj)
    bld = ~pad

    def apply(p):
        sx, sy, sz, dx, dy = p
        c = co.copy()
        c[bld, 0] = c[bld, 0] * sx + dx
        c[bld, 1] = c[bld, 1] * sy + dy
        c[bld, 2] = base_z + (c[bld, 2] - base_z) * sz
        me.vertices.foreach_set("co", c.ravel())
        me.update()

    def cost(p):
        apply(p)
        return 1 - iou(silhouette())

    log = lambda it, v, p: print(f"  it {it:3d} iou {1 - v:.4f} p {np.round(p, 3)}")
    x, v = nelder_mead(cost, [1, 1, 1, 0, 0], [0.06, 0.06, 0.06, 0.15, 0.15], iters, log=log)
    apply(x)
    print(f"fit_mass: iou {1 - v:.4f} sx {x[0]:.3f} sy {x[1]:.3f} sz {x[2]:.3f} dx {x[3]:.3f} dy {x[4]:.3f}")
    return x, 1 - v


def fit_params(build, defaults, keys, steps, shift=(0.0, 0.0), iters=80, reset=None, base_z=0.05,
               bounds=None, edge_w=0.0):
    """Stage B: rebuild with named parameters (plus an x/y shift of the building, pad excluded) and
    maximise hero silhouette IoU. build(P) must return the joined object; reset() clears the kit.
    bounds {key: (lo, hi)} keep the design plausible (silhouette alone happily turns pylons into a
    filled disc); edge_w > 0 adds the clay-vs-hero edge chamfer term (setup(..., hero_png=...))."""
    bounds = bounds or {}

    def run(x):
        P = dict(defaults)
        P.update({k: float(v) for k, v in zip(keys, x[: len(keys)])})
        for k, (lo, hi) in bounds.items():
            if k in P:
                P[k] = min(max(P[k], lo), hi)
        if reset:
            reset()
        obj = build(P)
        me = obj.data
        co = np.zeros(len(me.vertices) * 3)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        bld = ~_pad_mask(obj)
        co[bld, 0] += x[-2]
        co[bld, 1] += x[-1]
        me.vertices.foreach_set("co", co.ravel())
        me.update()
        return obj, P

    def cost(x):
        run(x)
        sil = silhouette()
        c = 1 - iou(sil)
        if edge_w:
            c += edge_w * edge_cost(_S["last_gray"], sil)
        for k, v in zip(keys, x[: len(keys)]):  # walk the simplex back inside the bounds
            lo, hi = bounds.get(k, (-1e9, 1e9))
            c += 2.0 * max(0.0, lo - v, v - hi)
        return c

    x0 = [defaults[k] for k in keys] + list(shift)
    st = list(steps) + [0.08, 0.08]
    log = lambda it, v, p: print(f"  it {it:3d} cost {v:.4f} " + " ".join(f"{k}={q:.3f}" for k, q in zip(keys + ['dx', 'dy'], p)))
    x, v = nelder_mead(cost, x0, st, iters, log=log)
    obj, P = run(x)
    P["_dx"], P["_dy"] = float(x[-2]), float(x[-1])
    sil = silhouette()
    s_iou = iou(sil)
    ec = edge_cost(_S["last_gray"], sil) if edge_w else None
    print(f"fit_params: iou {s_iou:.4f} edge_cost {ec}", {k: round(q, 3) for k, q in P.items() if not isinstance(q, str)})
    return obj, P, s_iou


def refine_camera(cam_json, out_json, mask_npy, z_offset=0.05, iters=160, scale=1.0):
    """Fine-tune the solved camera (small rotation, translation, lens) on full-silhouette IoU with the
    current model. Writes a json that camsolve.apply_camera understands."""
    import json

    import camsolve
    from mathutils import Euler, Matrix, Vector

    cam = camsolve.apply_camera(cam_json, z_offset=z_offset)
    bpy.context.view_layer.update()
    M0, L0 = cam.matrix_world.copy(), cam.data.lens
    setup(mask_npy, 0.5)

    def apply(p):
        R = Euler((p[0] * 1e-3, p[1] * 1e-3, p[2] * 1e-3)).to_matrix().to_4x4()
        cam.matrix_world = M0 @ Matrix.Translation(Vector((p[3] * 0.01, p[4] * 0.01, p[5] * 0.01))) @ R
        cam.data.lens = L0 * (1 + p[6] * 0.01)

    def cost(p):
        apply(p)
        return -iou(silhouette(0.5))

    x, f = nelder_mead(cost, [0] * 7, [2 * scale, 2 * scale, 2 * scale, 3 * scale, 3 * scale, 3 * scale, 1 * scale],
                       iters=iters, tol=1e-6)
    apply(x)
    base = json.load(open(cam_json)).get("base", cam_json)
    json.dump({"base": base, "matrix_world": [list(r) for r in cam.matrix_world], "lens": cam.data.lens},
              open(out_json, "w"))
    print(f"refine_camera: iou {-f:.4f}")
    return cam, -f


def purge_import(stem):
    """Drop datablocks left by an earlier import of `stem`.glb. The glTF importer reuses an existing
    image of the same name, so a re-import would otherwise render the OLD textures."""
    for coll in (bpy.data.images, bpy.data.materials):
        for d in list(coll):
            if d.name.startswith(stem) or (coll is bpy.data.materials and d.name.endswith("_mat.001")) \
                    or (coll is bpy.data.images and d.name.startswith(stem.split("_")[0]) and d.users == 0):
                coll.remove(d)


def produce(build_mod, P, cam_json, hero_path, out_dir, stem, size=2048, delight=0.9, look_dir="/tmp", hero_mask=None):
    """Full candidate run: build(P) -> shift -> hero-projected bake -> GLB -> re-import -> hero-cam render.
    Returns the GLB path and the hero-camera render path."""
    import importlib
    import os

    import kit
    import camsolve

    sc = bpy.context.scene
    for o in list(bpy.data.objects):
        if o.name.startswith(build_mod.ID):
            bpy.data.objects.remove(o)
    cam = camsolve.apply_camera(cam_json, z_offset=0.05)
    kit.reset()
    for m in list(bpy.data.materials):
        if m.name.startswith("kit_") or m.name.startswith(build_mod.ID + "_mat"):
            bpy.data.materials.remove(m)
    o = build_mod.build(P)
    me = o.data
    co = np.zeros(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    b = ~_pad_mask(o)
    co[b, 0] += P.get("_dx", 0)
    co[b, 1] += P.get("_dy", 0)
    me.vertices.foreach_set("co", co.ravel())
    me.update()
    imgs = kit.bake(o, size, hero=hero_path, delight=delight, cam=cam, hero_mask=hero_mask)
    kit.save_maps(imgs, out_dir, stem)
    if "proj" in o.data.uv_layers:
        o.data.uv_layers.remove(o.data.uv_layers["proj"])
    sc.render.engine = "BLENDER_EEVEE"
    glb = os.path.join(out_dir, stem + ".glb")
    for ob in [x for x in bpy.data.objects if x.name.startswith(build_mod.ID + ".")]:
        bpy.data.objects.remove(ob)  # earlier imports
    purge_import(stem)  # the exporter embeds a same-named stale image otherwise
    kit.export(o, glb)
    for ob in list(bpy.data.collections[kit.COL].objects):
        ob.hide_render = True
    purge_import(stem)
    bpy.ops.import_scene.gltf(filepath=glb)
    cam = camsolve.apply_camera(cam_json, z_offset=0.05)
    sc.render.film_transparent = False
    shot = os.path.join(look_dir, stem + "_herocam.png")
    sc.render.filepath = shot
    bpy.ops.render.render(write_still=True)
    return glb, shot


def review_renders(obj, cam_json, look_dir, pad=6.0):
    """After produce(): clay render through the hero camera (for the edge score), four review angles,
    a wireframe and the mesh QA report (json). Returns the meshqa dict."""
    import json
    import math
    import os

    import camsolve
    import meshqa
    from mathutils import Vector

    sc = bpy.context.scene
    cam = camsolve.apply_camera(cam_json, z_offset=0.05)
    keep = sc.render.engine
    sc.render.engine = "BLENDER_WORKBENCH"
    sh = sc.display.shading
    sh.light, sh.color_type, sh.single_color = "STUDIO", "SINGLE", (0.8, 0.8, 0.8)
    sh.show_cavity = False
    sc.render.film_transparent = False
    sc.render.filepath = os.path.join(look_dir, "clay_herocam.png")
    bpy.ops.render.render(write_still=True)
    sc.render.engine = keep
    d = pad * 2.4
    for name, az, el, dist, t, lens in (("back", 212, 30, d, (0, 0, 0.8), 50), ("side", 100, 25, d, (0, 0, 0.8), 50),
                                         ("left", -70, 25, d, (0, 0, 0.8), 50), ("zoom", 22, 20, pad * 1.05, (0.3, -pad * 0.17, 0.7), 50)):
        cam.data.lens = lens
        a, e = math.radians(az), math.radians(el)
        v = Vector((-math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
        cam.location = Vector(t) + v * dist
        cam.rotation_euler = (-v).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(look_dir, f"glb_{name}.png")
        bpy.ops.render.render(write_still=True)
    cam = camsolve.apply_camera(cam_json, z_offset=0.05)
    meshqa.wireframe(obj, os.path.join(look_dir, "wire.png"), cam)
    r = meshqa.check(obj, verbose=False)
    json.dump(r, open(os.path.join(look_dir, "meshqa.json"), "w"), indent=1, default=str)
    return r


def orbit_camera(cam_json, out_json, mask_npy, start=None, z_offset=0.05, iters=200):
    """Re-solve the camera on the current MODEL silhouette with orbit parameters (az, el, dist,
    target x/y/z, lens), for heroes whose pad is drawn inconsistently with the building (the pad
    solve then gives the wrong elevation). `start` overrides json values, e.g. {"el": 26}.
    Writes a plain camsolve-style json."""
    import json
    import math

    import camsolve

    c = {**json.load(open(cam_json)), **(start or {})}
    setup(mask_npy, 0.5)
    sc = bpy.context.scene
    cam = sc.camera
    cam.data.type, cam.data.sensor_fit = "PERSP", "HORIZONTAL"
    cam.data.sensor_width = c["sensor_width"]
    sc.render.resolution_x, sc.render.resolution_y = c["resolution"]
    sc.render.resolution_percentage = 100
    from mathutils import Vector

    def put(p):
        az, el, dist, tx, ty, tz, lens = p
        a, e = math.radians(az), math.radians(el)
        v = Vector((-math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
        t = Vector((tx, ty, tz + z_offset))
        cam.location = t + v * dist
        cam.rotation_euler = (-v).to_track_quat("-Z", "Y").to_euler()
        cam.data.lens = lens
        return t, cam.location

    def cost(p):
        put(p)
        return -iou(silhouette(0.5))

    # keep the framing when el/az were overridden: aim at the old target, same distance
    x0 = [c["az"], c["el"], c["dist"], *c["target"], c["lens"]]
    x, f = nelder_mead(cost, x0, [2, 2, c["dist"] * 0.04, 0.15, 0.15, 0.1, c["lens"] * 0.03], iters=iters, tol=1e-7)
    t, loc = put(x)
    out = {**c, "az": x[0], "el": x[1], "dist": x[2], "target": list(x[3:6]), "lens": x[6],
           "location": [loc[i] for i in range(3)], "orbit_iou": -f}
    out["location"][2] -= z_offset  # stored like camsolve: apply_camera adds z_offset back
    json.dump(out, open(out_json, "w"), indent=1)
    print(f"orbit_camera: iou {-f:.4f} az {x[0]:.2f} el {x[1]:.2f} lens {x[6]:.1f}")
    return out, -f
