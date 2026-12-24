#!/usr/bin/env python3
"""Bigger full grid: 12 cars, with or without traffic.

Three coupled changes:

1) GRID COUNT -- the race-config builder FUN_0040b4ba computes a standard full-grid single
   race as `8 - placed` via `mov eax,7 ; sub eax,edi ; inc eax`.  Raising the 7 raises the
   grid (7->0x0B = 12 cars = you + 11).  Signature-located, 1 byte.

2) TEXTURE MEMORY -- the real wall past 8 cars.  The OpenGL2 renderer packs every car livery
   (+ the track) into a 2 MB arena: `#define TextureMem 0x200000`, buffer `g_textureMem`
   (@0x4cf160) + descriptor array `g_textures` (@0x6cf180, 0x14-byte entries), cap returned by
   grTexMaxAddress/FUN_00406190 (`mov eax,0x200000`).  12 cars overflow 2 MB -> the texture
   allocator returns NULL -> the model setup null-derefs (crash in FUN_0048fea5/FUN_004372e7).
   Those buffers are static .bss arrays sitting BEFORE the game globals every other mod
   hardcodes, so growing them in place would shift the whole binary.  Instead we APPEND a big
   uninitialized section and repoint the renderer's buffer references into it, leaving the rest
   of the image byte-stable.  Then raise the cap to match.

   Renderer references (enumerated by immediate value; all in the shim 0x403xxx-0x406xxx):
     g_textureMem base 0x4cf160  -> NEW texmem base
     g_textures  base 0x6cf180  -> NEW textures base      (field +0 = data)
     g_textures +4    0x6cf184  -> NEW textures base + 4  (palette)
     g_textures +8    0x6cf188  -> NEW textures base + 8  (fmt)
     g_textures +0x10 0x6cf190  -> NEW textures base +0x10 (id)
     g_textures end   0x10cf190 -> NEW textures end +0x10  (shutdown loop bound)
   (+0xc / size has no absolute reference.)  Each immediate value is a unique .bss address, so
   every occurrence is replaced.  Cap patched via FUN_00406190's `B8 00002000 C204` signature.

3) CAR LIMITS -- 12 racers + 4 traffic cars fill the engine's 16 car slots, and the post-race
   car snapshot is allocated for 12.  See the 16-car section below.

Whole-exe backup .biggridbak. Idempotent (detects the .texbig section). Run post-build.

    python mods/bigger-grid/patch_bigger_grid.py [apply|revert|status] [--exe <path>]
"""
from __future__ import annotations
import struct, sys, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DEF_EXE = ROOT / "Need For Speed II SE" / "nfs2se-modern.exe"
BAK = ".biggridbak"
SEC = b".texbig\0"

GRID_TOTAL = 12                 # you + 11 opponents
NEW_CAP    = 0x1000000          # 16 MB texture arena (headroom toward 32 cars)
TEX_STRIDE = 0x14               # sizeof(TextureInfo)

OLD_TEXMEM   = 0x4cf160
OLD_TEXTURES = 0x6cf180
OLD_CAP      = 0x200000

# grid-count site: cmp byte[DAT_01114ad6],2 ; jne ; mov eax,<N> ; sub eax,edi ; inc eax
_ = None
COUNT_SIG = [0x80,0x3D,0xD6,0x4A,0x11,0x01,0x02, 0x75,0x11, 0xB8,_,0x00,0x00,0x00, 0x29,0xF8, 0x40]
COUNT_IDX = 10
COUNT_OLD, COUNT_NEW = 0x07, (GRID_TOTAL - 1)   # mov eax,(total-1); sub; inc  => total - placed

# texture cap: grTexMaxAddress / FUN_00406190 = `mov eax,0x200000 ; ret 4`
CAP_SIG = bytes.fromhex("b800002000c20400")
CAP_IMM_OFF = 1

