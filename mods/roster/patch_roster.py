#!/usr/bin/env python3
"""Add a 16th car to nfs2se-modern.exe's single-player car-select (McLaren clone in slot 15).

REAL mechanism (verified by a live Frida trace of the running game, see memory
nfs2-car-roster-system):
  * The car-select runs in menu mode a8a=0. The selected car is the byte DAT_01114a9f.
  * The list of cars shown is an UNLOCK-GATED UTF-16 "item string" chosen in FUN_00413f7f by the
    unlock level DAT_01114a9d: a9d=0 -> `abcdefghijk (12 cars), a9d=1/2/3 -> 13/14/15. Each char is
    one car slot; the index DAT_01114a9f cycles 0..(len-1) and maps POSITIONALLY to car types 0..N.
    Live trace: with the 15-char string, the index cycled 0->14->0 (confirmed).
  * The longest string (a9d=3) lives at 0x4ACBE3 ("`abcdefghijklmn", 15 chars) and is loaded by
    `MOV EBX,0x4ACBE3` @0x41465D. It is immediately followed by other data, so it is relocated
    (not extended in place).
  * carType 15 is the "CITR" traffic slot; its code in the master code table (0x4AFCA7) is repointed
    "CITR"->"M12" so the new car loads its own model/physics/textures (M12.QFS/m12.geo).

THIS PATCH (reversible via .rosterbak):
  1. Write a 16-entry UTF-16 item string "`abcdefghijklmno" into a .text code cave (0x48769B).
  2. Repoint the a9d=3 loader @0x41465D from 0x4ACBE3 -> the cave, so the select offers 16 cars.
  3. code table slot 15 @0x4AFCA7 "CITR" -> "M12".
Requires the player's unlock level to be 3 (bonus cars unlocked) so the a9d=3 string is in use;
the trace confirmed a9d=3 on this save. If the cycle wrap turns out to be hardcoded (not the string
length), the 16th entry will show but not be reachable -- that is the one remaining unknown the
in-game test settles.

    python patch_roster.py apply | revert | status [--exe <path>]
"""
from __future__ import annotations
import argparse, struct, sys, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "Need For Speed II SE"
DEFAULT_EXE = ROOT / "nfs2se-modern.exe"

CAVE_VA   = 0x48769b                               # 488-byte .text zero run
STR16     = ("`abcdefghijklmno").encode("utf-16-le") + b"\x00\x00"   # 34 bytes
LOADER_VA = 0x41465d                               # MOV EBX,0x4ACBE3  (BB E3 CB 4A 00)
LOADER_OLD_IMM = 0x4acbe3
STR15_VA  = 0x4acbe3                               # the stock 15-char string (sanity check)
SLOT15_VA = 0x4afca7
SLOT15_OLD = b"CITR\x00\x00\x00\x00"
SLOT15_NEW = b"M12\x00\x00\x00\x00\x00"   # Vector M12 (unique code -> own model slot, loads M12.QFS/m12.geo)
GATE_VA   = 0x4510c4        # CMP EBP,0Fh (83 FD 0F) in the guarded code-table accessor; imm8 at +2
GATE_OLD  = 0x0f            # rejects carType >= 15 -> raise to 0x10 so carType 15 passes

# Per-car {baseSlot,count} colour table at 0x4ADD2F (byte pair, indexed by carType). carType 15 ships
# as {0,0} -> "forced single colour" (the white the new car shows). Set carType 15 to {base 144,
# count 6} so the M12 gets a garage colour picker over the 6 authentic Vector M12 factory paints
# baked into mclaren_ext_palette[144..149]. Those palette slots are already covered by the expanded
# minimap colour_table, so no new lockstep expansion is needed. See memory nfs2-car-color-system.
COLOR_TABLE_VA = 0x4add2f
COLOR_SRC_CAR  = 0   # McLaren F1 (clone donor)
COLOR_DST_CAR  = 15  # the new M12

# --- COLOUR REWRITE: relocate the two per-car live-colour arrays so carType 15 gets a real slot ---
# The engine's per-car colour arrays are only 15 bytes: aa1 (current slot, base 0x1114aa1, read by the
# render/cycle) and abc (base 0x1114abc). carType 15's slots (aa1[15]=0x1114ab0, abc[15]=0x1114acb)
# physically overlap the menu-options block that starts right after them, so using them for colour
# corrupts the "slot car" toggle (and vice-versa). Fix: relocate BOTH arrays to fresh 16-byte .bss
# globals (g_m12_aa1 / g_m12_abc) and rewrite EVERY reference -- the array base (0x1114aa1 / 0x1114abc),
# the seed's base-1 form (0x1114aa0 / 0x1114abb), and the .data colour-option value pointers. All found
# by exact-dword scan, so nothing is missed. The menu bytes 0x1114ab0/0x1114acb are left untouched, so
# the toggles keep working while car 15 gets its own clean colour slot and a normal garage picker.
# (ASLR is disabled below, so these raw .bss pointers resolve; .data pointers keep their .reloc so the
# loader won't touch them -- delta 0 at base 0x400000.)
SEED_CMP_VA = 0x40e3d7     # 83 F8 0F (cmp eax,0Fh) in the seed loop; raise imm8 0F->10 to seed slot 15
# RACE PHYSICS gate: the per-car race asset loader FUN_00451002 builds the base-physics filename as
# "<code>.dat" for carType<15 (from the car object's code buffer at [obj+0x1dc]) but hard-codes the
# literal "STRD.dat" (generic/traffic physics) for carType>=15 -- so the M12 (15) never loaded its own
# m12.dat and ran on standard physics (drove wrong + wrecked instantly on any contact; my authored
# m12.dat tuning never even loaded). The gate is `CMP dword ptr [EAX],0Fh` (83 38 0F) at 0x451072;
# raising the imm8 0F->10 makes ONLY carType 15 fall into the <code> path -> loads m12.dat. Traffic
# carType>=16 still hit STRD. (VIV handle [0x4af09b] = GAMEDATA/Sim/CarData/CARDATA.VIV holds m12.dat.)
PHYS_GATE_VA = 0x451074    # the imm8 byte of that CMP (opcode 83 38 at 0x451072)
# (old base dword -> which relocated global). base-1 forms map to global-1.
ARR_RELOC = [("g_m12_aa1", 0x1114aa1, 0x1114aa0), ("g_m12_abc", 0x1114abc, 0x1114abb)]
# RELOCATION DISABLED. Moving the whole 15-entry colour arrays was a dead end: a half-applied version
# (render+indexed refs moved to g_m12_*, but the cycle/builder direct refs and the .data option-value
# pointers left on stock 0x1114aa1) split the colour system -> "every car white / every colour". The
# arrays stay at their stock addresses (all 15 cars stay consistent) and the bound-16 seed populates
# car15's slot; the two menu-flag bytes that slot lands on are relocated instead (FLAG_RELOC below).
RELOCATE_ARRAYS = False

# --- MENU-FLAG RELOCATION (the real car15 colour fix) ---------------------------------------------
# carType 15's colour slots are aa1[15]=0x1114ab0 and abc[15]=0x1114acb -- which are NOT free: they
# are two live menu-flag bytes (DAT_01114ab0 = the "slot car" toggle value; DAT_01114acb = a sibling
# visibility flag) that sit right after the 15-entry arrays. So cycling car15's colour writes those
# flag bytes -> "slot car" shows garbage -> crash. Rather than move the whole colour system, we move
# just these two flags to fresh .bss cells. EVERY reference to each flag is an absolute [disp32] dword
# -- verified in Ghidra: 8 code reads/writes + 1 .data option-descriptor value-pointer per flag, all 9
# genuine, none coincidental -- so one exact-dword replace relocates the flag everywhere at once. The
# dwords sit at .bss addresses, which carry .reloc entries (ASLR off => delta 0, value preserved).
# Result: 0x1114ab0/0x1114acb become car15's private colour slots; the menu flags live elsewhere.
FLAG_RELOC = [("g_m12_flag_ab0", 0x1114ab0), ("g_m12_flag_acb", 0x1114acb)]

# --- PER-CAR REFERENCE-SPEED TABLE (0x4AF11F) + its carType<15 guards (the FLY-ON-TOUCH fix) -------
# DAT_004af11f is a 15-entry (indices 0..14) per-car reference/top-speed table (16.16 fixed) -- the
# PHYSICS sibling of the 0x4ADD2F colour table. carType 15's slot (0x4af11f + 15*4 = 0x4af15b) is 0,
# and THREE physics readers each guard the read with `cmp carType,0Fh ; jge <skip>`, so the M12 (15)
# is EXCLUDED from the per-car speed physics every stock car 0..14 gets:
#   (a) FUN_004415a0 @0x4415de -- force/grip (newton.c) gate: for 15 the `carType>14` short-circuit
#       bypasses the per-car speed gate so the lateral/grip force applies with no speed threshold.
#   (b) telemetry callback 0x47416f @0x4741b4 -- writes per-car lap/segment fields (obj+0x230/234/
#       238/258) the HUD reads; for 15 the whole block is skipped (stale/garbage -> may also be the
#       "garbage text" HUD symptom).
#   (c) FUN_0043a333 @0x43a342 -- a SPEED CLAMP: `if(carType<15){ if(speed>table[carType]) clamp }`.
#       For 15 the clamp is skipped => the M12's speed/velocity is NEVER limited to the per-car max
#       => a light collision impulse is left unconstrained => the car flings into the air.
# Verified: all three are `83 /7` (cmp reg32,imm8), opcode 0x83 at gate-2, ModRM 0xF8..0xFF at gate-1,
# imm8 0x0F at the gate VA. Fix (mirrors the colour-table pattern): COPY car0 (McLaren, the physics-
# clone donor) into slot 15 AND raise all three guard imm8 0F->10 so carType 15 reads the table like
# a normal car; traffic carType>=16 still skip (imm now 0x10) -> no traffic regression. A 4th reader
# FUN_0043a44b @0x43a4c0 is gated `carType==0` (McLaren-only special case) -> irrelevant, left alone.
SPEED_TABLE_VA = 0x4af11f
SPEED_SRC_CAR  = 0     # McLaren F1 (physics-clone donor)
SPEED_DST_CAR  = 15    # the new M12
SPEED_GATE_VAS = [0x4415de, 0x4741b4, 0x43a342]   # imm8 byte of each `cmp reg,0Fh`

