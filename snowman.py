"""Builds the Snowman, a robot guard tower for Arm and Core, as a mod of its own.

    uv run snowman.py --game ~/.rwe/Data

It prints the mod's digest, which btm-playtest takes as --mod-set. A new unit changes the match, so unlike the Christmas mod
every player must have this one. He is made here from the player's own game files: the light laser tower's script moves him, so
his pieces have that tower's names, and his gun fires the Peewee's bullets.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import struct
import sys
from pathlib import Path

import numpy as np

from build import default_store, digest, put
from xmas.context import Context, Part, data
from xmas.features.presents import gaf
from xmas.model import Point, Shape, box, full_box, outward

NAME, VERSION = "Snowman", "0.1"
SIDES = {"arm": ("ARM", "ARMSNOW"), "core": ("CORE", "CORSNOW")}
# Weapon numbers and unit numbers that nothing in the game or its unit packs uses.
WEAPON, WEAPON_ID = "SNOWMAN_EMG", 216
NUMBERS = {"ARMSNOW": 1225, "CORSNOW": 1226}
# Half a light laser tower's damage at about half its price, with less range, and tougher for what he costs.
STATS = {"BuildCostMetal": 130, "BuildCostEnergy": 1300, "BuildTime": 2400, "MaxDamage": 520, "SightDistance": 330}
RANGE = 250
# Free places on the build pages: the menu number is the page and one more, the button counts from 0.
BUILDERS = {"COM": (5, 2), "CK": (5, 3), "CV": (5, 3), "CA": (5, 3)}

# places in the game's palette; the other colours are looked up in it
WHITE, STEEL_GREY, FLASH = 80, 87, 255


def nearest(palette: np.ndarray, colour: tuple[int, int, int]) -> int:
    return int(((palette.astype(int) - np.array(colour)) ** 2).sum(axis=1)[1:].argmin()) + 1


# ---- the shape. He faces -z, as every unit does, and y is up.


def ball(centre: Point, radius: float, paint: int, rings: int = 5, sides: int = 10, flat: float = 1.0) -> Shape:
    cx, cy, cz = centre
    shape = Shape()
    for r in range(rings + 1):
        a = math.pi * r / rings - math.pi / 2
        for s in range(sides):
            b = 2 * math.pi * (s + 0.5) / sides
            shape.points.append((cx + radius * math.cos(a) * math.sin(b), cy + radius * flat * math.sin(a), cz + radius * math.cos(a) * math.cos(b)))
    for r in range(rings):
        for s in range(sides):
            t = (s + 1) % sides
            q = (r * sides + s, r * sides + t, (r + 1) * sides + t, (r + 1) * sides + s)
            q = q[1:] if r == 0 else q[:3] if r == rings - 1 else q
            shape.faces.append((outward(shape, q, centre), paint))
    return shape


def tube(a: Point, b: Point, ra: float, rb: float, paint: int | str, sides: int = 8, cap: bool = True) -> Shape:
    """A round stick or cone from a to b."""
    axis = np.array(b) - np.array(a)
    axis = axis / np.linalg.norm(axis)
    side = np.cross(axis, (0.0, 1.0, 0.0) if abs(axis[1]) < 0.9 else (1.0, 0.0, 0.0))
    side /= np.linalg.norm(side)
    up = np.cross(axis, side)
    shape = Shape()
    for end, r in ((a, ra), (b, rb)):
        for s in range(sides):
            t = 2 * math.pi * (s + 0.5) / sides
            shape.points.append(tuple(float(v) for v in np.array(end) + r * (math.cos(t) * side + math.sin(t) * up)))
    middle = tuple((p + q) / 2 for p, q in zip(a, b))
    # the ends of a textured one are plain steel: a texture only fits four corners
    ends = paint if not isinstance(paint, str) else STEEL_GREY
    for s in range(sides):
        t = (s + 1) % sides
        shape.faces.append((outward(shape, (s, t, sides + t, sides + s), middle), paint))
    if cap and paint != "32xlogos":
        for first in (0, sides):
            shape.faces.append((outward(shape, tuple(range(first, first + sides)), middle), ends))
    return shape


Piece = tuple[str, Point, Shape, list]


STEEL = ("metal3a", "metal3b", "metal3c", "metal3d")


def collar(y: float, low: float, high: float, tall: float, paint: int | str, sides: int = 12) -> Shape:
    return tube((0, y - tall / 2, 0), (0, y + tall / 2, 0), low, high, paint, sides=sides)


def standing(c: dict[str, int]) -> list:
    """The pieces of the light laser tower: what stands, what turns, what tips up and down, what kicks back, and the flash."""
    base = Shape([(16.0, 0.0, 16.0), (-16.0, 0.0, 16.0), (-16.0, 0.0, -16.0), (16.0, 0.0, -16.0)])
    base.faces.append(((0, 1, 2, 3), "selection"))
    # a steel foot with bolts, half buried in snow
    base.add(ball((0, 0.6, 0), 15.8, WHITE, rings=4, sides=12, flat=0.16))
    base.add(tube((0, 0.5, 0), (0, 4.2, 0), 13.6, 12.2, STEEL[1], sides=12))
    for k in range(8):
        a = math.pi * (k + 0.5) / 4
        base.add(full_box((12.9 * math.sin(a), 3.0, 12.9 * math.cos(a)), (0.9, 0.9, 0.9), c["light"]))
    base.add(ball((0, 12.0, 0), 12.6, WHITE, rings=6, sides=12, flat=0.86))
    # the seam round his belly, and a hatch with a warning light
    base.add(collar(12.0, 13.0, 13.0, 1.9, STEEL[2]))
    base.add(full_box((0, 12.0, -13.0), (3.4, 3.6, 0.8), STEEL[0]))
    base.add(full_box((0, 12.0, -13.9), (1.4, 1.4, 0.5), c["glow"]))
    # the ring he turns on
    base.add(collar(21.6, 8.6, 7.4, 2.4, STEEL[3]))

    body = ball((0, 6.6, 0), 9.4, WHITE, rings=6, sides=12, flat=0.84)
    for y in (3.6, 8.4):
        body.add(full_box((0, y, -8.9), (1.5, 1.2, 0.8), c["coal"]))
        body.add(full_box((0, y, -9.7), (0.8, 0.6, 0.4), c["glow"]))
    for side in (-1, 1):
        # shoulder, upper arm, elbow, forearm and a claw
        body.add(ball((side * 9.6, 9.0, 0), 2.8, c["dark"], rings=4, sides=8))
        body.add(tube((side * 10.5, 9.0, 0), (side * 15.4, 5.6, -2.0), 1.3, 1.3, STEEL[2], sides=6))
        body.add(ball((side * 15.6, 5.4, -2.0), 1.9, c["dark"], rings=4, sides=6))
        body.add(tube((side * 15.6, 5.6, -2.4), (side * 14.8, 9.6, -8.6), 1.5, 1.1, STEEL[0], sides=6))
        for tip in (-1.5, 1.5):
            body.add(tube((side * 14.8, 9.6, -8.6), (side * 14.8 + tip, 11.4, -11.6), 0.7, 0.35, c["light"], sides=4))
        # an exhaust on his back
        body.add(tube((side * 3.6, 6.0, 8.2), (side * 3.6, 15.4, 9.6), 1.3, 1.3, STEEL[1], sides=6))
        body.add(tube((side * 3.6, 15.4, 9.6), (side * 3.6, 16.2, 9.8), 1.0, 1.0, c["coal"], sides=6))
    # the scarf has the player's colours: the picture that units carry their logo's colours on
    body.add(tube((0, 13.2, 0), (0, 16.0, 0), 7.2, 6.4, "32xlogos", sides=10))
    body.add(box((4.4, 9.4, -8.4), (1.7, 4.4, 0.7), "32xlogos"))

    head = ball((0, 0, 0), 7.2, WHITE, rings=6, sides=12)
    # a visor across his eyes with a bright slot in it, and a grille for a mouth
    head.add(full_box((0, 2.4, -5.6), (5.0, 1.9, 1.7), c["coal"]))
    for side in (-1, 1):
        head.add(full_box((side * 2.4, 2.4, -7.4), (1.5, 0.95, 0.3), c["glow"]))
        head.add(tube((side * 6.4, 0.6, 0), (side * 8.6, 0.6, 0), 2.6, 2.1, STEEL[3], sides=8))
        head.add(full_box((side * 8.8, 0.6, 0), (0.4, 0.9, 0.9), c["light"]))
    head.add(full_box((0, -3.6, -5.9), (3.0, 1.2, 0.8), STEEL[0]))
    for x in (-1.8, 0.0, 1.8):
        head.add(full_box((x, -3.6, -6.7), (0.45, 0.9, 0.3), c["coal"]))
    # a riveted top hat with an aerial
    head.add(tube((0, 5.3, 0.4), (0, 6.4, 0.4), 8.4, 8.4, c["hat"], sides=10))
    head.add(tube((0, 6.4, 0.4), (0, 8.4, 0.4), 5.6, 5.5, "32xlogos", sides=10))
    head.add(tube((0, 8.4, 0.4), (0, 13.6, 0.4), 5.4, 5.8, c["hat"], sides=10))
    head.add(tube((0, 13.6, 0.4), (0, 14.5, 0.4), 6.2, 6.2, STEEL[2], sides=10))
    head.add(tube((3.6, 14.2, 2.6), (4.6, 21.0, 3.2), 0.35, 0.25, c["light"], sides=4))
    head.add(ball((4.6, 21.6, 3.2), 1.0, c["glow"], rings=4, sides=6))

    # the carrot is his gun: a steel sleeve, a banded carrot, and a hole at the end
    nose = tube((0, 0, 2.0), (0, 0, -1.4), 2.3, 2.1, STEEL[1], sides=8)
    nose.add(tube((0, 0, -1.4), (0, 0, -8.6), 1.75, 1.05, c["carrot"], sides=8))
    nose.add(tube((0, 0, -4.4), (0, 0, -5.2), 1.7, 1.6, c["dark"], sides=8))
    nose.add(tube((0, 0, -8.6), (0, 0, -9.6), 1.3, 1.3, c["dark"], sides=8))
    flash = Shape()
    for half in ((2.2, 0.4, 0.4), (0.4, 2.2, 0.4), (0.4, 0.4, 3.0)):
        flash.add(full_box((0, 0, -1.5), half, FLASH))
    return [("base", (0, 0, 0), base), ("turret", (0, 20.4, 0), body), ("sleeve", (0, 21.0, 0), head), ("barrel", (0, 0.0, -6.8), nose), ("flare", (0, 0, -9.6), flash)]


def melted(c: dict[str, int]) -> list:
    """What is left of him: slush, his foot and his hat, his nose and an arm."""
    heap = ball((0, 0.8, 0), 15.0, WHITE, rings=4, sides=12, flat=0.18)
    heap.add(tube((0, 0.5, 0), (0, 3.6, 0), 12.6, 11.6, STEEL[1], sides=12))
    heap.add(ball((-3, 3.4, 2), 8.0, WHITE, rings=4, sides=10, flat=0.6))
    heap.add(tube((5, 5.4, -4), (5.3, 6.4, -4.2), 7.0, 7.0, c["hat"], sides=10))
    heap.add(tube((5.3, 6.4, -4.2), (6.6, 11.6, -5.2), 4.8, 5.0, c["hat"], sides=10))
    heap.add(tube((-6, 5.0, -7), (-12.5, 4.2, -10.5), 1.8, 0.9, c["carrot"], sides=6))
    heap.add(tube((-6, 5.6, 8), (5, 6.4, 11), 1.3, 1.3, STEEL[2], sides=6))
    heap.add(tube((5, 6.4, 11), (9, 9.4, 8), 1.4, 1.0, STEEL[0], sides=6))
    return [("base", (0, 0, 0), heap)]


def write(pieces: list) -> bytes:
    """A 3DO file whose pieces each hang from the one before (files/src/three_do.rs of btm)."""
    out = bytearray(52 * len(pieces))

    def append(blob: bytes) -> int:
        out.extend(bytes(-len(out) % 4))
        at = len(out)
        out.extend(blob)
        return at

    texts: dict[str, int] = {}

    def text(t: str) -> int:
        if t not in texts:
            texts[t] = append(t.encode() + b"\0")
        return texts[t]

    for i, (name, offset, shape) in enumerate(pieces):
        prims, selection = bytearray(), -1
        for k, (face, paint) in enumerate(shape.faces):
            corners = append(struct.pack(f"<{len(face)}H", *face))
            if paint == "selection":
                selection = k
                prims += struct.pack("<8i", 0, len(face), 0, corners, 0, 0, 0, 0)
            elif isinstance(paint, str):
                prims += struct.pack("<8i", 0, len(face), 0, corners, text(paint), 0, 0, 0)
            else:
                prims += struct.pack("<8i", paint, len(face), 0, corners, 0, 0, 0, 1)
        points = append(b"".join(struct.pack("<3i", *(round(v * 65536) for v in p)) for p in shape.points))
        faces = append(bytes(prims))
        child = 52 * (i + 1) if i + 1 < len(pieces) else 0
        struct.pack_into("<13i", out, 52 * i, 1, len(shape.points), len(shape.faces), selection, *(round(v * 65536) for v in offset), text(name), 0, points, faces, 0, child)
    return bytes(out)


# ---- his picture on the build button


def portrait(pieces: list, palette: np.ndarray, size: int = 64, band: tuple[int, int, int] = (40, 70, 200)) -> np.ndarray:
    """Him from the front and a little above, against a night sky with snow: size by size palette indices."""
    big = size * 4
    rgb = np.zeros((big, big, 3))
    rgb[:] = np.linspace(0, 1, big)[:, None, None] * np.array((36, 52, 96)) + np.array((14, 20, 48))
    rng = np.random.default_rng(25)
    for _ in range(46):
        x, y = rng.integers(0, big - 5, 2)
        rgb[y : y + 4, x : x + 4] = (190, 205, 235)
    rgb[int(big * 0.86) :] = (215, 226, 244)
    depth = np.full((big, big), -1e9)
    turn, tip = math.radians(28), math.radians(14)
    light = np.array((-0.5, 0.65, 0.57))
    origin = np.zeros(3)
    scale = big / 72
    for name, offset, shape in pieces:
        origin = origin + np.array(offset)
        if name == "flare":
            continue
        p = np.array(shape.points) + origin
        # towards the viewer is -z
        x = p[:, 0] * math.cos(turn) - p[:, 2] * math.sin(turn)
        z = -(p[:, 0] * math.sin(turn) + p[:, 2] * math.cos(turn))
        y = p[:, 1]
        seen = np.stack([-x, y * math.cos(tip) - z * math.sin(tip), y * math.sin(tip) + z * math.cos(tip)], axis=1)
        for face, paint in shape.faces:
            if paint == "selection":
                continue
            q = seen[list(face)]
            n = np.cross(q[1] - q[0], q[2] - q[0])
            if np.linalg.norm(n) < 1e-9:
                continue
            n /= np.linalg.norm(n)
            n = n if n[2] > 0 else -n
            colour = np.array(band if paint == "32xlogos" else (128, 134, 144) if isinstance(paint, str) else palette[paint], float) * (0.45 + 0.6 * max(0.0, float(n @ light)))
            sx, sy = big / 2 + q[:, 0] * scale, big * 0.92 - q[:, 1] * scale
            for k in range(1, len(q) - 1):
                ax, ay, bx, by, cx, cy = sx[0], sy[0], sx[k], sy[k], sx[k + 1], sy[k + 1]
                area = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
                if abs(area) < 1e-6:
                    continue
                x0, x1 = max(0, int(min(ax, bx, cx))), min(big, int(max(ax, bx, cx)) + 2)
                y0, y1 = max(0, int(min(ay, by, cy))), min(big, int(max(ay, by, cy)) + 2)
                if x0 >= x1 or y0 >= y1:
                    continue
                gy, gx = np.mgrid[y0:y1, x0:x1] + 0.5
                u = ((gx - ax) * (cy - ay) - (cx - ax) * (gy - ay)) / area
                v = ((bx - ax) * (gy - ay) - (gx - ax) * (by - ay)) / area
                d = q[0, 2] + u * (q[k, 2] - q[0, 2]) + v * (q[k + 1, 2] - q[0, 2])
                hit = (u >= 0) & (v >= 0) & (u + v <= 1) & (d > depth[y0:y1, x0:x1])
                depth[y0:y1, x0:x1][hit] = d[hit]
                rgb[y0:y1, x0:x1][hit] = colour
    small = rgb.reshape(size, 4, size, 4, 3).mean(axis=(1, 3))
    far = ((small[:, :, None, :] - palette[None, None].astype(float)) ** 2).sum(axis=3)
    far[:, :, 9] = 1e9  # the see-through colour of the button pictures
    return far.argmin(axis=2).astype(np.uint8)


def pcx(pixels: np.ndarray, palette: np.ndarray) -> bytes:
    high, wide = pixels.shape
    head = struct.pack("<4B4H2H48x2B2H58x", 10, 5, 1, 8, 0, 0, wide - 1, high - 1, 72, 72, 0, 1, wide, 1)
    body = bytearray()
    for row in pixels.tolist():
        i = 0
        while i < wide:
            n = 1
            while i + n < wide and n < 63 and row[i + n] == row[i]:
                n += 1
            if n > 1 or row[i] >= 0xC0:
                body.append(0xC0 | n)
            body.append(row[i])
            i += n
    return head + bytes(body) + b"\x0c" + palette.astype(np.uint8).tobytes()


# ---- the files


def with_keys(text: str, changes: dict[str, object]) -> str:
    """An FBI file's text with the values of some keys changed, or the keys added."""
    for key, value in changes.items():
        text, n = re.subn(rf"(?im)^(\s*){key}\s*=[^;]*;", lambda m, k=key, v=value: f"{m[1]}{k}={v};", text)
        if not n:
            text = re.sub(r"\{", "{\n\t" + f"{key}={value};", text, count=1)
    return text


