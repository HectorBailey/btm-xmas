"""Elf hats on everything that moves and builds: a green cone, a red zigzag brim and a gold bell.

The hats keep the Santa hats' rules (hats.py): no model gets taller, and nothing reaches past the outline of the piece
that others aim at. Each sits at the front of its unit, or on the bridge of a ship, clear of the doors the nano arm comes
out of. On a unit whose top opens it sits on the part that opens, and goes with it.
"""

from __future__ import annotations

import math
import struct
from dataclasses import dataclass

from ..context import Context, Part, data
from ..model import Model, Point, Shape, moves_centre, outward
from .hats import SIDES, ball, ring, tone, tube

# Palette indices from dark to light.
GREENS = (237, 236, 235, 234, 233)
REDS = (204, 203, 202, 201, 249)
GOLDS = (198, 197, 196, 195, 193)

# The cloth, for a brim of radius 1: how far out towards the tip, how far up, its radius, and how far it has tipped over.
CLOTH = ((0.0, 0.1, 0.84, 0), (0.3, 0.8, 0.68, 25), (0.6, 1.1, 0.58, 42), (0.95, 1.25, 0.46, 60), (1.35, 1.27, 0.34, 74), (1.75, 1.2, 0.22, 85))
BELL = (2.05, 1.05, 0.36)
OPEN = math.inf
CLEAR = 1.0  # how far the hat keeps above the model under it, where the model's height leaves room


@dataclass(frozen=True)
class Elf:
    piece: str
    centre: Point  # the middle of the brim, in the model at rest
    size: float  # the brim's radius
    lean: float = 0.0  # which way the tip points: 0 is backwards, 90 to the +x side
    rise: float = 1.0  # stretches the hat upwards
    reach: float = 1.0  # stretches the tip outwards


ELVES = {
    # Kbots. The Arm one's shell and the advanced Core one's upper case swing aside to build, each with its hat.
    "armck": Elf("lflap", (5.5, 24.2, -5.0), 4.2, lean=60),
    "armack": Elf("torso", (0.0, 22.0, -0.5), 3.3),
    "corck": Elf("torso", (3.6, 27.6, -3.8), 3.9, reach=0.8),
    "corack": Elf("rnanocase", (0.5, 30.2, 7.0), 4.0),
    # Vehicles and hovercraft, on the cab.
    "armcv": Elf("base", (0.0, 15.6, -19.5), 4.3, lean=40, rise=1.3),
    "armacv": Elf("base", (-0.5, 18.0, -18.5), 4.3, lean=40, rise=1.1),
    "armch": Elf("base", (0.0, 14.8, -17.0), 4.2, lean=40),
    "corcv": Elf("base", (0.0, 15.6, -17.5), 4.3, lean=40, rise=1.2),
    "coracv": Elf("base", (0.0, 16.2, -17.5), 4.4, lean=40, rise=1.3),
    "corch": Elf("base", (0.0, 12.6, -17.0), 4.2, lean=40),
    # Ships, on the bridge, and submarines, on the nose.
    "armcs": Elf("base", (0.0, 14.8, -11.5), 5.0, lean=50),
    "corcs": Elf("base", (0.0, 17.2, 21.0), 4.6),
    "armacsub": Elf("base", (0.0, 13.2, -20.0), 4.5, lean=30),
    "coracsub": Elf("base", (0.0, 8.9, -23.0), 4.5, reach=0.85),
    # Aircraft, laid back from the cockpit.
    "armca": Elf("base", (4.0, 7.0, -16.0), 4.0),
    "armaca": Elf("base", (0.0, 8.4, -15.5), 4.0),
    "armcsa": Elf("cab", (-11.0, 6.2, -15.5), 4.0),
    "corca": Elf("base", (0.0, 8.8, -16.0), 4.0),
    "coraca": Elf("base", (0.0, 7.8, -16.0), 4.0),
    "corcsa": Elf("base", (0.0, 8.6, -15.0), 4.0),
}