# --- INVERSE-MASS / INVERSE-INERTIA FIX (the ACTUAL fly/throw-on-touch cause) ----------------------
# Live Frida field-diff (per-car update FUN_00462853, snapshot + two-run comparison) proved the M12
# (carType 15) carries GARBAGE inverse-mass/inverse-inertia constants despite m12.dat being a byte
# clone of mcf1.dat. Five true per-car constants in the car object differ from the McLaren's real
# computed values -- the M12 sits at round defaults, including a NEGATIVE inverse-inertia term that
# inverts angular response => the car flips/launches itself on the lightest contact and can't push
# others. The engine RE-derives these (always wrong for 15) on collision/reset events, so a one-time
# write reverts the moment you hit something; the fix must re-assert them every per-car update.
#   car-object offsets -> McLaren (ct0) values, captured live and VALIDATED (forcing them live fully
#   fixed the fly while keeping gearbox/handling normal):
#     +0xb4=0x000B570A (11.340)  +0xb8=0x00001693 (0.088)   [inverse mass]
#     +0xf4=0x0022051E (34.020)  +0xf8=0x00000786 (0.029)  +0xfc=0 (0.0)  [inverse inertia tensor]
# Mechanism: detour the entry of the per-car update FUN_00462853 (car object is in EAX at entry) to a
# .text cave; if **(EAX+0x21c)==15 write the five constants, then replicate the 11 overwritten prologue
# bytes and jump back. Runs before each frame's physics sub-step, so the value is always correct when
# the integrator/collision reads it. carTypes 0..14 and traffic >=16 are untouched. See memory
# nfs2-m12-collision-geometry.
# Overwrite the whole prologue+active-check (0x462853..0x462862, 16 bytes: push ecx; push ebp;
# mov ecx,eax; cmp [eax+0x8d],0; jnz 0x462863; pop ebp; pop ecx; ret). The cave replicates it and only
# touches the gameplay-struct ptr [eax+0x21c] on the ACTIVE path (jnz taken), exactly when the engine
# itself trusts the object -- so inactive/unspawned cars are never dereferenced. Active cars continue
# at 0x462863; inactive cars take the replicated pop/pop/ret. Nothing jumps into this 16-byte range.
INERTIA_SITE_VA  = 0x462853
INERTIA_SITE_LEN = 16
INERTIA_SITE_OLD = bytes([0x51,0x55,0x89,0xC1,0x80,0xB8,0x8D,0x00,0x00,0x00,0x00,
                          0x75,0x03,0x5D,0x59,0xC3])
INERTIA_CONT_VA  = 0x462863            # active continuation (the original JNZ target)
INERTIA_CAVE_VA  = 0x4876e0            # free .text cave (after CARD_STR @0x4876d8); ~419 bytes free here
INERTIA_CT       = 15
# Base = the McLaren's real inverse mass/inertia (the fly-on-touch fix). The M12 should drive like a
# heavy barge, not the nimble McLaren it clones, so scale the whole inverse mass+inertia set by 0.30
# (= ~3.3x mass and rotational inertia): heavier and far lazier to change direction (understeer, no
# darting). Confirmed in-game. 0.3x keeps every term positive, so the fly-on-touch fix still holds.
_INERTIA_BASE    = [(0xb4, 0x000B570A), (0xb8, 0x00001693),
                    (0xf4, 0x0022051E), (0xf8, 0x00000786), (0xfc, 0x00000000)]
INERTIA_FACTOR   = 0.30
INERTIA_VALS     = [(off, int(round(v * INERTIA_FACTOR))) for off, v in _INERTIA_BASE]

# --- HUD GLYPH-INDEX GUARD (M12 HUD vanishes / garbles / crashes, per colour) ----------------------
# ROOT CAUSE (confirmed by live Frida on the running game): the HUD element drawn by FUN_00479ec7 reads
# a glyph index from DAT_01113cd4. FUN_0045a66b inits it to -1 ("draw nothing") and the draw guards
# `if (DAT_01113cd4 == -1) skip`. But for the M12 an indirect array overrun (carType 15 runs past a
# table) does a 16-bit store into 0x1113cd4, turning 0xFFFFFFFF into 0xFFFF0?FF (a live gameplay value
# in the low word). That is != -1, so the guard fails and the garbage (~0xFFFF01FF) is passed as a
# glyph index to FUN_0045a9b6 (`sprite = base + sword[base + idx*4]`), which reads ~260 KB off the
# glyph table -> the HUD draws nothing (black), draws garbage (purple), or faults at 0x45a9c3 (yellow
# crash). The glyph table has only 15 real entries (idx 0..14); teal/white happened to leave cd4 == -1
# so they always worked -- the "colour" link is just which stale value landed in cd4 that run.
# FIX: widen the guard from "== -1" to "unsigned > 0x3F" (CMP EDX,0x3F / JA skip). -1 (0xFFFFFFFF) is
# unsigned-huge so it still skips; any valid small glyph index (0..0x3F) still draws -> every normal
# car is byte-for-byte unchanged; only the M12's garbage index is now rejected. In-place, no cave.
# cd4 is consumed ONLY by FUN_00479ec7 (xrefs: write=-1 @0x45a728, reads @0x479ed3/0x479f50), so this
# guard fully contains the bug.
HUDG_SITE_VA  = 0x479ed9              # CMP EDX,0xFFFFFFFF ; JZ 0x479f1c   (the "== -1" guard)
HUDG_SITE_LEN = 8
HUDG_SITE_OLD = bytes([0x81,0xFA,0xFF,0xFF,0xFF,0xFF, 0x74,0x3B])
HUDG_SKIP_VA  = 0x479f1c              # the clean skip-draw path (JZ/JA target)

# --- M12 ENGINE AUDIO (give carType 15 its own engine banks, distinct from the McLaren) -----------
# The per-race asset-name builder FUN_00446951 picks a car's engine-sound code by carType from four
# 15-entry char* pools (plain/o/s/w). For the M12 (carType 15) the player-engine read is an OOB that
# lands on the s-pool[0] = "sMacF1" and the opponent read clamps to o-pool[0] = "oMacF1" -> the M12
# plays the McLaren's banks (confirmed by a live file-open + FUN_0047555e(name,type) trace: the race
# opens type0 '...\sMacF1.bnk' = player engine and type1 '...\oMacF1.bnk' = opponent engine). We
# redirect ONLY carType 15 to new codes "sM12"/"oM12" via a .text cave, so the McLaren (carType 0) is
# untouched. Banks sM12.bnk/oM12.bnk are installed under GameData/Audio/SFX/pc (see mods/m12-car).
# carType 15 skips the external 'w' bank build (JGE at 0x446bf4), so only sM12/oM12 are needed.
AUDIO_CT        = 15
AUDIO_CAVE_VA   = 0x487740            # free .text cave (zeroed), after the old dash-cave slot
AUDIO_SA_VA     = 0x446f8b            # player: MOV ESI,[ESP+EDX*4+0x64] (4B) + PUSH EDI (1B)
AUDIO_SA_OLD    = bytes([0x8B,0x74,0x94,0x64, 0x57])
AUDIO_SA_RET    = 0x446f90            # resume after the replicated PUSH EDI
AUDIO_SB_VA     = 0x446edb            # opponent clamp: CMP EDX,0xf ; JL +2 ; XOR EDX,EDX
AUDIO_SB_OLD    = bytes([0x83,0xFA,0x0F, 0x7C,0x02, 0x31,0xD2])
AUDIO_SB_RET    = 0x446ee2            # stock continuation (MOV EDI,ESP ; MOV ESI,o-pool[EDX])
AUDIO_SB_OPP    = 0x446a61            # M12 opponent: resume name-build with ESI/EDI preset
AUDIO_PLR_BASE  = 0x64                # local plain-pool stack array offset (player path)

# --- M12 TOP-SPEED CAP (runtime physics) ----------------------------------------------------------
# The car-data files (m12.dat / PM12.DAT) do NOT control the M12's top speed in this build -- it pegs
# at the McLaren F1's 104.6 m/s (234 mph) no matter what (confirmed by Frida: peak speed + every data
# edit). So we cap it at the physics level: a per-frame FPU routine (CALLed from the inertia detour,
# which already runs per-car for carType 15 with the car object in EAX) computes world speed from the
# fixed-16.16 velocity (obj+0xa8/ac/b0) and, ONLY when it exceeds the cap, scales the velocity vector
# back to the cap. Capping only ABOVE the target leaves accel/gears untouched below it (no shift
# hunting -- a plain velocity drag downshifted repeatedly; this does not). ~190 mph like the real M12.
VCAP_MS      = 85.0                   # m/s top-speed cap (~190 mph); the real Vector M12 does ~189
VCAP_ACC     = 0.875                  # accel: fraction of the per-frame speed GAIN kept (0.875 =
                                      #        1.75x the base 0.50 gain). Capped at 1.0 (= full
                                      #        McLaren-base gain). Lower = slower. Live-tunable: float32 at
                                      #        VACC_F_VA in writable .text.
# Tach/engine-note at top speed: 6th gear is tall (RPM ~69.5/m-s), so at the 190 cap the revs sit
# mid-6th -- tach not maxed, no top-end whine. The gear ratio is cached from the McLaren and ignores
# the car data, so we fix it at runtime: in 6th (detected by the live RPM/speed ratio being in 6th's
# band) set RPM (obj+0x2f0, which drives BOTH the tach and the engine-sound pitch) to speed*89 so it
# climbs to redline right at the cap. Only 6th is touched; other gears keep their natural revs.
VRPM_K       = 89.0                   # RPM-per-(m/s) applied in 6th (redline at the cap)
VRPM_LO      = 60.0                   # 6th-gear ratio band low  (6th unboosted ~69.5)
VRPM_HI      = 91.0                   # 6th-gear ratio band high (excludes 5th ~92.5; boosted 6th = 89)
VCAP_F_VA    = 0x487780               # float32 CAP  = VCAP_MS*65536 (raw-fixed speed threshold)
VACC_F_VA    = 0x487784               # float32 ACC  = VCAP_ACC
VEPS_F_VA    = 0x487788               # float32 EPS  = 1 m/s*65536; below this, do nothing (avoids /0)
VPREV_VA     = 0x48778c               # float32 PREV = last frame's capped speed (mutable, init 0)
VINV_VA      = 0x487790               # float32 1/65536 (fixed-raw speed -> m/s)
VLO_VA       = 0x487794               # float32 VRPM_LO
VHI_VA       = 0x487798               # float32 VRPM_HI
VK_VA        = 0x48779c               # float32 VRPM_K
VCAP_CODE_VA = 0x4877a0              # per-frame accel-limit + top-speed cap + 6th RPM routine (EAX=obj)

def map_symbol_va(path, name):
    mp = path.with_suffix(".map")
    if not mp.exists(): raise SystemExit("map not found: %s" % mp.name)
    import re
    want = (name, "_" + name)
    for ln in mp.read_text(errors="replace").splitlines():
        m = re.search(r"0x([0-9a-fA-F]{8,16})\s+(\S+)", ln)
        if m and m.group(2) in want: return int(m.group(1), 16) & 0xffffffff
    raise SystemExit("symbol %s not in map (did m12_relo.c link?)" % name)

