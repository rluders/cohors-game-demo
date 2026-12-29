"""Hard-surface kit for hand-built RTS buildings (run inside Blender, live via MCP or headless).

Every helper makes one bevelled, flat-material mesh part. A building script calls
`reset()`, adds parts, then `finish(name)` joins them, applies bevels and weighted
normals, and `export(path)` writes the GLB. Units are metres; the front faces -Y.
"""
import math

import bpy
import bmesh
from mathutils import Matrix, Vector

COL = "kit_build"

# Base colours are LINEAR (Blender/glTF). Pick them from the hero by sRGB->linear of the sampled
# lit colour (blueprint.py / playbook); sRGB values typed straight in read washed out.
PALETTES = {
    "dominion": {
        "ceramic": ((0.47, 0.44, 0.41), 0.0, 0.6, 0),
        "panel": ((0.095, 0.09, 0.09), 0.3, 0.6, 0),
        "steel": ((0.075, 0.075, 0.085), 0.3, 0.5, 0),
        "concrete": ((0.17, 0.165, 0.165), 0.0, 0.85, 0),
        "pad": ((0.13, 0.13, 0.135), 0.0, 0.8, 0),
        "padline": ((0.06, 0.065, 0.07), 0.2, 0.8, 0),
        "blue": ((0.025, 0.08, 0.21), 0.1, 0.5, 0),
        "glow": ((0.05, 0.55, 0.75), 0.0, 0.3, 1.6),
        "yellow": ((0.85, 0.62, 0.08), 0.1, 0.55, 0),
        "dark": ((0.04, 0.045, 0.05), 0.3, 0.7, 0),
        "white": ((0.75, 0.75, 0.73), 0.0, 0.5, 0),
        "glass": ((0.16, 0.22, 0.26), 0.0, 0.12, 0),
        "plant": ((0.07, 0.2, 0.035), 0.0, 0.8, 0),
        "crate": ((0.2, 0.2, 0.17), 0.1, 0.75, 0),
    },
    "clans": {
        "iron": ((0.13, 0.12, 0.115), 0.75, 0.55, 0),
        "rust": ((0.33, 0.17, 0.08), 0.4, 0.75, 0),
        "wood": ((0.28, 0.17, 0.09), 0.0, 0.85, 0),
        "plank": ((0.38, 0.25, 0.14), 0.0, 0.85, 0),
        "bone": ((0.86, 0.80, 0.64), 0.0, 0.5, 0),
        "stone": ((0.30, 0.28, 0.26), 0.0, 0.9, 0),
        "pad": ((0.24, 0.21, 0.18), 0.0, 0.9, 0),
        "padline": ((0.1, 0.08, 0.06), 0.0, 0.9, 0),
        "banner": ((0.48, 0.07, 0.05), 0.0, 0.8, 0),
        "fire": ((1.0, 0.38, 0.05), 0.0, 0.4, 2.5),
        "leather": ((0.22, 0.13, 0.08), 0.0, 0.7, 0),
        "dark": ((0.05, 0.04, 0.035), 0.2, 0.8, 0),
        # component library (sampled from the O-CLN-BLD-04 hero crops)
        "ciron": ((0.12, 0.105, 0.095), 0.55, 0.55, 0),
        "amber": ((1.0, 0.28, 0.02), 0.0, 0.35, 0.7),
        "cwood": ((0.13, 0.055, 0.022), 0.0, 0.85, 0),
        "dwood": ((0.09, 0.065, 0.048), 0.0, 0.85, 0),
        "lwood": ((0.30, 0.135, 0.055), 0.0, 0.8, 0),
        "rope": ((0.32, 0.17, 0.07), 0.0, 0.9, 0),
        "copper": ((0.45, 0.2, 0.08), 0.8, 0.45, 0),
        "grass": ((0.16, 0.2, 0.03), 0.0, 0.9, 0),
        "soil": ((0.1, 0.065, 0.035), 0.0, 0.95, 0),
        "brick": ((0.065, 0.055, 0.05), 0.0, 0.9, 0),
    },
}

_pal = PALETTES["dominion"]
_zs = {"k": 1.0, "base": 0.0, "human": False}


class human:
    """Parts made inside `with kit.human():` keep true height (fences, benches, crates, steps)."""

    def __enter__(self):
        _zs["human"] = True

    def __exit__(self, *a):
        _zs["human"] = False


def zscale(k, base=0.0):
    """Scale every later non-human part's height about z=base (fit elevations to the sheet)."""
    _zs["k"], _zs["base"] = k, base


def mat(name):
    """Get or create the palette material `name` (Principled BSDF, glTF friendly)."""
    key = f"kit_{name}"
    m = bpy.data.materials.get(key)
    if m:
        return m
    col, metal, rough, emit = _pal[name]
    m = bpy.data.materials.new(key)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*col, 1)
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    if emit:
        b.inputs["Emission Color"].default_value = (*col, 1)
        b.inputs["Emission Strength"].default_value = emit
    return m


