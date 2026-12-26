#!/usr/bin/env python3
"""Install the Bugatti EB 18/3 Chiron's Showcase page, the same way as the Vector M12's.

    python mods/eb183/install_showcase.py

Everything comes from art/, except the history page, which is the EB110's. mods/showcase adds the page and its texts to the exe.
"""
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("m12_showcase", HERE.parent / "m12-car/install_showcase.py")
showcase = importlib.util.module_from_spec(spec)
spec.loader.exec_module(showcase)

if __name__ == "__main__":
    showcase.install(14, "EB18", HERE / "EB18AV.DCT", HERE / "art")
    print("Bugatti EB 18/3 Chiron Showcase: files installed")
