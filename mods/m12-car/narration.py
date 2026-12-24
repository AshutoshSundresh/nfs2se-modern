"""Build voice clips in the game's format: a BNKl header, then EA-XA ADPCM at 22050 Hz."""
import wave

import numpy as np

RATE = 22050
HEADER = 44
FILTERS = np.array([(0, 0), (240, 0), (460, -208), (392, -220)])


def encode(pcm):
    """28 samples per 15-byte frame: tries every filter and shift at once and keeps the closest."""
    pcm = np.concatenate([pcm, np.zeros(-len(pcm) % 28, pcm.dtype)]).astype(np.int64)
    c1, c2 = (np.repeat(c, 16) for c in FILTERS.T)
    down = np.tile(20 - np.arange(16), 4)           # nibble << down = scaled sample
    half = 1 << (down - 1)
    out = bytearray()
    h1 = h2 = 0
    for frame in pcm.reshape(-1, 28):
        a, b = np.full(64, h1), np.full(64, h2)
        error, nibbles = np.zeros(64, np.int64), np.empty((28, 64), np.int64)
        for i, sample in enumerate(frame):
            guess = c1 * a + c2 * b
            n = np.clip(((sample << 8) - guess + half) >> down, -8, 7)
            value = np.clip(((n << down) + guess) >> 8, -32768, 32767)
            error += (value - sample) ** 2
            nibbles[i] = n & 15
            a, b = value, a
        best = error.argmin()
        h1, h2 = a[best], b[best]
        n = nibbles[:, best]
        out.append(best)                            # filter in the high nibble, shift in the low
        out += (n[::2] << 4 | n[1::2]).astype(np.uint8).tobytes()
    return bytes(out)


def clip(wav, template):
    """A clip from a mono 16-bit .wav, with the header of an existing clip."""
    with wave.open(str(wav)) as w:
        if (w.getnchannels(), w.getsampwidth()) != (1, 2):
            raise SystemExit(f"{wav.name} must be mono 16-bit")
        rate, pcm = w.getframerate(), np.frombuffer(w.readframes(w.getnframes()), np.int16)
    if rate != RATE:
        at = np.linspace(0, len(pcm) - 1, round(len(pcm) * RATE / rate))
        pcm = np.clip(np.round(np.interp(at, np.arange(len(pcm)), pcm)), -32768, 32767).astype(np.int16)
    head = bytearray(template[:HEADER])
    p = head.index(b"PT\0\0") + 4
    while head[p] != 0x85:                          # tag, length, value; 85 = number of samples
        p += 1 if head[p] in (0xFC, 0xFD, 0xFE) else 2 + head[p + 1]
    size = head[p + 1]
    head[p + 2:p + 2 + size] = len(pcm).to_bytes(size, "big")
    return bytes(head) + encode(pcm)
