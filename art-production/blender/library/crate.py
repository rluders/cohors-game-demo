"""LIB-CLN-CRATE-A / -B: framed plank crates (O-CLN-BLD-04 CMP-29, CMP-30; also the hoist cargo).

A: X brace on every face, dark wood frame. B: light wood, one diagonal brace per face, slightly
taller than wide. Frame = 12 edge battens over an inset box. Pivot: bottom centre. Sizes estimated.
"""
import math

from mathutils import Matrix

import kit


def _brace(face, half, h, t, bt, material, flip=False, name="brace"):
    """Diagonal batten across one face, between the frame battens.
    face: (axis, sign, at) with axis 'x' or 'y' the face normal and `at` the face coordinate."""
    axis, sign, at = face
    u0, u1, v0, v1 = -half + t, half - t, t, h - t
    if flip:
        v0, v1 = v1, v0
    L = math.hypot(u1 - u0, v1 - v0)
    a, b = sorted((at - sign * 0.022, at - sign * 0.004))
    o = kit.box(-L / 2, a, -bt / 2, L / 2, b, bt / 2, material, bevel=0.006, name=name)
    m = Matrix.Translation(((u0 + u1) / 2 if axis == "y" else 0, 0, (v0 + v1) / 2)) @ \
        Matrix.Rotation(-math.atan2(v1 - v0, u1 - u0), 4, "Y")
    if axis == "x":  # model on a y-face at y = at, then swing it onto the x-face
        o.data.transform(Matrix.Translation((0, -at, 0)))
        m = Matrix.Translation((at, 0, 0)) @ Matrix.Rotation(math.radians(-90), 4, "Z") @ \
            Matrix.Translation((0, 0, (v0 + v1) / 2)) @ Matrix.Rotation(-math.atan2(v1 - v0, u1 - u0), 4, "Y")
    o.data.transform(m)
    return o


def build(w=0.5, d=0.5, h=0.5, style="A", t=None, name=None):
    kit.reset("clans")
    t = t or 0.12 * max(w, h)           # batten width (chunky, as in the hero)
    frame = "cwood" if style == "A" else "lwood"
    panel = "wood" if style == "A" else "plank"
    x, y = w / 2, d / 2
    kit.box(-x + 0.02, -y + 0.02, 0.0, x - 0.02, y - 0.02, h - 0.01, panel, bevel=0.01, name="body")
    for sx in (-1, 1):                  # 4 corner posts
        for sy in (-1, 1):
            kit.box(sx * x - (t if sx > 0 else 0), sy * y - (t if sy > 0 else 0), 0,
                    sx * x + (0 if sx > 0 else t), sy * y + (0 if sy > 0 else t), h, frame, bevel=0.006, name="post")
    for z0 in (0, h - t):               # top and bottom rims
        for sy in (-1, 1):
            kit.box(-x + t, sy * y - (t if sy > 0 else 0), z0, x - t, sy * y + (0 if sy > 0 else t), z0 + t,
                    frame, bevel=0.006, name="rim")
        for sx in (-1, 1):
            kit.box(sx * x - (t if sx > 0 else 0), -y + t, z0, sx * x + (0 if sx > 0 else t), y - t, z0 + t,
                    frame, bevel=0.006, name="rim")
    c, e = t * 0.62 + 0.01, 0.008     # iron corner caps, proud of the frame by e
    if style == "A":
        lohi = lambda sgn, half: (half - c + e, half + e) if sgn > 0 else (-half - e, -half + c - e)
        for sx in (-1, 1):
            for sy in (-1, 1):
                (x0, x1), (y0, y1) = lohi(sx, x), lohi(sy, y)
                for z0, z1 in ((0, c - e), (h - c + e, h + e)):
                    kit.box(x0, y0, z0, x1, y1, z1, "ciron", bevel=0.006, name="cap")
    bt = t * 0.75
    for face, half in ((("y", -1, -y), x), (("y", 1, y), x), (("x", -1, -x), y), (("x", 1, x), y)):
        _brace(face, half, h, t, bt, frame)
        if style == "A":
            _brace(face, half, h, t, bt, frame, flip=True)
    return kit.finish(name or f"LIB-CLN-CRATE-{style}", max_tris=400)
