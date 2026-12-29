"""H-DOM-BLD-05 Armored Hangar, hand-built to match CON-02 hero / CON-03 sheet / CON-05 CAD views.

7 x 7 m pad, front faces -Y. A faceted armoured barrel-vault hangar runs front to back: dark armour
body, thick ceramic transverse ribs (deep front portal, middle, back) and three longitudinal ceramic
ribs over the crown, blue bands low on the portal legs, a dark rolling door with the Dominion chevron,
hazard sill and cyan lights. A low annex with a glowing side door runs along the left wall. On the
right, a loading bay with yellow outline and cyan-lit bollards under a hazard-striped hoist beam that
spans from the hangar to a braced helipad tower (octagonal pad, yellow ring, H, eight cyan lights).
A lattice antenna stands on the hangar's rear-left.
"""
import math

from mathutils import Matrix

import kit
from kit import arch, box, cyl, face_panel, plate, profile_x, profile_y, strut

ID = "H-DOM-BLD-05"
PAD_T = 0.16
DEFAULTS = {
    "VX0": -2.85,  # hangar left
    "VX1": 1.3,    # hangar right
    "VY0": -2.44,  # front portal face
    "VY1": 2.9,    # back
    "VS": 1.0,     # vault spring height
    "VT": 2.45,    # vault crown
    "TX": 2.3,     # tower centre
    "TY": 1.75,
    "TR": 0.95,    # helipad radius (apothem of the octagon)
    "TH": 2.7,     # helipad deck height
    "BH": 1.55,    # hoist beam height
    "ZS": 1.0,
}


def facet_arch(x0, x1, s, t, n=4, th=0.0):
    """Faceted vault section: like kit.arch but with n straight facets (the hero's armour plates)."""
    return arch(x0, x1, s, t, n, th)


