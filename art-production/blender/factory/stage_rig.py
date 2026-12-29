"""Stage 05: a game skeleton of 27 bones fitted to the figure, skin weights, rigid armour and the weapon in the hand.

The matching Rigify metarig is fitted too and stays hidden in the .blend: an animator can generate the full control rig
from it. The game skeleton does not need it.
"""
import math

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

import common as c
import retarget
import skeleton as canon

METAL = 1


def surface(o, count=60000):
    """Points spread evenly over the surface, so that a light mesh is measured as well as a dense one."""
    v, _ = c.triangles(o)
    t = c.coords(o)[v]
    area = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1)
    rng = np.random.default_rng(1)
    t = t[rng.choice(len(t), count, p=area / area.sum())]
    u = np.sqrt(rng.random((count, 1)))
    w = rng.random((count, 1))
    return t[:, 0] * (1 - u) + t[:, 1] * u * (1 - w) + t[:, 2] * u * w


def slices(a, height):
    """For each height the separate stretches of the figure along X: [(z, [(centre, left, right, y), ...])]."""
    out = []
    for z in np.arange(0.03, 0.70, 0.01) * height:
        p = a[np.abs(a[:, 2] - z) < 0.008 * height]
        p = p[p[:, 0].argsort()]
        if len(p) < 6:
            continue
        cuts = np.flatnonzero(np.diff(p[:, 0]) > 0.018 * height) + 1
        out.append((z / height, [(float((g[0, 0] + g[-1, 0]) / 2), float(g[0, 0]), float(g[-1, 0]), float((g[:, 1].min() + g[:, 1].max()) / 2))
                                 for g in np.split(p, cuts) if len(g) >= 3]))
    return out


def landmarks(a, height):
    """Joint positions of the left side (+X) of a figure in A-pose, from both sides together, plus the centre line."""
    arms, legs = [], []
    for z, parts in slices(a, height):
        left, right = [p for p in parts if p[0] > 0], [p for p in parts if p[0] < 0]
        if not left or not right:
            continue
        x, y = (left[-1][0] - right[0][0]) / 2, (left[-1][3] + right[0][3]) / 2
        if 0.28 < z < 0.62 and len(parts) >= 3 and x > 0.17 * height:
            arms.append((z * height, x, y))
        if z < 0.24 and len(parts) == 2:
            legs.append((z * height, x, y))
    if len(arms) < 6 or len(legs) < 4:
        raise ValueError(f"the figure does not stand in an A-pose with free arms and legs (arm slices {len(arms)}, leg slices {len(legs)})")
    arms, legs = np.array(arms), np.array(legs)
    tip = arms[0]
    fit = [np.polyfit(arms[:, 0], arms[:, i], 1) for i in (1, 2)]
    arm = lambda z: Vector((float(np.polyval(fit[0], z)), float(np.polyval(fit[1], z)), z))
    H = height
    shoulder = arm(0.735 * H)
    shoulder.x = min(shoulder.x, 0.165 * H)
    hand_end = Vector((float(tip[1]), float(tip[2]), float(tip[0])))
    length = (shoulder - hand_end).length
    towards = lambda t: shoulder.lerp(hand_end, t)
    leg = lambda z: Vector((float(np.interp(z, legs[:, 0], legs[:, 1])), float(np.interp(z, legs[:, 0], legs[:, 2])), z))
    ankle, knee = leg(0.065 * H), leg(0.265 * H)
    # The foot is longer in front: the ankle stands above the heel, not above the middle.
    foot = a[(a[:, 2] < 0.04 * H) & (a[:, 0] > 0)]
    heel, toe = float(foot[:, 1].max()), float(foot[:, 1].min())
    ankle.y = heel - 0.32 * (heel - toe)
    torso = a[(np.abs(a[:, 0]) < 0.05 * H) & (np.abs(a[:, 2] - 0.62 * H) < 0.03 * H)]
    y = float((torso[:, 1].min() + torso[:, 1].max()) / 2) if len(torso) else 0.0
    head = a[(np.abs(a[:, 0]) < 0.05 * H) & (np.abs(a[:, 2] - 0.89 * H) < 0.02 * H)]
    hy = float(np.percentile(head[:, 1], 45)) if len(head) else y
    hip = Vector((ankle.x * 0.62, y, 0.475 * H))
    knee = Vector((knee.x, (hip.y + ankle.y) / 2 - 0.015 * H, knee.z))
    elbow = towards(0.45) + Vector((0, 0.012 * H, 0))
    return {
        "hips": Vector((0, y, 0.50 * H)), "spine": Vector((0, y, 0.575 * H)), "chest": Vector((0, y, 0.655 * H)),
        "neck": Vector((0, (y + hy) / 2 + 0.01 * H, 0.795 * H)), "head": Vector((0, hy, 0.85 * H)), "crown": Vector((0, hy, 0.985 * H)),
        "collar": Vector((0.03 * H, y, 0.755 * H)), "shoulder": shoulder, "elbow": elbow, "wrist": towards(0.76),
        "knuckles": towards(0.885), "hand_end": hand_end, "hip": hip, "knee": knee, "ankle": ankle,
        "ball": Vector((ankle.x, toe + 0.30 * (heel - toe), 0.02 * H)), "toe": Vector((ankle.x, toe, 0.015 * H)), "arm_length": length,
    }


