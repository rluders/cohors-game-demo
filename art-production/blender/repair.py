"""Repair and re-texture a low-poly GLB: clean mesh, new UV atlas, sharper texture from the hero image.

    flatpak run --filesystem=$PWD org.blender.Blender -b --python art-production/blender/repair.py -- \
        --asset H-DOM-BLD-02 [--tex 2048] [--no-project] [--debug DIR]

Input: art-production/<category>/<id>/blender/<id>_lowpoly.glb (after lowpoly.py and addparts.py).
Output: the same GLB, repaired (previous version kept as <id>_lowpoly.prerepair.glb), plus
<id>_uv.png (UV layout for texture painting) and <id>_basecolor.png (the baked atlas).

Steps
  1. Mesh: weld split vertices, drop tiny loose islands and zero-area faces, make normals consistent,
     smooth by angle (35 deg) so hard-surface edges stay crisp.
  2. UV: one atlas for the whole model (one material, one draw call). Islands of every part (model, pad,
     masts) get uniform texel density, the flat pad is shrunk (tiles do not need resolution), and all
     are packed with a 4 px margin against seam bleeding.
  3. Camera fit: the hero image (hero01) is the view the model was reconstructed from. An orthographic
     camera is searched (azimuth, elevation; scale and offset from the silhouette bounds) that best
     overlaps the model's silhouette with the hero image's foreground (IoU).
  4. Bake (Cycles):
       visibility  a sun light along the fitted view direction; direct diffuse = visible and facing.
       base colour mix of the original texture and the hero image projected through the fitted
                   camera, weighted by visibility; the original texture is colour-matched to the hero
                   first, which also fixes the overall darkness.
       normal      tangent-space normal through the original normal map, into the new UVs.
       ORM         occlusion (softened to half strength), roughness, metallic.
  5. Single glTF-ready material (base, ORM, normal, occlusion), JPEG textures, preview, UV layout.
Run review.py before and after.
"""
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lowpoly as lp  # noqa: E402

AO_STRENGTH = 0.5


def args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = {"asset": None, "tex": "0", "debug": None, "project": True, "glb": None}
    for i, k in enumerate(a):
        if k == "--no-project":
            out["project"] = False
        elif k.startswith("--") and k[2:] in out and i + 1 < len(a):
            out[k[2:]] = a[i + 1]
    out["asset"] = out["asset"].upper()
    out["tex"] = int(out["tex"])
    return out


# ---------------------------------------------------------------- 1. mesh
def load(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path))
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    obj = lp.join_meshes(meshes, "M") if len(meshes) > 1 else meshes[0]
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return obj


def clean(obj):
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    n0 = len(bm.faces)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-6)
    # islands
    bm.faces.ensure_lookup_table()
    seen, islands = set(), []
    for f in bm.faces:
        if f.index in seen:
            continue
        stack, isl = [f], []
        seen.add(f.index)
        while stack:
            g = stack.pop()
            isl.append(g)
            for e in g.edges:
                for h in e.link_faces:
                    if h.index not in seen:
                        seen.add(h.index)
                        stack.append(h)
        islands.append(isl)
    total = sum(f.calc_area() for f in bm.faces) or 1
    tiny = [f for isl in islands if sum(f.calc_area() for f in isl) / total < 0.0005 and len(isl) < 40
            for f in isl]
    bmesh.ops.delete(bm, geom=tiny, context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    me.update()
    # custom split normals from glTF are invalid after welding: smooth by angle instead
    if me.has_custom_normals:
        bpy.ops.mesh.customdata_custom_splitnormals_clear()
    bpy.ops.object.shade_smooth_by_angle(angle=math.radians(35), keep_sharp_edges=True)
    print(f"  mesh: {n0} -> {len(me.polygons)} faces, {len(tiny)} faces in tiny islands removed")


# ---------------------------------------------------------------- 2. UV
MIN_DENSITY = {"buildings": 110, "characters": 600, "vehicles": 300}  # px per metre, as review.py


def texture_size(obj, target=110):
    """Smallest of 2K / 4K that reaches the target density with this UV layout (packing caps usage near 50%)."""
    me = obj.data
    me.calc_loop_triangles()
    uv = np.array([d.uv[:] for d in me.uv_layers["UVMap"].data])
    tri = np.array([t.loops[:] for t in me.loop_triangles])
    a, b, c = uv[tri[:, 0]], uv[tri[:, 1]], uv[tri[:, 2]]
    usage = float(np.abs(np.cross(b - a, c - a)).sum() / 2)
    surf = sum(p.area for p in me.polygons) or 1
    for size in (2048, 4096):
        dens = math.sqrt(usage * size * size / surf)
        if dens >= target:
            break
    print(f"  texture {size}: {dens:.0f} px/m at UV usage {usage:.2f}")
    return size


def new_uv(obj, pad_mats=("pad",)):
    me = obj.data
    src = me.uv_layers.active
    src.name = "UV_src"
    dst = me.uv_layers.new(name="UVMap")
    for i, l in enumerate(src.data):
        dst.data[i].uv = l.uv
    me.uv_layers.active = dst
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.average_islands_scale()
    bpy.ops.object.mode_set(mode="OBJECT")
    dst = me.uv_layers["UVMap"]  # layer references go stale across edit-mode toggles
    # shrink pad islands around their centre: flat tiles need little texture
    pad_idx = {i for i, m in enumerate(me.materials) if m and m.name.split(".")[0] in pad_mats}
    loops = [li for p in me.polygons if p.material_index in pad_idx for li in p.loop_indices]
    if loops:
        cu = sum(dst.data[li].uv[0] for li in loops) / len(loops)
        cv = sum(dst.data[li].uv[1] for li in loops) / len(loops)
        for li in loops:
            u, v = dst.data[li].uv
            dst.data[li].uv = (cu + (u - cu) * 0.35, cv + (v - cv) * 0.35)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.uv.select_all(action="SELECT")
    try:  # concave packing fills ~15-20% more of the atlas than bounding boxes
        bpy.ops.uv.pack_islands(shape_method="CONCAVE", rotate=True, margin_method="FRACTION", margin=0.0015)
    except TypeError:
        bpy.ops.uv.pack_islands(rotate=True, margin_method="FRACTION", margin=0.002)
    bpy.ops.object.mode_set(mode="OBJECT")


# ---------------------------------------------------------------- 3. camera fit
# hero01 prompts ask for a front-left three-quarter view about 25 deg above the horizon, so the search
# starts there. Azimuth is measured from the front (-Y) towards the left (-X).
PRIOR = (45.0, 25.0)


def hero_image(aid):
    d = lp.out_dir(aid).parent / "chatgpt"
    heroes = sorted(d.glob("*-hero01-*.png"))
    return heroes[-1] if heroes else None


def background_fill(px, tol=0.12, scale=2):
    """Foreground = everything not reachable from the border through background-coloured pixels.

    Plain thresholding fails on white panels that are close to the light-grey studio background."""
    sm = px[::scale, ::scale]
    corners = np.concatenate([sm[:4, :4].reshape(-1, 3), sm[:4, -4:].reshape(-1, 3),
                              sm[-4:, :4].reshape(-1, 3), sm[-4:, -4:].reshape(-1, 3)])
    like = np.linalg.norm(sm - np.median(corners, 0), axis=2) < tol
    bg = np.zeros_like(like)
    bg[0], bg[-1], bg[:, 0], bg[:, -1] = like[0], like[-1], like[:, 0], like[:, -1]
    for _ in range(2000):
        grow = bg | np.roll(bg, 1, 0) | np.roll(bg, -1, 0) | np.roll(bg, 1, 1) | np.roll(bg, -1, 1)
        grow &= like
        if (grow == bg).all():
            break
        bg = grow
    fg = ~bg
    return np.repeat(np.repeat(fg, scale, 0), scale, 1)[: px.shape[0], : px.shape[1]]


def hero_mask(img, gw=192):
    """Foreground mask on an aspect-correct grid (gh x gw) and the hero pixels (top row first)."""
    w, h = img.size
    gh = max(8, round(gw * h / w))
    px = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)[::-1, :, :3]
    corners = np.concatenate([px[:8, :8].reshape(-1, 3), px[:8, -8:].reshape(-1, 3),
                              px[-8:, :8].reshape(-1, 3), px[-8:, -8:].reshape(-1, 3)])
    fg = background_fill(px)
    ys = (np.arange(gh) * h / gh).astype(int)
    xs = (np.arange(gw) * w / gw).astype(int)
    return fg[np.ix_(ys, xs)], px


