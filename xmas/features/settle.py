"""Snow settling on the ground: the script xmas/settle.lua, and the pictures it lays down.

Each picture is a soft-edged patch of grains, in four shapes and LEVELS depths. The script lays them 32 pixels apart, so
that several overlap everywhere and no edge shows.
"""

from __future__ import annotations

import struct
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter

from ..context import Context, Part, data, lua

PICTURES = "anims/xmassnow.gaf"
SHAPES, LEVELS = 4, 12
WIDTH, HEIGHT = 88, 64
CLEAR = 9
# The share of a patch's middle that is snow at its deepest.
THICK = 0.52


def _palette(ctx: Context, *wanted: tuple[int, int, int]) -> list[int]:
    raw = np.frombuffer(ctx.read("palettes/palette.pal")[:1024], np.uint8).reshape(256, 4)[:, :3].astype(int)
    return [int(((raw - np.array(w)) ** 2).sum(axis=1).argmin()) for w in wanted]


def _frames(ctx: Context) -> list[list[bytes]]:
    white, pale, shade = _palette(ctx, (250, 252, 255), (218, 226, 238), (180, 192, 212))
    rng = np.random.default_rng(2512)
    y, x = np.mgrid[0:HEIGHT, 0:WIDTH]
    out = []
    for _ in range(SHAPES):
        reach = np.hypot((x - WIDTH / 2 + 0.5) / (WIDTH / 2), (y - HEIGHT / 2 + 0.5) / (HEIGHT / 2))
        # an uneven outline, so that the patches don't read as ovals
        lumps = gaussian_filter(rng.standard_normal((HEIGHT, WIDTH)), 6)
        body = np.clip(1.05 - reach + 0.35 * lumps / np.abs(lumps).max(), 0, 1)
        body = body * body * (3 - 2 * body)
        # clumps several pixels across with grains at their edges, each pixel with the depth at which it shows
        fine, clumps = (gaussian_filter(rng.standard_normal((HEIGHT, WIDTH)), (0.8 * size, size)) for size in (0.8, 2.6))
        grain = 0.8 * fine / fine.std() + clumps / clumps.std()
        order = grain.ravel().argsort().argsort().reshape(grain.shape) / grain.size
        tone = rng.random((HEIGHT, WIDTH))
        levels = []
        for level in range(1, LEVELS + 1):
            deep = THICK * body * (level / LEVELS) ** 0.9 - order
            there = deep > 0
            # white where it is deep, bluer towards the edge of a clump
            colour = np.where(deep + 0.12 * tone > 0.13, white, np.where(deep + 0.06 * tone > 0.045, pale, shade))
            levels.append(np.where(there, colour, CLEAR).astype(np.uint8).tobytes())
        out.append(levels)
    return out


def pictures(ctx: Context) -> bytes:
    """A GAF file (its layout: files/src/gaf.rs of btm) with an entry for each shape and a plain frame for each depth."""
    entry, frame = 40 + 8 * LEVELS, 24 + WIDTH * HEIGHT
    out = bytearray(struct.pack("<3I", 0x00010100, SHAPES, 0))
    first = len(out) + 4 * SHAPES
    each = entry + frame * LEVELS
    out += struct.pack(f"<{SHAPES}I", *(first + each * i for i in range(SHAPES)))
    for i, levels in enumerate(_frames(ctx)):
        start = len(out)
        out += struct.pack("<HHI32s", LEVELS, 1, 0, f"snow{i + 1}".encode())
        for f in range(LEVELS):
            out += struct.pack("<II", start + entry + frame * f, 1)
        for pixels in levels:
            at = len(out) + 24
            out += struct.pack("<HHhhBBHIII", WIDTH, HEIGHT, WIDTH // 2, HEIGHT // 2, CLEAR, 0, 0, 0, at, 0)
            out += pixels
    return bytes(out)


def build(ctx: Context) -> list[Part]:
    script = (Path(__file__).parents[1] / "settle.lua").read_bytes()
    return [data(PICTURES, pictures(ctx)), lua("settle.lua", script, synced=False)]
