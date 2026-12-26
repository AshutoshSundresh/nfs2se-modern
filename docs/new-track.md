# Adding a track

The stock game leaves track numbers 1 and 9 free. Raceway uses 9 and Dolphin Cove uses 1. To replace one, make a copy
of its folder in `mods/new-track` and change its entry in `TRACKS` in `install_track.py`.

1. **Track files.** Put them in `tracks/`, laid out as in `GAMEDATA/TRACKS`, with the track number in each name
   changed to yours (`TR02.TRK` becomes `TR09.TRK`). Anything missing is copied from Outback.
2. **AI.** Community tracks often come with another track's AI files. Make new ones:
   ```sh
   python mods/new-track/gen_ai_speeds.py <track>/tracks/SE/TR09.COL <track>/tracks/SPEEDS 9
   ```
3. **Pictures.** Put these in `art/`, then run `python mods/new-track/build_track_art.py <track>/art` and look at
   `check.png`.

   | File | What it is |
   |---|---|
   | `raw/preview.png` | Photo for the track menu |
   | `raw/logo.png` | Emblem on a transparent background |
   | `raw/scene.png` | Loading and info screens; keep the right side dark for the map |
   | `raw/background.png` | Records screen, with the track's name up the left side |
   | `raw/location.png` | The location, white on black, slanted |
   | `track_outline.png` | The map, on a transparent background |

4. **`track.json`.** Name, track number, lap length, difficulty (`level`), the traffic (4 to 11 vehicle codes, such as
   `BMW5`, or `false` for none), and the short names of its picture files (`files`) and menu badge (`badge`). Each track
   needs its own short names.
5. **`sky.png`** (optional). A 64x64 cloud picture.
6. Run `python mods/install_data.py` and `bash _toolchain/build.sh`.

Optional extras, which Dolphin Cove has:

- **Exact walls** (`tracks/SE/TR<number>.WAL`). The stock game keeps one left and one right wall distance per road
  point, which cannot describe side roads or islands. This file lists the walls as lines instead; the format is at the
  top of `walls.c`. The distances in the `.COL` still steer the AI, so keep them inside the lines. The chase camera follows
  the lines too.
- **Ground.** The game takes the height from the plane through a ground patch's first corner with its stored normal, so every
  patch has to be flat. The patches of a road point can be in any order on an added track.
- **Flight to the grid.** `python mods/new-track/make_start_camera.py <track>` makes one that comes down the road from
  behind the cars. Set `backward_start` in `track.json` so that backward races use their own (one track at most).

The patch also raises the memory the game sets aside for a race from 10 MB to 64 MB, for tracks with larger textures.

Default lap records are worked out from the AI speeds. Existing records are kept, so delete `race.stf` in
`%APPDATA%\.nfs2se\stats` when you change tracks.
