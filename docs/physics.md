# Car physics files

Both files are inside `GAMEDATA/Sim/CarData/CARDATA.VIV`. The loose copies next to it are not used.

- `p<code>.dat`: the car you drive, 89 numbers
- `<code>.dat`: the same car driven by the computer, 131 numbers

Every number is 32-bit. Most are fixed point (value x 65536).

## `p<code>.dat`

| Number | Meaning |
|---|---|
| 0 | Weight in kg |
| 1 | Gears, counting reverse and neutral. Whole number |
| 2 | Shift time in ticks. Whole number |
| 3-10 | Engine rpm at 1 m/s for reverse, neutral, 1st to 6th |
| 11-18 | Efficiency of each gear |
| 19-59 | Torque in Nm, one entry per 256 rpm |
| 60 | Redline. Whole number |
| 61 | Top speed in m/s. Use a whole number: the game drops the fraction of the speed when it works out drag |
| 62 | Share of the power sent to the front wheels |
| 63, 64 | Braking strength, share of it at the front |
| 73, 74 | Wheelbase in m, share of the grip at the front |
| 78, 79 | Sideways grip, downforce |

Acceleration in m/s2 is `torque x rpm at 1 m/s x efficiency / (10 x weight)`, at most 10 in 1st gear and 8 in the
others. Drag grows with the cube of the speed and cancels the engine's pull at the top speed. The stock cars reach
their top speed at 94-99% of the redline.

## `<code>.dat`

| Number | Meaning |
|---|---|
| 1 | Redline |
| 2-8 | Speed in m/s at which each gear ends |
| 9-64 | Acceleration in m/s2 x 256, one entry per 2 m/s |
| 67-122 | Braking, same layout |

## How real the stock cars are

Weight, torque, redline and top speed mostly match the Showcase. Acceleration does not: 0-60 mph takes about 18% less
time than in reality and 0-100 mph about 10% less. Heavier cars get less grip and weaker brakes.
