"""Blueprint check: compare a model's orthographic elevations with the CON-03 orthographic sheet.

Two halves:
  * render_views(obj, folder)  -- inside Blender (live via MCP or headless): renders front, right,
    left, back and top ortho views with a transparent background; pad materials are held out.
  * CLI (system Python, numpy + Pillow):
        python3 blueprint.py --ref <ort01.png> --renders <folder> --out <compare.png>
    finds the four elevations (top row) and the plan (below) on the sheet, fits each model view to
    the reference by width with the bottom aligned, and reports silhouette IoU per view. The output
    sheet shows reference lines red, model lines cyan, overlap white, plus a silhouette diff
    (red = reference only, cyan = model only).

ort01 layout assumed: elevations front, right, left, back left-to-right across the top third,
plan view centred below (front at the bottom), as produced by the CON-03 prompt.
"""
import argparse
import json
import os

VIEWS = {  # name: (az, el) in look.py convention (az 0 = camera at -Y looking at the front)
    "front": (0, 0),
    "right": (-90, 0),
    "left": (90, 0),
    "back": (180, 0),
    "top": (0, 90),
}
HOLDOUT = ("kit_pad", "kit_padline")


def render_views(obj, folder, scale=7.0, res=1400):
    import math

    import bpy
    from mathutils import Vector

    os.makedirs(folder, exist_ok=True)
    sc = bpy.context.scene
    saved = {s.material.name: s.material for s in obj.material_slots if s.material}
    hold = bpy.data.materials.get("bp_holdout")
    if not hold:
        hold = bpy.data.materials.new("bp_holdout")
        hold.use_nodes = True
        nt = hold.node_tree
        nt.nodes.clear()
        h = nt.nodes.new("ShaderNodeHoldout")
        o = nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(h.outputs[0], o.inputs[0])
    swaps = []
    for i, s in enumerate(obj.material_slots):
        if s.material and s.material.name in HOLDOUT:
            swaps.append((i, s.material))
            obj.data.materials[i] = hold
    film, eng = sc.render.film_transparent, sc.render.engine
    sc.render.film_transparent = True
    try:
        sc.render.engine = "BLENDER_EEVEE"
    except TypeError:
        pass
    cam = sc.camera
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = scale
    sc.render.resolution_x = sc.render.resolution_y = res
    lo = [min((obj.matrix_world @ Vector(c))[i] for c in obj.bound_box) for i in range(3)]
    hi = [max((obj.matrix_world @ Vector(c))[i] for c in obj.bound_box) for i in range(3)]
    ctr = Vector([(a + b) / 2 for a, b in zip(lo, hi)])
    for name, (az, el) in VIEWS.items():
        a, e = math.radians(az), math.radians(el)
        v = Vector((-math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
        cam.location = ctr + v * 40
        if el == 90:
            cam.rotation_euler = (0, 0, 0)
        else:
            cam.rotation_euler = (-v).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(folder, f"{name}.png")
        bpy.ops.render.render(write_still=True)
    for i, m in swaps:
        obj.data.materials[i] = m
    sc.render.film_transparent, sc.render.engine = film, eng
    print("blueprint views ->", folder)


# ------------------------------------------------------------------ analysis (system Python)
def _np():
    import numpy as np
    from PIL import Image
    return np, Image


def _erode(m, n=1):
    np, _ = _np()
    for _ in range(n):
        p = np.pad(m, 1)
        m = p[1:-1, 1:-1] & p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]
    return m


def _dilate(m, n=1):
    np, _ = _np()
    for _ in range(n):
        p = np.pad(m, 1)
        m = p[1:-1, 1:-1] | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]
    return m


def _fill_holes(m):
    """Fill enclosed background (flood from the border)."""
    np, _ = _np()
    out = ~m
    reach = np.zeros_like(m)
    reach[0, :], reach[-1, :], reach[:, 0], reach[:, -1] = out[0, :], out[-1, :], out[:, 0], out[:, -1]
    while True:
        nxt = _dilate(reach) & out
        if (nxt == reach).all():
            break
        reach = nxt
    return ~reach


def _bbox(m, frac=0.25):
    """Bounding box of the dominant object: columns/rows with at least frac of the max fill."""
    np, _ = _np()
    cols = m.sum(0)
    xs = np.where(cols >= frac * cols.max())[0]
    sub = m[:, xs.min():xs.max() + 1]
    rows = sub.sum(1)
    ys = np.where(rows >= 0.05 * rows.max())[0]
    return xs.min(), ys.min(), xs.max() + 1, ys.max() + 1


def _edges(rgb, thr=0.08):
    np, _ = _np()
    g = rgb.astype(float).mean(2) / 255
    gx = np.abs(np.diff(g, axis=1, prepend=g[:, :1]))
    gy = np.abs(np.diff(g, axis=0, prepend=g[:1, :]))
    return (gx + gy) > thr


