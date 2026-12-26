#!/usr/bin/env python3
"""Add the Vector M12 (car 15) and the Bugatti EB110 (car 16), plus Class D's menu badge and Tombstone colour.

    python mods/roster/patch_roster.py apply|revert|status [--exe FILE]

The game has cars 0-14. Traffic starts at 18; 15 to 17 are unused entries in its list of file names ("CITR" a second
time, "OPP" and "TRAF"), with no files of their own. Each row of CARS takes one of them. This gives the tables that
end at car 14 more rows, raises the checks that stop there, and adds the code in caves.asm. mods/m12-car and
mods/eb110 install the cars' files.

Bonus cars must be unlocked in the save for the added cars to show.
"""
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib import text  # noqa: E402
from lib.pe import assemble, call, jmp, run, symbol, u32  # noqa: E402

# In order from car 15; the last free number is 17. A car also needs its colours in NFSIISE-source/src/mod_data.c.
CARS = (
    {"code": "M12", "was": "CITR",
     "name": "Vector M12",      # in car select and the race results
     "colours": (144, 8),       # first palette entry and count; 0 is one fixed colour
     "top_speed": 85,           # m/s, as in the car's install script
     "weight": 1633,            # kg, as in the car's install script
     "graph": (19.7, 306, 9.5, 2.8),    # see GRAPH_STATS
     "shine": 0.75,             # reflection strength in high car detail, 1 = as strong as other cars
     "crease": 0.88,            # reflections break where panels meet at a sharper angle, a cosine; as in the car's model
     "card": "carg", "emblem": "vec",       # names in MAIN.QFS
     "sound": "M12"},           # sM12.bnk and oM12.bnk
    {"code": "EB11", "was": "OPP", "name": "Bugatti EB110 SS", "colours": (152, 8), "top_speed": 97, "weight": 1418,
     "graph": (12.0, 349, 12.0, 3.2), "shine": 0.75, "crease": 0.7,
     "wing": {"speed": 120,     # km/h, pops up above this
              "rise": 38, "frames": 20},        # RISE in eb110/shape.py, and how long it takes
     "card": "carh", "emblem": "eb1",
     "sound": "EB11"},
    {"code": "EB18", "was": "TRAF", "name": "Bugatti Chiron 18/3", "colours": (160, 0), "top_speed": 92,
     "weight": 1700, "graph": (15.6, 331, 10.0, 2.9), "shine": 0.75, "crease": 0.7,
     "card": "cari", "emblem": "eb2", "sound": "EB18"},
)
FIRST = 15
LAST = FIRST + len(CARS) - 1
COLOURS = 161                   # palette entries, as in mclaren-colors
CODES = 0x4AFC2F                # file name code per car, 8 bytes apart
COLOUR_TABLE = 0x4ADD2F         # first palette entry and count per car, two bytes apart
SPEED_TABLE = 0x4AF11F          # real top speed per car
TYPES = 56                      # cars, traffic and objects in the game's list
WEIGHT_TABLE = 0x4B1BCF         # weight per car in collisions, in units of 100 kg, then what moves the wing; 12 bytes apart
FIXED_WING = 0x46E7DA           # most cars have this there
CAR_COLOUR = (0x1114AA1, 0x1114ABC)     # chosen colour per car, for player 1 and 2
STYLE_HOOK = 0x46DDB5           # picks a car's row in the reflection table
STRENGTH_HOOK = 0x46F110        # reflection strength from the paint
CARD_HOOK = 0x4124E3            # picks a car's preview card
GET_TEXT = 0x4202D9
MENU_NAME = 0x41369C            # the multiplayer lobby's lookup of the name: "add eax, 60h; mov edx, 1A4h; call GET_TEXT"
LOADED_HOOK = 0x46DFB6          # call right after a car's model is loaded and its reflections are set up
# Car select's graph ranks the stock cars and the added ones by 0-150 mph time in seconds, top speed in km/h, braking
# strength and sideways grip, all from the physics files. The best car gets a full bar and the last one BAR_RANGE less.
# Equal cars share a place. The three bonus cars (12-14) have no graph. Here cars 0-11, the added ones have theirs in CARS.
GRAPH_STATS = ((10.2, 374, 14.0, 3.3), (11.2, 325, 12.0, 3.2), (21.2, 295, 11.0, 3.0), (10.6, 360, 10.0, 3.0),
               (14.0, 290, 13.5, 3.6), (15.2, 290, 10.5, 2.9), (13.8, 349, 10.5, 2.8), (14.2, 314, 13.0, 3.5),
               (20.2, 285, 11.5, 2.8), (19.7, 312, 11.5, 3.4), (21.6, 292, 12.0, 3.2), (13.6, 345, 9.5, 2.9))
