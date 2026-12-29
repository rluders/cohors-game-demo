"""Clean ground pad and thin parts that image-to-3D loses (masts) on a fitted low-poly model.

    flatpak run --filesystem=$PWD org.blender.Blender -b --python art-production/blender/addparts.py -- \
        --asset H-DOM-BLD-01

Reads art-production/<category>/<id>/blender/<id>_lowpoly.glb (as written by lowpoly.py), adds the
primitives listed in PARTS for that asset, joins them into the model and overwrites the GLB and its
preview PNG. Idempotent: the model carries an "addparts" marker and is skipped if already done.

Every building gets a clean pad: the reconstructed pad (bumpy, ragged edges, partial, water) is cut
away below the pad level found on the mesh (or `cut` in PARTS) and replaced by one tiled slab of
exactly the footprint, 1 m tiles, faction-coloured, 5 cm thick (the model is lowered onto it). A model
without a pad is raised onto it. A mast continues the stub nearest to `near` (x, y in metres, origin at the footprint centre,
front = -Y) up to `top` metres above the ground. Check the result against the asset's ort01 sheet.
"""
import sys
from pathlib import Path

import bmesh
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lowpoly as lp  # noqa: E402

PARTS = {
    "H-DOM-BLD-01": {"mast": {"near": (0.6, 1.1), "top": 5.6}},
    "H-DOM-BLD-05": {"mast": {"near": (-2.0, 2.0), "top": 4.4}},
    "H-DOM-BLD-06": {"mast": {"near": (-1.5, 1.4), "top": 4.2}, "harbor": True},
    "O-CLN-BLD-06": {"harbor": True},
}


