"""LIB-CLN-DOOR (double plank door) and LIB-CLN-LAMP (amber slot light), O-CLN-BLD-04 CMP-15..17.

Door: two leaves, each a plank slab framed by stiles and rails with one diagonal brace
(left leaf falls to the seam, right leaf rises to the outer edge, as in the hero crop). Front faces -Y; pivot = bottom centre of
the opening (each leaf's hinge line is at +/- w/2 for animation). Plank seams and rivets are
texture (D-06). Lamp: iron bezel with a recessed amber pane; pivot = back-face centre, facing -Y.
"""
import math

from mathutils import Matrix

import kit


def _leaf(x0, x1, h, t, braces, name):
    """One leaf: plank slab framed by stiles and rails, one diagonal brace.
    braces = (z_start_frac, z_end_frac) for the brace from the left stile to the right stile."""
    st, rl, f = 0.1, 0.1, 0.022                       # stile width, rail height, frame proud
    kit.box(x0, -t, 0, x1, 0, h, "dwood", bevel=0.008, segs=1, name=name)
    for a in ((x0, 0, x0 + st, h), (x1 - st, 0, x1, h)):                       # stiles
        kit.box(a[0], -t - f, a[1], a[2], -t + 0.002, a[3], "dwood", bevel=0.008, segs=1, name="stile")
    for z0 in (0.0, h - rl):                                                     # rails
        kit.box(x0 + st, -t - f, z0, x1 - st, -t + 0.002, z0 + rl, "dwood", bevel=0.008, segs=1, name="rail")
    u0, v0, u1, v1 = x0 + st, braces[0] * h, x1 - st, braces[1] * h
    L, bw = math.hypot(u1 - u0, v1 - v0), 0.12
    b = kit.box(-L / 2 - 0.02, -t - f * 0.9, -bw / 2, L / 2 + 0.02, -t + 0.002, bw / 2, "dwood", bevel=0.008, segs=1,
                name="brace")
    b.data.transform(Matrix.Translation(((u0 + u1) / 2, 0, (v0 + v1) / 2)) @
                     Matrix.Rotation(-math.atan2(v1 - v0, u1 - u0), 4, "Y"))


def door(w=1.5, h=1.7, t=0.08, name="LIB-CLN-DOOR"):
    kit.reset("clans")
    _leaf(-w / 2, -0.005, h, t, (0.74, 0.44), "leaf_l")   # hero: left brace falls to the seam, right one rises
    _leaf(0.005, w / 2, h, t, (0.3, 0.82), "leaf_r")
    return kit.finish(name, max_tris=700)


def lamp(w=0.45, h=0.12, depth=0.06, frame=0.03, name="LIB-CLN-LAMP"):
    kit.reset("clans")
    x, z = w / 2, h / 2
    for a in ((-x, -z, x, -z + frame), (-x, z - frame, x, z), (-x, -z, -x + frame, z), (x - frame, -z, x, z)):
        kit.box(a[0], -depth, a[1], a[2], 0, a[3], "ciron", bevel=0.006, segs=1, name="bezel")
    kit.box(-x + frame, -depth + 0.02, -z + frame, x - frame, 0, z - frame, "amber", bevel=0.0, name="pane")
    return kit.finish(name, max_tris=100)