def hero_alpha(img, erode=6, soften=4):
    """Full-resolution foreground weight: eroded so background never projects onto edges, then softened."""
    w, h = img.size
    px = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)[..., :3]
    corners = np.concatenate([px[:8, :8].reshape(-1, 3), px[:8, -8:].reshape(-1, 3),
                              px[-8:, :8].reshape(-1, 3), px[-8:, -8:].reshape(-1, 3)])
    m = (np.linalg.norm(px - np.median(corners, 0), axis=2) > 0.12).astype(np.float32)
    for _ in range(erode):
        m = np.minimum.reduce([m, np.roll(m, 1, 0), np.roll(m, -1, 0), np.roll(m, 1, 1), np.roll(m, -1, 1)])
    for _ in range(soften):
        m = (m + np.roll(m, 1, 0) + np.roll(m, -1, 0) + np.roll(m, 1, 1) + np.roll(m, -1, 1)) / 5
    im = bpy.data.images.new("hero_alpha", w, h, alpha=False)
    im.colorspace_settings.name = "Non-Color"
    im.pixels = np.dstack([m, m, m, np.ones_like(m)]).ravel()
    return im


def surface_points(obj, per_face=6, colours=False):
    """Random surface samples (and their texture colours, for the colour-aware camera fit)."""
    me = obj.data
    me.calc_loop_triangles()
    co = np.array([v.co for v in me.vertices], dtype=np.float32)
    tris = np.array([t.vertices for t in me.loop_triangles], dtype=np.int64)
    a, b, c = co[tris[:, 0]], co[tris[:, 1]], co[tris[:, 2]]
    rng = np.random.default_rng(0)
    r1 = np.sqrt(rng.random((len(tris), per_face, 1)))
    r2 = rng.random((len(tris), per_face, 1))
    wa, wb, wc = 1 - r1, r1 * (1 - r2), r1 * r2
    p = (wa * a[:, None] + wb * b[:, None] + wc * c[:, None]).reshape(-1, 3)
    if not colours:
        return np.concatenate([co, p])
    uvl = me.uv_layers["UV_src"].data if "UV_src" in me.uv_layers else me.uv_layers.active.data
    loops = np.array([t.loops for t in me.loop_triangles], dtype=np.int64)
    uv = np.array([l.uv for l in uvl], dtype=np.float32)
    tuv = (wa * uv[loops[:, 0]][:, None] + wb * uv[loops[:, 1]][:, None] + wc * uv[loops[:, 2]][:, None])
    tuv = tuv.reshape(-1, 2) % 1.0
    mats = np.repeat(np.array([t.material_index for t in me.loop_triangles]), per_face)
    col = np.full((len(p), 3), 0.5, dtype=np.float32)
    for i, m in enumerate(me.materials):
        s, cst = source(m, "Base Color", (0.5, 0.5, 0.5)) if m else (None, (0.5,) * 3)
        sel = mats == i
        if s is not None and s.node.type == "TEX_IMAGE" and s.node.image:
            im = s.node.image
            w, h = im.size
            px = np.array(im.pixels[:], dtype=np.float32).reshape(h, w, 4)[..., :3]
            col[sel] = px[(tuv[sel, 1] * (h - 1)).astype(int), (tuv[sel, 0] * (w - 1)).astype(int)]
        elif cst is not None:
            col[sel] = np.array(cst[:3] if isinstance(cst, tuple) else (cst,) * 3)
    fn = np.array([t.normal for t in me.loop_triangles], dtype=np.float32)
    return p, col @ np.array([0.299, 0.587, 0.114], dtype=np.float32), np.repeat(fn, per_face, 0)


