"""Reshape the car pack's Vector M12 to the real car's proportions and add the parts it lacks.

The game's cars are 256 units to the metre. A .geo file has 32 parts; each has points (x right, y up, z forward) and
faces of three or four points. A face shows the whole of one texture: point 0 is its bottom left corner, then
bottom right, top right, top left.

The game resizes every texture to a square: its width rounded down to 2, 4, 8, 16 or 32, whatever its height. A
face that can be seen from both sides still needs its points anticlockwise from outside, or it is lit from below.

In high car detail the game leaves out the reflections of any part with more than 125 points or 65 faces, and all
cars share room for 5000 points. share_points() keeps the count down.
"""
import struct

import numpy as np
from PIL import Image

HEADER, PART = 0x8C, 0x34
TRIANGLE, QUAD, MIRRORED, BOTH_SIDES = 1, 2, 4, 16

# The right side of the car: where the pack has a point, and where it belongs. New positions are measured from the
# middle of the car (z) and the ground (y).
MOVES = {
    # nose, from the tip back to the windscreen
    (0, -22, 557): (0, 121, 612), (118, -27, 550): (118, 120, 604), (176, -27, 534): (178, 121, 566),
    (0, 1, 509): (0, 149, 548), (154, -7, 508): (118, 145, 548), (191, -11, 495): (207, 140, 500),
    (0, -105, 542): (0, 45, 602), (103, -107, 541): (110, 45, 592), (169, -106, 525): (172, 45, 558),
    (188, -107, 496): (207, 45, 500), (228, -105, 548): (195, 40, 540), (228, -105, 552): (195, 40, 540),
    (0, -105, 556): (0, 42, 590), (0, 26, 429): (0, 182, 440.5), (169, 26, 418): (164, 178, 444),
    (0, 44, 356): (0, 198, 373), (168, 56, 324): (168, 202, 322), (205, 55, 324): (206, 194, 322),
    # front wheel arch
    (228, -106, 399): (226, 45, 452), (220, 12, 406): (229, 148, 452), (210, 24, 412): (214, 156, 452),
    (228, -109, 312): (236, 45, 360), (235, 42, 314): (250, 166, 362), (231, 52, 318): (222, 182, 362),
    (237, -114, 213): (244, 33, 252),
    # door, windows and roof
    (238, -115, 85): (244, 33, 100), (240, -114, -112): (248, 33, -105), (229, 54, 188): (247, 192, 205),
    (229, 56, 85): (249, 198, 100), (229, 52, -112): (252, 200, -95), (220, 67, 218): (214, 212, 255),
    (226, 69, 85): (243, 208, 105), (220, 72, -111): (243, 214, -92), (154, 129, 88): (150, 254, 155),
    (0, 125, 88): (0, 266, 165), (154, 130, -112): (172, 263, -98), (0, 134, -108): (0, 285, -100),
    # engine cover and the ridges beside it
    (0, 82, -100): (0, 222, -92), (139, 91, -108): (156, 224, -98), (156, 98, -235): (205, 246, -270),
    (0, 80, -259): (0, 228, -285), (140, 73, -261): (150, 226, -285), (196, 72, -257): (240, 222, -300),
    (220, 50, -270): (254, 197, -285),
    # rear wheel arch and tail
    (246, -111, -254): (254, 38, -278), (233, -109, -357): (245, 42, -392), (240, 47, -359): (258, 192, -392),
    (224, -89, -546): (241, 52, -588), (122, -87, -551): (122, 58, -590), (0, -89, -556): (0, 57, -590),
    (234, -89, -551): (236, 52, -588), (229, 6, -571): (250, 148, -612), (122, 6, -572): (122, 150, -612),
    (0, 5, -577): (0, 150, -612), (226, 56, -567): (249, 205, -604), (121, 58, -571): (122, 209, -604),
    (0, 58, -575): (0, 210, -604),
    # wing
    (209, 97, -569): (243, 243, -604), (210, 100, -469): (245, 236, -466),
}
WING = (((245, 236, -466), (243, 243, -604)), ((224, 265, -486), (222, 269, -604)), ((186, 284, -500), (184, 285, -604)),
        ((0, 288, -505), (0, 289, -604)))
FRONT_AXLE, REAR_AXLE = 335, -367       # 702 units apart: the real 2.743 m wheelbase
FRONT_TYRE, REAR_TYRE = 165, 167        # diameters: 235/40ZR18 and 325/30ZR18


def place(p):
    """Measured position to the .geo's own axes. The positions were read off a model with its axles at 351 and -384."""
    z = np.interp(p[2], (-612, -384, 351, 612), (-612, REAR_AXLE, FRONT_AXLE, 612))
    return p[0], p[1] - 145, z - 10


def read(data):
    parts, at = [], HEADER
    for _ in range(32):
        points, faces = struct.unpack_from("<II", data, at)
        head, at = list(struct.unpack_from("<11i", data, at + 8)), at + PART
        v = np.frombuffer(data, "<i2", points * 3, at).reshape(-1, 3).astype(float).tolist()
        at += (points + points % 2) * 6
        f = [(data[at + i * 12], tuple(data[at + i * 12 + 4:at + i * 12 + 8]), data[at + i * 12 + 8:at + i * 12 + 12].decode())
             for i in range(faces)]
        parts.append((head, v, f))
        at += faces * 12
    return data[:HEADER], parts


