"""Footprint-accurate building blockouts for Cohors, generated with Blender's Python API.

Run headless (Blender installed via Flatpak):

    flatpak run --filesystem=$PWD org.blender.Blender -b --python art-production/blender/blockouts.py -- [ASSET-ID ...]

With no IDs every building is built. Per asset it writes, under
art-production/buildings/<asset-id>/blender/:
  <asset-id>_blockout.blend  editable source (asset collection + reference collection)
  <asset-id>_blockout.glb    asset collection only, Y-up glTF for Godot
  <asset-id>_blockout.png    isometric preview render

Scale contract: 1 Blender unit = 1 metre = 1 footprint cell. The asset origin is the centre of
its footprint at ground level; -Y is the front (entrance side). Footprints come from the
building stat baseline; heights follow the building briefs (main mass <= ~0.8 x footprint side).
These are blockouts (massing, silhouette, scale), not final models. When orthographic reference
images (kind ort01) exist they are added to the reference collection as image empties.
"""
import math
import re
import sys
from pathlib import Path

import bpy

REPO = Path(__file__).resolve().parents[2]
ART = REPO / "art-production"
STATS = REPO / "website/content/game-design/buildings/building-stat-baseline.mdx"

# --------------------------------------------------------------------------- scene helpers

def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.unit_settings.system = "METRIC"
    s.unit_settings.scale_length = 1.0
    for name in ("asset", "reference"):
        col = bpy.data.collections.new(name)
        s.collection.children.link(col)


def col(name):
    return bpy.data.collections[name]


_MATS = {}


def mat(name, rgb, metal=0.0, rough=0.6, emit=0.0, alpha=1.0):
    if name in _MATS and _MATS[name].name in bpy.data.materials:
        return _MATS[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*rgb, 1.0)
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    if emit:
        b.inputs["Emission Color"].default_value = (*rgb, 1.0)
        b.inputs["Emission Strength"].default_value = emit
    if alpha < 1.0:
        b.inputs["Alpha"].default_value = alpha
    m.diffuse_color = (*rgb, alpha)  # workbench preview colour
    _MATS[name] = m
    return m


def _finish(obj, name, m, collection, bevel):
    obj.name = name
    if m is not None:
        obj.data.materials.append(m)
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col(collection).objects.link(obj)
    if bevel:
        mod = obj.modifiers.new("bevel", "BEVEL")
        mod.width = bevel
        mod.segments = 1
        mod.limit_method = "ANGLE"
    return obj


def box(name, sx, sy, sz, x=0, y=0, z=0, m=None, rot=(0, 0, 0), bevel=0.04, collection="asset"):
    """Box with its base at height z."""
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, z + sz / 2), rotation=rot)
    o = bpy.context.active_object
    o.scale = (sx, sy, sz)
    bpy.ops.object.transform_apply(scale=True)
    return _finish(o, name, m, collection, bevel)


def cyl(name, r, h, x=0, y=0, z=0, m=None, verts=24, r2=None, rot=(0, 0, 0), bevel=0.03,
        collection="asset", centered=False):
    """Cylinder/cone with its base at z (or centred on z when centered=True)."""
    loc = (x, y, z if centered else z + h / 2)
    if r2 is None:
        bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=h, location=loc, rotation=rot)
    else:
        bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r, radius2=r2, depth=h, location=loc, rotation=rot)
    return _finish(bpy.context.active_object, name, m, collection, bevel)


def ring(name, r, thickness, x=0, y=0, z=0, m=None, collection="asset"):
    bpy.ops.mesh.primitive_torus_add(major_radius=r, minor_radius=thickness, location=(x, y, z),
                                     major_segments=32, minor_segments=6)
    return _finish(bpy.context.active_object, name, m, collection, 0)


def sphere(name, r, x=0, y=0, z=0, m=None, scale=(1, 1, 1), collection="asset"):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=(x, y, z), segments=16, ring_count=8)
    o = bpy.context.active_object
    o.scale = scale
    bpy.ops.object.transform_apply(scale=True)
    bpy.ops.object.shade_smooth()
    return _finish(o, name, m, collection, 0)


