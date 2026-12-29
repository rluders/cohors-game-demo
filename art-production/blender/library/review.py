"""Side-by-side review renders of an assembly against its hero (look, not just silhouette).

look(collection, cam_json, hero_png, out_png, zscale, z_offset): Cycles render through the solved
hero camera with soft warm key + sky fill (close to the AI hero lighting), heights scaled by
`zscale` (1/s from R-03) so proportions are compared like for like; writes hero | model | blend.
"""
import math

import bpy
from mathutils import Matrix

from library import herogate


def _light():
    sc = bpy.context.scene
    w = sc.world or bpy.data.worlds.new("World")
    sc.world = w
    w.use_nodes = True
    bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs[0].default_value = (0.78, 0.8, 0.84, 1)
    bg.inputs[1].default_value = 0.3
    sun = bpy.data.objects.get("review_sun")
    if not sun:
        sun = bpy.data.objects.new("review_sun", bpy.data.lights.new("review_sun", "SUN"))
        sc.collection.objects.link(sun)
    sun.data.energy, sun.data.angle = 3.4, math.radians(10)
    sun.data.color = (1.0, 0.93, 0.82)
    sun.rotation_euler = (math.radians(48), 0, math.radians(-40))
    for o in bpy.data.objects:  # the preview sun would double the key
        if o.type == "LIGHT" and o != sun:
            o.hide_render = True


def look(collection, cam_json, hero_png, out_png, zscale=1.0, z_offset=-0.05, samples=24, exclude=("pad",)):
    sc = bpy.context.scene
    herogate.camera(cam_json, z_offset)
    _light()
    prev = sc.render.engine
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.render.resolution_percentage = 50
    sc.render.film_transparent = False
    vs = sc.view_settings
    try:
        vs.view_transform = "Standard"   # the AI hero is plain sRGB; AgX/Filmic wash the colours out
    except TypeError:
        pass
    vs.look, vs.exposure, vs.gamma = "None", -1.0, 1.0
    objs = set(collection.all_objects)
    for o in bpy.data.objects:
        if o.type in {"MESH", "CURVE"}:
            o.hide_render = o not in objs
    for o in objs:
        if o.name not in exclude:
            o.matrix_world = Matrix.Scale(zscale, 4, (0, 0, 1))
    sc.render.filepath = out_png.replace(".png", "_model.png")
    bpy.ops.render.render(write_still=True)
    for o in objs:
        o.matrix_world = Matrix.Identity(4)
    sc.render.engine = prev
    sc.render.resolution_percentage = 100
    return sc.render.filepath
