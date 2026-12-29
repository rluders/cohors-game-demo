"""Paint the turnaround onto a baked texture, so that the model keeps the detail of the reference pictures.

Every texel takes its colour from the views it faces. Before that each view is bent a little, block by block, until its
features lie on those of the generated texture; otherwise edges appear twice. Places that no view sees keep the
generated texture. Rule R-19 forbids this with a hero picture that is only roughly lined up. A model generated from that
one picture is different: it still stands in the camera of the picture, so the camera is recovered from the outline, and
nothing is painted when the outlines do not agree.
"""
import bpy
import numpy as np

import common as c

# View: direction to the camera, image axis to the right, image axis up. The front is -Y; "right" is seen from -X.
# The view from above has the front at its right.
UP = (0, 0, 1)
VIEWS = {"front": ((0, -1, 0), (1, 0, 0), UP), "right": ((-1, 0, 0), (0, -1, 0), UP), "back": ((0, 1, 0), (-1, 0, 0), UP),
         "left": ((1, 0, 0), (0, 1, 0), UP), "top": (UP, (0, -1, 0), (1, 0, 0))}
RES = 1024
BLOCK, REACH = 64, 20  # pixels of a view


def geometry(low, size):
    """Position and normal of every texel."""
    out, m = [], low.data.materials[0]
    nodes, links = m.node_tree.nodes, m.node_tree.links
    target = next(n for n in nodes if n.type == "OUTPUT_MATERIAL")
    before = target.inputs["Surface"].links[0].from_socket if target.inputs["Surface"].links else None
    geo, glow, tex = nodes.new("ShaderNodeNewGeometry"), nodes.new("ShaderNodeEmission"), nodes.new("ShaderNodeTexImage")
    links.new(glow.outputs[0], target.inputs["Surface"])
    c.select([low])
    bpy.context.scene.cycles.samples = 1
    for socket in ("Position", "Normal"):
        half = nodes.new("ShaderNodeVectorMath")  # emission cannot be negative
        half.operation = "MULTIPLY_ADD"
        half.inputs[1].default_value, half.inputs[2].default_value = (0.01,) * 3, (0.5,) * 3
        links.new(geo.outputs[socket], half.inputs[0])
        links.new(half.outputs[0], glow.inputs["Color"])
        img = bpy.data.images.new(f"texel_{socket}", size, size, alpha=False, float_buffer=True)
        img.colorspace_settings.name = "Non-Color"
        tex.image = img
        nodes.active = tex
        bpy.ops.object.bake(type="EMIT", use_selected_to_active=False, margin=4, margin_type="EXTEND", use_clear=True)
        a = c.image_array(img)[..., :3]
        out += [(a - 0.5) * 100, a[..., 0] > 0] if socket == "Position" else [(a - 0.5) * 100]
        bpy.data.images.remove(img)
        nodes.remove(half)
    for n in (geo, glow, tex):
        nodes.remove(n)
    if before:
        links.new(before, target.inputs["Surface"])
    return out  # position, covered, normal


def read(path):
    img = bpy.data.images.load(str(path), check_existing=False)
    img.colorspace_settings.name = "Non-Color"  # as stored
    a = c.image_array(img)[::-1, :, :3].copy()  # top row first
    bpy.data.images.remove(img)
    return a


def blur(a, r):
    """Box blur along both axes, twice."""
    for _ in range(2):
        for axis in (0, 1):
            pad = [(r + 1, r) if k == axis else (0, 0) for k in range(a.ndim)]
            s = np.cumsum(np.pad(a, pad, mode="edge"), axis=axis, dtype=np.float64)
            n = s.shape[axis]
            a = ((np.take(s, range(2 * r + 1, n), axis) - np.take(s, range(0, n - 2 * r - 1), axis)) / (2 * r + 1)).astype(np.float32)
    return a


def sample(a, x, y):
    """Bilinear."""
    h, w = a.shape[:2]
    x, y = np.clip(x, 0, w - 1.001), np.clip(y, 0, h - 1.001)
    i, j = x.astype(np.int32), y.astype(np.int32)
    f, g = (x - i).astype(np.float32), (y - j).astype(np.float32)
    if a.ndim == 3:
        f, g = f[:, None], g[:, None]
    return (a[j, i] * (1 - f) + a[j, i + 1] * f) * (1 - g) + (a[j + 1, i] * (1 - f) + a[j + 1, i + 1] * f) * g