def prism(name, w, length, h, x=0, y=0, z=0, m=None, axis="x", collection="asset"):
    """Triangular (gable/saw-tooth) prism, base w wide, ridge h high, running along axis."""
    me = bpy.data.meshes.new(name)
    a, b = -length / 2, length / 2
    if axis == "x":
        v = [(a, -w / 2, 0), (a, w / 2, 0), (a, 0, h), (b, -w / 2, 0), (b, w / 2, 0), (b, 0, h)]
    else:
        v = [(-w / 2, a, 0), (w / 2, a, 0), (0, a, h), (-w / 2, b, 0), (w / 2, b, 0), (0, b, h)]
    f = [(0, 1, 2), (5, 4, 3), (0, 3, 4, 1), (1, 4, 5, 2), (2, 5, 3, 0)]
    me.from_pydata(v, [], f)
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    me.update()
    o = bpy.data.objects.new(name, me)
    o.location = (x, y, z)
    col(collection).objects.link(o)
    if m is not None:
        o.data.materials.append(m)
    return o


def tusk(name, length, r, x, y, z, yaw_deg, lean_deg, m, bend_deg=35):
    """Curved bone tusk rising from (x, y, z), leaning outward toward yaw."""
    o = cyl(name, r, length, x, y, z, m, verts=12, r2=r * 0.12, bevel=0)
    o.location.z = z + length / 2
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    # subdivide along length so the bend is smooth
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.subdivide(number_cuts=6)
    bpy.ops.object.mode_set(mode="OBJECT")
    mod = o.modifiers.new("bend", "SIMPLE_DEFORM")
    mod.deform_method = "BEND"
    mod.angle = math.radians(bend_deg)
    mod.deform_axis = "X"
    bpy.ops.object.modifier_apply(modifier="bend")
    # pivot to base, then lean and rotate
    o.rotation_euler = (0, math.radians(lean_deg), math.radians(yaw_deg))
    return o


def door(name, w, h, x, y, z=0.15, m=None, face="-y", depth=0.12):
    if face in ("-y", "+y"):
        return box(name, w, depth, h, x, y, z, m, bevel=0.01)
    return box(name, depth, w, h, x, y, z, m, bevel=0.01)


def human(x, y):
    """1.8 m scale figure (reference collection, not exported)."""
    m = mat("ref_human", (0.9, 0.35, 0.1))
    cyl("scale_human_body", 0.22, 1.5, x, y, 0, m, verts=12, collection="reference", bevel=0)
    sphere("scale_human_head", 0.15, x, y, 1.65, m, collection="reference")


def pad(w, d, m, h=0.15):
    p = box("pad", w, d, h, 0, 0, 0, m, bevel=0.02)
    # 1 m grid lines as a reference wire plane
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=int(w), y_subdivisions=int(d), size=1,
                                    location=(0, 0, h + 0.005))
    g = bpy.context.active_object
    g.scale = (w, d, 1)
    bpy.ops.object.transform_apply(scale=True)
    _finish(g, "footprint_grid", mat("ref_grid", (0.1, 0.1, 0.1)), "reference", 0)
    g.display_type = "WIRE"
    return p


def water(w, d, x=0, y=0, z=-0.35):
    box("water", w, d, 0.05, x, y, z, mat("ref_water", (0.1, 0.3, 0.45), rough=0.1, alpha=0.7),
        bevel=0, collection="reference")


# --------------------------------------------------------------------------- palettes

def human_mats():
    return dict(
        ceramic=mat("dom_ceramic", (0.82, 0.83, 0.84), rough=0.45),
        steel=mat("dom_steel", (0.33, 0.35, 0.38), metal=0.8, rough=0.35),
        dark=mat("dom_dark", (0.09, 0.1, 0.12), metal=0.3, rough=0.5),
        blue=mat("dom_blue", (0.08, 0.2, 0.42), rough=0.4),
        cyan=mat("dom_aether", (0.25, 0.85, 1.0), emit=3.0),
        concrete=mat("dom_concrete", (0.42, 0.42, 0.42), rough=0.85),
        yellow=mat("dom_hazard", (0.85, 0.62, 0.08), rough=0.5),
        glass=mat("dom_glass", (0.55, 0.75, 0.7), rough=0.1, alpha=0.6),
        green=mat("dom_crops", (0.3, 0.55, 0.2), rough=0.8),
    )


def orc_mats():
    return dict(
        steel=mat("cln_steel", (0.14, 0.13, 0.12), metal=0.8, rough=0.55),
        stone=mat("cln_stone", (0.33, 0.31, 0.28), rough=0.9),
        bone=mat("cln_bone", (0.82, 0.74, 0.56), rough=0.6),
        timber=mat("cln_timber", (0.28, 0.18, 0.1), rough=0.85),
        hide=mat("cln_hide", (0.42, 0.12, 0.1), rough=0.9),
        amber=mat("cln_aether", (1.0, 0.55, 0.08), emit=4.0),
        ground=mat("cln_ground", (0.3, 0.28, 0.25), rough=0.95),
        dark=mat("cln_dark", (0.06, 0.05, 0.05), rough=0.7),
    )


