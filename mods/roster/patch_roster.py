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
from lib.pe import assemble, call, jmp, run, symbol, u32  # noqa: E402

# In order from car 15; the last free number is 17. A car also needs its colours in NFSIISE-source/src/mod_data.c.
CARS = (
    {"code": "M12", "was": "CITR",
     "name": "Vector M12",      # in the race results. The menus use texts 111 and up, see menu/install_menu.py
     "colours": (144, 6),       # first palette entry and count
     "top_speed": 85,           # m/s, as in the car's install script
     "weight": 1633,            # kg, as in the car's install script
     "graph": (4, 5, 1, 2),     # see GRAPHS
     "shine": 0.55,             # reflection strength in high car detail, 1 = as strong as other cars
     "card": "carg", "emblem": "vec",       # names in MAIN.QFS
     "sound": "M12"},           # sM12.bnk and oM12.bnk
    {"code": "EB11", "was": "OPP", "name": "Bugatti EB110 SS", "colours": (150, 6), "top_speed": 97, "weight": 1418,
     "graph": (10, 10, 8, 8), "shine": 0.55,
     "wing": {"speed": 120,     # km/h, pops up above this
              "rise": 38, "frames": 20},        # RISE in eb110/shape.py, and how long it takes
     "card": "carh", "emblem": "eb1",
     "sound": "EB11"},
)
FIRST = 15
LAST = FIRST + len(CARS) - 1
COLOURS = 156                   # palette entries, as in mclaren-colors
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
# Car select's graph: acceleration, top speed, braking and handling. The stock cars are ranked 1 to 12, 12 is best,
# which follows their 0-150 mph time, top speed, braking strength and sideways grip. Each table with where it is read.
GRAPHS = ((0x4AC073, 0x412347), (0x4AC037, 0x412384), (0x4AC0EB, 0x4123B9), (0x4AC0AF, 0x4123F1))
GRAPH_CHECKS = (0x411DC8, 0x412005, 0x412311)   # "cmp car, 11": only cars up to 11 have a graph
GREY_OUT = 0x4119D5             # greys the Graph and Showcase buttons out
# operands of "cmp x, 15" that let cars below it through: file name code, colour setup, base physics file, three
# physics checks, and the surface directions that reflections are drawn from
BELOW = (0x4510C6, 0x40E3D9, 0x451074, 0x4415DE, 0x4741B4, 0x43A342, 0x46DF75)
# operands of "cmp x, 15" that let 15 through as well: engine sounds in split screen and alone, and level of detail
UP_TO = (0x4469BC, 0x446A28, 0x446E5C, 0x46C8BD)


