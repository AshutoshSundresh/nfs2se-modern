#!/usr/bin/env python3
"""More car colours: 35 for the McLaren F1, 20 for the Ferrari F355, and room for the added cars' 12.

    python mods/mclaren-colors/patch_mclaren_colors.py apply|revert|status [--exe FILE]

The stock palette has 89 colours and no room to grow. NFSIISE-source/src/mod_data.c holds a copy with 156,
plus a larger table for the minimap dots; this points the game at both. The colours themselves are in that file.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.pe import jmp, run, symbol, u32  # noqa: E402

PALETTE = 0x4AF473
PALETTE_READER, READER_SIZE = 0x45980A, 44
CAR_COLOURS = 0x4ADD2F          # first palette entry and count, two bytes per car
COLOURS = 156

MCLAREN, F355, GT90, MACH3, ISDERA, FZR = 0, 2, 3, 5, 11, 14

DOT_READS = (0x47905D, 0x4791C8)
DOT_WRITE = 0x47B5EB            # address of the table - 4
DOT_LOOP = 0x47B5EF             # cmp esi, 89 ; jl top


def patch(pe, exe):
    palette = symbol(exe, "mclaren_ext_palette")
    code = pe.read(PALETTE_READER, READER_SIZE)
    for field in (0, 4, 8, 12):
        if code.count(u32(PALETTE + field)) != 1:
            raise SystemExit("mclaren-colors: unexpected palette reader")
        code = code.replace(u32(PALETTE + field), u32(palette + field))
    pe.write(PALETTE_READER, code)

    pe.write(CAR_COLOURS + MCLAREN * 2, bytes([89, 35]))
    pe.write(CAR_COLOURS + F355 * 2, bytes([124, 20]))
    pe.write(CAR_COLOURS + GT90 * 2 + 1, bytes([0]))        # one fixed colour
    pe.write(CAR_COLOURS + MACH3 * 2, bytes([56, 2]))
    pe.write(CAR_COLOURS + FZR * 2, pe.read(CAR_COLOURS + ISDERA * 2, 2))

    old, new = pe.u32(DOT_READS[0]), symbol(exe, "mclaren_color_table")
    for site in DOT_READS:
        pe.write(site, u32(new), u32(old))
    pe.write(DOT_WRITE, u32(new - 4), u32(old - 4))
    # 156 does not fit the loop's one-byte operand, so the compare moves to unused space in the code
    stock = pe.read(DOT_LOOP, 9)
    if stock[:5] != bytes.fromhex("83fe590f8c"):
        raise SystemExit("mclaren-colors: unexpected minimap loop")
    top = DOT_LOOP + 9 + int.from_bytes(stock[5:], "little", signed=True)
    cave = free_code(pe, 18)
    code = b"\x81\xFE" + u32(COLOURS)                       # cmp esi, 156
    code += b"\x0F\x8C" + (top - (cave + 12)).to_bytes(4, "little", signed=True)    # jl top
    code += jmp(cave + len(code), DOT_LOOP + 9)
    pe.fill(cave, code)
    pe.write(DOT_LOOP, jmp(DOT_LOOP, cave, 9))


def free_code(pe, size):
    for s in pe.sections():
        if s["flags"] & 0x20000000:
            i = pe.d.find(bytes(size), s["rptr"], s["rptr"] + s["rsz"])
            if i >= 0:
                return pe.va(i)
    raise SystemExit("mclaren-colors: no unused space in the code")


if __name__ == "__main__":
    run("mclaren-colors", patch, lambda pe: u32(PALETTE) not in pe.read(PALETTE_READER, READER_SIZE))
