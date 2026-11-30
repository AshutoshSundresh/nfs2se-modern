#!/usr/bin/env python3
"""Give the Class-D opponent option a real "class D" label in the modern build.

The opponent picker labels come from the root text.eng (the file the NFSIISE build actually loads --
12-byte records, string offset = u32 at rec*12+8, strings null-terminated, no length field). The
class-d asm points Class D at string id 0x15A (346), but that record is just " " in text.eng, so the
spinner shows blank (the real "class D" string only exists in the retail FEDATA/TEXT, which this
build doesn't read). Classes A/B/C are recs 124-126 = "class A"/"class B"/"class C", so we match that
lowercase style. "class D" (8 bytes incl NUL) is longer than the " " it replaces, so we append the
string at EOF and repoint rec 346's offset to it (the record table / other strings are untouched).

Reversible via text.eng.clsdstrbak.

    python install_clsd_string.py apply | revert | status
"""
from __future__ import annotations
import struct, shutil, sys
from pathlib import Path

GAME = Path(__file__).resolve().parents[2] / "Need For Speed II SE"
FILES = [GAME / "text.eng", GAME / "mix/text.eng"]
REC = 346                       # 0x15A: Class-D label id set by the class-d asm
NEW = b"class D\x00"            # matches recs 124-126 "class A/B/C" lowercase style

def _curstr(d, rec):
    o = struct.unpack_from("<I", d, rec*12+8)[0]
    return d[o:d.index(b"\x00", o)]

def apply():
    for p in FILES:
        if not p.is_file(): print("%s: not found, skip" % p.name); continue
        d = bytearray(p.read_bytes())
        if _curstr(d, REC) == b"class D":
            print("%s: rec %d already 'class D'" % (p.name, REC)); continue
        bak = p.with_suffix(p.suffix + ".clsdstrbak")
        if not bak.exists(): shutil.copyfile(p, bak)
        new_off = len(d)                                     # append at EOF
        d += NEW
        struct.pack_into("<I", d, REC*12+8, new_off)         # repoint rec 346 -> appended "class D"
        p.write_bytes(d)
        print("%s: rec %d -> 'class D' (appended @0x%x)" % (p.name, REC, new_off))
    status()

def revert():
    for p in FILES:
        bak = p.with_suffix(p.suffix + ".clsdstrbak")
        if bak.exists(): shutil.copyfile(bak, p); print("%s: reverted" % p.name)
        else: print("%s: no backup" % p.name)

def status():
    for p in FILES:
        if not p.is_file(): continue
        d = p.read_bytes()
        print("  %s: rec %d (Class-D label) = %r" % (p.name, REC, _curstr(d, REC).decode("latin1", "replace")))

def main():
    {"apply": apply, "revert": revert, "status": status}[sys.argv[1] if len(sys.argv) > 1 else "status"]()

if __name__ == "__main__":
    raise SystemExit(main())
