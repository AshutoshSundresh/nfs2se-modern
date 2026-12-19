#!/usr/bin/env python3
"""Wire the Vector M12 into the main-menu Showcase (car showroom) of nfs2se-modern.exe.

The Showcase browses cars by a LINEAR index (0..count-1), independent of carType. Four parallel
POINTER tables (all 12-entry, contiguous in .text at retail_VA + 0x5377) feed it, each read by a
copy-to-stack accessor, plus an init that builds the list and sets the car count:

  modern VA   retail        what
  0x416D07    off_411990    history-screen QFS names (hism12 ...)   accessor copies 12, indexes by car
  0x416D37    off_4119C0    car-info QFS names (back + gnrl/mech/perf stat panels)
  0x416D67    off_4119F0    slideshow QFS names (SLD<car>)
  0x416E27    off_411AB0    "av" names -> the showcase LIST source + the Video-button "%s.dct" clip
  init sub_412670 @0x4179b8: copies off_411AB0 into the stack list, count 0Ch -> word[0x10e8e4a]

This patch adds the M12 as showcase car #12:
  * Appends a small RWX PE section holding 13-entry copies of those 4 tables (entries 0..11 cloned
    from the stock tables, entry 12 = the M12), four new name strings ("m12"/"sldm12"/"hism12"/"m12av"),
    and a tiny trampoline cave.
  * Repoints the 4 accessors + the init at the new tables, bumps every copy count 0Ch->0Dh and the
    affected stack reservations 0x30->0x40, and bumps the init car-count 0Ch->0Dh so index 12 is live.
  * av[12] -> "m12av" so the Video button plays the M12's own intro, M12AV.DCT. The clip name is read
    from the global 13-entry table (not the clobbered stack copy; see the nav[] note further down).
  * The STAT-NUMBER accessor (sub_412E60 @0x41819a, three 12-entry stat-base tables) is NOT extended
    (its stack stride would have to move and every downstream block read repatched). Instead its entry
    is trampolined to CLAMP the car index to <=11, so the M12 keeps the stock Isdera's stat panels and
    layout; a getText shim then swaps in the real M12 value strings while the stat flag is set.

VAs are pattern-located (the rebuild does NOT preserve retail label VAs; data sits at +0x5377 but code
does not). Whole-exe backup .showbak for revert. Run post-build, after mods/roster. Idempotent.

    python mods/showcase/patch_showcase.py [apply|revert|status] [--exe <path>]
"""
from __future__ import annotations
import struct, sys, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DEF_EXE = ROOT / "Need For Speed II SE" / "nfs2se-modern.exe"
BAK = ".showbak"

# ---- modern table VAs (data delta +0x5377, verified) ----
T_HIST, T_INFO, T_SLIDE, T_AV = 0x416D07, 0x416D37, 0x416D67, 0x416E27
STAT_ENTRY_VA = 0x41819A          # sub_412E60 entry (stat-number accessor) -> clamp hook
SEC_NAME = b".m12sc\0\0"

# accessor signatures: sub esp,30h ; mov ecx,0Ch ; mov edi,esp ; mov esi,<tableVA>
def _acc_sig(tbl): return bytes.fromhex("83ec30b90c00000089e7be") + struct.pack("<I", tbl)
# init signatures
INIT_AV_ESI   = bytes.fromhex("be") + struct.pack("<I", T_AV)                 # mov esi, off_411AB0
INIT_COPY_CNT = bytes.fromhex("b90c00000089 9c247001 0000".replace(" ", ""))   # mov ecx,0Ch; mov [esp+170h],ebx
INIT_CAR_CNT  = bytes.fromhex("b90c000000668b3581db4a00")                       # mov ecx,0Ch; mov si,[0x4adb81]


# ---------------- PE helpers ----------------
class PE:
    def __init__(self, data: bytes):
        self.d = bytearray(data)
        self.e_lfanew = struct.unpack_from("<I", self.d, 0x3C)[0]
        assert self.d[self.e_lfanew:self.e_lfanew+4] == b"PE\0\0", "not a PE"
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
            name = self.d[o:o+8]
            vsz, va, rsz, rptr = struct.unpack_from("<IIII", self.d, o + 8)
            out.append({"o": o, "name": name, "vsz": vsz, "va": va, "rsz": rsz, "rptr": rptr})
        return out

    def va2off(self, va):
        rva = va - self.image_base
        for s in self.sections():
            if s["rptr"] and s["va"] <= rva < s["va"] + max(s["vsz"], s["rsz"]):
                return rva - s["va"] + s["rptr"]
        raise ValueError("VA 0x%x (rva 0x%x) not mapped to raw" % (va, rva))

    def read_va(self, va, n):
        o = self.va2off(va); return bytes(self.d[o:o+n])

    def patch_va(self, va, new: bytes):
        o = self.va2off(va); self.d[o:o+len(new)] = new

    def _align(self, v, a): return (v + a - 1) // a * a

    def add_section(self, name8: bytes, payload: bytes, chars: int):
        secs = self.sections()
        last = max(secs, key=lambda s: s["va"])
        new_va = self._align(last["va"] + last["vsz"], self.sec_align)
        raw_end = max(s["rptr"] + s["rsz"] for s in secs)
        new_rptr = self._align(raw_end, self.file_align)
        vsz = len(payload)
        rsz = self._align(vsz, self.file_align)
        # room for a new 40-byte section header before the first raw section?
        first_raw = min(s["rptr"] for s in secs if s["rptr"] > 0)
        if self.sec_tbl + (self.nsec + 1) * 40 > first_raw:
            raise SystemExit("no room in PE header for a new section entry")
        o = self.sec_tbl + self.nsec * 40
        struct.pack_into("<8sIIII", self.d, o, name8, vsz, new_va, rsz, new_rptr)
        struct.pack_into("<IIII", self.d, o + 24, 0, 0, 0, chars)  # reloc/linenum ptrs=0
        struct.pack_into("<H", self.d, self.coff + 2, self.nsec + 1)              # NumberOfSections
        struct.pack_into("<I", self.d, self.opt + 56,
                         self._align(new_va + vsz, self.sec_align))               # SizeOfImage
        # extend file with padded section data
        if len(self.d) < new_rptr:
            self.d += b"\0" * (new_rptr - len(self.d))
        self.d[new_rptr:new_rptr] = b""  # noop; append below
        self.d += payload + b"\0" * (rsz - vsz)
        self.nsec += 1
        return new_va