def view_axes(az, el):
    """Unit vectors (towards camera, screen right, screen up) for an orthographic view."""
    a, e = math.radians(az), math.radians(el)
    to_cam = np.array([-math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)])
    right = np.cross([0, 0, 1], to_cam)
    right /= np.linalg.norm(right)
    up = np.cross(to_cam, right)
    return to_cam, right, up


def frame(pts, az, el, box):
    """Screen coordinates (grid cols, rows) with the silhouette bounds fitted to the hero's box."""
    to_cam, right, up = view_axes(az, el)
    x, y, z = pts @ right, pts @ up, pts @ to_cam
    x0, x1, y0, y1 = box
    # scale from the width and anchor at the bottom: the top is often a thin mast or antenna whose height
    # differs between hero and model (added parts), and fitting it would shrink the whole silhouette
    s = (x1 - x0) / (x.max() - x.min())
    xc, yc = (x.max() + x.min()) / 2, y.min()
    bx, by = (x0 + x1) / 2, y1
    col = (x - xc) * s + bx
    row = by - (y - yc) * s
    return col, row, z, (s, xc, yc, bx, by)


def silhouette(pts, az, el, shape, box):
    col, row, _, _ = frame(pts, az, el, box)
    gh, gw = shape
    m = np.zeros(shape, bool)
    m[np.clip(row.astype(int), 0, gh - 1), np.clip(col.astype(int), 0, gw - 1)] = True
    return m | np.roll(m, 1, 0) | np.roll(m, -1, 0) | np.roll(m, 1, 1) | np.roll(m, -1, 1)


def render_luma(pts, luma, nrm, az, el, shape, box, ref):
    """Z-buffered splat of front-facing sample brightness (nearest sample wins).

    Framed with the same bounds as the silhouette (ref = all surface points)."""
    to_cam, _, _ = view_axes(az, el)
    front = nrm @ to_cam > 0.05
    _, _, _, (s, xc, yc, bx, by) = frame(ref, az, el, box)
    _, right, up = view_axes(az, el)
    pf = pts[front]
    col = (pf @ right - xc) * s + bx
    row = by - (pf @ up - yc) * s
    z = pf @ to_cam
    luma = luma[front]
    gh, gw = shape
    order = np.argsort(z)
    img = np.full(shape, np.nan, dtype=np.float32)
    img[np.clip(row[order].astype(int), 0, gh - 1), np.clip(col[order].astype(int), 0, gw - 1)] = luma[order]
    return img


