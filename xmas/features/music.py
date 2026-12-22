"""The game's music made Christmassy: sleigh bells in time with each track, and a glockenspiel that plays the opening of
Jingle Bells (1857) or a few rising notes, on the chord the track itself is playing.

Each track's beats are found from its onsets. Where they can't be trusted there are no beats to shake to, so the bells
only shimmer: a loose swell every few seconds, which clashes with nothing.
"""

from __future__ import annotations

import hashlib
import inspect
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy import signal
from scipy.ndimage import gaussian_filter1d, uniform_filter1d

from .. import audio
from ..context import Context, Part, data

RATE = 44100
KBPS = 192
HOP = 512
FPS = RATE / HOP
# How far under the music, at each moment, the bells stay (dB, K-weighted).
SLEIGH_UNDER = 8
GLOCK_UNDER = 7
SHIMMER_UNDER = 10
# The opening of Jingle Bells: when each note comes, in quarter notes, and its step of the chord (3 is the second).
JINGLE = ((0, 1), (1, 1), (2, 1), (4, 1), (5, 1), (6, 1), (8, 1), (9, 2), (10, 0), (11.5, 3), (12, 1))
# How clear the pulse must be for the bells to follow it, and for how many beats on end. The same onsets in a shuffled
# order pass 0.2 now and then by chance, but not for so long.
CLEAR = 0.2
LONG = 24