# class A/B/C fill picker FUN_0040cf34: `cmp esi,0xa ; jle +5 ; mov esi,0xa` clamps the fill
# index at 10, landing in the per-class table's tail where idx 7+ = the bonus cars (12/13/14).
# The class-pure cars are idx 0-6.  Replace the clamp with `and esi,7 ; cmp esi,7 ; jne +2 ;
# xor esi,esi` -> folds any fill index into 0-6 (idx 7 -> 0), so every extra slot is a class car.
# Size-neutral (10 bytes).
CLASSFILL_OLD = bytes.fromhex("83fe0a7e05be0a000000")
CLASSFILL_NEW = bytes.fromhex("83e60783fe07750231f6")

# --- 16-car ceiling cap (full-grid + traffic) -------------------------------------------------
# Car graphics use a 16-slot texture-page table DAT_01113868, addressed per car by (*car & 0xf) in
# the draw (FUN_004763ab).  The car pipeline (spawn FUN_00450a12, paging FUN_00450c59, race, results,
# teardown) sizes itself from oppCount(DAT_01113f40) + trafCount(DAT_011143d0).  Full-grid + traffic
# sets oppCount=16 (12 racers incl. the player + 4 traffic-model cars appended to the roster by the
# traffic block in FUN_0040b4ba) and FUN_004733f3 adds ~3 ambient-pool cars -> 19 cars, so cars 16-18
# wrap their nibble onto slots 0-2, draw the wrong livery, and the lookup NULL-derefs (crash @0x437336).
#
# The traffic-model cars appended to the opponent roster are the visible road traffic.  trafCount
# counts separate type-48 entries read from a data stream, not road traffic.  Fit: keep the roster
# within the 16 page slots (12 racers + 4 traffic) and drop those entries for full grid.
#
# (1) oppCount is set via a GENERIC config-token interpreter (FUN_0045bee0): `mov eax,[edx+4];
# mov [esi],eax`, where esi is the token's target global -- for the opponent-count token esi=&oppCount.
# (Written through a computed pointer, so it has no direct xref; located by HW watchpoint.)  Detour
# that store into a cave that, ONLY when esi==&oppCount, caps the value at OPP_CAP (16).  One
# authoritative write => every consumer sees the same count, no downstream trims, no desync.
# (2) For Full Grid (DAT_01114ad6==2) zero the ambient-traffic count at its source -- the trafCount
# store in the traffic spawner FUN_004733f3 -- so no ambient-pool objects are ever created (zeroing it
# downstream leaves them unowned).  Other modes keep their traffic.
# (3) After the race FUN_00463489 copies every roster car (0x684 bytes each) into a heap snapshot
# allocated for 12 cars (0x4e30).  Cars 13+ run past it into the 640x480 canvas object, and drawing
# Load.qfs then derefs the smashed pixel pointer (crash @0x42a0f5).  Allocate OPP_CAP cars instead.
# The results screen's own 12-car stack copies are sized by humans + opponents (traffic excluded).
CAR_SIZE = 0x684
SNAP_SIG = bytes.fromhex("bbd3020000ba304e0000")   # mov ebx,0x2d3 ; mov edx,0x4e30
SNAP_OFF = 6                                       # the 0x4e30 immediate
OPP_VA   = 0x1113f40            # DAT_01113f40 opponent count
TRAF_VA  = 0x11143d0            # DAT_011143d0 traffic count
FULLGRID_VA = 0x1114ad6         # DAT_01114ad6 opponent-mode marker (2 = Full Grid)
OPP_CAP  = 16                   # car pointer / texture-page tables hold 16 entries
SEC_CAP  = b".gcap\0\0\0"
SEC_TZ   = b".gtz\0\0\0\0"
_W = None

