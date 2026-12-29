"""Turns a clip of a foreign humanoid skeleton into a clip of CrimsonSkeleton.

Rotations are carried over as changes from the rest pose in world space, after our rest pose was turned into theirs: a
clip made for a T-pose fits a figure that was modelled in an A-pose. Only the hips move; that way is scaled by leg length.
"""
import math

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

import skeleton

ONE = Quaternion((1, 0, 0, 0))


def load(path):
    """Import an FBX, GLB or .blend file. Returns its skeleton, all new objects and the frames per second."""
    before, actions = set(bpy.data.objects), set(bpy.data.actions)
    scene, suffix = bpy.context.scene, str(path).lower().rsplit(".", 1)[-1]
    if suffix == "fbx":
        bpy.ops.wm.fbx_import(filepath=str(path), use_anim=True)
    elif suffix == "glb":
        bpy.ops.import_scene.gltf(filepath=str(path))
    elif suffix == "blend":
        with bpy.data.libraries.load(str(path)) as (there, here):
            here.objects = there.objects
        for o in here.objects:
            if o:
                scene.collection.objects.link(o)
    else:
        raise ValueError(f"cannot read .{suffix} files; use .fbx, .glb or .blend")
    new = [o for o in bpy.data.objects if o not in before]
    rigs = [o for o in new if o.type == "ARMATURE"]
    if not rigs:
        raise ValueError("the file has no skeleton")
    rig = max(rigs, key=lambda o: len(o.data.bones))
    return rig, new, [a for a in bpy.data.actions if a not in actions], scene.render.fps / scene.render.fps_base


def forget(objects, actions):
    for o in objects:
        bpy.data.objects.remove(o)
    for a in actions:
        bpy.data.actions.remove(a)


def upright(rest):
    """Rotation that makes a foreign figure stand along Z and face -Y, from its hips, head and legs."""
    up = (rest["head"].translation - rest["hips"].translation).normalized()
    left = rest["thigh.L"].translation - rest["thigh.R"].translation
    left = (left - up * left.dot(up)).normalized()
    return Matrix((left, up.cross(left), up)).to_4x4()  # rows: their left, back and up become our X, Y and Z


def sample(rig, action, fps_in, fps, trim=(0, 100), mirror=False, speed=1.0):
    """World rotations and joints of the mapped bones over time, in our axes: (rest, frames), each {bone: matrix}."""
    names = skeleton.translate([b.name for b in rig.data.bones])
    scene = bpy.context.scene
    if action:
        rig.animation_data_create().action = action
        if action.slots:
            rig.animation_data.action_slot = action.slots[0]
        first, last = action.frame_range
        first, last = first + (last - first) * trim[0] / 100, first + (last - first) * trim[1] / 100
    else:
        first = last = 0
    count = max(1, round((last - first) / fps_in / speed * fps))
    rest = {b: rig.matrix_world @ rig.data.bones[n].matrix_local for b, n in names.items()}
    turn = upright(rest)
    rest = {b: turn @ m for b, m in rest.items()}
    frames = []
    for i in range(count + 1):
        at = first + (last - first) * i / count
        scene.frame_set(math.floor(at), subframe=at - math.floor(at))
        frames.append({b: turn @ rig.matrix_world @ rig.pose.bones[n].matrix for b, n in names.items()})
    if mirror:
        rest, frames = flip(rest), [flip(f) for f in frames]
    return rest, frames


def flip(pose):
    """The same pose seen in a mirror: left and right change places."""
    m = Matrix.Diagonal((-1, 1, 1, 1))
    other = lambda b: b[:-1] + ("R" if b[-1] == "L" else "L") if b[-2:] in (".L", ".R") else b
    return {other(b): m @ p @ m for b, p in pose.items()}


def turned(m):
    return m.to_3x3().normalized().to_quaternion()


def joint_direction(rest, bone):
    to = skeleton.TOWARDS.get(bone)
    return (rest[to].translation - rest[bone].translation).normalized() if to in rest else None


