"""AI-first building production (run inside Blender: MCP or `blender -b --python`).

Dense mesh from ComfyUI (Pixal3D multi-view or TRELLIS.2) -> game asset, using ai3d.py:
import, normalise to the footprint, align to the hero silhouette in the solved hero camera, clean
pad, watertight low-poly at the triangle budget, bake base colour + normal from the dense mesh,
hero colours projected over the sides the hero camera sees, re-base to D-07 (pad top z = 0),
export GLB. Then the review renders that R-16 requires: hero camera side by side with the hero
(matched light, Standard view transform), four orbit views and the game camera.

    import ai_produce as P
    r = P.produce("O-CLN-BLD-04", "/path/dense.glb")
"""
import json
import math
import os
import re

import bpy
from mathutils import Matrix, Vector

import ai3d
import meshqa

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
ART = os.path.join(REPO, "art-production")
WEB = os.path.join(REPO, "website/public/assets")
CACHE = os.path.expanduser("~/.cache/cohors-look")
STATS = os.path.join(REPO, "website/content/game-design/buildings/building-stat-baseline.mdx")
NAMES = {
    "H-DOM-BLD-01": "Command Center", "H-DOM-BLD-02": "Barracks", "H-DOM-BLD-03": "Farm",
    "H-DOM-BLD-04": "Depot", "H-DOM-BLD-05": "Armored Hangar", "H-DOM-BLD-06": "Coastal Shipyard",
    "O-CLN-BLD-01": "War Hall", "O-CLN-BLD-02": "War Forge", "O-CLN-BLD-03": "War Engine Foundry",
    "O-CLN-BLD-04": "Warehouse", "O-CLN-BLD-05": "Sky Roost", "O-CLN-BLD-06": "Tide Forge",
}
# triangle budget by footprint area (same table as lowpoly.py)
BUDGET = {25: 8000, 36: 10000, 42: 12000, 49: 12000, 64: 15000}


def footprint(aid):
    # any table row naming the building (or its asset ID); the footprint is the first "N×M" cell
    for line in open(STATS).read().splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("|") and (NAMES[aid].lower() == cells[0].lower() or aid in cells):
            for c in cells:
                m = re.fullmatch(r"(\d+)\s*[×x]\s*(\d+)", c)
                if m:
                    return int(m.group(1)), int(m.group(2))
    raise KeyError(f"no footprint for {aid} in {STATS}")


def hero_png(aid):
    d = os.path.join(ART, "buildings", aid.lower(), "chatgpt")
    fs = sorted(f for f in os.listdir(d) if re.search(r"-hero01-1\.png$", f))
    if fs:
        return os.path.join(d, fs[-1])
    # provisional hero: the hero panel of the CON-01 master sheet, scale figure and smoke removed
    return os.path.join(ART, "buildings", aid.lower(), "views", "hero-con01.png")


def clear(prefix="AI_"):
    for o in list(bpy.data.objects):
        if o.name.startswith(prefix) or o.name.startswith("TR_"):
            bpy.data.objects.remove(o, do_unlink=True)
    for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.images):
        for b in list(coll):
            if b.users == 0:
                coll.remove(b)


def _light():
    sc = bpy.context.scene
    w = sc.world or bpy.data.worlds.new("World")
    sc.world = w
    w.use_nodes = True
    bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs[0].default_value = (0.78, 0.8, 0.84, 1)
    bg.inputs[1].default_value = 0.35
    sun = bpy.data.objects.get("review_sun")
    if not sun:
        sun = bpy.data.objects.new("review_sun", bpy.data.lights.new("review_sun", "SUN"))
        sc.collection.objects.link(sun)
    sun.hide_render = False
    sun.data.energy, sun.data.angle, sun.data.color = 3.4, math.radians(10), (1.0, 0.94, 0.84)
    sun.rotation_euler = (math.radians(48), 0, math.radians(-40))
    for o in bpy.data.objects:
        if o.type == "LIGHT" and o != sun:
            o.hide_render = True
    vs = sc.view_settings
    try:
        vs.view_transform = "Standard"
    except TypeError:
        pass
    vs.look, vs.exposure, vs.gamma = "None", -1.0, 1.0