# FUN_0045bee0 token store: `... jmp <loop> ; mov eax,[edx+4] ; mov [esi],eax ; jmp short <loop>`.
# Detour the `mov eax,[edx+4] ; mov [esi],eax` pair (5 bytes) at the match start (after the e9).
OPPWRITE_SIG = [0xE9,_W,_W,_W,_W, 0x8B,0x42,0x04, 0x89,0x06, 0xEB,0xE4]
OPPWRITE_OFF = 5               # the 0x8B (mov eax,[edx+4]) within the match

# FUN_004733f3 traffic spawner, trafCount clamp+store:
#   mov ecx,[&traf] ; cmp eax,ecx ; jle +2 ; mov eax,ecx ; mov [&traf],eax ; xor ebx,ebx
# Anchor on the `mov ecx,[&traf]` load and the `a3 <&traf>` store (both absolute => build-specific),
# wildcarding the 6-byte cmp/jle/mov between them (the compiler picks 3b c1/8b c1 or 39 c8/89 c8).
# The load appears twice (here and in FUN_00450a12); only here is it followed 12 bytes later by the
# `a3 <&traf>` store, so the full pattern is unique.  Detour that store (5 bytes) to zero eax first.
_TB = list(struct.pack("<I", TRAF_VA))
TRAFZERO_SIG = [0x8B, 0x0D] + _TB + [_W, _W, _W, _W, _W, _W] + [0xA3] + _TB
TRAFZERO_OFF = 12              # the `a3 <&traf>` store within the match


def _oppcap_cave(cave_va, rejoin_va):
    """Cave for the config-token store: replay `mov eax,[edx+4]`, and if esi==&oppCount cap eax at
    OPP_CAP, then replay `mov [esi],eax` and jump back.  Clobbers only eax (the value being stored;
    the generic store reloads it each token)."""
    import struct as _s
    c = bytearray()
    c += b"\x8B\x42\x04"                          # mov eax,[edx+4]   (replay load)
    c += b"\x81\xFE" + _s.pack("<I", OPP_VA)       # cmp esi, &oppCount
    c += b"\x75\x0A"                              # jne +0x0A -> store (not the opp-count token)
    c += b"\x83\xF8" + bytes([OPP_CAP])            # cmp eax, OPP_CAP
    c += b"\x7E\x05"                              # jle +5 -> store (already <= cap)
    c += b"\xB8" + _s.pack("<I", OPP_CAP)          # mov eax, OPP_CAP
    c += b"\x89\x06"                              # store: mov [esi],eax   (replay store)
    c += b"\xE9" + _s.pack("<i", rejoin_va - (cave_va + len(c) + 5))  # jmp back
    return bytes(c)


def _trafzero_cave(cave_va, rejoin_va):
    """Cave for the trafCount store in FUN_004733f3: for Full Grid (DAT_01114ad6==2) force the
    ambient-traffic count to 0 before the store, then replay `mov [&traf],eax` and jump back.  Full
    Grid's visible traffic is the 4 roster-appended traffic cars; the type-48 entries
    would push the total past 16.  Other modes keep their traffic.  Clobbers only eax."""
    import struct as _s
    c = bytearray()
    c += b"\x80\x3D" + _s.pack("<I", FULLGRID_VA) + b"\x02"   # cmp byte [&mode], 2  (Full Grid?)
    c += b"\x75\x02"                                          # jne +2 -> keep eax (store as-is)
    c += b"\x31\xC0"                                          # xor eax,eax  (Full Grid: traffic = 0)
    c += b"\xA3" + _s.pack("<I", TRAF_VA)                     # store: mov [&traf],eax  (replay)
    c += b"\xE9" + _s.pack("<i", rejoin_va - (cave_va + len(c) + 5))  # jmp back
    return bytes(c)


