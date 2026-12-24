#!/usr/bin/env python3
"""Copy a new track's files into the game as track 9. patch_track.py adds it to the menus.

    python mods/new-track/install_track.py

The track is a folder like raceway/:
  track.json   name, length and whether it has traffic
  art/         the PNGs made by build_track_art.py
  tracks/      TR09.* files, laid out as in GAMEDATA/TRACKS
Files the track does not include are copied from the game's track 2.
"""
import json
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

TRACK = HERE / "raceway"
INFO = json.loads((TRACK / "track.json").read_text())

LOGO_CENTRE = (136, 98)
BADGE_CENTRE = (548, 67)
LAST_TRACK_NAME = 71            # text record of the last stock track
LANGS = ("engl", "germ", "fren", "span", "ital", "itly", "swed")
MIN_TRK = 0x90000               # the loader hangs on .TRK files under 563200 bytes
FALLBACK = ["DATA/PC/SM0%d.DES", "PC/TR0%d.HRZ", "PC/TR0%d0.QFS", "PC/TR0%d0M.QFS",
            "SE/TR0%d.DIS", "SE/TR0%d.HRZ", "SE/TR0%d.LGT", *(f"DATA/PC/TR0%d0{i}.CAN" for i in range(7))]


def logo_width(track):
    return Image.open(track / "art/info_rec6.png").width


def install_tracks(src):
    dst = GAME / "GAMEDATA/TRACKS"
    for f in FALLBACK:
        if not (src / (f % 9)).exists():
            shutil.copyfile(dst / (f % 2), dst / (f % 9))
    sounds = GAME / "GAMEDATA/AUDIO/SFX/PC"
    shutil.copyfile(sounds / "TRAMB02.BNK", sounds / "TRAMB09.BNK")
    for p in src.rglob("*"):
        if p.is_file():
            data = p.read_bytes()
            if p.suffix.upper() == ".TRK":
                data = data.ljust(MIN_TRK, b"\0")
            (dst / p.relative_to(src)).write_bytes(data)
    add_sky(dst / "SE/SKY.FSH")


def add_sky(path):
    """The game looks for CLD<track number>: add CLD9 as a copy of CLD2."""
    d = path.read_bytes()
    ents = shpi.entries(d)
    at = dict(ents)
    if b"CLD9" in at:
        return
    blob = d[at[b"CLD2"]:at[b"CLD3"]]
    ents = [(t, o + 8) for t, o in ents] + [(b"CLD9", len(d) + 8)]
    path.write_bytes(d[:4] + struct.pack("<II", len(d) + 8 + len(blob), len(ents)) + d[12:16]
                     + b"".join(t + struct.pack("<I", o) for t, o in ents) + d[8 + 8 * len(ents):] + blob)


def install_art(art):
    im = {p.stem: Image.open(p) for p in art.glob("*.png")}
    tags, rgb565, indexed = shpi.tags, shpi.rgb565, shpi.indexed
    logo = im["info_rec6"]
    x, y = LOGO_CENTRE[0] - logo.width // 2, LOGO_CENTRE[1] - logo.height // 2
    logos = [(tags("rec6"), indexed(logo, x, y)), (tags("rec7"), indexed(im["info_rec7"], x, y))]
    dot = next(data for names, data in shpi.segments(ART / "TRACK/OZREC.QFS")[0] if b"dot " in names)
    place = im["info_engl"]
    shpi.write(ART / "TRACK/RACEINFO.QFS", logos + [
        (tags("sldr"), rgb565(im["info_sldr"], keyed=True)), (tags("back"), rgb565(im["info_back"])),
        (tags("engl"), rgb565(place, 618 - place.width, 12))])
    shpi.write(ART / "TRACK/RACEREC.QFS", logos + [
        (tags("back"), rgb565(im["records_back"])), (tags("dot"), dot),
        (tags(*LANGS), rgb565(im["records_engl"], 328, 16)),
        (tags("esta", "gsta", "fsta", "ssta", "ista", "wsta"), rgb565(im["records_esta"], 302, 16))])
    shpi.write(GAME / "GAMEDATA/RENDER/PC/RACELOAD.QFS", [
        (tags("back"), rgb565(im["loading_back"])),
        (tags("eng1", "ger1", "fre1", "spa1", "ita1", "swe1"), rgb565(im["loading_eng1"], 271, 382)),
        (tags("eng2", "ger2", "fre2", "spa2", "ita2", "swe2"), rgb565(im["loading_eng2"], 233, 437))])

    parts, tag = shpi.segments(ART / "MAIN.QFS")
    new = {b"trk9": indexed(im["menu_preview"], 196, 316)}
    for name, file in ((b"rwy5", "menu_badge_on"), (b"rwyd", "menu_badge_off")):
        b = im[file]
        new[name] = indexed(b, BADGE_CENTRE[0] - b.width // 2, BADGE_CENTRE[1] - b.height // 2)
    shpi.write(ART / "MAIN.QFS", shpi.replace(parts, new), tag)


def lap_time(col):
    feat = gen_ai_speeds.features(gen_ai_speeds.track_points(col.read_bytes()))
    return (feat[3] / gen_ai_speeds.speeds(feat, gen_ai_speeds.PARAMS)).sum()


def install_records():
    """Default records: Pacific Spirit's, scaled by the AI speed model's lap times. Existing records are kept."""
    se, stats = GAME / "GAMEDATA/TRACKS/SE", GAME / "FEDATA/PC/STATS"
    scale = lap_time(se / "TR09.COL") / lap_time(se / "TR04.COL")
    lines = (stats / "PAC.SSF").read_bytes().split(b"\r\n")
    values = [k for k, l in enumerate(lines) if l.strip() and not l.lstrip(b'"').startswith(b"//")][1:]
    lines[0] = b'"// %s, Track 9"\t\t\t' % INFO["name"].encode()
    records = []
    for i in range(0, len(values), 4):
        name, car, time, skill = (lines[k].strip() for k in values[i:i + 4])
        time = round(int(time) * scale)
        lines[values[i + 2]] = str(time).encode()
        records.append(struct.pack("<10shihh", name[:9], int(car), time, int(skill), 0))
    (stats / "RACE.SSF").write_bytes(b"\r\n".join(lines))
    saves = {"race.stf": b"".join(records)}
    for p in ("", "B"):
        shutil.copyfile(stats / f"PRH/{p}PRH02.SSF", stats / f"PRH/{p}PRH09.SSF")
        saves[f"prh/{p.lower()}prh09.stf"] = (stats / f"PRH/{p}PRH02.STF").read_bytes()
    for name, data in saves.items():
        f = SAVES / "stats" / name
        if not f.exists():
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(data)


def main():
    install_tracks(TRACK / "tracks")
    install_art(TRACK / "art")
    install_records()
    names = GAME / "text.eng"
    data = names.read_bytes()
    if not data.endswith(INFO["name"].encode() + b"\0"):
        names.write_bytes(text.append(data, INFO["name"], LAST_TRACK_NAME))
    print(f"{INFO['name']}: files installed")


if __name__ == "__main__":
    main()
