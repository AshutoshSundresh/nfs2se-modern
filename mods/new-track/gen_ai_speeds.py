#!/usr/bin/env python3
"""Generate AI speed files for a track from its .COL geometry.

The AI's target speed comes from SPEEDS/Tr<NN>[B].QAS / .QPS: pairs of (speed in m/s, 1 or a limit), one pair per
two track points, indexed by point number. .QAL / .QPL hold one preferred lane per point, 0 = none.
Forward files leave the lane open. Backward ones hold a racing line, as on EA's tracks.

Speed = lateral grip limit in corners, lowered over crests and on descents, then limited by braking
before and acceleration after each slow point. The backward files run the same limits in reverse.

    python mods/new-track/gen_ai_speeds.py <track.COL> <SPEEDS dir> <track number> [hairpins]

With "hairpins" the drivers slow down for bends that follow each other too closely to show up as one corner, and the
files also hold a top speed in corners for drivers who are catching up, for tracks where those come after long straights.
"""
import struct
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.shpi import compress  # noqa: E402

# lateral grip, braking, acceleration, crest grip, descent slowdown, top speed (fit to stock tracks)
PARAMS = (60.0, 7.7, 3.8, 26.0, 0.3, 105.0)
QPS_SCALE = 0.94         # stock .QPS runs a little slower than .QAS
WINDOW = 24.0            # half length of road used to measure a corner, world units
WINDING = 0.05           # radians a metre over a corner's length: above this the drivers need the room of a hairpin
WINDING_GRIP = 3.0       # and corner this many times slower, squared
WINDING_BRAKE = 4.0      # braking before such bends: the game drives cars that are behind at up to twice the speed in the file
CHASE_CORNER = 1.15      # with "hairpins", a driver catching up takes a corner at up to this many times its speed
CHASE_BRAKE = 7.7        # and brakes for it this hard
MIN_SPEED = 12
LINE_EDGE = 0.6          # how far into the outermost lanes the racing line may go, in lanes from the road's middle line
LANE_HOLD = 0.15         # how far past a lane's edge the line must go before the lane changes, in lanes


def point_records(col):
    if col[:4] != b"COLL":
        raise ValueError("not a COLL file")
    (count,) = struct.unpack_from("<I", col, 12)
    for off in struct.unpack_from("<%dI" % count, col, 16):
        _size, kind, _unk, n = struct.unpack_from("<IBBH", col, 16 + off)
        if kind == 15:
            base = 16 + off + 8
            return np.frombuffer(col, np.uint8, 36 * n, base).reshape(n, 36)
    raise ValueError("no track points in COL")


def track_points(col):
    return np.frombuffer(point_records(col)[:, :12].tobytes(), "<i4").reshape(-1, 3) / 65536.0


def features(p, hairpins=False):
    """Per point: curvature, crest curvature, downhill grade (forward), distance to the next point, part of a run of hairpins."""
    ds = np.linalg.norm(np.roll(p, -1, 0) - p, axis=1)
    w = max(2, int(round(WINDOW / np.median(ds))))
    f, b = np.roll(p, -w, 0) - p, p - np.roll(p, w, 0)
    lf = np.maximum(np.hypot(f[:, 0], f[:, 2]), 1e-3)
    lb = np.maximum(np.hypot(b[:, 0], b[:, 2]), 1e-3)
    a = np.arctan2(f[:, 2], f[:, 0]) - np.arctan2(b[:, 2], b[:, 0])
    a = np.abs((a + np.pi) % (2 * np.pi) - np.pi)
    curve = 2 * a / (lf + lb)
    tight = np.zeros(len(p), bool)
    if hairpins:         # left and right cancel out over that length, so every bend counts
        h = np.arctan2(*(np.roll(p, -1, 0) - p)[:, [2, 0]].T)
        turn = np.abs((h - np.roll(h, 1) + np.pi) % (2 * np.pi) - np.pi)
        around = np.arange(-w, w + 1)[:, None] + np.arange(len(p))
        winding = turn[around % len(p)].sum(0) / ds[around % len(p)].sum(0)
        tight = winding > WINDING
        curve = np.where(tight, np.maximum(curve, winding * WINDING_GRIP), curve)
    grade_f, grade_b = f[:, 1] / lf, b[:, 1] / lb
    crest = np.maximum(2 * (grade_b - grade_f) / (lf + lb), 0)
    return curve, crest, (grade_f + grade_b) / 2, ds, tight


