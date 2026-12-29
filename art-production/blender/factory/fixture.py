"""Small textured test models for pipeline/tests/test_blender.py: a figure in A-pose, a blade and a hut on a pad.

    blender -b --factory-startup --python art-production/blender/factory/fixture.py -- <folder>
"""
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as c  # noqa: E402

OUT = Path(sys.argv[sys.argv.index("--") + 1])


def limb(a, b, r):
    a, b = Vector(a), Vector(b)
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=r, depth=(b - a).length, location=(a + b) / 2)
    o = bpy.context.object
    o.rotation_euler = (b - a).to_track_quat("Z", "Y").to_euler()
    return o


def box(at, size):
    bpy.ops.mesh.primitive_cube_add(size=1, location=at)
    o = bpy.context.object
    o.scale = size
    return o


def finish(parts, name, voxel, colour):
    c.select(parts)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    bpy.ops.object.join()
    o = bpy.context.object
    m = o.modifiers.new("v", "REMESH")
    m.mode, m.voxel_size = "VOXEL", voxel
    bpy.ops.object.modifier_apply(modifier="v")
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(island_margin=0.01)
    bpy.ops.object.mode_set(mode="OBJECT")
    image = bpy.data.images.new(name, 64, 64)
    image.pixels.foreach_set(np.tile(np.array([*colour, 1], np.float32), 64 * 64))
    image.pack()
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    t = mat.node_tree
    node = t.nodes.new("ShaderNodeTexImage")
    node.image = image
    t.links.new(node.outputs["Color"], t.nodes["Principled BSDF"].inputs["Base Color"])
    o.data.materials.clear()
    o.data.materials.append(mat)
    c.select([o])
    bpy.ops.export_scene.gltf(filepath=str(OUT / f"{name}.glb"), use_selection=True, export_format="GLB")
    bpy.data.objects.remove(o)


c.empty_scene()
parts = [limb((0, 0, 0.48), (0, 0, 0.80), 0.10), limb((-0.15, 0, 0.75), (0.15, 0, 0.75), 0.05), limb((0, 0, 0.78), (0, 0, 0.86), 0.04)]
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.075, location=(0, 0, 0.92))
parts.append(bpy.context.object)
for s in (-1, 1):
    parts += [limb((s * 0.15, 0, 0.75), (s * 0.33, 0, 0.40), 0.04), limb((s * 0.06, 0, 0.52), (s * 0.10, 0, 0.03), 0.05), box((s * 0.10, -0.04, 0.02), (0.08, 0.20, 0.04))]
finish(parts, "figure", 0.008, (0.45, 0.42, 0.25))
finish([limb((0, 0, 0), (0, 0, 0.4), 0.03), box((0, 0, 0.7), (0.03, 0.2, 0.6))], "blade", 0.01, (0.5, 0.5, 0.5))
finish([box((0, 0, 0.05), (3, 3, 0.1)), box((0, 0, 0.8), (2, 2, 1.5)), box((0, -1.05, 0.5), (0.6, 0.2, 0.8))], "hut", 0.03, (0.4, 0.3, 0.2))

# A clip as Mixamo delivers it: T-pose, its own bone names, centimetres, walking forward. The left leg swings to the front,
# the left upper arm goes straight down.
arm = bpy.data.armatures.new("Armature")
rig = bpy.data.objects.new("Armature", arm)
bpy.context.scene.collection.objects.link(rig)
c.select([rig])
bpy.ops.object.mode_set(mode="EDIT")
JOINTS = {"Hips": (None, (0, 0, 100), (0, 0, 110)), "Spine": ("Hips", (0, 0, 110), (0, 0, 122)), "Spine1": ("Spine", (0, 0, 122), (0, 0, 134)), "Spine2": ("Spine1", (0, 0, 134), (0, 0, 150)),
          "Neck": ("Spine2", (0, 0, 150), (0, 0, 160)), "Head": ("Neck", (0, 0, 160), (0, 0, 180))}
for side, x in (("Left", 1), ("Right", -1)):
    JOINTS |= {side + "Shoulder": ("Spine2", (5 * x, 0, 146), (18 * x, 0, 146)), side + "Arm": (side + "Shoulder", (18 * x, 0, 146), (45 * x, 0, 146)),
               side + "ForeArm": (side + "Arm", (45 * x, 0, 146), (72 * x, 0, 146)), side + "Hand": (side + "ForeArm", (72 * x, 0, 146), (82 * x, 0, 146)),
               side + "UpLeg": ("Hips", (9 * x, 0, 95), (9 * x, 0, 52)), side + "Leg": (side + "UpLeg", (9 * x, 0, 52), (9 * x, 0, 9)),
               side + "Foot": (side + "Leg", (9 * x, 0, 9), (9 * x, -13, 2)), side + "ToeBase": (side + "Foot", (9 * x, -13, 2), (9 * x, -20, 2))}
for name, (parent, head, tail) in JOINTS.items():
    b = arm.edit_bones.new("mixamorig:" + name)
    b.head, b.tail, b.parent = head, tail, arm.edit_bones["mixamorig:" + parent] if parent else None
bpy.ops.object.mode_set(mode="OBJECT")
rig.scale = (0.01,) * 3
bpy.context.scene.render.fps = 30


def world_turn(name, axis, degrees):
    p = rig.pose.bones["mixamorig:" + name]
    r = p.bone.matrix_local.to_3x3()
    p.rotation_mode = "QUATERNION"
    p.rotation_quaternion = (r.inverted() @ Matrix.Rotation(math.radians(degrees), 3, axis) @ r).to_quaternion()
    return p


for frame in range(0, 31, 5):
    part = frame / 30
    keys = [world_turn("LeftUpLeg", "X", -40 * math.sin(math.pi * part)), world_turn("LeftArm", "Y", 90)]
    for p in keys:
        p.keyframe_insert("rotation_quaternion", frame=frame)
    hips = rig.pose.bones["mixamorig:Hips"]
    hips.location = hips.bone.matrix_local.to_3x3().inverted() @ Vector((0, -150 * part, 0))
    hips.keyframe_insert("location", frame=frame)
bpy.context.scene.frame_start, bpy.context.scene.frame_end = 0, 30
bpy.ops.export_scene.fbx(filepath=str(OUT / "foreign.fbx"), use_selection=False, object_types={"ARMATURE"}, add_leaf_bones=False, bake_anim=True,
                         bake_anim_use_all_actions=False, bake_anim_use_nla_strips=False)
