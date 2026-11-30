#!/usr/bin/env python3
"""Replace the Class-D 'clsd' card in MAIN.QFS with clsd_3car_preview.png, built with the same
black-border flood-cutout + feathered graded-alpha as the M12 'carg' card, so it blends into the
menu background instead of being a hard black rectangle. Reversible via MAIN.QFS.clsdfeather.bak.

    python feather_clsd.py apply | revert | status
"""
import sys, struct, shutil, importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QFS  = ROOT / "Need For Speed II SE" / "FEDATA" / "PC" / "ART" / "MAIN.QFS"
BAK  = QFS.with_suffix(".QFS.clsdfeather.bak")
SRC  = Path(__file__).resolve().parent / "clsd_3car_preview.png"
sys.path.insert(0, str(ROOT / "mods/class-d/tools"))
from qfs import qfs_decompress            # noqa: E402
_spec = importlib.util.spec_from_file_location("m12inj", ROOT / "mods/m12-car/install_mainqfs.py")
m12 = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(m12)

def _alpha_levels(fsh, off):
    palrel = fsh[off+1] | (fsh[off+2] << 8) | (fsh[off+3] << 16)
    pal = fsh[off+palrel+16: off+palrel+16 + 256*4]
    return len(set(pal[i*4+3] for i in range(256)))

def apply():
    fsh = bytearray(qfs_decompress(QFS.read_bytes()))
    if fsh[:4] != b"SHPI": raise SystemExit("MAIN.QFS not SHPI")
    num, tag, ents = m12._parse_dir(fsh)
    nm = {bytes(n).decode("latin1"): o for n, o in ents}
    for need in ("clsd", "clsa"):
        if need not in nm: raise SystemExit("no %s card in MAIN.QFS" % need)
    co = nm["clsa"]; palrel = fsh[co+1] | (fsh[co+2] << 8) | (fsh[co+3] << 16)
    ref_hdr = bytes(fsh[co:co+16]); ref_palhdr = bytes(fsh[co+palrel:co+palrel+16])
    ref_alpha = fsh[co+palrel+16+3]
    new = m12._build_entry(str(SRC), ref_hdr, ref_palhdr, ref_alpha, feather_radius=7.5)  # smoother cut
    offs = sorted(o for _, o in ents)
    o0 = nm["clsd"]; o1 = min([o for o in offs if o > o0], default=len(fsh))
    delta = len(new) - (o1 - o0)
    out = bytearray(b"SHPI") + struct.pack("<I", 0) + struct.pack("<I", num) + tag
    for name, off in ents:
        out += bytes(name) + struct.pack("<I", off + (delta if off > o0 else 0))
    out += bytes(fsh[16+num*8:o0]) + new + bytes(fsh[o1:])
    struct.pack_into("<I", out, 4, len(out))
    if not BAK.exists(): shutil.copyfile(QFS, BAK)
    QFS.write_bytes(m12._qfs_compress_stored(bytes(out)))
    print("clsd -> clsd_3car_preview.png with feathered cutout (size delta %+d)" % delta)
    status()

def revert():
    if BAK.exists(): shutil.copyfile(BAK, QFS); print("MAIN.QFS restored from", BAK.name)
    else: print("no backup", BAK.name)

def status():
    fsh = bytearray(qfs_decompress(QFS.read_bytes()))
    _, _, ents = m12._parse_dir(fsh); nm = {bytes(n).decode("latin1"): o for n, o in ents}
    for c in ("clsd", "carg"):
        if c in nm: print("  %s alpha levels: %d" % (c, _alpha_levels(fsh, nm[c])))

if __name__ == "__main__":
    {"apply": apply, "revert": revert, "status": status}[sys.argv[1] if len(sys.argv) > 1 else "status"]()
