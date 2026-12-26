"""EA images: .FSH bundles (SHPI) and .QFS, which is a compressed .FSH.

    python mods/lib/shpi.py list <file>
    python mods/lib/shpi.py extract <file> <folder>
"""
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

BITMAPS = {0x78, 0x7A, 0x7B, 0x7D, 0x7E, 0x7F}


def decompress(d):
    i = 2
    if d[0] & 0x01:            # large-file bit -> 4-byte sizes
        i += 4
    outlen = (d[i] << 16) | (d[i + 1] << 8) | d[i + 2]
    i += 3
    out = bytearray()
    n = len(d)
    while i < n:
        c = d[i]; i += 1
        if c < 0x80:                      # 0xxxxxxx : 2-byte form
            a = d[i]; i += 1
            nproc = c & 0x03
            out += d[i:i + nproc]; i += nproc
            cnt = ((c & 0x1C) >> 2) + 3
            ref = ((c & 0x60) << 3) + a + 1
            for _ in range(cnt):
                out.append(out[-ref])
        elif c < 0xC0:                    # 10xxxxxx : 3-byte form
            a = d[i]; b = d[i + 1]; i += 2
            nproc = (a >> 6) & 0x03
            out += d[i:i + nproc]; i += nproc
            cnt = (c & 0x3F) + 4
            ref = ((a & 0x3F) << 8) + b + 1
            for _ in range(cnt):
                out.append(out[-ref])
        elif c < 0xE0:                    # 110xxxxx : 4-byte form
            a = d[i]; b = d[i + 1]; e = d[i + 2]; i += 3
            nproc = c & 0x03
            out += d[i:i + nproc]; i += nproc
            cnt = ((c & 0x0C) << 6) + e + 5
            ref = ((c & 0x10) << 12) + (a << 8) + b + 1
            for _ in range(cnt):
                out.append(out[-ref])
        elif c < 0xFC:                    # 111xxxxx : literal run
            cnt = ((c & 0x1F) << 2) + 4
            out += d[i:i + cnt]; i += cnt
        else:                             # 1111110x..: final literal 0-3
            cnt = c & 0x03
            out += d[i:i + cnt]; i += cnt
            break
    return bytes(out[:outlen])


def compress(d):
    """The game's compressed format, but with everything stored as is."""
    out = bytearray(b"\x10\xFB" + len(d).to_bytes(3, "big"))
    whole = len(d) & ~3
    for i in range(0, whole, 112):
        part = d[i:min(i + 112, whole)]
        out.append(0xE0 | (len(part) - 4) >> 2)
        out += part
    out.append(0xFC | len(d) - whole)
    return bytes(out + d[whole:])


def load(path):
    """The uncompressed SHPI bytes of a .FSH or .QFS."""
    d = path.read_bytes()
    if d[0] in (0x10, 0x11) and d[1] == 0xFB:
        d = decompress(d)
    if d[:4] != b"SHPI":
        raise SystemExit(f"{path.name} is not an SHPI file")
    return d


def entries(d):
    """[(name, offset)] in file order. Several names can share an offset."""
    return [(d[16 + i * 8:20 + i * 8], struct.unpack_from("<I", d, 20 + i * 8)[0])
            for i in range(struct.unpack_from("<I", d, 8)[0])]


def palette(d, off):
    """The colour table at `off` as RGBA, or None if it is something else."""
    code, n, at = d[off] & 0x7F, struct.unpack_from("<H", d, off + 4)[0], off + 16
    if code == 0x2A:
        return np.frombuffer(d, np.uint8, n * 4, at).reshape(n, 4)[:, [2, 1, 0, 3]]
    if code in (0x22, 0x24):
        a = np.frombuffer(d, np.uint8, n * 3, at).reshape(n, 3)
        a = a if code == 0x24 else np.minimum(a.astype(int) * 4, 255)
        return np.column_stack([a, np.full(n, 255)]).astype(np.uint8)
    if code == 0x2D:
        return _rgba16(np.frombuffer(d, np.uint16, n, at), 0x7A)
    return None


def _rgba16(a, code):
    bits = {0x78: ((11, 5), (5, 6), (0, 5), None), 0x7A: ((10, 5), (5, 5), (0, 5), (15, 1)),
            0x7E: ((8, 4), (4, 4), (0, 4), (12, 4))}[code]
    a = a.astype(int)
    full = np.full(a.shape, 255)
    return np.stack([full if b is None else ((a >> b[0]) & ((1 << b[1]) - 1)) * 255 // ((1 << b[1]) - 1)
                     for b in bits], -1).astype(np.uint8)


def images(path):
    """{name: RGBA image} for every bitmap in the file."""
    d = load(path)
    ents = entries(d)
    shared = [p for p in (palette(d, off) for _, off in ents) if p is not None]
    out = {}
    for name, off in ents:
        code = d[off] & 0x7F
        w, h = struct.unpack_from("<2H", d, off + 4)
        if code not in BITMAPS or not w or not h:
            continue
        at, n = off + 16, w * h
        if code == 0x7B:
            pal, link = shared[-1] if shared else None, off
            while step := int.from_bytes(d[link + 1:link + 4], "little"):   # its own palette, if attached
                link += step
                if link + 16 > len(d):
                    break
                own = palette(d, link)
                if own is not None:
                    pal = own
                    break
            if pal is None:
                continue
            table = np.zeros((256, 4), np.uint8)
            table[:len(pal)] = pal[:256]
            px = table[np.frombuffer(d, np.uint8, n, at)]
        elif code == 0x7D:
            px = np.frombuffer(d, np.uint8, n * 4, at).reshape(n, 4)[:, [2, 1, 0, 3]]
        elif code == 0x7F:
            px = np.column_stack([np.frombuffer(d, np.uint8, n * 3, at).reshape(n, 3)[:, ::-1], np.full(n, 255, np.uint8)])
        else:
            px = _rgba16(np.frombuffer(d, np.uint16, n, at), code)
        out[name.decode("latin1").strip("\0 ")] = Image.fromarray(px.reshape(h, w, 4).astype(np.uint8), "RGBA")
    return out