def _render(path, objs, pct=50, samples=24):
    sc = bpy.context.scene
    keep = set(objs)
    for o in bpy.data.objects:
        if o.type in {"MESH", "CURVE"}:
            o.hide_render = o not in keep
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.render.resolution_percentage = pct
    sc.render.film_transparent = False
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    sc.render.resolution_percentage = 100


def review(aid, objs, out_dir, cam_json, z_lift=0.0):
    """R-16 renders. `z_lift`: the hero camera was solved with the pad top at ai3d.G; the exported
    model sits lower by G, so the camera is lifted back for the hero view."""
    import camsolve

    _light()
    os.makedirs(out_dir, exist_ok=True)
    sc = bpy.context.scene
    cam = camsolve.apply_camera(cam_json, z_offset=0.05)
    cam.location.z -= z_lift
    _render(os.path.join(out_dir, "herocam.png"), objs)
    fx, fy = footprint(aid)
    r = max(fx, fy)
    sc.render.resolution_x, sc.render.resolution_y = 1536, 1024
    for name, (az, el, dist, lens) in {"q34": (-25, 26, 1.9, 50), "right": (70, 24, 1.9, 50), "rear": (160, 28, 1.9, 50),
                                       "left": (-95, 22, 1.9, 50), "game": (-30, 52, 3.4, 50)}.items():
        a, e = math.radians(az), math.radians(el)
        d = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
        cam.data.lens = lens
        cam.location = Vector((0, 0, r * 0.18)) + d * r * dist
        cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
        _render(os.path.join(out_dir, f"{name}.png"), objs)


def produce(aid, dense, faces=None, tex=2048, hero_overlay=True, log=print, tag="ai"):
    fx, fy = footprint(aid)
    faces = faces or BUDGET.get(fx * fy, 12000)
    cam_json = os.path.join(CACHE, aid.lower(), "cam.json")
    mask = os.path.join(CACHE, aid.lower(), "hero_mask.npy")
    hero = hero_png(aid)
    clear()
    o = ai3d.import_dense(dense, f"AI_{aid}_dense")
    ai3d.normalize(o, max(fx, fy))
    fit = ai3d.align(o, cam_json, mask, log=log)
    pad = ai3d.replace_pad(o, fx, depth=fy)
    pad.name = f"AI_{aid}_pad"
    low = ai3d.lowpoly(o, faces=faces, name=f"AI_{aid}")
    base, nrm = ai3d.bake(o, low, size=tex)
    if hero_overlay:
        ai3d.hero_over(low, base, cam_json, hero, mask, size=tex)
    # D-07: pad top at z = 0, pivot at the pad centre
    for ob in (low, pad):
        ob.data.transform(Matrix.Translation((0, 0, -ai3d.G)))
    o.hide_render = o.hide_viewport = True
    q = meshqa.check(low, verbose=False)
    out = os.path.join(ART, "buildings", aid.lower(), "blender")
    look = os.path.join(CACHE, aid.lower(), tag)
    review(aid, [low, pad], look, cam_json, z_lift=ai3d.G)
    stem = f"{aid.lower()}_{tag}"
    glb = ai3d.save_and_export(low, pad, out, stem)  # joins pad into low
    os.makedirs(os.path.join(WEB, "models", aid.lower()), exist_ok=True)
    web = os.path.join(WEB, "models", aid.lower(), f"{tag}.glb")
    bpy.ops.export_scene.gltf(filepath=web, export_format="GLB", use_selection=True, export_apply=True, export_yup=True,
                              export_image_format="WEBP", export_image_quality=85)  # docs viewer: small download
    tris = sum(len(p.vertices) - 2 for p in low.data.polygons)
    rep = {"asset_id": aid, "dense": dense, "faces_target": faces, "tris": tris, "texture": tex,
           "align": fit, "hero_overlay": hero_overlay, "footprint": [fx, fy], "glb": glb, "web_glb": web,
           "dims": [round(v, 3) for v in low.dimensions], "meshqa_fails": q.get("fails"), "renders": look}
    json.dump(rep, open(os.path.join(out, f"{stem}.json"), "w"), indent=2)
    return rep


def _hero_stats(aid):
    """Mean/std of the hero's foreground colours (sRGB 0..1) for the colour match."""
    import numpy as np
    from PIL import Image  # noqa: F401  (Blender ships no Pillow: fall back to bpy image)
    raise ImportError


