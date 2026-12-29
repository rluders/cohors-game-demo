"""Stage 04: UVs, and base colour, normal and ORM baked from the generated mesh."""
import math

import bpy
import numpy as np
from mathutils import Matrix, Vector

import common as c
import project
from stage_retopo import normalise_weapon


def unwrap(o, size):
    """Automatic seams at sharp turns, islands of equal texel density, packed with a margin that survives mipmaps."""
    me = o.data
    while me.uv_layers:
        me.uv_layers.remove(me.uv_layers[0])
    me.uv_layers.new(name="UVMap")
    c.select([o])
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0, area_weight=0.6, correct_aspect=True, scale_to_bounds=False)
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.average_islands_scale()
    pack(o, size)
    for _ in range(3):  # an island may fold over itself: the faces that lie on others become islands of their own
        folded = overlapping(o)
        if len(folded) == 0:
            break
        detach(o, folded)
        c.select([o])
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.select_all(action="SELECT")
        pack(o, size)


def detach(o, faces):
    """Lay these faces flat beside the layout, each by itself, in the scale of the others."""
    me, uv = o.data, o.data.uv_layers.active.uv
    v, loops = c.triangles(o)
    t = np.empty(len(me.loops) * 2, np.float32)
    uv.foreach_get("vector", t)
    t, a = t.reshape(-1, 2)[loops], c.coords(o)[v]
    flat = np.abs((t[:, 1, 0] - t[:, 0, 0]) * (t[:, 2, 1] - t[:, 0, 1]) - (t[:, 1, 1] - t[:, 0, 1]) * (t[:, 2, 0] - t[:, 0, 0])).sum()
    scale = math.sqrt(flat / max(1e-12, np.linalg.norm(np.cross(a[:, 1] - a[:, 0], a[:, 2] - a[:, 0]), axis=1).sum()))
    x = 2.0
    for f in faces:
        p = me.polygons[f]
        corner = [me.vertices[i].co for i in p.vertices]
        right = max((corner[k] - corner[k - 1] for k in range(len(corner))), key=lambda e: e.length).normalized()
        up = p.normal.cross(right)
        flat = [Vector((e.dot(right), e.dot(up))) * scale for e in corner]
        low = Vector((min(e.x for e in flat), min(e.y for e in flat)))
        for i, e in zip(p.loop_indices, flat):
            uv[i].vector = e - low + Vector((x, 0))
        x += max(e.x for e in flat) - low.x + 0.01


def pack(o, size):
    """Called in edit mode, leaves it. The underside of a ground pad is never seen and gets next to no texture."""
    if "pad_outline" in o:
        bpy.ops.object.mode_set(mode="OBJECT")
        uv = o.data.uv_layers.active.uv
        for p in o.data.polygons:
            if p.normal.z < -0.99 and p.center.z < -0.9 * c.PAD_BELOW:
                middle = sum((uv[i].vector for i in p.loop_indices), Vector((0, 0))) / len(p.loop_indices)
                for i in p.loop_indices:
                    uv[i].vector = middle + (uv[i].vector - middle) * 0.05
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(rotate=True, margin_method="FRACTION", margin=6 / size, shape_method="CONCAVE")
    bpy.ops.object.mode_set(mode="OBJECT")


def overlapping(o):
    """The faces that share texels with others, with the faces around them."""
    found = []
    count, _ = uv_coverage(o, found=found)
    if not found:
        return np.zeros(0, int)
    face = np.empty(len(o.data.loop_triangles), np.int32)
    o.data.loop_triangles.foreach_get("polygon_index", face)
    hit = {int(face[t]) for t, box in found if (count[box] > 1).any()}
    return np.array(sorted(hit), int)