def reset(palette="dominion"):
    global _pal
    _pal = PALETTES[palette]
    _zs.update(k=1.0, base=0.0, human=False)
    c = bpy.data.collections.get(COL)
    if c:
        for o in list(c.objects):
            bpy.data.objects.remove(o, do_unlink=True)
    else:
        c = bpy.data.collections.new(COL)
        bpy.context.scene.collection.children.link(c)
    for m in list(bpy.data.meshes):
        if m.users == 0:
            bpy.data.meshes.remove(m)
    # kit materials are rebuilt each time: a bake rewires them, and another palette reuses the names
    for m in list(bpy.data.materials):
        if m.name.startswith("kit_") and m.name != "kit_black":
            bpy.data.materials.remove(m)
    return c


def _obj(bm, material, name="part"):
    if _zs["k"] != 1.0 and not _zs["human"]:
        b, k = _zs["base"], _zs["k"]
        for v in bm.verts:
            if v.co.z > b:
                v.co.z = b + (v.co.z - b) * k
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat(material))
    o = bpy.data.objects.new(name, me)
    bpy.data.collections[COL].objects.link(o)
    return o


def _bevel(o, width, segs=2):
    if width <= 0:
        return o
    md = o.modifiers.new("bev", "BEVEL")
    md.width = width
    md.segments = segs if width >= 0.015 else 1
    md.limit_method = "ANGLE"
    md.angle_limit = math.radians(40)
    md.harden_normals = False
    return o


def box(x0, y0, z0, x1, y1, z1, material, bevel=0.03, segs=2, taper=0.0, name="box"):
    """Axis-aligned box from (x0,y0,z0) to (x1,y1,z1). taper shrinks the top inward (m)."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    sx, sy, sz = x1 - x0, y1 - y0, z1 - z0
    for v in bm.verts:
        top = v.co.z > 0
        tx = (sx - 2 * taper) if top else sx
        ty = (sy - 2 * taper) if top else sy
        v.co = Vector(((x0 + x1) / 2 + v.co.x * tx, (y0 + y1) / 2 + v.co.y * ty, (z0 + z1) / 2 + v.co.z * sz))
    o = _obj(bm, material, name)
    return _bevel(o, min(bevel, sx / 3, sy / 3, sz / 3), segs)


def prism(points, z0, z1, material, bevel=0.03, segs=2, name="prism"):
    """Extrude a closed XY polygon (counter-clockwise) from z0 to z1."""
    bm = bmesh.new()
    vs = [bm.verts.new((x, y, z0)) for x, y in points]
    f = bm.faces.new(vs)
    r = bmesh.ops.extrude_face_region(bm, geom=[f])
    top = [e for e in r["geom"] if isinstance(e, bmesh.types.BMVert)]
    for v in top:
        v.co.z = z1
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    o = _obj(bm, material, name)
    return _bevel(o, bevel, segs)


def profile_x(points, x0, x1, material, bevel=0.025, segs=2, name="profile"):
    """Extrude a closed YZ profile (list of (y, z)) along X from x0 to x1."""
    bm = bmesh.new()
    vs = [bm.verts.new((x0, y, z)) for y, z in points]
    f = bm.faces.new(vs)
    r = bmesh.ops.extrude_face_region(bm, geom=[f])
    for v in (e for e in r["geom"] if isinstance(e, bmesh.types.BMVert)):
        v.co.x = x1
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    o = _obj(bm, material, name)
    return _bevel(o, bevel, segs)


def profile_y(points, y0, y1, material, bevel=0.02, segs=2, name="profile"):
    """Extrude a closed XZ profile (list of (x, z)) along Y from y0 to y1."""
    bm = bmesh.new()
    vs = [bm.verts.new((x, y0, z)) for x, z in points]
    f = bm.faces.new(vs)
    r = bmesh.ops.extrude_face_region(bm, geom=[f])
    for v in (e for e in r["geom"] if isinstance(e, bmesh.types.BMVert)):
        v.co.y = y1
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    o = _obj(bm, material, name)
    return _bevel(o, bevel, segs)


def vault(x0, x1, z0, z1, wall, chamfer):
    """Chamfered vault cross-section (x, z): vertical sides `wall` high, 45-ish chamfers to a flat top."""
    return [(x0, z0), (x1, z0), (x1, z0 + wall), (x1 - chamfer, z1), (x0 + chamfer, z1), (x0, z0 + wall)]


def ring(outer, inner):
    """U-shaped frame polygon from two open-bottom outlines (same point order, bottom ends first/last)."""
    return outer + inner[::-1]


def chamfer_rect(x0, y0, x1, y1, c):
    return [(x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c)]


def cyl(x, y, z0, z1, r, material, verts=12, bevel=0.015, name="cyl"):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=verts, radius1=r, radius2=r, depth=z1 - z0)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(x, y, (z0 + z1) / 2))
    o = _obj(bm, material, name)
    return _bevel(o, bevel, 1)


def face_panel(axis, sign, at, u0, v0, u1, v1, depth, material, bevel=0.01, name="panel"):
    """Thin plate on a wall. axis 'y': wall plane y=at, u=x, v=z; axis 'x': plane x=at, u=y, v=z.
    sign is the wall's outward direction; depth > 0 stands proud, the plate starts 5 mm inside."""
    a, b = at - sign * 0.005, at + sign * depth
    lo, hi = min(a, b), max(a, b)
    if axis == "y":
        return box(u0, lo, v0, u1, hi, v1, material, bevel, 1, name=name)
    return box(lo, u0, v0, hi, u1, v1, material, bevel, 1, name=name)


