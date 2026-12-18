#!/usr/bin/env python3
"""Replace the Vector M12's showcase narration (group 12 = clips 120..123 in ENGLISH.VIV).

The showcase plays a spoken car description on entry, selected BY SHOWCASE INDEX from ENGLISH.VIV
(an EA BIGF archive of EA-XA ADPCM "BNKl" voice clips named gg s: group gg = showcase index, segment s).
The M12 is showcase index 12 -> group 12 -> clips 120,121,122,123, a group no stock car uses (the M12
is the only index-12 car), so we simply swap those four clips for the M12's own narration -- no exe
change, no repoint. Source audio: mods/m12-car/reference/narration/vectorm12/0{1..4}.mp3 (actually WAV,
24 kHz mono 16-bit). The game narration carries no sample-rate field and plays at a fixed 22050 Hz, so
each clip is resampled 24000->22050 and re-encoded to EA-XA to match the stock clips exactly.

    python mods/m12-car/install_m12_narration.py [apply|revert|status]
"""
from __future__ import annotations
import struct, sys, wave
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
VIV = ROOT / "Need For Speed II SE" / "FEDATA" / "PC" / "AUDIO" / "ENGLISH" / "ENGLISH.VIV"
SRC = HERE / "reference" / "narration" / "vectorm12"
SRCS = {"120": SRC / "01.mp3", "121": SRC / "02.mp3", "122": SRC / "03.mp3", "123": SRC / "04.mp3"}
RATE = 22050
BAK = ".vivbak"
COEF = [(0, 0), (240, 0), (460, -208), (392, -220)] + [(0, 0)] * 12


# ---------- BIGF archive ----------
def parse_viv(d):
    assert d[:4] == b"BIGF", "not BIGF"
    total, n, hdr = struct.unpack(">III", d[4:16])
    o = 16; ents = []
    for _ in range(n):
        off, sz = struct.unpack(">II", d[o:o + 8]); o += 8
        j = d.index(b"\0", o); name = d[o:j].decode("latin1"); o = j + 1
        ents.append([name, off, sz])
    return ents, hdr

def build_viv(ents_data):
    # ents_data: list of (name, bytes) in order. Returns full BIGF archive bytes.
    n = len(ents_data)
    hdrsize = 16 + sum(8 + len(nm) + 1 for nm, _ in ents_data)
    dir_bytes = bytearray(); data_bytes = bytearray()
    cur = hdrsize
    if cur & 1: cur += 1                                   # 2-byte align (matches stock)
    first = cur
    for nm, blob in ents_data:
        dir_bytes += struct.pack(">II", cur, len(blob)) + nm.encode("latin1") + b"\0"
        # place at cur relative to data start
        pad = cur - (first + len(data_bytes))
        if pad: data_bytes += b"\0" * pad
        data_bytes += blob
        cur += len(blob)
        if cur & 1: cur += 1
    total = hdrsize + (first - hdrsize) + len(data_bytes)
    out = bytearray(b"BIGF") + struct.pack(">III", total, n, hdrsize) + dir_bytes
    assert len(out) == hdrsize, (len(out), hdrsize)
    out += b"\0" * (first - hdrsize) + data_bytes
    return bytes(out)


# ---------- EA-XA ADPCM ----------
def ea_xa_decode(data, nsamp):
    out = np.empty(nsamp, np.int16); oi = 0; h1 = h2 = 0; p = 0; L = len(data)
    while oi < nsamp and p < L:
        hdr = data[p]; p += 1; ci = (hdr >> 4) & 0xf; sh = (hdr & 0xf) + 8; c1, c2 = COEF[ci]
        for i in range(28):
            if oi >= nsamp or p + (i >> 1) >= L: break
            b = data[p + (i >> 1)]; nib = (b >> 4) if (i & 1) == 0 else (b & 0xf)
            if nib >= 8: nib -= 16
            s = (nib << 28) >> sh; pr = (s + c1 * h1 + c2 * h2) >> 8
            pr = 32767 if pr > 32767 else (-32768 if pr < -32768 else pr)
            out[oi] = pr; oi += 1; h2 = h1; h1 = pr
        p += 14
    return out[:oi]

