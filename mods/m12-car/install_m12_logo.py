#!/usr/bin/env python3
"""Add a VECTOR manufacturer wordmark (vec5 / vecd) to MAIN.QFS for the Vector M12's dashboard emblem.

The car-setup screen draws the selected car's emblem as "<prefix>5", prefix = off_409F38[66 + carIndex]
(exe sub_40B6C4). The 16th car (M12, index 15) overflows onto slot 81 = "tko" (knockout), so its emblem
renders as the knockout logo tko5. The exe side (mods/roster/patch_roster.py step 13) overrides that one
slot with a "vec" prefix for car 15 only -- in the emblem-only code path loc_40BBBC, so the real knockout
mode badge is untouched. This script supplies the "vec5" art it then loads.

Input: mods/m12-car/assets/vector_wordmark.png -- an RGBA wordmark (opaque gold letters, transparent
elsewhere). Adds TWO new SHPI entries "vec5" (highlighted) + "vecd" (dim = darkened), each a 16B image
header (code 0x7b, palrel, w, h, 8 hotspot bytes copied from fzr5 (or tko5) so it sits in the emblem slot) + w*h
indices + a code-0x2a palette (256 x 4-byte BGRA -- the format the menu renderer honours incl. alpha).
Quantised to <=256 (colour,alpha) pairs. Names are exact 4 bytes "vec5"/"vecd". Reversible via backup.

    python install_m12_logo.py apply | revert | status
"""
from __future__ import annotations
import sys, struct, shutil
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
QFS  = ROOT / "Need For Speed II SE" / "FEDATA" / "PC" / "ART" / "MAIN.QFS"
BAK  = QFS.with_suffix(".QFS.m12logo.bak")
SRC  = Path(__file__).resolve().parent / "assets" / "vector_wordmark.png"
sys.path.insert(0, str(ROOT / "mods/class-d/tools"))
from qfs import qfs_decompress            # noqa: E402

def _stored(data: bytes) -> bytes:
    n = len(data); out = bytearray([0x10, 0xFB, (n>>16)&0xFF, (n>>8)&0xFF, n&0xFF])
    whole = n - (n % 4); pos = 0
    while pos < whole:
        take = min(112, whole - pos); out.append(0xE0 | ((take-4)>>2)); out += data[pos:pos+take]; pos += take
    rem = n - pos; out.append(0xFC | rem); out += data[pos:pos+rem]
    return bytes(out)

def _dir(fsh):
    num = struct.unpack_from("<I", fsh, 8)[0]; tag = bytes(fsh[12:16])
    return num, tag, [[bytes(fsh[16+i*8:16+i*8+4]), struct.unpack_from("<I", fsh, 16+i*8+4)[0]] for i in range(num)]

def _build_entry(rgba, misc8):
    w, h = rgba.size; pixels = list(rgba.getdata())
    pal = []; idx = {}; indices = bytearray()
    for p in pixels:
        if p in idx: indices.append(idx[p])
        elif len(pal) < 256: idx[p] = len(pal); indices.append(len(pal)); pal.append(p)
        else:
            best = min(range(len(pal)), key=lambda i: sum((pal[i][k]-p[k])**2 for k in range(4)))
            idx[p] = best; indices.append(best)
    while len(pal) < 256: pal.append((0, 0, 0, 0))
    palrel = 16 + w*h
    hdr = bytes([0x7b, palrel & 0xFF, (palrel>>8) & 0xFF, (palrel>>16) & 0xFF]) + struct.pack("<HH", w, h) + bytes(misc8)
    palhdr = bytes([0x2a, 0, 0, 0, 0, 1, 1, 0]) + bytes(8)
    paldata = b"".join(bytes([c[2], c[1], c[0], c[3]]) for c in pal)   # BGRA(+alpha)
    return hdr + bytes(indices) + palhdr + paldata, len(idx)

def _make(fsh):
    num, tag, ents = _dir(fsh)
    byname = {n.rstrip(b"\x00 ").decode("latin1"): o for n, o in ents}
    v5 = Image.open(SRC).convert("RGBA")
    vd = Image.new("RGBA", v5.size)
    vd.putdata([(c[0]*45//100, c[1]*45//100, c[2]*45//100, c[3]) for c in v5.getdata()])
    # hotspot/anchor: copy from fzr5 (a 122x45 car emblem, same size as our wordmark) so the wide
    # wordmark is anchored correctly in the emblem box. (tko5 is 85x85 -> anchored a 122-wide image too
    # far right and clipped it.) Fall back to tko5 if the dims don't match fzr5.
    src = "fzr5" if struct.unpack_from("<HH", fsh, byname["fzr5"]+4) == v5.size else "tko5"
    misc8 = fsh[byname[src]+8:byname[src]+16]
    e5, n5 = _build_entry(v5, misc8); ed, nd = _build_entry(vd, misc8)
    return e5, ed, n5, nd

def apply():
    fsh = bytearray(qfs_decompress(QFS.read_bytes()))
    if fsh[:4] != b"SHPI": raise SystemExit("MAIN.QFS not SHPI")
    num, tag, ents = _dir(fsh)
    e5, ed, n5, nd = _make(fsh)
    offs = sorted({o for _, o in ents})
    seg = {o: bytes(fsh[o:(offs[i+1] if i+1 < len(offs) else len(fsh))]) for i, o in enumerate(offs)}
    names = [n for n, _ in ents]; existing = {n.rstrip(b"\x00 ") for n in names}
    new = [(nm, blob) for nm, blob in ((b"vec5", e5), (b"vecd", ed)) if nm not in existing]
    if not new:
        print("m12-logo: vec5/vecd already present"); status(); return
    cnt = len(names) + len(new)
    cur = 16 + cnt*8; blob = bytearray(); newoff = {}
    for o in offs:
        newoff[o] = cur; blob += seg[o]; cur += len(seg[o])
    extra = []
    for nm, b in new:
        extra.append(cur); blob += b; cur += len(b)
    out = bytearray(b"SHPI") + struct.pack("<I", 0) + struct.pack("<I", cnt) + tag
    for n, o in ents: out += n + struct.pack("<I", newoff[o])
    for (nm, _), off in zip(new, extra): out += nm + struct.pack("<I", off)
    out += blob
    struct.pack_into("<I", out, 4, len(out))
    if not BAK.exists(): shutil.copyfile(QFS, BAK)
    QFS.write_bytes(_stored(bytes(out)))
    print("M12 logo installed: vec5 (%d colours) + vecd (%d colours) added to MAIN.QFS" % (n5, nd))
    status()

def revert():
    if BAK.exists(): shutil.copyfile(BAK, QFS); print("MAIN.QFS restored from", BAK.name)
    else: print("no backup", BAK.name)

def status():
    fsh = qfs_decompress(QFS.read_bytes())
    num, tag, ents = _dir(fsh)
    byname = {n.rstrip(b"\x00 ").decode("latin1"): o for n, o in ents}
    for b in ("vec5", "vecd"):
        if b in byname:
            off = byname[b]; w, h = struct.unpack_from("<HH", fsh, off+4)
            print("  %s present @0x%x  %dx%d" % (b, off, w, h))
        else: print("  %s MISSING" % b)

def main():
    {"apply": apply, "revert": revert, "status": status}[sys.argv[1] if len(sys.argv) > 1 else "status"]()

if __name__ == "__main__":
    raise SystemExit(main())
