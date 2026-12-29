"""AI-first asset pipeline, Blender side (run inside Blender, through the MCP or `blender -b --python`).

ComfyUI (TRELLIS.2, native nodes, ROCm) makes a DENSE textured mesh from the hero image; nothing is
decimated there. This module turns it into a game asset:

  1. import_dense   join + apply transforms, one object
  2. align          yaw quadrant, then yaw/scale/xy/z-scale fitted to the hero silhouette in the solved
                    hero camera (camsolve json + hero mask from camsolve)
  3. replace_pad    cut the AI pad slab off, add a clean bevelled pad with the right footprint
  4. lowpoly        voxel remesh (watertight, no inverted or loose parts) + quadric collapse to a face
                    target; flat/angle shading
  5. bake           smart-UV the low-poly, bake base colour and tangent normals from the dense mesh
                    (Cycles, selected-to-active, cage extrusion), principled material, GLB export

Every stage is measurable: align() returns the silhouette IoU, meshqa.check() judges the low-poly.
"""
import math
import os

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

G = 0.05  # pad top (same as the kit)


def _sel(objs, active=None):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = active or objs[0]


def import_dense(path, name):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in new if o.type == "MESH"]
    for o in new:
        if o.type != "MESH":
            continue
    _sel(meshes)
    if len(meshes) > 1:
        bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.parent = None
    _sel([o])
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for e in new:
        if e is not o and e.name in bpy.data.objects:
            bpy.data.objects.remove(e)
    o.name = name
    return o


def normalize(o, footprint, pad_t=0.16):
    """Centre XY on the bbox, scale so the larger XY side = footprint, put the bottom at the pad bottom."""
    co = np.zeros(len(o.data.vertices) * 3)
    o.data.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    lo, hi = co.min(0), co.max(0)
    s = footprint / max(hi[0] - lo[0], hi[1] - lo[1])
    c = (lo + hi) / 2
    co = (co - [c[0], c[1], lo[2]]) * s + [0, 0, G - pad_t]
    o.data.vertices.foreach_set("co", co.ravel())
    o.data.update()
    return s


def align(o, cam_json, mask_npy, iters=120, z_offset=0.05, log=print):
    """Fit object transform (yaw, uniform scale about the pad centre, x, y, z-scale) to the hero mask."""
    import camsolve
    import herofit

    camsolve.apply_camera(cam_json, z_offset=z_offset)
    herofit.setup(mask_npy, 0.5)

    def put(p):
        yaw, s, x, y, zs = p
        o.rotation_euler = (0, 0, math.radians(yaw))
        o.scale = (s, s, s * zs)
        o.location = (x, y, (G - 0.16) * (1 - s * zs))  # keep the pad bottom fixed

    def cost(p):
        put(p)
        return -herofit.iou(herofit.silhouette(0.5))

    best = None
    for yaw in (0, 90, 180, 270):
        v = cost([yaw, 1, 0, 0, 1])
        log(f"  yaw {yaw}: iou {-v:.4f}")
        if best is None or v < best[1]:
            best = (yaw, v)
    x, f = herofit.nelder_mead(cost, [best[0], 1, 0, 0, 1], [4, 0.04, 0.1, 0.1, 0.06], iters=iters, tol=1e-6)
    put(x)
    _sel([o])
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    log(f"align: iou {-f:.4f} yaw {x[0]:.1f} scale {x[1]:.3f} xy ({x[2]:.2f},{x[3]:.2f}) zs {x[4]:.3f}")
    return {"iou": -f, "yaw": x[0], "scale": x[1], "x": x[2], "y": x[3], "zs": x[4]}


def replace_pad(o, footprint, pad_t=0.16, cut=None, depth=None, mat_color=(0.13, 0.13, 0.135)):
    """Cut everything below `cut` (default: pad top + 2 cm) and add a clean pad slab. Returns the pad."""
    import bmesh

    cut = G + 0.02 if cut is None else cut
    bm = bmesh.new()
    bm.from_mesh(o.data)
    geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
    r = bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(0, 0, cut), plane_no=(0, 0, 1), clear_inner=True)
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()
    fy = depth or footprint
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, G - pad_t / 2))
    pad = bpy.context.active_object
    pad.scale = (footprint, fy, pad_t)
    bpy.ops.object.transform_apply(scale=True)
    bev = pad.modifiers.new("bevel", "BEVEL")
    bev.width, bev.segments = 0.02, 1
    bpy.ops.object.modifier_apply(modifier="bevel")
    m = bpy.data.materials.get("ai_pad") or bpy.data.materials.new("ai_pad")
    m.use_nodes = True
    bsdf = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*mat_color, 1)
    bsdf.inputs["Roughness"].default_value = 0.85
    pad.data.materials.clear()
    pad.data.materials.append(m)
    pad.name = o.name + "_pad"
    return pad


