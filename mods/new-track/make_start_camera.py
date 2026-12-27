#!/usr/bin/env python3
"""Make a track's flight to the grid: from well behind, down the road and around its bends, to the car.

    python mods/new-track/make_start_camera.py FOLDER

Writes TR<number>00A.CAN, and TR<number>00B.CAN for backward races (see start_camera in tracks.asm).

A .CAN file is a header (size, unknown, 51 frames, 6) and 20 bytes per frame: position as three 16.16 numbers, along the
map's x, y and z, then a quaternion of length 0.5 as four 1.15 numbers. The game adds the position to the place of the
car on the grid; flight_place in walls.c holds the far part to the road instead. The quaternion turns map (x, z, y) into
the camera's (right, up, back).
"""
import json
import struct
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
FRAMES, START, GRID = 51, 210.0, 3      # metres behind the car; road points between the line and the cars
HIGH, LOW, END = 4.5, 0.7, -4.0         # camera height at the start and at the car, where it stops


def road(col):
    d = col.read_bytes()
    for at in struct.unpack_from(f"<{struct.unpack_from('<I', d, 12)[0]}I", d, 16):
        size, kind, count = struct.unpack_from("<IHH", d, 16 + at)
        if kind == 15:
            r = np.frombuffer(d, "u1", 36 * count, 24 + at).reshape(-1, 36)
            return np.frombuffer(r[:, :12].tobytes(), "<i4").reshape(-1, 3) / 65536, r[:, 12:21].view("i1").reshape(-1, 3, 3) / 127
    raise SystemExit("no road in the .COL")


def quaternion(ahead, was):
    x, up, z = ahead / np.linalg.norm(ahead)
    back = -np.array([x, z, up])
    right = np.cross([0, 0, 1.0], back)
    right /= np.linalg.norm(right)
    m = np.array([right, np.cross(back, right), back])
    k = np.array([[m[0, 0] - m[1, 1] - m[2, 2], 0, 0, 0], [m[0, 1] + m[1, 0], m[1, 1] - m[0, 0] - m[2, 2], 0, 0],
                  [m[0, 2] + m[2, 0], m[1, 2] + m[2, 1], m[2, 2] - m[0, 0] - m[1, 1], 0],
                  [m[2, 1] - m[1, 2], m[0, 2] - m[2, 0], m[1, 0] - m[0, 1], np.trace(m)]]) / 3
    q = np.linalg.eigh(k)[1][:, -1]
    return -q if was is not None and q @ was < 0 else q


def flight(points, frames, back):
    """Positions from the car, and looking directions, both along the map's axes."""
    step = -1 if back else 1
    grid = GRID if back else -GRID
    right, up, ahead = frames[grid][2] * step, frames[grid][0], frames[grid][1] * step
    line = np.array([points[(grid - step * i) % len(points)] - points[grid] for i in range(80)]) @ np.array([right, up, ahead]).T
    along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])

    def at(s):
        """Point on the road `s` metres behind the car, with the bends rounded off."""
        w = np.linspace(-14, 14, 15)
        return np.mean([[np.interp(abs(s + d), along, line[:, k]) * (1 if s + d > 0 or k == 1 else -1) for k in range(3)]
                        for d in w], axis=0)
    p, look = [], []
    for i in range(FRAMES):
        t = i / (FRAMES - 1)
        s = -END + (START + END) * (1 - t * t * (3 - 2 * t))
        near = np.clip(s / START, 0, 1)
        pos = at(s)
        if s < 40:                      # the last part settles behind the car, not on the middle of the road
            pos[0] *= s / 40
        pos[1] += LOW + (HIGH - LOW) * near ** .8
        p.append(pos)
        target = at(max(s - 28, 0)) if s > 28 else np.array([0, 0, 28 - s])
        target[1] += LOW * (1 - near) + 1.2 * near
        look.append(target - pos)
    axes = np.array([right, up, ahead])
    axes /= np.linalg.norm(axes, axis=1)[:, None]
    return np.array(p) @ axes, np.array(look) @ axes


def write(path, p, look):
    out, q = struct.pack("<4H", 8 + 20 * FRAMES, 0, FRAMES, 6), None
    for a, b in zip(p, look):
        q = quaternion(b, q)
        out += struct.pack("<3i4h", *np.round(a * 65536).astype(int), *np.round(q * .5 * 32767).astype(int))
    path.write_bytes(out)


def main():
    folder = HERE / sys.argv[1]
    number = json.loads((folder / "track.json").read_text())["number"]
    points, frames = road(folder / f"tracks/SE/TR{number:02d}.COL")
    for back, letter in ((False, "A"), (True, "B")):
        write(folder / f"tracks/DATA/PC/TR{number:02d}00{letter}.CAN", *flight(points, frames, back))


if __name__ == "__main__":
    main()
