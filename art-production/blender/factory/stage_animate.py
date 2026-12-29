"""Stage 06: the clips idle, move, run, attack, hit and death on CrimsonSkeleton.

A clip comes from the animation library (Mixamo or a file of our own, see retarget.py) when the job names one. The others
are written as poses over time: placeholders that make the unit read well in the game.
"""
import math

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

import common as c
import retarget
import skeleton as canon
from stage_rig import posed, rest, turn

FPS = 30
S = lambda t: math.sin(2 * math.pi * t)
C = lambda t: math.cos(2 * math.pi * t)
ARMS_DOWN = 16  # degrees from the A-pose to hanging arms


def mix(keys, t):
    """Smoothly interpolated value of [(time, value), ...]."""
    for (t0, a), (t1, b) in zip(keys, keys[1:]):
        if t <= t1:
            f = (t - t0) / (t1 - t0)
            f = f * f * (3 - 2 * f)
            return a + (b - a) * f
    return keys[-1][1]


def hold():
    """How the figure stands: arms lowered, elbows a little bent, the fist closed around the grip."""
    return {"upper_arm.L": [0, ARMS_DOWN, 0], "upper_arm.R": [0, -ARMS_DOWN, 0], "forearm.L": [-14, 0, 0], "forearm.R": [-22, 0, 0], "fingers.R": [-35, 0, 60],
            "fingers.L": [0, 25, 0]}


def add(p, bone, x=0.0, y=0.0, z=0.0):
    v = p.setdefault(bone, [0, 0, 0])
    v[0], v[1], v[2] = v[0] + x, v[1] + y, v[2] + z


def idle(t):
    p = hold()
    add(p, "spine", 1.5 + 1.2 * S(t))
    add(p, "chest", 1.0 * S(t))
    add(p, "head", -1.5 * S(t - 0.1), 0, 3 * S(t))
    for side, f in ((".L", 1), (".R", -1)):
        add(p, "upper_arm" + side, 0, -2 * f * S(t - 0.05))
        add(p, "shoulder" + side, 0, -1.5 * f * S(t))
    add(p, "cloth_front", 1.5 * S(t - 0.2))
    return p


def gait(t, stride, lift, lean, arm, elbow, bounce):
    """One walking or running cycle: the left foot is in front at t = 0."""
    p = hold()
    add(p, "spine", lean, 0, 5 * C(t))
    add(p, "chest", lean * 0.4, 0, 5 * C(t))
    add(p, "head", -lean * 1.2, 0, -7 * C(t))
    add(p, "hips", 0, 2.5 * S(t), -7 * C(t))
    for side, o in ((".L", 0.0), (".R", 0.5)):
        swing = C(t + o)
        rising = max(0.0, S(t + o - 0.5))  # the leg comes forward in the second half of its cycle
        add(p, "thigh" + side, -stride * swing - lift * 0.45 * rising)
        add(p, "shin" + side, 8 + lift * rising)
        add(p, "foot" + side, stride * 0.45 * max(0.0, -swing) * (1 - rising) - stride * 0.25 * max(0.0, swing) - 4)
        add(p, "toe" + side, -stride * 0.6 * max(0.0, -swing) * (1 - rising))
        add(p, "upper_arm" + side, arm * swing)
        add(p, "forearm" + side, -elbow - arm * 0.35 * max(0.0, -swing))
    add(p, "cloth_front", -stride * 0.55 - 5 * C(2 * t))
    add(p, "cloth_back", stride * 0.5 + 5 * C(2 * t))
    p["lift"] = bounce * (1 - C(2 * t)) / 2 if bounce else 0
    return p


def attack(t):
    """A chop from above the right shoulder: wind up, strike at 40 percent, follow through, back to the stance."""
    p = hold()
    k = lambda *v: mix(list(zip((0, 0.28, 0.42, 0.58, 1), v)), t)
    add(p, "spine", k(0, -10, 16, 20, 0), 0, k(0, -14, 14, 18, 0))
    add(p, "chest", k(0, -8, 10, 12, 0), 0, k(0, -16, 16, 20, 0))
    add(p, "hips", 0, 0, k(0, -8, 10, 12, 0))
    add(p, "head", k(0, 10, -14, -16, 0), 0, k(0, 24, -18, -24, 0))
    add(p, "upper_arm.R", k(0, -150, -62, -28, 0), k(0, 12, -4, -6, 0))
    add(p, "forearm.R", k(0, -70, -6, -10, 0))
    add(p, "hand.R", k(0, -20, 22, 25, 0))
    add(p, "upper_arm.L", k(0, -35, 25, 30, 0), k(0, -10, -12, -8, 0))
    add(p, "forearm.L", k(0, -45, -30, -20, 0))
    add(p, "thigh.L", k(0, -14, -34, -36, 0))
    add(p, "shin.L", k(0, 12, 34, 38, 0))
    add(p, "thigh.R", k(0, 12, 20, 22, 0))
    add(p, "shin.R", k(0, 14, 10, 12, 0))
    add(p, "foot.R", k(0, -8, 8, 10, 0))
    add(p, "cloth_front", k(0, -8, -26, -28, 0))
    return p