def ref_views(path):
    np, Image = _np()
    im = np.asarray(Image.open(path).convert("RGB"))
    H, W, _ = im.shape
    bg = np.median(np.concatenate([im[:5].reshape(-1, 3), im[:, :5].reshape(-1, 3)]), 0)
    fg = np.abs(im.astype(float) - bg).sum(2) > 40
    fg = _erode(fg, 2)  # drop grid lines, ticks, ground lines
    top = fg[: int(H * 0.36)]
    cols = top.sum(0) > 3
    runs, x = [], 0
    while x < W:
        if cols[x]:
            s = x
            while x < W and (cols[x] or cols[x:x + 15].any()):
                x += 1
            if x - s > 60:
                runs.append((s, x))
        x += 1
    out = {}
    for name, (x0, x1) in zip(("front", "right", "left", "back"), runs[:4]):
        m = top[:, x0:x1]
        bx0, by0, bx1, by1 = _bbox(m)
        out[name] = (im[by0:by1, x0 + bx0:x0 + bx1], _fill_holes(m[by0:by1, bx0:bx1]))
    plan = fg[int(H * 0.38):]
    bx0, by0, bx1, by1 = _bbox(plan, 0.3)
    y0 = int(H * 0.38)
    out["top"] = (im[y0 + by0:y0 + by1, bx0:bx1], _fill_holes(plan[by0:by1, bx0:bx1]))
    return out


def model_view(path, top=False):
    np, Image = _np()
    im = np.asarray(Image.open(path).convert("RGBA"))
    a = im[..., 3] > 20
    bx0, by0, bx1, by1 = _bbox(a, 0.25 if not top else 0.3)
    return im[by0:by1, bx0:bx1, :3], a[by0:by1, bx0:bx1]


