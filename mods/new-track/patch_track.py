#!/usr/bin/env python3
"""Add the tracks in install_track.py to the menus and the race loader.

    python mods/new-track/patch_track.py apply|revert|status [--exe FILE]

Apply it last, after the fullgrid-traffic mod, and install the track's files first (install_track.py).
The stock tables have eight entries; this makes longer copies, and tracks.asm holds the code that needs them.
"""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib import text  # noqa: E402
from lib.pe import assemble, call, compile_c, jmp, run, u32  # noqa: E402
from install_track import LAST_NUMBER, LOGO_CENTRE, TRACKS, logo_width  # noqa: E402

SECTION = b".trk9"
SYMBOLS = ("idx_to_num num_to_idx logo_x stats_name prh_name info_lang info_level race_name "
           "race_traffic menu_traffic menu2_traffic traffic_label tuning start_camera traffic_car "
           "ground_search ground_next ground_previous col_name fog").split()
LEVELS = {"novice": 162, "intermediate": 163, "advanced": 164}
# tables with one entry per menu index: name, stock address
BY_INDEX = (("numbers", 0x40B472), ("previews", 0x40F2BF), ("info_names", 0x4ADEBF), ("rec_names", 0x4ADEDF),
            ("km", 0x420429), ("miles", 0x420449))
STOCK_INDEXES, STOCK_LOAD_NAMES, STOCK_LOGO_XS = 0x41F0B9, 0x47C3B7, 0x41F0DD     # the first two go by track number
HOOKS = ((0x40C887, "51565783ec20", "idx_to_num"),
         (0x41F460, "51565783ec24", "num_to_idx"),
         (0x41F0F9, "565783ec10", "logo_x"),
         (0x41FE3D, "5351565755", "stats_name"),
         (0x429556, "5351565755", "prh_name"),
         (0x42104D, "8b0404e809a2feff", "info_lang"),
         (0x421074, "8b84748e010000", "info_level"),
         (0x41AEF0, "83c040ba7a000000", "race_name"),
         (0x442074, "5351526890010000", "tuning"),
         (0x442667, "68fda84a00", "start_camera"),
         (0x40CD3D, "528a15904a1101", "traffic_car"),
         (0x44B350, "8944241c89d5895c2434", "ground_search"),
         (0x44BF29, "56575583ec04", "ground_next"),
         (0x44BEA9, "56575583ec04", "ground_previous"),
         (0x44A74E, "b890ab4a00", "col_name"),
         (0x42FBF3, "b8848284ff", "fog"),
         (0x40B98E, "803d904a1101000f8408010000", "race_traffic"),
         (0x414298, "803d904a1101000f856e030000", "menu_traffic"),
         (0x416925, "803d904a1101000f848bfeffff", "menu2_traffic"))
TRAFFIC_LABEL = 0x415307        # already hooked by fullgrid-traffic
# (address, stock bytes, start of the new instruction, table it reads)
TABLE_READS = ((0x412461, "8b848480000000", "8b0485", "previews"),
               (0x41FE02, "8b0c85bfde4a00", "8b0c85", "info_names"),
               (0x41FE22, "8b0c85dfde4a00", "8b0c85", "rec_names"),
               (0x4210A7, "8bb4346c010000", "8bb6", "km"),
               (0x421363, "8bb4344c010000", "8bb6", "miles"),
               (0x47CAA9, "8bac0470010000", "8ba8", "load_names"),
               # track list used once the bonus track is unlocked
               (0x414307, "bf2bc64a00", "bf", "name_list"),
               (0x414339, "c705cbdb4a002bc64a00", "c705cbdb4a00", "name_list"),
               (0x416784, "c705cbdb4a002bc64a00", "c705cbdb4a00", "name_list"))
EDITS = ((0x47C72D, "83f808", "83f8%02x" % LAST_NUMBER),                 # last loading screen
         # locked bonus track: menu entries 7 and up fall back to the first, not only 7
         (0x41432D, "3c077508", "3c077208"),
         (0x4146DB, "80ff070f85", "80ff070f82"),
         (0x4167AC, "80fa070f85", "80fa070f82"),
         (0x416901, "803d904a1101070f85", "803d904a1101070f82"),
         (0x416C33, "803d904a1101077405", "803d904a1101077305"),
         (0x4AA5E2, b"CLD%d".hex(), b"CLD%x".hex()),            # sky picture: its name can only have four letters
         )
