#!/usr/bin/env python3
"""Fix a rare stock crash while a race loads.

    python mods/crashfix/patch_crashfix.py apply|revert|status [--exe FILE]

The AI looks up each car's nearest track point before some cars have a valid one. A negative number then reads
far outside the point list (crash at offset 0x4C32A). This starts such cars at point 0 and skips the lookup when
there is no list.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.pe import jmp, run, u32  # noqa: E402

SECTION = b".cfix"
LOOKUP = 0x44C430
STOCK = bytes.fromhex("53515689c3")         # push ebx ; push ecx ; push esi ; mov ebx, eax
POINTS, POINT_COUNT = 0x1113584, 0x1113580


def patch(pe, exe):
    va = pe.next_va()
    code = b"\x83\x3D" + u32(POINTS) + b"\0"            # cmp dword [points], 0
    code += b"\x74\x20"                                 # je none
    code += b"\x83\x3D" + u32(POINT_COUNT) + b"\0"      # cmp dword [count], 0
    code += b"\x7E\x17"                                 # jle none
    code += b"\x83\x7A\x0C\xFF"                         # cmp dword [edx+0C], -1    edx = car
    code += b"\x7D\x07"                                 # jge stock
    code += b"\xC7\x42\x0C\0\0\0\0"                     # mov dword [edx+0C], 0
    code += STOCK                                       # stock:
    code += jmp(va + len(code), LOOKUP + 5)
    code += b"\x31\xC0\xC3"                             # none: xor eax, eax ; ret
    pe.add_section(SECTION, code)
    pe.write(LOOKUP, jmp(LOOKUP, va), STOCK)


if __name__ == "__main__":
    run("crashfix", patch, lambda pe: pe.has_section(SECTION))
