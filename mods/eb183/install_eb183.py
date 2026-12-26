#!/usr/bin/env python3
"""Install the Bugatti EB 18/3 Chiron's model, textures, physics and engine sound. mods/roster adds the car to the exe.

    python mods/eb183/install_eb183.py

assets/body.npz has the right side's faces and textures.npz their pictures. The wheels start as the Vector M12's.
assets/engine.wav is the engine's sound and the horn is the EB110's. The physics are the concept's published figures.
No gear ratios are published, so they are worked out from the engine and the top speed. Handling starts as a copy of
the Ford GT90's, the closest stock car in weight. docs/physics.md describes the physics files.
"""
import shutil
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / p) for p in ("", "m12-car", "eb110")]
import art  # noqa: E402
import install_eb110  # noqa: E402
import model  # noqa: E402
from lib import shpi, viv  # noqa: E402
from lib.paths import CARDATA, CARMODEL, CARPACKS, GAME  # noqa: E402

ASSETS = Path(__file__).parent / "assets"
CODE = "EB18"                   # as in roster/patch_roster.py
FRONT, REAR = 282, -396         # axles, 256 units per metre
TYRE_F, TYRE_R = 171, 182       # tyre diameters: 265/30R20 and 335/30R20, supercars.net
WIDTH_F, WIDTH_R = 68, 86

MASS = 1700                     # kg, Wikipedia
TOP_SPEED = 92                  # m/s, 331 km/h. Motor1 says "330+ km/h", supercars.net "~300 km/h"
REDLINE = 7000                  # rpm, estimate: the most power is at 6800
# Estimates: 5th reaches the top speed at 6800 rpm, where the engine makes the most power
GEARS = (2.27, 1.50, 1.09, 0.84, 0.703)
FINAL_DRIVE = 3.90
TYRE = 0.3545                   # rear tyre radius in m
WHEELBASE = 2.65                # m, Wikipedia
FRONT_POWER = 0.25              # share of the power sent to the front wheels, estimate for the Diablo VT's system
# (rpm, Nm). Published: 650 Nm at 4000 and 555 bhp at 6800. The rest is an estimate.
TORQUE = ((0, 330), (1000, 430), (2000, 540), (3000, 620), (4000, 650), (5000, 640), (6000, 612), (6800, 581),
          (7000, 565), (7600, 350), (10240, 60))

# Tuned to the stock cars
EFFICIENCY = (1.00, 0.84, 0.90, 1.08, 1.28)     # per gear, sets the acceleration
GRIP = 2.9                      # sideways grip, 2.8 (heavy) to 3.6 (light) in the stock cars
BRAKES = 10                     # 9.5 (heavy) to 14 in the stock cars
STEER_AT = 204                  # how far out the front wheels pivot


def share_points(part, creases):
    """One point where faces meet, but one for each side of a crease, which is how src/smooth.c tells them apart."""
    _, v, f = part
    kept = {}
    for n, (flags, points, name) in enumerate(f):
        places = [(*np.round(v[i]), c) for i, c in zip(points, creases[n])]
        f[n] = flags, tuple(kept.setdefault(p, len(kept)) for p in places), name
    v[:] = [list(p[:3]) for p in kept]