# Weather and grip tables, one row per track number up to 9. (table, row size, row for the added numbers,
# (instruction, its bytes before the address, offset in the row))
BY_NUMBER = ((0x4AE85F, 24, bytes(24), ((0x439CC8, "8a90", 0), (0x43A0A1, "0fb63cc5", 0), (0x439CDF, "668b90", 2),
                                        (0x439CED, "668b90", 4), (0x439D0F, "668b80", 6), (0x439BAD, "8b3cc5", 8),
                                        (0x439BB4, "8b1cc5", 12), (0x439BBB, "8b34c5", 16), (0x439BC2, "8b14c5", 20))),
             (0x4AE95B, 8, struct.pack("<2I", 0x10000, 0x10000), ((0x43A53A, "8b94d1", 0),)))
# State of each thing that can be knocked over, 3 bytes each; the stock table holds 256. The first 3 bytes are unused.
# (instruction, its bytes before the address, offset in the table)
KNOCKED, KNOCKED_COUNT = 0x111317D, 1024
KNOCKED_USES = ((0x447FE8, "8b80", 0), (0x44806D, "8890", 0), (0x448075, "88b0", 1), (0x44807B, "88b0", 2),
                (0x447F43, "be", 3), (0x447F96, "8890", 3), (0x448BB0, "b9", 3))
KNOCKED_END = (0x448081, "3d00030000")      # cmp eax, size
# A race's texture table, 8 bytes per texture, in two copies (forward and mirrored tracks). The stock ones hold 800.
# (instruction, its bytes before the address, which copy)
TEXTURES, TEXTURE_COUNT = (0x110FF80, 0x1111880), 3200
TEXTURE_USES = ((0x44811D, "ba", 0), (0x448339, "ba", 0), (0x448615, "b8", 0), (0x44A715, "b9", 0), (0x44A793, "b9", 0),
                (0x448129, "ba", 1), (0x448634, "b8", 1), (0x44A729, "b9", 1), (0x44A7A9, "b9", 1))
TEXTURE_STEP = (0x44833E, "c1e008", "c1e00a")       # shl eax: from 25 * copy to its offset
PICTURES = (0x44A6ED, "ba20030000")                 # mov edx, count: room for the pictures' records
# Headers of all loaded pictures, 20 bytes each. A full list starts over at the top, where the dashboard's are.
HEADERS, HEADER_COUNT = 0x10F3F90, 8192             # the stock list holds 3000
HEADERS_AT, HEADERS_END = 0x437315, 0x43731E        # mov esi, list ; cmp [next], count
# number of tracks on the info, records, per-car and personal statistics screens
COUNTS = ((0x42132C, "66c78424c4010000"), (0x421A5F, "66c78424e4000000"), (0x420ACF, "66c78424e4000000"),
          (0x429ACE, "66c7442478"))
# the game's own memory, set aside at start-up: everything a race loads has to fit in it
MEMORY = "ba0000a000b8e8030000"         # mov edx, size ; mov eax, 1000 (most blocks)
OLD_MEMORY, NEW_MEMORY = 0xA00000, 0x4000000
# walls.asm: the game's wall check, chase camera and flight to the grid, for tracks with exact walls
WALL_HOOKS = ((0x46AB8E, "895424448b6a0f"), (0x46AC86, "8991c0000000"), (0x46AE1C, "8b1584351101c1e30201da"),
              (0x46AE74, "8b1584351101c1e00201d0"), (0x46B36B, "8d9918010000"), (0x46B392, "8b1584351101c1e30201da"),
              (0x44D3F4, "31d2668b501c"), (0x44EF12, "8b54247c8b809c000000"))
WALL_DATA = {"NODES": 0x1113584, "POINT_COUNT": 0x1113580, "BACKWARD": 0x1113F08, "TRACK": 0x1113490,
             "FOLDER": 0x1115160, "CAMERA_KEEP": 0x44D8A7, "SEE_CARS": 0x43C7B7}