# Preview card: the car-select card tables are 15 ptrs + a trailing `dd 0` (index 15), indexed by
# carType; the reader copies 16 dwords so carType 15 reads the null -> black card. We put a "carg\0"
# string in the .text cave and point index 15 of both card tables at it; the 'carg' bitmap is
# injected into MAIN.QFS by mods/m12-car/install_mainqfs.py. (VAs are the RELINKED modern-exe
# addresses, found by the car1-pointer signature -- NOT the asm's original-retail label VAs.)
CARD_STR_VA  = 0x4876d8            # free .text cave after the list string (0x48769b) + null-guard
CARD_STR     = b"carg\x00"
CARD_SLOT_VAS = [0x40f31b,         # off_409E30[15]  (player single-car card table)
                 0x40f3ab]         # off_409E70[15]
WIRE_CARD    = True                # ON: with ASLR disabled (below) raw pointers resolve, so slot 15
                                   # -> the "carg" cave string works. (A live Frida trace proved the
                                   # earlier black/crash was ASLR: the exe loaded at base 0x750000 and
                                   # rebased the stock card ptrs (+0x350000), but a raw-written ptr has
                                   # no .reloc entry -> stayed unrebased -> garbage -> black/crash.)

# --- ASLR disable: force the exe to its preferred base 0x400000 so raw absolute pointers written by
# these patches (card slot etc.) resolve. The reloc'd code-immediate patches (roster loader, mclaren
# accessor) are unaffected: at base 0x400000 the reloc delta is 0, so they keep their written values.
# Clears IMAGE_DLLCHARACTERISTICS_DYNAMIC_BASE (0x40) in the PE optional header DllCharacteristics.
def _dllchar_off(d):
    pe = struct.unpack_from("<I", d, 0x3c)[0]
    return pe + 24 + 70   # PE32 optional header DllCharacteristics

def _make_text_writable(d):
    # The m12 top-speed/accel routine keeps one mutable float (PREV) in the .text cave; .text is
    # read-only by default so writing it faults. Set IMAGE_SCN_MEM_WRITE (0x80000000) on the .text
    # section. Harmless here (ASLR already off, single local game exe). Returns True if it changed.
    pe = struct.unpack_from("<I", d, 0x3c)[0]
    nsec = struct.unpack_from("<H", d, pe+6)[0]; opt = struct.unpack_from("<H", d, pe+20)[0]
    so = pe + 24 + opt
    for i in range(nsec):
        e = so + i*40
        if d[e:e+8].rstrip(b"\x00") == b".text":
            ch = struct.unpack_from("<I", d, e+36)[0]
            if ch & 0x80000000: return False
            struct.pack_into("<I", d, e+36, ch | 0x80000000); return True
    raise SystemExit(".text section not found")

# Null-guard for the generic resource finder FUN_00480BF3: it crashes at `MOV EBX,[EDX]` when the
# key pointer EDX is null (which happens only for the new carType 15, which has no resource). We
# trampoline its entry to a cave that returns 0 ("not found") for a null key, else runs the original.
GUARD_SITE_VA  = 0x480bf3
GUARD_SITE_OLD = bytes([0x51,0x56,0x57,0x55,0x89,0xc1])   # push ecx;push esi;push edi;push ebp;mov ecx,eax
GUARD_CONT_VA  = 0x480bf9                                  # resume original body (MOV ESI,EBX)
GUARD_CAVE_VA  = 0x4876c0                                  # free .text (after the 16-char list string)

def _guard_cave():
    c = bytearray()
    c += bytes([0x85,0xd2])                                # test edx,edx
    c += bytes([0x74,0x0b])                                # jz ret0 (-> C+0x0F)
    c += bytes([0x51,0x56,0x57,0x55])                      # push ecx,esi,edi,ebp
    c += bytes([0x89,0xc1])                                # mov ecx,eax
    jmp_at = GUARD_CAVE_VA + len(c)
    c += bytes([0xe9]) + struct.pack("<i", GUARD_CONT_VA - (jmp_at+5))   # jmp 0x480bf9
    c += bytes([0x31,0xc0,0xc3])                           # ret0: xor eax,eax ; ret
    return bytes(c)
def _guard_entry():
    return bytes([0xe9]) + struct.pack("<i", GUARD_CAVE_VA - (GUARD_SITE_VA+5)) + bytes([0x90])

def _inertia_cave():
    # NOTE: the caller FUN_00470e0a dispatches callbacks in a loop that keeps its iterator in EDX
    # ACROSS the call, so every callback (incl. this one, FUN_00462853) must preserve EDX. The active
    # path clobbers EDX for the carType check, so we push/pop EDX around it. The inactive path never
    # touches EDX (matches the stock early-return). EAX/ECX/EBP handling mirrors the stock prologue.
    c = bytearray()
    c += bytes([0x51,0x55,0x89,0xC1])                      # push ecx; push ebp; mov ecx,eax (89 C1)
    c += bytes([0x80,0xB8,0x8D,0x00,0x00,0x00,0x00])       # cmp byte[eax+0x8d],0
    jz_in = len(c); c += bytes([0x74,0x00])                # jz inactive  (early-return path; EDX intact)
    c += bytes([0x52])                                     # push edx   (preserve caller's EDX iterator)
    c += bytes([0x8B,0x90,0x1C,0x02,0x00,0x00])            # mov edx,[eax+0x21c]  (gameplay struct ptr)
    c += bytes([0x85,0xD2])                                # test edx,edx
    jz_cont = len(c); c += bytes([0x74,0x00])              # jz cont  (null -> skip write, still pop edx)
    c += bytes([0x8B,0x12])                                # mov edx,[edx]        (carType)
    c += bytes([0x83,0xFA, INERTIA_CT])                    # cmp edx,0x0F
    jne_cont = len(c); c += bytes([0x75,0x00])             # jne cont  (not the M12 -> skip, still pop edx)
    for off, val in INERTIA_VALS:
        c += bytes([0xC7,0x80]) + struct.pack("<I", off) + struct.pack("<I", val)   # mov [eax+off],val
    c += bytes([0xE8]) + struct.pack("<i", GEARBOX_CAVE_VA - (INERTIA_CAVE_VA + len(c) + 5))  # call gearbox cave (car15); it tail-jmps into the top-speed cap
    cont = len(c)
    c += bytes([0x5A])                                     # cont: pop edx  (restore caller EDX)
    c += bytes([0xE9]) + struct.pack("<i", INERTIA_CONT_VA - (INERTIA_CAVE_VA + len(c) + 5))  # jmp 0x462863
    inactive = len(c)
    c += bytes([0x5D,0x59,0xC3])                           # inactive: pop ebp; pop ecx; ret (stock tail)
    c[jz_in+1]   = inactive - (jz_in + 2)
    c[jz_cont+1] = cont     - (jz_cont + 2)
    c[jne_cont+1]= cont     - (jne_cont + 2)
    return bytes(c)
def _inertia_entry():
    rel = INERTIA_CAVE_VA - (INERTIA_SITE_VA + 5)
    return bytes([0xE9]) + struct.pack("<i", rel) + bytes([0x90]) * (INERTIA_SITE_LEN - 5)

def _hudg_new():
    # Replace `CMP EDX,-1 ; JZ skip` (8B) in place with `CMP EDX,0x3F ; JA skip ; NOP*pad` (also 8B).
    c = bytearray()
    c += bytes([0x83,0xFA,0x3F])                          # cmp edx, 0x3F
    ja_at = HUDG_SITE_VA + len(c)
    c += bytes([0x77, (HUDG_SKIP_VA - (ja_at + 2)) & 0xFF])   # ja skip (rel8)
    c += bytes([0x90]) * (HUDG_SITE_LEN - len(c))         # nop pad to keep the next insn aligned
    return bytes(c)

# M12 engine-audio cave: two string codes + two redirect snippets. Addresses are absolute (ASLR off).
AUDIO_SM12_VA = AUDIO_CAVE_VA            # "sM12\0"
AUDIO_OM12_VA = AUDIO_CAVE_VA + 5        # "oM12\0"
AUDIO_CODEA_VA = AUDIO_CAVE_VA + 10      # player snippet
def _audio_codeB_va():
    return AUDIO_CODEA_VA + len(_audio_codeA())
def _audio_codeA():
    # Player engine (carType in EDX). If EDX==15 -> ESI="sM12", else ESI=[esp+edx*4+0x64]; then the
    # replicated PUSH EDI; jmp back to AUDIO_SA_RET. (Detour sits before PUSH EDI, so ESP is unchanged.)
    c = bytearray()
    c += bytes([0x83,0xFA,AUDIO_CT])                      # cmp edx, 15
    je_at = len(c); c += bytes([0x74,0x00])               # je m12a
    c += bytes([0x8B,0x74,0x94,AUDIO_PLR_BASE])           # mov esi,[esp+edx*4+0x64]
    jmp_at = len(c); c += bytes([0xEB,0x00])              # jmp contA
    m12a = len(c); c += bytes([0xBE]) + struct.pack("<I", AUDIO_SM12_VA)   # mov esi, sM12
    cont = len(c); c += bytes([0x57])                     # contA: push edi
    c += bytes([0xE9]) + struct.pack("<i", AUDIO_SA_RET - (AUDIO_CODEA_VA + len(c) + 5))  # jmp ret
    c[je_at+1]  = m12a - (je_at + 2)
    c[jmp_at+1] = cont - (jmp_at + 2)
    return bytes(c)
def _audio_codeB():
    # Opponent engine (carType in EDX, pre-clamp). EDX<15 keep; ==15 -> ESI="oM12",EDI=ESP, jmp build;
    # >15 -> clamp to 0 (stock). Non-M12 paths resume at AUDIO_SB_RET exactly as stock.
    base = _audio_codeB_va()
    c = bytearray()
    c += bytes([0x83,0xFA,AUDIO_CT])                      # cmp edx, 15
    jb_at = len(c); c += bytes([0x72,0x00])               # jb keepB
    je_at = len(c); c += bytes([0x74,0x00])               # je m12b
    c += bytes([0x31,0xD2])                               # xor edx,edx  (>15 -> stock clamp)
    keepB = len(c)
    c += bytes([0xE9]) + struct.pack("<i", AUDIO_SB_RET - (base + len(c) + 5))   # jmp stock cont
    m12b = len(c)
    c += bytes([0xBE]) + struct.pack("<I", AUDIO_OM12_VA)  # mov esi, oM12
    c += bytes([0x89,0xE7])                               # mov edi, esp
    c += bytes([0xE9]) + struct.pack("<i", AUDIO_SB_OPP - (base + len(c) + 5))   # jmp build name
    c[jb_at+1] = keepB - (jb_at + 2)
    c[je_at+1] = m12b  - (je_at + 2)
    return bytes(c)