def stripes(axis, sign, at, u0, v0, u1, v1, n, mats=("yellow", "dark"), depth=0.006, slant=0.5):
    """Hazard stripes: n slanted bands across a wall/floor strip on plane axis=at."""
    w = (u1 - u0) / n
    out = []
    for i in range(n):
        bm = bmesh.new()
        a = u0 + i * w
        h = v1 - v0
        quad = [(a, v0), (a + w, v0), (min(a + w + slant * h, u1 + slant * h), v1), (a + slant * h, v1)]
        quad = [(min(max(u, u0), u1), v) for u, v in quad]
        d0, d1 = at - sign * 0.004, at + sign * depth
        pts = []
        for d in (d0, d1):
            for u, v in quad:
                pts.append((u, d, v) if axis == "y" else (d, u, v) if axis == "x" else (u, v, d))
        vs = [bm.verts.new(p) for p in pts]
        bmesh.ops.convex_hull(bm, input=vs)
        out.append(_obj(bm, mats[i % 2], "stripe"))
    return out


def plate(axis, sign, at, poly, depth, material, bevel=0.004, name="plate"):
    """Extruded polygon plate on a wall plane. poly: (u, v) points, counter-clockwise seen from outside."""
    bm = bmesh.new()
    a, b = at - sign * 0.004, at + sign * depth
    def P(u, v, d):
        return (u, d, v) if axis == "y" else (d, u, v)
    vs = [bm.verts.new(P(u, v, a)) for u, v in poly]
    f = bm.faces.new(vs)
    r = bmesh.ops.extrude_face_region(bm, geom=[f])
    for v in (e for e in r["geom"] if isinstance(e, bmesh.types.BMVert)):
        if axis == "y":
            v.co.y = b
        else:
            v.co.x = b
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return _bevel(_obj(bm, material, name), bevel, 1)


def seams(axis, sign, at, u0, u1, v0, v1, step, material="steel", w=0.014, depth=0.006):
    """Vertical panel grooves every `step` m across a wall span, plus a horizontal one at mid height."""
    n = max(1, round((u1 - u0) / step))
    for i in range(1, n):
        u = u0 + i * (u1 - u0) / n
        face_panel(axis, sign, at, u - w / 2, v0, u + w / 2, v1, depth, material, 0)
    if v1 - v0 > 0.45:  # one horizontal course line: square-ish ceramic tiles
        vm = (v0 + v1) / 2
        face_panel(axis, sign, at, u0, vm - w / 2, u1, vm + w / 2, depth, material, 0)


def window(axis, sign, at, u, v, w, h, frame="steel", glow="glow"):
    """Recessed glowing window: dark frame plate + emissive strip."""
    face_panel(axis, sign, at, u - w / 2 - 0.04, v - h / 2 - 0.04, u + w / 2 + 0.04, v + h / 2 + 0.04, 0.025, frame, 0.008)
    face_panel(axis, sign, at, u - w / 2, v - h / 2, u + w / 2, v + h / 2, 0.035, glow, 0)


def rail(points, z, r, material, verts=6):
    """Straight tubes along a polyline at height z (fence rails, pipes)."""
    out = []
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        d = Vector((x1 - x0, y1 - y0, 0))
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=verts, radius1=r, radius2=r, depth=d.length)
        rot = Vector((0, 0, 1)).rotation_difference(d.normalized()).to_matrix().to_4x4()
        bmesh.ops.transform(bm, matrix=Matrix.Translation(((x0 + x1) / 2, (y0 + y1) / 2, z)) @ rot, verts=bm.verts)
        out.append(_obj(bm, material, "rail"))
    return out


def finish(name, max_tris=12000, fit=None, keep=("kit_pad", "kit_padline"), base=0.0):
    """Apply modifiers, join every kit part into one object, weld, weighted normals.
    fit=(xy, z) scales every part except the pad materials about (0, 0, base): use it to match
    the building mass to the hero image while the pad keeps the game footprint."""
    c = bpy.data.collections[COL]
    objs = list(c.objects)
    if fit:
        sxy, sz = fit
        for o in objs:
            if o.data.materials and o.data.materials[0].name in keep:
                continue
            for v in o.data.vertices:
                v.co.x *= sxy
                v.co.y *= sxy
                v.co.z = base + (v.co.z - base) * sz
    dg = bpy.context.evaluated_depsgraph_get()
    for o in objs:
        if o.modifiers:
            me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
            old = o.data
            o.modifiers.clear()
            o.data = me
            if old.users == 0:
                bpy.data.meshes.remove(old)
    ctx = {"active_object": objs[0], "selected_editable_objects": objs, "object": objs[0]}
    with bpy.context.temp_override(**ctx):
        bpy.ops.object.join()
    o = objs[0]
    o.name = o.data.name = name
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0005)
    bm.to_mesh(o.data)
    bm.free()
    for p in o.data.polygons:
        p.use_smooth = True
    md = o.modifiers.new("wn", "WEIGHTED_NORMAL")
    md.keep_sharp = True
    md.mode = "FACE_AREA_WITH_ANGLE"
    me = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    o.modifiers.clear()
    old, o.data = o.data, me
    bpy.data.meshes.remove(old)
    o.data.name = name
    tris = sum(len(p.vertices) - 2 for p in o.data.polygons)
    print(f"{name}: {tris} tris (target {max_tris})" + ("  (above target; fine if the detail needs it)" if tris > max_tris else ""))
    return o


