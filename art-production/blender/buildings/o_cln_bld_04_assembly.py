"""O-CLN-BLD-04 Warehouse: assemble the building from library parts (component pipeline stage 9).

Reads art-production/buildings/o-cln-bld-04/components.toml, builds each part with its library
generator, textures it (library.texture), places it, and files it in a collection per hierarchy
node. Editable result in Blender; build(export=True) also joins a game GLB.
Run inside Blender: import buildings.o_cln_bld_04_assembly as a; a.build()
"""
import math
import os
import tomllib

import bpy
from mathutils import Euler, Matrix, Vector

import kit
from library import cask, crate, door, hoist, mass, organic, rack, texture, timber
from library.common import bezier

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
SPEC = os.path.join(ROOT, "buildings/o-cln-bld-04/components.toml")
GROUP = {  # hierarchy node per inventory ID prefix
    "CMP-01": "PAD", "CMP-02": "PAD", "CMP-03/04": "MASS", "CMP-05": "MASS",
    "CMP-06": "FRAME", "CMP-07": "FRAME", "CMP-08": "FRAME", "CMP-09": "FRAME", "CMP-10": "FRAME",
    "CMP-11": "FRAME", "CMP-12": "FRAME", "CMP-13": "FRAME", "CMP-15/16": "ENTRANCE", "CMP-17": "ENTRANCE",
    "CMP-18": "ORNAMENT", "CMP-19": "ORNAMENT", "CMP-20": "ORNAMENT", "CMP-21": "ORNAMENT", "CMP-22": "ORNAMENT",
    "CMP-23..27": "HOIST", "CMP-28": "HOIST", "CMP-29": "PROPS", "CMP-30": "PROPS", "CMP-31": "PROPS",
    "CMP-32": "PROPS", "CMP-33": "PROPS",
}


# ---- parts found while assembling (not in the first inventory pass) -------------------------
def strut(p0, p1, w=0.22, material="dwood"):
    """LIB-CLN-TIMBER between two points (posts, rafters, lintel, roof beams)."""
    kit.reset("clans")
    hoist._beam_between(p0, p1, w, material, "strut")
    return kit.finish("strut", max_tris=40)


def deck(x0, x1, y0, y1, z0, z1, rise=0.0, planks=0):
    """CMP-12 plank deck. `rise`: the back edge (y1) is that much higher than the front (shed roof,
    as in the hero). `planks` > 0 splits the deck into that many planks along X with small gaps."""
    kit.reset("clans")
    n = max(1, planks)
    pw = (x1 - x0) / n
    for i in range(n):
        a = x0 + i * pw + (0.012 if n > 1 else 0)
        b = x0 + (i + 1) * pw - (0.012 if n > 1 else 0)
        dz = (0.02 if i % 2 else 0) if n > 1 else 0
        kit.box(a, y0, z0 + dz, b, y1, z1 + dz, "plank", bevel=0.015, segs=1, name="plank")
    o = kit.finish("deck", max_tris=40 * n)
    if rise:
        for v in o.data.vertices:
            v.co.z += rise * (v.co.y - y0) / (y1 - y0)
    return o


def crossbars(pairs, z, foot, head):
    """CMP-10 crossbars between rafter pairs on the left flank (mirrored by the caller)."""
    kit.reset("clans")
    for ya, yb in pairs:
        for zz in z:
            x = foot[0] + (head[0] - foot[0]) * (zz - foot[1]) / (head[1] - foot[1]) - 0.16
            kit.box(x - 0.075, ya - 0.1, zz - 0.075, x + 0.075, yb + 0.1, zz + 0.075, "lwood", bevel=0.015, segs=1,
                    name="bar")
    return kit.finish("crossbars", max_tris=200)


def slabs(n=3, w=0.5, d=0.34, t=0.03):
    """CMP-02 threshold slabs in a row along X."""
    kit.reset("clans")
    for i in range(n):
        x = (i - (n - 1) / 2) * (w + 0.02)
        kit.box(x - w / 2, -d / 2, 0, x + w / 2, d / 2, t, "stone", bevel=0.01, segs=1, name="slab")
    return kit.finish("slabs", max_tris=80)


LIB = {
    "pad": mass.pad, "berm": mass.berm, "wall": mass.wall, "rubble": mass.rubble,
    "footing": lambda **a: _single(timber.footing, **a), "cap": lambda **a: _single(timber.cap, **a),
    "strut": strut, "deck": deck, "crossbars": crossbars, "slabs": slabs,
    "door": door.door, "lamp": door.lamp, "tusk": organic.tusk, "ring": organic.ring, "banner": organic.banner,
    "hoist": hoist.build, "crate": crate.build, "rack": rack.build, "cask": cask.build,
}


def _single(fn, **a):
    kit.reset("clans")
    fn(**a)
    return kit.finish(fn.__name__, max_tris=200)


def _coll(name, parent):
    c = bpy.data.collections.get(name)
    if not c:
        c = bpy.data.collections.new(name)
        parent.children.link(c)
    return c


def _make(lib, args, name, coll):
    o = LIB[lib](**(args or {}))
    texture.apply(o)
    bpy.data.collections[kit.COL].objects.unlink(o)
    coll.objects.link(o)
    o.name = name
    return o


def _place(o, at=(0, 0, 0), rot=(0, 0, 0), mirror_x=False):
    m = Matrix.Translation(Vector(at)) @ Euler([math.radians(r) for r in rot]).to_matrix().to_4x4()
    if mirror_x:
        m = Matrix.Scale(-1, 4, (1, 0, 0)) @ m
    o.matrix_world = m @ o.matrix_world


