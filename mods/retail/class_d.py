#!/usr/bin/env python3
"""Bonus cars and Class D as opponents in the retail game (nfs2sen.exe).

    python mods/retail/class_d.py apply|revert|status

Class D gives every opponent a bonus car: Bomber, Tombstone or FZR 2000. Its menu card comes from
mods/menu/install_menu.py. The modern build has the same feature in NFSIISE-source/src/Asm/NFS2SE.asm.
"""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.paths import RETAIL_EXE  # noqa: E402
from lib.pe import assemble, call, jmp, run_edits  # noqa: E402

CODE, CARDS = 0x482D06, 0x4D3900
# opponents 0-11, classes A-C, none, bonus cars, class D
CARD_NAMES = [*(0x4B9320 + i * 8 for i in range(12)), 0x4B9398, 0x4B93A0, 0x4B93A8, 0,
              0x4B9380, 0x4B9388, 0x4B9390, CARDS + 80]
LABELS = 0x4C2F30               # text number per opponent, from 12 up


def edits():
    blob = assemble(Path(__file__).with_name("class_d.asm"))
    full_grid, one_opponent, summary, menu, card, saved, is_single, normalize, size = struct.unpack_from("<9I", blob)
    code = blob[36:36 + size]
    data = struct.pack("<20I", *CARD_NAMES) + b"clsd\0" + b"\0" + b"D\0"
    return [(va, bytes.fromhex(old), op(va, target) + b"\x90" * (len(old) // 2 - 5)) for va, old, op, target in (
        (0x406576, "8a3515014e00", jmp, full_grid),
        (0x4072CE, "8a2515014e00", jmp, one_opponent),
        (0x40BF0D, "31c0a015014e00", jmp, summary),
        (0x40CB49, "803d15014e000b0f872cfdffff", jmp, menu),
        (0x40D3D3, "8b0484e8f58affff", call, card),
        (0x40E523, "80ff0e7636", jmp, saved),
        (0x40EF63, "803d15014e000b", call, is_single),
        (0x40F2EA, "3c0b0f86a4fcffff", jmp, normalize))] + [
        (LABELS, bytes.fromhex("7c007d007e00780000005a015a015a015a01"),
         bytes.fromhex("7c007d007e0078006c006d006e005a0100005a01")),
        (CODE, bytes(size), code),
        (CARDS, bytes(len(data)), data)]


if __name__ == "__main__":
    run_edits("class-d", [(RETAIL_EXE, edits())])