def export(o, path):
    for x in bpy.context.selected_objects:
        x.select_set(False)
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.export_scene.gltf(filepath=path, use_selection=True, export_format="GLB", export_apply=True)
    print("exported", path)


# ---------------------------------------------------------------- texture bake
def sock(sockets, name):
    """Enabled socket by name. Mix nodes carry float/vector/colour sockets that share a name
    ("A", "B", "Result"); sockets["A"] returns the hidden float one, so always pick the enabled one."""
    return next(x for x in sockets if x.name == name and x.enabled)


def _bake_tree(m, channel, hero=None, delight=0.85):
    """Rewire kit material `m` so its Emission outputs the wanted bake channel.
    channel: 'base' (colour x AO x grime, lit edges), 'orm' (AO, rough, metal), 'emit'."""
    nt = m.node_tree
    for n in [n for n in nt.nodes if n.name.startswith("bk_")]:
        nt.nodes.remove(n)
    b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    col = b.inputs["Base Color"].default_value[:3]
    rough, metal = b.inputs["Roughness"].default_value, b.inputs["Metallic"].default_value
    glow = b.inputs["Emission Strength"].default_value > 0

    def N(t, **kw):
        n = nt.nodes.new(t)
        n.name = "bk_" + t
        for k, v in kw.items():
            setattr(n, k, v)
        return n

    def L(a, b_):
        nt.links.new(a, b_)

    em = N("ShaderNodeEmission")
    L(em.outputs[0], out.inputs["Surface"])
    ao = N("ShaderNodeAmbientOcclusion", samples=16)
    ao.inputs["Distance"].default_value = 0.35
    aov = N("ShaderNodeMath", operation="POWER")
    L(ao.outputs["AO"], aov.inputs[0])
    aov.inputs[1].default_value = 0.8
    if channel == "orm":
        cmb = N("ShaderNodeCombineColor")
        L(aov.outputs[0], cmb.inputs[0])
        cmb.inputs[1].default_value = rough
        cmb.inputs[2].default_value = metal
        L(cmb.outputs[0], em.inputs["Color"])
        return
    if channel == "emit":
        em.inputs["Color"].default_value = (*col, 1) if glow else (0, 0, 0, 1)
        return
    if glow:
        em.inputs["Color"].default_value = (*col, 1)
        return
    # grime: large soft noise darkens, small noise adds speckle; stronger low on walls
    tc = N("ShaderNodeTexCoord")
    nz = N("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 1.6
    nz.inputs["Detail"].default_value = 6
    L(tc.outputs["Object"], nz.inputs["Vector"])
    nr = N("ShaderNodeMapRange")
    L(nz.outputs["Fac"], nr.inputs[0])
    nr.inputs[1].default_value, nr.inputs[2].default_value = 0.4, 0.7
    nr.inputs[3].default_value, nr.inputs[4].default_value = 1.0, 0.82
    sp = N("ShaderNodeTexNoise")
    sp.inputs["Scale"].default_value = 40
    L(tc.outputs["Object"], sp.inputs["Vector"])
    spr = N("ShaderNodeMapRange")
    L(sp.outputs["Fac"], spr.inputs[0])
    spr.inputs[1].default_value, spr.inputs[2].default_value = 0.35, 0.65
    spr.inputs[3].default_value, spr.inputs[4].default_value = 1.06, 0.94
    sep = N("ShaderNodeSeparateXYZ")
    L(tc.outputs["Object"], sep.inputs[0])
    low = N("ShaderNodeMapRange")  # ground dirt band 0..0.35 m
    L(sep.outputs["Z"], low.inputs[0])
    low.inputs[1].default_value, low.inputs[2].default_value = 0.05, 0.4
    low.inputs[3].default_value, low.inputs[4].default_value = 0.78, 1.0
    # edge wear: bevel-normal vs true normal -> lighter worn edges
    bev = N("ShaderNodeBevel", samples=8)
    bev.inputs["Radius"].default_value = 0.02
    geo = N("ShaderNodeNewGeometry")
    dot = N("ShaderNodeVectorMath", operation="DOT_PRODUCT")
    L(bev.outputs[0], dot.inputs[0])
    L(geo.outputs["Normal"], dot.inputs[1])
    edge = N("ShaderNodeMapRange")
    L(dot.outputs["Value"], edge.inputs[0])
    edge.inputs[1].default_value, edge.inputs[2].default_value = 0.985, 0.92
    edge.inputs[3].default_value, edge.inputs[4].default_value = 0.0, 1.0
    rgb = N("ShaderNodeRGB")
    rgb.outputs[0].default_value = (*col, 1)
    wear = N("ShaderNodeMix", data_type="RGBA", blend_type="SCREEN")
    sock(wear.inputs, "Factor").default_value = 0.0
    L(edge.outputs[0], sock(wear.inputs, "Factor"))
    L(rgb.outputs[0], sock(wear.inputs, "A"))
    sock(wear.inputs, "B").default_value = (0.32, 0.31, 0.29, 1)
    m1 = N("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
    sock(m1.inputs, "Factor").default_value = 1.0
    L(sock(wear.outputs, "Result"), sock(m1.inputs, "A"))
    gm = N("ShaderNodeMath", operation="MULTIPLY")
    L(nr.outputs[0], gm.inputs[0])
    L(spr.outputs[0], gm.inputs[1])
    gm2 = N("ShaderNodeMath", operation="MULTIPLY")
    L(gm.outputs[0], gm2.inputs[0])
    L(low.outputs[0], gm2.inputs[1])
    gm3 = N("ShaderNodeMath", operation="MULTIPLY")
    L(gm2.outputs[0], gm3.inputs[0])
    L(aov.outputs[0], gm3.inputs[1])
    gc = N("ShaderNodeCombineColor")
    for i in range(3):
        L(gm3.outputs[0], gc.inputs[i])
    L(gc.outputs[0], sock(m1.inputs, "B"))
    if hero is not None:  # mix the camera-projected hero in where the face was seen
        uvn = N("ShaderNodeUVMap", uv_map="proj")
        ht = N("ShaderNodeTexImage", image=hero, extension="CLIP")
        L(uvn.outputs[0], ht.inputs[0])
        dl = N("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
        sock(dl.inputs, "Factor").default_value = 1.0
        L(ht.outputs[0], sock(dl.inputs, "A"))
        sock(dl.inputs, "B").default_value = (delight, delight, delight, 1)
        vt = N("ShaderNodeTexImage", image=bpy.data.images["kit_vis"], interpolation="Linear")
        vuv = N("ShaderNodeUVMap", uv_map="UVMap")
        L(vuv.outputs[0], vt.inputs[0])
        vr = N("ShaderNodeMapRange")  # direct sun from the camera: cos(angle) x unoccluded
        L(vt.outputs[0], vr.inputs[0])
        vr.inputs[1].default_value, vr.inputs[2].default_value = 0.22, 0.5
        mx = N("ShaderNodeMix", data_type="RGBA")
        L(vr.outputs[0], sock(mx.inputs, "Factor"))
        L(sock(m1.outputs, "Result"), sock(mx.inputs, "A"))
        L(sock(dl.outputs, "Result"), sock(mx.inputs, "B"))
        L(sock(mx.outputs, "Result"), em.inputs["Color"])
    else:
        L(sock(m1.outputs, "Result"), em.inputs["Color"])


def project_hero(o, cam, image_path, facing=0.2, samples=5, mask_npy=None, erode=3):
    """Camera-project the hero image onto `o`: UV layer "proj" (hero pixel coords through the solved
    camera) and a per-face-corner colour attribute "vis" (1 = face sees the camera unoccluded and
    faces it, 0 = hidden). bake(..., hero=img) mixes the hero into the base colour by "vis"."""
    from bpy_extras.object_utils import world_to_camera_view

    sc = bpy.context.scene
    me = o.data
    mw = o.matrix_world
    uv = me.uv_layers.get("proj") or me.uv_layers.new(name="proj")
    if "vis" not in me.color_attributes:
        me.color_attributes.new("vis", "FLOAT_COLOR", "CORNER")
    vis = me.color_attributes["vis"]
    dg = bpy.context.evaluated_depsgraph_get()
    cpos = cam.matrix_world.translation
    for poly in me.polygons:
        n = (mw.to_3x3() @ poly.normal).normalized()
        cen = mw @ poly.center
        to_cam = (cpos - cen).normalized()
        f = n.dot(to_cam)
        w = max(0.0, min(1.0, (f - facing) / 0.25))  # facing only; occlusion is baked per texel
        for li in poly.loop_indices:
            co = mw @ me.vertices[me.loops[li].vertex_index].co
            p = world_to_camera_view(sc, cam, co)
            uv.data[li].uv = (p.x, p.y)
            vis.data[li].color = (w, w, w, 1)
    src = bpy.data.images.load(image_path, check_existing=True)
    # Blender 5.1 EMIT bake reads sRGB image textures without decoding (0.50 bakes to 0.737), so
    # feed it a pre-linearised float copy marked Non-Color: the bake then writes correct sRGB.
    import numpy as np

    px = np.array(src.pixels[:], dtype=np.float32).reshape(-1, 4)
    rgb = px[:, :3]
    px[:, :3] = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    if mask_npy:  # alpha = eroded hero silhouette, so background never lands on the model
        m = np.load(mask_npy).astype(bool)
        for _ in range(erode):
            m = m & np.roll(m, 1, 0) & np.roll(m, -1, 0) & np.roll(m, 1, 1) & np.roll(m, -1, 1)
        px[:, 3] = m[::-1].reshape(-1).astype(np.float32)  # Blender pixels start bottom-left
    img = bpy.data.images.get("hero_linear")
    if img:
        bpy.data.images.remove(img)
    img = bpy.data.images.new("hero_linear", src.size[0], src.size[1], alpha=True, float_buffer=True)
    img.colorspace_settings.name = "Non-Color"
    img.pixels.foreach_set(px.ravel())
    img.pack()
    print(f"  projected hero onto {o.name}: {len(me.polygons)} faces")
    return img


def _fresh_image(name, size, float_buffer=False):
    """New image of exactly size x size (Image.scale() does not resize generated bake targets)."""
    old = bpy.data.images.get(name)
    if old is not None:
        if tuple(old.size) == (size, size) and old.is_float == float_buffer:
            return old
        bpy.data.images.remove(old)
    return bpy.data.images.new(name, size, size, float_buffer=float_buffer)


def _bake_visibility(o, mats, size, margin):
    """Per-texel 'seen by the hero camera' map: direct diffuse from a sun aimed along the solved
    camera's view (long lens, so near-parallel rays). Lit = visible and facing; shadow = occluded."""
    sc = bpy.context.scene
    im = _fresh_image("kit_vis", size, float_buffer=True)
    im.colorspace_settings.name = "Non-Color"
    cam = sc.camera
    sun = bpy.data.lights.new("kit_vis_sun", "SUN")
    sun.energy, sun.angle = math.pi, 0.0
    so = bpy.data.objects.new("kit_vis_sun", sun)
    sc.collection.objects.link(so)
    so.rotation_euler = cam.rotation_euler.copy()  # sun shines along the camera's -Z
    hidden = [x for x in sc.objects if x.type == "LIGHT" and x is not so and not x.hide_render]
    for x in hidden:
        x.hide_render = True
    world, sc.world = sc.world, bpy.data.worlds.get("kit_black") or bpy.data.worlds.new("kit_black")
    saved = []
    for m in mats:
        nt = m.node_tree
        out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
        keep = out.inputs["Surface"].links[0].from_socket if out.inputs["Surface"].is_linked else None
        d = nt.nodes.new("ShaderNodeBsdfDiffuse"); d.name = "bk_vis"
        d.inputs["Color"].default_value = (1, 1, 1, 1)
        nt.links.new(d.outputs[0], out.inputs["Surface"])
        t = nt.nodes.get("bk_img") or nt.nodes.new("ShaderNodeTexImage"); t.name = "bk_img"
        t.image = im
        nt.nodes.active = t
        saved.append((nt, keep, out, d))
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"DIRECT"}, margin=margin, use_clear=True)
    for nt, keep, out, d in saved:
        if keep:
            nt.links.new(keep, out.inputs["Surface"])
        nt.nodes.remove(d)
    bpy.data.objects.remove(so)
    for x in hidden:
        x.hide_render = False
    sc.world = world
    print("  baked hero visibility")
    return im


def _composite_hero(o, mats, base, hero, size, margin, delight, lo=0.38, hi=0.62, emit=None):
    """Bake the camera-projected hero alone (emission from the "proj" UV) and blend it over the
    procedural base by the baked visibility map, in numpy: base = mix(base, hero*delight, w)."""
    import numpy as np

    hb = _fresh_image("kit_herobake", size, float_buffer=True)
    hb.colorspace_settings.name = "Non-Color"
    saved = []
    for m in mats:
        nt = m.node_tree
        out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
        keep = out.inputs["Surface"].links[0].from_socket if out.inputs["Surface"].is_linked else None
        uvn = nt.nodes.new("ShaderNodeUVMap"); uvn.uv_map = "proj"
        tx = nt.nodes.new("ShaderNodeTexImage"); tx.image = hero; tx.extension = "EXTEND"
        em = nt.nodes.new("ShaderNodeEmission")
        nt.links.new(uvn.outputs[0], tx.inputs[0])
        cm = nt.nodes.new("ShaderNodeCombineColor")  # rgb -> base pass; alpha rides in a 2nd pass
        nt.links.new(tx.outputs[0], em.inputs[0])
        nt.links.new(em.outputs[0], out.inputs["Surface"])
        t = nt.nodes.get("bk_img"); t.image = hb
        nt.nodes.active = t
        saved.append((nt, keep, out, (uvn, tx, em, cm)))
    bpy.ops.object.bake(type="EMIT", margin=margin, use_clear=True)
    H = np.empty(size * size * 4, np.float32); hb.pixels.foreach_get(H); H = H.reshape(-1, 4)[:, :3].copy()
    for nt, keep, out, (uvn, tx, em, cm) in saved:  # second pass: hero alpha (silhouette mask)
        for i in range(3):
            nt.links.new(tx.outputs["Alpha"], cm.inputs[i])
        nt.links.new(cm.outputs[0], em.inputs[0])
    bpy.ops.object.bake(type="EMIT", margin=margin, use_clear=True)
    A = np.empty(size * size * 4, np.float32); hb.pixels.foreach_get(A); A = A.reshape(-1, 4)[:, 0].copy()
    for nt, keep, out, nodes in saved:
        if keep:
            nt.links.new(keep, out.inputs["Surface"])
        for n in nodes:
            nt.nodes.remove(n)
    n = size * size
    V = np.empty(n * 4, np.float32); bpy.data.images["kit_vis"].pixels.foreach_get(V); V = V.reshape(-1, 4)[:, 0]
    B = np.empty(n * 4, np.float32); base.pixels.foreach_get(B); B = B.reshape(-1, 4)
    w = (np.clip((V - lo) / (hi - lo), 0, 1) * np.clip((A - 0.5) * 2, 0, 1))[:, None]
    # hero bake is linear (Non-Color float); base is a byte sRGB image whose pixels read as sRGB
    Hs = np.where(H * delight <= 0.0031308, H * delight * 12.92, 1.055 * np.power(np.maximum(H * delight, 1e-8), 1 / 2.4) - 0.055)
    B[:, :3] = B[:, :3] * (1 - w) + np.clip(Hs, 0, 1) * w
    base.pixels.foreach_set(B.ravel())
    base.update()
    if emit is not None:  # seen faces glow where the hero glows (saturated bright cyan), else unlit
        E = np.empty(n * 4, np.float32); emit.pixels.foreach_get(E); E = E.reshape(-1, 4)
        hs = np.clip(Hs, 0, 1)
        mx, mn = hs.max(1), hs.min(1)
        sat = (mx - mn) / np.maximum(mx, 1e-4)
        g = np.clip((sat - 0.45) / 0.2, 0, 1) * np.clip((mx - 0.55) / 0.2, 0, 1) * (hs[:, 2] > hs[:, 0])
        he = hs * g[:, None] * 0.6
        E[:, :3] = E[:, :3] * (1 - w) + he * w
        emit.pixels.foreach_set(E.ravel())
        emit.update()
    print(f"  hero composited over {float((w > 0.5).mean()) * 100:.1f}% of the atlas")


def bake(o, size=2048, margin=8, hero=None, delight=0.85, cam=None, hero_mask=None):
    """hero: path of the CON-02 hero image (with cam = the solved camera) to camera-project into the
    base colour where the camera sees the surface; or None for the procedural bake only.
    UV-unwraps `o`, bakes base colour / ORM / emission atlases and swaps in one glTF material.
    Returns the images (base, orm, emit); save them with save_maps()."""
    sc = bpy.context.scene
    # unwrap
    for x in bpy.context.selected_objects:
        x.select_set(False)
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    while o.data.uv_layers:  # atlas UV first; the projection layer is made after the unwrap
        o.data.uv_layers.remove(o.data.uv_layers[0])
    o.data.uv_layers.new(name="UVMap")
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.003, scale_to_bounds=False)
    try:
        bpy.ops.uv.pack_islands(shape_method="CONCAVE", rotate=True, margin_method="FRACTION", margin=0.002)
    except TypeError:
        bpy.ops.uv.pack_islands(rotate=True, margin=0.002)
    bpy.ops.object.mode_set(mode="OBJECT")
    try:
        sc.render.engine = "CYCLES"
    except TypeError as e:
        raise RuntimeError(f"Cycles needed for baking: {e}")
    sc.cycles.samples = 32
    sc.cycles.device = "GPU" if bpy.context.preferences.addons.get("cycles") else "CPU"
    mats = [s.material for s in o.material_slots]
    if hero is not None:
        hero = project_hero(o, cam or sc.camera, hero, mask_npy=hero_mask)
        o.data.uv_layers.active = o.data.uv_layers["UVMap"]
        _bake_visibility(o, mats, size, margin)
    imgs = {}
    for ch, cs in (("base", "sRGB"), ("orm", "Non-Color"), ("emit", "sRGB")):
        im = _fresh_image(f"{o.name}_{ch}", size)
        im.colorspace_settings.name = cs
        imgs[ch] = im
        for m in mats:
            _bake_tree(m, ch, None, delight)
            t = m.node_tree.nodes.get("bk_img") or m.node_tree.nodes.new("ShaderNodeTexImage")
            t.name = "bk_img"
            t.image = im
            m.node_tree.nodes.active = t
        bpy.ops.object.bake(type="EMIT", margin=margin, use_clear=True)
        print(f"  baked {ch} {size}px")
    if hero is not None:
        _composite_hero(o, mats, imgs["base"], hero, size, margin, delight, emit=imgs["emit"])
    # final single material
    fm = bpy.data.materials.get(f"{o.name}_mat") or bpy.data.materials.new(f"{o.name}_mat")
    fm.use_nodes = True
    nt = fm.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(b.outputs[0], out.inputs[0])
    tb = nt.nodes.new("ShaderNodeTexImage"); tb.image = imgs["base"]
    nt.links.new(tb.outputs[0], b.inputs["Base Color"])
    to = nt.nodes.new("ShaderNodeTexImage"); to.image = imgs["orm"]
    sp = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(to.outputs[0], sp.inputs[0])
    nt.links.new(sp.outputs[1], b.inputs["Roughness"])
    nt.links.new(sp.outputs[2], b.inputs["Metallic"])
    te = nt.nodes.new("ShaderNodeTexImage"); te.image = imgs["emit"]
    nt.links.new(te.outputs[0], b.inputs["Emission Color"])
    b.inputs["Emission Strength"].default_value = 1.6
    # glTF occlusion from the ORM red channel
    g = bpy.data.node_groups.get("glTF Material Output")
    if not g:
        g = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
        g.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    gn = nt.nodes.new("ShaderNodeGroup"); gn.node_tree = g
    nt.links.new(sp.outputs[0], gn.inputs[0])
    o.data.materials.clear()
    o.data.materials.append(fm)
    return imgs


