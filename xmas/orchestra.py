"""A small Christmas orchestra: its instruments, the score it reads, the part it writes for each track, and the playing of it.

The ensemble, each with its own job, register and place:

    sleigh bells   the rhythm: cuts of a recording, with a crisp front, a quiet high strike under the strong ones
    swell          the same recording as a soft roll that grows into a big moment
    triangle       the colour of a phrase's start
    glockenspiel   the tune, a line of a public domain carol, and short broken chords (right)
    celesta        the same in quiet places, an octave lower and softer (left)
    tubular bell   the big arrivals, low and rare

A score (xmas/scores/N.json) holds the facts of a track: its beats, sections, chords and big moments. Every note is placed
from them, never from a guess at the sound, and what a note is placed on is where it is HEARD to start, not where its samples
start. All choices follow from the score and fixed seeds, so the same input always gives the same music.
"""

from __future__ import annotations

import functools
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from scipy import signal
from scipy.ndimage import uniform_filter1d

from . import audio

RATE = 44100

# ---- the score

NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
FLATS = {"Db": "C#", "Eb": "D#", "Gb": "F#", "Ab": "G#", "Bb": "A#"}


def chord_of(name: str | None) -> tuple[int, bool] | None:
    """The root (steps above C) and whether it is minor, of "F#", "A minor", "C#m" or "G7"; None for what is no plain triad."""
    m = re.fullmatch(r"([A-G][#b]?)\s*(major|maj|minor|min|m)?7?", (name or "").strip())
    if not m:
        return None
    return NAMES.index(FLATS.get(m[1], m[1])), m[2] in ("minor", "min", "m")


@dataclass
class Section:
    name: str
    start: float
    end: float
    pulse: bool
    energy: float
    # its own beats to the bar, counted from its own start; None: the track's, counted from beat 0
    meter: int | None = None
    note: str = ""

    @property
    def again(self) -> bool:
        """Music that was heard before in the track."""
        return bool(re.search("again|repeat", self.name))


@dataclass
class Score:
    track: int
    key: tuple[int, bool] | None
    meter: int
    division: int
    anchors: list[tuple[float, float]]
    sections: list[Section]
    chords: list[tuple[float, tuple[int, bool] | None]]
    accents: list[tuple[float, float]]
    confidence: dict[str, float]

    @staticmethod
    def read(raw: bytes) -> Score:
        d = json.loads(raw)
        anchors = [(float(b), float(t)) for b, t in d.get("anchors") or []]
        if len(anchors) == 1 or any(b1 <= b0 or t1 <= t0 for (b0, t0), (b1, t1) in zip(anchors, anchors[1:])):
            raise ValueError(f"score {d['track']}: the anchors must be none, or two or more that rise")
        sections = [Section(s["name"], float(s["from"]), float(s["to"]), bool(s["pulse"]) and bool(anchors), float(s["energy"]), s.get("meter"), s.get("note") or "") for s in d["sections"]]
        if not sections or any(s.end <= s.start for s in sections) or any(b.start < a.end - 0.01 for a, b in zip(sections, sections[1:])):
            raise ValueError(f"score {d['track']}: the sections must follow each other")
        chords = sorted(((float(t), chord_of(c)) for t, c in d.get("chords") or []), key=lambda c: c[0])
        accents = sorted((float(t), float(s)) for t, s in d.get("accents") or [])
        sure = {"grid": 0.5, "downbeat": 0.5, "chords": 0.5, **(d.get("confidence") or {})}
        return Score(d["track"], chord_of(d.get("key")), int(d.get("meter") or 4), int(d.get("division") or 2), anchors, sections, chords, accents, sure)

    def _along(self, x: float, a: int, b: int) -> float:
        """Along the anchors from their column a to b; the first and the last tempo go on outside."""
        pts = self.anchors
        k = next((i for i in range(1, len(pts) - 1) if x < pts[i][a]), len(pts) - 1)
        p, q = pts[k - 1], pts[k]
        return p[b] + (x - p[a]) * (q[b] - p[b]) / (q[a] - p[a])

    def time(self, beat: float) -> float:
        return self._along(beat, 0, 1)

    def beat(self, time: float) -> float:
        return self._along(time, 1, 0)

    def bars(self, i: int) -> list[tuple[float, int]]:
        """The bars of section i: the beat each starts on, and how many beats it has. Only this knows how bars are counted.

        A section with a meter of its own starts one on the beat nearest its border; any other keeps the track's count, and
        leaves a bar that is under way at its border to the section before. The last bar may be short.
        """
        sec = self.sections[i]
        if not sec.pulse:
            return []
        m = sec.meter or self.meter

        def first(s: Section) -> int:
            return round(self.beat(s.start)) if s.meter else int(np.ceil(self.beat(s.start) / self.meter - 0.12)) * self.meter

        after = self.sections[i + 1] if i + 1 < len(self.sections) else None
        end = first(after) if after and after.pulse else int(np.floor(self.beat(sec.end) + 0.12))
        return [(b, min(m, end - b)) for b in range(first(sec), end, m)]

    def chord(self, t: float) -> tuple[int, bool] | None:
        now = None
        for start, c in self.chords:
            if start > t + 0.03:
                break
            now = c
        return now

    def chord_end(self, t: float) -> float:
        return next((s for s, _ in self.chords if s > t + 0.03), self.sections[-1].end)


def tones(chord: tuple[int, bool]) -> tuple[int, int, int]:
    root, minor = chord
    return root, (root + (3 if minor else 4)) % 12, (root + 7) % 12


# ---- the instruments: each sound, and the sample at which it is heard to start

RECORDING = Path(__file__).parents[1] / "assets" / "sleighbells.wav"
# Where the recording's shakes are loudest (seconds), strong and light: those that start clean and have no second burst.
STRONG, LIGHT = (1.656, 2.995, 2.331, 1.050), (3.279, 0.441, 2.007, 3.612)
# The strap of bells that stands in without the recording: the same few clear pitches at every shake (Hz).
STRAP = (2637, 2960, 3322, 3729, 4186, 4699, 5274)


