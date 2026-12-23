"""The sounds of snowballs, made from nothing: a throw, and a landing that thuds, crunches and sprinkles."""

from __future__ import annotations

import numpy as np
from scipy import signal

from . import audio

RATE = audio.RATE

# The firing sounds of the weapons that throw snowballs, which no other weapon has: how big the ball is, 0 to 1.
THROWS = {
    "armsml2": 0.0,
    "armsml3": 0.05,
    "mavgun2": 0.15,
    "canlite2": 0.25,
    "canlite3": 0.3,
    "krogun1": 0.4,
    "cannon1": 0.45,
    "cannon2": 0.5,
    "cannon3": 0.55,
    "cannhvy1": 0.7,
    "cannhvy2": 0.75,
    "cannhvy5": 0.8,
    "xplonuk3": 1.0,
    "xplonuk4": 1.0,
}
# The sounds they land with: the size, and how much is kept of the explosion, for those that missiles, bombs and dying units and
# buildings have too.
LANDINGS = {
    "lasrhit1": (0.0, 0.0),
    "xplosml3": (0.3, 0.0),
    "xplosml4": (0.4, 0.0),
    "xplomed3": (0.5, 0.0),
    "xplomed2": (0.6, 0.14),
    "xplomed4": (0.65, 0.14),
    "xplonuk1": (1.0, 0.25),
}


def _noise(rng: np.random.Generator, n: int, low: float, high: float) -> np.ndarray:
    x = signal.sosfilt(signal.butter(2, [low, min(high, 0.45 * RATE)], "bandpass", fs=RATE, output="sos"), rng.standard_normal(n + 512))[512:]
    return x / (np.abs(x).max() + 1e-9)


def _thud(length: float, start: float, end: float) -> np.ndarray:
    """A soft low knock whose pitch drops."""
    t = np.arange(int(length * RATE)) / RATE
    pitch = end + (start - end) * np.exp(-t / (0.16 * length))
    return np.sin(2 * np.pi * np.cumsum(pitch) / RATE) * np.exp(-t / (0.28 * length)) * np.minimum(1, t / 0.002)


def throw(size: float, seed: int) -> np.ndarray:
    """The arm's swing: air that rises and falls in pitch, over a soft puff as the ball leaves."""
    rng = np.random.default_rng(seed)
    length = 0.17 + 0.5 * size
    n = int(length * RATE)
    u = np.arange(n) / n
    top = 3400 - 2500 * size
    out = np.zeros(n + int(0.05 * RATE))
    # three bands of air, each loudest as the sweep passes it, make a pitch that moves
    for place, at in ((0.45, 0.16), (0.75, 0.3), (1.0, 0.42), (0.62, 0.66), (0.38, 0.84)):
        band = _noise(rng, n, 0.72 * top * place, 1.35 * top * place)
        out[:n] += band * np.exp(-(((u - at) / 0.13) ** 2)) * (1.1 - 0.5 * abs(at - 0.42))
    audio.add(out, _thud(0.07 + 0.25 * size, 260 - 150 * size, 120 - 75 * size), 0, 0.5 + 0.7 * size)
    puff = _noise(rng, int((0.05 + 0.1 * size) * RATE), 250, 1500 - 700 * size)
    audio.add(out, puff * np.linspace(1, 0, len(puff)) ** 2, 0, 0.5)
    return out


def land(size: float, seed: int) -> np.ndarray:
    """Thud, crunch and sprinkle."""
    rng = np.random.default_rng(seed)
    out = np.zeros(int((0.3 + 0.75 * size) * RATE))
    audio.add(out, _thud(0.1 + 0.3 * size, 210 - 110 * size, 85 - 45 * size), 0, 0.4 + 0.35 * size)
    # the wet slap
    slap = _noise(rng, int((0.06 + 0.08 * size) * RATE), 300, 2600 - 900 * size)
    audio.add(out, slap * np.exp(-np.linspace(0, 5, len(slap))), 0, 1.0)
    # snow that packs and breaks: many short creaks, thick at first
    for _ in range(int(16 + 44 * size)):
        when = rng.exponential(0.035 + 0.09 * size)
        n = int(rng.uniform(0.006, 0.022) * RATE)
        f = rng.uniform(900, 3000) * (1 - 0.35 * size)
        grain = _noise(rng, n, 0.7 * f, 1.4 * f) * np.hanning(n)
        audio.add(out, grain, int(when * RATE), rng.uniform(0.5, 1.1) * np.exp(-when / (0.1 + 0.2 * size)))
    # and what flies off comes down
    for _ in range(int(8 + 40 * size)):
        when = 0.07 + rng.uniform(0, 0.2 + 0.7 * size)
        n = int(rng.uniform(0.002, 0.006) * RATE)
        audio.add(out, _noise(rng, n, 2500, 7000) * np.hanning(n), int(when * RATE), rng.uniform(0.08, 0.3))
    return out * np.minimum(1, np.arange(len(out))[::-1] / (0.03 * RATE))


def as_loud(x: np.ndarray, loudness: float) -> np.ndarray:
    x = x * 10 ** ((loudness - audio.peak_loudness(x, RATE)) / 20)
    return audio.limit(x, RATE, 0.95)


def made(name: str, original: np.ndarray, seed: int) -> np.ndarray:
    """The new sound of a file, as loud as the game's own, which is given at RATE."""
    was = audio.peak_loudness(original, RATE)
    if name in THROWS:
        size = THROWS[name]
        # a throw is a softer thing than a shot, and the biggest guns are heard over the whole map
        return as_loud(throw(size, seed), was - 1 - 2 * size)
    size, kept = LANDINGS[name]
    out = as_loud(land(size, seed), was)
    if kept:
        boom = signal.sosfilt(signal.butter(2, 420, fs=RATE, output="sos"), original)
        whole = np.zeros(max(len(out), len(boom)))
        audio.add(whole, out, 0)
        audio.add(whole, boom, 0, kept * np.abs(out).max() / np.abs(boom).max())
        out = as_loud(whole, was)
    return out
