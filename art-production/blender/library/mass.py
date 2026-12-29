"""LIB-CLN-PAD, O-CLN-BLD-04 berm (CMP-03/04, unique), LIB-CLN-WALL (CMP-05), LIB-CMN-RUBBLE (CMP-33).

berm(): loaf-shaped earth mound, flat cut front at y0, rounded rear; grass crown above `crown` of
the local height, packed rounded stones along the lower belt. Pivot: pad centre, z = 0.
"""
import math
import random

import bmesh
from mathutils import Matrix, Vector

import kit


def pad(size=5.0, t=0.15, name="LIB-CLN-PAD"):
    kit.reset("clans")
    kit.box(-size / 2, -size / 2, -t, size / 2, size / 2, 0, "pad", bevel=0.04, segs=1, name="slab")
    return kit.finish(name, max_tris=100)


def _k(y, y1, R):
    """Rear falloff factor: 1 along the body, quarter-ellipse over the last R metres."""
    yc = y1 - R
    return 1.0 if y <= yc else max(0.0, 1 - ((y - yc) / R) ** 2) ** 0.5


def _z(ax, y, Xt, Xb, y1, R, H, shoulder=1.7):
    """Mound height: flat top out to Xt, rounded shoulder, slope reaching the ground at Xb."""
    k = _k(y, y1, R)
    wt, wb = Xt * k, max(Xb * k, 1e-3)
    if ax <= wt:
        return H * k
    t = min(1.0, (ax - wt) / max(wb - wt, 1e-3))
    return H * k * (1 - t ** shoulder)


