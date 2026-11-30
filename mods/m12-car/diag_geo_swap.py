#!/usr/bin/env python3
"""DIAGNOSTIC (reversible): temporarily give carType 15's "m12.geo" the McLaren's model+collision
(mcf1.geo) data, WITHOUT changing carType/physics/anything else. Purpose: isolate the "flies into
the air on any light touch" bug.

  * If the flying STOPS with McLaren geo  -> the cause is the M12's CarEditor-format model collision
    (an asset problem -> fix/convert m12.geo).
  * If it STILL flies                     -> the cause is a carType-15-indexed collision table in the
    exe (OOB at [15]) -> code fix (extend the table).

The M12 will LOOK like a McLaren during this test only. Revert restores the real M12 model.

    python diag_geo_swap.py apply | revert | status
"""
from __future__ import annotations
import struct, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VIV  = ROOT / "Need For Speed II SE/GAMEDATA/Sim/CarData/CARDATA.VIV"
BAK  = VIV.with_suffix(".VIV.diagbak")

def _be(x): return struct.pack(">I", x)
def _parse(d):
    if d[:4] != b"BIGF": raise SystemExit("CARDATA.VIV not BIGF")
    n = struct.unpack_from(">I", d, 8)[0]; off = 16; out = []
    for _ in range(n):
        o, s = struct.unpack_from(">II", d, off); off += 8
        e = d.index(b"\x00", off); nm = d[off:e]; off = e + 1
        out.append([nm, d[o:o+s]])
    return out
def _build(entries):
    datastart = 16 + sum(8 + len(nm) + 1 for nm, _ in entries)
    cur = datastart; tbl = bytearray()
    for nm, data in entries:
        tbl += _be(cur) + _be(len(data)) + nm + b"\x00"; cur += len(data)
    out = bytearray(b"BIGF") + _be(cur) + _be(len(entries)) + _be(datastart) + tbl
    for _nm, data in entries: out += data
    return bytes(out)

def apply():
    ents = _parse(VIV.read_bytes())
    mcf1 = next((data for nm, data in ents if nm.lower() == b"mcf1.geo"), None)
    if mcf1 is None: raise SystemExit("mcf1.geo not in VIV")
    m12 = next((e for e in ents if e[0].lower() == b"m12.geo"), None)
    if m12 is None: raise SystemExit("m12.geo not in VIV")
    if m12[1] == mcf1: print("already swapped (m12.geo == mcf1.geo)"); return
    if not BAK.exists(): shutil.copyfile(VIV, BAK)
    m12[1] = mcf1
    VIV.write_bytes(_build(ents))
    print("DIAG: m12.geo data -> mcf1.geo (McLaren model+collision). Race the M12; does it still fly on contact?")
    status()

def revert():
    if BAK.exists(): shutil.copyfile(BAK, VIV); BAK.unlink(); print("reverted m12.geo to the real M12 model")
    else: print("no diag backup (nothing to revert)")

def status():
    ents = _parse(VIV.read_bytes())
    mcf1 = next((data for nm, data in ents if nm.lower() == b"mcf1.geo"), None)
    m12  = next((data for nm, data in ents if nm.lower() == b"m12.geo"), None)
    print("  m12.geo currently = %s (%d bytes); McLaren-swapped=%s"
          % ("CarEditor M12" if m12[:4] == b"This" else "binary", len(m12), m12 == mcf1))

def main():
    {"apply": apply, "revert": revert, "status": status}[sys.argv[1] if len(sys.argv) > 1 else "status"]()

if __name__ == "__main__":
    raise SystemExit(main())
