# Adding a car

There is no ready-made installer for another car. The Vector M12 took the only easy slot, number 15; a 17th car
would have to take a traffic car's number and raise the same limits again. Use `mods/m12-car` and `mods/roster` as
the example.

`carpacks/m12` is the car pack the M12 came from. `carpacks/911gt1` is a Porsche 911 GT1 that is not used yet.

What a car needs:

| | Where the M12 does it |
|---|---|
| Model (`.geo`) and textures (`.qfs`) | `m12-car/model.py`, which reshapes the car pack's; it describes the `.geo` format |
| Physics (`.dat`) | `m12-car/install_m12.py`; see [physics.md](physics.md) |
| Engine sound (`.bnk`) | `m12-car/install_m12.py`, made from the Cala |
| Colours | `NFSIISE-source/src/mod_data.c` and `roster/patch_roster.py` |
| Menu card, badge and name | `menu/install_menu.py` |
| Car number, limits and driving | `roster/patch_roster.py` and `roster/caves.asm` |
| Showcase page (optional) | `m12-car/install_showcase.py` and `showcase/` |

Showcase pictures: a 640x480 backdrop, three 361x143 stat panels, eight 640x480 slides, a 640x480 history page with
its title in six languages, and the badge.
