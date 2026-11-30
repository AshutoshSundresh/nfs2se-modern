#!/usr/bin/env python3
"""Tune the Vector M12's base physics (m12.dat inside CARDATA.VIV), in place and reversibly.

m12.dat is a clone of the McLaren F1's base physics (mcf1.dat), so the M12 currently drives like a
McLaren: too fast (McLaren F1 in-game ~240 mph, redline 7500 rpm). The real Vector M12 (Lamborghini
5.7 V12, 492 bhp, ~189 mph, 0-60 ~4.8 s) is slower. `.dat` field map (524 B = 131 LE u32), derived by
diffing stock cars:  off 0x04 = engine redline (rpm * 65536: McLaren 7500, Mustang 7000, GT90 6300);
off 0x08..0x1c = gear ratios; off 0x24.. = torque/power curve.

FIRST PASS: lower the redline so top speed lands near the M12's ~190 mph (the game's top speed tracks
redline x top gear). Acceleration/handling can be tuned next from drive feel. In-place 4-byte edit
(same size, no VIV rebuild); reversible via the .m12physbak snapshot of the 4 bytes.

    python tune_physics.py apply | revert | status
"""
from __future__ import annotations
import struct, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VIV  = ROOT / "Need For Speed II SE/GAMEDATA/Sim/CarData/CARDATA.VIV"
BAK  = VIV.with_suffix(".VIV.m12physbak")        # legacy: 4-byte redline snapshot
FULLBAK = VIV.with_suffix(".VIV.m12datbak")      # full m12.dat snapshot (accel tune)
REDLINE_OFF = 0x04
M12_REDLINE = 6000 * 65536      # ~190 mph (McLaren clone was 7500 -> ~240)

# TOP SPEED: governed by the per-gear top speeds (i=2..7 = 0x08..0x1c, m/s fixed-16.16); the top gear
# (i=7 = 105.63 m/s = 236 mph) is copied straight to the live car at obj+0x3e4 -- the REDLINE does NOT
# cap it (confirmed by Frida). Scale all 6 gears uniformly (= shorter final drive, keeps the ratio
# spread) so the top gear lands at ~85 m/s = ~190 mph (the real M12's ~189 mph).
TOPSPEED_SCALE = 0.805           # 105.63 -> ~85 m/s (~190 mph)
GEAR_LO, GEAR_HI = 2, 7
# ACCELERATION: the Vector M12 (Lamborghini 5.7 V12, 492 bhp, ~1540 kg = ~0.32 hp/kg) has far less
# power-to-weight than the McLaren F1 clone (627 bhp, ~1138 kg = ~0.55 hp/kg). The base .dat holds two
# torque/accel curves (u32 fixed-16.16): SIM block ~i=9..61 and ARCADE block ~i=67..118. Scale every
# large curve entry (index 9..118, fixed value > 50 so the 0.8/1.0 grip+control SCALARS stay) by ACCEL.
# (Shorter gearing above raises accel, so this offsets it back toward a Diablo, not a McLaren.)
ACCEL_SCALE  = 0.82
ACCEL_LO, ACCEL_HI = 9, 118
ACCEL_MIN_RAW = 50 * 65536      # only scale genuine curve magnitudes, not small coefficients

def _find(d, name=b"m12.dat"):
    n = struct.unpack_from(">I", d, 8)[0]; off = 16
    for _ in range(n):
        o, s = struct.unpack_from(">II", d, off); off += 8
        e = d.index(b"\x00", off); nm = d[off:e]; off = e + 1
        if nm.lower() == name: return o, s
    raise SystemExit("m12.dat not in CARDATA.VIV (run install_m12.py first)")

def apply():
    d = bytearray(VIV.read_bytes())
    o, s = _find(d)
    if not FULLBAK.exists():
        FULLBAK.write_bytes(d[o:o+s])                        # snapshot the whole McLaren-clone m12.dat
    d[o:o+s] = FULLBAK.read_bytes()                          # re-tune from the clean baseline (idempotent)
    # redline (rev range)
    struct.pack_into("<I", d, o+REDLINE_OFF, M12_REDLINE)
    # top speed: scale the 6 per-gear top speeds uniformly
    topg = None
    for i in range(GEAR_LO, GEAR_HI+1):
        raw = struct.unpack_from("<I", d, o+i*4)[0]
        struct.pack_into("<I", d, o+i*4, int(round(raw * TOPSPEED_SCALE)))
        topg = int(round(raw * TOPSPEED_SCALE))
    # acceleration: scale the torque/accel curve magnitudes down
    scaled = 0
    for i in range(ACCEL_LO, ACCEL_HI+1):
        raw = struct.unpack_from("<I", d, o+i*4)[0]
        if raw > ACCEL_MIN_RAW:
            struct.pack_into("<I", d, o+i*4, int(round(raw * ACCEL_SCALE)))
            scaled += 1
    VIV.write_bytes(d)
    print("m12.dat: redline %d rpm; gears x%.3f (top gear -> %.1f m/s = %.0f mph); accel curves x%.2f (%d)"
          % (M12_REDLINE//65536, TOPSPEED_SCALE, topg/65536.0, topg/65536.0*2.237, ACCEL_SCALE, scaled))

def revert():
    if FULLBAK.exists():
        d = bytearray(VIV.read_bytes()); o, s = _find(d)
        d[o:o+s] = FULLBAK.read_bytes(); VIV.write_bytes(d); print("m12.dat restored (McLaren clone)")
    elif BAK.exists():
        d = bytearray(VIV.read_bytes()); o, _s = _find(d)
        d[o+REDLINE_OFF:o+REDLINE_OFF+4] = BAK.read_bytes(); VIV.write_bytes(d); print("m12.dat redline restored")
    else:
        print("no physics backup")

def status():
    d = VIV.read_bytes(); o, _s = _find(bytearray(d))
    cur = struct.unpack_from("<I", d, o+REDLINE_OFF)[0]
    print("  m12.dat redline: %d rpm (%s)" % (cur//65536, "tuned 6000" if cur == M12_REDLINE else "%d" % (cur//65536)))
    print("  accel tune backup: %s" % ("present" if FULLBAK.exists() else "none (not yet applied)"))

def main():
    {"apply": apply, "revert": revert, "status": status}[sys.argv[1] if len(sys.argv) > 1 else "status"]()

if __name__ == "__main__":
    raise SystemExit(main())
