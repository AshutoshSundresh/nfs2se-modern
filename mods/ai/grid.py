#!/usr/bin/env python3
"""Harder opponents: the first eight grid places cycle through the three fastest AI personalities.

    python mods/ai/grid.py apply|revert|status

PRSONAL.DAT starts with four tables of 12 letters, one personality per grid place (knockout, tournament, one
opponent, full grid). Places 4 to 8 are d-h; this makes them a, b, c, a, b.
"""
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.paths import GAME  # noqa: E402

FILE = GAME / "GAMEDATA/Sim/AI/PRSONAL.DAT"
BACKUP = FILE.with_name("PRSONAL.DAT.rrbak")
TABLES = 48


def main():
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    d = FILE.read_bytes()
    if action == "apply":
        if not BACKUP.exists():
            shutil.copyfile(FILE, BACKUP)
        d = d[:TABLES].translate(bytes.maketrans(b"defgh", b"abcab")) + d[TABLES:]
        FILE.write_bytes(d)
    elif action == "revert" and BACKUP.exists():
        d = BACKUP.read_bytes()
        FILE.write_bytes(d)
    elif action not in ("revert", "status"):
        raise SystemExit(__doc__)
    print("AI grid:", "stock" if b"d" in d[:TABLES] else "installed")


if __name__ == "__main__":
    main()
