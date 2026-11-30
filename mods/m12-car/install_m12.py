#!/usr/bin/env python3
"""Install the Vector M12 car assets for carType 15 (the new 16th car).

The roster patch (mods/roster) adds carType 15 with code "M12". This installs the M12's DATA so
that code resolves to a real car:
  * CARDATA.VIV  += "m12.geo"  (model geometry, from the dumped M12.geo)
                 += "m12.dat"  (524-byte base physics; CLONED from mcf1.dat -- the dump's M12.qda
                                is 356-byte AI/handling data, not the base .dat, so we clone McLaren
                                base physics; the car looks like an M12 and drives like a McLaren)
  * CarModel/pc  += M12.QFS, M12A.QFS   (textures, from the dumped M12.qfs)
Geometry only ever lives inside CARDATA.VIV (there are no loose .geo), so the VIV is rebuilt with
the two new BIGF entries. Reversible via CARDATA.VIV.m12bak and deleting the QFS files.

Engine sound: DONE -- carType 15 loads its own sM12.bnk/oM12.bnk (a pitched-down, growly Diablo
V12 derived from the Italdesign Cala's Lamborghini engine). Banks: mods/m12-car/pitch_m12_audio.py;
exe redirect (FUN_00446951 carType-15 engine code -> "sM12"/"oM12"): mods/roster/patch_roster.py
step 8f. (The per-car engine code comes from FUN_00446951's s/o pools indexed by carType, NOT the
.DES -- the .DES is physics/handling only.)

    python install_m12.py apply | revert | status
"""
from __future__ import annotations
import struct, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GAME = ROOT / "Need For Speed II SE"
VIV  = GAME / "GAMEDATA/Sim/CarData/CARDATA.VIV"
PCDIR = GAME / "GAMEDATA/CarModel/pc"
SIMDIR = GAME / "GAMEDATA/Sim/CarData"
SRC_GEO = ROOT / "M12.geo"
SRC_QFS = ROOT / "M12.qfs"
NEW = [b"m12.geo", b"m12.dat"]

# The race-time per-car loader (exe FUN_00451002) builds "p<code>.dat" -> "pM12.dat" and opens it
# UNGUARDED via Udff_Opena; a missing file makes the open get (null,null) and the game aborts with
# "Udff_Opena - bad usage". These loose AI/driver files live next to the stock McLaren set. We clone
# the McLaren's P-files to PM12.* so the lookup resolves (and, since our base physics m12.dat is a
# McLaren clone, the driver/handling data matches). (Engine SOUND is separate -- see header note +
# mods/m12-car/pitch_m12_audio.py; the .DES is physics/handling only, it does NOT name the sound bank.)
PFILES = [
    (PCDIR,  "PMCF1.DAT", "PM12.DAT"),
    (PCDIR,  "PMCF1.DES", "PM12.DES"),
    (SIMDIR, "PMCF1.DAT", "PM12.DAT"),
    (SIMDIR, "PMCF1.DES", "PM12.DES"),
    (SIMDIR, "PMCF1.QDA", "PM12.QDA"),
]

def _be(x): return struct.pack(">I", x)
def _parse(d):
    if d[:4] != b"BIGF": raise SystemExit("CARDATA.VIV not BIGF")
    n = struct.unpack_from(">I", d, 8)[0]; off = 16; out = []
    for _ in range(n):
        o, s = struct.unpack_from(">II", d, off); off += 8
        e = d.index(b"\x00", off); nm = d[off:e]; off = e + 1
        out.append((nm, d[o:o+s]))
    return out
def _build(entries):
    datastart = 16 + sum(8 + len(nm) + 1 for nm, _ in entries)
    cur = datastart; tbl = bytearray()
    for nm, data in entries:
        tbl += _be(cur) + _be(len(data)) + nm + b"\x00"; cur += len(data)
    out = bytearray(b"BIGF") + _be(cur) + _be(len(entries)) + _be(datastart) + tbl
    for _nm, data in entries: out += data
    return bytes(out)