# --------------------------------------------------------------------------- Human Dominion

def h_dom_bld_01(w, d):  # Command Center: radial octagon, raised core, helipad, mast
    M = human_mats(); pad(w, d, M["concrete"])
    o8 = math.radians(22.5)
    cyl("base_octagon", 3.7, 2.2, 0, 0, 0.15, M["ceramic"], verts=8, rot=(0, 0, o8))
    cyl("window_band", 3.72, 0.25, 0, 0, 1.5, M["cyan"], verts=8, rot=(0, 0, o8), bevel=0)
    for i in range(4):  # radial wings / buttresses
        a = math.radians(45 + 90 * i)
        box(f"wing_{i}", 1.4, 1.0, 1.7, 3.2 * math.cos(a), 3.2 * math.sin(a), 0.15, M["steel"],
            rot=(0, 0, a))
    cyl("upper_tier", 2.3, 1.5, 0, 0, 2.35, M["ceramic"], verts=8, rot=(0, 0, o8))
    cyl("core_glow", 1.0, 0.6, 0, 0, 3.85, M["cyan"], verts=8, rot=(0, 0, o8), bevel=0)
    cyl("helipad", 1.9, 0.15, 0, 0, 4.45, M["dark"], verts=8, rot=(0, 0, o8))
    ring("helipad_ring", 1.3, 0.06, 0, 0, 4.6, M["yellow"])
    cyl("mast", 0.12, 3.6, -1.6, 1.6, 3.85, M["steel"], verts=8)
    sphere("mast_dish", 0.35, -1.35, 1.6, 6.6, M["ceramic"], scale=(0.4, 1, 1))
    door("main_gate", 1.6, 1.4, 0, -3.62, m=M["dark"])
    for sx in (-1.2, 1.2):
        box(f"banner_{sx}", 0.5, 0.05, 1.1, sx, -3.66, 0.6, M["blue"], bevel=0)
    human(w / 2 + 0.8, -d / 2 + 0.5)


def h_dom_bld_02(w, d):  # Barracks: compact two-storey block, saw-tooth roof, drill yard corner
    M = human_mats(); pad(w, d, M["concrete"])
    box("main_block", 6.0, 3.4, 3.4, 0, 1.3, 0.15, M["ceramic"])
    box("stripe", 6.02, 3.42, 0.25, 0, 1.3, 1.9, M["blue"], bevel=0)
    for i in range(4):
        prism(f"sawtooth_{i}", 1.4, 3.2, 1.0, -2.25 + 1.5 * i, 1.3, 3.55, M["steel"], axis="y")
    door("equipment_door", 1.6, 1.6, -1.4, -0.42, m=M["dark"])
    door("personnel_door", 0.9, 1.4, 0.4, -0.42, m=M["dark"])
    box("canopy", 2.2, 1.2, 0.12, -1.6, -1.0, 2.0, M["steel"])
    for x in (-2.6, -0.6):
        cyl(f"canopy_post_{x}", 0.06, 1.85, x, -1.5, 0.15, M["steel"], verts=8)
    for x0, y0, x1, y1 in ((0.6, -2.9, 2.9, -2.9), (2.9, -2.9, 2.9, -0.6), (0.6, -2.9, 0.6, -0.6)):
        box(f"fence_{x0}_{y0}", max(abs(x1 - x0), 0.06), max(abs(y1 - y0), 0.06), 1.0,
            (x0 + x1) / 2, (y0 + y1) / 2, 0.15, M["steel"], bevel=0)
    human(w / 2 + 0.8, -d / 2 + 0.5)


