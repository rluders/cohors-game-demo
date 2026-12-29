"""Stage 07: lighter copies with the same materials, skin and clips."""
import bmesh
import bpy
import numpy as np

import common as c

WEAPON_SHARE = 0.08


def lighter(o, triangles):
    n = o.copy()
    n.data = o.data.copy()
    bpy.context.scene.collection.objects.link(n)
    for turn in range(5):  # a pass stops early at small holes and loops: weld those shut and go on
        if c.tri_count(n) <= triangles * 1.03:
            break
        if turn:
            b = bmesh.new()
            b.from_mesh(n.data)
            bmesh.ops.remove_doubles(b, verts=b.verts, dist=0.004 * turn * max(n.dimensions))
            bmesh.ops.dissolve_degenerate(b, edges=b.edges, dist=1e-5)
            b.to_mesh(n.data)
            b.free()
        m = n.modifiers.new("lod", "DECIMATE")
        m.ratio = min(1.0, 0.99 * triangles / c.tri_count(n))
        m.use_collapse_triangulate = True
        while n.modifiers.find("lod") > 0:
            n.modifiers.move(n.modifiers.find("lod"), 0)
        c.select([n])
        bpy.ops.object.modifier_apply(modifier="lod")
    return n


def silhouette_change(a, b, out):
    """How many pixels of the outline differ, in percent of the figure, over the four sides."""
    bounds = c.world_bounds(a)
    x, y = (np.concatenate(c.render_views(o, out / ".lod.webp", mode="OBJECT", size=384, bounds=bounds), axis=1)[..., :3] for o in (a, b))
    x, y = (np.abs(p - p[0, 0]).sum(2) > 0.05 for p in (x, y))  # the corner shows the background
    (out / ".lod.webp").unlink()
    return 100 * float((x ^ y).sum()) / max(1, float(x.sum()))


def run(job, out):
    c.source(job, "blend")
    body, weapon, rig = (bpy.data.objects.get(n) for n in (c.BODY, c.WEAPON, c.RIG))
    goals = job["profile"]["lods"]
    files, checks, stats, notes = {}, [], {}, []
    whole = [o for o in (body, weapon) if o]
    for i, goal in enumerate(goals):
        c.tell(0.1 + 0.6 * i / len(goals), f"detail level {i}")
        if i == 0:
            parts = whole
        else:
            w = lighter(weapon, max(80, goal * WEAPON_SHARE)) if weapon else None
            parts = [lighter(body, goal - (c.tri_count(w) if w else 0))] + ([w] if w else [])
        count = sum(c.tri_count(o) for o in parts)
        c.export_glb(parts + ([rig] if rig else []) + [e for e in bpy.data.objects if e.type == "EMPTY" and i == 0], out / f"lod{i}.glb", animations=bool(rig))
        files[f"lod{i}"] = f"lod{i}.glb"
        stats[f"lod{i}_triangles"] = count
        checks.append(c.check(f"level {i}: triangles", count <= goal * 1.1, f"{count:,}", f"{goal:,}"))
        if i:
            change, limit = silhouette_change(whole, parts, out), 4 if i == 1 else 9
            checks.append(c.check(f"level {i}: outline", change <= limit, f"{change:.1f}% differs", f"{limit}%", "warning"))
            if rig:
                loose = sum(not any(g.weight > 0.001 for g in v.groups) for v in parts[0].data.vertices)  # the weapon hangs on its bone and needs none
                checks.append(c.check(f"level {i}: skin weights", loose == 0, f"{loose} vertices without a bone"))
            c.render_views(parts, out / f"lod{i}.webp")
            files[f"sheet{i}"] = f"lod{i}.webp"
            for o in parts:
                bpy.data.objects.remove(o)
    c.tell(0.85, "rendering")
    files |= c.pictures(whole, out, wire=False)
    c.save_blend(out / "lods.blend")
    return {"files": {"main": "lod0.glb", "blend": "lods.blend", **files}, "stats": stats, "checks": checks, "notes": notes}
