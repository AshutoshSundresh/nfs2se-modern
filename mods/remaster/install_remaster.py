#!/usr/bin/env python3
"""Install the remastered scenery of the stock tracks: Proving Grounds, Pacific Spirit and North Country.

    python mods/remaster/install_remaster.py [apply|revert]

The road, walls and AI stay the game's own. new-track/scenery.c draws the TRnn.CTY scenery. The panels it replaces are
hidden by an edit to the game's TRnn.COL, which is kept as TRnn.COL.bak.
"""
import lzma
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from lib.paths import GAME  # noqa: E402

SE = GAME / "GAMEDATA/TRACKS/SE"
# Per track: file number, name, folder, a picture with nothing on it, and the signs and moving things that the game
# still draws, given as picture numbers or as places in the list of textures
TRACKS = (
    (0, "Proving Grounds", "proving-grounds", 150, set(), {
        14, *range(166, 169), 172, 175, *range(182, 185), 212, 224, *range(272, 274), 278,
        *range(285, 287), *range(288, 321)}),
    (3, "Pacific Spirit", "pacific-spirit", 8, {40, 41, 176, 179, *range(182, 196)}, set()),
    (5, "North Country", "north-country", 32, set(), {
        *range(47, 49), *range(67, 70), *range(89, 91), 109, *range(140, 154), *range(159, 166),
        211, *range(226, 230), 262, 290, *range(295, 297), 332, 337, 427, 483, 485}),
)


def hide_panels(col, empty, pictures, places):
    d = bytearray(col)
    if d[:4] != b"COLL":
        raise SystemExit("The .COL is not a track file")
    for o in struct.unpack_from("<%dI" % struct.unpack_from("<I", d, 12), d, 16):
        kind, count = struct.unpack_from("<HH", d, 20 + o)
        if kind != 2:               # the list of textures
            continue
        for n in range(count):
            at = 24 + o + 10 * n
            picture, = struct.unpack_from("<H", d, at)
            if picture >= 8 and picture not in pictures and n not in places:    # 0-7 are the horizon
                struct.pack_into("<H", d, at, empty)
    return bytes(d)


def main():
    for number, name, folder, empty, pictures, places in TRACKS:
        col = SE / ("TR%02d.COL" % number)
        backup = col.with_name(col.name + ".bak")
        files = sorted((HERE / folder).glob("*.xz"))
        if sys.argv[1:] == ["revert"]:
            if backup.exists():
                backup.replace(col)
            for f in files:
                (SE / f.stem).unlink(missing_ok=True)
            print(name + ": the game's own scenery")
            continue
        if not backup.exists():
            backup.write_bytes(col.read_bytes())
        for f in files:
            (SE / f.stem).write_bytes(lzma.decompress(f.read_bytes()))
        col.write_bytes(hide_panels(backup.read_bytes(), empty, pictures, places))
        print(name + ": remastered scenery installed")


if __name__ == "__main__":
    main()