def build(P=None):
    P = {**DEFAULTS, **(P or {})}
    kit.reset("dominion")
    G = 0.05

    box(-3.5, -3.5, G - PAD_T, 3.5, 3.5, G, "pad", 0.02)
    for t in (-2.5, -1.5, -0.5, 0.5, 1.5, 2.5):
        box(t - 0.01, -3.46, G - 0.003, t + 0.01, 3.46, G + 0.003, "padline", 0)
        box(-3.46, t - 0.01, G - 0.003, 3.46, t + 0.01, G + 0.003, "padline", 0)

    kit.zscale(P["ZS"], G)
    X0, X1, Y0, Y1, S, T = P["VX0"], P["VX1"], P["VY0"], P["VY1"], P["VS"], P["VT"]
    cx = (X0 + X1) / 2

    # ---------------------------------------------------------------- hangar body
    box(X0 - 0.05, Y0 + 0.3, G, X1 + 0.05, Y1, G + 0.3, "steel", 0.02)  # plinth
    profile_y([(X0, G), (X1, G)] + facet_arch(X0, X1, S, T, 4), Y0 + 0.35, Y1 - 0.1, "panel", 0.02)
    # roof plate seams across the body
    for k in range(1, 8):
        y = Y0 + 0.35 + k * (Y1 - Y0 - 0.45) / 8
        profile_y(facet_arch(X0 - 0.015, X1 + 0.015, S, T + 0.015, 4, 0.03), y - 0.015, y + 0.015, "steel", 0)
    # transverse ceramic ribs: deep front portal, middle, back
    ym = (Y0 + Y1) / 2 + 0.3
    for y0, y1, th in ((Y0, Y0 + 0.6, 0.42), (ym - 0.22, ym + 0.22, 0.3), (Y1 - 0.4, Y1, 0.32)):
        prof = facet_arch(X0 - 0.12, X1 + 0.12, S - 0.05, T + 0.16, 4, th)
        profile_y(prof, y0, y1, "ceramic", 0.025)
        for s in (-1, 1):  # rib legs down to the plinth
            xa = X0 - 0.12 if s < 0 else X1 + 0.12 - th
            box(xa, y0, G, xa + th, y1, S - 0.03, "ceramic", 0.025)
            box(xa - 0.005, y0 - 0.005, G + 0.85, xa + th + 0.005, y1 + 0.005, G + 1.15, "blue", 0.004)
            box(xa - 0.03, y0 - 0.03, G, xa + th + 0.03, y1 + 0.03, G + 0.3, "steel", 0.015)
    # longitudinal ceramic ribs over the crown (between portal and back rib)
    hw, rise = (X1 - X0) / 2, T - S
    for f in (0.35, 0.5, 0.65):
        a = math.pi * (1 - f)
        # point on the faceted arch at angle a (interpolate along the facet)
        pts = facet_arch(X0, X1, S, T, 4)
        u = (1 - f) * 4
        i = min(int(u), 3)
        (xa, za), (xb, zb) = pts[i], pts[i + 1]
        x, z = xa + (xb - xa) * (u - i), za + (zb - za) * (u - i)
        ang = math.atan2(zb - za, xb - xa)
        w, h = 0.3, 0.16
        nx, nz = -math.sin(ang), math.cos(ang)
        tx, tz = math.cos(ang), math.sin(ang)
        quad = [(x - tx * w / 2, z - tz * w / 2), (x + tx * w / 2, z + tz * w / 2),
                (x + tx * w / 2 + nx * h, z + tz * w / 2 + nz * h), (x - tx * w / 2 + nx * h, z - tz * w / 2 + nz * h)]
        area = sum(quad[i][0] * quad[(i + 1) % 4][1] - quad[(i + 1) % 4][0] * quad[i][1] for i in range(4))
        if area < 0:
            quad = quad[::-1]
        profile_y(quad, Y0 + 0.55, Y1 - 0.35, "ceramic", 0.02)

    # ---------------------------------------------------------------- front: door in the portal
    dx0, dx1 = X0 + 0.55, X1 - 0.55
    dt = S + (T - S) * 0.45
    face_panel("y", -1, Y0 + 0.35, dx0, G, dx1, dt, 0.02, "panel", 0.006)  # rolling door (recessed)
    for k in range(9):
        z = G + 0.15 + k * (dt - G - 0.25) / 9
        face_panel("y", -1, Y0 + 0.33, dx0 + 0.04, z, dx1 - 0.04, z + 0.02, 0.006, "steel", 0)
    face_panel("y", -1, Y0 + 0.33, dx0, dt, dx1, dt + 0.6, 0.02, "dark", 0.005)  # tympanum
    for u in (cx - 0.55, cx, cx + 0.55):
        face_panel("y", -1, Y0 + 0.31, u - 0.22, dt + 0.25, u + 0.22, dt + 0.33, 0.01, "glow", 0)
    face_panel("y", -1, Y0 + 0.32, cx - 0.35, G + 0.75, cx + 0.35, G + 1.25, 0.012, "blue", 0.004)
    plate("y", -1, Y0 + 0.305, [(cx - 0.22, G + 1.03), (cx, G + 1.18), (cx + 0.22, G + 1.03), (cx + 0.22, G + 0.96),
                                (cx, G + 1.1), (cx - 0.22, G + 0.96)][::-1], 0.005, "white", 0)
    face_panel("y", -1, Y0 + 0.305, cx - 0.17, G + 0.84, cx + 0.17, G + 0.89, 0.005, "white", 0)
    for k in range(9):
        u = dx0 + 0.05 + k * (dx1 - dx0 - 0.1) / 9
        plate("y", -1, Y0 + 0.31, [(u, G + 0.08), (u + 0.09, G + 0.08), (u + 0.17, G + 0.22), (u + 0.08, G + 0.22)][::-1],
              0.005, "yellow", 0)

    # ---------------------------------------------------------------- left annex with glowing door
    ax0, ax1 = X0 - 0.45, X0 - 0.12
    box(ax0, Y0 + 0.65, G, ax1, Y1 - 0.45, G + 0.75, "ceramic", 0.02)
    box(ax0 - 0.02, Y0 + 0.65, G, ax1, Y1 - 0.45, G + 0.22, "steel", 0.012)
    for k in range(4):
        y = Y0 + 1.2 + k * (Y1 - Y0 - 2.0) / 3
        box(ax0 - 0.08, y - 0.18, G, ax0 + 0.15, y + 0.18, G + 0.95, "ceramic", 0.02)  # buttresses
    box(ax0 - 0.05, Y0 + 0.62, G, ax1 + 0.05, Y0 + 1.05, G + 1.2, "steel", 0.02)  # door housing
    face_panel("y", -1, Y0 + 0.62, ax0 + 0.05, G + 0.12, ax1 - 0.0, G + 1.0, 0.01, "dark", 0.004)
    for u in (0.35, 0.65):
        x = ax0 + (ax1 + 0.05 - ax0) * u
        face_panel("y", -1, Y0 + 0.61, x - 0.03, G + 0.25, x + 0.03, G + 0.9, 0.01, "glow", 0)
    box(X0 - 0.75, Y0 + 0.05, G, X0 + 0.1, Y0 + 0.55, G + 0.55, "ceramic", 0.02)  # front crate box
    face_panel("y", -1, Y0 + 0.05, X0 - 0.15, G + 0.15, X0 + 0.0, G + 0.4, 0.01, "glow", 0)

    # ---------------------------------------------------------------- loading bay, hoist beam, tower
    TX, TY, TR, TH, BH = P["TX"], P["TY"], P["TR"], P["TH"], P["BH"]
    lx0, lx1 = X1 + 0.15, 3.25
    face_panel("y", -1, TY - 0.55, lx0, G, TX - 0.5, BH - 0.1, 0.06, "panel", 0.006)  # bay back wall
    with kit.human():
        ox0, oy0, ox1, oy1 = lx0 + 0.25, Y0 + 0.2, lx1 - 0.35, TY - 0.95
        for a, b, c, d in ((ox0, oy0, ox1, oy0 + 0.05), (ox0, oy1 - 0.05, ox1, oy1),
                           (ox0, oy0, ox0 + 0.05, oy1), (ox1 - 0.05, oy0, ox1, oy1)):
            box(a, b, G, c, d, G + 0.006, "yellow", 0)
        for k in range(6):
            u = ox0 + 0.15 + k * (ox1 - ox0 - 0.3) / 6
            box(u, oy0 + 0.06, G, u + 0.12, oy0 + 0.2, G + 0.006, "yellow", 0)
        for x, y in ((lx0 + 0.1, Y0 + 0.1), (lx1, Y0 + 0.5)):  # bollards
            box(x - 0.13, y - 0.13, G, x + 0.13, y + 0.13, G + 0.32, "ceramic", 0.015)
            box(x - 0.07, y - 0.07, G + 0.32, x + 0.07, y + 0.07, G + 0.38, "glow", 0)
    by = TY - 0.95
    box(X1 + 0.05, by - 0.16, BH - 0.25, TX - 0.35, by + 0.16, BH, "steel", 0.02)  # hoist beam
    for k in range(8):
        u = X1 + 0.2 + k * (TX - X1 - 0.7) / 8
        plate("y", -1, by - 0.16, [(u, BH - 0.22), (u + 0.07, BH - 0.22), (u + 0.13, BH - 0.06), (u + 0.06, BH - 0.06)][::-1],
              0.004, "yellow", 0)
    hx = (X1 + TX) / 2 - 0.05
    box(hx - 0.16, by - 0.18, BH - 0.55, hx + 0.16, by + 0.18, BH - 0.25, "yellow", 0.02)  # hoist
    cyl(hx, by, BH - 1.0, BH - 0.55, 0.012, "steel", 6, 0)
    strut((hx, by, BH - 1.0), (hx + 0.06, by, BH - 1.12), 0.025, "yellow")
    # tower: 4 ceramic corner posts, steel X bracing, core
    c = 0.5
    box(TX - c - 0.1, TY - c - 0.1, G, TX + c + 0.1, TY + c + 0.1, G + 0.3, "ceramic", 0.02)
    box(TX - c + 0.1, TY - c + 0.1, G, TX + c - 0.1, TY + c - 0.1, TH - 0.2, "panel", 0.01)
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = TX + sx * c, TY + sy * c
            box(x - 0.12, y - 0.12, G, x + 0.12, y + 0.12, TH - 0.15, "ceramic", 0.02)
    for z0 in (G + 0.35, (G + TH) / 2):
        z1 = z0 + (TH - G - 0.6) / 2
        for (xa, ya, xb, yb) in ((-c, -c, c, -c), (-c, c, c, c), (-c, -c, -c, c), (c, -c, c, c)):
            strut((TX + xa, TY + ya, z0), (TX + xb, TY + yb, z1), 0.03, "steel")
            strut((TX + xb, TY + yb, z0), (TX + xa, TY + ya, z1), 0.03, "steel")
    with kit.collect() as deck:
        for k in range(8):  # octagonal deck: 8 straight-chord sectors
            kit.sector([(0.0, TH - 0.2), (TR, TH - 0.2), (TR, TH + 0.05), (TR - 0.12, TH + 0.08), (0.0, TH + 0.08)],
                       -22.5 + 45 * k, 22.5 + 45 * k, "steel", 0.015)
    for o in deck.objs:
        o.data.transform(Matrix.Translation((TX, TY, 0.0)))
    with kit.collect() as top:
        for k in range(8):
            kit.sector([(0.0, TH + 0.08), (TR - 0.14, TH + 0.08), (TR - 0.14, TH + 0.1), (0.0, TH + 0.1)],
                       -22.5 + 45 * k, 22.5 + 45 * k, "dark", 0.004)
    for o in top.objs:
        o.data.transform(Matrix.Translation((TX, TY, 0.0)))
    kit.disc_ring(TX, TY, TH + 0.1, TR * 0.5, TR * 0.6, "yellow", 32)
    for a, b, cc, d in ((-0.2, -0.2, -0.13, 0.2), (0.13, -0.2, 0.2, 0.2), (-0.13, -0.035, 0.13, 0.035)):
        box(TX + a, TY + b, TH + 0.1, TX + cc, TY + d, TH + 0.106, "white", 0)
    for k in range(8):
        x, y = kit.polar(TR - 0.02, 45 * k + 22.5, 45 * k)
        box(TX + x - 0.08, TY + y - 0.08, TH + 0.05, TX + x + 0.08, TY + y + 0.08, TH + 0.17, "steel", 0.01)
        box(TX + x - 0.055, TY + y - 0.055, TH + 0.17, TX + x + 0.055, TY + y + 0.055, TH + 0.22, "glow", 0)
    box(TX - c - 0.25, TY - c - 0.45, G, TX - c + 0.2, TY - c - 0.05, G + 0.4, "ceramic", 0.02)  # base boxes
    box(TX + c - 0.3, TY - c - 0.45, G, TX + c + 0.2, TY - c - 0.05, G + 0.6, "ceramic", 0.02)

    # ---------------------------------------------------------------- lattice antenna (rear-left)
    ax, ay = X0 + 0.55, Y1 - 1.0
    zb = S + (T - S) * 0.55
    r = 0.14
    for sx in (-1, 1):
        for sy in (-1, 1):
            cyl(ax + sx * r, ay + sy * r, zb - 0.3, zb + 1.55, 0.025, "steel", 6, 0)
    for z in (zb + 0.2, zb + 0.6, zb + 1.0, zb + 1.4):
        box(ax - r - 0.02, ay - r - 0.02, z, ax + r + 0.02, ay + r + 0.02, z + 0.04, "steel", 0)
    cyl(ax, ay, zb + 1.55, zb + 1.95, 0.04, "steel", 8)
    cyl(ax, ay, zb + 1.95, zb + 2.07, 0.06, "glow", 10, 0)
    for dx in (-0.2, 0.2):
        cyl(ax + dx, ay, zb + 0.9, zb + 1.35, 0.05, "white", 8)

    return kit.finish(ID, 16000)
