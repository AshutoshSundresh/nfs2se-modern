#!/usr/bin/env python3
"""Encode an MP4 (or any ffmpeg-readable video) into NFS2 SE's .DCT movie format.

NFS2 SE showcase intro clips (FEDATA/PC/MOVIES/*AV.DCT) are EA "SCHl" streams carrying
PlayStation **MDEC version 2** video frames (in `mTCD` blocks) interleaved with EA-ADPCM audio
(in `SCDl` blocks). ffmpeg can DECODE this format but has no encoder/muxer, so this module writes
one from scratch, reverse-engineered + validated frame-exact against ffmpeg's decoder:

  * video 304x224, 15 fps, column-major macroblocks, blocks ordered Cr,Cb,Y1-4 (4:2:0)
  * each 8x8 block: signed 10-bit absolute DC, then AC run/level via MPEG-1 table B.14
    (sign bit per code; escape = 000001 + run6 + level10; EOB = 10)
  * bitstream = 16-bit little-endian words, bits consumed MSB-first
  * dequant: coef * Q[k], Q = the per-position matrices fitted below (DC Q[0]=2)
  * mTCD payload: <u32 0><u16 w><u16 h><u16 nChunks><u16 0x3800><u16 qscale=1><u16 ver=2><bitstream>
    nChunks = ceil(mdec_halfwords/2) rounded up to a multiple of 32
  * audio: EA-ADPCM, 22050 Hz stereo, interleaved one SCDl per video frame

Uses ffmpeg (bundled via imageio_ffmpeg) only to DECODE the source MP4. Validate with
`--check`: re-decodes the written .DCT with ffmpeg and prints video PSNR vs the source.

    python mods/m12-car/dct_encode.py <input.mp4> <output.dct> [--check]
"""
from __future__ import annotations
import struct, sys, subprocess
import numpy as np
from scipy.fftpack import dctn
import imageio_ffmpeg

W, H, FPS, ARATE = 304, 224, 15, 22050
FF = imageio_ffmpeg.get_ffmpeg_exe()

# ---- MPEG-1 B.14 VLC (code,bits) + run/level (ffmpeg mpeg12data.c) ----
VLC = [(0x3,2),(0x4,4),(0x5,5),(0x6,7),(0x26,8),(0x21,8),(0xa,10),(0x1d,12),(0x18,12),(0x13,12),(0x10,12),(0x1a,13),(0x19,13),(0x18,13),(0x17,13),(0x1f,14),(0x1e,14),(0x1d,14),(0x1c,14),(0x1b,14),(0x1a,14),(0x19,14),(0x18,14),(0x17,14),(0x16,14),(0x15,14),(0x14,14),(0x13,14),(0x12,14),(0x11,14),(0x10,14),(0x18,15),(0x17,15),(0x16,15),(0x15,15),(0x14,15),(0x13,15),(0x12,15),(0x11,15),(0x10,15),(0x3,3),(0x6,6),(0x25,8),(0xc,10),(0x1b,12),(0x16,13),(0x15,13),(0x1f,15),(0x1e,15),(0x1d,15),(0x1c,15),(0x1b,15),(0x1a,15),(0x19,15),(0x13,16),(0x12,16),(0x11,16),(0x10,16),(0x5,4),(0x4,7),(0xb,10),(0x14,12),(0x14,13),(0x7,5),(0x24,8),(0x1c,12),(0x13,13),(0x6,5),(0xf,10),(0x12,12),(0x7,6),(0x9,10),(0x12,13),(0x5,6),(0x1e,12),(0x14,16),(0x4,6),(0x15,12),(0x7,7),(0x11,12),(0x5,7),(0x11,13),(0x27,8),(0x10,13),(0x23,8),(0x1a,16),(0x22,8),(0x19,16),(0x20,8),(0x18,16),(0xe,10),(0x17,16),(0xd,10),(0x16,16),(0x8,10),(0x15,16),(0x1f,12),(0x1a,12),(0x19,12),(0x17,12),(0x16,12),(0x1f,13),(0x1e,13),(0x1d,13),(0x1c,13),(0x1b,13),(0x1f,16),(0x1e,16),(0x1d,16),(0x1c,16),(0x1b,16)]
RUN = [0]*40+[1]*18+[2]*5+[3]*4+[4]*3+[5]*3+[6]*3+[7]*2+[8]*2+[9]*2+[10]*2+[11]*2+[12]*2+[13]*2+[14]*2+[15]*2+[16]*2+list(range(17,32))
LEV = list(range(1,41))+list(range(1,19))+list(range(1,6))+list(range(1,5))+[1,2,3]*3+[1,2]*10+[1]*15
ENC = {(RUN[i], LEV[i]): VLC[i] for i in range(111)}
ZZ = [0,1,8,16,9,2,3,10,17,24,32,25,18,11,4,5,12,19,26,33,40,48,41,34,27,20,13,6,7,14,21,28,35,42,49,56,57,50,43,36,29,22,15,23,30,37,44,51,58,59,52,45,38,31,39,46,53,60,61,54,47,55,62,63]
# Per-position dequant matrix, measured directly against the EA-MDEC decoder (via ffmpeg) by
# decoding single-coefficient test frames and reading back each basis's effective multiplier,
# then symmetrized across the diagonal. Round-trip ffmpeg PSNR 39 dB (the old hand-fit matrices
# were ~3.6x too coarse -> 27 dB and heavy 8x8 blocking). PSX-MDEC uses one quant table for both
# luma and chroma, so QY=QU=QV.
QY = np.array([2.00,1.67,1.85,2.96,3.00,2.96,3.15,3.71,1.67,2.05,2.52,2.70,2.96,3.44,3.70,3.70,1.85,2.52,3.27,3.28,3.15,3.79,4.03,4.48,2.96,2.70,3.28,3.44,2.96,3.96,4.21,4.94,3.00,2.96,3.15,2.96,4.00,4.47,4.46,5.46,2.96,3.44,3.79,3.96,4.47,4.94,5.46,7.05,3.15,3.70,4.03,4.21,4.46,5.46,6.68,7.88,3.71,3.70,4.48,4.94,5.46,7.05,7.88,10.31], float)
QU = QY
QV = QY


