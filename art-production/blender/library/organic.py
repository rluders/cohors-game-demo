"""LIB-CLN-TUSK, LIB-CLN-ROPE (ring), LIB-CLN-BANNER: O-CLN-BLD-04 CMP-18..22.

Procedural fallback from the tool matrix (TRELLIS.2 tusk is the planned upgrade).
tusk(): curved tapered tube in local XZ, base at the origin, curving toward +X.
ring(): rope lashing about Z.  banner(): cloth draped over a beam along X, hanging toward -Y.
"""
import math
import random

import bmesh
from mathutils import Vector

import kit
from library.common import bezier, torus, tube


def tusk(length=2.8, r0=0.19, bend=0.35, lean=0.12, segs=8, n=12, name="LIB-CLN-TUSK"):
    kit.reset("clans")
    pts = bezier((0, 0, 0), (length * lean, 0, length * 0.55), (length * (lean + bend), 0, length * 0.95), n)
    radii = [r0 * (1 - (i / n) ** 2.2) ** 0.6 + 0.012 for i in range(n + 1)]   # stays thick, then a short point (hero)
    tube(pts, radii, "bone", segs=segs, tip=True, name="tusk")
    return kit.finish(name, max_tris=250)


def ring(R=0.22, r=0.045, turns=2, name="LIB-CLN-ROPE-RING"):
    """Two stacked coils read as a lashing (CMP-20)."""
    kit.reset("clans")
    from mathutils import Matrix
    for i in range(turns):
        o = torus(R, r, "rope", segs=14, rsegs=6, name="coil")
        o.data.transform(Matrix.Translation((0, 0, (i - (turns - 1) / 2) * r * 1.7)))
    return kit.finish(name, max_tris=400)


def banner(w=1.3, over=0.26, top_z=0.0, drop=0.75, beam_h=0.22, nx=8, ny=9, seed=4, name="LIB-CLN-BANNER"):
    """Cloth lying over a beam top (depth `over`, from +Y to -Y) and hanging down its front face.
    Origin: centre of the beam's top-front edge. Torn bottom edge; UVs fit the banner texture."""
    kit.reset("clans")
    rnd = random.Random(seed)
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    path = [(0.0, over), (0.0, 0.0)]                      # (z, y) points of the cross-section path
    for j in range(1, ny):
        t = j / (ny - 1)
        path.append((-drop * t, -0.03 - 0.05 * math.sin(t * math.pi * 0.9)))
    L = [0.0]
    for a, b in zip(path, path[1:]):
        L.append(L[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    grid = []
    for j, (z, y) in enumerate(path):
        row = []
        for i in range(nx + 1):
            x = -w / 2 + w * i / nx
            zz = z
            if j == len(path) - 1:                        # torn edge: ragged zigzag
                zz += (0.12 if i % 2 else 0.0) * rnd.uniform(0.4, 1.0)
            wav = 0.025 * math.sin(i * 1.3 + j * 0.7) * (j / len(path))
            row.append((bm.verts.new((x, y + wav, zz + top_z)), (i / nx, 1 - L[j] / L[-1])))
        grid.append(row)
    for j in range(len(grid) - 1):
        for i in range(nx):
            f = bm.faces.new((grid[j][i][0], grid[j + 1][i][0], grid[j + 1][i + 1][0], grid[j][i + 1][0]))
            for l, (_, c) in zip(f.loops, (grid[j][i], grid[j + 1][i], grid[j + 1][i + 1], grid[j][i + 1])):
                l[uv].uv = c
    o = kit._obj(bm, "banner", "cloth")
    sol = o.modifiers.new("thick", "SOLIDIFY")
    sol.thickness = 0.02
    sol.use_rim = False          # two cloth sheets; rim faces would get zero-area UVs
    o.modifiers.new("tri", "TRIANGULATE")
    return kit.finish(name, max_tris=400)