def _hero_stats_bpy(aid):
    import numpy as np
    img = bpy.data.images.load(hero_png(aid), check_existing=True)
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(h, w, 4)[::-1, :, :3]
    m = np.load(os.path.join(CACHE, aid.lower(), "hero_mask.npy"))
    sel = px[m.astype(bool)]
    bpy.data.images.remove(img)
    return sel.mean(0), sel.std(0)


def _hero_pixels_bpy(aid):
    import numpy as np
    img = bpy.data.images.load(hero_png(aid), check_existing=True)
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(h, w, 4)[::-1, :, :3]
    m = np.load(os.path.join(CACHE, aid.lower(), "hero_mask.npy"))
    sel = px[m.astype(bool)]
    bpy.data.images.remove(img)
    return sel


def colour_match(low, aid, strength=0.85, sat=1.15, contrast=1.2, mode="stats"):
    """Shift the base-colour texture's per-channel mean/std towards the hero foreground. Multi-view
    sheets are drawn flatter and greyer than the hero; this restores the hero's palette."""
    import numpy as np
    hm, hs = _hero_stats_bpy(aid)
    for slot in low.material_slots:
        nt = slot.material.node_tree
        bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
        link = bsdf.inputs["Base Color"].links
        if not link:
            continue
        node = link[0].from_node
        while node.type != "TEX_IMAGE" and node.inputs and node.inputs[0].links:
            node = node.inputs[0].links[0].from_node
        if node.type != "TEX_IMAGE":
            continue
        img = node.image
        w, h = img.size
        px = np.empty(w * h * 4, np.float32)
        img.pixels.foreach_get(px)
        px = px.reshape(-1, 4)
        rgb = px[:, :3]
        used = rgb.sum(1) > 0.02  # skip empty atlas gutters
        tm, ts = rgb[used].mean(0), rgb[used].std(0) + 1e-4
        if mode == "hist":
            # per-channel histogram matching to the hero foreground: moves the mid-tones too
            hp = _hero_pixels_bpy(aid)
            new = rgb.copy()
            q = np.linspace(0, 1, 257)
            for c in range(3):
                src_q = np.quantile(rgb[used, c], q)
                dst_q = np.quantile(hp[:, c], q)
                new[:, c] = np.interp(rgb[:, c], src_q, dst_q)
        else:
            # the bake blurs fine contrast away (render std ~0.17 vs hero ~0.22): restore it
            new = (rgb - tm) / ts * hs * contrast + hm
        mix = rgb[used] * (1 - strength) + new[used] * strength
        grey = mix.mean(1, keepdims=True)
        rgb[used] = np.clip(grey + (mix - grey) * sat, 0, 1)
        px[:, :3] = rgb
        img.pixels.foreach_set(px.ravel())
        img.update()


def align_fixed(o, cam_json, mask_npy, iters=90, log=print, max_scale=1.0, zs_range=(0.9, 1.15)):
    """Silhouette fit in the solved hero camera with the yaw locked (the multi-view rig already fixes
    the front): uniform scale about the pad centre, x, y and height scale. Scale is capped so the
    ground footprint never grows past the pad (R-02)."""
    import camsolve
    import herofit

    camsolve.apply_camera(cam_json, z_offset=0.05)
    herofit.setup(mask_npy, 0.5)
    base = o.matrix_world.copy()
    z0 = ai3d.G - 0.16

    def put(p):
        s, x, y, zs = p
        s = min(s, max_scale)
        # the height scale only absorbs camera-solve error; a large stretch distorts the building (R-16)
        zs = min(max(zs, zs_range[0]), zs_range[1])
        o.matrix_world = (Matrix.Translation((x, y, z0)) @ Matrix.Diagonal((s, s, s * zs, 1))
                          @ Matrix.Translation((0, 0, -z0)) @ base)

    def cost(p):
        put(p)
        return -herofit.iou(herofit.silhouette(0.5))

    x, f = herofit.nelder_mead(cost, [1, 0, 0, 1], [0.04, 0.1, 0.1, 0.06], iters=iters, tol=1e-6)
    put(x)
    ai3d._sel([o])
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    zs = min(max(x[3], zs_range[0]), zs_range[1])
    log(f"align_fixed: iou {-f:.4f} scale {min(x[0], max_scale):.3f} xy ({x[1]:.2f},{x[2]:.2f}) zs {zs:.3f}")
    return {"iou": -f, "scale": min(x[0], max_scale), "x": x[1], "y": x[2], "zs": zs}


