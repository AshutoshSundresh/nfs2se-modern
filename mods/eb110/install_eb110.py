#!/usr/bin/env python3
"""Install the Bugatti EB110 SS's model, textures, physics and engine sound. mods/roster adds the car to the exe.

    python mods/eb110/install_eb110.py

shape.py builds the body and art.py its textures. The wheels start as the Vector M12's, and so do the simple models
for cars far away, which mods/roster keeps the game from showing. The physics are the real car's where a source is
named; handling starts as a copy of the McLaren F1's. The sound is assets/engine.wav
in copies of the Isdera's sound banks.
docs/physics.md describes the physics files.
"""
import shutil
import struct
import sys
import wave
from pathlib import Path

import numpy as np
from PIL import Image

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / p) for p in ("", "m12-car")]
import art  # noqa: E402
import install_m12  # noqa: E402
import model  # noqa: E402
import shape  # noqa: E402
from lib import shpi, viv  # noqa: E402
from lib.paths import CARDATA, CARMODEL, CARPACKS, GAME  # noqa: E402

ASSETS = Path(__file__).parent / "assets"
CODE = "EB11"                   # as in roster/patch_roster.py
FRONT_WHEELS, STEER_AT = range(12, 16), 204     # parts that turn with the steering, and how far out they pivot

MASS = 1418                     # kg, Wikipedia, auto-data.net and autozine.org
TOP_SPEED = 97                  # m/s; 351 km/h is 97.5
REDLINE = 8700                  # rpm, dyno run on autoevolution.com; the top speed is 8600 rpm in 6th
GEARS = (3.758, 2.522, 1.834, 1.424, 1.147, 0.949)      # motormatchup.com
FINAL_DRIVE = 3.18              # carfolio.com
TYRE = 0.3261                   # rear tyre radius in m, 325/30ZR18
WHEELBASE = 2.55                # m, Wikipedia
FRONT_POWER = 0.27              # share of the power sent to the front wheels, Bugatti
# (rpm, Nm). Published: 650 Nm at 4200 and 611 hp at 8250. The rest is an estimate.
TORQUE = ((0, 300), (1000, 360), (2000, 450), (3000, 570), (4200, 650), (5500, 640), (7000, 580), (8250, 517),
          (8700, 470), (9600, 250), (10240, 60))

# Tuned to the stock cars
EFFICIENCY = (0.80, 0.74, 0.78, 0.94, 1.00, 1.00)       # per gear, sets the acceleration
GRIP = 3.2                      # sideways grip, 2.8 to 3.6 in the stock cars. Road & Track measured 0.99 g
BRAKES = 12                     # 9.5 to 14 in the stock cars. Road & Track measured 112 ft from 60 mph


def rpm_per_speed(gear):
    """Engine rpm at 1 m/s."""
    return gear * FINAL_DRIVE * 60 / (2 * np.pi * TYRE)


def performance(donor):
    """The player's physics file, 89 numbers."""
    fixed = install_m12.fixed
    v = np.frombuffer(donor, "<i4").copy()
    ratios = [rpm_per_speed(g) for g in GEARS]
    v[0] = fixed(MASS)
    v[1] = 2 + len(GEARS)                       # reverse and neutral count as gears
    v[3:11] = fixed([-0.9 * ratios[0], 0, *ratios])
    v[13:19] = fixed(EFFICIENCY)
    v[19:60] = fixed(np.interp(np.arange(41) * 256 + 128, *zip(*TORQUE)))       # one entry per 256 rpm
    v[60] = REDLINE
    v[61] = fixed(TOP_SPEED)
    v[62] = fixed(FRONT_POWER)
    v[63] = fixed(BRAKES)
    v[73] = fixed(WHEELBASE)
    v[78] = fixed(GRIP)
    return v.tobytes()