def berm(Xt=1.3, Xb=2.15, y0=-1.3, y1=2.2, R=1.2, H=2.3, nx=18, ny=12, rows=(0.12, 0.42, 0.7), step=0.62,
         seed=7, shoulder=1.7, portal=0.0, name="O-CLN-BLD-04-BERM"):
    """Earth-sheltered mass: flat top under the roof (|x| <= Xt), sides sloping to the ground at Xb,
    rounded rear, flat front cut at y0. Rows of half-embedded rounded stones climb the slopes;
    the upper slope and the rear crown are grass/moss."""
    kit.reset("clans")
    bm = bmesh.new()
    ys = [y0 + (y1 - y0) * j / ny for j in range(ny + 1)]
    grid = []
    for y in ys:
        wb = max(Xb * _k(y, y1, R), 0.05)
        grid.append([bm.verts.new((x, y, _z(abs(x), y, Xt, Xb, y1, R, H, shoulder)))
                     for x in (wb * (2 * i / nx - 1) for i in range(nx + 1))])
    for j in range(ny):
        for i in range(nx):
            bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
    bm.faces.new(grid[0])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    bm.faces.index_update()
    gi = {f.index for f in bm.faces if len(f.verts) == 4 and f.calc_center_median().z > H * 0.78}
    o = kit._obj(bm, "stone", "mound")
    o.data.materials.append(kit.mat("grass"))
    for poly in o.data.polygons:
        if poly.index in gi:
            poly.material_index = 1
    o.modifiers.new("tri", "TRIANGULATE")   # the curved mound quads are not planar
    rnd = random.Random(seed)

    def zf(x, y):
        return _z(abs(x), y, Xt, Xb, y1, R, H, shoulder) if y <= y1 else 0.0

    def normal(x, y, e=0.05):
        dx = (zf(x + e, y) - zf(x - e, y)) / (2 * e)
        dy = (zf(x, y + e) - zf(x, y - e)) / (2 * e)
        return Vector((-dx, -dy, 1.0)).normalized()

    def block(p, n, L, Hh, T):
        """Rounded masonry block lying on the surface: local Z = surface normal, local X = along Y."""
        o = kit.box(-L / 2, -Hh / 2, -T / 2, L / 2, Hh / 2, T / 2, "stone", bevel=min(0.14, T * 0.45), segs=2, name="block")
        up = Vector((0, 1, 0)) if abs(n.y) < 0.9 else Vector((1, 0, 0))   # front faces: run along X
        ax = (up - n * up.dot(n)).normalized()
        by = n.cross(ax)
        m = Matrix((ax, by, n)).transposed().to_4x4()
        m.translation = p + n * (T * 0.28)
        o.data.transform(m @ Matrix.Rotation(rnd.uniform(-0.12, 0.12), 4, "Z"))

    # courses of blocks up both flanks and the front corners, from the ground to the shoulder
    for side in (-1, 1):
        y = y0 + 0.28
        row = 0
        while y < y1 - 0.25:
            k = _k(y, y1, R)
            wb, wt = Xb * k, Xt * k
            slope = math.hypot(wb - wt, zf(side * wt * 1.001, y))
            nv = max(1, round(slope * 0.75 / 0.5))   # boulders on the lower three quarters
            for v in range(nv):
                t = 0.75 * (v + 0.5) / nv
                x = side * (wb - (wb - wt) * t)
                z = zf(x, y)
                if z < 0.12:
                    continue
                block(Vector((x, y + (0.15 if v % 2 else -0.15) * (row % 2), z)), normal(x, y),
                      rnd.uniform(0.62, 0.8) * (0.8 + 0.2 * k), slope * 0.75 / nv * 1.05, rnd.uniform(0.34, 0.42))
            y += 0.7 * (0.75 + 0.25 * k)
            row += 1
    # front face beside the portal: courses of blocks on the flat cut (normal -Y)
    if portal > 0:
        for side in (-1, 1):
            z = 0.22
            row = 0
            while z < H - 0.1:
                # outline half-width at height z on the front cut (invert the profile numerically)
                ax = Xt
                while ax < Xb and zf(ax, y0) > z:
                    ax += 0.02
                x = portal + 0.3 + (0.25 if row % 2 else 0)
                while x < ax - 0.15:
                    block(Vector((side * x, y0, z)), Vector((0, -1, 0)), 0.5, 0.4, 0.28)
                    x += 0.52
                z += 0.42
                row += 1
    # rear: blocks around the rounded end, lower courses
    yc = y1 - R
    for ring_i, frac in enumerate((0.25, 0.6)):
        n_ = 9 - ring_i * 2
        for i in range(n_):
            a = math.pi * (i + 0.5) / n_
            rr = frac
            x = -Xb * math.cos(a) * (1 - rr * 0.35)
            y = yc + R * math.sin(a) * (1 - rr * 0.25)
            z = zf(x, y)
            if z < 0.1:
                z = 0.18
            block(Vector((x, y, z)), normal(x, y), rnd.uniform(0.55, 0.7), 0.45, rnd.uniform(0.26, 0.34))
    o = kit.finish(name, max_tris=6000)
    import bmesh as _bm
    b = _bm.new(); b.from_mesh(o.data)
    _bm.ops.triangulate(b, faces=[f for f in b.faces if len(f.verts) > 3])   # pillow stones are not planar
    b.to_mesh(o.data); b.free()
    return o


def wall(x0=-1.6, x1=1.6, y=-1.3, depth=0.4, h=2.35, name="LIB-CLN-WALL"):
    kit.reset("clans")
    kit.box(x0, y - depth / 2, 0, x1, y + depth / 2, h, "brick", bevel=0.03, segs=1, name="wall")
    return kit.finish(name, max_tris=60)


def rubble(n=6, seed=3, spread=0.35, name="LIB-CMN-RUBBLE"):
    kit.reset("clans")
    rnd = random.Random(seed)
    for _ in range(n):
        bmb = bmesh.new()
        bmesh.ops.create_icosphere(bmb, subdivisions=1, radius=1.0)
        s = rnd.uniform(0.06, 0.13)
        for v in bmb.verts:
            v.co = Vector((v.co.x * s * 1.2, v.co.y * s, v.co.z * s * 0.7))
        o = kit._obj(bmb, "stone", "rock")
        o.data.transform(Matrix.Translation((rnd.uniform(-spread, spread), rnd.uniform(-spread, spread) * 0.5, s * 0.35)))
    return kit.finish(name, max_tris=600)
