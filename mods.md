# Mods

These are for `nfs2se-modern.exe`, which `_toolchain/build.sh` builds from source.

## Exe: applied by the build

Each one also runs alone with `python <script> apply|revert|status`. Reverting restores the exe from just before
that mod, so it also removes the ones applied after it.

| Mod | What it does |
|---|---|
| `particles` | More tyre smoke, dust, snow and gravel |
| `mclaren-colors` | 35 colours for the McLaren F1, 20 for the Ferrari F355, 8 each for the M12 and the EB110, 1 for the Chiron |
| `roster` | Adds the Vector M12 (car 15), Bugatti EB110 (16) and Bugatti EB 18/3 Chiron (17): menus, driving, sound, collisions, smooth reflections, the EB110's moving wing. Ranks them with the stock cars in the car select graph. Gives parked cars full models |
| `showcase` | Adds the three cars to the Showcase |
| `crashfix` | Fixes a rare crash while a race loads and one in the sound mixer |
| `fullgrid-traffic` | Lets you turn traffic on in full grid races |
| `bigger-grid` | Full grids of 12 cars |
| `new-track` | Adds Raceway (track 9), Dolphin Cove (track 1), Metropolis (track 10) and Yerba Buena (track 11, San Francisco with cable cars), with exact walls and a traffic list for tracks that have them. Raises the limits on textures and things to knock over |
| `smooth-motion` | Draws up to the screen's refresh rate instead of 64 frames a second |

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
| `eb183/install_eb183.py` | The Chiron's model, textures, physics, engine sound and horn |
| `eb183/install_showcase.py` | Its Showcase pictures, video and narration |
| `menu/install_menu.py` | Menu cards, badges and names for the three cars and Class D |
| `new-track/install_track.py` | The added tracks' files, pictures and records |
| `remaster/install_remaster.py` | The remastered scenery of Proving Grounds, Outback, Pacific Spirit, Last Resort and North Country. `revert` brings back the game's own |

## Optional

Run these yourself, with `apply`, `revert` or `status`.

| Script | What it does |
|---|---|
| `ai/grid.py` | More opponents use the three fastest AI drivers |
| `ai/bonus_cars.py` | Bonus car opponents drive at full speed |

## Tools

| Script | What it does |
|---|---|
| `lib/shpi.py` | Lists or extracts the images in a `.QFS` or `.FSH` file |
| `new-track/build_track_art.py` | Makes a track's pictures from four images |
| `new-track/make_start_camera.py` | Makes a track's camera flight to the grid |
| `new-track/gen_ai_speeds.py` | Makes a track's AI speeds from the shape of its road |
| `m12-car/dct_encode.py` | Encodes a video for the Showcase (needs `pip install imageio-ffmpeg`) |

## Limits worth knowing

- A race has room for 16 racers and traffic cars (12 and 4 in a full grid), plus the track's objects and parked cars. The
  16 are part of the data multiplayer and replays share.
- Car numbers 0-14 are the stock cars, 15 is the M12, 16 is the EB110 and 17 is the Chiron. 18 and up are traffic.
- The Showcase has room for 15 cars, and all 15 are used.
- Track numbers go up to 15. 1, 9 and 10 are the added tracks.
- Races over a network are drawn at 64 frames a second, without `smooth-motion`.
- The patch scripts use fixed addresses. If you add or remove code in `NFS2SE.asm`, the addresses after it move, and
  the scripts stop with an error instead of patching the wrong place.
