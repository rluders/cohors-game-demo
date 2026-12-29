"""Texture library parts with the Clan material set (run inside Blender).

apply(obj): box-projected UVs at world scale (texture repeat per material in TILE metres; wood
grain and rope twist follow each mesh island's long axis), then every kit_<name> material slot is
swapped for tex_<name>: an image-textured Principled BSDF that exports cleanly to glTF.
Textures come from make_textures.py (art-production/library/clan/textures/mat/<name>.png).
"""
import os

import bmesh
import bpy
from mathutils import Vector

import kit

TEX = os.path.join(os.path.dirname(__file__), "../../library/clan/textures/mat")
TILE = {  # metres per texture repeat
    "dwood": 0.7, "cwood": 0.7, "lwood": 0.7, "wood": 0.7, "plank": 0.7,
    "ciron": 0.45, "iron": 0.45, "dark": 0.45, "copper": 0.3, "rust": 0.45,
    "stone": 1.0, "brick": 0.8, "pad": 2.5, "padline": 2.5, "bone": 0.8, "rope": 0.25,
    "banner": None, "leather": 0.8, "grass": 1.5, "soil": 1.5, "amber": 0.45, "fire": 0.45,
}
KEEP_UV = {"banner"}  # generator wrote the UVs (cloth fit)
GRAIN = {"dwood", "cwood", "lwood", "wood", "plank", "rope", "bone"}  # texture v follows long axis


def material(name):
    key = f"tex_{name}"
    m = bpy.data.materials.get(key)
    if m:
        return m
    col, metal, rough, emit = kit.PALETTES["clans"][name]
    m = bpy.data.materials.new(key)
    m.use_nodes = True
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    img = bpy.data.images.load(os.path.abspath(os.path.join(TEX, f"{name}.png")), check_existing=True)
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = img
    nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    if emit:
        nt.links.new(t.outputs["Color"], b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value = emit * 1.6
    return m


def _islands(bm):
    seen, out = set(), []
    for f in bm.faces:
        if f.index in seen:
            continue
        stack, isl = [f], []
        seen.add(f.index)
        while stack:
            g = stack.pop()
            isl.append(g)
            for e in g.edges:
                for h in e.link_faces:
                    if h.index not in seen:
                        seen.add(h.index)
                        stack.append(h)
        out.append(isl)
    return out


def apply(obj):
    me = obj.data
    names = [s.material.name[4:] if s.material and s.material.name.startswith("kit_") else None
             for s in obj.material_slots]
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    uv = bm.loops.layers.uv.verify()
    for isl in _islands(bm):
        vs = {v for f in isl for v in f.verts}
        lo = Vector([min(v.co[i] for v in vs) for i in range(3)])
        hi = Vector([max(v.co[i] for v in vs) for i in range(3)])
        ext = hi - lo
        long_ax = max(range(3), key=lambda i: ext[i])
        isl_ex = [f for f in isl]
        mats = {f.material_index for f in isl_ex}
        for f in isl_ex:
            name = names[f.material_index] if f.material_index < len(names) else None
            tile = TILE.get(name, 1.0) if name else 1.0
            n = f.normal
            ax = max(range(3), key=lambda i: abs(n[i]))
            a, b = [i for i in range(3) if i != ax]
            if name in GRAIN and long_ax in (a, b) and long_ax != b:
                a, b = b, a                        # v (texture vertical) along the long axis
            if name in KEEP_UV:
                continue
            for l in f.loops:
                if tile is None:                   # fit the island once (banner, glow panes)
                    l[uv].uv = ((l.vert.co[a] - lo[a]) / max(ext[a], 1e-6),
                                (l.vert.co[b] - lo[b]) / max(ext[b], 1e-6))
                else:
                    l[uv].uv = (l.vert.co[a] / tile, l.vert.co[b] / tile)
        del mats
    bm.to_mesh(me)
    bm.free()
    for s, name in zip(obj.material_slots, names):
        if name and name in kit.PALETTES["clans"]:
            s.material = material(name)
    return obj