def skeleton(m, height, a):
    """Build the armature. Bones are named by side as Blender and Rigify expect (.L, .R)."""
    arm = bpy.data.armatures.new(c.RIG)
    rig = bpy.data.objects.new(c.RIG, arm)
    bpy.context.scene.collection.objects.link(rig)
    c.select([rig])
    bpy.ops.object.mode_set(mode="EDIT")
    flip = lambda v: Vector((-v.x, v.y, v.z))

    def bone(name, head, tail, parent=None, deform=True):
        b = arm.edit_bones.new(name)
        b.head, b.tail, b.use_deform = head, tail, deform
        b.parent = arm.edit_bones[parent] if parent else None
        return b
    bone("root", Vector((0, 0, 0)), Vector((0, 0.12 * height, 0)), deform=False)
    bone("hips", m["hips"], m["spine"], "root")
    bone("spine", m["spine"], m["chest"], "hips")
    bone("chest", m["chest"], m["neck"], "spine")
    bone("neck", m["neck"], m["head"], "chest")
    bone("head", m["head"], m["crown"], "neck")
    for side, f in ((".L", lambda v: v), (".R", flip)):
        chain = [("shoulder", "collar", "shoulder", "chest"), ("upper_arm", "shoulder", "elbow", "shoulder"), ("forearm", "elbow", "wrist", "upper_arm"),
                 ("hand", "wrist", "knuckles", "forearm"), ("fingers", "knuckles", "hand_end", "hand"), ("thigh", "hip", "knee", "hips"),
                 ("shin", "knee", "ankle", "thigh"), ("foot", "ankle", "ball", "shin"), ("toe", "ball", "toe", "foot")]
        for name, head, tail, parent in chain:
            bone(name + side, f(m[head]), f(m[tail]), parent if parent in ("chest", "hips") else parent + side)
    # Hanging cloth in front and behind: one bone each, from the belt to its lower edge.
    mid = a[(np.abs(a[:, 0]) < 0.03 * height) & (a[:, 2] > 0.15 * height) & (a[:, 2] < 0.46 * height)]
    for name, pick in (("cloth_front", mid[mid[:, 1] < m["hips"].y] if len(mid) else mid), ("cloth_back", mid[mid[:, 1] > m["hips"].y] if len(mid) else mid)):
        if len(pick) > 8 and np.ptp(pick[:, 2]) > 0.06 * height:
            y = float(np.median(pick[:, 1]))
            bone(name, Vector((0, y, 0.47 * height)), Vector((0, y, float(pick[:, 2].min()))), "hips")
    grip = m["wrist"].lerp(m["knuckles"], 0.95)
    grip = flip(grip) + Vector((0.012 * height, -0.012 * height, 0))  # from the back of the hand into the palm
    bone("weapon_r", grip, grip + Vector((0, -0.08 * height, 0)), "hand.R", deform=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    for p in rig.pose.bones:
        p.rotation_mode = "QUATERNION"
    return rig


def metarig(m, height, notes):
    """Rigify's basic human, moved onto the same joints."""
    try:
        import addon_utils
        addon_utils.enable("rigify", default_set=True)
        bpy.ops.object.armature_basic_human_metarig_add()
        meta = bpy.context.view_layer.objects.active
        meta.name = meta.data.name = "Rigify metarig"
        bpy.ops.object.mode_set(mode="EDIT")
        eb = meta.data.edit_bones
        flip = lambda v: Vector((-v.x, v.y, v.z))
        spine = ["spine", "spine.001", "spine.002", "spine.003", "spine.004", "spine.005", "spine.006"]
        line = [m["hips"], m["spine"], m["chest"], m["chest"].lerp(m["neck"], 0.5), m["neck"], m["neck"].lerp(m["head"], 0.5), m["head"], m["crown"]]
        for name, h, t in zip(spine, line, line[1:]):
            if name in eb:
                eb[name].head, eb[name].tail = h, t
        for side, f in ((".L", lambda v: v), (".R", flip)):
            for name, h, t in (("shoulder", "collar", "shoulder"), ("upper_arm", "shoulder", "elbow"), ("forearm", "elbow", "wrist"), ("hand", "wrist", "knuckles"),
                               ("thigh", "hip", "knee"), ("shin", "knee", "ankle"), ("foot", "ankle", "ball"), ("toe", "ball", "toe")):
                if name + side in eb:
                    eb[name + side].head, eb[name + side].tail = f(m[h]), f(m[t])
            for name in ("heel.02", "breast", "pelvis"):
                if b := eb.get(name + side):
                    move = f(m["ankle"] if name == "heel.02" else m["chest"] if name == "breast" else m["hips"]) - b.head
                    if name == "heel.02":
                        move.z = -b.head.z
                    b.head, b.tail = b.head + move, b.tail + move
        bpy.ops.object.mode_set(mode="OBJECT")
        meta.hide_render = True
        meta.hide_set(True)
        return meta
    except Exception as e:  # an extra for animators; the game rig does not depend on it
        if bpy.context.object and bpy.context.object.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        notes.append(f"The Rigify metarig could not be added: {e}")
        return None


def weights(o, names):
    w = np.zeros((len(o.data.vertices), len(names)), np.float32)
    at = {g.index: names.index(g.name) for g in o.vertex_groups if g.name in names}
    for v in o.data.vertices:
        for g in v.groups:
            if g.group in at:
                w[v.index, at[g.group]] = g.weight
    return w


def set_weights(o, names, w):
    """Store the four strongest influences of every vertex, normalised."""
    order = np.argsort(-w, axis=1)
    np.put_along_axis(w, order[:, 4:], 0, axis=1)
    w[w < 0.01] = 0
    w /= np.maximum(w.sum(1, keepdims=True), 1e-8)
    o.vertex_groups.clear()
    for i, name in enumerate(names):
        g = o.vertex_groups.new(name=name)
        used = np.flatnonzero(w[:, i])
        for v in used:
            g.add([int(v)], float(w[v, i]), "REPLACE")
    return w


def rigid_armour(o, names, w):
    """Metal plates keep their shape: each connected plate moves with one set of weights."""
    at = o.data.attributes.get("part")
    if not at:
        return w, 0
    part = np.empty(len(o.data.polygons), np.int32)
    at.data.foreach_get("value", part)
    metal = np.zeros(len(o.data.vertices), bool)
    for p in o.data.polygons:
        if part[p.index] == METAL:
            metal[list(p.vertices)] = True
    e = c.edges(o)
    label = c.components(len(metal), e[metal[e].all(1)])
    plates = 0
    fixed = np.zeros(len(metal), bool)
    for i in np.unique(label[metal]):
        mine = np.flatnonzero((label == i) & metal)
        if len(mine) < 24:
            continue
        mean = w[mine].mean(0)
        if mean.max() < 0.5:  # it spans several limbs, so it has to bend
            continue
        mean[mean < 0.15] = 0
        w[mine] = mean / mean.sum()
        fixed[mine] = True
        plates += 1
    # Soften the seam on the side of the cloth and skin only.
    for _ in range(2):
        s, n = w.copy(), np.ones(len(w), np.float32)
        for a, b in ((0, 1), (1, 0)):
            np.add.at(s, e[:, a], w[e[:, b]])
            np.add.at(n, e[:, a], 1)
        w = np.where(fixed[:, None], w, s / n[:, None])
    return w, plates


ARM = ("forearm", "hand", "fingers")
LEG = ("hips", "thigh", "shin", "foot", "toe", "cloth")


def part_limbs(o, names, w):
    """Where a hand hangs beside a holster or a pouch, the mesh often joins them with a few faces, and the first raised arm pulls them into
    a string. Every vertex follows either the arm or the leg, and the edges between the two go."""
    arm, leg = (w[:, [n.startswith(side) for n in names]].sum(1) for side in (ARM, LEG))
    with_arm = arm > leg
    for mine, other in ((with_arm, LEG), (~with_arm & (leg > 0), ARM)):
        w[np.ix_(mine, [n.startswith(other) for n in names])] = 0
    e = c.edges(o)
    cut = (with_arm[e[:, 0]] & (leg > arm)[e[:, 1]]) | (with_arm[e[:, 1]] & (leg > arm)[e[:, 0]])
    if cut.any():
        b = bmesh.new()
        b.from_mesh(o.data)
        b.verts.ensure_lookup_table()
        between = [b.edges.get((b.verts[i], b.verts[j])) for i, j in e[cut].tolist()]
        bmesh.ops.delete(b, geom=between, context="EDGES_FACES")
        b.to_mesh(o.data)
        b.free()
        o.data.update()
    return w, int(cut.sum())


POSES = {
    "arms up": {"upper_arm.L": (0, -75, 0), "upper_arm.R": (0, 75, 0), "forearm.L": (0, -30, 0), "forearm.R": (0, 30, 0)},
    "squat": {"thigh.L": (-75, 0, 0), "thigh.R": (-75, 0, 0), "shin.L": (95, 0, 0), "shin.R": (95, 0, 0), "foot.L": (-20, 0, 0), "foot.R": (-20, 0, 0), "spine": (18, 0, 0),
              "cloth_front": (-45, 0, 0)},
    "twist": {"spine": (0, 0, 25), "chest": (0, 0, 25), "head": (0, 0, 20), "upper_arm.R": (-70, 0, 0), "forearm.R": (-60, 0, 0), "upper_arm.L": (35, 0, 0)},
    "stride": {"thigh.L": (-40, 0, 0), "shin.L": (20, 0, 0), "thigh.R": (30, 0, 0), "shin.R": (35, 0, 0), "upper_arm.R": (-35, 0, 0), "forearm.R": (-40, 0, 0), "upper_arm.L": (30, 0, 0)},
}


def turn(rig, name, x=0.0, y=0.0, z=0.0):
    """Rotate a bone by degrees about the axes of the figure, not its own: +X bends the leg back, the spine forward."""
    p = rig.pose.bones.get(name)
    if p:
        rest = p.bone.matrix_local.to_3x3()
        q = Matrix.Rotation(math.radians(z), 3, "Z") @ Matrix.Rotation(math.radians(y), 3, "Y") @ Matrix.Rotation(math.radians(x), 3, "X")
        p.rotation_quaternion = (rest.inverted() @ q @ rest).to_quaternion()


def rest(rig):
    for p in rig.pose.bones:
        p.rotation_quaternion = (1, 0, 0, 0)
        p.location = (0, 0, 0)


def posed(o):
    e = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    a = np.empty(len(e.data.vertices) * 3, np.float32)
    e.data.vertices.foreach_get("co", a)
    return a.reshape(-1, 3)


def stretch(o, rig, base, e):
    """Share of edges that a pose stretches to more than 2.5 times their length."""
    bpy.context.view_layer.update()
    a = posed(o)
    long = np.linalg.norm(a[e[:, 0]] - a[e[:, 1]], axis=1) / np.maximum(base, 0.002)
    return float((long > 2.5).mean())


def outside_landmarks(m, joints):
    """Our joints, moved to where the outside rigger put them; both sides together, so that the figure stays even."""
    def both(name):
        l, r = joints[name + ".L"], joints[name + ".R"]
        return Vector(((l.x - r.x) / 2, (l.y + r.y) / 2, (l.z + r.z) / 2))
    out = {**m, **{k: both(b) for k, b in (("shoulder", "upper_arm"), ("elbow", "forearm"), ("wrist", "hand"), ("hip", "thigh"), ("knee", "shin"), ("ankle", "foot"))}}
    out["knuckles"] = out["wrist"].lerp(m["hand_end"], 0.48)
    return out


def outside_rig(path, body_file, height):
    """Read a figure that was rigged elsewhere: its joints and skin in our place and size. Units and place may differ."""
    foreign, objects, actions, _ = retarget.load(path)
    names = canon.translate([b.name for b in foreign.data.bones])
    foreign.data.pose_position = "REST"
    bpy.context.view_layer.update()
    turn = retarget.upright({b: foreign.matrix_world @ foreign.data.bones[n].matrix_local for b, n in names.items()})
    skins = [o for o in objects if o.type == "MESH" and o.vertex_groups]
    if not skins:
        raise ValueError("the rigged file has no skinned mesh: download it with its skin")
    points, faces, share, at = [], [], [], 0
    used = sorted({b for o in skins for g in o.vertex_groups if (b := canon.owner(g.name))})
    for o in skins:
        v, _ = c.triangles(o)
        world = turn @ o.matrix_world
        points.append(np.array([world @ x.co for x in o.data.vertices]))
        faces.append(v + at)
        at += len(o.data.vertices)
        w = np.zeros((len(o.data.vertices), len(used)), np.float32)
        to = {g.index: used.index(b) for g in o.vertex_groups if (b := canon.owner(g.name))}
        for x in o.data.vertices:
            for g in x.groups:
                if g.group in to:
                    w[x.index, to[g.group]] += g.weight
        share.append(w)
    points, faces, share = np.concatenate(points), np.concatenate(faces), np.concatenate(share)
    lo, hi = points.min(0), points.max(0)
    plain = retarget_target(body_file)
    size = (plain[1][2] - plain[0][2]) / (hi[2] - lo[2])
    move = lambda p: (np.asarray(p) - [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]]) * size + [(plain[0][0] + plain[1][0]) / 2, (plain[0][1] + plain[1][1]) / 2, plain[0][2]]
    joints = {b: Vector(move((turn @ foreign.matrix_world @ foreign.data.bones[n].matrix_local).translation)) for b, n in names.items()}
    retarget.forget(objects, actions)
    return joints, (move(points), faces, share, used)


