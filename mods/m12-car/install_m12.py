#!/usr/bin/env python3
"""Install the Vector M12's model, textures, physics and engine sound. mods/roster adds the car to the exe.

    python mods/m12-car/install_m12.py

The model and textures come from carpacks/m12; model.py reshapes them. The engine, gearbox, weight and top speed are
the real car's. Handling starts as a copy of the Ford GT90's, the closest stock car in weight. The sound is made from
the Italdesign Cala's, which also has a Lamborghini engine. docs/physics.md describes the physics files.
"""
import shutil
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage, signal

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402
import paint  # noqa: E402
from lib import shpi, viv  # noqa: E402
from lib.paths import CARDATA, CARMODEL, CARPACKS, GAME  # noqa: E402

PACK = CARPACKS / "m12"

# The real car (supercars.net)
MASS = 1633                 # kg
REDLINE = 7600              # rpm
TOP_SPEED = 85              # m/s, 190 mph. The game drops the fraction when it works out drag
GEARS = (2.23, 1.47, 1.09, 0.85, 0.71)          # the real 5th is 0.66, too tall to get near the redline
FINAL_DRIVE = 4.22
TYRE = 0.3261               # rear tyre radius in m, 325/30ZR18
WHEELBASE = 2.743           # m
# (rpm, Nm). Published: 576 Nm at 5200 and 490 bhp at 6800. The rest is an estimate.
TORQUE = ((0, 330), (1000, 380), (2000, 440), (3000, 495), (4000, 545), (5200, 576), (6000, 556), (6800, 513),
          (7600, 452), (8200, 330), (10240, 80))

# Tuned to the stock cars
EFFICIENCY = (0.82, 0.72, 0.74, 0.80, 1.00)     # per gear, sets the acceleration
GRIP = 2.8                  # sideways grip; the stock cars have 2.8 (heavy) to 3.6 (light)
BRAKES = 9.5                # the stock cars have 9.5 to 14

PLATE = ("e020", "e018", "v000")        # texture pieces that show the blank licence plate


def rpm_per_speed(gear):
    """Engine rpm at 1 m/s."""
    return gear * FINAL_DRIVE * 60 / (2 * np.pi * TYRE)


def fixed(values):
    return np.round(np.asarray(values, float) * 65536).astype("<i4")


def performance(donor):
    """The player's physics file (pm12.dat), 89 numbers."""
    v = np.frombuffer(donor, "<i4").copy()
    ratios = [rpm_per_speed(g) for g in GEARS]
    v[0] = fixed(MASS)
    v[1] = 2 + len(GEARS)                       # reverse and neutral count as gears
    v[3:11] = fixed([-0.9 * ratios[0], 0, *ratios, 0])
    v[13:18] = fixed(EFFICIENCY)
    v[19:60] = fixed(np.interp(np.arange(41) * 256 + 128, *zip(*TORQUE)))       # one entry per 256 rpm
    v[60] = REDLINE
    v[61] = fixed(TOP_SPEED)
    v[63] = fixed(BRAKES)
    v[73] = fixed(WHEELBASE)
    v[78] = fixed(GRIP)
    return v.tobytes()


