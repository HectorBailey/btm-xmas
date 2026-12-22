"""Strings of Christmas lights on the metal extractors, the solar collectors and the wind turbines.

A bulb is a small box on a piece of the model, so it moves with the piece. Its colour is a texture of the mod's own whose
frames dim one colour of the string after another: the game plays a texture's frames on the pieces a script keeps out of
the cached picture (spinning arms, rotors, the Core solar), which twinkle, and shows frame 0, all lit, on the others.
"""

from __future__ import annotations

import math
import struct
from dataclasses import dataclass

from ..context import Context, Part, data
from ..model import Model, Piece, Point, along, box, full_box, moves_centre

# Each colour of a string: its texture, and its palette indices lit and dimmed.
COLOURS = (("xmasred", 249, 205), ("xmasgold", 208, 180), ("xmasgreen", 250, 236), ("xmasblue", 226, 108))
TICKS = 12  # 30 to the second
TEXTURES = "textures/xmaslite.gaf"


@dataclass(frozen=True)
class String:
    """Bulbs along a path on a piece. A stop of the path is a point, or the number of one of the piece's vertices."""

    piece: str
    path: tuple[int | Point, ...]
    count: int
    closed: bool = False
    shift: Point = (0.0, 0.0, 0.0)  # added to every bulb
    spread: float = 0.0  # how far each bulb is pushed away from the piece's upright axis
    half: float = 1.2  # half a bulb's width


def turned(string: String, degrees: float, about: tuple[float, float]) -> String:
    """The same string on another arm of a piece with several arms round an upright axis."""
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    cx, cz = about
    path = tuple((cx + (x - cx) * c - (z - cz) * s, y, cz + (x - cx) * s + (z - cz) * c) for x, y, z in string.path)
    return String(string.piece, path, string.count, string.closed, string.shift, string.spread, string.half)


def spiral(turns: float, low: tuple[float, float], high: tuple[float, float], centre: tuple[float, float]) -> tuple[Point, ...]:
    """A path that winds up a tower, from (height, radius) to (height, radius)."""
    steps = int(turns * 12)
    out = []
    for i in range(steps + 1):
        t = i / steps
        a = 2 * math.pi * turns * t
        r = low[1] + (high[1] - low[1]) * t
        out.append((centre[0] + math.sin(a) * r, low[0] + (high[0] - low[0]) * t, centre[1] + math.cos(a) * r))
    return tuple(out)


def spoke(piece: str, x: float, y: float, z: float) -> String:
    """Two bulbs on a rotor's blade, given where the blade ends."""
    return String(piece, ((x * 0.55, y * 0.55, z), (x * 0.96, y * 0.96, z)), 2, half=1.4)


MOHO_ARM = (
    String("extractor", ((4.2, -1.3, 8.0), (4.2, -1.3, 29.0)), 4, half=1.3),
    String("extractor", ((-3.9, -1.3, 11.5), (-3.9, -1.3, 25.5)), 3, half=1.3),
)
HANDS = (("hand1", 2, 3), ("hand2", 2, 3), ("hand3", 2, 3))

