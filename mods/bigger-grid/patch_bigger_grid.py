#!/usr/bin/env python3
"""Full grid races with 12 cars, with or without traffic.

    python mods/bigger-grid/patch_bigger_grid.py apply|revert|status [--exe FILE]

  * Grid: 8 -> 12 cars. Class A, B and C fill the extra places with cars of their own class.
  * Texture memory: 2 MB -> 16 MB, in a new section. Twelve liveries do not fit in the stock buffer.
  * Cars: 16 -> 32 slots in the tables that hold every racer, traffic car, and track object or parked car.
  * Race setup has 16 entries for racers and traffic, and multiplayer and replays share them. Traffic gets the
    entries the racers leave: 4 cars with a full grid. The stock game writes 10 and overwrites the grid order.
  * The copy of the racers and traffic made after the race has room for 16 instead of 12.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.pe import BSS_SECTION, jmp, run, u32  # noqa: E402

SECTION = b".texbig"
GRID = 12                       # you and 11 opponents
DRIVERS = 16                    # racers and traffic
CAR_SIZE = 0x684
OPPONENTS, ALL_CARS, GRID_MODE = 0x1113F40, 0x1113B1C, 0x1114AD6    # grid mode 2 = full grid

SLOTS, OLD_SLOTS = 32, 16
# tables with an entry per car: (address, bytes per entry, {offset the code uses: how often})
CAR_TABLES = (
    (0x11136A8, 12, {0: 4}),                            # palettes
    (0x1113768, 4, {-4: 1, 0: 3, 4: 3, 8: 1}),          # cars in race order
    (0x11137A8, 4, {-4: 2, 0: 12, 4: 1, 8: 1}),         # cars in track order
    (0x11137E8, 4, {0: 1}),
    (0x1113828, 4, {-4: 1, 0: 46}),                     # every car
    (0x1113868, 4, {0: 7}),                             # texture files
    (0x11138A8, 4, {0: 3}),
    (0x11138E8, 4, {0: 2}),                             # traffic
    (0x1113928, 4, {0: 7}),                             # opponents
    (0x1113968, 4, {0: 2}),                             # track objects
    (0x11139A8, 4, {0: 9}),                             # racers
    (0x11139E8, 4, {0: 33}),                            # players
    (0x1115328, 32, {0: 1, 4: 4, 8: 3, 12: 10, 16: 8, 20: 3, 24: 3, 28: 3}),    # distance and level of detail
)
CAR_NUMBER_MASKS = (0x46CEE8, 0x4763BB, 0x4763D7, 0x476688, 0x47683F, 0x476874)     # and reg, 0F
AI_RESET = 0x43E530             # number of entries cleared in a table with room for the drivers only
TASK_LISTS, TASKS = (0x4720CB, 0x4720DB), 256           # a car adds up to 9 tasks to two lists of 144
TRAFFIC_COUNT = 0x40B9B3        # mov edi, 11 ; or 10 with an opponent. esi = racers

TEXTURE_MEMORY, TEXTURE_LIST = 0x4CF160, 0x6CF180
OLD_SIZE, NEW_SIZE = 0x200000, 0x1000000
LIST_ENTRY = 0x14               # one per 4 bytes of texture memory


def replace_pointer(pe, old, new, count):
    if pe.d.count(u32(old)) != count:
        raise SystemExit(f"bigger-grid: {old:#x} is used {pe.d.count(u32(old))} times, expected {count}")
    pe.d[:] = pe.d.replace(u32(old), u32(new))


def more_cars(pe):
    memory = pe.add_section(b".cars", None, BSS_SECTION, sum(size for _, size, _ in CAR_TABLES) * SLOTS)
    for old, size, uses in CAR_TABLES:
        for offset, count in uses.items():
            replace_pointer(pe, old + offset, memory + offset, count)
        memory += size * SLOTS
    for va in CAR_NUMBER_MASKS:
        pe.write(va + 2, bytes([SLOTS - 1]), bytes([OLD_SLOTS - 1]))
    pe.write(AI_RESET, u32(OPPONENTS), u32(ALL_CARS))
    for va in TASK_LISTS:
        pe.write(va, u32(TASKS), u32(144))

    va = pe.next_va()
    code = bytes.fromhex("bf0b000000" "84db" "7401" "4f")       # mov edi, 11 ; test bl, bl ; jz +1 ; dec edi
    code += b"\x50\xB8" + u32(DRIVERS)                          # push eax ; mov eax, 16
    code += bytes.fromhex("29f0" "39c7" "7e02" "89c7" "58")     # sub eax, esi ; cmp edi, eax ; jle +2 ; mov edi, eax ; pop
    code += jmp(va + len(code), TRAFFIC_COUNT + 14)
    pe.add_section(b".gtraf", code)
    pe.write(TRAFFIC_COUNT, jmp(TRAFFIC_COUNT, va, 14), bytes.fromhex("bf0b00000084db7405bf0a000000"))

    # mov ebx, 2D3 ; mov edx, 12 * CAR_SIZE
    pe.write(pe.find(bytes.fromhex("bbd3020000ba304e0000"), "car copy") + 6, u32(DRIVERS * CAR_SIZE))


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
    more_cars(pe)
    grow_texture_memory(pe)
    # cars 7 and up in a class list are bonus cars: wrap to 0-6 instead of stopping at 10
    site = pe.find(bytes.fromhex("83fe0a7e05be0a000000"), "class list")
    pe.write(site, bytes.fromhex("83e60783fe07750231f6"))   # and esi, 7 ; cmp esi, 7 ; jne +2 ; xor esi, esi
    site = pe.find([0x80, 0x3D, *u32(GRID_MODE), 0x02, 0x75, 0x11, 0xB8, 7, 0, 0, 0, 0x29, 0xF8, 0x40], "grid size")
    pe.write(site + 10, bytes([GRID - 1]))


if __name__ == "__main__":
    run("bigger-grid", patch, lambda pe: pe.has_section(SECTION))
