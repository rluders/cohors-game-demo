"""LIB-CLN-RACK: timber cradle for a 2 x 2 cluster of Aether casks (O-CLN-BLD-04 CMP-32).

Base rails and slats, corner and mid posts, one upper rail on each side. Sized from the cask
(LIB-CLN-CASK r = 0.24): inner clear span = 2 cask diameters + 0.04. Pivot: bottom centre.
Socket points for the casks are returned by sockets().
"""
import kit


def sockets(nx=2, ny=2, r=0.24, gap=0.02, base=0.09):
    p = 2 * r + gap
    return [((i - (nx - 1) / 2) * p, (j - (ny - 1) / 2) * p, base) for i in range(nx) for j in range(ny)]


def build(nx=2, ny=2, r=0.24, gap=0.02, post=0.11, h=0.46, name="LIB-CLN-RACK"):
    kit.reset("clans")
    p = 2 * r + gap
    X, Y = nx * p / 2 + post, ny * p / 2 + post
    # base frame (rails along X front/back, along Y left/right) and slats under the casks
    for sy in (-1, 1):
        kit.box(-X, sy * Y - (post if sy > 0 else 0), 0, X, sy * Y + (0 if sy > 0 else post), 0.14, "lwood", bevel=0.008, name="rail")
    for sx in (-1, 1):
        kit.box(sx * X - (post if sx > 0 else 0), -Y + post, 0, sx * X + (0 if sx > 0 else post), Y - post, 0.14, "lwood", bevel=0.008, name="rail")
    for i in range(nx + 1):
        cx = -nx * p / 2 + i * p
        kit.box(cx - 0.04, -Y + post, 0.02, cx + 0.04, Y - post, 0.09, "cwood", bevel=0.008, name="slat")
    # posts: corners plus one between each pair of casks on the long sides
    xs = [-X + post / 2] + [-nx * p / 2 + i * p for i in range(1, nx)] + [X - post / 2]
    ys = [-Y + post / 2] + [-ny * p / 2 + j * p for j in range(1, ny)] + [Y - post / 2]
    for x in xs:
        for y in (ys[0], ys[-1]):
            kit.box(x - post / 2, y - post / 2, 0, x + post / 2, y + post / 2, h, "lwood", bevel=0.008, name="post")
    for y in ys[1:-1]:
        for x in (xs[0], xs[-1]):
            kit.box(x - post / 2, y - post / 2, 0, x + post / 2, y + post / 2, h, "lwood", bevel=0.008, name="post")
    # upper rails, set just inside the posts' outer face
    zr0, zr1 = h - 0.2, h - 0.1
    for sy in (-1, 1):
        y0 = sy * Y - (post * 0.8 if sy > 0 else 0)
        kit.box(-X + 0.01, y0, zr0, X - 0.01, y0 + post * 0.8, zr1, "lwood", bevel=0.01, name="urail")
    for sx in (-1, 1):
        x0 = sx * X - (post * 0.8 if sx > 0 else 0)
        kit.box(x0, -Y + 0.01, zr0, x0 + post * 0.8, Y - 0.01, zr1, "lwood", bevel=0.01, name="urail")
    return kit.finish(name, max_tris=600)
