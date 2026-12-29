"""H-DOM-BLD-02 Barracks, hand-built to match CON-01 / CON-02 hero / CON-03 orthographic sheets.

6 x 6 m pad, front faces -Y. Two-storey ceramic block with chamfered dark corner pillars,
dark plinth/mid/top bands and a sloped cornice; roof of three chamfered vault pods (arched
dark-framed fronts with cyan windows, grille channel on top, dark ribs between) plus a dark
equipment block on the left; central raised spine with the Dominion sign over a chamfered
arch door portal; recessed garage bay with pitched plank canopy on posts; fenced drill yard
with ceramic posts and cyan lamps front-left; buttresses, blue diagonal stripe, crates.
"""
import kit
from kit import (box, chamfer_rect, cyl, face_panel, plate, prism, profile_x, profile_y, ring, seams,
                 stripes, vault, window)

ID = "H-DOM-BLD-02"
PAD_T = 0.2  # camsolve.py pad_thickness for CON-02 hero


# Named fit parameters (herofit.fit_params tunes these against the CON-02 hero silhouette)
DEFAULTS = {"X0": -2.5, "X1": 2.5, "Y1": 2.5, "ZS": 1.12, "POD_T": 0.56, "CAN_X1": 2.58, "CAN_D": 1.15, "MAST": 0,
            "POD_Y1": 2.36, "CAP_H": 0.12, "CAP_D": 0.4}


