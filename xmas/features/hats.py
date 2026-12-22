"""Santa hats on the Commanders, and on the decoys, which would give themselves away without one.

A hat lies back over the head instead of standing up, and no part of it is higher than the model was: the simulation
takes a unit's height from its model, for the shots that hit it, the point others aim at and how far it sees.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from ..context import Context, Part, data
from ..model import Model, Point, Shape, moves_centre, normal, outward

# Palette indices from dark to light. A unit that can move is drawn without shading, so the hat has its own.
REDS = (204, 203, 202, 201, 249)
WHITES = (84, 83, 82, 81, 80)
LIGHT = (-0.45, 0.75, -0.48)
SIDES = 8


@dataclass(frozen=True)
class Hat:
    piece: str
    centre: Point  # the middle of the fur brim
    brim: float  # the brim's radius
    fur: float  # half the brim's height
    # The cloth from the brim to the bobble: how far to the side, up and back of the brim, its radius, and how far it has
    # tipped over (0 is level, 90 is lying down).
    cloth: tuple[tuple[float, float, float, float, float], ...]
    bobble: tuple[float, float, float, float]  # to the side, up, back, radius


ARM = Hat(
    piece="head",
    centre=(0.0, 3.9, 0.2),
    brim=4.8,
    fur=1.1,
    cloth=((0, 1.0, 0.2, 3.9, 0), (0.4, 1.6, 2.2, 3.4, 40), (1.2, 0.6, 5.0, 2.5, 75), (2.4, -0.4, 7.6, 1.4, 95)),
    bobble=(3.2, -0.2, 9.4, 1.9),
)
CORE = Hat(
    piece="torso",
    centre=(0.0, 11.6, -0.2),
    brim=5.2,
    fur=1.2,
    # Its head has a flat top at the model's full height, which the second ring covers.
    cloth=((0, 1.0, 0.2, 4.4, 0), (0, 2.5, 0.1, 3.7, 0), (0.7, 2.4, 3.6, 3.2, 30), (1.6, 1.4, 6.0, 2.3, 75), (2.6, 0.9, 7.8, 1.4, 90)),
    bobble=(3.2, 0.8, 8.4, 1.9),
)
HATS = {"armcom": ARM, "armdecom": ARM, "corcom": CORE, "cordecom": CORE}


def tone(shape: Shape, corners: tuple[int, ...], colours: tuple[int, ...]) -> int:
    n = normal([shape.points[i] for i in corners])
    lit = sum(a * b for a, b in zip(n, LIGHT))
    return colours[max(0, min(len(colours) - 1, round((lit + 0.35) / 1.3 * (len(colours) - 1))))]


def ring(centre: Point, radius: float, tilt: float = 0.0) -> list[Point]:
    x, y, z = centre
    down, back = math.sin(math.radians(tilt)), math.cos(math.radians(tilt))
    out = []
    for i in range(SIDES):
        a = 2 * math.pi * (i + 0.5) / SIDES
        side, along = math.sin(a) * radius, math.cos(a) * radius
        out.append((x + side, y - along * down, z + along * back))
    return out


def tube(rings: list[tuple[Point, list[Point]]], colours: tuple[int, ...], ceiling: float, cap: bool = False) -> Shape:
    """Skin over rings of points, each given with its middle; the last is closed when cap is set."""
    shape = Shape([(x, min(y, ceiling), z) for _, points in rings for x, y, z in points])
    faces = []
    for r in range(len(rings) - 1):
        inside = tuple((a + b) / 2 for a, b in zip(rings[r][0], rings[r + 1][0]))
        for i in range(SIDES):
            j = (i + 1) % SIDES
            faces.append(outward(shape, (r * SIDES + i, r * SIDES + j, (r + 1) * SIDES + j, (r + 1) * SIDES + i), inside))
    if cap:
        last = len(rings) - 1
        faces.append(outward(shape, tuple(last * SIDES + i for i in range(SIDES)), rings[last - 1][0]))
    shape.faces = [(f, tone(shape, f, colours)) for f in faces]
    return shape


def ball(centre: Point, radius: float, colours: tuple[int, ...], ceiling: float) -> Shape:
    x, y, z = centre
    y = min(y, ceiling - radius)
    rings = []
    for up, wide in ((-0.7, 0.7), (0.0, 1.0), (0.7, 0.7), (1.0, 0.3)):
        middle = (x, y + up * radius, z)
        rings.append((middle, ring(middle, radius * wide)))
    # Every face looks away from the ball's own middle.
    return tube([(centre, points) for _, points in rings], colours, ceiling, cap=True)


def make(hat: Hat, ceiling: float) -> Shape:
    x, y, z = hat.centre
    shape = Shape()
    cloth = []
    for side, up, back, radius, tilt in hat.cloth:
        middle = (x + side, y + up, z + back)
        cloth.append((middle, ring(middle, radius, tilt)))
    shape.add(tube(cloth, REDS, ceiling))
    if hat.cloth[1][4] == 0:
        lid = Shape([(px, min(py, ceiling), pz) for px, py, pz in cloth[1][1]])
        corners = outward(lid, tuple(range(SIDES)), hat.centre)
        lid.faces.append((corners, tone(lid, corners, REDS)))
        shape.add(lid)
    fur = []
    for up, wide in ((-1.0, 0.94), (0.0, 1.0), (0.8, 0.92), (1.0, 0.72)):
        middle = (x, y + up * hat.fur, z)
        fur.append((hat.centre, ring(middle, hat.brim * wide)))
    shape.add(tube(fur, WHITES, ceiling))
    side, up, back, radius = hat.bobble
    shape.add(ball((x + side, y + up, z + back), radius, WHITES, ceiling))
    return shape


def build(ctx: Context) -> list[Part]:
    parts = []
    for name, hat in HATS.items():
        path = f"objects3d/{name}.3do"
        model = Model(ctx.read(path))
        top = model.top()
        piece = model.piece(hat.piece)
        piece.added = make(hat, model.headroom(piece))
        if model.top() > top:
            raise ValueError(f"the hat makes {name} taller")
        # Every Commander's SweetSpot is its torso.
        if hat.piece == "torso" and moves_centre(piece) > 0:
            raise ValueError(f"the hat moves the point others aim at on {name}")
        parts.append(data(path, model.write()))
    return parts
