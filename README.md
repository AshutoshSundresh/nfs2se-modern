# Need For Speed II SE mods

Adds three cars, four tracks and a set of fixes to Need For Speed II SE (1997):

- **Vector M12**, **Bugatti EB110 SS** and **Bugatti EB 18/3 Chiron**, each with its own Showcase page
- **Raceway**, **Dolphin Cove**, **Metropolis** and **Yerba Buena**, four more tracks, with AI made for them
- **Pacific Spirit** and **North Country** remastered: sharper textures, sunlight and shadows, and a whole coast or
  countryside around the road
- **Proving Grounds** remastered as a Norwegian test facility at night
- **Outback** remastered at sunset, with Sydney and its harbour, red rock tunnels, a small town, dunes and a gorge
- **Last Resort** remastered as an island, with a beach town, a misty jungle, temples and a mine behind the stone head
- **Class D**, opponents in the three bonus cars
- 12-car grids, with traffic
- more car colours, denser tyre smoke, a sharper renderer, frame rates above 64

[mods.md](mods.md) lists every mod.

## What you need

- Need For Speed II **Special Edition**, on Windows
- [Git for Windows](https://git-scm.com/download/win), which includes Git Bash
- [Python](https://www.python.org/downloads/) 3.9 or newer, with "Add to PATH" ticked in its installer
- About 1.5 GB of free space

## Install

1. Clone this repo.
2. Make a folder in it called `Need For Speed II SE` and copy `FEDATA` and `GAMEDATA` from the CD into it. Use a
   copy: `install_data.py` changes game files and has no undo.
3. In Git Bash, from the repo's folder:

```sh
bash setup.sh                   # gets the compiler, SDL2, NFSIISE and the Python packages
python mods/install_data.py     # adds the cars, pictures, sounds and tracks
bash _toolchain/build.sh        # builds the exe and applies the exe mods
```

`setup.sh` tells you if a game file is missing. Close the game before running the other two.

Play with `Need For Speed II SE/nfs2se-modern.exe`. The new cars and tracks show up once the bonus cars and the bonus
track are unlocked.

If the game is somewhere else, set `NFS2_DIR` to its folder.

## Changing things

- **Leave a mod out:** remove it from the list at the end of `_toolchain/build.sh` and build again. `showcase`
  needs `roster`, and `new-track` needs `fullgrid-traffic`.
- **Change a picture:** replace the PNG in the mod's `art/` folder and run `install_data.py` again.
- **Change how a new car drives:** edit the numbers at the top of `mods/m12-car/install_m12.py`,
  `mods/eb110/install_eb110.py` or `mods/eb183/install_eb183.py`, then run both commands again.
- **Add your own:** see [docs/new-car.md](docs/new-car.md) and [docs/new-track.md](docs/new-track.md).

## Credits

The exe is built on [NFSIISE](https://github.com/zaps166/NFSIISE) by zaps166. [Raceway](mods/new-track/raceway/CREDITS.md),
[Dolphin Cove](mods/new-track/dolphin-cove/CREDITS.md), [Metropolis](mods/new-track/metropolis/CREDITS.md),
[Yerba Buena](mods/new-track/yerba-buena/CREDITS.md), the [EB110](mods/eb110/CREDITS.md) and the
[Chiron](mods/eb183/CREDITS.md) have their own credits.