def attack(x: np.ndarray) -> int:
    """The sample at which a sound is heard to start: its energy over 2 ms first comes to half of its early peak."""
    p = uniform_filter1d(x[: int(0.08 * RATE)] ** 2, int(0.002 * RATE))
    return int(np.argmax(p >= p.max() / 2))


@functools.cache
def recording() -> np.ndarray | None:
    if not RECORDING.is_file():
        return None
    rate, x = audio.read_wav(RECORDING.read_bytes())
    x = signal.sosfilt(signal.butter(4, 900, "highpass", fs=RATE, output="sos"), audio.resample(x, rate, RATE))
    return x / np.abs(x).max()


def strap(seed: int, length: float = 0.5) -> np.ndarray:
    """One shake of the made-up strap: its bells struck almost together, each again more softly."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(length * RATE)) / RATE
    out = np.zeros(len(t))
    for f in STRAP:
        ring = sum(a * np.sin(2 * np.pi * f * m * t) * np.exp(-t * m / (0.3 * STRAP[0] / f)) for m, a in ((1, 1.0), (2.41, 0.22)))
        hit = rng.uniform(0, 0.004)
        for again in (1.0, 0.4, 0.2):
            audio.add(out, ring * np.minimum(1, t / 0.001), int(hit * RATE), again * rng.uniform(0.7, 1))
            hit += rng.uniform(0.07, 0.12)
    return out


def shaped(x: np.ndarray, peak: int, body: float, ring: float, length: float) -> np.ndarray:
    """One shake cut from x round its loudest moment, so that it starts at once and dies evenly.

    A shake is a blur of pellets over 20 to 50 ms. The cut starts where they are first within 6 dB of the peak, and its level is
    then led along one curve: at the full at once, `body` seconds of fall, and a long ring under it. The bells' own sound stays.
    """
    power = uniform_filter1d(x**2, int(0.0025 * RATE))
    back = int(0.03 * RATE)
    from_ = peak - back + int(np.argmax(power[peak - back : peak + 1] > power[peak - 40 : peak + 40].max() / 4))
    n = int(length * RATE)
    piece = x[from_ : from_ + n]
    piece = np.pad(piece, (0, n - len(piece)))
    t = np.arange(n) / RATE
    want = 0.75 * np.exp(-t / body) + 0.25 * np.exp(-t / ring)
    # a slower measure of the level later on, so that the pellets keep their grain
    quick = np.sqrt(np.maximum(0, uniform_filter1d(piece**2, int(0.006 * RATE), mode="nearest")))
    slow = np.sqrt(np.maximum(0, uniform_filter1d(piece**2, int(0.03 * RATE), mode="nearest")))
    mix = np.clip((t - 0.01) / 0.04, 0, 1)
    has = quick * (1 - mix) + slow * mix
    top = has[: int(0.05 * RATE)].max()
    piece = piece * np.minimum(4, top * want / np.maximum(has, 1e-9))
    return piece * np.minimum(1, (t + 1 / RATE) / 0.001) * np.minimum(1, (length - t) / 0.06)


def bar_of_metal(freq: float, partials: tuple, length: float, front: float) -> np.ndarray:
    t = np.arange(int(length * RATE)) / RATE
    out = np.zeros(len(t))
    for ratio, amp, decay in partials:
        if freq * ratio < 18000:
            out += amp * np.sin(2 * np.pi * freq * ratio * t) * np.exp(-t / decay)
    return out * np.minimum(1, t / front) * np.minimum(1, (length - t) / 0.08)


@functools.cache
def bed() -> np.ndarray:
    """A steady roll of sleigh bells, for the swells: the recording with its own shakes evened out, over itself."""
    x = recording()
    if x is None:
        x = np.zeros(int(4.2 * RATE))
        for i in range(26):
            audio.add(x, strap(100 + i), int(i * 0.155 * RATE), 0.8)
    else:
        x = x[int(0.12 * RATE) : int(4.15 * RATE)]
    x = x / np.maximum(np.sqrt(np.maximum(0, uniform_filter1d(uniform_filter1d(x**2, int(0.06 * RATE)), int(0.06 * RATE)))), 1e-3)
    # pieces of it over each other at uneven places, so that it jingles but beats no time of its own
    rng = np.random.default_rng(2512)
    n, piece = int(4 * RATE), int(0.5 * RATE)
    out, window = np.zeros(n + piece), np.hanning(piece)
    for start in range(0, n, piece // 6):
        at = int(rng.integers(0, len(x) - piece))
        audio.add(out, x[at : at + piece] * window, start, float(rng.choice((-1, 1))))
    out[:piece] += out[n:]
    return out[:n]


# How loud each instrument is at 0 dB, in LUFS over its loudest 0.4 s, on the scale where the music is 0.
WEIGHT = {"shake": -6.5, "light": -9.5, "ghost": -14.5, "tink": -19.0, "triangle": -15.0, "glock": -10.0, "celesta": -10.5, "tubular": -9.0, "swell": -7.0, "dome": -10.0}
PAN = {"shake": -0.12, "light": 0.12, "ghost": 0.25, "tink": 0.0, "triangle": -0.55, "glock": 0.4, "celesta": -0.35, "tubular": -0.1, "swell": 0.0, "dome": 0.0}
# How much of each goes to the room.
ROOM = {"sleigh": 0.10, "swell": 0.2, "triangle": 0.3, "bells": 0.32, "tubular": 0.35}
LAYER = {"shake": "sleigh", "light": "sleigh", "ghost": "sleigh", "tink": "sleigh", "swell": "swell", "dome": "swell"}
LAYER |= {"triangle": "triangle", "glock": "bells", "celesta": "bells", "tubular": "tubular"}
VARIANTS = 4


@functools.cache
def sound(kind: str, which: float) -> tuple[np.ndarray, int]:
    """An instrument's sound and the sample where it is heard to start. `which` is a note (MIDI), a cut's number or a length."""
    x = recording()
    if kind in ("shake", "light", "ghost"):
        i = int(which) % VARIANTS
        body, ring, length = {"shake": (0.055, 0.21, 0.5), "light": (0.045, 0.15, 0.36), "ghost": (0.035, 0.1, 0.24)}[kind]
        if x is None:
            y = shaped(np.pad(strap(2412 + i), (2000, 9000)), 2000 + attack(strap(2412 + i)) + 60, body, ring, length)
        else:
            y = shaped(x, int((STRONG if kind == "shake" else LIGHT)[i] * RATE), body, ring, length)
    elif kind == "tink":
        # a small bell struck with metal: two high clear tones that are gone in a tenth of a second, too short to be a note
        y = bar_of_metal(5588, ((1, 1.0, 0.05), (1.506, 0.6, 0.035), (2.21, 0.35, 0.02)), 0.3, 0.0004)
    elif kind == "triangle":
        y = bar_of_metal(1.0, ((1690, 0.12, 0.5), (4110, 0.7, 0.8), (5236, 0.8, 0.65), (7411, 0.6, 0.45), (9873, 0.45, 0.3), (12950, 0.25, 0.15)), 2.4, 0.0005)
    elif kind == "glock":
        y = bar_of_metal(audio.note(which), ((1, 1.0, 0.42), (1.002, 0.25, 0.5), (2.756, 0.28, 0.12), (5.404, 0.1, 0.04)), 1.8, 0.001)
    elif kind == "celesta":
        y = bar_of_metal(audio.note(which), ((1, 1.0, 0.55), (2.0, 0.12, 0.3), (4.0, 0.14, 0.12), (6.8, 0.03, 0.03)), 2.2, 0.0025)
    elif kind == "tubular":
        # the tones of a hanging tube; the ear puts its note an octave under the first strong one
        parts = ((1.0, 0.35, 1.3), (2.0, 1.0, 1.5), (2.99, 0.6, 1.1), (4.17, 0.4, 0.7), (5.56, 0.2, 0.4), (7.1, 0.1, 0.2))
        y = bar_of_metal(audio.note(which), parts, 4.5, 0.0015)
    elif kind == "swell":
        # grows for `which` seconds, is at its height exactly then, and lets go
        t = np.arange(int((which + 0.5) * RATE)) / RATE
        y = np.resize(bed(), len(t)) * np.where(t < which, (t / which) ** 2.2, np.exp(-np.maximum(0, t - which) / 0.12)) * np.clip((which + 0.5 - t) / 0.1, 0, 1)
        return scaled(y, kind), int(which * RATE)
    elif kind == "dome":
        t = np.arange(int(which * RATE)) / RATE
        return scaled(np.resize(bed(), len(t)) * np.sin(np.pi * t / which) ** 2, kind), 0
    else:
        raise ValueError(kind)
    return scaled(y, kind), attack(y)


def scaled(y: np.ndarray, kind: str) -> np.ndarray:
    # panned to both sides a sound keeps its power, so the mono measure is right
    return y * 10 ** ((WEIGHT[kind] - audio.lufs(audio.power_blocks(y, RATE, 0.4, 0.02).max())) / 20)


# ---- the tunes: (beat, length, steps above the tonic), all long in the public domain

TUNES = {
    # Pierpont, 1857: the whole line, and its call alone, which is three times the third of whatever chord there is
    "Jingle Bells": (4, False, ((0, 1, 4), (1, 1, 4), (2, 2, 4), (4, 1, 4), (5, 1, 4), (6, 2, 4), (8, 1, 4), (9, 1, 7), (10, 1.5, 0), (11.5, 0.5, 2), (12, 4, 4))),
    "Jingle Bells, the call": (4, None, ((0, 1, 4), (1, 1, 4), (2, 2, 4), (4, 1, 4), (5, 1, 4), (6, 2, 4))),
    # Welsh, 16th century
    "Deck the Halls": (4, False, ((0, 1.5, 7), (1.5, 0.5, 5), (2, 1, 4), (3, 1, 2), (4, 1, 0), (5, 1, 2), (6, 1, 4), (7, 1, 0))),
    # Piae Cantiones, 1582
    "Good King Wenceslas": (4, False, ((0, 1, 0), (1, 1, 0), (2, 1, 0), (3, 1, 2), (4, 1, 0), (5, 1, 0), (6, 2, -5), (8, 1, -3), (9, 1, -5), (10, 1, -3), (11, 1, -1), (12, 2, 0), (14, 2, 0))),
    # Mason, 1839
    "Joy to the World": (4, False, ((0, 2, 12), (2, 1.5, 11), (3.5, 0.5, 9), (4, 3, 7), (7, 1, 5), (8, 2, 4), (10, 2, 2), (12, 4, 0))),
    # English, 16th century
    "We Wish You a Merry Christmas": (3, False, ((0, 1, 0), (1, 0.5, 0), (1.5, 0.5, 2), (2, 0.5, 0), (2.5, 0.5, -1), (3, 1, -3), (4, 1, -3), (5, 1, -3))),
    # English, 18th century
    "God Rest Ye Merry": (4, True, ((0, 1, 0), (1, 1, 7), (2, 1, 7), (3, 1, 5), (4, 1, 3), (5, 1, 2), (6, 1, 0), (7, 1, -2), (8, 1, 0), (9, 1, 2), (10, 1, 3), (11, 1, 5), (12, 4, 7))),
    # French, 15th century
    "O Come, O Come, Emmanuel": (4, True, ((0, 1, 0), (1, 1, 3), (2, 1, 7), (3, 1, 7), (4, 1, 7), (5, 1, 5), (6, 1, 8), (7, 1, 7), (8, 1, 5), (9, 3, 3))),
    # Hopkins, 1857
    "We Three Kings": (3, True, ((0, 2, 7), (2, 1, 5), (3, 2, 3), (5, 1, 0), (6, 1, 2), (7, 1, 3), (8, 1, 2), (9, 3, 0))),
    # Leontovych, 1916: the melody alone
    "Shchedryk": (3, True, ((0, 1, 3), (1, 0.5, 2), (1.5, 0.5, 3), (2, 1, 0), (3, 1, 3), (4, 0.5, 2), (4.5, 0.5, 3), (5, 1, 0))),
}
SCALE = {False: (0, 2, 4, 5, 7, 9, 11), True: (0, 2, 3, 5, 7, 8, 10)}


# ---- the arrangement


@dataclass(frozen=True)
class Note:
    time: float
    kind: str
    which: float
    gain: float  # dB
    # what it is for: "beat", "arrival", "tune", "chord", "free"
    role: str
    section: int
    # how long a note of the tune is, in seconds
    length: float = 0.0


@dataclass
class Music:
    """What the arranger may know of the sound itself: how loud it is, to find the thin places and the silences."""

    level: np.ndarray  # dB against the whole, every 0.1 s
    bright: np.ndarray  # the same for 700 to 6000 Hz, where the bells sing

    def at(self, t: float) -> float:
        return float(self.level[min(len(self.level) - 1, max(0, int(t * 10)))])

    sound: np.ndarray | None = None  # the track itself, mono

    def bass(self, t: float) -> int | None:
        """The strongest low note in the second and a half from t, as steps above C."""
        if self.sound is None:
            return None
        x = self.sound[int((t + 0.05) * RATE) : int((t + 1.55) * RATE)]
        if len(x) < RATE:
            return None
        s = np.abs(np.fft.rfft(x * np.hanning(len(x)), 4 * RATE)) ** 2
        f = np.arange(len(s)) / 4
        keep = np.nonzero((f > 30) & (f < 400))[0]
        by = np.bincount(np.round(69 + 12 * np.log2(f[keep] / 440)).astype(int) % 12, s[keep], 12)
        return int(by.argmax())

    def thick(self, a: float, b: float) -> float:
        i = max(0, int(a * 10))
        return float(self.bright[i : max(i + 1, int(b * 10))].mean()) if i < len(self.bright) else -60.0


@dataclass
class Report:
    """What was written, in words, for the tools."""

    lines: list[str] = field(default_factory=list)


class Arranger:
    def __init__(self, score: Score, music: Music):
        self.s, self.music = score, music
        self.notes: list[Note] = []
        self.report = Report()
        self.turn = {"shake": 0, "light": 0, "ghost": 0}
        self.energy = self.steps()
        self.rng = np.random.default_rng(1224 + score.track)
        self.last_toll = -99.0
        self.told: list[str] = []
        self.bar_sure = score.confidence["downbeat"] >= 0.45
        self.thirds = score.confidence["chords"] >= 0.4
        self.sung = score.confidence["chords"] >= 0.35

    def steps(self) -> list[float]:
        """Each section's energy, spread over the track's own range: a score whose sections lie close together still has quieter
        and louder ones. What is as good as silent does not count."""
        own = [s.energy for s in self.s.sections]
        real = [e for e in own if e > 0.2] or own
        low, wide = min(real), max(real) - min(real)
        if wide < 0.08:
            return own
        return [e if e <= 0.2 else 0.4 * e + 0.6 * (0.2 + 0.8 * (e - low) / wide) for e in own]

    # -- writing notes

    def put(self, t: float, kind: str, which: float, gain: float, role: str, section: int, length: float = 0.0) -> None:
        # nothing sounds into a silence of the music
        if t >= 0 and self.music.at(t + 0.1) > -27:
            self.notes.append(Note(t, kind, which, gain, role, section, length))

    def hit(self, t: float, kind: str, gain: float, section: int, role: str = "beat") -> None:
        i = self.turn[kind]
        self.turn[kind] = i + 1
        self.put(t, kind, i % VARIANTS, gain + float(self.rng.uniform(-0.7, 0.4)), role, section)
        if kind == "shake":
            self.put(t, "tink", 0, gain, role, section)

    def pitches(self, chord: tuple[int, bool], low: int) -> list[int]:
        """The chord's notes from `low` up, over an octave and a bit: without its third when the chords are less than sure."""
        keep = tones(chord) if self.thirds else (tones(chord)[0], tones(chord)[2])
        return [p for p in range(low, low + 17) if p % 12 in keep]

    def toll(self, t: float, section: int, gain: float = 0.0, big: bool = False) -> bool:
        """The tubular bell on the chord's root, if there is a chord and the last one is long gone."""
        chord = self.s.chord(t)
        if not self.sung or t - self.last_toll < (8 if big else 14):
            return False
        root = chord[0] if chord else None
        if root is None and big:
            # between two chords: the one whose root is truly the lowest strong note
            near = [c[0] for c in ([c for at, c in self.s.chords if c and at <= t][-1:] + [c for at, c in self.s.chords if c and at > t][:1])]
            low = self.music.bass(t)
            root = near[0] if len(near) == 2 and near[0] == near[1] else low if low in near else None
        if root is None:
            return False
        self.put(t, "tubular", next(p for p in range(55, 67) if p % 12 == root), gain, "arrival", section)
        self.last_toll = t
        return True

    def arrive(self, t: float, strength: float, section: int, swell: float = 0.0) -> None:
        """A big moment: the bells together, and a roll that grows into it."""
        if swell > 0.5 and t > swell:
            self.put(t, "swell", round(min(swell, 2.4), 2), -3 + 3 * strength, "arrival", section)
        self.hit(t, "shake", 1.5 * strength, section, "arrival")
        self.put(t, "triangle", 0, 2 * strength - 1, "arrival", section)
        if strength >= 0.7:
            self.toll(t, section, 2 * strength - 2, strength >= 0.9)

    def broken(self, t: float, step: float, count: int, soft: bool, section: int, gain: float = 0.0, role: str = "chord") -> bool:
        """A chord broken upwards from t, a note every `step` seconds, as far as the chord lasts."""
        chord = self.s.chord(t)
        if chord is None or not self.sung or self.s.chord_end(t) - t < step * (count - 1) + 0.15:
            return False
        ps = self.pitches(chord, 72 if soft else 79)
        # start on the root or the fifth
        first = next(i for i, p in enumerate(ps) if p % 12 in (chord[0], (chord[0] + 7) % 12))
        ps = ps[first:] + [p + 12 for p in ps[first:]]
        for i in range(count):
            self.put(t + i * step, "celesta" if soft else "glock", ps[i], gain - 1.5 * abs(i - count + 1) / count, role, section, step)
        return True

    # -- sections with a pulse

    def beat_length(self, beat: float) -> float:
        return self.s.time(beat + 1) - self.s.time(beat)

    def bar(self, level: int, k: int, start: float, m: int, section: int, style: int, gain: float = 0.0, upto: float = 99, loose: bool = False) -> None:
        """One bar of sleigh bells, of m beats from beat `start`. Levels: 1 a touch, 2 light, 3 a trot, 4 driving. Over players
        whose attacks are spread, `loose`, only the lighter shakes: a hard one would show them up."""
        beat = self.beat_length(start)
        off = 2 / 3 if self.s.division == 3 else 0.5
        # a shake needs time to be heard as one
        offs = beat * (1 - off) >= 0.14 and beat * off >= 0.19
        slow, fast = beat > 0.85, beat < 0.36
        out: list[tuple[float, str, float]] = []
        if not level:
            return
        if m == 5 and slow:
            # five slow beats: the bass moves on the first, third and fourth, and a soft bell on one or two of them is enough
            out = [[(0, "light", 0)], [(0, "light", 0.5), (3, "ghost", 3)], [(2, "ghost", 3), (3, "light", -0.5)], [(0, "light", 0), (2, "ghost", 2)]][(k + style) % 4]
            slow = False
        elif m == 5 and self.s.division == 2:
            # a fast five, its eighths in groups of 3, 3, 2 and 2
            out = [
                [(0, "light", -1)] if k % 2 == 0 else [(0, "ghost", 0), (3, "ghost", 1)],
                [(0, "light", 0.5), (1.5, "ghost", 0), (3, "light", -1)] + ([(4, "ghost", 0)] if k % 2 else []),
                [(0, "shake", -1), (1.5, "light", 0), (3, "shake", -2.5), (4, "light", -0.5)],
                [(0, "shake", 0), (1.5, "shake", -2), (3, "shake", -1), (4, "light", 1)],
            ][level - 1]
            offs = True
        elif not self.bar_sure or m not in (2, 3, 4, 6):
            # which beat is the first is not known, so none is favoured
            kind = ("ghost", "light", "light", "shake")[level - 1]
            out = [(b, kind, -1) for b in range(m) if not (fast and b % 2)]
            if level >= 4 and offs:
                out += [(b + off, "ghost", 0) for b in range(m)]
        elif m in (2, 4):
            # two bars of two are written as one of four
            four: list[tuple[float, str, float]]
            if level == 1:
                four = [(2, "light", -1)] + ([(3, "ghost", 0)] if k % 2 else [])
            elif level == 2:
                four = [(1, "shake", -3), (3, "shake", -2)] + ([(3 + off, "ghost", 0)] if k % 2 else [(2, "ghost", 0)])
            elif level == 3:
                four = [(0, "shake", -1), (1, "light", 0), (2, "shake", -2), (3, "light", 0)] if style == 1 else [(0, "light", 0), (1, "shake", -1.5), (2, "light", 0), (3, "shake", -1)]
                four += [(3 + off, "ghost", 1)] if k % 2 else []
            else:
                four = [
                    [(0, "shake", 0), (1, "shake", -2), (2, "shake", -1), (3, "shake", -2)] + [(b + off, "ghost", 0.5) for b in range(4)],
                    [(0, "shake", 0), (1, "light", 0.5), (2, "shake", -0.5), (3, "light", 0.5)] + [(b + off, "ghost", 1) for b in ((1, 3) if k % 2 else (1, 2, 3))],
                    [(0, "light", 1), (1, "shake", -0.5), (2, "light", 1), (3, "shake", 0)] + [(b + off, "ghost", 0.5) for b in range(4)],
                ][style]
            if fast:
                four = [e for e in four if e[0] in ((0, 2) if style == 1 or level != 2 else (1, 3))] if level < 4 else [e for e in four if e[0] % 1 == 0]
            if m == 2:
                half = 2 * (k % 2)
                four = [(b - half, kind, g) for b, kind, g in four if half <= b < half + 2]
            out = four
        elif m == 3:
            out = [
                [(1, "ghost", 1), (2, "ghost", 0)] if k % 2 else [(0, "light", -1)],
                [(1, "light", 0), (2, "light", -1)] + ([(0, "ghost", 1)] if k % 2 == 0 else []),
                [(0, "shake", -1), (1, "light", -0.5), (2, "light", 0)],
                [(0, "shake", 0), (1, "light", 0), (2, "light", 0.5)] + [(b + off, "ghost", 0.5) for b in ((1, 2) if style else (0, 2))],
            ][level - 1]
        else:
            out = [
                [(3, "light", -1)],
                [(0, "light", 0), (3, "shake", -2)] + ([(5, "ghost", 0)] if k % 2 else []),
                [(0, "shake", -1), (3, "light", 0.5), (2, "ghost", 0), (5, "ghost", 1)],
                [(0, "shake", 0), (3, "shake", -1.5), (2, "ghost", 0.5), (5, "ghost", 1), (1, "ghost", -2), (4, "ghost", -2)],
            ][level - 1]
            offs = True
            out = [e for e in out if beat > 0.19 or e[0] in (0, 3)]
        if slow and level >= 2 and offs and m != 6:
            # the beat is so slow that its halves are the pulse
            have = {b for b, _, _ in out}
            out = [(b, "light" if kind == "ghost" and b % 1 else kind, g) for b, kind, g in out]
            out += [(b + off, "ghost" if level < 4 else "light", 0) for b in range(m) if b + off not in have]
        for b, kind, g in sorted(out):
            if (offs or b % 1 == 0) and b < min(m, upto):
                if loose and kind == "shake":
                    kind, g = "light", g + 1.5
                self.hit(self.s.time(start + b), kind, g + gain, section)

    def pickup(self, start: float, m: int, section: int, strong: bool) -> None:
        """The last beats before a new part: bells on every half (or third) that grow into it."""
        div = self.s.division
        beat = self.beat_length(start)
        span = min(2 if strong else 1, m - 1)
        if beat < 0.36:
            steps = [float(b) for b in range(m - span, m)]
        elif div == 3:
            steps = [b + o for b in range(m - span, m) for o in ((0, 1 / 3, 2 / 3) if beat >= 0.57 else (0, 2 / 3))]
        else:
            steps = [b + o for b in range(m - span, m) for o in (0, 0.5)]
        for i, b in enumerate(steps):
            up = i / max(1, len(steps) - 1)
            self.hit(self.s.time(start + b), "light", (-4 + 4.5 * up) if strong else (-5 + 3 * up), section)

    def tune(self, start: float, room: float, m: int) -> tuple[float, str, list[tuple[float, float, int, bool]]] | None:
        """The carol that fits the chords best from this downbeat on, within `room` beats in bars of m: its worth, name and notes (beat, length, step, moved)."""
        s = self.s
        now = s.chord(s.time(start))
        if not self.sung or not self.thirds or not self.bar_sure or now is None:
            return None
        best = None
        # at home in the key, in its relative, or on the chord of the moment
        root, minor = s.key or now
        homes = [(root, minor), ((root + 3) % 12, False) if minor else ((root + 9) % 12, True)]
        if now not in homes:
            homes.append(now)
        scale = {(root + p) % 12 for p in SCALE[minor]}
        beat = self.beat_length(start)
        names = list(TUNES)
        for name in names:
            meter, sad, notes = TUNES[name]
            if m not in ((3, 6) if meter == 3 else (2, 4)):
                continue
            for home, home_minor in homes if sad is not None else [now]:
                if sad not in (home_minor, None):
                    continue
                for slow in (0.5, 1, 2):
                    pace = slow * beat
                    # all of it on the beats and their halves
                    if not 0.3 <= pace <= 0.75 or any(b * slow % 0.5 for b, _, _ in notes) or (slow == 0.5 and s.division == 3):
                        continue
                    long = max(b + d for b, d, _ in notes) * slow
                    if long > room + 0.01:
                        continue
                    made, moved, clear = [], 0.0, True
                    for b, d, p in notes:
                        at = start + b * slow
                        # the off-beats of a tune swing with the track
                        if s.division == 3 and at % 1 == 0.5:
                            at += 1 / 6
                        chord = s.chord(s.time(at))
                        if chord is None:
                            clear = False
                            break
                        pc, own = (home + p) % 12, tones(chord)
                        if sad is None:
                            # the third of this chord, near the last one's
                            p += (own[1] - pc + 6) % 12 - 6
                            pc = own[1]
                        heavy = b % (2 if meter == 4 else 3) == 0 or d >= 1.5
                        rub = any((pc - c) % 12 in (1, 11) for c in own)
                        shift = 0
                        if pc not in own and (heavy or (rub and d >= 1) or pc not in scale):
                            shift = min((j for j in (-1, 1, -2, 2, -3, 3) if (pc + j) % 12 in own), key=abs)
                            moved += 1.0 if heavy else 0.5
                        made.append((at, d * slow, p + shift + home, bool(shift)))
                    if not clear:
                        continue
                    bad = moved / len(notes)
                    # a tune moved off its own notes too often is no longer the tune; two in a row are not the same
                    if bad > 0.27 or not made:
                        continue
                    worth = 1 - 1.5 * bad - 0.25 * abs(np.log2(pace / 0.48)) - 0.3 * self.told[-3:].count(name)
                    worth += 0.12 if home == root else 0
                    worth -= 0.2 if sad is None else 0
                    worth += 0.12 if (names.index(name) + s.track) % 3 == 0 else 0
                    if best is None or worth > best[0]:
                        best = (float(worth), name, made)
        return best

    def sing(self, found: tuple, soft: bool, section: int, gain: float) -> None:
        _, name, notes = found
        self.told.append(name)
        middle = sum(p for _, _, p, _ in notes) / len(notes)
        up = 12 * round(((79 if soft else 87) - middle) / 12)
        for at, d, p, _ in notes:
            t = self.s.time(at)
            heavy = (at - notes[0][0]) % 2 == 0
            self.put(t, "celesta" if soft else "glock", p + up, gain + (0 if heavy else -1.5), "tune", section, self.s.time(at + d) - t)
        first = self.s.time(notes[0][0])
        self.report.lines.append(f"  {first:7.2f} s  {name} on the {'celesta' if soft else 'glockenspiel'}, {sum(x[3] for x in notes)} of {len(notes)} notes moved")

    def pulsed(self, i: int) -> None:
        """The bells of section i, bar by bar."""
        s, sec = self.s, self.s.sections[i]
        before = s.sections[i - 1] if i else None
        after = s.sections[i + 1] if i + 1 < len(s.sections) else None
        bars = s.bars(i)
        n = len(bars)
        if not n:
            return
        m, first = sec.meter or s.meter, bars[0][0]
        beat = self.beat_length(first)
        energy = self.energy[i]
        level = 1 if energy < 0.25 else 2 if energy < 0.5 else 3 if energy < 0.74 else 4
        loose = s.confidence["grid"] < 0.7 or "light bells" in sec.note
        gentle = self.quiet_five(i)
        if loose:
            level = min(level, 3)
        style = 1 if beat < 0.42 else 0 if beat > 0.62 else (0, 2, 1)[s.track % 3]
        if sec.again:
            style = (style + 1) % 3
        soft = energy < 0.4 or gentle
        size = 8 if beat * m < 3 else 4
        cuts = list(range(0, n, size))
        if len(cuts) > 1 and n - cuts[-1] < size / 2:
            cuts.pop()
        cuts.append(n)
        phrases = list(zip(cuts, cuts[1:]))

        # the tune goes where a carol fits and the music is thinnest: at most every other phrase, and never into a section's end
        spots = []
        for p, (a, b) in enumerate(phrases):
            if i == 0 and a < 2:
                continue
            to = bars[b - 1][0] + (0 if b == n and after else bars[b - 1][1])
            for at in sorted({a, a + size // 2, a + size // 4}) if b - a >= size else (a,):
                found = self.tune(bars[at][0], to - bars[at][0], m)
                if found:
                    t0, t1 = s.time(bars[at][0]), s.time(found[2][-1][0])
                    spots.append((found[0] - 0.05 * self.music.thick(t0, t1), p, at, to - bars[at][0]))
        sung: dict[int, tuple[int, float]] = {}
        for _, p, at, room in sorted(spots, reverse=True):
            if len(sung) < max(1, (len(phrases) + 1) // 3) and not {p - 1, p, p + 1} & set(sung):
                sung[p] = at, room

        rise = self.energy[i + 1] - energy if after else 0
        lift = energy - self.energy[i - 1] if before else 0
        for p, (a, b) in enumerate(phrases):
            # a long section starts a step lower and grows; the bells step back under a tune, and rest a little now and then
            now = level
            opening = len(phrases) > 2 and p == 0 and lift <= 0.15
            if opening or p in sung or (p % 4 == 2 and p < len(phrases) - 1):
                now = max(1, level - 1)
            if p in sung:
                found = self.tune(bars[sung[p][0]][0], sung[p][1], m)
                if found:
                    self.sing(found, soft, i, -1 if soft else 0)
            for k in range(a, b):
                (start, long), t = bars[k], s.time(bars[k][0])
                grow = 1.5 * (k - a) / max(1, b - a) - 1
                if i == 0 and k < min(2, n // 4) and t < 6:
                    # the music has the first word
                    continue
                if k == n - 1 and after is None:
                    continue
                if k == n - 1 and n > 2:
                    # into the next section: less, then a pickup; or, before quiet, one last stroke
                    if after.pulse and gentle:
                        self.bar(now, k - a, start, long, i, style, grow - 1)
                    elif after.pulse:
                        self.bar(now, k - a, start, long, i, style, grow - 1, max(1, long - (3 if rise > 0.08 else 1)), loose)
                        if long > 1:
                            self.pickup(start, long, i, rise > 0.08 and not loose)
                    else:
                        self.hit(t, "light" if loose or gentle else "shake", -2, i)
                        self.put(t, "triangle", 0, -2, "beat", i)
                    continue
                self.bar(now, k - a, start, long, i, style, grow, 99, loose)
                if k == a and k:
                    self.put(t, "triangle", 0, -2.5, "beat", i)
            if p not in sung and b - a >= 4 and (p + s.track + sec.again) % 2:
                # a broken chord answers the end of a phrase's first half
                start = bars[a + (b - a) // 2 - 1][0]
                step = self.beat_length(start) / (s.division if s.division == 3 and beat > 0.45 else 2 if beat > 0.36 else 1)
                self.broken(s.time(start), step, 4, soft, i, -1.5)
        if gentle:
            # one broken chord on the celesta, where a chord of the section first lasts long enough for it
            beats = [b + j for b, long in bars[1:] for j in range(long)]
            any(self.broken(s.time(b), self.beat_length(b) / 2, 4, True, i, -1) for b in beats[(m if sec.again else 0) :])
        # the arrival
        t = s.time(first)
        if i == 0:
            return
        if gentle:
            self.hit(t, "light", 0, i, "arrival")
            self.toll(t, i, -3)
        elif lift > 0.08 or not before.pulse:
            self.arrive(t, min(1.0, 0.35 + energy * 0.6), i, 0 if before.pulse and lift < 0.2 else min(2.2, beat * m))
        else:
            self.put(t, "triangle", 0, -1, "arrival", i)

    # -- sections without one

    def free(self, i: int) -> None:
        """No rhythm: single gestures that fall exactly on the score's big moments and chord changes, with room between."""
        s, sec, energy = self.s, self.s.sections[i], self.energy[i]
        moments = [(t, 1 + a, a) for t, a in s.accents if sec.start - 0.01 <= t < sec.end - 0.3]
        told = [t for t, c in s.chords if c and sec.start - 0.01 <= t < sec.end - 1]
        moments += [(t, 0.6 if s.chord_end(t) - t > 2 else 0.3, 0.0) for t in told]
        if not any(abs(t - sec.start) < 1.5 for t, _, _ in moments) and i:
            moments.append((sec.start, 0.5, 0.0))
        apart = 5.2 - 1.8 * energy
        chosen: list[tuple[float, float]] = []
        for t, worth, strength in sorted(moments, key=lambda m: (-m[1], m[0])):
            if all(abs(t - u) >= (apart if strength < 0.7 else 2.6) for u, _ in chosen):
                chosen.append((t, strength))
        chosen.sort()
        # the second time round the gestures change places
        shift = s.track + (2 if sec.again else 0)
        soft = energy < 0.6
        for k, (t, strength) in enumerate(chosen):
            since = t - (chosen[k - 1][0] if k else sec.start - 1.5)
            turn = (k + shift) % 4
            gain = -1 + 3 * energy
            if strength >= 0.9 or (strength >= 0.7 and k % 2 == sec.again):
                self.arrive(t, strength, i, min(2.2, since * 0.6))
                self.broken(t, 0.16, 3, soft, i, gain, "chord")
            elif turn in (0, 2):
                # a roll of bells that comes to rest on the chord
                self.put(t, "swell", round(min(2.0, max(0.8, since * 0.45)), 2), gain, "free", i)
                self.hit(t, "light", gain + 1, i, "free")
                self.broken(t, 0.24 if turn else 0.3, 4 if turn else 3, soft, i, gain) or self.put(t, "triangle", 0, gain, "free", i)
            elif turn == 1:
                self.put(t, "triangle", 0, gain - 1, "free", i)
                self.broken(t, 0.42, 3, True, i, gain)
            else:
                self.hit(t, "light", gain, i, "free")
                self.broken(t, 0.2, 5, soft, i, gain)
        # where the score tells of nothing for long, a roll with no edge to be out of time with
        edges = [sec.start, *(t for t, _ in chosen), sec.end]
        for a, b in zip(edges, edges[1:]):
            count = int((b - a) // 9)
            for j in range(count):
                self.put(a + (j + 1) * (b - a) / (count + 1) - 1.6, "dome", 3.2, -1, "free", i)
        self.report.lines.append(f"  {len(chosen)} gestures, no rhythm")

    def ending(self) -> None:
        """One clean stroke of everything: on the last big moment, or the last downbeat that still has music."""
        s = self.s
        i, sec = len(s.sections) - 1, s.sections[-1]
        if i and sec.energy <= 0.3 and not sec.pulse:
            # the music falls away: the stroke is where it lets go, and only a few high notes answer
            t = sec.start
            self.notes = [n for n in self.notes if n.time < t - 0.02 or n.kind == "celesta"]
            self.arrive(t, 0.35 if s.sections[i - 1].energy < 0.8 or self.quiet_five(i - 1) else 0.6, i)
            self.broken(t, 0.0, 3, True, i, -2)
            self.report.lines.append(f"  {t:7.2f} s  the last stroke")
            return
        late = [t for t, a in s.accents if t > sec.end - 10 and a >= 0.4 and self.music.at(t + 0.2) > -14]
        if late:
            t = late[-1]
        elif sec.pulse:
            downs = [s.time(b) for b, _ in s.bars(i)[1:]]
            t = max((t for t in downs if t < sec.end - 0.4 and self.music.at(t + 0.3) > -14), default=None)
            if t is None:
                return
        else:
            return
        self.notes = [n for n in self.notes if n.time < t - 0.02]
        if self.last_toll < t:
            self.last_toll = min(self.last_toll, t - 14)
        self.arrive(t, 0.9, i)
        self.broken(t, 0.0, 3, False, i)
        self.report.lines.append(f"  {t:7.2f} s  the last stroke")

    def write(self) -> list[Note]:
        s = self.s
        for i, sec in enumerate(s.sections):
            self.report.lines.append(f"{sec.start:7.2f} to {sec.end:7.2f} s  {sec.name}, energy {sec.energy:.2f}, {'pulse' if sec.pulse else 'free'}")
            if sec.pulse:
                self.pulsed(i)
                last = sec.start
                for t, a in s.accents:
                    # a big moment on a beat of the section, away from its start and from the last one
                    if last + 4 < t < sec.end - 0.5 and a >= 0.6 and abs(s.beat(t) - round(s.beat(t))) < 0.12:
                        t = last = s.time(round(s.beat(t)))
                        if self.quiet_five(i):
                            self.put(t, "triangle", 0, 2 * a - 3, "arrival", i)
                            self.toll(t, i, -3)
                        else:
                            self.arrive(t, a, i, min(2.0, 2 * self.beat_length(s.beat(t))))
            else:
                self.free(i)
        self.ending()
        return self.tidy()

    def quiet_five(self, i: int) -> bool:
        """A section of five slow beats, which bears no more than single soft strokes."""
        s = self.s.sections[i]
        return s.pulse and (s.meter or self.s.meter) == 5 and self.beat_length(self.s.beat(s.start)) > 0.85

    def tidy(self) -> list[Note]:
        """Where two parts wrote for one moment only the stronger shake stays, and nothing is struck twice."""
        rank = {"shake": 2, "light": 1, "ghost": 0}
        kept: dict[tuple, Note] = {}
        for n in sorted(self.notes, key=lambda n: (n.time, n.kind, n.which)):
            spot = "sleigh" if n.kind in rank else (n.kind, n.which if n.kind in ("glock", "celesta") else 0)
            key = (round(n.time * 25), spot)
            for near in (key, (key[0] - 1, spot)):
                old = kept.get(near)
                if old and abs(old.time - n.time) < 0.04:
                    key = near
                    break
            else:
                old = None
            if old is None or (rank.get(n.kind, 0), n.gain) > (rank.get(old.kind, 0), old.gain):
                kept[key] = n
        return sorted(kept.values(), key=lambda n: (n.time, n.kind, n.which))


# ---- the playing


@functools.cache
def room() -> np.ndarray:
    """The echo of a small hall, a little different on each side."""
    rng = np.random.default_rng(1857)
    n, wait = int(1.5 * RATE), int(0.02 * RATE)
    t = np.arange(n) / RATE
    ir = rng.standard_normal((n, 2)) * (np.exp(-t / 0.26) * np.minimum(1, t / 0.012))[:, None]
    ir = signal.sosfilt(signal.butter(1, (500, 6000), "bandpass", fs=RATE, output="sos"), ir, axis=0)
    ir /= np.sqrt((ir**2).sum(axis=0))
    return np.concatenate([np.zeros((wait, 2)), ir])


def play(notes: list[Note], follow: np.ndarray) -> dict[str, np.ndarray]:
    """The layers of the ensemble, and the room they all sound in; `follow` is the gain of the whole at each sample."""
    n = len(follow)
    layers = {name: np.zeros((n, 2)) for name in ROOM}
    for note in notes:
        x, front = sound(note.kind, note.which)
        at = round(note.time * RATE)
        if at >= n:
            continue
        a = (PAN[note.kind] + 1) * np.pi / 4
        # where the music falls away just after, the bells go with it
        gain = 10 ** (note.gain / 20) * min(follow[min(n - 1, at + RATE // 10)], follow[min(n - 1, at + RATE)])
        for side, share in enumerate((np.cos(a), np.sin(a))):
            audio.add(layers[LAYER[note.kind]][:, side], x, at - front, gain * share)
    if notes:
        send = sum(ROOM[name] * x for name, x in layers.items())
        layers["room"] = signal.oaconvolve(send, room(), axes=0)[:n]
    return layers