def h_dom_bld_03(w, d):  # Farm: greenhouse vaults around service core, two water towers
    M = human_mats(); pad(w, d, M["concrete"])
    box("service_core", 1.3, 3.4, 2.2, 0, -0.3, 0.15, M["ceramic"])
    box("core_roof_units", 0.9, 1.2, 0.5, 0, 0.2, 2.35, M["steel"])
    for sx in (-1.45, 1.45):
        for sy in (-1.3, 0.6):
            cyl(f"vault_{sx}_{sy}", 0.8, 1.6, sx, sy, 0.15, M["glass"], verts=24,
                rot=(0, math.radians(90), 0), centered=True, bevel=0)
            box(f"crops_{sx}_{sy}", 1.5, 1.4, 0.3, sx, sy, 0.15, M["green"], bevel=0)
    for sx in (-0.75, 0.75):
        cyl(f"water_tower_{sx}", 0.5, 2.8, sx, 1.95, 0.15, M["ceramic"], verts=20)
        sphere(f"water_tower_cap_{sx}", 0.5, sx, 1.95, 2.95, M["ceramic"], scale=(1, 1, 0.4))
        cyl(f"water_band_{sx}", 0.51, 0.3, sx, 1.95, 1.8, M["blue"], verts=20, bevel=0)
    door("farm_door", 0.9, 1.3, 0, -2.02, m=M["dark"])
    human(w / 2 + 0.8, -d / 2 + 0.5)


def h_dom_bld_04(w, d):  # Depot: squat block, gantry crane over cargo bay, round vault
    M = human_mats(); pad(w, d, M["concrete"])
    box("storage_block", 2.9, 3.2, 2.6, -0.95, 0.75, 0.15, M["ceramic"])
    box("stripe", 2.92, 3.22, 0.2, -0.95, 0.75, 1.9, M["blue"], bevel=0)
    door("loading_door", 1.8, 1.7, -0.95, -0.9, m=M["dark"])
    for x in (0.9, 2.3):
        for y in (-0.2, 1.9):
            box(f"gantry_leg_{x}_{y}", 0.18, 0.18, 3.0, x, y, 0.15, M["yellow"])
    for y in (-0.2, 1.9):
        box(f"gantry_beam_{y}", 1.6, 0.2, 0.25, 1.6, y, 3.15, M["yellow"])
    box("gantry_bridge", 0.3, 2.3, 0.25, 1.6, 0.85, 3.15, M["yellow"])
    box("hook_block", 0.3, 0.3, 0.4, 1.6, 0.85, 2.3, M["steel"])
    for i, (x, y) in enumerate(((1.3, 0.4), (1.9, 1.2), (1.4, 1.4))):
        box(f"crate_{i}", 0.6, 0.6, 0.55, x, y, 0.15, M["steel"])
    cyl("aether_vault", 0.85, 1.8, 1.45, -1.55, 0.15, M["ceramic"], verts=24)
    sphere("vault_dome", 0.85, 1.45, -1.55, 1.95, M["ceramic"], scale=(1, 1, 0.45))
    cyl("vault_glow", 0.87, 0.2, 1.45, -1.55, 1.2, M["cyan"], verts=24, bevel=0)
    human(w / 2 + 0.8, -d / 2 + 0.5)


def h_dom_bld_05(w, d):  # Armored Hangar: barrel-vault ground bay + VTOL pad on pylon
    M = human_mats(); pad(w, d, M["concrete"])
    box("bay_walls", 4.8, 5.6, 1.4, -0.9, 0.3, 0.15, M["ceramic"])
    cyl("barrel_vault", 2.4, 5.6, -0.9, 0.3, 1.55, M["ceramic"], verts=32,
        rot=(math.radians(90), 0, 0), centered=True)
    for i in range(5):
        cyl(f"vault_rib_{i}", 2.48, 0.18, -0.9, -2.1 + 1.2 * i, 1.55, M["steel"], verts=32,
            rot=(math.radians(90), 0, 0), centered=True, bevel=0)
    door("vehicle_door", 3.6, 2.8, -0.9, -2.45, m=M["dark"])
    box("door_hazard", 3.7, 0.05, 0.2, -0.9, -2.52, 0.15, M["yellow"], bevel=0)
    cyl("vtol_pylon", 0.55, 3.0, 2.45, 2.2, 0.15, M["steel"], verts=12)
    cyl("vtol_pad", 1.3, 0.18, 2.45, 2.2, 3.15, M["dark"], verts=24)
    ring("vtol_ring", 0.95, 0.05, 2.45, 2.2, 3.33, M["yellow"])
    box("pad_bridge", 1.2, 0.5, 0.2, 1.6, 2.2, 2.9, M["steel"])
    cyl("hangar_mast", 0.08, 1.6, -2.6, 2.4, 3.9, M["steel"], verts=8)
    human(w / 2 + 0.8, -d / 2 + 0.5)


