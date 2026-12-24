#!/usr/bin/env python3
"""Add a ninth track (track number 9) to the menu, with its own name, art and records.

usage: python install_track.py <game dir> <save dir> <track folder> [name] [km] [miles] [--no-traffic]

<save dir> is the .nfs2se folder in AppData. <track folder> holds art/ (the PNGs from
build_track_art.py) and tracks/ (TR09.* files laid out as in GAMEDATA/TRACKS). Files the track does not
include are copied from the installed track 2.
Originals are kept next to each changed file as *.trk9bak; run with "revert" as the track folder to restore.
"""
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "mods/bigger-grid"), str(ROOT / "mods/textures"), str(ROOT / "mods/ai-speeds")]
sys.dont_write_bytecode = True
import gen_ai_speeds  # noqa: E402
from fsh import load_shpi  # noqa: E402
from patch_bigger_grid import PE  # noqa: E402

NASM = ROOT / "_toolchain/mingw32/bin/nasm.exe"
SECTION = b".trk9\0\0\0"
LOGO_CENTRE = (136, 98)
BADGE_CENTRE = (548, 67)
LANGS = ("engl", "germ", "fren", "span", "ital", "itly", "swed")


# ---------------------------------------------------------------- exe

def u32(v):
    return struct.pack("<I", v)


