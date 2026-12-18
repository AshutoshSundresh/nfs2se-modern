# Need For Speed II SE: Vector M12 and mods, setup

Reverse-engineered mods for Need For Speed II SE (1997). The main one is the Vector M12, a 16th car
added to a from-source "modern" build of the game. For the mod list and the reverse-engineering
notes, see [`mods.md`](mods.md).

This repo contains the patch scripts and the M12's assets. It does not contain the game, the
compiler toolchain, or the upstream source port; those are copyrighted or large, so they are not
committed (see `.gitignore`). Supply those three, point the build at them, then build and apply the
mods.

## 1. What you must supply

| # | Thing | Where it goes | Notes |
|---|-------|---------------|-------|
| 1 | NFS II SE install | `Need For Speed II SE/` (repo root) | Its `GAMEDATA` / `FEDATA` data tree. You must own a copy; EA's files are not shipped here. The built exe is written into this folder. |
| 2 | i686 MinGW toolchain | `_toolchain/mingw32/` | [winlibs](https://winlibs.com/) i686 build. Must provide `gcc`, `ld`, `windres`. |
| 2 | yasm | on `PATH` (e.g. `_toolchain/mingw32/bin/`) | Assembles the game's `.asm`. |
| 2 | SDL2 2.32.10 (mingw dev) | `_toolchain/SDL2-2.32.10/i686-w64-mingw32/` | The `i686-w64-mingw32` flavour. `SDL2.dll` must also sit next to the game exe at runtime. |
| 3 | Upstream NFSIISE source | `NFSIISE-source/src/` | zaps166's [NFSIISE](https://github.com/zaps166/NFSIISE) tree. Our two tracked files (`Asm/NFS2SE.asm`, `mclaren_palette.c`) overlay it; the rest (renderer, SDL glue) comes from upstream. |
| 4 | Python 3 + `numpy`, `scipy`, `Pillow`, `imageio_ffmpeg` | | `pip install numpy scipy Pillow imageio_ffmpeg`. `imageio_ffmpeg` is only needed if you re-encode the Showcase video; the finished `mods/m12-car/M12AV.DCT` is already in the repo. |
| 5 | Git Bash (a `bash` shell) | | `build.sh` is a bash script and shells out to `python`. |

After step 3 the source tree should look like:

```
NFSIISE-source/src/
    *.c  *.h            from upstream NFSIISE
    mclaren_palette.c   ours (tracked)
    Asm/NFS2SE.asm      ours (tracked; the reassembled game code w/ roster + opponent edits)
```

## 2. Point the build at your paths

`_toolchain/build.sh` hard-codes absolute paths to the original author's machine. Edit the top of
the file so these match your layout:

```sh
TC="/c/.../_toolchain"                 # the toolchain folder
SRC="/c/.../NFSIISE-source/src"        # the source folder
GAMEDIR="/c/.../Need For Speed II SE"  # your game install (build output lands here)
```

(`MINGW`, `SDL`, and `OUT` are derived from those three.)

## 3. Build the modern exe

```sh
bash _toolchain/build.sh
```

This compiles the C, assembles `NFS2SE.asm`, links `Need For Speed II SE/nfs2se-modern.exe`, then
applies the exe-side patchers in order:

1. `particles`: denser tyre spray
2. `mclaren-colors`: relocated colour palette + paints
3. `roster`: the 16th car (Vector M12) and every M12 exe patch/cave
4. `showcase`: wires the M12 into the car Showcase
5. `crashfix`: guards a race-load null-deref

Each patcher is reversible via its own `.bak` and idempotent on a fresh link. The build is
deterministic: same inputs, same exe.

## 4. Apply the game-data mods

`build.sh` only patches the exe. The M12's data, art, and audio live in EA data files and are
installed separately. Run each with `apply` (all reversible via `revert`, inspectable via `status`):

```sh
python mods/m12-car/install_m12.py          apply   # model + base physics + textures -> CARDATA.VIV, CarModel
python mods/m12-car/install_mainqfs.py      apply   # car-select preview card -> MAIN.QFS
python mods/m12-car/install_text.py         apply   # "Vector M12" name -> text.eng
python mods/m12-car/install_m12_logo.py     apply   # Vector dashboard wordmark -> MAIN.QFS
python mods/m12-car/install_m12_showcase.py apply   # Showcase backdrop / stats / slideshow art
python mods/m12-car/install_m12_narration.py apply  # spoken intro re-encoded into the narration VIVs
```

The other scripts in `mods/m12-car/` (`dct_encode.py`, `make_card.py`, `remove_plate.py`,
`pitch_m12_audio.py`, `tune_*.py`, `diag_geo_swap.py`) are the authoring tools that produced the
assets above; a normal install does not run them.

## 5. Play

Launch `nfs2se-modern.exe` from the game folder, with `SDL2.dll` present. The Vector M12 is the 16th
car, selectable in the menus, with its own model, paints, audio, HUD, Showcase page, and a 5-speed
gearbox tuned to the real car.

## The two targets

The mods address two builds of the same SE game:

- **modern** `nfs2se-modern.exe`: the subject of this guide. Rebuilt from the NFSIISE Glide/OpenGL +
  SDL2 source port, then patched post-build. The Vector M12 lives here.
- **retail** `nfs2sen.exe`: the stock software-renderer exe, patched in place and run through the
  `DDNFS.dll` DDraw-to-SDL2 shim. Some mods (`hi-res`, `draw-distance`, `debug-cam`, `colors`,
  retail `bonus-ai-cars`) target this one instead.

Run any individual mod standalone with `python mods/<mod>/<script>.py apply` (`revert` / `status`
where supported; some take `--exe <path>`). See [`mods.md`](mods.md) for the full list and what each
one does.