def lowpoly(src, faces=20000, voxel=None, name=None, angle=35):
    """Watertight low-poly copy of src: voxel remesh then quadric collapse to ~faces."""
    low = src.copy()
    low.data = src.data.copy()
    low.name = name or src.name + "_low"
    bpy.context.collection.objects.link(low)
    low.data.materials.clear()
    _sel([low])
    dims = low.dimensions
    voxel = voxel or max(dims) / 520
    m = low.modifiers.new("remesh", "REMESH")
    m.mode, m.voxel_size, m.use_remove_disconnected = "VOXEL", voxel, False
    m.adaptivity = 0.0
    bpy.ops.object.modifier_apply(modifier="remesh")
    n = len(low.data.polygons)
    d = low.modifiers.new("decimate", "DECIMATE")
    # remesh gives quads; the collapse output is triangles, so the ratio counts 2 tris per quad
    d.decimate_type, d.ratio, d.use_collapse_triangulate = "COLLAPSE", min(1.0, faces / max(2 * n, 1)), True
    bpy.ops.object.modifier_apply(modifier="decimate")
    # drop specks the remesh may leave (islands under 0.2 % of faces)
    import bmesh

    bm = bmesh.new()
    bm.from_mesh(low.data)
    seen, small, islands = set(), [], []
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
        # specks: tiny islands that float (anything touching the pad top is a real prop: keep it)
        zmin = min(v.co.z for g in isl for v in g.verts)
        if len(isl) < 0.0005 * len(bm.faces) and zmin > G + 0.08:
            small += isl
            continue
        islands.append(isl)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    # closed shells whose normals point inward after recalc are cavities inside thick walls
    for isl in islands:
        vol = sum(f.verts[0].co.dot(f.verts[1].co.cross(f.verts[2].co)) for f in isl if len(f.verts) >= 3) / 6
        if vol < 0:
            small += isl
    bmesh.ops.delete(bm, geom=list(set(small)), context="FACES")
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-5)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges[:], dist=1e-5)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_area() < 1e-9], context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
    _drop_cavities(bm)
    bm.to_mesh(low.data)
    bm.free()
    low.data.update()
    for p in low.data.polygons:
        p.use_smooth = True
    try:
        bpy.ops.object.shade_auto_smooth(angle=math.radians(angle))
    except Exception:
        pass
    return low


