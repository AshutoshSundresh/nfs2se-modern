"""Build the Bugatti EB110 SS's body. Positions: x from the middle, y from the ground, z from the middle (front positive), 256/m."""
import numpy as np
import model as M

FRONT, REAR, TYRE_F, TYRE_R = 309, -344, 166, 166

# bonnet: columns from the middle outwards, rows from the nose back
H = [[(0, 111, 524), (50, 110.5, 521), (125, 110, 510), (168, 113, 497)],
     [(0, 137, 462), (50, 136.5, 461), (125, 134.5, 457), (166, 134, 441)],
     [(0, 163, 388), (50, 162, 388), (125, 158, 386), (166, 148, 400)],
     [(0, 190, 306), (50, 189.6, 298), (125, 189, 286), (180, 188, 252)]]
N2 = [(0, 94, 546), (50, 93.5, 542), (125, 92, 531), (172, 92, 510)]        # the nose rolls down to the bumper
N3 = [(0, 77, 555), (15, 77, 555), (105, 77, 544), (174, 76, 517)]
F1, F2, F3, F4 = (186, 114, 474), (203, 131, 437), (218, 147, 402), (226, 171, 305)     # top edge of the wing
CM = (173, 168, 326)
# the channel behind the indicator: its outer rim, and its floor
Q1, Q2, Q3 = (183, 133, 441), (189, 151, 400), (194, 171, 326)
M1, M2 = (170, 137, 400), (185, 137, 400)
LIP = [(0, 46, 556), (15, 46, 556), (111, 46, 543), (174, 46, 517)]
# side: bottom, crease, shoulder, from the front wheel back
SIDE = [((220, 34, 408), (221, 104, 406), F3), ((224, 32, 311), (227, 104, 311), F4),
        ((225, 30, 214), (228, 102, 214), (227, 178, 214)), ((231, 29, 32), (234, 100, 32), (231, 187, 32)),
        ((237, 29, -150), (239, 100, -150), (237, 200, -150)), ((243, 29, -262), (247, 102, -262), (242, 207, -262)),
        ((245, 35, -351), (249, 106, -351), (242, 211, -351)), ((238, 45, -440), (243, 110, -440), (230, 206, -440)),
        ((233, 50, -458), (229, 138, -504), (224, 205, -482)), ((219, 50, -473), (214, 138, -528), (212, 203.5, -503))]
S = [r[2] for r in SIDE]
K = [H[3][3], (185, 203.7, 32), (188, 212, -85), (180, 219, -150), (168, 227, -262), (152, 228, -365)]     # foot of the cabin
ROOF = [[(0, 271, 76), (104, 267, 74), (121, 262, 73)], [(0, 281, 10), (106, 273, 10), (122, 268, 10)],
        [(0, 284, -82), (110, 276, -82), (125, 270, -82)], [(0, 270, -180), (108, 267, -180), (123, 262, -180)]]
A1, A2 = (123, 243, -277), (123, 225, -375)
G0, G1 = (0, 224, -388), (108, 224, -385)
D = [[(0, 218, -440), (109, 218, -440), (176, 217, -440)], [(0, 216, -500), (110, 215.5, -499), (172, 214, -497)]]
LEDGE = [(0, 204, -517), (110, 203.5, -516), (172, 203, -514)]
# the tail, top to bottom: it curves round from halfway along the lights
E1 = [(0, 205, -533), (110, 204.5, -532), (153, 204.2, -528), (196, 204, -517)]            # top of the tail
TU = [(0, 144, -547), (110, 144, -546), (153, 144, -542), (196, 144, -531)]                 # its foot, and the bumper under it
T = [(0, 138, -560), (110, 138, -558), (153, 138, -554), (196, 138, -543), SIDE[9][1]]
V = [(0, 50, -503), (110, 50, -501), (153, 50, -498), (196, 50, -487), SIDE[9][0]]


# The game leaves out whole parts by the direction they are seen from: 3 (nose) from behind, 4 (tail) from the front, 5 and
# 6 (sides) from the other side, 2 (underside) from above. This body curves too far round for that, so the finished nose,
# tail and sides go in parts that always show.
ALWAYS_SHOWN = {3: 8, 4: 10, 5: 7}

