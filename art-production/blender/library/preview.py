"""Render review views of a library part and build a comparison sheet against its references.

views(obj, out_dir) renders front / side / rear / top (orthographic) and a 3/4 view at the
hero's camera direction (azimuth 25 deg to the right of front, 30 deg down) on light grey.
"""
import math
import os

import bpy
from mathutils import Vector

VIEWS = {  # name: (azimuth from front -Y, elevation, ortho)
    "front": (0, 0, True), "side": (90, 0, True), "rear": (180, 0, True), "top": (0, 90, True),
    "q34": (-25, 30, False),
}


def _setup(res):
    sc = bpy.context.scene
    try:
        sc.render.engine = "BLENDER_EEVEE_NEXT"
    except TypeError:
        sc.render.engine = "BLENDER_EEVEE"
    sc.render.resolution_x = sc.render.resolution_y = res
    sc.render.film_transparent = False
    w = sc.world or bpy.data.worlds.new("World")
    sc.world = w
    w.use_nodes = True
    bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs[0].default_value = (0.55, 0.55, 0.55, 1)
    bg.inputs[1].default_value = 1.0
    sun = bpy.data.objects.get("prev_sun")
    if not sun:
        sun = bpy.data.objects.new("prev_sun", bpy.data.lights.new("prev_sun", "SUN"))
        sc.collection.objects.link(sun)
    sun.data.energy = 3.0
    sun.rotation_euler = (math.radians(40), 0, math.radians(-35))
    cam = bpy.data.objects.get("prev_cam")
    if not cam:
        cam = bpy.data.objects.new("prev_cam", bpy.data.cameras.new("prev_cam"))
        sc.collection.objects.link(cam)
    sc.camera = cam
    return sc, cam


def views(obj, out_dir, res=768):
    os.makedirs(out_dir, exist_ok=True)
    sc, cam = _setup(res)
    lo = Vector(min(v[i] for v in obj.bound_box) for i in range(3))
    hi = Vector(max(v[i] for v in obj.bound_box) for i in range(3))
    c, size = (lo + hi) / 2, max(hi - lo)
    out = {}
    hidden = {o.name: o.hide_render for o in bpy.data.objects}
    for o in bpy.data.objects:
        if o.type in {"MESH", "CURVE"}:
            o.hide_render = o != obj
    for name, (az, el, ortho) in VIEWS.items():
        a, e = math.radians(az), math.radians(el)
        d = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
        cam.data.type = "ORTHO" if ortho else "PERSP"
        cam.data.ortho_scale = size * 1.15
        cam.data.lens = 50
        cam.location = c + d * size * (4 if ortho else 2.4)
        up = "Y" if el < 89 else "Y"
        cam.rotation_euler = (-d).to_track_quat("-Z", up).to_euler()
        if el >= 89:
            cam.rotation_euler = (0, 0, 0)
        sc.render.filepath = os.path.join(out_dir, f"{name}.png")
        bpy.ops.render.render(write_still=True)
        out[name] = sc.render.filepath
    for n, h in hidden.items():
        if n in bpy.data.objects:
            bpy.data.objects[n].hide_render = h
    return out
