"""Stage 03: an even quad mesh for a character, a light hard-surface mesh for weapons, vehicles and buildings.

QuadriFlow gives a proposal, not finished character topology: it has no loops placed for elbows, knees and
shoulders. Correct the .blend by hand and import it when the deformation needs it.
"""
import math

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

import common as c

WEAPON_TRIANGLES = 2400
# A point of the source counts as lost when the new mesh is further away than NEAR times the size of the model.
NEAR, LOST = 0.012, 0.004
# Material classes, stored as the face attribute "part" for the rig: rigid armour bends differently from skin.
SKIN, METAL, SOFT = 0, 1, 2


def classify(rgb):
    """Skin is green, metal is grey, the rest is leather, cloth and hair. Cohors orcs only need this much."""
    r, g, b = rgb.T
    top, low = rgb.max(1), rgb.min(1)
    chroma = (top - low) / np.maximum(top, 1e-4)
    out = np.full(len(rgb), SOFT, np.int32)
    out[(chroma < 0.28) & (top > 0.25)] = METAL
    out[(g >= r * 0.84) & (g > b * 1.35) & (top > 0.22) & (top < 0.72)] = SKIN
    return out


def label_faces(low, high):
    v, rgb = c.face_colours(high)
    centre = c.coords(high)[v].mean(1)
    kind = classify(rgb)
    step = max(1, len(centre) // 120_000)
    tree = KDTree(len(centre[::step]))
    for i, p in enumerate(centre[::step]):
        tree.insert(p, i)
    tree.balance()
    kind = kind[::step]
    votes = np.zeros((len(low.data.polygons), 3), np.float32)
    for p in low.data.polygons:
        for _co, i, _d in tree.find_n(p.center, 7):
            votes[p.index, kind[i]] += 1
    # Even out single faces with their neighbours.
    ev = {}
    for p in low.data.polygons:
        for e in p.edge_keys:
            ev.setdefault(e, []).append(p.index)
    pairs = np.array([f for f in ev.values() if len(f) == 2])
    for _ in range(3):
        more = votes.copy()
        np.add.at(more, pairs[:, 0], votes[pairs[:, 1]] * 0.5)
        np.add.at(more, pairs[:, 1], votes[pairs[:, 0]] * 0.5)
        votes = more / more.sum(1, keepdims=True)
    part = votes.argmax(1).astype(np.int32)
    at = low.data.attributes.get("part") or low.data.attributes.new("part", "INT", "FACE")
    at.data.foreach_set("value", part)
    return part


def copy_of(o, name):
    n = o.copy()
    n.data = o.data.copy()
    n.name = n.data.name = name
    bpy.context.scene.collection.objects.link(n)
    n.data.materials.clear()
    return n


def apply(o, kind, **settings):
    m = o.modifiers.new(kind.lower(), kind)
    for k, v in settings.items():
        setattr(m, k, v)
    c.select([o])
    bpy.ops.object.modifier_apply(modifier=m.name)


def keep_large_parts(o, share):
    import bmesh

    label = c.components(len(o.data.vertices), c.edges(o))
    count = np.bincount(label)
    drop = np.isin(label, np.nonzero(count < share * count.max())[0])
    if drop.any():
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bm.verts.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[bm.verts[i] for i in np.nonzero(drop)[0]], context="VERTS")
        bm.to_mesh(o.data)
        bm.free()
    return int(drop.sum())


def sample(o, count=20000):
    a = c.coords(o)
    return a[np.random.default_rng(1).choice(len(a), min(count, len(a)), replace=False)]


def uncovered(points, o, near):
    """Share of the points that have no surface of `o` within `near`."""
    tree = BVHTree.FromPolygons(c.coords(o).tolist(), c.triangles(o)[0].tolist())
    return float(np.mean([tree.find_nearest(Vector(p), near)[0] is None for p in points]))


