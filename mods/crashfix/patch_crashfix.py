#!/usr/bin/env python3
"""Guard the track-node AI routine against a garbage car node-index (pre-existing race-load crash).

Rare race-load crash: Exception 0xC0000005 at fault offset 0x0004c32a (VA 0x44c32a), the instruction
`mov eax,[edx+edi]` inside FUN_0044c2e1 (the AI routine that snaps a car to its nearest track node).

Runtime capture (Frida, at the fault) settled the root cause:
    edi/base = 0x121bca94  == DAT_01113584 (VALID)   DAT_01113580/count = 1867 (VALID)
    edx = 0x615e6c48  (~1.6 GB)  -> the array offset is garbage
So the node array base and count are fine; the CAR's current node-index field [car+0xc] is garbage.
When that index is NEGATIVE (any value except the handled -1), FUN_0044c2e1 takes its
`0x44c385: imul edx,ecx,0x24; jmp 0x44c32a` path, which multiplies the index by the 0x24 stride WITHOUT
the modulo that the other path applies -> a negative index becomes a huge unsigned offset -> the read
at 0x44c32a lands ~1.6 GB past the array -> access violation. (A huge POSITIVE index is safe: it takes
the idiv/modulo path and stays in bounds.) The car's index is garbage during the race-load window,
before the car is validly placed on the new track. Car-independent, intermittent -- not the M12 work.

FUN_0044c2e1 is reached only via FUN_0044c430, which ALSO derefs the array with the same index right
after the call, so the fix must sit at FUN_0044c430's entry (covers both). The cave:
  * returns 0 if the node array base is null or count <= 0 (cold-start / div-by-0 safety), else
  * if [car+0xc] (signed) is <= -2 (garbage negative; -1 is left for the stock skip), clamps it to node
    0 -- a valid node -- so the snap proceeds and writes back a real index (self-healing), then
  * replicates the displaced prologue (push ebx;push ecx;push esi;mov ebx,eax) and rejoins 0x44c435.

Appends a tiny RWX section (.cfix) + detours FUN_0044c430's 5-byte entry. Whole-exe backup .cfixbak.
Idempotent. Run post-build (own section + detour, order-independent).

    python mods/crashfix/patch_crashfix.py [apply|revert|status] [--exe <path>]
"""
from __future__ import annotations
import struct, sys, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DEF_EXE = ROOT / "Need For Speed II SE" / "nfs2se-modern.exe"
BAK = ".cfixbak"
SEC_NAME = b".cfix\0\0\0"

GUARD_VA = 0x44c430            # FUN_0044c430 entry: 53 51 56 89 c3  (push ebx;push ecx;push esi;mov ebx,eax)
GUARD_ORIG = bytes.fromhex("53515689c3")
REJOIN = 0x44c435             # the instruction after the replicated 5 bytes (mov ecx,edx)
NODE_PTR = 0x1113584          # DAT_01113584 = track-node array base
NODE_CNT = 0x1113580          # DAT_01113580 = track-node count
IDX_OFF = 0x0c                # car object + 0xc = current node index (edx = car object at FUN_0044c430 entry)


class PE:
    def __init__(self, data: bytes):
        self.d = bytearray(data)
        self.e_lfanew = struct.unpack_from("<I", self.d, 0x3C)[0]
        assert self.d[self.e_lfanew:self.e_lfanew + 4] == b"PE\0\0", "not a PE"
        self.coff = self.e_lfanew + 4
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
            out.append({"o": o, "name": self.d[o:o + 8], "vsz": vsz, "va": va, "rsz": rsz, "rptr": rptr})
        return out

    def va2off(self, va):
        rva = va - self.image_base
        for s in self.sections():
            if s["rptr"] and s["va"] <= rva < s["va"] + max(s["vsz"], s["rsz"]):
                return rva - s["va"] + s["rptr"]
        raise ValueError("VA 0x%x not mapped" % va)

    def _align(self, v, a): return (v + a - 1) // a * a

    def add_section(self, name8, payload, chars):
        secs = self.sections()
        last = max(secs, key=lambda s: s["va"])
        new_va = self._align(last["va"] + last["vsz"], self.sec_align)
        raw_end = max(s["rptr"] + s["rsz"] for s in secs)
        new_rptr = self._align(raw_end, self.file_align)
        vsz = len(payload)
        rsz = self._align(vsz, self.file_align)
        first_raw = min(s["rptr"] for s in secs if s["rptr"] > 0)
        if self.sec_tbl + (self.nsec + 1) * 40 > first_raw:
            raise SystemExit("no room in PE header for a new section entry")
        o = self.sec_tbl + self.nsec * 40
        struct.pack_into("<8sIIII", self.d, o, name8, vsz, new_va, rsz, new_rptr)
        struct.pack_into("<IIII", self.d, o + 24, 0, 0, 0, chars)
        struct.pack_into("<H", self.d, self.coff + 2, self.nsec + 1)
        struct.pack_into("<I", self.d, self.opt + 56, self._align(new_va + vsz, self.sec_align))
        if len(self.d) < new_rptr:
            self.d += b"\0" * (new_rptr - len(self.d))
        self.d += payload + b"\0" * (rsz - vsz)
        self.nsec += 1
        return new_va


