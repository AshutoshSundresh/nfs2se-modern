# Mods

The game has two exes here:

- **modern**, `nfs2se-modern.exe`: built from source by `_toolchain/build.sh`. Most mods are for this one.
- **retail**, `nfs2sen.exe`: the original.

## Modern: applied by the build

Each one also runs alone with `python <script> apply|revert|status`. Reverting restores the exe from just before
that mod, so it also removes the ones applied after it.

| Mod | What it does |
|---|---|
| `particles` | More tyre smoke, dust, snow and gravel |
| `mclaren-colors` | 35 colours for the McLaren F1, 20 for the Ferrari F355, 6 each for the M12 and the EB110 |
| `roster` | Adds the Vector M12 as car 15 and the Bugatti EB110 as car 16: menus, driving, sound, collisions, the EB110's moving wing |
| `showcase` | Adds both cars to the Showcase |
| `crashfix` | Fixes a rare crash while a race loads |
| `fullgrid-traffic` | Lets you turn traffic on in full grid races |
| `bigger-grid` | Full grids of 12 cars, with 16 MB of texture memory |
| `new-track` | Adds Raceway as track 9 |

Two are part of the source instead:

- Bonus car and Class D opponents, in `NFSIISE-source/src/Asm/NFS2SE.asm`.
- `renderer/nfsiise.patch`: supersampling, anisotropic filtering, bloom and sharpening, and borderless full screen.

## Game files: installed by `mods/install_data.py`

| Script | What it installs |
|---|---|
| `m12-car/install_m12.py` | The M12's model, textures, physics and engine sound |
| `m12-car/install_showcase.py` | Its Showcase pictures, video and narration |
| `eb110/install_eb110.py` | The EB110's model, textures, physics, engine sound and horn |
| `eb110/install_showcase.py` | Its Showcase pictures, video and narration |
| `menu/install_menu.py` | Menu cards, badges and names for both cars and Class D |
| `new-track/install_track.py` | Raceway's files, pictures and records |

## Optional

Run these yourself, with `apply`, `revert` or `status`.

| Script | Exe | What it does |
|---|---|---|
| `ai/grid.py` | both | More opponents use the three fastest AI drivers |
| `ai/bonus_cars.py` | both | Bonus car opponents drive at full speed |
| `retail/class_d.py` | retail | Bonus car and Class D opponents |
| `retail/colors.py` | retail | More colours for the FZR 2000 and Tombstone |
| `retail/draw_distance.py` | retail | See further |
| `retail/hi_res.py` | retail | Larger window, 1024x768 rendering |
| `retail/debug_cam.py` | retail | Free camera |
| `retail/tank.py` | retail | Traffic becomes tanks |

## Tools

| Script | What it does |
|---|---|
| `lib/shpi.py` | Lists or extracts the images in a `.QFS` or `.FSH` file |
| `new-track/build_track_art.py` | Makes a track's pictures from four images |
| `new-track/gen_ai_speeds.py` | Makes a track's AI speeds from the shape of its road |
| `m12-car/dct_encode.py` | Encodes a video for the Showcase (needs `pip install imageio-ffmpeg`) |

## Limits worth knowing

- The engine has 16 car slots. A 12-car grid and 4 traffic cars use them all.
- Car numbers 0-14 are the stock cars, 15 is the M12, 16 is the EB110 and 17 is free. 18 and up are traffic.
- Track numbers stop at 9. From 10, two tables run into other data and would have to move.
- The patch scripts use fixed addresses. If you add or remove code in `NFS2SE.asm`, the addresses after it move, and
  the scripts stop with an error instead of patching the wrong place.