def _encode_block(bits, px, Q):
    qc = np.round(dctn(px - 128.0, norm='ortho').ravel() / Q).astype(int)
    hw = 1  # DC halfword
    bits.append((int(np.clip(qc[0], -512, 510)) & 0x3FF, 10))  # 511 (0x1ff) is reserved end-of-frame
    zz = np.array([qc[ZZ[zi]] for zi in range(64)])
    last = 63
    while last > 0 and zz[last] == 0:
        last -= 1
    run, i = 0, 1
    while i <= last:
        if zz[i] == 0:
            run += 1; i += 1; continue
        lvl = int(zz[i]); al = abs(lvl)
        if run < 64 and (al, ) and (run, al) in ENC and al <= 40:
            c, b = ENC[(run, al)]; bits.append((c, b)); bits.append((0 if lvl > 0 else 1, 1))
        else:
            bits.append((1, 6)); bits.append((run & 0x3F, 6)); bits.append((lvl & 0x3FF, 10))
        hw += 1; run = 0; i += 1
    bits.append((2, 2)); hw += 1  # EOB
    return hw


def encode_frame(Y, U, V):
    bits, hw = [], 0
    for mx in range(W // 16):
        for my in range(H // 16):
            hw += _encode_block(bits, V[my*8:my*8+8, mx*8:mx*8+8], QV)   # Cr
            hw += _encode_block(bits, U[my*8:my*8+8, mx*8:mx*8+8], QU)   # Cb
            for dy, dx in ((0,0),(0,8),(8,0),(8,8)):
                hw += _encode_block(bits, Y[my*16+dy:my*16+dy+8, mx*16+dx:mx*16+dx+8], QY)
    # end-of-frame marker: the game's bitstream expander (FUN_0049a876) has NO block counter --
    # it reads 10-bit DC fields until one equals 0x1ff, then stops. ffmpeg is block-count-driven so
    # it decoded fine without this, but the game runs off the end of the buffer and crashes. Emit it.
    bits.append((0x1ff, 10))
    # pack MSB-first, then byteswap 16-bit words to storage order
    flat = []
    for v, n in bits:
        for k in range(n-1, -1, -1):
            flat.append((v >> k) & 1)
    while len(flat) % 16:
        flat.append(0)
    be = np.packbits(np.array(flat, np.uint8)).tobytes()
    sw = bytearray()
    for i in range(0, len(be), 2):
        sw += bytes([be[i+1], be[i]])
    words = (hw + 1) // 2
    nchunks = ((words + 31) // 32) * 32
    hdr = struct.pack("<IHHHHHH", 0, W, H, nchunks, 0x3800, 1, 2)
    return hdr + bytes(sw)


# ---- EA ADPCM (R1) encoder: interleaved stereo, 22050. Validated: decode matches ffmpeg to 65 dB.
# per group of 28 stereo samples: byte0=(coefL<<4)|coefR, byte1=(shiftL<<4)|shiftR, then 28 bytes
# (hi nibble = L, lo nibble = R). Decode: sample = ((signed4(nib)<<12) >> shift) + ((c1*p1+c2*p2)>>8).
EATAB1 = [0, 240, 460, 392]
EATAB2 = [0, 0, -208, -220]


def _best_group(samples, prev):
    """Pick (coef, shift) minimizing closed-loop error for a 28-sample mono group. Returns coef,shift,nibbles,new_prev.
    The shift is grown until the CLOSED-LOOP residuals no longer clamp (reconstructed predictor drift can push
    residuals past the 4-bit range, which an open-loop shift estimate misses -> that was the 15 dB noise)."""
    best = None
    for coef in range(4):
        c1, c2 = EATAB1[coef], EATAB2[coef]
        rsh = 0                                  # rsh = 12 - shift
        while rsh <= 12:
            p1, p2 = prev; nibs = []; err = 0; clamp = False
            for s in samples:
                pred = (c1*p1 + c2*p2) >> 8
                q = int(s - pred)
                nib = int(round(q / (1 << rsh))) if rsh else q
                if nib < -8 or nib > 7:
                    clamp = True
                nib = -8 if nib < -8 else 7 if nib > 7 else nib
                rec = (nib << rsh) + pred
                rec = -32768 if rec < -32768 else 32767 if rec > 32767 else rec
                err += (rec - s) ** 2
                nibs.append(nib & 0xF); p2 = p1; p1 = rec
            if not clamp or rsh == 12:
                break
            rsh += 1
        shift = 12 - rsh
        if best is None or err < best[0]:
            best = (err, coef, shift, nibs, [p1, p2])
    return best[1], best[2], best[3], best[4]


def encode_audio_chunk(left, right, state):
    """One SCDl payload: 12-byte header (dwOutSize + predictor state) then interleaved EA-ADPCM groups."""
    L = [int(x) for x in left]; R = [int(x) for x in right]
    nsamp = len(L)
    hdr = struct.pack("<IHHHH", nsamp, state[0] & 0xFFFF, state[1] & 0xFFFF, state[2] & 0xFFFF, state[3] & 0xFFFF)
    data = bytearray()
    pL = [state[0], state[1]]; pR = [state[2], state[3]]
    for g in range(0, nsamp, 28):
        gl = L[g:g+28]; gr = R[g:g+28]
        if len(gl) < 28:
            gl += [gl[-1] if gl else 0]*(28-len(gl)); gr += [gr[-1] if gr else 0]*(28-len(gr))
        cL, sL, nL, pL = _best_group(gl, pL)
        cR, sR, nR, pR = _best_group(gr, pR)
        data.append(((cL & 0xF) << 4) | (cR & 0xF)); data.append(((sL & 0xF) << 4) | (sR & 0xF))
        for j in range(28):
            data.append(((nL[j] & 0xF) << 4) | (nR[j] & 0xF))
    state[0], state[1], state[2], state[3] = pL[0], pL[1], pR[0], pR[1]
    return hdr + bytes(data)


def _probe_duration(path):
    p = subprocess.run([FF, "-i", path], capture_output=True, text=True)
    for ln in p.stderr.splitlines():
        if "Duration:" in ln:
            h, m, s = ln.split("Duration:")[1].split(",")[0].strip().split(":")
            return int(h)*3600 + int(m)*60 + float(s)
    return 0.0


def build(src_mp4, out_dct, do_audio=True, max_sec=None):
    dur = _probe_duration(src_mp4)
    if max_sec:
        dur = min(dur, max_sec)
    nframes = max(1, int(round(dur * FPS)))
    tt = ["-t", str(max_sec)] if max_sec else []
    # decode video -> yuvj420p raw at 304x224 15fps
    vp = subprocess.run([FF, "-i", src_mp4] + tt + ["-vf", "scale=%d:%d,fps=%d" % (W, H, FPS),
                         "-pix_fmt", "yuvj420p", "-f", "rawvideo", "-"], capture_output=True).stdout
    fsz = W*H + 2*(W//2)*(H//2)
    nframes = min(nframes, len(vp)//fsz)
    # decode audio -> s16le stereo 22050
    if do_audio:
        ap = subprocess.run([FF, "-i", src_mp4] + tt + ["-ac", "2", "-ar", str(ARATE), "-f", "s16le", "-"], capture_output=True).stdout
        aud = np.frombuffer(ap, np.int16).reshape(-1, 2).astype(np.int64)
    else:
        aud = np.zeros((nframes*(ARATE//FPS), 2), np.int64)
    spf = ARATE // FPS  # audio samples per video frame
    ys, cs = W*H, (W//2)*(H//2)

    out = bytearray()
    # SCHl header: the stock PT header (stereo, EA-ADPCM compression 7, 22050 Hz) verbatim, with the
    # numsamples field (tag 0x85, 3-byte big-endian) patched to this clip's total.
    nsamp = int(aud.shape[0]) if do_audio else nframes * (ARATE // FPS)
    pt = bytearray.fromhex("50540000000102060165fd85030cd4888201028301078a0400000000ff000000")
    ns_pos = pt.find(b"\x85\x03") + 2
    pt[ns_pos:ns_pos+3] = struct.pack(">I", min(nsamp, 0xFFFFFF))[1:]
    out += b"SCHl" + struct.pack("<I", 8+len(pt)) + bytes(pt)
    out += b"SCCl" + struct.pack("<I", 12) + struct.pack("<I", nframes)

    astate = [0, 0, 0, 0]
    emitted = 0                                   # running audio sample position (for continuous, in-sync chunks)
    for f in range(nframes):
        base = f * fsz
        Y = np.frombuffer(vp[base:base+ys], np.uint8).reshape(H, W).astype(float)
        U = np.frombuffer(vp[base+ys:base+ys+cs], np.uint8).reshape(H//2, W//2).astype(float)
        V = np.frombuffer(vp[base+ys+cs:base+fsz], np.uint8).reshape(H//2, W//2).astype(float)
        vpl = encode_frame(Y, U, V)
        out += b"mTCD" + struct.pack("<I", 8+len(vpl)) + vpl
        if do_audio:
            target = int(round((f+1) * ARATE / FPS))          # cumulative samples this frame should reach
            nsamp = max(28, int(round((target - emitted) / 28)) * 28)   # tile continuously, groups of 28
            seg = aud[emitted:emitted+nsamp]
            if len(seg) < nsamp:                               # only the final frame zero-pads
                seg = np.concatenate([seg, np.zeros((nsamp-len(seg), 2), np.int64)])
            apl = encode_audio_chunk(seg[:, 0], seg[:, 1], astate)
            out += b"SCDl" + struct.pack("<I", 8+len(apl)) + apl
            emitted += nsamp
    out += b"SCEl" + struct.pack("<I", 8)
    open(out_dct, "wb").write(out)
    print("wrote %s: %d frames, %.1fs, %d bytes" % (out_dct, nframes, nframes/FPS, len(out)))
    return nframes


def check(src_mp4, out_dct, nframes):
    vp = subprocess.run([FF, "-i", src_mp4, "-vf", "scale=%d:%d,fps=%d" % (W,H,FPS), "-pix_fmt", "yuvj420p", "-f", "rawvideo", "-"], capture_output=True).stdout
    dp = subprocess.run([FF, "-i", out_dct, "-pix_fmt", "yuvj420p", "-f", "rawvideo", "-"], capture_output=True).stdout
    fsz = W*H + 2*(W//2)*(H//2)
    ps = []
    for f in range(0, min(nframes, len(vp)//fsz, len(dp)//fsz), max(1, nframes//8)):
        a = np.frombuffer(vp[f*fsz:f*fsz+W*H], np.uint8).astype(float)
        b = np.frombuffer(dp[f*fsz:f*fsz+W*H], np.uint8).astype(float)
        ps.append(10*np.log10(65025/np.mean((a-b)**2)))
    print("video Y PSNR (ffmpeg re-decode of our .DCT) over %d frames: min %.1f  mean %.1f dB" % (len(ps), min(ps), sum(ps)/len(ps)))


def main():
    if len(sys.argv) < 3:
        print(__doc__); return 1
    src, out = sys.argv[1], sys.argv[2]
    do_audio = "--no-audio" not in sys.argv
    max_sec = None
    if "--sec" in sys.argv:
        max_sec = float(sys.argv[sys.argv.index("--sec")+1])
    n = build(src, out, do_audio=do_audio, max_sec=max_sec)
    if "--check" in sys.argv:
        check(src, out, n)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