def outside(o, count=6000):
    """Points of the surface that can be seen from somewhere outside; the inner walls of a generated mesh do not matter."""
    tree = BVHTree.FromPolygons(c.coords(o).tolist(), c.triangles(o)[0].tolist())
    away = [Vector(d).normalized() for d in np.vstack([np.eye(3), -np.eye(3), np.array(np.meshgrid([-1, 1], [-1, 1], [-1, 1])).T.reshape(-1, 3)])]
    step = max(o.dimensions) * 1e-3
    return np.array([p for p in sample(o, count) if any(tree.ray_cast(Vector(p) + d * step, d)[0] is None for d in away)])


def body(high, triangles, notes):
    """Voxel surface, QuadriFlow, then back onto the source surface."""
    size = high.dimensions.z
    dense = copy_of(high, "Dense")
    c.weld(dense, size * 1e-6)
    apply(dense, "REMESH", mode="VOXEL", voxel_size=size / 330, adaptivity=0.0)
    keep_large_parts(dense, 0.004)
    # QuadriFlow refuses a mesh with edges near zero length. Smoothing spreads them, and centimetres keep them apart.
    apply(dense, "SMOOTH", factor=0.5, iterations=2)
    dense.data.transform(Matrix.Scale(100, 4))
    c.tell(0.35, "computing the quad mesh")
    points, near = sample(dense), 100 * size * NEAR
    apply(dense, "DECIMATE", ratio=0.25)  # QuadriFlow is faster on this and keeps thin parts better
    light, faces, best = dense.data.copy(), triangles // 2, None
    for seed in (1, 2, 3):  # the number of faces is only met roughly
        dense.data = light.copy()
        c.select([dense])
        if "FINISHED" not in bpy.ops.object.quadriflow_remesh(mode="FACES", target_faces=int(faces), seed=seed, use_mesh_symmetry=False,
                                                              use_preserve_sharp=False, use_preserve_boundary=False):
            continue
        got, lost = c.tri_count(dense), uncovered(points, dense, near)
        print(f"QuadriFlow seed {seed}: {got} triangles, {lost:.2%} of the surface lost")
        if got <= triangles * 1.05 and (best is None or lost < best[0]):
            best = (lost, dense.data.copy())
        if lost > 1.5 * LOST or (best and best[0] < LOST and got >= 0.9 * triangles):
            break  # good enough, or it cannot do this shape: other seeds and densities lose the same parts
        faces *= min(1.3, max(0.7, triangles / got * 0.99))
    if best and best[0] < LOST:
        dense.data = best[1]
    else:
        # A voxel surface would lose the same thin cloth, and has no quads either.
        notes.append("The quad mesher lost thin parts of this figure (horns, cloth), so these are triangles that follow the detail. For clean loops retopologise it by hand and import the file.")
        bpy.data.objects.remove(dense)
        return hard_surface(high, triangles)[0]
    dense.data.transform(Matrix.Scale(0.01, 4))
    keep_large_parts(dense, 0.004)
    dense.name = dense.data.name = c.BODY
    c.tell(0.6, "fitting to the source surface")
    apply(dense, "SHRINKWRAP", target=high, wrap_method="NEAREST_SURFACEPOINT", wrap_mode="ON_SURFACE")
    apply(dense, "SMOOTH", factor=0.3, iterations=1)
    apply(dense, "SHRINKWRAP", target=high, wrap_method="NEAREST_SURFACEPOINT", wrap_mode="ON_SURFACE")
    return dense


def hard_surface(high, triangles):
    """Vehicles and buildings do not bend: keep the shape and only remove triangles."""
    low = copy_of(high, c.BODY)
    c.weld(low, max(high.dimensions) * 1e-6)
    dropped = keep_large_parts(low, 0.002)
    for _ in range(2):  # a collapse can stop a little early
        now = c.tri_count(low)
        if now > triangles:
            apply(low, "DECIMATE", ratio=triangles / now, use_collapse_triangulate=True)
    return low, dropped


