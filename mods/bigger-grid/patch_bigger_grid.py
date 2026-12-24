#!/usr/bin/env python3
"""Full grid races with 12 cars, with or without traffic.

    python mods/bigger-grid/patch_bigger_grid.py apply|revert|status [--exe FILE]

  * Grid: 8 -> 12 cars. Class A, B and C fill the extra places with cars of their own class.
  * Texture memory: 2 MB -> 16 MB, in a new section. Twelve liveries do not fit in the stock buffer.
  * The engine has 16 car slots: 12 racers and the 4 traffic cars that join the opponent list fill them. In a
    full grid the count is capped there, and the few extra objects some tracks add are left out.
  * The copy of all cars made after the race has room for 16 instead of 12.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.pe import BSS_SECTION, jmp, run, u32  # noqa: E402

SECTION = b".texbig"
GRID = 12                       # you and 11 opponents
MAX_CARS = 16
CAR_SIZE = 0x684
OPPONENTS, EXTRAS, GRID_MODE = 0x1113F40, 0x11143D0, 0x1114AD6      # grid mode 2 = full grid

TEXTURE_MEMORY, TEXTURE_LIST = 0x4CF160, 0x6CF180
OLD_SIZE, NEW_SIZE = 0x200000, 0x1000000
LIST_ENTRY = 0x14               # one per 4 bytes of texture memory
_ = None


def replace_pointer(pe, old, new, count):
    if pe.d.count(u32(old)) != count:
        raise SystemExit(f"bigger-grid: {old:#x} is used {pe.d.count(u32(old))} times, expected {count}")
    pe.d[:] = pe.d.replace(u32(old), u32(new))


def limit_cars(pe):
    # setup values are stored through a pointer in esi: mov eax, [edx+4] ; mov [esi], eax
    site = pe.find([0xE9, _, _, _, _, 0x8B, 0x42, 0x04, 0x89, 0x06, 0xEB, 0xE4], "opponent count") + 5
    va = pe.next_va()
    code = b"\x8B\x42\x04"                              # mov eax, [edx+4]
    code += b"\x81\xFE" + u32(OPPONENTS)                # cmp esi, opponents
    code += b"\x75\x0A"                                 # jne store
    code += b"\x83\xF8" + bytes([MAX_CARS])             # cmp eax, 16
    code += b"\x7E\x05"                                 # jle store
    code += b"\xB8" + u32(MAX_CARS)                     # mov eax, 16
    code += b"\x89\x06"                                 # store: mov [esi], eax
    code += jmp(va + len(code), site + 5)
    pe.add_section(b".gcap", code)
    pe.write(site, jmp(site, va))

    site = pe.find([0x8B, 0x0D, *u32(EXTRAS), _, _, _, _, _, _, 0xA3, *u32(EXTRAS)], "extra objects") + 12
    va = pe.next_va()
    code = b"\x80\x3D" + u32(GRID_MODE) + b"\x02"       # cmp byte [grid mode], 2
    code += b"\x75\x02"                                 # jne store
    code += b"\x31\xC0"                                 # xor eax, eax
    code += b"\xA3" + u32(EXTRAS)                       # store: mov [extras], eax
    code += jmp(va + len(code), site + 5)
    pe.add_section(b".gtz", code)
    pe.write(site, jmp(site, va))

    # mov ebx, 2D3 ; mov edx, 12 * CAR_SIZE
    pe.write(pe.find(bytes.fromhex("bbd3020000ba304e0000"), "car copy") + 6, u32(MAX_CARS * CAR_SIZE))


def grow_texture_memory(pe):
    memory = pe.add_section(SECTION, None, BSS_SECTION, NEW_SIZE + NEW_SIZE // 4 * LIST_ENTRY)
    entries = memory + NEW_SIZE
    old_end = TEXTURE_LIST + OLD_SIZE // 4 * LIST_ENTRY
    new_end = entries + NEW_SIZE // 4 * LIST_ENTRY
    replace_pointer(pe, TEXTURE_MEMORY, memory, 1)
    for field, count in ((0, 4), (4, 2), (8, 1), (16, 2)):
        replace_pointer(pe, TEXTURE_LIST + field, entries + field, count)
    replace_pointer(pe, old_end + 16, new_end + 16, 2)
    # cmp ebx, end: matched with its opcode, an unrelated variable has the same address
    pe.write(pe.find(b"\x81\xFB" + u32(old_end), "texture list end") + 2, u32(new_end))
    pe.write(pe.find(b"\xB8" + u32(OLD_SIZE) + b"\xC2\x04\0", "texture size") + 1, u32(NEW_SIZE))


def patch(pe, exe):
    limit_cars(pe)
    grow_texture_memory(pe)
    # cars 7 and up in a class list are bonus cars: wrap to 0-6 instead of stopping at 10
    site = pe.find(bytes.fromhex("83fe0a7e05be0a000000"), "class list")
    pe.write(site, bytes.fromhex("83e60783fe07750231f6"))   # and esi, 7 ; cmp esi, 7 ; jne +2 ; xor esi, esi
    site = pe.find([0x80, 0x3D, *u32(GRID_MODE), 0x02, 0x75, 0x11, 0xB8, 7, 0, 0, 0, 0x29, 0xF8, 0x40], "grid size")
    pe.write(site + 10, bytes([GRID - 1]))


if __name__ == "__main__":
    run("bigger-grid", patch, lambda pe: pe.has_section(SECTION))
