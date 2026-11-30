#!/usr/bin/env python3
"""Generate the Vector M12 engine-sound banks (sM12.bnk / oM12.bnk).

The Vector M12 runs a Lamborghini Diablo 5.7L V12, so we base its engine sound on the Italdesign
Cala -- the ONE car in NFS2 SE with a real Lamborghini engine (V10). The stock Cala banks are too
high/buzzy for a Diablo, so we:
  1. Pitch DOWN ~28% (length-preserving: resample slower, then OLA time-compress back to the exact
     original sample count -- keeps the BNK header + every PT block offset/count valid, byte size
     identical, so no container repack is needed).
  2. Add a Diablo-style "growl": asymmetric soft saturation (raspy odd+even harmonics) + a low-end
     rumble boost, then peak-normalize.

NFS2 BNK layout here: header [0:0xC0] (4 PT patch entries), then mono int16 PCM to EOF. We only
touch the PCM; the header is copied verbatim.

The exe side (make carType 15 load sM12/oM12 instead of the McLaren's sMacF1/oMacF1) is baked by
mods/roster/patch_roster.py step 8f and runs from build.sh -- this script only produces the banks.

    python pitch_m12_audio.py            # uses the tuned defaults below
    python pitch_m12_audio.py <f> <drive> <mix> <bias> <low>   # to re-tune
"""
import sys
from pathlib import Path
import numpy as np

ROOT  = Path(__file__).resolve().parents[2]
PCDIR = ROOT / "Need For Speed II SE" / "GAMEDATA" / "AUDIO" / "SFX" / "PC"
DATA_OFF = 0xC0
JOBS = [("SIDCALA.BNK", "sM12.bnk"), ("OIDCALA.BNK", "oM12.bnk")]

# Tuned to a deep, growly Diablo V12 (user-approved).
DEF_F, DEF_DRIVE, DEF_MIX, DEF_BIAS, DEF_LOW = 0.72, 3.2, 0.72, 0.20, 0.35

def ola_compress(sig, ratio, W=1024, Hs=256):
    Ha = int(round(Hs / ratio))
    win = np.hanning(W).astype(np.float64)
    out_len = int(round(len(sig) * ratio))
    out = np.zeros(out_len + W); norm = np.zeros(out_len + W)
    ta = ts = 0
    while ta + W <= len(sig) and ts + W <= len(out):
        out[ts:ts+W] += sig[ta:ta+W] * win; norm[ts:ts+W] += win
        ta += Ha; ts += Hs
    norm[norm < 1e-6] = 1.0
    return (out / norm)[:out_len]

def growl(y, drive, mix, bias, lowboost, lp_a=0.82):
    x = y / 32768.0
    k = np.tanh(drive * (x + bias)) / np.tanh(drive)
    k = k - k.mean()
    sat = (1.0 - mix) * x + mix * k
    lp = np.empty_like(sat); acc = 0.0
    for i in range(len(sat)):
        acc = lp_a * acc + (1.0 - lp_a) * sat[i]; lp[i] = acc
    out = sat + lowboost * lp
    peak = np.max(np.abs(out)) or 1.0
    return out / peak * 0.97 * 32768.0

def pitch_down(pcm, f, g):
    N = len(pcm); x = pcm.astype(np.float64)
    xr = np.interp(np.arange(0, N - 1, f), np.arange(N), x)
    y = ola_compress(xr, N / len(xr))
    if len(y) < N: y = np.pad(y, (0, N - len(y)))
    y = growl(y[:N], **g)
    return np.clip(np.round(y), -32768, 32767).astype('<i2')

def main():
    a = sys.argv[1:]
    f     = float(a[0]) if len(a) > 0 else DEF_F
    g = dict(drive=float(a[1]) if len(a) > 1 else DEF_DRIVE,
             mix  =float(a[2]) if len(a) > 2 else DEF_MIX,
             bias =float(a[3]) if len(a) > 3 else DEF_BIAS,
             lowboost=float(a[4]) if len(a) > 4 else DEF_LOW)
    for src, dst in JOBS:
        s = (PCDIR / src).read_bytes()
        hdr, data = s[:DATA_OFF], s[DATA_OFF:]
        if len(data) % 2: data = data[:-1]
        pcm = np.frombuffer(data, dtype='<i2')
        out = (hdr + pitch_down(pcm, f, g).tobytes())[:len(s)]
        out = out + s[len(out):]                       # keep exact original byte length
        (PCDIR / dst).write_bytes(out)
        print("  %s -> %s  f=%.2f drive=%.1f mix=%.2f bias=%.2f low=%.2f  (%dB)"
              % (src, dst, f, g['drive'], g['mix'], g['bias'], g['lowboost'], len(out)))
    print("M12 engine banks written. carType 15 loads them via patch_roster.py step 8f.")

if __name__ == "__main__":
    raise SystemExit(main())
