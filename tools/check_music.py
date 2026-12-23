"""Checks the festive music by measurement: are the bells in time, in tune and in balance?

    uv run tools/check_music.py [N ...] [--game DIR] [--sections] [--music]

For each scored track it plays the ensemble alone, finds where sounds are heard to start in that audio (knowing nothing of the
notes, the soft rolls left out), and measures how far each lies from the score's nearest half beat (or third). Chance would give an eighth of a beat in the
median. In parts without a pulse it looks for an attack at each gesture's place instead. --music tells where the music's
own attacks lie against the same grid, which checks the score and not the bells.
It fails when a track's median error is 5 ms or more, or its 95th percentile 12 ms or more, or the mix would clip.
"""

from __future__ import annotations

import argparse
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy import signal
from scipy.ndimage import maximum_filter1d, uniform_filter1d

sys.path.insert(0, str(Path(__file__).parents[1]))

from xmas import audio, orchestra
from xmas.context import Context
from xmas.features import music

RATE = orchestra.RATE
HOP = 22  # half a millisecond


def hush(x: np.ndarray) -> np.ndarray:
    """Noise at -180 dB, which keeps the filters off numbers too small to be quick with."""
    return np.random.default_rng(0).standard_normal(len(x)) * 1e-9


def attacks(x: np.ndarray) -> np.ndarray:
    """Where sounds start (seconds): the energy above 700 Hz over 5 ms rises by 4 dB on what the 25 ms before had, and to within
    24 dB of the loudest within two seconds. The moment is where the rise is half done."""
    y = signal.sosfilt(signal.butter(2, 700, "highpass", fs=RATE, output="sos"), x + hush(x))
    p = np.add.reduceat(y**2, np.arange(0, len(y), HOP)) / HOP + 1e-12
    fps = RATE / HOP
    now = uniform_filter1d(p, 9)
    before = np.concatenate([np.full(6, 1e-12), uniform_filter1d(p, 50)])
    # what the 25 ms up to 3 ms ago had
    before = np.concatenate([np.full(25, 1e-12), before])[: len(p)]
    ahead = np.roll(now, -5)
    rise = 10 * np.log10(ahead / before)
    loud = maximum_filter1d(now, int(4 * fps))
    ok = (rise > 4) & (ahead > loud / 250)
    top = maximum_filter1d(np.where(ok, rise, 0), int(0.09 * fps))
    found = []
    for i in np.nonzero(ok & (rise == top))[0]:
        a, b = max(0, i - 24), i + 24
        part = uniform_filter1d(p[a:b], 4)
        k = int(part.argmax())
        low = before[i]
        half = low + (part[k] - low) / 2
        under = np.nonzero(part[: k + 1] < half)[0]
        at = a + (under[-1] + 1 if len(under) else 0)
        if not found or at / fps - found[-1] > 0.05:
            found.append(at / fps)
    return np.array(found)


def flux(x: np.ndarray) -> np.ndarray:
    """How strongly the music's sound rises at each half millisecond, in six bands."""
    out = 0
    for lo, hi in ((60, 160), (160, 400), (400, 1000), (1000, 2500), (2500, 6000), (6000, 14000)):
        y = signal.sosfiltfilt(signal.butter(2, (lo, hi), "bandpass", fs=RATE, output="sos"), x)
        e = np.log(uniform_filter1d(np.add.reduceat(y**2, np.arange(0, len(y), HOP)), 12) + 1e-7)
        out = out + np.maximum(0, np.roll(e, -6) - np.roll(e, 6))
    return out


