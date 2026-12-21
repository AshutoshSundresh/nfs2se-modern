#!/usr/bin/env python3
"""Give the Vector M12's PERFORMANCE file PM12.DAT a real Lamborghini V12 TORQUE CURVE.

The per-car loader loads base m12.dat THEN the P-file pM12.dat, and the P-file's values win for
top speed / mass / torque (confirmed in-game). PM12.DAT ships as a McLaren F1 clone, so stock the
M12 inherits the McLaren's peaky 627 bhp curve. The old tune just multiplied that curve by 0.82 --
same shape, smaller. This instead writes a real Lamborghini 5.7 V12 curve: broad and torquey, peak
~580 Nm around the middle of the rev range, holding up top (a flat V12), not the McLaren silhouette.

Scope: ONLY the torque curve, mass, and top-speed cap. Redline and all GEARING are left exactly as
the working tune (the M12's 5-speed is enforced by a per-frame exe cave, not this file).

Field map (356 B = 89 u32 LE, verified by dumping PMCF1.DAT):
  i=0        mass (kg, fixed-16.16)
  i=19..59   torque curve, 41 points idle->redline (Nm, fixed-16.16)   McLaren: 440..680(peak)..100
  i=60       engine redline (rpm, RAW int)         -- left at the working value
  i=61       maximum velocity (m/s, fixed-16.16)   -- the ~190 mph cap
Edits both loose copies (Sim/CarData + CarModel/pc). Reversible via .pm12bak snapshots.

    python tune_pfile.py apply | revert | status
"""
import struct, sys, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GAME = ROOT / "Need For Speed II SE"
FILES = [GAME / "GAMEDATA/Sim/CarData/PM12.DAT", GAME / "GAMEDATA/CarModel/pc/PM12.DAT"]

MASS_I, MASS = 0, int(round(1800 * 65536))          # kg (heavier than the ~1540 real weight, for a more planted feel)
TORQUE_LO, TORQUE_HI = 19, 59                        # 41-point torque curve
REDLINE_I, REDLINE = 60, 6000                        # raw int rpm (left as the working value)
MAXVEL_I, MAXVEL = 61, int(round(85 * 65536))        # m/s fixed-16.16 (~190 mph)

# Real Lamborghini 5.7 V12 torque (Nm) over the 41-point idle->redline axis. Control points pin the
# shape: strong low end (~420), broad plateau to the 580 Nm peak near the middle, then a gentle
# falloff that still holds ~500 Nm up top -- a flat, torquey V12, not the McLaren's peaky silhouette
# that collapses to 100 Nm at the top. 580 Nm peak matches the real engine's 580 Nm / 428 lb-ft.
TORQUE_CPS = [(0, 420), (8, 500), (16, 555), (24, 578), (28, 580), (32, 570), (36, 538), (40, 500)]


def _interp(cps, x):
    for i in range(len(cps) - 1):
        (x0, y0), (x1, y1) = cps[i], cps[i + 1]
        if x0 <= x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return cps[-1][1]


def _curve():
    return [int(round(_interp(TORQUE_CPS, k) * 65536)) for k in range(TORQUE_HI - TORQUE_LO + 1)]


def _tune(d):
    d = bytearray(d)
    struct.pack_into("<I", d, MASS_I * 4, MASS)
    for k, v in enumerate(_curve()):
        struct.pack_into("<I", d, (TORQUE_LO + k) * 4, v)
    struct.pack_into("<I", d, REDLINE_I * 4, REDLINE)
    struct.pack_into("<I", d, MAXVEL_I * 4, MAXVEL)
    return bytes(d)


def apply():
    for f in FILES:
        if not f.exists():
            raise SystemExit("missing %s (run install_m12.py)" % f)
        bak = f.with_suffix(f.suffix + ".pm12bak")
        if not bak.exists():
            shutil.copyfile(f, bak)                  # snapshot clean McLaren-clone baseline
        f.write_bytes(_tune(bak.read_bytes()))       # always re-tune from the clean baseline
    print("PM12.DAT: real V12 torque curve (peak 580 Nm, broad/flat), mass %d kg, top ~190 mph; gearing untouched" % (MASS // 65536))


def revert():
    for f in FILES:
        bak = f.with_suffix(f.suffix + ".pm12bak")
        if bak.exists():
            shutil.copyfile(bak, f); print("restored", f.name)
        else:
            print("no backup for", f.name)


def status():
    for f in FILES:
        if not f.exists():
            print("  missing", f); continue
        d = f.read_bytes()
        mass = struct.unpack_from("<I", d, MASS_I * 4)[0] / 65536.0
        peak = max(struct.unpack_from("<I", d, i * 4)[0] for i in range(TORQUE_LO, TORQUE_HI + 1)) / 65536.0
        rl = struct.unpack_from("<I", d, REDLINE_I * 4)[0]
        mv = struct.unpack_from("<I", d, MAXVEL_I * 4)[0] / 65536.0
        print("  %-22s mass=%.0f kg  torque_peak=%.0f Nm  redline=%d  maxvel=%.0f m/s (%.0f mph)"
              % (f.parent.name + "/" + f.name, mass, peak, rl, mv, mv * 2.237))


def main():
    {"apply": apply, "revert": revert, "status": status}[sys.argv[1] if len(sys.argv) > 1 else "status"]()


if __name__ == "__main__":
    raise SystemExit(main())
