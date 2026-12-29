"""Review a game-ready low-poly GLB: mesh health, texture quality and budget checks.

    flatpak run --filesystem=$PWD org.blender.Blender -b --python art-production/blender/review.py -- \
        --asset H-DOM-BLD-02 [--glb path.glb] [--json out.json] [--sheet out.png]

Prints one `REVIEW <id> <score> <verdict> ...` line plus issues, writes a JSON report next to the GLB
(<id>_lowpoly.review.json) and, with --sheet, a contact sheet (four views + texture-sharpness close-up).

Checks (thresholds in LIMITS):
  open edges       boundary edges above the pad/ground (holes the camera can see)
  non-manifold     edges shared by more than two faces
  loose parts      disconnected islands smaller than 0.2% of the surface (floating bits, debris)
  degenerate       zero-area faces
  flipped          faces whose winding disagrees with their neighbours
  triangles        against the category budget
  height           against the 0.8 x longest-side building rule
  texel density    texture pixels per metre of surface (blur at gameplay zoom)
  UV usage         share of the texture actually covered by UV islands
  sharpness        mean Laplacian magnitude of the base-colour texture (blurry bakes score low)
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lowpoly as lp  # noqa: E402

BUDGET = {"buildings": 12500, "characters": 6200, "vehicles": 10500}
LIMITS = {
    "open_edges": 40,          # visible boundary edges
    "nonmanifold": 20,
    "loose_parts": 3,
    "degenerate": 50,
    "flipped_pct": 1.0,
    "texel_density": {"buildings": 110, "characters": 600, "vehicles": 300},  # px per metre
    "uv_usage": 0.45,
    "sharpness": 0.018,
}


def args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = {"asset": None, "glb": None, "json": None, "sheet": None}
    for i, k in enumerate(a):
        if k.startswith("--") and k[2:] in out and i + 1 < len(a):
            out[k[2:]] = a[i + 1]
    out["asset"] = out["asset"].upper()
    return out


def load(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path))
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    obj = lp.join_meshes(meshes, "M") if len(meshes) > 1 else meshes[0]
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return obj


def mesh_checks(obj, ground):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    # glTF splits vertices along UV seams and hard edges: weld them first or every UV island reads as
    # a separate open part
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    visible = lambda e: max(v.co.z for v in e.verts) > ground  # noqa: E731
    boundary = [e for e in bm.edges if e.is_boundary and visible(e)]
    nonman = [e for e in bm.edges if len(e.link_faces) > 2]
    degenerate = sum(1 for f in bm.faces if f.calc_area() < 1e-9)
    # islands by face connectivity
    seen, islands = set(), []
    for f in bm.faces:
        if f.index in seen:
            continue
        stack, area, n = [f], 0.0, 0
        seen.add(f.index)
        while stack:
            g = stack.pop()
            area += g.calc_area()
            n += 1
            for e in g.edges:
                for h in e.link_faces:
                    if h.index not in seen:
                        seen.add(h.index)
                        stack.append(h)
        islands.append((area, n))
    total = sum(a for a, _ in islands) or 1
    loose = [i for i in islands if i[0] / total < 0.002]
    # flipped: compare against a consistently re-oriented copy
    before = [f.normal.copy() for f in bm.faces]
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    flipped = sum(1 for f, n in zip(bm.faces, before) if f.normal.dot(n) < 0)
    flipped_pct = 100 * min(flipped, len(before) - flipped) / max(1, len(before))
    # boundary loop sizes (holes): connected boundary edges
    loops, todo = [], set(e.index for e in boundary)
    emap = {e.index: e for e in boundary}
    while todo:
        k = todo.pop()
        stack, size = [emap[k]], 0
        while stack:
            e = stack.pop()
            size += 1
            for v in e.verts:
                for f in v.link_edges:
                    if f.index in todo:
                        todo.discard(f.index)
                        stack.append(f)
        loops.append(size)
    bm.free()
    return {
        "open_edges": len(boundary), "holes": len(loops), "largest_hole_edges": max(loops, default=0),
        "nonmanifold": len(nonman), "degenerate": degenerate, "islands": len(islands),
        "loose_parts": len(loose), "flipped_pct": round(flipped_pct, 2), "surface_m2": round(total, 1),
    }


def base_image(obj):
    for m in obj.data.materials:
        if m and m.use_nodes:
            for n in m.node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image and any(
                        l.to_socket.name == "Base Color" for l in n.outputs[0].links):
                    return n.image
    return None


def texture_checks(obj, img):
    import numpy as np
    me = obj.data
    uv = me.uv_layers.active
    if not uv or img is None:
        return {"texture": None}
    w, h = img.size
    # UV usage: rasterise UV triangles into a coarse grid
    g = 256
    cover = np.zeros((g, g), dtype=bool)
    uv_area = 0.0
    me.calc_loop_triangles()
    for t in me.loop_triangles:
        a, b, c = (Vector(uv.data[i].uv) for i in t.loops)
        uv_area += abs((b - a).cross(c - a)) / 2 if hasattr((b - a), "cross") else 0
        xs = [p.x % 1 for p in (a, b, c)]
        ys = [p.y % 1 for p in (a, b, c)]
        x0, x1 = int(min(xs) * g), int(max(xs) * g) + 1
        y0, y1 = int(min(ys) * g), int(max(ys) * g) + 1
        if (x1 - x0) * (y1 - y0) <= 4:
            cover[y0:y1, x0:x1] = True
            continue
        yy, xx = np.mgrid[y0:y1, x0:x1]
        px, py = (xx + 0.5) / g, (yy + 0.5) / g
        d = (b.y - c.y) * (a.x - c.x) + (c.x - b.x) * (a.y - c.y)
        if abs(d) < 1e-12:
            continue
        l1 = ((b.y - c.y) * (px - c.x) + (c.x - b.x) * (py - c.y)) / d
        l2 = ((c.y - a.y) * (px - c.x) + (a.x - c.x) * (py - c.y)) / d
        inside = (l1 >= 0) & (l2 >= 0) & (l1 + l2 <= 1)
        cover[y0:y1, x0:x1] |= inside
    usage = float(cover.mean())
    surf = sum(p.area for p in me.polygons) or 1
    # texel density from covered texture area over 3D surface
    density = math.sqrt(usage * w * h / surf)
    # sharpness: mean |Laplacian| on the covered region of the base-colour texture (luma)
    px = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)[..., :3]
    luma = px @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    lap = np.abs(4 * luma[1:-1, 1:-1] - luma[:-2, 1:-1] - luma[2:, 1:-1] - luma[1:-1, :-2] - luma[1:-1, 2:])
    mask = np.repeat(np.repeat(cover, h // g + 1, 0)[:h], w // g + 1, 1)[:, :w][1:-1, 1:-1]
    sharp = float(lap[mask].mean()) if mask.any() else 0.0
    return {"texture": f"{w}x{h}", "uv_usage": round(usage, 3), "texel_density": round(density, 1),
            "sharpness": round(sharp, 4)}


def sheet(obj, out, size):
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.display.shading.light = "STUDIO"
    sc.display.shading.color_type = "TEXTURE"
    sc.display.shading.show_cavity = True
    sc.render.resolution_x = sc.render.resolution_y = 512
    sc.world = bpy.data.worlds.new("w")
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    vs = [v.co for v in obj.data.vertices]
    mn = Vector((min(v.x for v in vs), min(v.y for v in vs), min(v.z for v in vs)))
    mx = Vector((max(v.x for v in vs), max(v.y for v in vs), max(v.z for v in vs)))
    c = (mn + mx) / 2
    r = max(mx - mn) * 1.6
    shots = []
    for name, az, el, scale in (("front", 0, 15, 1.0), ("back", 180, 15, 1.0), ("three_q", -40, 35, 1.0),
                                ("closeup", -30, 20, 0.28)):
        cam.data.type = "ORTHO"
        cam.data.ortho_scale = max(mx - mn) * 1.15 * scale
        a, e = math.radians(az), math.radians(el)
        tgt = c if scale == 1.0 else Vector((c.x, mn.y + (mx.y - mn.y) * 0.25, mn.z + (mx.z - mn.z) * 0.35))
        cam.location = tgt + Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e))) * r
        cam.rotation_euler = (tgt - cam.location).to_track_quat("-Z", "Y").to_euler()
        p = f"{out}.{name}.png"
        sc.render.filepath = p
        bpy.ops.render.render(write_still=True)
        shots.append(p)
    return shots


def main():
    a = args()
    aid = a["asset"]
    d = lp.out_dir(aid)
    glb = Path(a["glb"]) if a["glb"] else d / f"{aid.lower()}_lowpoly.glb"
    cat = d.parent.parent.name
    obj = load(glb)
    zs = [v.co.z for v in obj.data.vertices]
    ground = 0.06 if cat == "buildings" else min(zs) + 0.01
    rep = {"asset": aid, "glb": str(glb.relative_to(lp.REPO)), "category": cat,
           "triangles": lp.tri_count(obj), "height_m": round(max(zs) - min(0, min(zs)), 2)}
    rep.update(mesh_checks(obj, ground))
    rep.update(texture_checks(obj, base_image(obj)))
    issues = []
    L = LIMITS
    if rep["open_edges"] > L["open_edges"]:
        issues.append(f"open mesh: {rep['open_edges']} visible boundary edges in {rep['holes']} holes "
                      f"(largest {rep['largest_hole_edges']})")
    if rep["nonmanifold"] > L["nonmanifold"]:
        issues.append(f"non-manifold edges: {rep['nonmanifold']}")
    if rep["loose_parts"] > L["loose_parts"]:
        issues.append(f"loose parts: {rep['loose_parts']} tiny islands")
    if rep["degenerate"] > L["degenerate"]:
        issues.append(f"degenerate faces: {rep['degenerate']}")
    if rep["flipped_pct"] > L["flipped_pct"]:
        issues.append(f"flipped faces: {rep['flipped_pct']}%")
    if rep["triangles"] > BUDGET.get(cat, 12500):
        issues.append(f"over budget: {rep['triangles']} tris")
    fp = lp.footprint(aid)
    if fp and rep["height_m"] > 0.8 * max(fp) + 0.01:
        issues.append(f"too tall: {rep['height_m']} m > {0.8 * max(fp):.1f} m")
    if rep.get("texture"):
        if rep["texel_density"] < L["texel_density"].get(cat, 150):
            issues.append(f"low texel density: {rep['texel_density']} px/m")
        if rep["uv_usage"] < L["uv_usage"]:
            issues.append(f"poor UV usage: {rep['uv_usage']:.0%} of the texture")
        if rep["sharpness"] < L["sharpness"]:
            issues.append(f"blurry texture: sharpness {rep['sharpness']}")
    else:
        issues.append("no base-colour texture")
    rep["issues"] = issues
    rep["score"] = max(0, 100 - 12 * len(issues))
    rep["verdict"] = "pass" if not issues else ("fix" if rep["score"] >= 60 else "rework")
    if a["sheet"]:
        rep["sheet"] = sheet(obj, a["sheet"], max(fp) if fp else 2)
    out = Path(a["json"]) if a["json"] else glb.with_suffix(".review.json")
    out.write_text(json.dumps(rep, indent=2) + "\n")
    print(f"REVIEW {aid} {rep['score']} {rep['verdict']} tris={rep['triangles']} open={rep['open_edges']} "
          f"holes={rep['holes']} loose={rep['loose_parts']} nonman={rep['nonmanifold']} "
          f"flip={rep['flipped_pct']}% tex={rep.get('texture')} px/m={rep.get('texel_density')} "
          f"uv={rep.get('uv_usage')} sharp={rep.get('sharpness')}")
    for i in issues:
        print(f"  ISSUE {i}")


if __name__ == "__main__":
    main()
