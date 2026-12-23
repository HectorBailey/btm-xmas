"""The Commander says "Ho Ho Ho" when he fires the D-Gun.

Both sides' D-Guns play sounds/disigun1.wav (weapons/weapons.tdf) and nothing else in the game does, so the file is
replaced: the voice, over the game's own zap. The voice is the recording assets/hohoho.wav, which is not in the repository;
without it, one made here from nothing (a glottal source through the formants of "oh") stands in.
The D-Gun's explosion, sounds/xplomas2.wav, is also its own. It is as loud as the voice and starts again at every hit, which
left only the first "ho" to be heard, so a soft thump takes its place.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from scipy import signal

from .. import audio
from ..context import Context, Part, data

SOUND = "sounds/disigun1.wav"
HIT = "sounds/xplomas2.wav"
RECORDING = Path(__file__).parents[2] / "assets" / "hohoho.wav"
RATE = audio.RATE

# start, length of the breath, length of the vowel, pitch at its start and its end (Hz), strength.
# The gun fires again after 1.2 s, so the third "ho" is over by then and only the room is left.
SYLLABLES = (
    (0.00, 0.065, 0.225, 128, 106, 1.0),
    (0.37, 0.065, 0.225, 121, 99, 0.92),
    (0.74, 0.070, 0.400, 114, 84, 0.96),
)
LENGTH = 1.5
# The formants of "oh" in a big man, from the start of the vowel to its end (it closes a little, to "oh-w"), and their widths.
FORMANTS = ((470, 390, 70), (860, 730, 90), (2350, 2250, 140), (3150, 3100, 200), (3900, 3900, 280))


def _tract(x: np.ndarray, glide: np.ndarray) -> np.ndarray:
    """The vocal tract: one resonance after another, moving along `glide` (0 to 1)."""
    for start, end, width in FORMANTS:
        f = start + (end - start) * glide
        r = np.exp(-np.pi * width / RATE)
        b = 2 * r * np.cos(2 * np.pi * f / RATE)
        c = -r * r
        a = 1 - b - c
        y1 = y2 = 0.0
        out = np.empty_like(x)
        for i, (xi, ai, bi) in enumerate(zip(x.tolist(), a.tolist(), b.tolist())):
            y = ai * xi + bi * y1 + c * y2
            out[i] = y
            y1, y2 = y, y1
        x = out
    return x


def _glottis(f0: np.ndarray, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """The flow of air through the vocal folds, as its slope, and how far open they are (0 to 1)."""
    drift = signal.lfilter([0.002], [1, -0.998], rng.standard_normal(len(f0)))
    phase = np.cumsum(f0 * (1 + 0.25 * drift) / RATE)
    p = phase % 1
    opening, closing = 0.44, 0.09
    flow = np.where(p < opening, 0.5 - 0.5 * np.cos(np.pi * p / opening), 0.0)
    shut = (p >= opening) & (p < opening + closing)
    flow = np.where(shut, np.cos(np.pi / 2 * (p - opening) / closing), flow)
    slope = np.diff(flow, prepend=flow[0])
    slope /= np.abs(slope).max()
    return slope, flow


def voice() -> np.ndarray:
    rng = np.random.default_rng(1225)
    out = np.zeros(int(LENGTH * RATE))
    for start, breath, vowel, high, low, strength in SYLLABLES:
        tail = 0.05
        n = int((breath + vowel + tail) * RATE)
        t = np.arange(n) / RATE
        v = np.clip((t - breath) / vowel, 0, 1)
        # a laugh: the pitch jumps up as the belly pushes, then falls, with a little vibrato
        f0 = high + (low - high) * v**0.8
        f0 = f0 * (1 + 0.05 * np.exp(-(((t - breath - 0.04) / 0.03) ** 2)) + 0.018 * np.sin(2 * np.pi * 6 * t) * v)
        slope, flow = _glottis(f0, rng)
        voiced = np.interp(t, [0, breath * 0.75, breath + 0.03, breath + vowel * 0.45, breath + vowel, breath + vowel + tail], [0, 0, 1, 0.85, 0.12, 0])
        air = np.interp(t, [0, 0.015, breath * 0.8, breath + 0.04, breath + vowel, breath + vowel + tail], [0, 0.8, 1, 0.16, 0.10, 0])
        noise = signal.lfilter([1, -0.6], [1], rng.standard_normal(n)) * (0.35 + 0.65 * flow)
        x = _tract(voiced * slope + 0.3 * air * noise, v)
        audio.add(out, x, int(start * RATE), strength)
    # the chest under the voice, and a little less of the boxy middle
    b, a = signal.butter(2, [85, 190], "bandpass", fs=RATE)
    out = out + 0.5 * signal.lfilter(b, a, out)
    b, a = signal.butter(2, 60, "highpass", fs=RATE)
    out = signal.lfilter(b, a, out)
    # a small room
    n = int(0.28 * RATE)
    t = np.arange(n) / RATE
    room = rng.standard_normal(n) * np.exp(-t / 0.055) * (t > 0.008)
    room = signal.lfilter(*signal.butter(1, 2800, fs=RATE), room)
    room /= np.sqrt((room**2).sum())
    out = out + 0.22 * signal.fftconvolve(out, room)[: len(out)]
    # some edge, so that the vowel's upper formants and the breath are heard over the zap
    out = out + 0.9 * signal.lfilter(*signal.butter(1, 1500, "highpass", fs=RATE), out)
    out *= np.minimum(1, np.arange(len(out))[::-1] / (0.06 * RATE))
    return out / np.abs(out).max()


def recording() -> np.ndarray:
    if not RECORDING.is_file():
        print(f"dgun: no {RECORDING}, so the voice is the synthesised one", file=sys.stderr)
        return voice()
    rate, x = audio.read_wav(RECORDING.read_bytes())
    return audio.resample(x, rate, RATE)


def even(ho: np.ndarray) -> np.ndarray:
    """The voice with its quieter syllables brought up to the loudest, so that all three carry."""
    n = int(0.12 * RATE)
    power = np.convolve(ho**2, np.ones(n) / n, "same")
    level = np.sqrt(power / power.max())
    # quiet moments between the syllables are not raised
    gain = np.where(level > 0.25, np.clip(0.9 / np.maximum(level, 1e-6), 1, 2), 1)
    m = int(0.06 * RATE)
    return ho * np.convolve(np.pad(gain, m, "edge"), np.ones(m) / m, "same")[m:-m]


def mix(zap: np.ndarray, rate: int) -> np.ndarray:
    """The voice, a little louder than the zap was alone, over a start of the zap that is gone by the second syllable."""
    zap = audio.resample(zap, rate, RATE)
    out = np.zeros(max(int(LENGTH * RATE), len(zap)))
    was = audio.peak_loudness(zap, RATE)
    ho = even(recording())
    audio.add(out, ho, 0, 10 ** ((was + 2.5 - audio.peak_loudness(ho, RATE)) / 20))
    fade = np.clip(1 - np.arange(len(zap)) / (0.4 * RATE), 0, 1)
    audio.add(out, zap * fade, 0, 10 ** (-14 / 20))
    return audio.limit(out, RATE, 0.95)


def thump(boom: np.ndarray, rate: int) -> np.ndarray:
    """The start of the explosion alone, dull and quiet: it sounds again for everything the shot goes through, over the voice."""
    boom = audio.resample(boom, rate, RATE)[: int(0.45 * RATE)]
    boom = signal.lfilter(*signal.butter(2, 350, fs=RATE), boom)
    boom *= np.linspace(1, 0, len(boom)) ** 1.5
    return boom * 10 ** ((to_usual(boom) - 13) / 20)


def to_usual(x: np.ndarray) -> float:
    """What brings x to the usual loudness of the game's effects (dB)."""
    return -12 - audio.peak_loudness(x, RATE)


def build(ctx: Context) -> list[Part]:
    rate, zap = audio.read_wav(ctx.read(SOUND))
    boom_rate, boom = audio.read_wav(ctx.read(HIT))
    return [data(SOUND, audio.write_wav(mix(zap, rate))), data(HIT, audio.write_wav(thump(boom, boom_rate)))]
