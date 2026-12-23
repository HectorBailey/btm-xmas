"""Writes a WAV of a track with its festive ensemble, or of the ensemble alone, and tells what is played where.

    uv run tools/preview_music.py 4 out.wav --from 30 --seconds 20
    uv run tools/preview_music.py 4 bells.wav --layers              (the ensemble alone, at its level in the mix)
    uv run tools/preview_music.py 4 sleigh.wav --layers sleigh      (one layer: sleigh, swell, triangle, bells, tubular, room)
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from xmas import audio, orchestra
from xmas.context import Context
from xmas.features import music


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("track", type=int)
    ap.add_argument("out", type=Path, help="the WAV to write")
    ap.add_argument("--from", dest="start", type=float, default=0, help="seconds into the track")
    ap.add_argument("--seconds", type=float, help="how long; to the end unless given")
    ap.add_argument("--layers", nargs="?", const="all", choices=["all", *orchestra.ROOM, "room"], help="the ensemble alone, or one layer of it")
    ap.add_argument("--original", action="store_true", help="the game's own track, to compare")
    ap.add_argument("--score", type=Path, help="another score than xmas/scores/N.json")
    ap.add_argument("--game", type=Path, default=Path(os.environ.get("GAME", Path.home() / ".rwe/Data")), help="the game directory")
    args = ap.parse_args()
    raw, score = music.tracks(Context(game_dir=args.game.expanduser(), cache_dir=Path(".cache")))[args.track]
    x = audio.decode_mp3(raw)
    if args.score:
        score = args.score.read_bytes()
    if not args.original:
        if score is None:
            raise SystemExit(f"track {args.track} has no score")
        layers, _, lines = music.arranged(x, orchestra.Score.read(score))
        print("\n".join(lines), file=sys.stderr)
        x = music.mixed(x, layers) if not args.layers else sum(layers.values()) if args.layers == "all" else layers[args.layers]
    a = int(args.start * orchestra.RATE)
    b = len(x) if args.seconds is None else a + int(args.seconds * orchestra.RATE)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(audio.write_wav(x[a:b], orchestra.RATE))


if __name__ == "__main__":
    main()