def normalise_weapon(o, profile):
    """Lay the weapon along Z: the grip in the origin, the head up, the edge (or the magazine) to the front (-Y)."""
    length, gun = profile["weapon_length"], profile.get("weapon_hold") == "gun"
    longest = int(np.ptp(c.coords(o), axis=0).argmax())
    if longest:  # it stands or points at the camera in the reference: lay it along X first
        o.data.transform(Matrix.Rotation(math.radians(90), 4, "Y" if longest == 2 else "Z"))
    a = c.coords(o)
    lo, hi = a.min(0), a.max(0)
    o.data.transform(Matrix.Scale(length / float(hi[0] - lo[0]), 4) @ Matrix.Translation(-((lo + hi) / 2).astype(float)))
    a = c.coords(o)
    # In the reference the weapon lies along X. The heavy end is the head: more height (Z) there.
    left, right = a[a[:, 0] < -length * 0.2], a[a[:, 0] > length * 0.2]
    head = -1 if np.ptp(left[:, 2]) > np.ptp(right[:, 2]) else 1
    if gun:  # the heavy end of a gun is its stock, and the muzzle is the head
        head = -head
    o.data.transform(Matrix.Rotation(math.radians(90 if head < 0 else -90), 4, "Y"))
    # Now the head points up (+Z); the edge, down in the picture, points to -X or +X. Turn it to the front.
    edge = -1 if head < 0 else 1
    o.data.transform(Matrix.Rotation(math.radians(90 if edge < 0 else -90), 4, "Z"))
    a = c.coords(o)
    grip = -length / 2 + length * profile.get("weapon_grip", 0.2)
    near = a[np.abs(a[:, 2] - grip) < length * 0.05]
    centre = (near.min(0) + near.max(0)) / 2 if len(near) else np.zeros(3)
    if gun and len(near):  # the hand holds the grip below the barrel, not the barrel
        centre[1] = near[:, 1].min() + 0.3 * np.ptp(near[:, 1])
    m = Matrix.Translation((-float(centre[0]), -float(centre[1]), -grip))
    o.data.transform(m)
    o.data.update()