def hit(t):
    p = hold()
    k = lambda v: mix([(0, 0), (0.25, v), (1, 0)], t)
    add(p, "spine", k(-14), 0, k(10))
    add(p, "chest", k(-10), 0, k(8))
    add(p, "head", k(16), 0, k(-10))
    for side, f in ((".L", 1), (".R", -1)):
        add(p, "upper_arm" + side, k(-18), k(-14 * f))
        add(p, "forearm" + side, k(-28))
        add(p, "thigh" + side, k(-10))
        add(p, "shin" + side, k(20))
    add(p, "cloth_front", k(-14))
    return p


def death(t):
    """The knees give way, then the figure falls on its back and stays there."""
    p = hold()
    k = lambda *v: mix(list(zip((0, 0.22, 0.5, 0.78, 0.88, 1), v)), t)
    add(p, "hips", k(0, 6, -30, -88, -84, -86))
    add(p, "spine", k(0, 14, 6, -4, 2, 0))
    add(p, "chest", k(0, 10, 8, -2, 4, 0))
    add(p, "head", k(0, 18, 22, -8, 10, 4), 0, k(0, 0, 8, 14, 18, 18))
    for side, f in ((".L", 1), (".R", -1)):
        add(p, "thigh" + side, k(0, -26, -34, -20, -6, -8), k(0, -3 * f, -6 * f, -10 * f, -10 * f, -10 * f))
        add(p, "shin" + side, k(0, 52, 74, 42, 14, 16))
        add(p, "foot" + side, k(0, -20, -10, 10, 18, 18))
        add(p, "upper_arm" + side, k(0, -20, -50, -20, 4, 2), k(0, -8 * f, -24 * f, -46 * f, -52 * f, -52 * f))
        add(p, "forearm" + side, k(0, -20, -40, -16, -4, -6))
    add(p, "cloth_front", k(0, -20, -14, -4, 0, 0))
    return p


CLIPS = {  # name: (function, seconds, loops)
    "idle": (idle, 2.4, True),
    "move": (lambda t: gait(t, 26, 46, 5, 20, 8, 0), 1.0, True),
    "run": (lambda t: gait(t, 40, 82, 14, 38, 48, 0.05), 0.66, True),
    "attack": (attack, 0.9, False),
    "hit": (hit, 0.4, False),
    "death": (death, 1.6, False),
}
EXTRA = {"heal": True}  # only from the library, where one is chosen: name and whether it loops
LOOPS = {**{name: made[2] for name, made in CLIPS.items()}, **EXTRA}


def ground(body, rig, lift):
    """Move the hips so that the lowest point of the figure touches the ground."""
    hips = rig.pose.bones["hips"]
    hips.location = (0, 0, 0)
    bpy.context.view_layer.update()
    low = float(posed(body)[:, 2].min())
    hips.location = hips.bone.matrix_local.to_3x3().inverted() @ Vector((0, 0, lift - low))


def make(rig, body, height, given, gun):
    """Write every clip, from the library or by formula. Returns what came from the library."""
    rig.animation_data_create()
    seen = {}
    grip = {}
    rest(rig)
    for bone, angles in hold().items():  # an outside clip knows nothing about the weapon: the fist stays closed
        if bone.startswith("fingers"):
            turn(rig, bone, *angles)
            grip[bone] = rig.pose.bones[bone].rotation_quaternion.copy()
    for i, (name, (pose, seconds, loop)) in enumerate(CLIPS.items()):
        if name in given:
            c.tell(0.1 + 0.04 * i, f"carrying over {given[name]['title']}")
            seen[name] = retarget.clip(rig, body, name, given[name], loop, FPS, posed, grip, height if gun else 0)
            continue
        frames = round(seconds * FPS)
        action = bpy.data.actions.new(name)
        action.use_fake_user = True
        rig.animation_data.action = action
        for f in sorted({*range(0, frames + 1, 2), frames}):
            rest(rig)
            p = pose((f % frames if loop else f) / frames)
            lift = p.pop("lift", 0) * height
            for bone, angles in p.items():
                turn(rig, bone, *angles)
            ground(body, rig, lift)
            for b in rig.pose.bones:
                if b.name != "root" and b.name != "weapon_r":
                    b.keyframe_insert("rotation_quaternion", frame=f, group=b.name)
            rig.pose.bones["hips"].keyframe_insert("location", frame=f, group="hips")
        if gun:  # clips from the library turn the gun: these must turn it back
            rig.pose.bones["weapon_r"].rotation_quaternion = (1, 0, 0, 0)
            rig.pose.bones["weapon_r"].keyframe_insert("rotation_quaternion", frame=0, group="weapon_r")
        action.use_frame_range = True
        action.frame_start, action.frame_end = 0, frames
        action.use_cyclic = loop
    for name in EXTRA.keys() & given.keys():
        c.tell(0.34, f"carrying over {given[name]['title']}")
        seen[name] = retarget.clip(rig, body, name, given[name], EXTRA[name], FPS, posed, grip, height if gun else 0)
    return seen


