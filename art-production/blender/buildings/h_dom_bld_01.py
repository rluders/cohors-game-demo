"""H-DOM-BLD-01 Command Center, hand-built to match CON-02 hero / CON-03 sheet / CON-05 CAD views.

8 x 8 m pad, front faces -Y. Octagonal plan: a ring of eight sloped ceramic wall sides (dark plinth,
blue band, cyan light strips, vertical seams) whose corners carry eight chunky radial pylons with dark
vent boxes on top; the front pylon is the entrance portal (chamfered ceramic frame, dark double door,
cyan lintel light, yellow hazard threshold), the rear one a service door. A raised octagonal drum in
the centre (blue bands, front vent) holds the railed helipad deck with eight cyan post lights, the
yellow ring and the H mark; a dark lattice comms tower with panel antennas, a dish and a cyan
beacon stands at the back of the deck.

All sides are straight chords (kit.sector), so every face is planar.
"""
import math

import kit
from kit import box, cyl, disc_ring, dish, face_panel, polar, sector, strut, turn

ID = "H-DOM-BLD-01"
PAD_T = 0.174  # camsolve pad_thickness
DEFAULTS = {
    "RW": 2.9,      # wall octagon apothem (outer face)
    "HW": 1.05,     # wall eave height
    "RD": 1.5,      # drum apothem
    "HS": 1.55,     # top of the sloped roof (drum foot)
    "RA": 3.4,      # pylon tip distance
    "WA": 1.25,     # pylon width
    "WF": 1.6,      # front (portal) pylon width / WA
    "HA": 1.75,     # pylon top
    "HD": 2.05,     # deck height
    "TH": 2.1,      # tower height above the deck
    "TY": 0.75,     # tower position (towards the back)
    "LEAN": 0.3,    # inward lean of the wall faces
    "CHAMF": 0.45,  # pylon tip chamfer
    "HOOD": 0.45,   # portal hood depth
    "CX": 0.0,      # building offset on the pad (hero)
    "CY": 0.0,
    "ZS": 1.0,      # height scale (fit)
}


