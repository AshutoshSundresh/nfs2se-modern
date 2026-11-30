#!/usr/bin/env python3
"""Inject the Vector M12 frontend art into FEDATA/PC/ART/MAIN.QFS (reversible).

Adds the 'carg' preview card (carType 15's car-select showcase) as a new SHPI/FSH entry, mirroring
the class-d 'clsd' card injection. The exe's card tables off_409E30/off_409E70 index [carType]; the
roster build wires index 15 -> "carg" so this image shows instead of the black placeholder.

  python install_mainqfs.py apply | revert | status

Backup: MAIN.QFS.m12bak. Reuses mods/class-d/tools/qfs.py for SHPI/RefPack.
"""
from __future__ import annotations
import sys, struct, shutil
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
GAME = ROOT / "Need For Speed II SE"
QFS  = GAME / "FEDATA/PC/ART/MAIN.QFS"
BAK  = QFS.with_suffix(".QFS.m12bak")
CARD = Path(__file__).resolve().parent / "assets" / "carg.png"
sys.path.insert(0, str(ROOT / "mods/class-d/tools"))
from qfs import qfs_decompress  # noqa: E402

NEWNAME = b"carg"
W, H = 306, 146

def _qfs_compress_stored(data: bytes) -> bytes:
    n = len(data)
    out = bytearray([0x10, 0xFB, (n >> 16) & 0xFF, (n >> 8) & 0xFF, n & 0xFF])
    whole = n - (n % 4); pos = 0
    while pos < whole:
        take = min(112, whole - pos)
        out.append(0xE0 | ((take - 4) >> 2)); out += data[pos:pos + take]; pos += take
    rem = n - pos
    out.append(0xFC | rem); out += data[pos:pos + rem]
    return bytes(out)

def _parse_dir(fsh):
    num = struct.unpack_from("<I", fsh, 8)[0]; tag = fsh[12:16]
    ents = []
    for i in range(num):
        o = 16 + i * 8
        ents.append([fsh[o:o+4], struct.unpack_from("<I", fsh, o+4)[0]])
    return num, tag, ents

def _build_entry(png, ref_hdr, ref_palhdr, ref_alpha, feather_radius=3.5):
    # The FSH card is 8-bit indexed with a 256-entry BGRA palette whose ALPHA byte the game honours
    # (stock cards use ~25-32 graded alpha levels for a soft edge that melts into the menu background).
    # The M12 art is a photo sitting on a hard black canvas, so a flat/opaque card looks like a sharp
    # black rectangle. We instead: (1) flood the edge-connected near-black MARGIN (not the photo's own
    # dark areas) and make it transparent; (2) GaussianBlur that mask to a feather so the photo edge
    # fades; (3) give each palette index the MEAN feather-alpha of the pixels that use it -> graded,
    # stock-like soft edges. ref_alpha scales the overall opacity of the opaque interior.
    import numpy as np
    from PIL import ImageFilter
    im = Image.open(png)
    # If the source already carries a real alpha channel (an authored card shape / cutout), USE it --
    # that is the intended mask and will not eat the picture's own dark areas. Otherwise (opaque art on
    # a black canvas, e.g. a mode-P photo) fall back to flooding the edge-connected near-black margin.
    content = None
    if im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info):
        a = np.asarray(im.convert("RGBA"))[:, :, 3]
        if (a < 128).any():
            content = a >= 128
            arr = np.asarray(im.convert("RGB"))
    if content is None:
        arr = np.asarray(im.convert("RGB"))
        dark = arr.max(axis=2) < 30                           # edge-connected near-black margin flood
        border = np.zeros_like(dark)
        border[0, :] |= dark[0, :]; border[-1, :] |= dark[-1, :]
        border[:, 0] |= dark[:, 0]; border[:, -1] |= dark[:, -1]
        for _ in range(max(W, H)):
            d = border.copy()
            d[1:, :] |= border[:-1, :]; d[:-1, :] |= border[1:, :]
            d[:, 1:] |= border[:, :-1]; d[:, :-1] |= border[:, 1:]
            d &= dark
            if int(d.sum()) == int(border.sum()): break
            border = d
        content = ~border
    assert arr.shape[:2] == (H, W), arr.shape
    # feather: blur the content mask so the boundary ramps 0..255 over a few px
    amask = Image.fromarray((content * 255).astype("uint8"), "L").filter(ImageFilter.GaussianBlur(radius=feather_radius))
    A = np.asarray(amask, dtype=np.float64) * (ref_alpha / 255.0)
    transp = A < 12
    q = Image.fromarray(arr, "RGB").quantize(colors=255, method=Image.MEDIANCUT, dither=Image.Dither.NONE)
    idx = np.asarray(q, dtype=np.uint8).astype(np.int32) + 1   # 1..255
    idx[transp] = 0                                            # 0 = fully transparent
    # per-index mean feather-alpha
    pala = np.full(256, float(ref_alpha)); pala[0] = 0.0
    flat = idx.ravel(); Af = A.ravel()
    for k in range(1, 256):
        m = flat == k
        if m.any(): pala[k] = float(Af[m].mean())
    pal = q.getpalette()[:255*3]; pal += [0]*(255*3-len(pal))
    paloff = 16 + W*H
    hdr = bytearray(ref_hdr)
    hdr[1] = paloff & 0xFF; hdr[2] = (paloff>>8) & 0xFF; hdr[3] = (paloff>>16) & 0xFF
    struct.pack_into("<HH", hdr, 4, W, H)
    coldata = bytearray(bytes((0, 0, 0, 0)))                  # index 0 = transparent (B,G,R,A)
    for i in range(255):
        r, g, b = pal[i*3], pal[i*3+1], pal[i*3+2]
        coldata += bytes((b, g, r, int(round(max(0, min(255, pala[i+1]))))))
    entry = bytes(hdr) + idx.astype(np.uint8).tobytes() + bytes(ref_palhdr) + bytes(coldata)
    if len(entry) % 16: entry += b"\x00" * (16 - len(entry) % 16)
    return entry