def patch_exe(data, name_id, logo_x, km, miles, traffic):
    pe = PE(data)
    if any(s["name"] == SECTION for s in pe.secs()):
        raise SystemExit("exe already has the ninth track")

    def off(va):
        for s in pe.secs():
            if s["rptr"] and 0 <= va - pe.image_base - s["va"] < s["rsz"]:
                return va - pe.image_base - s["va"] + s["rptr"]
        raise ValueError(hex(va))

    def rd(va, n):
        return bytes(pe.d[off(va):off(va) + n])

    # the full-grid traffic mod hooks the same place; its cave runs after ours
    label = rd(0x415307, 5)
    if label[0] != 0xE9:
        raise SystemExit("the full-grid traffic mod must be installed first")
    label_next = 0x41530C + struct.unpack("<i", label[1:])[0]
    last = max(pe.secs(), key=lambda s: s["va"])
    va = pe.image_base + pe._align(last["va"] + last["vsz"], pe.sec_align)
    with tempfile.TemporaryDirectory() as t:
        out = Path(t) / "o.bin"
        subprocess.run([str(NASM), "-f", "bin", f"-DSECTION_VA={va}", f"-DNAME_ID={name_id}", f"-DLOGO_X={logo_x}", f"-DLABEL_NEXT={label_next}",
                        f'-DKM="{km}"', f'-DMILES="{miles}"', "-o", str(out),
                        str(Path(__file__).with_name("track9.asm"))], check=True)
        blob = bytearray(out.read_bytes())
    names = ("idx_to_num num_to_idx logo_x stats_name prh_name info_lang info_level race_name "
             "previews info_names rec_names km miles load_names name_list badge "
             "race_traffic menu_traffic menu2_traffic traffic_label").split()
    sym = dict(zip(names, struct.unpack_from("<20I", blob)))
    sym["numbers"], sym["indexes"], sym["logo_xs"] = struct.unpack_from("<3I", blob, len(blob) - 12)
    for name, src, size in (("numbers", 0x40B472, 32), ("indexes", 0x41F0B9, 36), ("logo_xs", 0x41F0DD, 16),
                            ("previews", 0x40F2BF, 32), ("info_names", 0x4ADEBF, 32), ("rec_names", 0x4ADEDF, 32),
                            ("km", 0x420429, 32), ("miles", 0x420449, 32), ("load_names", 0x47C3B7, 36)):
        blob[sym[name] - va:sym[name] - va + size] = rd(src, size)

    def put(at, old, new):
        old, new = bytes.fromhex(old), bytes(new)
        if rd(at, len(old)) != old:
            raise SystemExit(f"unexpected bytes at {at:#x}: {rd(at, len(old)).hex()} (wanted {old.hex()})")
        assert len(new) <= len(old)
        pe.d[off(at):off(at) + len(old)] = new + b"\x90" * (len(old) - len(new))

    def jmp(at, old, target):
        put(at, old, b"\xE9" + struct.pack("<i", sym[target] - at - 5))

    jmp(0x40C887, "51565783ec20", "idx_to_num")
    jmp(0x41F460, "51565783ec24", "num_to_idx")
    jmp(0x41F0F9, "565783ec10", "logo_x")
    jmp(0x41FE3D, "5351565755", "stats_name")
    jmp(0x429556, "5351565755", "prh_name")
    jmp(0x42104D, "8b0404e809a2feff", "info_lang")
    jmp(0x421074, "8b84748e010000", "info_level")
    jmp(0x41AEF0, "83c040ba7a000000", "race_name")
    if not traffic:
        jmp(0x40B98E, "803d904a1101000f8408010000", "race_traffic")
        jmp(0x414298, "803d904a1101000f856e030000", "menu_traffic")
        jmp(0x416925, "803d904a1101000f848bfeffff", "menu2_traffic")
        jmp(0x415307, label.hex(), "traffic_label")
    put(0x412461, "8b848480000000", b"\x8B\x04\x85" + u32(sym["previews"]))
    put(0x41FE02, "8b0c85bfde4a00", b"\x8B\x0C\x85" + u32(sym["info_names"]))
    put(0x41FE22, "8b0c85dfde4a00", b"\x8B\x0C\x85" + u32(sym["rec_names"]))
    put(0x4210A7, "8bb4346c010000", b"\x8B\xB6" + u32(sym["km"]))
    put(0x421363, "8bb4344c010000", b"\x8B\xB6" + u32(sym["miles"]))
    put(0x47C72D, "83f808", b"\x83\xF8\x09")
    put(0x47CAA9, "8bac0470010000", b"\x8B\xA8" + u32(sym["load_names"]))
    # badge name table: the slot after the eight tracks
    if rd(0x40F507, 4) != rd(0x40F50B, 4):
        raise SystemExit("badge slot is in use")
    pe.d[off(0x40F507):off(0x40F507) + 4] = u32(sym["badge"])
    # full track list, used when the bonus track is unlocked
    put(0x414307, "bf2bc64a00", b"\xBF" + u32(sym["name_list"]))
    put(0x414339, "c705cbdb4a002bc64a00", b"\xC7\x05" + u32(0x4ADBCB) + u32(sym["name_list"]))
    put(0x416784, "c705cbdb4a002bc64a00", b"\xC7\x05" + u32(0x4ADBCB) + u32(sym["name_list"]))
    # locked bonus track: fall back to the first track for index 7 and up, not only 7
    put(0x41432D, "3c077508", bytes.fromhex("3c077208"))
    put(0x4146DB, "80ff070f85", bytes.fromhex("80ff070f82"))
    put(0x4167AC, "80fa070f85", bytes.fromhex("80fa070f82"))
    put(0x416901, "803d904a1101070f85", bytes.fromhex("803d904a1101070f82"))
    put(0x416C33, "803d904a1101077405", bytes.fromhex("803d904a1101077305"))
    # track counts on the info, records, per-car and personal statistics screens
    for at, old in ((0x42132C, "66c78424c40100000800"), (0x421A5F, "66c78424e40000000800"),
                    (0x420ACF, "66c78424e40000000800"), (0x429ACE, "66c74424780800")):
        put(at, old, bytes.fromhex(old)[:-2] + b"\x09\x00")
    assert pe.add_section(SECTION, bytes(blob), 0xE0000060) == va
    return bytes(pe.d)


# ---------------------------------------------------------------- text

def add_text(data, name):
    """Append one record; it copies the last stock track name's screen position."""
    count = struct.unpack_from("<I", data, 8)[0] // 12
    recs = [bytearray(data[i * 12:i * 12 + 12]) for i in range(count)]
    recs.append(bytearray(recs[71]))
    strings = data[count * 12:]
    for r in recs[:-1]:
        struct.pack_into("<I", r, 8, struct.unpack_from("<I", r, 8)[0] + 12)
    struct.pack_into("<I", recs[-1], 8, len(recs) * 12 + len(strings))
    return b"".join(recs) + strings + name.encode("latin1") + b"\0", count