def build(P=None):
    P = {**DEFAULTS, **(P or {})}
    kit.reset("dominion")
    G = 0.05
    RW, HW, RD, HS, RA, WA, HA, HD = (P[k] for k in ("RW", "HW", "RD", "HS", "RA", "WA", "HA", "HD"))

    # pad with 1 m tiles
    box(-4, -4, G - PAD_T, 4, 4, G, "pad", 0.02)
    for i in range(-3, 4):
        box(i - 0.01, -3.96, G - 0.003, i + 0.01, 3.96, G + 0.003, "padline", 0)
        box(-3.96, i - 0.01, G - 0.003, 3.96, i + 0.01, G + 0.003, "padline", 0)

    kit.zscale(P["ZS"], G)
    arms = [-90 + 45 * k for k in range(8)]

    # ---------------------------------------------------------------- wall ring (8 sides between pylons)
    for k, a in enumerate(arms):
        a0, a1 = a, a + 45
        LEAN = P["LEAN"]  # battered wall: the face leans in above the plinth
        sector([(0.0, G), (RW, G), (RW, G + 0.26), (RW - LEAN, HW), (RW - LEAN - 0.16, HW + 0.07), (RD, HS), (0.0, HS)],
               a0, a1, "ceramic", 0.02)
        sector([(RW - 0.05, G), (RW + 0.05, G), (RW + 0.05, G + 0.24), (RW - 0.05, G + 0.24)], a0, a1, "steel", 0.012)
        def on_face(z):  # outer face distance at height z (leaning wall)
            return RW - LEAN * max(0.0, (z - G - 0.26) / (HW - G - 0.26))
        sector([(on_face(HW) - 0.03, HW - 0.06), (on_face(HW - 0.06) + 0.03, HW - 0.06), (on_face(HW) + 0.03, HW + 0.02),
                (on_face(HW) - 0.03, HW + 0.02)], a0, a1, "steel", 0.008)
        # blue band + cyan light strip on the face (inset from the pylons)
        zb = 0.36
        sector([(on_face(zb) - 0.02, zb), (on_face(zb) + 0.02, zb), (on_face(zb + 0.08) + 0.02, zb + 0.08),
                (on_face(zb + 0.08) - 0.02, zb + 0.08)], a0 + 7, a1 - 7, "blue", 0)
        zg = 0.55
        sector([(on_face(zg) - 0.02, zg), (on_face(zg) + 0.03, zg), (on_face(zg + 0.06) + 0.03, zg + 0.06),
                (on_face(zg + 0.06) - 0.02, zg + 0.06)], a0 + 9, a1 - 9, "glow", 0)
        # vertical seams on the face and radial seams on the slope
        for f in (0.33, 0.67):
            ang = a0 + 45 * f
            mid = a0 + 22.5
            x, y = polar(RW + 0.008, ang, mid)
            nx, ny = math.cos(math.radians(mid)), math.sin(math.radians(mid))
            tx, ty = -ny, nx
            box(x - 0.012 * abs(tx) - 0.006 * abs(nx), y - 0.012 * abs(ty) - 0.006 * abs(ny), G + 0.24,
                x + 0.012 * abs(tx) + 0.006 * abs(nx), y + 0.012 * abs(ty) + 0.006 * abs(ny), G + 0.25, "steel", 0)
        # blue accent plates where the slope meets each pylon (roof plan)
        sector([(RW - 0.5, HW + 0.02), (RW - 0.12, HW + 0.085), (RW - 0.12, HW + 0.1), (RW - 0.5, HW + 0.035)],
               a0 + 6, a0 + 10, "blue", 0)
        sector([(RW - 0.5, HW + 0.02), (RW - 0.12, HW + 0.085), (RW - 0.12, HW + 0.1), (RW - 0.5, HW + 0.035)],
               a1 - 10, a1 - 6, "blue", 0)

    # ---------------------------------------------------------------- pylons (radial, at the octagon corners)
    for k, a in enumerate(arms):
        with kit.collect() as part:
            r0 = RD - 0.1
            w = WA * (P["WF"] if k == 0 else 1.0)
            CH = P["CHAMF"]
            prof = [(r0, G), (RA, G), (RA, HA - CH), (RA - CH * 0.8, HA), (r0, HA)]
            kit.profile_y([(r, z) for r, z in prof], -w / 2, w / 2, "ceramic", 0.03)
            # chamfered dark corner posts on the pylon flanks
            for s in (-1, 1):
                box(RA - 0.32, s * w / 2 - 0.07, G, RA + 0.03, s * w / 2 + 0.07, HA - 0.3, "steel", 0.02, taper=0.0)
            box(r0 + 0.2, -w / 2 - 0.03, G, RA + 0.05, w / 2 + 0.03, G + 0.26, "steel", 0.015)  # plinth
            # dark vent box with slats on top
            vb0, vb1 = RA - 1.05, RA - 0.3
            box(vb0, -w * 0.36, HA - 0.02, vb1, w * 0.36, HA + 0.16, "steel", 0.02)
            box(vb0 + 0.06, -w * 0.3, HA + 0.15, vb1 - 0.06, w * 0.3, HA + 0.18, "dark", 0.006)
            for j in range(3):
                x = vb0 + 0.1 + j * (vb1 - vb0 - 0.2) / 2
                box(x - 0.015, -w * 0.3, HA + 0.16, x + 0.015, w * 0.3, HA + 0.19, "steel", 0)
            if k == 0:  # entrance portal
                dw, dh = 0.6, 1.05
                # protruding hood: chamfered ceramic frame standing out of the pylon, door recessed in it
                HO = P["HOOD"]
                for sgn in (-1, 1):  # hood cheeks
                    kit.box(RA - 0.05, sgn * (dw + 0.02) - 0.1, G, RA + HO, sgn * (dw + 0.02) + 0.1, dh + 0.2, "ceramic", 0.02)
                    kit.box(RA - 0.05, sgn * (dw + 0.02) - 0.11, G, RA + HO + 0.01, sgn * (dw + 0.02) + 0.11, G + 0.22, "steel", 0.015)
                kit.profile_y([(RA - 0.05, dh + 0.06), (RA + HO, dh + 0.06), (RA + HO, dh + 0.2), (RA + HO - 0.18, dh + 0.42),
                               (RA - 0.05, dh + 0.42)], -dw - 0.12, dw + 0.12, "ceramic", 0.02)  # hood lintel
                RA_ = RA
                RA = RA + HO - 0.18  # door plane sits inside the hood
                face_panel("x", 1, RA - 0.02, -dw - 0.04, G, dw + 0.04, dh + 0.06, 0.02, "steel", 0.006)  # door frame
                face_panel("x", 1, RA + 0.03, -dw, G + 0.02, dw, dh, 0.012, "dark", 0.004)  # door leaves
                face_panel("x", 1, RA + 0.045, -0.006, G + 0.02, 0.006, dh - 0.02, 0.004, "steel", 0)
                for s in (-1, 1):
                    face_panel("x", 1, RA + 0.045, s * 0.1 - 0.012, 0.5, s * 0.1 + 0.012, 0.62, 0.006, "steel", 0)
                face_panel("x", 1, RA + 0.04, -0.42, dh + 0.06, 0.42, dh + 0.12, 0.012, "glow", 0)
                box(RA + 0.02, -0.62, G - 0.002, RA + 0.62, 0.62, G + 0.012, "concrete", 0.004)  # threshold
                for s in (-1, 1):
                    box(RA + 0.04, s * 0.58 - 0.025, G + 0.01, RA + 0.6, s * 0.58 + 0.025, G + 0.016, "yellow", 0)
                box(RA + 0.55, -0.6, G + 0.01, RA + 0.6, 0.6, G + 0.016, "yellow", 0)
                RA = RA_
            elif k == 4:  # rear service door
                face_panel("x", 1, RA, -0.32, G + 0.02, 0.32, 0.7, 0.02, "dark", 0.004)
                for z in (0.2, 0.32, 0.44, 0.56):
                    face_panel("x", 1, RA + 0.02, -0.3, z, 0.3, z + 0.02, 0.006, "steel", 0)
            elif k in (1, 7):  # front diagonals: Dominion chevron signs
                face_panel("x", 1, RA, -0.32, 0.45, 0.32, 1.1, 0.02, "blue", 0.004)
                kit.plate("x", 1, RA + 0.018, [(-0.2, 0.84), (0.0, 0.98), (0.2, 0.84), (0.2, 0.77), (0.0, 0.91), (-0.2, 0.77)],
                          0.006, "white", 0)
                face_panel("x", 1, RA + 0.018, -0.16, 0.6, 0.16, 0.65, 0.006, "white", 0)
            else:  # tall blue panel
                face_panel("x", 1, RA, -0.24, 0.4, 0.24, 1.2, 0.02, "blue", 0.004)
            face_panel("x", 1, RA, -w / 2 + 0.06, G + 0.27, w / 2 - 0.06, G + 0.29, 0.01, "dark", 0)
        turn(part.objs, a)

    # ---------------------------------------------------------------- central drum and deck
    drum = [-112.5 + 45 * k for k in range(8)]  # flat drum sides face the cardinal directions
    for a0 in drum:
        a1 = a0 + 45
        sector([(0.0, HS - 0.1), (RD, HS - 0.1), (RD, HD), (0.0, HD)], a0, a1, "ceramic", 0.02)
        sector([(RD - 0.02, HS - 0.02), (RD + 0.03, HS - 0.02), (RD + 0.03, HS + 0.1), (RD - 0.02, HS + 0.1)], a0, a1, "steel", 0.01)
        sector([(RD - 0.01, HS + 0.2), (RD + 0.02, HS + 0.2), (RD + 0.02, HS + 0.3), (RD - 0.01, HS + 0.3)], a0 + 8, a1 - 8, "blue", 0)
        sector([(RD - 0.04, HD - 0.06), (RD + 0.04, HD - 0.06), (RD + 0.04, HD), (RD - 0.04, HD)], a0, a1, "steel", 0.01)
        # deck rail: low parapet with a top tube line
        sector([(RD - 0.16, HD), (RD - 0.04, HD), (RD - 0.04, HD + 0.1), (RD - 0.16, HD + 0.1)], a0, a1, "steel", 0.012)
        sector([(RD - 0.13, HD + 0.1), (RD - 0.07, HD + 0.1), (RD - 0.07, HD + 0.16), (RD - 0.13, HD + 0.16)], a0, a1, "panel", 0.008)
    for a0 in drum:
        sector([(0.0, HD - 0.01), (RD - 0.15, HD - 0.01), (RD - 0.15, HD + 0.015), (0.0, HD + 0.015)], a0, a0 + 45, "dark", 0)
        x, y = polar((RD - 0.1) / math.cos(math.radians(22.5)), a0)
        cyl(x, y, HD + 0.08, HD + 0.2, 0.055, "steel", 10)
        cyl(x, y, HD + 0.2, HD + 0.29, 0.045, "glow", 10, 0)
    # front vent on the drum above the portal
    face_panel("y", -1, -RD, -0.3, HS + 0.08, 0.3, HD - 0.1, 0.02, "dark", 0.004)
    for x in (-0.18, -0.06, 0.06, 0.18):
        face_panel("y", -1, -RD - 0.015, x - 0.025, HS + 0.12, x + 0.025, HD - 0.14, 0.008, "glow", 0)
    # helipad marks
    disc_ring(0, -0.15, HD + 0.015, 0.62, 0.72, "yellow", 40)
    for x0, y0, x1, y1 in ((-0.32, -0.45, -0.22, 0.15), (0.22, -0.45, 0.32, 0.15), (-0.22, -0.2, 0.22, -0.1)):
        box(x0, y0, HD + 0.015, x1, y1, HD + 0.027, "white", 0)

    # ---------------------------------------------------------------- lattice comms tower (back of deck)
    TY, TH = P["TY"], P["TH"]
    z0, z1 = HD + 0.02, HD + TH
    b0, b1 = 0.26, 0.11
    legs = [(sx, sy) for sx in (-1, 1) for sy in (-1, 1)]
    box(-0.34, TY - 0.34, HD, 0.34, TY + 0.34, HD + 0.08, "steel", 0.015)  # footing
    for sx, sy in legs:
        strut((sx * b0, TY + sy * b0, z0), (sx * b1, TY + sy * b1, z1), 0.028, "steel")
    n = 5
    for i in range(n):  # X braces on every face, ring at each level
        t0, t1 = i / n, (i + 1) / n
        za, zb = z0 + (z1 - z0) * t0, z0 + (z1 - z0) * t1
        ba, bb = b0 + (b1 - b0) * t0, b0 + (b1 - b0) * t1
        for (ax, ay), (cx, cy) in (((-1, -1), (1, -1)), ((1, -1), (1, 1)), ((1, 1), (-1, 1)), ((-1, 1), (-1, -1))):
            strut((ax * ba, TY + ay * ba, za), (cx * bb, TY + cy * bb, zb), 0.012, "steel")
            strut((cx * ba, TY + cy * ba, za), (ax * bb, TY + ay * bb, zb), 0.012, "steel")
            strut((ax * bb, TY + ay * bb, zb), (cx * bb, TY + cy * bb, zb), 0.014, "steel")
    box(-0.13, TY - 0.13, z1, 0.13, TY + 0.13, z1 + 0.07, "steel", 0.01)
    cyl(0, TY, z1 + 0.07, z1 + 0.2, 0.05, "steel", 10)
    cyl(0, TY, z1 + 0.2, z1 + 0.32, 0.055, "glow", 12, 0)
    # panel antennas (white) on two legs, dish on the right
    for sx in (-1, 1):
        x = sx * (b0 + b1) / 2 + sx * 0.09
        box(x - 0.04, TY - 0.03, z0 + 0.95, x + 0.04, TY + 0.05, z0 + 1.45, "white", 0.015)
        cyl(x, TY + 0.01, z0 + 1.45, z0 + 1.5, 0.03, "steel", 8)
        strut((x, TY + 0.01, z0 + 1.0), (sx * 0.17, TY, z0 + 1.0), 0.01, "steel")
    dish((0.36, TY - 0.12, z0 + 0.75), (0.9, -0.55, 0.15), 0.2, 0.06, "white", 16)
    strut((0.2, TY - 0.05, z0 + 0.75), (0.34, TY - 0.11, z0 + 0.75), 0.015, "steel")

    # building offset on the pad (hero puts it slightly off centre); pad and pad lines stay
    if P["CX"] or P["CY"]:
        for o in kit.bpy.data.collections[kit.COL].objects:
            if o.data.materials and o.data.materials[0].name in ("kit_pad", "kit_padline"):
                continue
            o.data.transform(kit.Matrix.Translation((P["CX"], P["CY"], 0)))
    return kit.finish(ID, 15000)