def save_maps(imgs, folder, stem):
    import os
    os.makedirs(folder, exist_ok=True)
    for ch, im in imgs.items():
        im.filepath_raw = os.path.join(folder, f"{stem}_{ch}.png")
        im.file_format = "PNG"
        im.save()
        if im.packed_file:  # pack() does not refresh an already-packed image; the glTF exporter
            im.unpack(method="REMOVE")  # embeds the packed bytes, so drop them (reloads the file
        im.pack()                          # just saved) and pack the fresh file
    print("maps saved to", folder)


# ---------------------------------------------------------------- radial parts (octagonal plans)
def polar(r, deg, mid=None):
    """Point at apothem distance r on the chord centred on `mid` degrees (straight polygon sides)."""
    a = math.radians(deg)
    k = 1.0 / math.cos(math.radians(deg - mid)) if mid is not None else 1.0
    return (r * k * math.cos(a), r * k * math.sin(a))


def sector(profile, a0, a1, material, bevel=0.02, segs=2, name="sector"):
    """Sweep a closed (r, z) profile between angles a0..a1 (degrees) with STRAIGHT chords, as one side
    of a regular polygon: r is the distance from the centre along the side's normal (apothem). Every
    face is planar (no folded quads)."""
    mid = (a0 + a1) / 2
    bm = bmesh.new()
    ring0 = [bm.verts.new((*polar(r, a0, mid), z)) for r, z in profile]
    ring1 = [bm.verts.new((*polar(r, a1, mid), z)) for r, z in profile]
    n = len(profile)
    bm.faces.new(ring0)
    bm.faces.new(ring1[::-1])
    for i in range(n):
        j = (i + 1) % n
        if (ring0[i].co - ring0[j].co).length < 1e-6 and (ring1[i].co - ring1[j].co).length < 1e-6:
            continue
        bm.faces.new((ring0[i], ring0[j], ring1[j], ring1[i]))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return _bevel(_obj(bm, material, name), bevel, segs)