def _clone(ents, name):
    return next((data for nm, data in ents if nm.lower() == name), None)

def apply():
    for p in (VIV, SRC_GEO, SRC_QFS):
        if not p.exists(): raise SystemExit("missing: %s" % p)
    ents = _parse(VIV.read_bytes())
    have = {nm.lower() for nm, _ in ents}
    # The game loads a car's geometry/base-physics/AI-driver files from INSIDE CARDATA.VIV via its
    # archive handle (NOT loose from disk). The race-time loader opens "p<code>.dat" -> "pM12.dat"
    # UNGUARDED, so that entry MUST exist in the VIV or the game aborts "Udff_Opena - bad usage".
    #   m12.geo  = model geometry (from the dumped M12.geo)
    #   m12.dat  = 524B base physics, cloned from mcf1.dat (McLaren) -- dump has none of this size
    #   pm12.dat = 356B AI/driver file, cloned from pmcf1.dat (McLaren) -- the real crash fix
    want = [
        (b"m12.geo",  lambda: SRC_GEO.read_bytes(),          "dumped M12.geo"),
        (b"m12.dat",  lambda: _clone(ents, b"mcf1.dat"),     "clone mcf1.dat (base physics)"),
        (b"pm12.dat", lambda: _clone(ents, b"pmcf1.dat"),    "clone pmcf1.dat (AI/driver)"),
    ]
    added = []
    for nm, getter, desc in want:
        if nm in have: continue
        data = getter()
        if not data: raise SystemExit("cannot build %s (%s)" % (nm.decode(), desc))
        ents.append((nm, data)); added.append((nm.decode(), len(data), desc))
    if added:
        bak = VIV.with_suffix(".VIV.m12bak")
        if not bak.exists(): shutil.copyfile(VIV, bak)
        VIV.write_bytes(_build(ents))
        for nm, ln, desc in added:
            print("CARDATA.VIV += %s (%d bytes, %s)" % (nm, ln, desc))
    else:
        print("CARDATA.VIV: m12.geo/m12.dat/pm12.dat all present")
    for t in ("M12.QFS", "M12A.QFS"):
        dst = PCDIR / t
        shutil.copyfile(SRC_QFS, dst)
        print("CarModel/pc/%s written (%d bytes)" % (t, dst.stat().st_size))
    for d, src, dst in PFILES:
        s, t = d / src, d / dst
        if not s.exists(): raise SystemExit("missing donor P-file: %s" % s)
        shutil.copyfile(s, t)
        print("%s/%s <- %s (%d bytes)" % (d.name, dst, src, t.stat().st_size))
    status()

def revert():
    bak = VIV.with_suffix(".VIV.m12bak")
    if bak.exists(): shutil.copyfile(bak, VIV); print("CARDATA.VIV restored")
    for t in ("M12.QFS", "M12A.QFS"):
        p = PCDIR / t
        if p.exists(): p.unlink(); print("removed %s" % t)
    for d, _src, dst in PFILES:
        p = d / dst
        if p.exists(): p.unlink(); print("removed %s/%s" % (d.name, dst))

def status():
    ents = _parse(VIV.read_bytes())
    have = {nm.lower() for nm, _ in ents}
    print("  CARDATA.VIV: m12.geo=%s m12.dat=%s pm12.dat=%s (entries=%d)"
          % (b"m12.geo" in have, b"m12.dat" in have, b"pm12.dat" in have, len(ents)))
    print("  CarModel/pc/M12.QFS=%s  M12A.QFS=%s"
          % ((PCDIR/"M12.QFS").exists(), (PCDIR/"M12A.QFS").exists()))
    pf = all((d/dst).exists() for d, _s, dst in PFILES)
    print("  PM12 AI/driver files (p<code>.dat etc.): %s" % ("all present" if pf else "MISSING"))

def main():
    act = sys.argv[1] if len(sys.argv) > 1 else "status"
    {"apply": apply, "revert": revert, "status": status}[act]()
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
