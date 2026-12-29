"""LIB-CLN-CASK: iron-banded Aether cask with glowing amber windows (O-CLN-BLD-04 CMP-31).

Sizes are estimates from the hero crop and the concept close-up: height ~1.25 x diameter,
top and bottom bands each ~1/4 of the height, rounded and proud of the glass, four vertical
straps, a raised lid rim around a recessed glowing lid. Pivot: bottom centre.
"""
import kit
from library.common import lathe, radial_box


def build(r=0.24, h=0.62, segs=12, straps=4, name="LIB-CLN-CASK"):
    kit.reset("clans")
    s = h / 0.62  # profile authored at h = 0.62
    z = lambda v: v * s
    lathe([(0, z(0.10)), (r * 0.92, z(0.10)), (r * 0.97, z(0.31)), (r * 0.92, z(0.52)), (0, z(0.52))],
          "amber", segs, name="core")
    # bottom band: rounded bulge, foot slightly tucked in
    lathe([(0, 0), (r * 0.94, 0), (r * 1.02, z(0.025)), (r * 1.06, z(0.075)), (r * 1.04, z(0.13)),
           (r * 0.97, z(0.155)), (0, z(0.155))], "ciron", segs, name="band_bottom")
    # top band: annulus with a raised inner rim around the lid
    for z0 in (0.155, 0.435):  # thin dark rings next to the bands
        lathe([(r * 0.9, z(z0)), (r * 1.005, z(z0 + 0.005)), (r * 1.005, z(z0 + 0.025)), (r * 0.9, z(z0 + 0.03))],
              "dark", segs, closed=True, name="ring")
    lathe([(r * 0.46, z(0.465)), (r * 0.97, z(0.465)), (r * 1.04, z(0.49)), (r * 1.06, z(0.54)),
           (r * 1.02, z(0.595)), (r * 0.9, z(0.615)), (r * 0.6, z(0.62)), (r * 0.5, z(0.60))],
          "ciron", segs, closed=True, name="band_top")
    lathe([(0, z(0.57)), (r * 0.52, z(0.57)), (r * 0.52, z(0.585)), (0, z(0.59))], "amber", segs, name="lid")
    for i in range(straps):
        radial_box(360 * i / straps + 45, r * 0.88, r * 1.01, r * 0.26, z(0.14), z(0.48), "ciron",
                   name=f"strap{i}")
    return kit.finish(name, max_tris=500)
