"""Building gate against the hero: render an assembly through the solved hero camera and score it.

camera(cam_json, z_offset): set the scene camera from camsolve.py output (z_offset converts the
old kit pad top z = 0.05 to the component pipeline's z = 0).
iou(collection, mask_npy, scale=4, zscale=1.0, exclude=()): silhouette IoU at 1/scale resolution,
optionally with the parts (except `exclude`) scaled vertically about z = 0.
"""
import json
import os
import tempfile

import bpy
import numpy as np
from mathutils import Matrix, Vector


def camera(cam_json, z_offset=0.05):
    c = json.load(open(cam_json))
    sc = bpy.context.scene
    cam = bpy.data.objects.get("prev_cam") or bpy.data.objects.new("prev_cam", bpy.data.cameras.new("prev_cam"))
    if cam.name not in sc.collection.objects:
        sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.type = "PERSP"
    cam.data.lens, cam.data.sensor_width, cam.data.sensor_fit = c["lens"], c["sensor_width"], "HORIZONTAL"
    sc.render.resolution_x, sc.render.resolution_y = c["resolution"]
    loc, tgt = Vector(c["location"]) - Vector((0, 0, z_offset)), Vector(c["target"]) - Vector((0, 0, z_offset))
    cam.location = loc
    cam.rotation_euler = (tgt - loc).to_track_quat("-Z", "Y").to_euler()
    return cam


def alpha(scale=4):
    sc = bpy.context.scene
    keep = (sc.render.resolution_percentage, sc.render.film_transparent, sc.render.filepath)
    sc.render.resolution_percentage, sc.render.film_transparent = int(100 / scale), True
    sc.render.image_settings.file_format, sc.render.image_settings.color_mode = "PNG", "RGBA"
    path = os.path.join(tempfile.gettempdir(), "herogate_alpha.png")
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(path, check_existing=False)
    a = np.array(im.pixels[:]).reshape(im.size[1], im.size[0], 4)[::-1, :, 3] > 0.5
    bpy.data.images.remove(im)
    sc.render.resolution_percentage, sc.render.film_transparent, sc.render.filepath = keep
    return a


def iou(collection, mask_npy, scale=4, zscale=1.0, exclude=()):
    hm = np.load(mask_npy).astype(bool)[::scale, ::scale]
    objs = [o for o in collection.all_objects if o.name not in exclude]
    for o in bpy.data.objects:
        if o.type in {"MESH", "CURVE"}:
            o.hide_render = o not in set(collection.all_objects)
    for o in objs:
        o.matrix_world = Matrix.Scale(zscale, 4, (0, 0, 1))
    a = alpha(scale)
    for o in objs:
        o.matrix_world = Matrix.Identity(4)
    a = a[:hm.shape[0], :hm.shape[1]]
    return float((a & hm).sum() / (a | hm).sum())


def ground_point(px, py, z=0.0):
    """Back-project hero pixel (px, py) (origin top-left) onto the plane at height z."""
    sc = bpy.context.scene
    cam = sc.camera
    W, H = sc.render.resolution_x, sc.render.resolution_y
    sw = cam.data.sensor_width
    sh = sw * H / W
    x = (px / W - 0.5) * sw
    y = (0.5 - py / H) * sh
    d = cam.matrix_world.to_3x3() @ Vector((x, y, -cam.data.lens))
    o = cam.matrix_world.translation
    t = (z - o.z) / d.z
    return o + d * t


def project(p):
    """World point -> hero pixel (origin top-left)."""
    from bpy_extras.object_utils import world_to_camera_view
    sc = bpy.context.scene
    v = world_to_camera_view(sc, sc.camera, Vector(p))
    return (v.x * sc.render.resolution_x, (1 - v.y) * sc.render.resolution_y)
