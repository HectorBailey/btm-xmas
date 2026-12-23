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
from xmas.gaf import Gaf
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
STEEL_GREY = 92


def nearest(palette: np.ndarray, colour: tuple[int, int, int]) -> int:
    return int(((palette.astype(int) - np.array(colour)) ** 2).sum(axis=1)[1:].argmin()) + 1


# ---- the shape. He faces -z, as every unit does, and y is up.


def ball(centre: Point, radius: float, paint: int | str, rings: int = 5, sides: int = 10, flat: float = 1.0) -> Shape:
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
    ends = paint if not isinstance(paint, str) or paint in RAMPS else STEEL_GREY
    for s in range(sides):
        t = (s + 1) % sides
        shape.faces.append((outward(shape, (s, t, sides + t, sides + s), middle), paint))
    if cap:
        for first in (0, sides):
            shape.faces.append((outward(shape, tuple(range(first, first + sides)), middle), ends))
    return shape


Piece = tuple[str, Point, Shape, list]


# What he is made of, in the game's own textures, each from light to dark: the game's units have their light painted on, bright on
# top and dark below, and a gritty or panelled surface everywhere. A face takes the one its direction asks for, or a grey of
# its brightness when it hasn't four corners.
RAMPS = {
    "snow": ("corve01a", "graynoise1", "graynoise3", "graynoise4"),
    "metal": ("metal3a", "metal3b", "metal3c", "metal3d"),
    "frame": ("noise6a", "noise6b", "noise6c", "noise6d"),
    "arm": ("arctcam1", "arctcam2", "arctcam3", "arctcam4"),
    "core": ("corve01a", "corve01b", "corve01c", "noise6d"),
    "team": ("32xlogos", "32xlogos", "colorsdk", "colordk2"),
}
GREYS = {"snow": (82, 86, 90, 93), "metal": (83, 87, 92, 95), "frame": (89, 91, 93, 95), "arm": (83, 87, 92, 94), "core": (82, 87, 92, 95), "team": (91, 91, 93, 94)}
LIGHT = (-0.35, 0.85, -0.40)


def shaded(shape: Shape) -> Shape:
    for i, (face, paint) in enumerate(shape.faces):
        if paint in RAMPS:
            lit = sum(a * b for a, b in zip(normal([shape.points[k] for k in face]), LIGHT))
            step = 0 if lit > 0.42 else 1 if lit > -0.12 else 2 if lit > -0.6 else 3
            shape.faces[i] = (face, RAMPS[paint][step] if len(face) == 4 else GREYS[paint][step])
    return shape


def drum(y: float, low: float, high: float, tall: float, paint: int | str, sides: int = 8) -> Shape:
    return tube((0, y - tall / 2, 0), (0, y + tall / 2, 0), low, high, paint, sides=sides)