class PE:
    def __init__(self, data):
        self.d = bytearray(data)
        e = struct.unpack_from("<I", self.d, 0x3C)[0]
        assert self.d[e:e + 4] == b"PE\0\0"
        self.coff = e + 4
        self.nsec, = struct.unpack_from("<H", self.d, self.coff + 2)
        self.opt = self.coff + 20
        self.opt_size, = struct.unpack_from("<H", self.d, self.coff + 16)
        self.sec_tbl = self.opt + self.opt_size
        self.image_base, = struct.unpack_from("<I", self.d, self.opt + 28)
        self.sec_align, = struct.unpack_from("<I", self.d, self.opt + 32)
        self.file_align, = struct.unpack_from("<I", self.d, self.opt + 36)

    def secs(self):
        out = []
        for i in range(self.nsec):
            o = self.sec_tbl + i * 40
            vsz, va, rsz, rptr = struct.unpack_from("<IIII", self.d, o + 8)
            out.append({"name": self.d[o:o + 8], "vsz": vsz, "va": va, "rsz": rsz, "rptr": rptr})
        return out

    def _align(self, v, a): return (v + a - 1) // a * a

    def off2va(self, off):
        for s in self.secs():
            if s["rptr"] and s["rptr"] <= off < s["rptr"] + s["rsz"]:
                return self.image_base + s["va"] + (off - s["rptr"])
        raise ValueError("offset 0x%x not in a raw section" % off)

    def add_section(self, name8, payload, chars):
        """Append an initialized section (with file bytes) and return its VA."""
        s = self.secs()
        last = max(s, key=lambda x: x["va"])
        new_va = self._align(last["va"] + last["vsz"], self.sec_align)
        raw_end = max(x["rptr"] + x["rsz"] for x in s if x["rptr"] > 0)
        new_rptr = self._align(raw_end, self.file_align)
        vsz = len(payload); rsz = self._align(vsz, self.file_align)
        first_raw = min(x["rptr"] for x in s if x["rptr"] > 0)
        if self.sec_tbl + (self.nsec + 1) * 40 > first_raw:
            raise SystemExit("bigger-grid: no room in PE header for a new section")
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

    def add_uninit_section(self, name8, vsize, chars):
        s = self.secs()
        last = max(s, key=lambda x: x["va"])
        new_va = self._align(last["va"] + last["vsz"], self.sec_align)
        first_raw = min(x["rptr"] for x in s if x["rptr"] > 0)
        if self.sec_tbl + (self.nsec + 1) * 40 > first_raw:
            raise SystemExit("bigger-grid: no room in PE header for a new section")
        o = self.sec_tbl + self.nsec * 40
        # uninitialized: SizeOfRawData=0, PointerToRawData=0, no file bytes appended
        struct.pack_into("<8sIIII", self.d, o, name8, vsize, new_va, 0, 0)
        struct.pack_into("<IIII", self.d, o + 24, 0, 0, 0, chars)
        struct.pack_into("<H", self.d, self.coff + 2, self.nsec + 1)
        struct.pack_into("<I", self.d, self.opt + 56, self._align(new_va + vsize, self.sec_align))  # SizeOfImage
        self.nsec += 1
        return self.image_base + new_va


def _find1(d, pat, label):
    hits = []
    i = 0
    while True:
        j = d.find(pat, i)
        if j < 0:
            break
        hits.append(j); i = j + 1
    if not hits:
        raise SystemExit("bigger-grid: signature not found: %s" % label)
    if len(hits) > 1:
        raise SystemExit("bigger-grid: signature not unique: %s" % label)
    return hits[0]


def _find_masked(d, pat, label):
    n = len(pat); hits = []
    for i in range(len(d) - n + 1):
        if all(b is None or d[i + j] == b for j, b in enumerate(pat)):
            hits.append(i)
            if len(hits) > 1:
                break
    if not hits:
        raise SystemExit("bigger-grid: masked signature not found: %s" % label)
    if len(hits) > 1:
        raise SystemExit("bigger-grid: masked signature not unique: %s" % label)
    return hits[0]


