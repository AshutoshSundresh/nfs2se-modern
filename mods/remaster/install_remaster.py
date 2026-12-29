#!/usr/bin/env python3
"""Install the remastered scenery of the stock tracks: Pacific Spirit.

    python mods/remaster/install_remaster.py [apply|revert]

The road, walls and AI stay the game's own. new-track/scenery.c draws the TR03.CTY scenery. The panels it replaces are
hidden by an edit to the game's TR03.COL, which is kept as TR03.COL.bak.
"""
import lzma
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from lib.paths import GAME  # noqa: E402

SE = GAME / "GAMEDATA/TRACKS/SE"
EMPTY = 8               # a picture of the track with nothing on it
# Signs and moving things, which the game still draws
KEPT = {40, 41, 176, 179, *range(182, 196)}


def hide_panels(col):
    d = bytearray(col)
    if d[:4] != b"COLL":
        raise SystemExit("TR03.COL is not a track file")
    for o in struct.unpack_from("<%dI" % struct.unpack_from("<I", d, 12), d, 16):
        kind, count = struct.unpack_from("<HH", d, 20 + o)
        if kind != 2:               # the list of textures
            continue
        for at in range(24 + o, 24 + o + 10 * count, 10):
            picture, = struct.unpack_from("<H", d, at)
            if picture >= EMPTY and picture not in KEPT:
                struct.pack_into("<H", d, at, EMPTY)
    return bytes(d)


def main():
    col, backup = SE / "TR03.COL", SE / "TR03.COL.bak"
    files = sorted((HERE / "pacific-spirit").glob("*.xz"))
    if sys.argv[1:] == ["revert"]:
        if backup.exists():
            backup.replace(col)
        for f in files:
            (SE / f.stem).unlink(missing_ok=True)
        print("Pacific Spirit: the game's own scenery")
        return
    if not backup.exists():
        backup.write_bytes(col.read_bytes())
    for f in files:
        (SE / f.stem).write_bytes(lzma.decompress(f.read_bytes()))
    col.write_bytes(hide_panels(backup.read_bytes()))
    print("Pacific Spirit: remastered scenery installed")


if __name__ == "__main__":
    main()
