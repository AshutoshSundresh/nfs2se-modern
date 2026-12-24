# Need For Speed II SE mods

Adds a car, a track and a set of fixes to Need For Speed II SE (1997):

- **Vector M12**, a 16th car, with its own Showcase page
- **Raceway**, a ninth track, with AI made for it
- **Class D**, opponents in the three bonus cars
- 12-car grids, with traffic
- more car colours, denser tyre smoke, a sharper renderer

[mods.md](mods.md) lists every mod.

## What you need

The game and the build tools are not in this repo. Put them here:

| What | Where |
|---|---|
| Your own copy of the game | `Need For Speed II SE/` |
| [winlibs](https://winlibs.com/) i686 MinGW | `_toolchain/mingw32/` |
| [yasm](https://yasm.tortall.net/) and [nasm](https://nasm.us/) | `_toolchain/mingw32/bin/` |
| [SDL2](https://github.com/libsdl-org/SDL/releases/tag/release-2.32.10) 2.32.10, the mingw development package | `_toolchain/SDL2-2.32.10/` |
| 32-bit `SDL2.dll`, from the same package | `Need For Speed II SE/` |
| [NFSIISE](https://github.com/zaps166/NFSIISE), the source port the build is based on | `NFSIISE-source/` |

You also need Git Bash and Python 3 with `pip install numpy scipy pillow`.

Get NFSIISE like this, from the root of this repo:

```sh
git clone https://github.com/zaps166/NFSIISE nfsiise-tmp
git -C nfsiise-tmp checkout 66cbaf4
git -C nfsiise-tmp apply "$PWD/mods/renderer/nfsiise.patch"
rm -rf nfsiise-tmp/.git
cp -r nfsiise-tmp/. NFSIISE-source/ && rm -r nfsiise-tmp
```

## Install

Keep a copy of the game folder first: `install_data.py` changes game files and has no undo. Close the game, then:

```sh
python mods/install_data.py     # cars, pictures, sounds, track
bash _toolchain/build.sh        # builds the exe and applies the exe mods
```

Play with `Need For Speed II SE/nfs2se-modern.exe`. The M12 and Raceway show up once the bonus cars and the bonus
track are unlocked.

If the game is somewhere else, set `NFS2_DIR` to its folder.

## Changing things

- **Leave a mod out:** remove it from the list at the end of `_toolchain/build.sh` and build again. `showcase`
  needs `roster`, and `new-track` needs `fullgrid-traffic`.
- **Change a picture:** replace the PNG in the mod's `art/` folder and run `install_data.py` again.
- **Change how the M12 drives:** edit the numbers at the top of `mods/m12-car/install_m12.py`, then run both
  commands again.
- **Add your own:** see [docs/new-car.md](docs/new-car.md) and [docs/new-track.md](docs/new-track.md).
