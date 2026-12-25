# Adding a car

A car is a row of `CARS` in `mods/roster/patch_roster.py` plus its files. The Vector M12 is number 15 and the Bugatti
EB110 is 16. Number 17 is free. Traffic starts at 18, so a car after that needs the traffic numbers moved up or the
checks for "is this a car" changed. `mods/m12-car` and `mods/eb110` are the examples.

`carpacks/m12` is the car pack the M12 came from. `carpacks/911gt1` is a Porsche 911 GT1 that is not used yet.

What a car needs:

| | Where the M12 does it |
|---|---|
| Model (`.geo`) and textures (`.qfs`) | `m12-car/model.py`, which reshapes the car pack's; it describes the `.geo` format |
| Physics (`.dat`) | `m12-car/install_m12.py`; see [physics.md](physics.md) |
| Engine sound (`.bnk`) | `m12-car/install_m12.py`, made from the Cala |
| Colours | `NFSIISE-source/src/mod_data.c` and `roster/patch_roster.py` |
| Menu card, badge and name | `menu/install_menu.py` |
| Car number, name, limits, driving and the graph in car select | `CARS` in `roster/patch_roster.py` |
| Showcase page (optional) | `m12-car/install_showcase.py` and `showcase/` |

Showcase pictures: a 640x480 backdrop, three 361x143 stat panels, eight 640x480 slides, a 640x480 history page with
its title in six languages, and the badge.
