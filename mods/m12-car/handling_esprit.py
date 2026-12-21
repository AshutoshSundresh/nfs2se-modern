#!/usr/bin/env python3
"""Give the Vector M12 the Lotus Esprit V8's handling (grip / steering / brakes), keeping its own
engine and gearing.

The P-file (PM12.DAT, 89 u32 LE) is the authoritative per-car performance file. Its fields split
into engine/gearing vs handling (verified by diffing PESPR.DAT against PMCF1.DAT):
  i=0            mass                         (engine identity -- KEEP M12's)
  i=1..10        gear count + per-gear speeds (gearing            -- KEEP M12's)
  i=11..18       drive-ratio / grip-bias block (FrontDriveRatio/FrontGripBias/LAGrip) -- HANDLING
  i=19..59       torque curve                 (engine            -- KEEP M12's)
  i=60           redline                      (engine            -- KEEP M12's)
  i=61           max velocity                 (engine            -- KEEP M12's)
  i=62..88       grip / steering / brake / downforce scalars      -- HANDLING

This copies ONLY the two handling blocks (11..18 and 62..88) from the Esprit's P-file into the
M12's, so the M12 grips, steers, and brakes like the Esprit V8 while still having the M12's weight,
torque curve, redline, top speed, and 5-speed. Edits both PM12.DAT copies. Reversible via .hdlbak.

Run AFTER tune_pfile.py (engine) -- order independent, different fields.

    python handling_esprit.py apply | revert | status
"""
import struct, sys, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GAME = ROOT / "Need For Speed II SE"
SRC = GAME / "GAMEDATA/Sim/CarData/PESPR.DAT"                 # Lotus Esprit V8 donor
DST = [GAME / "GAMEDATA/Sim/CarData/PM12.DAT", GAME / "GAMEDATA/CarModel/pc/PM12.DAT"]

HANDLING_IDX = list(range(11, 19)) + list(range(62, 89))     # the two handling blocks


def apply():
    src = SRC.read_bytes()
    if len(src) < 89 * 4:
        raise SystemExit("PESPR.DAT too small (%d)" % len(src))
    for f in DST:
        if not f.exists():
            raise SystemExit("missing %s (run install_m12.py)" % f)
        bak = f.with_suffix(f.suffix + ".hdlbak")
        if not bak.exists():
            shutil.copyfile(f, bak)                          # one-time pre-handling snapshot (for revert)
        d = bytearray(f.read_bytes())                        # overlay onto the CURRENT P-file so tune_pfile's
        for i in HANDLING_IDX:                               # mass/torque are kept; idempotent (same fields)
            d[i * 4:i * 4 + 4] = src[i * 4:i * 4 + 4]
        f.write_bytes(bytes(d))
    print("PM12.DAT: handling (grip/steering/brakes, fields 11-18 + 62-88) copied from Esprit V8; engine/gearing kept")


def revert():
    for f in DST:
        bak = f.with_suffix(f.suffix + ".hdlbak")
        if bak.exists():
            shutil.copyfile(bak, f); print("restored", f.name)
        else:
            print("no backup for", f.name)


def status():
    src = SRC.read_bytes()
    for f in DST:
        if not f.exists():
            print("  missing", f); continue
        d = f.read_bytes()
        match = all(d[i * 4:i * 4 + 4] == src[i * 4:i * 4 + 4] for i in HANDLING_IDX)
        print("  %-22s handling==Esprit: %s" % (f.parent.name + "/" + f.name, match))


def main():
    {"apply": apply, "revert": revert, "status": status}[sys.argv[1] if len(sys.argv) > 1 else "status"]()


if __name__ == "__main__":
    raise SystemExit(main())