def h_dom_bld_06(w, d):  # Coastal Shipyard: gantry over dry dock opening to water (+Y)
    M = human_mats()
    box("land_pad", w, 2.6, 0.15, 0, -1.7, 0, M["concrete"])
    water(w + 4, 7, 0, 2.6)
    box("fab_hall", 2.6, 2.2, 2.6, -2.1, -1.8, 0.15, M["ceramic"])
    box("fab_stripe", 2.62, 2.22, 0.2, -2.1, -1.8, 1.8, M["blue"], bevel=0)
    for x in (-0.2, 2.6):
        box(f"quay_{x}", 0.8, 5.6, 0.5, x, 0.2, -0.35, M["concrete"])
    box("dock_floor", 2.0, 4.2, 0.1, 1.2, 0.9, -0.6, M["steel"], bevel=0)
    box("dock_gate", 2.0, 0.25, 0.9, 1.2, 2.9, -0.6, M["steel"])
    box("hull_cradle_ship", 1.2, 3.0, 0.9, 1.2, 0.7, -0.5, M["ceramic"])
    for y in (-0.8, 2.2):
        for x in (-0.2, 2.6):
            box(f"gantry_leg_{x}_{y}", 0.25, 0.25, 4.2, x, y, 0.15, M["steel"])
        box(f"gantry_beam_{y}", 3.1, 0.3, 0.35, 1.2, y, 4.35, M["steel"])
    box("gantry_trolley", 0.6, 3.3, 0.4, 1.2, 0.7, 4.4, M["yellow"])
    human(-w / 2 - 0.8, -d / 2 + 0.5)


# --------------------------------------------------------------------------- Orc Clans

def o_cln_bld_01(w, d):  # War Hall: stepped ziggurat, tusk buttresses, crystal crown
    M = orc_mats(); pad(w, d, M["ground"])
    for i, (s, h) in enumerate(((7.0, 1.6), (5.4, 1.4), (3.8, 1.3))):
        z = 0.15 + sum(hh for _, hh in ((7.0, 1.6), (5.4, 1.4), (3.8, 1.3))[:i])
        box(f"tier_{i}", s, s, h, 0, 0.2, z, M["stone"], rot=(0, 0, math.radians(2 * i)))
        box(f"tier_band_{i}", s + 0.06, s + 0.06, 0.18, 0, 0.2, z + h - 0.25, M["steel"], bevel=0)
    cyl("crown_ring", 1.1, 0.7, 0, 0.2, 4.45, M["steel"], verts=10)
    for i in range(5):
        a = 2 * math.pi * i / 5
        cyl(f"crystal_{i}", 0.25, 1.2, 0.45 * math.cos(a), 0.2 + 0.45 * math.sin(a), 4.9, M["amber"],
            verts=6, r2=0.02, bevel=0)
    cyl("crystal_main", 0.35, 1.8, 0, 0.2, 4.9, M["amber"], verts=6, r2=0.02, bevel=0)
    for i, (x, y) in enumerate(((-3.4, -3.2), (3.4, -3.2), (-3.4, 3.4), (3.4, 3.4))):
        tusk(f"tusk_{i}", 3.6, 0.28, x, y, 0.15, math.degrees(math.atan2(y, x)) + 180, 18, M["bone"])
    box("platform", 2.2, 2.2, 0.25, 2.4, 2.4, 4.3, M["timber"])
    for x, y in ((1.5, 1.5), (3.3, 1.5), (1.5, 3.3), (3.3, 3.3)):
        cyl(f"platform_post_{x}_{y}", 0.1, 4.15, x, y, 0.15, M["timber"], verts=6)
    door("gate", 1.8, 1.6, 0, -3.32, m=M["dark"])
    sphere("gate_skull", 0.4, 0, -3.45, 2.1, M["bone"], scale=(1.2, 0.7, 0.9))
    for sx in (-1.6, 1.6):
        box(f"banner_{sx}", 0.6, 0.05, 1.3, sx, -3.36, 0.7, M["hide"], bevel=0)
    human(w / 2 + 0.8, -d / 2 + 0.5)