def uv_coverage(o, size=1024, found=None):
    """How many triangles cover each texel centre. More than one is an overlap."""
    _, loops = c.triangles(o)
    uv = np.empty(len(o.data.loops) * 2, np.float32)
    o.data.uv_layers.active.uv.foreach_get("vector", uv)
    t = uv.reshape(-1, 2)[loops].astype(np.float64)
    inside = float(((t > -1e-5) & (t < 1 + 1e-5)).all(axis=(1, 2)).mean())
    area = (t[:, 1, 0] - t[:, 0, 0]) * (t[:, 2, 1] - t[:, 0, 1]) - (t[:, 2, 0] - t[:, 0, 0]) * (t[:, 1, 1] - t[:, 0, 1])
    t[area < 0] = t[area < 0][:, ::-1]
    count = np.zeros((size, size), np.uint8)
    p = t * size
    lo = np.clip(np.floor(p.min(1) - 0.5).astype(int), 0, size)
    hi = np.clip(np.ceil(p.max(1) + 0.5).astype(int), 0, size)
    for i, (q, (x0, y0), (x1, y1)) in enumerate(zip(p, lo, hi)):
        if x1 <= x0 or y1 <= y0:
            continue
        x, y = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
        ok = np.ones(x.shape, bool)
        for a, b in ((0, 1), (1, 2), (2, 0)):
            ok &= (q[b, 0] - q[a, 0]) * (y - q[a, 1]) - (q[b, 1] - q[a, 1]) * (x - q[a, 0]) > 1e-9
        count[y0:y1, x0:x1] += ok
        if found is not None and ok.any():
            found.append((i, tuple(np.array(np.nonzero(ok)) + [[y0], [x0]])))
    return count, inside


def encoded(v):
    return 12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055


def emit(high, socket):
    """Make the high mesh glow with one channel of its material, so that it bakes without any light.

    Colours are passed on exactly as they are stored. Blender builds whose OpenColorIO cannot read their own profile
    switch colour management off; they would encode the colours a second time.
    """
    undo, spaces = [], {}
    for m in high.data.materials:
        nodes, links = m.node_tree.nodes, m.node_tree.links
        bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
        out = next(n for n in nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output)
        glow = nodes.new("ShaderNodeEmission")
        if socket is None:
            glow.inputs["Color"].default_value = (1, 1, 1, 1)
        elif bsdf.inputs[socket].links:
            links.new(bsdf.inputs[socket].links[0].from_socket, glow.inputs["Color"])
            for n in nodes:
                if n.type == "TEX_IMAGE" and n.image and n.image.colorspace_settings.name != "Non-Color":
                    spaces.setdefault(n.image, n.image.colorspace_settings.name)
                    n.image.colorspace_settings.name = "Non-Color"
        else:
            v = bsdf.inputs[socket].default_value
            glow.inputs["Color"].default_value = (*(encoded(x) for x in v[:3]), 1) if hasattr(v, "__len__") else (v, v, v, 1)
        links.new(glow.outputs[0], out.inputs["Surface"])
        undo.append((m, bsdf, out, glow))

    def restore():
        for image, space in spaces.items():
            image.colorspace_settings.name = space
        for m, bsdf, out, glow in undo:
            m.node_tree.links.new(bsdf.outputs[0], out.inputs["Surface"])
            m.node_tree.nodes.remove(glow)
    return restore


def bake(low, high, kind, size, distance, samples=1, margin=16):
    img = bpy.data.images.new(f"{low.name}_{kind}", size, size, alpha=False)
    img.colorspace_settings.name = "Non-Color"
    m = low.data.materials[0]
    node = m.node_tree.nodes.new("ShaderNodeTexImage")
    node.image = img
    m.node_tree.nodes.active = node
    scene = bpy.context.scene
    scene.cycles.samples = samples
    c.select([low, high], low)
    bpy.ops.object.bake(type=kind, use_selected_to_active=True, cage_extrusion=distance, max_ray_distance=distance * 2.5,
                        margin=margin, margin_type="EXTEND", normal_space="TANGENT", use_clear=True)
    m.node_tree.nodes.remove(node)
    return img


def grow(a, size):
    """Enlarge a square picture bilinearly."""
    n = a.shape[0]
    if n == size:
        return a
    at = np.clip((np.arange(size) + 0.5) * n / size - 0.5, 0, n - 1)
    i, f = at.astype(int), (at % 1).astype(np.float32)
    j = np.minimum(i + 1, n - 1)
    a = a[i] * (1 - f)[:, None] + a[j] * f[:, None]
    return a[:, i] * (1 - f) + a[:, j] * f