def compare(ref, renders, out):
    np, Image = _np()
    R = ref_views(ref)
    tiles, report = [], {}
    for name in VIEWS:
        if name not in R or not os.path.exists(os.path.join(renders, f"{name}.png")):
            continue
        rrgb, rmask = R[name]
        mrgb, mmask = model_view(os.path.join(renders, f"{name}.png"), name == "top")
        h, w = rmask.shape
        # fit by width, bottom aligned (top view: fit both axes)
        s = w / mmask.shape[1]
        mh = max(1, round(mmask.shape[0] * s)) if name != "top" else h
        mm = np.asarray(Image.fromarray(mmask.astype(np.uint8) * 255).resize((w, mh))) > 127
        mr = np.asarray(Image.fromarray(mrgb).resize((w, mh)))
        H = max(h, mh)
        def place(a, hh):
            pad = [(H - hh, 0)] + [(0, 0)] * (a.ndim - 1)
            return np.pad(a, pad)
        rm, mm2 = place(rmask, h), place(mm, mh)
        re_, me_ = place(_edges(rrgb), h), place(_edges(mr) | (mm ^ _erode(mm)), mh)
        iou = (rm & mm2).sum() / max(1, (rm | mm2).sum())
        report[name] = {"iou": round(float(iou), 3), "ref_aspect": round(h / w, 3), "model_aspect": round(mh / w, 3)}
        sil = np.zeros((H, w, 3), np.uint8)
        sil[rm & mm2] = (90, 90, 90)
        sil[rm & ~mm2] = (230, 60, 60)
        sil[mm2 & ~rm] = (60, 200, 230)
        lin = np.full((H, w, 3), 18, np.uint8)
        lin[re_] = (230, 60, 60)
        lin[me_] = (60, 200, 230)
        lin[re_ & me_] = (255, 255, 255)
        tile = np.concatenate([lin, np.full((H, 6, 3), 255, np.uint8), sil], 1)
        tiles.append((name, tile))
    Wt = max(t.shape[1] for _, t in tiles)
    sheet = np.concatenate([np.pad(t, [(0, 12), (0, Wt - t.shape[1]), (0, 0)], constant_values=40) for _, t in tiles], 0)
    Image.fromarray(sheet).save(out)
    print(json.dumps(report))
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", required=True)
    ap.add_argument("--renders", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    compare(a.ref, a.renders, a.out)


# ------------------------------------------------------------------ hero camera fit
def hero_mask(path, out_npy):
    """Foreground mask of a hero render on a flat background (border flood fill), saved as .npy."""
    np, Image = _np()
    im = np.asarray(Image.open(path).convert("RGB")).astype(float)
    bg = np.median(np.concatenate([im[:4].reshape(-1, 3), im[:, :4].reshape(-1, 3)]), 0)
    near = np.abs(im - bg).sum(2) < 30
    m = _fill_holes(~near)
    m = _erode(_dilate(m, 2), 2)
    np.save(out_npy, m)
    return m


def fit_hero_camera(obj, mask_npy, az_range=range(0, 46, 3), el_range=range(20, 46, 3), res=256):
    """Inside Blender: find the (az, el) whose ortho silhouette best matches the hero mask (IoU
    after fitting both bounding boxes). Returns (iou, az, el)."""
    import math

    import bpy
    import numpy as np
    from mathutils import Vector

    ref = np.load(mask_npy)
    sc = bpy.context.scene
    keep = (sc.render.engine, sc.render.film_transparent, sc.render.resolution_x, sc.render.resolution_y)
    try:
        sc.render.engine = "BLENDER_WORKBENCH"
    except TypeError:
        pass
    sc.render.film_transparent = True
    sc.render.resolution_x = sc.render.resolution_y = res
    cam = sc.camera
    cam.data.type = "ORTHO"
    lo = [min((obj.matrix_world @ Vector(c))[i] for c in obj.bound_box) for i in range(3)]
    hi = [max((obj.matrix_world @ Vector(c))[i] for c in obj.bound_box) for i in range(3)]
    ctr = Vector([(a + b) / 2 for a, b in zip(lo, hi)])
    cam.data.ortho_scale = max(hi[i] - lo[i] for i in range(3)) * 1.6

    def crop(m):
        ys, xs = np.where(m)
        return m[ys.min():ys.max() + 1, xs.min():xs.max() + 1]

    rc = crop(ref)
    H, W = rc.shape
    best = (0, 0, 0)
    for az in az_range:
        for el in el_range:
            a, e = math.radians(az), math.radians(el)
            v = Vector((-math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
            cam.location = ctr + v * 40
            cam.rotation_euler = (-v).to_track_quat("-Z", "Y").to_euler()
            sc.render.filepath = "/tmp/_bp_fit.png"
            bpy.ops.render.render(write_still=True)
            img = bpy.data.images.load("/tmp/_bp_fit.png", check_existing=False)
            px = np.array(img.pixels[:]).reshape(res, res, 4)[::-1, :, 3] > 0.1
            bpy.data.images.remove(img)
            mc = crop(px)
            iy = (np.arange(H) * mc.shape[0] / H).astype(int)
            ix = (np.arange(W) * mc.shape[1] / W).astype(int)
            mr = mc[iy][:, ix]
            iou = (mr & rc).sum() / max(1, (mr | rc).sum())
            if iou > best[0]:
                best = (round(float(iou), 3), az, el)
    sc.render.engine, sc.render.film_transparent, sc.render.resolution_x, sc.render.resolution_y = keep
    print("hero camera fit: iou %.3f az %d el %d" % best)
    return best


def render_cad_views(obj, folder, res=1600, views=("front", "left", "back", "right", "top"), pad=7.0):
    """Clay orthographic renders matching the CAD reference kinds (cad01 front, cad02 left, cad03 back,
    cad04 right, cad05 top), pad included, transparent background, for cadcmp.py."""
    import math

    import bpy
    from mathutils import Vector

    os.makedirs(folder, exist_ok=True)
    sc = bpy.context.scene
    keep = (sc.render.engine, sc.render.film_transparent, sc.render.resolution_x, sc.render.resolution_y, sc.camera)
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.render.film_transparent = True
    sh = sc.display.shading
    sh.light, sh.color_type, sh.single_color = "STUDIO", "SINGLE", (0.8, 0.8, 0.8)
    sh.show_cavity = True
    sh.cavity_type = "WORLD"
    sh.show_object_outline = False
    camd = bpy.data.cameras.get("cad_cam") or bpy.data.cameras.new("cad_cam")
    cam = bpy.data.objects.get("cad_cam") or bpy.data.objects.new("cad_cam", camd)
    if cam.name not in sc.collection.objects:
        sc.collection.objects.link(cam)
    camd.type, camd.ortho_scale = "ORTHO", pad
    camd.clip_end = 200
    sc.camera = cam
    lo = [min((obj.matrix_world @ Vector(c))[i] for c in obj.bound_box) for i in range(3)]
    hi = [max((obj.matrix_world @ Vector(c))[i] for c in obj.bound_box) for i in range(3)]
    ctr = Vector([(a + b) / 2 for a, b in zip(lo, hi)])
    out = {}
    for name in views:
        az, el = VIEWS[name]
        sc.render.resolution_x, sc.render.resolution_y = (res, res) if name == "top" else (res, res * 2 // 3)
        a, e = math.radians(az), math.radians(el)
        v = Vector((-math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
        cam.location = ctr + v * 50
        cam.rotation_euler = (0, 0, 0) if el == 90 else (-v).to_track_quat("-Z", "Y").to_euler()
        p = os.path.join(folder, f"{name}.png")
        sc.render.filepath = p
        bpy.ops.render.render(write_still=True)
        out[name] = p
    sc.render.engine, sc.render.film_transparent, sc.render.resolution_x, sc.render.resolution_y, sc.camera = keep
    return out