def o_cln_bld_02(w, d):  # War Forge: furnace mound, huge leaning chimney, forge mouth
    M = orc_mats(); pad(w, d, M["ground"])
    box("forge_mound", 4.6, 4.2, 2.2, -0.2, 0.3, 0.15, M["stone"])
    prism("hide_roof", 4.4, 4.0, 1.1, -0.2, 0.3, 2.35, M["hide"], axis="x")
    cyl("forge_mouth", 0.9, 0.3, -1.1, -1.85, 0.9, M["amber"], verts=16,
        rot=(math.radians(90), 0, 0), centered=True, bevel=0)
    box("mouth_frame", 2.3, 0.3, 0.35, -1.1, -1.9, 1.85, M["steel"])
    door("exit_gate", 1.3, 1.5, 1.2, -1.82, m=M["dark"])
    cyl("chimney", 0.6, 5.2, -1.8, 1.7, 0.15, M["steel"], verts=12, r2=0.5,
        rot=(math.radians(-8), math.radians(-10), 0))
    for z in (1.5, 3.0, 4.3):
        cyl(f"chimney_band_{z}", 0.66, 0.25, -1.8 - 0.17 * z / 1.5 * 0.5, 1.7 + 0.14 * z / 1.5 * 0.5, z,
            M["timber"], verts=12, rot=(math.radians(-8), math.radians(-10), 0), bevel=0)
    for i, (x, y) in enumerate(((-2.7, -2.5), (2.6, -2.5), (2.6, 2.4))):
        tusk(f"tusk_{i}", 2.6, 0.22, x, y, 0.15, math.degrees(math.atan2(y, x)) + 180, 15, M["bone"])
    cyl("crystal_cage", 0.45, 0.9, 1.6, 1.6, 2.35, M["steel"], verts=8)
    cyl("crystal", 0.25, 1.0, 1.6, 1.6, 2.6, M["amber"], verts=6, r2=0.02, bevel=0)
    box("bellows", 0.9, 1.4, 0.8, 2.5, 0.3, 0.15, M["timber"])
    human(w / 2 + 0.8, -d / 2 + 0.5)


def o_cln_bld_03(w, d):  # War Engine Foundry: open skeletal gantry around assembly pit
    M = orc_mats(); pad(w, d, M["ground"])
    box("assembly_pit", 4.2, 4.6, 0.05, -0.4, 0, 0.12, M["dark"], bevel=0)
    corners = [(-2.8, -2.6), (2.0, -2.6), (-2.8, 2.6), (2.0, 2.6)]
    for x, y in corners:
        box(f"post_{x}_{y}", 0.45, 0.45, 4.6, x, y, 0.15, M["timber"])
        box(f"post_foot_{x}_{y}", 0.9, 0.9, 0.6, x, y, 0.15, M["stone"])
    for y in (-2.6, 2.6):
        box(f"top_beam_x_{y}", 5.3, 0.4, 0.45, -0.4, y, 4.45, M["timber"])
    for x in (-2.8, 2.0):
        box(f"top_beam_y_{x}", 0.4, 5.6, 0.45, x, 0, 4.45, M["timber"])
    box("hoist_bridge", 0.6, 5.6, 0.4, -0.4, 0, 4.9, M["steel"])
    box("hoist_claw", 0.7, 0.7, 0.9, -0.4, 0, 3.6, M["steel"])
    for i, (x, y) in enumerate(corners):
        tusk(f"tusk_{i}", 3.2, 0.22, x + (0.4 if x < 0 else -0.4) * -1, y + (-0.5 if y < 0 else 0.5), 0.15,
             math.degrees(math.atan2(y, x)) + 180, 12, M["bone"])
    cyl("chamber", 0.9, 3.2, 2.7, 2.4, 0.15, M["stone"], verts=10)
    cyl("chamber_glow", 0.6, 1.2, 2.7, 2.4, 3.35, M["amber"], verts=6, r2=0.05, bevel=0)
    box("ramp", 2.6, 1.0, 0.2, -0.4, -3.0, 0.1, M["steel"])
    human(w / 2 + 0.8, -d / 2 + 0.5)


def o_cln_bld_04(w, d):  # Warehouse: low earth-sheltered store behind berms, hoist arm, casks
    M = orc_mats(); pad(w, d, M["ground"])
    box("store", 3.6, 3.0, 1.5, -0.3, 0.6, 0.15, M["stone"])
    prism("roof", 3.4, 3.8, 0.6, -0.3, 0.6, 1.65, M["hide"], axis="x")
    prism("berm_back", 1.4, 4.6, 1.4, -0.3, 2.3, 0.15, M["ground"], axis="x")
    prism("berm_left", 1.2, 3.6, 1.2, -2.3, 0.6, 0.15, M["ground"], axis="y")
    door("loading_face", 1.8, 1.2, -0.3, -0.92, m=M["dark"])
    cyl("hoist_post", 0.15, 2.8, 1.9, -0.6, 0.15, M["timber"], verts=8)
    box("hoist_arm", 0.18, 1.8, 0.18, 1.9, -1.2, 2.7, M["timber"], rot=(math.radians(15), 0, 0))
    for i, (x, y) in enumerate(((1.4, -1.9), (2.0, -1.9), (1.7, -1.4), (2.1, 1.6))):
        cyl(f"cask_{i}", 0.27, 0.7, x, y, 0.15, M["timber"], verts=12)
        cyl(f"cask_band_{i}", 0.28, 0.08, x, y, 0.45, M["amber"], verts=12, bevel=0)
    tusk("gate_tusk_l", 1.8, 0.15, -1.4, -1.2, 0.15, 90, 10, M["bone"])
    tusk("gate_tusk_r", 1.8, 0.15, 0.8, -1.2, 0.15, 90, 10, M["bone"])
    human(w / 2 + 0.8, -d / 2 + 0.5)


