#!/usr/bin/env python3
"""Higher resolution for the retail game (nfs2sen.exe with DDNFS.dll).

    python mods/retail/hi_res.py window|render apply|revert|status

window: size of the game window. Set WINDOW to your screen's resolution; the picture is scaled to fit.
render: the game draws at 1024x768 instead of 640x480.
Revert before changing WINDOW.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.paths import GAME, RETAIL_EXE  # noqa: E402
from lib.pe import swap_edits, u32  # noqa: E402

WINDOW = (2880, 1800)
RENDER = (1024, 768)            # the only other size the game supports
STOCK = (640, 480)
DLL = GAME / "DDNFS.dll"

WINDOW_AT = ((0x689C186B, 0x689C18D9), (0x689C1876, 0x689C18D1))        # widths, heights
RENDER_AT = (((0x689C1B4C, 0x689C1B81, 0x689C502C, 0x689C50AC, 0x689C50B0), lambda w, h: w),
             ((0x689C1B44, 0x689C1B79, 0x689C5028, 0x689C50A8), lambda w, h: h),
             ((0x689C1B9D, 0x689C1CC0), lambda w, h: w * h),
             ((0x689C5030,), lambda w, h: w * 2))
# take the "no size given" path, which uses 1024x768
FORCE_RENDER = [(0x47E72B, b"\x75\xCA", b"\x90\x90"), (0x47E737, b"\x75\xC7", b"\x90\x90")]

FILES = {
    "window": [(DLL, [(va, u32(old), u32(new)) for places, old, new in zip(WINDOW_AT, STOCK, WINDOW) for va in places])],
    "render": [(DLL, [(va, u32(f(*STOCK)), u32(f(*RENDER))) for places, f in RENDER_AT for va in places]),
               (RETAIL_EXE, FORCE_RENDER)],
}

if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in FILES or sys.argv[2] not in ("apply", "revert", "status"):
        raise SystemExit(__doc__)
    swap_edits(f"hi-res {sys.argv[1]}", sys.argv[2], FILES[sys.argv[1]])