def flow(seen, filled, picture, mask):
    """How far each pixel of the seen model is from the same feature in the picture: (dx, dy) and the mean agreement."""
    def detail(a, m):
        g = a.mean(2)
        soft = blur(m.astype(np.float32), 12)
        return (blur(g, 1) - blur(g * m, 12) / np.maximum(soft, 1e-3)) * m
    p, q = detail(seen, filled), detail(picture, mask)
    step = BLOCK // 2
    grid = range(0, RES - BLOCK + 1, step)
    d, trust = np.zeros((len(grid), len(grid), 2), np.float32), np.zeros((len(grid), len(grid)), np.float32)
    win = np.hanning(BLOCK)[:, None] * np.hanning(BLOCK)[None]
    pad = REACH
    q_pad = np.pad(q, pad)
    for i, y in enumerate(grid):
        for j, x in enumerate(grid):
            a = p[y:y + BLOCK, x:x + BLOCK] * win
            if filled[y:y + BLOCK, x:x + BLOCK].mean() < 0.35 or a.std() < 0.004:
                continue
            b = q_pad[y:y + BLOCK + 2 * pad, x:x + BLOCK + 2 * pad]
            n = b.shape[0]
            fb = np.fft.rfft2(b)
            score = np.fft.irfft2(fb * np.conj(np.fft.rfft2(a, (n, n))), (n, n))[:2 * pad + 1, :2 * pad + 1]
            power = np.fft.irfft2(np.fft.rfft2(b * b) * np.conj(np.fft.rfft2(win * win, (n, n))), (n, n))[:2 * pad + 1, :2 * pad + 1]
            score = score / np.sqrt(np.maximum(power, 1e-6) * (p[y:y + BLOCK, x:x + BLOCK] ** 2).sum())
            u, v = np.mgrid[-pad:pad + 1, -pad:pad + 1]
            score = score - 0.0004 * (u * u + v * v)  # the nearest match wins
            k = np.unravel_index(score.argmax(), score.shape)
            d[i, j], trust[i, j] = (k[1] - pad, k[0] - pad), max(0.0, score[k])
    w = trust ** 2 + 1e-6
    smooth = np.stack([blur(d[..., k] * w, 1) / blur(w, 1) for k in (0, 1)], axis=2)
    lines = np.clip((np.arange(RES) - BLOCK / 2) / step, 0, len(grid) - 1.001)
    gx, gy = np.meshgrid(lines, lines)
    full = sample(smooth, gx.ravel(), gy.ravel()).reshape(RES, RES, 2)
    return full, float(np.average(trust, weights=trust > 0)) if (trust > 0).any() else 0.0


def terms(rgb):
    """Inputs of the colour mapping: linear, squares and products."""
    r, g, b = rgb.T
    return np.stack([np.ones_like(r), r, g, b, r * r, g * g, b * b, r * g, g * b, r * b], axis=1)


def colour_mapping(pairs):
    """Brings colours of the generated texture to those of the pictures, learned where both show the same."""
    a, b = (np.concatenate([p[k] for p in pairs]) for k in (0, 1))
    keep = np.ones(len(a), bool)
    for _ in range(4):  # drop what does not belong together, then fit again
        x = terms(a[keep])
        m = np.linalg.solve(x.T @ x + 2e-3 * len(x) * np.eye(x.shape[1]) * 0.05, x.T @ b[keep])
        error = np.abs(terms(a) @ m - b).max(1)
        keep = error < np.percentile(error, 70)

    def tone(rgb):
        glow = smoothstep(rgb.max(1) - rgb.min(1), 0.55, 0.75)[:, None]  # lamps and fire are too rare to learn
        return (np.clip(terms(rgb) @ m, 0, 1) * (1 - glow) + rgb * glow).astype(np.float32)
    return tone


def fits(seen, bent, both):
    """1 where the picture shows the same thing as the generated texture, 0 where the colours are of something else.
    Lamps and engines in the picture always count: the generated texture often leaves them dark."""
    share = np.maximum(blur(both.astype(np.float32), 7), 1e-3)[..., None]
    a, b = (blur(i * both[..., None], 7) / share for i in (seen, bent))
    glow = smoothstep(bent.max(2) - bent.min(2), 0.5, 0.65) * both
    return np.maximum(blur(1 - smoothstep(np.abs(a - b).max(2), 0.13, 0.26), 3), np.minimum(1, 2 * blur(glow.astype(np.float32), 3)))