def _audio_cave():
    blob = bytearray()
    blob += b"sM12\x00"
    blob += b"oM12\x00"
    assert len(blob) == 10
    blob += _audio_codeA()
    blob += _audio_codeB()
    return bytes(blob)

def _vcap_code():
    # EAX = car obj. cur = |world velocity| (obj+0xa8/ac/b0, fixed-16.16). Then:
    #   A     = PREV + (cur-PREV)*ACC          ; limits the per-frame speed GAIN to ACC (accel)
    #   limit = min(cur, A, CAP)               ; min(cur,A) leaves braking/cornering alone; CAP = top
    #   scale velocity by limit/cur ; PREV = limit
    # Pure x87, stack-balanced, only EAX read + the 3 velocity dwords written (no GP/EDX touched). RET.
    CAP = struct.pack("<I", VCAP_F_VA); ACC = struct.pack("<I", VACC_F_VA)
    EPS = struct.pack("<I", VEPS_F_VA); PREV = struct.pack("<I", VPREV_VA)
    c = bytearray()
    # cur = sqrt(vx^2+vy^2+vz^2) -> [cur]
    c += bytes([0xDB,0x80,0xA8,0,0,0,0xD8,0xC8])                         # fild[a8]; fmul st,st
    c += bytes([0xDB,0x80,0xAC,0,0,0,0xD8,0xC8,0xDE,0xC1])               # +vy^2
    c += bytes([0xDB,0x80,0xB0,0,0,0,0xD8,0xC8,0xDE,0xC1])               # +vz^2
    c += bytes([0xD9,0xFA])                                             # fsqrt -> [cur]
    # near-standstill early-out (cur <= EPS): PREV=cur, return. Avoids the limit/cur divide-by-zero.
    c += bytes([0xD9,0x05]) + EPS                                      # fld [EPS] -> [EPS,cur]
    c += bytes([0xDF,0xF1])                                             # fcomip st0,st1 (EPS vs cur) -> [cur]; CF=1 if EPS<cur
    jmov = len(c); c += bytes([0x72,0x00])                             # jc .moving (cur>EPS)
    c += bytes([0xD9,0x1D]) + PREV + bytes([0xC3])                     # fstp [PREV] (pop); ret
    c[jmov+1] = len(c) - (jmov + 2)                                     # .moving:
    # A = PREV + (cur-PREV)*ACC -> [A, cur]
    c += bytes([0xD9,0x05]) + PREV                                      # fld [PREV] -> [prev,cur]
    c += bytes([0xD9,0xC1])                                             # fld st1    -> [cur,prev,cur]
    c += bytes([0xD8,0xE1])                                             # fsub st0,st1 -> [cur-prev,prev,cur]
    c += bytes([0xD8,0x0D]) + ACC                                      # fmul [ACC] -> [(c-p)*ACC,prev,cur]
    c += bytes([0xDE,0xC1])                                             # faddp st1,st0 -> [A,cur]
    # limit = min(A, cur)
    c += bytes([0xDB,0xF1])                                             # fcomi st0,st1 (A vs cur); CF=1 if A<cur
    jc1 = len(c); c += bytes([0x72,0x00])                               # jc .akeep (A<cur -> keep A)
    c += bytes([0xDD,0xD8,0xD9,0xC0])                                   # fstp st0; fld st0 -> [cur,cur]
    akeep = len(c)                                                      # .akeep: [limit,cur]
    # limit = min(limit, CAP)
    c += bytes([0xD9,0x05]) + CAP                                      # fld [CAP] -> [CAP,limit,cur]
    c += bytes([0xDB,0xF1])                                             # fcomi st0,st1 (CAP vs limit)
    jc2 = len(c); c += bytes([0x72,0x00])                               # jc .capkeep (CAP<limit -> use CAP)
    c += bytes([0xDD,0xD8])                                             # fstp st0 (pop CAP) -> [limit,cur]
    jmp1 = len(c); c += bytes([0xEB,0x00])                              # jmp .havelimit
    capkeep = len(c)
    c += bytes([0xDD,0xD9])                                             # .capkeep: fstp st1 -> [CAP,cur]
    have = len(c)                                                      # .havelimit: [limit,cur]
    c += bytes([0xD9,0x15]) + PREV                                     # fst [PREV] (store, no pop)
    c += bytes([0xD8,0xF1])                                             # fdiv st0,st1 -> [k=limit/cur, cur]
    c += bytes([0xDB,0x80,0xA8,0,0,0,0xD8,0xC9,0xDB,0x98,0xA8,0,0,0])   # vx*=k
    c += bytes([0xDB,0x80,0xAC,0,0,0,0xD8,0xC9,0xDB,0x98,0xAC,0,0,0])   # vy*=k
    c += bytes([0xDB,0x80,0xB0,0,0,0,0xD8,0xC9,0xDB,0x98,0xB0,0,0,0])   # vz*=k
    c += bytes([0xDD,0xD8])                                             # fstp(pop k) -> [cur]
    # --- 6th-gear RPM boost: if 60 < RPM/speed < 91, set RPM(obj+0x2f0)=speed*89 (tach+sound to redline)
    INV = struct.pack("<I", VINV_VA); LO = struct.pack("<I", VLO_VA)
    HI  = struct.pack("<I", VHI_VA);  KK = struct.pack("<I", VK_VA)
    c += bytes([0xD9,0x05]) + INV + bytes([0xDE,0xC9])                  # fld[1/65536]; fmulp -> [speed_ms]
    c += bytes([0xDB,0x80,0xF0,0x02,0,0])                               # fild[eax+0x2f0] -> [RPM,speed]
    c += bytes([0xD8,0xF1])                                             # fdiv st,st1 -> [ratio,speed]
    c += bytes([0xD9,0x05]) + LO + bytes([0xDF,0xF1])                   # fld[LO]; fcomip (LO vs ratio) -> [ratio,speed]
    jlo = len(c); c += bytes([0x73,0x00])                               # jnc .rskip (LO>=ratio: not 6th)
    c += bytes([0xD9,0x05]) + HI + bytes([0xDF,0xF1])                   # fld[HI]; fcomip (HI vs ratio) -> [ratio,speed]
    jhi = len(c); c += bytes([0x72,0x00])                               # jc .rskip (HI<ratio: 5th/lower)
    c += bytes([0xDD,0xD8])                                             # fstp(pop ratio) -> [speed]
    c += bytes([0xD9,0x05]) + KK + bytes([0xDE,0xC9])                   # fld[89]; fmulp -> [speed*89]
    c += bytes([0xDB,0x98,0xF0,0x02,0,0])                               # fistp[eax+0x2f0] -> []
    jdone = len(c); c += bytes([0xEB,0x00])                             # jmp .rdone
    rskip = len(c)
    c += bytes([0xDD,0xD8,0xDD,0xD8])                                   # .rskip: fstp(ratio); fstp(speed) -> []
    rdone = len(c)
    c += bytes([0xC3])                                                  # .rdone: ret
    c[jlo+1]   = rskip - (jlo + 2)
    c[jhi+1]   = rskip - (jhi + 2)
    c[jdone+1] = rdone - (jdone + 2)
    c[jc1+1]  = akeep   - (jc1 + 2)
    c[jc2+1]  = capkeep - (jc2 + 2)
    c[jmp1+1] = have    - (jmp1 + 2)
    return bytes(c)
def _vcap_blob():
    # [CAP][ACC][EPS][PREV=0][1/65536][LO][HI][K][code]; consts at VCAP_F_VA.. / VINV_VA..
    return (struct.pack("<f", VCAP_MS * 65536.0) + struct.pack("<f", VCAP_ACC)
            + struct.pack("<f", 1.0 * 65536.0) + struct.pack("<f", 0.0)
            + struct.pack("<f", 1.0/65536.0) + struct.pack("<f", VRPM_LO)
            + struct.pack("<f", VRPM_HI) + struct.pack("<f", VRPM_K) + _vcap_code())
# ---- M12 LOD fix: force carType 15 to always draw its high-detail mesh (LOD 0). ----------------
# The per-car 3D renderer buckets each car into detail level 0/1/2 by camera distance, loads it into
# a stack local (mov [esp+0x9C],edx), then indexes a 3-entry LOD-node array at carObj+0x568 (node 0
# = high, 1/2 = low). The M12's low LODs are a leftover Ferrari F50 (its author based the model on
# the F50 and only remodeled the high mesh), so far away it renders as an F50. We overwrite that
# store with a jump to a cave that zeroes the level (edx) for carType 15 only, so the M12 always
# draws node[0] = its real high mesh. EBP = carObj throughout the renderer; carType = *(*(obj+0x21C)).
# The hook site's VA depends on the build layout, so it is located by byte-pattern (the two preceding
# global loads + the store), never hardcoded.
LOD_CAVE_VA  = 0x487868                 # 27 free bytes at the tail of the 0x48769b cave run (need 25)
LOD_CAVE_END = 0x487883                 # end of that zero run (must not overrun)
LOD_STORE    = bytes([0x89,0x94,0x24,0x9C,0x00,0x00,0x00])   # mov [esp+0x9C],edx -- the 7 bytes we hook
def _lod_find(d):                       # -> list of file offsets of the LOD-level store instruction
    import re
    return [m.start()+12 for m in re.finditer(
        rb"\x8b\x90....\x8b\x80....\x89\x94\x24\x9c\x00\x00\x00", d, re.S)]
def _lod_cave(ret_va):
    c  = bytes([0x8B,0x85,0x1C,0x02,0x00,0x00])   # mov eax,[ebp+0x21C]   (gameplay struct ptr)
    c += bytes([0x83,0x38,0x0F])                  # cmp dword [eax],0x0F  (carType == 15 / M12?)
    c += bytes([0x75,0x02])                       # jne .store
    c += bytes([0x31,0xD2])                       # xor edx,edx           (force LOD level 0)
    c += LOD_STORE                                # mov [esp+0x9C],edx     (displaced original store)
    c += bytes([0xE9]) + struct.pack("<i", ret_va - (LOD_CAVE_VA + len(c) + 5))   # jmp back after store
    return c
def _lod_entry(hook_va):                # jmp cave (reached by JMP, so ESP is intact) + 2 NOP pad
    return bytes([0xE9]) + struct.pack("<i", LOD_CAVE_VA - (hook_va + 5)) + bytes([0x90,0x90])