def ea_xa_encode(pcm):
    pcm = pcm.astype(np.int64)
    data = bytearray(); h1 = h2 = 0
    for fs in range(0, len(pcm), 28):
        frame = pcm[fs:fs + 28]
        if len(frame) < 28:
            frame = np.concatenate([frame, np.zeros(28 - len(frame), np.int64)])
        best = None
        for ci in range(4):
            c1, c2 = COEF[ci]
            for shift in range(16):
                sh = shift + 8; H1 = h1; H2 = h2; err = 0; nibs = []
                shv = 28 - sh                                  # = 20 - shift
                half = (1 << (shv - 1)) if shv > 0 else 0
                for t in frame:
                    tgt = (int(t) << 8) - c1 * H1 - c2 * H2    # desired scaled residual
                    nib = (tgt + half) >> shv if shv >= 0 else tgt << (-shv)
                    if nib > 7: nib = 7
                    elif nib < -8: nib = -8
                    s = (nib << 28) >> sh
                    rec = (s + c1 * H1 + c2 * H2) >> 8
                    rec = 32767 if rec > 32767 else (-32768 if rec < -32768 else rec)
                    err += (rec - int(t)) ** 2
                    nibs.append(nib & 0xf); H2 = H1; H1 = rec
                if best is None or err < best[0]:
                    best = (err, ci, shift, nibs, H1, H2)
        _, ci, shift, nibs, h1, h2 = best
        data.append((ci << 4) | shift)
        for i in range(0, 28, 2):
            data.append((nibs[i] << 4) | nibs[i + 1])
    return bytes(data)


def load_wav_22050(path):
    w = wave.open(str(path), "rb")
    assert w.getnchannels() == 1 and w.getsampwidth() == 2, "need mono 16-bit"
    sr = w.getframerate(); nf = w.getnframes()
    pcm = np.frombuffer(w.readframes(nf), np.int16).astype(np.float64); w.close()
    if sr != RATE:                                             # linear resample
        n_out = int(round(len(pcm) * RATE / sr))
        xi = np.linspace(0, len(pcm) - 1, n_out)
        pcm = np.interp(xi, np.arange(len(pcm)), pcm)
    return np.clip(np.round(pcm), -32768, 32767).astype(np.int16)


def patch_nsamples(template_hdr, nsamples):
    """Return a copy of a 44-byte BNK header with the 0x85 (num-samples) TLV value replaced."""
    h = bytearray(template_hdr); pt = h.index(b"PT\0\0"); p = pt + 4
    while p < len(h):
        t = h[p]; p += 1
        if t == 0xff: break
        if t in (0xfc, 0xfd, 0xfe): continue
        ln = h[p]; p += 1
        if t == 0x85:
            nb = nsamples.to_bytes(ln, "big")                 # keep same length
            h[p:p + ln] = nb
            return bytes(h)
        p += ln
    raise SystemExit("no 0x85 num-samples tag in template header")


def build_clip(src_wav, template_bnk):
    pcm = load_wav_22050(src_wav)
    adpcm = ea_xa_encode(pcm)
    dataoff = 44
    hdr = patch_nsamples(template_bnk[:dataoff], len(pcm))
    return bytes(hdr) + adpcm, pcm


AUDIO = VIV.parent.parent            # FEDATA/PC/AUDIO ; every <LANG>/<LANG>.VIV gets the M12 narration


