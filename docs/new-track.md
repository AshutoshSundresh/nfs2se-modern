# Adding a track

Raceway has track number 9, Dolphin Cove 1, Metropolis 10 and Yerba Buena 11. Numbers 12 to 15 are free. Make a copy of one
of their folders in `mods/new-track` and add it to `TRACKS` in `install_track.py`.

1. **Track files.** Put them in `tracks/`, laid out as in `GAMEDATA/TRACKS`, with the track number in each name
   changed to yours (`TR02.TRK` becomes `TR09.TRK`). Anything missing is copied from Outback.
   Files that end in `.xz` are unpacked; pack anything near GitHub's limit of 100 MB.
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
   `fog` (optional) is the colour distant things fade to in the mirror, such as `80586E`.
5. **`sky.png`** (optional). A 64x64 cloud picture.
6. Run `python mods/install_data.py` and `bash _toolchain/build.sh`.

Optional extras:

- **Exact walls** (`tracks/SE/TR<number>.WAL`). The stock game keeps one left and one right wall distance per road
  point, which cannot describe side roads or islands. This file lists the walls as lines instead; the format is at the
  top of `walls.c`. The distances in the `.COL` still steer the AI, so keep them inside the lines. The chase camera follows
  the lines too.
- **Ground.** The game takes the height from the plane through a ground patch's first corner with its stored normal, so every
  patch has to be flat. The patches of a road point can be in any order on an added track.
- **Flight to the grid.** `python mods/new-track/make_start_camera.py <track>` makes one that comes down the road from
  behind the cars. Backward races keep the game's circling camera.
- **Arrow signs for backward races.** Set `backward_signs` in `track.json` and add `tracks/SE/TR<number>B.COL`, a copy of
  the `.COL` whose picture table has the arrows the other way round. Metropolis has this.
- **Light.** Each corner of a panel in the `.TRK` can have its own brightness, in eight steps: three bits per corner in
  the panel's second word. The game also makes a car as bright as the panel under it. A track with its own scenery
  (`.CTY`) needs a `.SHD` file for that, see `shade.c`; without one its cars are never in the shade.
- **Detailed scenery** (`.CTY`, `.PIC`, `.PI2`, `.LIT`). Triangles, repeating pictures and one sheet of light, drawn by the
  graphics card instead of the panels in the `.TRK`. The format is in `scenery.c`. The four
  added tracks and the remastered stock tracks have this.
- **Mist** (`.MST`) on a stretch of a track with detailed scenery. The format is in `mist.c`.
- **Signs in mirrored and backward races** (`.MIR`). Lettering that reads right in a mirrored race, and arrows on walls that
  point the other way in a backward race, on a track with detailed scenery. The format is in `signs.c`. Signs that can be
  knocked over are in the mirrored pictures, `TR<number>0M.QFS`.
- **Cable cars** (`.TRM`). They ride up and down rails, and can be knocked off them. The format is in `trams.c`.

On an added track the second byte of each pair in `.QAS`/`.QPS` is a top speed in m/s for the computer's drivers
(`chase.c`). The game drives those behind the player at up to 2.7 times the file's speed. Values below 12 mean no limit;
EA's files hold 1. `gen_ai_speeds.py ... hairpins` writes the limits.

The patch also raises the game's limits: 64 MB of memory for a race (was 10), 3200 textures per track (was 800), 8192
loaded pictures (was 3000) and 1024 things to knock over (was 256). A `.QFS` can hold 16 MB unpacked.

Default lap records are worked out from the AI speeds. Existing records are kept, so delete `race.stf` in
`%APPDATA%\.nfs2se\stats` when you change tracks.
