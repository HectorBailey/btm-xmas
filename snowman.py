"""Builds the Snowman, a robot guard tower for Arm and Core, as a mod of its own.

    uv run snowman.py --game ~/.rwe/Data

It prints the mod's digest, which btm-playtest takes as --mod-set. A new unit changes the match, so unlike the Christmas mod
every player must have this one. He is made here from the player's own game files: the light laser tower's definition with his own
numbers, the Peewee's bullets, and a model and a script of his own, in which he fires from one arm and the other and rocks with it.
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
from xmas.model import Point, Shape, box, full_box, normal, outward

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


# From dark to light. The pieces that move are drawn without shading, so they have their own.
WHITES = (86, 84, 83, 82, 81, 80)
LIGHT = (-0.45, 0.75, -0.48)


def shaded(shape: Shape) -> Shape:
    """White faces in the tone their direction gives them."""
    for i, (face, paint) in enumerate(shape.faces):
        if paint == WHITE:
            lit = sum(a * b for a, b in zip(normal([shape.points[k] for k in face]), LIGHT))
            shape.faces[i] = (face, WHITES[max(0, min(len(WHITES) - 1, round((lit + 0.75) / 1.45 * (len(WHITES) - 1))))])
    return shape


def drum(y: float, low: float, high: float, tall: float, paint: int | str, sides: int = 8) -> Shape:
    return tube((0, y - tall / 2, 0), (0, y + tall / 2, 0), low, high, paint, sides=sides)


# What a script moves: each piece's name, the one it hangs from, and where. He faces -z and his right is +x in the file, as the
# Peewee's is -x: the script only needs the two apart.
def standing(c: dict[str, int]) -> list:
    base = Shape([(16.0, 0.0, 16.0), (-16.0, 0.0, 16.0), (-16.0, 0.0, -16.0), (16.0, 0.0, -16.0)])
    base.faces.append(((0, 1, 2, 3), "selection"))
    base.add(ball((0, 0.5, 0), 15.6, WHITE, rings=4, sides=12, flat=0.12))
    # four stabilisers with pads
    for a in (45, 135, 225, 315):
        x, z = math.sin(math.radians(a)), math.cos(math.radians(a))
        base.add(tube((x * 8, 8.5, z * 8), (x * 15.5, 2.2, z * 15.5), 1.5, 1.2, "metal3c", sides=4))
        base.add(full_box((x * 15.8, 1.4, z * 15.8), (2.6, 1.0, 2.6), c["dark"]))
    base.add(drum(2.8, 11.6, 10.8, 3.6, "metal3b"))
    base.add(ball((0, 11.0, 0), 11.6, WHITE, rings=5, sides=8, flat=0.86))
    # plating: a belt, four ribs, and a hatch with a light
    base.add(drum(11.0, 12.0, 12.0, 2.4, "metal3c"))
    for a in (45, 135, 225, 315):
        x, z = math.sin(math.radians(a)), math.cos(math.radians(a))
        base.add(tube((x * 11.3, 4.5, z * 11.3), (x * 11.3, 17.0, z * 11.3), 1.0, 1.0, c["dark"], sides=4))
    base.add(full_box((0, 10.6, -11.4), (3.6, 3.8, 1.0), "metal3a"))
    base.add(full_box((0, 11.6, -12.5), (2.0, 1.0, 0.4), c["glow"]))

    # the ring he turns on
    turret = drum(0.4, 7.8, 6.8, 2.6, "metal3d")

    # his chest, which rocks: armour in front, vents, exhausts, and the scarf in the player's colours
    torso = ball((0, 6.6, 0), 9.0, WHITE, rings=5, sides=8, flat=0.86)
    torso.add(full_box((0, 6.8, -6.9), (4.6, 4.0, 2.2), "metal3a"))
    torso.add(full_box((0, 8.6, -9.3), (1.6, 1.0, 0.5), c["glow"]))
    for y in (4.2, 5.6):
        torso.add(full_box((0, y, -9.2), (3.0, 0.4, 0.4), c["coal"]))
    torso.add(tube((-11.6, 8.6, 0), (11.6, 8.6, 0), 2.0, 2.0, c["dark"], sides=6))
    for side in (-1, 1):
        torso.add(tube((side * 3.4, 5.0, 7.0), (side * 3.4, 16.4, 9.0), 1.5, 1.5, "metal3b", sides=6))
        torso.add(tube((side * 3.4, 16.4, 9.0), (side * 3.4, 17.2, 9.2), 1.1, 1.1, c["coal"], sides=6))
    torso.add(tube((0, 13.0, 0), (0, 15.8, 0), 7.0, 6.2, "32xlogos", sides=8))
    torso.add(box((3.6, 10.6, -9.4), (1.6, 3.2, 0.5), "32xlogos"))

    head = ball((0, 5.6, 0), 6.8, WHITE, rings=5, sides=8)
    # one visor right across, ear pods, a jaw, and the carrot
    head.add(full_box((0, 7.4, -4.6), (5.8, 1.9, 2.4), c["coal"]))
    head.add(full_box((0, 7.4, -7.1), (4.8, 0.9, 0.3), c["glow"]))
    for side in (-1, 1):
        head.add(tube((side * 5.6, 6.0, 0), (side * 8.2, 6.0, 0), 2.7, 2.1, "metal3d", sides=6))
    head.add(full_box((0, 2.0, -4.8), (3.6, 1.5, 2.2), "metal3a"))
    for x in (-2.2, -0.75, 0.75, 2.2):
        head.add(full_box((x, 2.0, -7.1), (0.45, 1.0, 0.3), c["coal"]))
    head.add(tube((0, 4.7, -6.2), (0, 4.4, -11.4), 1.4, 0.35, c["carrot"], sides=6))
    head.add(tube((0, 10.8, 1.2), (0, 11.7, 1.2), 6.0, 6.0, c["hat"], sides=8))
    head.add(tube((0, 11.7, 1.2), (0, 13.4, 1.2), 4.1, 4.0, "32xlogos", sides=8))
    head.add(tube((0, 13.4, 1.2), (0, 17.2, 1.2), 3.9, 4.3, c["hat"], sides=8))
    head.add(tube((0, 17.2, 1.2), (0, 18.0, 1.2), 4.6, 4.6, "metal3a", sides=8))

    # the radar on his hat, which goes round
    dish = tube((0, 0, 0), (0, 2.6, 0), 0.8, 0.8, "metal3c", sides=4)
    dish.add(full_box((0, 3.6, 0), (4.4, 1.2, 0.6), "metal3a"))
    dish.add(full_box((0, 3.6, -1.0), (3.6, 0.6, 0.4), c["glow"]))

    pieces = [("base", -1, (0, 0, 0), base), ("turret", 0, (0, 19.4, 0), turret), ("torso", 1, (0, 1.2, 0), torso), ("head", 2, (0, 14.6, 0), head), ("dish", 3, (0, 18.0, 1.2), dish)]
    for name, side in (("r", -1), ("l", 1)):
        # a shoulder plate, the arm, and a gun as thick as a leg, with its magazine
        arm = full_box((side * 2.2, 0.9, 0), (2.9, 3.4, 3.4), "metal3a")
        arm.add(full_box((side * 2.2, 4.6, 0), (3.3, 0.7, 3.8), "32xlogos"))
        arm.add(tube((side * 2.4, -1.4, 0), (side * 2.4, -4.0, -3.6), 1.8, 1.8, c["dark"], sides=6))
        arm.add(full_box((side * 2.4, -3.8, -6.6), (2.6, 2.5, 4.6), WHITE))
        arm.add(full_box((side * 2.4, -3.8, -2.6), (2.9, 2.8, 1.0), "metal3c"))
        arm.add(tube((side * 4.6, -3.8, -6.2), (side * 7.0, -3.8, -6.2), 2.5, 2.5, "metal3b", sides=6))
        gun = tube((0, 0, 3.0), (0, 0, -5.4), 1.7, 1.7, "metal3d", sides=6)
        gun.add(tube((0, 0, -1.6), (0, 0, -2.8), 2.2, 2.2, c["carrot"], sides=6))
        gun.add(tube((0, 0, -5.4), (0, 0, -6.8), 2.1, 2.1, c["coal"], sides=6))
        flash = Shape()
        for half in ((2.6, 0.5, 0.4), (0.5, 2.6, 0.4), (0.5, 0.5, 3.4)):
            flash.add(full_box((0, 0, -1.8), half, FLASH))
        at = len(pieces)
        pieces += [(name + "arm", 2, (side * 11.0, 8.6, -0.5), arm), (name + "gun", at, (side * 2.4, -3.8, -11.4), gun), (name + "fire", at + 1, (0, 0, -6.8), flash)]
    return [(name, parent, offset, shape if name == "base" else shaded(shape)) for name, parent, offset, shape in pieces]


def melted(c: dict[str, int]) -> list:
    """What is left of him: slush, his foot and his hat, his nose and an arm."""
    heap = ball((0, 0.8, 0), 15.0, WHITE, rings=4, sides=12, flat=0.18)
    heap.add(tube((0, 0.5, 0), (0, 3.6, 0), 11.6, 10.8, "metal3b", sides=8))
    heap.add(ball((-3, 3.4, 2), 8.0, WHITE, rings=4, sides=8, flat=0.6))
    heap.add(tube((5, 5.4, -4), (5.3, 6.4, -4.2), 7.0, 7.0, c["hat"], sides=8))
    heap.add(tube((5.3, 6.4, -4.2), (6.6, 11.0, -5.2), 4.8, 5.0, c["hat"], sides=8))
    heap.add(tube((-6, 5.0, -7), (-11.5, 4.2, -10.0), 1.4, 0.4, c["carrot"], sides=6))
    heap.add(full_box((-1, 6.8, 9), (4.6, 2.2, 2.4), "metal3a"))
    heap.add(tube((3, 7.0, 9), (11, 6.0, 10), 1.6, 1.6, "metal3d", sides=6))
    return [("base", -1, (0, 0, 0), heap)]


def write(pieces: list) -> bytes:
    """A 3DO file (files/src/three_do.rs of btm) of pieces given as name, parent's index or -1, offset and shape."""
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

    parents = [p[1] for p in pieces]
    for i, (name, parent, offset, shape) in enumerate(pieces):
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
        child = next((52 * k for k in range(i + 1, len(pieces)) if parents[k] == i), 0)
        sibling = next((52 * k for k in range(i + 1, len(pieces)) if parents[k] == parent and parent >= 0), 0)
        struct.pack_into("<13i", out, 52 * i, 1, len(shape.points), len(shape.faces), selection, *(round(v * 65536) for v in offset), text(name), 0, points, faces, sibling, child)
    return bytes(out)