# What the script moves: each piece's name, the one it hangs from, and where. He faces -z.
def standing(c: dict[str, int], side: str) -> list:
    base = Shape([(16.0, 0.0, 16.0), (-16.0, 0.0, 16.0), (-16.0, 0.0, -16.0), (16.0, 0.0, -16.0)])
    base.faces.append(((0, 1, 2, 3), "selection"))
    # four stabilisers, a foot, and the bottom ball in a harness
    for a in (45, 135, 225, 315):
        x, z = math.sin(math.radians(a)), math.cos(math.radians(a))
        base.add(tube((x * 8, 9.0, z * 8), (x * 15.0, 2.4, z * 15.0), 2.0, 1.7, "metal", sides=4))
        base.add(full_box((x * 15.2, 1.3, z * 15.2), (3.0, 1.3, 3.0), "frame"))
    base.add(drum(2.4, 12.2, 10.6, 4.4, "noise6c"))
    base.add(ball((0, 10.8, 0), 11.6, "snow", rings=4, sides=8, flat=0.86))
    base.add(drum(10.4, 12.2, 12.2, 2.6, "noise6c"))
    base.add(full_box((0, 10.4, -11.8), (4.4, 3.4, 1.4), side))
    base.add(full_box((0, 10.4, -13.3), (2.8, 2.0, 0.3), "armv3a"))

    # the ring he turns on
    turret = drum(0.4, 9.6, 7.8, 3.4, "noise6c")
    turret.add(drum(2.2, 6.6, 6.4, 1.6, "noise6d"))

    # his chest, which rocks: a breastplate, a pack with exhausts, the axle of his arms, and the scarf in the player's colours
    torso = ball((0, 6.4, 0), 8.8, "snow", rings=4, sides=8, flat=0.86)
    torso.add(full_box((0, 6.2, -6.8), (5.4, 4.4, 2.4), side))
    torso.add(full_box((0, 5.4, -9.4), (3.2, 2.2, 0.3), "armpanel3"))
    torso.add(full_box((0, 7.0, 7.4), (4.8, 4.4, 2.6), "frame"))
    torso.add(tube((-11.8, 8.4, 0), (11.8, 8.4, 0), 2.2, 2.2, "metal", sides=6))
    for k in (-1, 1):
        torso.add(tube((k * 3.2, 9.0, 9.4), (k * 3.2, 16.6, 10.2), 1.7, 1.5, "metal", sides=6))
    torso.add(tube((0, 12.4, 0), (0, 15.6, 0), 7.4, 6.4, "team", sides=8))

    head = ball((0, 5.6, 0), 6.8, "snow", rings=4, sides=8)
    # a visor of dark glass in a frame, a jaw, ear pods, and the carrot, which has seen some weather
    head.add(full_box((0, 7.2, -4.8), (6.0, 2.5, 2.6), "frame"))
    head.add(full_box((0, 7.3, -7.5), (4.8, 1.3, 0.3), "glass2"))
    head.add(full_box((0, 2.2, -4.6), (3.8, 1.9, 2.6), "metal"))
    for k in (-1, 1):
        head.add(tube((k * 5.2, 6.0, 0.4), (k * 8.0, 6.0, 0.4), 2.9, 2.4, "metal", sides=6))
    head.add(tube((0, 4.6, -7.0), (0, 4.0, -11.6), 1.5, 0.45, c["carrot"], sides=5))
    # the hat, of dark cloth with a band
    head.add(tube((0, 10.7, 1.0), (0, 11.8, 1.0), 6.6, 6.6, "frame", sides=8))
    head.add(tube((0, 11.8, 1.0), (0, 13.6, 1.0), 4.5, 4.5, "team", sides=8))
    head.add(tube((0, 13.6, 1.0), (0, 17.6, 1.0), 4.4, 4.8, "noise6d", sides=8))

    # the radar on his hat, which goes round
    dish = tube((0, 0, 0), (0, 2.2, 0), 0.9, 0.9, "metal", sides=4)
    dish.add(full_box((0, 3.4, 0), (4.6, 1.4, 0.8), "metal"))

    pieces = [("base", -1, (0, 0, 0), base), ("turret", 0, (0, 19.2, 0), turret), ("torso", 1, (0, 1.4, 0), torso), ("head", 2, (0, 14.4, 0), head), ("dish", 3, (0, 17.6, 1.0), dish)]
    for name, k in (("r", -1), ("l", 1)):
        # a shoulder block in the player's colours, a short arm, a gun housing and its magazine
        arm = full_box((k * 2.4, 1.6, 0), (3.2, 4.0, 4.0), "team")
        arm.add(full_box((k * 2.4, -2.4, -0.6), (2.4, 1.6, 2.6), "frame"))
        arm.add(full_box((k * 2.4, -4.4, -4.6), (2.9, 2.9, 6.4), side))
        arm.add(full_box((k * 6.2, -4.8, -4.6), (1.4, 2.0, 3.0), "frame"))
        gun = tube((0, 0, 3.0), (0, 0, -7.0), 1.9, 1.9, "metal", sides=6)
        gun.add(tube((0, 0, -7.0), (0, 0, -8.6), 2.4, 2.4, "frame", sides=6))
        flash = Shape()
        for half in ((2.6, 0.5, 0.4), (0.5, 2.6, 0.4), (0.5, 0.5, 3.4)):
            flash.add(full_box((0, 0, -1.8), half, "glow"))
        at = len(pieces)
        pieces += [(name + "arm", 2, (k * 10.6, 8.4, -0.5), arm), (name + "gun", at, (k * 2.4, -4.2, -11.0), gun), (name + "fire", at + 1, (0, 0, -8.6), flash)]
    return [(name, parent, offset, shaded(shape)) for name, parent, offset, shape in pieces]


def melted(c: dict[str, int], side: str = "core") -> list:
    """What is left of him: slush, his foot and his hat, his nose and an arm."""
    heap = ball((0, 0.6, 0), 14.0, "snow", rings=4, sides=8, flat=0.22)
    heap.add(tube((0, 0.5, 0), (0, 4.0, 0), 11.8, 10.8, "frame", sides=8))
    heap.add(ball((-2, 3.4, 2), 8.4, "snow", rings=4, sides=8, flat=0.6))
    heap.add(tube((5, 5.2, -4), (5.3, 6.4, -4.2), 6.6, 6.6, "frame", sides=8))
    heap.add(tube((5.3, 6.4, -4.2), (6.6, 11.0, -5.2), 4.4, 4.8, "noise6d", sides=8))
    heap.add(tube((-6, 5.0, -7), (-11.0, 4.2, -9.6), 1.5, 0.45, c["carrot"], sides=5))
    heap.add(full_box((-1, 6.6, 9), (6.4, 2.8, 2.9), side))
    heap.add(tube((4, 6.8, 9), (13, 5.8, 10), 1.9, 1.9, "metal", sides=6))
    return [("base", -1, (0, 0, 0), shaded(heap))]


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
    c = new().piece("hide", "rfire").piece("hide", "lfire").piece("dontshade", "base")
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


