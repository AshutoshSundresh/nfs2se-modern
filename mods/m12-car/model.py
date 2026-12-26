"""Reshape the car pack's Vector M12 to the real car's proportions and add the parts it lacks.

The game's cars are 256 units to the metre. A .geo file has 32 parts; each has points (x right, y up, z forward) and
faces of three or four points. A face shows the whole of one texture: point 0 is its bottom left corner, then
bottom right, top right, top left.

The game resizes every texture to a square: its width rounded down to 2, 4, 8, 16 or 32, whatever its height. A
face that can be seen from both sides still needs its points anticlockwise from outside, or it is lit from below.

In high car detail NFSIISE-source/src/smooth.c works out the added cars' reflections. It leaves out any part with more
than 125 points or 75 faces, and all cars share room for 5000 points. share_points() keeps the count down. Reflections
are smooth where faces meet, except across a crease, where each side needs its own points.

A LAMP face has two textures: l000 is followed by l100, which shows when the brakes are on. A car can have four such
faces, counting both sides; a fifth crashes the game.
"""
import struct

import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.spatial import ConvexHull

HEADER, PART = 0x8C, 0x34
CREASE = 0.88                   # as in roster/patch_roster.py
# The Ford GT90's tail light colours, dark to bright, and a few shades between them.
LAMP_OFF = (90, 1, 0), (110, 1, 0), (126, 1, 0), (148, 4, 2)
LAMP_ON = (201, 4, 3), (252, 2, 0), (254, 20, 0), (255, 45, 0), (255, 66, 0), (255, 97, 0)
SPARE = 91, 105, 114, 116, 118, 172, 178, 222, 233, 246         # palette entries almost equal to another one
TRIANGLE, QUAD, MIRRORED, BOTH_SIDES, LAMP = 1, 2, 4, 16, 64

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
    (0, 125, 88): (0, 266, 165), (154, 130, -112): (172, 256, -98), (0, 134, -108): (0, 271, -104),
    # engine cover and the ridges beside it
    (0, 82, -100): (0, 236, -97), (139, 91, -108): (156, 234, -99), (156, 98, -235): (205, 246, -270),
    (0, 80, -259): (0, 222, -345), (140, 73, -261): (150, 221, -345), (196, 72, -257): (240, 222, -300),
    (220, 50, -270): (254, 197, -285),
    # rear wheel arch and tail
    (246, -111, -254): (254, 38, -278), (233, -109, -357): (245, 42, -392), (240, 47, -359): (258, 192, -392),
    (224, -89, -546): (232, 54, -553), (122, -87, -551): (122, 57, -526), (0, -89, -556): (0, 57, -526),
    (234, -89, -551): (232, 54, -553), (229, 6, -571): (252, 131, -556), (122, 6, -572): (122, 150, -612),
    (0, 5, -577): (0, 150, -612), (226, 56, -567): (236, 205, -558), (121, 58, -571): (222, 206, -598),
    (0, 58, -575): (0, 210, -604),
    # wing
    (209, 97, -569): (227, 243, -594), (210, 100, -469): (238, 236, -466),
}
WING = (((238, 236, -466), (227, 243, -594)), ((216, 265, -486), (206, 268, -597)), ((180, 283, -500), (170, 284, -597)),
        ((0, 288, -505), (0, 289, -596)))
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


def share_points(part, crease):
    """Use one point where several faces meet, but one for each side of a crease, and drop unused points.

    crease: cosine of the angle between two faces from which they count as separate surfaces.
    """
    _, v, f = part
    kept, sides = [], {}            # sides: for each place, the points there and the sum of their faces' directions
    for n, (flags, points, name) in enumerate(f):
        a, b, c, d = (np.array(v[i], float) for i in (*points, points[-1])[:4])
        out = np.cross(c - a, d - b) if flags & QUAD else np.cross(b - a, c - a)
        out *= (-1 if flags & MIRRORED else 1) / (np.linalg.norm(out) or 1)
        ids = []
        for i in points:
            place = tuple(np.round(v[i]))
            there = sides.setdefault(place, [])
            point = next((p for p in there if p[1] @ out >= crease * np.linalg.norm(p[1])), None)
            if point is None:
                point = [len(kept), np.zeros(3)]
                there.append(point)
                kept.append(list(place))
            if point[0] not in ids:
                point[1] = point[1] + out
            ids.append(point[0])
        f[n] = flags, tuple(ids), name
    v[:] = kept