def fit_camera(obj, mask, hero_px, prior=PRIOR):
    """Orthographic view that matches the hero image: silhouette IoU + 0.5 x brightness correlation.

    The brightness term (z-buffered texture splat against the hero) separates views with similar outlines,
    e.g. a building turned 90 degrees.
    """
    gh, gw = mask.shape
    rows, cols = np.where(mask)
    box = (cols.min(), cols.max() + 1, rows.min(), rows.max() + 1)
    pts = surface_points(obj)
    cpts, luma, nrm = surface_points(obj, per_face=12, colours=True)
    h, w = hero_px.shape[:2]
    hl = hero_px @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    hl = hl[np.ix_((np.arange(gh) * h / gh).astype(int), (np.arange(gw) * w / gw).astype(int))]

    def score(az, el):
        sil = silhouette(pts, az, el, mask.shape, box)
        iou = (sil & mask).sum() / max(1, (sil | mask).sum())
        im = render_luma(cpts, luma, nrm, az, el, mask.shape, box, pts)
        # compare 4x4-cell block means: robust to splat noise and small misalignment
        b = 4
        A = im[: gh // b * b, : gw // b * b].reshape(gh // b, b, gw // b, b)
        B = np.where(mask, hl, np.nan)[: gh // b * b, : gw // b * b].reshape(gh // b, b, gw // b, b)
        with np.errstate(all="ignore"):
            A, B = np.nanmean(A, (1, 3)), np.nanmean(B, (1, 3))
        ok = ~np.isnan(A) & ~np.isnan(B)
        corr = float(np.corrcoef(A[ok], B[ok])[0, 1]) if ok.sum() > 30 else 0.0
        return iou + 0.5 * corr, iou, corr

    best = (-9, prior, 0, 0)
    # the reconstruction is made from the hero image, so its front normally matches the prior; other quadrants
    # are searched only when the prior quadrant fits badly (round or symmetric buildings fool the score)
    for base in (0, 90, 180, 270):
        if base and best[2] >= 0.65 and best[3] >= 0.25:
            break
        for daz in range(-30, 31, 3):
            for el in range(10, 46, 3):
                az = prior[0] + base + daz
                sc, iou, corr = score(az, el)
                if sc > best[0]:
                    best = (sc, (az, el), iou, corr)
    az0, el0 = best[1]
    for az in np.arange(az0 - 3, az0 + 3.1, 0.5):
        for el in np.arange(el0 - 3, el0 + 3.1, 0.5):
            sc, iou, corr = score(float(az), float(el))
            if sc > best[0]:
                best = (sc, (float(az), float(el)), iou, corr)
    print(f"  fit score {best[0]:.2f} (IoU {best[2]:.2f}, brightness corr {best[3]:.2f})")
    return best, box, pts


def projection(best, box, pts, shape):
    """World point -> hero UV (0..1, origin bottom-left): u = p.right * su + u0, v = p.up * sv + v0."""
    _, (az, el), iou, corr = best
    gh, gw = shape
    to_cam, right, up = view_axes(az, el)
    _, _, _, (s, xc, yc, bx, by) = frame(pts, az, el, box)
    return {"az": az, "el": el, "iou": float(iou), "corr": float(corr), "to_cam": to_cam, "right": right,
            "up": up, "su": s / gw, "u0": (bx - xc * s) / gw, "sv": s / gh, "v0": 1 - (by + yc * s) / gh}


def render_model_view(obj, cam, w, h):
    """Flat-textured render of the model through the fitted camera, at hero resolution (top row first)."""
    sc = bpy.context.scene
    for m in obj.data.materials:  # Workbench draws the active image node
        s_, _ = source(m, "Base Color", None)
        if s_ is not None and s_.node.type == "TEX_IMAGE":
            m.node_tree.nodes.active = s_.node
    c = bpy.data.objects.new("align_cam", bpy.data.cameras.new("align_cam"))
    sc.collection.objects.link(c)
    c.data.type = "ORTHO"
    c.data.ortho_scale = 1 / cam["su"] if w >= h else 1 / cam["sv"]
    right, up, to_cam = (Vector(cam[k]) for k in ("right", "up", "to_cam"))
    centre = right * ((0.5 - cam["u0"]) / cam["su"]) + up * ((0.5 - cam["v0"]) / cam["sv"])
    c.location = centre + to_cam * 60
    c.rotation_euler = Matrix((right, up, to_cam)).transposed().to_euler()
    c.data.clip_end = 200
    sc.camera = c
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.display.shading.light = "FLAT"
    sc.display.shading.color_type = "TEXTURE"
    sc.render.film_transparent = True
    sc.render.resolution_x, sc.render.resolution_y = w, h
    sc.render.resolution_percentage = 100
    path = Path(bpy.app.tempdir) / "align_view.png"
    sc.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(str(path))
    px = np.array(im.pixels[:], dtype=np.float32).reshape(h, w, 4)[::-1]
    bpy.data.objects.remove(c)
    return px


def _grad(l):
    gx = np.zeros_like(l)
    gy = np.zeros_like(l)
    gx[:, 1:-1] = l[:, 2:] - l[:, :-2]
    gy[1:-1] = l[2:] - l[:-2]
    return np.hypot(gx, gy)


def _box(a, r):
    """Separable box blur of radius r (edge-clamped)."""
    for ax in (0, 1):
        p = np.pad(a, [(r, r) if i == ax else (0, 0) for i in range(a.ndim)], mode="edge")
        c = np.cumsum(p, axis=ax, dtype=np.float64)
        c = np.concatenate([np.zeros_like(np.take(c, [0], axis=ax)), c], axis=ax)
        n = a.shape[ax]
        a = ((np.take(c, np.arange(2 * r + 1, 2 * r + 1 + n), axis=ax) - np.take(c, np.arange(n), axis=ax))
             / (2 * r + 1)).astype(np.float32)
    return a


def align_hero(obj, cam, hero, block=12, search=10, step=1):
    """Warp the hero image onto the model's own view (block-matching flow on edge maps).

    The reconstruction never matches the hero exactly (proportions, perspective), so a single camera leaves
    details a few pixels off and they smear across neighbouring surfaces. Matching edge maps per block
    (at half resolution), smoothing the flow and warping the hero puts each detail on its geometry.
    Returns (aligned hero image, foreground weight image) for the same projection.
    """
    w, h = hero.size
    hp = np.array(hero.pixels[:], dtype=np.float32).reshape(h, w, 4)[::-1, :, :3]
    rp = render_model_view(obj, cam, w, h)
    ra = rp[..., 3] > 0.5
    lum = np.array([0.299, 0.587, 0.114], dtype=np.float32)
    # half resolution for matching
    H = (hp @ lum)[::2, ::2]
    R = (rp[..., :3] @ lum)[::2, ::2]
    A = ra[::2, ::2]
    gH, gR = _grad(H), _grad(R)
    gH /= gH[A].mean() + 1e-6
    gR /= gR[A].mean() + 1e-6
    hh, ww = R.shape
    by, bx = hh // block, ww // block
    crop = lambda a: a[: by * block, : bx * block]  # noqa: E731
    best = np.full((by, bx), np.inf, dtype=np.float32)
    flow = np.zeros((by, bx, 2), dtype=np.float32)
    gRc = crop(gR)
    for dy in range(-search, search + 1, step):
        for dx in range(-search, search + 1, step):
            sh = np.roll(gH, (-dy, -dx), axis=(0, 1))
            cost = crop((gR - sh) ** 2).reshape(by, block, bx, block).sum((1, 3))
            cost += 0.002 * (dy * dy + dx * dx) * block * block  # prefer small motion
            m = cost < best
            best[m] = cost[m]
            flow[m] = (dy, dx)
    energy = crop(gR).reshape(by, block, bx, block).mean((1, 3))
    cover = crop(A).reshape(by, block, bx, block).mean((1, 3))
    weak = (energy < 0.3) | (cover < 0.3)
    flow[weak] = np.nan
    # median of 3x3 neighbourhoods fills weak blocks and removes outliers
    pad = np.pad(flow, ((1, 1), (1, 1), (0, 0)), constant_values=np.nan)
    stack = np.stack([pad[i:i + by, j:j + bx] for i in range(3) for j in range(3)])
    with np.errstate(all="ignore"):
        import warnings
        warnings.simplefilter("ignore")
        med = np.nanmedian(stack, axis=0)
    med = np.nan_to_num(med)
    # to full resolution, smooth
    fy = np.repeat(np.repeat(med[..., 0], block, 0), block, 1)
    fx = np.repeat(np.repeat(med[..., 1], block, 0), block, 1)
    full = lambda f: np.pad(f, ((0, hh - f.shape[0]), (0, ww - f.shape[1])), mode="edge")  # noqa: E731
    fy, fx = _box(full(fy), block), _box(full(fx), block)
    fy = np.repeat(np.repeat(fy, 2, 0), 2, 1)[:h, :w] * 2
    fx = np.repeat(np.repeat(fx, 2, 0), 2, 1)[:h, :w] * 2
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    sy, sx = np.clip(yy + fy, 0, h - 1.001), np.clip(xx + fx, 0, w - 1.001)
    y0, x0 = sy.astype(int), sx.astype(int)
    ty, tx = (sy - y0)[..., None], (sx - x0)[..., None]
    warped = (hp[y0, x0] * (1 - ty) * (1 - tx) + hp[y0 + 1, x0] * ty * (1 - tx)
              + hp[y0, x0 + 1] * (1 - ty) * tx + hp[y0 + 1, x0 + 1] * ty * tx)
    # weight: hero foreground (warped) and the model's own coverage, eroded and softened
    fgh = background_fill(hp).astype(np.float32)
    fgw = (fgh[y0, x0] > 0.5)  # hero foreground carried through the same warp
    fg = fgw & ra
    m = fg.astype(np.float32)
    for _ in range(4):
        m = np.minimum.reduce([m, np.roll(m, 1, 0), np.roll(m, -1, 0), np.roll(m, 1, 1), np.roll(m, -1, 1)])
    m = _box(m, 3)
    moved = float(np.hypot(med[..., 0], med[..., 1])[~weak].mean() * 2) if (~weak).any() else 0.0
    print(f"  hero aligned to the model: mean shift {moved:.1f} px, {int((~weak).sum())} of {by * bx} blocks matched")
    # byte image, default sRGB: same encoding as the hero's pixels (setting the colour space after writing
    # pixels would reset the buffer)
    out = bpy.data.images.new("hero_aligned", w, h, alpha=False)
    out.pixels = np.dstack([warped, np.ones((h, w), np.float32)])[::-1].ravel()
    al = bpy.data.images.new("hero_alpha", w, h, alpha=False)
    al.colorspace_settings.name = "Non-Color"
    al.pixels = np.dstack([m, m, m, np.ones_like(m)])[::-1].ravel()
    return out, al


# ---------------------------------------------------------------- 4. bake helpers
def cycles(samples=1):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = samples
    sc.cycles.device = "CPU"
    sc.render.bake.margin = 8
    sc.render.bake.margin_type = "EXTEND"


def image(name, size, data=False):
    im = bpy.data.images.new(name, size, size, alpha=False, float_buffer=False)
    if data:
        im.colorspace_settings.name = "Non-Color"
    return im


def pin_src_uv(mat):
    """Make every existing texture lookup use the original UVs explicitly."""
    nt = mat.node_tree
    uvn = nt.nodes.new("ShaderNodeUVMap")
    uvn.uv_map = "UV_src"
    for n in list(nt.nodes):
        if n.type == "TEX_IMAGE" and not n.inputs["Vector"].is_linked:
            nt.links.new(uvn.outputs["UV"], n.inputs["Vector"])


def target(mat, im):
    nt = mat.node_tree
    for n in nt.nodes:
        n.select = False
    t = nt.nodes.get("BAKE_TARGET") or nt.nodes.new("ShaderNodeTexImage")
    t.name = "BAKE_TARGET"
    t.image = im
    uvn = nt.nodes.get("BAKE_UV") or nt.nodes.new("ShaderNodeUVMap")
    uvn.name = "BAKE_UV"
    uvn.uv_map = "UVMap"
    nt.links.new(uvn.outputs["UV"], t.inputs["Vector"])
    t.select = True
    nt.nodes.active = t


def bsdf_of(mat):
    return next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)


def source(mat, socket_name, default):
    """(node socket or None, constant) feeding a Principled input."""
    b = bsdf_of(mat)
    if b is None:
        return None, default
    s = b.inputs[socket_name]
    if s.is_linked:
        return s.links[0].from_socket, None
    v = s.default_value
    return None, (tuple(v)[:3] if hasattr(v, "__len__") else v)


def occlusion_source(mat):
    """glTF occlusion arrives as a 'glTF Material Output'/'glTF Settings' group input."""
    for n in mat.node_tree.nodes:
        if n.type == "GROUP" and n.node_tree and n.node_tree.name.startswith("glTF"):
            s = n.inputs.get("Occlusion")
            if s and s.is_linked:
                return s.links[0].from_socket
    return None


def emit_setup(mat, build):
    """Replace the material output with an emission of build(nt) (a colour socket)."""
    nt = mat.node_tree
    out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output)
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(build(nt), em.inputs["Color"])
    keep = out.inputs["Surface"].links[0].from_socket if out.inputs["Surface"].is_linked else None
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return lambda: keep and nt.links.new(keep, out.inputs["Surface"])


