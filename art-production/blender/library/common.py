"""Shared helpers for component-library generators (run inside Blender).

Library parts follow the component pipeline playbook: metres, Z up, front -Y, pivot where the
part touches its parent (ground props: bottom centre at the origin).
"""
import math

import bmesh
import bpy

import kit


def lathe(profile, material, segs=12, closed=False, name="lathe"):
    """Revolve a (r, z) profile about Z. Points with r == 0 become poles.
    closed=True treats the profile as a loop (ring/band cross-section)."""
    bm = bmesh.new()
    rings = []
    for r, z in profile:
        if r <= 1e-6:
            rings.append([bm.verts.new((0.0, 0.0, z))])
        else:
            rings.append([bm.verts.new((r * math.cos(2 * math.pi * i / segs),
                                        r * math.sin(2 * math.pi * i / segs), z)) for i in range(segs)])
    pairs = list(zip(rings, rings[1:])) + ([(rings[-1], rings[0])] if closed else [])
    for a, b in pairs:
        if len(a) == 1 and len(b) == 1:
            continue
        for i in range(segs):
            j = (i + 1) % segs
            if len(a) == 1:
                bm.faces.new((a[0], b[j], b[i]))
            elif len(b) == 1:
                bm.faces.new((a[i], a[j], b[0]))
            else:
                bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return kit._obj(bm, material, name)


def radial_box(angle_deg, r0, r1, width, z0, z1, material, bevel=0.0, name="strap"):
    """Box between radius r0..r1 (local X), width along the tangent, rotated about Z."""
    o = kit.box(r0, -width / 2, z0, r1, width / 2, z1, material, bevel=bevel, name=name)
    o.data.transform(__import__("mathutils").Matrix.Rotation(math.radians(angle_deg), 4, "Z"))
    return o


def tris(o):
    return sum(len(p.vertices) - 2 for p in o.data.polygons)


def tube(points, radii, material, segs=8, cap_start=True, tip=False, name="tube"):
    """Tube along a polyline. radii: one radius per point. tip=True ends in a pole (tusk tip)."""
    from mathutils import Vector
    bm = bmesh.new()
    pts = [Vector(p) for p in points]
    rings = []
    prev_n = None
    for i, p in enumerate(pts):
        t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        n = prev_n if prev_n is not None else (Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0)))
        n = (n - t * n.dot(t)).normalized()     # parallel transport keeps the rings untwisted
        prev_n = n
        b = t.cross(n)
        if tip and i == len(pts) - 1:
            rings.append([bm.verts.new(p)])
            continue
        r = radii[i]
        rings.append([bm.verts.new(p + (n * math.cos(2 * math.pi * k / segs) + b * math.sin(2 * math.pi * k / segs)) * r)
                      for k in range(segs)])
    for a, c in zip(rings, rings[1:]):
        for k in range(segs):
            j = (k + 1) % segs
            if len(c) == 1:
                bm.faces.new((a[k], a[j], c[0]))
            else:
                bm.faces.new((a[k], a[j], c[j], c[k]))
    if cap_start:
        bm.faces.new(list(reversed(rings[0])))
    if not tip:
        bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return kit._obj(bm, material, name)


def torus(R, r, material, segs=16, rsegs=6, name="ring"):
    """Ring (rope lashing) about Z, centred at the origin."""
    bm = bmesh.new()
    rings = []
    for i in range(segs):
        a = 2 * math.pi * i / segs
        c, s = math.cos(a), math.sin(a)
        rings.append([bm.verts.new(((R + r * math.cos(2 * math.pi * k / rsegs)) * c,
                                    (R + r * math.cos(2 * math.pi * k / rsegs)) * s,
                                    r * math.sin(2 * math.pi * k / rsegs))) for k in range(rsegs)])
    for i in range(segs):
        a, b = rings[i], rings[(i + 1) % segs]
        for k in range(rsegs):
            j = (k + 1) % rsegs
            bm.faces.new((a[k], b[k], b[j], a[j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return kit._obj(bm, material, name)


def bezier(p0, p1, p2, n):
    from mathutils import Vector
    p0, p1, p2 = Vector(p0), Vector(p1), Vector(p2)
    return [(1 - t) ** 2 * p0 + 2 * (1 - t) * t * p1 + t * t * p2 for t in (i / n for i in range(n + 1))]