# ---- how he moves: a script for the game's script machine (btm's specs/scripts.md, 4), put together here

X, Y, Z = 0, 1, 2
DEGREE = 65536 / 360


class Code:
    """The words of one script; a jump's target is a label, set when it is known."""

    ONE = {"wait": 0x10013000, "local": 0x10022000, "return": 0x10065000, "signal": 0x10067000, "mask": 0x10068000, "get": 0x10042000, "random": 0x10041000,
           "add": 0x10031000, "sub": 0x10032000, "less": 0x10051000, "equal": 0x10055000, "not": 0x1005A000, "drop": 0x10024000}
    PIECE = {"show": 0x10005000, "hide": 0x10006000, "uncache": 0x10008000, "dontshade": 0x1000E000, "explode": 0x10071000, "smoke": 0x1000F000}
    AXIS = {"move": 0x10001000, "turn": 0x10002000, "spin": 0x10003000, "move_now": 0x1000B000, "turn_now": 0x1000C000, "wait_turn": 0x10011000, "wait_move": 0x10012000}

    def __init__(self, pieces: list[str], scripts: list[str]):
        self.pieces, self.scripts = pieces, scripts
        self.words: list[int | str] = []
        self.labels: dict[str, int] = {}

    def push(self, *values: int | float) -> Code:
        for v in values:
            self.words += [0x10021001, round(v) & 0xFFFFFFFF]
        return self

    def arg(self, n: int) -> Code:
        self.words += [0x10021002, n]
        return self

    def static(self, n: int) -> Code:
        self.words += [0x10021004, n]
        return self

    def set_arg(self, n: int) -> Code:
        self.words += [0x10023002, n]
        return self

    def set_static(self, n: int, value: int) -> Code:
        self.push(value).words += [0x10023004, n]
        return self

    def do(self, *names: str) -> Code:
        self.words += [self.ONE[n] for n in names]
        return self

    def piece(self, name: str, piece: str) -> Code:
        self.words += [self.PIECE[name], self.pieces.index(piece)]
        return self

    def axis(self, name: str, piece: str, axis: int) -> Code:
        self.words += [self.AXIS[name], self.pieces.index(piece), axis]
        return self

    def turn(self, piece: str, axis: int, to: float, speed: float) -> Code:
        """Degrees, and degrees a second."""
        return self.push(speed * DEGREE, to * DEGREE).axis("turn", piece, axis)

    def move(self, piece: str, axis: int, to: float, speed: float) -> Code:
        return self.push(speed * 65536, to * 65536).axis("move", piece, axis)

    def start(self, script: str) -> Code:
        self.words += [0x10061000, self.scripts.index(script), 0]
        return self

    def label(self, name: str) -> Code:
        self.labels[name] = len(self.words)
        return self

    def jump(self, to: str, unless: bool = False) -> Code:
        self.words += [0x10066000 if unless else 0x10064000, "@" + to]
        return self

    def sleep(self, ms: int) -> Code:
        return self.push(ms).do("wait")

    def end(self, value: int = 0) -> Code:
        return self.push(value).do("return")

    def placed(self, at: int) -> list[int]:
        return [at + self.labels[w[1:]] if isinstance(w, str) else w for w in self.words]