def _build_clips():
    """Build the 4 M12 BNK clips once (encode+verify), using any English clip header as template."""
    d = VIV.read_bytes(); ents, _ = parse_viv(d); by = {e[0]: e for e in ents}
    tmpl = d[by["000"][1]:by["000"][1] + 64]          # generic BNK/PT header template (same for all)
    clips = {}
    for nm, src in SRCS.items():
        clip, pcm = build_clip(src, tmpl)
        dec = ea_xa_decode(clip[44:], len(pcm))
        err = dec.astype(np.float64) - pcm[:len(dec)].astype(np.float64)
        snr = 10 * np.log10((pcm[:len(dec)].astype(np.float64) ** 2).mean() / max((err ** 2).mean(), 1e-9))
        print("  %s <- %s  %.1fs  %d bytes  roundtrip SNR %.1f dB" % (nm, src.name, len(pcm) / RATE, len(clip), snr))
        clips[nm] = clip
    return clips


def _repack(viv, clips):
    """Replace-or-add the M12 clips in one VIV; returns the new archive bytes."""
    raw = viv.read_bytes(); ents, _ = parse_viv(raw); names = [e[0] for e in ents]
    data = [(e[0], (clips[e[0]] if e[0] in clips else raw[e[1]:e[1] + e[2]])) for e in ents]
    add = [(nm, clips[nm]) for nm in sorted(clips) if nm not in names]
    if add:                                            # insert after "114" (end of car groups) if present
        pos = [i for i, (nm, _) in enumerate(data) if nm == "114"]
        ins = (pos[0] + 1) if pos else len(data)
        data = data[:ins] + add + data[ins:]
    out = build_viv(data); e2, _ = parse_viv(out)
    assert len(e2) == len(ents) + len(add)
    return out, len(add)


def apply():
    for nm, p in SRCS.items():
        if not p.exists(): raise SystemExit("missing narration source: %s" % p)
    clips = _build_clips()
    locked = []
    for viv in sorted(AUDIO.glob("*/*.VIV")):
        if viv.name.endswith(".new"): continue
        raw = viv.read_bytes(); out, nadd = _repack(viv, clips)
        viv.with_suffix(viv.suffix + ".new").write_bytes(out)
        try:
            bak = viv.with_suffix(viv.suffix + BAK)
            if not bak.exists(): bak.write_bytes(raw)
            viv.write_bytes(out); viv.with_suffix(viv.suffix + ".new").unlink()
            print("narration: %s %s group-12 (%d->%d bytes)" % (viv.name, "added" if nadd else "replaced", len(raw), len(out)))
        except PermissionError:
            locked.append(viv.name)
            print("narration: %s LOCKED -- staged %s.new" % (viv.name, viv.name))
    if locked:
        print("Close the game, then run: python mods/m12-car/install_m12_narration.py finalize")


def finalize():
    import shutil; done = 0
    for new in sorted(AUDIO.glob("*/*.VIV.new")):
        viv = new.with_suffix("")                      # drop .new -> .VIV
        bak = viv.with_suffix(viv.suffix + BAK)
        if viv.exists() and not bak.exists(): bak.write_bytes(viv.read_bytes())
        shutil.move(str(new), str(viv)); print("narration: finalized %s" % viv.name); done += 1
    if not done: print("narration: nothing staged")


def revert():
    import shutil; done = 0
    for bak in sorted(AUDIO.glob("*/*.VIV" + BAK)):
        viv = bak.with_suffix(""); shutil.move(str(bak), str(viv)); print("narration: reverted %s" % viv.name); done += 1
    if not done: print("narration: no .vivbak (nothing to revert)")


def status():
    for viv in sorted(AUDIO.glob("*/*.VIV")):
        print("narration: %-14s backup=%s" % (viv.name, viv.with_suffix(viv.suffix + BAK).exists()))


def main():
    act = sys.argv[1] if len(sys.argv) > 1 else "apply"
    {"apply": apply, "revert": revert, "status": status, "finalize": finalize}.get(act, lambda: print("usage: apply|revert|status|finalize"))()


if __name__ == "__main__":
    main()