def move_faces(source, target, names):
    """Move the faces with these textures to another part, to keep a part under its limit of points."""
    (_, v, f), (_, points, faces) = source, target
    for flags, ids, name in [x for x in f if x[2] in names]:
        faces.append((flags, tuple(len(points) + i for i in ids), name))
    points += [list(p) for p in v]
    f[:] = [x for x in f if x[2] not in names]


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
    front, top, back = place((100, 262, 162)), place((110, 282, 25)), place((110, 270, -101))
    ridge, edge = place((0, 288, 25)), place((171, 267, 25))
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

    tail(parts)


def tail(parts):
    """Rear face: lamps and a plate panel set into it, a skirt under the bumper, and a box for the exhausts."""
    rear, lamps, deck, matt = parts[4], parts[11], parts[0], parts[2]      # part 2, the underside, has no reflections
    for part in (rear, lamps):
        part[1].clear()
        part[2].clear()

    def face(part, corners, name, flags=0):
        add(part, [place(p) for p in corners], name, flags)

    # Rows from the top down. Columns from the middle of the car to its side. The lamps and the bumper end on nearly the
    # same line as the wing. Only the skirt is set in.
    # The corner bulges out between the wing and the bumper, which rolls under. The last row is only for the corner.
    rows = (((0, 210, -604), (122, 207.8, -600.7), (222, 206, -598), (235.5, 206, -590), (236, 205, -556)),
            ((0, 196, -605), (150, 196, -605), (228, 196, -597)),
            ((0, 139, -608), (150, 139, -608), (228, 139, -600), (247, 139, -593), (250, 139, -553)),
            ((0, 131, -609), (122, 131, -609), (228, 131, -601), (247, 131, -592), (252, 131, -553)),
            ((0, 115, -608), (122, 115, -608), (224, 115, -599), (244, 115, -587), (248.5, 115, -552)),
            ((0, 107, -601), (122, 107, -601), (219, 107, -592), (239, 107, -578), (246, 107, -552)),
            ((0, 100, -585), (100, 100, -585), (208, 100, -578), (233, 100, -566), (244, 100, -545)),
            ((0, 57, -581), (110, 57, -581), (203, 57, -574), (222, 56, -562), (232, 54, -551)),
            (None, None, (228, 172, -601), (244, 172, -595), (244.5, 172, -554)))
    for upper, lower, columns in ((0, 1, (0, 1)), (0, 8, (2, 3)), (8, 2, (2, 3)), (2, 3, range(4)), (3, 4, range(4)),
                                  (4, 5, range(4)), (5, 6, range(4)), (6, 7, (1, 2, 3))):
        for i in columns:
            face(rear, (rows[lower][i + 1], rows[lower][i], rows[upper][i], rows[upper][i + 1]), f"e{i + 4}{upper:02}")
    top = rows[0]
    face(rear, (top[3], top[2], top[4]), "b031")
    face(rear, (top[3], top[4], (227, 243, -594)), "b031", BOTH_SIDES)      # joins the side to the wing

    # the panel the lamps are in, 18 units deep; only the upper half of a lamp lights up with the brakes
    edge = {0: (-608, -605), 81: (-608, -605), 150: (-608, -605), 228: (-600, -597)}
    for a, b, names in ((0, 81, ("e030",)), (81, 150, ("e031", "l001")), (150, 228, ("e032", "l000"))):
        (a0, a1), (b0, b1) = edge[a], edge[b]
        za, zb = a1 + 18, b1 + 18
        heights = (139, 196) if len(names) == 1 else (139, 160, 196)
        for low, high, name in zip(heights, heights[1:], names):
            part, flags = (lamps, LAMP) if name[0] == "l" else (matt, 0)
            face(part, ((b, low, zb), (a, low, za), (a, high, za), (b, high, zb)), name, flags)
        face(matt, ((b, 139, b0), (a, 139, a0), (a, 139, za), (b, 139, zb)), "b031")
        face(matt, ((b, 196, zb), (a, 196, za), (a, 196, a1), (b, 196, b1)), "e021")
    face(matt, ((228, 139, b0), (228, 139, zb), (228, 196, zb), (228, 196, b1)), "e021")

    # a lip on that panel, over each lamp and down round its outer end: inner edge, outer edge
    lip = (((57, 186, -602), (57, 196, -596)), ((207, 186, -594), (209, 196, -590)), ((219, 182, -590.5), (228, 196, -587)),
           ((224.5, 173, -588.5), (228, 179, -586)), ((225, 153, -587), (228, 152, -585)), ((226.5, 141, -580), (228, 140, -579)))
    for i, ((in0, out0), (in1, out1)) in enumerate(zip(lip, lip[1:])):
        face(parts[9], (in1, in0, out0, out1), f"e03{i + 5}")
        face(matt, ((*in1[:2], -577), (*in0[:2], -577), in0, in1), "e021")
    face(matt, ((57, 186, -602), (57, 186, -586), (57, 196, -586), (57, 196, -596)), "e021", BOTH_SIDES)

    # a louvre over each lamp, on a plate just above the engine cover
    face(parts[9], ((98, 212.5, -556), (176, 211, -556), (164, 209, -594), (86, 210.5, -594)), "e034")

    # exhaust box, with the gearbox at its back; the tailpipes hang a little below it, so its floor starts behind them
    back, end = -530, -582
    face(matt, ((110, 57, back), (0, 57, back), (0, 100, back), (100, 100, back)), "e022")
    face(matt, ((100, 100, back), (0, 100, back), (0, 100, -585), (100, 100, -585)), "e022")
    face(matt, ((110, 57, end), (0, 57, end), (0, 57, back), (110, 57, back)), "e022")
    face(matt, ((110, 57, -581), (110, 57, back), (100, 100, back), (100, 100, -585)), "e022")
    face(matt, ((60, 57, -556), (0, 57, -556), (0, 99, -556), (60, 99, -556)), "e033")
    face(matt, ((101, 52, end), (62, 52, end), (62, 83, end), (101, 83, end)), "e025")

    # Engine cover. It goes in the wing's part, or the walls beside it and the tail behind tilt its reflections. The
    # slope up to the rear window has two textures, for sharper slots.
    cover = parts[9]
    add(cover, side(deck, "a007"), "b031")
    a, b, c, d = side(deck, "a008")
    outer, inner = place((153, 228.5, -208)), place((0, 229.8, -208))       # on the slope, between two slots
    add(cover, (a, b, outer, inner), "a008")
    add(cover, (inner, outer, c, d), "a017")
    # Beside it, a pillar slopes from the corner of the roof down to the tail.
    front, high, low, _ = side(deck, "a011")
    roof = place((110, 270, -101))
    for corners in ((roof, high, low), (front, roof, outer), (roof, low, outer), (outer, low, c)):
        add(deck, corners, "b031")

    a, b, c, d = side(deck, "a005")
    ridge = side(deck, "a010")[0]               # the triangle beside it
    add(deck, (a, b, c, d), "b031")
    add(deck, (ridge, a, d), "b031")


