#!/usr/bin/env python3
"""Install the Vector M12's Showcase page: pictures, slides, history, video and narration.

    python mods/m12-car/install_showcase.py

Everything comes from art/. The picture files are copies of the McLaren's with the images replaced.
mods/showcase adds the page to the exe.
"""
import shutil
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import narration  # noqa: E402
from lib import shpi, viv  # noqa: E402
from lib.paths import ART, GAME  # noqa: E402

DETAILS = ("gnrl", "mech", "perf")


def badge(im, w, h):
    """Fit the badge into w x h: palette indexes (255 = transparent) and the palette."""
    im = im.convert("RGBA")
    im = im.crop(im.getchannel("A").getbbox())
    k = min(w / im.width, h / im.height) * 0.92
    im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    slot = Image.new("RGBA", (w, h))
    slot.paste(im, ((w - im.width) // 2, min((h - im.height) // 2 + 4, h - im.height)), im)
    a = np.asarray(slot)
    q = Image.fromarray(a[..., :3]).quantize(255, Image.Quantize.MEDIANCUT)
    index = np.where(a[..., 3] >= 128, np.asarray(q), 255).astype(np.uint8)
    pal = np.zeros((256, 4), np.uint8)
    rgb = np.array(q.getpalette()[:255 * 3], np.uint8).reshape(-1, 3)
    pal[:len(rgb), :3], pal[:255, 3] = rgb[:, ::-1], 255
    return index.tobytes(), pal.tobytes()


def fill_black(pixels, original):
    """The game leaves out black pixels in the detail pictures: allow them only where the original has them."""
    v, gap = np.frombuffer(pixels, "<u2").copy(), np.frombuffer(original, "<u2") == 0
    v[v == 0] = 1                   # the darkest blue
    v[gap] = 0
    return v.tobytes()


def replace_images(source, target, images, folder):
    parts, tag = shpi.segments(source)
    new = {}
    for names, data in parts:
        name = names[0].decode().strip("\0 ")
        if name in images:
            w, h = struct.unpack_from("<2H", data, 4)
            im = Image.open(folder / images[name])
            if data[0] == 0x78:
                pixels = shpi.rgb565(im if im.size == (w, h) else im.convert("RGB").resize((w, h), Image.LANCZOS))
                pixels = pixels[16:16 + w * h * 2]
                if name in DETAILS:
                    pixels = fill_black(pixels, data[16:16 + w * h * 2])
                new[names[0]] = data[:16] + pixels + data[16 + w * h * 2:]
            else:
                index, pal = badge(im, w, h)
                at = int.from_bytes(data[1:4], "little") + 16
                new[names[0]] = data[:16] + index + data[16 + w * h:at] + pal + data[at + 1024:]
    if len(new) != len(images):
        raise SystemExit(f"{source.name} does not have all of {sorted(images)}")
    shpi.write(target, shpi.replace(parts, new), tag)


def install_narration(car, folder):
    """Clips <car>0 to <car>3, with the car's number in the Showcase."""
    archives = sorted((GAME / "FEDATA/PC/AUDIO").glob("*/*.VIV"))
    template = dict(viv.read(GAME / "FEDATA/PC/AUDIO/ENGLISH/ENGLISH.VIV"))["000"]
    clips = {f"{car}{i}": narration.clip(folder / f"{i + 1}.wav", template) for i in range(4)}
    for path in archives:
        members = viv.read(path)
        names = [name for name, _ in members]
        if f"{car}0" not in names:
            at = max((i + 1 for i, name in enumerate(names) if name.isdigit()), default=len(names))
            members[at:at] = clips.items()
        viv.write(path, viv.replace(members, clips), align=2)


def install(car, code, video, art):
    """Everything on a car's page. car = its number in the Showcase, code = its part of the file names."""
    replace_images(ART / "MAC.QFS", ART / f"{code}.QFS", {
        **{name: f"showcase/{name}.png" for name in ("back", *DETAILS)},
        **{name: "showcase/badge.png" for name in ("car6", "car7", "cpg6", "cpg7")}}, art)
    if (art / "history").exists():      # a car can share another car's history page
        replace_images(ART / "HISMAC.QFS", ART / f"HIS{code}.QFS", {
            name: f"history/{name}.png" for name in ("back", "engl", "fren", "germ", "itly", "span", "swed")}, art)
    for i in range(1, 9):
        n = i if i > 1 else ""
        slide = next((art / "slides").glob(f"{i}.*"))
        replace_images(ART / f"SLIDES/SLDMAC{n}.QFS", ART / f"SLIDES/SLD{code}{n}.QFS", {"back": slide}, art)
    shutil.copyfile(video, GAME / "FEDATA/PC/MOVIES" / f"{code}AV.DCT")
    install_narration(car, art / "narration")


def main():
    install(12, "M12", HERE / "M12AV.DCT", HERE / "art")
    print("Vector M12 Showcase: files installed")


if __name__ == "__main__":
    main()
