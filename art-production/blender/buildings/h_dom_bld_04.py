"""H-DOM-BLD-04 Supply Depot, hand-built to match CON-02 hero / CON-03 sheet / CON-05 CAD views.

5 x 5 m pad, front faces -Y. A chamfered ceramic hall with three raised ceramic roof ribs and dark
louvred roof panels between them; on its front-left a door bay (dark rolling door, Dominion chevron,
hazard sill, cyan light), on its front-right an open loading bay under a ceramic gantry (tapered legs
with blue bands, hazard-striped beam, yellow trolley and a hanging crate) with crates on a yellow-lined
floor. On the left a segmented dome annex with a glowing cyan door and a small light box; antenna
cluster on the hall's rear-left corner.
"""
import math

import kit
from kit import box, cyl, face_panel, plate, profile_x, profile_y, strut, window

ID = "H-DOM-BLD-04"
PAD_T = 0.16
DEFAULTS = {
    "HX0": -1.55,  # hall left
    "HX1": 2.15,   # hall right
    "HY0": -0.45,  # hall front (main block)
    "HY1": 2.0,    # hall back
    "HH": 1.55,    # hall wall height
    "RH": 0.25,    # roof rib rise
    "FX": -0.45,   # split door bay | loading bay
    "FY": -2.2,    # door bay / gantry front
    "GH": 1.45,    # gantry beam top
    "CR": 0.62,    # dome annex radius
    "CX": -1.85,   # dome centre x
    "CY": 0.35,    # dome centre y
    "CH": 1.25,    # dome top
    "ZS": 1.0,
}


def crate(x, y, z, s, rot=0.0):
    box(x - s / 2, y - s / 2, z, x + s / 2, y + s / 2, z + s, "crate", 0.025)
    for f in (-1, 1):  # straps
        box(x - s / 2 - 0.006, y + f * s * 0.18 - 0.02, z, x + s / 2 + 0.006, y + f * s * 0.18 + 0.02, z + s + 0.006, "steel", 0)