def model(data):
    header, parts = read(data)
    move(parts)
    rebuild(parts)
    move_faces(parts[2], parts[11], ("b031",))  # both parts have the same origin
    for part in parts[1:12]:                    # not part 0: it has points for the inside of the wing's side plates
        share_points(part, CREASE)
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


def add_lamp_colours(parts):
    """Put the tail light colours in the car pack's palette."""
    out = []
    for names, data in parts:
        if names[0] == b"0000":
            data = bytearray(data)
            for entry, colour in zip(SPARE, LAMP_OFF + LAMP_ON):
                data[16 + entry * 4:19 + entry * 4] = bytes(colour[::-1])
            data = bytes(data)
        out.append((names, data))
    return out


def outline(mask):
    """Fill the smallest convex shape around a mask."""
    y, x = np.nonzero(mask)
    edges = ConvexHull(np.column_stack([x, y])).equations[..., None, None]
    y, x = np.mgrid[:mask.shape[0], :mask.shape[1]]
    return (edges[:, 0] * x + edges[:, 1] * y + edges[:, 2] < 1e-6).all(0)


def lamp(rgb, red):
    """A tail light with the brakes off and on. red: which pixels light up.

    Its own detail and the distance to its edge decide how bright each pixel is."""
    off, on = rgb.astype(float), rgb.astype(float)
    if red.any():
        light = rgb.astype(float).max(-1)
        low, high = np.percentile(light[red], (5, 95))
        detail = np.clip((light - low) / max(high - low, 40), 0, 1)
        edge = ndimage.distance_transform_edt(red)
        tone = (detail + np.clip((edge - 1) / max(edge.max() - 1, 1), 0, 1))[red] / 2
        for picture, colours in (off, LAMP_OFF), (on, LAMP_ON):
            at = tone * (len(colours) - 1)
            picture[red] = np.stack([np.interp(at, range(len(colours)), c) for c in zip(*colours)], -1)
    return off, on