def _find(d: bytes, sig: bytes, what: str) -> int:
    i = d.find(sig)
    if i < 0 or d.find(sig, i + 1) >= 0:
        raise SystemExit("signature for %s %s (%d matches)" % (what, "not found" if i < 0 else "not unique", d.count(sig)))
    return i


def apply(exe: Path):
    raw = exe.read_bytes()
    pe = PE(raw)
    d = pe.d

    # already patched?
    if any(pe.sections()[i]["name"].startswith(b".m12sc") for i in range(pe.nsec)):
        print("showcase: already patched"); return

    # read the 4 stock 12-entry pointer tables
    def tbl12(va): return list(struct.unpack("<12I", pe.read_va(va, 48)))
    hist, info, slide, av = tbl12(T_HIST), tbl12(T_INFO), tbl12(T_SLIDE), tbl12(T_AV)

    # ---- build the new section payload; fill table entry[12] once string VAs are known ----
    # layout: [hist13][info13][slide13][av13][name strings][clamp/remap/ungray/entry caves][history strings+caves][stat strings+caves]
    body = bytearray()
    off_hist = 0;            body += b"\0" * 52
    off_info = len(body);    body += b"\0" * 52
    off_slide = len(body);   body += b"\0" * 52
    off_av = len(body);      body += b"\0" * 52
    off_s_m12 = len(body);   body += b"m12\0"
    off_s_sld = len(body);   body += b"sldm12\0"
    off_s_his = len(body);   body += b"hism12\0"
    off_s_av  = len(body);   body += b"m12av\0"
    while len(body) % 4:     body += b"\0"
    off_clamp = len(body)
    body += bytearray(56)    # reserve clamp cave (+ M12 stat-flag set)
    off_remap = len(body)
    body += bytearray(48)    # reserve showcase-exit carType remap cave (issue: select picks Bomber)
    off_ungray = len(body)
    body += bytearray(40)    # reserve showcase-button un-gray cave (issue: button grayed on M12)
    off_entry = len(body)
    body += bytearray(32)    # reserve showcase-entry carType 15->12 cave
    # ---- history: Vector M12 caption + timeline strings, ptr table, flag, caves ----
    off_cap1 = len(body);  body += b"W8 Twin Turbo\0"       # big label (200,236)
    off_cap2 = len(body);  body += b"W2\0"                  # top-right label (350,41)
    off_cap3 = len(body);  body += b"M12 ASR\0"             # bottom-right label (350,236)
    off_tl = []
    for s in [b"1971: Company founded", b"1978: W2 prototype", b"1989: W8 Twin Turbo",
              b"1992: Avtech WX-3", b"1995: M12 unveiled", b"1996: M12 production"]:
        off_tl.append(len(body)); body += s + b"\0"
    while len(body) % 4:     body += b"\0"
    off_tlptr = len(body);   body += bytearray(24)          # 6 dword string ptrs (filled below)
    off_flag  = len(body);   body += b"\0"                  # "M12 history on screen" flag
    while len(body) % 4:     body += b"\0"
    off_cave_hist = len(body); body += bytearray(160)       # reserve caption cave
    off_shim  = len(body);   body += bytearray(48)          # reserve timeline getText shim
    off_graph = len(body);   body += bytearray(40)          # reserve picker graph-gray cave
    # ---- stats: real Vector M12 stat VALUE strings (19), ptr table, flag, shim ----
    #   order mirrors the stock Isdera value ids the M12 is clamped to: GENERAL 442..448 (price,
    #   status, weight, weight dist, length, width, height); PERF 611..615 (top speed, 0-60, 0-100,
    #   trans type, gearbox); MECH 534..540 (engine, displacement, hp, torque, max rpm, brakes, tires)
    off_sv = []
    for s in [b"$184,000", b"production", b"3580 lbs", b"42% / 58%", b"172.2 in.", b"76.0 in.", b"42.5 in.",
              b"189 mph", b"4.8 sec", b"n/a", b"manual", b"5 speed",
              b"48 valve, V-12", b"5707 cc", b"492 bhp @ 7000 rpm", b"425 lb-ft @ 5200 rpm", b"7000 rpm",
              b"13.0 in. / 13.0 in", b"245/40ZR17 / 335/35ZR17"]:
        off_sv.append(len(body)); body += s + b"\0"
    while len(body) % 4:      body += b"\0"
    off_svptr = len(body);    body += bytearray(19 * 4)     # 19 dword value-string ptrs (filled below)
    off_statflag = len(body); body += b"\0"                 # "M12 More Stats on screen" flag
    while len(body) % 4:      body += b"\0"
    off_stat_shim = len(body); body += bytearray(112)       # reserve stat-value getText shim

    SEC_VA = None  # set after we know the section VA (two-pass)

    # We need the section's ABSOLUTE VA to bake absolute pointers; add_section returns its RVA, but
    # the payload must be final first. Pre-compute the RVA (same formula), build the payload, add.
    secs = pe.sections(); last = max(secs, key=lambda s: s["va"])
    SEC_RVA = pe._align(last["va"] + last["vsz"], pe.sec_align)
    SEC_VA = pe.image_base + SEC_RVA          # absolute base of the new section

    s_m12, s_sld, s_his = SEC_VA + off_s_m12, SEC_VA + off_s_sld, SEC_VA + off_s_his
    s_av = SEC_VA + off_s_av
    cap1_va, cap2_va, cap3_va = SEC_VA + off_cap1, SEC_VA + off_cap2, SEC_VA + off_cap3
    tlptr_va, flag_va = SEC_VA + off_tlptr, SEC_VA + off_flag
    cave_hist_va, shim_va = SEC_VA + off_cave_hist, SEC_VA + off_shim
    graph_cave_va = SEC_VA + off_graph
    svptr_va, statflag_va, stat_shim_va = SEC_VA + off_svptr, SEC_VA + off_statflag, SEC_VA + off_stat_shim
    struct.pack_into("<6I", body, off_tlptr, *[SEC_VA + o for o in off_tl])
    struct.pack_into("<19I", body, off_svptr, *[SEC_VA + o for o in off_sv])
    def put_tbl(off, entries12, e12):
        struct.pack_into("<13I", body, off, *entries12, e12)
    put_tbl(off_hist,  hist,  s_his)
    put_tbl(off_info,  info,  s_m12)
    put_tbl(off_slide, slide, s_sld)
    put_tbl(off_av,    av,    s_av)           # av[12] -> "m12av" so the Video button plays M12AV.DCT

    # clamp cave: replicate sub_412E60 prologue (push ebx/ecx/esi/edi; sub esp,0x90), clamp edx<=11, jmp back
    clamp_va = SEC_VA + off_clamp
    ret_va = STAT_ENTRY_VA + 10               # after push x4 (4) + sub esp,0x90 (6)
    # replicate the prologue, raise the M12 stat flag when the input carType (edx) is >=12 (the M12,
    # remapped to 12 inside the showcase), then clamp edx<=11 so the panels/layout stay the stock
    # Isdera's; the stat-value getText shim swaps in the real M12 strings while the flag is set.
    cave = bytearray(b"\x53\x51\x56\x57" + b"\x81\xEC\x90\x00\x00\x00")   # push ebx/ecx/esi/edi; sub esp,0x90
    cave += b"\xC6\x05" + struct.pack("<I", statflag_va) + b"\x00"        # mov byte[statflag],0
    cave += b"\x83\xFA\x0C"                                               # cmp edx,0x0C
    cave += b"\x72\x07"                                                   # jb +7 (leave flag 0)
    cave += b"\xC6\x05" + struct.pack("<I", statflag_va) + b"\x01"        # mov byte[statflag],1
    cave += b"\x83\xFA\x0B" + b"\x76\x05" + b"\xBA\x0B\x00\x00\x00"       # cmp edx,0x0B; jbe +5; mov edx,0x0B
    cave += b"\xE9" + struct.pack("<i", ret_va - (clamp_va + len(cave) + 5))
    if len(cave) > 56: raise SystemExit("clamp cave overflow %d" % len(cave))
    body[off_clamp:off_clamp + len(cave)] = cave

    # showcase-exit carType remap cave. The showcase keeps carType = browse-index while browsing so
    #   its sub-screens (slideshow/stats/video) resolve their per-car data -- the M12 at browse-index
    #   12 therefore carries carType 12 INTERNALLY (same as the stock-working behaviour; forcing
    #   carType 15 inside the showcase made the slideshow's per-carType resource lookup read slot 15
    #   -> null table -> crash in FUN_00480BF3). The ONLY place carType must become the real 15 is
    #   when the browser screen (descriptor 0x4acb2b) pops back to the picker. The menu dispatcher
    #   FUN_00414a0c pops at 0x414cdd with EBX = the screen being left; this cave, hooked there,
    #   remaps carType 12 -> 15 only on the showcase-browser pop, then runs the original two
    #   instructions (mov eax,[esp+0x26]; sar eax,0x10) and returns.
    remap_va = SEC_VA + off_remap
    POP_VA = 0x414cdd
    POP_BACK = POP_VA + 7                        # after the 7 replaced bytes (mov eax,[esp+0x26]; sar eax,0x10)
    rcave = bytearray(
        b"\x81\xFB\x2B\xCB\x4A\x00" +             # cmp ebx, 0x4acb2b   (showcase browser descriptor)
        b"\x75\x10" +                            # jne skip
        b"\x80\x3D\x9F\x4A\x11\x01\x0C" +        # cmp byte [0x1114a9f], 0x0C
        b"\x75\x07" +                            # jne skip
        b"\xC6\x05\x9F\x4A\x11\x01\x0F" +        # mov byte [0x1114a9f], 0x0F
        b"\x8B\x44\x24\x26" +                    # skip: mov eax,[esp+0x26]  (replicated)
        b"\xC1\xF8\x10")                         #       sar eax,0x10        (replicated)
    rcave += b"\xe9" + struct.pack("<i", POP_BACK - (remap_va + len(rcave) + 5))
    body[off_remap:off_remap + len(rcave)] = rcave

    # un-gray cave. The launcher screen (0x4acd03) disables the Showcase menu items for carType>11
    #   (`cmp byte[0x1114a9f],0Bh ; jbe 0x411cfa` @0x4119c8, else `or byte[0x4acc6b],1; or
    #   byte[0x4acc93],1`). That correctly grays the bonus cars 12/13/14 (no showcase) AND the M12
    #   (15). This cave re-enables ONLY carType 15: jump to the enabled path for carType<=11 OR ==15,
    #   else fall through to the disable at 0x4119d5.
    ungray_va = SEC_VA + off_ungray
    UNGRAY_SKIP = 0x411cfa                       # the stock "not disabled, continue" target (jbe dest)
    UNGRAY_DISABLE = 0x4119d5                    # stock fall-through: or byte[0x4acc6b],1; or byte[0x4acc93],1
    # The picker's car-dependent gray touches exactly TWO menu-item flags, confirmed LIVE (Frida force):
    #   0x4acc6b = GRAPH button ; 0x4acc93 = SHOWCASE button. Graying = OR bit0; the stock gate (0x4119d5)
    # ORs both for carType>0x0B. For carType<=11 enable both (stock jbe-skip). For 12/13/14 disable both
    # (stock). For the M12 (15): gray ONLY the Graph (0x4acc6b) -- its per-car bars are an unmapped
    # subsystem (meaningless for the M12) -- then take the skip so the Showcase (0x4acc93) stays enabled.
    ucave = bytearray()
    ucave += b"\x80\x3d\x9f\x4a\x11\x01\x0b"     # cmp byte[0x1114a9f], 0x0B
    ucave += b"\x0f\x86" + struct.pack("<i", UNGRAY_SKIP - (ungray_va + len(ucave) + 6))  # jbe skip (<=11)
    ucave += b"\x80\x3d\x9f\x4a\x11\x01\x0f"     # cmp byte[0x1114a9f], 0x0F
    ucave += b"\x0f\x85" + struct.pack("<i", UNGRAY_DISABLE - (ungray_va + len(ucave) + 6))  # jne disable (12/13/14)
    ucave += b"\x80\x0d\x6b\xcc\x4a\x00\x01"     # M12: or byte[0x4acc6b],1  (gray the Graph button only)
    ucave += b"\xe9" + struct.pack("<i", UNGRAY_SKIP - (ungray_va + len(ucave) + 5))  # skip (Showcase stays enabled)
    body[off_ungray:off_ungray + len(ucave)] = ucave

    # entry cave. Entering the showcase on a car sets browse-index = carType (0x417a34:
    #   `xor eax,eax; mov al,[0x1114a9f]; mov [esp+0x168],eax`). For the M12 (carType 15) that is OOB
    #   of the 13-entry tables. This cave maps 15 -> 12 for BOTH the browse-index AND carType itself
    #   (carType must equal the browse-index inside the showcase; the exit-pop cave restores 15).
    entry_va = SEC_VA + off_entry
    ENTRY_BACK = 0x417a3b                         # the original `mov [esp+0x168],eax`
    ecave = bytearray()
    ecave += b"\x31\xc0"                          # xor eax,eax
    ecave += b"\xa0\x9f\x4a\x11\x01"              # mov al,[0x1114a9f]
    ecave += b"\x3c\x0f\x75\x09"                  # cmp al,0Fh ; jne +9 (skip both movs)
    ecave += b"\xb0\x0c"                          # mov al,0x0C
    ecave += b"\xc6\x05\x9f\x4a\x11\x01\x0c"      # mov byte[0x1114a9f],0x0C
    ecave += b"\xe9" + struct.pack("<i", ENTRY_BACK - (entry_va + len(ecave) + 5))  # jmp back
    body[off_entry:off_entry + len(ecave)] = ecave

    # history caption cave. The history screen draws 3 model-name captions from 4 carType-indexed
    #   word tables copied to the stack (A/B/C/D, exactly 12 entries -> index 12 (the M12) reads OOB
    #   = random credits text) and a timeline from table E (copied 15 entries, so
    #   E[12] is in range but zero -> no timeline). The caption draw block starts at 0x41709e with
    #   `push 2 ; mov ebx,0xC8`; we detour it here. For a stock car (index < 12) replicate those two
    #   ops and rejoin at 0x4170a5. For the M12 draw the three Vector labels from direct .m12sc
    #   string pointers (eax = char*, skipping getText; draw @0x40ac42 is callee-clean so the two
    #   pushes balance), raise the "M12 history" flag so the timeline shim substitutes Vector lines,
    #   force the index to 12 and rejoin the stock timeline at 0x41710e (E[12] = McLaren records
    #   814..819 for identical layout). ecx/ebx/edx mirror the stock caption draw register setup.
    DRAW, TL_START, CAP_REJOIN = 0x40ac42, 0x41710e, 0x4170a5
    ch = bytearray()
    ch += b"\x83\xfe\x0c"                                       # cmp esi,0x0C
    ch += b"\x0f\x82\x00\x00\x00\x00"; jb_fix = len(ch) - 4     # jb stock_tail (patched)
    ch += b"\xc6\x05" + struct.pack("<I", flag_va) + b"\x01"    # mov byte[flag],1
    ch += b"\xbe\x0c\x00\x00\x00"                               # mov esi,0x0C (force index 12)
    for ebx_x, edx_y, cap_va in [(0xc8, 0xec, cap1_va), (0x15e, 0x29, cap2_va), (0x15e, 0xec, cap3_va)]:
        ch += b"\xb9\x12\x00\x00\x00"                           # mov ecx,0x12
        ch += b"\xbb" + struct.pack("<I", ebx_x)                # mov ebx,x
        ch += b"\xba" + struct.pack("<I", edx_y)                # mov edx,y
        ch += b"\xb8" + struct.pack("<I", cap_va)               # mov eax,cap_va  (char*)
        ch += b"\x6a\x02\x6a\x03"                               # push 2 ; push 3
        ch += b"\xe8" + struct.pack("<i", DRAW - (cave_hist_va + len(ch) + 5))        # call draw
    ch += b"\xe9" + struct.pack("<i", TL_START - (cave_hist_va + len(ch) + 5))        # jmp timeline
    stock_tail = len(ch)
    ch += b"\xc6\x05" + struct.pack("<I", flag_va) + b"\x00"    # mov byte[flag],0
    ch += b"\x6a\x02"                                           # push 2
    ch += b"\xbb\xc8\x00\x00\x00"                               # mov ebx,0xC8
    ch += b"\xe9" + struct.pack("<i", CAP_REJOIN - (cave_hist_va + len(ch) + 5))      # jmp 0x4170a5
    struct.pack_into("<i", ch, jb_fix, stock_tail - (jb_fix + 4))
    if len(ch) > 160: raise SystemExit("cave_hist overflow %d" % len(ch))
    body[off_cave_hist:off_cave_hist + len(ch)] = ch

    # timeline getText shim (the timeline's lone getText call @0x417165 is repointed here). When the
    #   M12-history flag is set and the id is in McLaren's timeline range 814..819, return the matching
    #   Vector line pointer; otherwise tail-call the real getText (0x4202d9) with the id intact. The
    #   per-record coordinate accessors (0x420243/25e/29c/2bb) still read McLaren's records 814..819,
    #   so the Vector lines inherit McLaren's positions/colour. Only the string differs.
    GETTEXT = 0x4202d9
    sh = bytearray()
    sh += b"\x80\x3d" + struct.pack("<I", flag_va) + b"\x00"    # cmp byte[flag],0
    sh += b"\x74\x00"; je_fix = len(sh) - 1                     # je real
    sh += b"\x89\xc2"                                           # mov edx,eax
    sh += b"\x81\xea\x2e\x03\x00\x00"                           # sub edx,814
    sh += b"\x83\xfa\x06"                                       # cmp edx,6
    sh += b"\x73\x00"; jae_fix = len(sh) - 1                    # jae real
    sh += b"\x8b\x04\x95" + struct.pack("<I", tlptr_va)         # mov eax,[edx*4+tlptr]
    sh += b"\xc3"                                               # ret
    real = len(sh)
    sh += b"\xe9" + struct.pack("<i", GETTEXT - (shim_va + len(sh) + 5))  # jmp getText (tail-call)
    sh[je_fix] = real - (je_fix + 1)
    sh[jae_fix] = real - (jae_fix + 1)
    if len(sh) > 48: raise SystemExit("shim overflow %d" % len(sh))
    body[off_shim:off_shim + len(sh)] = sh

    # picker graph-gray cave. FUN_00411cfa (the picker's outer loop) recomputes the two menu-item
    #   flags at the TOP of every iteration, BEFORE the buttons are drawn: for the picker screen the
    #   else-branch clears both (enables Graph+Showcase). The old bottom-gate OR ran AFTER the draw
    #   and was wiped by this top clear next frame -- so the Graph never stayed gray. Patch the top
    #   clear of the Graph flag (0x411d36: mov ah,[0x4acc6b]; and ah,0xfe) so that for the M12
    #   (carType 15) the bit is re-set after clearing; the stock tail (mov [0x4acc6b],ah) then stores
    #   the gray state for the frame. Showcase (0x4acc93) is untouched, so it stays enabled.
    GRAPH_REJOIN = 0x411d3f                                     # mov dl,[0x1114bac] (stock tail)
    gc = bytearray()
    gc += b"\x8a\x25\x6b\xcc\x4a\x00"                           # mov ah,[0x4acc6b]
    gc += b"\x80\xe4\xfe"                                       # and ah,0xfe        (stock clear)
    gc += b"\x80\x3d\x9f\x4a\x11\x01\x0f"                       # cmp byte[0x1114a9f],0x0F
    gc += b"\x75\x03"                                           # jne +3 (skip the OR)
    gc += b"\x80\xcc\x01"                                       # or ah,1            (M12: keep gray)
    gc += b"\xe9" + struct.pack("<i", GRAPH_REJOIN - (graph_cave_va + len(gc) + 5))
    if len(gc) > 40: raise SystemExit("graph_cave overflow %d" % len(gc))
    body[off_graph:off_graph + len(gc)] = gc

    # stat-value getText shim (the two generic stat-draw getText call sites 0x414f5b / 0x40ad1a are
    #   repointed here). When the M12 stat flag is set and the id is one of the Isdera value ids the
    #   M12 is clamped to -- GENERAL 442..448, PERF 611..615, MECH 534..540 -- return the matching
    #   Vector M12 value string; otherwise tail-call the real getText with the id intact. The stat
    #   widgets keep Isdera's coordinates/labels; only the 19 value strings change. CRITICAL: getText
    #   preserves edx for its callers (push/pop), and these two sites are the GENERIC menu-text
    #   drawers that use edx as a draw coordinate -- so the shim MUST preserve edx on every path, or
    #   every text drawn while the flag is set gets shifted (it stays set after leaving the M12). We
    #   push edx on entry and pop it before each exit; only eax (the result) and flags change.
    STATGET = 0x4202d9
    ss = bytearray()
    ss += b"\x52"                                                 # push edx
    ss += b"\x80\x3d" + struct.pack("<I", statflag_va) + b"\x00"   # cmp byte[statflag],0
    ss += b"\x0f\x84\x00\x00\x00\x00"; je_fix = len(ss) - 4        # je real
    for base, cnt, fixname in [(442, 7, "gen"), (611, 5, "perf"), (534, 7, "mech")]:
        ss += b"\x89\xc2"                                          # mov edx,eax
        ss += b"\x81\xea" + struct.pack("<I", base)               # sub edx,base
        ss += b"\x83\xfa" + bytes([cnt])                          # cmp edx,cnt
        ss += b"\x0f\x82\x00\x00\x00\x00"                         # jb <panel>
        if fixname == "gen":  gen_fix = len(ss) - 4
        elif fixname == "perf": perf_fix = len(ss) - 4
        else: mech_fix = len(ss) - 4
    real = len(ss)
    ss += b"\x5a"                                                 # pop edx  (restore for getText's caller)
    ss += b"\xe9" + struct.pack("<i", STATGET - (stat_shim_va + len(ss) + 5))   # jmp getText
    gen = len(ss)
    ss += b"\x8b\x04\x95" + struct.pack("<I", svptr_va) + b"\x5a\xc3"           # mov eax,[edx*4+svptr]; pop edx; ret
    perf = len(ss)
    ss += b"\x83\xc2\x07\x8b\x04\x95" + struct.pack("<I", svptr_va) + b"\x5a\xc3"  # add edx,7; mov eax; pop edx; ret
    mech = len(ss)
    ss += b"\x83\xc2\x0c\x8b\x04\x95" + struct.pack("<I", svptr_va) + b"\x5a\xc3"  # add edx,12; mov eax; pop edx; ret
    struct.pack_into("<i", ss, je_fix,   real - (je_fix + 4))
    struct.pack_into("<i", ss, gen_fix,  gen - (gen_fix + 4))
    struct.pack_into("<i", ss, perf_fix, perf - (perf_fix + 4))
    struct.pack_into("<i", ss, mech_fix, mech - (mech_fix + 4))
    if len(ss) > 112: raise SystemExit("stat_shim overflow %d" % len(ss))
    body[off_stat_shim:off_stat_shim + len(ss)] = ss

    # append the section (payload now final)
    got_rva = pe.add_section(SEC_NAME, bytes(body), 0xE0000040)  # INIT_DATA|EXEC|READ|WRITE
    assert pe.image_base + got_rva == SEC_VA, "section VA moved (0x%x != 0x%x)" % (pe.image_base + got_rva, SEC_VA)

    nhist, ninfo, nslide, nav = SEC_VA + off_hist, SEC_VA + off_info, SEC_VA + off_slide, SEC_VA + off_av

    # ---- repoint + rebound the 3 copy accessors (history/info/slideshow) ----
    # Anchor on the unique esi-load `be <tableVA>` (code is the only thing that loads a 0x416Dxx
    # constant into a register; the data tables hold string pointers, not these VAs). From it:
    #   count byte (0Ch) is at esi-6 (preceded by `b9 0c 00 00 00` `89 e7`), esi imm32 at esi+1.
    #   `sub esp,30h` (83 ec 30) is the nearest match in the 10 bytes before the count.
    #   `add esp,30h` (83 c4 30) is the nearest match in the 28 bytes after the esi load.
    # Locate all three esi-loads first so each accessor's extent is bounded by the next one in
    # memory. The slideshow accessor has TWO return paths (a `test ebx,ebx; jnz <tail>` where the
    # tail sprintfs the slideshow name and has its OWN `add esp`), so EVERY `add esp,30h` inside an
    # accessor's extent must move to 40h to match its enlarged `sub esp` -- missing the tail one
    # unbalances the stack on the ebx!=0 path and corrupts the return (observed: wild jump to 0x55).
    sites = []
    for tbl, newtbl, nm in [(T_HIST, nhist, "history"), (T_INFO, ninfo, "info"), (T_SLIDE, nslide, "slideshow")]:
        fo = _find(bytes(pe.d), b"\xBE" + struct.pack("<I", tbl), "accessor esi " + nm)
        sites.append([fo, tbl, newtbl, nm])
    sites.sort()                                             # memory order
    for i, (fo, tbl, newtbl, nm) in enumerate(sites):
        end = sites[i + 1][0] if i + 1 < len(sites) else fo + 0x60   # next accessor, or +0x60
        if pe.d[fo - 6] != 0x0C:
            raise SystemExit("%s accessor: expected mov ecx,0Ch at esi-6, got 0x%02x" % (nm, pe.d[fo - 6]))
        pe.d[fo - 6] = 0x0D                                  # mov ecx,0Ch -> 0Dh (copy 13)
        struct.pack_into("<I", pe.d, fo + 1, newtbl)         # mov esi,<newtbl>
        ks = bytes(pe.d).rfind(b"\x83\xEC\x30", fo - 16, fo)       # sub esp,30h -> 40h
        if ks < 0: raise SystemExit("sub esp,30h not found for %s accessor" % nm)
        pe.d[ks + 2] = 0x40
        pos, n_add = fo + 5, 0                               # patch EVERY add esp,30h before `end`
        while True:
            ka = bytes(pe.d).find(b"\x83\xC4\x30", pos, end)
            if ka < 0:
                break
            pe.d[ka + 2] = 0x40; pos = ka + 3; n_add += 1
        if n_add == 0:
            raise SystemExit("no add esp,30h found for %s accessor" % nm)

    # ---- init sub_412670: copy count, av-esi, car count ----
    text = bytes(pe.d)
    fo = _find(text, INIT_COPY_CNT, "init copy-count"); pe.d[fo + 1] = 0x0D
    fo = _find(text, INIT_CAR_CNT,  "init car-count");  pe.d[fo + 1] = 0x0D
    fo = _find(text, INIT_AV_ESI,   "init av-esi");     struct.pack_into("<I", pe.d, fo + 1, nav)

    # ---- stat accessor clamp hook (5-byte jmp at sub_412E60 entry) ----
    hook_fo = pe.va2off(STAT_ENTRY_VA)
    jmp = b"\xE9" + struct.pack("<i", clamp_va - (STAT_ENTRY_VA + 5))
    pe.d[hook_fo:hook_fo + 5] = jmp

    # ---- permanent Video fix: movie-name accessor reads the relocated av table DIRECTLY ----
    # The init copies the av table onto the stack at [esp+0xFC], but slot 12 ([esp+0x12C]) is
    # reused by an overlapping local in that frame, so the copied M12 pointer is clobbered (observed
    # live: [esp+0x12C]=0x303231 garbage -> "%s.dct" built from garbage -> crash / MOVIE NOT FOUND).
    # Bypass the stack copy: read nav[index] from the global 13-entry table (entry 12 = "m12av").
    #   0x418053: 8b b4 84 fc 00 00 00  mov esi,[esp+eax*4+0xFC]  (7 bytes)
    #        ->   8b 34 85 <nav>        mov esi,[eax*4+nav]       (same 7 bytes; eax = showcase index)
    ACC_VA = 0x418053
    acc_fo = pe.va2off(ACC_VA)
    if bytes(pe.d[acc_fo:acc_fo + 7]) != bytes.fromhex("8bb484fc000000"):
        raise SystemExit("movie-name accessor site mismatch at 0x%x" % ACC_VA)
    pe.d[acc_fo:acc_fo + 7] = b"\x8b\x34\x85" + struct.pack("<I", nav)

    # ---- issue: selecting the M12 picks Bomber -- remap carType 12->15 on the showcase-browser pop ----
    # Detour the dispatcher pop at 0x414cdd (mov eax,[esp+0x26]; sar eax,0x10) to the remap cave.
    POP_VA = 0x414cdd
    pop_fo = pe.va2off(POP_VA)
    if bytes(pe.d[pop_fo:pop_fo + 7]) != bytes.fromhex("8b442426c1f810"):
        raise SystemExit("dispatcher pop site mismatch at 0x%x" % POP_VA)
    pe.d[pop_fo:pop_fo + 7] = b"\xe9" + struct.pack("<i", remap_va - (POP_VA + 5)) + b"\x90" * 2

    # ---- issue: Showcase button grayed on the M12 -- detour the launcher's disable gate ----
    UNGRAY_VA = 0x4119c8                          # cmp byte[0x1114a9f],0Bh ; jbe 0x411cfa  (13 bytes)
    ug_fo = pe.va2off(UNGRAY_VA)
    if bytes(pe.d[ug_fo:ug_fo + 13]) != bytes.fromhex("803d9f4a11010b0f8625030000"):
        raise SystemExit("showcase-button gray gate mismatch at 0x%x" % UNGRAY_VA)
    pe.d[ug_fo:ug_fo + 13] = b"\xe9" + struct.pack("<i", ungray_va - (UNGRAY_VA + 5)) + b"\x90" * 8

    # ---- entering the showcase on the M12: map browse-index/carType 15 -> 12 ----
    ENTRY_VA = 0x417a34                           # xor eax,eax ; mov al,[0x1114a9f]  (7 bytes)
    en_fo = pe.va2off(ENTRY_VA)
    if bytes(pe.d[en_fo:en_fo + 7]) != bytes.fromhex("31c0a09f4a1101"):
        raise SystemExit("showcase-entry carType read mismatch at 0x%x" % ENTRY_VA)
    pe.d[en_fo:en_fo + 7] = b"\xe9" + struct.pack("<i", entry_va - (ENTRY_VA + 5)) + b"\x90" * 2

    # ---- history: E[12] timeline record + caption detour + timeline getText shim repoint ----
    # E[12] lives in the zero padding between the stock timeline table and this function's prologue;
    # it is inside the 15-entry copy range, so writing {814,6} makes the M12 (stack index 12) draw a
    # 6-line timeline reusing McLaren's records 814..819 for layout.
    E12_VA = 0x416f2f
    e12_fo = pe.va2off(E12_VA)
    if bytes(pe.d[e12_fo:e12_fo + 8]) != b"\x00" * 8:
        raise SystemExit("E[12] timeline slot not free at 0x%x: %s" % (E12_VA, bytes(pe.d[e12_fo:e12_fo + 8]).hex()))
    struct.pack_into("<II", pe.d, e12_fo, 814, 6)

    CAP_DETOUR_VA = 0x41709e                      # push 2 ; mov ebx,0xC8  (7 bytes)
    cd_fo = pe.va2off(CAP_DETOUR_VA)
    if bytes(pe.d[cd_fo:cd_fo + 7]) != bytes.fromhex("6a02bbc8000000"):
        raise SystemExit("caption detour site mismatch at 0x%x" % CAP_DETOUR_VA)
    pe.d[cd_fo:cd_fo + 7] = b"\xe9" + struct.pack("<i", cave_hist_va - (CAP_DETOUR_VA + 5)) + b"\x90" * 2

    TLCALL_VA = 0x417165                          # call getText (0x4202d9) in the timeline loop
    tc_fo = pe.va2off(TLCALL_VA)
    if bytes(pe.d[tc_fo:tc_fo + 5]) != bytes.fromhex("e86f910000"):
        raise SystemExit("timeline getText call site mismatch at 0x%x" % TLCALL_VA)
    pe.d[tc_fo:tc_fo + 5] = b"\xe8" + struct.pack("<i", shim_va - (TLCALL_VA + 5))

    # ---- picker Graph re-gray: detour the top-of-loop Graph-flag clear (authoritative, pre-draw) ----
    GRAPH_TOP_VA = 0x411d36                        # mov ah,[0x4acc6b] ; and ah,0xfe  (9 bytes)
    gt_fo = pe.va2off(GRAPH_TOP_VA)
    if bytes(pe.d[gt_fo:gt_fo + 9]) != bytes.fromhex("8a256bcc4a0080e4fe"):
        raise SystemExit("picker graph-clear site mismatch at 0x%x" % GRAPH_TOP_VA)
    pe.d[gt_fo:gt_fo + 9] = b"\xe9" + struct.pack("<i", graph_cave_va - (GRAPH_TOP_VA + 5)) + b"\x90" * 4

    # ---- real M12 stats: repoint the two stat-value getText call sites to the stat shim ----
    for site in (0x414f5b, 0x40ad1a):             # call getText in the stat-row draw helpers
        sfo = pe.va2off(site)
        if pe.d[sfo] != 0xE8:
            raise SystemExit("stat getText call site not a call at 0x%x" % site)
        cur = struct.unpack_from("<i", pe.d, sfo + 1)[0]
        if site + 5 + cur != 0x4202d9:
            raise SystemExit("stat getText call @0x%x targets 0x%x, not getText" % (site, site + 5 + cur))
        struct.pack_into("<i", pe.d, sfo + 1, stat_shim_va - (site + 5))

    # ---- cosmetic: blank the PERFORMANCE panel's stray "class D" filler slots ----
    # sub_412E60's PERF branch has only 5 values + 7 real labels but shares the 8-label / 7-value slot
    # layout of GENERAL/MECH, so it fills the leftover slots with id 0x15a (346 = "class D"), hardcoded,
    # for EVERY car. Two code sites load 346: the label tail 0x4182a4 (mov eax,0x15a -> slot 0x4aca8d)
    # and the PERF value tail 0x418410 (mov edx,0x15a -> slots 0x4acb05 & 0x4acb19, the visible stray).
    # Repoint both to an empty text.eng record (938 = "" in GAME/text.eng and mix/text.eng) -> draws nothing.
    for va, orig in [(0x4182a4, "b85a010000"), (0x418410, "ba5a010000")]:  # mov eax,0x15a ; mov edx,0x15a
        fo = pe.va2off(va)
        if bytes(pe.d[fo:fo + 5]) != bytes.fromhex(orig):
            raise SystemExit("PERF class-D filler site mismatch at 0x%x (got %s)" % (va, bytes(pe.d[fo:fo + 5]).hex()))
        struct.pack_into("<I", pe.d, fo + 1, 938)   # -> empty record

    bak = exe.with_suffix(exe.suffix + BAK)
    if not bak.exists(): bak.write_bytes(raw)
    exe.write_bytes(bytes(pe.d))
    print("showcase: wired M12 as car #12  (section .m12sc @0x%06x, %d bytes)" % (SEC_VA, len(body)))
    print("  tables -> hist 0x%06x info 0x%06x slide 0x%06x av 0x%06x ; clamp 0x%06x remap 0x%06x" %
          (nhist, ninfo, nslide, nav, clamp_va, remap_va))
    print("  video: movie accessor @0x418053 -> global av table; select remap idx12->carType15 on browser pop @0x414cdd")
    print("  button: @0x4119c8 Showcase enabled for carType15, Graph re-grayed; entry remap @0x417a34 (carType15->12)")
    print("  history: caption cave 0x%06x + timeline shim 0x%06x; E[12]={814,6}; detour @0x41709e, getText @0x417165" %
          (cave_hist_va, shim_va))
    print("  stats:   clamp+flag cave 0x%06x + value shim 0x%06x; getText sites @0x414f5b/0x40ad1a -> real M12 specs" %
          (clamp_va, stat_shim_va))


def revert(exe: Path):
    bak = exe.with_suffix(exe.suffix + BAK)
    if bak.exists():
        shutil.move(str(bak), str(exe)); print("showcase: reverted from .showbak")
    else:
        print("showcase: no .showbak (nothing to revert)")


def status(exe: Path):
    pe = PE(exe.read_bytes())
    has = any(s["name"].startswith(b".m12sc") for s in pe.sections())
    print("showcase: %s" % ("PATCHED (.m12sc present)" if has else "not patched"))


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    exe = DEF_EXE
    if "--exe" in sys.argv:
        exe = Path(sys.argv[sys.argv.index("--exe") + 1])
    act = args[0] if args else "apply"
    if not exe.exists(): raise SystemExit("exe not found: %s" % exe)
    {"apply": apply, "revert": revert, "status": status}.get(act, lambda e: print("usage: apply|revert|status [--exe P]"))(exe)


if __name__ == "__main__":
    main()
