#!/usr/bin/env python3
"""Tune the Vector M12's PERFORMANCE file PM12.DAT (the authoritative one).

The per-car loader loads base m12.dat THEN the P-file pM12.dat, and the P-file's values win for
top speed / mass / torque (editing the base alone did nothing -- confirmed in-game). PM12.DAT is a
byte-for-byte McLaren clone, so the M12 drives like a McLaren F1. It is M12-specific (loaded only for
carType 15), so editing it leaves the real McLaren untouched.

Field map (356 B = 89 u32 LE, from PMCF1.DES order + magnitudes):
  i=0  mass (kg, fixed-16.16)            = 1134   (McLaren) -> Vector M12 ~1540
  i=19..59 torque curve (41 entries)     peak ~680          -> x0.82 (492 vs 627 bhp)
  i=60 engine redline (rpm, RAW int)     = 7500             -> 6000
  i=61 maximum velocity (m/s, fixed)     = 104  (~233 mph)  -> 85  (~190 mph)  <- the real top-speed cap
Edits both loose copies (Sim/CarData + CarModel/pc). Reversible via .pm12bak snapshots.

    python tune_pfile.py apply | revert | status
"""
import struct, sys, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GAME = ROOT / "Need For Speed II SE"
FILES = [GAME / "GAMEDATA/Sim/CarData/PM12.DAT", GAME / "GAMEDATA/CarModel/pc/PM12.DAT"]

MASS_I, MASS = 0, int(round(1540 * 65536))
TORQUE_LO, TORQUE_HI, TORQUE_SCALE = 19, 59, 0.82
REDLINE_I, REDLINE = 60, 6000                 # raw integer rpm
MAXVEL_I, MAXVEL = 61, int(round(85 * 65536)) # m/s fixed-16.16  (~190 mph)

def _tune(d):
    d = bytearray(d)
    struct.pack_into("<I", d, MASS_I*4, MASS)
    for i in range(TORQUE_LO, TORQUE_HI+1):
        raw = struct.unpack_from("<I", d, i*4)[0]
        struct.pack_into("<I", d, i*4, int(round(raw * TORQUE_SCALE)))
    struct.pack_into("<I", d, REDLINE_I*4, REDLINE)
    struct.pack_into("<I", d, MAXVEL_I*4, MAXVEL)
    return bytes(d)

def apply():
    for f in FILES:
        if not f.exists(): raise SystemExit("missing %s (run install_m12.py)" % f)
        bak = f.with_suffix(f.suffix + ".pm12bak")
        if not bak.exists(): shutil.copyfile(f, bak)
        f.write_bytes(_tune(bak.read_bytes()))               # always re-tune from clean baseline
    print("PM12.DAT tuned: mass 1134->1540 kg, torque x%.2f, redline 6000, max vel -> 85 m/s (~190 mph)"
          % TORQUE_SCALE)

def revert():
    for f in FILES:
        bak = f.with_suffix(f.suffix + ".pm12bak")
        if bak.exists(): shutil.copyfile(bak, f); print("restored", f.name)
        else: print("no backup for", f.name)

def status():
    for f in FILES:
        if not f.exists(): print("  missing", f); continue
        d = f.read_bytes()
        mass = struct.unpack_from("<I", d, MASS_I*4)[0]/65536.0
        rl = struct.unpack_from("<I", d, REDLINE_I*4)[0]
        mv = struct.unpack_from("<I", d, MAXVEL_I*4)[0]/65536.0
        print("  %-22s mass=%.0f kg  redline=%d  maxvel=%.0f m/s (%.0f mph)"
              % (f.parent.name+"/"+f.name, mass, rl, mv, mv*2.237))

def main():
    {"apply": apply, "revert": revert, "status": status}[sys.argv[1] if len(sys.argv) > 1 else "status"]()

if __name__ == "__main__":
    raise SystemExit(main())