def o_cln_bld_05(w, d):  # Sky Roost: tall rock-and-iron tower, spiral launch perches
    M = orc_mats(); pad(w, d, M["ground"])
    cyl("tower", 1.7, 6.2, 0, 0.2, 0.15, M["stone"], verts=10, r2=1.0)
    for z in (1.6, 3.4, 5.2):
        cyl(f"tower_band_{z}", 1.7 - 0.11 * z + 0.05, 0.25, 0, 0.2, z, M["steel"], verts=10, bevel=0)
    for i, z in enumerate((1.8, 3.0, 4.2, 5.4)):
        a = math.radians(-90 + 90 * i)
        r = 1.6 - 0.1 * z
        box(f"perch_{i}", 2.0, 0.5, 0.18, (r + 0.9) * math.cos(a), 0.2 + (r + 0.9) * math.sin(a), z,
            M["bone"], rot=(0, 0, a))
    for i in range(7):
        a = 2 * math.pi * i / 7
        cyl(f"crown_spike_{i}", 0.12, 1.2, 0.85 * math.cos(a), 0.2 + 0.85 * math.sin(a), 6.35, M["bone"],
            verts=6, r2=0.02, rot=(0.25 * math.sin(a), -0.25 * math.cos(a), 0), bevel=0)
    cyl("growth_chamber", 0.55, 0.8, 0, 0.2, 6.35, M["amber"], verts=8, bevel=0)
    door("roost_gate", 1.2, 1.4, 0, -1.4, m=M["dark"])
    human(w / 2 + 0.8, -d / 2 + 0.5)


def o_cln_bld_06(w, d):  # Tide Forge: fortified sea-gate arch over launch channel (+Y water)
    M = orc_mats()
    box("land_pad", w, 3.2, 0.15, 0, -1.9, 0, M["ground"])
    water(w + 4, 7, 0, 2.6)
    for x in (-2.3, 2.3):
        box(f"quay_{x}", 2.0, 4.4, 0.5, x, 1.2, -0.35, M["stone"])
        box(f"gate_tower_{x}", 1.4, 1.4, 4.4, x, 2.4, 0.15, M["stone"])
        box(f"tower_band_{x}", 1.46, 1.46, 0.2, x, 2.4, 3.6, M["steel"], bevel=0)
    box("gate_arch", 6.0, 1.2, 0.8, 0, 2.4, 4.0, M["stone"])
    box("water_gate", 3.0, 0.2, 1.4, 0, 2.6, -0.4, M["steel"])
    box("slipway", 2.4, 4.0, 0.15, 0, 0.4, -0.45, M["timber"], rot=(math.radians(-6), 0, 0))
    box("barge_hull", 1.6, 3.0, 0.9, 0, 0.4, -0.2, M["steel"])
    box("propulsion_forge", 2.4, 1.8, 2.0, -1.9, -2.2, 0.15, M["stone"])
    cyl("forge_glow", 0.5, 0.2, -1.9, -1.25, 1.0, M["amber"], verts=12, rot=(math.radians(90), 0, 0),
        centered=True, bevel=0)
    for x in (-2.3, 2.3):
        tusk(f"fender_tusk_{x}", 2.2, 0.18, x, 3.2, 0.15, 90, 25, M["bone"])
    human(-w / 2 - 0.8, -d / 2 + 0.5)