def crossing(o):
    """Number of faces that cut through others in the current pose."""
    a = posed(o)
    v, _ = c.triangles(o)
    tree = BVHTree.FromPolygons(a.tolist(), v.tolist())
    sets = [set(t) for t in v.tolist()]
    return len({i for i, j in tree.overlap(tree) if i < j and not sets[i] & sets[j]}) / len(v)


def use(rig, action):
    rig.animation_data.action = action
    if action.slots:
        rig.animation_data.action_slot = action.slots[0]


def run(job, out):
    c.source(job, "blend")
    body, weapon, rig = bpy.data.objects[c.BODY], bpy.data.objects.get(c.WEAPON), bpy.data.objects[c.RIG]
    scene, notes = bpy.context.scene, []
    scene.render.fps = FPS
    height = job["profile"]["height"]
    if job.get("corrected"):
        notes.append("Clips corrected by hand.")
    else:
        c.tell(0.1, "writing the clips")
        given = job.get("clips") or {}
        seen = make(rig, body, height, given, weapon and job["profile"].get("weapon_hold") == "gun")
        for name, spec in given.items():
            notes.append(f"{name}: {spec['title']} ({spec['provider']}), {seen[name]['frames']} frames, {seen[name]['bones']} bones carried over.")
        if own := [n for n in CLIPS if n not in given]:
            notes.append(f"Placeholder clips made from formulas: {', '.join(own)}. Good for reading the unit in the game, not final animation.")
    shown = [o for o in (body, weapon) if o]
    wrong = canon.faults(rig)
    checks, stats, rows = [c.check("canonical skeleton", not wrong, "; ".join(wrong[:4]) or canon.NAME)], {}, []
    rest(rig)
    use(rig, bpy.data.actions[0])
    bones = {b.name for b in rig.pose.bones}
    names = [n for n in LOOPS if n in bpy.data.actions]
    checks.append(c.check("all clips", all(n in names for n in CLIPS), ", ".join(names), ", ".join(CLIPS)))
    rest(rig)
    rig.data.pose_position = "REST"
    bpy.context.view_layer.update()
    base = crossing(body)
    rig.data.pose_position = "POSE"
    for i, name in enumerate(names):
        c.tell(0.35 + 0.5 * i / len(names), f"checking {name}")
        action = bpy.data.actions[name]
        use(rig, action)
        first, last = (int(v) for v in action.frame_range)
        ends, low, cut, tiles = [], [], [], []
        for f in np.linspace(first, last, 6).round().astype(int):
            scene.frame_set(int(f))
            a = posed(body)
            low.append(float(a[:, 2].min()))
            if f in (first, last):
                ends.append(a.copy())
            if name == "death" or f != last:
                cut.append(crossing(body))
                tiles.append(c.render_views(shown, out / ".clip.webp", views=(-35,), size=320, bounds=(np.array([-0.55, -0.55, 0]) * height, np.array([0.55, 0.55, 1.15]) * height))[0])
        rows.append(np.concatenate(tiles[-5:], axis=1))
        lost = [b for b in action_bones(action) if b not in bones]
        checks.append(c.check(f"{name}: tracks", not lost and bool(action_bones(action)), f"{len(action_bones(action))} bones" + (f", unknown: {', '.join(lost)}" if lost else "")))
        if LOOPS[name]:
            jump = float(np.abs(ends[0] - ends[-1]).max())
            checks.append(c.check(f"{name}: loops", jump < 0.005, f"jump of {jump * 1000:.1f} mm"))
        checks.append(c.check(f"{name}: on the ground", min(low) > -0.02 and (name == "run" or max(low) < 0.03), f"{min(low) * 100:.1f} to {max(low) * 100:.1f} cm", None, "warning"))
        more = max(cut) - base
        checks.append(c.check(f"{name}: clipping", more < 0.03, f"{more:.1%} more faces cut through others than at rest", "3%", "warning"))
        stats[f"{name}_seconds"] = round((last - first) / FPS, 2)
    if (out / ".clip.webp").exists():
        (out / ".clip.webp").unlink()
    c.save_image(np.concatenate(rows[::-1], axis=0), out / "poses.webp")
    c.tell(0.9, "saving")
    use(rig, bpy.data.actions["idle"])
    scene.frame_set(0)
    files = c.pictures(shown, out, wire=False)
    c.export_glb([o for o in (body, weapon, rig) if o], out / "animated.glb", animations=True)
    c.save_blend(out / "animated.blend")
    return {"files": {"main": "animated.glb", "blend": "animated.blend", "poses": "poses.webp", **files}, "stats": stats, "checks": checks, "notes": notes}


def action_bones(action):
    curves = [f for layer in action.layers for strip in layer.strips for slot in action.slots
              for f in (strip.channelbag(slot).fcurves if strip.channelbag(slot) else [])]
    return sorted({f.data_path.split('"')[1] for f in curves if '"' in f.data_path})