def solve(rig, rest, frames, loop, in_place):
    """Local rotations of our bones, the way of the hips and the height of the lower foot over the ground, for each frame."""
    bones = list(rig.data.bones)  # parents come before their children
    ours = {b.name: b.matrix_local for b in bones}
    aim = {}
    for b in rest:
        if b in ours:
            d = joint_direction(rest, b)
            aim[b] = joint_direction(ours, b).rotation_difference(d) if d else ONE
    legs = lambda pose: pose["hips"].translation.z - pose["foot.L"].translation.z
    scale = legs(ours) / max(1e-6, legs(rest))
    back = {b: turned(m).inverted() for b, m in rest.items()}
    poses, way = [], []
    for f in frames:
        world, local = {}, {}
        change = {b: turned(f[b]) @ back[b] for b in aim}
        cloth = [math.degrees(math.atan2(d.y, -d.z)) for s in (".L", ".R") for d in [f[f"shin{s}"].translation - f[f"thigh{s}"].translation]]
        for b in bones:
            base = turned(ours[b.name])
            follow = world[b.parent.name] @ turned(ours[b.parent.name]).inverted() @ base if b.parent else base
            if b.name in change:
                world[b.name] = change[b.name] @ aim[b.name] @ base
                local[b.name] = follow.inverted() @ world[b.name]
            else:
                swing = {"cloth_front": min(0, *cloth), "cloth_back": max(0, *cloth)}.get(b.name, 0) * 0.6
                q = Quaternion((1, 0, 0), math.radians(swing))
                local[b.name] = base.inverted() @ q @ base
                world[b.name] = follow @ local[b.name]
        poses.append(local)
        way.append((f["hips"].translation - rest["hips"].translation) * scale)
    a = np.array([v[:] for v in way])
    feet = [b for b in ("foot.L", "foot.R", "toe.L", "toe.R") if b in rest]
    air = np.array([min(f[b].translation.z - rest[b].translation.z for b in feet) for f in frames]) * scale
    air = np.maximum(0, air - np.percentile(air, 20))  # the other figure's own stance may be a little off the ground
    a[:, :2] -= a[0, :2]
    if in_place and len(a) > 1:
        a[:, :2] -= np.linspace(0, 1, len(a))[:, None] * a[-1, :2]  # the way that the game walks for it; the sway stays
    if loop and len(poses) > 4:  # end where it began
        n = max(2, len(poses) // 6)
        for i in range(n + 1):
            k, t = len(poses) - 1 - n + i, i / n
            t = t * t * (3 - 2 * t)
            poses[k] = {b: q.slerp(poses[0][b], t) for b, q in poses[k].items()}
            a[k] = a[k] * (1 - t) + a[0] * t
            air[k] = air[k] * (1 - t) + air[0] * t
    return poses, a, air


def both_hands(frames, rest):
    """Whether the clip is made for something held with both hands: they stay close and at the same distance."""
    if not all(b in rest for b in ("hand.L", "hand.R", "hips")):
        return False
    apart = np.array([(f["hand.L"].translation - f["hand.R"].translation).length for f in frames]) / rest["hips"].translation.z
    return bool(apart.mean() < 0.6 and apart.std() < 0.04)


def hold_gun(rig, height):
    """Lay the gun in both hands: its barrel towards the left hand and a little to the front, then the left hand onto it.
    The arms of our figures are set wider than those of the figure that the clip was made for."""
    p = rig.pose.bones
    hand, gun, chest = p["hand.L"], p["weapon_r"], p["chest"]
    gun.rotation_quaternion = ONE
    bpy.context.view_layer.update()
    front = turned(chest.matrix) @ turned(chest.bone.matrix_local).inverted() @ Vector((0, -1, 0))
    ahead = (((hand.tail + hand.head) / 2 - gun.head).normalized() + 0.5 * front).normalized()
    up = Vector((0, 0, 1)) + 0.3 * front
    up = (up - ahead * up.dot(ahead)).normalized()
    aimed = Matrix((up.cross(ahead), -ahead, up)).transposed().to_quaternion()  # at rest it points to -Y with its top up
    gun.rotation_quaternion = turned(gun.matrix).inverted() @ aimed @ turned(gun.bone.matrix_local)

    upper, fore = p["upper_arm.L"], p["forearm.L"]
    kept = turned(hand.matrix)
    s, e, w = upper.head.copy(), fore.head.copy(), hand.head.copy()
    a, b = (e - s).length, (w - e).length
    to = gun.head + ahead * 0.17 * height - (hand.tail - hand.head) / 2 - up * 0.01 * height - s
    far = min(max(to.length, abs(a - b) + 1e-4), (a + b) * 0.995)
    way = to.normalized()
    side = (e - s) - way * (e - s).dot(way)  # the elbow stays on the side where the clip has it
    along = (a * a + far * far - b * b) / (2 * far)
    elbow = s + way * along + side.normalized() * math.sqrt(max(0.0, a * a - along * along))
    for bone, now, then in ((upper, e - s, elbow - s), (fore, None, s + way * far - elbow)):
        now = now or hand.head - fore.head
        bone.rotation_quaternion = bone.rotation_quaternion @ (turned(bone.matrix).inverted() @ now.rotation_difference(then) @ turned(bone.matrix))
        bpy.context.view_layer.update()
    hand.rotation_quaternion = hand.rotation_quaternion @ (turned(hand.matrix).inverted() @ kept)


def write(rig, body, name, poses, way, air, posed, grip, loop, gun):
    """Key the clip and set it on the ground. Our legs are not the other figure's, so in every frame the lowest point is as
    high as it should be: planted feet stay planted, and only a runner leaves the ground."""
    rig.animation_data_create()
    action = bpy.data.actions.new(name)
    action.use_fake_user = True
    rig.animation_data.action = action
    hips = rig.pose.bones["hips"]
    into = hips.bone.matrix_local.to_3x3().inverted()
    low = []
    for f, pose in enumerate(poses):
        for b in rig.pose.bones:
            b.rotation_mode = "QUATERNION"
            b.rotation_quaternion = grip.get(b.name) or pose[b.name]
        rig.pose.bones["weapon_r"].rotation_quaternion = ONE
        hips.location = into @ Vector(way[f])
        bpy.context.view_layer.update()
        low.append(float(posed(body)[:, 2].min()))
        if gun:
            hold_gun(rig, gun)
        if f == 0 or gun:
            rig.pose.bones["weapon_r"].keyframe_insert("rotation_quaternion", frame=f, group="weapon_r")
        for b in rig.pose.bones:
            if b.name not in ("root", "weapon_r"):
                b.keyframe_insert("rotation_quaternion", frame=f, group=b.name)
    for f in range(len(poses)):
        # Only a runner has both feet in the air. The joints of the other figure's feet overstate it, so there is a limit.
        lift = (min(float(air[f]), 0.04 * rig.dimensions.z) if name == "run" else 0.0) - low[f]
        hips.location = into @ (Vector(way[f]) + Vector((0, 0, lift)))
        hips.keyframe_insert("location", frame=f, group="hips")
    action.use_frame_range = True
    action.frame_start, action.frame_end = 0, len(poses) - 1
    action.use_cyclic = loop
    return action


def clip(rig, body, slot, spec, loop, fps, posed, grip, gun=0):
    """Read the clip in `spec` and store it as the action `slot`. `gun` is the height of a figure that
    holds a gun, else 0. Returns what a reviewer wants to know."""
    scene = bpy.context.scene
    foreign, objects, actions, fps_in = load(spec["file"])
    try:
        action = foreign.animation_data.action if foreign.animation_data else None
        action = action or max(actions, key=lambda a: a.frame_range[1] - a.frame_range[0], default=None)
        if not action or action.frame_range[1] - action.frame_range[0] < 2:
            raise ValueError(f"{slot}: the file has a skeleton but no movement")
        rest, frames = sample(foreign, action, fps_in, fps, spec.get("trim") or (0, 100), bool(spec.get("mirror")), float(spec.get("speed") or 1))
    finally:
        scene.render.fps, scene.render.fps_base = fps, 1
        scene.frame_set(0)
        forget(objects, [a for a in actions if a.name in bpy.data.actions])
    poses, way, air = solve(rig, rest, frames, loop, bool(spec.get("in_place", loop)))
    held = gun if gun and both_hands(frames, rest) else 0
    write(rig, body, slot, poses, way, air, posed, grip, loop, held)
    return {"frames": len(poses) - 1, "bones": len(rest)}
