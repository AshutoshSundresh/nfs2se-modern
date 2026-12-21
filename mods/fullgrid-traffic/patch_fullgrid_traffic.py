#!/usr/bin/env python3
"""Enable ambient traffic in full-grid (class) opponent races as a correct, live menu toggle.

Stock behaviour: with Opponents = Full Grid the race-config builder refuses traffic, and the
opponent-setup menu grays the Traffic row and forces it off. Removing that lockout also exposes a
draw bug: the full-grid Traffic row resolves its on/off text from a bad option index, so the label
reads a constant "off" regardless of the flag. This patch removes the lockout AND fixes the label,
so Full Grid gets a working Traffic toggle whose text tracks the flag and whose races honour it.

Flag: DAT_01114ad8 (0 = traffic ON, nonzero = OFF). Option-id table at 0x4ac3d3 = {0xda, 0xdb}
(index 0 / index 1), resolved to the on/off glyphs by the menu text system.

Three byte edits (each located by signature; code shifts between rebuilds, so never by VA):

1. Builder lockout -- FUN_0040b4ba. Before emitting the traffic block it bails on full grid:
     cmp byte [DAT_01114ad6],2 ; jz <skip>   (80 3D D6 4A 11 01 02 | 0F 84 22 01 00 00)
   NOP the 6-byte jz -> full grid spawns traffic under the normal conditions.

2. Menu park gate -- FUN_00413f7f. On full-grid entry it parks/forces the flag off:
     cmp byte [DAT_01114ad6],2 ; jz <park>   (80 3D D6 4A 11 01 02 | 0F 84 85 FC FF FF)
   NOP the 6-byte jz -> the flag keeps its value.

3. Opponent dispatch -- the opponent-change handler grays the Traffic widget:
     cmp byte [DAT_01114c22],0x0f ; jz <...>  (80 3D 22 4C 11 01 0F | 74 13)
   74 -> EB (jz -> jmp) so the widget stays enabled/togglable.

Plus one code cave (appended RWX section .ftx + a 5-byte detour):

4. Label fix -- the per-frame widget draw (FUN_00414ecb). At the option-id lookup
     mov edx,[esi+0x10] ; mov dx,[edx+eax*2] ; mov eax,[esp+0x68] ; cmp ax,1
   the index in eax is garbage for the full-grid Traffic widget, so dx (the id) is wrong. The cave
   detours right after the lookup: for the Traffic widget (recognised by its option table
   [esi+0x10] == 0x4ac3d3) it reloads dx = table[DAT_01114ad8], then replays the two displaced
   instructions and rejoins. All other widgets pass through untouched.

Whole-exe backup .ftbak. Idempotent. Run post-build (or standalone on a closed game).

    python mods/fullgrid-traffic/patch_fullgrid_traffic.py [apply|revert|status] [--exe <path>]
"""
from __future__ import annotations
import struct, sys, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DEF_EXE = ROOT / "Need For Speed II SE" / "nfs2se-modern.exe"
BAK = ".ftbak"
SEC_NAME = b".ftx\0\0\0\0"

OPT_TABLE = 0x4ac3d3       # option-id table {0xda, 0xdb}
TRAFFIC_FLAG = 0x1114ad8   # DAT_01114ad8

# (name, signature, offset, original-at-offset, patched) -- simple byte edits
EDITS = [
    ("builder lockout",
     bytes.fromhex("803DD64A1101020F8422010000"), 7,
     bytes.fromhex("0F8422010000"), bytes.fromhex("909090909090")),
    ("menu park gate",
     bytes.fromhex("803DD64A1101020F8485FCFFFF"), 7,
     bytes.fromhex("0F8485FCFFFF"), bytes.fromhex("909090909090")),
    ("opponent dispatch",
     bytes.fromhex("803D224C11010F7413"), 7,
     bytes.fromhex("74"), bytes.fromhex("EB")),
]

# label-fix detour: anchor on the id-lookup, detour at +7 (the `mov eax,[esp+0x68]`)
CAVE_SIG = bytes.fromhex("8B5610668B14428B4424686683F801")  # 15 bytes @ 0x415300
CAVE_DET_OFF = 7            # detour site = sig + 7  (0x415307)
CAVE_DISPLACED = bytes.fromhex("8B4424686683F801")          # the 2 insns the detour replays


class PE:
    def __init__(self, data):
        self.d = bytearray(data)
        self.e = struct.unpack_from("<I", self.d, 0x3C)[0]
        assert self.d[self.e:self.e + 4] == b"PE\0\0"
        self.coff = self.e + 4
        self.nsec, = struct.unpack_from("<H", self.d, self.coff + 2)
        self.opt = self.coff + 20
        self.opt_size, = struct.unpack_from("<H", self.d, self.coff + 16)
        self.sec_tbl = self.opt + self.opt_size
        self.image_base, = struct.unpack_from("<I", self.d, self.opt + 28)
        self.sec_align, = struct.unpack_from("<I", self.d, self.opt + 32)
        self.file_align, = struct.unpack_from("<I", self.d, self.opt + 36)

    def sections(self):
        out = []
        for i in range(self.nsec):
            o = self.sec_tbl + i * 40
            vsz, va, rsz, rptr = struct.unpack_from("<IIII", self.d, o + 8)
            out.append({"name": self.d[o:o + 8], "vsz": vsz, "va": va, "rsz": rsz, "rptr": rptr})
        return out

    def off2va(self, off):
        for s in self.sections():
            if s["rptr"] and s["rptr"] <= off < s["rptr"] + s["rsz"]:
                return self.image_base + s["va"] + (off - s["rptr"])
        raise ValueError("offset 0x%x not in a raw section" % off)

    def _align(self, v, a): return (v + a - 1) // a * a

    def add_section(self, name8, payload, chars):
        secs = self.sections()
        last = max(secs, key=lambda s: s["va"])
        new_va = self._align(last["va"] + last["vsz"], self.sec_align)
        raw_end = max(s["rptr"] + s["rsz"] for s in secs)
        new_rptr = self._align(raw_end, self.file_align)
        vsz = len(payload); rsz = self._align(vsz, self.file_align)
        first_raw = min(s["rptr"] for s in secs if s["rptr"] > 0)
        if self.sec_tbl + (self.nsec + 1) * 40 > first_raw:
            raise SystemExit("no room in PE header for a new section")
        o = self.sec_tbl + self.nsec * 40
        struct.pack_into("<8sIIII", self.d, o, name8, vsz, new_va, rsz, new_rptr)
        struct.pack_into("<IIII", self.d, o + 24, 0, 0, 0, chars)
        struct.pack_into("<H", self.d, self.coff + 2, self.nsec + 1)
        struct.pack_into("<I", self.d, self.opt + 56, self._align(new_va + vsz, self.sec_align))
        if len(self.d) < new_rptr:
            self.d += b"\0" * (new_rptr - len(self.d))
        self.d += payload + b"\0" * (rsz - vsz)
        self.nsec += 1
        return self.image_base + new_va


