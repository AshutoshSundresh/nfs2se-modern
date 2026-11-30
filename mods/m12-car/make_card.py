#!/usr/bin/env python3
"""Prepare the Vector M12 car-select preview card (assets/carg.png) from the user's artwork.

The source is already the exact card size (306x146), so this does NOT resize, crop, or overlay
anything -- it keeps the source's authored RGBA (the transparent border/curve of the card shape),
which install_mainqfs.py feathers into the stock-style soft edge (the FSH entry is 8-bit indexed).
"""
from __future__ import annotations
from pathlib import Path
from PIL import Image

HERE  = Path(__file__).resolve().parent
OUT   = HERE / "assets" / "carg.png"
SRC   = HERE.parents[0] / "class-d" / "card_vector_m12.png"
W, H  = 306, 146

def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    im = Image.open(SRC).convert("RGBA")   # keep authored alpha (card shape / transparent border)
    if im.size != (W, H):
        raise SystemExit("card art is %s, expected %dx%d (do not resize)" % (im.size, W, H))
    im.save(OUT)
    print("wrote %s (%dx%d, RGBA) from %s, unmodified" % (OUT, W, H, SRC.name))

if __name__ == "__main__":
    main()