GRAPHS = ((0x4AC073, 0x412347), (0x4AC037, 0x412384), (0x4AC0EB, 0x4123B9), (0x4AC0AF, 0x4123F1))   # table, its reader
BAR_RANGE = 99                  # pixels, as in the stock graph
# the stock tables hold 1 to 12, and a bar is drawn (12 - value) * 9 pixels short: the code that does the "* 9"
NINES = ((0x41234B, "8d04f500000000", "89f0"), (0x412352, "01f0", ""), (0x41238B, "8d04cd00000000", "89c8"),
         (0x412394, "01c8", ""), (0x4123C0, "8d04cd00000000", "89c8"), (0x4123C9, "01c8", ""),
         (0x4123F5, "8d04dd00000000", "89d8"), (0x4123FC, "01d8", ""))
GRAPH_CHECKS = (0x411DC8, 0x412005, 0x412311)   # "cmp car, 11": only cars up to 11 have a graph
GREY_OUT = 0x4119D5             # greys the Graph and Showcase buttons out
PICK_COLOUR = 0x411990          # a call car select makes whenever it draws the car
# operands of "cmp x, 15" that let cars below it through: file name code, colour setup, base physics file, three
# physics checks, and the surface directions that reflections are drawn from
BELOW = (0x4510C6, 0x40E3D9, 0x451074, 0x4415DE, 0x4741B4, 0x43A342, 0x46DF75)
# operands of "cmp x, 15" that let 15 through as well: engine sounds in split screen and alone, and level of detail
UP_TO = (0x4469BC, 0x446A28, 0x446E5C, 0x46C8BD)
# operands of "cmp x, 17" that treat 17 and up as traffic: three in the model loader, one for the texture file's name
TRAFFIC_FROM = (0x46D1E2, 0x46D22B, 0x46D3C4, 0x450D4E)
PARKED_HOOK = 0x46D161          # end of the code that makes a parked car a copy of a racer
BUILD_BODY = 0x46D2ED           # model loader, from where it puts the body together
RACERS, MODELS = 0x1113828, 0x1115208           # every car in the race, and the loaded model of each kind of car
# the table of part position blocks, with the operands that use its first entry and the one before it
PART_BLOCKS, BLOCKS_FROM_0, BLOCKS_FROM_1 = 0x1146EC4, (0x474F50, 0x475014), (0x474F66, 0x474FB4, 0x475021)
FACE_TABLE = 0x476385           # size of the table with one 28 byte entry per face of every car in the race
FACES = 19 * 640                # stock 3000; more than that overwrites the cars' own data


def graph_bars(stat):
    """How many pixels each car's bar falls short of a full one, for cars 0 to LAST."""
    values = [row[stat] for row in GRAPH_STATS] + [car["graph"][stat] for car in CARS]
    if stat == 0:
        values = [-seconds for seconds in values]
    ahead = [sum(v > value for v in values) + (values.count(value) - 1) / 2 for value in values]
    short = [round(BAR_RANGE * n / (len(values) - 1)) for n in ahead]
    return short[:len(GRAPH_STATS)] + [0] * (FIRST - len(GRAPH_STATS)) + short[len(GRAPH_STATS):]


def tables(pe, base, strings):
    """The data caves.asm reads and the longer copies of two of the game's tables, for address `base`.

    strings: the game's text.eng, where cars 0-16 are texts 96-112 and later ones were added at the end.
    """
    out, at = bytearray(), {}

    def put(name, data):
        out.extend(bytes(-len(out) % 4))
        at[name] = base + len(out)
        out.extend(data)

    def pointers(name, texts):
        start = len(out) + -len(out) % 4 + 4 * len(texts)
        refs, chars = b"", b""
        for string in texts:
            refs += u32(base + start + len(chars) if string else 0)
            chars += string.encode() + b"\0" if string else b""
        put(name, refs + chars)

    colours = bytearray(pe.read(COLOUR_TABLE, TYPES * 2))
    speeds = bytearray(pe.read(SPEED_TABLE, TYPES * 4))
    for n, car in enumerate(CARS, FIRST):
        colours[n * 2:n * 2 + 2] = bytes(car["colours"])
        speeds[n * 4:n * 4 + 4] = u32(car["top_speed"] << 16)
    put("COLOUR_COPY", colours)
    put("SPEED_COPY", speeds)
    names = [96 + n for n in range(17)] + [text.find(strings, car["name"]) for car in CARS[17 - FIRST:]]
    put("CAR_LIST", struct.pack(f"<{len(names) + 1}H", *names, 0))     # car select
    put("SHINES", b"".join(u32(round(car["shine"] * 256)) for car in CARS))
    put("CREASES", b"".join(u32(round(car["crease"] * 256)) for car in CARS))
    for n in range(len(GRAPHS)):
        bars = graph_bars(n)
        put(f"GRAPH_COPY_{n}", struct.pack(f"<{len(bars)}i", *(12 - short for short in bars)))
    pointers("CARDS", [car["card"] for car in CARS])
    pointers("EMBLEMS", [car["emblem"] for car in CARS])
    pointers("NAMES", [car["name"] for car in CARS])
    pointers("PLAYER_BANKS", ["s" + car["sound"] for car in CARS])
    pointers("OPPONENT_BANKS", ["o" + car["sound"] for car in CARS])
    return bytes(out), at


