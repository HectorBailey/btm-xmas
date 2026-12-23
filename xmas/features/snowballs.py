"""Machine guns, flak guns and cannons throw snowballs.

The game draws every such shot (rendertype 4) as one of four entries of anims/fx.gaf, picked by its weapon's colour
(btm's specs/presentation-battle.md, 4.D.5), and nothing else uses them. Their frames are repainted, in their own number:
the shot plays them round and round, so the ball rolls. Lasers, lightning and flames are drawn in other ways.
"""

from __future__ import annotations

import math

from ..context import Context, Part, data
from ..gaf import Frame, Gaf

FILE = "anims/fx.gaf"
# How wide each ball is, in pixels. The Peewee and the Flash shoot plasmamd, the other machine guns and the flak plasmasm,
# most cannons cannonshell and the biggest ultrashell.
BALLS = {"plasmasm": 6, "plasmamd": 7, "cannonshell": 9, "ultrashell": 13}
# From the light to the shade. The rim is dark enough to show on settled snow.
SHADES = ((255, 255, 255), (226, 236, 250), (180, 200, 232), (120, 146, 196))
RIM = (66, 88, 140)


def nearest(palette: bytes, colour: tuple[int, int, int], key: int) -> int:
    return min((i for i in range(256) if i != key), key=lambda i: sum((palette[4 * i + c] - colour[c]) ** 2 for c in range(3)))


def ball(wide: int, turn: float, key: int, palette: bytes) -> Frame:
    shades = [nearest(palette, c, key) for c in SHADES]
    rim = nearest(palette, RIM, key)
    r = wide / 2
    # Two dents, which go round as the ball rolls.
    dents = [(math.cos(turn + a) * r * 0.45, math.sin(turn + a) * r * 0.45) for a in (0.0, 2.4)]
    pixels: list[list[int | None]] = []
    for j in range(wide):
        row: list[int | None] = []
        for i in range(wide):
            x, y = i + 0.5 - r, j + 0.5 - r
            d = math.hypot(x, y)
            if d > r + 0.1:
                row.append(None)
                continue
            # The light comes from the top left.
            low = (x + y) / (2 * r)
            shade = 0 if low < 0.12 else 1 if low < 0.36 else 2
            if wide > 6 and any(math.hypot(x - a, y - b) < r * 0.2 for a, b in dents):
                shade += 1
            row.append(rim if d > r - 1 and low > 0.05 else shades[max(shade, 2) if d > r - 1 else shade])
        pixels.append(row)
    return Frame(wide // 2, wide // 2, key, pixels)


def build(ctx: Context) -> list[Part]:
    palette = ctx.read("palettes/palette.pal")
    gaf = Gaf(ctx.read(FILE))
    for entry, wide in BALLS.items():
        count = gaf.count(entry)
        for i in range(count):
            wanted = ball(wide, 2 * math.pi * i / count, gaf.frame(entry, i).key, palette)
            gaf.replace(entry, i, wanted)
            if gaf.frame(entry, i) != wanted:
                raise ValueError(f"{FILE}: {entry} does not read back")
    return [data(FILE, bytes(gaf.data))]
