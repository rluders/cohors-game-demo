"""Stage 02: what is wrong with the generated mesh. The mesh itself is only read."""
import bpy
import numpy as np
from mathutils.kdtree import KDTree

import common as c


def run(job, out):
    c.empty_scene()
    c.tell(0.05, "loading the generated mesh")
    o = c.import_model(job["inputs"]["model"], "Generated")
    a = c.coords(o)
    c.tell(0.2, "checking the geometry")
    stats, checks, bad = c.health(o)
    size = a.max(0) - a.min(0)
    stats["size"] = [round(float(v), 3) for v in size]
    if job["profile"]["kind"] == "humanoid":
        checks.insert(0, c.check("stands upright", size[2] == size.max(), " x ".join(f"{v:.2f}" for v in size)))
    checks.insert(1, c.check("enough detail for baking", stats["triangles"] >= 50_000, f"{stats['triangles']:,} triangles", "50,000 or more", "warning"))
    c.tell(0.6, "marking the problems")
    files = c.pictures([o], out, wire=False)
    # A light copy with the problem areas in red, to turn around on the board.
    show = o.copy()
    show.data = o.data.copy()
    bpy.context.scene.collection.objects.link(show)
    c.weld(show, float(size.max()) * 1e-6)
    m = show.modifiers.new("light", "DECIMATE")
    m.ratio = min(1.0, 80_000 / max(1, stats["triangles"]))
    c.select([show])
    bpy.ops.object.modifier_apply(modifier="light")
    show.data.materials.clear()
    for name, colour in (("clean", (0.5, 0.49, 0.46, 1)), ("problem", (0.9, 0.03, 0.02, 1))):
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = colour
        mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.8
        show.data.materials.append(mat)
    if len(bad):
        tree = KDTree(len(bad))
        for i, p in enumerate(bad):
            tree.insert(p, i)
        tree.balance()
        near = float(size.max()) * 0.006
        show.data.polygons.foreach_set("material_index", np.array([tree.find(p.center)[2] < near for p in show.data.polygons], np.int32))
    c.shade(show)
    c.export_glb([show], out / "inspection.glb")
    return {"files": {"main": "inspection.glb", **files}, "stats": stats, "checks": checks,
            "notes": ["The 3D view is a lighter copy: grey is sound, red marks open, non-manifold or self-intersecting areas."]}