def const_rgb(nt, v):
    n = nt.nodes.new("ShaderNodeRGB")
    v = v if isinstance(v, tuple) else (v, v, v)
    n.outputs[0].default_value = (*v[:3], 1)
    return n.outputs[0]


def bake(obj, kind):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    if kind == "EMIT":
        bpy.ops.object.bake(type="EMIT")
    elif kind == "NORMAL":
        bpy.ops.object.bake(type="NORMAL", normal_space="TANGENT")
    elif kind == "DIFFUSE":
        bpy.context.scene.render.bake.use_pass_direct = True
        bpy.context.scene.render.bake.use_pass_indirect = False
        bpy.context.scene.render.bake.use_pass_color = False
        bpy.ops.object.bake(type="DIFFUSE")


# ---------------------------------------------------------------- 4b. passes
def bake_visibility(obj, cam, size):
    """Direct diffuse from a sun along the view = visible-and-facing weight (0..1)."""
    im = image("vis", size, data=True)
    sun = bpy.data.lights.new("sun", "SUN")
    sun.energy = math.pi
    sun.angle = 0.0
    so = bpy.data.objects.new("sun", sun)
    bpy.context.scene.collection.objects.link(so)
    so.rotation_euler = Vector(cam["to_cam"]).to_track_quat("Z", "Y").to_euler()
    bpy.context.scene.world = bpy.data.worlds.new("black")
    restores = []
    for m in obj.data.materials:
        nt = m.node_tree
        out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output)
        keep = out.inputs["Surface"].links[0].from_socket if out.inputs["Surface"].is_linked else None
        d = nt.nodes.new("ShaderNodeBsdfDiffuse")
        d.inputs["Color"].default_value = (1, 1, 1, 1)
        nt.links.new(d.outputs[0], out.inputs["Surface"])
        restores.append((nt, keep, out))
        target(m, im)
    cycles(samples=16)
    bake(obj, "DIFFUSE")
    for nt, keep, out in restores:
        if keep:
            nt.links.new(keep, out.inputs["Surface"])
    bpy.data.objects.remove(so)
    return im