BUILDERS = {
    "H-DOM-BLD-01": ("Command Center", h_dom_bld_01), "H-DOM-BLD-02": ("Barracks", h_dom_bld_02),
    "H-DOM-BLD-03": ("Farm", h_dom_bld_03), "H-DOM-BLD-04": ("Depot", h_dom_bld_04),
    "H-DOM-BLD-05": ("Armored Hangar", h_dom_bld_05), "H-DOM-BLD-06": ("Coastal Shipyard", h_dom_bld_06),
    "O-CLN-BLD-01": ("War Hall", o_cln_bld_01), "O-CLN-BLD-02": ("War Forge", o_cln_bld_02),
    "O-CLN-BLD-03": ("War Engine Foundry", o_cln_bld_03), "O-CLN-BLD-04": ("Warehouse", o_cln_bld_04),
    "O-CLN-BLD-05": ("Sky Roost", o_cln_bld_05), "O-CLN-BLD-06": ("Tide Forge", o_cln_bld_06),
}


# --------------------------------------------------------------------------- pipeline

def footprints():
    out = {}
    for m in re.finditer(r"^\|\s*([^|]+?)\s*\|[^|]*\|[^|]*\|\s*(\d+)\s*[×x]\s*(\d+)\s*\|", STATS.read_text(), re.M):
        out[m.group(1).lower()] = (int(m.group(2)), int(m.group(3)))
    return out


def add_ortho_refs(aid, w, d):
    """Load the newest ort01 candidate as a reference image empty behind the model."""
    src = sorted((ART / "buildings" / aid.lower() / "chatgpt").glob("*-ort01-*.png"))
    if not src:
        return None
    img = bpy.data.images.load(str(src[-1]))
    e = bpy.data.objects.new("ref_ort01_sheet", None)
    e.empty_display_type = "IMAGE"
    e.data = img
    e.empty_display_size = max(w, d) * 3
    e.location = (0, max(w, d) * 1.5, max(w, d) * 0.75)
    e.rotation_euler = (math.radians(90), 0, 0)
    col("reference").objects.link(e)
    return src[-1].name


def render_preview(path, w, d, hmax):
    s = bpy.context.scene
    s.render.engine = "BLENDER_WORKBENCH"
    s.display.shading.light = "STUDIO"
    s.display.shading.color_type = "MATERIAL"
    s.display.shading.show_shadows = True
    s.display.shading.show_cavity = True
    s.render.resolution_x, s.render.resolution_y = 1200, 900
    s.render.film_transparent = False
    s.world = bpy.data.worlds.new("world")
    s.world.color = (0.08, 0.09, 0.11)
    cam_data = bpy.data.cameras.new("cam")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = max(w, d, hmax) * 1.9 + 2
    cam = bpy.data.objects.new("preview_camera", cam_data)
    col("reference").objects.link(cam)
    target = bpy.data.objects.new("preview_target", None)
    target.location = (0, 0, hmax * 0.35)
    col("reference").objects.link(target)
    cam.location = (24, -24, 24)  # isometric-style: 45 deg yaw, ~35 deg down
    con = cam.constraints.new("TRACK_TO")
    con.target = target
    con.track_axis = "TRACK_NEGATIVE_Z"
    con.up_axis = "UP_Y"
    s.camera = cam
    s.render.filepath = str(path)
    s.render.image_settings.file_format = "PNG"
    bpy.ops.render.render(write_still=True)


def build(aid):
    name, fn = BUILDERS[aid]
    w, d = footprints()[name.lower()]
    reset()
    _MATS.clear()
    fn(w, d)
    root = bpy.data.objects.new(aid, None)
    col("asset").objects.link(root)
    for o in col("asset").objects:
        if o is not root:
            o.parent = root
    root["footprint"] = f"{w}x{d}"
    root["scale"] = "1 unit = 1 m = 1 footprint cell; origin = footprint centre at ground; -Y front"
    root["status"] = "blockout (in-progress); not approved"
    ref = add_ortho_refs(aid, w, d)
    root["ortho_reference"] = ref or "none yet"
    hmax = max((o.matrix_world @ v.co).z for o in col("asset").objects if o.type == "MESH"
               for v in o.data.vertices)
    out = ART / "buildings" / aid.lower() / "blender"
    out.mkdir(parents=True, exist_ok=True)
    stem = out / f"{aid.lower()}_blockout"
    render_preview(stem.with_suffix(".png"), w, d, hmax)
    bpy.ops.object.select_all(action="DESELECT")
    for o in col("asset").objects:
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=str(stem.with_suffix(".glb")), export_format="GLB",
                              use_selection=True, export_apply=True, export_yup=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(stem.with_suffix(".blend")))
    print(f"BLOCKOUT {aid} {w}x{d} height={hmax:.2f}m ref={ref or '-'} -> {stem.relative_to(REPO)}")


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    for aid in (args or list(BUILDERS)):
        build(aid.upper())
