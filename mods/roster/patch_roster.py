#!/usr/bin/env python3
"""Add the Vector M12 as car 15, plus Class D's menu badge and Tombstone colour.

    python mods/roster/patch_roster.py apply|revert|status [--exe FILE]

The game has 15 cars (0-14); number 15 is a traffic slot, "CITR". This gives that slot to the M12, raises
the checks that stop at 15 cars, and adds the code in caves.asm. mods/m12-car/install_m12.py installs its files.

Bonus cars must be unlocked in the save for the 16th car to show.
"""
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.pe import assemble, jmp, run, symbol, u32  # noqa: E402

M12 = 15
M12_TOP_SPEED = 85              # m/s, as in m12-car/install_m12.py
M12_WEIGHT = 1633               # kg, as in m12-car/install_m12.py
M12_SHINE = 0.55                # reflection strength in high car detail, 1 = as strong as other cars
CAR_LIST = 0x48769B             # start of caves.asm's main piece
CODE_SLOT = 0x4AFCA7            # file name code of car 15
COLOUR_SLOT = 0x4ADD2F + M12 * 2    # first palette entry and count
STYLE_HOOK = 0x46DDB5           # picks a car's row in the reflection table
STRENGTH_HOOK = 0x46F110        # reflection strength from the paint
SPEED_TABLE = 0x4AF11F          # real top speed per car
WEIGHT_TABLE = 0x4B1BCF         # weight per car in collisions, in units of 100 kg; 12 bytes apart
CARD_SLOTS = (0x40F31B, 0x40F3AB)   # car 15 in the two preview card tables
# operands of "cmp x, 15": file name code, colour setup, base physics file, three physics checks, and the surface
# directions that reflections are drawn from
LIMITS = (0x4510C6, 0x40E3D9, 0x451074, 0x4415DE, 0x4741B4, 0x43A342, 0x46DF75)
# car 15's colour bytes overlap two menu settings, which move to new variables
MOVED_FLAGS = {0x1114AB0: "g_m12_flag_ab0", 0x1114ACB: "g_m12_flag_acb"}


def patch(pe, exe):
    detail = pe.va([m.start() for m in re.finditer(rb"\x8b\x90....\x8b\x80....\x89\x94\x24\x9c\0\0\0", pe.d, re.S)][0]) + 12
    colour = pe.find(bytes.fromhex("b99600000039c872"), "opponent colour")
    badge = pe.find(bytes.fromhex("83c40c80ff020f85"), "class badge") + 3
    emblem = pe.find(bytes.fromhex("8b0c045168e8944a00"), "car emblem")
    opponent = pe.u32(badge - 7) - 6
    blob = assemble(Path(__file__).with_name("caves.asm"), DETAIL_HOOK=detail, COLOUR_HOOK=colour,
                    BADGE_HOOK=badge, EMBLEM_HOOK=emblem,
                    BADGE_JUMP=badge + 9 + struct.unpack("<i", pe.read(badge + 5, 4))[0],
                    OPPONENT=opponent, CAR=opponent - 0x36,
                    STYLE_HOOK=STYLE_HOOK, STRENGTH_HOOK=STRENGTH_HOOK, SHINE=round(M12_SHINE * 256),
                    EMBLEM_FORMAT=pe.u32(emblem + 5))
    pieces = struct.unpack_from("<10I", blob)
    at = 40
    for va, size in zip(pieces[::2], pieces[1::2]):
        pe.fill(va, blob[at:at + size])
        at += size
    null_guard, card_name, player_sound = 0x4876C0, 0x4876D8, 0x48774A
    opponent_sound = blob.index(bytes.fromhex("83fa0f72"), 40) - 40 + CAR_LIST
    tombstone, class_d, vec, style = pieces[2], pieces[4], pieces[6], pieces[8]
    strength = style + blob.index(bytes.fromhex("8b442408c1f802"), 40) - (len(blob) - pieces[9])

    pe.write(0x41465D, b"\xBB" + u32(CAR_LIST), b"\xBB" + u32(0x4ACBE3))
    pe.write(CODE_SLOT, b"M12\0\0\0\0\0", b"CITR\0\0\0\0")
    for va in LIMITS:
        pe.write(va, bytes([M12 + 1]), bytes([M12]))
    pe.write(COLOUR_SLOT, bytes([144, 6]))
    pe.write(SPEED_TABLE + M12 * 4, u32(round(M12_TOP_SPEED * 65536)))
    pe.write(WEIGHT_TABLE + M12 * 12, u32(round(M12_WEIGHT / 100 * 65536)), u32(0x8000))    # the slot's own is 50 kg
    for va in CARD_SLOTS:
        pe.write(va, u32(card_name), bytes(4))

    pe.write(0x480BF3, jmp(0x480BF3, null_guard, 6), bytes.fromhex("5156575589c1"))
    pe.write(0x446F8B, jmp(0x446F8B, player_sound), bytes.fromhex("8b74946457"))
    pe.write(0x446EDB, jmp(0x446EDB, opponent_sound, 7), bytes.fromhex("83fa0f7c0231d2"))
    pe.write(detail, jmp(detail, 0x487868, 7))
    pe.write(colour, jmp(colour, tombstone))
    pe.write(emblem, jmp(emblem, vec, 9))
    pe.write(badge, jmp(badge, class_d, 9))
    pe.write(STYLE_HOOK, jmp(STYLE_HOOK, style, 6), bytes.fromhex("4883f80d7725"))
    pe.write(STRENGTH_HOOK, jmp(STRENGTH_HOOK, strength, 7), bytes.fromhex("8b442408c1f802"))
    # HUD icon number: car 15 gets garbage here, so skip anything above 3F instead of only -1
    pe.write(0x479ED9, bytes.fromhex("83fa3f773e909090"), bytes.fromhex("81faffffffff743b"))

    lo, hi = pe.off(0x401000), pe.off(0x4B8BFF) + 1
    code = bytes(pe.d[lo:hi])
    for old, name in MOVED_FLAGS.items():
        code = code.replace(u32(old), u32(symbol(exe, name)))
    pe.d[lo:hi] = code

    # fixed load address (the pointers above are absolute)
    flags = pe.opt + 70
    struct.pack_into("<H", pe.d, flags, struct.unpack_from("<H", pe.d, flags)[0] & ~0x40)


if __name__ == "__main__":
    run("roster", patch, lambda pe: pe.read(CODE_SLOT, 3) == b"M12")