def spectrum(mono: np.ndarray, size: int = 2048) -> np.ndarray:
    """The magnitude spectrum of each hop, frames by bins; frame i is centred on sample i * HOP."""
    pad = np.pad(mono, size // 2)
    frames = np.lib.stride_tricks.sliding_window_view(pad, size)[::HOP]
    window = np.hanning(size)
    return np.concatenate([np.abs(np.fft.rfft(frames[i : i + 1024] * window, axis=1)).astype(np.float32) for i in range(0, len(frames), 1024)])


def onsets(mono: np.ndarray) -> np.ndarray:
    """How strongly something begins at each hop: the rise in loudness of 40 bands, against its surroundings."""
    s = spectrum(mono)
    edges = np.unique(np.round(np.geomspace(40, 14000, 41) / RATE * 2048).astype(int))
    bands = np.log1p(30 * np.add.reduceat(s, edges, axis=1)[:, :-1] / max(float(s.max()), 1e-9))
    rise = np.maximum(0, bands[2:] - bands[:-2]).mean(axis=1)
    rise = np.concatenate([[0, 0], rise])
    rise = np.maximum(0, rise - uniform_filter1d(rise, int(0.8 * FPS)))
    return rise / (rise.std() + 1e-9)


def tempo(env: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The beat's length in hops at each hop, and how clear the pulse is there (0 to 1).

    Each 12 s of the track has its own autocorrelation; the tempo is the best path through them that seldom jumps, with a
    preference for about 110 a minute.
    """
    env = gaussian_filter1d(env, 1.0)
    width, step = int(12 * FPS), int(2 * FPS)
    lags = 60 * FPS / np.geomspace(60, 180, 160)
    starts = np.arange(0, max(1, len(env) - width // 2), step)
    clear = np.zeros((len(starts), len(lags)))
    for i, s in enumerate(starts):
        e = env[max(0, s - width // 4) : s + width]
        e = (e - e.mean()) * np.hanning(len(e))
        n = 1 << int(np.ceil(np.log2(2 * len(e))))
        ac = np.fft.irfft(np.abs(np.fft.rfft(e, n)) ** 2)[: n // 2]
        ac /= ac[0] + 1e-9
        # a beat is also felt at its double and its bar
        at = np.arange(len(ac))
        clear[i] = sum(w * np.maximum(0, np.interp(lags * k, at, ac)) for k, w in ((1, 0.5), (2, 0.3), (4, 0.2)))
    score = clear * np.exp(-0.5 * (np.log2(60 * FPS / lags / 110) / 0.8) ** 2)
    score = score / (score.max(axis=1, keepdims=True) + 1e-9)
    # a track mostly keeps one tempo, so a rival of it (three against two, say) must be much clearer to win for a while
    score = score + score.mean(axis=0, keepdims=True) / score.mean(axis=0).max()
    apart = np.abs(np.arange(len(lags))[:, None] - np.arange(len(lags))[None, :])
    toll = np.minimum(0.03 * apart, 1.2)
    best, back = score[0], []
    for row in score[1:]:
        c = best[None, :] - toll
        k = c.argmax(axis=1)
        back.append(k)
        best = row + c[np.arange(len(lags)), k]
    k = int(best.argmax())
    path = [k]
    for row in back[::-1]:
        k = int(row[k])
        path.append(k)
    path = np.array(path[::-1])
    centre, every = starts + width // 2 - width // 8, np.arange(len(env))
    near = np.clip(np.round((every - centre[0]) / step).astype(int), 0, len(path) - 1)
    return lags[path][near], np.interp(every, centre, clear[np.arange(len(path)), path])


def beats(env: np.ndarray, period: np.ndarray) -> np.ndarray:
    """The beats (hops) that best join strong onsets with even steps (Ellis's dynamic programme)."""
    env = gaussian_filter1d(env, 1.0)
    score = env.copy()
    prev = np.full(len(env), -1)
    for i in range(int(1.6 * period.max()) + 1, len(env)):
        back = np.arange(int(round(period[i] * 0.7)), int(round(period[i] * 1.4)) + 1)
        c = score[i - back] - 100 * np.log(back / period[i]) ** 2
        k = int(c.argmax())
        score[i] = env[i] + c[k]
        prev[i] = i - back[k]
    last = int(period[-1])
    at = len(score) - last + int(score[-last:].argmax())
    out = []
    while at >= 0:
        out.append(at)
        at = prev[at]
    return np.array(out[::-1])


def chroma(mono: np.ndarray) -> np.ndarray:
    """How strong each of the 12 notes is at each hop, over about two seconds."""
    s = spectrum(mono, 8192)
    f = np.fft.rfftfreq(8192, 1 / RATE)
    out = np.zeros((len(s), 12), np.float32)
    keep = np.nonzero((f > 190) & (f < 2100))[0]
    pitch = np.round(69 + 12 * np.log2(f[keep] / 440)).astype(int) % 12
    for p in range(12):
        out[:, p] = s[:, keep[pitch == p]].sum(axis=1)
    return uniform_filter1d(out, int(2 * FPS), axis=0)


def triad(notes: np.ndarray) -> list[int] | None:
    """The major or minor chord the track is nearest to at a moment, as rising steps above C, or None when it plays none."""
    best = max((notes[[r, (r + third) % 12, (r + 7) % 12]].sum(), -r, third) for r in range(12) for third in (3, 4))
    if best[0] < 0.42 * notes.sum() or not best[0]:
        return None
    return [-best[1], -best[1] + best[2], -best[1] + 7]


def stereo(mono: np.ndarray, pan: float) -> np.ndarray:
    a = (pan + 1) * np.pi / 4
    return np.stack([mono * np.cos(a), mono * np.sin(a)], axis=1) * np.sqrt(2)


# One strap of bells for the whole soundtrack: the same few clear pitches at every shake (Hz). Different ones each time, or
# bells that die at once, are heard as noise: a snare drum and not a jingle.
STRAP = (2637, 2960, 3322, 3729, 4186, 4699, 5274)


def shake(seed: int, length: float = 1.0) -> np.ndarray:
    """One shake of the strap: its bells tumble after each other, each struck again more softly, and ring on. Peak 1."""
    rng = np.random.default_rng(seed)
    out = np.zeros(int(length * RATE))
    t = np.arange(len(out)) / RATE
    for turn, k in enumerate(rng.permutation(len(STRAP))):
        f, decay = STRAP[k], 0.30 * STRAP[0] / STRAP[k]
        ring = sum(a * np.sin(2 * np.pi * f * m * t) * np.exp(-t * m / decay) for m, a in ((1, 1.0), (2.41, 0.22)))
        ring *= np.minimum(1, t / 0.003)
        hit = 0.022 * turn + rng.uniform(0, 0.012)
        for again in (1.0, 0.5, 0.28):
            audio.add(out, ring, int(hit * RATE), again * rng.uniform(0.7, 1))
            hit += rng.uniform(0.07, 0.12)
    out *= np.minimum(1, (length - t) / 0.1)
    return out / np.abs(out).max()


# A recording of a strap of sleigh bells, which is not in the repository; without it the strap above stands in. When its
# strong and its weak shakes come (seconds): one about every EVERY seconds, so that the ringing never stops.
RECORDING = Path(__file__).parents[2] / "assets" / "sleighbells.wav"
STRONG, WEAK = (1.03, 1.65, 2.31, 2.96), (0.72, 1.97, 2.66, 3.26)
EVERY = 0.31


def recorded() -> tuple[list[np.ndarray], list[np.ndarray], np.ndarray] | None:
    """The recording's strong shakes, its weak ones, each with its loudest moment 0.05 s in, and the whole of it."""
    if not RECORDING.is_file():
        return None
    rate, x = audio.read_wav(RECORDING.read_bytes())
    x = audio.resample(x, rate, RATE)
    x = signal.sosfilt(signal.butter(4, 900, "highpass", fs=RATE, output="sos"), x)
    x /= np.abs(x).max()
    n, lead = int(0.44 * RATE), int(0.05 * RATE)
    loud = uniform_filter1d(x**2, int(0.01 * RATE))
    edge = np.interp(np.arange(n) / RATE, [0, 0.02, 0.29, 0.44], [0, 1, 1, 0])

    def cut(t: float) -> np.ndarray:
        a = int((t - 0.04) * RATE)
        top = a + int(loud[a : a + int(0.13 * RATE)].argmax())
        piece = x[top - lead : top - lead + n] * edge
        # the shakes differ by 10 dB; half of that is kept
        return piece * (0.1 / np.sqrt((piece**2).mean())) ** 0.5

    whole = x[int(0.1 * RATE) : int(4.2 * RATE)]
    return [cut(t) for t in STRONG], [cut(t) for t in WEAK], whole


def plan(mono: np.ndarray) -> dict:
    """The beats of a track, which of them are to be trusted, and its tempo."""
    env = onsets(mono)
    period, clear = tempo(env)
    at = beats(env, period)
    sure = clear[at] > CLEAR
    for value, shortest in ((False, 8), (True, LONG)):
        edges = np.concatenate([[0], np.nonzero(np.diff(sure.astype(int)))[0] + 1, [len(sure)]])
        for a, b in zip(edges, edges[1:]):
            if b - a < shortest and sure[a] == value:
                sure[a:b] = not value
    return {"beats": at * HOP / RATE, "sure": sure, "bpm": 60 * FPS / period[at], "clear": clear[at]}


def bells(mono: np.ndarray, found: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The three layers, each at its own full strength: sleigh bells, glockenspiel, shimmer."""
    n = len(mono)
    layers = [np.zeros((n, 2)) for _ in range(3)]
    shakes = [stereo(shake(2412 + i), 0.25 * (-1) ** i) for i in range(6)]
    real = recorded()
    if real:
        strong, weak = ([stereo(x, 0.2 * (-1) ** i) for i, x in enumerate(xs)] for xs in real[:2])
        swell_of_bells = stereo(real[2] * np.sin(np.pi * np.linspace(0, 1, len(real[2]))) ** 0.7, 0)
    at, sure = found["beats"], found["sure"]
    notes = chroma(mono)
    rng = np.random.default_rng(24)

    def chime(t: float, step: float) -> None:
        chord = triad(notes[min(len(notes) - 1, int((t + 1) * FPS))])
        for j, p in enumerate(chord or []):
            # from G5 up, so that every root rings in the same range
            high = p + (72 if chord[0] >= 7 else 84)
            audio.add(layers[1], stereo(audio.glock(audio.note(high), RATE, 1.6), 0.35), int((t + j * step) * RATE), (0.8, 0.7, 1)[j])

    def jingle(t: float, step: float) -> None:
        chord = triad(notes[min(len(notes) - 1, int((t + 1) * FPS))])
        if chord:
            low = 72 if chord[0] >= 7 else 84
            for when, which in JINGLE:
                p = low + (*chord, chord[0] + 2)[which]
                audio.add(layers[1], stereo(audio.glock(audio.note(p), RATE, 1.2), 0.35), int((t + when * step) * RATE), 0.9)

    run = swells = 0
    for i, t in enumerate(at):
        run = run + 1 if sure[i] else 0
        if not run:
            continue
        # 24 beats with bells, then 8 without, so that they never wear on; they come in and go out softly
        k = (run - 1) % 32
        gap = at[i + 1] - t if i + 1 < len(at) else 0
        if k < 24:
            swell = min(1, (k + 1) / 5, (24 - k) / 4)
            if real:
                # as many shakes to the beat as keep nearest to the recording's own pace
                turns = max(1, round(gap / EVERY))
                for j in range(turns):
                    of = strong if j == 0 else weak
                    audio.add(layers[0], of[(i + j) % len(of)], int((t + gap * j / turns - 0.05) * RATE), swell)
            else:
                audio.add(layers[0], shakes[i % 6], int(t * RATE), swell * (1 if k % 2 == 0 else 0.75))
                if gap > 0.42:
                    audio.add(layers[0], shakes[(i + 3) % 6], int((t + gap / 2) * RATE), 0.7 * swell)
        # the tune, on the chord of the moment, every 16 beats
        if k % 16 == 4 and gap:
            jingle(t, gap / 2 if gap > 0.42 else gap)
    # away from the beats: a swell of loose bells that rises and dies over two seconds or so, with a
    # chord on the glockenspiel in every other one and the tune in the rest
    t = 2.0
    while t < n / RATE - 3:
        near = np.abs(at - (t + 1)).argmin() if len(at) else 0
        if len(at) and sure[near] and abs(at[near] - (t + 1)) < 2:
            t += 1
            continue
        if real:
            audio.add(layers[2], swell_of_bells, int((t - 0.8) * RATE))
        count = 0 if real else 9
        for j in range(count):
            u = (j + rng.uniform(-0.4, 0.4)) / count
            audio.add(layers[2], shakes[int(rng.integers(6))], int((t + 2.2 * u) * RATE), 0.5 * np.sin(np.pi * np.clip(u, 0, 1)) ** 2)
        if swells % 2:
            chime(t + 1.1, 0.24)
        else:
            jingle(t + 0.8, 0.26)
        swells += 1
        t += rng.uniform(5, 6.5)
    return tuple(layers)


def level(x: np.ndarray, hop: int = 4410) -> np.ndarray:
    """The loudness round each sample (LUFS over about three seconds)."""
    p = (audio.k_weight(x, RATE) ** 2).sum(axis=1)
    p = np.add.reduceat(p, np.arange(0, len(p), hop)) / hop
    p = gaussian_filter1d(p, 12)
    return np.interp(np.arange(len(x)), np.arange(len(p)) * hop + hop / 2, -0.691 + 10 * np.log10(np.maximum(p, 1e-12)))


def carol(x: np.ndarray) -> tuple[np.ndarray, dict]:
    """The track with its bells, as loud as it was, and what was found of its beats."""
    mono = x.mean(axis=1)
    found = plan(mono)
    local = level(x)
    whole = audio.loudness(x, RATE)
    # The bells follow the music's swells by half, and leave its silences alone.
    follow = 10 ** ((whole + 0.5 * np.clip(local - whole, -24, 6)) / 20) * np.clip((local - whole + 30) / 8, 0, 1)
    out = x.copy()
    for layer, under in zip(bells(mono, found), (SLEIGH_UNDER, GLOCK_UNDER, SHIMMER_UNDER)):
        if layer.any():
            # the layer's loudness while it plays, not over its rests
            own = audio.power_blocks(layer, RATE, 0.4, 0.1)
            own = audio.lufs(own[own > own.max() / 30].mean())
            out += layer * (10 ** ((-under - own) / 20) * follow)[:, None]
    out *= 10 ** ((whole - audio.loudness(out, RATE)) / 20)
    # the decoder may pass the encoder's peaks a little, so leave it room, but no less than the original had
    return audio.limit(out, RATE, 0.94), found


def _version() -> str:
    code = inspect.getsource(audio) + inspect.getsource(inspect.getmodule(_version))
    bells = RECORDING.read_bytes() if RECORDING.is_file() else b""
    return hashlib.sha256((code + np.__version__ + audio.ffmpeg_version()).encode() + bells).hexdigest()


def _make(raw: bytes) -> bytes:
    return audio.encode_mp3(carol(audio.decode_mp3(raw))[0], RATE, KBPS)


def build(ctx: Context) -> list[Part]:
    if not RECORDING.is_file():
        print(f"music: no {RECORDING}, so the bells are the synthesised ones", file=sys.stderr)
    tracks = []
    while ctx.loose(f"music/{len(tracks)}.mp3").is_file():
        tracks.append(ctx.loose(f"music/{len(tracks)}.mp3").read_bytes())
    version = _version()
    folder = ctx.cache_dir / "music"
    folder.mkdir(parents=True, exist_ok=True)
    kept = [folder / (hashlib.sha256(version.encode() + raw).hexdigest() + ".mp3") for raw in tracks]
    # two pairs of the game's tracks are the same file
    todo = {p: raw for p, raw in zip(kept, tracks) if not p.exists()}
    if todo:
        with ProcessPoolExecutor(min(6, os.cpu_count() or 1)) as pool:
            for p, made in zip(todo, pool.map(_make, todo.values())):
                tmp = p.with_suffix(f".{os.getpid()}.tmp")
                tmp.write_bytes(made)
                tmp.replace(p)
    return [data(f"music/{i}.mp3", p.read_bytes()) for i, p in enumerate(kept)]