def apply(exe: Path):
    raw = exe.read_bytes()
    pe = PE(raw)
    if any(s["name"].startswith(b".cfix") for s in pe.sections()):
        print("crashfix: already patched"); return

    at = pe.va2off(GUARD_VA)
    if bytes(pe.d[at:at + 5]) != GUARD_ORIG:
        raise SystemExit("crashfix: FUN_0044c430 entry mismatch at 0x%x (got %s)" %
                         (GUARD_VA, bytes(pe.d[at:at + 5]).hex()))

    secs = pe.sections(); last = max(secs, key=lambda s: s["va"])
    SEC_VA = pe.image_base + pe._align(last["va"] + last["vsz"], pe.sec_align)

    g = bytearray()
    g += b"\x83\x3d" + struct.pack("<I", NODE_PTR) + b"\x00"          # cmp dword[nodeptr],0
    g += b"\x74\x00"; je_fix = len(g) - 1                             # je ret0
    g += b"\x83\x3d" + struct.pack("<I", NODE_CNT) + b"\x00"          # cmp dword[nodecnt],0
    g += b"\x7e\x00"; jle_fix = len(g) - 1                            # jle ret0  (count<=0)
    g += b"\x83\x7a" + bytes([IDX_OFF]) + b"\xff"                     # cmp dword[edx+0xc],-1
    g += b"\x7d\x00"; jge_fix = len(g) - 1                            # jge proceed (>= -1: fine)
    g += b"\xc7\x42" + bytes([IDX_OFF]) + b"\x00\x00\x00\x00"         # mov dword[edx+0xc],0  (clamp garbage<=-2)
    proceed = len(g)
    g += b"\x53\x51\x56\x89\xc3"                                      # push ebx;push ecx;push esi;mov ebx,eax
    g += b"\xe9" + struct.pack("<i", REJOIN - (SEC_VA + len(g) + 5))  # jmp 0x44c435
    ret0 = len(g)
    g += b"\x31\xc0\xc3"                                              # xor eax,eax ; ret  (return 0)
    g[je_fix] = ret0 - (je_fix + 1)
    g[jle_fix] = ret0 - (jle_fix + 1)
    g[jge_fix] = proceed - (jge_fix + 1)

    got = pe.add_section(SEC_NAME, bytes(g), 0xE0000040)              # INIT_DATA|EXEC|READ|WRITE
    assert pe.image_base + got == SEC_VA, "section VA moved"
    pe.d[at:at + 5] = b"\xe9" + struct.pack("<i", SEC_VA - (GUARD_VA + 5))

    bak = exe.with_suffix(exe.suffix + BAK)
    if not bak.exists(): bak.write_bytes(raw)
    exe.write_bytes(bytes(pe.d))
    print("crashfix: guarded FUN_0044c430 (clamp garbage node index + null/count safety) -> .cfix @0x%06x (%d bytes)" %
          (SEC_VA, len(g)))


def revert(exe: Path):
    bak = exe.with_suffix(exe.suffix + BAK)
    if bak.exists():
        shutil.move(str(bak), str(exe)); print("crashfix: reverted from .cfixbak")
    else:
        print("crashfix: no .cfixbak (nothing to revert)")


def status(exe: Path):
    pe = PE(exe.read_bytes())
    has = any(s["name"].startswith(b".cfix") for s in pe.sections())
    print("crashfix: %s" % ("PATCHED (.cfix present)" if has else "not patched"))


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    exe = DEF_EXE
    if "--exe" in sys.argv:
        exe = Path(sys.argv[sys.argv.index("--exe") + 1])
    act = args[0] if args else "apply"
    if not exe.exists(): raise SystemExit("exe not found: %s" % exe)
    {"apply": apply, "revert": revert, "status": status}.get(
        act, lambda e: print("usage: apply|revert|status [--exe P]"))(exe)


if __name__ == "__main__":
    main()