# ---------------------------------------------------------------- art

def pos(x, y):
    return struct.pack("<4h", -x, -y, x, y)


def rgb565(im, x=0, y=0, keyed=False):
    a = np.asarray(im.convert("RGB")).astype(np.uint16)
    v = (a[..., 0] >> 3) << 11 | (a[..., 1] >> 2) << 5 | a[..., 2] >> 3
    if keyed:                       # pure black is transparent; keep dark pixels solid
        v[(v == 0) & (a.sum(2) > 0)] = 0x0020
    raw = v.astype("<u2").tobytes()
    out = b"\x78\0\0\0" + struct.pack("<HH", im.width, im.height) + pos(x, y) + raw
    return out + b"\0" * (-len(out) % 4)


def indexed(im, x, y):
    a = np.asarray(im.convert("RGBA"))
    alpha = a[..., 3]
    solid, soft = alpha >= 248, (alpha >= 6) & (alpha < 248)
    full = np.zeros((256, 4), np.uint8)         # entry 0 is fully transparent
    ix = np.zeros(alpha.shape, np.uint8)
    # solid pixels: 207 dithered colours; edges and shadows: 48 colour and alpha pairs
    fill = np.where(solid[..., None], a[..., :3], a[solid][:, :3].mean(0).astype(np.uint8)).astype(np.uint8)
    base = Image.fromarray(fill).quantize(207, method=Image.Quantize.MEDIANCUT)
    q = Image.fromarray(fill).quantize(palette=base, dither=Image.Dither.FLOYDSTEINBERG)
    pal = np.frombuffer(base.palette.palette, np.uint8).reshape(-1, 3)[:207]
    full[1:1 + len(pal), :3], full[1:1 + len(pal), 3] = pal, 255
    ix[solid] = np.minimum(np.asarray(q)[solid], len(pal) - 1) + 1
    if soft.any():
        px4 = a[soft].astype(np.float64)
        cen = px4[np.argsort(px4[:, 3], kind="stable")][np.linspace(0, len(px4) - 1, 48).astype(int)]
        for _ in range(12):
            near = ((px4[:, None] - cen[None]) ** 2).sum(2).argmin(1)
            for k in range(48):
                if (near == k).any():
                    cen[k] = px4[near == k].mean(0)
        full[208:256] = cen.round().astype(np.uint8)
        ix[soft] = 208 + ((px4[:, None] - cen[None]) ** 2).sum(2).argmin(1)
    px = ix.tobytes()
    size = 16 + len(px)
    pad = -size % 4
    head = b"\x7B" + (size + pad).to_bytes(3, "little") + struct.pack("<HH", im.width, im.height) + pos(x, y)
    return (head + px + b"\0" * pad + b"\x2A\0\0\0" + struct.pack("<HHHHI", 256, 1, 256, 0, 0)
            + full[:, [2, 1, 0, 3]].tobytes())


def write_shpi(path, entries, tag=b"GIMX"):
    """entries: (names, bytes); several names can share one image."""
    flat = [(n, i) for i, (names, _) in enumerate(entries) for n in names]
    at = 16 + 8 * len(flat)
    offs = []
    for _, b in entries:
        offs.append(at)
        at += len(b)
    d = b"SHPI" + struct.pack("<II", at, len(flat)) + tag
    d += b"".join(n + u32(offs[i]) for n, i in flat) + b"".join(b for _, b in entries)
    out = bytearray(b"\x10\xFB" + len(d).to_bytes(3, "big"))
    whole = len(d) & ~3
    for i in range(0, whole, 112):
        part = d[i:min(i + 112, whole)]
        out.append(0xE0 | (len(part) - 4) >> 2)
        out += part
    out.append(0xFC | len(d) - whole)
    out += d[whole:]
    path.write_bytes(out)


def segments(path):
    """An existing file's images as (names, bytes), byte for byte."""
    d = load_shpi(path)
    n = struct.unpack_from("<I", d, 8)[0]
    names = {}
    for i in range(n):
        names.setdefault(struct.unpack_from("<I", d, 20 + i * 8)[0], []).append(d[16 + i * 8:20 + i * 8])
    offs = sorted(names)
    return [(names[o], d[o:e]) for o, e in zip(offs, offs[1:] + [len(d)])], bytes(d[12:16])


