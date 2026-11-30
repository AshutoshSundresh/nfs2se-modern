#!/usr/bin/env python3
"""Name the 16th car "Vector M12" in the frontend text the modern build actually loads.

The NFSIISE build loads "text.eng" from the game root (Wrapper.c files[]), NOT FEDATA/PC/TEXT/TEXT.MET.
In text.eng the car name id = 96 + carType (rec 96 "McLaren F1" .. rec 110 "FZR 2000"). carType 15
lands on the devs' placeholder slots: rec 111 "none" (car-select) and rec 112 "Secret Car" (results).
Both are car-15-specific (traffic "none" is rec 121), so:
  * rec 112 "Secret Car" (10 chars) -> "Vector M12" (10 chars), overwritten in place.
  * rec 111 "none" offset field repointed to rec 112's string, so the select also reads "Vector M12".
Each TEXT record is 12 bytes; the string offset is the u32 at rec*12+8. Reversible via .m12textbak.

    python install_text.py apply | revert | status
"""
from __future__ import annotations
import struct, shutil, sys
from pathlib import Path

GAME = Path(__file__).resolve().parents[2] / "Need For Speed II SE"
FILES = [GAME / "text.eng", GAME / "mix/text.eng"]   # root is the loaded one; mix kept in sync
REC_SELECT = 111          # "none"  (car-select name for carType 15)
REC_RESULT = 112          # "Secret Car" (results name for carType 15)
NEW = b"Vector M12\x00"   # 11 bytes; replaces "Secret Car\0" (also 11) in place
OLD = b"Secret Car"

def _off(d, rec): return struct.unpack_from("<I", d, rec*12+8)[0]

def apply():
    for p in FILES:
        if not p.is_file(): print("%s: not found, skip" % p.name); continue
        d = bytearray(p.read_bytes())
        o_res = _off(d, REC_RESULT); cur = bytes(d[o_res:d.index(b"\x00", o_res)])
        if cur == b"Vector M12":
            print("%s: already 'Vector M12'" % p.name); continue
        if cur != OLD:
            print("%s: rec %d = %r (expected %r), skip" % (p.name, REC_RESULT, cur, OLD)); continue
        bak = p.with_suffix(p.suffix + ".m12textbak")
        if not bak.exists(): shutil.copyfile(p, bak)
        d[o_res:o_res+len(NEW)] = NEW                        # rec 112 string -> "Vector M12"
        struct.pack_into("<I", d, REC_SELECT*12+8, o_res)   # rec 111 offset -> same string
        p.write_bytes(d)
        print("%s: rec %d 'Secret Car'->'Vector M12'; rec %d 'none'->same" % (p.name, REC_RESULT, REC_SELECT))
    status()

def revert():
    for p in FILES:
        bak = p.with_suffix(p.suffix + ".m12textbak")
        if bak.exists(): shutil.copyfile(bak, p); print("%s: reverted" % p.name)

def status():
    for p in FILES:
        if not p.is_file(): continue
        d = p.read_bytes()
        def s(rec):
            o = _off(d, rec); return d[o:d.index(b"\x00", o)].decode("latin1", "replace")
        print("  %s: select(rec%d)=%r results(rec%d)=%r" % (p.name, REC_SELECT, s(REC_SELECT), REC_RESULT, s(REC_RESULT)))

def main():
    {"apply": apply, "revert": revert, "status": status}[sys.argv[1] if len(sys.argv) > 1 else "status"]()

if __name__ == "__main__":
    raise SystemExit(main())
