#!/usr/bin/env python3
"""Add a ninth track to the menus and the race loader.

    python mods/new-track/patch_track.py apply|revert|status [--exe FILE]

Apply it last, after the fullgrid-traffic mod, and install the track's files first (install_track.py).
The stock tables have eight entries; track9.asm holds longer copies and the code that needs them.
"""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib import text  # noqa: E402
from lib.pe import assemble, jmp, run, u32  # noqa: E402
from install_track import INFO, LOGO_CENTRE, TRACK, logo_width  # noqa: E402

SECTION = b".trk9"
SYMBOLS = ("idx_to_num num_to_idx logo_x stats_name prh_name info_lang info_level race_name previews info_names "
           "rec_names km miles load_names name_list badge race_traffic menu_traffic menu2_traffic traffic_label").split()
STOCK_TABLES = (("numbers", 0x40B472, 32), ("indexes", 0x41F0B9, 36), ("logo_xs", 0x41F0DD, 16),
                ("previews", 0x40F2BF, 32), ("info_names", 0x4ADEBF, 32), ("rec_names", 0x4ADEDF, 32),
                ("km", 0x420429, 32), ("miles", 0x420449, 32), ("load_names", 0x47C3B7, 36))
HOOKS = ((0x40C887, "51565783ec20", "idx_to_num"),
         (0x41F460, "51565783ec24", "num_to_idx"),
         (0x41F0F9, "565783ec10", "logo_x"),
         (0x41FE3D, "5351565755", "stats_name"),
         (0x429556, "5351565755", "prh_name"),
         (0x42104D, "8b0404e809a2feff", "info_lang"),
         (0x421074, "8b84748e010000", "info_level"),
         (0x41AEF0, "83c040ba7a000000", "race_name"))
NO_TRAFFIC_HOOKS = ((0x40B98E, "803d904a1101000f8408010000", "race_traffic"),
                    (0x414298, "803d904a1101000f856e030000", "menu_traffic"),
                    (0x416925, "803d904a1101000f848bfeffff", "menu2_traffic"))
TRAFFIC_LABEL = 0x415307        # already hooked by fullgrid-traffic
# (address, stock bytes, start of the new instruction, table it reads)
TABLE_READS = ((0x412461, "8b848480000000", "8b0485", "previews"),
               (0x41FE02, "8b0c85bfde4a00", "8b0c85", "info_names"),
               (0x41FE22, "8b0c85dfde4a00", "8b0c85", "rec_names"),
               (0x4210A7, "8bb4346c010000", "8bb6", "km"),
               (0x421363, "8bb4344c010000", "8bb6", "miles"),
               (0x47CAA9, "8bac0470010000", "8ba8", "load_names"),
               # track list used once the bonus track is unlocked
               (0x414307, "bf2bc64a00", "bf", "name_list"),
               (0x414339, "c705cbdb4a002bc64a00", "c705cbdb4a00", "name_list"),
               (0x416784, "c705cbdb4a002bc64a00", "c705cbdb4a00", "name_list"))
EDITS = ((0x47C72D, "83f808", "83f809"),                                # last loading screen
         # locked bonus track: menu entries 7 and up fall back to the first, not only 7
         (0x41432D, "3c077508", "3c077208"),
         (0x4146DB, "80ff070f85", "80ff070f82"),
         (0x4167AC, "80fa070f85", "80fa070f82"),
         (0x416901, "803d904a1101070f85", "803d904a1101070f82"),
         (0x416C33, "803d904a1101077405", "803d904a1101077305"),
         # number of tracks on the info, records, per-car and personal statistics screens
         (0x42132C, "66c78424c40100000800", "66c78424c40100000900"),
         (0x421A5F, "66c78424e40000000800", "66c78424e40000000900"),
         (0x420ACF, "66c78424e40000000800", "66c78424e40000000900"),
         (0x429ACE, "66c74424780800", "66c74424780900"))
BADGES = 0x40F507               # menu badge name after the eight stock ones


def patch(pe, exe):
    label = pe.read(TRAFFIC_LABEL, 5)
    if label[0] != 0xE9:
        raise SystemExit("apply the fullgrid-traffic mod first")
    va = pe.next_va()
    blob = bytearray(assemble(
        Path(__file__).with_name("track9.asm"), SECTION_VA=va,
        NAME_ID=text.find((exe.parent / "text.eng").read_bytes(), INFO["name"]),
        LOGO_X=LOGO_CENTRE[0] - logo_width(TRACK) // 2, KM=f'"{INFO["km"]}"', MILES=f'"{INFO["miles"]}"',
        LABEL_NEXT=TRAFFIC_LABEL + 5 + struct.unpack("<i", label[1:])[0]))
    at = dict(zip(SYMBOLS, struct.unpack_from("<20I", blob)))
    at["numbers"], at["indexes"], at["logo_xs"] = struct.unpack_from("<3I", blob, len(blob) - 12)
    for name, stock, size in STOCK_TABLES:
        blob[at[name] - va:at[name] - va + size] = pe.read(stock, size)

    hooks = HOOKS
    if not INFO["traffic"]:
        hooks += NO_TRAFFIC_HOOKS + ((TRAFFIC_LABEL, label.hex(), "traffic_label"),)
    for site, old, name in hooks:
        old = bytes.fromhex(old)
        pe.write(site, jmp(site, at[name], len(old)), old)
    for site, old, op, name in TABLE_READS:
        old = bytes.fromhex(old)
        pe.write(site, (bytes.fromhex(op) + u32(at[name])).ljust(len(old), b"\x90"), old)
    for site, old, new in EDITS:
        pe.write(site, bytes.fromhex(new), bytes.fromhex(old))
    pe.write(BADGES, u32(at["badge"]), pe.read(BADGES + 4, 4))
    pe.add_section(SECTION, bytes(blob), 0xE0000060)


if __name__ == "__main__":
    run("track9", patch, lambda pe: pe.has_section(SECTION))