def tags(*names):
    return [n.ljust(4).encode() for n in names]


def install_art(game, art, backup):
    im = {p.stem: Image.open(p) for p in art.glob("*.png")}
    logo = im["info_rec6"]
    lx, ly = LOGO_CENTRE[0] - logo.width // 2, LOGO_CENTRE[1] - logo.height // 2
    logos = [(tags("rec6"), indexed(logo, lx, ly)), (tags("rec7"), indexed(im["info_rec7"], lx, ly))]
    track = game / "FEDATA/PC/ART/TRACK"
    dot = next(e for e in segments(track / "OZREC.QFS")[0] if b"dot " in e[0])
    loc = im["info_engl"]
    write_shpi(track / "RACEINFO.QFS", logos + [
        (tags("sldr"), rgb565(im["info_sldr"], keyed=True)), (tags("back"), rgb565(im["info_back"])),
        (tags("engl"), rgb565(loc, 618 - loc.width, 12))])
    write_shpi(track / "RACEREC.QFS", logos + [
        (tags("back"), rgb565(im["records_back"])), (tags("dot"), dot[1]),
        (tags(*LANGS), rgb565(im["records_engl"], 328, 16)),
        (tags("esta", "gsta", "fsta", "ssta", "ista", "wsta"), rgb565(im["records_esta"], 302, 16))])
    write_shpi(game / "GAMEDATA/RENDER/PC/RACELOAD.QFS", [
        (tags("back"), rgb565(im["loading_back"])),
        (tags("eng1", "ger1", "fre1", "spa1", "ita1", "swe1"), rgb565(im["loading_eng1"], 271, 382)),
        (tags("eng2", "ger2", "fre2", "spa2", "ita2", "swe2"), rgb565(im["loading_eng2"], 233, 437))])
    main = game / "FEDATA/PC/ART/MAIN.QFS"
    backup(main)
    ents, tag = segments(main)
    new = {b"trk9": indexed(im["menu_preview"], 196, 316)}
    for t, f in ((b"rwy5", "menu_badge_on"), (b"rwyd", "menu_badge_off")):
        b = im[f]
        new[t] = indexed(b, BADGE_CENTRE[0] - b.width // 2, BADGE_CENTRE[1] - b.height // 2)
    clash = [n for ns, _ in ents for n in ns if n in new]
    if clash:
        raise SystemExit(f"MAIN.QFS already has {clash}")
    write_shpi(main, ents + [([k], v) for k, v in new.items()], tag)
    return lx


# ---------------------------------------------------------------- track files

MIN_TRK = 0x90000       # the loader hangs on .TRK files under 563200 bytes
FALLBACK = (["DATA/PC/SM0%d.DES", "PC/TR0%d.HRZ", "PC/TR0%d0.QFS", "PC/TR0%d0M.QFS",
             "SE/TR0%d.DIS", "SE/TR0%d.HRZ", "SE/TR0%d.LGT"]
            + [f"DATA/PC/TR0%d0{i}.CAN" for i in range(7)])


def install_tracks(game, src, backup):
    dst = game / "GAMEDATA/TRACKS"
    for f in FALLBACK:
        if not (src / (f % 9)).exists():
            shutil.copyfile(dst / (f % 2), dst / (f % 9))
    amb = game / "GAMEDATA/AUDIO/SFX/PC"
    shutil.copyfile(amb / "TRAMB02.BNK", amb / "TRAMB09.BNK")
    for p in src.rglob("*"):
        if p.is_file():
            data = p.read_bytes()
            if p.suffix.upper() == ".TRK":
                data = data.ljust(MIN_TRK, b"\0")
            (dst / p.relative_to(src)).write_bytes(data)
    add_sky(dst / "SE/SKY.FSH", backup)


def add_sky(path, backup):
    """CLD<track number> must exist: append CLD9 as a copy of CLD2."""
    d = path.read_bytes()
    n = struct.unpack_from("<I", d, 8)[0]
    ents = [(d[16 + 8 * i:20 + 8 * i], struct.unpack_from("<I", d, 20 + 8 * i)[0]) for i in range(n)]
    at = dict(ents)
    if b"CLD9" in at:
        return
    blob = d[at[b"CLD2"]:at[b"CLD3"]]
    backup(path)
    path.write_bytes(d[:4] + struct.pack("<II", len(d) + 8 + len(blob), n + 1) + d[12:16]
                     + b"".join(t + u32(o + 8) for t, o in ents) + b"CLD9" + u32(len(d) + 8)
                     + d[16 + 8 * n:] + blob)


# ---------------------------------------------------------------- records

def lap_time(col):
    feat = gen_ai_speeds.features(gen_ai_speeds.track_points(col.read_bytes()))
    return (feat[3] / gen_ai_speeds.speeds(feat, gen_ai_speeds.PARAMS)).sum()


def install_records(game, save):
    """Default records: Pacific Spirit's, scaled by the AI speed model's lap times."""
    se = game / "GAMEDATA/TRACKS/SE"
    scale = lap_time(se / "TR09.COL") / lap_time(se / "TR04.COL")
    stats = game / "FEDATA/PC/STATS"
    text = (stats / "PAC.SSF").read_bytes().split(b"\r\n")
    out, recs, i = [], [], 0
    vals = [k for k, l in enumerate(text) if l.strip() and not l.lstrip(b'"').startswith(b"//")][1:]
    lines = list(text)
    lines[0] = b'"// Raceway, Track 9"\t\t\t'
    assert len(vals) == 31 * 4, len(vals)
    for i in range(31):
        name, car, time, skill = (lines[k].strip() for k in vals[i * 4:i * 4 + 4])
        time = round(int(time) * scale)
        lines[vals[i * 4 + 2]] = str(time).encode()
        recs.append(struct.pack("<10shihh", name[:9], int(car), time, int(skill), 0))
    (stats / "RACE.SSF").write_bytes(b"\r\n".join(lines))
    files = {save / "stats/race.stf": b"".join(recs)}
    for p in ("", "B"):
        shutil.copyfile(stats / f"PRH/{p}PRH02.SSF", stats / f"PRH/{p}PRH09.SSF")
        files[save / f"stats/prh/{p.lower()}prh09.stf"] = (stats / f"PRH/{p}PRH02.STF").read_bytes()
    for f, b in files.items():
        if not f.exists():
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(b)


def main():
    traffic = "--no-traffic" not in sys.argv
    sys.argv = [a for a in sys.argv if a != "--no-traffic"]
    if len(sys.argv) < 4:
        print(__doc__)
        return 2
    game, save = Path(sys.argv[1]), Path(sys.argv[2])
    if sys.argv[3] == "revert":
        for b in game.rglob("*.trk9bak"):
            shutil.move(b, b.with_suffix(""))
            print("restored", b.with_suffix("").name)
        return 0
    name, km, miles = (sys.argv[4:] + ["Raceway", "3.8", "2.4"][len(sys.argv) - 4:])[:3]

    def backup(p):
        b = p.with_name(p.name + ".trk9bak")
        if not b.exists():
            shutil.copyfile(p, b)

    exe = game / "nfs2se-modern.exe"
    art, tracks = Path(sys.argv[3]) / "art", Path(sys.argv[3]) / "tracks"
    for need in (tracks / "SE/TR09.TRK", art / "info_rec6.png", exe):
        if not need.exists():
            raise SystemExit(f"missing {need}")
    logo = Image.open(art / "info_rec6.png")
    text, name_id = add_text((game / "text.eng").read_bytes(), name)
    patched = patch_exe(exe.read_bytes(), name_id, LOGO_CENTRE[0] - logo.width // 2, km, miles, traffic)
    install_tracks(game, tracks, backup)
    install_art(game, art, backup)
    install_records(game, save)
    for p, b in ((game / "text.eng", text), (exe, patched)):
        backup(p)
        p.write_bytes(b)
    print(f"{name} installed as track 9 (text id {name_id})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