def turn(objs, deg, about=(0.0, 0.0)):
    """Rotate freshly built parts about a vertical axis (mesh data, so modifiers stay valid)."""
    if not isinstance(objs, (list, tuple)):
        objs = [objs]
    R = Matrix.Translation((about[0], about[1], 0)) @ Matrix.Rotation(math.radians(deg), 4, "Z") \
        @ Matrix.Translation((-about[0], -about[1], 0))
    for o in objs:
        o.data.transform(R)
        o.data.update()
    return objs


class collect:
    """with kit.collect() as parts: ... -> parts.objs = every object created inside (for turn())."""
    def __enter__(self):
        self._before = set(bpy.data.collections[COL].objects)
        self.objs = []
        return self

    def __exit__(self, *a):
        self.objs = [o for o in bpy.data.collections[COL].objects if o not in self._before]
        return False


def strut(p0, p1, r, material, verts=4, name="strut"):
    """Straight bar between two 3D points (lattice legs, braces)."""
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=verts, radius1=r, radius2=r, depth=d.length)
    rot = Vector((0, 0, 1)).rotation_difference(d.normalized()).to_matrix().to_4x4()
    bmesh.ops.transform(bm, matrix=Matrix.Translation((p0 + p1) / 2) @ rot, verts=bm.verts)
    return _obj(bm, material, name)


