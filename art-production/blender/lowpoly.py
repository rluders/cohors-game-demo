"""Turn a dense image-to-3D mesh into a game-ready low-poly asset with baked textures.

    flatpak run --filesystem=$PWD org.blender.Blender -b --python art-production/blender/lowpoly.py -- \
        --asset H-DOM-BLD-01 --input path/to/trellis_output.glb [--tris 6000] [--tex 2048] [--height 6.5]

Steps: import the high-poly GLB -> clean (merge by distance, drop loose bits) -> orient/scale so
its ground footprint matches the brief (buildings: footprint from the stat baseline, 1 unit =
1 m; others: --height in metres) -> origin at footprint centre on the ground -> decimated copy
at the triangle budget -> Smart UV -> Cycles bake of base colour and tangent-space normal from
high to low -> export <id>_lowpoly.glb (+ .blend, preview PNG) next to the blockout in
art-production/<category>/<asset-id>/blender/.

Preferred path: ComfyUI already decimates and bakes (image_to_3d.py --faces); then this script
runs in fit-only mode (automatic when the input is within the budget): fit, orient, export.
Default triangle budgets (provisional, see website Reference Set page): 5x5 building 8,000;
6x6 10,000; 7x7 12,000; 8x8 15,000; infantry 6,000; large unit/vehicle 10,000.
"""
import argparse
import math
import re
import sys
from pathlib import Path

import bpy
import bmesh

REPO = Path(__file__).resolve().parents[2]
ART = REPO / "art-production"
STATS = REPO / "website/content/game-design/buildings/building-stat-baseline.mdx"
BUILDING_NAMES = {
    "H-DOM-BLD-01": "Command Center", "H-DOM-BLD-02": "Barracks", "H-DOM-BLD-03": "Farm",
    "H-DOM-BLD-04": "Depot", "H-DOM-BLD-05": "Armored Hangar", "H-DOM-BLD-06": "Coastal Shipyard",
    "O-CLN-BLD-01": "War Hall", "O-CLN-BLD-02": "War Forge", "O-CLN-BLD-03": "War Engine Foundry",
    "O-CLN-BLD-04": "Warehouse", "O-CLN-BLD-05": "Sky Roost", "O-CLN-BLD-06": "Tide Forge",
}
TRI_BUDGET = {25: 8000, 36: 10000, 42: 12000, 49: 12000, 64: 15000}


def footprint(aid):
    name = BUILDING_NAMES.get(aid)
    if not name:
        return None
    # any table row naming the building (or its asset ID); the footprint is the first "N×M" cell
    for line in STATS.read_text().splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("|") and (cells[0].lower() == name.lower() or aid in cells):
            for c in cells:
                m = re.fullmatch(r"(\d+)\s*[×x]\s*(\d+)", c)
                if m:
                    return int(m.group(1)), int(m.group(2))
    return None


def out_dir(aid):
    cat = "buildings" if "-BLD-" in aid else ("characters" if aid.split("-")[-1] in ("01", "02", "03") else "vehicles")
    return ART / cat / aid.lower() / "blender"


def join_meshes(objs, name):
    meshes = [o for o in objs if o.type == "MESH"]
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    o = bpy.context.active_object
    o.name = name
    bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return o


def clean(o):
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    # drop small floating islands (< 0.5% of faces)
    islands, seen = [], set()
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
    limit = max(8, int(0.005 * len(bm.faces)))
    kill = [f for isl in islands if len(isl) < limit for f in isl]
    bmesh.ops.delete(bm, geom=kill, context="FACES")
    bm.to_mesh(o.data)
    bm.free()