def check(job: tuple[int, bytes, bytes, bool, bool]) -> tuple[int, bool, str]:
    n, raw, score_raw, by_section, against = job
    score = orchestra.Score.read(score_raw)
    x = audio.decode_mp3(raw)
    layers, notes, _ = music.arranged(x, score)
    # one channel tells as much, scaled so that a sound in the middle keeps its loudness
    layers1 = {name: (a[:, 0] + a[:, 1]) / 2**0.5 for name, a in layers.items()}
    # a roll of bells is many small strokes and no attack; it is only heard to grow
    found = attacks(sum(a for name, a in layers1.items() if name != "swell"))
    pulse = [s for s in score.sections if s.pulse]
    errors, chance = [], []
    for t in found:
        if any(s.start - 0.02 <= t < s.end for s in pulse):
            b = score.beat(t)
            steps = score.division * (2 if score.time(b + 1) - score.time(b) > 0.85 and score.division == 2 else 1)
            errors.append((t - score.time(round(b * steps) / steps)) * 1000)
            chance.append((score.time(b + 1) - score.time(b)) * 250 / steps)
    errors = np.array(errors)
    planned = np.array([m.time for m in notes if m.kind in ("shake", "light", "ghost", "glock", "celesta", "tubular")])
    miss = np.array([np.abs(found - t).min() * 1000 if len(found) else 999 for t in planned])
    free = np.array([e for e, t in zip(miss, planned) if e < 60 and not any(s.start - 0.02 <= t < s.end for s in pulse)])
    whole = audio.loudness(x, RATE)
    mix = music.mixed(x, layers, whole)
    peak, after = float(np.abs(mix).max()), audio.loudness(mix, RATE)

    pitched = [m for m in notes if m.kind in ("glock", "celesta", "tubular")]
    on = total = 0.0
    for m in pitched:
        c, e = score.chord(m.time), 10 ** (m.gain / 10)
        total += e
        on += e if c and round(m.which) % 12 in orchestra.tones(c) else 0

    lag = ""
    if pulse and against:
        f, fps = flux((x[:, 0] + x[:, 1]) / 2), RATE / HOP
        shift = np.arange(-160, 161)
        fold = np.zeros(len(shift))
        for s in pulse:
            for b in range(int(np.ceil(score.beat(s.start))), int(score.beat(s.end))):
                at = int(score.time(b) * fps)
                if 200 < at < len(f) - 200:
                    fold += f[at + shift]
        smooth = uniform_filter1d(fold, 9)
        lag = f" | music {shift[smooth.argmax()] / fps * 1000:+5.0f} ms (x{smooth.max() / np.median(fold):.1f})"

    power = {name: audio.power_blocks(a + hush(a), RATE, 0.4, 0.1) for name, a in layers1.items()}
    power["music"] = audio.power_blocks(x, RATE, 0.4, 0.1)

    def under(name: str) -> float:
        own = power[name]
        if own.max() < 1e-12:
            return np.nan
        return whole - audio.lufs(own[own > own.max() / 30].mean())

    ok = peak <= 0.9401
    if len(errors):
        med, p95 = np.median(np.abs(errors)), np.percentile(np.abs(errors), 95)
        ok &= med < 5 and p95 < 12
        timing = f"{len(errors):4d} attacks, median {med:4.1f} p95 {p95:5.1f} mean {errors.mean():+5.1f} ms (chance {np.median(chance):3.0f})"
    else:
        timing = f"{'no pulse':56s}"
    if len(free):
        ok &= np.median(free) < 5 and np.percentile(free, 95) < 12
    timing += f" | free: {len(free):3d} notes, p95 {np.percentile(free, 95) if len(free) else 0:4.1f} ms"
    timing += f" | heard {100 * (miss < 12).mean() if len(miss) else 0:3.0f}%"
    line = f"{n:2d} {'ok  ' if ok else 'FAIL'} {timing} | on chord {100 * on / total if total else 100:3.0f}% of {len(pitched):3d}"
    line += f" | under: sleigh {under('sleigh'):4.1f} swell {under('swell'):4.1f} bells {under('bells'):4.1f} tubular {under('tubular'):4.1f} tri {under('triangle'):4.1f}"
    line += f" | peak {peak:.2f}, loudness {after - whole:+.2f} dB{lag}"
    if by_section:
        for s in score.sections:
            a, b = int(s.start * 10), max(int(s.start * 10) + 1, int(s.end * 10) - 3)
            m = audio.lufs(power["music"][a:b].mean())
            parts = []
            for name in layers:
                p = audio.lufs(power[name][a:b].mean())
                if p - m > -45:
                    parts.append(f"{name} {p - m:+.0f}")
            count = sum(s.start - 0.02 <= e.time < s.end - 0.02 for e in notes)
            line += f"\n      {s.start:6.1f} {s.end:6.1f} {'pulse' if s.pulse else 'free '} e{s.energy:.2f} {s.name[:26]:26s} {count / (s.end - s.start):4.1f} notes/s  dB to the music: {', '.join(parts)}"
    return n, bool(ok), line


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("track", type=int, nargs="*", help="only these tracks")
    ap.add_argument("--game", type=Path, default=Path(os.environ.get("GAME", Path.home() / ".rwe/Data")), help="the game directory")
    ap.add_argument("--sections", action="store_true", help="also the balance of each section")
    ap.add_argument("--music", action="store_true", help="also where the music's own attacks lie against the grid (slower)")
    ap.add_argument("--jobs", type=int, default=min(6, os.cpu_count() or 1), help="how many tracks at once")
    args = ap.parse_args()
    seen, jobs = set(), []
    for i, (raw, score) in enumerate(music.tracks(Context(game_dir=args.game.expanduser(), cache_dir=Path(".cache")))):
        if score is None:
            print(f"{i:2d} has no score")
        elif raw not in seen and (not args.track or i in args.track):
            seen.add(raw)
            jobs.append((i, raw, score, args.sections, args.music))
    good = True
    with ProcessPoolExecutor(args.jobs) as pool:
        for _, ok, line in pool.map(check, jobs):
            print(line, flush=True)
            good &= ok
    raise SystemExit(0 if good else 1)


if __name__ == "__main__":
    main()