def acceleration(physics, speed):
    """m/s2 in the best gear at a speed in m/s, the way the game works it out."""
    v = np.frombuffer(physics, "<i4") / 65536
    top = 1 + len(GEARS)

    def pull(gear, at):
        rpm = v[3 + gear] * at
        if rpm > REDLINE:
            return 0
        return min(v[19 + int(rpm) // 256] * v[3 + gear] * v[11 + gear] / (10 * v[0]), 10 if gear == 2 else 8)
    return max(pull(gear, speed) for gear in range(2, top + 1)) - pull(top, v[61]) * (speed / v[61]) ** 3


def opponent(donor, physics):
    """The computer-driven car's physics file, 131 numbers, made the same way as the M12's."""
    v = np.frombuffer(donor, "<i4").copy()
    v[1] = install_m12.fixed(REDLINE)
    v[2:9] = install_m12.fixed([*(min(REDLINE / rpm_per_speed(g), TOP_SPEED) for g in GEARS), 0])
    pull = [min(9.6, 0.94 * acceleration(physics, i * 2)) if i * 2 < TOP_SPEED else 0 for i in range(56)]
    v[9:65] = install_m12.fixed(np.maximum(pull, 0) * np.array(256.0))
    return v.tobytes()


def body(pack):
    """The .geo, and for each texture the corners of the face it goes on."""
    header, parts, faces = shape.build(pack)
    for i in FRONT_WHEELS:                      # shape.py measures the wheels from the middle of the car
        head, points, _ = parts[i]
        side = 1 if points[0][0] > 0 else -1
        head[0] += side * STEER_AT * 256
        for p in points:
            p[0] -= side * STEER_AT
    return model.write(header, parts), faces


def wheels(palette):
    """The wheel from the side: standing still, and three stages of blur for when it turns."""
    source = Image.open(ASSETS / "wheel.png").convert("RGBA")
    colours = palette.astype(int)
    usable = np.flatnonzero(~((colours[:, 1] > colours[:, 0] + 8) & (colours[:, 1] > colours[:, 2] + 8)))
    usable = usable[usable != 255]              # 255 is see-through
    out = {}
    for i, (size, blur) in enumerate(((84, 0), (80, 14), (80, 28), (76, 51))):      # blur in degrees: a spoke is 51
        turned = [np.asarray(source.rotate(a, Image.BICUBIC), float) for a in np.linspace(-blur / 2, blur / 2, blur + 1)]
        px = Image.fromarray(np.mean(turned, 0).astype(np.uint8)[..., :3]).resize((size, size), Image.LANCZOS)
        rgb = np.asarray(px).astype(int)
        ids = usable[((rgb[:, :, None] - colours[usable]) ** 2).sum(-1).argmin(-1)]
        y, x = np.mgrid[:size, :size] - (size - 1) / 2
        ids[np.hypot(x, y) > size / 2] = 255
        out[f"m{i}00"] = ids.astype(np.uint8)
    return out


def textures(pack, faces):
    """The pack's palette, tyres and distant-model textures, and everything else new."""
    parts, tag = shpi.segments(pack)
    palette = model.palette_of(parts)
    with np.load(ASSETS / "maps.npz") as maps:
        new = art.panels(faces, dict(maps), palette) | wheels(palette)
    head = next(data for names, data in parts if names[0] == b"m000")[8:16]
    kept = [p for p in parts if p[0][0] in (b"0000", b"SHLB", b"n000", b"n001") or p[0][0][:1] in b"vxyz"]
    added = [([name.encode()], b"\x7B\0\0\0" + struct.pack("<2H", *px.shape[::-1]) + head + px.tobytes()
              + bytes(-px.size % 4)) for name, px in new.items()]
    order = {b"SHLB": 1}                        # the lighting table stays last
    return sorted(kept + added, key=lambda p: order.get(p[0][0], 0)), tag


LEAD_IN = 1000                  # samples
HORN_LOOP = 3759, 18346           # first and last sample repeated while the horn is held


def set_sound(bank, sound, pcm, loop):
    """Put another looped sound in a bank. Only the last sound can grow, the others keep their place."""
    entry = 12 + 4 * sound
    at = entry + int.from_bytes(bank[entry:entry + 4], "little") + 4        # after "PT"
    fields = {}
    while bank[at] != 0xFF:
        if bank[at] >= 0xFC:                    # a marker without a value
            at += 1
            continue
        fields[bank[at]] = at + 2, bank[at + 1]
        at += 2 + bank[at + 1]
    length, start = (int.from_bytes(bank[p:p + n], "big") for p, n in (fields[0x85], fields[0x88]))
    end = start + 2 * length
    if len(pcm) > (0x7FFF if end == len(bank) else length):         # the game reads lengths as signed
        raise SystemExit(f"sound {sound} is too long")
    for field, value in ((0x85, len(pcm)), (0x86, loop[0]), (0x87, loop[1])):
        p, n = fields[field]
        bank[p:p + n] = value.to_bytes(n, "big")
    bank[start:end] = pcm.astype("<i2").tobytes().ljust(2 * length, b"\0")


def set_engine(bank, sound, pcm):
    """The loop's own end is repeated in front of it as a lead-in. With a loop start of 0 the game
    damages the bytes before the sound, which are the horn's header, and the horn then crashes."""
    set_sound(bank, sound, np.concatenate([pcm[-LEAD_IN:], pcm]), (LEAD_IN, LEAD_IN + len(pcm) - 1))


def recording(name):
    with wave.open(str(ASSETS / name)) as f:            # 22050 Hz mono
        return np.frombuffer(f.readframes(f.getnframes()), "<i2")


def car_sounds(source, target):
    loop = recording("engine.wav")
    bank = bytearray(source.read_bytes())
    set_engine(bank, 0, loop)
    if bank[6] == 4:            # the player's bank has a second, duller engine loop
        tones = np.fft.rfft(loop)
        soft = np.fft.irfft(tones / np.hypot(1, np.fft.rfftfreq(len(loop), 1 / 22050) / 500), len(loop))
        set_engine(bank, 1, np.clip(soft * loop.std() / soft.std(), -32000, 32000))
    set_sound(bank, bank[6] - 1, recording("horn.wav"), HORN_LOOP)
    target.write_bytes(bank)


def main():
    archive = CARDATA / "CARDATA.VIV"
    members = viv.read(archive)
    stock = {name.lower(): data for name, data in members}
    physics = performance(stock["pmcf1.dat"])
    geo, faces = body((CARPACKS / "m12/M12.geo").read_bytes())
    code = CODE.lower()
    viv.write(archive, viv.replace(members, {
        f"{code}.geo": geo,
        f"{code}.dat": opponent(stock["mcf1.dat"], physics),
        f"p{code}.dat": physics}))              # the game reads this one, not the loose copies
    for folder in (CARDATA, CARMODEL):
        (folder / f"P{CODE}.DAT").write_bytes(physics)
        shutil.copyfile(folder / "PMCF1.DES", folder / f"P{CODE}.DES")
    shutil.copyfile(CARDATA / "PMCF1.QDA", CARDATA / f"P{CODE}.QDA")

    parts, tag = textures(CARPACKS / "m12/M12.qfs", faces)
    for name in (f"{CODE}.QFS", f"{CODE}A.QFS"):
        shpi.write(CARMODEL / name, parts, tag)

    sounds = GAME / "GAMEDATA/AUDIO/SFX/PC"
    car_sounds(sounds / "SISD112.BNK", sounds / f"s{CODE}.bnk")
    car_sounds(sounds / "OISD112.BNK", sounds / f"o{CODE}.bnk")
    print("Bugatti EB110: files installed")


if __name__ == "__main__":
    main()