SEE_CARS_CALL = 0x43AF76         # where the computer scores the lanes for one of its cars
# scenery.c: the call that lists the track for one view, the routine it calls, and what the game keeps
SCENERY_CALL, DRAW_TRACK = 0x4497EB, 0x448E52
MAP_CALL, FILL_MAP = 0x4635FB, 0x479391        # the driver's map gets its 128 points
AIM_CALL, AIM = 0x43A93E, 0x43A13E              # the speed one of the computer's drivers aims for; eax = car
CAR_LIGHT_CALL, SET_LIGHT = 0x46CBBA, 0x47F10E    # a car takes the brightness of the road under it; ebp = car
SCENERY_DATA = (0x4AE6EF, 0x4AE6F3, 0x4AE6F7, 0x4AE6FB,         # scale and centre, x and y
                0x10F3AF0, 0x10F3AF4, 0x10F3AFC, 0x10F3B0C,         # the view's left, top, right and bottom
                0x1113490, 0x1115160,                               # track, folder
                0x46F9BE, 0x470DC3, 0x10EE21C)                      # see Game in scenery.c
WALL_SECTION = b".walls"
CODES, FIRST_TRAFFIC, TYPES = 0x4AFC2F, 18, 56     # file name code per car, 8 bytes apart; traffic follows the cars
TRAFFIC_COUNT = range(4, 12)    # a race picks four different ones, and the game keeps track of up to 11
BADGES = 0x40F507               # menu badge name after the eight stock ones; the entries after it are spare


def traffic_types(pe, track):
    """A track's traffic as the game's car numbers, after their count."""
    codes = [pe.read(CODES + 8 * i, 8).split(b"\0")[0].decode().upper() for i in range(TYPES)]
    cars = track.info["traffic"] or []
    if cars and len(cars) not in TRAFFIC_COUNT:
        raise SystemExit(f"{track.info['name']}: list 4 to 11 traffic cars")
    return bytes([len(cars)] + [codes.index(c, FIRST_TRAFFIC) for c in cars])