def deviation(low, high):
    """How far the low mesh is from the source, in millimetres (95th percentile and maximum)."""
    from mathutils.bvhtree import BVHTree

    v, _ = c.triangles(high)
    tree = BVHTree.FromPolygons(c.coords(high).tolist(), v.tolist())
    a = c.coords(low)
    d = np.array([tree.find_nearest(p)[3] or 0 for p in a[:: max(1, len(a) // 6000)]]) * 1000
    lowv, _ = c.triangles(low)
    back = BVHTree.FromPolygons(a.tolist(), lowv.tolist())
    h = c.coords(high)
    e = np.array([back.find_nearest(p)[3] or 0 for p in h[:: max(1, len(h) // 12000)]]) * 1000
    return float(np.percentile(d, 95)), float(np.percentile(e, 95)), float(e.max())


def run(job, out):
    profile, notes = job["profile"], []
    budget = profile["lods"][0]
    figure = profile["kind"] == "humanoid"
    if job.get("corrected"):
        c.source(job, "")
        low = bpy.data.objects.get(c.BODY)
        if not low:
            raise ValueError(f"the corrected file has no object named {c.BODY}")
        weapon = bpy.data.objects.get(c.WEAPON)
        high = c.import_model(job["inputs"]["model"], "Source")
        matrix, placed = c.place(high, job)
        notes.append("Corrected by hand.")
    else:
        c.empty_scene()
        c.tell(0.05, "loading the generated mesh")
        high = c.import_model(job["inputs"]["model"], "Source")
        matrix, placed = c.place(high, job)
        outline = []
        if profile["kind"] == "building":
            c.tell(0.08, "taking away what nobody can see")
            outline = c.found(high)
            hidden = c.strip_inside(high)
            notes.append(f"Stands upright on a solid ground pad. Inner walls that nobody can see were {hidden:.0%} of the mesh and are gone.")
        weapon = None
        if job["inputs"].get("weapon"):
            weapon_high = c.import_model(job["inputs"]["weapon"], "WeaponSource")
            normalise_weapon(weapon_high, profile)
            weapon = copy_of(weapon_high, c.WEAPON)
            c.weld(weapon, 1e-5)
            keep_large_parts(weapon, 0.01)
            apply(weapon, "DECIMATE", ratio=min(1.0, WEAPON_TRIANGLES / c.tri_count(weapon)), use_collapse_triangulate=True)
            bpy.data.objects.remove(weapon_high)
        c.tell(0.15, "rebuilding a closed surface")
        detail = job["params"].get("topology") == "detail"
        room = budget - (c.tri_count(weapon) if weapon else 0)
        if outline:
            room -= len(outline) * 2
        low = hard_surface(high, room)[0] if detail or not figure else body(high, room, notes)
        if outline:
            colour = c.add_pad(high, outline)
            c.add_pad(low, outline, colour)
            low["pad_outline"] = outline
    notes += placed
    low["source_matrix"] = [v for row in matrix for v in row]  # the bake puts the source in exactly the same place
    if figure:
        c.tell(0.75, "labelling skin, metal and cloth")
        part = label_faces(low, high)
        c.shade(low)
    else:
        c.shade(low, 40)
    if weapon:
        c.shade(weapon, 35)
    c.tell(0.8, "checking")
    stats, checks, _ = c.health(low)
    total = c.tri_count(low) + (c.tri_count(weapon) if weapon else 0)
    near, lost, worst = deviation(low, high)
    limit = max(high.dimensions) * 1000 * 0.01
    gone = uncovered(outside(high), low, max(high.dimensions) * NEAR)
    checks = [
        c.check("triangle budget", total <= budget * 1.1, f"{total:,}", f"{budget:,}"),
        c.check("follows the source", near < limit and lost < limit, f"95% within {max(near, lost):.1f} mm; worst {worst:.0f} mm", f"{limit:.0f} mm", "warning"),
        c.check("no part is lost", gone < 2 * LOST, f"{gone:.1%} of the visible surface has no counterpart", f"{2 * LOST:.1%}"),
    ] + checks
    if figure:
        if job["params"].get("topology") != "detail":
            checks.insert(1, c.check("quads", stats["quads_percent"] >= 90, f"{stats['quads_percent']}%", "90%", "warning"))
        stats["skin_metal_soft_percent"] = [round(100 * float((part == k).mean())) for k in (SKIN, METAL, SOFT)]
    stats["size_m"] = [round(v, 2) for v in low.dimensions]
    if weapon:
        w_stats, w_checks, _ = c.health(weapon, "weapon: ")
        stats["weapon_triangles"] = w_stats["triangles"]
        checks += [k for k in w_checks if not k["ok"]]
        size = weapon.dimensions
        checks.append(c.check("weapon: size", abs(size.z / profile["weapon_length"] - 1) < 0.1 and max(size) < size.z * 1.05,
                              " x ".join(f"{v:.2f}" for v in size) + " m", f"{profile['weapon_length']} m long"))
    stats["total_triangles"] = total
    if figure and job["params"].get("topology") == "detail":
        notes.append("Triangles that follow the detail: sharper face and armour, but no even quads. It bends less cleanly and is harder to edit by hand.")
    elif figure and not job.get("corrected") and stats["quads_percent"] >= 90:
        notes.append("Automatic quad mesh: no edge loops were placed for shoulders, elbows, hips and knees. Armour is fused with the body; "
                     "it is labelled by material so that the rig can keep it rigid.")
    bpy.data.objects.remove(high)
    for old in [o for o in bpy.data.objects if o.name not in (c.BODY, c.WEAPON)]:
        bpy.data.objects.remove(old)
    shown = [low]
    if weapon:
        weapon.location = (profile["height"] * 0.42, 0, profile["weapon_length"] * 0.3)  # beside the figure, for the pictures only
        shown.append(weapon)
    bpy.context.view_layer.update()
    for o, colour in ((low, (0.72, 0.7, 0.66, 1)), (weapon, (0.55, 0.6, 0.68, 1))):
        if o:
            o.color = colour
    files = c.pictures(shown, out, mode="OBJECT")
    c.export_glb(shown, out / "lowpoly.glb")
    if weapon:
        weapon.location = (0, 0, 0)
    c.save_blend(out / "lowpoly.blend")
    return {"files": {"main": "lowpoly.glb", "blend": "lowpoly.blend", **files}, "stats": stats, "checks": checks, "notes": notes}
