"""Shared by the factory stages (inside Blender): files, mesh arrays, pictures and checks.

Conventions: metres, the front faces -Y, the origin is on the ground at the centre.
"""
import json
import math
import struct
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

BODY, WEAPON, RIG = "Body", "Weapon", "CrimsonSkeleton"  # the bones are in skeleton.py


def tell(part, message):
    print("FACTORY " + json.dumps({"p": part, "m": message}), flush=True)


def check(name, ok, value, limit=None, level="error"):
    c = {"name": name, "ok": bool(ok), "value": str(value), "level": level}
    if limit is not None:
        c["limit"] = str(limit)
    return c


# --- scene and files
def empty_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def open_blend(path):
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)


def source(job, key):
    """Open the input .blend of a stage, or the file that was corrected by hand."""
    open_blend(job.get("corrected") or job["inputs"][key])
    old = bpy.data.objects.get("Skeleton")  # its name before 28 December 2026
    if old and old.type == "ARMATURE" and not bpy.data.objects.get(RIG):
        old.name = old.data.name = RIG


def select(objects, active=None):
    bpy.context.view_layer.update()  # forget objects that were just removed
    for o in bpy.context.view_layer.objects:
        if o:
            o.select_set(False)
    for o in objects:
        o.hide_set(False)
        o.select_set(True)
    bpy.context.view_layer.objects.active = active or objects[0]


def import_model(path, name):
    """One object with applied transforms from a GLB."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    new = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in new if o.type == "MESH"]
    if not meshes:
        raise ValueError(f"no mesh in {Path(path).name}")
    for o in meshes:
        world = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = world
    select(meshes)
    if len(meshes) > 1:
        bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for e in new:
        if e.name in bpy.data.objects and bpy.data.objects[e.name] is e and e is not o:
            bpy.data.objects.remove(e)
    o.name = o.data.name = name
    return o


def save_blend(path):
    bpy.ops.outliner.orphans_purge(do_recursive=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True, check_existing=False)


def export_glb(objects, path, animations=False, image="JPEG"):
    select(objects)
    bpy.ops.export_scene.gltf(
        filepath=str(path), export_format="GLB", use_selection=True, export_yup=True, export_image_format=image,
        export_jpeg_quality=92, export_skins=True, export_animations=animations, export_animation_mode="ACTIONS",
        export_force_sampling=True, export_def_bones=False, export_tangents=False, export_influence_nb=4, export_extras=False)
    plain_pictures(path)


def plain_pictures(path):
    """Remove colour profiles and comments from the JPEG pictures of a GLB. Godot cannot read a JPEG with a profile."""
    data = Path(path).read_bytes()
    size = struct.unpack_from("<I", data, 12)[0]
    head, rest = json.loads(data[20:20 + size]), bytearray(data[20 + size:])  # rest: length, type and bytes of the buffer
    for image in head.get("images", []):
        if image.get("mimeType") != "image/jpeg":
            continue
        view = head["bufferViews"][image["bufferView"]]
        at = 8 + view.get("byteOffset", 0)
        old = bytes(rest[at:at + view["byteLength"]])
        new, i = bytearray(old[:2]), 2
        while old[i + 1] != 0xDA:  # up to the start of the picture itself
            end = i + 2 + struct.unpack_from(">H", old, i + 2)[0]
            if old[i + 1] not in (0xE1, 0xE2, 0xFE):
                new += old[i:end]
            i = end
        new += old[i:]
        rest[at:at + len(old)] = new + bytes(len(old) - len(new))  # nothing moves; the rest stays unused
        view["byteLength"] = len(new)
    text = json.dumps(head, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    Path(path).write_bytes(struct.pack("<4sIIII", b"glTF", 2, 20 + len(text) + len(rest), len(text), 0x4E4F534A) + text + rest)


# --- mesh arrays
def coords(o):
    a = np.empty(len(o.data.vertices) * 3, np.float32)
    o.data.vertices.foreach_get("co", a)
    return a.reshape(-1, 3)


def set_coords(o, a):
    o.data.vertices.foreach_set("co", np.asarray(a, np.float32).ravel())
    o.data.update()


def triangles(o):
    """Vertex and loop indices of the triangulated mesh."""
    me = o.data
    me.calc_loop_triangles()
    v = np.empty(len(me.loop_triangles) * 3, np.int32)
    l = np.empty_like(v)
    me.loop_triangles.foreach_get("vertices", v)
    me.loop_triangles.foreach_get("loops", l)
    return v.reshape(-1, 3), l.reshape(-1, 3)


def tri_count(o):
    o.data.calc_loop_triangles()
    return len(o.data.loop_triangles)


def components(n, pairs):
    """Component label of each of `n` items connected by `pairs` (pointer jumping, no Python loop per item)."""
    label = np.arange(n)
    a, b = pairs[:, 0], pairs[:, 1]
    while True:
        low = np.minimum(label[a], label[b])
        new = label.copy()
        np.minimum.at(new, label[a], low)
        np.minimum.at(new, label[b], low)
        new = new[new]
        if np.array_equal(new, label):
            return np.unique(label, return_inverse=True)[1]
        label = new


def edges(o):
    a = np.empty(len(o.data.edges) * 2, np.int32)
    o.data.edges.foreach_get("vertices", a)
    return a.reshape(-1, 2)


def weld(o, distance):
    import bmesh

    bm = bmesh.new()
    bm.from_mesh(o.data)
    n = len(bm.verts)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=distance)
    n -= len(bm.verts)
    bm.to_mesh(o.data)
    bm.free()
    return n


def shade(o, angle=None):
    o.data.polygons.foreach_set("use_smooth", np.ones(len(o.data.polygons), bool))
    if angle is not None:
        select([o])
        bpy.ops.object.shade_smooth_by_angle(angle=math.radians(angle), keep_sharp_edges=False)


def image_array(img):
    a = np.empty(img.size[0] * img.size[1] * img.channels, np.float32)
    img.pixels.foreach_get(a)
    return a.reshape(img.size[1], img.size[0], img.channels)


def material_image(o, socket="Base Color"):
    """The image that feeds a socket of the object's first Principled material."""
    for m in o.data.materials:
        nodes = m.node_tree.nodes if m and m.node_tree else []
        for bsdf in (n for n in nodes if n.type == "BSDF_PRINCIPLED"):
            todo = [l.from_node for l in bsdf.inputs[socket].links]
            while todo:
                n = todo.pop()
                if n.type == "TEX_IMAGE" and n.image:
                    return n.image
                todo += [l.from_node for i in n.inputs for l in i.links]
    return None


