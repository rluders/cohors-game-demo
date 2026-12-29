"""LIB-CLN-HOIST: mast, jib, brace, pulley, rope + sling (O-CLN-BLD-04 CMP-23..27).

Built in building coordinates from three points: mast foot, mast head and jib tip. The hanging
crate (CMP-28) is a separate LIB-CLN-CRATE-A instance placed at `cargo_point()`.
"""
import math

from mathutils import Matrix, Vector

import kit
from library.common import lathe, torus, tube
from library.timber import cap


def _beam_between(p0, p1, w, material, name):
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    o = kit.box(0, -w / 2, -w / 2, d.length, w / 2, w / 2, material, bevel=0.015, segs=1, name=name)
    o.data.transform(Matrix.Translation(p0) @ d.to_track_quat("X", "Z").to_matrix().to_4x4())
    return o


def cargo_point(tip, drop=1.0):
    return (tip[0] - 0.05, tip[1], tip[2] - 0.12 - drop)


def build(foot=(1.95, -0.85, 0.45), head=(1.6, -0.2, 3.1), tip=(2.42, -0.2, 3.1), drop=1.0,
          name="LIB-CLN-HOIST"):
    kit.reset("clans")
    foot, head, tip = Vector(foot), Vector(head), Vector(tip)
    _beam_between(foot, head + Vector((0, 0, 0.12)), 0.24, "lwood", "mast")
    back = head + (head - tip).normalized() * 0.6
    _beam_between(back, tip, 0.22, "lwood", "jib")
    mid = foot.lerp(head, 0.62)
    _beam_between(mid, head.lerp(tip, 0.55), 0.14, "lwood", "brace")
    for p in (head, tip - (tip - head).normalized() * 0.1):
        c = cap(0.28, 0.22, 0.22, name="cap")
        c.data.transform(Matrix.Translation(p) @ (tip - head).to_track_quat("X", "Z").to_matrix().to_4x4())
    w = lathe([(0, -0.04), (0.11, -0.04), (0.12, 0), (0.11, 0.04), (0, 0.04)], "ciron", 10, name="pulley")
    w.data.transform(Matrix.Translation(tip + Vector((-0.05, 0, -0.16))) @ Matrix.Rotation(math.pi / 2, 4, "X"))
    rg = torus(0.13, 0.05, "rope", 12, 6, "wrap")
    rg.data.transform(Matrix.Translation(foot.lerp(head, 0.45)) @ (head - foot).to_track_quat("Z", "Y").to_matrix().to_4x4())
    cp = Vector(cargo_point(tuple(tip), drop))
    ring_z = cp.z + 0.75
    tube([tip + Vector((-0.05, 0, -0.2)), Vector((cp.x, cp.y, ring_z))], [0.025, 0.025], "rope", 6, name="rope")
    for sx in (-1, 1):
        for sy in (-1, 1):
            tube([Vector((cp.x, cp.y, ring_z)), Vector((cp.x + sx * 0.2, cp.y + sy * 0.2, cp.z + 0.5))],
                 [0.02, 0.02], "rope", 5, name="sling")
    return kit.finish(name, max_tris=900)