def _find(d, sig, label):
    i = d.find(sig)
    if i < 0:
        raise SystemExit("fullgrid-traffic: signature not found for '%s'" % label)
    if d.find(sig, i + 1) >= 0:
        raise SystemExit("fullgrid-traffic: signature not unique for '%s'" % label)
    return i


def _is_patched(d):
    return any(s["name"].startswith(b".ftx") for s in PE(bytes(d)).sections())


def apply(exe):
    raw = exe.read_bytes()
    pe = PE(raw)
    if _is_patched(pe.d):
        print("fullgrid-traffic: already patched"); return

    # --- byte edits ---
    for label, sig, off, orig, new in EDITS:
        at = _find(pe.d, sig, label) + off
        if bytes(pe.d[at:at + len(orig)]) != orig:
            raise SystemExit("fullgrid-traffic: unexpected bytes at '%s' (got %s)" %
                             (label, bytes(pe.d[at:at + len(orig)]).hex()))
        pe.d[at:at + len(new)] = new
        print("fullgrid-traffic: %s -> %s" % (label, new.hex()))

    # --- label-fix cave ---
    sig_off = _find(pe.d, CAVE_SIG, "label-fix anchor")
    det_off = sig_off + CAVE_DET_OFF
    det_va = pe.off2va(det_off)
    rejoin_va = det_va + len(CAVE_DISPLACED)      # after the 2 displaced insns (0x41530f)

    secs = pe.sections(); last = max(secs, key=lambda s: s["va"])
    sec_va = pe.image_base + pe._align(last["va"] + last["vsz"], pe.sec_align)

    c = bytearray()
    c += b"\x81\x7e\x10" + struct.pack("<I", OPT_TABLE)        # cmp dword[esi+0x10], OPT_TABLE
    c += b"\x75\x12"                                           # jne +0x12 (skip override)
    c += b"\x0f\xb6\x05" + struct.pack("<I", TRAFFIC_FLAG)     # movzx eax, byte[flag]
    c += b"\x83\xe0\x01"                                       # and eax, 1
    c += b"\x66\x8b\x14\x45" + struct.pack("<I", OPT_TABLE)    # mov dx, [OPT_TABLE + eax*2]
    c += CAVE_DISPLACED                                        # replay mov eax,[esp+0x68]; cmp ax,1
    c += b"\xe9" + struct.pack("<i", rejoin_va - (sec_va + len(c) + 5))  # jmp rejoin
    # sanity: the jne must skip exactly the movzx+and+mov-dx block (7+3+8 = 0x12)
    assert len(c) - (3 + 4 + 2) - len(CAVE_DISPLACED) - 5 == 0x12, "cave skip size drifted"

    got = pe.add_section(SEC_NAME, bytes(c), 0xE0000040)       # INIT|EXEC|READ|WRITE
    assert got == sec_va, "section VA moved"
    # write the 5-byte detour (jmp to cave), overwriting the 2 displaced insns' lead bytes
    pe.d[det_off:det_off + 5] = b"\xe9" + struct.pack("<i", sec_va - (det_va + 5))
    print("fullgrid-traffic: label-fix cave @0x%06x (%d bytes), detour @0x%06x" %
          (sec_va, len(c), det_va))

    bak = exe.with_suffix(exe.suffix + BAK)
    if not bak.exists():
        bak.write_bytes(raw)
    exe.write_bytes(bytes(pe.d))
    print("fullgrid-traffic: patched %s" % exe.name)


def revert(exe):
    bak = exe.with_suffix(exe.suffix + BAK)
    if bak.exists():
        shutil.move(str(bak), str(exe)); print("fullgrid-traffic: reverted from .ftbak")
    else:
        print("fullgrid-traffic: no .ftbak (nothing to revert)")


def status(exe):
    print("fullgrid-traffic: %s" % ("PATCHED" if _is_patched(bytearray(exe.read_bytes())) else "not patched"))


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    exe = DEF_EXE
    if "--exe" in sys.argv:
        exe = Path(sys.argv[sys.argv.index("--exe") + 1])
    act = args[0] if args else "apply"
    if not exe.exists():
        raise SystemExit("exe not found: %s" % exe)
    {"apply": apply, "revert": revert, "status": status}.get(
        act, lambda e: print("usage: apply|revert|status [--exe P]"))(exe)


if __name__ == "__main__":
    main()