def write(name, path, pixels, colour=False):
    size = pixels.shape[0]
    img = bpy.data.images.new(name, size, size, alpha=False)
    img.colorspace_settings.name = "sRGB" if colour else "Non-Color"
    rgba = np.ones((size, size, 4), np.float32)
    rgba[..., :3] = pixels
    img.pixels.foreach_set(rgba.ravel())
    img.file_format = "PNG"
    img.filepath_raw = str(path)
    img.save()
    img.pack()
    return img


def material(name, base, normal, orm):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nodes, links = m.node_tree.nodes, m.node_tree.links
    bsdf = nodes["Principled BSDF"]

    def tex(img):
        n = nodes.new("ShaderNodeTexImage")
        n.image = img
        return n.outputs["Color"]
    links.new(tex(base), bsdf.inputs["Base Color"])
    nm = nodes.new("ShaderNodeNormalMap")
    links.new(tex(normal), nm.inputs["Color"])
    links.new(nm.outputs[0], bsdf.inputs["Normal"])
    sep = nodes.new("ShaderNodeSeparateColor")
    links.new(tex(orm), sep.inputs[0])
    links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
    group = bpy.data.node_groups.get("glTF Material Output") or bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
    if not group.interface.items_tree:
        group.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    g = nodes.new("ShaderNodeGroup")
    g.node_tree = group
    links.new(sep.outputs["Red"], g.inputs["Occlusion"])
    return m


