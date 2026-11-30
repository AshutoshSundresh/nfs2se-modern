#!/usr/bin/env python3
"""Replace the Class-D menu badge (D5 highlighted + Dd dimmed) in MAIN.QFS with a custom design.

The race-class menu badges (A5/B5/C5/D5 highlighted, Ad/Bd/Cd/Dd dimmed) are 123x44 8-bit FSH
entries in FEDATA/PC/ART/MAIN.QFS (QFS/RefPack). The stock A/B/C use a holographic colour-cycling
palette (looks rainbow in a static export); this installs a clean FLAT-palette Class-D badge.

Input: mods/class-d/classd_badge.png -- a native-size (119x37) RGBA design authored on
template_classD_blank.png: a solid gold pill with the "D" and a car SILHOUETTE punched out to
transparent (alpha 0), exactly how the stock badges work (fre1..fref -- the number/car are cutouts,
not white paint). The design's OWN alpha is kept verbatim. Dd (dimmed) is auto-derived by darkening D5.

IMPORTANT (two things that each caused a crash/garbage earlier):
 * The game loads these badges by an EXACT 4-byte name compare and space-pads 2-char names, so the
   Class-D entries MUST be named "D5  "/"Dd  " (spaces), not "D5\0\0". (The exe hook flips the built
   name C5->D5 only when Class D is selected -- see mods/roster patch_roster.py step 12.)
 * The palette block MUST use code 0x2a = 256 x 4-byte BGRA (what the game reads for fre1..fref).
   Code 0x24 is 256 x 3-byte RGB; using it made the game misread our 4-byte palette -> rainbow.

Each entry = 16B header (code 0x7b, palrel=16+w*h, w, h, 8 hotspot bytes copied from fre3) + w*h index
bytes + 16B palette header (code 0x2a, 256x1) + 256 BGRA entries, quantised to <=256 (colour,alpha)
pairs (exact if few, nearest-merge otherwise). SHPI rebuilt in offset order, re-stored (RefPack stored).

Reversible via MAIN.QFS.classdbadge.bak.

    python install_classd_badge.py apply | revert | status
"""
from __future__ import annotations
import sys, struct, shutil
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
QFS  = ROOT / "Need For Speed II SE" / "FEDATA" / "PC" / "ART" / "MAIN.QFS"
BAK  = QFS.with_suffix(".QFS.classdbadge.bak")
SRC  = Path(__file__).resolve().parent / "classd_badge.png"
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
    num = struct.unpack_from("<I", fsh, 8)[0]; tag = fsh[12:16]
    return num, tag, [[fsh[16+i*8:16+i*8+4], struct.unpack_from("<I", fsh, 16+i*8+4)[0]] for i in range(num)]

def _entry_rgba(fsh, off):
    palrel = fsh[off+1] | (fsh[off+2]<<8) | (fsh[off+3]<<16); w, h = struct.unpack_from("<HH", fsh, off+4)
    px = fsh[off+16:off+16+w*h]; pb = off+palrel+16
    im = Image.new("RGBA", (w, h)); im.putdata([(fsh[pb+p*4+2], fsh[pb+p*4+1], fsh[pb+p*4], fsh[pb+p*4+3]) for p in px])
    return im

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
    # code 0x2a = 256 x 4-byte BGRA (the format the game reads for these menu badges, same as fre1..fref);
    # code 0x24 is 256 x 3-byte RGB -- using it made the game read our 4-byte palette as 3-byte -> rainbow.
    palhdr = bytes([0x2a, 0, 0, 0, 0, 1, 1, 0]) + bytes(8)
    paldata = b"".join(bytes([c[2], c[1], c[0], c[3]]) for c in pal)   # BGRA(+alpha)
    return hdr + bytes(indices) + palhdr + paldata, len(idx)

def _make_badges(fsh):
    num, tag, ents = _dir(fsh)
    byname = {n.rstrip(b"\x00 ").decode("latin1"): o for n, o in ents}
    # The design already carries its OWN cutout alpha (gold pill opaque; "D" + car punched to transparent;
    # outside transparent), authored at the native badge size on template_classD_blank.png. Keep it verbatim
    # -- do NOT borrow A5's pill mask or resize. The game draws these badges with the fre* family, so copy
    # the 8-byte hotspot/header from fre3 (the real Class-C badge) so Class D sits in the same place.
    d5 = Image.open(SRC).convert("RGBA")
    dd = Image.new("RGBA", d5.size)                                             # dimmed = darken RGB, keep alpha
    dd.putdata([(c[0]*45//100, c[1]*45//100, c[2]*45//100, c[3]) for c in d5.getdata()])
    misc8 = fsh[byname["fre3"]+8:byname["fre3"]+16]
    e5, n5 = _build_entry(d5, misc8); ed, nd = _build_entry(dd, misc8)
    return e5, ed, n5, nd

def apply():
    fsh = bytearray(qfs_decompress(QFS.read_bytes()))
    if fsh[:4] != b"SHPI": raise SystemExit("MAIN.QFS not SHPI")
    num, tag, ents = _dir(fsh)
    e5, ed, n5, nd = _make_badges(fsh)
    d5_off = next(o for n, o in ents if n.rstrip(b"\x00 ") == b"D5")
    dd_off = next(o for n, o in ents if n.rstrip(b"\x00 ") == b"Dd")
    offs = sorted({o for _, o in ents})
    seg = {}
    for i, o in enumerate(offs):
        seg[o] = bytes(fsh[o:(offs[i+1] if i+1 < len(offs) else len(fsh))])
    seg[d5_off] = e5; seg[dd_off] = ed
    newoff = {}; cur = 16 + num*8; blob = bytearray()
    for o in offs:
        newoff[o] = cur; blob += seg[o]; cur += len(seg[o])
    out = bytearray(b"SHPI") + struct.pack("<I", 0) + struct.pack("<I", num) + tag
    # The game looks up badge names by an EXACT 4-byte compare and appends spaces to 2-char names
    # (so Class D's built name becomes "D5  "). The stock class badges are space-padded ("A5  ".."C5  "),
    # but the pre-existing D5/Dd entries are NUL-padded ("D5\0\0") -> no match -> NULL deref -> crash.
    # Rename them to space-padded 4-byte names so the lookup finds them.
    for n, o in ents:
        s = n.rstrip(b"\x00 ")
        nm = (s + b"  ")[:4] if s in (b"D5", b"Dd") else n
        out += nm + struct.pack("<I", newoff[o])
    out += blob; struct.pack_into("<I", out, 4, len(out))
    if not BAK.exists(): shutil.copyfile(QFS, BAK)
    QFS.write_bytes(_stored(bytes(out)))
    print("Class-D badge installed: D5 (%d colours) + Dd (%d colours, dimmed) -> MAIN.QFS" % (n5, nd))
    status()

def revert():
    if BAK.exists(): shutil.copyfile(BAK, QFS); print("MAIN.QFS restored from", BAK.name)
    else: print("no backup", BAK.name)

def status():
    fsh = qfs_decompress(QFS.read_bytes())
    num, tag, ents = _dir(fsh)
    byname = {n.rstrip(b"\x00 ").decode("latin1"): o for n, o in ents}
    for b in ("D5", "Dd"):
        off = byname[b]; w, h = struct.unpack_from("<HH", fsh, off+4)
        print("  %s present @0x%x  %dx%d" % (b, off, w, h))

def main():
    {"apply": apply, "revert": revert, "status": status}[sys.argv[1] if len(sys.argv) > 1 else "status"]()

if __name__ == "__main__":
    raise SystemExit(main())
