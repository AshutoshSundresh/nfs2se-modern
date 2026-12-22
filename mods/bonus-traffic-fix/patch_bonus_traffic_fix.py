#!/usr/bin/env python3
"""Stop ambient TRAFFIC from rendering as glitched bonus cars in full-grid bonus / Class-D races.

The bonus-ai-cars feature installs three car-id clamps that, when a bonus/Class-D opponent is
selected (byte_512DF5 in 16-19), remap "unsupported" car ids to a round-robin bonus car so the
grid builder can't load a garbage id and crash. The threshold was `id >= 0x10` (16). That is wrong:
the game's REAL ambient-traffic cars use ids ~18-36, which are perfectly loadable (they load fine in
normal races) -- so the clamp was also catching the traffic and turning it into bonus cars.

Live trace of a full-grid Class-D race (via the config-builder clamp) showed the actual ids:
  real cars/traffic: 0x00-0x0e, 0x12-0x20 (18-32)   <- must load as themselves
  genuine garbage  : 0x49,0x4a,0x4c,0x62,0x7f,0x10000  (>=73, the OOB Class-D roster reads)
There is a wide gap between the two. Raising every clamp's threshold from 0x10 to 0x40 (64) makes
them clamp ONLY the high garbage (so Class D still can't crash) while all real cars -- player,
opponents, bonus cars, and ambient traffic -- pass through as themselves.

Four 1-byte edits (0x10 -> 0x40), each signature-located (code shifts between rebuilds, never VA),
all size-neutral so no post-build patch addresses move:
  A  FUN_00450a12 full-grid grid builder   cmp edx,0x10   (52 8B 10 83 FA 10 ...)
  B  FUN_00451002 one-opponent grid builder cmp edx,0x10 x2 (bonus + Class-D branches)
  C  FUN_0045be3a config builder            cmp eax,0x10   (83 F8 10 ...)

Whole-exe backup .btfbak. Idempotent. Run post-build.

    python mods/bonus-traffic-fix/patch_bonus_traffic_fix.py [apply|revert|status] [--exe <path>]
"""
from __future__ import annotations
import sys, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DEF_EXE = ROOT / "Need For Speed II SE" / "nfs2se-modern.exe"
BAK = ".btfbak"

OLD, NEW = 0x10, 0x40
_ = None  # wildcard (rebuild-variable byte)

# (label, masked signature, index-of-threshold-byte-within-match)
EDITS = [
    # A: full-grid grid builder -- gate + body `push edx; mov edx,[eax]; cmp edx,0x10; jb; push eax; call`
    ("clamp A (full-grid)",
     [0x80,0x3D,0xD5,0x4A,0x11,0x01,0x10,0x72,_,0x80,0x3D,0xD5,0x4A,0x11,0x01,0x13,0x77,_,
      0x52,0x8B,0x10,0x83,0xFA,_,0x72,_,0x50,0xE8], 23),
    # C: config builder -- gate + `cmp eax,0x10; jb`
    ("clamp C (config builder)",
     [0x80,0x3D,0xD5,0x4A,0x11,0x01,0x10,0x72,_,0x80,0x3D,0xD5,0x4A,0x11,0x01,0x13,0x77,_,
      0x83,0xF8,_,0x72], 20),
    # B bonus branch -- `...je classd; je classd; cmp edx,0x10; jb`
    ("clamp B (one-opponent, bonus branch)",
     [0x52,0x8B,0x10,0x80,0x3D,0xD5,0x4A,0x11,0x01,0x13,0x74,_,0x80,0x3D,0x22,0x4C,0x11,0x01,0x13,0x74,_,
      0x83,0xFA,_,0x72], 23),
    # B Class-D branch -- `jmp rr; cmp edx,0x10; jb; push eax; call`
    ("clamp B (one-opponent, Class-D branch)",
     [0xEB,0x05,0x83,0xFA,_,0x72,0x0B,0x50,0xE8], 4),
]


def _find_masked(d, pat, label):
    n = len(pat)
    hits = []
    for i in range(len(d) - n + 1):
        if all(b is None or d[i + j] == b for j, b in enumerate(pat)):
            hits.append(i)
            if len(hits) > 1:
                break
    if not hits:
        raise SystemExit("bonus-traffic-fix: signature not found for '%s'" % label)
    if len(hits) > 1:
        raise SystemExit("bonus-traffic-fix: signature not unique for '%s'" % label)
    return hits[0]


def apply(exe):
    raw = bytearray(exe.read_bytes())
    # idempotency / sanity pass
    targets = []
    done = 0
    for label, sig, idx in EDITS:
        at = _find_masked(raw, sig, label) + idx
        cur = raw[at]
        if cur == NEW:
            done += 1
            continue
        if cur != OLD:
            raise SystemExit("bonus-traffic-fix: '%s' unexpected byte 0x%02x (want 0x%02x)" % (label, cur, OLD))
        targets.append((label, at))
    if done == len(EDITS):
        print("bonus-traffic-fix: already patched"); return
    bak = exe.with_suffix(exe.suffix + BAK)
    if not bak.exists():
        bak.write_bytes(bytes(raw))
    for label, at in targets:
        raw[at] = NEW
        print("bonus-traffic-fix: %-40s @0x%06x  0x%02x -> 0x%02x" % (label, _va(exe, at) or at, OLD, NEW))
    exe.write_bytes(bytes(raw))
    print("bonus-traffic-fix: patched %s (traffic ids now load as real cars; only garbage >=64 clamped)" % exe.name)


def _va(exe, off):
    # best-effort file-offset -> VA for the log line (nfs2se-modern: .text file_off==VA-0x400000+? )
    return None  # printed as raw offset; not needed for correctness


def revert(exe):
    bak = exe.with_suffix(exe.suffix + BAK)
    if bak.exists():
        shutil.move(str(bak), str(exe)); print("bonus-traffic-fix: reverted from .btfbak")
    else:
        print("bonus-traffic-fix: no .btfbak (nothing to revert)")


def status(exe):
    raw = bytearray(exe.read_bytes())
    n = sum(1 for label, sig, idx in EDITS if raw[_find_masked(raw, sig, label) + idx] == NEW)
    print("bonus-traffic-fix: %d/%d thresholds raised" % (n, len(EDITS)))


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