def pos(x, y):
    return struct.pack("<4h", -x, -y, x, y)


def rgb565(im, x=0, y=0, keyed=False):
    a = np.asarray(im.convert("RGB")).astype(np.uint16)
    v = (a[..., 0] >> 3) << 11 | (a[..., 1] >> 2) << 5 | a[..., 2] >> 3
    if keyed:                       # pure black is transparent; keep dark pixels solid
        v[(v == 0) & (a.sum(2) > 0)] = 0x0020
    raw = v.astype("<u2").tobytes()
    out = b"\x78\0\0\0" + struct.pack("<HH", im.width, im.height) + pos(x, y) + raw
    return out + b"\0" * (-len(out) % 4)


def indexed(im, x, y, dither=True, photo=False):
    """photo: keep small areas of strong colour, such as lamps, instead of dithering them."""
    a = np.asarray(im.convert("RGBA"))
    alpha = a[..., 3]
    solid, soft = alpha >= 248, (alpha >= 6) & (alpha < 248)
    full = np.zeros((256, 4), np.uint8)         # entry 0 is fully transparent
    ix = np.zeros(alpha.shape, np.uint8)
    # solid pixels: 207 colours, dithered or not; edges and shadows: 48 colour and alpha pairs
    fill = np.where(solid[..., None], a[..., :3], a[solid][:, :3].mean(0).astype(np.uint8)).astype(np.uint8)
    if photo:
        base = Image.fromarray(fill).quantize(207, method=Image.Quantize.MAXCOVERAGE, kmeans=3)
    else:
        base = Image.fromarray(fill).quantize(207, method=Image.Quantize.MEDIANCUT)
    q = Image.fromarray(fill).quantize(palette=base, dither=3 * (dither and not photo))
    pal = np.frombuffer(base.palette.palette, np.uint8).reshape(-1, 3)[:207]
    full[1:1 + len(pal), :3], full[1:1 + len(pal), 3] = pal, 255
    ix[solid] = np.minimum(np.asarray(q)[solid], len(pal) - 1) + 1
    if soft.any():
        px4 = a[soft].astype(np.float64)
        cen = px4[np.argsort(px4[:, 3], kind="stable")][np.linspace(0, len(px4) - 1, 48).astype(int)]
        for _ in range(12):
            near = ((px4[:, None] - cen[None]) ** 2).sum(2).argmin(1)
            for k in range(48):
                if (near == k).any():
                    cen[k] = px4[near == k].mean(0)
        full[208:256] = cen.round().astype(np.uint8)
        ix[soft] = 208 + ((px4[:, None] - cen[None]) ** 2).sum(2).argmin(1)
    px = ix.tobytes()
    size = 16 + len(px)
    pad = -size % 4
    head = b"\x7B" + (size + pad).to_bytes(3, "little") + struct.pack("<HH", im.width, im.height) + pos(x, y)
    return (head + px + b"\0" * pad + b"\x2A\0\0\0" + struct.pack("<HHHHI", 256, 1, 256, 0, 0)
            + full[:, [2, 1, 0, 3]].tobytes())


def write(path, parts, tag=b"GIMX"):
    """parts: (names, bytes); several names can share one image."""
    flat = [(n, i) for i, (names, _) in enumerate(parts) for n in names]
    at = 16 + 8 * len(flat)
    offs = []
    for _, b in parts:
        offs.append(at)
        at += len(b)
    d = b"SHPI" + struct.pack("<II", at, len(flat)) + tag
    d += b"".join(n + struct.pack("<I", offs[i]) for n, i in flat) + b"".join(b for _, b in parts)
    path.write_bytes(compress(d))


def segments(path):
    """An existing file's images as (names, bytes), byte for byte."""
    d = load(path)
    names = {}
    for name, off in entries(d):
        names.setdefault(off, []).append(name)
    offs = sorted(names)
    return [(names[o], d[o:e]) for o, e in zip(offs, offs[1:] + [len(d)])], bytes(d[12:16])


def tags(*names):
    return [n.ljust(4).encode() for n in names]


def replace(parts, new):
    """Replace entries by name, keeping their order; new names go last."""
    new = dict(new)
    out = [(names, new.pop(names[0], data)) for names, data in parts]
    return out + [([name], data) for name, data in new.items()]


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ("list", "extract"):
        print(__doc__)
        return 2
    path = Path(sys.argv[2])
    if sys.argv[1] == "list":
        d = load(path)
        for name, off in entries(d):
            print("%-4s  type %02x  %dx%d" % (name.decode("latin1"), d[off] & 0x7F, *struct.unpack_from("<2H", d, off + 4)))
        return 0
    out = Path(sys.argv[3])
    out.mkdir(parents=True, exist_ok=True)
    for name, im in images(path).items():
        im.save(out / f"{path.stem}_{name}.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
