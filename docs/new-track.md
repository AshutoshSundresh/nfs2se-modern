# Adding a track

Track 9 is the only free number, and Raceway uses it. To put another track there, make a copy of
`mods/new-track/raceway` and point `TRACK` in `install_track.py` at it.

1. **Track files.** Put them in `tracks/`, laid out as in `GAMEDATA/TRACKS`, with the track number in each name
   changed to 9 (`TR02.TRK` becomes `TR09.TRK`). Anything missing is copied from Outback.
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

4. **`track.json`.** Name, lap length, and whether the track has traffic.
5. Run `python mods/install_data.py` and `bash _toolchain/build.sh`.

Default lap records are worked out from the AI speeds. Existing records are kept, so delete `race.stf` in
`%APPDATA%\.nfs2se\stats` when you change tracks.