def dish(c, normal, r, depth, material, segs=16, name="dish"):
    """Shallow parabolic-ish dish (two-ring cone) facing `normal`, centred at c."""
    bm = bmesh.new()
    rings = [(0.0, 0.0), (r * 0.6, depth * 0.36), (r, depth)]
    vs = []
    for rr, z in rings:
        if rr == 0:
            vs.append([bm.verts.new((0, 0, 0))])
            continue
        vs.append([bm.verts.new((rr * math.cos(2 * math.pi * i / segs), rr * math.sin(2 * math.pi * i / segs), z))
                   for i in range(segs)])
    for i in range(segs):
        j = (i + 1) % segs
        bm.faces.new((vs[0][0], vs[1][i], vs[1][j]))
        bm.faces.new((vs[1][i], vs[2][i], vs[2][j], vs[1][j]))
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.02)
    rot = Vector((0, 0, 1)).rotation_difference(Vector(normal).normalized()).to_matrix().to_4x4()
    bmesh.ops.transform(bm, matrix=Matrix.Translation(c) @ rot, verts=bm.verts)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return _obj(bm, material, name)


def disc_ring(cx, cy, z, r0, r1, material, segs=32, h=0.006, name="ring"):
    """Flat annulus decal (helipad ring) standing h above z."""
    bm = bmesh.new()
    outer = [bm.verts.new((cx + r1 * math.cos(2 * math.pi * i / segs), cy + r1 * math.sin(2 * math.pi * i / segs), z + h)) for i in range(segs)]
    inner = [bm.verts.new((cx + r0 * math.cos(2 * math.pi * i / segs), cy + r0 * math.sin(2 * math.pi * i / segs), z + h)) for i in range(segs)]
    for i in range(segs):
        j = (i + 1) % segs
        bm.faces.new((inner[i], outer[i], outer[j], inner[j]))
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=h + 0.004)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return _obj(bm, material, name)


def arch(x0, x1, z_spring, z_top, n=10, t=0.0):
    """Barrel-vault cross-section (x, z): half ellipse from x0 to x1, rising from z_spring to z_top.
    t > 0 gives a shell of thickness t (closed U profile, outer arc then inner arc), else the solid
    section down to the spring line."""
    c, hw, rise = (x0 + x1) / 2, (x1 - x0) / 2, z_top - z_spring
    outer = [(c + hw * math.cos(math.pi * i / n), z_spring + rise * math.sin(math.pi * i / n)) for i in range(n + 1)]
    if t <= 0:
        return outer
    inner = [(c + (hw - t) * math.cos(math.pi * i / n), z_spring + (rise - t) * math.sin(math.pi * i / n)) for i in range(n + 1)]
    return outer + inner[::-1]
