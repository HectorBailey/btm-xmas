"""Red and green nano particles: the script xmas/nano.lua."""

from __future__ import annotations

from pathlib import Path

from ..context import Context, Part, lua


def build(ctx: Context) -> list[Part]:
    return [lua("nano.lua", (Path(__file__).parents[1] / "nano.lua").read_bytes(), synced=False)]
