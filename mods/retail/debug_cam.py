#!/usr/bin/env python3
"""Turn on the retail game's hidden debug mode, which has a free camera (nfs2sen.exe).

    python mods/retail/debug_cam.py apply|revert|status
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.paths import RETAIL_EXE  # noqa: E402
from lib.pe import jmp, run_edits, u32  # noqa: E402

DEBUG_MODE = 0x4E00F1
RESET = 0x4091B9                # start-up code that sets it to 0
FREE = 0x4B6DF0                 # unused space at the end of the code

if __name__ == "__main__":
    code = b"\xC6\x05" + u32(DEBUG_MODE) + b"\x01"      # mov byte [debug mode], 1
    code += jmp(FREE + len(code), RESET + 6)
    run_edits("debug-cam", [(RETAIL_EXE, [(RESET, bytes.fromhex("8835f1004e00"), jmp(RESET, FREE, 6)),
                                          (FREE, bytes(len(code)), code)])])