def build(P=None):
    P = {**DEFAULTS, **(P or {})}
    kit.reset("dominion")
    G = 0.05  # pad top

    # pad: tiles, rim
    box(-3, -3, G - PAD_T, 3, 3, G, "pad", 0.02)  # thickness from camsolve (hero pad)
    for i in range(-5, 6):
        t = i * 0.5
        box(t - 0.008, -2.96, G - 0.003, t + 0.008, 2.96, G + 0.003, "padline", 0)
        box(-2.96, t - 0.008, G - 0.003, 2.96, t + 0.008, G + 0.003, "padline", 0)

    # body height: CON-03 elevations want x1.33, CON-02 hero (perspective) reads squatter; 1.12 splits toward the hero
    kit.zscale(P["ZS"], G)

    # ---------------------------------------------------------------- main block
    X0, X1, Y0, Y1 = P["X0"], P["X1"], -0.55, P["Y1"]
    MID0, MID1, TOP = 0.78, 0.94, 1.48
    box(X0, Y0, G, X1, Y1, TOP, "ceramic", 0.02)
    box(X0 - 0.04, Y0 - 0.04, G, X1 + 0.04, Y1 + 0.04, G + 0.14, "steel", 0.02)  # plinth
    box(X0 - 0.04, Y0 - 0.04, MID0, X1 + 0.04, Y1 + 0.04, MID1, "steel", 0.02)  # storey band
    box(X0 - 0.05, Y0 - 0.05, TOP - 0.06, X1 + 0.05, Y1 + 0.05, TOP + 0.04, "steel", 0.02)  # top band
    box(X0 - 0.02, Y0 - 0.02, TOP + 0.04, X1 + 0.02, Y1 + 0.02, TOP + 0.3, "ceramic", 0.04, taper=0.3)  # chamfered cornice
    for x in (-1.5, -0.5, 0.5, 1.5):
        box(x - 0.012, Y0 - 0.03, TOP + 0.04, x + 0.012, Y0 + 0.31, TOP + 0.29, "steel", 0)
    for x in (X0, X1):  # chamfered corner pillars, sloped caps
        for y in (Y0, Y1):
            prism(chamfer_rect(x - 0.26, y - 0.26, x + 0.26, y + 0.26, 0.11), G, TOP + 0.04, "steel", 0.02)
            box(x - 0.26, y - 0.26, TOP + 0.04, x + 0.26, y + 0.26, TOP + 0.26, "steel", 0.02, taper=0.12)
    # ceramic panel seams (both storeys, all walls)
    for v0, v1 in ((G + 0.14, MID0), (MID1, TOP - 0.06)):
        seams("y", 1, Y1, X0 + 0.2, X1 - 0.2, v0, v1, 0.55)
        seams("x", -1, X0, Y0 + 0.2, Y1 - 0.2, v0, v1, 0.55)
        seams("x", 1, X1, Y0 + 0.2, Y1 - 0.2, v0, v1, 0.55)
        seams("y", -1, Y0, X0 + 0.2, -1.05, v0, v1, 0.45)

    # front: pilasters flanking the spine and the garage
    for x in (-1.05, 0.6, 2.45):
        prism(chamfer_rect(x - 0.13, Y0 - 0.12, x + 0.13, Y0 + 0.05, 0.05), G, TOP + 0.08, "steel", 0.012)
    # left facade windows (two storeys, pairs) + louvre
    for z in (0.5, 1.2):
        for x in (-1.95, -1.45):
            window("y", -1, Y0, x, z, 0.3, 0.08)
    face_panel("y", -1, Y0, -2.35, 1.0, -2.15, 1.38, 0.02, "dark", 0.005)

    # central spine with sign and chamfered arch portal
    SX0, SX1, SY = -0.92, 0.47, Y0 - 0.12
    box(SX0, SY, G, SX1, Y0 + 0.02, TOP + 0.06, "ceramic", 0.02)
    sc = (SX0 + SX1) / 2
    face_panel("y", -1, SY, sc - 0.25, 1.0, sc + 0.25, 1.42, 0.025, "steel", 0.008)
    face_panel("y", -1, SY, sc - 0.22, 1.03, sc + 0.22, 1.39, 0.04, "blue", 0.006)
    plate("y", -1, SY - 0.04, [(sc - 0.14, 1.2), (sc, 1.33), (sc + 0.14, 1.2), (sc + 0.09, 1.2), (sc, 1.27), (sc - 0.09, 1.2)][::-1], 0.012, "white", 0)
    face_panel("y", -1, SY - 0.04, sc - 0.12, 1.09, sc + 0.12, 1.13, 0.012, "white", 0)
    PY = SY - 0.16  # portal front plane
    outer = [(sc - 0.42, G), (sc - 0.42, 0.62), (sc - 0.28, 0.8), (sc + 0.28, 0.8), (sc + 0.42, 0.62), (sc + 0.42, G)]
    inner = [(sc - 0.26, G), (sc - 0.26, 0.56), (sc - 0.18, 0.66), (sc + 0.18, 0.66), (sc + 0.26, 0.56), (sc + 0.26, G)]
    plate("y", -1, SY, ring(outer, inner)[::-1], 0.16, "ceramic", 0.012)
    plate("y", -1, PY, [(x, z) for x, z in ring(outer, inner)][::-1], 0.02, "steel", 0.004)  # dark rim face
    face_panel("y", -1, SY, sc - 0.26, G, sc + 0.26, 0.66, 0.01, "dark", 0)  # door recess
    for d in (-1, 1):
        face_panel("y", -1, SY, sc + d * 0.115 - 0.105, G + 0.02, sc + d * 0.115 + 0.105, 0.5, 0.03, "steel", 0.004)
    window("y", -1, SY, sc, 0.58, 0.32, 0.04)
    with kit.human():
        box(sc - 0.34, PY - 0.22, G, sc + 0.34, PY + 0.02, G + 0.035, "concrete", 0.008)  # step
        box(sc - 0.3, PY - 0.4, G, sc + 0.3, PY - 0.2, G + 0.018, "concrete", 0.006)

    # garage bay: recessed dark frame, sectional door, pitched canopy on posts
    GX0, GX1 = 0.78, 2.3
    face_panel("y", -1, Y0, GX0 - 0.06, G, GX1 + 0.06, 1.14, 0.03, "steel", 0.01)
    face_panel("y", -1, Y0, GX0, G, GX1, 1.0, 0.04, "dark", 0.004)
    for i in range(8):
        z = G + 0.04 + i * 0.105
        face_panel("y", -1, Y0, GX0 + 0.04, z, GX1 - 0.04, z + 0.088, 0.06, "panel", 0.006)
    window("y", -1, Y0 - 0.06, 1.25, 0.86, 0.26, 0.04)
    window("y", -1, Y0 - 0.06, 1.85, 0.86, 0.26, 0.04)
    with kit.human():
        stripes("z", 1, G, GX0 + 0.05, Y0 - 0.45, GX1 - 0.05, Y0 - 0.05, 11)
    CY = Y0 - P["CAN_D"]
    profile_x([(Y0, 1.32), (Y0, 1.24), (CY, 1.12), (CY, 1.2)][::-1], 0.62, P["CAN_X1"], "steel", 0.01)  # canopy deck
    profile_x([(Y0, 1.36), (Y0, 1.32), (CY, 1.2), (CY, 1.24)][::-1], 0.66, P["CAN_X1"] - 0.04, "concrete", 0.006)  # roof sheet
    for i in range(1, 7):
        x = 0.66 + i * (P["CAN_X1"] - 0.04 - 0.66) / 7
        profile_x([(Y0, 1.375), (Y0, 1.355), (CY, 1.235), (CY, 1.255)][::-1], x - 0.012, x + 0.012, "steel", 0)
    for x in (0.7, P["CAN_X1"] - 0.08):
        box(x - 0.06, CY + 0.02, G, x + 0.06, CY + 0.14, 1.13, "steel", 0.012)
        box(x - 0.08, CY, G, x + 0.08, CY + 0.16, G + 0.1, "steel", 0.01)
    plate("y", -1, Y0 - 0.02, [(GX1 + 0.02, 0.9), (GX1 + 0.02, 1.12), (GX1 - 0.3, 1.12)][::-1], 0.08, "steel", 0.006)
    plate("y", -1, Y0 - 0.02, [(GX0 - 0.02, 0.9), (GX0 + 0.3, 1.12), (GX0 - 0.02, 1.12)][::-1], 0.08, "steel", 0.006)
    with kit.human():
        # crates + blue power box at the front-right corner
        box(2.62, -1.2, G, 2.92, -0.9, G + 0.28, "ceramic", 0.02)
        box(2.64, -1.18, G + 0.28, 2.9, -0.92, G + 0.5, "ceramic", 0.02)
        box(2.62, -1.62, G, 2.9, -1.3, G + 0.3, "blue", 0.02)
        face_panel("y", -1, -1.62, 2.67, G + 0.08, 2.85, G + 0.24, 0.01, "dark", 0)

    # ---------------------------------------------------------------- roof
    R = TOP + 0.2
    # left equipment block (dark, panelled)
    profile_y(vault(-2.3, -1.44, R, R + 0.46, 0.34, 0.1), 0.03, 2.3, "steel", 0.015)
    for y in (0.4, 1.1, 1.8):
        face_panel("y", -1, 0.03, -2.2, R + 0.08, -1.54, R + 0.3, 0.01, "dark", 0.004) if y == 0.4 else None
    face_panel("x", -1, -2.32, -0.1, R + 0.05, 2.15, R + 0.3, 0.01, "dark", 0)
    # three vault pods with arched fronts
    RIB = 0.12
    pods = [(-1.3, -0.12), (0.0, 1.18), (1.3, 2.32)]
    for a, b in pods:
        cx = (a + b) / 2
        W, C, T = 0.3, 0.24, P["POD_T"]  # vertical wall, chamfer, total height
        profile_y(vault(a, b, R, R + T, W, C), -0.14, P["POD_Y1"] - 0.08, "steel", 0.02)  # dark shell (vertical sides)
        # ceramic chamfer + top skin over the shell
        profile_y([(a - 0.012, R + W - 0.02), (a + 0.04, R + W - 0.02), (a + C, R + T - 0.03), (b - C, R + T - 0.03),
                   (b - 0.04, R + W - 0.02), (b + 0.012, R + W - 0.02), (b + 0.012, R + W + 0.01), (b - C + 0.01, R + T + 0.012),
                   (a + C - 0.01, R + T + 0.012), (a - 0.012, R + W + 0.01)], -0.1, P["POD_Y1"] - P["CAP_D"] + 0.02, "ceramic", 0.01)
        # arched front: thick ceramic frame, dark inner panel, cyan window
        o_ = vault(a - 0.03, b + 0.03, R, R + T + 0.03, W, C + 0.02)
        i_ = vault(a + 0.11, b - 0.11, R + 0.06, R + T - 0.1, W - 0.06, C - 0.06)
        U = lambda v: [v[0], v[5], v[4], v[3], v[2], v[1]]
        plate("y", -1, -0.14, ring(U(o_), U(i_)), 0.08, "ceramic", 0.015)
        plate("y", -1, -0.14, i_, 0.02, "steel", 0.006)
        window("y", -1, -0.16, cx, R + 0.27, 0.46, 0.07)
        # rear cap: chunky dark end block rising above the skin, stepped chamfered top (hero)
        PY1, CH, CD = P["POD_Y1"], P["CAP_H"], P["CAP_D"]
        profile_y(vault(a - 0.05, b + 0.05, R, R + T + CH, W + 0.04, C + 0.06), PY1 - CD, PY1, "steel", 0.02)
        profile_y(vault(a + 0.04, b - 0.04, R + T + CH - 0.02, R + T + CH + 0.06, 0.03, 0.05), PY1 - CD + 0.06, PY1 - 0.06, "steel", 0.012)
        # top grille channel
        gy1 = P["POD_Y1"] - P["CAP_D"] - 0.04
        box(cx - 0.15, 0.0, R + T - 0.02, cx + 0.15, gy1, R + T + 0.02, "dark", 0.008)
        for k in range(8):
            y = 0.06 + k * (gy1 - 0.18) / 7
            box(cx - 0.135, y, R + T - 0.01, cx + 0.135, y + 0.12, R + T + 0.025, "steel", 0)
        # ceramic panel seams across the skin
        for y in (0.45, 1.15, 1.85):
            profile_y(vault(a - 0.02, b + 0.02, R + W - 0.03, R + T + 0.02, 0.01, C), y - 0.012, y + 0.012, "steel", 0)
    for a, b in ((-1.42, -1.3), (-0.12, 0.0), (1.18, 1.3)):  # ribs between pods, blue accent at the front
        profile_y(vault(a - 0.02, b + 0.02, R, R + 0.46, 0.4, 0.03), -0.22, 2.36, "steel", 0.01)
        face_panel("y", -1, -0.22, a, R + 0.1, b, R + 0.38, 0.012, "blue", 0)
    if P["MAST"]:  # not in the CON-02 hero; brief asks for "communications fixtures"
        cyl(2.38, 2.38, TOP + 0.3, TOP + 1.25, 0.022, "steel", 8)
        cyl(2.38, 2.38, TOP + 0.85, TOP + 0.88, 0.1, "steel", 12, 0)
        box(2.34, 2.34, TOP + 1.25, 2.42, 2.42, TOP + 1.31, "glow", 0.01)

    # ---------------------------------------------------------------- side details
    # left: two sloped buttresses, blue diagonal stripe, vent box
    for y in (-0.15, 1.55):
        profile_x([(y, G), (y + 0.5, G), (y + 0.5, 0.55), (y + 0.35, 0.68), (y, 0.68)][::-1], X0 - 0.28, X0 + 0.01, "ceramic", 0.02)
        profile_x([(y + 0.5, 0.55), (y + 0.35, 0.68), (y + 0.37, 0.7), (y + 0.52, 0.57)][::-1], X0 - 0.28, X0 + 0.01, "steel", 0)
    plate("x", -1, X0, [(0.55, G + 0.14), (0.8, G + 0.14), (1.3, MID0), (1.05, MID0)][::-1], 0.012, "blue", 0)
    plate("x", -1, X0, [(0.9, G + 0.14), (1.0, G + 0.14), (1.5, MID0), (1.4, MID0)][::-1], 0.012, "blue", 0)
    box(X0 - 0.22, 2.0, G, X0 + 0.01, 2.35, 0.42, "steel", 0.015)
    for z in (0.17, 0.25, 0.33):
        face_panel("x", -1, X0 - 0.22, 2.04, z, 2.31, z + 0.035, 0.012, "dark", 0)
    for y in (0.2, 0.75, 1.75):
        window("x", -1, X0, y, 1.2, 0.3, 0.08)
    window("x", -1, X0, 1.1, 0.5, 0.3, 0.08)
    face_panel("x", -1, X0, 1.3, 1.0, 1.55, 1.38, 0.02, "dark", 0.005)
    # right side: windows + blue stripe + small service door
    for y in (0.2, 0.75, 1.75):
        window("x", 1, X1, y, 1.2, 0.3, 0.08)
    plate("x", 1, X1, [(1.05, G + 0.14), (1.3, G + 0.14), (0.8, MID0), (0.55, MID0)], 0.012, "blue", 0)
    face_panel("x", 1, X1, 1.7, G, 2.05, 0.62, 0.025, "steel", 0.006)
    face_panel("x", 1, X1, 1.74, G, 2.01, 0.58, 0.035, "dark", 0.004)
    # back: two window rows
    for x in (-1.85, -1.25, -0.4, 0.2, 1.05, 1.65):
        window("y", 1, Y1, x, 1.2, 0.3, 0.08)
        window("y", 1, Y1, x, 0.5, 0.3, 0.08)

    kit.zscale(1.0)
    # ---------------------------------------------------------------- drill yard
    YX0, YX1, YY0, YY1 = -2.55, -0.62, -2.55, -0.62
    box(YX0, YY0, G, YX1, YY1, G + 0.012, "concrete", 0.004)
    for x0, y0, x1, y1 in ((-2.3, -2.3, -0.9, -2.27), (-2.3, -1.4, -0.9, -1.37), (-2.3, -2.3, -2.27, -1.37), (-0.93, -2.3, -0.9, -1.37), (-1.62, -2.3, -1.59, -1.37)):
        box(x0, y0, G + 0.008, x1, y1, G + 0.018, "white", 0)
    posts = [(YX0, YY1), (YX0, YY0), (YX1, YY0), (YX1, -1.05)]
    for x, y in posts:
        box(x - 0.08, y - 0.08, G, x + 0.08, y + 0.08, 0.42, "ceramic", 0.015)
        box(x - 0.07, y - 0.07, 0.42, x + 0.07, y + 0.07, 0.47, "steel", 0.008)
        box(x - 0.05, y - 0.05, 0.47, x + 0.05, y + 0.05, 0.55, "glow", 0.01)
    def fence(p, q):
        (x0, y0), (x1, y1) = p, q
        L = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
        ux, uy = (x1 - x0) / L, (y1 - y0) / L
        a, b = 0.08, L - 0.08
        for z0, z1 in ((0.15, 0.2), (0.32, 0.38)):
            box(min(x0 + ux * a, x0 + ux * b) - 0.03 * abs(uy), min(y0 + uy * a, y0 + uy * b) - 0.03 * abs(ux), z0,
                max(x0 + ux * a, x0 + ux * b) + 0.03 * abs(uy), max(y0 + uy * a, y0 + uy * b) + 0.03 * abs(ux), z1, "panel", 0.008)
        n = max(2, round(L / 0.4))
        for i in range(1, n):
            t = a + (b - a) * i / n
            x, y = x0 + ux * t, y0 + uy * t
            box(x - 0.028, y - 0.028, G, x + 0.028, y + 0.028, 0.38, "panel", 0.006)
    fence(posts[0], posts[1]); fence(posts[1], posts[2]); fence(posts[2], posts[3])
    # bench against the facade
    box(-2.0, Y0 - 0.32, 0.18, -1.35, Y0 - 0.12, 0.22, "yellow", 0.008)
    for x in (-1.95, -1.4):
        box(x - 0.03, Y0 - 0.3, G, x + 0.03, Y0 - 0.14, 0.18, "steel", 0.004)
    box(-2.42, Y0 - 0.28, G, -2.18, Y0 - 0.05, 0.3, "steel", 0.012)  # utility box
    face_panel("y", -1, Y0 - 0.28, -2.38, 0.1, -2.22, 0.26, 0.01, "dark", 0)

    return kit.finish(ID, 12000)  # mass fitted to CON-03 elevations (blueprint.py), not the perspective hero
