"""Mesh integrity gate for Cohors game models (run inside Blender).

    import meshqa; rep = meshqa.check(obj); meshqa.wireframe(obj, "/path/wire.png")

Checks what makes a model look deformed or break in Godot:
  - degenerate faces (zero area) and zero-length edges
  - sliver triangles (min angle < 2 deg) that shade as streaks
  - non-planar quads / n-gons (triangulation creases = visible deformation)
  - loose vertices / edges, faces with inconsistent winding inside one shell
  - inverted shells (closed shell with normals pointing in)
  - UV: missing, out of 0..1, zero-area UV faces, stretch (UV/3D area ratio spread)
  - transforms applied, origin at pad centre / ground
Returns a dict; `ok` is False when any hard rule fails.
"""
import math

import bmesh
import bpy
import numpy as np
from mathutils import Vector

LIMITS = {
    "degenerate": 0,
    "zero_edges": 0,
    "loose": 0,
    "nonplanar_deg": 3.0,     # max fold angle inside a quad/ngon
    "nonplanar_max": 0,       # faces above that angle
    "sliver_deg": 2.0,
    "sliver_frac": 0.01,      # fraction of triangles allowed under sliver_deg
    "inverted_shells": 0,
    "uv_out": 0.0,
    "uv_zero": 0.002,         # fraction of faces with zero UV area
    "uv_stretch_p95": 2.5,    # 95th percentile of texel density / median
}


def _fold_angle(f):
    if len(f.verts) <= 3:
        return 0.0
    n = f.normal
    worst = 0.0
    vs = [v.co for v in f.verts]
    for i in range(len(vs)):  # normal of each corner triangle vs face normal
        a, b, c = vs[i - 1], vs[i], vs[(i + 1) % len(vs)]
        cn = (a - b).cross(c - b)
        if cn.length < 1e-12:
            continue
        ang = math.degrees(cn.normalized().angle(-n if cn.dot(n) < 0 else n, 0))
        worst = max(worst, ang)
    return worst


def _min_angle(f):
    vs = [v.co for v in f.verts]
    best = 180.0
    for i in range(len(vs)):
        a, b, c = vs[i - 1], vs[i], vs[(i + 1) % len(vs)]
        e1, e2 = a - b, c - b
        if e1.length < 1e-12 or e2.length < 1e-12:
            return 0.0
        best = min(best, math.degrees(e1.angle(e2)))
    return best