def speeds(feat, params, backward=False):
    grip, brake, accel, crest_grip, descent, top = params
    curve, crest, grade, ds, tight = feat
    down = np.maximum(grade if backward else -grade, 0)
    v = np.minimum(top, np.sqrt(grip / np.maximum(curve, 1e-6)))
    v = np.minimum(v, np.sqrt(crest_grip / np.maximum(crest, 1e-6)))
    v = v / (1 + descent * down)
    if backward:
        brake, accel = accel, brake
    v2, n = (v * v).tolist(), len(v)
    up, dn = (2 * accel * ds).tolist(), (2 * brake * ds).tolist()
    for _ in range(2):
        for i in range(n):
            v2[i] = min(v2[i], v2[i - 1] + up[i - 1])
        for i in range(n - 1, -1, -1):
            v2[i] = min(v2[i], v2[(i + 1) % n] + dn[i])
    if tight.any():
        lim, n2 = np.where(tight, v2, top * top).tolist(), (2 * WINDING_BRAKE * ds).tolist()
        for i in [*range(n)] * 2 if backward else [*range(n - 1, -1, -1)] * 2:
            lim[i] = min(lim[i], lim[i - 1] + n2[i - 1] if backward else lim[(i + 1) % n] + n2[i])
        v2 = np.minimum(v2, lim)
    return np.sqrt(v2)


def chase_limits(feat, params, backward=False):
    """The most a driver catching up goes at each point (chase.c); without it such a one slides into the outer wall."""
    grip, _brake, _accel, crest_grip, _descent, _top = params
    curve, crest, _grade, ds, _tight = feat
    corner = np.minimum(np.sqrt(grip / np.maximum(curve, 1e-6)), np.sqrt(crest_grip / np.maximum(crest, 1e-6)))
    lim, n = ((corner * CHASE_CORNER) ** 2).tolist(), len(corner)
    slow = (2 * CHASE_BRAKE * ds).tolist()
    for i in [*range(n)] * 2 if backward else [*range(n - 1, -1, -1)] * 2:
        lim[i] = min(lim[i], lim[i - 1] + slow[i - 1] if backward else lim[(i + 1) % n] + slow[i])
    return np.sqrt(lim)


def racing_lanes(col):
    """One lane per point along the smoothest line round the track. Lane 7 is the first one right of the middle."""
    rec, p = point_records(col), track_points(col)
    right = rec[:, 18:21].view(np.int8)[:, [0, 2]] / 127.0
    n_left, n_right = rec[:, 0x1F] >> 4, rec[:, 0x1F] & 15
    w_left, w_right = rec[:, 0x20] / 2.0, rec[:, 0x21] / 2.0           # metres per lane
    low, high = -(n_left - 1 + LINE_EDGE) * w_left, (n_right - 1 + LINE_EDGE) * w_right
    xz, off = p[:, [0, 2]], np.zeros(len(p))
    for reach in (32, 16, 8, 4, 2):          # straighten the line over ever shorter stretches
        for _ in range(150):
            q = xz + right * off[:, None]
            middle = (np.roll(q, reach, 0) + np.roll(q, -reach, 0)) / 2
            off = np.clip(off + 0.4 * ((middle - q) * right).sum(1), low, high)
    pos = np.where(off < 0, off / w_left, off / w_right)               # in lanes from the middle
    lane, out = 7 + int(np.floor(pos[0])), np.zeros(len(p), np.uint8)
    for i in range(-len(p), len(p)):
        if pos[i] < lane - 7 - LANE_HOLD or pos[i] >= lane - 6 + LANE_HOLD:
            lane = 7 + int(np.floor(pos[i]))
        out[i] = lane = int(np.clip(lane, 7 - n_left[i], 6 + n_right[i]))
    return out


def speed_file(v, limit=None):
    n = len(v)
    raw = bytearray()
    for i in range(0, n + 1, 2):
        s = min(v[i % n], v[(i + 1) % n])
        most = 1 if limit is None else int(np.clip(min(limit[i % n], limit[(i + 1) % n]), MIN_SPEED, 255))
        raw += bytes((int(np.clip(round(s), MIN_SPEED, 255)), most))
    return compress(bytes(raw))


def main():
    if len(sys.argv) not in (4, 5) or sys.argv[4:] not in ([], ["hairpins"]):
        print(__doc__)
        return 1
    col = Path(sys.argv[1]).read_bytes()
    p = track_points(col)
    out, num, feat = Path(sys.argv[2]), int(sys.argv[3]), features(p, len(sys.argv) == 5)
    for suffix, backward in (("", False), ("B", True)):
        v = speeds(feat, PARAMS, backward)
        limit = chase_limits(feat, PARAMS, backward) if len(sys.argv) == 5 else None
        for ext, scale in (("QAS", 1.0), ("QPS", QPS_SCALE)):
            (out / ("TR%02d%s.%s" % (num, suffix, ext))).write_bytes(speed_file(v * scale, limit))
        lanes = racing_lanes(col).tobytes() if backward else bytes(len(p))
        for ext in ("QAL", "QPL"):
            (out / ("TR%02d%s.%s" % (num, suffix, ext))).write_bytes(compress(lanes))
        print("TR%02d%s: %d points, speed %d..%d m/s, mean %d" % (num, suffix, len(p), v.min(), v.max(), v.mean()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