def colour_match(obj, hero_px, cam, hero_size):
    """Per-channel gain that maps the original texture to the hero image on visible faces."""
    me = obj.data
    me.calc_loop_triangles()
    w, h = hero_size
    src_imgs = {}
    for i, m in enumerate(me.materials):
        s, _ = source(m, "Base Color", (0.5, 0.5, 0.5))
        if s is not None and s.node.type == "TEX_IMAGE":
            im = s.node.image
            src_imgs[i] = (np.array(im.pixels[:], dtype=np.float32).reshape(im.size[1], im.size[0], 4), im.size)
    uv = me.uv_layers["UV_src"].data
    a, b = [], []
    tc = Vector(cam["to_cam"])
    tris = me.loop_triangles
    for k in range(0, len(tris), 3):
        t = tris[k]
        if t.material_index not in src_imgs or Vector(t.normal).dot(tc) < 0.6:
            continue
        p = np.array(t.center)
        u = p @ cam["right"] * cam["su"] + cam["u0"]
        v = p @ cam["up"] * cam["sv"] + cam["v0"]
        if not (0 <= u < 1 and 0 <= v < 1):
            continue
        hp = hero_px[int((1 - v) * (h - 1)), int(u * (w - 1))]
        px, (sw, sh) = src_imgs[t.material_index]
        su = sum(uv[li].uv[0] for li in t.loops) / 3
        sv = sum(uv[li].uv[1] for li in t.loops) / 3
        sp = px[int((sv % 1) * (sh - 1)), int((su % 1) * (sw - 1)), :3]
        a.append(sp)
        b.append(hp)
    if len(a) < 50:
        return np.ones(3)
    a, b = np.array(a), np.array(b)
    gain = np.median(b, 0) / np.maximum(np.median(a, 0), 1e-3)
    return np.clip(gain * HERO_DELIGHT, 0.8, 1.4)  # match the de-lit hero, not the raw render


HERO_DELIGHT = 0.78


def bake_base(obj, size, cam, hero, vis, gain, alpha=None):
    im = image("base", size)
    restores = []
    for m in obj.data.materials:
        s, c = source(m, "Base Color", (0.5, 0.5, 0.5))

        def build(nt, s=s, c=c):
            src = s if s is not None else const_rgb(nt, c)
            g = nt.nodes.new("ShaderNodeMix")
            g.data_type = "RGBA"
            g.blend_type = "MULTIPLY"
            g.inputs["Factor"].default_value = 1.0
            nt.links.new(src, g.inputs["A"])
            g.inputs["B"].default_value = (*gain, 1)
            col = g.outputs["Result"]
            if cam is None:
                return col
            # hero projection: uv = (p . right) * su + u0, (p . up) * sv + v0
            tc = nt.nodes.new("ShaderNodeTexCoord")
            dr = nt.nodes.new("ShaderNodeVectorMath")
            dr.operation = "DOT_PRODUCT"
            dr.inputs[1].default_value = tuple(cam["right"])
            du = nt.nodes.new("ShaderNodeVectorMath")
            du.operation = "DOT_PRODUCT"
            du.inputs[1].default_value = tuple(cam["up"])
            nt.links.new(tc.outputs["Object"], dr.inputs[0])
            nt.links.new(tc.outputs["Object"], du.inputs[0])
            mu = nt.nodes.new("ShaderNodeMath")
            mu.operation = "MULTIPLY_ADD"
            nt.links.new(dr.outputs["Value"], mu.inputs[0])
            mu.inputs[1].default_value = cam["su"]
            mu.inputs[2].default_value = cam["u0"]
            mv = nt.nodes.new("ShaderNodeMath")
            mv.operation = "MULTIPLY_ADD"
            nt.links.new(du.outputs["Value"], mv.inputs[0])
            mv.inputs[1].default_value = cam["sv"]
            mv.inputs[2].default_value = cam["v0"]
            cv = nt.nodes.new("ShaderNodeCombineXYZ")
            nt.links.new(mu.outputs[0], cv.inputs["X"])
            nt.links.new(mv.outputs[0], cv.inputs["Y"])
            ht = nt.nodes.new("ShaderNodeTexImage")
            ht.image = hero
            ht.extension = "EXTEND"
            nt.links.new(cv.outputs["Vector"], ht.inputs["Vector"])
            # the hero is a lit render: take out part of its studio key light so the engine does not light it twice
            dl = nt.nodes.new("ShaderNodeMix")
            dl.data_type = "RGBA"
            dl.blend_type = "MULTIPLY"
            dl.inputs["Factor"].default_value = 1.0
            nt.links.new(ht.outputs["Color"], dl.inputs["A"])
            dl.inputs["B"].default_value = (HERO_DELIGHT, HERO_DELIGHT, HERO_DELIGHT, 1)
            # weight: visibility^0.7, cut below 0.25 so grazing faces keep the original texture
            vt = nt.nodes.new("ShaderNodeTexImage")
            vt.image = vis
            vu = nt.nodes.new("ShaderNodeUVMap")
            vu.uv_map = "UVMap"
            nt.links.new(vu.outputs["UV"], vt.inputs["Vector"])
            ramp = nt.nodes.new("ShaderNodeMapRange")
            ramp.inputs["From Min"].default_value = 0.25
            ramp.inputs["From Max"].default_value = 0.6
            nt.links.new(vt.outputs["Color"], ramp.inputs["Value"])
            mx = nt.nodes.new("ShaderNodeMix")
            mx.data_type = "RGBA"
            at = nt.nodes.new("ShaderNodeTexImage")  # hero foreground weight, same projection
            at.image = alpha
            at.extension = "CLIP"
            nt.links.new(cv.outputs["Vector"], at.inputs["Vector"])
            wm = nt.nodes.new("ShaderNodeMath")
            wm.operation = "MULTIPLY"
            nt.links.new(ramp.outputs["Result"], wm.inputs[0])
            nt.links.new(at.outputs["Color"], wm.inputs[1])
            nt.links.new(wm.outputs[0], mx.inputs["Factor"])
            nt.links.new(col, mx.inputs["A"])
            nt.links.new(dl.outputs["Result"], mx.inputs["B"])
            return mx.outputs["Result"]

        restores.append(emit_setup(m, build))
        target(m, im)
    cycles(samples=1)
    bake(obj, "EMIT")
    for r in restores:
        r()
    if emit_bake_lifts():
        px = np.array(im.pixels[:], dtype=np.float32).reshape(-1, 4)
        c = px[:, :3]
        px[:, :3] = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
        im.pixels = px.ravel()
        print("  base colour: corrected the EMIT bake's missing sRGB decode")
    return im