SCRIPTS = ["SmokeUnit", "Idle", "Create", "Settle", "AimPrimary", "FirePrimary", "AimFromPrimary", "QueryPrimary", "SweetSpot", "Killed"]
# what the script keeps: the arm that fires next (0 right, 1 left), and whether he has something to shoot at
ARM, BUSY = 0, 1


def script(pieces: list[str]) -> bytes:
    def new() -> Code:
        return Code(pieces, SCRIPTS)

    code: dict[str, Code] = {}
    # smoke when he is badly hurt, more of it the worse it is
    code["SmokeUnit"] = (new().do("local").label("built").push(17).do("get").jump("loop", unless=True).sleep(400).jump("built")
        .label("loop").push(4).do("get").set_arg(0).arg(0).push(66).do("less").jump("rest", unless=True).push(258).piece("smoke", "torso")
        .label("rest").push(600, 1400).do("random", "wait").jump("loop"))
    # with nothing to do he looks about, one way and another
    code["Idle"] = (new().label("built").push(17).do("get").jump("go", unless=True).sleep(400).jump("built")
        .label("go").push(70 * DEGREE, 0).axis("spin", "dish", Y)
        .label("loop").static(BUSY).jump("look", unless=True).sleep(500).jump("loop")
        .label("look").push(75 * DEGREE, -55 * DEGREE, 55 * DEGREE).do("random").axis("turn", "head", Y).axis("wait_turn", "head", Y)
        .push(500, 1700).do("random", "wait").jump("loop"))
    c = new().piece("hide", "rfire").piece("hide", "lfire")
    for p in pieces[1:]:
        c.piece("uncache", p).piece("dontshade", p)
    code["Create"] = c.set_static(ARM, 0).set_static(BUSY, 0).start("SmokeUnit").start("Idle").end()
    # some seconds after the last aim he goes back to rest
    code["Settle"] = (new().push(4).do("signal").push(4).do("mask").sleep(3000).turn("rarm", X, 0, 60).turn("larm", X, 0, 60).turn("torso", X, 0, 30).turn("torso", Y, 0, 30)
        .set_static(BUSY, 0).end())
    code["AimPrimary"] = (new().do("local", "local").push(2).do("signal").push(2).do("mask").set_static(BUSY, 1)
        .push(300 * DEGREE).arg(0).axis("turn", "turret", Y).turn("head", Y, 0, 240)
        .push(200 * DEGREE, 0).arg(1).do("sub").axis("turn", "rarm", X).push(200 * DEGREE, 0).arg(1).do("sub").axis("turn", "larm", X)
        .axis("wait_turn", "turret", Y).axis("wait_turn", "rarm", X).axis("wait_turn", "larm", X).start("Settle").end(1))
    # one arm fires a burst, then the other. The gun kicks back, and he rocks: back and away from that arm, then forward again.
    c = new().static(ARM).jump("right", unless=True)
    for side, away, following, name in (("l", 1, 0, "left"), ("r", -1, 1, "right")):
        c.label(name).set_static(ARM, following)
        c.piece("show", side + "fire")
        c.push(-3.4 * 65536).axis("move_now", side + "gun", Z).turn("torso", X, -13, 220).turn("torso", Y, 14 * away, 230).turn("head", X, 6, 100)
        c.sleep(110).piece("hide", side + "fire").move(side + "gun", Z, 0, 16)
        c.sleep(60).turn("torso", X, 8, 150).turn("torso", Y, 0, 90).turn("head", X, 0, 60)
        c.sleep(150).turn("torso", X, 0, 70).end()
    code["FirePrimary"] = c
    code["AimFromPrimary"] = new().do("local").push(pieces.index("torso")).set_arg(0).end()
    code["QueryPrimary"] = (new().do("local").static(ARM).jump("right", unless=True).push(pieces.index("lfire")).set_arg(0).end()
        .label("right").push(pieces.index("rfire")).set_arg(0).end())
    code["SweetSpot"] = new().do("local").push(0).set_arg(0).end()
    # his pieces fly off, on fire when he went with a bang, and what is left is the heap
    c = new().do("local", "local").piece("hide", "rfire").piece("hide", "lfire").push(1).set_arg(1).arg(0).push(50).do("less").jump("bang", unless=True)
    for p, flags in (("head", 4), ("rarm", 4), ("larm", 4), ("torso", 1), ("base", 32 | 256)):
        c.push(flags).piece("explode", p)
    c.end().label("bang")
    for p, flags in (("dish", 4), ("head", 4 | 2 | 8 | 16), ("rarm", 4 | 2 | 8 | 16), ("larm", 4 | 2 | 8), ("torso", 1 | 4096), ("base", 32 | 512)):
        c.push(flags).piece("explode", p)
    code["Killed"] = c.end()

    words, starts = [], []
    for name in SCRIPTS:
        starts.append(len(words))
        words += code[name].placed(len(words))
    out = bytearray(44) + struct.pack(f"<{len(words)}I", *words)
    tables = len(out)
    out += struct.pack(f"<{len(starts)}I", *starts) + bytes(4 * (len(SCRIPTS) + len(pieces)))
    names = len(out)
    for i, name in enumerate((*SCRIPTS, *pieces)):
        struct.pack_into("<I", out, tables + 4 * (len(starts) + i), len(out))
        out += name.encode() + b"\0"
    struct.pack_into("<11I", out, 0, 4, len(SCRIPTS), len(pieces), len(words), 2, 0, tables, tables + 4 * len(starts), tables + 4 * (len(starts) + len(SCRIPTS)), 44, names)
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
    origins: list[np.ndarray] = []
    scale = big / 72
    for name, parent, offset, shape in pieces:
        origin = np.array(offset, float) + (origins[parent] if parent >= 0 else 0)
        origins.append(origin)
        if name.endswith("fire"):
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
    moves = script([name for name, *_ in him])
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
            data(f"scripts/{low}.cob", moves),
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