def tables(pe, va, names):
    """The longer tables and the names they point at, for address `va`. Returns the bytes and each table's address."""
    count = 8 + len(TRACKS)
    ids = [text.find(names, t.info["name"]) for t in TRACKS]
    dwords = {name: [pe.u32(stock + 4 * i) for i in range(8)] for name, stock in BY_INDEX}
    dwords["numbers"] += [t.number for t in TRACKS]
    dwords["prh_names"] = [0] * 8
    dwords["indexes"] = [pe.u32(STOCK_INDEXES + 4 * i) for i in range(9)] + [0] * (LAST_NUMBER - 8)
    dwords["load_names"] = [pe.u32(STOCK_LOAD_NAMES + 4 * i) for i in range(9)] + [0] * (LAST_NUMBER - 8)
    for i, t in enumerate(TRACKS):
        dwords["indexes"][t.number] = 8 + i
    words = {"logo_xs": list(struct.unpack("<8h", pe.read(STOCK_LOGO_XS, 16)))
             + [LOGO_CENTRE[0] - logo_width(t) // 2 for t in TRACKS],
             "levels": [0] * 8 + [LEVELS[t.info["level"]] for t in TRACKS],
             "name_list": [0x40 + i for i in range(8)] + ids + [0]}
    size = sum(4 * (count if name not in ("indexes", "load_names") else LAST_NUMBER + 1) for name in dwords)
    size += sum(2 * len(v) for v in words.values())
    strings, at = b"", {}

    def string(s):
        nonlocal strings
        strings += s.encode() + b"\0"
        return va + size + len(strings) - len(s) - 1
    for i, t in enumerate(TRACKS):
        stem = string(t.info["files"])
        for name, value in (("previews", string(t.preview)), ("info_names", stem), ("rec_names", stem),
                            ("km", string(t.info["km"])), ("miles", string(t.info["miles"])),
                            ("prh_names", string(f"prh{9 + i:02d}"))):
            dwords[name].append(value)
        dwords["load_names"][t.number] = stem
        at[f"badge{i}"] = string(t.info["badge"])
    at["empty_roads"] = va + size + len(strings)
    strings += bytes([1] + [0] * 7 + [not t.info["traffic"] for t in TRACKS]).ljust(256, b"\0")
    at["added"] = va + size + len(strings)
    strings += bytes(n in [t.number for t in TRACKS] for n in range(16))
    at["traffic_lists"] = va + size + len(strings)
    strings += b"".join(traffic_types(pe, t).ljust(12, b"\0") for t in TRACKS)
    at["backward_starts"] = va + size + len(strings)
    strings += bytes(n in [t.number for t in TRACKS if t.info.get("backward_start")] for n in range(16))
    at["backward_signs"] = va + size + len(strings)
    strings += bytes(n in [t.number for t in TRACKS if t.info.get("backward_signs")] for n in range(16))
    strings += bytes(-len(strings) % 8)
    at["fogs"] = va + size + len(strings)
    fogs = {t.number: t.info["fog"] for t in TRACKS if "fog" in t.info}
    strings += b"".join(u32(0xFF000000 | int(fogs.get(n, "848284"), 16)) for n in range(16))
    at["textures"] = va + size + len(strings)
    strings += bytes(2 * 8 * TEXTURE_COUNT)
    at["headers"] = va + size + len(strings)
    strings += bytes(20 * HEADER_COUNT)
    at["knocked"] = va + size + len(strings)
    strings += bytes(3 * KNOCKED_COUNT + 4)
    for table, row, added, _reads in BY_NUMBER:
        at[table] = va + size + len(strings)
        strings += pe.read(table, 10 * row) + added * (LAST_NUMBER - 9)
    blob = b""
    for group, code in ((dwords, "I"), (words, "h")):
        for name, values in group.items():
            at[name] = va + len(blob)
            blob += struct.pack(f"<{len(values)}{code}", *values)
    assert len(blob) == size
    return (blob + strings).ljust((size + len(strings) + 15) & ~15, b"\0"), at


def patch(pe, exe):
    label = pe.read(TRAFFIC_LABEL, 5)
    if label[0] != 0xE9:
        raise SystemExit("apply the fullgrid-traffic mod first")
    va = pe.next_va()
    data, at = tables(pe, va, (exe.parent / "text.eng").read_bytes())
    code = assemble(
        Path(__file__).with_name("tracks.asm"), CODE_VA=va + len(data), LAST=7 + len(TRACKS),
        LAST_NUMBER=LAST_NUMBER,
        LABEL_NEXT=TRAFFIC_LABEL + 5 + struct.unpack("<i", label[1:])[0],
        **{k: at[k] for k in ("numbers", "indexes", "logo_xs", "rec_names", "prh_names", "levels", "name_list",
                              "empty_roads", "added", "traffic_lists", "backward_starts", "backward_signs",
                              "fogs")})
    at.update(zip(SYMBOLS, struct.unpack_from(f"<{len(SYMBOLS)}I", code)))

    for site, old, name in HOOKS + ((TRAFFIC_LABEL, label.hex(), "traffic_label"),):
        old = bytes.fromhex(old)
        pe.write(site, jmp(site, at[name], len(old)), old)
    for site, old, op, name in TABLE_READS:
        old = bytes.fromhex(old)
        pe.write(site, (bytes.fromhex(op) + u32(at[name])).ljust(len(old), b"\x90"), old)
    for site, old, new in EDITS:
        pe.write(site, bytes.fromhex(new), bytes.fromhex(old))
    for table, _row, _added, reads in BY_NUMBER:
        for site, op, offset in reads:
            op = bytes.fromhex(op)
            pe.write(site, op + u32(at[table] + offset), op + u32(table + offset))
    for site, op, offset in KNOCKED_USES:
        op = bytes.fromhex(op)
        pe.write(site, op + u32(at["knocked"] + offset), op + u32(KNOCKED + offset))
    site, old = KNOCKED_END
    pe.write(site, b"\x3d" + u32(3 * KNOCKED_COUNT), bytes.fromhex(old))
    for site, op, copy in TEXTURE_USES:
        op = bytes.fromhex(op)
        pe.write(site, op + u32(at["textures"] + copy * 8 * TEXTURE_COUNT), op + u32(TEXTURES[copy]))
    site, old, new = TEXTURE_STEP
    pe.write(site, bytes.fromhex(new), bytes.fromhex(old))
    site, old = PICTURES
    pe.write(site, b"\xba" + u32(TEXTURE_COUNT), bytes.fromhex(old))
    pe.write(HEADERS_AT, b"\xbe" + u32(at["headers"]), b"\xbe" + u32(HEADERS))
    pe.write(HEADERS_END + 6, u32(HEADER_COUNT), u32(3000))
    for site, op in COUNTS:
        op = bytes.fromhex(op)
        pe.write(site, op + struct.pack("<H", 8 + len(TRACKS)), op + b"\x08\0")
    pe.write(pe.find(bytes.fromhex(MEMORY), "game memory") + 1, u32(NEW_MEMORY), u32(OLD_MEMORY))
    for i in range(len(TRACKS)):
        site = BADGES + 4 * i
        pe.write(site, u32(at[f"badge{i}"]), pe.read(site + 4, 4))
    pe.add_section(SECTION, data + code, 0xE0000060)
    walls(pe, exe)


def walls(pe, exe):
    here, va = Path(__file__).parent, pe.next_va()
    code, at = compile_c(here / "walls.c", va, exe)
    code = code.ljust((len(code) + 15) & ~15, b"\0")
    city, trams = scenery(pe, exe, va + len(code))
    code += city.ljust((len(city) + 15) & ~15, b"\0")
    hooks = assemble(here / "walls.asm", CODE_VA=va + len(code), **trams, **WALL_DATA,
                     **{n.upper(): at[n] for n in ("car_wall", "wall_frame", "wall_road_offset", "camera_place",
                                                    "flight_place")})
    *targets, look = struct.unpack_from(f"<{len(WALL_HOOKS) + 1}I", hooks)
    pe.write(SEE_CARS_CALL, call(SEE_CARS_CALL, look), call(SEE_CARS_CALL, WALL_DATA["SEE_CARS"]))
    for (site, old), target in zip(WALL_HOOKS, targets):
        old = bytes.fromhex(old)
        pe.write(site, jmp(site, target, len(old)), old)
    # one section for both: the exe's header has no room for more
    pe.add_section(WALL_SECTION, code + hooks, 0xE0000060)


def scenery(pe, exe, va):
    code, at = compile_c(Path(__file__).with_name("scenery.c"), va, exe)
    code = code.ljust((len(code) + 15) & ~15, b"\0")
    data = va + len(code)
    code += b"".join(map(u32, SCENERY_DATA))
    entry = va + len(code)
    code += b"\x60\x68" + u32(data) + b"\x50"                                          # pusha ; push data ; push eax, the camera
    code += call(va + len(code), at["scenery_view"]) + b"\x83\xc4\x08\x61"             # add esp, 8 ; popa
    code += jmp(va + len(code), DRAW_TRACK)
    pe.write(SCENERY_CALL, call(SCENERY_CALL, entry), call(SCENERY_CALL, DRAW_TRACK))
    entry = va + len(code)
    code += call(entry, FILL_MAP) + b"\x60"                                             # pusha
    code += call(va + len(code), at["map_points"]) + b"\x61\xc3"                       # popa ; ret
    pe.write(MAP_CALL, call(MAP_CALL, entry), call(MAP_CALL, FILL_MAP))
    entry = va + len(code)
    code += call(entry, SET_LIGHT) + b"\x60"                                            # pusha
    code += b"\xFF\x35" + u32(WALL_DATA["FOLDER"]) + b"\xFF\x35" + u32(WALL_DATA["TRACK"]) + b"\x55"    # push folder, track, car
    code += call(va + len(code), at["car_light"]) + b"\x83\xc4\x0c\x61\xc3"            # add esp, 12 ; popa ; ret
    pe.write(CAR_LIGHT_CALL, call(CAR_LIGHT_CALL, entry), call(CAR_LIGHT_CALL, SET_LIGHT))
    entry = va + len(code)
    added = sum(1 << t.number for t in TRACKS)
    code += b"\x50" + call(entry + 1, AIM) + b"\x59\x52\x51"                         # push eax ; call ; pop ecx, the car ; push edx, ecx
    code += b"\x68" + u32(added) + b"\xFF\x35" + u32(WALL_DATA["TRACK"]) + b"\x50\x51"      # push added, track, speed, car
    code += call(va + len(code), at["chase_limit"]) + b"\x83\xc4\x10\x59\x5a\xc3"     # add esp, 16 ; pop ecx, edx ; ret
    pe.write(AIM_CALL, call(AIM_CALL, entry), call(AIM_CALL, AIM))
    return code, {"TRAM_HIT": at["tram_hit"], "TRAM_LOOK": at["tram_look"]}


if __name__ == "__main__":
    run("track9", patch, lambda pe: pe.has_section(SECTION))
