#!/usr/bin/env python3
"""Allow traffic in full grid races.

    python mods/fullgrid-traffic/patch_fullgrid_traffic.py apply|revert|status [--exe FILE]

The stock game greys the Traffic option out for a full grid. This removes the three checks, and fixes the
option's on/off label, which full grid draws from a bad index.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.pe import jmp, run, u32  # noqa: E402

SECTION = b".ftx"
LABELS = 0x4AC3D3               # text ids for on and off
TRAFFIC_OFF = 0x1114AD8         # 0 = traffic on
CHECKS = (                      # (signature, offset, new bytes)
    ("803dd64a1101020f8422010000", 7, b"\x90" * 6),     # race setup
    ("803dd64a1101020f8485fcffff", 7, b"\x90" * 6),     # menu switches traffic off
    ("803d224c11010f7413", 7, b"\xEB"),                 # menu greys the option out
)
LABEL_SITE = bytes.fromhex("8b5610668b14428b4424686683f801")


def patch(pe, exe):
    for sig, offset, new in CHECKS:
        pe.write(pe.find(bytes.fromhex(sig), "traffic check") + offset, new)

    site = pe.find(LABEL_SITE, "option label") + 7
    va = pe.next_va()
    code = b"\x81\x7E\x0C" + u32(TRAFFIC_OFF)           # cmp dword [esi+0C], traffic off (the option's setting)
    code += b"\x75\x12"                                 # jne stock
    code += b"\x0F\xB6\x05" + u32(TRAFFIC_OFF)          # movzx eax, byte [traffic off]
    code += b"\x83\xE0\x01"                             # and eax, 1
    code += b"\x66\x8B\x14\x45" + u32(LABELS)           # mov dx, [labels+eax*2]
    code += LABEL_SITE[7:]                              # stock: mov eax, [esp+68] ; cmp ax, 1
    code += jmp(va + len(code), site + 8)
    pe.add_section(SECTION, code)
    pe.write(site, jmp(site, va))


if __name__ == "__main__":
    run("fullgrid-traffic", patch, lambda pe: pe.has_section(SECTION))
