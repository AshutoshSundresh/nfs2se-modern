#!/usr/bin/env python3
"""Build the Class D menu badge (D5 selected, Dd dimmed) in MAIN.QFS from the stock Class B badge.

usage: python install_classd_badge.py [game dir]

Each entry is a copy of B5 / Bd (header, position, palette, gold and car) with the letter's two openings
joined into one, which turns the B into a D. The game compares 4-byte names, so they are "D5  " and
"Dd  ". The exe side is mods/roster/patch_roster.py step 12.

If track 9 is installed, run install_track.py revert first and install it again afterwards, because its
backup holds a copy of MAIN.QFS.
"""
import shutil
import struct
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "mods/new-track"))
from install_track import segments, write_shpi  # noqa: E402

HOLE = 255                  # palette index the menu draws as transparent
LEFT = 27                   # column of the opening's left outline
TOP, BOTTOM = 14, 29        # rows of the opening's top and bottom outline


def right_edge(y):
    """Column of the opening's right outline: narrows towards the car's nose."""
    return 32 if y < 20 else 31 if y < 28 else 30


def b_to_d(entry):
    w, h = struct.unpack_from("<2H", entry, 4)
    px = np.frombuffer(entry, np.uint8, w * h, 16).reshape(h, w).copy()
    src = px.copy()
    px[TOP - 1:BOTTOM + 2, LEFT:34] = HOLE
    dark = src[16, LEFT]
    for y in range(TOP, BOTTOM + 1):
        r = right_edge(y)
        for x in range(LEFT, r + 1):
            if y in (TOP, BOTTOM) and x in (LEFT, r):
                continue                                    # rounded corners
            if y in (TOP, BOTTOM) or x in (LEFT, r):
                px[y, x] = dark
            else:
                near = min((16, 17, 25, 26), key=lambda s: (abs(s - y), s))
                px[y, x] = src[near, LEFT + 1 + (x - LEFT - 1) % 3]
    return entry[:16] + px.tobytes() + entry[16 + w * h:]


def main():
    game = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "Need For Speed II SE"
    path = game / "FEDATA/PC/ART/MAIN.QFS"
    ents, tag = segments(path)
    art = {n: data for names, data in ents for n in names}
    new = {b"D5  ": b_to_d(art[b"B5  "]), b"Dd  ": b_to_d(art[b"Bd  "])}
    out = [(names, new.pop(names[0], data)) for names, data in ents]
    out += [([n], data) for n, data in new.items()]
    backup = path.with_name("MAIN.QFS.classdbadge.bak")
    if not backup.exists():
        shutil.copyfile(path, backup)
    write_shpi(path, out, tag)
    print("Class D badge installed")


if __name__ == "__main__":
    main()
