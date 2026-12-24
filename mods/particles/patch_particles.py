#!/usr/bin/env python3
"""More tyre smoke, dust, snow and gravel, and more see-through.

    python mods/particles/patch_particles.py apply|revert|status [--exe FILE]

To tune it, change the values below, then rebuild.
"""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.pe import run  # noqa: E402

SLIP_NEEDED = 0x10000       # stock 0xA0000: slip before a loose surface sprays
MAX_PUFFS = 100             # stock 30
SMOKE_DELAY = 0             # stock 4: ticks between puffs
RISE = 0x1800               # stock 0x0F5C: upward speed
ALPHA_DIRT = 0x58           # stock 0x90; lower is more see-through
ALPHA_SMOKE_SNOW = 0x50     # stock 0x80
ALPHA_GRAVEL_GRASS = 0x80   # stock 0xFF
ALPHA_LARGE = 0xA0          # stock 0xE2

EDITS = (                   # (stock code, new code, places)
    ("81be6001000000000a00", "81be60010000" + struct.pack("<I", SLIP_NEEDED).hex(), 1),
    ("83f81e7f79", "83f8%02x7f79" % MAX_PUFFS, 1),
    ("29d083f8047f03", "29d083f8%02x7f03" % SMOKE_DELAY, 1),
    ("a8077415ba02000000", "a8079090ba02000000", 1),        # always emit the second puff
    ("8140205c0f0000", "814020" + struct.pack("<I", RISE).hex(), 2),
    ("c6801001000090", "c68010010000%02x" % ALPHA_DIRT, 1),
    ("c6801001000080", "c68010010000%02x" % ALPHA_SMOKE_SNOW, 2),
    ("c68010010000ff", "c68010010000%02x" % ALPHA_GRAVEL_GRASS, 2),
    ("c780e0000000ffffffe2", "c780e0000000ffffff%02x" % ALPHA_LARGE, 2),
)


def patch(pe, exe):
    for old, new, places in EDITS:
        old, new = bytes.fromhex(old), bytes.fromhex(new)
        if pe.d.count(old) != places:
            raise SystemExit(f"particles: {old.hex()} found {pe.d.count(old)} times, expected {places}")
        pe.d[:] = pe.d.replace(old, new)


if __name__ == "__main__":
    run("particles", patch, lambda pe: bytes.fromhex(EDITS[0][0]) not in pe.d)
