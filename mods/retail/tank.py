#!/usr/bin/env python3
"""Turn traffic into tanks in the retail game (nfs2sen.exe), using the game's unused tank model.

    python mods/retail/tank.py apply|revert|status

To keep some normal traffic, remove its number from TRAFFIC; revert before changing it.
"""
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib import viv  # noqa: E402
from lib.paths import CARDATA, RETAIL_EXE  # noqa: E402
from lib.pe import swap_edits  # noqa: E402

CAR_NAMES = 0x4C5FE0            # 8 bytes per car
TRAFFIC = {16: b"OPP", 17: b"TRAF", 18: b"CITR", 19: b"COMC", 20: b"SBUS", 21: b"SEMI", 22: b"VANA", 23: b"QUAT"}
HEAVY = "ptr20.dat"             # the school bus's physics
LIGHT = ("PTR18.DAT", "PTR19.DAT", "PTR21.DAT", "PTR22.DAT", "PTR23.DAT")
ARCHIVE = CARDATA / "CARDATA.VIV"
BACKUP = CARDATA / "CARDATA.VIV.tankbak"


def main():
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    if action not in ("apply", "revert", "status"):
        raise SystemExit(__doc__)
    swap_edits("tank", action, [(RETAIL_EXE, [(CAR_NAMES + car * 8, name.ljust(8, b"\0"), b"TANK\0\0\0\0")
                                              for car, name in TRAFFIC.items()])])
    if action == "apply" and not BACKUP.exists():
        shutil.copyfile(ARCHIVE, BACKUP)
    if action != "status" and BACKUP.exists():
        stock = {name.lower(): data for name, data in viv.read(BACKUP)}
        viv.write(ARCHIVE, viv.replace(viv.read(ARCHIVE), {
            name: stock[HEAVY if action == "apply" else name.lower()] for name in LIGHT}))


if __name__ == "__main__":
    main()