# The model has the wing (part 9) raised by this much. mods/roster lowers it into the outlet, flush, at low speed.
RISE = 38


def build(base):
    """parts of the finished car, and for each texture the corners of its right-hand face in measured positions"""
    header, parts = M.read(base)
    for i in range(12):
        parts[i][1].clear(), parts[i][2].clear()
    head = parts[1][0]
    faces, count = {}, {}

    def face(part, corners, name=None, flags=0, out=None):
        p = np.array(corners, float)
        n = np.cross(p[1] - p[0], p[-1] - p[0])
        mid = p.mean(0)
        out = mid - (0, 110, np.clip(mid[2], -380, 380)) if out is None else np.array(out, float)
        if n @ out > 0:                                   # inward, so the flags below are the opposite of the other cars'
            p = p[[1, 0, 3, 2]] if len(p) == 4 else p[[1, 0, 2]]
        if name is None:
            name = f"{'abcdefghijk'[part]}{count.setdefault(part, 0):03}"
            count[part] += 1
        faces.setdefault(name, p)
        v, f = parts[part][1], parts[part][2]
        for sgn in (1, -1):
            first = len(v)
            v += [[x * sgn, y - 145, z - 10] for x, y, z in p]
            f.append(((M.QUAD if len(p) == 4 else M.TRIANGLE) | flags | (M.MIRRORED if sgn > 0 else 0),
                      tuple(first + min(i, len(p) - 1) for i in range(4)), name))
        return name

    # nose and bonnet
    for i in range(3):
        for r in range(3):
            near, far = H[r][i:i + 2], H[r + 1][i:i + 2]
            if r == 2:                                  # a panel of its own for the top edge of the headlights
                row = [tuple(np.array(p) * .75 + np.array(q) * .25) for p, q in zip(near, far)]
                face(0, (near[0], near[1], row[1], row[0]))
                near = row
            face(0, (near[0], near[1], far[1], far[0]))
        face(3, (N2[i], N2[i + 1], H[0][i + 1], H[0][i]))
        face(3, (N3[i], N3[i + 1], N2[i + 1], N2[i]), "body", out=(0, 0, 1))

    def bumper(x, y):
        t = (y - 46) / 31
        return (x, y, np.interp(x, [p[0] for p in LIP], [p[2] for p in LIP]) * (1 - t)
                + np.interp(x, [p[0] for p in N3], [p[2] for p in N3]) * t)

    def edge(x):
        return x, np.interp(x, [p[0] for p in N3], [p[1] for p in N3]), bumper(x, 77)[2]
    front = (0, 0, 1)
    # the openings' outer ends slant, so each is slightly wider than the one above
    for a, b, top_a, top_b in ((15, 111, 15, 105), (111, 174, 105, 174)):
        if a == 15:
            face(3, (bumper(a, 73), bumper(106, 73), edge(top_b), edge(a)), "body", out=front)
            face(3, (bumper(a, 46), bumper(b, 46), bumper(b, 49), bumper(a, 49)), "body", out=front)
        else:
            face(3, (bumper(a, 46), bumper(b, 46), N3[3] if b == 174 else edge(top_b), edge(top_a)), out=front)
    # the horseshoe stands proud of the nose and rises above the bars
    shoe = [(16, 46, 560), (16, 79, 560), (10, 87, 557), (0, 89, 556)]
    face(3, ((0, 46, 560), shoe[0], shoe[1], (0, 79, 560)), out=front)
    face(3, ((0, 79, 560), shoe[1], shoe[2], shoe[3]), out=front)
    for (a, b), out in zip(zip(shoe, shoe[1:]), ((1, 0, 0), (1, 1, 0), (0, 1, 0))):
        face(3, (a, b, (b[0], b[1], b[2] - 10), (a[0], a[1], a[2] - 8)), "body", out=out)
    # the grille is set in behind the bumper
    q = [bumper(x, y) for x, y in ((15, 49), (111, 49), (106, 73), (15, 73))]
    s = [(x, y, z - 16) for x, y, z in q]
    face(3, s, "gril", out=front)
    for i, j, up in ((3, 2, (0, -1, 0)), (1, 2, (-1, 0, 0)), (0, 3, (1, 0, 0)), (0, 1, (0, 1, 0))):
        face(3, (q[i], q[j], s[j], s[i]), "dark", out=up)
    # splitter
    out_ = [(0, 35, 565), (15, 35, 565), (113, 35, 552), (179, 35, 524)]
    for i in range(3):                                  # a long opening between the bumper and the splitter
        (xa, ya, za), (xb, yb, zb) = LIP[i], LIP[i + 1]
        inset = (12, 12) if i < 2 else (0, 0)
        xa, xb = 113 if i == 2 else xa, 113 if i == 1 else xb
        face(3, ((xa, 35, za - inset[0]), (xb, 35, zb - inset[1]), LIP[i + 1], LIP[i]), "blac" if i < 2 else "body", out=front)
        face(3, (out_[i], out_[i + 1], (xb, 35, zb - 12), (xa, 35, za - 12)), "body", out=(0, 1, 0))
    face(3, ((113, 35, 529), (113, 35, 547), (111, 47, 543)), "blac", M.BOTH_SIDES, (-1, 0, 0))
    for a, b in zip(out_, out_[1:]):
        face(3, ((a[0], 31, a[2] - 3), (b[0], 31, b[2] - 3), b, a), "body", out=front)
    face(3, ((174, 35, 505), (179, 35, 524), (224, 35, 412), (219, 35, 408)), "body", out=(0, 1, 0))
    face(5, (LIP[3], (174, 35, 517), SIDE[0][0]), "body", out=(1, 0, 0))
    face(3, ((179, 31, 521), (224, 31, 412), (224, 35, 412), (179, 35, 524)), "body", out=(1, 0, 0))
    arch = (220.6, 75, 407)
    face(5, (LIP[3], SIDE[0][0], arch, N3[3]))
    face(5, (N3[3], arch, SIDE[0][1], N2[3]))
    face(5, (N2[3], SIDE[0][1], F2))
    face(5, (SIDE[0][1], F3, F2))
    face(5, (N2[3], F2, F1), "body")
    face(0, (N2[3], F1, H[0][3]), "body")
    face(0, (H[0][3], F1, Q1, H[1][3]))
    face(0, (F1, F2, Q1))
    face(0, (Q1, F2, F3, Q2))
    face(0, (Q2, F3, F4, Q3))
    face(0, (CM, Q3, F4))
    up = (0, 1, 0)
    face(0, (H[1][3], Q1, M2, M1), out=up)
    face(0, (M1, M2, Q3, CM), out=up)
    face(0, (H[1][3], M1, H[2][3]), "shad", out=(1, 0, 0))
    face(0, (M1, CM, H[2][3]), "shad", out=(1, 0, 0))
    face(0, (Q1, Q2, M2), "shad", out=(-1, 0, 0))
    face(0, (M2, Q2, Q3), "shad", out=(-1, 0, 0))
    face(0, (CM, F4, S[2], K[0]))
    # sides
    for a, b in zip(SIDE, SIDE[1:]):
        face(5, (a[0], b[0], b[1], a[1]))
        face(5, (a[1], b[1], b[2], a[2]))
    # belt, cabin and roof
    face(1, (K[0], S[2], S[3], K[1]))
    face(1, (K[1], S[3], S[4], K[2]))
    face(1, (K[2], S[4], K[3]), "body")
    face(1, (K[3], S[4], S[5], K[4]))
    face(1, (K[4], S[5], S[6], K[5]))
    face(1, (K[2], K[3], ROOF[3][2], ROOF[2][2]))
    face(1, (K[3], K[4], A1, ROOF[3][2]))
    face(1, (K[4], K[5], A2, A1))
    face(1, (ROOF[3][1], ROOF[3][2], A2, G1))
    for a, b in zip(ROOF, ROOF[1:]):
        for i in range(2):
            face(1, (a[i], a[i + 1], b[i + 1], b[i]))
    face(1, (H[3][0], H[3][2], ROOF[0][1], ROOF[0][0]), "gl00")
    face(1, (H[3][2], H[3][3], ROOF[0][2], ROOF[0][1]), "gl01")
    face(1, (K[0], K[1], ROOF[1][2], ROOF[0][2]), "gl02")
    face(1, (K[1], K[2], ROOF[2][2], ROOF[1][2]), "gl03")
    face(1, (ROOF[3][0], ROOF[3][1], G1, G0), "gl04")
    # deck and tail
    face(1, (G0, G1, D[0][1], D[0][0]))
    face(1, (G1, K[5], D[0][2], D[0][1]))
    face(1, (G1, A2, K[5]), "shad")
    face(1, (K[5], S[6], S[7], D[0][2]))
    for i in range(2):
        face(1, (D[0][i], D[0][i + 1], D[1][i + 1], D[1][i]))
        face(4, (LEDGE[i], LEDGE[i + 1], D[1][i + 1], D[1][i]), "blac", out=(0, 0, -1))    # the outlet under the wing
    face(4, (E1[0], E1[1], LEDGE[1], LEDGE[0]), "body")
    face(4, (E1[1], E1[2], LEDGE[2], LEDGE[1]), "body")
    face(4, (E1[2], E1[3], LEDGE[2]), "body")
    face(4, (LEDGE[2], E1[3], D[1][2]), "body", out=(0, 1, 0))
    face(1, (D[0][2], S[7], S[8], D[1][2]))
    face(1, (D[1][2], S[8], S[9], E1[3]))
    back = (0, 0, -1)
    face(4, (TU[0], TU[1], E1[1], E1[0]), out=back)
    face(11, (TU[1], TU[2], E1[2], E1[1]), "l000", M.LAMP, back)
    face(11, (TU[2], TU[3], E1[3], E1[2]), "l001", M.LAMP, back)
    face(4, (T[3], T[4], S[9], E1[3]), out=back)
    face(4, (T[3], TU[3], E1[3]), "body", out=(1, 0, -.3))
    face(4, (T[0], T[1], TU[1], TU[0]), "body", out=(0, 1, 0))
    face(4, (T[1], T[2], TU[2], TU[1]), "body", out=(0, 1, 0))
    face(4, (T[2], T[3], TU[3], TU[2]), "body", out=(0, 1, 0))
    for i in (1, 2, 3):
        face(4, (V[i], V[i + 1], T[i + 1], T[i]), out=back)
    # exhausts: a pocket in the black panel, with an oval pipe just inside it
    def panel(x, y, inset=0):
        u, w = x / 110, (y - 50) / 88
        return x, y, (V[0][2] * (1 - u) + V[1][2] * u) * (1 - w) + (T[0][2] * (1 - u) + T[1][2] * u) * w + inset

    x0, x1, y0, y1 = 52, 92, 57, 87
    for xa, xb, ya, yb in ((0, x0, 50, 138), (x1, 110, 50, 138), (x0, x1, y1, 138), (x0, x1, 50, y0)):
        face(4, (panel(xa, ya), panel(xb, ya), panel(xb, yb), panel(xa, yb)), out=back)
    rim = [panel(x0, y0), panel(x1, y0), panel(x1, y1), panel(x0, y1)]
    deep = [(x, y, -494) for x, y, _ in rim]
    face(4, deep, "blac", out=back)
    for a, b, out in ((0, 1, (0, 1, 0)), (1, 2, (-1, 0, 0)), (2, 3, (0, -1, 0)), (3, 0, (1, 0, 0))):
        face(4, (rim[a], rim[b], deep[b], deep[a]), "dark", out=out)
    face(4, (panel(58, 62, 3), panel(86, 62, 3), panel(86, 82, 3), panel(58, 82, 3)), "exha", out=back)
    # underside
    down = (0, -1, 0)
    for c in ((LIP[0], LIP[3], SIDE[0][0], (0, 34, 408)), ((0, 34, 408), SIDE[0][0], SIDE[2][0], (0, 30, 214)),
              ((0, 30, 214), SIDE[2][0], SIDE[5][0], (0, 29, -262)), ((0, 29, -262), SIDE[5][0], SIDE[7][0], (0, 45, -440)),
              ((0, 45, -440), SIDE[7][0], SIDE[8][0], (0, 48, -474)), ((0, 48, -474), SIDE[8][0], V[4], V[0])):
        face(2, c, "blac", out=down)
    # wing: a blade the shape of the outlet's opening, on two posts
    a, b = [[(x, y + RISE, z) for x, y, z in row] for row in (
        [(0, 216, -501), (110, 215.5, -500), (171, 214, -498)], [(0, 206, -531), (110, 205.5, -530), (171, 205.5, -524)])]
    c, d = [[(x, y - 2.5, z) for x, y, z in row] for row in (a, b)]
    up = (0, 1, 0)
    for i in range(2):
        face(9, (a[i], a[i + 1], b[i + 1], b[i]), "wing", out=up)
        face(9, (c[i], c[i + 1], d[i + 1], d[i]), "dark", out=down)
        face(9, (d[i], d[i + 1], b[i + 1], b[i]), "dark", out=back)
        face(9, (c[i], c[i + 1], a[i + 1], a[i]), "dark", out=(0, 0, 1))
    face(9, (a[2], b[2], d[2], c[2]), "dark", out=(1, 0, 0))
    (y0, z0), (y1, z1) = (211 + RISE, -508), (206 + RISE, -523)
    for x in (134, 139):
        face(9, ((x, 200, z0), (x, 200, z1), (x, y1, z1), (x, y0, z0)), "body", out=(x - 136, 0, 0))
    for y, z, out in ((y0, z0, (0, 0, 1)), (y1, z1, back)):
        face(9, ((134, 200, z), (139, 200, z), (139, y, z), (134, y, z)), "body", out=out)
    # mirrors
    b0, b1, b2, b3 = (206, 212, 104), (242, 210, 102), (242, 233, 102), (206, 236, 104)
    f0, f1, f2, f3 = (210, 215, 136), (234, 214, 130), (234, 230, 130), (210, 233, 136)
    for q, nm in (((b0, b1, b2, b3), "mirr"), ((f0, f1, f2, f3), "body"), ((f3, f2, b2, b3), "body"),
                  ((f1, b1, b2, f2), "body"), ((b0, b1, f1, f0), "body"), ((b0, f0, f3, b3), "body")):
        face(7, q, nm, out=np.mean(q, 0) - (223, 223, 118))
    face(7, ((205, 194, 152), (205, 195, 136), (214, 217, 124), (214, 220, 134)), "body", M.BOTH_SIDES, (1, 0, 0))

    for part, to in ALWAYS_SHOWN.items():
        (_, v, f), (_, points, added) = parts[part], parts[to]
        added += [(flags, tuple(len(points) + i for i in ids), name) for flags, ids, name in f]
        points += v
        v.clear(), f.clear()
    for i in range(12):
        parts[i][0][:] = list(head)
        parts[i][0][:3] = [0, int(143.4 * 256), 0]
        M.share_points(parts[i])
    # wheels: 245/40ZR18 and 325/30ZR18
    for i, axle, size, face_x, width in ((12, FRONT, TYRE_F, 229, 62), (16, REAR, TYRE_R, 250, 82)):
        for k, (h, v, _) in enumerate(parts[i:i + 4]):
            a = np.array(v)
            ref = np.array(parts[i + (k & 2)][1]) if k & 1 else a
            sgn = 1 if k < 2 else -1
            a[:, 1] = (a[:, 1] - a[:, 1].min()) / np.ptp(a[:, 1]) * size
            a[:, 2] = ((a[:, 2] - a[:, 2].min()) / np.ptp(a[:, 2]) - .5) * size
            ax = np.abs(a[:, 0] + h[0] / 256)
            t = np.zeros(len(a)) if not k & 1 else (ax.max() - ax) / np.ptp(ax)
            a[:, 0] = sgn * (face_x - t * width) + (sgn if not k & 1 else 0)
            v[:] = a.tolist()
            h[0], h[1], h[2] = 0, 0, (axle - 10) * 256
    return header, parts, faces