# ---- Class-D Tombstone colour: force carType-13 opponents to purple (colorIdx 24). ---------------
# The Class-D grid hands one Tombstone slot a stock dark-blue (colorIdx 74) instead of the Tombstone's
# usual purple (24) -- confirmed live: carType-13 cars came back as colorIdx 74/24/24. We hook the
# opponent-config colour clamp head (bonus_cfg_colour = 'mov ecx,150; cmp eax,ecx; jb'); the cave, if
# the entry's car-id field (config struct+0 = [ebx-0xC]) is 13, forces the colour (eax) to 24 and
# jumps to the store; otherwise it runs the displaced 'mov ecx,150' and returns to the normal clamp.
# Done as a cave (not inline asm growth) so no hardcoded post-build VA shifts. Safe-if-misaimed: a
# non-13 car-id simply falls through to the unchanged clamp. The colour field is struct+0xC and the
# car-id struct+0, so ebx (colour addr) - 0xC is the car-id.
TOMB_CAVE_VA = 0x44c64c                  # 115-byte .text zero run, isolated from the roster cave run
TOMB_PAT     = bytes([0xB9,0x96,0x00,0x00,0x00,0x39,0xC8,0x72])  # mov ecx,150; cmp eax,ecx; jb
def _tomb_cave(hook_va, cave_va):
    c  = bytes([0x83,0x7B,0xF4,0x0D])         # cmp dword [ebx-0xC],0x0D   (car-id == 13 Tombstone?)
    c += bytes([0x75,0x0A])                   # jne .clamp
    c += bytes([0xB8,0x18,0x00,0x00,0x00])    # mov eax,0x18               (colorIdx 24 = purple)
    c += bytes([0xE9]) + struct.pack("<i", (hook_va+16) - (cave_va+len(c)+5))   # jmp bonus_cfg_done (store)
    c += bytes([0xB9,0x96,0x00,0x00,0x00])    # .clamp: mov ecx,0x96        (displaced original)
    c += bytes([0xE9]) + struct.pack("<i", (hook_va+5) - (cave_va+len(c)+5))    # jmp back to 'cmp eax,ecx'
    return c
def _tomb_entry(hook_va, cave_va):
    return bytes([0xE9]) + struct.pack("<i", cave_va - (hook_va+5))   # jmp cave, over the 5-byte mov ecx

# ---- M12 5-SPEED: drop McLaren's 4th gear and renumber to 5 forward gears. ------------------------
# The M12 inherits the McLaren F1's 6-speed box. The transmission/shift logic (FUN_004667bd /
# FUN_0046a7a3) hunts or bogs on ANY incoherent ratio change (stretching one gear, scaling the box,
# raising the redline -- 0xf0 doubles as a torque multiplier -> runaway), so instead of inventing
# ratios we DELETE one gear from the car's own coherent box: new 1-5 = McLaren 1st,2nd,3rd,5th,6th
# (drop the 4th, ratio 983). Every gear is a real engine-matched McLaren ratio -> no hunt, strong 4th;
# new-5th = old 6th, which the McLaren engine already pulls to ~234mph, capped to 190 by the velocity
# cave. We rewrite the 5-speed fields in the car's perf struct (*(carObj+0x2ec)) every frame for
# carType 15: the inertia cave CALLs this gearbox cave, which writes the fields then tail-jmps into the
# top-speed cave (VCAP). carType-15/non-null gameplay struct already verified by the inertia cave.
# Gear byte carObj+0x2da: 0=R 1=N 2=1st..7=6th. Struct: +0x04 slot count; per-gear +0x168 ratio (sets
# top speed/shift point), +0x188 shift-decision feed, +0x1a8 torque mult. We repack byte5 (new 4th) =
# McLaren 5th and byte6 (new 5th) = McLaren 6th; bytes 0-4 (R,N,1,2,3) are already correct.
# NB: +0x188 for 6th is 936 -- the real captured value; a wrong one makes 5th hunt back to 4th.
GEARBOX_CAVE_VA = TOMB_CAVE_VA + 26       # right after the 26-byte tomb cave, in the same 115B zero run
GEARBOX_RUN_END = TOMB_CAVE_VA + 115
GEARBOX_VALS = [(0x04, 7),                        # slot count 8->7 (R,N,1..5)
                (0x17c, 815), (0x180, 611),       # 0x168 +5*4/+6*4 ratios  (new 4th=McLaren5th, 5th=6th)
                (0x1bc, 539), (0x1c0, 404),       # 0x1a8 +5*4/+6*4 torque mults
                (0x19c, 702), (0x1a0, 936)]       # 0x188 +5*4/+6*4 shift feeds (936 = captured, not guessed)
def _gearbox_cave():
    c = bytearray()
    c += bytes([0x8B,0x90,0xEC,0x02,0x00,0x00])   # mov edx,[eax+0x2ec]   (perf/gearbox data ptr)
    c += bytes([0x85,0xD2])                        # test edx,edx
    jz = len(c); c += bytes([0x74,0x00])           # jz .skip  (null data -> skip writes)
    for off, val in GEARBOX_VALS:
        if off < 0x80: c += bytes([0xC7,0x42,off]) + struct.pack("<i", val)                    # mov [edx+disp8],imm32
        else:          c += bytes([0xC7,0x82]) + struct.pack("<I", off) + struct.pack("<i", val)  # mov [edx+disp32],imm32
    c[jz+1] = len(c) - (jz + 2)                     # .skip:
    c += bytes([0xE9]) + struct.pack("<i", VCAP_CODE_VA - (GEARBOX_CAVE_VA + len(c) + 5))  # jmp top-speed cave (which RETs to the inertia caller)
    return bytes(c)

# ---- Class-D menu badge: make Class D show its OWN badge (D5/Dd) instead of Class C's. -----------
# The class-selection menu builds the badge name on the fly via sprintf("%s5"/"%sd", code). The
# class-d mod summarised Class D onto Class C, so for Class D it builds "C5"/"Cd" and loads C's badge
# (even though real D5/Dd art exists -- see mods/class-d/install_classd_badge.py). We hook right after
# that name is built (at the 'add esp,0Ch; cmp bh,2; jnz' right after the sprintf): when the live
# selection byte_512DF5 == 0x13 (Class D) AND the built name starts "C" and ends "5"/"d", flip the 'C'
# to 'D'. Surgical -- only fires while Class D is the selection, so A/B/C badges are untouched. The
# name buffer is at [esp+0x160]; byte_512DF5 is derived from the 'mov bh,byte[512DFB]' just before the
# hook (512DF5 = 512DFB - 6). Cave holds the check + the displaced 'cmp bh,2; jnz' + a jmp back.
CD_CAVE_VA = 0x4a83b4                 # 76-byte .text zero run near the end of code (need 56)
CD_PAT = bytes([0x83,0xC4,0x0C,0x80,0xFF,0x02,0x0F,0x85])   # add esp,0Ch; cmp bh,2; jnz rel32
def _cd_badge(d):
    i = d.find(CD_PAT); ccf = v2f(d, CD_CAVE_VA)
    if not (i >= 0 and d.find(CD_PAT, i+1) < 0):
        if i < 0 and bytes(d[ccf:ccf+2]) == b"\x80\x3D":
            print("  classd-badge: already installed"); return
        raise SystemExit("classd-badge hook: pattern not uniquely found (%d)" % d.count(CD_PAT))
    hook_fo = i+3; hook_va = f2v(d, hook_fo)
    jrel = struct.unpack_from("<i", d, i+8)[0]
    jnz_target = f2v(d, i+12) + jrel; fallthrough = f2v(d, i+12)
    df5 = struct.unpack_from("<I", d, i-4)[0] - 6            # 512DFB disp32 is at i-4; 512DF5 = -6
    # NB: NO register may be clobbered -- the displaced 'cmp bh,2; jnz loc_40B989' takes the jnz for the
    # class badge (bh is 0, not 2, confirmed live), and loc_40B989 expects EAX intact -- so the whole
    # check uses 'cmp byte[mem],imm' only. The flip is NOT gated on bh: it fires purely on
    # byte_512DF5==19 (Class D selected) + name 'C5'/'Cd', which uniquely identifies the Class-D badge.
    C = CD_CAVE_VA; cave = bytearray()
    cave += bytes([0x80,0x3D]) + struct.pack("<I", df5) + bytes([0x13])        # cmp byte[512DF5],0x13
    cave += bytes([0x75,0x26])                                                 # jne .orig
    cave += bytes([0x80,0xBC,0x24,0x60,0x01,0x00,0x00,0x43])                   # cmp byte[esp+0x160],'C'
    cave += bytes([0x75,0x1C])                                                 # jne .orig
    cave += bytes([0x80,0xBC,0x24,0x61,0x01,0x00,0x00,0x35])                   # cmp byte[esp+0x161],'5'
    cave += bytes([0x74,0x0A])                                                 # je .fix
    cave += bytes([0x80,0xBC,0x24,0x61,0x01,0x00,0x00,0x64])                   # cmp byte[esp+0x161],'d'
    cave += bytes([0x75,0x08])                                                 # jne .orig
    cave += bytes([0xC6,0x84,0x24,0x60,0x01,0x00,0x00,0x44])                   # .fix: mov byte[esp+0x160],'D'
    cave += bytes([0x80,0xFF,0x02])                                            # .orig: cmp bh,2 (displaced)
    j1 = len(cave); cave += bytes([0x0F,0x85,0,0,0,0])                         # jnz loc_40B989
    struct.pack_into("<i", cave, j1+2, jnz_target - (C + j1 + 6))
    j2 = len(cave); cave += bytes([0xE9,0,0,0,0])                              # jmp fallthrough
    struct.pack_into("<i", cave, j2+1, fallthrough - (C + j2 + 5))
    if bytes(d[ccf:ccf+len(cave)]) not in (b"\x00"*len(cave), bytes(cave)):
        raise SystemExit("classd cave @0x%x not free (%s)" % (CD_CAVE_VA, d[ccf:ccf+len(cave)].hex()))
    d[ccf:ccf+len(cave)] = cave
    d[hook_fo:hook_fo+9] = bytes([0xE9]) + struct.pack("<i", CD_CAVE_VA - (hook_va+5)) + bytes([0x90]*4)
    print("  classd-badge: Class D -> D5/Dd (hook @0x%x, cave @0x%x %dB, 512DF5@0x%x)"
          % (hook_va, CD_CAVE_VA, len(cave), df5))