def _replace_all(d, old_u32, new_u32, label, expect):
    old = struct.pack("<I", old_u32); new = struct.pack("<I", new_u32)
    n = 0; i = 0
    while True:
        j = d.find(old, i)
        if j < 0:
            break
        d[j:j + 4] = new; n += 1; i = j + 4
    if n != expect:
        raise SystemExit("bigger-grid: %s expected %d refs, patched %d" % (label, expect, n))
    print("bigger-grid: %-22s 0x%06x -> 0x%08x  (%d refs)" % (label, old_u32, new_u32, n))


def _is_patched(d):
    return any(s["name"].startswith(b".texbig") for s in PE(bytes(d)).secs())


def apply(exe):
    raw = exe.read_bytes()
    pe = PE(raw)
    if _is_patched(pe.d):
        print("bigger-grid: already patched"); return

    # --- 16-car ceiling cap: detour the oppCount config-token store, cap opponents at OPP_CAP ---
    ow = _find_masked(pe.d, OPPWRITE_SIG, "oppCount token store") + OPPWRITE_OFF
    ow_va = pe.off2va(ow)
    rejoin_va = ow_va + 5                     # the `eb e4` right after the displaced store pair
    _s = pe.secs(); _last = max(_s, key=lambda x: x["va"])
    sec_va = pe.image_base + pe._align(_last["va"] + _last["vsz"], pe.sec_align)
    cave = _oppcap_cave(sec_va, rejoin_va)
    got = pe.add_section(SEC_CAP, cave, 0xE0000040)             # INIT|EXEC|READ|WRITE
    if got != sec_va:
        raise SystemExit("bigger-grid: .gcap VA moved (0x%x != 0x%x)" % (got, sec_va))
    pe.d[ow:ow + 5] = b"\xE9" + struct.pack("<i", sec_va - (ow_va + 5))
    print("bigger-grid: opponent-count cap -> %d  (cave @0x%08x, store @0x%06x)" % (OPP_CAP, sec_va, ow_va))

    # --- Full-grid ceiling: zero the ambient-traffic count at its source (FUN_004733f3 store) so
    #     12 class + 4 roster traffic == 16 exactly; no ambient-pool objects ---
    tz = _find_masked(pe.d, TRAFZERO_SIG, "traffic-count store") + TRAFZERO_OFF
    tz_va = pe.off2va(tz)
    tz_rejoin = tz_va + 5                     # the `xor ebx,ebx` right after the displaced store
    _s2 = pe.secs(); _last2 = max(_s2, key=lambda x: x["va"])
    tz_sec_va = pe.image_base + pe._align(_last2["va"] + _last2["vsz"], pe.sec_align)
    tzcave = _trafzero_cave(tz_sec_va, tz_rejoin)
    got_tz = pe.add_section(SEC_TZ, tzcave, 0xE0000040)         # INIT|EXEC|READ|WRITE
    if got_tz != tz_sec_va:
        raise SystemExit("bigger-grid: .gtz VA moved (0x%x != 0x%x)" % (got_tz, tz_sec_va))
    pe.d[tz:tz + 5] = b"\xE9" + struct.pack("<i", tz_sec_va - (tz_va + 5))
    print("bigger-grid: full-grid ambient-traffic -> 0 at source  (cave @0x%08x, store @0x%06x)" % (tz_sec_va, tz_va))

    # append the big uninitialized texture buffer (data | read | write, no file bytes)
    tex_vsize = NEW_CAP + (NEW_CAP >> 2) * TEX_STRIDE
    base = pe.add_uninit_section(SEC, tex_vsize, 0xC0000080)
    new_texmem = base
    new_textures = base + NEW_CAP
    print("bigger-grid: .texbig @0x%08x  (%d MB: %d texmem + %d desc)"
          % (base, tex_vsize >> 20, NEW_CAP >> 20, ((NEW_CAP >> 2) * TEX_STRIDE) >> 20))

    # repoint the renderer's buffer references
    _replace_all(pe.d, OLD_TEXMEM,        new_texmem,        "g_textureMem",   1)
    _replace_all(pe.d, OLD_TEXTURES,      new_textures,      "g_textures",     4)
    _replace_all(pe.d, OLD_TEXTURES + 4,  new_textures + 4,  "g_textures+4",   2)
    _replace_all(pe.d, OLD_TEXTURES + 8,  new_textures + 8,  "g_textures+8",   1)
    _replace_all(pe.d, OLD_TEXTURES + 16, new_textures + 16, "g_textures+0x10", 2)
    # shutdown loop end: one past the last descriptor (id field)
    _replace_all(pe.d, OLD_TEXTURES + (OLD_CAP >> 2) * TEX_STRIDE + 16,
                 new_textures + (NEW_CAP >> 2) * TEX_STRIDE + 16, "g_textures end", 2)
    # context-recreate loop end: `cmp ebx, end`. Matched with its opcode because an unrelated
    # variable sits at the same address.
    old_end = OLD_TEXTURES + (OLD_CAP >> 2) * TEX_STRIDE
    rc = _find1(pe.d, b"\x81\xFB" + struct.pack("<I", old_end), "context-recreate loop end")
    struct.pack_into("<I", pe.d, rc + 2, new_textures + (NEW_CAP >> 2) * TEX_STRIDE)

    # raise the texture cap (grTexMaxAddress / FUN_00406190)
    cap = _find1(pe.d, CAP_SIG, "texture cap") + CAP_IMM_OFF
    struct.pack_into("<I", pe.d, cap, NEW_CAP)
    print("bigger-grid: texture cap 0x%06x -> 0x%08x" % (OLD_CAP, NEW_CAP))

    # class A/B/C fill -> class-pure cars (wrap fill index into the class range)
    cf = _find1(pe.d, CLASSFILL_OLD, "class fill clamp")
    pe.d[cf:cf + len(CLASSFILL_OLD)] = CLASSFILL_NEW
    print("bigger-grid: class A/B/C fill -> class cars (and esi,7)")

    # post-race car snapshot: room for every roster car
    sn = _find1(pe.d, SNAP_SIG, "post-race snapshot alloc") + SNAP_OFF
    struct.pack_into("<I", pe.d, sn, OPP_CAP * CAR_SIZE)
    print("bigger-grid: post-race snapshot 12 -> %d cars (0x%x bytes)" % (OPP_CAP, OPP_CAP * CAR_SIZE))

    # raise the full-grid count
    c = _find_masked(pe.d, COUNT_SIG, "full-grid count") + COUNT_IDX
    if pe.d[c] != COUNT_OLD:
        raise SystemExit("bigger-grid: count byte 0x%02x (want 0x%02x)" % (pe.d[c], COUNT_OLD))
    pe.d[c] = COUNT_NEW
    print("bigger-grid: full-grid count 8 -> %d (you + %d opponents)" % (GRID_TOTAL, GRID_TOTAL - 1))

    bak = exe.with_suffix(exe.suffix + BAK)
    if not bak.exists():
        bak.write_bytes(raw)
    exe.write_bytes(bytes(pe.d))
    print("bigger-grid: patched %s" % exe.name)


def revert(exe):
    bak = exe.with_suffix(exe.suffix + BAK)
    if bak.exists():
        shutil.move(str(bak), str(exe)); print("bigger-grid: reverted from .biggridbak")
    else:
        print("bigger-grid: no .biggridbak")


def status(exe):
    print("bigger-grid: %s" % ("PATCHED" if _is_patched(bytearray(exe.read_bytes())) else "not patched"))


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    exe = DEF_EXE
    if "--exe" in sys.argv:
        exe = Path(sys.argv[sys.argv.index("--exe") + 1])
    if not exe.exists():
        raise SystemExit("exe not found: %s" % exe)
    {"apply": apply, "revert": revert, "status": status}.get(
        args[0] if args else "apply", lambda e: print("usage: apply|revert|status [--exe P]"))(exe)


if __name__ == "__main__":
    main()
