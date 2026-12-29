#!/usr/bin/env python3
"""Install the game files the mods need. Run it once before _toolchain/build.sh, and again after changing any art."""
import subprocess
import sys
from pathlib import Path

for script in ("m12-car/install_m12.py", "m12-car/install_showcase.py", "eb110/install_eb110.py",
               "eb110/install_showcase.py", "eb183/install_eb183.py", "eb183/install_showcase.py",
               "menu/install_menu.py", "new-track/install_track.py", "remaster/install_remaster.py"):
    subprocess.run([sys.executable, str(Path(__file__).resolve().parent / script)], check=True)