def write(header, parts):
    out = bytearray(header)
    for head, v, f in parts:
        out += struct.pack("<II11i", len(v), len(f), *head)
        out += np.round(np.array(v + [[0, 0, 0]] * (len(v) % 2)).reshape(-1, 3)).astype("<i2").tobytes()
        for flags, points, name in f:
            out += bytes((flags, 0, 0, 0, *points)) + name.encode()
    return bytes(out)


def add(part, corners, name, flags=0):
    """Add a face on the right side and its mirror image. Corners are in the .geo's axes."""
    _, v, f = part
    for side in (1, -1):
        first = len(v)
        v += [[x * side, y, z] for x, y, z in corners]
        shape = QUAD if len(corners) == 4 else TRIANGLE
        points = [first + min(i, len(corners) - 1) for i in range(4)]
        f.append((shape | flags | (MIRRORED if side < 0 else 0), tuple(points), name))


def share_points(part):
    """Use one point where several faces meet, and drop unused points."""
    _, v, f = part
    kept = {}
    f[:] = [(flags, tuple(kept.setdefault(tuple(np.round(v[i])), len(kept)) for i in points), name)
            for flags, points, name in f]
    v[:] = [list(p) for p in kept]


def side(part, name):
    """Corners of a texture's right-hand face, which is removed together with its mirror image."""
    _, v, f = part
    face = next(x for x in f if x[2] == name and not x[0] & MIRRORED)
    f[:] = [x for x in f if x[2] != name]
    return [v[i] for i in face[1]]


def middle(a, b, at, axis=2):
    """The point of the line a-b that has the given z (or x)."""
    t = (at - a[axis]) / (b[axis] - a[axis])
    return [a[i] + (b[i] - a[i]) * t for i in range(3)]


def move(parts):
    old = np.array(list(MOVES), float)
    new = np.array([place(p) for p in MOVES.values()])
    for _, v, _ in parts[:12]:
        for p in v:
            d = np.abs(old - (abs(p[0]), p[1], p[2])).max(1)
            if d.min() <= 5:                    # the pack's two sides differ by a few units
                x, y, z = new[d.argmin()]
                p[:] = [-x if p[0] < 0 else x, y, z]
    for i, axle, size, outwards in ((12, FRONT_AXLE, FRONT_TYRE, 1.06), (16, REAR_AXLE, REAR_TYRE, 1.07)):
        disc = np.array(parts[i][1])
        low, z = disc[:, 1].min(), (disc[:, 2].min() + disc[:, 2].max()) / 2
        scale = size / np.ptp(disc[:, 1])
        for head, v, _ in parts[i:i + 4]:
            a = np.array(v)
            a[:, 0] *= outwards
            a[:, 1] = (a[:, 1] - low) * scale + low
            a[:, 2] = (a[:, 2] - z) * scale
            v[:] = a.tolist()
            head[0] = round(head[0] * outwards)
            head[2] = (axle - 10) * 256
    for _, v, _ in parts[21:26]:                # distant models, not used for this car
        v[:] = (np.array(v).reshape(-1, 3) * (1.05, 1.04, 1.08)).tolist()