_LIFT = None


def emit_bake_lifts():
    """Calibration: does an EMIT bake of an sRGB image texture come back sRGB-encoded twice?

    Blender 5.1 does: a texture byte of 0.5 bakes to 0.737 (the sRGB encode of 0.5), so every base colour
    bake came out washed out (dark iron turned mid grey). Checked once per run on a throwaway plane, so the
    correction switches itself off when Blender changes."""
    global _LIFT
    if _LIFT is not None:
        return _LIFT
    sc = bpy.context.scene
    keep_active = bpy.context.view_layer.objects.active
    keep_sel = [o for o in sc.objects if o.select_get()]
    me = bpy.data.meshes.new("calib")
    me.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new(name="UVMap")
    for i, c in enumerate([(0, 0), (1, 0), (1, 1), (0, 1)]):
        uv.data[i].uv = c
    o = bpy.data.objects.new("calib", me)
    sc.collection.objects.link(o)
    m = bpy.data.materials.new("calib")
    m.use_nodes = True
    me.materials.append(m)
    nt = m.node_tree
    out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    src = bpy.data.images.new("calib_src", 4, 4, alpha=False)
    src.pixels = [0.5, 0.5, 0.5, 1.0] * 16
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = src
    e = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(t.outputs["Color"], e.inputs["Color"])
    nt.links.new(e.outputs[0], out.inputs["Surface"])
    dst = bpy.data.images.new("calib_dst", 4, 4, alpha=False)
    tn = nt.nodes.new("ShaderNodeTexImage")
    tn.image = dst
    nt.nodes.active = tn
    cycles(samples=1)
    bake(o, "EMIT")
    v = float(np.array(dst.pixels[:])[0])
    _LIFT = v > 0.62
    print(f"  bake calibration: texture 0.50 -> {v:.3f} ({'lifted' if _LIFT else 'ok'})")
    bpy.data.objects.remove(o)
    bpy.data.meshes.remove(me)
    bpy.data.materials.remove(m)
    for im_ in (src, dst):
        bpy.data.images.remove(im_)
    for x in keep_sel:
        x.select_set(True)
    bpy.context.view_layer.objects.active = keep_active
    return _LIFT


def bake_normal(obj, size):
    im = image("normal", size, data=True)
    for m in obj.data.materials:
        target(m, im)
    cycles(samples=1)
    bake(obj, "NORMAL")
    return im


def bake_orm(obj, size):
    im = image("orm", size, data=True)
    restores = []
    for m in obj.data.materials:
        occ = occlusion_source(m)
        rs, rc = source(m, "Roughness", 0.8)
        ms, mc = source(m, "Metallic", 0.0)

        def build(nt, occ=occ, rs=rs, rc=rc, ms=ms, mc=mc):
            cmb = nt.nodes.new("ShaderNodeCombineColor")
            if occ is not None:
                soft = nt.nodes.new("ShaderNodeMapRange")  # 1 - (1 - ao) * strength
                soft.inputs["To Min"].default_value = 1 - AO_STRENGTH
                nt.links.new(occ, soft.inputs["Value"])
                nt.links.new(soft.outputs["Result"], cmb.inputs["Red"])
            else:
                cmb.inputs["Red"].default_value = 1.0
            for sock, const, ch in ((rs, rc, "Green"), (ms, mc, "Blue")):
                if sock is not None:
                    nt.links.new(sock, cmb.inputs[ch])
                else:
                    cmb.inputs[ch].default_value = const
            return cmb.outputs["Color"]

        restores.append(emit_setup(m, build))
        target(m, im)
    cycles(samples=1)
    bake(obj, "EMIT")
    for r in restores:
        r()
    return im


# ---------------------------------------------------------------- 5. material + export
def gltf_output_group():
    g = bpy.data.node_groups.get("glTF Material Output")
    if g:
        return g
    g = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
    s = g.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    s.default_value = 1.0
    return g