def repoint(pe, moves):
    """Change every absolute address in the code and data: {old: new}."""
    lo, hi = pe.off(0x401000), pe.off(0x4B8BFF) + 1
    code = bytes(pe.d[lo:hi])
    for old, new in moves.items():
        if u32(old) not in code:
            raise SystemExit(f"roster: nothing uses {old:#x}")
        code = code.replace(u32(old), u32(new))
    pe.d[lo:hi] = code


def patch(pe, exe):
    room = symbol(exe, "g_roster_data")
    data, at = tables(pe, room, (exe.parent / "text.eng").read_bytes())
    pe.fill(room, data)
    pe.fill(room + len(data), bytes(1024 - len(data)))      # must still fit in the array

    detail = pe.va([m.start() for m in re.finditer(rb"\x8b\x90....\x8b\x80....\x89\x94\x24\x9c\0\0\0", pe.d, re.S)][0]) + 12
    colour = pe.find(bytes.fromhex("b99600000039c872"), "opponent colour")
    badge = pe.find(bytes.fromhex("83c40c80ff020f85"), "class badge") + 3
    emblem = pe.find(bytes.fromhex("8b0c045168e8944a00"), "car emblem")
    opponent = pe.u32(badge - 7) - 6
    after_load = LOADED_HOOK + 5 + struct.unpack("<i", pe.read(LOADED_HOOK + 1, 4))[0]
    names = [n for n in at if "COPY" not in n and n != "CAR_LIST"]
    wing = next(car["wing"] for car in CARS if "wing" in car)       # one car has one, the others' are fixed
    wing = {"WING_SPEED": round(wing["speed"] / 3.6 * 65536), "WING_FRAMES": wing["frames"],
            "WING_STEP": round(wing["rise"] * 256 / wing["frames"])}
    blob = assemble(Path(__file__).with_name("caves.asm"), LAST=LAST, COLOURS=COLOURS, GET_TEXT=GET_TEXT,
                    CAR_COLOURS=at["COLOUR_COPY"],
                    DETAIL_HOOK=detail, COLOUR_HOOK=colour, BADGE_HOOK=badge, EMBLEM_HOOK=emblem,
                    BADGE_JUMP=badge + 9 + struct.unpack("<i", pe.read(badge + 5, 4))[0], OPPONENT=opponent,
                    STYLE_HOOK=STYLE_HOOK, STRENGTH_HOOK=STRENGTH_HOOK, CARD_HOOK=CARD_HOOK,
                    PARKED_HOOK=PARKED_HOOK, BUILD_BODY=BUILD_BODY, RACERS=RACERS, MODELS=MODELS,
                    FIXED_WING=FIXED_WING, GREY_OUT=GREY_OUT, SMOOTH=symbol(exe, "smooth_reflections"),
                    AFTER_LOAD=after_load, CODE_ROOM=symbol(exe, "g_code_room"), **wing,
                    EMBLEM_FORMAT=pe.u32(emblem + 5), **{n: at[n] for n in names})
    pieces, entries = struct.unpack_from("<12I", blob), struct.unpack_from("<20I", blob, 48)
    start = 48 + 80
    for va, size in zip(pieces[::2], pieces[1::2]):
        pe.fill(va, blob[start:start + size])
        start += size
    (null_guard, player_sound, opponent_sound, split1, split2, detail_level, card, car_name, moving_wing,
     graph_check, grey_out, menu_name, smooth, own_colours, tombstone, class_d, vec, style, strength,
     parked) = entries

    for n, car in enumerate(CARS, FIRST):
        pe.write(CODES + n * 8, car["code"].encode().ljust(8, b"\0"), car["was"].encode().ljust(8, b"\0"))
        pe.write(WEIGHT_TABLE + n * 12, u32(round(car["weight"] / 100 * 65536)) 
                 + u32(moving_wing if "wing" in car else FIXED_WING))
    for va in BELOW:
        pe.write(va, bytes([LAST + 1]), bytes([FIRST]))
    for va in UP_TO:
        pe.write(va, bytes([LAST]), bytes([FIRST]))
    for va in TRAFFIC_FROM:
        pe.write(va, bytes([max(LAST + 1, 17)]), bytes([17]))
    pe.write(FACE_TABLE, u32(FACES * 28), u32(3000 * 28))
    blocks = symbol(exe, "g_part_blocks")
    for va in BLOCKS_FROM_0:
        pe.write(va, u32(blocks + 4), u32(PART_BLOCKS))
    for va in BLOCKS_FROM_1:
        pe.write(va, u32(blocks), u32(PART_BLOCKS - 4))
    pe.write(PARKED_HOOK, jmp(PARKED_HOOK, parked, 6), bytes.fromhex("81c4a8000000"))

    pe.write(0x41465D, b"\xBB" + u32(at["CAR_LIST"]), b"\xBB" + u32(0x4ACBE3))
    pe.write(0x480BF3, jmp(0x480BF3, null_guard, 6), bytes.fromhex("5156575589c1"))
    pe.write(0x446F8B, jmp(0x446F8B, player_sound), bytes.fromhex("8b74946457"))
    pe.write(0x446EDB, jmp(0x446EDB, opponent_sound, 7), bytes.fromhex("83fa0f7c0231d2"))
    for va, target in ((0x446DBA, split1), (0x446E3F, split2)):
        pe.write(va, jmp(va, target, 7), bytes.fromhex("8bb494a0000000"))
    for va in (0x41F4A5, 0x41F4CC):
        pe.write(va, jmp(va, car_name), bytes.fromhex("b870000000"))
    pe.write(MENU_NAME, b"\x90" * 3 + b"\xBA" + u32(0x1A4) + call(MENU_NAME + 8, menu_name),
             bytes.fromhex("83c060baa4010000") + call(MENU_NAME + 8, GET_TEXT))
    pe.write(PICK_COLOUR, call(PICK_COLOUR, own_colours), call(PICK_COLOUR, 0x412590))
    pe.write(LOADED_HOOK, call(LOADED_HOOK, smooth))
    pe.write(CARD_HOOK, jmp(CARD_HOOK, card, 9), bytes.fromhex("c1f81089e98b448440"))
    for (table, operand), copy in zip(GRAPHS, (n for n in at if n.startswith("GRAPH_COPY"))):
        pe.write(operand, u32(at[copy]), u32(table))
    for va, old, new in NINES:
        pe.write(va, bytes.fromhex(new).ljust(len(old) // 2, b"\x90"), bytes.fromhex(old))
    for va in GRAPH_CHECKS:
        pe.write(va, call(va, graph_check) + b"\x90" * 3, bytes.fromhex("66833d78870e010b"))
    pe.write(GREY_OUT, jmp(GREY_OUT, grey_out, 14), bytes.fromhex("800d6bcc4a0001800d93cc4a0001"))
    pe.write(detail, jmp(detail, detail_level, 7))
    pe.write(colour, jmp(colour, tombstone))
    pe.write(emblem, jmp(emblem, vec, 9))
    pe.write(badge, jmp(badge, class_d, 9))
    pe.write(STYLE_HOOK, jmp(STYLE_HOOK, style, 6), bytes.fromhex("4883f80d7725"))
    pe.write(STRENGTH_HOOK, jmp(STRENGTH_HOOK, strength, 7), bytes.fromhex("8b442408c1f802"))
    # HUD icon number: an added car gets garbage here, so skip anything above 3F instead of only -1
    pe.write(0x479ED9, bytes.fromhex("83fa3f773e909090"), bytes.fromhex("81faffffffff743b"))

    moves = {COLOUR_TABLE: at["COLOUR_COPY"], COLOUR_TABLE + 1: at["COLOUR_COPY"] + 1, SPEED_TABLE: at["SPEED_COPY"]}
    flags = symbol(exe, "g_menu_flags")     # menu settings in the way of the added cars' chosen colours
    for n in range(FIRST, LAST + 1):
        for player, table in enumerate(CAR_COLOUR):
            if u32(table + n) in pe.d:          # not every one of them is a setting
                moves[table + n] = flags + (n - FIRST) * 2 + player
    repoint(pe, moves)

    # fixed load address (the pointers above are absolute)
    flags = pe.opt + 70
    struct.pack_into("<H", pe.d, flags, struct.unpack_from("<H", pe.d, flags)[0] & ~0x40)


if __name__ == "__main__":
    run("roster", patch, lambda pe: pe.read(CODES + FIRST * 8, 3) == b"M12")
