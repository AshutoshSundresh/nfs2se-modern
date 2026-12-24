#!/usr/bin/env python3
"""Make the AI drive the bonus cars at full speed.

    python mods/ai/bonus_cars.py apply|revert|status

The bonus cars are McLarens underneath, but their AI files make opponents drive them slowly. This gives each one
the AI file of the closest normal car. Your own driving does not change.
"""
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib import viv  # noqa: E402
from lib.paths import CARDATA  # noqa: E402

SOURCES = {"pfutr": "pmcf1",    # FZR 2000: McLaren F1
           "pdayt": "plgt1",    # Tombstone: Lotus GT1
           "pchev": "pgt90"}    # Bomber: Ford GT90
ARCHIVE = CARDATA / "CARDATA.VIV"


def backup(path):
    return path.with_name(path.name + ".aibak")


def members(path):
    return {name.lower(): data for name, data in viv.read(path)}


def main():
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    if action not in ("apply", "revert", "status"):
        raise SystemExit(__doc__)
    loose = [(CARDATA / f"{car.upper()}{ext}", CARDATA / f"{source.upper()}{ext}")
             for car, source in SOURCES.items() for ext in (".DAT", ".QDA")]
    now = members(ARCHIVE)
    if action == "apply":
        for path in (ARCHIVE, *(car for car, _ in loose)):
            if not backup(path).exists():
                shutil.copyfile(path, backup(path))
        for car, source in loose:
            shutil.copyfile(source, car)
        now = {f"{car}.dat": now[f"{source}.dat"] for car, source in SOURCES.items()}
        viv.write(ARCHIVE, viv.replace(viv.read(ARCHIVE), now))
    elif action == "revert" and backup(ARCHIVE).exists():
        for car, _ in loose:
            shutil.copyfile(backup(car), car)
        stock = members(backup(ARCHIVE))
        viv.write(ARCHIVE, viv.replace(viv.read(ARCHIVE), {f"{car}.dat": stock[f"{car}.dat"] for car in SOURCES}))
    now = members(ARCHIVE)
    done = all(now[f"{car}.dat"] == now[f"{source}.dat"] for car, source in SOURCES.items())
    print("bonus car AI:", "installed" if done else "stock")


if __name__ == "__main__":
    main()