# ---- M12 dashboard emblem: make the Vector M12 show a VECTOR wordmark, not the knockout "tko5". ----
# The car-setup screen's manufacturer emblem is "<prefix>5", prefix = off_409F38[66 + carIndex] (asm
# sub_40B6C4). The stock table has 15 car emblems (idx66..80 = mac..fzr); the 16th car (M12, index 15)
# overflows onto idx81 = "tko" -- the knockout prefix -- so its emblem renders as tko5. The emblem is
# built in its OWN path loc_40BBBC (EDI=3) -- 'mov eax,3; jmp loc_40B7E2' @0x4110ae -- distinct from the
# mode/class badges (EDI<3, incl. the real knockout badge), and each badge is a separate builder call
# with a fresh stack copy of the 88-dword table. So at loc_40BBBC we override the copied idx81 slot
# ([esp+0x144]) with a "vec" prefix, gated on byte_512DDA==15 (the selected car). ONLY car 15's emblem
# reads idx81, so nothing else is affected. The "vec5" art is injected by mods/m12-car/install_m12_logo.py.
EMB_CAVE_VA = 0x47cba9                                        # 64-byte .text zero run
EMB_ATKO_VA = 0x4a9418                                       # the "tko" prefix string (off_409F38[81])
# hook right after the prefix pointer is read: 'mov ecx,[esp+eax]; push ecx; push aS5("%s5")'
EMB_PAT = bytes([0x8B,0x0C,0x04,0x51,0x68,0xE8,0x94,0x4A,0x00])
def _m12_emblem(d):
    i = d.find(EMB_PAT); ecf = v2f(d, EMB_CAVE_VA)
    if not (i >= 0 and d.find(EMB_PAT, i+1) < 0):
        if i < 0 and bytes(d[ecf:ecf+3]) == b"\x8B\x0C\x04": print("  m12-emblem: already installed"); return
        raise SystemExit("m12-emblem: hook pattern not uniquely found (%d)" % d.count(EMB_PAT))
    hook_va = f2v(d, i); back_va = f2v(d, i+9)        # i -> mov ecx,[esp+eax]; i+9 -> after push aS5
    aS5 = struct.unpack_from("<I", d, i+5)[0]         # "%s5"
    dbf = (struct.unpack_from("<I", d, d.find(CD_PAT)-4)[0] - 6) - 0x36  # byte_512DBF = byte_512DF5 - 0x36
    # ecx = the car's emblem prefix pointer. Replace it with "vec" ONLY when byte_512DBF == 15 (the
    # selected car is the M12 -- live-confirmed: emblem build has dbf=15, the knockout badge has dbf=7)
    # AND the prefix is "tko" (only the M12 emblem produces it). So the knockout mode badge is untouched.
    C = EMB_CAVE_VA; cave = bytearray()
    cave += bytes([0x8B,0x0C,0x04])                                      # mov ecx,[esp+eax] (re-read prefix)
    cave += bytes([0x80,0x3D]) + struct.pack("<I", dbf) + bytes([0x0F])  # cmp byte[512DBF],0x0F (M12 car?)
    cave += bytes([0x75,0x0D])                                           # jne .stock
    cave += bytes([0x81,0xF9]) + struct.pack("<I", EMB_ATKO_VA)          # cmp ecx, aTko
    cave += bytes([0x75,0x05])                                           # jne .stock
    cave += bytes([0xB9]) + struct.pack("<I", C+36)                      # mov ecx, aVec
    cave += bytes([0x51])                                                # .stock: push ecx  (displaced)
    cave += bytes([0x68]) + struct.pack("<I", aS5)                       # push aS5          (displaced)
    jj = len(cave); cave += bytes([0xE9,0,0,0,0])                        # jmp back (after push aS5)
    struct.pack_into("<i", cave, jj+1, back_va - (C + jj + 5))
    cave += b"vec\x00"                                                   # aVec string (@ C+36)
    if bytes(d[ecf:ecf+len(cave)]) not in (b"\x00"*len(cave), bytes(cave)):
        raise SystemExit("m12-emblem cave @0x%x not free (%s)" % (C, d[ecf:ecf+len(cave)].hex()))
    d[ecf:ecf+len(cave)] = cave
    d[i:i+9] = bytes([0xE9]) + struct.pack("<i", C - (hook_va+5)) + bytes([0x90]*4)
    print("  m12-emblem: car15 emblem tko5 -> vec5 (hook @0x%x, cave @0x%x %dB)" % (hook_va, C, len(cave)))

def _audio_entryA():
    return bytes([0xE9]) + struct.pack("<i", AUDIO_CODEA_VA - (AUDIO_SA_VA + 5))   # 5B == 4B mov + push
def _audio_entryB():
    e = bytes([0xE9]) + struct.pack("<i", _audio_codeB_va() - (AUDIO_SB_VA + 5))
    return e + bytes([0x90]) * (len(AUDIO_SB_OLD) - len(e))   # pad to 7B

def _secs(d):
    pe = struct.unpack_from("<I", d, 0x3c)[0]
    nsec = struct.unpack_from("<H", d, pe+6)[0]; opt = struct.unpack_from("<H", d, pe+20)[0]
    ib = struct.unpack_from("<I", d, pe+24+28)[0]; so = pe+24+opt; out = []
    for i in range(nsec):
        e = so+i*40; vs, va, rs, ptr = struct.unpack_from("<IIII", d, e+8)
        out.append((ib+va, vs, ptr, rs))
    return out
def v2f(d, va):
    for sva, vs, ptr, rs in _secs(d):
        if sva <= va < sva+max(vs, rs): return ptr+(va-sva)
    raise SystemExit("VA 0x%x not mapped" % va)
def f2v(d, fo):
    for sva, vs, ptr, rs in _secs(d):
        if ptr <= fo < ptr+rs: return sva+(fo-ptr)
    raise SystemExit("file off 0x%x not mapped" % fo)

def _state(d):
    lf = v2f(d, LOADER_VA)
    if d[lf] != 0xBB: raise SystemExit("loader @0x%x not 'MOV EBX,imm32'" % LOADER_VA)
    imm = struct.unpack_from("<I", d, lf+1)[0]
    sf = v2f(d, SLOT15_VA); slot = bytes(d[sf:sf+8])
    cf = v2f(d, CAVE_VA); cave = bytes(d[cf:cf+len(STR16)])
    gf = v2f(d, GATE_VA)
    if d[gf:gf+2] != b"\x83\xfd": raise SystemExit("gate @0x%x not 'CMP EBP,imm8' (%s)" % (GATE_VA, d[gf:gf+2].hex()))
    gate = d[gf+2]
    return imm, slot, cave, gate

