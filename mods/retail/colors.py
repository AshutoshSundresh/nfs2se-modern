#!/usr/bin/env python3
"""More colours in the retail game: the FZR 2000 gets the Ferrari F50's, the Tombstone the Jaguar XJ220's.

    python mods/retail/colors.py apply|revert|status
"""
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.paths import CARMODEL, RETAIL_EXE  # noqa: E402
from lib.pe import PE  # noqa: E402

COUNTS = 0x4C56E4               # colours per car, 4 bytes each
DELTAS = CARMODEL / "DELTA.SJH"
BACKUP = CARMODEL / "DELTA.SJH.colorbak"
BLOCK = 192                     # bytes per car in DELTA.SJH
COPIES = ((14, 1), (13, 6))     # FZR 2000 from F50, Tombstone from XJ220
STOCK_COUNT = 1


def main():
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    if action not in ("apply", "revert", "status"):
        raise SystemExit(__doc__)
    pe, deltas = PE(RETAIL_EXE.read_bytes()), bytearray(DELTAS.read_bytes())
    if action != "status":
        if not BACKUP.exists():
            shutil.copyfile(DELTAS, BACKUP)
        source = deltas if action == "apply" else BACKUP.read_bytes()
        for car, other in COPIES:
            take = other if action == "apply" else car
            count = pe.read(COUNTS + other * 4, 4) if action == "apply" else bytes([STOCK_COUNT, 0, 0, 0])
            pe.write(COUNTS + car * 4, count)
            deltas[car * BLOCK:(car + 1) * BLOCK] = source[take * BLOCK:(take + 1) * BLOCK]
        RETAIL_EXE.write_bytes(pe.d)
        DELTAS.write_bytes(deltas)
    print("colors:", "installed" if all(pe.u32(COUNTS + car * 4) != STOCK_COUNT for car, _ in COPIES) else "stock")


if __name__ == "__main__":
    main()
