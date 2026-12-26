#!/usr/bin/env python3
"""Add the Vector M12, Bugatti EB110 and Bugatti EB 18/3 Chiron to the Showcase, as its 13th to 15th cars.

    python mods/showcase/patch_showcase.py apply|revert|status [--exe FILE]

The Showcase has its own car numbers, 0-11, and tables of file names for each car's history, info, slides and
video. This moves the tables to a new section with entries for the added cars and adds the code in showcase.asm.
Apply it after the roster mod. Each car's install_showcase.py installs its pictures and video.
"""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.pe import assemble, call, jmp, run, u32  # noqa: E402

SECTION = b".m12sc"
CARS = 15                       # the most the tables in the exe have room for
MORE = bytes([CARS])
TABLES = {"history": 0x416D07, "info": 0x416D37, "slides": 0x416D67, "videos": 0x416E27}
SYMBOLS = ("history info slides videos stat_entry leave_showcase showcase_button enter_showcase "
           "history_captions timeline_text stat_text history_previous history_next").split()
GET_TEXT = 0x4202D9


def patch(pe, exe):
    va = pe.next_va()
    blob = bytearray(assemble(Path(__file__).with_name("showcase.asm"), SECTION_VA=va))
    size = 4 * len(SYMBOLS)
    at = dict(zip(SYMBOLS, struct.unpack(f"<{len(SYMBOLS)}I", blob[-size:])))
    del blob[-size:]
    for name, stock in TABLES.items():
        blob[at[name] - va:at[name] - va + 48] = pe.read(stock, 48)     # 12 entries
    pe.add_section(SECTION, bytes(blob))

    # three functions copy a 12-entry table to the stack: point them at the new ones and copy them all
    loads = sorted((pe.find(b"\xBE" + u32(TABLES[n]), n), n) for n in ("history", "info", "slides"))
    ends = [va for va, _ in loads[1:]] + [loads[-1][0] + 0x60]
    for (load, name), end in zip(loads, ends):
        pe.write(load - 6, MORE, b"\x0C")
        pe.write(load + 1, u32(at[name]))
        code = pe.read(load - 16, end - load + 16)
        pe.write(load - 16 + code.rindex(b"\x83\xEC\x30", 0, 16) + 2, b"\x40")      # sub esp
        i = code.find(b"\x83\xC4\x30", 21)
        while i >= 0:                                                               # every add esp
            pe.write(load - 16 + i + 2, b"\x40")
            i = code.find(b"\x83\xC4\x30", i + 3)

    pe.write(pe.find(bytes.fromhex("b90c000000668b3581db4a00")) + 1, MORE)      # number of cars
    # the list of video names on the stack has no room for more: read them from the table
    pe.write(0x418053, b"\x8B\x34\x85" + u32(at["videos"]), bytes.fromhex("8bb484fc000000"))

    pe.write(0x41819A, jmp(0x41819A, at["stat_entry"]))
    pe.write(0x414CDD, jmp(0x414CDD, at["leave_showcase"], 7), bytes.fromhex("8b442426c1f810"))
    pe.write(0x4119C8, jmp(0x4119C8, at["showcase_button"], 13), bytes.fromhex("803d9f4a11010b0f8625030000"))
    pe.write(0x417A34, jmp(0x417A34, at["enter_showcase"], 7), bytes.fromhex("31c0a09f4a1101"))
    pe.write(0x41709E, jmp(0x41709E, at["history_captions"], 7), bytes.fromhex("6a02bbc8000000"))
    pe.write(0x417444, jmp(0x417444, at["history_previous"], 9), bytes.fromhex("83fb0a0f8523ffffff"))
    pe.write(0x417574, jmp(0x417574, at["history_next"], 9), bytes.fromhex("83fe090f8538ffffff"))
    for page in range(12, CARS):                        # timeline: first text id and line count
        pe.fill(0x416ECF + page * 8, struct.pack("<2I", 814, 6))
    for site, target in ((0x417165, "timeline_text"), (0x414F5B, "stat_text"), (0x40AD1A, "stat_text")):
        pe.write(site, call(site, at[target]), call(site, GET_TEXT))
    # stray "class D" labels on every car's performance page: use an empty text instead
    for site in (0x4182A4, 0x418410):
        pe.write(site + 1, u32(938), u32(346))


if __name__ == "__main__":
    run("showcase", patch, lambda pe: pe.has_section(SECTION))