def build(export=False):
    spec = tomllib.loads(open(SPEC).read())["part"]
    root = bpy.data.collections.get("O-CLN-BLD-04")
    if root:
        for o in list(root.all_objects):
            bpy.data.objects.remove(o, do_unlink=True)
        for c in list(root.children_recursive):
            bpy.data.collections.remove(c)
    else:
        root = bpy.data.collections.new("O-CLN-BLD-04")
        bpy.context.scene.collection.children.link(root)
    placed, hoist_args, rack_at = {}, None, {}
    for p in spec:
        coll = _coll(f"O04_{GROUP[p['cmp']]}", root)
        args, at, rot = dict(p.get("args", {})), p.get("at", [0, 0, 0]), p.get("rot", [0, 0, 0])
        insts = []
        if "repeat_y" in p:
            insts = [((at[0], y, at[2]), {"y": y}) for y in p["repeat_y"]]
        elif "repeat_x" in p:
            insts = [((x, at[1], at[2]), {"x": x}) for x in p["repeat_x"]]
        elif "grid" in p:
            insts = [((x, y, at[2]), {}) for x in p["grid"]["x"] for y in p["grid"]["y"]]
        else:
            insts = [(tuple(at), {})]
        mirrors = (False, True) if p.get("mirror_x") else (False,)
        k = 0
        for mir in mirrors:
            for loc, sub in insts:
                a = dict(args)
                if p["lib"] == "strut" and "y" in sub:             # rafters / X beams repeat along Y
                    a["p0"] = [a["p0"][0], sub["y"], a["p0"][2]]
                    a["p1"] = [a["p1"][0], sub["y"], a["p1"][2]]
                    loc = (0, 0, 0)
                if p["lib"] == "strut" and "x" in sub:
                    a["p0"] = [sub["x"], a["p0"][1], a["p0"][2]]
                    a["p1"] = [sub["x"], a["p1"][1], a["p1"][2]]
                    loc = (0, 0, 0)
                name = f"{p['id']}_{k}" if len(insts) * len(mirrors) > 1 else p["id"]
                k += 1
                if p["lib"] == "cask":                              # one cask per rack socket
                    for i, s in enumerate(rack.sockets(r=args.get("r", 0.24))):
                        o = _make("cask", a, f"cask_{i}", coll)
                        ra = rack_at[p["on_rack"]]
                        _place(o, (ra[0] + s[0], ra[1] + s[1], ra[2] + s[2]), (0, 0, 20 * i))
                    continue
                o = _make(p["lib"], a, name, coll)
                if "attach" in p:                                  # ring on a tusk curve
                    tp = next(q for q in spec if q["id"] == p["attach"]["to"])
                    ta = {"length": 2.8, "bend": 0.35, "lean": 0.12, **tp.get("args", {})}
                    L = ta["length"]
                    pts = bezier((0, 0, 0), (L * ta["lean"], 0, L * 0.55), (L * (ta["lean"] + ta["bend"]), 0, L * 0.95), 50)
                    i = int(p["attach"]["t"] * 50)
                    tan = (pts[min(i + 1, 50)] - pts[max(i - 1, 0)]).normalized()
                    m = Matrix.Translation(Vector(tp["at"])) @ Euler([math.radians(r) for r in tp.get("rot", [0, 0, 0])]).to_matrix().to_4x4()
                    o.matrix_world = m @ Matrix.Translation(pts[i]) @ tan.to_track_quat("Z", "X").to_matrix().to_4x4()
                elif p.get("at_hoist_cargo"):
                    cp = hoist.cargo_point(tuple(hoist_args["tip"]), hoist_args.get("drop", 1.0))
                    _place(o, cp)
                else:
                    _place(o, loc, rot, mir)
                    if mir:                                         # mirroring flips winding: apply + fix
                        o.data.transform(o.matrix_world)
                        o.matrix_world = Matrix.Identity(4)
                        o.data.flip_normals()
                placed[name] = o
                if p["lib"] == "hoist":
                    hoist_args = a
                if p["lib"] == "rack":
                    rack_at[p["id"]] = loc
    for o in root.all_objects:  # apply transforms so the parts are clean editable meshes
        o.data.transform(o.matrix_world)
        o.matrix_world = Matrix.Identity(4)
    tris = sum(sum(len(f.vertices) - 2 for f in o.data.polygons) for o in root.all_objects)
    print(f"O-CLN-BLD-04 assembled: {len(list(root.all_objects))} objects, {tris} tris")
    return root


def export_glb(path, root=None):
    """Join a copy of every part into one mesh (materials merged) and export the game GLB."""
    root = root or bpy.data.collections["O-CLN-BLD-04"]
    dg = bpy.context.evaluated_depsgraph_get()
    copies = []
    for o in root.all_objects:
        me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
        me.transform(o.matrix_world)
        c = bpy.data.objects.new(o.name + "_x", me)
        bpy.context.scene.collection.objects.link(c)
        copies.append(c)
    with bpy.context.temp_override(active_object=copies[0], selected_editable_objects=copies, object=copies[0]):
        bpy.ops.object.join()
    j = copies[0]
    j.name = j.data.name = "O-CLN-BLD-04"
    kit.export(j, path)
    tris = sum(len(p.vertices) - 2 for p in j.data.polygons)
    bpy.data.objects.remove(j)
    return tris


TILED_UV = {"uv_out": 1.0}  # D-09: tileable material set, UVs repeat outside 0..1 by design


def qa(root=None):
    import meshqa
    root = root or bpy.data.collections["O-CLN-BLD-04"]
    bad = {}
    for o in root.all_objects:
        q = meshqa.check(o, limits=TILED_UV, verbose=False)
        if q["fails"]:
            bad[o.name] = q["fails"]
    return bad
