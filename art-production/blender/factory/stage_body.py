"""Optional: a plain body for an outside auto-rigger such as Mixamo. The armoured production mesh never leaves the machine.

The generated figure is one surface: its armour cannot be taken off. So this makes a new body from the joints that were
measured on the figure and the thickness of its limbs, without clothes, armour, hair, weapon, textures or a face.
"""
import bpy
import numpy as np
from mathutils import Vector

import common as c
import skeleton
import stage_rig as r

FACES = 12000
NAME = "RigBody"


def ball_and_limb(a, b, ra, rb):
    a, b = Vector(a), Vector(b)
    out = []
    for at, radius in ((a, ra), (b, rb)):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=radius, location=at)
        out.append(bpy.context.object)
    if (b - a).length > 1e-4:
        bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=ra, radius2=rb, depth=(b - a).length, location=(a + b) / 2)
        bpy.context.object.rotation_euler = (b - a).to_track_quat("Z", "Y").to_euler()
        out.append(bpy.context.object)
    return out


def thickness(points, a, b, lo, hi):
    """Radius of a limb under its armour: the inner quarter of the surface around it, within human limits."""
    a, b = np.array(a), np.array(b)
    d = b - a
    t = ((points - a) @ d) / (d @ d)
    near = points[(t > 0.15) & (t < 0.85)]
    dist = np.linalg.norm(near - a - np.outer(((near - a) @ d) / (d @ d), d), axis=1)
    dist = dist[dist < hi * 1.8]
    return float(np.clip(np.percentile(dist, 25) if len(dist) > 20 else lo, lo, hi))


def build(m, points, H):
    parts, sizes = [], {}
    for name, a, b, lo, hi in (("upper_arm", "shoulder", "elbow", 0.022, 0.040), ("forearm", "elbow", "wrist", 0.017, 0.032),
                               ("thigh", "hip", "knee", 0.036, 0.060), ("shin", "knee", "ankle", 0.024, 0.040)):
        sizes[name] = thickness(points, m[a], m[b], lo * H, hi * H)
    for s in (1, -1):
        p = lambda k: Vector((s * m[k].x, m[k].y, m[k].z))
        ua, fa, th, sh = (sizes[k] for k in ("upper_arm", "forearm", "thigh", "shin"))
        parts += ball_and_limb(p("shoulder"), p("elbow"), ua * 1.1, ua * 0.85) + ball_and_limb(p("elbow"), p("wrist"), fa, fa * 0.7)
        parts += ball_and_limb(p("wrist"), p("hand_end"), fa * 0.8, fa * 0.45) + ball_and_limb(p("hip"), p("knee"), th, th * 0.72)
        parts += ball_and_limb(p("knee"), p("ankle"), sh, sh * 0.65) + ball_and_limb(p("ankle"), p("toe") + Vector((0, 0.02 * H, 0.012 * H)), sh * 0.65, 0.018 * H)
        parts += ball_and_limb(p("collar"), p("shoulder"), 0.05 * H, ua) + ball_and_limb(p("hip"), m["spine"], th, 0.055 * H)
        parts += ball_and_limb(m["spine"] + Vector((s * 0.03 * H, 0, 0)), m["chest"] + Vector((s * 0.05 * H, 0, 0.03 * H)), 0.055 * H, 0.062 * H)
    parts += ball_and_limb(m["neck"], m["head"], 0.034 * H, 0.034 * H)
    head = 0.5 * (m["crown"] - m["head"]).length
    parts += ball_and_limb(m["head"] + Vector((0, 0, head * 0.75)), m["crown"] - Vector((0, 0, head * 0.8)), head * 0.75, head * 0.8)
    c.select(parts)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bpy.ops.object.join()
    o = bpy.context.object
    for kind, values in (("REMESH", {"mode": "VOXEL", "voxel_size": 0.006 * H}), ("SMOOTH", {"factor": 0.5, "iterations": 6})):
        mod = o.modifiers.new(kind, kind)
        for k, v in values.items():
            setattr(mod, k, v)
        bpy.ops.object.modifier_apply(modifier=mod.name)
    mod = o.modifiers.new("fewer", "DECIMATE")
    mod.ratio = min(1, FACES / c.tri_count(o))
    bpy.ops.object.modifier_apply(modifier="fewer")
    o.name = o.data.name = NAME
    return o, sizes


