#!/usr/bin/env python3
"""Install the Vector M12's model, textures, physics and engine sound. mods/roster adds the car to the exe.

    python mods/m12-car/install_m12.py

The model and textures come from carpacks/m12. Physics start as a copy of the McLaren F1's and the sound as a copy
of the Italdesign Cala's, which also has a Lamborghini engine.
"""
import shutil
import struct
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage, signal

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib import shpi, viv  # noqa: E402
from lib.paths import CARDATA, CARMODEL, CARPACKS, GAME  # noqa: E402

PACK = CARPACKS / "m12"

# Performance file (PM12.DAT), 89 numbers. The roster mod turns top speed and power into the car's actual limits.
MASS = 1800                 # kg
REDLINE = 6000              # rpm
TOP_SPEED = 85              # m/s, about 190 mph
TORQUE = ((0, 420), (8, 500), (16, 555), (24, 578), (28, 580), (32, 570), (36, 538), (40, 500))    # idle-redline, Nm
HANDLING = (*range(11, 19), *range(62, 89))     # grip, steering and brakes, copied from the Lotus Esprit

# Base physics (m12.dat), relative to the McLaren
GEAR_SPEEDS = 0.805
POWER = 0.82

PLATE = ("e020", "e018", "b003", "v000")        # texture pieces that show the blank licence plate


def base_physics(mclaren):
    v = np.frombuffer(mclaren, "<u4").astype(float)
    v[1] = REDLINE * 65536
    v[2:8] *= GEAR_SPEEDS
    curves = v[9:119]
    curves[curves > 50 * 65536] *= POWER        # smaller values are coefficients
    return np.round(v).astype("<u4").tobytes()


def performance(mclaren, esprit):
    v = np.frombuffer(mclaren, "<u4").copy()
    v[0] = MASS * 65536
    v[19:60] = np.round(np.interp(range(41), *zip(*TORQUE)) * 65536)
    v[60] = REDLINE
    v[61] = TOP_SPEED * 65536
    v[list(HANDLING)] = np.frombuffer(esprit, "<u4", 89)[list(HANDLING)]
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
    head = 0xC0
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


def main():
    archive = CARDATA / "CARDATA.VIV"
    members = viv.read(archive)
    stock = {name.lower(): data for name, data in members}
    viv.write(archive, viv.replace(members, {
        "m12.geo": (PACK / "M12.geo").read_bytes(),
        "m12.dat": base_physics(stock["mcf1.dat"]),
        "pm12.dat": stock["pmcf1.dat"]}))
    tuned = performance((CARDATA / "PMCF1.DAT").read_bytes(), (CARDATA / "PESPR.DAT").read_bytes())
    for folder in (CARDATA, CARMODEL):
        (folder / "PM12.DAT").write_bytes(tuned)
        shutil.copyfile(folder / "PMCF1.DES", folder / "PM12.DES")
    shutil.copyfile(CARDATA / "PMCF1.QDA", CARDATA / "PM12.QDA")

    texture = remove_plate((PACK / "M12.qfs").read_bytes())
    for name in ("M12.QFS", "M12A.QFS"):
        (CARMODEL / name).write_bytes(texture)

    sounds = GAME / "GAMEDATA/AUDIO/SFX/PC"
    for source, name in (("SIDCALA.BNK", "sM12.bnk"), ("OIDCALA.BNK", "oM12.bnk")):
        (sounds / name).write_bytes(engine_sound((sounds / source).read_bytes()))
    print("Vector M12: files installed")


if __name__ == "__main__":
    main()