def apply(path: Path):
    d = bytearray(path.read_bytes())
    imm, slot, cave, gate = _state(d)
    guard_done = bytes(d[v2f(d, GUARD_SITE_VA):v2f(d, GUARD_SITE_VA)+6]) == _guard_entry()
    speed_done = all(d[v2f(d, g)] == 0x10 for g in SPEED_GATE_VAS)
    inertia_done = bytes(d[v2f(d, INERTIA_SITE_VA):v2f(d, INERTIA_SITE_VA)+INERTIA_SITE_LEN]) == _inertia_entry()
    hudg_done = bytes(d[v2f(d, HUDG_SITE_VA):v2f(d, HUDG_SITE_VA)+HUDG_SITE_LEN]) == _hudg_new()
    audio_done = bytes(d[v2f(d, AUDIO_SA_VA):v2f(d, AUDIO_SA_VA)+len(AUDIO_SA_OLD)]) == _audio_entryA()
    vcap_done = bytes(d[v2f(d, VCAP_F_VA):v2f(d, VCAP_F_VA)+len(_vcap_blob())]) == _vcap_blob()
    if (imm == CAVE_VA and slot == SLOT15_NEW and cave == STR16 and gate == 0x10
            and guard_done and speed_done and inertia_done and hudg_done and audio_done and vcap_done):
        print("already patched (16-car select, slot 15 = M12, gate + null-guard + fly-fix + inertia-fix + hud-glyph-fix + m12-audio + topspeed-cap)"); return
    if imm not in (LOADER_OLD_IMM, CAVE_VA):
        raise SystemExit("loader imm @0x%x = 0x%x (expected 0x%x)" % (LOADER_VA, imm, LOADER_OLD_IMM))
    if slot not in (SLOT15_OLD, SLOT15_NEW):
        raise SystemExit("slot 15 @0x%x = %r (expected 'CITR')" % (SLOT15_VA, slot))
    if gate not in (GATE_OLD, 0x10):
        raise SystemExit("gate imm @0x%x = 0x%x (expected 0x%x)" % (GATE_VA, gate, GATE_OLD))
    # sanity: the stock 15-char string is where we expect
    s15f = v2f(d, STR15_VA)
    if d[s15f:s15f+4] != b"\x60\x00\x61\x00":
        raise SystemExit("15-char list string not at 0x%x" % STR15_VA)
    cf = v2f(d, CAVE_VA)
    if d[cf:cf+len(STR16)] not in (b"\x00"*len(STR16), STR16):
        raise SystemExit("cave @0x%x not free" % CAVE_VA)
    bak = path.with_suffix(path.suffix + ".rosterbak")
    if not bak.exists(): shutil.copyfile(path, bak)
    d[cf:cf+len(STR16)] = STR16                              # 1. 16-entry list string in the cave
    struct.pack_into("<I", d, v2f(d, LOADER_VA)+1, CAVE_VA)  # 2. repoint a9d=3 loader -> cave
    sf = v2f(d, SLOT15_VA); d[sf:sf+8] = SLOT15_NEW          # 3. carType 15 code "CITR" -> "MCF1"
    d[v2f(d, GATE_VA)+2] = 0x10                              # 4. code-table gate cmp,0Fh -> 0x10
    gsf = v2f(d, GUARD_SITE_VA); gcave = _guard_cave()       # 5. null-guard the resource finder
    if bytes(d[gsf:gsf+6]) not in (GUARD_SITE_OLD, _guard_entry()):
        raise SystemExit("guard site @0x%x unexpected (%s)" % (GUARD_SITE_VA, d[gsf:gsf+6].hex()))
    gcf = v2f(d, GUARD_CAVE_VA)
    if bytes(d[gcf:gcf+len(gcave)]) not in (b"\x00"*len(gcave), gcave):
        raise SystemExit("guard cave @0x%x not free" % GUARD_CAVE_VA)
    d[gcf:gcf+len(gcave)] = gcave
    d[gsf:gsf+6] = _guard_entry()
    ctf = v2f(d, COLOR_TABLE_VA)                             # 6. colour: car15 picker = {base 144, cnt 6}
    d[ctf+COLOR_DST_CAR*2]   = 144                           #    the 6 authentic Vector M12 factory paints,
    d[ctf+COLOR_DST_CAR*2+1] = 6                             #    baked into mclaren_ext_palette[144..149]
    dco = _dllchar_off(d)                                    # 7. disable ASLR -> fixed base 0x400000
    dc = struct.unpack_from("<H", d, dco)[0]
    struct.pack_into("<H", d, dco, dc & ~0x40)
    _make_text_writable(d)                                   # 7b. .text writable (m12 cap routine's PREV)
    scf = v2f(d, SEED_CMP_VA)                                # 8. colour: seed car15 live slot (loop->16)
    if bytes(d[scf:scf+2]) != b"\x83\xf8":
        raise SystemExit("seed cmp @0x%x not 'cmp eax,imm8' (%s)" % (SEED_CMP_VA, d[scf:scf+2].hex()))
    if d[scf+2] in (0x0f, 0x10):
        d[scf+2] = 0x10
    pgf = v2f(d, PHYS_GATE_VA)                               # 8b. race physics: carType15 -> m12.dat
    if bytes(d[pgf-2:pgf]) != b"\x83\x38":
        raise SystemExit("phys gate @0x%x not 'cmp [eax],imm8' (%s)" % (PHYS_GATE_VA, d[pgf-2:pgf].hex()))
    if d[pgf] in (0x0f, 0x10):
        d[pgf] = 0x10
    else:
        raise SystemExit("phys gate imm @0x%x unexpected 0x%02x" % (PHYS_GATE_VA, d[pgf]))
    # 8c. FLY-ON-TOUCH: give carType 15 the McLaren's per-car reference speed + let the 3 guarded
    #     physics readers (force gate / telemetry / speed clamp) include it instead of skipping it.
    stf = v2f(d, SPEED_TABLE_VA)
    src = bytes(d[stf+SPEED_SRC_CAR*4:stf+SPEED_SRC_CAR*4+4])
    d[stf+SPEED_DST_CAR*4:stf+SPEED_DST_CAR*4+4] = src       # copy car0 -> car15 (tracks the donor)
    sgok = 0
    for gva in SPEED_GATE_VAS:
        gf = v2f(d, gva)
        if d[gf-2] != 0x83 or (d[gf-1] & 0xf8) != 0xf8:
            raise SystemExit("speed gate @0x%x not 'cmp reg,imm8' (%s)" % (gva, bytes(d[gf-2:gf+1]).hex()))
        if d[gf] in (0x0f, 0x10):
            d[gf] = 0x10; sgok += 1
        else:
            raise SystemExit("speed gate imm @0x%x unexpected 0x%02x" % (gva, d[gf]))
    print("  fly-on-touch: speed table car15 <- car0 (0x%x); raised %d/3 carType<15 physics guards -> 16"
          % (struct.unpack("<I", src)[0], sgok))
    # 8d. INVERSE-MASS/INERTIA FIX (the actual fly cause): detour FUN_00462853 entry -> cave that
    #     rewrites car15's +b4/b8/f4/f8/fc to the McLaren's values every per-car update.
    isf = v2f(d, INERTIA_SITE_VA); icave = _inertia_cave()
    if bytes(d[isf:isf+INERTIA_SITE_LEN]) not in (INERTIA_SITE_OLD, _inertia_entry()):
        raise SystemExit("inertia site @0x%x unexpected (%s)" % (INERTIA_SITE_VA, d[isf:isf+INERTIA_SITE_LEN].hex()))
    icf = v2f(d, INERTIA_CAVE_VA)
    if bytes(d[icf:icf+len(icave)]) not in (b"\x00"*len(icave), icave):
        raise SystemExit("inertia cave @0x%x not free (%s)" % (INERTIA_CAVE_VA, d[icf:icf+len(icave)].hex()))
    d[icf:icf+len(icave)] = icave
    d[isf:isf+INERTIA_SITE_LEN] = _inertia_entry()
    print("  inertia-fix: detour @0x%x -> cave @0x%x (%dB); car15 inverse-mass/inertia -> McLaren each update"
          % (INERTIA_SITE_VA, INERTIA_CAVE_VA, len(icave)))
    # 8e. HUD GLYPH-INDEX GUARD: widen FUN_00479ec7's "cd4 == -1 -> skip" guard to "unsigned > 0x3F ->
    #     skip", so the M12's corrupted glyph index (0xFFFF0?FF) is rejected instead of drawn (= the
    #     HUD vanish/garble/crash per colour). -1 still skips; valid 0..0x3F still draw. In-place, 8B.
    hgf = v2f(d, HUDG_SITE_VA)
    if bytes(d[hgf:hgf+HUDG_SITE_LEN]) not in (HUDG_SITE_OLD, _hudg_new()):
        raise SystemExit("hud-glyph site @0x%x unexpected (%s)" % (HUDG_SITE_VA, d[hgf:hgf+HUDG_SITE_LEN].hex()))
    d[hgf:hgf+HUDG_SITE_LEN] = _hudg_new()
    print("  hud-glyph-fix: guard @0x%x 'cd4==-1' -> 'unsigned cd4>0x3F' (rejects car15 garbage glyph index)"
          % HUDG_SITE_VA)
    # 8f. M12 ENGINE AUDIO: redirect carType 15's player/opponent engine code to "sM12"/"oM12".
    acf = v2f(d, AUDIO_CAVE_VA); acave = _audio_cave()
    if bytes(d[acf:acf+len(acave)]) not in (b"\x00"*len(acave), acave):
        raise SystemExit("audio cave @0x%x not free (%s)" % (AUDIO_CAVE_VA, d[acf:acf+len(acave)].hex()))
    saf = v2f(d, AUDIO_SA_VA); sbf = v2f(d, AUDIO_SB_VA)
    if bytes(d[saf:saf+len(AUDIO_SA_OLD)]) not in (AUDIO_SA_OLD, _audio_entryA()):
        raise SystemExit("audio site A @0x%x unexpected (%s)" % (AUDIO_SA_VA, d[saf:saf+len(AUDIO_SA_OLD)].hex()))
    if bytes(d[sbf:sbf+len(AUDIO_SB_OLD)]) not in (AUDIO_SB_OLD, _audio_entryB()):
        raise SystemExit("audio site B @0x%x unexpected (%s)" % (AUDIO_SB_VA, d[sbf:sbf+len(AUDIO_SB_OLD)].hex()))
    d[acf:acf+len(acave)] = acave
    d[saf:saf+len(AUDIO_SA_OLD)] = _audio_entryA()
    d[sbf:sbf+len(AUDIO_SB_OLD)] = _audio_entryB()
    print("  m12-audio: carType15 engine -> sM12/oM12 (player @0x%x, opponent @0x%x; cave @0x%x %dB)"
          % (AUDIO_SA_VA, AUDIO_SB_VA, AUDIO_CAVE_VA, len(acave)))
    # 8g. M12 TOP-SPEED CAP: write the FPU cap routine; the inertia cave (installed above) CALLs it.
    if len(icave) > (AUDIO_CAVE_VA - INERTIA_CAVE_VA):
        raise SystemExit("inertia cave (%dB, now with cap CALL) overruns audio cave @0x%x" % (len(icave), AUDIO_CAVE_VA))
    vblob = _vcap_blob(); vcf = v2f(d, VCAP_F_VA)
    if bytes(d[vcf:vcf+len(vblob)]) not in (b"\x00"*len(vblob), vblob):
        raise SystemExit("vcap cave @0x%x not free (%s)" % (VCAP_F_VA, d[vcf:vcf+len(vblob)].hex()))
    d[vcf:vcf+len(vblob)] = vblob
    print("  m12-topspeed-cap: carType15 velocity capped @%.0f mph (routine @0x%x %dB, called per-frame)"
          % (VCAP_MS*2.237, VCAP_CODE_VA, len(vblob)))
    # relocate the two per-car colour arrays. CRITICAL: the arrays are interleaved with a block of
    # menu-option value bytes (0x1114aa0 = an option, 0x1114ab0 = "slot car", etc.), so only the
    # INDEXED array accesses `[reg+disp32]` (render/seed/cycle) may move -- the DIRECT option accesses
    # `[disp32]`/moffs and the .data option-value pointers must stay, or every car's colour + the
    # transmission/menu toggles break. Classify by the ModRM/opcode byte just before the disp32.
    secs = _secs(d); tlo = thi = None
    for sva, vs, ptr, rs in secs:
        if sva <= 0x401000 < sva + max(vs, rs): tlo, thi = ptr, ptr + rs; break
    def _indexed(i):
        m = d[i-1]
        if m in (0xa0, 0xa1, 0xa2, 0xa3): return False       # moffs -> direct
        if (m & 0xC0) == 0x80 and (m & 7) != 4: return True  # [reg+disp32] -> indexed
        if (m & 0xC0) == 0x00 and (m & 7) == 5: return False # [disp32] -> direct
        mm = d[i-2]
        if (mm & 0xC7) == 0x84: return True                  # SIB [base+idx+disp32]
        if (mm & 0xC7) == 0x04 and (m & 7) == 5: return True # SIB [idx*s+disp32]
        return None                                          # unclear
    reloc = skip = 0; unclear = []
    for sym, base, basem1 in (ARR_RELOC if RELOCATE_ARRAYS else []):
        new = map_symbol_va(path, sym)
        for old, tgt in ((base, new), (basem1, new - 1)):
            oldb = struct.pack("<I", old); newb = struct.pack("<I", tgt)
            i = tlo
            while True:
                i = d.find(oldb, i)
                if i < 0 or i >= thi: break
                r = _indexed(i)
                if r is True: d[i:i+4] = newb; reloc += 1
                elif r is None: unclear.append(i)
                else: skip += 1
                i += 4
    if unclear:
        raise SystemExit("colour reloc: %d UNCLEAR refs (ModRM) @ %s" % (len(unclear), [hex(x) for x in unclear]))
    if RELOCATE_ARRAYS:
        print("  colour arrays: relocated %d indexed refs; left %d direct menu refs untouched" % (reloc, skip))
    else:
        print("  colour arrays: STOCK addresses (reloc disabled); car15 uses slot 0x1114ab0 (freed by flag reloc)")
    # relocate the two menu-flag bytes that alias car15's colour slots (frees 0x1114ab0/0x1114acb).
    # Bound the exact-dword replace to .text+.data so we never touch .reloc/headers by coincidence.
    flo = v2f(d, 0x401000); fhi = v2f(d, 0x4b8bff) + 1
    seg = bytearray(d[flo:fhi]); freloc = 0
    for sym, oldaddr in FLAG_RELOC:
        new = map_symbol_va(path, sym)
        oldb = struct.pack("<I", oldaddr); newb = struct.pack("<I", new)
        cnt = seg.count(oldb)
        if cnt == 0:
            raise SystemExit("flag reloc: 0x%x dword not found in .text/.data (already moved?)" % oldaddr)
        seg = bytearray(seg.replace(oldb, newb)); freloc += cnt
    d[flo:fhi] = seg
    print("  menu flags: relocated %d refs -> fresh .bss (slot-car etc. off car15 colour slots)" % freloc)
    if WIRE_CARD:                                            # 9. preview card: slot 15 -> "carg" cave
        csf = v2f(d, CARD_STR_VA)
        if bytes(d[csf:csf+len(CARD_STR)]) not in (b"\x00"*len(CARD_STR), CARD_STR):
            raise SystemExit("card-string cave @0x%x not free" % CARD_STR_VA)
        d[csf:csf+len(CARD_STR)] = CARD_STR
        for slot in CARD_SLOT_VAS:
            sf = v2f(d, slot); cur = struct.unpack_from("<I", d, sf)[0]
            if cur not in (0, CARD_STR_VA):
                raise SystemExit("card slot @0x%x not null (0x%x)" % (slot, cur))
            struct.pack_into("<I", d, sf, CARD_STR_VA)
    # 10. M12 LOD fix: carType 15 always renders its high mesh (far LOD was a leftover Ferrari F50).
    lod_hits = _lod_find(d); lcf = v2f(d, LOD_CAVE_VA)
    if len(lod_hits) == 1:
        store_fo = lod_hits[0]; hook_va = f2v(d, store_fo); lcave = _lod_cave(hook_va + 7)
        if LOD_CAVE_VA + len(lcave) > LOD_CAVE_END:
            raise SystemExit("LOD cave (%dB) overruns the 0x%x cave run" % (len(lcave), LOD_CAVE_END))
        if bytes(d[lcf:lcf+len(lcave)]) not in (b"\x00"*len(lcave), lcave):
            raise SystemExit("LOD cave @0x%x not free (%s)" % (LOD_CAVE_VA, d[lcf:lcf+len(lcave)].hex()))
        d[lcf:lcf+len(lcave)] = lcave
        d[store_fo:store_fo+7] = _lod_entry(hook_va)
        print("  m12-lod-fix: carType15 forced to LOD0 (hook @0x%x, cave @0x%x %dB)"
              % (hook_va, LOD_CAVE_VA, len(lcave)))
    elif len(lod_hits) == 0 and bytes(d[lcf:lcf+6]) == b"\x8B\x85\x1C\x02\x00\x00":
        print("  m12-lod-fix: already installed")
    else:
        raise SystemExit("LOD hook: expected exactly 1 store site, found %d" % len(lod_hits))
    # 11. Class-D Tombstone colour: carType-13 opponents -> purple (colorIdx 24).
    ti = d.find(TOMB_PAT); tcf = v2f(d, TOMB_CAVE_VA)
    if ti >= 0 and d.find(TOMB_PAT, ti+1) < 0:
        hook_va = f2v(d, ti); tcave = _tomb_cave(hook_va, TOMB_CAVE_VA)
        if bytes(d[tcf:tcf+len(tcave)]) not in (b"\x00"*len(tcave), tcave):
            raise SystemExit("tomb cave @0x%x not free (%s)" % (TOMB_CAVE_VA, d[tcf:tcf+len(tcave)].hex()))
        d[tcf:tcf+len(tcave)] = tcave
        d[ti:ti+5] = _tomb_entry(hook_va, TOMB_CAVE_VA)
        print("  m12-tombstone-colour: carType13 Class-D opponents -> purple idx24 (hook @0x%x, cave @0x%x %dB)"
              % (hook_va, TOMB_CAVE_VA, len(tcave)))
    elif ti < 0 and bytes(d[tcf:tcf+4]) == b"\x83\x7B\xF4\x0D":
        print("  m12-tombstone-colour: already installed")
    else:
        raise SystemExit("tomb hook: bonus_cfg_colour head not uniquely found (%s)" % ("0" if ti < 0 else ">1"))
    # 11b. M12 5-speed gearbox cave (tail of the tomb zero run); the inertia cave CALLs it, it tail-jmps
    #      into the top-speed cave. Drops McLaren's 4th -> 5 coherent gears, no hunt, tops ~190.
    gcf = v2f(d, GEARBOX_CAVE_VA); gcave = _gearbox_cave()
    if GEARBOX_CAVE_VA + len(gcave) > GEARBOX_RUN_END:
        raise SystemExit("gearbox cave (%dB) overruns the tomb zero run (end 0x%x)" % (len(gcave), GEARBOX_RUN_END))
    if bytes(d[gcf:gcf+len(gcave)]) not in (b"\x00"*len(gcave), gcave):
        raise SystemExit("gearbox cave @0x%x not free (%s)" % (GEARBOX_CAVE_VA, d[gcf:gcf+len(gcave)].hex()))
    d[gcf:gcf+len(gcave)] = gcave
    print("  m12-5speed: McLaren box minus 4th -> 5 gears (cave @0x%x %dB, called from inertia cave)"
          % (GEARBOX_CAVE_VA, len(gcave)))
    # 13. M12 dashboard emblem: car 15 shows a VECTOR wordmark (vec5) instead of the knockout tko5.
    #     (runs before step 12: it reads CD_PAT to locate byte_512DF5, which _cd_badge then overwrites.)
    _m12_emblem(d)
    # 12. Class-D menu badge: wire Class D to its own D5/Dd badge (instead of showing Class C's).
    _cd_badge(d)
    path.write_bytes(d)
    print("patched: a9d=3 list string -> 16 entries (cave 0x%x); slot 15 'CITR' -> 'MCF1'; gate -> 0x10" % CAVE_VA)
    status(path)