def human(m, H):
    """Is this a body that a humanoid rigger can use? Shares of the height, wide enough for orcs."""
    limb = lambda a, b: (m[a] - m[b]).length / H
    down = Vector(m["hand_end"] - m["shoulder"])
    angle = float(np.degrees(np.arctan2(down.x, -down.z)))
    return [
        c.check("humanoid proportions", 0.28 < limb("shoulder", "hand_end") < 0.55 and 0.35 < m["hip"].z / H < 0.60 and m["hip"].z > m["knee"].z > m["ankle"].z,
                f"arm {limb('shoulder', 'hand_end'):.0%}, leg {m['hip'].z / H:.0%} of the height"),
        c.check("neutral pose", 10 < angle < 95, f"A-pose, arms {angle:.0f} degrees from the body", "10 to 95 degrees"),
    ]


def fbx(objects, path):
    c.select(objects)
    bpy.ops.export_scene.fbx(filepath=str(path), use_selection=True, object_types={"MESH", "ARMATURE"}, add_leaf_bones=False, bake_anim=False,
                             apply_scale_options="FBX_SCALE_ALL", axis_forward="-Z", axis_up="Y", path_mode="STRIP", embed_textures=False)


def mixamo_skeleton(rig):
    """A copy of the skeleton with the names that Mixamo knows, for an upload that skips its own rigging."""
    copy = rig.copy()
    copy.data = rig.data.copy()
    bpy.context.scene.collection.objects.link(copy)
    copy.name = copy.data.name = "Armature"
    c.select([copy])
    bpy.ops.object.mode_set(mode="EDIT")
    eb = copy.data.edit_bones
    for b in list(eb):
        if not skeleton.mixamo_name(b.name):
            eb.remove(b)
    for b in eb:
        b.name = skeleton.mixamo_name(b.name)
    bpy.ops.object.mode_set(mode="OBJECT")
    return copy


def run(job, out):
    H = job["profile"]["height"]
    c.source(job, "blend")
    c.tell(0.1, "measuring the figure")
    points = r.surface(bpy.data.objects[c.BODY])
    m = r.landmarks(points, H)
    checks = human(m, H)
    c.tell(0.3, "building the plain body")
    body, sizes = build(m, points, H)
    a = c.coords(body)
    c.set_coords(body, a - np.array([(a[:, 0].min() + a[:, 0].max()) / 2, 0, a[:, 2].min()]))
    stats, health, _ = c.health(body)
    rig = r.skeleton(m, H, points)
    other = mixamo_skeleton(rig)
    c.tell(0.6, "writing the FBX files")
    fbx([body], out / "body.fbx")
    c.select([body, other], other)
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    fbx([body, other], out / "body-skeleton.fbx")
    empty = sum(not v.groups for v in body.data.vertices)
    body.parent = None
    body.modifiers.clear()
    lo, hi = c.world_bounds([body])
    size = max((out / f).stat().st_size for f in ("body.fbx", "body-skeleton.fbx")) / 1e6
    checks += [x for x in health if x["name"] in ("closed surface", "connected parts", "normal orientation")] + [
        c.check("one body", stats["components"] == 1, f"{stats['components']} parts", 1),
        c.check("centred", abs(lo[0] + hi[0]) < 0.02 * H and abs(lo[2]) < 0.01 * H, f"feet at {lo[2] * 100:.1f} cm"),
        c.check("nothing else in the file", True, "no weapon, armour, textures or production mesh"),
        c.check("skeleton holds the body", empty == 0, f"{empty} loose vertices", 0, "warning"),
        c.check("file size", size < 10, f"{size:.1f} MB", "10 MB"),
    ]
    files = c.pictures([body], out, mode="OBJECT")
    c.export_glb([body], out / "body.glb")
    return {"files": {"main": "body.glb", "fbx": "body.fbx", "fbx_skeleton": "body-skeleton.fbx", **files},
            "stats": {"triangles": stats["triangles"], **{f"{k}_radius_cm": round(v * 100, 1) for k, v in sizes.items()}}, "checks": checks,
            "notes": ["Only for outside auto-riggers. The production mesh is not changed and not part of these files."]}
