#!/usr/bin/env python3
"""Add the Vector badge (vec5 / vecd) to MAIN.QFS for the Vector M12's car-setup emblem.

The car-setup screen draws the selected car's emblem as "<prefix>5", prefix = off_409F38[66 + carIndex]
(exe sub_40B6C4). The 16th car (M12, index 15) overflows onto slot 81 = "tko" (knockout). The exe side
(mods/roster/patch_roster.py step 13) substitutes the "vec" prefix for that car only.

Input: assets/vector_badge.png (vec5) and assets/vector_badge_dim.png (vecd), RGBA. Each entry is a 16-byte
image header (code 0x7b, palette offset, w, h, position), w*h indices and a code-0x2a palette of 256 BGRA
colours. apply replaces existing vec5/vecd entries. If track 9 is installed, reinstall it afterwards
(install_track.py revert, this script, install_track.py), because its backup holds a copy of MAIN.QFS.

    python install_m12_logo.py apply | revert | status
"""
from __future__ import annotations
import sys, struct, shutil
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
QFS  = ROOT / "Need For Speed II SE" / "FEDATA" / "PC" / "ART" / "MAIN.QFS"
BAK  = QFS.with_suffix(".QFS.m12logo.bak")
ASSETS = Path(__file__).resolve().parent / "assets"
CENTRE = (548, 67)          # emblem centre on the 640x480 screen
sys.path.insert(0, str(ROOT / "mods/class-d/tools"))
sys.path.insert(0, str(ROOT / "mods/new-track"))
from qfs import qfs_decompress            # noqa: E402
from install_track import indexed         # noqa: E402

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

def _make():
    v5 = Image.open(ASSETS / "vector_badge.png").convert("RGBA")
    vd = Image.open(ASSETS / "vector_badge_dim.png").convert("RGBA")
    x, y = CENTRE[0] - v5.width // 2, CENTRE[1] - v5.height // 2
    return indexed(v5, x, y), indexed(vd, x, y)

def apply():
    fsh = bytearray(qfs_decompress(QFS.read_bytes()))
    if fsh[:4] != b"SHPI": raise SystemExit("MAIN.QFS not SHPI")
    num, tag, ents = _dir(fsh)
    e5, ed = _make()
    offs = sorted({o for _, o in ents})
    seg = {o: bytes(fsh[o:(offs[i+1] if i+1 < len(offs) else len(fsh))]) for i, o in enumerate(offs)}
    names = [n for n, _ in ents]; existing = {n.rstrip(b"\x00 ") for n in names}
    art = {b"vec5": e5, b"vecd": ed}
    for n, o in ents:
        if n in art: seg[o] = art[n] + bytes(-len(art[n]) % 4)
    new = [(nm, blob) for nm, blob in art.items() if nm not in existing]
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
    print("M12 badge installed: vec5 + vecd in MAIN.QFS")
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