def skins(ctx: Context) -> dict[str, np.ndarray]:
    """The first picture of every texture of the game's models, by its name in lower case, as palette indices."""
    out: dict[str, np.ndarray] = {}
    for file in ctx.list("textures"):
        if not file.endswith(".gaf"):
            continue
        raw = ctx.read(f"textures/{file}")
        book = Gaf(raw)
        for name in book.sequences:
            at = struct.unpack_from("<I", raw, book._slot(name, 0))[0]
            wide, high, _, _, key, packed, layers = struct.unpack_from("<HHhhBBB", raw, at)
            if layers or name in out:
                continue
            if packed == 1:
                out[name] = np.array([[key if v is None else v for v in row] for row in book.frame(name, 0).pixels], np.uint8)
            else:
                out[name] = np.frombuffer(raw, np.uint8, wide * high, struct.unpack_from("<I", raw, at + 16)[0]).reshape(high, wide)
    return out


def portrait(pieces: list, palette: np.ndarray, textures: dict[str, np.ndarray], size: int = 64, red: bool = False) -> np.ndarray:
    """Him from the front and a little above, on a grey winter's day: size by size palette indices."""
    big = size * 4
    rng = np.random.default_rng(25)
    colours = palette.astype(float)
    down = np.linspace(0, 1, big)[:, None, None]
    rgb = np.zeros((big, big, 3)) + (1 - down) * np.array((70, 84, 104)) + down * np.array((150, 160, 172))
    # hills, and trampled snow
    x = np.arange(big)
    ridge = big * (0.62 + 0.05 * np.sin(x / big * 7 + 1) + 0.03 * np.sin(x / big * 19))
    for i in range(big):
        rgb[int(ridge[i]) :, i] = (92, 98, 100)
    rgb[int(big * 0.78) :] = (176, 182, 188)
    rgb += np.repeat(np.repeat(rng.normal(0, 4, (size, size, 1)), 4, 0), 4, 1)
    depth = np.full((big, big), -1e9)
    turn, tip = math.radians(28), math.radians(18)
    origins: list[np.ndarray] = []
    scale = big / 74
    for name, parent, offset, shape in pieces:
        origin = np.array(offset, float) + (origins[parent] if parent >= 0 else 0)
        origins.append(origin)
        if name.endswith("fire"):
            continue
        p = np.array(shape.points) + origin
        # towards the viewer is -z
        px = p[:, 0] * math.cos(turn) - p[:, 2] * math.sin(turn)
        pz = -(p[:, 0] * math.sin(turn) + p[:, 2] * math.cos(turn))
        seen = np.stack([-px, p[:, 1] * math.cos(tip) - pz * math.sin(tip), p[:, 1] * math.sin(tip) + pz * math.cos(tip)], axis=1)
        for face, paint in shape.faces:
            if paint == "selection":
                continue
            q = seen[list(face)]
            sx, sy = big / 2 + q[:, 0] * scale, big * 0.93 - q[:, 1] * scale
            skin = colours[textures[paint.lower()]] if isinstance(paint, str) else None
            if red and isinstance(paint, str) and RAMPS["team"].count(paint):
                skin = skin[:, :, ::-1]
            corners = ((0, 0), (1, 0), (1, 1), (0, 1))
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
                if skin is None:
                    rgb[y0:y1, x0:x1][hit] = colours[paint]
                    continue
                (a0, a1), (b0, b1), (c0, c1) = corners[0], corners[k], corners[k + 1]
                tu, tv = a0 + u * (b0 - a0) + v * (c0 - a0), a1 + u * (b1 - a1) + v * (c1 - a1)
                high, wide = skin.shape[:2]
                rgb[y0:y1, x0:x1][hit] = skin[np.clip((tv * high).astype(int), 0, high - 1), np.clip((tu * wide).astype(int), 0, wide - 1)][hit]
    small = np.clip(rgb, 0, 255).reshape(size, 4, size, 4, 3).mean(axis=(1, 3))
    far = ((small[:, :, None, :] - colours[None, None]) ** 2).sum(axis=3)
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
    c = {"carrot": nearest(palette, (190, 98, 34))}
    him = {side: standing(c, side) for side in SIDES}
    textures = skins(ctx)
    # the button on the page, and the larger picture of the unit
    button, large = ({side: portrait(him[side], palette, textures, size, side == "core") for side in SIDES} for size in (64, 96))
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
    moves = script([name for name, *_ in him["arm"]])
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
            data(f"objects3d/{low}.3do", write(him[side])),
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
