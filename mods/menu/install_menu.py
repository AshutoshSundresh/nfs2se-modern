#!/usr/bin/env python3
"""Add the new cars' and Class D's menu cards, badges and names.

    python mods/menu/install_menu.py

To change a picture, replace the PNG in art/ and run it again.
  MAIN.QFS   carg, carh, cari, clsd   preview cards: M12, EB110, Chiron, Class D
             vec5, vecd   Vector badge, bright and dimmed
             eb15, eb1d   EB110 badge
             eb25, eb2d   Chiron badge
             D5, Dd       Class D badge, made from the game's Class B badge
  text.eng   the names
"""
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from lib import shpi, text  # noqa: E402
from lib.paths import ART, GAME  # noqa: E402

CARD_AT = (196, 316)
BADGE_CENTRE = (548, 67)
NAMES = ((111, "Vector M12"), (112, "Bugatti EB110 SS"), (346, "class D"))      # 96 + car number
ADDED = ("Bugatti Chiron 18/3",)     # cars from 17 on: text 113 and up are other menu texts. roster/patch_roster.py finds them

# The letter's opening in the B badge
HOLE = 255
LEFT, TOP, BOTTOM = 27, 14, 29


def right_edge(y):
    return 32 if y < 20 else 31 if y < 28 else 30


def b_to_d(entry):
    """Join the two openings of the B into one."""
    w, h = struct.unpack_from("<2H", entry, 4)
    src = np.frombuffer(entry, np.uint8, w * h, 16).reshape(h, w)
    px = src.copy()
    px[TOP - 1:BOTTOM + 2, LEFT:34] = HOLE
    for y in range(TOP, BOTTOM + 1):
        right = right_edge(y)
        for x in range(LEFT, right + 1):
            end, side = y in (TOP, BOTTOM), x in (LEFT, right)
            if end and side:
                continue                        # rounded corners
            if end or side:
                px[y, x] = src[16, LEFT]
            else:
                near = min((16, 17, 25, 26), key=lambda s: (abs(s - y), s))
                px[y, x] = src[near, LEFT + 1 + (x - LEFT - 1) % 3]
    return entry[:16] + px.tobytes() + entry[16 + w * h:]


def main():
    def card(name):
        return shpi.indexed(Image.open(HERE / "art" / name), *CARD_AT, photo=True)

    def badge(name, dither=True):
        im = Image.open(HERE / "art" / name)
        return shpi.indexed(im, BADGE_CENTRE[0] - im.width // 2, BADGE_CENTRE[1] - im.height // 2, dither)

    parts, tag = shpi.segments(ART / "MAIN.QFS")
    stock = {names[0]: data for names, data in parts}
    shpi.write(ART / "MAIN.QFS", shpi.replace(parts, {
        b"carg": card("card_m12.png"), b"carh": card("card_eb110.png"), b"cari": card("card_chiron.png"),
        b"clsd": card("card_class_d.png"),
        b"vec5": badge("vector_badge.png"), b"vecd": badge("vector_badge_dim.png"),
        b"eb15": badge("eb110_badge.png"), b"eb1d": badge("eb110_badge_dim.png"),
        b"eb25": badge("chiron_badge.png", False), b"eb2d": badge("chiron_badge_dim.png", False),
        b"D5  ": b_to_d(stock[b"B5  "]), b"Dd  ": b_to_d(stock[b"Bd  "])}), tag)

    for name in ("text.eng", "mix/text.eng"):
        path = GAME / name
        if path.exists():
            data = path.read_bytes()
            for number, string in NAMES:
                data = text.put(data, number, string)
            for string in ADDED if name == "text.eng" else ():
                data = text.append(data, string, NAMES[1][0])
            path.write_bytes(data)
    print("menu art and names installed")


if __name__ == "__main__":
    main()
