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
from lib.pe import assemble, compile_c, jmp, run, u32  # noqa: E402
from install_track import LOGO_CENTRE, TRACKS, logo_width  # noqa: E402

SECTION = b".trk9"
SYMBOLS = ("idx_to_num num_to_idx logo_x stats_name prh_name info_lang info_level race_name "
           "race_traffic menu_traffic menu2_traffic traffic_label tuning start_camera traffic_car "
           "ground_search ground_next ground_previous").split()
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
EDITS = ((0x47C72D, "83f808", "83f809"),                                # last loading screen
         # locked bonus track: menu entries 7 and up fall back to the first, not only 7
         (0x41432D, "3c077508", "3c077208"),
         (0x4146DB, "80ff070f85", "80ff070f82"),
         (0x4167AC, "80fa070f85", "80fa070f82"),
         (0x416901, "803d904a1101070f85", "803d904a1101070f82"),
         (0x416C33, "803d904a1101077405", "803d904a1101077305"),
         )
# number of tracks on the info, records, per-car and personal statistics screens
COUNTS = ((0x42132C, "66c78424c4010000"), (0x421A5F, "66c78424e4000000"), (0x420ACF, "66c78424e4000000"),
          (0x429ACE, "66c7442478"))
# the game's own memory, set aside at start-up: everything a race loads has to fit in it
MEMORY = "ba0000a000b8e8030000"         # mov edx, size ; mov eax, 1000 (most blocks)
OLD_MEMORY, NEW_MEMORY = 0xA00000, 0x4000000
# walls.asm: the game's wall check and chase camera, for tracks with exact walls
WALL_HOOKS = ((0x46AB8E, "895424448b6a0f"), (0x46AC86, "8991c0000000"), (0x46AE1C, "8b1584351101c1e30201da"),
              (0x46AE74, "8b1584351101c1e00201d0"), (0x46B36B, "8d9918010000"), (0x46B392, "8b1584351101c1e30201da"),
              (0x44D3F4, "31d2668b501c"))
WALL_DATA = {"NODES": 0x1113584, "TRACK": 0x1113490, "FOLDER": 0x1115160, "CAMERA_KEEP": 0x44D8A7}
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
    dwords["indexes"] = [pe.u32(STOCK_INDEXES + 4 * i) for i in range(9)] + [0]
    dwords["load_names"] = [pe.u32(STOCK_LOAD_NAMES + 4 * i) for i in range(9)] + [0]
    for i, t in enumerate(TRACKS):
        dwords["indexes"][t.number] = 8 + i
    words = {"logo_xs": list(struct.unpack("<8h", pe.read(STOCK_LOGO_XS, 16)))
             + [LOGO_CENTRE[0] - logo_width(t) // 2 for t in TRACKS],
             "levels": [0] * 8 + [LEVELS[t.info["level"]] for t in TRACKS],
             "name_list": [0x40 + i for i in range(8)] + ids + [0]}
    size = sum(4 * (count if name not in ("indexes", "load_names") else 10) for name in dwords)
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
        BACKWARD_START=next(t.number for t in TRACKS if t.info.get("backward_start")),
        LABEL_NEXT=TRAFFIC_LABEL + 5 + struct.unpack("<i", label[1:])[0],
        **{k: at[k] for k in ("numbers", "indexes", "logo_xs", "rec_names", "prh_names", "levels", "name_list",
                              "empty_roads", "added", "traffic_lists")})
    at.update(zip(SYMBOLS, struct.unpack_from(f"<{len(SYMBOLS)}I", code)))

    for site, old, name in HOOKS + ((TRAFFIC_LABEL, label.hex(), "traffic_label"),):
        old = bytes.fromhex(old)
        pe.write(site, jmp(site, at[name], len(old)), old)
    for site, old, op, name in TABLE_READS:
        old = bytes.fromhex(old)
        pe.write(site, (bytes.fromhex(op) + u32(at[name])).ljust(len(old), b"\x90"), old)
    for site, old, new in EDITS:
        pe.write(site, bytes.fromhex(new), bytes.fromhex(old))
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
    hooks = assemble(here / "walls.asm", CODE_VA=va + len(code), **WALL_DATA,
                     **{n.upper(): at[n] for n in ("car_wall", "wall_frame", "wall_road_offset", "camera_place")})
    for (site, old), target in zip(WALL_HOOKS, struct.unpack_from(f"<{len(WALL_HOOKS)}I", hooks)):
        old = bytes.fromhex(old)
        pe.write(site, jmp(site, target, len(old)), old)
    pe.add_section(WALL_SECTION, code + hooks)


if __name__ == "__main__":
    run("track9", patch, lambda pe: pe.has_section(SECTION))