def retarget_target(body_file):
    """Bounds of the plain body that was sent out."""
    o = c.import_model(body_file, "RigBody")
    a = c.coords(o)
    bpy.data.objects.remove(o)
    return a.min(0), a.max(0)


def outside_weights(at, names, w, skin):
    """Skin weights of the nearest place on the outside figure. Hanging cloth keeps its own bones."""
    points, faces, share, used = skin
    tree = BVHTree.FromPolygons(points.tolist(), faces.tolist())
    new = np.zeros_like(w)
    column = [names.index(b) if b in names else -1 for b in used]
    for i, p in enumerate(at):
        hit, _, f, _ = tree.find_nearest(Vector(p))
        a, b, d = faces[f]
        t = np.linalg.norm(points[[a, b, d]] - np.array(hit), axis=1)
        t = 1 / np.maximum(t, 1e-5)
        mixed = (share[[a, b, d]] * (t / t.sum())[:, None]).sum(0)
        for k, j in enumerate(column):
            if j >= 0:
                new[i, j] = mixed[k]
    cloth = np.array([n.startswith("cloth") for n in names])
    keep = w[:, cloth].sum(1, keepdims=True)
    new = new / np.maximum(new.sum(1, keepdims=True), 1e-8) * (1 - keep)
    new[:, cloth] = w[:, cloth]
    return new


