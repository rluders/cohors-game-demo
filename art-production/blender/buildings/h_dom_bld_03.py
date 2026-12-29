"""H-DOM-BLD-03 Farm, hand-built to match CON-02 hero / CON-03 sheet / CON-05 CAD views.

5 x 5 m pad, front faces -Y. Three glass barrel-vault greenhouses run front to back on ceramic
plinth walls (dark base band, cyan light strips); thick ceramic arch ribs at both ends and mid-length
with blue clips at the crown, glass mullion grid, green crop beds inside. A chamfered entrance block
with a dark double door, cyan lintel light and step stands in front of the middle vault, the Dominion
chevron sign beside it. Behind: two tall banded silos on braced steel legs (left) and a raised
HVAC block with fan, vents and a cyan-tipped antenna (right), joined by pipes on a dark platform.
"""
import math

import kit
from kit import arch, box, cyl, face_panel, plate, profile_x, profile_y, strut, window

ID = "H-DOM-BLD-03"
PAD_T = 0.155  # camsolve pad_thickness
DEFAULTS = {
    "Y0": -2.0,    # vault front
    "Y1": 0.9,     # vault back
    "VS": 0.68,    # vault spring height (plinth wall top)
    "VT": 1.75,    # vault crown
    "XL": -2.15,   # left vault outer edge
    "XR": 2.0,     # right vault outer edge
    "EF": -2.42,   # entrance block front
    "ET": 1.85,    # entrance block top
    "SR": 0.38,    # silo radius
    "SB": 1.9,     # silo body bottom
    "ST": 3.15,    # silo top
    "MT": 2.15,    # HVAC block top
    "SX": -1.65,   # first silo centre x
    "SG": 0.82,    # silo spacing
    "SY": 1.75,    # silo centre y
    "HX": 0.55,    # HVAC block left edge
    "ZS": 1.0,
}


def vault(x0, x1, y0, y1, S, T, front_glass=True):
    """One greenhouse: plinth walls, glass barrel, ribs, mullions, crop beds."""
    G = 0.05
    c = (x0 + x1) / 2
    # plinth walls (long sides + back), dark base band
    box(x0, y0, G, x1, y1, S, "ceramic", 0.02)
    box(x0 - 0.02, y0 - 0.02, G, x1 + 0.02, y1 + 0.02, G + 0.16, "steel", 0.012)
    # glass barrel shell (inset a little from the ribs) and crop beds seen through it
    profile_y(arch(x0 + 0.05, x1 - 0.05, S - 0.02, T - 0.06, 12, 0.03), y0 + 0.08, y1 - 0.08, "glass", 0.004)
    box(x0 + 0.1, y0 + 0.12, S - 0.02, x1 - 0.1, y1 - 0.12, S + 0.14, "plant", 0.04)
    # arch ribs: ends and middle, ceramic, blue clip at the crown
    ym = (y0 + y1) / 2
    for y, d in ((y0, 0.16), (ym, 0.12), (y1, 0.16)):
        profile_y(arch(x0, x1, S - 0.04, T, 12, 0.13), y - d / 2, y + d / 2, "ceramic", 0.015)
        box(c - 0.07, y - d / 2 - 0.01, T - 0.06, c + 0.07, y + d / 2 + 0.01, T + 0.03, "blue", 0.01)
    # longitudinal mullions on the glass (at 4 arc angles) and ring mullions between ribs
    hw, rise = (x1 - x0) / 2 - 0.05, T - 0.06 - (S - 0.02)
    for t in (0.2, 0.4, 0.6, 0.8):
        a = math.pi * t
        x, z = c + hw * math.cos(a), S - 0.02 + rise * math.sin(a)
        box(x - 0.012, y0 + 0.08, z - 0.012, x + 0.012, y1 - 0.08, z + 0.012, "steel", 0)
    for f in (0.25, 0.75):
        y = y0 + (y1 - y0) * f
        profile_y(arch(x0 + 0.04, x1 - 0.04, S - 0.02, T - 0.05, 12, 0.025), y - 0.012, y + 0.012, "steel", 0)
    # front end: glass lunette with mullions inside the rib
    if front_glass:
        kit.plate("y", -1, y0 - 0.02, [(x, z) for x, z in arch(x0 + 0.13, x1 - 0.13, S - 0.04, T - 0.13, 12)][::-1],
                  0.01, "glass", 0)
        for f in (0.33, 0.67):
            x = x0 + (x1 - x0) * f
            face_panel("y", -1, y0 - 0.03, x - 0.012, S - 0.04, x + 0.012, S + (T - S) * 0.78, 0.01, "steel", 0)
        face_panel("y", -1, y0 - 0.03, x0 + 0.13, S + (T - S) * 0.42, x1 - 0.13, S + (T - S) * 0.42 + 0.024, 0.01, "steel", 0)
    # light strips on the plinth
    for xx in (x0 + (x1 - x0) * 0.3, x0 + (x1 - x0) * 0.7):
        window("y", -1, y0, xx, (G + 0.16 + S) / 2 + 0.03, 0.34, 0.06)
    for yy in (y0 + (y1 - y0) * 0.3, y0 + (y1 - y0) * 0.7):
        window("x", -1, x0, yy, (G + 0.16 + S) / 2 + 0.03, 0.34, 0.06)
        window("x", 1, x1, yy, (G + 0.16 + S) / 2 + 0.03, 0.34, 0.06)