def fit(o, fp, height, length=None):
    """Scale uniformly so the XY bounds match the footprint (or Z matches height); origin to base centre."""
    vs = [o.matrix_world @ v.co for v in o.data.vertices]
    xs, ys, zs = [v.x for v in vs], [v.y for v in vs], [v.z for v in vs]
    sx, sy, sz = max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs)
    if fp:
        w, d = fp
        s = min(w / sx, d / sy)  # fit inside the pad
    elif length:
        s = length / max(sx, sy)  # vehicles: longest horizontal side = brief length
    else:
        s = height / sz
    cx, cy, z0 = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2, min(zs)
    for v in o.data.vertices:
        p = o.matrix_world @ v.co
        v.co = ((p.x - cx) * s, (p.y - cy) * s, (p.z - z0) * s)
    o.matrix_world.identity()
    return s, sz * s


def tri_count(o):
    return sum(len(p.vertices) - 2 for p in o.data.polygons)


def decimate(o, tris):
    """Collapse-decimate in passes until within 5% of the budget (seams/boundaries resist one pass)."""
    bpy.context.view_layer.objects.active = o
    for _ in range(6):
        n = tri_count(o)
        if n <= tris * 1.05:
            break
        mod = o.modifiers.new("decimate", "DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = max(0.05, tris / n)
        mod.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier="decimate")