def run(job, out):
    height, notes = job["profile"]["height"], []
    c.source(job, "blend")
    body, weapon = bpy.data.objects[c.BODY], bpy.data.objects.get(c.WEAPON)
    a = c.coords(body)
    by_hand = bpy.data.objects.get(c.RIG) if job.get("corrected") else None
    if by_hand:
        rig = by_hand
        notes.append("Rig corrected by hand.")
        plates = 0
    else:
        c.tell(0.1, "finding the joints")
        points = surface(body)
        m = landmarks(points, height)
        skin = None
        if job["inputs"].get("rigged"):
            c.tell(0.15, "reading the outside rig")
            joints, skin = outside_rig(job["inputs"]["rigged"], job["inputs"]["body"], height)
            far = max((joints[b + ".L"] - m[k]).length for b, k in (("forearm", "elbow"), ("shin", "knee"), ("hand", "wrist"))) / height
            m = outside_landmarks(m, joints)
            notes.append(f"Joints and skin weights from {job.get('provider', 'an outside rigger')}, carried over to {canon.NAME}; its joints lie up to {far:.0%} of the height from the measured ones.")
        rig = skeleton(m, height, points)
        metarig(m, height, notes)
        c.tell(0.3, "computing skin weights")
        c.select([body, rig], rig)
        bpy.ops.object.parent_set(type="ARMATURE_AUTO")
        names = [b.name for b in rig.data.bones if b.use_deform]
        w = weights(body, names)
        empty = w.sum(1) < 1e-4
        if empty.any():  # heat weighting gives up on some places: take the nearest bone there
            notes.append(f"{empty.mean():.1%} of the vertices got the weight of the nearest bone, because the automatic weights left them out.")
            seg = [(np.array(rig.data.bones[n].head_local), np.array(rig.data.bones[n].tail_local)) for n in names]
            p, dist = a[empty], []
            for h, t in seg:
                f = np.clip(((p - h) @ (t - h)) / ((t - h) @ (t - h)), 0, 1)[:, None]
                dist.append(np.linalg.norm(p - (h + f * (t - h)), axis=1))
            w[np.flatnonzero(empty), np.argmin(dist, axis=0)] = 1
        if skin:
            w = outside_weights(a, names, w, skin)
        w, plates = rigid_armour(body, names, w)
        w, cut = part_limbs(body, names, w)
        if cut:
            notes.append(f"{cut} edges between an arm and a leg or the belt were cut, so that nothing is pulled into a string.")
        set_weights(body, names, w)
        if weapon:
            weapon.parent = rig
            weapon.parent_type = "BONE"
            weapon.parent_bone = "weapon_r"
            bpy.context.view_layer.update()
            grip = rig.data.bones["weapon_r"].head_local
            # Head of the weapon to the front, its edge down.
            weapon.matrix_world = Matrix.Translation(grip) @ Matrix.Rotation(math.radians(90), 4, "X")
    c.tell(0.6, "testing the deformation")
    names = [b.name for b in rig.data.bones if b.use_deform]
    w = weights(body, names)
    e = c.edges(body)
    base = np.linalg.norm(a[e[:, 0]] - a[e[:, 1]], axis=1)
    shown = [o for o in (body, weapon) if o]
    tiles, worst = [], {}
    rest(rig)
    files = c.pictures(shown, out, wire=False)
    for name, pose in POSES.items():
        rest(rig)
        for b, angles in pose.items():
            turn(rig, b, *angles)
        worst[name] = stretch(body, rig, base, e)
        tiles.append(c.render_views(shown, out / ".pose.webp", views=(-25,), size=640)[0])
    (out / ".pose.webp").unlink()
    c.save_image(np.concatenate(tiles, axis=1), out / "poses.webp")
    rest(rig)
    bpy.context.view_layer.update()
    most = int((w > 0).sum(1).max())
    lost = int((w.sum(1) < 0.99).sum())
    bad = max(worst, key=worst.get)
    wrong = canon.faults(rig)
    checks = [
        c.check("canonical skeleton", not wrong, "; ".join(wrong[:4]) or canon.NAME),
        c.check("bones", len(rig.data.bones) <= 40, len(rig.data.bones), 40),
        c.check("every vertex follows a bone", lost == 0, f"{lost} without full weight"),
        c.check("influences per vertex", most <= 4, most, 4),
        c.check("deformation", worst[bad] < 0.01, f"{worst[bad]:.1%} of edges tear in the pose “{bad}”", "1%", "warning"),
        c.check("weapon socket", "weapon_r" in rig.data.bones, "weapon_r on the right hand"),
    ]
    c.tell(0.85, "saving")
    c.export_glb([o for o in (body, weapon, rig) if o], out / "rigged.glb")
    c.save_blend(out / "rigged.blend")
    if not by_hand and not job["inputs"].get("rigged"):
        notes.append("Automatic weights. Look at shoulders, hips and the skirt plates in the test poses; the hands have one bone for all fingers.")
    return {"files": {"main": "rigged.glb", "blend": "rigged.blend", "poses": "poses.webp", **files},
            "stats": {"bones": len(rig.data.bones), "rigid_plates": plates, "stretched_edges_percent": {k: round(100 * v, 2) for k, v in worst.items()}},
            "checks": checks, "notes": notes}