def srgb(linear):
    return np.where(linear <= 0.0031308, linear * 12.92, 1.055 * np.power(np.clip(linear, 0, None), 1 / 2.4) - 0.055)


def face_colours(o):
    """sRGB base colour at the centre of each triangle of a textured object."""
    img = material_image(o)
    v, l = triangles(o)
    if img is None or not o.data.uv_layers.active:
        return v, np.full((len(v), 3), 0.5, np.float32)
    uv = np.empty(len(o.data.loops) * 2, np.float32)
    o.data.uv_layers.active.uv.foreach_get("vector", uv)
    c = uv.reshape(-1, 2)[l].mean(axis=1)
    a = image_array(img)  # pixels of an 8-bit image come as stored: sRGB
    x = np.clip((c[:, 0] % 1 * img.size[0]).astype(int), 0, img.size[0] - 1)
    y = np.clip((c[:, 1] % 1 * img.size[1]).astype(int), 0, img.size[1] - 1)
    return v, a[y, x, :3]


# --- fitting
def fit_figure(o, height):
    """Scale to `height`, feet on the ground, centred. Returns the matrix, so that other meshes can follow."""
    a = coords(o)
    lo, hi = a.min(0), a.max(0)
    s = height / float(hi[2] - lo[2])
    feet = a[a[:, 2] < lo[2] + 0.05 * (hi[2] - lo[2])]
    x = float(feet[:, 0].min() + feet[:, 0].max()) / 2  # between the feet: an asymmetric pauldron must not shift the body
    y = float(lo[1] + hi[1]) / 2
    m = Matrix.Scale(s, 4) @ Matrix.Translation((-x, -y, -float(lo[2])))
    o.data.transform(m)
    o.data.update()
    return m


def _level(o):
    """Stand a building or vehicle upright that was made from one tilted picture."""
    from upright import find_up

    turn = Vector(find_up(coords(o), triangles(o)[0])).rotation_difference(Vector((0, 0, 1)))
    return turn.to_matrix().to_4x4(), math.degrees(turn.angle)