def final_material(obj, base, orm, nrm, emissive_mats):
    m = bpy.data.materials.new("cohors_atlas")
    m.use_nodes = True
    nt = m.node_tree
    b = bsdf_of(m)
    uvn = nt.nodes.new("ShaderNodeUVMap")
    uvn.uv_map = "UVMap"
    tb, to, tn = (nt.nodes.new("ShaderNodeTexImage") for _ in range(3))
    tb.image, to.image, tn.image = base, orm, nrm
    for t in (tb, to, tn):
        nt.links.new(uvn.outputs["UV"], t.inputs["Vector"])
    nt.links.new(tb.outputs["Color"], b.inputs["Base Color"])
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(to.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], b.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], b.inputs["Metallic"])
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.uv_map = "UVMap"
    nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
    grp = nt.nodes.new("ShaderNodeGroup")
    grp.node_tree = gltf_output_group()
    nt.links.new(sep.outputs["Red"], grp.inputs["Occlusion"])
    me = obj.data
    keep_emit = [i for i, mm in enumerate(me.materials) if mm and mm.name.split(".")[0] in emissive_mats]
    lights = {i: me.materials[i] for i in keep_emit}
    idx = [p.material_index for p in me.polygons]
    me.materials.clear()
    me.materials.append(m)
    slot = {}
    for i, mm in lights.items():  # keep lit tips as their own small emissive material
        me.materials.append(mm)
        slot[i] = len(me.materials) - 1
    for p, i in zip(me.polygons, idx):
        p.material_index = slot.get(i, 0)
    return m


def uv_layout(obj, path, size):
    """UV wireframe on transparent background (no GPU in background mode, so rasterise in numpy)."""
    me = obj.data
    uv = np.array([l.uv for l in me.uv_layers["UVMap"].data], dtype=np.float32)
    px = np.zeros((size, size, 4), dtype=np.float32)
    for p in me.polygons:
        li = list(p.loop_indices)
        for a, b in zip(li, li[1:] + li[:1]):
            n = int(max(abs(uv[a] - uv[b]) * size)) + 2
            t = np.linspace(0, 1, n)[:, None]
            q = (uv[a] * (1 - t) + uv[b] * t) * (size - 1)
            px[q[:, 1].astype(int).clip(0, size - 1), q[:, 0].astype(int).clip(0, size - 1)] = (1, 1, 1, 1)
    im = bpy.data.images.new("uv_layout", size, size, alpha=True)
    im.pixels = px.ravel()
    save_png(im, path)


def save_png(im, path):
    im.filepath_raw = str(path)
    im.file_format = "PNG"
    im.save()


def main():
    a = args()
    aid = a["asset"]
    d = lp.out_dir(aid)
    stem = d / f"{aid.lower()}_lowpoly"
    src = Path(a["glb"]) if a["glb"] else stem.with_suffix(".glb")
    pre = stem.with_suffix(".prerepair.glb")
    if not a["glb"]:
        # addparts.py deletes the .prerepair copy when it writes a new model, so an existing copy is
        # always the unrepaired version of the current model: reruns start from it
        if not pre.exists():
            pre.write_bytes(src.read_bytes())
        src = pre
    obj = load(src)
    clean(obj)
    size = a["tex"]
    cam, hero, alpha = None, None, None
    gain = np.ones(3)
    hp = hero_image(aid)
    if a["project"] and hp:
        hero = bpy.data.images.load(str(hp))
        mask, hero_px = hero_mask(hero)
        best, box, pts = fit_camera(obj, mask, hero_px)
        cam = projection(best, box, pts, mask.shape)
        print(f"  camera fit: az {cam['az']:.1f} el {cam['el']:.1f} IoU {cam['iou']:.2f} corr {cam['corr']:.2f}")
        if cam["iou"] < 0.6 or cam["corr"] < 0.3:
            print("  fit too weak for projection; keeping the reconstructed texture")
            cam = None
        else:
            hero, alpha = align_hero(obj, cam, hero)
    for m in obj.data.materials:
        pin_src_uv(m)
    new_uv(obj)
    if not size:
        size = texture_size(obj, MIN_DENSITY.get(d.parent.name, 110))
    if cam:
        gain = colour_match(obj, hero_px, cam, hero.size)
        print(f"  colour gain {np.round(gain, 2).tolist()}")
    vis = bake_visibility(obj, cam, size) if cam else None
    base = bake_base(obj, size, cam, hero, vis, gain, alpha)
    nrm = bake_normal(obj, size)
    orm = bake_orm(obj, size)
    if a["debug"]:
        dd = Path(a["debug"])
        dd.mkdir(parents=True, exist_ok=True)
        for im in (base, nrm, orm) + ((vis,) if vis else ()):
            save_png(im, dd / f"{aid}_{im.name}.png")
    save_png(base, d / f"{aid.lower()}_basecolor.png")
    for im in (base, orm, nrm):
        im.pack()
    final_material(obj, base, orm, nrm, emissive_mats=("mast_light",))
    me = obj.data
    me.uv_layers.remove(me.uv_layers["UV_src"])
    uv_layout(obj, d / f"{aid.lower()}_uv.png", size)
    if cam:
        # the hero shows the front; if the reconstruction came out turned, turn it back so every asset faces -Y
        k = round((cam["az"] - PRIOR[0]) / 90) % 4
        if k:
            me.transform(Matrix.Rotation(math.radians(90 * k), 4, "Z"))
            me.update()
            print(f"  turned {90 * k} deg so the hero's front faces -Y")
    obj.name = aid
    fp = lp.footprint(aid)
    zs = [v.co.z for v in me.vertices]
    lp.preview(obj, stem.with_suffix(".png"), max(fp) if fp else max(zs))
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.ops.export_scene.gltf(filepath=str(stem.with_suffix(".glb")), export_format="GLB", use_selection=True,
                              export_yup=True, export_extras=True, export_image_format="JPEG",
                              export_jpeg_quality=90)
    print(f"REPAIR {aid} tris={lp.tri_count(obj)} tex={size} projected={'yes' if cam else 'no'} "
          f"-> {stem.relative_to(lp.REPO)}.glb")


if __name__ == "__main__":
    main()
