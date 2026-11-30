#!/usr/bin/env python3
"""Remove the Vector M12's ugly blank "license plate" from the rear and let the body paint show.

The M12 model (by C-959, CarEditor 0.52) has a blank white rectangle on the rear centre -- the
designer's placeholder licence plate. It is a FIXED (non-recolourable) white region, so it stays
white no matter what colour you pick, which looks bad. This replaces it with the car's body colour
by STRETCHING the body pixels from the plate's left/right borders straight across it (so the fix
inherits the body's per-row shading and recolours with the player's paint).

Texture format (M12.qfs is an uncompressed SHPI atlas of 8-bit GIMX pieces sharing the global "0000"
BGRA palette -- the per-entry palrel is 0):
  * body = the GREEN ramp (recolourable; the game swaps it for the chosen paint),
  * plate = a WHITE core + a connected GREY frame (both non-recolourable, low-saturation).
The plate spans FOUR atlas pieces: e020 (upper), e018 (lower strip), b003 (a corner), v000 (the rear
panel / centre). For each, we flood the plate blob = white core + connected grey frame, then fill
each blob run on each row from its nearest left/right BODY (non-blob) border pixel. Pure left->right
stretch, no smoothing -- confirmed in-game to blend cleanly into the paint.

NOTE: only PIXEL INDICES are changed (never the palette) and only inside the plate blob; the taillights
(saturated red) and body (green) are untouched. The game's recolour routine (FUN_0044c2e1 region) is
fussy about texture edits -- keep changes pixel-only and bounded like this. Reversible: re-copy the
pristine root M12.qfs (which install_m12.py also uses as the source).

    python remove_plate.py apply | revert | status
"""
from __future__ import annotations
import struct, sys
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC  = ROOT / "M12.qfs"                               # pristine atlas (also install_m12's source)
PCDIR = ROOT / "Need For Speed II SE/GAMEDATA/CarModel/pc"
DSTS = [PCDIR / "M12.QFS", PCDIR / "M12A.QFS"]        # the game loads these (install_m12 copies M12.qfs here)
PLATE_PIECES = ("e020", "e018", "b003", "v000")

def _atlas(d):
    assert d[:4] == b"SHPI", "not SHPI"
    num = struct.unpack_from("<I", d, 8)[0]; o = 16; ents = {}
    for _ in range(num):
        name = d[o:o+4].decode("latin1"); off = struct.unpack_from("<I", d, o+4)[0]; o += 8
        ents[name] = off
    return ents

def _build_fixed() -> bytes:
    d = bytearray(SRC.read_bytes())
    ents = _atlas(d); GP = ents["0000"]; PB = GP + 16
    def rgb(i): return (d[PB+i*4+2], d[PB+i*4+1], d[PB+i*4])
    def is_grey(i):  c = rgb(i); return (max(c) - min(c)) < 40 and max(c) > 45   # white core + grey frame
    def is_white(i): return min(rgb(i)) > 165
    for name in PLATE_PIECES:
        off = ents[name]; w, h = struct.unpack_from("<HH", d, off+4); base = off + 16
        px = bytearray(d[base:base+w*h])
        grey  = [is_grey(px[i])  for i in range(w*h)]
        white = [is_white(px[i]) for i in range(w*h)]
        # plate blob = white core flooded through connected grey frame (stops at saturated body/lights)
        blob = [False]*(w*h); q = deque(i for i in range(w*h) if white[i])
        for i in list(q): blob[i] = True
        while q:
            i = q.popleft(); x, y = i % w, i // w
            for dx, dy in ((1,0),(-1,0),(0,1),(0,-1)):
                nx, ny = x+dx, y+dy
                if 0 <= nx < w and 0 <= ny < h:
                    j = ny*w + nx
                    if not blob[j] and grey[j]: blob[j] = True; q.append(j)
        # pure horizontal stretch: fill each blob run from its left/right body border pixel
        for y in range(h):
            x = 0
            while x < w:
                if blob[y*w + x]:
                    x0 = x
                    while x < w and blob[y*w + x]: x += 1
                    x1 = x - 1
                    lb = px[y*w + x0-1] if x0 > 0   and not blob[y*w + x0-1] else None
                    rb = px[y*w + x1+1] if x1+1 < w and not blob[y*w + x1+1] else None
                    for xx in range(x0, x1+1):
                        if lb is not None and rb is not None: px[y*w+xx] = lb if (xx-x0) <= (x1-xx) else rb
                        elif lb is not None: px[y*w+xx] = lb
                        elif rb is not None: px[y*w+xx] = rb
                else:
                    x += 1
        d[base:base+w*h] = px
    return bytes(d)

def apply():
    if not SRC.exists(): raise SystemExit("missing %s" % SRC)
    fixed = _build_fixed()
    for p in DSTS:
        if not p.parent.exists(): print("%s: dir missing, skip" % p.name); continue
        p.write_bytes(fixed); print("%s: plate removed (%d bytes)" % (p.name, len(fixed)))
    status()

def revert():
    data = SRC.read_bytes()
    for p in DSTS:
        if p.parent.exists(): p.write_bytes(data); print("%s: restored from M12.qfs" % p.name)

def status():
    import hashlib
    want = hashlib.md5(_build_fixed()).hexdigest()[:12] if SRC.exists() else "?"
    print("  expected plate-removed md5: %s" % want)
    for p in DSTS:
        cur = hashlib.md5(p.read_bytes()).hexdigest()[:12] if p.exists() else "missing"
        print("  %s: %s%s" % (p.name, cur, "  (plate removed)" if cur == want else ""))

def main():
    {"apply": apply, "revert": revert, "status": status}[sys.argv[1] if len(sys.argv) > 1 else "status"]()

if __name__ == "__main__":
    raise SystemExit(main())
