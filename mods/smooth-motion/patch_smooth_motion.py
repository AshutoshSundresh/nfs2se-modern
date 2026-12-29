#!/usr/bin/env python3
"""Draw frames between physics steps, up to the screen's refresh rate, instead of 64 a second (see smooth.c).

    python mods/smooth-motion/patch_smooth_motion.py apply | revert | status
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.pe import call, compile_c, jmp, run, u32  # noqa: E402

SECTION = b".smooth"
BEHIND = b"TRAM BEHIND\0"      # before the number that new-track/trams.c reads
# the race loop: "if a step was made, draw"
SITE, OLD, AFTER = 0x471674, "833d1c2c140100750aa1082c1401e8c6dcffff", 0x471687
CAR_LIST = 0x4472A9        # an instruction's operand: where the list of all cars is (bigger-grid moves it)


def patch(pe, exe):
    va = pe.next_va()
    code, at = compile_c(Path(__file__).with_name("smooth.c"), va, exe)
    code = code.ljust((len(code) + 15) & ~15, b"\0")
    entry = va + len(code)
    mark = bytes(pe.d).find(BEHIND) if pe.has_section(b".walls") else -1
    behind = pe.va(mark) + 12 if mark >= 0 else 0
    code += b"\x60\x68" + u32(behind) + b"\x68" + u32(pe.u32(CAR_LIST))         # pusha ; push behind ; push the list
    code += call(va + len(code), at["smooth_frame"]) + b"\x58\x58\x61"         # pop ; pop ; popa
    code += jmp(va + len(code), AFTER)
    pe.write(SITE, jmp(SITE, entry, len(OLD) // 2), bytes.fromhex(OLD))
    pe.add_section(SECTION, code, 0xE0000060)


if __name__ == "__main__":
    run("smooth-motion", patch, lambda pe: pe.has_section(SECTION))
