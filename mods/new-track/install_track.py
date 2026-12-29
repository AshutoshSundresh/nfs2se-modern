#!/usr/bin/env python3
"""Copy the added tracks' files into the game. patch_track.py adds them to the menus.

    python mods/new-track/install_track.py

A track is a folder like raceway/:
  track.json   name, track number, length, difficulty, its traffic, and the names its pictures go by
  art/         the PNGs made by build_track_art.py
  tracks/      TR<number>.* files, laid out as in GAMEDATA/TRACKS; .xz files are unpacked
Files a track does not include are copied from the game's track 2.
"""
import json
import lzma
import shutil
import struct
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import gen_ai_speeds  # noqa: E402
from lib import shpi, text  # noqa: E402
from lib.paths import ART, GAME, SAVES  # noqa: E402



class Track:
    def __init__(self, folder):
        self.path = HERE / folder
        self.info = json.loads((self.path / "track.json").read_text())
        self.number = self.info["number"]
        self.preview = "trk9" if self.number == 9 else self.info["badge"] + "p"


TRACKS = [Track("raceway"), Track("dolphin-cove"), Track("metropolis"), Track("yerba-buena")]     # in menu order
LAST_NUMBER = max(t.number for t in TRACKS)     # the stock game's is 8; up to 15

LOGO_CENTRE = (136, 98)
BADGE_CENTRE = (548, 67)
LAST_TRACK_NAME = 71            # text record of the last stock track
LANGS = ("engl", "germ", "fren", "span", "ital", "itly", "swed")
MIN_TRK = 0x90000               # the loader hangs on .TRK files under 563200 bytes
MAX_TRK = 0x113000
FALLBACK = ["DATA/PC/SM%02d.DES", "PC/TR%02d.HRZ", "PC/TR%02d0.QFS", "PC/TR%02d0M.QFS",
            "SE/TR%02d.DIS", "SE/TR%02d.HRZ", "SE/TR%02d.LGT", *(f"DATA/PC/TR%02d0{i}.CAN" for i in range(7))]


def logo_width(track):
    return Image.open(track.path / "art/info_rec6.png").width


def install_tracks(track):
    src, number = track.path / "tracks", track.number
    dst = GAME / "GAMEDATA/TRACKS"
    for f in FALLBACK:
        if not (src / (f % number)).exists():
            shutil.copyfile(dst / (f % 2), dst / (f % number))
    sounds = GAME / "GAMEDATA/AUDIO/SFX/PC"
    shutil.copyfile(sounds / "TRAMB02.BNK", sounds / f"TRAMB{number:02d}.BNK")
    for p in src.rglob("*"):
        if p.is_file():
            data, name = p.read_bytes(), p.relative_to(src)
            if p.suffix == ".xz":
                data, name = lzma.decompress(data), name.with_suffix("")
            if p.suffix.upper() == ".TRK":
                if len(data) > MAX_TRK:
                    raise SystemExit(f"{p.name} is over {MAX_TRK} bytes")
                data = data.ljust(MIN_TRK, b"\0")
            (dst / name).write_bytes(data)
    sky = track.path / "sky.png"
    add_sky(dst / "SE/SKY.FSH", b"CLD%x" % number, Image.open(sky) if sky.exists() else None)


def add_sky(path, name, picture):
    """The game looks for CLD<track number in hexadecimal>. Without a picture of its own, a track gets a copy of CLD2."""
    d = path.read_bytes()
    ents = shpi.entries(d)
    at = dict(ents)
    if picture:
        blob = shpi.rgb565(picture)
    elif name in at:
        return
    else:
        blob = d[at[b"CLD2"]:at[b"CLD3"]]
    if name in at:
        path.write_bytes(d[:at[name]] + blob + d[at[name] + len(blob):])
        return
    ents = [(t, o + 8) for t, o in ents] + [(name, len(d) + 8)]
    path.write_bytes(d[:4] + struct.pack("<II", len(d) + 8 + len(blob), len(ents)) + d[12:16]
                     + b"".join(t + struct.pack("<I", o) for t, o in ents) + d[8 + 8 * len(ents):] + blob)


