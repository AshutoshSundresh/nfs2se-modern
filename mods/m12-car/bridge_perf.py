#!/usr/bin/env python3
"""Bridge the M12's performance DATA into the exe caves that actually drive it.

The M12 (carType 15) is force-driven by baked exe caves, not its car data -- so editing PM12.DAT in
CAREDIT or the tune scripts normally changes numbers the engine ignores for the M12. This closes that
gap: it reads the M12's PM12.DAT performance fields and writes the derived values into the two live
cave floats (top-speed cap + accel) that patch_roster bakes. After this, editing PM12.DAT (then
rebuilding) changes how the M12 accelerates and how fast it runs -- the data passes through.

Cave floats (baked by patch_roster, ASLR off so VAs are fixed):
  VCAP_F_VA 0x487780  float32 = top-speed cap (m/s * 65536)   <- PM12.DAT maxvel (field 61)
  VACC_F_VA 0x487784  float32 = accel gain fraction (0.875 was the hardcoded McLaren-level value)

Mappings:
  * top speed  : 1:1 from PM12.DAT maxvel (field 61, m/s fixed-16.16).
  * accel      : derived from power-to-weight. power ~ torque_peak * redline; p/w = that / mass.
                 ACC = 0.875 * (M12 p/w) / (McLaren p/w), clamped [0.35, 1.0]. The McLaren (PMCF1.DAT)
                 is the reference because the M12 cloned it and 0.875 was its baked (Class-A) accel, so
                 a car with the McLaren's p/w maps back to 0.875 and the heavier/less-torquey M12 maps
                 lower. Edit PM12.DAT torque/mass -> accel moves with it.

Handling/grip is NOT bridged yet (its governing field isn't located; inverse-inertia wasn't it).

Run AFTER patch_roster (it overwrites the two floats patch_roster baked). Idempotent.

    python bridge_perf.py apply [--exe <path>]   (also prints the derived values)
"""
from __future__ import annotations
import struct, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEF_EXE = ROOT / "Need For Speed II SE" / "nfs2se-modern.exe"
VCAP_F_VA = 0x487780            # float32 top-speed cap (m/s * 65536)
VACC_F_VA = 0x487784           # float32 accel gain fraction
ACC_REF = 0.875                # the McLaren-level baked accel (maps to McLaren p/w)
ACC_TRIM = 1.35                # overall accel feel dial (pure p/w gave 0.376 = too weak; 1.35 -> ~0.51)
ACC_LO, ACC_HI = 0.35, 1.0     # sane clamp so extreme data can't make it undrivable/overpowered


class PE:
    def __init__(self, data):
        self.d = bytearray(data)
        e = struct.unpack_from("<I", self.d, 0x3C)[0]
        assert self.d[e:e + 4] == b"PE\0\0", "not a PE"
        self.coff = e + 4
        self.nsec, = struct.unpack_from("<H", self.d, self.coff + 2)
        self.opt = self.coff + 20
        self.opt_size, = struct.unpack_from("<H", self.d, self.coff + 16)
        self.sec_tbl = self.opt + self.opt_size
        self.image_base, = struct.unpack_from("<I", self.d, self.opt + 28)

    def va2off(self, va):
        rva = va - self.image_base
        for i in range(self.nsec):
            o = self.sec_tbl + i * 40
            vsz, vrva, rsz, rptr = struct.unpack_from("<IIII", self.d, o + 8)
            if rptr and vrva <= rva < vrva + max(vsz, rsz):
                return rva - vrva + rptr
        raise ValueError("VA 0x%x not mapped" % va)


def _pw(dat: bytes):
    """power-to-weight proxy from a P-file: torque_peak(Nm) * redline(rpm) / mass(kg)."""
    mass = struct.unpack_from("<I", dat, 0)[0] / 65536.0
    torque_peak = max(struct.unpack_from("<I", dat, i * 4)[0] for i in range(19, 60)) / 65536.0
    redline = struct.unpack_from("<I", dat, 60 * 4)[0]
    maxvel = struct.unpack_from("<I", dat, 61 * 4)[0] / 65536.0
    return mass, torque_peak, redline, maxvel


def _derive(exe: Path):
    cd = exe.parent / "GAMEDATA" / "Sim" / "CarData"
    pm12 = cd / "PM12.DAT"
    pmcf1 = cd / "PMCF1.DAT"
    if not pm12.exists() or not pmcf1.exists():
        return None  # M12 not installed; leave patch_roster's baked defaults
    mass, tq, rl, maxvel = _pw(pm12.read_bytes())
    rmass, rtq, rrl, _ = _pw(pmcf1.read_bytes())
    pw = tq * rl / mass if mass else 0
    rpw = rtq * rrl / rmass if rmass else 1
    acc = max(ACC_LO, min(ACC_HI, ACC_REF * (pw / rpw) * ACC_TRIM if rpw else ACC_REF))
    return maxvel, acc, (mass, tq, rl, pw, rpw)


def apply(exe: Path):
    r = _derive(exe)
    if r is None:
        print("bridge_perf: PM12.DAT/PMCF1.DAT not found; skipped (M12 not installed)"); return
    maxvel, acc, (mass, tq, rl, pw, rpw) = r
    pe = PE(exe.read_bytes())
    cap_off = pe.va2off(VCAP_F_VA)
    acc_off = pe.va2off(VACC_F_VA)
    struct.pack_into("<f", pe.d, cap_off, maxvel * 65536.0)   # top-speed cap (raw-fixed)
    struct.pack_into("<f", pe.d, acc_off, acc)                # accel gain
    exe.write_bytes(bytes(pe.d))
    print("bridge_perf: M12 data -> caves  top=%.0f m/s (%.0f mph), accel=%.3f  "
          "[from torque %.0f Nm, mass %.0f kg, redline %d; p/w %.0f vs McLaren %.0f]"
          % (maxvel, maxvel * 2.237, acc, tq, mass, rl, pw, rpw))


def status(exe: Path):
    pe = PE(exe.read_bytes())
    cap = struct.unpack_from("<f", pe.d, pe.va2off(VCAP_F_VA))[0] / 65536.0
    acc = struct.unpack_from("<f", pe.d, pe.va2off(VACC_F_VA))[0]
    print("bridge_perf: exe caves  top=%.0f m/s (%.0f mph)  accel=%.3f" % (cap, cap * 2.237, acc))


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    exe = DEF_EXE
    if "--exe" in sys.argv:
        exe = Path(sys.argv[sys.argv.index("--exe") + 1])
    if not exe.exists():
        raise SystemExit("exe not found: %s" % exe)
    {"apply": apply, "status": status}.get(args[0] if args else "apply", lambda e: print("usage: apply|status"))(exe)


if __name__ == "__main__":
    main()