def revert(path: Path):
    bak = path.with_suffix(path.suffix + ".rosterbak")
    if not bak.exists(): print("no backup (%s)" % bak.name); return
    shutil.copyfile(bak, path); print("reverted from %s" % bak.name)

def status(path: Path):
    d = path.read_bytes()
    imm, slot, cave, gate = _state(d)
    print("  a9d=3 list loader -> 0x%x (%s)" % (imm, "16-car cave" if imm == CAVE_VA else "stock 15-car"))
    print("  cave string installed: %s" % (cave == STR16))
    print("  code table slot 15: %r" % slot)
    print("  code-table gate cmp imm: 0x%x (%s)" % (gate, "raised->16" if gate == 0x10 else "stock 15"))
    gd = bytes(d[v2f(d, GUARD_SITE_VA):v2f(d, GUARD_SITE_VA)+6]) == _guard_entry()
    print("  resource-finder null-guard: %s" % ("installed" if gd else "not installed"))
    ctf = v2f(d, COLOR_TABLE_VA)
    c15 = d[ctf+COLOR_DST_CAR*2:ctf+COLOR_DST_CAR*2+2]
    print("  car15 colour {base,count}: {%d,%d} (%s)"
          % (c15[0], c15[1], "forced single colour" if c15[1] == 0 else "picker"))
    aslr = (struct.unpack_from("<H", d, _dllchar_off(d))[0] & 0x40) != 0
    print("  ASLR (dynamic base): %s" % ("ON (BUG: raw ptrs break)" if aslr else "OFF (fixed base 0x400000)"))
    seed = d[v2f(d, SEED_CMP_VA)+2]
    print("  colour seed loop bound: 0x%02x (%s)" % (seed, "car15 seeded" if seed == 0x10 else "stock 15"))
    pg = d[v2f(d, PHYS_GATE_VA)]
    print("  race physics gate (carType15 base .dat): 0x%02x (%s)"
          % (pg, "m12.dat (own physics)" if pg == 0x10 else "STRD.dat (generic!)"))
    stf = v2f(d, SPEED_TABLE_VA)
    s15 = struct.unpack_from("<I", d, stf+SPEED_DST_CAR*4)[0]
    s0  = struct.unpack_from("<I", d, stf+SPEED_SRC_CAR*4)[0]
    guards = [d[v2f(d, g)] for g in SPEED_GATE_VAS]
    print("  fly-on-touch (speed table car15 + 3 guards): car15=0x%x (car0=0x%x, %s); guards=%s (%s)"
          % (s15, s0, "matched" if s15 == s0 and s15 else "MISSING",
             [hex(x) for x in guards], "all raised" if all(g == 0x10 for g in guards) else "stock"))
    idone = bytes(d[v2f(d, INERTIA_SITE_VA):v2f(d, INERTIA_SITE_VA)+INERTIA_SITE_LEN]) == _inertia_entry()
    icf = v2f(d, INERTIA_CAVE_VA); icok = bytes(d[icf:icf+len(_inertia_cave())]) == _inertia_cave()
    print("  inertia-fix (car15 inverse-mass/inertia detour @0x%x): %s%s"
          % (INERTIA_SITE_VA, "installed" if idone else "NOT installed",
             "" if (not idone or icok) else " (WARNING: cave mismatch)"))
    hgdone = bytes(d[v2f(d, HUDG_SITE_VA):v2f(d, HUDG_SITE_VA)+HUDG_SITE_LEN]) == _hudg_new()
    print("  hud-glyph-fix (car15 garbage glyph-index guard @0x%x): %s"
          % (HUDG_SITE_VA, "installed" if hgdone else "NOT installed"))
    adone = bytes(d[v2f(d, AUDIO_SA_VA):v2f(d, AUDIO_SA_VA)+len(AUDIO_SA_OLD)]) == _audio_entryA()
    acf = v2f(d, AUDIO_CAVE_VA); acok = bytes(d[acf:acf+len(_audio_cave())]) == _audio_cave()
    print("  m12-audio (car15 engine -> sM12/oM12 @0x%x): %s%s"
          % (AUDIO_SA_VA, "installed" if adone else "NOT installed",
             "" if (not adone or acok) else " (WARNING: cave mismatch)"))
    vdone = bytes(d[v2f(d, VCAP_F_VA):v2f(d, VCAP_F_VA)+len(_vcap_blob())]) == _vcap_blob()
    print("  m12-topspeed-cap (car15 velocity cap @%.0f mph, routine @0x%x): %s"
          % (VCAP_MS*2.237, VCAP_CODE_VA, "installed" if vdone else "NOT installed"))
    if RELOCATE_ARRAYS:
        relocated = all(d.count(struct.pack("<I", base)) == 0 for _s, base, _bm1 in ARR_RELOC)
        print("  colour arrays relocated: %s (no stock base refs remain)" % relocated)
    else:
        n = sum(d.count(struct.pack("<I", base)) for _s, base, _bm1 in ARR_RELOC)
        print("  colour arrays: STOCK (reloc disabled); %d stock base refs intact" % n)
    fmoved = all(d.count(struct.pack("<I", a)) == 0 for _s, a in FLAG_RELOC)
    print("  menu-flag reloc (0x1114ab0/acb -> .bss; car15 colour slots freed): %s" % fmoved)
    slots = [hex(struct.unpack_from("<I", d, v2f(d, s))[0]) for s in CARD_SLOT_VAS]
    print("  preview card wiring: %s (slot ptrs=%s)" % ("ON" if WIRE_CARD else "OFF", slots))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", nargs="?", default="status", choices=("apply", "revert", "status"))
    ap.add_argument("--exe", type=Path, default=DEFAULT_EXE)
    a = ap.parse_args()
    if not a.exe.exists(): print("ERROR: exe not found: %s" % a.exe, file=sys.stderr); return 1
    {"apply": apply, "revert": revert, "status": status}[a.action](a.exe)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
