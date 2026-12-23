"""Tracks that tanks and robots leave in the settled snow: the script xmas/tracks.lua, which the settling snow's calls."""

from __future__ import annotations

from pathlib import Path

from ..context import Context, Part, lua


def build(ctx: Context) -> list[Part]:
    return [lua("tracks.lua", (Path(__file__).parents[1] / "tracks.lua").read_bytes(), synced=False)]