def zigzag(size: float) -> Shape:
    """The brim: a band with eight points that stand out all round it."""
    low, high = -0.16 * size, 0.2 * size
    band = [((0.0, y, 0.0), ring((0.0, y, 0.0), size * wide)) for y, wide in ((low, 0.95), (high, 0.95), (high, 0.78))]
    shape = tube(band, REDS, OPEN)
    points = Shape()
    for (ax, _, az), (bx, _, bz) in zip(band[0][1], band[0][1][1:] + band[0][1][:1]):
        mx, mz = (ax + bx) / 2, (az + bz) / 2
        first = len(points.points)
        points.points += [(ax, high, az), (bx, high, bz), (mx * 1.45, low, mz * 1.45)]
        corners = outward(points, (first, first + 1, first + 2), (mx, low - size, mz))
        points.faces.append((corners, tone(points, corners, REDS)))
    shape.add(points)
    return shape


def make(elf: Elf) -> Shape:
    """A hat round the origin in its full height, turned to its lean."""
    s = elf.size
    rings = []
    for out, up, wide, tilt in CLOTH:
        middle = (0.0, up * s * elf.rise, out * s * elf.reach)
        rings.append((middle, ring(middle, wide * s, tilt)))
    # The brim comes first: where the hat is pressed flat, the later of two faces is the one that shows.
    shape = zigzag(s)
    shape.add(tube(rings, GREENS, OPEN))
    # Seen from below when the piece it sits on swings open.
    under = Shape(ring((0.0, -0.16 * s, 0.0), s * 0.95))
    under.faces.append((outward(under, tuple(range(SIDES)), (0.0, s, 0.0)), REDS[1]))
    shape.add(under)
    out, up, radius = BELL
    shape.add(ball((0.0, up * s * elf.rise, out * s * elf.reach), radius * s, GOLDS, OPEN))
    c, d = math.cos(math.radians(elf.lean)), math.sin(math.radians(elf.lean))
    # A turn round the upright axis, which keeps every face's winding.
    shape.points = [(x * c + z * d, y, z * c - x * d) for x, y, z in shape.points]
    return shape


def aim_piece(cob: bytes) -> str:
    """The piece a unit's SweetSpot script answers with: the one that others aim at."""
    head = struct.unpack_from("<11i", cob)
    scripts, count, starts, names, pieces, code = head[1], head[2], head[6], head[7], head[8], head[9]

    def text(table: int, i: int) -> str:
        at = struct.unpack_from("<i", cob, table + 4 * i)[0]
        return cob[at : cob.index(0, at)].decode("latin-1")

    for i in range(scripts):
        if text(names, i).lower() == "sweetspot":
            at = code + 4 * struct.unpack_from("<i", cob, starts + 4 * i)[0]
            local, push, piece, pop = struct.unpack_from("<4i", cob, at)
            if (local, push, pop) == (0x10022000, 0x10021001, 0x10023002) and 0 <= piece < count:
                return text(pieces, piece)
    raise ValueError("no SweetSpot script this can read")


def build(ctx: Context) -> list[Part]:
    parts = []
    for name, elf in ELVES.items():
        path = f"objects3d/{name}.3do"
        model = Model(ctx.read(path))
        top = model.top()
        piece = model.piece(elf.piece)
        aimed = model.piece(aim_piece(ctx.read(f"scripts/{name}.cob")))
        origin = model.origin(piece)
        x, y, z = (c - o for c, o in zip(elf.centre, origin))
        ceiling = model.headroom(piece)
        if piece is aimed:
            ceiling = min(ceiling, max(p[1] for p in piece.points))
        hat = make(elf)
        # Pressed down where it is too tall, and up where what it lies on would come through. The faces keep the way they
        # looked in the full hat, so a flattened cone still shows its upper side.
        points = []
        for px, py, pz in hat.points:
            floor = model.surface(px + elf.centre[0], pz + elf.centre[2]) - origin[1] + CLEAR
            points.append((px + x, min(max(py + y, floor), ceiling), pz + z))
        hat.points = points
        piece.added = hat
        if model.top() > top:
            raise ValueError(f"the hat makes {name} taller")
        if moves_centre(aimed) > 0:
            raise ValueError(f"the hat moves the point others aim at on {name} by up to {moves_centre(aimed):.2f}")
        parts.append(data(path, model.write()))
    return parts
