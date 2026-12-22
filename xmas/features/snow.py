"""Snow over the battle view, and red and green nano particles: the script xmas/snow.lua."""

from __future__ import annotations

from pathlib import Path

from ..context import Context, Part, lua


def build(ctx: Context) -> list[Part]:
    return [lua("snow.lua", (Path(__file__).parents[1] / "snow.lua").read_bytes(), synced=False)]
