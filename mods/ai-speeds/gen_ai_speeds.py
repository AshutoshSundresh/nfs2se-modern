#!/usr/bin/env python3
"""Generate AI speed files for a track from its .COL geometry.

The AI's target speed comes from SPEEDS/Tr<NN>[B].QAS / .QPS: pairs of (speed in m/s, 1), one pair per
two track points, indexed by point number. .QAL / .QPL hold one preferred lane per point, 0 = none.

Speed = lateral grip limit in corners, lowered over crests and on descents, then limited by braking
before and acceleration after each slow point. The backward files run the same limits in reverse.

    python gen_ai_speeds.py <track.COL> <SPEEDS dir> <track number>
"""
from __future__ import annotations
import struct, sys
from pathlib import Path
import numpy as np

# lateral grip, braking, acceleration, crest grip, descent slowdown, top speed (fit to stock tracks)
PARAMS = (60.0, 7.7, 3.8, 26.0, 0.3, 105.0)
QPS_SCALE = 0.94         # stock .QPS runs a little slower than .QAS
WINDOW = 24.0            # half length of road used to measure a corner, world units
MIN_SPEED = 12


def track_points(col: bytes):
    if col[:4] != b"COLL":
        raise ValueError("not a COLL file")
    (count,) = struct.unpack_from("<I", col, 12)
    for off in struct.unpack_from("<%dI" % count, col, 16):
        _size, kind, _unk, n = struct.unpack_from("<IBBH", col, 16 + off)
        if kind == 15:
            base = 16 + off + 8
            return np.array([struct.unpack_from("<3i", col, base + 36 * i) for i in range(n)]) / 65536.0
    raise ValueError("no track points in COL")


def features(p):
    """Per point: curvature, crest curvature, downhill grade (forward), distance to the next point."""
    ds = np.linalg.norm(np.roll(p, -1, 0) - p, axis=1)
    w = max(2, int(round(WINDOW / np.median(ds))))
    f, b = np.roll(p, -w, 0) - p, p - np.roll(p, w, 0)
    lf = np.maximum(np.hypot(f[:, 0], f[:, 2]), 1e-3)
    lb = np.maximum(np.hypot(b[:, 0], b[:, 2]), 1e-3)
    a = np.arctan2(f[:, 2], f[:, 0]) - np.arctan2(b[:, 2], b[:, 0])
    a = np.abs((a + np.pi) % (2 * np.pi) - np.pi)
    curve = 2 * a / (lf + lb)
    grade_f, grade_b = f[:, 1] / lf, b[:, 1] / lb
    crest = np.maximum(2 * (grade_b - grade_f) / (lf + lb), 0)
    return curve, crest, (grade_f + grade_b) / 2, ds


def speeds(feat, params, backward=False):
    grip, brake, accel, crest_grip, descent, top = params
    curve, crest, grade, ds = feat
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
    return np.sqrt(v2)


def refpack(raw: bytes) -> bytes:
    """Uncompressed (literal-only) RefPack stream."""
    out, i = bytearray(b"\x10\xfb" + len(raw).to_bytes(3, "big")), 0
    while len(raw) - i >= 4:
        n = min(112, (len(raw) - i) // 4 * 4)
        out.append(0xE0 + n // 4 - 1)
        out += raw[i:i + n]
        i += n
    out.append(0xFC + len(raw) - i)
    return bytes(out + raw[i:])


def speed_file(v) -> bytes:
    n = len(v)
    raw = bytearray()
    for i in range(0, n + 1, 2):
        s = min(v[i % n], v[(i + 1) % n])
        raw += bytes((int(np.clip(round(s), MIN_SPEED, 255)), 1))
    return refpack(bytes(raw))


def main():
    if len(sys.argv) != 4:
        print(__doc__)
        return 1
    p = track_points(Path(sys.argv[1]).read_bytes())
    out, num, feat = Path(sys.argv[2]), int(sys.argv[3]), features(p)
    for suffix, backward in (("", False), ("B", True)):
        v = speeds(feat, PARAMS, backward)
        for ext, scale in (("QAS", 1.0), ("QPS", QPS_SCALE)):
            (out / ("TR%02d%s.%s" % (num, suffix, ext))).write_bytes(speed_file(v * scale))
        for ext in ("QAL", "QPL"):
            (out / ("TR%02d%s.%s" % (num, suffix, ext))).write_bytes(refpack(bytes(len(p))))
        print("TR%02d%s: %d points, speed %d..%d m/s, mean %d" % (num, suffix, len(p), v.min(), v.max(), v.mean()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