def apply():
    if not CARD.exists(): raise SystemExit("missing card art: %s (run make_card.py)" % CARD)
    raw = QFS.read_bytes()
    fsh = bytearray(qfs_decompress(raw))
    if fsh[:4] != b"SHPI": raise SystemExit("MAIN.QFS not SHPI after decompress")
    num, tag, ents = _parse_dir(fsh)
    names = {bytes(n).decode("latin1"): off for n, off in ents}
    if not BAK.exists(): shutil.copyfile(QFS, BAK)
    co = names["clsa"]                                   # reference 306x146 card format
    ref_hdr = bytes(fsh[co:co+16])
    palrel = fsh[co+1] | (fsh[co+2]<<8) | (fsh[co+3]<<16)
    ref_palhdr = bytes(fsh[co+palrel:co+palrel+16])
    ref_alpha = fsh[co+palrel+16+3]
    entry = _build_entry(CARD, ref_hdr, ref_palhdr, ref_alpha, feather_radius=7.5)
    if NEWNAME.decode() in names:
        # REPLACE the existing carg in place (don't disturb other entries, e.g. a feathered clsd)
        offs = sorted(o for _, o in ents)
        o0 = names[NEWNAME.decode()]; o1 = min([o for o in offs if o > o0], default=len(fsh))
        delta = len(entry) - (o1 - o0)
        out = bytearray(b"SHPI") + struct.pack("<I", 0) + struct.pack("<I", num) + tag
        for name, off in ents:
            out += bytes(name) + struct.pack("<I", off + (delta if off > o0 else 0))
        out += bytes(fsh[16+num*8:o0]) + entry + bytes(fsh[o1:])
        struct.pack_into("<I", out, 4, len(out))
        QFS.write_bytes(_qfs_compress_stored(bytes(out)))
        print("MAIN.QFS 'carg' card re-encoded in place (%d bytes)" % len(entry)); status(); return
    new_num = num + 1; shift = 8
    old_data_start = 16 + num*8
    body = bytes(fsh[old_data_start:])
    out = bytearray(b"SHPI") + struct.pack("<I", 0) + struct.pack("<I", new_num) + tag
    for name, off in ents:
        out += bytes(name) + struct.pack("<I", off + shift)
    new_off = old_data_start + shift + len(body)
    out += NEWNAME + struct.pack("<I", new_off)
    out += body + entry
    struct.pack_into("<I", out, 4, len(out))
    QFS.write_bytes(_qfs_compress_stored(bytes(out)))
    print("MAIN.QFS += 'carg' card (%d bytes entry); entries %d -> %d" % (len(entry), num, new_num))
    status()

def revert():
    if BAK.exists(): shutil.copyfile(BAK, QFS); print("MAIN.QFS restored from backup")
    else: print("no backup (%s)" % BAK.name)

def status():
    raw = QFS.read_bytes()
    fsh = qfs_decompress(raw)
    _, _, ents = _parse_dir(bytearray(fsh))
    names = [bytes(n).decode("latin1") for n, _ in ents]
    print("  MAIN.QFS entries=%d  carg present=%s" % (len(names), "carg" in names))

def main():
    {"apply": apply, "revert": revert, "status": status}[sys.argv[1] if len(sys.argv) > 1 else "status"]()

if __name__ == "__main__":
    raise SystemExit(main())