def _pad_top(o):
    """Height of the ground pad: the lowest large level surface in the lower part of a building that stands upright."""
    a = coords(o)
    t = a[triangles(o)[0]]
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) / 2
    z, up, size = t[:, :, 2].mean(1), n[:, 2] > 0.97 * np.linalg.norm(n, axis=1), np.ptp(a[:, 2])
    low = up & (z < a[:, 2].min() + 0.45 * size)
    hist, edge = np.histogram(z[low], bins=90, weights=n[low, 2])
    wide = np.convolve(hist, np.ones(3), "same")
    k = int(np.nonzero(wide > 0.35 * wide.max())[0][0])
    k += int(hist[k:k + 3].argmax())
    return float(edge[k] + edge[k + 1]) / 2


PAD_ABOVE, PAD_BELOW = 0.05, 0.25  # metres: the pad shows a little and reaches into uneven ground


def strip_inside(o):
    """Take away the inner walls of a generated building, which nobody can ever see: up to half of its surface. The triangles
    and texels are better spent outside. Returns the share that went."""
    import bmesh
    from mathutils.bvhtree import BVHTree

    a, t = coords(o), triangles(o)[0]
    tree = BVHTree.FromPolygons(a.tolist(), t.tolist())
    k = np.arange(48) + 0.5  # evenly spread over the sky, and a little below the horizon
    z = 1 - k / 48 * 1.12
    turn = k * math.pi * (1 + math.sqrt(5))
    sky = [Vector((math.sqrt(1 - h * h) * math.cos(w), math.sqrt(1 - h * h) * math.sin(w), h)) for h, w in zip(z, turn)]
    order = np.random.default_rng(1).permutation(48)
    sky = [sky[i] for i in order]
    step = max(o.dimensions) * 5e-4
    centres = a[t].mean(1)
    seen = np.zeros(len(a), bool)
    for tri, p in zip(t, centres):
        p = Vector(p)
        if any(tree.ray_cast(p + d * step, d)[0] is None for d in sky):
            seen[tri] = True
    e = edges(o)
    for _ in range(3):  # a rim around what can be seen, so that no gap opens at the edges
        grow = seen[e].any(1)
        seen[e[grow].ravel()] = True
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.verts.ensure_lookup_table()
    before = len(bm.faces)
    bmesh.ops.delete(bm, geom=[bm.verts[i] for i in np.nonzero(~seen)[0]], context="VERTS")
    after = len(bm.faces)
    bm.to_mesh(o.data)
    bm.free()
    return 1 - after / max(1, before)


def found(o):
    """Prepare a placed building for a solid ground pad: cut off what hangs below the ground. The generated pad is thin, often
    torn, and open from below, so that a building looks hollow and seems to float. Returns the outline of the foot."""
    import bmesh

    cut = PAD_ABOVE - 0.07
    bm = bmesh.new()
    bm.from_mesh(o.data)
    everything = bm.verts[:] + bm.edges[:] + bm.faces[:]
    bmesh.ops.bisect_plane(bm, geom=everything, plane_co=(0, 0, cut), plane_no=(0, 0, 1), clear_inner=True)
    foot = [v.co.to_2d() for v in bm.verts if v.co.z < PAD_ABOVE + 0.12]
    bm.to_mesh(o.data)
    bm.free()
    if len(foot) < 3:
        return []
    from mathutils.geometry import convex_hull_2d
    ring = [foot[i] for i in convex_hull_2d(foot)]
    middle = sum(ring, Vector((0, 0))) / len(ring)
    simple = bmesh.new()
    base = simple.faces.new([simple.verts.new((*p, 0)) for p in ring])
    bmesh.ops.dissolve_limit(simple, angle_limit=math.radians(4), verts=simple.verts[:], edges=simple.edges[:])
    simple.faces.ensure_lookup_table()
    ring = [v.co.to_2d() for v in simple.faces[0].verts]
    simple.free()
    area = 0.5 * sum(a.cross(b) for a, b in zip(ring, ring[1:] + ring[:1]))
    if area < 0:
        ring.reverse()
    return [round(float(x), 5) for p in ring for x in middle + (p - middle) * 1.004]