def body(pack):
    header, parts = model.read(pack)
    head = list(parts[1][0])
    for i in range(12):
        parts[i][1].clear(), parts[i][2].clear()
        parts[i][0][:] = [0, int(143.4 * 256), 0, *head[3:]]
    with np.load(ASSETS / "body.npz") as f:
        rows = list(zip(f["part"], f["corners"].astype(float), f["points"], f["sides"], f["name"], f["crease"]))
    creases = [[] for _ in parts]
    for part, corners, count, sides, name, crease in rows:
        _, v, f = parts[part]
        lamp = model.LAMP if name.startswith("l0") else 0
        # sides: 0 in the middle, 10 or -10 one side only, 3 seen from both sides
        for sign in (1, -1) if sides in (2, 3) else (1,):
            right = sign > 0 and sides >= 0
            first = len(v)
            creases[part].append(crease)
            v += [[x * sign, y - 145, z - 10] for x, y, z in corners[:count]]
            f.append(((model.QUAD if count == 4 else model.TRIANGLE) | lamp | (model.BOTH_SIDES if sides == 3 else 0)
                      | (model.MIRRORED if right else 0), tuple(first + min(i, count - 1) for i in range(4)), str(name)))
    for i in range(12):
        share_points(parts[i], creases[i])
        if len(parts[i][1]) > 125 or len(parts[i][2]) > 75:
            raise SystemExit(f"part {i} is too big: {len(parts[i][1])} points, {len(parts[i][2])} faces")
    for i, axle, size, face_x, width in ((12, FRONT, TYRE_F, 243, WIDTH_F), (16, REAR, TYRE_R, 246, WIDTH_R)):
        for k, (h, v, _) in enumerate(parts[i:i + 4]):
            a = np.array(v)
            side = 1 if k < 2 else -1
            a[:, 1] = (a[:, 1] - a[:, 1].min()) / np.ptp(a[:, 1]) * size
            a[:, 2] = ((a[:, 2] - a[:, 2].min()) / np.ptp(a[:, 2]) - .5) * size
            out = np.abs(a[:, 0] + h[0] / 256)
            depth = (out.max() - out) / np.ptp(out) if k & 1 else np.zeros(len(a))
            a[:, 0] = side * (face_x - depth * width) + (0 if k & 1 else side)
            pivot = side * STEER_AT if i == 12 else 0
            a[:, 0] -= pivot
            v[:] = a.tolist()
            h[:3] = [pivot * 256, 0, (axle - 10) * 256]
    return model.write(header, parts)


def textures(pack):
    parts, tag = shpi.segments(pack)
    parts = model.add_lamp_colours(parts)
    palette = model.palette_of(parts)
    new = model.wheels(Image.open(ASSETS / "wheel.png").convert("RGB"), 8, palette)
    with np.load(ASSETS / "textures.npz") as f:
        for name, px in zip(f["name"], f["pixels"].astype(float)):
            paint = px[..., 3] > 0
            new[str(name)] = art.to_palette(px[..., :3], paint, palette)
            if name.startswith("l0"):
                red = ndimage.binary_fill_holes(~paint & (px[..., 0] > 1.4 * px[..., 2]) & (px[..., 0] > 60))
                off, lit = model.lamp(px[..., :3], red)
                new[str(name)] = art.to_palette(off, paint, palette)
                new["l1" + str(name)[2:]] = art.to_palette(lit, paint, palette)
    head = next(data for names, data in parts if names[0] == b"m000")[8:16]
    kept = [p for p in parts if p[0][0] in (b"0000", b"SHLB", b"n000", b"n001") or p[0][0][:1] in b"vxyz"]
    added = [([name.encode()], b"\x7B\0\0\0" + struct.pack("<2H", *px.shape[::-1]) + head + px.tobytes()
              + bytes(-px.size % 4)) for name, px in new.items()]
    return sorted(kept + added, key=lambda p: p[0][0] == b"SHLB"), tag      # the lighting table stays last


def main():
    geo = body((CARPACKS / "m12/M12.geo").read_bytes())
    archive = CARDATA / "CARDATA.VIV"
    members = viv.read(archive)
    stock = {name.lower(): data for name, data in members}
    here = sys.modules[__name__]
    physics = install_eb110.performance(here, stock["pgt90.dat"])
    code = CODE.lower()
    viv.write(archive, viv.replace(members, {
        f"{code}.geo": geo,
        f"{code}.dat": install_eb110.opponent(here, stock["gt90.dat"], physics),
        f"p{code}.dat": physics}))              # the game reads this one, not the loose copies
    for folder in (CARDATA, CARMODEL):
        (folder / f"P{CODE}.DAT").write_bytes(physics)
        shutil.copyfile(folder / "PMCF1.DES", folder / f"P{CODE}.DES")
    shutil.copyfile(CARDATA / "PMCF1.QDA", CARDATA / f"P{CODE}.QDA")
    parts, tag = textures(CARPACKS / "m12/M12.qfs")
    for name in (f"{CODE}.QFS", f"{CODE}A.QFS"):
        shpi.write(CARMODEL / name, parts, tag)
    sounds = GAME / "GAMEDATA/AUDIO/SFX/PC"
    for kind in "so":
        install_eb110.car_sounds(sounds / f"{kind}ISD112.BNK", sounds / f"{kind}{CODE}.bnk", ASSETS / "engine.wav")
    print("Bugatti EB 18/3 Chiron: files installed")


if __name__ == "__main__":
    main()