def rebuild(parts):
    """Add faces. The names of the new textures are listed in textures()."""
    # nose: an edge that overhangs an air intake and a lip
    recess = [place(p) for p in ((0, 84, 582), (113, 84, 573), (174, 84, 550))]
    bumper = parts[3]
    b, a0, a1, t = side(bumper, "d010")         # bottom inner, bottom outer, top outer, top inner
    c, _, _, ct = side(bumper, "d013")
    add(bumper, (recess[1], recess[2], a1, t), "d020")
    add(bumper, (b, a0, recess[2], recess[1]), "d021")
    add(bumper, (recess[0], recess[1], t, ct), "d022")
    add(bumper, (c, b, recess[1], recess[0]), "d023")
    fender = parts[1]
    for part in parts[5:7]:
        part[2][:] = [x for x in part[2] if x[2] != "f000"]
    p, q = place((207, 45, 500)), place((207, 140, 500))
    mid = [p[i] + (q[i] - p[i]) * .45 for i in range(3)]
    add(fender, (recess[2], mid, q, a1), "b032")
    add(fender, (a0, p, mid, recess[2]), "b033")

    # Roof and glass, with extra rows of points so that they are curved. Where a new point falls on the edge of a face
    # that is not split, it is at a whole number of units on that edge, or a crack would show.
    main = parts[1]
    base = place((104, 200, 358))
    front, top, back = place((100, 262, 162)), place((110, 282, 10)), place((110, 280, -99))
    ridge, edge = place((0, 289, 10)), place((171, 268, 10))
    f0, f1, r1, r0 = side(main, "b030")
    for corners in ((f0, front, top, ridge), (front, f1, edge, top), (ridge, top, back, r0), (top, edge, r1, back)):
        add(main, corners, "b031")
    b0, b1, _, _ = side(main, "b022")
    add(main, (b0, base, front, f0), "b025")
    add(main, (base, b1, f1, front), "b026")
    n0, n1, _, _ = side(main, "b008")
    line = middle(n0, n1, 82, 0)
    add(main, (n0, line, base, b0), "b027")
    add(main, (line, n1, b1, base), "b028")
    f0, r0, _, _ = side(main, "b021")
    line = middle(f0, r0, -4)
    add(main, (f0, line, edge, f1), "b023")
    add(main, (line, r0, r1, edge), "b024")
    b1, b0, t0, t1 = side(parts[0], "a012")
    line = middle(b0, b1, 78, 0)
    add(parts[0], (b1, line, back, t1), "a013")
    add(parts[0], (line, b0, t0, back), "a014")

    # wing: rounded ends and a rear edge
    wing = parts[9]
    wing[1].clear()
    wing[2].clear()
    rows = [[place(p) for p in row] for row in WING]
    for (f0, r0), (f1, r1), name in zip(rows, rows[1:], ("j000", "j000", "j002")):
        add(wing, (r0, r1, f1, f0), name, BOTH_SIDES)
        drop0, drop1 = [(x, y - 9, z + 3) for x, y, z in (r0, r1)]
        add(wing, (drop0, drop1, r1, r0), "b031", BOTH_SIDES)

    # door mirrors: a housing that narrows to the front, with glass at the back
    root, tip = (238, 212), (284, 206)
    back = [place(p) for p in ((root[0], 198, 180), (tip[0], 193, 178), (tip[0], 215, 178), (root[0], 218, 180))]
    front = [place(p) for p in ((root[0], 202, 236), (268, 199, 222), (268, 209, 222), (root[0], 212, 236))]
    mirror = parts[7]
    for corners, name in (((back[1], back[0], back[3], back[2]), "h041"),
                          ((front[0], front[1], front[2], front[3]), "h040"),
                          ((front[3], front[2], back[2], back[3]), "h040"),
                          ((front[1], back[1], back[2], front[2]), "h040"),
                          ((back[0], back[1], front[1], front[0]), "h040")):
        add(mirror, corners, name)


def model(data):
    header, parts = read(data)
    move(parts)
    rebuild(parts)
    for part in parts[1:12]:                    # not part 0: it has points for the inside of the wing's side plates
        share_points(part)
    return write(header, parts)


def square(px, size, palette):
    """Resize a texture the way the game would, but smoothly. Colours stay inside the car's own set."""
    rgb = palette[px].astype(np.uint8)
    small = np.asarray(Image.fromarray(rgb).resize((size, size), Image.BOX if min(px.shape) >= size else Image.BILINEAR))
    used = np.unique(px)
    near = ((small[:, :, None].astype(int) - palette[used][None, None].astype(int)) ** 2).sum(-1)
    return used[near.argmin(-1)]


def palette_of(parts):
    data = next(data for names, data in parts if names[0] == b"0000")
    return np.frombuffer(data, np.uint8, 1024, 16).reshape(256, 4)[:, 2::-1]


def textures(parts, drawn):
    """Replace the textures of split panels with square ones cut from the pack's own, and add the ones paint.py draws.

    parts: as in lib/shpi.segments(). drawn: what paint.panels() returned."""
    art = {}
    for names, data in parts:
        if data[0] & 0x7F == 0x7B:
            w, h = struct.unpack_from("<2H", data, 4)
            art[names[0].decode()] = np.frombuffer(data, np.uint8, w * h, 16).reshape(h, w)
    palette = palette_of(parts)
    colour = np.bincount(art["b030"].ravel()).argmax()
    black = np.bincount(art["b022"][20:].ravel()).argmax()

    def across(name, at):
        at = round(art[name].shape[1] * at)
        return art[name][:, :at], art[name][:, at:]
    (window0, window1), (rear0, rear1) = across("b021", .5), across("a012", .4)
    glass0, glass1 = across("b022", .64)
    glass = np.full((16, 16), black)
    glass[[0, -1]] = glass[:, [0, -1]] = colour
    new = {
        "a013": (rear0, 32), "a014": (rear1, 32), "b023": (window0, 32), "b024": (window1, 32), "b025": (glass0, 32),
        "b026": (glass1, 32), "b031": (np.full((8, 8), colour), 8), "h040": (np.full((8, 8), colour), 8), "h041": (glass, 16),
    }
    new = {name: square(px, size, palette) for name, (px, size) in new.items()} | drawn
    replaced = {"a012", "b008", "b021", "b022", "b030", "d010", "d013", "f000"} | set(new)
    head = next(data for names, data in parts if names[0] == b"b030")[:16]
    added = [([name.encode()], b"\x7B\0\0\0" + struct.pack("<2H", len(px), len(px)) + head[8:16]
              + px.astype(np.uint8).tobytes()) for name, px in new.items()]
    kept = [part for part in parts if part[0][0].decode() not in replaced]
    return kept[:-1] + added + kept[-1:]        # SHLB stays last
