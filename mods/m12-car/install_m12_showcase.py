#!/usr/bin/env python3
"""Install the Vector M12's Showcase art into the game's FEDATA/PC/ART tree.

The main-menu Showcase (car showroom) pulls four per-car asset sets, all indexed by a LINEAR
showcase index (see mods/showcase/patch_showcase.py, which adds the M12 as showcase car #12):
  * <car>.QFS          -- `back` 640x480 showroom backdrop + gnrl/mech/perf 361x143 stat-tab panels
  * SLD<car>[2..8].QFS -- up to 8 full-screen 640x480 slideshow frames (ART/SLIDES/)
  * HIS<mfr>.QFS       -- `back` 640x480 history collage + engl/fren/germ/itly/span/swed header words
  * <car>av.dct        -- the intro VIDEO (M12AV.DCT; the Video button plays it, wired in patch_showcase.py)

Showcase panels/backdrops are code 0x78 (16-bit RGB565, blk=0); the manufacturer badge frames are
code 0x7b (8-bit indexed). Rather than author SHPI files from
scratch we CLONE a donor car's QFS (McLaren) and swap the pixel data of the named entries in place,
preserving each entry's 16-byte header (hotspot/on-screen position). The M12 art matches the stock
dimensions (history header words are within a few px -> resized to the donor's exact w,h so the swap
stays a same-length, in-place replacement and the SHPI layout/offsets never move).

Art source: mods/m12-car/reference/{loading-splash,stat-tabs/vector_m12,slideshow/Vector_M12,history/Vector}.
Backups: each written QFS gets a <name>.m12scbak. Reversible via `revert`. Idempotent.

    python mods/m12-car/install_m12_showcase.py [apply|revert|status]
"""
from __future__ import annotations
import struct, sys, shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "textures"))
sys.path.insert(0, str(HERE.parent / "class-d" / "tools"))
import fsh  # noqa: E402

ROOT = HERE.parent.parent
ART = ROOT / "Need For Speed II SE" / "FEDATA" / "PC" / "ART"
SLIDES = ART / "SLIDES"
REF = HERE / "reference"
BAKSUF = ".m12scbak"


def _compress_stored(data: bytes) -> bytes:
    """Emit a game-readable RefPack (0x10FB) stream of literal runs only (no real compression)."""
    n = len(data)
    out = bytearray([0x10, 0xFB, (n >> 16) & 0xFF, (n >> 8) & 0xFF, n & 0xFF])
    whole = n - (n % 4); pos = 0
    while pos < whole:
        take = min(112, whole - pos)
        out.append(0xE0 | ((take - 4) >> 2)); out += data[pos:pos + take]; pos += take
    rem = n - pos
    out.append(0xFC | rem); out += data[pos:pos + rem]
    return bytes(out)


def _encode565(png: Path, w: int, h: int) -> bytes:
    import numpy as np
    from PIL import Image
    im = Image.open(png).convert("RGB")
    if im.size != (w, h):
        im = im.resize((w, h), Image.LANCZOS)
    a = np.asarray(im, np.uint16)
    v = ((a[:, :, 0] >> 3) << 11) | ((a[:, :, 1] >> 2) << 5) | (a[:, :, 2] >> 3)
    return v.astype("<u2").tobytes()