def acceleration(physics, speed):
    """m/s2 in the best gear at a speed in m/s, the way the game works it out."""
    v = np.frombuffer(physics, "<i4") / 65536
    redline = v[60] * 65536

    def pull(gear, at):
        rpm = v[3 + gear] * at
        if rpm > redline:
            return 0
        force = v[19 + int(rpm) // 256] * v[3 + gear] * v[11 + gear] / (10 * v[0])
        return min(force, 10 if gear == 2 else 8)
    top = 1 + len(GEARS)
    drag = pull(top, v[61]) * (speed / v[61]) ** 3
    return max(pull(gear, speed) for gear in range(2, top + 1)) - drag


def opponent(donor, physics):
    """The computer-driven car's physics file (m12.dat), 131 numbers: speed per gear, and tables with an entry
    per 2 m/s for acceleration and braking."""
    v = np.frombuffer(donor, "<i4").copy()
    v[1] = fixed(REDLINE)
    speeds = [min(REDLINE / rpm_per_speed(g), TOP_SPEED) for g in GEARS]
    v[2:9] = fixed([*speeds, 0, 0])
    # the stock tables sit slightly below the player's car, and store m/s2 * 256
    pull = [min(9.6, 0.94 * acceleration(physics, i * 2)) if i * 2 < TOP_SPEED else 0 for i in range(56)]
    v[9:65] = fixed(np.maximum(pull, 0) * np.array(256.0))
    return v.tobytes()


def remove_plate(qfs):
    """Paint over the plate by stretching the bodywork on either side across it."""
    d = bytearray(qfs)
    at = {name.decode("latin1"): off for name, off in shpi.entries(d)}
    colours = shpi.palette(d, at["0000"])[:, :3].astype(int)
    hi, lo = colours.max(1), colours.min(1)
    white, grey = lo > 165, (hi - lo < 40) & (hi > 45)
    for name in PLATE:
        w, h = struct.unpack_from("<2H", d, at[name] + 4)
        start = at[name] + 16
        px = np.frombuffer(d, np.uint8, w * h, start).reshape(h, w).copy()
        plate = ndimage.binary_propagation(white[px], mask=white[px] | grey[px])
        for row, hide in zip(px, plate):
            body = np.flatnonzero(~hide)
            if len(body):
                x = np.flatnonzero(hide)
                right = np.searchsorted(body, x)
                left = body[np.maximum(right - 1, 0)]
                right = body[np.minimum(right, len(body) - 1)]
                row[x] = row[np.where(abs(x - left) <= abs(right - x), left, right)]
        d[start:start + w * h] = px.tobytes()
    return bytes(d)


def engine_sound(bank, pitch=0.72, drive=3.2, mix=0.72, bias=0.20, low=0.35):
    """Lower a sound bank's pitch without changing its length, then add distortion and bass."""
    head = struct.unpack_from("<I", bank, 8)[0]
    pcm = np.frombuffer(bank, "<i2", (len(bank) - head) // 2, head).astype(float)
    n = len(pcm)
    slow = np.interp(np.arange(0, n - 1, pitch), np.arange(n), pcm)
    ratio, size, step = n / len(slow), 1024, 256
    window, out, weight = np.hanning(size), np.zeros(n + 2 * size), np.zeros(n + 2 * size)
    end = int(round(len(slow) * ratio))
    source = to = 0
    while source + size <= len(slow) and to + size <= end + size:
        out[to:to + size] += slow[source:source + size] * window
        weight[to:to + size] += window
        source += int(round(step / ratio))
        to += step
    weight[weight < 1e-6] = 1
    x = (out / weight)[:n] / 32768
    dirty = np.tanh(drive * (x + bias)) / np.tanh(drive)
    x = (1 - mix) * x + mix * (dirty - dirty.mean())
    x += low * signal.lfilter([1 - 0.82], [1, -0.82], x)
    x = x / (np.abs(x).max() or 1) * 0.97 * 32768
    data = np.clip(np.round(x), -32768, 32767).astype("<i2").tobytes()
    return bank[:head] + data + bank[head + len(data):]


def turning_wheels(parts):
    """The wheel when it turns, made from the pack's picture of it standing still."""
    palette = model.palette_of(parts)
    data = next(data for names, data in parts if names[0] == b"m000")
    w, h = struct.unpack_from("<2H", data, 4)
    still = Image.fromarray(palette[np.frombuffer(data, np.uint8, w * h, 16).reshape(h, w)])
    drawn = model.wheels(still.resize((336, 336), Image.BICUBIC), 3, palette)
    return {name: px for name, px in drawn.items() if name != "m000"}


def main():
    archive = CARDATA / "CARDATA.VIV"
    members = viv.read(archive)
    stock = {name.lower(): data for name, data in members}
    physics = performance(stock["pgt90.dat"])
    geo = model.model((PACK / "M12.geo").read_bytes())
    viv.write(archive, viv.replace(members, {
        "m12.geo": geo,
        "m12.dat": opponent(stock["gt90.dat"], physics),
        "pm12.dat": physics}))              # the game reads this one, not the loose copies
    for folder in (CARDATA, CARMODEL):
        (folder / "PM12.DAT").write_bytes(physics)
        shutil.copyfile(folder / "PMCF1.DES", folder / "PM12.DES")
    shutil.copyfile(CARDATA / "PMCF1.QDA", CARDATA / "PM12.QDA")

    for name in ("M12.QFS", "M12A.QFS"):
        (CARMODEL / name).write_bytes(remove_plate((PACK / "M12.qfs").read_bytes()))
        parts, tag = shpi.segments(CARMODEL / name)
        parts = model.add_lamp_colours(parts)
        drawn = paint.panels(geo, model.palette_of(parts)) | turning_wheels(parts)
        shpi.write(CARMODEL / name, model.textures(parts, drawn), tag)

    sounds = GAME / "GAMEDATA/AUDIO/SFX/PC"
    for source, name in (("SIDCALA.BNK", "sM12.bnk"), ("OIDCALA.BNK", "oM12.bnk")):
        (sounds / name).write_bytes(engine_sound((sounds / source).read_bytes()))
    print("Vector M12: files installed")


if __name__ == "__main__":
    main()