def tables(pe, base):
    """The data caves.asm reads and the longer copies of two of the game's tables, for address `base`."""
    out, at = bytearray(), {}

    def put(name, data):
        out.extend(bytes(-len(out) % 4))
        at[name] = base + len(out)
        out.extend(data)

    def pointers(name, texts):
        start = len(out) + -len(out) % 4 + 4 * len(texts)
        refs, chars = b"", b""
        for text in texts:
            refs += u32(base + start + len(chars) if text else 0)
            chars += text.encode() + b"\0" if text else b""
        put(name, refs + chars)

    colours = bytearray(pe.read(COLOUR_TABLE, TYPES * 2))
    speeds = bytearray(pe.read(SPEED_TABLE, TYPES * 4))
    for n, car in enumerate(CARS, FIRST):
        colours[n * 2:n * 2 + 2] = bytes(car["colours"])
        speeds[n * 4:n * 4 + 4] = u32(car["top_speed"] << 16)
    put("COLOUR_COPY", colours)
    put("SPEED_COPY", speeds)
    put("CAR_LIST", "".join(chr(0x60 + n) for n in range(LAST + 1)).encode("utf-16le") + b"\0\0")  # car select
    put("SHINES", b"".join(u32(round(car["shine"] * 256)) for car in CARS))
    for n, (table, _) in enumerate(GRAPHS):
        put(f"GRAPH_COPY_{n}", pe.read(table, FIRST * 4) + b"".join(u32(car["graph"][n]) for car in CARS))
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
    data, at = tables(pe, room)
    pe.fill(room, data)
    pe.fill(room + len(data), bytes(1024 - len(data)))      # must still fit in the array

    detail = pe.va([m.start() for m in re.finditer(rb"\x8b\x90....\x8b\x80....\x89\x94\x24\x9c\0\0\0", pe.d, re.S)][0]) + 12
    colour = pe.find(bytes.fromhex("b99600000039c872"), "opponent colour")
    badge = pe.find(bytes.fromhex("83c40c80ff020f85"), "class badge") + 3
    emblem = pe.find(bytes.fromhex("8b0c045168e8944a00"), "car emblem")
    opponent = pe.u32(badge - 7) - 6
    names = [n for n in at if "COPY" not in n and n != "CAR_LIST"]
    wing = next(car["wing"] for car in CARS if "wing" in car)       # one car has one, the others' are fixed
    wing = {"WING_SPEED": round(wing["speed"] / 3.6 * 65536), "WING_FRAMES": wing["frames"],
            "WING_STEP": round(wing["rise"] * 256 / wing["frames"])}
    blob = assemble(Path(__file__).with_name("caves.asm"), LAST=LAST, COLOURS=COLOURS, GET_TEXT=GET_TEXT,
                    DETAIL_HOOK=detail, COLOUR_HOOK=colour, BADGE_HOOK=badge, EMBLEM_HOOK=emblem,
                    BADGE_JUMP=badge + 9 + struct.unpack("<i", pe.read(badge + 5, 4))[0], OPPONENT=opponent,
                    STYLE_HOOK=STYLE_HOOK, STRENGTH_HOOK=STRENGTH_HOOK, CARD_HOOK=CARD_HOOK,
                    FIXED_WING=FIXED_WING, GREY_OUT=GREY_OUT, **wing,
                    EMBLEM_FORMAT=pe.u32(emblem + 5), **{n: at[n] for n in names})
    pieces, entries = struct.unpack_from("<10I", blob), struct.unpack_from("<16I", blob, 40)
    start = 40 + 64
    for va, size in zip(pieces[::2], pieces[1::2]):
        pe.fill(va, blob[start:start + size])
        start += size
    (null_guard, player_sound, opponent_sound, split1, split2, detail_level, card, car_name, moving_wing,
     graph_check, grey_out, tombstone, class_d, vec, style, strength) = entries

    for n, car in enumerate(CARS, FIRST):
        pe.write(CODES + n * 8, car["code"].encode().ljust(8, b"\0"), car["was"].encode().ljust(8, b"\0"))
        pe.write(WEIGHT_TABLE + n * 12, u32(round(car["weight"] / 100 * 65536)) 
                 + u32(moving_wing if "wing" in car else FIXED_WING))
    for va in BELOW:
        pe.write(va, bytes([LAST + 1]), bytes([FIRST]))
    for va in UP_TO:
        pe.write(va, bytes([LAST]), bytes([FIRST]))

    pe.write(0x41465D, b"\xBB" + u32(at["CAR_LIST"]), b"\xBB" + u32(0x4ACBE3))
    pe.write(0x480BF3, jmp(0x480BF3, null_guard, 6), bytes.fromhex("5156575589c1"))
    pe.write(0x446F8B, jmp(0x446F8B, player_sound), bytes.fromhex("8b74946457"))
    pe.write(0x446EDB, jmp(0x446EDB, opponent_sound, 7), bytes.fromhex("83fa0f7c0231d2"))
    for va, target in ((0x446DBA, split1), (0x446E3F, split2)):
        pe.write(va, jmp(va, target, 7), bytes.fromhex("8bb494a0000000"))
    for va in (0x41F4A5, 0x41F4CC):
        pe.write(va, jmp(va, car_name), bytes.fromhex("b870000000"))
    pe.write(CARD_HOOK, jmp(CARD_HOOK, card, 9), bytes.fromhex("c1f81089e98b448440"))
    for (table, operand), copy in zip(GRAPHS, (n for n in at if n.startswith("GRAPH_COPY"))):
        pe.write(operand, u32(at[copy]), u32(table))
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
            moves[table + n] = flags + (n - FIRST) * 2 + player
    repoint(pe, moves)

    # fixed load address (the pointers above are absolute)
    flags = pe.opt + 70
    struct.pack_into("<H", pe.d, flags, struct.unpack_from("<H", pe.d, flags)[0] & ~0x40)


if __name__ == "__main__":
    run("roster", patch, lambda pe: pe.read(CODES + FIRST * 8, 3) == b"M12")