def add_pad(o, outline, colour=None):
    """A closed block under the building, in the colour of the ground that the building stands on."""
    ring = [tuple(outline[i:i + 2]) for i in range(0, len(outline), 2)]
    n = len(ring)
    top, low = PAD_ABOVE - 0.012, -PAD_BELOW
    points = [(*p, z) for z in (top, low) for p in ring]
    faces = [list(range(n)), list(range(2 * n - 1, n - 1, -1))] + [[i, i + n, (i + 1) % n + n, (i + 1) % n] for i in range(n)]
    me = bpy.data.meshes.new("Pad")
    me.from_pydata(points, [], faces)
    me.uv_layers.new(name=o.data.uv_layers.active.name if o.data.uv_layers.active else "UVMap")
    pad = bpy.data.objects.new("Pad", me)
    bpy.context.scene.collection.objects.link(pad)
    colour = colour or _pad_colour(o)
    m = bpy.data.materials.new("Pad")
    m.use_nodes = True
    bsdf = next(x for x in m.node_tree.nodes if x.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*colour, 1)
    m.diffuse_color = (*colour, 1)
    bsdf.inputs["Roughness"].default_value = 0.9
    bsdf.inputs["Metallic"].default_value = 0.0
    me.materials.append(m)
    select([o, pad], o)
    bpy.ops.object.join()
    return colour


def _pad_colour(o):
    """Middle colour, linear, of the level surface that the building stands on."""
    v, rgb = face_colours(o)
    t = coords(o)[v]
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    on = (np.abs(t[:, :, 2].mean(1) - PAD_ABOVE) < 0.04) & (n[:, 2] > 0.9 * np.linalg.norm(n, axis=1))
    rgb = np.median(rgb[on], axis=0) if on.any() else np.array([0.2, 0.2, 0.2])
    return tuple(float(x) for x in np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4))


HERO_TURN = math.radians(-29)