def _drop_cavities(bm):
    """Delete closed shells with negative volume (cavities inside thick walls; never visible)."""
    bm.faces.ensure_lookup_table()
    seen, kill = set(), []
    for f0 in bm.faces:
        if f0.index in seen:
            continue
        stack, shell = [f0], []
        seen.add(f0.index)
        while stack:
            f = stack.pop()
            shell.append(f)
            for e in f.edges:
                for g in e.link_faces:
                    if g.index not in seen:
                        seen.add(g.index)
                        stack.append(g)
        edges = {e for f in shell for e in f.edges}
        if all(len(e.link_faces) == 2 for e in edges):
            if sum(f.calc_center_median().dot(f.normal) * f.calc_area() for f in shell) / 3 < -1e-9:
                kill += shell
    if kill:
        bmesh.ops.delete(bm, geom=kill, context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    return len(kill)


def _new_image(name, size, non_color=False):
    im = bpy.data.images.get(name)
    if im:
        bpy.data.images.remove(im)
    im = bpy.data.images.new(name, size, size, alpha=False, float_buffer=False)
    if non_color:
        im.colorspace_settings.name = "Non-Color"
    return im


def bake(src, low, size=2048, extrusion=None, margin=8, samples=16, pad=None):
    """UV-unwrap low, bake base colour + normals from src. Returns (base_img, normal_img)."""
    sc = bpy.context.scene
    _sel([low])
    for uv in list(low.data.uv_layers):
        low.data.uv_layers.remove(uv)
    low.data.uv_layers.new(name="UVMap")
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.003, area_weight=0.0)
    try:
        bpy.ops.uv.pack_islands(margin=0.003, rotate=True)
    except Exception:
        pass
    bpy.ops.object.mode_set(mode="OBJECT")
    base = _new_image(low.name + "_base", size)
    nrm = _new_image(low.name + "_normal", size, non_color=True)
    mat = bpy.data.materials.new(low.name + "_mat")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    tb = nt.nodes.new("ShaderNodeTexImage")
    tb.image = base
    tn = nt.nodes.new("ShaderNodeTexImage")
    tn.image = nrm
    nm = nt.nodes.new("ShaderNodeNormalMap")
    low.data.materials.clear()
    low.data.materials.append(mat)

    keep = sc.render.engine
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"  # flatpak Blender sees no HIP device on this machine; use the GPU only if found
    try:
        pr = bpy.context.preferences.addons["cycles"].preferences
        pr.compute_device_type = "HIP"
        pr.get_devices()
        if any(d.type == "HIP" for d in pr.devices):
            for d in pr.devices:
                d.use = d.type == "HIP"
            sc.cycles.device = "GPU"
        else:
            pr.compute_device_type = "NONE"
    except Exception:
        pass
    sc.cycles.samples = samples
    bk = sc.render.bake
    bk.use_selected_to_active = True
    bk.cage_extrusion = extrusion if extrusion is not None else max(low.dimensions) * 0.01
    bk.max_ray_distance = bk.cage_extrusion * 4
    bk.margin = margin
    _sel([src, low], active=low)
    for img, kind in ((base, "DIFFUSE"), (nrm, "NORMAL")):
        nt.nodes.active = tb if img is base else tn
        if kind == "DIFFUSE":
            bk.use_pass_direct = bk.use_pass_indirect = False
            bk.use_pass_color = True
        bpy.ops.object.bake(type=kind)
    sc.render.engine = keep
    nt.links.new(tb.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Roughness"].default_value = 0.75
    return base, nrm


def save_and_export(low, pad, out_dir, stem):
    os.makedirs(out_dir, exist_ok=True)
    mat = low.data.materials[0]
    for n in mat.node_tree.nodes:
        if n.type == "TEX_IMAGE":
            kind = "normal" if n.image.name.endswith("_normal") else "base"
            p = os.path.join(out_dir, f"{stem}_{kind}.png")
            n.image.filepath_raw = p
            n.image.file_format = "PNG"
            n.image.save()
            if n.image.packed_file:
                n.image.unpack(method="REMOVE")
            n.image.pack()
    objs = [low] + ([pad] if pad else [])
    _sel(objs, active=low)
    if pad:
        bpy.ops.object.join()
    glb = os.path.join(out_dir, f"{stem}.glb")
    bpy.ops.export_scene.gltf(filepath=glb, export_format="GLB", use_selection=True, export_apply=True,
                              export_yup=True)
    return glb


def hero_over(low, base, cam_json, hero_png, mask_npy, size=2048, margin=8, delight=0.9, lo=0.38, hi=0.62,
              z_offset=0.05):
    """Blend the hero image over the baked base colour wherever the hero camera sees the low-poly
    (kit visibility bake x eroded hero mask). Hidden sides keep the TRELLIS texture."""
    import camsolve
    import kit

    sc = bpy.context.scene
    cam = camsolve.apply_camera(cam_json, z_offset=z_offset)
    bpy.context.view_layer.update()
    keep = sc.render.engine
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = 8
    sc.render.bake.use_selected_to_active = False
    _sel([low])
    mats = [s.material for s in low.material_slots]
    hero = kit.project_hero(low, cam, hero_png, mask_npy=mask_npy)
    low.data.uv_layers.active = low.data.uv_layers["UVMap"]
    for uv in low.data.uv_layers:
        uv.active_render = uv.name == "UVMap"
    kit._bake_visibility(low, mats, size, margin)
    kit._composite_hero(low, mats, base, hero, size, margin, delight, lo=lo, hi=hi)
    low.data.uv_layers.remove(low.data.uv_layers["proj"])
    for m in mats:  # drop the bake helper node
        n = m.node_tree.nodes.get("bk_img")
        if n:
            m.node_tree.nodes.remove(n)
    sc.render.engine = keep
