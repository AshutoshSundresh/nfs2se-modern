#!/usr/bin/env python3
"""Fix two rare crashes.

    python mods/crashfix/patch_crashfix.py apply|revert|status [--exe FILE]

The AI looks up each car's nearest track point before some cars have a valid one. A negative number then reads
far outside the point list (crash at offset 0x4C32A). This starts such cars at point 0 and skips the lookup when
there is no list.

The sound thread mixes the 16 sound channels while the game starts, stops and changes them. Stopping a sound decodes
a little more of it, so both threads could decode one channel at once and run past its buffer (crash at offset
0xA3CBA). One lock now covers the mixer and every change to a channel.
"""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.pe import call, jmp, run, u32  # noqa: E402

SECTION = b".cfix"
LOOKUP = 0x44C430
STOCK = bytes.fromhex("53515689c3")         # push ebx ; push ecx ; push esi ; mov ebx, eax
POINTS, POINT_COUNT = 0x1113584, 0x1113580

MIX, START, STOP, RATE, VOLUME, PAN = 0x498754, 0x4980AC, 0x4984AF, 0x49850C, 0x4985A3, 0x498602
CHANNEL_CALLS = {MIX: [0x4989E8], START: [0x4853A7, 0x485720], STOP: [0x485B14], RATE: [0x485B61],
                 VOLUME: [0x485950, 0x4859D1, 0x485A66]}
PAN_JUMP = 0x4858CC
# The game's own lock and unlock: test eax, eax ; jnz +1 ; ret ; push edx ; push ecx ; push eax ; call wrapper ; ...
LOCK_CALL = [*bytes.fromhex("85c07501c3525150e8"), None, None, None, None]
LOCK, UNLOCK = LOCK_CALL + [*bytes.fromhex("b801000000595ac3")], LOCK_CALL + [*bytes.fromhex("595ac3")]


def lock_channels(pe, va):
    """Code for `va` that runs each channel function under one lock, and the calls sent to it."""
    lock, unlock = pe.find(LOCK, "lock") + 5, pe.find(UNLOCK, "unlock") + 5     # past the check of eax
    section, back = va, va + 24
    code = struct.pack("<iiIIII", -1, -1, 0, 0, 0, 0) + bytes(8)    # a free CRITICAL_SECTION ; the caller's address
    for function in (*CHANNEL_CALLS, PAN):
        at = va + len(code)
        for site in CHANNEL_CALLS.get(function, ()):
            pe.write(site, call(site, at), call(site, function))
        if function == PAN:
            pe.write(PAN_JUMP, jmp(PAN_JUMP, at), jmp(PAN_JUMP, PAN))
        code += b"\x50\xB8" + u32(section)                  # push eax ; mov eax, section
        code += call(va + len(code), lock)
        code += b"\x58\x8F\x05" + u32(back)                 # pop eax ; pop dword [back]    the function's arguments are next
        code += call(va + len(code), function)
        code += b"\xFF\x35" + u32(back)                     # push dword [back]
        code += b"\x50\xB8" + u32(section)
        code += call(va + len(code), unlock)
        code += b"\x58\xC3"                                 # pop eax ; ret
    return code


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
    code += bytes(-len(code) % 16)
    code += lock_channels(pe, va + len(code))
    pe.add_section(SECTION, code)
    pe.write(LOOKUP, jmp(LOOKUP, va), STOCK)


if __name__ == "__main__":
    run("crashfix", patch, lambda pe: pe.has_section(SECTION))