STRINGS: dict[str, tuple[String, ...]] = {
    "armmex": (
        String("base", tuple((x * 1.05, 11.0, z * 1.05) for x, z in ((7.2, 3.2), (3.1, 7.4), (-2.9, 7.4), (-7.2, 3.2), (-7.2, -2.8), (-3.1, -7.0), (2.9, -7.0), (7.2, -2.9))), 8, closed=True, spread=1.0),
        String("arms", ((5.0, 2.2, 0.0), (14.0, 2.2, 0.0)), 3),
        String("arms", ((-5.0, 2.2, 0.0), (-14.0, 2.2, 0.0)), 3),
        String("arms", (32, 34, 38, 36), 4, closed=True, shift=(0.0, 3.1, 0.0), spread=0.5),
        String("arms", (51, 48, 52, 55), 4, closed=True, shift=(0.0, 3.1, 0.0), spread=0.5),
    ),
    "cormex": (
        String("base", (6, 7, 8, 9, 10, 11), 12, closed=True, shift=(0.0, 0.5, 0.0), spread=0.3),
        String("arms", (0, 1, 2), 3, closed=True, shift=(0.0, -1.2, 0.0), spread=0.6),
        *(String(piece, (a, b), 2, shift=(0.0, 0.6, 0.0)) for piece, a, b in HANDS),
    ),
    "armmoho": (
        String("base", tuple(range(12, 20)), 8, closed=True, shift=(0.0, 0.6, 0.0), half=1.4),
        *(turned(s, a, (0.1, -0.1)) for a in (0, 120, 240) for s in MOHO_ARM),
    ),
    "cormoho": (
        String("base", (6, 7, 8, 9, 10, 11), 18, closed=True, shift=(0.0, 0.5, 0.0), half=1.4),
        String("shell", (3, 4, 9, 7, 5, 6, 12, 10), 10, closed=True, half=1.4),
    ),
    "armsolar": (
        String("base", (17, 18, 22, 21), 12, closed=True, shift=(0.0, 0.6, 0.0)),
        *(String(f"dish{n}", (1, 2, 6, 7), 7) for n in (1, 2, 3, 4)),
    ),
    "corsolar": (
        String("shell", (1, 10, 5, 7), 12, closed=True, spread=0.6),
        *(
            String(f"leg{n}", tuple((x * sx, 0.8, z * sz) for x, z in ((21.4, -3.4), (21.4, 7.9), (10.1, 21.4), (-3.4, 21.4))), 5)
            for n, sx, sz in ((1, -1, -1), (2, 1, -1), (3, 1, 1), (4, -1, 1))
        ),
    ),
    "armwin": (
        String("base", spiral(2.5, (27.0, 8.2), (56.0, 5.8), (0.3, -0.3)), 14, half=1.4),
        String("base", (43, 42, 27, 24, 28, 31, 41, 40), 8, closed=True, shift=(0.0, 0.6, 0.0), half=1.4),
        String("post", (24, 25, 26, 27), 4, shift=(0.0, 0.4, 0.0), half=1.4),
        *(spoke("blades", x, y, -6.9) for x, y in ((-21.0, -36.0), (-20.5, 35.7), (41.5, 0.1))),
    ),
    "corwin": (
        String("base", (1, 12, 13, 14, 15, 10, 9, 2), 10, closed=True, spread=0.8, half=1.4),
        String("cradle", (37, 36, 35), 4, shift=(0.0, 0.8, -2.0), half=1.4),
        String("cradle", (23, 33, 34), 4, shift=(0.0, 0.8, -2.0), half=1.4),
        *(spoke("fan", x, y, -3.5) for x, y in ((28.5, 20.5), (2.9, -35.4), (-32.0, 14.7))),
    ),
}


def textures() -> bytes:
    """The bulbs' textures: a GAF file (its layout: files/src/gaf.rs of btm) of plain 8 by 8 frames."""
    size, frames = 8, len(COLOURS) + 1
    entry_size, frame_size = 40 + 8 * frames, 24 + size * size
    out = bytearray(struct.pack("<3I", 0x00010100, len(COLOURS), 0))
    first = len(out) + 4 * len(COLOURS)
    each = entry_size + frame_size * frames
    out += struct.pack(f"<{len(COLOURS)}I", *(first + each * i for i in range(len(COLOURS))))
    for number, (name, lit, dim) in enumerate(COLOURS):
        start = len(out)
        out += struct.pack("<HHI32s", frames, 1, 0, name.encode())
        for f in range(frames):
            out += struct.pack("<II", start + entry_size + frame_size * f, TICKS)
        for f in range(frames):
            at = len(out) + 24
            out += struct.pack("<HHhhBBHIII", size, size, 0, 0, 9, 0, 0, 0, at, 0)
            out += bytes([dim if f == number + 1 else lit]) * (size * size)
    return bytes(out)


def bulbs(string: String, piece: Piece) -> list[Point]:
    stops = [piece.points[s] if isinstance(s, int) else s for s in string.path]
    out = []
    for x, y, z in along(stops, string.count, string.closed):
        reach = math.hypot(x, z) or 1.0
        out.append(
            (
                x + string.shift[0] + x / reach * string.spread,
                y + string.shift[1],
                z + string.shift[2] + z / reach * string.spread,
            )
        )
    return out


def build(ctx: Context) -> list[Part]:
    parts = [data(TEXTURES, textures())]
    for name, strings in STRINGS.items():
        path = f"objects3d/{name}.3do"
        model = Model(ctx.read(path))
        top = model.top()
        number = 0
        for string in strings:
            piece = model.piece(string.piece)
            # No bulb makes the model taller: the simulation takes a unit's height from it.
            ceiling = model.headroom(piece) - string.half
            if piece.parent < 0:
                ceiling = min(ceiling, max(y for _, y, _ in piece.points) - string.half)
            for x, y, z in bulbs(string, piece):
                make = box if piece.parent < 0 else full_box
                piece.added.add(make((x, min(y, ceiling), z), (string.half,) * 3, COLOURS[number % len(COLOURS)][0]))
                number += 1
        if model.top() > top:
            raise ValueError(f"the lights make {name} taller")
        # Every one of these units has its base, the root piece, as its SweetSpot.
        if moves_centre(model.pieces[0]) > 0:
            raise ValueError(f"the lights move the point others aim at on {name}")
        parts.append(data(path, model.write()))
    return parts
