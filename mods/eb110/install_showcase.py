#!/usr/bin/env python3
"""Install the Bugatti EB110's Showcase page, the same way as the Vector M12's.

    python mods/eb110/install_showcase.py

Everything comes from art/. mods/showcase adds the page and its texts to the exe.
"""
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("m12_showcase", HERE.parent / "m12-car/install_showcase.py")
showcase = importlib.util.module_from_spec(spec)
spec.loader.exec_module(showcase)

if __name__ == "__main__":
    showcase.install(13, "EB11", HERE / "EB11AV.DCT", HERE / "art")
    print("Bugatti EB110 Showcase: files installed")