def _square(o, long_side):
    """The turn about Z that brings the outline onto the axes, with the front towards -Y. In the hero pictures the
    front looks to the lower right."""
    from mathutils.geometry import box_fit_2d

    a = coords(o)[:, :2]
    angle = box_fit_2d([Vector(p) for p in a[:: max(1, len(a) // 5000)].tolist()])
    if not long_side:  # a round building fits a box at any angle: then go by the angle that all hero pictures share

        def box(t):
            return float(np.prod(np.ptp(a @ np.array([[math.cos(t), math.sin(t)], [-math.sin(t), math.cos(t)]]), axis=0)))
        if box(HERO_TURN) < 1.12 * box(angle):
            angle = HERO_TURN
    best = None
    for k in range(4):
        t = angle + k * math.pi / 2
        m = np.array([[math.cos(t), -math.sin(t)], [math.sin(t), math.cos(t)]])
        size = np.ptp(a @ m.T, axis=0)
        front = m.T @ np.array([0, -1])  # where the new front pointed before
        score = float(front @ np.array([0.6, -0.8])) + (0 if not long_side else 2.0 * float(size[1] > size[0]))
        if best is None or score > best[0]:
            best = (score, t)
    return Matrix.Rotation(best[1], 4, "Z"), math.degrees(best[1])


def place(o, job):
    """Bring a generated mesh to its size and place in the game. Returns the matrix and notes on what was done."""
    profile, notes = job["profile"], []
    if profile["kind"] == "humanoid":
        return fit_figure(o, profile["height"]), notes
    total = Matrix.Identity(4)

    def move(m):
        nonlocal total
        o.data.transform(m)
        total = m @ total
    if job["method"] == "pixal":  # Pixal3D from one picture: the model stands as the camera saw it. TRELLIS.2 stands it upright.
        m, tilt = _level(o)
        move(m)
        m, yaw = _square(o, profile["kind"] == "vehicle")
        move(m)
        notes.append(f"Made from one picture: levelled by {tilt:.0f} and turned by {yaw:.0f} degrees. If the front looks the wrong way, run again with a quarter turn.")
    if turn := int(job["params"].get("turn") or 0):
        move(Matrix.Rotation(math.radians(turn), 4, "Z"))
    a = coords(o)
    if profile["kind"] == "building":
        top = _pad_top(o)
        a = a[a[:, 2] > top - 0.01 * np.ptp(a[:, 2])]  # what hangs below the pad does not count
    lo, hi = a.min(0), a.max(0)
    size = hi - lo
    if profile["kind"] == "building":
        w, d = profile["footprint"]
        s = math.sqrt(w / size[0] * d / size[1])
        ground = top - PAD_ABOVE / s
    else:
        s = profile["height"] / size[2]
        ground = float(lo[2])
    move(Matrix.Scale(float(s), 4) @ Matrix.Translation((-float(lo[0] + hi[0]) / 2, -float(lo[1] + hi[1]) / 2, -ground)))
    o.data.update()
    return total, notes


def main_blend_objects():
    """The parts of the asset in the open file: body, weapon and skeleton, where they exist."""
    return [o for o in (bpy.data.objects.get(n) for n in (BODY, WEAPON, RIG)) if o]


# --- pictures
def _camera(scene):
    cam = bpy.data.objects.get("factory_camera")
    if not cam:
        cam = bpy.data.objects.new("factory_camera", bpy.data.cameras.new("factory_camera"))
        scene.collection.objects.link(cam)
    cam.data.type = "ORTHO"
    scene.camera = cam
    return cam


def render_views(objects, path, *, views=(0, 90, 180, 270), size=512, mode="TEXTURE", wire=False, bounds=None):
    """A row of Workbench pictures around the objects. Angle 0 is the front, 90 the figure's left side."""
    scene = bpy.context.scene
    keep = {o: o.hide_render for o in bpy.data.objects}
    for o in bpy.data.objects:
        o.hide_render = o not in objects
    extra = []
    sh = scene.display.shading
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.render_aa = "8"
    sh.light, sh.show_cavity = "STUDIO", not wire
    sh.color_type = mode
    sh.background_type = "WORLD"
    scene.world = scene.world or bpy.data.worlds.new("World")
    scene.world.color = (0.012, 0.014, 0.018)
    scene.view_settings.view_transform = "Standard"
    scene.render.resolution_x = scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    if wire:
        sh.color_type = "OBJECT"
        depsgraph = bpy.context.evaluated_depsgraph_get()
        for o in [o for o in objects if o.type == "MESH"]:
            mesh = bpy.data.meshes.new_from_object(o.evaluated_get(depsgraph))
            w = bpy.data.objects.new("factory_wire", mesh)
            w.matrix_world = o.matrix_world
            scene.collection.objects.link(w)
            mod = w.modifiers.new("wire", "WIREFRAME")
            mod.thickness, mod.offset, mod.use_even_offset = 0.0022, 1, False
            w.color = (0.02, 0.02, 0.02, 1)
            o.color = (0.72, 0.70, 0.66, 1)
            extra.append(w)
    if bounds is None:
        bounds = world_bounds(objects)
    lo, hi = Vector(bounds[0]), Vector(bounds[1])
    centre, reach = (lo + hi) / 2, max((hi - lo).to_2d().length, hi.z - lo.z)
    cam = _camera(scene)
    cam.data.ortho_scale = reach * 1.06
    cam.data.clip_end = 100
    tiles = []
    for i, angle in enumerate(views):
        a = math.radians(angle)
        eye = Vector((math.sin(a), -math.cos(a), 0.12)).normalized()
        cam.location = centre + eye * 20
        cam.rotation_euler = eye.to_track_quat("Z", "Y").to_euler()
        shot = Path(path).with_name(f".view{i}.png")
        scene.render.filepath = str(shot)
        bpy.ops.render.render(write_still=True)
        img = bpy.data.images.load(str(shot))
        tiles.append(image_array(img)[..., :4].copy())
        bpy.data.images.remove(img)
        shot.unlink()
    for w in extra:
        mesh = w.data
        bpy.data.objects.remove(w)
        bpy.data.meshes.remove(mesh)
    for o, hidden in keep.items():
        o.hide_render = hidden
    save_image(np.concatenate(tiles, axis=1), path)
    return tiles


def world_bounds(objects):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    pts = []
    for o in objects:
        if o.type == "MESH":
            e = o.evaluated_get(depsgraph)
            pts += [e.matrix_world @ Vector(c) for c in e.bound_box]
    a = np.array(pts)
    return a.min(0), a.max(0)


def save_image(a, path, fmt=None):
    """Write an RGBA array (bottom row first, values as they shall appear)."""
    fmt = fmt or ("WEBP" if str(path).endswith(".webp") else "PNG")
    img = bpy.data.images.new("factory_tmp", a.shape[1], a.shape[0], alpha=True)
    img.pixels.foreach_set(np.asarray(a, np.float32).ravel())
    s = bpy.context.scene.render.image_settings
    s.file_format, s.quality, s.color_mode = fmt, 88, "RGB"
    bpy.context.scene.view_settings.view_transform = "Standard"
    img.file_format = fmt
    img.filepath_raw = str(path)
    img.save(quality=88) if fmt == "WEBP" else img.save()
    bpy.data.images.remove(img)
    s.file_format, s.color_mode = "PNG", "RGBA"


def pictures(objects, out, wire=True, mode="TEXTURE"):
    """The standard pictures of a stage: four views, a thumbnail and the wireframe."""
    tiles = render_views(objects, out / "sheet.webp", mode=mode)
    save_image(tiles[0], out / "thumb.webp")
    files = {"sheet": "sheet.webp", "thumb": "thumb.webp"}
    if wire:
        render_views(objects, out / "wire.webp", views=(0, 180), size=1024, wire=True)
        files["wire"] = "wire.webp"
    return files


# --- mesh health
def health(o, prefix="", intersections=True):
    """Checks that apply to every mesh of the pipeline, on a welded copy: UV seams are not holes."""
    import bmesh
    from mathutils.bvhtree import BVHTree

    bm = bmesh.new()
    bm.from_mesh(o.data)
    split = len(bm.verts)
    size = max(o.dimensions) or 1
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=size * 1e-6)
    split -= len(bm.verts)
    bm.verts.index_update()
    bm.faces.index_update()
    bm.normal_update()
    n = {"vertices": len(bm.verts), "faces": len(bm.faces), "triangles": sum(len(f.verts) - 2 for f in bm.faces),
         "quads_percent": round(100 * sum(len(f.verts) == 4 for f in bm.faces) / max(1, len(bm.faces)), 1), "welded_seam_vertices": split}
    n["degenerate"] = sum(f.calc_area() < (size * 1e-6) ** 2 for f in bm.faces)
    n["loose_vertices"] = sum(not v.link_faces for v in bm.verts)
    n["open_edges"] = sum(len(e.link_faces) == 1 for e in bm.edges)
    n["non_manifold_edges"] = sum(len(e.link_faces) > 2 for e in bm.edges)
    n["flipped_edges"] = sum(len(e.link_faces) == 2 and not e.is_contiguous for e in bm.edges)
    pairs = np.array([[e.verts[0].index, e.verts[1].index] for e in bm.edges] or [[0, 0]])
    label = components(len(bm.verts), pairs)
    first = np.array([f.verts[0].index for f in bm.faces])
    owner = label[first]
    counts = np.bincount(owner)
    volume = np.zeros(len(counts))
    for f, c in zip(bm.faces, owner):
        volume[c] += f.calc_center_median().dot(f.normal) * f.calc_area()
    n["components"] = int((counts > 0).sum())
    n["small_components"] = int(((counts > 0) & (counts < 0.002 * len(bm.faces))).sum())
    whole = np.ones(len(counts), bool)  # an open shell has no volume to judge by
    for e in bm.edges:
        if len(e.link_faces) == 1:
            whole[label[e.verts[0].index]] = False
    n["inside_out_components"] = int(((volume < 0) & whole).sum())
    bad = {f.index for f in bm.faces if any(len(e.link_faces) != 2 for e in f.edges)}
    if intersections:
        tree = BVHTree.FromBMesh(bm, epsilon=0.0)
        vs = [{v.index for v in f.verts} for f in bm.faces]
        hits = {i for a, b in tree.overlap(tree) if a < b and not vs[a] & vs[b] for i in (a, b)}
        n["self_intersecting_faces"] = len(hits)
        bad |= hits
    centres = np.array([bm.faces[i].calc_center_median()[:] for i in bad]) if bad and not bm.faces.ensure_lookup_table() else np.zeros((0, 3))
    bm.free()
    share = n.get("self_intersecting_faces", 0) / max(1, n["faces"])
    checks = [
        check(prefix + "degenerate faces", n["degenerate"] == 0, n["degenerate"], 0, "warning"),
        check(prefix + "loose vertices", n["loose_vertices"] == 0, n["loose_vertices"], 0, "warning"),
        check(prefix + "closed surface", n["open_edges"] == 0, f"{n['open_edges']} open edges", 0, "warning"),
        check(prefix + "manifold edges", n["non_manifold_edges"] == 0, n["non_manifold_edges"], 0, "warning"),
        check(prefix + "normal orientation", n["flipped_edges"] == 0 and n["inside_out_components"] == 0,
              f"{n['flipped_edges']} flipped edges, {n['inside_out_components']} inside-out parts", 0),
        check(prefix + "connected parts", n["small_components"] == 0, f"{n['components']}, of which {n['small_components']} tiny", None, "warning"),
    ]
    if intersections:
        checks.append(check(prefix + "self-intersections", share < 0.01, f"{n['self_intersecting_faces']} faces ({share:.1%})", "1%", "warning"))
    return n, checks, centres