def wheels(source, spokes, palette):
    """A wheel from the side, standing still and turning, from a square picture of it.

    The game shows m000 up to 1 km/h and when the wheel locks up. Up to 72 km/h it swaps between m100 and m200, so
    those are equally blurred and half a spoke apart. Above that it shows m300, where the spokes run together.
    """
    colours = palette.astype(int)
    usable = np.flatnonzero(~((colours[:, 1] > colours[:, 0] + 8) & (colours[:, 1] > colours[:, 2] + 8)))
    usable = usable[usable != 255]              # 255 is see-through
    spoke = 360 / spokes
    out = {}
    for name, size, turn, blur in (("m000", 84, 0, 0), ("m100", 80, 0, 0.45), ("m200", 80, 0.5, 0.45),
                                   ("m300", 76, 0, 1)):
        angles = (turn + blur * np.linspace(-0.5, 0.5, 61 if blur else 1)) * spoke
        turned = [np.asarray(source.rotate(a, Image.BICUBIC), float) for a in angles]
        px = Image.fromarray(np.mean(turned, 0).astype(np.uint8)[..., :3]).resize((size, size), Image.LANCZOS)
        rgb = np.asarray(px).astype(int)
        ids = usable[((rgb[:, :, None] - colours[usable]) ** 2).sum(-1).argmin(-1)]
        y, x = np.mgrid[:size, :size] - (size - 1) / 2
        ids[np.hypot(x, y) > size / 2] = 255
        out[name] = ids.astype(np.uint8)
    return out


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

    shadow = ((palette.astype(int) - (0, 134, 0)) ** 2).sum(1).argmin()

    def across(name, at):
        at = round(art[name].shape[1] * at)
        return art[name][:, :at], art[name][:, at:]
    window0, window1 = across("b021", .5)
    glass0, glass1 = across("b022", .64)
    new = {
        "b023": (window0, 32), "b024": (window1, 32), "b025": (glass0, 32),
        "b026": (glass1, 32), "b031": (np.full((8, 8), colour), 8),
        "e021": (np.full((8, 8), shadow), 8), "e022": (np.full((8, 8), black), 8),
    }
    new = {name: square(px, size, palette) for name, (px, size) in new.items()} | drawn
    replaced = {"a012", "b008", "b021", "b022", "b030", "d010", "d013", "f000", "e018", "e019", "e020"} | set(new)
    head = next(data for names, data in parts if names[0] == b"b030")[:16]
    added = [([name.encode()], b"\x7B\0\0\0" + struct.pack("<2H", len(px), len(px)) + head[8:16]
              + px.astype(np.uint8).tobytes()) for name, px in new.items()]
    kept = [part for part in parts if part[0][0].decode() not in replaced]
    return kept[:-1] + added + kept[-1:]        # SHLB stays last
