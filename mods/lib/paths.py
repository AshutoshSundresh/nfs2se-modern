"""Where things are. Set NFS2_DIR if the game is not in "Need For Speed II SE" next to this repo's mods."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GAME = Path(os.environ.get("NFS2_DIR", ROOT / "Need For Speed II SE"))
SAVES = Path(os.environ.get("NFS2_SAVES", Path(os.environ.get("APPDATA", Path.home())) / ".nfs2se"))
EXE = GAME / "nfs2se-modern.exe"
RETAIL_EXE = GAME / "nfs2sen.exe"
ART = GAME / "FEDATA/PC/ART"
CARDATA = GAME / "GAMEDATA/Sim/CarData"
CARMODEL = GAME / "GAMEDATA/CarModel/pc"
CARPACKS = ROOT / "carpacks"