def _encode_idx8(png: Path, w: int, h: int):
    """Fit an RGBA badge into w x h (preserve aspect, centered, transparent pad) and return
    (index_bytes[w*h], palette_bgra[256*4]) for an 8-bit 0x7b entry. Index 255 = transparent
    (BGRA 0,0,0,0, matching the donor's transparent background); 0..254 are opaque quantized colours.
    These entries carry a per-entry attached palette, so BOTH the indices and the palette are swapped
    in place (same total length -> SHPI offsets unchanged)."""
    import numpy as np
    from PIL import Image
    im = Image.open(png).convert("RGBA")
    bb = im.split()[3].getbbox()          # crop away transparent margins so the badge fills the slot
    if bb:                                 # and its content centre lands on the slot's spin axis
        im = im.crop(bb)
    sw, sh = im.size
    scale = min(w / sw, h / sh) * 0.92     # big, but leave vertical room so it can sit lower
    nw, nh = max(1, round(sw * scale)), max(1, round(sh * scale))
    im = im.resize((nw, nh), Image.LANCZOS)
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    y = min((h - nh) // 2 + 4, h - nh)     # x stays on the spin axis; sit a touch lower
    canvas.paste(im, ((w - nw) // 2, y), im)
    arr = np.asarray(canvas)
    opaque = arr[..., 3] >= 128
    q = Image.fromarray(arr[..., :3], "RGB").quantize(colors=255, method=Image.MEDIANCUT)
    qidx = np.asarray(q)
    qpal = q.getpalette()[:255 * 3]
    idx = np.where(opaque, qidx, 255).astype(np.uint8)
    pal = bytearray(256 * 4)
    for i in range(255):
        r, g, b = qpal[i * 3], qpal[i * 3 + 1], qpal[i * 3 + 2]
        pal[i * 4:i * 4 + 4] = bytes((b, g, r, 255))          # BGRA, opaque
    pal[255 * 4:255 * 4 + 4] = bytes((0, 0, 0, 0))            # index 255 = transparent
    return idx.tobytes(), bytes(pal)


def _clone_swap(donor: Path, out: Path, replacements: dict[str, Path]):
    """Clone donor QFS, overwrite the pixel data of each named entry in place, write to out.
    Handles 0x78 (16-bit 0565 panels/backdrops) and 0x7b (8-bit indexed badges w/ attached palette)."""
    d = bytearray(fsh.load_shpi(donor))          # decompressed SHPI
    s = fsh.parse_shpi(d)
    seen = set()
    for e in s["entries"]:
        tag = e["tag"].rstrip("\x00 ")
        if tag not in replacements:
            continue
        if e["code"] == 0x78:
            pix = _encode565(replacements[tag], e["w"], e["h"])
            o = e["off"] + 16
            assert len(pix) == e["w"] * e["h"] * 2
            d[o:o + len(pix)] = pix
        elif e["code"] == 0x7b:
            idxb, palb = _encode_idx8(replacements[tag], e["w"], e["h"])
            o = e["off"] + 16
            assert len(idxb) == e["w"] * e["h"]
            d[o:o + len(idxb)] = idxb                         # indices
            pco = e["off"] + e["blk"] + 16                    # colours after the 16-byte 0x2a pal header
            assert len(palb) == 256 * 4
            d[pco:pco + len(palb)] = palb                     # attached palette (BGRA)
        else:
            raise SystemExit("%s/%s is code 0x%02x, expected 0x78/0x7b" % (donor.name, tag, e["code"]))
        seen.add(tag)
    missing = set(replacements) - seen
    if missing:
        raise SystemExit("%s: entries not found in donor: %s" % (donor.name, sorted(missing)))
    out.write_bytes(_compress_stored(bytes(d)))
    return out


# donor QFS (McLaren set) , output QFS , {entry tag: M12 art png}
SLIDE = REF / "slideshow" / "Vector_M12"
TABS = REF / "stat-tabs" / "vector_m12"
HIST = REF / "history" / "Vector"
JOBS = [
    (ART / "MAC.QFS", ART / "M12.QFS", {
        "back": REF / "loading-splash" / "Vector_M12_640x480.png",
        "gnrl": TABS / "Vector_M12_gnrl_wheel.png",
        "mech": TABS / "Vector_M12_mech.png",
        "perf": TABS / "Vector_M12_perf.png",
        # spinning manufacturer badge (0x7b, 215x100) -- 2 frames x 2 states, all the Vector shield
        # (donor was the McLaren "F1" logo, never swapped -> the M12 showed a McLaren badge)
        "car6": REF / "badge" / "Vector_badge_183x166.png",
        "car7": REF / "badge" / "Vector_badge_183x166.png",
        "cpg6": REF / "badge" / "Vector_badge_183x166.png",
        "cpg7": REF / "badge" / "Vector_badge_183x166.png"}),
    (SLIDES / "SLDMAC.QFS",  SLIDES / "SLDM12.QFS",  {"back": SLIDE / "slide1.png"}),
    (SLIDES / "SLDMAC2.QFS", SLIDES / "SLDM122.QFS", {"back": SLIDE / "slide2.png"}),
    (SLIDES / "SLDMAC3.QFS", SLIDES / "SLDM123.QFS", {"back": SLIDE / "slide3.png"}),
    (SLIDES / "SLDMAC4.QFS", SLIDES / "SLDM124.QFS", {"back": SLIDE / "slide4.png"}),
    (SLIDES / "SLDMAC5.QFS", SLIDES / "SLDM125.QFS", {"back": SLIDE / "slide5.png"}),
    (SLIDES / "SLDMAC6.QFS", SLIDES / "SLDM126.QFS", {"back": SLIDE / "Vector_M12_green_slide6.png"}),
    (SLIDES / "SLDMAC7.QFS", SLIDES / "SLDM127.QFS", {"back": SLIDE / "Vector_M12_green_slide7.png"}),
    (SLIDES / "SLDMAC8.QFS", SLIDES / "SLDM128.QFS", {"back": SLIDE / "Vector_M12_green_slide8.png"}),
    (ART / "HISMAC.QFS", ART / "HISM12.QFS", {
        "back": HIST / "back.png", "engl": HIST / "engl.png", "fren": HIST / "fren.png",
        "germ": HIST / "germ.png", "itly": HIST / "itly.png", "span": HIST / "span.png",
        "swed": HIST / "swed.png"}),
]


def apply():
    for donor, out, repl in JOBS:
        if not donor.exists():
            raise SystemExit("missing donor QFS: %s" % donor)
        for p in repl.values():
            if not p.exists():
                raise SystemExit("missing M12 art: %s" % p)
        bak = out.with_suffix(out.suffix + BAKSUF)
        # back up an existing stock file at the output path (only HISM12/SLDM12/M12 are new, so
        # usually nothing to back up; guard anyway so re-runs stay reversible/idempotent)
        if out.exists() and not bak.exists():
            shutil.copy2(out, bak)
        _clone_swap(donor, out, repl)
        print("  wrote %s (%d bytes)" % (out.relative_to(ROOT), out.stat().st_size))
    print("M12 showcase art installed.")


def revert():
    for donor, out, repl in JOBS:
        bak = out.with_suffix(out.suffix + BAKSUF)
        if bak.exists():
            shutil.move(str(bak), str(out)); print("  restored %s" % out.name)
        elif out.exists():
            out.unlink(); print("  removed %s (was new)" % out.name)
    print("M12 showcase art reverted.")


def status():
    for donor, out, repl in JOBS:
        print("  %-16s %s" % (out.name, "present" if out.exists() else "MISSING"))


def main():
    act = sys.argv[1] if len(sys.argv) > 1 else "apply"
    {"apply": apply, "revert": revert, "status": status}.get(act, lambda: print("usage: apply|revert|status"))()


if __name__ == "__main__":
    main()