def steps(near, limit, reach=4):
    """1 beside a jump in depth. There a few pixels of difference between model and picture put the colour of one part
    on another: a dark roof on a banner, a horn on the armour behind it."""
    hi = lo = np.where(np.isfinite(near), near, near[np.isfinite(near)].min() - 2 * limit)
    for _ in range(reach):
        for axis in (0, 1):
            hi = np.maximum(hi, np.maximum(np.roll(hi, 1, axis), np.roll(hi, -1, axis)))
            lo = np.minimum(lo, np.minimum(np.roll(lo, 1, axis), np.roll(lo, -1, axis)))
    return blur((hi - lo > limit).astype(np.float32), 2)


def smoothstep(a, lo, hi):
    t = np.clip((a - lo) / (hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


def match(base, used, picture, mask, strength=0.85):
    """`base` with the palette of a picture that cannot be painted on: a hero view of a building (R-19). Finds the change
    that turns the spread of colours of one into that of the other, and applies it as one smooth curve for the texture."""
    random = np.random.default_rng(7)
    a = base.reshape(-1, 3)[np.flatnonzero(used)]
    a = a[random.integers(0, len(a), 40000)]
    image, inside = read(picture), read(mask)[..., 0] > 0.9
    b = image[inside]
    b = b[random.integers(0, len(b), 40000)]
    moved = a.copy()
    for _ in range(24):  # sliced optimal transport: match the order of the colours along random directions
        axes = np.linalg.qr(random.normal(size=(3, 3)))[0].astype(np.float32)
        p, q = moved @ axes, b @ axes
        step = np.empty_like(p)
        for k in range(3):
            step[np.argsort(p[:, k]), k] = np.sort(q[:, k])
        moved += 0.5 * (step - p) @ axes.T
    x = terms(a)
    m = np.linalg.solve(x.T @ x + 1e-4 * len(x) * np.eye(x.shape[1]), x.T @ moved)
    flat = base.reshape(-1, 3)
    out = np.concatenate([np.clip(terms(part) @ m, 0, 1) for part in np.array_split(flat, 16)]).astype(np.float32)
    return (flat * (1 - strength) + out * strength).reshape(base.shape)


def through(points, distance):
    """Picture coordinates of points of a generated model: the camera stands on its -Y side at `distance` and looks at the
    origin. Returns across, up and depth (larger is nearer)."""
    away = distance + points[:, 1]
    return points[:, 0] * distance / away, points[:, 2] * distance / away, -np.linalg.norm(points + np.array([0, distance, 0], np.float32), axis=1)


def camera(points, mask):
    """Distance of the camera that brings the outline of the generated model onto the mask, and how well they overlap."""
    small = mask[:: RES // 256, :: RES // 256]
    ys, xs = np.nonzero(small)
    best = (0.0, 0.0)
    for distance in np.geomspace(1.1, 12, 40):
        u, v, _ = through(points, distance)
        x = xs.min() + (u - u.min()) / np.ptp(u) * np.ptp(xs)
        y = ys.max() - (v - v.min()) / np.ptp(v) * np.ptp(ys)
        hit = np.zeros((256, 256), bool)
        hit[y.round().astype(int), x.round().astype(int)] = True
        for grow in (np.logical_or, np.logical_and):  # close pinholes
            for axis in (0, 1):
                hit = grow(grow(hit, np.roll(hit, 1, axis)), np.roll(hit, -1, axis))
        best = max(best, (float((hit & small).sum() / (hit | small).sum()), float(distance)))
    return best[1], best[0]


def paint(low, base, pictures, tell=lambda name: None, source=None):
    """`base` with the colours of `pictures` {view: (image, mask)}. Returns the new texture and what was done.
    The view "hero" needs `source`: points of the generated model as it was made, and the matrix from there to `low`."""
    size = base.shape[0]
    position, covered, normal = geometry(low, size)
    at = np.flatnonzero(covered)
    pos, nor, old = position.reshape(-1, 3)[at], normal.reshape(-1, 3)[at], base.reshape(-1, 3)[at]
    del position, normal
    nor /= np.maximum(np.linalg.norm(nor, axis=1, keepdims=True), 1e-6)
    lo, hi = c.coords(low).min(0), c.coords(low).max(0)
    views, total, colour, agreement = [], np.zeros(len(at), np.float32), np.zeros((len(at), 3), np.float32), {}
    for name, (image, mask) in pictures.items():
        tell(name)
        picture, inside = read(image), read(mask)[..., 0] > 0.5
        ys, xs = np.nonzero(inside)
        if name == "hero":
            points, matrix = source
            distance, overlap = camera(points, inside)
            agreement["hero_outline"] = overlap
            if overlap < 0.9:
                continue
            back = np.linalg.inv(matrix)
            made = (pos @ back[:3, :3].T + back[:3, 3]).astype(np.float32)
            u, height, depth = through(made, distance)
            ends, tall = ((float(a.min()), float(a.max())) for a in through(points, distance)[:2])
            sight = np.array([0, -distance, 0], np.float32) - made
            turned = nor @ np.linalg.inv(matrix[:3, :3] / np.cbrt(np.linalg.det(matrix[:3, :3]))).T
            facing = (turned * sight).sum(1) / np.linalg.norm(sight, axis=1)
            extent = float(np.ptp(points, axis=0).max())
        else:
            to, right, up = (np.array(v, np.float32) for v in VIEWS[name])
            u, height, depth = pos @ right, pos @ up, pos @ to
            ends, tall = (sorted((float(lo @ axis), float(hi @ axis))) for axis in (right, up))
            facing, extent = nor @ to, float((hi - lo).max())
        wide = (np.ptp(xs) / max(1, np.ptp(ys))) / ((ends[1] - ends[0]) / (tall[1] - tall[0]))
        if name == "top" and not 0.75 < wide < 1.33:  # another pose, such as spread wings
            continue
        # Outline onto outline: pictures and model may differ a little in proportion.
        x = xs.min() + (u - ends[0]) / (ends[1] - ends[0]) * (xs.max() - xs.min())
        y = ys.max() - (height - tall[0]) / (tall[1] - tall[0]) * (ys.max() - ys.min())
        px = np.clip(y.round().astype(np.int32), 0, RES - 1) * RES + np.clip(x.round().astype(np.int32), 0, RES - 1)
        nearest = np.full(RES * RES, -np.inf, np.float32)
        np.maximum.at(nearest, px, depth)
        # Fill pinholes: a hidden place must not show through between two texels.
        near = nearest.reshape(RES, RES)
        for axis in (0, 1):
            near = np.maximum(near, np.maximum(np.roll(near, 1, axis), np.roll(near, -1, axis)))
        front = depth > nearest[px] - 0.006 * extent
        seen, n = np.zeros((RES * RES, 3), np.float32), np.zeros(RES * RES, np.float32)
        np.add.at(seen, px[front], old[front])
        np.add.at(n, px[front], 1)
        filled = (n > 0).reshape(RES, RES)
        seen = (seen / np.maximum(n, 1)[:, None]).reshape(RES, RES, 3)
        move, agreement[name] = flow(seen, filled, picture, inside)
        gx, gy = np.meshgrid(np.arange(RES, dtype=np.float32), np.arange(RES, dtype=np.float32))
        gx, gy = (gx + move[..., 0]).ravel(), (gy + move[..., 1]).ravel()
        bent = sample(picture, gx, gy).reshape(RES, RES, 3)
        both = filled & (sample(inside.astype(np.float32), gx, gy).reshape(RES, RES) > 0.5)
        d = move.reshape(-1, 2)[px]
        x, y = x + d[:, 0], y + d[:, 1]
        core = blur(inside.astype(np.float32), 3)  # the outline of a picture mixes with its background
        w = smoothstep(facing, 0.25, 0.7) * smoothstep(depth - near.ravel()[px], -0.02 * extent, -0.008 * extent) * smoothstep(sample(core, x, y), 0.8, 0.99)
        w = w * (1 - steps(near, 0.02 * extent)).ravel()[px]
        views.append((px, w * w, sample(picture, x, y), seen, bent, both))
    if not any(v[5].sum() > 1000 for v in views):
        return base, {"from_references_percent": 0, "agreement": agreement}
    soft = [(blur(v[3], 2)[v[5]][::7], blur(v[4], 2)[v[5]][::7]) for v in views]
    tone = colour_mapping(soft)
    old = tone(old)
    for px, w, rgb, seen, bent, both in views:
        w = w * fits(tone(seen.reshape(-1, 3)).reshape(seen.shape), bent, both).ravel()[px]
        total += w
        colour += w[:, None] * rgb
    share = smoothstep(total, 0.02, 0.35)
    new = colour / np.maximum(total, 1e-5)[:, None]
    result = base.reshape(-1, 3).copy()
    result[at] = new * share[:, None] + old * (1 - share[:, None])
    return result.reshape(base.shape), {"from_references_percent": round(100 * float(share.mean())), "agreement": {k: round(v, 2) for k, v in agreement.items()}}