def install_art(track):
    art, files, badge = track.path / "art", track.info["files"].upper(), track.info["badge"]
    im = {p.stem: Image.open(p) for p in art.glob("*.png")}
    tags, rgb565, indexed = shpi.tags, shpi.rgb565, shpi.indexed
    logo = im["info_rec6"]
    x, y = LOGO_CENTRE[0] - logo.width // 2, LOGO_CENTRE[1] - logo.height // 2
    logos = [(tags("rec6"), indexed(logo, x, y)), (tags("rec7"), indexed(im["info_rec7"], x, y))]
    dot = next(data for names, data in shpi.segments(ART / "TRACK/OZREC.QFS")[0] if b"dot " in names)
    place = im["info_engl"]
    shpi.write(ART / f"TRACK/{files}INFO.QFS", logos + [
        (tags("sldr"), rgb565(im["info_sldr"], keyed=True)), (tags("back"), rgb565(im["info_back"])),
        (tags("engl"), rgb565(place, 618 - place.width, 12))])
    shpi.write(ART / f"TRACK/{files}REC.QFS", logos + [
        (tags("back"), rgb565(im["records_back"])), (tags("dot"), dot),
        (tags(*LANGS), rgb565(im["records_engl"], 328, 16)),
        (tags("esta", "gsta", "fsta", "ssta", "ista", "wsta"), rgb565(im["records_esta"], 302, 16))])
    shpi.write(GAME / f"GAMEDATA/RENDER/PC/{files}LOAD.QFS", [
        (tags("back"), rgb565(im["loading_back"])),
        (tags("eng1", "ger1", "fre1", "spa1", "ita1", "swe1"), rgb565(im["loading_eng1"], 271, 382)),
        (tags("eng2", "ger2", "fre2", "spa2", "ita2", "swe2"), rgb565(im["loading_eng2"], 233, 437))])

    parts, tag = shpi.segments(ART / "MAIN.QFS")
    new = {track.preview.encode(): indexed(im["menu_preview"], 196, 316)}
    for suffix, file in (("5", "menu_badge_on"), ("d", "menu_badge_off")):
        b = im[file]
        new[(badge + suffix).encode()] = indexed(b, BADGE_CENTRE[0] - b.width // 2, BADGE_CENTRE[1] - b.height // 2)
    shpi.write(ART / "MAIN.QFS", shpi.replace(parts, new), tag)


def lap_time(col):
    feat = gen_ai_speeds.features(gen_ai_speeds.track_points(col.read_bytes()))
    return (feat[3] / gen_ai_speeds.speeds(feat, gen_ai_speeds.PARAMS)).sum()


def install_records(track, index):
    """Default records: Pacific Spirit's, scaled by the AI speed model's lap times. Existing records are kept."""
    se, stats = GAME / "GAMEDATA/TRACKS/SE", GAME / "FEDATA/PC/STATS"
    number, name, files = track.number, track.info["name"], track.info["files"]
    scale = lap_time(se / f"TR{number:02d}.COL") / lap_time(se / "TR04.COL")
    lines = (stats / "PAC.SSF").read_bytes().split(b"\r\n")
    values = [k for k, l in enumerate(lines) if l.strip() and not l.lstrip(b'"').startswith(b"//")][1:]
    lines[0] = b'"// %s, Track %d"\t\t\t' % (name.encode(), number)
    records = []
    for i in range(0, len(values), 4):
        driver, car, time, skill = (lines[k].strip() for k in values[i:i + 4])
        time = round(int(time) * scale)
        lines[values[i + 2]] = str(time).encode()
        records.append(struct.pack("<10shihh", driver[:9], int(car), time, int(skill), 0))
    (stats / f"{files.upper()}.SSF").write_bytes(b"\r\n".join(lines))
    saves = {f"{files}.stf": b"".join(records)}
    for p in ("", "B"):
        shutil.copyfile(stats / f"PRH/{p}PRH02.SSF", stats / f"PRH/{p}PRH{index + 1:02d}.SSF")
        saves[f"prh/{p.lower()}prh{index + 1:02d}.stf"] = (stats / f"PRH/{p}PRH02.STF").read_bytes()
    for name, data in saves.items():
        f = SAVES / "stats" / name
        if not f.exists():
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(data)


def main():
    names = GAME / "text.eng"
    for index, track in enumerate(TRACKS, 8):
        install_tracks(track)
        install_art(track)
        install_records(track, index)
        names.write_bytes(text.append(names.read_bytes(), track.info["name"], LAST_TRACK_NAME))
        print(f"{track.info['name']}: files installed")


if __name__ == "__main__":
    main()