def yaw_sweep(o, cam_json, mask_npy, step=2, log=print, span=180):
    """Rotate about Z to the yaw whose hero-camera silhouette best matches the hero (full circle),
    then apply it. For single-image reconstructions whose front is the hero view direction."""
    import camsolve
    import herofit

    camsolve.apply_camera(cam_json, z_offset=0.05)
    herofit.setup(mask_npy, 0.5)
    base = o.matrix_world.copy()
    best = (-1, 0)
    for yaw in range(-span, span + 1, step):
        o.matrix_world = Matrix.Rotation(math.radians(yaw), 4, "Z") @ base
        v = herofit.iou(herofit.silhouette(0.5))
        if v > best[0]:
            best = (v, yaw)
    for yaw in [best[1] + d for d in (-2, -1, 1, 2)]:
        o.matrix_world = Matrix.Rotation(math.radians(yaw), 4, "Z") @ base
        v = herofit.iou(herofit.silhouette(0.5))
        if v > best[0]:
            best = (v, yaw)
    o.matrix_world = Matrix.Rotation(math.radians(best[1]), 4, "Z") @ base
    ai3d._sel([o])
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    log(f"yaw_sweep: yaw {best[1]} iou {best[0]:.4f}")
    return best


def drop_fragments(o, min_frac=0.004, log=print):
    """Delete loose pieces smaller than min_frac of the faces (floating shards, dangling cables).
    Connectivity is by vertex position: the baked mesh is split along its UV seams."""
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.faces.ensure_lookup_table()
    parent = list(range(len(bm.faces)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    owner = {}
    for f in bm.faces:
        for v in f.verts:
            k = (round(v.co.x * 2000), round(v.co.y * 2000), round(v.co.z * 2000))
            if k in owner:
                ra, rb = find(owner[k]), find(f.index)
                if ra != rb:
                    parent[ra] = rb
            else:
                owner[k] = f.index
    size = {}
    for f in bm.faces:
        r = find(f.index)
        size[r] = size.get(r, 0) + 1
    n = len(bm.faces)
    kill = [f for f in bm.faces if size[find(f.index)] < min_frac * n]
    bmesh.ops.delete(bm, geom=kill, context="FACES")
    bm.to_mesh(o.data)
    bm.free()
    log(f"drop_fragments: {len(size)} pieces, removed {len(kill)} of {n} faces")
    return len(kill)


def _ground_cells(o, nb=14):
    """Lowest z in each XY cell of the mesh footprint: samples of the ground slab."""
    import numpy as np
    co = np.array([v.co[:] for v in o.data.vertices])
    lo, span = co.min(0), np.ptp(co, 0) + 1e-9
    ij = ((co[:, :2] - lo[:2]) / span[:2] * (nb - 1e-6)).astype(int)
    key = ij[:, 0] * nb + ij[:, 1]
    pts = []
    for k in np.unique(key):
        m = key == k
        if m.sum() >= 3:
            pts.append(co[m][co[m, 2].argmin()])
    return np.array(pts)


def _robust_plane(pts, iters=4):
    import numpy as np
    keep = np.ones(len(pts), bool)
    for _ in range(iters):
        A = np.c_[pts[keep, 0], pts[keep, 1], np.ones(keep.sum())]
        c = np.linalg.lstsq(A, pts[keep, 2], rcond=None)[0]
        r = pts[:, 2] - (c[0] * pts[:, 0] + c[1] * pts[:, 1] + c[2])
        mad = np.median(np.abs(r[keep])) + 1e-6
        keep = np.abs(r) < 3 * mad + 0.002 * np.ptp(pts[:, 2])
    return c, keep


def level(o, log=print):
    """Rotate so the ground slab is horizontal. The slab is estimated from the lowest point of each
    XY cell with a robust plane fit, so cables, props and stray blocks under it do not tilt it."""
    import numpy as np
    pts = _ground_cells(o)
    if len(pts) < 8:
        return 0.0
    c, keep = _robust_plane(pts)
    n = Vector((-c[0], -c[1], 1)).normalized()
    ang = math.degrees(n.angle(Vector((0, 0, 1))))
    if ang > 0.2:
        o.data.transform(n.rotation_difference(Vector((0, 0, 1))).to_matrix().to_4x4())
    log(f"level: slab tilt {ang:.1f} deg corrected ({keep.sum()}/{len(pts)} cells on the slab)")
    return ang


def below_floor(o, log=print, low=False):
    """Delete geometry hanging under the AI ground slab (cables, drips) so it cannot lift the model."""
    import bmesh
    cut = floor_height(o, low=low) - 0.05 * (max(v.co.z for v in o.data.vertices) - min(v.co.z for v in o.data.vertices))
    bm = bmesh.new()
    bm.from_mesh(o.data)
    kill = [v for v in bm.verts if v.co.z < cut]
    bmesh.ops.delete(bm, geom=kill, context="VERTS")
    bm.to_mesh(o.data)
    bm.free()
    log(f"below_floor: removed {len(kill)} vertices under the slab")


def trim_dark_top(o, top=0.15, lum=0.07, log=print):
    """Delete near-black faces in the top part of the mesh: reconstructions turn a dark opening
    (chimney mouth, smoke painted out to the background) into a black cap."""
    import bmesh
    import numpy as np
    img = None
    for slot in o.material_slots:
        bsdf = next(n for n in slot.material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        if bsdf.inputs["Base Color"].links:
            node = bsdf.inputs["Base Color"].links[0].from_node
            while node.type != "TEX_IMAGE" and node.inputs and node.inputs[0].links:
                node = node.inputs[0].links[0].from_node
            if node.type == "TEX_IMAGE":
                img = node.image
    if img is None:
        return 0
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(h, w, 4)
    bm = bmesh.new()
    bm.from_mesh(o.data)
    uv = bm.loops.layers.uv.active
    zs = [v.co.z for v in bm.verts]
    z0 = max(zs) - top * (max(zs) - min(zs))
    kill = []
    for f in bm.faces:
        if f.calc_center_median().z < z0:
            continue
        u = sum(l[uv].uv.x for l in f.loops) / len(f.loops)
        v = sum(l[uv].uv.y for l in f.loops) / len(f.loops)
        c = px[min(h - 1, max(0, int(v * h))), min(w - 1, max(0, int(u * w))), :3]
        if c.mean() < lum:
            kill.append(f)
    bmesh.ops.delete(bm, geom=kill, context="FACES")
    bm.to_mesh(o.data)
    bm.free()
    log(f"trim_dark_top: removed {len(kill)} black faces")
    return len(kill)


TRIM_DARK_TOP = {"O-CLN-BLD-02"}

# per-asset colour-match overrides, set at review (R-16) when the default leaves the texture off
MATCH_OVERRIDES = {}

COASTAL = {"H-DOM-BLD-06", "O-CLN-BLD-06"}  # stat baseline Site = Coastal: the dock deck stands on the pad


def floor_height(o, frac=None, low=False):
    """Top of the AI's own ground slab: robust median of the per-cell lowest points, plus the slab
    thickness (the slab is cut away and replaced by the standard pad)."""
    import numpy as np
    pts = _ground_cells(o)
    c, keep = _robust_plane(pts)
    base = float(np.median(pts[keep, 2]))
    if low:  # coastal: water/quay level is the ground; the raised deck is part of the building
        base = float(np.percentile(pts[:, 2], 5))
        return base + 0.01 * (max(v.co.z for v in o.data.vertices) - base)
    h = max(v.co.z for v in o.data.vertices) - base
    # slab top: area-weighted mode of horizontal faces just above the base (|n.z|, flipped normals occur)
    zs, ws = [], []
    for p in o.data.polygons:
        if abs(p.normal.z) > 0.9 and base - 0.01 * h < p.center.z < base + 0.12 * h:
            zs.append(p.center.z)
            ws.append(p.area)
    if not zs:
        return base + 0.02 * h
    hist, e = np.histogram(zs, bins=24, weights=ws)
    k = int(hist.argmax())
    return float(e[k + 1]) + 0.008 * h

def recentre(o, cut):
    """Centre the building (everything above the floor cut) on the pad centre in XY."""
    import numpy as np
    co = np.array([v.co[:] for v in o.data.vertices if v.co.z > cut + 0.05])
    c = (co.min(0) + co.max(0)) / 2
    o.data.transform(Matrix.Translation((-c[0], -c[1], 0)))


def produce_lp(aid, glb, tag="ai_mv", log=print, match=True, cut_floor=True, fit=True, sweep=False):
    """ComfyUI already decimated, unwrapped and baked (`--faces <budget>`). Here: join, scale to the
    footprint (yaw from the rig, no silhouette refit), clean pad, colour match, D-07, export, review."""
    fx, fy = footprint(aid)
    cam_json = os.path.join(CACHE, aid.lower(), "cam.json")
    clear()
    o = ai3d.import_dense(glb, f"AI_{aid}")
    s = ai3d.normalize(o, max(fx, fy))
    if sweep:
        # single-image Pixal3D poses the mesh in the hero camera frame (camera level): undo the
        # camera elevation so the ground is flat, then find the yaw against the hero silhouette
        cj = json.load(open(cam_json))
        d = Vector(cj["location"]) - Vector(cj["target"])
        el = math.degrees(math.atan2(d.z, math.hypot(d.x, d.y)))
        az = math.degrees(math.atan2(d.x, -d.y))  # 0 = camera straight in front (-Y)
        o.data.transform(Matrix.Rotation(math.radians(-el), 4, "X"))
        o.data.transform(Matrix.Rotation(math.radians(az), 4, "Z"))
        drop_fragments(o, log=log)
        level(o, log=log)
        below_floor(o, log=log, low=aid in COASTAL)
        s = ai3d.normalize(o, max(fx, fy))
        yaw_sweep(o, cam_json, os.path.join(CACHE, aid.lower(), "hero_mask.npy"), log=log, span=10)
        s = ai3d.normalize(o, max(fx, fy))
        log(f"pose from hero camera: el {el:.1f} az {az:.1f}")
    fitr = align_fixed(o, cam_json, os.path.join(CACHE, aid.lower(), "hero_mask.npy"), log=log) if fit else None
    # rectangular pads: fit X and Y separately
    if cut_floor:
        cut = floor_height(o, low=aid in COASTAL)
        log(f"floor cut at z {cut:.3f}")
        recentre(o, cut)
        pad = ai3d.replace_pad(o, fx, depth=fy, cut=cut)
        o.data.transform(Matrix.Translation((0, 0, ai3d.G - cut)))  # sit the walls on the pad top
    else:
        pad = None
    if pad:
        pad.name = f"AI_{aid}_pad"
    if aid in TRIM_DARK_TOP:
        trim_dark_top(o, log=log)
    if match:
        colour_match(o, aid, **MATCH_OVERRIDES.get(aid, {}))
    for ob in (o, pad):
        if ob:
            ob.data.transform(Matrix.Translation((0, 0, -ai3d.G)))
    # hard triangle budget by footprint area (ComfyUI's decimation target is approximate; pad included)
    budget = {25: 8000, 36: 10000, 42: 12000, 49: 12000, 64: 15000}.get(fx * fy)
    tris_now = sum(len(p.vertices) - 2 for p in o.data.polygons) + (12 if pad else 0)
    if budget and tris_now > budget:
        dm = o.modifiers.new("budget", "DECIMATE")
        dm.ratio = (budget - 12) / tris_now * 0.995
        ai3d._sel([o])
        bpy.ops.object.modifier_apply(modifier="budget")
        log(f"budget: {tris_now} -> {sum(len(p.vertices) - 2 for p in o.data.polygons)} tris (limit {budget})")
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(o.data)  # vertices/edges left without faces by the fragment and floor cuts
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bmesh.ops.delete(bm, geom=[e for e in bm.edges if not e.link_faces], context="EDGES_FACES")
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
    bm.to_mesh(o.data)
    bm.free()
    q = meshqa.check(o, limits={"uv_out": 1.0}, verbose=False)
    out = os.path.join(ART, "buildings", aid.lower(), "blender")
    look = os.path.join(CACHE, aid.lower(), tag)
    objs = [o] + ([pad] if pad else [])
    review(aid, objs, look, cam_json, z_lift=ai3d.G)
    stem = f"{aid.lower()}_{tag}"
    tris = sum(len(p.vertices) - 2 for p in o.data.polygons)
    dims = [round(v, 3) for v in o.dimensions]
    for img in {n.image for sl in o.material_slots for n in sl.material.node_tree.nodes
                if n.type == "TEX_IMAGE" and n.image}:
        if img.is_dirty or not img.packed_file:
            img.pack()  # keep the colour-matched pixels in the export
    ai3d._sel(objs, active=o)
    if pad:
        bpy.ops.object.join()
    os.makedirs(out, exist_ok=True)
    # game export: mesh + collision box over the footprint (Godot "-colonly" suffix = collision only,
    # never a trimesh of the detail mesh; cohors-godot-assets). Origin: pad centre, z 0 = pad top (D-07).
    zmax = max((o.matrix_world @ v.co).z for v in o.data.vertices)
    ch = round(0.8 * zmax, 3)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, ch / 2))
    col = bpy.context.active_object
    col.name = f"{aid}-colonly"
    col.scale = (fx * 0.95, fy * 0.95, ch)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    ai3d._sel([o, col], active=o)
    glb_out = os.path.join(out, f"{stem}.glb")
    bpy.ops.export_scene.gltf(filepath=glb_out, export_format="GLB", use_selection=True, export_apply=True,
                              export_yup=True)
    bpy.data.objects.remove(col, do_unlink=True)
    ai3d._sel([o], active=o)
    os.makedirs(os.path.join(WEB, "models", aid.lower()), exist_ok=True)
    web = os.path.join(WEB, "models", aid.lower(), f"{tag}.glb")
    bpy.ops.export_scene.gltf(filepath=web, export_format="GLB", use_selection=True, export_apply=True, export_yup=True,
                              export_image_format="WEBP", export_image_quality=85)  # docs viewer: small download
    # LOD1: half the triangles, same UVs and material (collapse keeps UV seams)
    lod = o.copy()
    lod.data = o.data.copy()
    bpy.context.collection.objects.link(lod)
    dm = lod.modifiers.new("lod1", "DECIMATE")
    dm.ratio = 0.5
    ai3d._sel([lod])
    bpy.ops.object.modifier_apply(modifier="lod1")
    lod.data.validate(clean_customdata=False)  # collapse can leave zero-area faces
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.dissolve_degenerate(threshold=1e-5)
    bpy.ops.object.mode_set(mode="OBJECT")
    lod_tris = sum(len(p.vertices) - 2 for p in lod.data.polygons)
    lod_glb = os.path.join(out, f"{stem}_lod1.glb")
    bpy.ops.export_scene.gltf(filepath=lod_glb, export_format="GLB", use_selection=True, export_apply=True,
                              export_yup=True)
    bpy.data.objects.remove(lod, do_unlink=True)
    rep = {"asset_id": aid, "source": glb, "lod1": lod_glb, "lod1_tris": lod_tris,
           "collision": {"type": "box", "node": f"{aid}-colonly", "size": [fx * 0.95, fy * 0.95, ch]}, "tris": tris, "dims": dims, "scale": s, "footprint": [fx, fy],
           "glb": glb_out, "web_glb": web, "fit": fitr, "meshqa_fails": q.get("fails"), "meshqa_warnings": q.get("warnings"),
           "renders": look}
    json.dump(rep, open(os.path.join(out, f"{stem}.json"), "w"), indent=2)
    log(f"{aid}: {tris} tris dims {dims} qa {q.get('fails')}")
    return rep


def compare_candidates(aid, glbs, log=print):
    """Run produce_lp on several reconstructions of one asset (tags cand1..n), keep their review
    renders in the look cache, delete their exports, and return [(glb, iou, tris, qa)]. The final pick
    is made by eye from the renders (R-16), then produced again with tag="ai"."""
    import glob as _g
    res = []
    for i, g in enumerate(glbs, 1):
        L = []
        r = produce_lp(aid, g, tag=f"cand{i}", log=L.append, sweep=True, match=True)
        res.append((os.path.basename(g), round((r.get("fit") or {}).get("iou", 0), 3), r["tris"], r["meshqa_fails"]))
        for f in _g.glob(os.path.join(ART, "buildings", aid.lower(), "blender", f"{aid.lower()}_cand{i}*")) + \
                [os.path.join(WEB, "models", aid.lower(), f"cand{i}.glb")]:
            if os.path.exists(f):
                os.remove(f)
    for x in res:
        log(x)
    return res
