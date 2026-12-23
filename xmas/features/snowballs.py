"""Machine guns, flak guns and cannons throw snowballs.

The game draws every such shot (rendertype 4) as one of four entries of anims/fx.gaf, picked by its weapon's colour
(btm's specs/presentation-battle.md, 4.D.5), and nothing else uses them. Their frames are repainted, in their own number:
the shot plays them round and round, so the ball rolls. Lasers, lightning and flames are drawn in other ways.

They burst into a puff of snow: the explosions they end in, in the same file, are repainted too. A client mod cannot give a
weapon another explosion, and these are shared: lasers and the D-Gun hit with a machine gun's, and missiles and bombs with
most cannons'. The heaviest guns' (Explode2) is also that of dying units and buildings, so it keeps its fire.

And they sound like it (xmas/snowsounds.py): the weapons' firing sounds are theirs alone, and the sounds of their hits, some of which
missiles, bombs and a few lasers share, are splats, with a dull boom left under those that go with bigger things.
"""

from __future__ import annotations

import math

import numpy as np

from .. import audio, snowsounds
from ..context import Context, Part, data
from ..gaf import Frame, Gaf

FILE = "anims/fx.gaf"
# How wide each ball is, in pixels. The Peewee and the Flash shoot plasmamd, the other machine guns and the flak plasmasm,
# most cannons cannonshell and the biggest ultrashell.
BALLS = {"plasmasm": 6, "plasmamd": 7, "cannonshell": 9, "ultrashell": 13}
# From the light to the shade. The rim is dark enough to show on settled snow.
SHADES = ((255, 255, 255), (226, 236, 250), (180, 200, 232), (120, 146, 196))
RIM = (66, 88, 140)
# How wide and how high the puff of each explosion grows, near what the fire was.
PUFFS = {"explode5": (19, 17), "explode4": (31, 25), "explode3": (47, 37), "nuke1": (80, 66)}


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


def puff(size: tuple[int, int], t: float, seed: int, key: int, palette: bytes) -> Frame:
    """The burst at the moment t, 0 to 1: a cloud of lumps that jumps out, breaks up and shrinks away, each lump in its own
    time, behind a spray of flecks that flies further and falls."""
    rng = np.random.default_rng(seed)
    wide, high = size
    shades = [nearest(palette, c, key) for c in (*SHADES, (96, 120, 172))]
    y, x = np.mgrid[0:high, 0:wide] + 0.5
    middle_x, middle_y = wide / 2, high * 0.58
    grown = 1 - (1 - t) ** 3
    cells = np.full((high, wide), -1)
    lumps = []
    for k in range(9 + wide // 5):
        turn, out = 2.4 * k + rng.uniform(-0.4, 0.4), 0.68 * np.sqrt(rng.uniform(0.02, 1))
        # those furthest out are the smallest and go first
        big, gone = rng.uniform(0.15, 0.23) * (1.2 - 0.8 * out), 1.12 - 0.75 * out * rng.uniform(0.6, 1.3)
        r = big * high * (0.55 + 0.6 * grown) * min(1, max(0, (gone - t) / 0.45)) ** 0.6
        cx = middle_x + np.cos(turn) * out * grown * wide / 2
        cy = middle_y + np.sin(turn) * out * grown * high * 0.42 - (0.05 + 0.14 * (1 - out)) * t * high
        lumps.append((cy, cx, r))
    for _ in range(5 + wide // 3):
        turn, speed, life = rng.uniform(0, 2 * np.pi), rng.uniform(0.75, 1.0), rng.uniform(0.35, 0.9)
        i = int(middle_x + np.cos(turn) * speed * min(1, 1.25 * grown) * wide / 2)
        j = int(middle_y + (np.sin(turn) * speed * grown - 0.5 * t + 1.0 * t * t) * high * 0.42)
        if t < life and 0 <= i < wide - 1 and 0 <= j < high - 1:
            cells[j, i] = 0
            if wide > 25 and t < 0.6 * life:
                cells[j, i + 1], cells[j + 1, i], cells[j + 1, i + 1] = 1, 1, 3
    # from the back to the front, so that every lump keeps its own light and shade
    for cy, cx, r in sorted(lumps):
        if r < 0.6:
            continue
        u, v = (x - cx) / r, (y - cy) / r
        low = 0.5 * u + 0.8 * v
        shade = np.digitize(low, (0.0, 0.38, 0.68, 0.9))
        inside = u * u + v * v < 1
        cells[inside] = shade[inside]
    if (cells < 0).all():
        cells[int(middle_y), int(middle_x)] = 1
    return Frame(wide // 2, int(middle_y), key, [[None if c < 0 else shades[c] for c in row] for row in cells])


def build(ctx: Context) -> list[Part]:
    palette = ctx.read("palettes/palette.pal")
    gaf = Gaf(ctx.read(FILE))
    for entry in (*BALLS, *PUFFS):
        count = gaf.count(entry)
        for i in range(count):
            key = gaf.frame(entry, i).key
            if entry in BALLS:
                wanted = ball(BALLS[entry], 2 * math.pi * i / count, key, palette)
            else:
                wanted = puff(PUFFS[entry], (i + 0.6) / count, 1225, key, palette)
            gaf.replace(entry, i, wanted)
            if gaf.frame(entry, i) != wanted:
                raise ValueError(f"{FILE}: {entry} does not read back")
    parts = [data(FILE, bytes(gaf.data))]
    for seed, name in enumerate((*snowsounds.THROWS, *snowsounds.LANDINGS)):
        path = f"sounds/{name}.wav"
        rate, x = audio.read_wav(ctx.read(path))
        parts.append(data(path, audio.write_wav(snowsounds.made(name, audio.resample(x, rate, audio.RATE), seed))))
    return parts
