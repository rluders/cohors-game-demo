"""Stage 08: the final GLB with its attachment points, checked by loading it again."""
import bpy
import numpy as np
from mathutils import Matrix

import common as c
import skeleton as canon


def marker(name, at):
    e = bpy.data.objects.get(name) or bpy.data.objects.new(name, None)
    if not e.users_collection:
        bpy.context.scene.collection.objects.link(e)
        e.location = [float(v) for v in at]
        e.empty_display_size = 0.15
    return e


def attachment_points(body, kind):
    """`hit` where shots land, `muzzle` where they leave. A skeleton brings its own."""
    a = c.coords(body)
    lo, hi = a.min(0), a.max(0)
    points = [marker("hit", ((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, hi[2] * 0.5))]
    if kind == "vehicle":  # the foremost point of the upper half: the barrel
        high = a[a[:, 2] > hi[2] * 0.45]
        tip = high[high[:, 1] < high[:, 1].min() + 0.02 * (hi[1] - lo[1])].mean(0)
        points.append(marker("muzzle", tip))
    return points


def run(job, out):
    profile = job["profile"]
    c.source(job, "blend")
    body, rig = bpy.data.objects[c.BODY], bpy.data.objects.get(c.RIG)
    if rig:  # weapon_r is a bone; the point where shots land follows the chest
        chest = rig.data.bones.get("chest")
        if chest and not bpy.data.objects.get("hit"):
            e = marker("hit", (0, 0, 0))
            e.parent, e.parent_type, e.parent_bone = rig, "BONE", chest.name
            bpy.context.view_layer.update()
            e.matrix_world = Matrix.Translation(chest.matrix_local.translation)
    else:
        attachment_points(body, profile["kind"])
    parts = c.main_blend_objects() + [o for o in bpy.data.objects if o.type == "EMPTY"]
    name = job["asset"].lower()
    clips = sorted(a.name for a in bpy.data.actions) if rig else []
    c.tell(0.2, "writing the GLB")
    c.export_glb(parts, out / f"{name}.glb", animations=bool(rig))
    files = {"main": f"{name}.glb", "blend": f"{name}.blend", **c.pictures([o for o in parts if o.type == "MESH"], out)}
    c.save_blend(out / f"{name}.blend")
    c.tell(0.6, "reading it back")
    c.empty_scene()
    bpy.ops.import_scene.gltf(filepath=str(out / f"{name}.glb"))
    meshes = [o for o in bpy.data.objects if o.type == "MESH" and not o.name.startswith("Icosphere")]
    for o in bpy.data.objects:
        if o.type == "ARMATURE":
            o.data.pose_position = "REST"
    bpy.context.view_layer.update()
    main = [o for o in meshes if o.name.startswith(c.BODY)] if rig else meshes  # the weapon may hang below the feet
    lo, hi = c.world_bounds(main)
    size = hi - lo
    triangles = sum(c.tri_count(o) for o in meshes)
    maps = {s for o in meshes for s in ("Base Color", "Roughness", "Metallic", "Normal") if c.material_image(o, s)}
    back = sorted(a.name for a in bpy.data.actions)
    checks = [
        c.check("triangle budget", triangles <= profile["lods"][0] * 1.1, f"{triangles:,}", f"{profile['lods'][0]:,}"),
        c.check("stands on the ground", -0.3 <= lo[2] <= 0.1, f"lowest point {lo[2] * 100:.0f} cm"),
        c.check("all texture maps", len(maps) == 4, ", ".join(sorted(maps))),
        c.check("materials", len({m for o in meshes for m in o.data.materials}) <= 2, len({m for o in meshes for m in o.data.materials}), 2, "warning"),
    ]
    if profile["kind"] == "building":
        w, d = profile["footprint"]
        checks.append(c.check("fills its footprint", 0.6 * w <= size[0] <= w + 2 and 0.6 * d <= size[1] <= d + 2, f"{size[0]:.1f} x {size[1]:.1f} m", f"{w} x {d} m, 1 m overhang"))
    else:
        checks.append(c.check("height", abs(size[2] / profile["height"] - 1) < 0.12, f"{size[2]:.2f} m", f"{profile['height']} m"))
    if rig:
        bones = sum(len(o.data.bones) for o in bpy.data.objects if o.type == "ARMATURE")
        wrong = [f for o in bpy.data.objects if o.type == "ARMATURE" for f in canon.faults(o)]
        checks += [c.check("canonical skeleton", not wrong, "; ".join(wrong[:4]) or canon.NAME), c.check("bones", 0 < bones <= 40, bones, 40), c.check("clips survive", len(back) >= len(clips) > 0, ", ".join(back))]
    if rig and any("weapon_r" in o.data.bones for o in bpy.data.objects if o.type == "ARMATURE"):
        bpy.data.objects.new("weapon_r", None)
    points = sorted(o.name for o in bpy.data.objects if o.type == "EMPTY" and o.name in ("hit", "muzzle", "weapon_r"))
    return {"files": files, "stats": {"triangles": triangles, "size_m": [round(float(v), 2) for v in size], "attachment_points": points,
                                      "file_mb": round((out / f"{name}.glb").stat().st_size / 1e6, 1)}, "checks": checks}
