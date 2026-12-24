#!/usr/bin/env python3
"""Build a track's menu and loading pictures from source images of any size.

    python mods/new-track/build_track_art.py mods/new-track/raceway/art

Reads raw/{preview,logo,scene,background}.png, raw/location.png (the location's name, white on black, slanted)
and track_outline.png. Writes the pictures next to them, and check.png with a mockup of every screen.
Masks and lettering are taken from the game's Outback pictures.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, ImageOps
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib import shpi  # noqa: E402
from lib.paths import ART, GAME  # noqa: E402

LOADING_AT, CACHING_AT = (271, 382), (233, 437)
RECORDS_AT, STATS_AT = (328, 16), (302, 16)
LOGO_X = 136
LOCATION_RIGHT, LOCATION_TOP, LOCATION_H, LOCATION_HEIGHT = 618, 12, 92, 78


def fit(im, size, centering=(0.5, 0.5)):
    return ImageOps.fit(im.convert("RGB"), size, Image.LANCZOS, centering=centering)


def fade(w, start, end):
    return np.clip((np.arange(w) - start) / (end - start), 0, 1)


def lettering(stock, name, at, back):
    """Move the stock lettering (crop minus its own background) onto a new background."""
    crop = np.asarray(stock[name].convert("RGB")).astype(float)
    h, w = crop.shape[:2]
    x, y = at
    old = np.asarray(stock["back"].convert("RGB")).astype(float)[y:y + h, x:x + w]
    new = np.asarray(back).astype(float)[y:y + h, x:x + w]
    return Image.fromarray(np.clip(new + crop - old, 0, 255).astype(np.uint8))


def make_preview(raw, stock):
    alpha = np.asarray(stock)[..., 3]
    h, w = alpha.shape
    photo = np.zeros((h, w, 3))
    photo[:130, :292] = np.asarray(fit(raw, (292, 130)))
    photo *= (0.15 + 0.85 * fade(w, 0, 110))[None, :, None]
    photo[alpha < 250] = 0
    return Image.fromarray(np.dstack([photo, alpha]).astype(np.uint8), "RGBA")


def make_logo(raw):
    im = raw.convert("RGBA")
    a = np.asarray(im)[..., 3]
    if a.min() > 250:
        raise SystemExit("logo.png has no transparent background")
    im = im.crop(im.getchannel("A").point(lambda v: 255 if v > 16 else 0).getbbox())
    im.thumbnail((138, 138), Image.LANCZOS)
    plain = Image.new("RGBA", (im.width + 10, im.height + 10))
    plain.paste(im, (2, 2), im)
    shadow = Image.new("RGBA", plain.size)
    shadow.paste((0, 0, 0, 170), (6, 6), im.getchannel("A").point(lambda v: v * 170 // 255))
    shadow = shadow.filter(ImageFilter.GaussianBlur(2.5))
    return Image.alpha_composite(shadow, plain), plain


def make_badges(raw):
    """Gold cut-outs of the logo: light grey areas stay, dark, coloured and large plain white areas are holes."""
    im = raw.convert("RGBA")
    im = im.crop(im.getchannel("A").point(lambda v: 255 if v > 16 else 0).getbbox())
    a = np.asarray(im).astype(float)
    rgb = a[..., :3]
    lum = rgb @ np.array([0.3, 0.59, 0.11])
    sat = (rgb.max(2) - rgb.min(2)) / np.maximum(rgb.max(2), 1)
    keep = np.clip((lum - 60) / 60, 0, 1) * np.clip((0.5 - sat) / 0.15, 0, 1) * a[..., 3] / 255
    plain = ndimage.binary_erosion((lum > 205) & (sat < 0.12) & (a[..., 3] > 128), iterations=2)
    label, count = ndimage.label(plain)
    sizes = ndimage.sum(plain, label, range(1, count + 1))
    big = np.isin(label, 1 + np.flatnonzero(sizes > 0.008 * lum.size))
    keep[ndimage.binary_dilation(big, iterations=9)] = 0
    label, count = ndimage.label(keep > 0.3)
    sizes = ndimage.sum(keep > 0.3, label, range(1, count + 1))
    keep[np.isin(label, 1 + np.flatnonzero(sizes < 0.001 * lum.size))] = 0
    mask = Image.fromarray((keep * 255).astype(np.uint8))
    mask.thumbnail((93, 88), Image.LANCZOS)
    m = np.zeros((mask.height + 2, mask.width + 2))
    m[1:-1, 1:-1] = np.clip(np.asarray(mask) / 255 * 1.25, 0, 1)
    h, w = m.shape
    edge = np.clip(ndimage.grey_dilation(m, footprint=ndimage.generate_binary_structure(2, 1)), 0, 1) * 0.75
    alpha = np.maximum(m, edge)
    t = np.add.outer(np.arange(h) / h, np.arange(w) / w * 0.5) / 1.5
    out = []
    for top, bottom in (((255, 238, 80), (240, 140, 25)), ((190, 115, 25), (110, 55, 10))):
        gold = np.array(top) * (1 - t[..., None]) + np.array(bottom) * t[..., None]
        px = gold * (m / np.maximum(alpha, 1e-3))[..., None]
        out.append(Image.fromarray(np.dstack([px, alpha * 255]).round().astype(np.uint8), "RGBA"))
    return out


def place_scene(scene, outline, shift, map_box, dark):
    base = np.zeros((480, 640, 3))
    s = np.asarray(scene).astype(float)
    base[:, shift:] = s[:, :640 - shift]
    if shift:
        base *= fade(640, shift, shift + 130)[None, :, None]
    else:
        base *= (1 - dark * fade(640, 300, 480))[None, :, None]
        base *= (1 - 0.8 * fade(480, 350, 440))[:, None, None]
    im = Image.fromarray(base.astype(np.uint8))
    o = outline.crop(outline.getbbox())
    k = min(map_box[2] / o.width, map_box[3] / o.height)
    o = o.resize((round(o.width * k), round(o.height * k)), Image.LANCZOS)
    im.paste(o, (map_box[0] + (map_box[2] - o.width) // 2, map_box[1] + (map_box[3] - o.height) // 2), o)
    return im


def make_location(back, lettering_mask):
    """Tint the background through a white-on-black picture of the location name."""
    k = LOCATION_HEIGHT / lettering_mask.height
    word = lettering_mask.convert("L").resize((round(lettering_mask.width * k), LOCATION_HEIGHT), Image.LANCZOS)
    m = Image.new("L", (word.width + 12, LOCATION_H))
    m.paste(word, (6, 6))
    x = LOCATION_RIGHT - m.width
    strip = back.crop((x, LOCATION_TOP, x + m.width, LOCATION_TOP + LOCATION_H))
    lit = Image.fromarray(np.clip(np.asarray(strip).astype(float) + (52, 50, 28), 0, 255).astype(np.uint8))
    return Image.composite(lit, strip, m), x


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    out = Path(sys.argv[1])
    info_art, records_art = (shpi.images(ART / f"TRACK/{name}.QFS") for name in ("OZINFO", "OZREC"))
    loading_art = shpi.images(GAME / "GAMEDATA/RENDER/PC/OUTLOAD.QFS")
    raw = {}
    for name in ("preview", "logo", "scene", "background"):
        p = out / "raw" / f"{name}.png"
        if not p.exists():
            raise SystemExit(f"missing {p}")
        raw[name] = Image.open(p)
        print(f"{name}: {raw[name].width}x{raw[name].height} {raw[name].mode}")
    outline = Image.open(out / "track_outline.png").convert("RGBA")

    art = {"menu_preview": make_preview(raw["preview"], shpi.images(ART / "MAIN.QFS")["trk5"])}
    art["info_rec6"], art["info_rec7"] = make_logo(raw["logo"])
    art["records_rec6"], art["records_rec7"] = art["info_rec6"], art["info_rec7"]
    art["menu_badge_on"], art["menu_badge_off"] = make_badges(raw["logo"])

    records = art["records_back"] = fit(raw["background"], (640, 480), (0, 0.5))
    panel = np.clip(np.asarray(records)[:, :335] * 1.5, 0, 255).astype(np.uint8)
    panel[(np.asarray(info_art["sldr"].convert("RGB")).sum(2) == 0)] = 0
    art["info_sldr"] = Image.fromarray(panel)

    scene = fit(raw["scene"], (640, 480))
    info = art["info_back"] = place_scene(scene, outline, 215, (265, 125, 345, 290), 0)
    load = art["loading_back"] = place_scene(scene, outline, 0, (330, 40, 290, 320), 0.75)
    art["loading_eng1"] = lettering(loading_art, "eng1", LOADING_AT, load)
    art["loading_eng2"] = lettering(loading_art, "eng2", CACHING_AT, load)
    art["records_engl"] = lettering(records_art, "engl", RECORDS_AT, records)
    art["records_esta"] = lettering(records_art, "esta", STATS_AT, records)
    art["info_engl"], loc_x = make_location(info, Image.open(out / "raw/location.png"))
    for name, im in art.items():
        im.save(out / f"{name}.png")

    def screen(back, parts):
        s = back.convert("RGBA")
        for im, at in parts:
            s.paste(im, at, im if im.mode == "RGBA" else None)
        return s
    logo = art["info_rec6"]
    corner = (LOGO_X - logo.width // 2, 98 - logo.height // 2)
    keyed = art["info_sldr"].convert("RGBA")
    k = np.asarray(keyed).copy()
    k[k[..., :3].sum(2) == 0, 3] = 0
    shots = [screen(load, [(art["loading_eng1"], LOADING_AT), (art["loading_eng2"], CACHING_AT)]),
             screen(info, [(Image.fromarray(k), (0, 0)), (logo, corner), (art["info_engl"], (loc_x, LOCATION_TOP))]),
             screen(records, [(logo, corner), (art["records_engl"], RECORDS_AT)]),
             Image.new("RGBA", (640, 480), (70, 70, 70, 255))]
    shots[3].paste(art["menu_preview"], (20, 20), art["menu_preview"])
    shots[3].paste(art["menu_badge_on"], (20, 200), art["menu_badge_on"])
    shots[3].paste(art["menu_badge_off"], (140, 200), art["menu_badge_off"])
    sheet = Image.new("RGB", (1290, 970), "white")
    for i, s in enumerate(shots):
        sheet.paste(s.convert("RGB"), ((i % 2) * 650, (i // 2) * 490))
    sheet.save(out / "check.png")
    print(f"wrote {len(art)} images and check.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
