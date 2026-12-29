"""LIB-CLN-TIMBER, LIB-CLN-IRONCAP, LIB-CLN-FOOTING (O-CLN-BLD-04 CMP-06..13, 23..25).

beam():   squared, chamfered timber (material "dwood" for roof beams and posts, "lwood" for
          the warmer rafters and hoist timbers, as in the hero) along +X from the origin (pivot = start end, section centred).
cap():    riveted iron sleeve around a beam end or joint (pivot = centre); rivets are texture (D-06).
footing(): trapezoidal cut-stone plinth (pivot = bottom centre).
Sizes come from the inventory and are estimates.
"""
import kit


def beam(length=2.0, w=0.22, h=0.22, material="dwood", chamfer=0.02, name="LIB-CLN-TIMBER"):
    return kit.box(0, -w / 2, -h / 2, length, w / 2, h / 2, material, bevel=chamfer, segs=1, name=name)


def cap(length=0.3, w=0.22, h=0.22, wall=0.035, material="ciron", name="LIB-CLN-IRONCAP"):
    return kit.box(-length / 2, -w / 2 - wall, -h / 2 - wall, length / 2, w / 2 + wall, h / 2 + wall,
                   material, bevel=0.012, segs=1, name=name)


def footing(w=0.5, d=0.5, h=0.45, taper=0.06, material="stone", name="LIB-CLN-FOOTING"):
    o = kit.box(-w / 2, -d / 2, 0, w / 2, d / 2, h, material, bevel=0.03, segs=2, taper=taper, name=name)
    o.modifiers.new("tri", "TRIANGULATE")  # the tapered bevel leaves non-planar quads otherwise
    return o


def build_set():
    """Preview set: one beam with end caps standing on a footing."""
    kit.reset("clans")
    from mathutils import Matrix
    footing()
    b = beam(1.6, name="beam")
    b.data.transform(Matrix.Translation((-0.8, 0, 0.45 + 0.11 + 0.035)))
    for x in (-0.8 + 0.15, 0.8 - 0.15):
        c = cap(name="cap")
        c.data.transform(Matrix.Translation((x, 0, 0.45 + 0.11 + 0.035)))
    return kit.finish("LIB-CLN-TIMBER-SET", max_tris=400)
