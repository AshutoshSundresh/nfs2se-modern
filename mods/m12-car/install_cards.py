#!/usr/bin/env python3
"""Replace the Vector M12 (carg) and Class D (clsd) cards in MAIN.QFS.

usage: python install_cards.py [game dir]

Both entries must already exist (install_mainqfs.py here and in mods/class-d add them). If track 9 is
installed, run install_track.py revert first and install it again afterwards, because its backup holds
a copy of MAIN.QFS.
"""
import shutil
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "mods/new-track"))
from install_track import indexed, segments, write_shpi  # noqa: E402

CARDS = {b"carg": ROOT / "mods/m12-car/assets/card_m12.png",
         b"clsd": ROOT / "mods/class-d/assets/card_clsd.png"}
POSITION = (196, 316)       # same as every stock card


def main():
    game = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "Need For Speed II SE"
    path = game / "FEDATA/PC/ART/MAIN.QFS"
    ents, tag = segments(path)
    missing = set(CARDS) - {n for names, _ in ents for n in names}
    if missing:
        raise SystemExit(f"MAIN.QFS has no {sorted(missing)}")
    out = []
    for names, data in ents:
        card = next((CARDS[n] for n in names if n in CARDS), None)
        out.append((names, indexed(Image.open(card), *POSITION) if card else data))
    backup = path.with_name("MAIN.QFS.cardbak")
    if not backup.exists():
        shutil.copyfile(path, backup)
    write_shpi(path, out, tag)
    print("cards installed: Vector M12, Class D")


if __name__ == "__main__":
    main()
