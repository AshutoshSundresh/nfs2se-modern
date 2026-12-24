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
sys.path.insert(0, str(HERE.parent))
import narration  # noqa: E402
from lib import shpi, viv  # noqa: E402
from lib.paths import ART, GAME  # noqa: E402

PICTURES = HERE / "art"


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


def replace_images(source, target, images):
    parts, tag = shpi.segments(source)
    new = {}
    for names, data in parts:
        name = names[0].decode().strip("\0 ")
        if name in images:
            w, h = struct.unpack_from("<2H", data, 4)
            im = Image.open(PICTURES / images[name])
            if data[0] == 0x78:
                pixels = shpi.rgb565(im if im.size == (w, h) else im.convert("RGB").resize((w, h), Image.LANCZOS))
                new[names[0]] = data[:16] + pixels[16:16 + w * h * 2] + data[16 + w * h * 2:]
            else:
                index, pal = badge(im, w, h)
                at = int.from_bytes(data[1:4], "little") + 16
                new[names[0]] = data[:16] + index + data[16 + w * h:at] + pal + data[at + 1024:]
    if len(new) != len(images):
        raise SystemExit(f"{source.name} does not have all of {sorted(images)}")
    shpi.write(target, shpi.replace(parts, new), tag)


def install_narration():
    """Clips 120-123: car 12 in the Showcase, parts 0-3."""
    archives = sorted((GAME / "FEDATA/PC/AUDIO").glob("*/*.VIV"))
    template = dict(viv.read(GAME / "FEDATA/PC/AUDIO/ENGLISH/ENGLISH.VIV"))["000"]
    clips = {f"12{i}": narration.clip(PICTURES / f"narration/{i + 1}.wav", template) for i in range(4)}
    for path in archives:
        members = viv.read(path)
        names = [name for name, _ in members]
        if "120" not in names:
            at = names.index("114") + 1 if "114" in names else len(names)
            members[at:at] = clips.items()
        viv.write(path, viv.replace(members, clips), align=2)


def main():
    replace_images(ART / "MAC.QFS", ART / "M12.QFS", {
        **{name: f"showcase/{name}.png" for name in ("back", "gnrl", "mech", "perf")},
        **{name: "showcase/badge.png" for name in ("car6", "car7", "cpg6", "cpg7")}})
    replace_images(ART / "HISMAC.QFS", ART / "HISM12.QFS", {
        name: f"history/{name}.png" for name in ("back", "engl", "fren", "germ", "itly", "span", "swed")})
    for i in range(1, 9):
        n = i if i > 1 else ""
        replace_images(ART / f"SLIDES/SLDMAC{n}.QFS", ART / f"SLIDES/SLDM12{n}.QFS", {"back": f"slides/{i}.png"})
    shutil.copyfile(HERE / "M12AV.DCT", GAME / "FEDATA/PC/MOVIES/M12AV.DCT")
    install_narration()
    print("Vector M12 Showcase: files installed")


if __name__ == "__main__":
    main()
