# Need For Speed II SE mods

Reverse-engineered mods for *Need For Speed II SE* (1997), a 32-bit x86 PE game
(imagebase `0x400000`). No source, no symbols — static disassembly plus live debugging,
shipped as parameterized, reversible Python patch scripts. Three targets:

- **retail** `nfs2sen.exe`: the stock software-renderer exe (run on modern Windows through
  the `DDNFS.dll` DDraw-to-SDL2 shim), patched directly in place.
- **modern** `nfs2se-modern.exe`: rebuilt from the [NFSIISE](https://github.com/zaps166/NFSIISE)
  Glide/OpenGL + SDL2 source port, then patched post-build.
- **game data**: shared files (`CARDATA.VIV`, `MAIN.QFS`, `text.eng`, loose `GAMEDATA`
  car/audio files) used by both exes.

The headline feature is the **Vector M12**, a fully-playable 16th car added to the modern
build (see below). `CURRENT-WORK.md` is the full RE work log.

## Layout

```
mods/                        one directory per mod (reversible Python byte-patchers + assets)
_toolchain/build.sh          builds nfs2se-modern.exe, then applies the post-build patchers
NFSIISE-source/src/
    mclaren_palette.c        relocated car-colour palette (150 entries, compiled into the build)
    Asm/NFS2SE.asm           reassembled game code (carries the roster, opponent-picker and
                             bonus-car source edits that are built straight into the exe)
M12.geo / .qfs / .bnk / .qda original Vector M12 car assets (model/textures/audio), installed
                             into the game by the mods/m12-car scripts
```

Not tracked (external, see `.gitignore`): the game install, the `_toolchain` compiler/SDL
drop, the NFSIISE upstream tree, and build output (`*.exe`, `*.map`, `*.bak`).

## Build

```
bash _toolchain/build.sh
```

Compiles `src/*.c` (local i686 MinGW + SDL2), assembles `NFS2SE.asm` with yasm, links
`nfs2se-modern.exe`, then runs the post-build patchers **in this order**:

1. `particles` — tyre spray effects
2. `mclaren-colors` — relocated colour palette + McLaren paints (needs `mclaren_palette.c`)
3. `roster` — the 16th car (Vector M12) and every M12 exe patch/cave
4. `showcase` — wires the M12 into the car Showcase as car #12
5. `crashfix` — guards a pre-existing race-load AI null-deref

Each patcher is idempotent on a fresh link and reversible via its own `.bak`. The
`bonus-ai-cars-modern` feature is a **source edit** of `NFS2SE.asm` (built straight in, not
a post-build step); `fzr-colors` is **retired** (superseded by `mclaren-colors`) and no
longer runs. Game-data mods (`ai`, `tank`, and the `m12-car` installers — including the
Showcase art and the EA-XA narration — …) are applied separately by the user, not by
`build.sh`.

## The Vector M12 (16th car)

A fully-playable 16th car, the Vector M12 (`carType 15`), added to the modern build. The
stock game ships 15 cars; the M12 repurposes the ex-15th code slot and is wired end to end:
selectable in the menus, with its own model / textures / six factory paints / preview card /
collision + inertia / HUD / engine audio / Vector dashboard emblem, and a bespoke driving
character tuned to the real car.

- **Exe side** — `mods/roster/patch_roster.py` (run last by `build.sh`): extends the
  car-select list to 16 and repoints its loader; sets code-table slot 15 `CITR`→`MCF1`;
  null-guards the resource finder for the new car; redirects the engine-sound banks; forces
  the high-LOD model; bakes a per-frame x87 FPU routine for the driving character (per-frame
  accel limit ≈ 1.75× the McLaren base and a 190 mph top-speed cap); and makes the M12 a
  true **5-speed** via a per-frame cave that drops McLaren's 4th gear and renumbers the
  gearbox to five coherent factory ratios (inventing or rescaling ratios makes the shift
  logic hunt or bog). It also hooks the menu-badge builder for the Class-D badge and
  overrides the car-setup **emblem** so the M12 shows a Vector wordmark instead of the
  knockout logo. ASLR is disabled (fixed base `0x400000`) so raw written pointers resolve,
  and `.text` is made writable for the physics routine's one mutable float.
- **Showcase** — `mods/showcase/patch_showcase.py` wires the M12 into the car Showcase as
  browse-index #12 (its own history page, real stats, 8-slide slideshow, spinning Vector
  badge, and the graph button re-grayed). `mods/m12-car/install_m12_showcase.py` installs
  the Showcase art, and `install_m12_narration.py` re-encodes the M12's spoken intro to
  EA-XA and repacks it as group 12 into the narration `.VIV`s (ENGLISH + SPANISH).
- **Data/art/audio** — `mods/m12-car/*`: adds the model + base physics to `CARDATA.VIV`,
  the textures, the `carg` preview card + `vec5` emblem + "Vector M12" name into
  `MAIN.QFS`/`text.eng`, and the pitched-down engine banks.

