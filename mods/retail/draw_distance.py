#!/usr/bin/env python3
"""See further in the retail game (nfs2sen.exe).

    python mods/retail/draw_distance.py apply|revert|status

Lower MULTIPLIER if the game gets slow; revert before changing it.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.paths import RETAIL_EXE  # noqa: E402
from lib.pe import run_edits, u32  # noqa: E402

MULTIPLIER = 5
DISTANCES = ((0x434F6B, 440), (0x434FD8, 500))      # one per detail setting

if __name__ == "__main__":
    run_edits("draw-distance", [(RETAIL_EXE, [(va, u32(d << 16), u32(d * MULTIPLIER << 16)) for va, d in DISTANCES])])