def build(P=None):
    P = {**DEFAULTS, **(P or {})}
    kit.reset("dominion")
    G = 0.05

    box(-2.5, -2.5, G - PAD_T, 2.5, 2.5, G, "pad", 0.02)
    for t in (-1.5, -0.5, 0.5, 1.5):
        box(t - 0.01, -2.46, G - 0.003, t + 0.01, 2.46, G + 0.003, "padline", 0)
        box(-2.46, t - 0.01, G - 0.003, 2.46, t + 0.01, G + 0.003, "padline", 0)

    kit.zscale(P["ZS"], G)
    X0, X1, Y0, Y1, H, RH = P["HX0"], P["HX1"], P["HY0"], P["HY1"], P["HH"], P["RH"]
    FX, FY = P["FX"], P["FY"]
    C = 0.22  # top chamfer

    # ---------------------------------------------------------------- hall
    box(X0 - 0.03, FY + 0.35, G, X1 + 0.03, Y1 + 0.03, G + 0.22, "steel", 0.015)  # dark base course
    profile_y([(X0, G), (X1, G), (X1, H - C), (X1 - C, H), (X0 + C, H), (X0, H - C)], Y0, Y1, "ceramic", 0.025)
    box(X0 + 0.25, Y1 - 0.02, G + 0.25, X1 - 0.25, Y1 + 0.01, H - 0.35, "panel", 0.006)  # rear wall panel
    for s, x in ((-1, X0), (1, X1)):  # long sides: blue diagonal / band and two service doors
        face_panel("x", s, x, Y0 + 0.3, H - 0.5, Y1 - 0.3, H - 0.42, 0.015, "blue", 0.004)
        face_panel("x", s, x, Y0 + 0.6, G + 0.2, Y0 + 0.95, G + 0.85, 0.02, "dark", 0.005)
    # roof: three raised ceramic ribs with dark louvred panels between
    rw = 0.36
    xs = [X0 + 0.55 + i * (X1 - X0 - 1.1) / 2 for i in range(3)]
    for x in xs:
        profile_x([(Y0 - 0.12, H - 0.05), (Y1 + 0.12, H - 0.05), (Y1 + 0.12, H + RH - 0.08), (Y1, H + RH),
                   (Y0, H + RH), (Y0 - 0.12, H + RH - 0.08)], x - rw / 2, x + rw / 2, "ceramic", 0.02)
    for i in range(2):
        a, b = xs[i] + rw / 2, xs[i + 1] - rw / 2
        box(a, Y0 + 0.08, H - 0.02, b, Y1 - 0.08, H + RH * 0.45, "panel", 0.01)
        for k in range(9):
            y = Y0 + 0.2 + k * (Y1 - Y0 - 0.4) / 8
            box(a + 0.04, y - 0.015, H + RH * 0.45, b - 0.04, y + 0.015, H + RH * 0.45 + 0.02, "steel", 0)
    box(X0 + 0.15, Y0 + 0.08, H - 0.02, xs[0] - rw / 2, Y1 - 0.08, H + RH * 0.3, "panel", 0.01)
    box(xs[2] + rw / 2, Y0 + 0.08, H - 0.02, X1 - 0.15, Y1 - 0.08, H + RH * 0.3, "panel", 0.01)
    box(X0 + 0.55, Y0 + 0.3, H + RH, X0 + 0.85, Y0 + 0.6, H + RH + 0.15, "steel", 0.02)  # roof box
    box(X1 - 0.55, Y1 - 0.75, H + RH * 0.3, X1 - 0.3, Y1 - 0.5, H + RH * 0.3 + 0.05, "steel", 0.01)  # hatch

    # ---------------------------------------------------------------- door bay (front-left)
    DY = Y0 - 0.28  # portal front
    bx0, bx1 = X0 + 0.02, FX
    for a, b in ((bx1 - 0.16, bx1),):  # right jamb (left one is the wall beside the door)
        box(a, DY, G, b, Y0 + 0.05, H - 0.2, "ceramic", 0.025)
    profile_y([(bx0, H - 0.45), (bx1, H - 0.45), (bx1, H - 0.2), (bx1 - 0.18, H - 0.02), (bx0 + 0.18, H - 0.02), (bx0, H - 0.2)],
              DY, Y0 + 0.05, "ceramic", 0.025)  # lintel
    dx1 = bx1 - 0.14
    dx0 = max(bx0 + 0.2, dx1 - 1.0)
    box(bx0, DY, G, dx0 - 0.02, Y0 + 0.05, H - 0.2, "ceramic", 0.025)  # wall left of the door
    face_panel("y", -1, Y0, dx0 - 0.02, G, dx1 + 0.02, H - 0.4, 0.06, "panel", 0.006)  # rolling door (recessed)
    for k in range(7):
        z = G + 0.12 + k * (H - 0.6) / 7
        face_panel("y", -1, Y0 - 0.066, dx0 + 0.03, z, dx1 - 0.03, z + 0.018, 0.006, "steel", 0)
    cx = (dx0 + dx1) / 2
    face_panel("y", -1, Y0 - 0.072, cx - 0.22, H - 0.95, cx + 0.22, H - 0.55, 0.012, "blue", 0.004)
    plate("y", -1, Y0 - 0.084, [(cx - 0.14, H - 0.7), (cx, H - 0.6), (cx + 0.14, H - 0.7), (cx + 0.14, H - 0.75),
                                (cx, H - 0.65), (cx - 0.14, H - 0.75)][::-1], 0.005, "white", 0)
    face_panel("y", -1, Y0 - 0.084, cx - 0.1, H - 0.88, cx + 0.1, H - 0.84, 0.005, "white", 0)
    for k in range(5):  # hazard sill
        u = dx0 + 0.04 + k * (dx1 - dx0 - 0.08) / 5
        plate("y", -1, Y0 - 0.072, [(u, G + 0.05), (u + 0.07, G + 0.05), (u + 0.13, G + 0.17), (u + 0.06, G + 0.17)][::-1],
              0.005, "yellow", 0)
    face_panel("y", -1, DY, cx - 0.25, H - 0.33, cx + 0.25, H - 0.27, 0.015, "glow", 0)

    # ---------------------------------------------------------------- loading bay + gantry (front-right)
    lx0, lx1 = FX, X1
    face_panel("y", -1, Y0, lx0 + 0.05, G + 0.15, lx1 - 0.05, H - 0.15, 0.04, "panel", 0.006)  # recessed bay wall
    face_panel("y", -1, Y0 - 0.04, lx0 + 0.3, G + 0.2, (lx0 + lx1) / 2 - 0.05, H - 0.45, 0.01, "dark", 0.004)
    face_panel("y", -1, Y0 - 0.04, (lx0 + lx1) / 2 + 0.05, G + 0.2, lx1 - 0.3, H - 0.45, 0.01, "dark", 0.004)
    with kit.human():
        box(lx0, FY + 0.05, G - 0.002, lx1, Y0, G + 0.035, "concrete", 0.006)
        ox0, oy0, ox1, oy1 = lx0 + 0.35, FY + 0.45, lx1 - 0.45, Y0 - 0.25
        for a, b, c, d in ((ox0, oy0, ox1, oy0 + 0.04), (ox0, oy1 - 0.04, ox1, oy1),
                           (ox0, oy0, ox0 + 0.04, oy1), (ox1 - 0.04, oy0, ox1, oy1)):
            box(a, b, G + 0.035, c, d, G + 0.04, "yellow", 0)
    GH = P["GH"]
    gy = FY + 0.32
    for x in (lx0 + 0.22, lx1 - 0.22):
        box(x - 0.2, gy - 0.18, G, x + 0.2, gy + 0.18, G + 0.32, "ceramic", 0.02)  # foot
        profile_y([(x - 0.19, G + 0.32), (x + 0.19, G + 0.32), (x + 0.12, GH - 0.15), (x - 0.12, GH - 0.15)],
                  gy - 0.15, gy + 0.15, "ceramic", 0.02)  # tapered leg
        box(x - 0.165, gy - 0.145, G + 0.45, x + 0.165, gy + 0.145, G + 0.65, "blue", 0.006)
        box(x - 0.17, gy - 0.17, GH - 0.18, x + 0.17, gy + 0.17, GH + 0.06, "steel", 0.02)  # cap
        face_panel("y", -1, gy - 0.17, x - 0.07, GH - 0.1, x + 0.07, GH - 0.0, 0.01, "yellow", 0.003)
        box(x - 0.12, gy + 0.17, GH - 0.15, x + 0.12, Y0, GH - 0.05, "steel", 0.015)  # tie back to hall
    box(lx0 + 0.3, gy - 0.12, GH - 0.15, lx1 - 0.3, gy + 0.12, GH + 0.02, "steel", 0.015)  # beam
    for k in range(10):
        u = lx0 + 0.45 + k * (lx1 - lx0 - 0.9) / 10
        plate("y", -1, gy - 0.12, [(u, GH - 0.12), (u + 0.06, GH - 0.12), (u + 0.11, GH - 0.03), (u + 0.05, GH - 0.03)][::-1],
              0.004, "yellow", 0)
    tx = lx0 + (lx1 - lx0) * 0.6
    box(tx - 0.15, gy - 0.17, GH - 0.38, tx + 0.15, gy + 0.17, GH - 0.1, "yellow", 0.02)  # trolley
    cyl(tx, gy, GH - 0.8, GH - 0.38, 0.012, "steel", 6, 0)
    crate(tx, gy, GH - 1.16, 0.36)  # hanging crate
    with kit.human():
        crate(lx0 + 0.28, FY + 0.65, G, 0.3)
        crate(lx0 + 0.28, FY + 0.65, G + 0.3, 0.28)
        crate(lx0 + 0.65, FY + 0.95, G, 0.3)
        crate(lx0 + 0.65, FY + 0.6, G, 0.28)
        crate(lx1 - 0.35, Y0 - 0.3, G, 0.3)
        crate(lx0 + 0.95, Y0 - 0.25, G, 0.28)
        box(lx1 - 0.55, FY + 0.7, G, lx1 - 0.4, FY + 0.82, G + 0.12, "yellow", 0.01)  # pallet jack

    # ---------------------------------------------------------------- dome annex (left)
    CX, CY, CR, CH = P["CX"], P["CY"], P["CR"], P["CH"]
    cyl(CX, CY, G, G + 0.2, CR + 0.05, "steel", 16, 0.015)
    cyl(CX, CY, G + 0.2, CH * 0.55, CR, "panel", 16, 0.01)
    for k in range(8):  # ceramic buttresses
        a = 2 * math.pi * (k + 0.5) / 8
        x, y = CX + CR * math.cos(a), CY + CR * math.sin(a)
        box(x - 0.08, y - 0.08, G, x + 0.08, y + 0.08, CH * 0.6, "ceramic", 0.015)
    cyl(CX, CY, CH * 0.55, CH * 0.75, CR * 0.98, "ceramic", 16, 0.02)
    cyl(CX, CY, CH * 0.75, CH * 0.88, CR * 0.78, "ceramic", 16, 0.02)
    cyl(CX, CY, CH * 0.88, CH * 0.95, CR * 0.5, "steel", 16, 0.015)
    cyl(CX, CY, CH * 0.95, CH, CR * 0.32, "ceramic", 16, 0.015)
    box(CX - 0.05, CY - CR - 0.02, CH * 0.6, CX + 0.05, CY - CR * 0.6, CH * 0.8, "blue", 0.004)
    # glowing door on the front
    CXD = CX + 0.15  # door slightly right of the dome axis, as in the hero
    face_panel("y", -1, CY - CR + 0.02, CXD - 0.17, G + 0.15, CXD + 0.17, CH * 0.62, 0.08, "steel", 0.01)
    face_panel("y", -1, CY - CR - 0.06, CXD - 0.12, G + 0.2, CXD + 0.12, CH * 0.58, 0.01, "glow", 0)
    for u in (-0.06, 0.0, 0.06):
        face_panel("y", -1, CY - CR - 0.07, CXD + u - 0.008, G + 0.2, CXD + u + 0.008, CH * 0.58, 0.005, "steel", 0)
    box(CX + 0.1, CY - CR - 0.55, G, CX + 0.85, CY - CR - 0.2, G + 0.38, "ceramic", 0.02)  # light box
    face_panel("y", -1, CY - CR - 0.55, CX + 0.25, G + 0.13, CX + 0.7, G + 0.25, 0.012, "glow", 0)
    box(X0 - 0.3, CY - CR - 0.2, G, X0 + 0.02, CY - CR + 0.2, G + 0.55, "ceramic", 0.02)  # junction box

    # ---------------------------------------------------------------- antenna cluster (rear-left)
    ax, ay = X0 + 0.8, Y1 - 1.0
    box(ax - 0.18, ay - 0.18, H - 0.05, ax + 0.18, ay + 0.18, H + 0.15, "steel", 0.015)
    cyl(ax, ay, H + 0.15, H + 1.0, 0.05, "steel", 8)
    cyl(ax, ay, H + 1.0, H + 1.12, 0.06, "glow", 10, 0)
    for dx, h in ((-0.12, 0.85), (0.12, 0.75)):
        cyl(ax + dx, ay, H + 0.15, H + h, 0.025, "steel", 6)
        cyl(ax + dx, ay, H + h - 0.3, H + h - 0.05, 0.04, "white", 8)

    return kit.finish(ID, 12000)