RE note: the modern build **ignores the car-data performance fields** for the M12 (top
speed / accel / gearing). Top speed and accel are forced at runtime by the baked FPU
routine, and the 5-speed is imposed by rewriting the *active* gearbox struct each frame
(dropping one McLaren gear) rather than by editing car data — so `tune_physics.py` /
`tune_pfile.py` edits are effectively documentation.

## Mods

| Mod | Target | Effect |
|-----|--------|--------|
| `roster` | modern exe | The 16th single-player car (Vector M12): 16-entry car-select list in a code-cave, repointed loader, code-table slot 15 `CITR`→`MCF1`, and every M12 exe byte-patch/cave (resource null-guard, engine-audio redirect, collision/inertia fix, HUD-glyph guard, top-speed cap + accel, **5-speed gearbox** (drops McLaren's 4th), high-LOD force, Tombstone colour, Class-D menu badge, Vector emblem). |
| `showcase` | modern exe + game data | Wire the M12 into the car Showcase as browse-index #12: history page, real stats, 8-slide slideshow, spinning Vector badge, re-grayed graph. Exe tables/remap in `patch_showcase.py`; art via `m12-car/install_m12_showcase.py`; spoken intro re-encoded to EA-XA and repacked into the narration VIVs by `m12-car/install_m12_narration.py`. |
| `crashfix` | modern exe | Guard a pre-existing, intermittent race-load crash — a garbage AI track-node index is clamped instead of being dereferenced. |
| `m12-car` | game data | The Vector M12's loose data & art — model + physics into `CARDATA.VIV`, textures, preview card + emblem + name into `MAIN.QFS`/`text.eng`, pitched engine banks, plus the Showcase art and EA-XA narration installers (see the per-script notes in the directory). |
| `mclaren-colors` | modern exe | Car-colour system: relocates the stock 89-entry HSV palette to a `const` `.rdata` array expanded to **150** slots, repoints the accessor, and gives the McLaren F1 35 factory colours. The compiled `mclaren_palette.c` also carries the other recolours (Ferrari F50, Ferrari F355, Mustang Mach III, a single-colour Ford GT90, the FZR 2000's Isdera palette) and the M12's 6 Vector paints. |
| `bonus-ai-cars` / `-modern` | retail exe / modern (asm source edit) | Let the opponent picker field the three bonus cars (Bomber/Tombstone/FZR) at new picker values 16–18. |
| `class-d` | retail exe + modern exe + game data | Add a Class D opponent tier (picker value 19; each AI a round-robin bonus car) with its own preview card, gold "D" menu badge, and "Class D" label. Retail picker edit in `patch_class_d.py`; the modern-exe menu-badge wiring rides in `roster/patch_roster.py`; art/strings into `MAIN.QFS` + `text.eng`. |
| `ai` | game data | Round-robin the mid/back grid AI personalities into the three fast/aggressive ones (`PRSONAL.DAT`). |
| `ai-bonus-cars` | game data | Fix AI driving of the FZR 2000, Tombstone and Bomber by swapping their AI blobs in `CARDATA.VIV` for physics-matched donors; player car untouched. |
| `particles` | modern exe | Denser tyre smoke / dust / snow / gravel. |
| `tank` | game data | Wire the unused `TANK.geo` into the civilian traffic pool and give those traffic slots the semi's heavy physics. |
| `hi-res` | retail exe + DDNFS shim | Raise the render/display resolution (game res branches in `nfs2sen.exe`; display/render res in `DDNFS.dll`). |
| `draw-distance` | retail exe | Extend view distance; drop LOD/cull popping. |
| `debug-cam` | retail exe | Force debug mode so the built-in free camera activates. |
| `colors` | retail exe + game data | Give the FZR 2000 all the Ferrari F50 colours and the Tombstone all the Jaguar XJ220 colours (`DELTA.SJH` HSV-delta blocks). |
| `fzr-colors` | modern exe (retired) | Old 6-colour FZR 2000 palette; superseded by `mclaren-colors`. |
| `textures` | tool | EA FSH/QFS (SHPI + RefPack) codec — decode/inspect/extract texture bitmaps to PNG; reused by other mods. |

Run a mod standalone with `python mods/<mod>/<script>.py apply` (`revert` / `status`
where supported; some take `--exe <path>`).

## The car-colour system

The engine keys a car's paint by a byte slot index shared across several **89-entry**
tables: the HSV palette (`0x4AF473`, one bounds-free accessor at `0x45980A`), a per-car
`{base,count}` table (`0x4ADD2F`), and a packed-RGBA minimap table. Every slot 0..88 is in
use and slots ≥89 alias other data, so pushing a car past slot 88 means expanding every
slot-keyed table in lockstep. `mclaren-colors` relocates the palette and minimap table to
larger (**150-entry**) arrays and repoints their accessors; the minimap builder's loop
bound (a signed `imm8` capped at 127) is widened with a `.text` trampoline. The McLaren F1
moves to the new region (35 colours) and the Vector M12's 6 factory paints live at slots
144–149. See `mods/mclaren-colors/patch_mclaren_colors.py` and `mclaren_palette.c`.