def build(P=None):
    P = {**DEFAULTS, **(P or {})}
    kit.reset("dominion")
    G = 0.05

    box(-2.5, -2.5, G - PAD_T, 2.5, 2.5, G, "pad", 0.02)
    for i in range(-2, 3):
        t = i * 1.0 + 0.5 if i < 2 else None
        if t is None:
            continue
        box(t - 0.01, -2.46, G - 0.003, t + 0.01, 2.46, G + 0.003, "padline", 0)
        box(-2.46, t - 0.01, G - 0.003, 2.46, t + 0.01, G + 0.003, "padline", 0)

    kit.zscale(P["ZS"], G)
    Y0, Y1, S, T = P["Y0"], P["Y1"], P["VS"], P["VT"]
    XL, XR = P["XL"], P["XR"]
    w = (XR - XL - 0.1) / 3
    xs = [(XL + i * (w + 0.05), XL + i * (w + 0.05) + w) for i in range(3)]
    for i, (x0, x1) in enumerate(xs):
        vault(x0, x1, Y0, Y1, S, T, front_glass=(i != 1))
    # gutters between vaults
    for i in range(2):
        g0, g1 = xs[i][1] - 0.02, xs[i + 1][0] + 0.02
        box(g0, Y0, S - 0.06, g1, Y1, S + 0.06, "steel", 0.008)

    # ---------------------------------------------------------------- entrance block (front of middle vault)
    x0, x1 = xs[1][0] - 0.06, xs[1][1] + 0.06
    EF, ET = P["EF"], P["ET"]
    prof = [(x0, G), (x1, G), (x1, ET - 0.25), (x1 - 0.25, ET), (x0 + 0.25, ET), (x0, ET - 0.25)]
    profile_y(prof, EF, Y0 + 0.3, "ceramic", 0.025)
    box(x0 - 0.03, EF - 0.03, G, x1 + 0.03, Y0 + 0.3, G + 0.18, "steel", 0.015)
    cx = (x0 + x1) / 2
    face_panel("y", -1, EF, cx - 0.42, G, cx + 0.42, 1.18, 0.02, "steel", 0.006)  # door frame
    face_panel("y", -1, EF - 0.015, cx - 0.36, G + 0.02, cx + 0.36, 1.12, 0.012, "dark", 0.004)
    face_panel("y", -1, EF - 0.03, cx - 0.006, G + 0.03, cx + 0.006, 1.1, 0.004, "steel", 0)
    for s in (-1, 1):
        face_panel("y", -1, EF - 0.03, cx + s * 0.1 - 0.012, 0.55, cx + s * 0.1 + 0.012, 0.68, 0.006, "steel", 0)
    face_panel("y", -1, EF, cx - 0.3, 1.3, cx + 0.3, 1.38, 0.02, "glow", 0)
    with kit.human():
        box(cx - 0.5, EF - 0.38, G - 0.002, cx + 0.5, EF, G + 0.06, "concrete", 0.008)
        box(cx - 0.45, EF - 0.36, G + 0.06, cx + 0.45, EF - 0.34, G + 0.066, "yellow", 0)
    # chevron sign panel on the right vault's front plinth corner
    sx = xs[2][0] + 0.25
    face_panel("y", -1, Y0 - 0.02, sx - 0.2, S + 0.05, sx + 0.2, S + 0.47, 0.025, "blue", 0.005)
    plate("y", -1, Y0 - 0.045, [(sx - 0.13, S + 0.3), (sx, S + 0.4), (sx + 0.13, S + 0.3), (sx + 0.13, S + 0.25),
                                (sx, S + 0.35), (sx - 0.13, S + 0.25)][::-1], 0.006, "white", 0)
    face_panel("y", -1, Y0 - 0.045, sx - 0.1, S + 0.13, sx + 0.1, S + 0.16, 0.006, "white", 0)

    # ---------------------------------------------------------------- back service platform
    box(XL, Y1 - 0.05, G, XR, 2.35, 0.32, "steel", 0.02)
    # silos on braced legs
    SR, SB, ST = P["SR"], P["SB"], P["ST"]
    SX, SG, SY = P["SX"], P["SG"], P["SY"]
    for sxc in (SX, SX + SG):
        syc = SY
        for a in range(4):  # legs + X braces
            ang = math.radians(45 + 90 * a)
            lx, ly = sxc + SR * 0.8 * math.cos(ang), syc + SR * 0.8 * math.sin(ang)
            box(lx - 0.04, ly - 0.04, 0.32, lx + 0.04, ly + 0.04, SB, "steel", 0.008)
        for (a0, a1) in ((45, 135), (135, 225), (225, 315), (315, 405)):
            p0 = (sxc + SR * 0.8 * math.cos(math.radians(a0)), syc + SR * 0.8 * math.sin(math.radians(a0)))
            p1 = (sxc + SR * 0.8 * math.cos(math.radians(a1)), syc + SR * 0.8 * math.sin(math.radians(a1)))
            strut((p0[0], p0[1], 0.4), (p1[0], p1[1], SB - 0.35), 0.018, "steel")
            strut((p1[0], p1[1], 0.4), (p0[0], p0[1], SB - 0.35), 0.018, "steel")
        cyl(sxc, syc, SB - 0.35, SB, SR * 0.55, "steel", 16)        # hopper neck
        cyl(sxc, syc, SB, ST - 0.12, SR, "ceramic", 24, 0.02)        # body
        cyl(sxc, syc, SB + (ST - SB) * 0.5, SB + (ST - SB) * 0.66, SR + 0.012, "blue", 24, 0.005)  # band
        cyl(sxc, syc, ST - 0.12, ST, SR * 0.88, "ceramic", 24, 0.03)  # shoulder
        cyl(sxc, syc, ST, ST + 0.07, SR * 0.35, "steel", 16, 0.01)     # hatch
        for k in range(8):  # vertical panel seams
            a = 2 * math.pi * k / 8
            x, y = sxc + SR * math.cos(a), syc + SR * math.sin(a)
            box(x - 0.01, y - 0.01, SB + 0.05, x + 0.01, y + 0.01, ST - 0.15, "steel", 0)
    # pipes from silos to the HVAC block
    for z, yy in ((1.55, 1.3), (1.3, 1.15)):
        kit.rail([(SX, yy), (P["HX"] - 0.05, yy)], z, 0.055, "steel", 10)
        for xx in (SX, SX + SG):
            strut((xx, yy, z), (xx, SY - SR * 0.6, z + 0.25), 0.05, "steel", 10)
    # HVAC block
    MT = P["MT"]
    hx0, hx1, hy0, hy1 = P["HX"], XR - 0.05, Y1 - 0.15, 2.25
    box(hx0, hy0, 0.32, hx1, hy1, MT, "ceramic", 0.03)
    box(hx0 - 0.03, hy0 - 0.03, 0.32, hx1 + 0.03, hy1 + 0.03, 0.5, "steel", 0.015)
    box(hx0 + 0.15, hy0 + 0.25, MT, hx1 - 0.15, hy1 - 0.15, MT + 0.12, "steel", 0.02)  # fan housing
    cyl((hx0 + hx1) / 2, (hy0 + hy1) / 2 + 0.05, MT + 0.12, MT + 0.14, 0.3, "dark", 20, 0)
    for k in range(4):  # fan blades
        a = math.pi * k / 4
        cxx, cyy = (hx0 + hx1) / 2, (hy0 + hy1) / 2 + 0.05
        strut((cxx - 0.26 * math.cos(a), cyy - 0.26 * math.sin(a), MT + 0.15), (cxx + 0.26 * math.cos(a), cyy + 0.26 * math.sin(a), MT + 0.15), 0.025, "steel")
    face_panel("y", -1, hy0, hx0 + 0.35, 0.7, hx1 - 0.25, 1.35, 0.02, "dark", 0.004)  # front vent
    for z in (0.8, 0.92, 1.04, 1.16):
        face_panel("y", -1, hy0 - 0.02, hx0 + 0.4, z, hx1 - 0.3, z + 0.04, 0.008, "steel", 0)
    box(hx0 - 0.25, 1.75, 0.32, hx0 + 0.25, 2.3, 1.4, "steel", 0.02)  # small equipment box behind
    # antenna with cyan tip
    ax, ay = hx1 - 0.25, hy1 - 0.25
    cyl(ax, ay, MT + 0.1, MT + 0.75, 0.035, "steel", 8)
    cyl(ax, ay, MT + 0.3, MT + 0.36, 0.06, "steel", 8)
    cyl(ax, ay, MT + 0.75, MT + 0.86, 0.05, "glow", 10, 0)
    box(hx1 - 0.14, hy0 + 0.1, MT - 0.3, hx1 - 0.04, hy0 + 0.2, MT - 0.2, "glow", 0)  # status light

    return kit.finish(ID, 14000)