def material(name, color, metallic=0.0, rough=0.6, emit=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Metallic"].default_value = metallic
    b.inputs["Roughness"].default_value = rough
    if emit:
        b.inputs["Emission Color"].default_value = (*color, 1)
        b.inputs["Emission Strength"].default_value = emit
    return m


PAD_TINT = {"H": (1.0, 1.0, 1.05), "O": (1.12, 1.0, 0.86)}  # cold grey concrete / warm worn stone


def tile_material(cells_x, cells_y, tint=(1.0, 1.0, 1.05)):
    """Grey 1 m tiles with dark joints, like the pads in the concept sheets."""
    px = 32
    w, h = cells_x * px, cells_y * px
    img = bpy.data.images.new("pad_tiles", w, h)
    pix = []
    for y in range(h):
        for x in range(w):
            joint = x % px in (0, 1) or y % px in (0, 1)
            edge = x < 3 or y < 3 or x >= w - 3 or y >= h - 3
            v = 0.11 if joint else (0.15 if edge else 0.28 + 0.025 * (((x // px) + (y // px)) % 2))
            pix += [v * tint[0], v * tint[1], v * tint[2], 1.0]
    img.pixels = pix
    img.pack()
    m = material("pad", (0.2, 0.2, 0.21), rough=0.85)
    nt = m.node_tree
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    nt.links.new(tex.outputs["Color"], nt.nodes["Principled BSDF"].inputs["Base Color"])
    return m


def box(name, size, loc, mat):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.name = name
    o.scale = size
    bpy.ops.object.transform_apply(scale=True)
    o.data.materials.append(mat)
    return o


def mast(model, near, top, steel, glow):
    """Tapered four-post lattice mast with ring braces and a lit tip, continuing the stub."""
    vs = [model.matrix_world @ v.co for v in model.data.vertices]
    local = [v for v in vs if (v.x - near[0]) ** 2 + (v.y - near[1]) ** 2 < 0.6 ** 2]
    zmax = max(v.z for v in local)
    tip = [v for v in local if v.z > zmax - 0.4]
    cx = sum(v.x for v in tip) / len(tip)
    cy = sum(v.y for v in tip) / len(tip)
    z0 = zmax - 0.3  # overlap the stub
    hgt = top - z0
    parts = []
    r0, r1 = 0.16, 0.06
    for sx, sy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
        bpy.ops.mesh.primitive_cylinder_add(vertices=4, radius=0.03, depth=hgt,
                                            location=(cx, cy, z0 + hgt / 2))
        p = bpy.context.object
        # lean each post from the wide base to the narrow top
        for v in p.data.vertices:
            t = (v.co.z + hgt / 2) / hgt
            r = r0 + (r1 - r0) * t
            v.co.x += sx * r
            v.co.y += sy * r
        p.data.materials.append(steel)
        parts.append(p)
    for i in range(1, 5):
        t = i / 5
        r = (r0 + (r1 - r0) * t) * 2 + 0.06
        parts.append(box("brace", (r, r, 0.035), (cx, cy, z0 + hgt * t), steel))
    bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=0.015, depth=0.5, location=(cx, cy, top + 0.25))
    rod = bpy.context.object
    rod.data.materials.append(steel)
    parts.append(rod)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=8, ring_count=6, radius=0.07, location=(cx, cy, top + 0.52))
    lamp = bpy.context.object
    lamp.data.materials.append(glow)
    parts.append(lamp)
    print(f"  mast at ({cx:.2f}, {cy:.2f}) from {z0:.2f} m to {top + 0.59:.2f} m")
    return parts


CELL = 0.25      # pad grid resolution (m)
PAD_T = 0.05     # slab thickness: the model is lowered so the pad stays a thin plate
OVERLAP = 0.005  # slab top below the cut: closes the seam without hiding details


def base_color_sampler(model):
    """Return f(face) -> (r, g, b) from the base-colour texture at the face's UV centre."""
    import numpy as np
    uv = model.data.uv_layers.active
    imgs = {}
    for i, m in enumerate(model.data.materials):
        if not m or not m.use_nodes:
            continue
        for n in m.node_tree.nodes:
            if n.type == "TEX_IMAGE" and n.image and any(l.to_socket.name == "Base Color" for l in n.outputs[0].links):
                im = n.image
                imgs[i] = (np.array(im.pixels[:], dtype=np.float32).reshape(im.size[1], im.size[0], 4), im.size)
    def sample(p):
        if p.material_index not in imgs or not uv:
            return None
        px, (w, h) = imgs[p.material_index]
        u = sum(uv.data[li].uv[0] for li in p.loop_indices) / p.loop_total
        v = sum(uv.data[li].uv[1] for li in p.loop_indices) / p.loop_total
        x, y = int((u % 1) * (w - 1)), int((v % 1) * (h - 1))
        return px[y, x, :3]
    return sample


def water_cells(model, fp):
    """Grid cells whose low, up-facing surface is water-coloured (blue/teal, brighter in B than R)."""
    sample = base_color_sampler(model)
    w, d = fp
    votes = {}
    for p in model.data.polygons:
        c = p.center
        if p.normal.z < 0.8 or c.z > 0.35:
            continue
        col = sample(p)
        if col is None:
            continue
        r, g, b = col
        key = (int((c.x + w / 2) // CELL), int((c.y + d / 2) // CELL))
        wet = b > r + 0.06 and b >= g - 0.02
        a, t = votes.get(key, (0.0, 0.0))
        votes[key] = (a + p.area * wet, t + p.area)
    return {k for k, (a, t) in votes.items() if t and a / t > 0.5}


def pad_level(model, fp, keep):
    """Dominant up-facing level of the reconstructed pad (outside `keep` cells), and its coverage."""
    w, d = fp
    bins = {}
    for p in model.data.polygons:
        c = p.center
        if p.normal.z > 0.9 and c.z < 0.3 and (int((c.x + w / 2) // CELL), int((c.y + d / 2) // CELL)) not in keep:
            k = round(c.z / 0.03) * 0.03
            bins[k] = bins.get(k, 0) + p.area
    bins = {k: a for k, a in bins.items() if k > 0.02}
    if not bins:
        return 0.0, 0.0
    level = max(bins, key=bins.get)
    return level, sum(bins.values()) / (w * d)


def slab_mesh(fp, cells, top_z, mat, uv_name="UVMap"):
    """Tiled slab covering `cells` (grid indices), top at top_z, sides only on open edges."""
    w, d = fp
    nx, ny = int(round(w / CELL)), int(round(d / CELL))
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new(uv_name)
    verts = {}

    def vert(i, j, z):
        k = (i, j, z)
        if k not in verts:
            verts[k] = bm.verts.new((i * CELL - w / 2, j * CELL - d / 2, z))
        return verts[k]

    def face(vs):
        f = bm.faces.new(vs)
        for l in f.loops:
            l[uvl].uv = (l.vert.co.x / w + 0.5, l.vert.co.y / d + 0.5)
        return f

    for (i, j) in cells:
        face([vert(i, j, top_z), vert(i + 1, j, top_z), vert(i + 1, j + 1, top_z), vert(i, j + 1, top_z)])
        for (di, dj), (a, b) in (((0, -1), ((i, j), (i + 1, j))), ((1, 0), ((i + 1, j), (i + 1, j + 1))),
                                 ((0, 1), ((i + 1, j + 1), (i, j + 1))), ((-1, 0), ((i, j + 1), (i, j)))):
            if (i + di, j + dj) not in cells:
                face([vert(*a, top_z), vert(*a, 0.0), vert(*b, 0.0), vert(*b, top_z)][::-1])
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.dissolve_limit(bm, angle_limit=0.001, verts=bm.verts, edges=bm.edges)  # merge coplanar cells
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("pad")
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new("pad", me)
    bpy.context.scene.collection.objects.link(o)
    me.materials.append(mat)
    return o


def pad(fp, model, faction, spec):
    """Replace the reconstructed pad with a clean tiled slab; harbours keep their water and slipways."""
    w, d = fp
    nx, ny = int(round(w / CELL)), int(round(d / CELL))
    allc = {(i, j) for i in range(nx) for j in range(ny)}
    wet = set()
    if spec.get("harbor"):
        wet = water_cells(model, fp)
        # grow by one cell so the slab stops short of the quay edge instead of covering it
        wet |= {(i + di, j + dj) for i, j in wet for di in (-1, 0, 1) for dj in (-1, 0, 1)} & allc
        # open water continues through empty cells (no model geometry) out to the footprint edge
        full = {(int((v.co.x + w / 2) // CELL), int((v.co.y + d / 2) // CELL)) for v in model.data.vertices
                if v.co.z > 0.05}
        todo = list(wet)
        while todo:
            i, j = todo.pop()
            for n in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
                if n in allc and n not in wet and n not in full:
                    wet.add(n)
                    todo.append(n)
    land = allc - wet
    level, cover = pad_level(model, fp, wet)
    lift = 0.0
    if spec.get("cut") is not None:
        cut = spec["cut"]
    elif cover > 0.05:
        cut = level + 0.015
    else:
        cut = 0.0
    if cut > 0:
        bm = bmesh.new()
        bm.from_mesh(model.data)
        gone = [f for f in bm.faces if max(v.co.z for v in f.verts) < cut
                and (int((f.calc_center_median().x + w / 2) // CELL),
                     int((f.calc_center_median().y + d / 2) // CELL)) in land]
        bmesh.ops.delete(bm, geom=gone, context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        bm.to_mesh(model.data)
        bm.free()
        top_z = cut - OVERLAP
        print(f"  old pad cut below {cut:.3f} m on land ({len(gone)} faces, pad level {level:.2f}, "
              f"coverage {cover:.0%})")
    else:
        land_min = min((v.co.z for v in model.data.vertices
                        if (int((v.co.x + w / 2) // CELL), int((v.co.y + d / 2) // CELL)) in land), default=0.0)
        if land_min < 0.02:
            lift = PAD_T
            for v in model.data.vertices:
                v.co.z += lift
            top_z = lift
            print(f"  no pad found (coverage {cover:.0%}); model raised {lift} m")
        else:
            top_z = land_min + OVERLAP * 2  # model stands on its own base: slab just supports it
            print(f"  no pad found; slab under the model base at {top_z:.3f} m")
    if top_z > PAD_T:  # thin pad: sink the model instead of building a thick plinth
        drop = top_z - PAD_T
        for v in model.data.vertices:
            v.co.z -= drop
        lift -= drop
        top_z = PAD_T
        if not spec.get("harbor"):  # clip what went under ground; harbours keep quay walls into the water
            bm = bmesh.new()
            bm.from_mesh(model.data)
            bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, 0, 0),
                                   plane_no=(0, 0, 1), clear_inner=True)
            bm.to_mesh(model.data)
            bm.free()
        print(f"  model lowered {drop:.3f} m so the pad is {PAD_T} m thick")
    if wet:
        print(f"  harbour: {len(wet)} of {len(allc)} cells left open (water and slipway kept)")
    mat = tile_material(int(round(w)), int(round(d)), PAD_TINT.get(faction, PAD_TINT["H"]))
    slab = slab_mesh(fp, land, top_z, mat, model.data.uv_layers.active.name)
    print(f"  pad {w:g} x {d:g} m, top {top_z:.3f} m")
    return [slab], lift


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    aid = argv[argv.index("--asset") + 1].upper()
    spec = PARTS.get(aid, {})
    building = "-BLD-" in aid
    if not spec and not building:
        print(f"ADDPARTS {aid} nothing to add")
        return
    stem = lp.out_dir(aid) / f"{aid.lower()}_lowpoly"
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(stem.with_suffix(".glb")))
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if any(o.get("addparts") for o in meshes):
        print(f"ADDPARTS {aid} already applied; skipped")
        return
    model = lp.join_meshes(meshes, aid) if len(meshes) > 1 else meshes[0]
    bpy.ops.object.select_all(action="DESELECT")
    model.select_set(True)
    bpy.context.view_layer.objects.active = model
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    steel = material("mast_steel", (0.09, 0.09, 0.1), metallic=0.8, rough=0.4)
    glow = material("mast_light", (0.25, 0.85, 1.0), emit=4.0)
    fp = lp.footprint(aid)
    parts, lift = [], 0.0
    if building and fp:
        slab, lift = pad(fp, model, aid[0], spec)
        parts += slab
    if spec.get("mast"):
        m = spec["mast"]
        parts += mast(model, m["near"], m["top"] + lift, steel, glow)
    bpy.ops.object.select_all(action="DESELECT")
    for p in parts:
        p.select_set(True)
    model.select_set(True)
    bpy.context.view_layer.objects.active = model
    bpy.ops.object.join()
    model["addparts"] = ",".join(["pad"] * building + [k for k in spec if k in ("mast",)])
    lp.preview(model, stem.with_suffix(".png"), max(fp) if fp else 4)
    bpy.ops.object.select_all(action="DESELECT")
    model.select_set(True)
    stem.with_suffix(".prerepair.glb").unlink(missing_ok=True)  # stale once the model changes
    bpy.ops.export_scene.gltf(filepath=str(stem.with_suffix(".glb")), export_format="GLB", use_selection=True,
                              export_yup=True, export_extras=True, export_image_format="JPEG",
                              export_jpeg_quality=88)
    zmax = max((model.matrix_world @ v.co).z for v in model.data.vertices)
    print(f"ADDPARTS {aid} tris={lp.tri_count(model)} height={zmax:.2f}m -> {stem.relative_to(lp.REPO)}.glb")


if __name__ == "__main__":
    main()
