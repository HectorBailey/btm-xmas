"""The game's music made Christmassy: a small ensemble of sleigh bells, glockenspiel, celesta, triangle and a tubular bell plays
along with each track, from a part written out of the track's score (xmas/orchestra.py, xmas/scores/N.json).

Here the part is laid under the music: it follows the music's own swells, and the whole comes out as loud as the original.
"""

from __future__ import annotations

import hashlib
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy import signal
from scipy.ndimage import gaussian_filter1d

from .. import audio, orchestra
from ..context import Context, Part, data

RATE = orchestra.RATE
KBPS = 192
SCORES = Path(__file__).parents[1] / "scores"
# How far under the music the ensemble as a whole stays (dB); its instruments are balanced in orchestra.WEIGHT.
UNDER = 0.0
# How much of the music's swells the bells follow.
FOLLOW = 0.75


def level(x: np.ndarray, hop: int = 4410) -> np.ndarray:
    """The loudness round each tenth of a second (LUFS over about three seconds)."""
    p = audio.k_weight(x, RATE) ** 2
    p = p[:, 0] + p[:, 1]
    p = np.add.reduceat(p, np.arange(0, len(p), hop)) / hop
    return -0.691 + 10 * np.log10(np.maximum(gaussian_filter1d(p, 8), 1e-12))


def arranged(x: np.ndarray, score: orchestra.Score) -> tuple[dict[str, np.ndarray], list[orchestra.Note], list[str]]:
    """The ensemble's layers at the level they have in the mix, the notes they play, and the arrangement in words."""
    whole, local = audio.loudness(x, RATE), level(x)
    mono = (x[:, 0] + x[:, 1]) / 2
    band = signal.sosfilt(signal.butter(2, (700, 6000), "bandpass", fs=RATE, output="sos"), mono) ** 2
    bright = 10 * np.log10(gaussian_filter1d(np.add.reduceat(band, np.arange(0, len(band), 4410)), 8) / band.sum() * len(local) + 1e-6)
    music = orchestra.Music(local - whole, bright, mono)
    arranger = orchestra.Arranger(score, music)
    notes = arranger.write()
    swing = local - whole
    gain = 10 ** ((whole - UNDER + FOLLOW * np.clip(swing, -24, 6)) / 20) * np.clip((swing + 30) / 8, 0, 1)
    follow = np.interp(np.arange(len(x)), np.arange(len(gain)) * 4410 + 2205, gain)
    return orchestra.play(notes, follow), notes, arranger.report.lines


def mixed(x: np.ndarray, layers: dict[str, np.ndarray], whole: float | None = None) -> np.ndarray:
    """The track with its bells, as loud as it was, which is `whole` when that is known."""
    whole = audio.loudness(x, RATE) if whole is None else whole
    out = x.copy()
    for layer in layers.values():
        out += layer
    out *= 10 ** ((whole - audio.loudness(out, RATE)) / 20)
    # the decoder may pass the encoder's peaks a little, so leave it room
    return audio.limit(out, RATE, 0.94)


def _version() -> bytes:
    folder = Path(__file__).parents[1]
    code = b"".join(p.read_bytes() for p in (Path(__file__), folder / "orchestra.py", folder / "audio.py"))
    bells = orchestra.RECORDING.read_bytes() if orchestra.RECORDING.is_file() else b""
    return hashlib.sha256(code + np.__version__.encode() + audio.ffmpeg_version().encode() + bells).digest()


def _make(raw: bytes, score: bytes) -> bytes:
    x = audio.decode_mp3(raw)
    return audio.encode_mp3(mixed(x, arranged(x, orchestra.Score.read(score))[0]), RATE, KBPS)


def tracks(ctx: Context) -> list[tuple[bytes, bytes | None]]:
    """Each of the game's tracks and its score. Two pairs of the tracks are the same file, and then the score is the same."""
    raws = []
    while ctx.loose(f"music/{len(raws)}.mp3").is_file():
        raws.append(ctx.loose(f"music/{len(raws)}.mp3").read_bytes())
    scores: dict[bytes, bytes] = {}
    for i, raw in enumerate(raws):
        path = SCORES / f"{i}.json"
        if path.is_file():
            scores.setdefault(raw, path.read_bytes())
    return [(raw, scores.get(raw)) for raw in raws]


def build(ctx: Context) -> list[Part]:
    if not orchestra.RECORDING.is_file():
        print(f"music: no {orchestra.RECORDING}, so the bells are the synthesised ones", file=sys.stderr)
    version = _version()
    folder = ctx.cache_dir / "music"
    folder.mkdir(parents=True, exist_ok=True)
    kept: list[bytes | Path] = []
    todo: dict[Path, tuple[bytes, bytes]] = {}
    for i, (raw, score) in enumerate(tracks(ctx)):
        if score is None:
            print(f"music: no {SCORES / f'{i}.json'}, so track {i} stays as it is", file=sys.stderr)
            kept.append(raw)
            continue
        path = folder / (hashlib.sha256(version + hashlib.sha256(score).digest() + raw).hexdigest() + ".mp3")
        kept.append(path)
        if not path.exists():
            todo[path] = raw, score
    if todo:
        with ProcessPoolExecutor(min(6, os.cpu_count() or 1)) as pool:
            for path, made in zip(todo, pool.map(_make, *zip(*todo.values()))):
                tmp = path.with_suffix(f".{os.getpid()}.tmp")
                tmp.write_bytes(made)
                tmp.replace(path)
    return [data(f"music/{i}.mp3", k if isinstance(k, bytes) else k.read_bytes()) for i, k in enumerate(kept)]