def bake(high, low, tex, stem):
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.cycles.device = "CPU"
    s.cycles.samples = 16
    s.render.bake.use_selected_to_active = True
    dims = low.dimensions
    s.render.bake.cage_extrusion = max(dims) * 0.02
    s.render.bake.max_ray_distance = max(dims) * 0.05
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = low
    low.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.004)
    bpy.ops.object.mode_set(mode="OBJECT")

    mat = bpy.data.materials.new(f"{low.name}_baked")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    imgs = {}
    for kind, cs in (("basecolor", "sRGB"), ("normal", "Non-Color")):
        img = bpy.data.images.new(f"{low.name}_{kind}", tex, tex)
        img.colorspace_settings.name = cs
        node = nt.nodes.new("ShaderNodeTexImage")
        node.image = img
        imgs[kind] = (img, node)
    low.data.materials.clear()
    low.data.materials.append(mat)

    def run(kind, bake_type, **kw):
        img, node = imgs[kind]
        for n in nt.nodes:
            n.select = False
        node.select = True
        nt.nodes.active = node
        high.select_set(True)
        low.select_set(True)
        bpy.context.view_layer.objects.active = low
        bpy.ops.object.bake(type=bake_type, **kw)
        path = stem.parent / f"{stem.name}_{kind}.png"
        img.filepath_raw = str(path)
        img.file_format = "PNG"
        img.save()
        return path

    run("basecolor", "DIFFUSE", pass_filter={"COLOR"})
    run("normal", "NORMAL", normal_space="TANGENT")
    nt.links.new(imgs["basecolor"][1].outputs["Color"], bsdf.inputs["Base Color"])
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(imgs["normal"][1].outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Roughness"].default_value = 0.7
    for img, _ in imgs.values():
        img.pack()
    for n in nt.nodes:
        n.select = False
    nt.nodes.active = imgs["basecolor"][1]


def preview(low, path, size):
    s = bpy.context.scene
    s.render.engine = "BLENDER_WORKBENCH"
    s.display.shading.light = "STUDIO"
    s.display.shading.color_type = "TEXTURE"
    s.display.shading.show_cavity = True
    s.render.resolution_x, s.render.resolution_y = 1200, 900
    s.world = s.world or bpy.data.worlds.new("world")
    s.world.color = (0.08, 0.09, 0.11)
    cam = bpy.data.objects.new("preview_camera", bpy.data.cameras.new("cam"))
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = size * 1.9 + (2 if size > 3 else 0.4)  # units: tighter frame
    s.collection.objects.link(cam)
    t = bpy.data.objects.new("preview_target", None)
    t.location = (0, 0, low.dimensions.z * 0.35)
    s.collection.objects.link(t)
    cam.location = (24, -24, 24)
    c = cam.constraints.new("TRACK_TO")
    c.target, c.track_axis, c.up_axis = t, "TRACK_NEGATIVE_Z", "UP_Y"
    s.camera = cam
    s.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def export(obj, stem):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.export_scene.gltf(filepath=str(stem.with_suffix(".glb")), export_format="GLB", use_selection=True,
                              export_yup=True, export_image_format="JPEG", export_jpeg_quality=88)


def fit_only(aid, obj, fp, a):
    """Scale/orient an already game-ready textured mesh; keep its materials."""
    scale, height = fit(obj, fp, a.height, a.length)
    obj.name = aid
    obj.data.name = aid
    obj["footprint"] = f"{fp[0]}x{fp[1]}" if fp else "n/a"
    obj["scale"] = "1 unit = 1 m; origin = footprint centre at ground; -Y front"
    obj["source"] = Path(a.input).name
    obj["status"] = "candidate (review)"
    out = out_dir(aid)
    out.mkdir(parents=True, exist_ok=True)
    stem = out / f"{aid.lower()}_lowpoly"
    for f in out.glob(f"{aid.lower()}_lowpoly_*.png"):  # stale maps from the bake path
        f.unlink()
    export(obj, stem)
    preview(obj, stem.with_suffix(".png"), max(fp) if fp else height)
    # no .blend here: the GLB is the editable source (a .blend would repack the textures, ~30 MB)
    stem.with_suffix(".blend").unlink(missing_ok=True)
    print(f"LOWPOLY {aid} tris={tri_count(obj)} height={height:.2f}m scale={scale:.3f} fit-only "
          f"glb={stem.with_suffix('.glb').stat().st_size / 1e6:.1f}MB -> {stem.relative_to(REPO)}")


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--asset", required=True)
    ap.add_argument("--input", required=True)
    ap.add_argument("--tris", type=int)
    ap.add_argument("--tex", type=int, default=2048)
    ap.add_argument("--height", type=float, default=2.0, help="target height in m for non-buildings")
    ap.add_argument("--length", type=float, help="target length in m (longest horizontal side) for vehicles; overrides --height")
    ap.add_argument("--rotate", type=float, default=0.0, help="extra Z rotation (deg) so the entrance faces -Y")
    ap.add_argument("--fit-only", action="store_true",
                    help="input is already low-poly and textured (ComfyUI --faces): only fit, orient, export")
    a = ap.parse_args(argv)
    aid = a.asset.upper()

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a.input)
    high = join_meshes(list(bpy.context.scene.objects), f"{aid}_high")
    if a.rotate:
        high.rotation_euler.z = math.radians(a.rotate)
        bpy.ops.object.transform_apply(rotation=True)
    fp = footprint(aid)
    tris = a.tris or (TRI_BUDGET.get(fp[0] * fp[1], 5000) if fp else 3000)
    if a.fit_only or tri_count(high) <= tris * 1.3:
        return fit_only(aid, high, fp, a)
    clean(high)
    scale, height = fit(high, fp, a.height)

    bpy.ops.object.select_all(action="DESELECT")
    high.select_set(True)
    bpy.context.view_layer.objects.active = high
    bpy.ops.object.duplicate()
    low = bpy.context.active_object
    low.name = aid
    decimate(low, tris)
    out = out_dir(aid)
    out.mkdir(parents=True, exist_ok=True)
    stem = out / f"{aid.lower()}_lowpoly"
    bake(high, low, a.tex, stem)

    low["footprint"] = f"{fp[0]}x{fp[1]}" if fp else "n/a"
    low["scale"] = "1 unit = 1 m; origin = footprint centre at ground; -Y front"
    low["source_highpoly"] = Path(a.input).name
    low["status"] = "candidate (review)"
    export(low, stem)
    high.hide_render = True
    preview(low, stem.with_suffix(".png"), max(fp) if fp else height)
    # keep the .blend small: the dense source stays in its own GLB
    bpy.data.objects.remove(high, do_unlink=True)
    bpy.ops.outliner.orphans_purge(do_recursive=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(stem.with_suffix(".blend")))
    print(f"LOWPOLY {aid} tris={tri_count(low)} height={height:.2f}m scale={scale:.3f} -> {stem.relative_to(REPO)}")


if __name__ == "__main__":
    main()
