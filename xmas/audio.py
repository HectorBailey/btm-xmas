"""WAV files, bells, loudness and MP3 through ffmpeg, shared by the sound features.

Everything here gives the same bytes for the same input on the same machine: noise comes from fixed seeds, and no BLAS
call (whose rounding can follow the number of threads) is made.
"""

from __future__ import annotations

import struct
import subprocess

import numpy as np
from scipy import signal

# btm plays any rate, and 16 bits as well as 8 (its specs/host-display.md, "The sound files"). The game's own 11025 Hz has
# no room for bells, whose sound is mostly above 5 kHz.
RATE = 22050


def read_wav(raw: bytes) -> tuple[int, np.ndarray]:
    """The rate and the samples (mono, -1 to 1) of a PCM WAV, chunks read as btm reads them: unpadded."""
    if raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
        # the raw layout without a header
        return 11025, (np.frombuffer(raw, np.uint8).astype(np.float64) - 128) / 128
    at, fmt, body = 12, None, None
    while at + 8 <= len(raw) and body is None:
        tag, size = raw[at : at + 4], struct.unpack_from("<I", raw, at + 4)[0]
        if tag == b"fmt ":
            fmt = struct.unpack_from("<HHIIHH", raw, at + 8)
        elif tag == b"data":
            body = raw[at + 8 : at + 8 + size]
        at += 8 + size
    if fmt is None or body is None:
        raise ValueError("a WAV without a fmt or a data chunk")
    _, channels, rate, _, _, bits = fmt
    if bits == 8:
        x = (np.frombuffer(body, np.uint8).astype(np.float64) - 128) / 128
    elif bits == 16:
        x = np.frombuffer(body[: len(body) // 2 * 2], "<i2").astype(np.float64) / 32768
    else:
        raise ValueError(f"a WAV of {bits} bits")
    if channels > 1:
        x = x[: len(x) // channels * channels].reshape(-1, channels).mean(axis=1)
    return rate, x


def to_pcm16(x: np.ndarray) -> bytes:
    return np.round(np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()


def write_wav(x: np.ndarray, rate: int = RATE) -> bytes:
    """A 16-bit PCM WAV; x is mono, or frames by channels."""
    body = to_pcm16(x)
    channels = 1 if x.ndim == 1 else x.shape[1]
    fmt = struct.pack("<HHIIHH", 1, channels, rate, rate * channels * 2, channels * 2, 16)
    return b"RIFF" + struct.pack("<I", 36 + len(body)) + b"WAVEfmt \x10\0\0\0" + fmt + b"data" + struct.pack("<I", len(body)) + body


def resample(x: np.ndarray, rate: int, to: int) -> np.ndarray:
    if rate == to:
        return x
    g = np.gcd(rate, to)
    return signal.resample_poly(x, to // g, rate // g)


def add(out: np.ndarray, x: np.ndarray, at: int, gain: float = 1.0) -> None:
    """Adds x into out from sample `at`, cut at both ends."""
    if at < 0:
        x, at = x[-at:], 0
    n = min(len(x), len(out) - at)
    if n > 0:
        out[at : at + n] += gain * x[:n]


def k_weight(x: np.ndarray, rate: int) -> np.ndarray:
    """The loudness weighting of ITU-R BS.1770 (a high shelf, then a high pass), worked out for this rate."""

    def biquad(f0, q, shelf_db=None):
        k = np.tan(np.pi * f0 / rate)
        a0 = 1 + k / q + k * k
        a = [1, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0]
        if shelf_db is None:
            return [1, -2, 1], a
        vh = 10 ** (shelf_db / 20)
        vb = vh**0.4996667741545416
        return [(vh + vb * k / q + k * k) / a0, 2 * (k * k - vh) / a0, (vh - vb * k / q + k * k) / a0], a

    b, a = biquad(1681.974450955533, 0.7071752369554196, 3.999843853973347)
    y = signal.lfilter(b, a, x, axis=0)
    b, a = biquad(38.13547087602444, 0.5003270373238773)
    return signal.lfilter(b, a, y, axis=0)


def power_blocks(x: np.ndarray, rate: int, block: float, hop: float) -> np.ndarray:
    """The K-weighted mean square, summed over the channels, of each block of the sound."""
    p = k_weight(x, rate) ** 2
    if p.ndim > 1:
        p = p.sum(axis=1)
    n, h = max(1, int(block * rate)), max(1, int(hop * rate))
    if len(p) < n:
        p = np.pad(p, (0, n - len(p)))
    c = np.concatenate([[0.0], np.cumsum(p)])
    at = np.arange(0, len(p) - n + 1, h)
    return (c[at + n] - c[at]) / n


def lufs(power: float) -> float:
    return -0.691 + 10 * np.log10(max(float(power), 1e-12))


def loudness(x: np.ndarray, rate: int) -> float:
    """The integrated loudness with the gates of BS.1770, in LUFS."""
    p = power_blocks(x, rate, 0.4, 0.1)
    kept = p[p > 10 ** ((-70 + 0.691) / 10)]
    if not len(kept):
        return -70.0
    kept = kept[kept > kept.mean() / 10]
    return lufs(kept.mean())


def peak_loudness(x: np.ndarray, rate: int) -> float:
    """The loudest 100 ms, which is how loud a short effect seems."""
    return lufs(power_blocks(x, rate, 0.1, 0.02).max())


def limit(x: np.ndarray, rate: int, ceiling: float) -> np.ndarray:
    """Turns down only the few milliseconds round each peak above the ceiling."""
    from scipy.ndimage import minimum_filter1d, uniform_filter1d

    level = np.abs(x) if x.ndim == 1 else np.abs(x).max(axis=1)
    if level.max() <= ceiling:
        return x
    n = int(0.005 * rate) | 1
    gain = np.minimum(1, ceiling / np.maximum(level, 1e-9))
    # the average of a minimum over the same width never passes the gain a peak needs
    gain = uniform_filter1d(minimum_filter1d(gain, n), n)
    return np.clip(x * (gain if x.ndim == 1 else gain[:, None]), -ceiling, ceiling)


# ---- bells


def note(midi: float) -> float:
    return 440 * 2 ** ((midi - 69) / 12)


def glock(freq: float, rate: int = RATE, length: float = 1.2) -> np.ndarray:
    """One stroke of a glockenspiel bar: the partials of a free bar, the high ones gone first. Peak about 1."""
    t = np.arange(int(length * rate)) / rate
    x = np.zeros_like(t)
    for ratio, amp, decay in ((1, 1.0, 0.38), (2.756, 0.32, 0.13), (5.404, 0.12, 0.05), (2.0, 0.08, 0.25)):
        if freq * ratio < 0.45 * rate:
            x += amp * np.sin(2 * np.pi * freq * ratio * t) * np.exp(-t / decay)
    x *= np.minimum(1, t / 0.0015)
    x *= np.minimum(1, (length - t) / 0.05)
    return x / 1.3


def sleigh(rate: int, seed: int, length: float = 0.28, bells: int = 14) -> np.ndarray:
    """One shake of a strap of sleigh bells: many small bells, each struck a few times by its pellet. Peak 1."""
    rng = np.random.default_rng(seed)
    out = np.zeros(int(length * rate))
    top = min(9500.0, 0.43 * rate)
    for _ in range(bells):
        f = rng.uniform(2900, 5200)
        decay = rng.uniform(0.02, 0.06)
        n = int(min(length, 6 * decay) * rate)
        t = np.arange(n) / rate
        ring = np.zeros(n)
        for ratio, amp in ((1, 1.0), (1.42, 0.7), (1.93, 0.55), (2.61, 0.35)):
            if f * ratio < top:
                ring += amp * np.sin(2 * np.pi * f * ratio * t + rng.uniform(0, 2 * np.pi)) * np.exp(-t * ratio**0.5 / decay)
        ring *= np.minimum(1, t / 0.0008)
        hit = rng.exponential(0.006)
        for k in range(3):
            add(out, ring, int(hit * rate), 0.6**k * rng.uniform(0.6, 1))
            hit += rng.uniform(0.012, 0.045)
    fade = np.minimum(1, np.arange(len(out))[::-1] / (0.03 * rate))
    out *= fade
    return out / np.abs(out).max()


# ---- MP3


def ffmpeg_version() -> str:
    try:
        done = subprocess.run(["ffmpeg", "-version"], capture_output=True, check=True)
    except FileNotFoundError:
        raise SystemExit("the music needs ffmpeg: sudo apt install ffmpeg") from None
    return done.stdout.decode().splitlines()[0]


def decode_mp3(raw: bytes, rate: int = 44100) -> np.ndarray:
    """The samples of an MP3, frames by two channels."""
    cmd = ["ffmpeg", "-v", "error", "-threads", "1", "-f", "mp3", "-i", "pipe:0", "-f", "f32le", "-ac", "2", "-ar", str(rate), "pipe:1"]
    done = subprocess.run(cmd, input=raw, capture_output=True, check=True)
    return np.frombuffer(done.stdout, "<f4").reshape(-1, 2).astype(np.float64)


def encode_mp3(x: np.ndarray, rate: int = 44100, kbps: int = 192) -> bytes:
    """A constant-rate MP3 with no tags and no encoder's mark."""
    cmd = ["ffmpeg", "-v", "error", "-threads", "1", "-f", "s16le", "-ac", "2", "-ar", str(rate), "-i", "pipe:0"]
    cmd += ["-c:a", "libmp3lame", "-b:a", f"{kbps}k", "-map_metadata", "-1", "-id3v2_version", "0", "-write_id3v1", "0", "-write_xing", "0"]
    cmd += ["-fflags", "+bitexact", "-flags:a", "+bitexact", "-f", "mp3", "pipe:1"]
    return subprocess.run(cmd, input=to_pcm16(x), capture_output=True, check=True).stdout
