"""Clicking a unit jingles: sleigh bells and a few notes of a little bell over the unit's own sound, which is quieter.

A client mod may not change gamedata/sound.tdf, which says who speaks with which file, so the files themselves are replaced.
Some are shared: many units also answer an order with theirs, and kccorsel.wav is Core's "unit complete" too, and those jingle
as well. A file that a unit at work or the game's own buttons play is left alone, as it would jingle over and over.
"""

from __future__ import annotations

import re
import zlib

import numpy as np

from .. import audio
from ..context import Context, Part, data

TABLE = "gamedata/sound.tdf"
RATE = audio.RATE
ALL = "gamedata/allsound.tdf"
ENTRY = re.compile(rb"(?im)^[ \t]*select\d*[ \t]*=[ \t]*([^;\r\n]*?)[ \t]*;")
KEPT = re.compile(rb"(?im)^[ \t]*working\d*[ \t]*=[ \t]*([^;\r\n]*?)[ \t]*;")
NAMED = re.compile(rb"(?i)\bsound[ \t]*=[ \t]*([^;\r\n]*?)[ \t]*;")

# Semitones above the root, and the time between the notes. All are this mod's own but the first two, the opening of
# "Jingle Bells" (James Pierpont, 1857), which is in the public domain.
MOTIFS = (
    ((4, 4, 4), 0.125),
    ((4, 7, 0, 2, 4), 0.105),
    ((0, 4, 7), 0.09),
    ((7, 4, 7), 0.10),
    ((12, 7), 0.12),
    ((0, 7, 12), 0.09),
    ((7, 9, 12), 0.10),
    ((12, 9, 7, 4), 0.085),
    ((0, 2, 4, 7), 0.085),
)


def root(x: np.ndarray) -> int:
    """A root for the bells (MIDI, 81 to 92) in tune with the strongest tone of the unit's sound."""
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x)), 1 << 17))
    f = np.fft.rfftfreq(1 << 17, 1 / RATE)
    band = (f > 180) & (f < 2000)
    if not spec[band].any():
        return 84
    tone = 69 + 12 * np.log2(f[band][spec[band].argmax()] / 440)
    return 81 + int(round(tone) - 81) % 12


def jingle(name: str, base: int, length: float) -> np.ndarray:
    """The bells of one sound: its motif follows its name, and a short sound gets a short motif."""
    code = zlib.crc32(name.encode())
    fits = [m for m in MOTIFS if len(m[0]) <= (3 if length < 0.6 else 5)]
    notes, step = fits[code % len(fits)]
    out = np.zeros(int((len(notes) * step + 0.75) * RATE))
    for i, n in enumerate(notes):
        accent = 1 if i in (0, len(notes) - 1) else 0.8
        audio.add(out, audio.glock(audio.note(base + n), RATE, 0.7), int(i * step * RATE), 0.55 * accent)
        audio.add(out, audio.sleigh(RATE, code + i), int(i * step * RATE), 0.42 * accent)
    # one last shake lets the strap ring out
    audio.add(out, audio.sleigh(RATE, code + 99, 0.35), int(len(notes) * step * RATE), 0.3)
    return out


def blend(name: str, x: np.ndarray, target: float) -> np.ndarray:
    """The unit's sound 5 dB down with the bells about level with it, as loud as the sound was (target, in LUFS)."""
    j = jingle(name, root(x), len(x) / RATE)
    level = audio.peak_loudness(x, RATE)
    out = np.zeros(max(len(x), len(j)))
    audio.add(out, x, 0, 10 ** (-5 / 20))
    audio.add(out, j, 0, 10 ** ((level - 5 - audio.peak_loudness(j, RATE)) / 20))
    out *= 10 ** ((target - audio.peak_loudness(out, RATE)) / 20)
    return out * min(1, 0.95 / np.abs(out).max())


def build(ctx: Context) -> list[Part]:
    table = ctx.read(TABLE)
    names = {m[1].decode("latin-1").lower() for m in ENTRY.finditer(table)} - {""}
    names = sorted(names - {m[1].decode("latin-1").lower() for m in KEPT.finditer(table)} - {m[1].decode("latin-1").lower() for m in NAMED.finditer(ctx.read(ALL))})
    parts, sounds = [], {}
    for n in names:
        if ctx.exists(f"sounds/{n}.wav"):
            rate, x = audio.read_wav(ctx.read(f"sounds/{n}.wav"))
            sounds[n] = audio.resample(x, rate, RATE)
    usual = float(np.median([audio.peak_loudness(x, RATE) for x in sounds.values()]))
    for n in names:
        if n in sounds:
            out = blend(n, sounds[n], audio.peak_loudness(sounds[n], RATE))
        else:
            # the table names a few files the game does not hold: those units get the bells alone, a little quieter
            out = jingle(n, 84, 1.0)
            out *= 10 ** ((usual - 4 - audio.peak_loudness(out, RATE)) / 20)
            out *= min(1, 0.95 / np.abs(out).max())
        parts.append(data(f"sounds/{n}.wav", audio.write_wav(out)))
    return parts