def build(ctx: Context) -> list[Part]:
    palette = np.frombuffer(ctx.read("palettes/palette.pal")[:1024], np.uint8).reshape(256, 4)[:, :3]
    c = {"coal": nearest(palette, (24, 24, 30)), "hat": nearest(palette, (30, 30, 38)), "carrot": nearest(palette, (255, 120, 20)), "dark": nearest(palette, (70, 74, 84)), "light": nearest(palette, (168, 172, 180)), "glow": nearest(palette, (80, 240, 255))}
    him = standing(c)
    bands = {"arm": (40, 70, 200), "core": (200, 40, 30)}
    # the button on the page, and the larger picture of the unit
    button, large = ({side: portrait(him, palette, size, band) for side, band in bands.items()} for size in (64, 96))
    emg = re.search(r"(?is)\[EMG\]\s*\{.*?\[DAMAGE\]\s*\{.*?\}\s*\}", ctx.read("weapons/weapons.tdf").decode("latin-1"))[0]
    emg = emg.replace("[EMG]", f"[{WEAPON}]", 1)
    emg = with_keys(emg, {"ID": WEAPON_ID, "name": "Snowballs", "range": RANGE})
    corpse = f"""[snowman_dead]
	{{
	world=All Worlds;
	description=Melted Snowman;
	category=corpses;
	object=snowman_dead;
	footprintx=2;
	footprintz=2;
	height=10;
	blocking=0;
	hitdensity=100;
	metal={round(STATS["BuildCostMetal"] * 0.8)};
	damage=300;
	reclaimable=1;
	featurereclamate=smudge01;
	seqnamereclamate=tree1reclamate;
	}}
"""
    parts = [
        data("weapons/snowman_weapon.tdf", emg.encode("latin-1")),
        data("features/corpses/snowman_corpses.tdf", corpse.encode()),
        data("objects3d/snowman_dead.3do", write(melted(c))),
    ]
    script = ctx.read("scripts/armllt.cob")
    # Its copyright line stays as it is: the game takes no unit file without that very text.
    tower = ctx.read("units/armllt.fbi").decode("latin-1")
    menu, entry = [], 0
    for side, (prefix, name) in SIDES.items():
        low = name.lower()
        if ctx.exists(f"units/{low}.fbi"):
            raise SystemExit(f"the game already has a unit called {name}")
        fbi = with_keys(tower, {
            "UnitName": name, "Side": prefix, "Objectname": name, "Designation": "SNOW-1", "Name": "Snowman", "Description": "Snowball Tower", **STATS,
            "Category": f"{prefix} defensive weapon level1 NOTAIR NOTSUB ", "Corpse": "snowman_dead", "UnitNumber": NUMBERS[name], "Weapon1": WEAPON,
            "GermanName": "Schneemann", "GermanDescription": "Schneeballturm", "FrenchName": "Bonhomme de neige", "Frenchdescription": "Tour a boules de neige",
            "SpanishName": "Muneco de nieve", "SpanishDescription": "Torre de bolas de nieve", "ItalianName": "Pupazzo di neve", "ItalianDescription": "Torre di palle di neve",
        })
        parts += [
            data(f"units/{low}.fbi", fbi.encode("latin-1")),
            data(f"scripts/{low}.cob", script),
            data(f"objects3d/{low}.3do", write(him)),
            data(f"unitpics/{low}.pcx", pcx(large[side], palette)),
            data(f"anims/{low}_gadget.gaf", gaf([(low, [(64, 64, button[side].tobytes())] * 3)])),
        ]
        for builder, (page, place) in BUILDERS.items():
            entry += 1
            menu.append(f"[MENUENTRY{entry}]\n\t{{\n\tUNITMENU={prefix[:3]}{builder};\n\tMENU={page};\n\tBUTTON={place};\n\tUNITNAME={name};\n\t}}\n")
    parts.append(data("download/snowman.tdf", "\n".join(menu).encode()))
    return parts


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game", type=Path, default=Path(os.environ.get("TA_DIR", Path.home() / ".ta")), help="the game directory")
    ap.add_argument("--store", type=Path, default=default_store(), help="the mod store to write to")
    args = ap.parse_args()
    parts = build(Context(game_dir=args.game.expanduser(), cache_dir=Path(__file__).parent / ".cache"))
    store = args.store.expanduser()
    entries = [{"kind": "data", "digest": digest(p.data), "path": p.path} for p in parts]
    for p in parts:
        put(store, p.data)
    doc = {"format": 1, "name": NAME, "version": VERSION, "parts": entries}
    print(f"snowman: {len(parts)} files", file=sys.stderr)
    print(put(store, (json.dumps(doc, indent=1) + "\n").encode()))


if __name__ == "__main__":
    main()
