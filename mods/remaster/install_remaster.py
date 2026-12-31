#!/usr/bin/env python3
"""Install the remastered scenery of the stock tracks: Proving Grounds, Outback, Pacific Spirit,
Last Resort and North Country.

    python mods/remaster/install_remaster.py [apply|revert]

The road, walls and AI stay the game's own. new-track/scenery.c draws the TRnn.CTY scenery. The panels it replaces are
hidden by an edit to the game's TRnn.COL. Outback and Last Resort have no empty picture for that, so one of
their pictures is made see-through. The game's own files are kept as .bak.
"""
import lzma
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from lib import shpi  # noqa: E402
from lib.paths import GAME  # noqa: E402

SE = GAME / "GAMEDATA/TRACKS/SE"
# Per track: file number, name, folder, a picture with nothing on it, and the signs and moving things that the game
# still draws, given as picture numbers or as places in the list of textures
TRACKS = (
    (0, "Proving Grounds", "proving-grounds", 150, set(), {
        14, *range(166, 169), 172, 175, *range(182, 185), 212, 224, *range(272, 274), 278,
        *range(285, 287), *range(288, 321)}),
    (2, "Outback", "outback", 60, set(), {
        *range(37, 40), 106, 109, 125, 161, *range(186, 188), 270, *range(295, 298), *range(308, 313)}),
    (3, "Pacific Spirit", "pacific-spirit", 8, {40, 41, 176, 179, *range(182, 196)}, set()),
    (4, "Last Resort", "last-resort", 325, set(), {
        *range(130, 132), 174, *range(284, 287), 301, 432, 433, 503, 631, 643, 648, 665, *range(749, 754)}),
    (5, "North Country", "north-country", 32, set(), {
        *range(47, 49), *range(67, 70), *range(89, 91), 109, *range(140, 154), *range(159, 166),
        211, *range(226, 230), 262, 290, *range(295, 297), 332, 337, 427, 483, 485}),
)

# Texture files in which a picture is made see-through, and the picture's name
CLEARED = {2: (("TR020.QFS", "TR020M.QFS"), b"0060"),
           4: (("TR040.QFS", "TR040M.QFS"), b"0060")}
CLEAR = b"\x78\0\0\0" + struct.pack("<HH", 4, 4) + shpi.pos(0, 0) + b"\xc0\x07" * 16     # 07C0 is see-through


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


def original(path):
    """The game's own file, kept as .bak from the first install."""
    backup = path.with_name(path.name + ".bak")
    if not backup.exists():
        backup.write_bytes(path.read_bytes())
    return backup


def main():
    for number, name, folder, empty, pictures, places in TRACKS:
        col = SE / ("TR%02d.COL" % number)
        sets, cleared = CLEARED.get(number, ((), None))
        files = sorted((HERE / folder).glob("*.xz"))
        if sys.argv[1:] == ["revert"]:
            for f in (col, *(SE / s for s in sets)):
                backup = f.with_name(f.name + ".bak")
                if backup.exists():
                    backup.replace(f)
            for f in files:
                (SE / f.stem).unlink(missing_ok=True)
            print(name + ": the game's own scenery")
            continue
        for f in files:
            (SE / f.stem).write_bytes(lzma.decompress(f.read_bytes()))
        col.write_bytes(hide_panels(original(col).read_bytes(), empty, pictures, places))
        for s in sets:
            segments, tail = shpi.segments(original(SE / s))
            shpi.write(SE / s, shpi.replace(segments, {cleared: CLEAR}), tail)
        print(name + ": remastered scenery installed")


if __name__ == "__main__":
    main()