def textures(low, high, size, distance, out, prefix, at, pictures=None, palette=None, source=None):
    """Bake one object. Returns its files, checks and statistics."""
    label = "weapon: " if prefix else ""
    unwrap(low, size)
    low.data.materials.clear()
    work = bpy.data.materials.new("bake")
    work.use_nodes = True
    low.data.materials.append(work)
    count, inside = uv_coverage(low)
    used = count > 0
    c.tell(at, f"{label}ray check")
    restore = emit(high, None)
    probe = bake(low, high, "EMIT", 1024, distance, margin=0)
    restore()
    hit = c.image_array(probe)[..., 0] > 0.5
    core = used.copy()  # texels on island borders are only partly covered; leave them out
    for axis in (0, 1):
        for step in (1, -1):
            core &= np.roll(used, step, axis)
    missed = float((core & ~hit).sum() / max(1, core.sum()))
    maps = {}
    for i, (key, socket) in enumerate((("base", "Base Color"), ("rough", "Roughness"), ("metal", "Metallic"))):
        c.tell(at + 0.05 + 0.05 * i, f"{label}baking {socket.lower()}")
        restore = emit(high, socket)
        maps[key] = c.image_array(bake(low, high, "EMIT", size, distance))[..., :3].copy()
        restore()
    painted = {}
    if pictures:
        maps["base"], painted = project.paint(low, maps["base"], pictures, lambda view: c.tell(at + 0.18, f"painting the {view} view"), source)
    if palette and not painted.get("from_references_percent"):
        whole = used if used.shape == maps["base"].shape[:2] else np.kron(used, np.ones((size // used.shape[0],) * 2, bool))
        maps["base"] = project.match(maps["base"], whole, *palette)
    c.tell(at + 0.2, f"{label}baking normals")
    maps["normal"] = c.image_array(bake(low, high, "NORMAL", size, distance))[..., :3].copy()
    c.tell(at + 0.25, f"{label}baking occlusion")
    small = min(1024, size)
    ao = grow(c.image_array(bake(low, high, "AO", small, distance, samples=48, margin=8))[..., 0].copy(), size)
    orm = np.stack([ao, np.clip(maps["rough"][..., 1], 0.05, 1), maps["metal"][..., 1]], axis=2)
    name = low.name
    images = [write(f"{name}_basecolor", out / f"{prefix}basecolor.png", maps["base"], True),
              write(f"{name}_normal", out / f"{prefix}normal.png", maps["normal"]),
              write(f"{name}_orm", out / f"{prefix}orm.png", orm)]
    low.data.materials.clear()
    low.data.materials.append(material(f"M_{name}", *images))
    overlap = float((count > 1).sum() / max(1, used.sum()))
    blue = maps["normal"][..., 2][::4, ::4][used if size == 4096 else np.ones_like(maps["normal"][..., 2][::4, ::4], bool)]
    area = sum(p.area for p in low.data.polygons)
    checks = [
        c.check(label + "UVs inside the tile", inside == 1, f"{inside:.1%}", "100%"),
        c.check(label + "UV overlap", overlap < 0.002, f"{overlap:.2%}", "0.2%"),
        c.check(label + "projection hits", missed < 0.01, f"{missed:.2%} of texels missed the source", "1%"),
        c.check(label + "UV space used", used.mean() > 0.45, f"{used.mean():.0%}", "45%", "warning"),
        c.check(label + "normal map plausible", float((blue < 0.5).mean()) < 0.02, f"{float((blue < 0.5).mean()):.1%} of texels point inwards", "2%", "warning"),
    ]
    layout = np.ones((1024, 1024, 4), np.float32)
    layout[..., :3] = np.where(count[..., None] > 1, (1.0, 0.1, 0.1), np.where(used[..., None], (0.35, 0.55, 0.75), (0.08, 0.09, 0.1)))
    c.save_image(layout, out / f"{prefix}uv.webp")
    stats = {f"{prefix}texture": size, f"{prefix}texels_per_metre": round(size * math.sqrt(float(used.mean()) / area))}
    stats |= painted
    return {f"{prefix}{k}": f"{prefix}{k}.png" for k in ("basecolor", "normal", "orm")} | {f"{prefix}uv": f"{prefix}uv.webp"}, checks, stats


def run(job, out):
    profile, params = job["profile"], job["params"]
    c.source(job, "low")
    low, weapon = bpy.data.objects[c.BODY], bpy.data.objects.get(c.WEAPON)
    c.tell(0.05, "loading the generated mesh")
    high = c.import_model(job["inputs"]["model"], "Source")
    if "source_matrix" in low:
        high.data.transform(Matrix([low["source_matrix"][i:i + 4] for i in (0, 4, 8, 12)]))
        if "pad_outline" in low:
            c.found(high)
            c.add_pad(high, list(low["pad_outline"]))
    else:  # made by an older version of the topology step, or the property was lost in an editor
        c.place(high, job)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.world = scene.world or bpy.data.worlds.new("World")
    distance = float(params.get("ray_distance") or max(low.dimensions) * 0.012)
    pictures, palette, source = {}, None, None
    if params.get("paint", "references") != "references":
        pass
    elif job["method"] != "multiview":
        palette = (job["inputs"]["hero"], job["inputs"]["hero_mask"]) if "hero_mask" in job["inputs"] else None
        if palette and "source_matrix" in low:
            matrix = np.array(low["source_matrix"][:], np.float64).reshape(4, 4)
            points = c.coords(high)
            pictures, source = {"hero": palette}, ((points @ np.linalg.inv(matrix)[:3, :3].T + np.linalg.inv(matrix)[:3, 3]).astype(np.float32), matrix)
    else:
        pictures = {v: (job["inputs"][v], job["inputs"][f"{v}_mask"]) for v in project.VIEWS if v in job["inputs"] and f"{v}_mask" in job["inputs"]}
    files, checks, stats = textures(low, high, profile["texture"], distance, out, "", 0.1, pictures, palette, source)
    bpy.data.objects.remove(high)
    if weapon and job["inputs"].get("weapon"):
        wh = c.import_model(job["inputs"]["weapon"], "WeaponSource")
        normalise_weapon(wh, profile)
        for o in bpy.data.objects:  # the figure stands where the weapon is baked and would shade it
            if o not in (weapon, wh):
                o.hide_render = True
        f, k, s = textures(weapon, wh, profile["weapon_texture"], profile["weapon_length"] * 0.012, out, "weapon_", 0.5)
        files, checks, stats = files | f, checks + k, stats | s
        bpy.data.objects.remove(wh)
        low.hide_render = False
    c.tell(0.85, "rendering")
    shown = [o for o in (low, weapon) if o]
    if weapon:
        weapon.location = (profile["height"] * 0.42, 0, profile["weapon_length"] * 0.3)
    bpy.context.view_layer.update()
    files |= c.pictures(shown, out, wire=False)
    c.export_glb(shown, out / "textured.glb")
    if weapon:
        weapon.location = (0, 0, 0)
    c.save_blend(out / "textured.blend")
    stats["ray_distance_mm"] = round(distance * 1000, 1)
    return {"files": {"main": "textured.glb", "blend": "textured.blend", **files}, "stats": stats, "checks": checks,
            "notes": ["The material has no opacity map: nothing on this asset is transparent."]}