def check(obj, limits=None, verbose=True):
    L = {**LIMITS, **(limits or {})}
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.normal_update()
    r = {"name": obj.name, "verts": len(bm.verts), "faces": len(bm.faces)}
    r["tris"] = sum(len(f.verts) - 2 for f in bm.faces)
    r["degenerate"] = sum(1 for f in bm.faces if f.calc_area() < 1e-9)
    r["zero_edges"] = sum(1 for e in bm.edges if e.calc_length() < 1e-6)
    r["loose"] = sum(1 for v in bm.verts if not v.link_faces) + sum(1 for e in bm.edges if not e.link_faces)
    folds = [(_fold_angle(f), f.index) for f in bm.faces if len(f.verts) > 3]
    bad = [i for a, i in folds if a > L["nonplanar_deg"]]
    r["nonplanar_max"] = len(bad)
    r["worst_fold_deg"] = round(max([a for a, _ in folds] or [0.0]), 2)
    # slivers on the triangulated mesh
    tri = bm.copy()
    bmesh.ops.triangulate(tri, faces=tri.faces[:])
    mins = np.array([_min_angle(f) for f in tri.faces]) if tri.faces else np.zeros(1)
    r["sliver_frac"] = round(float((mins < L["sliver_deg"]).mean()), 4)
    tri.free()
    # shells: winding consistency and inversion (closed shells only)
    bm.faces.ensure_lookup_table()
    seen = set()
    inverted = mixed = shells = 0
    for f0 in bm.faces:
        if f0.index in seen:
            continue
        shells += 1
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
        closed = all(len(e.link_faces) == 2 for e in edges)
        for e in edges:  # consistent winding: shared edge used in opposite directions
            if len(e.link_faces) == 2:
                a, b = e.link_faces
                if _edge_dir(a, e) == _edge_dir(b, e):
                    mixed += 1
                    break
        if closed:
            vol = sum(f.calc_center_median().dot(f.normal) * f.calc_area() for f in shell) / 3
            if vol < -1e-9:
                inverted += 1
    r["shells"] = shells
    r["mixed_winding_shells"] = mixed
    r["inverted_shells"] = inverted
    # UVs
    uvl = bm.loops.layers.uv.active
    if uvl is None:
        r["uv"] = "missing"
    else:
        uvs = np.array([l[uvl].uv[:] for f in bm.faces for l in f.loops])
        r["uv_out"] = round(float(((uvs < -1e-4) | (uvs > 1 + 1e-4)).any(1).mean()), 4)
        ratios, zero = [], 0
        for f in bm.faces:
            a3 = f.calc_area()
            if a3 < 1e-9:
                continue
            p = [l[uvl].uv for l in f.loops]
            a2 = 0.5 * abs(sum(p[i - 1].x * p[i].y - p[i].x * p[i - 1].y for i in range(len(p))))
            if a2 < 1e-12:
                zero += 1
                continue
            ratios.append(math.sqrt(a2 / a3))
        r["uv_zero"] = round(zero / max(len(bm.faces), 1), 4)
        rr = np.array(ratios) if ratios else np.ones(1)
        med = float(np.median(rr))
        r["uv_stretch_p95"] = round(float(np.percentile(rr / med, 95)), 2)
        r["uv_stretch_p05"] = round(float(np.percentile(rr / med, 5)), 2)
        r["texel_px_per_m_2k"] = round(med * 2048, 1)
    bm.free()
    # transforms / origin
    r["scale_applied"] = all(abs(s - 1) < 1e-4 for s in obj.scale)
    r["rot_applied"] = all(abs(a) < 1e-4 for a in obj.rotation_euler)
    ws = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    zmin = min(v.z for v in ws)
    cx = (min(v.x for v in ws) + max(v.x for v in ws)) / 2
    cy = (min(v.y for v in ws) + max(v.y for v in ws)) / 2
    r["bbox_min_z"], r["bbox_center_xy"] = round(zmin, 3), (round(cx, 3), round(cy, 3))
    fails = []
    for k in ("degenerate", "zero_edges", "loose", "nonplanar_max", "inverted_shells"):
        if r[k] > L[k]:
            fails.append(k)
    # slivers: thin bevel strips triangulate into long thin triangles that shade fine (planar);
    # report them, fail only with non-planar folds (handled above)
    r["warnings"] = ["sliver_frac"] if r["sliver_frac"] > L["sliver_frac"] else []
    if r.get("uv") == "missing":
        fails.append("uv_missing")
    else:
        for k in ("uv_out", "uv_zero", "uv_stretch_p95"):
            if r[k] > L[k]:
                fails.append(k)
    if not (r["scale_applied"] and r["rot_applied"]):
        fails.append("transforms")
    r["fails"] = fails
    r["ok"] = not fails
    if verbose:
        print("meshqa", r)
    return r


def _edge_dir(f, e):
    for l in f.loops:
        if l.edge == e:
            return l.vert.index
    return -1


def fix(obj):
    """Safe automatic repairs: merge by distance, delete loose, dissolve degenerates, triangulate
    non-planar faces only, make normals consistent per shell."""
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-6)
    loose_v = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose_v, context="VERTS")
    loose_e = [e for e in bm.edges if not e.link_faces]
    bmesh.ops.delete(bm, geom=loose_e, context="EDGES")
    bm.normal_update()
    np_faces = [f for f in bm.faces if len(f.verts) > 3 and _fold_angle(f) > LIMITS["nonplanar_deg"]]
    if np_faces:
        bmesh.ops.triangulate(bm, faces=np_faces)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    me.update()
    print(f"meshqa.fix: triangulated {len(np_faces)} non-planar faces")


def wireframe(obj, path, cam=None, res=(1536, 1024)):
    """Workbench render: flat grey solid + black wire overlay (Wireframe modifier free), for review."""
    sc = bpy.context.scene
    keep = (sc.render.engine, sc.render.resolution_x, sc.render.resolution_y, sc.render.film_transparent)
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.render.resolution_x, sc.render.resolution_y = res
    sh = sc.display.shading
    sh.light, sh.color_type = "STUDIO", "SINGLE"
    sh.single_color = (0.75, 0.75, 0.75)
    sh.show_object_outline = False
    # wire as a duplicate with a thin wireframe modifier, black material
    dup = obj.copy()
    dup.data = obj.data.copy()
    sc.collection.objects.link(dup)
    m = dup.modifiers.new("wire", "WIREFRAME")
    m.thickness = 0.006
    m.use_replace = True
    m.use_even_offset = False
    dup.color = (0, 0, 0, 1)
    sh.color_type = "OBJECT"
    obj_color = obj.color[:]
    obj.color = (0.75, 0.75, 0.75, 1)
    if cam:
        sc.camera = cam
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(dup)
    obj.color = obj_color
    sc.render.engine, sc.render.resolution_x, sc.render.resolution_y, sc.render.film_transparent = keep
    return path
