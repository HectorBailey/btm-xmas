"""A gold star or a Christmas tree round the selected units: the script xmas/selection.lua."""

from __future__ import annotations

from pathlib import Path

from ..context import Context, Part, lua


def build(ctx: Context) -> list[Part]:
    return [lua("selection.lua", (Path(__file__).parents[1] / "selection.lua").read_bytes(), synced=False)]
