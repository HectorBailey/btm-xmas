"""Bombs and missiles are flying Christmas presents, with a trail of twinkling sparkles.

A weapon file names the model of a shot, which only the picture uses (btm's specs/weapons.md, "Not done"), so each bomb and
missile is given one of the models made here and nothing else of its weapon changes. No existing model is touched.

The game draws a shot (specs/presentation-battle.md, 4.D.5, and specs/host-display.md, 4.7) as its model's root piece and,
over it while a missile's motor burns, the root's first child. It has no depth and no light here, and leaves out the faces
that look away. So the light is painted into the paper, one tone for each way a side looks. Within a piece the game draws
the faces from the lowest in the model up (files/src/three_do/order.rs of btm), and a missile is drawn rolled half over,
its highest faces first: so a missile's child has the bow again, over the box, and its trail. A bomb has it all in its root.
The white puffs of a missile's smoke are the engine's, shared with every other smoke, and stay as they are.
"""

from __future__ import annotations

import math
import re
import struct
from collections.abc import Callable
from dataclasses import dataclass

from ..context import Context, Part, data
from ..model import ONE, Point, Shape, full_box, outward

TEXTURES = "textures/xmasgift.gaf"


@dataclass(frozen=True)
class Look:
    paper: tuple[int, int, int]  # palette indices: the top, the front and back, the other two sides
    ribbon: tuple[int, int]  # lit, in shade
    dots: int  # the pattern on the paper of the grand presents


# A weapon has the look of its number, so that a unit's two launchers, and most neighbours in a battle, differ.
LOOKS = (
    Look((249, 201, 203), (208, 209), 255),  # red with gold
    Look((234, 235, 236), (249, 202), 255),  # green with red
    Look((226, 227, 228), (255, 83), 98),  # blue with white
    Look((255, 82, 84), (249, 202), 234),  # white with red
    Look((235, 236, 237), (208, 209), 249),  # deep green with gold
    Look((218, 219, 220), (208, 209), 255),  # purple with gold
)


@dataclass(frozen=True)
class Kind:
    """The presents of one kind of shot, in units, which are pixels on the screen."""

    name: str
    size: Point  # to the side, up, along
    band: float  # the ribbon's width
    bow: float  # how far the bow reaches
    upright: bool  # its lid is its nose, for a missile that takes off standing; else its lid is its back
    trail: Point  # where the sparkles end, from the middle: to the side, up, back
    sparkles: int
    spread: float  # how far the sparkles stray at the end
    star: float  # half a star's width
    pattern: bool = False


# Bombs keep most of the bomber's speed as they fall, so their trail is more behind them than above.
BOMB = Kind("b", (10, 9, 10), 2.5, 5.0, False, (0, 16, 36), 12, 3.5, 2.0)
SMALL = Kind("s", (9, 8, 11), 2.0, 4.5, False, (0, 0, 42), 13, 3.0, 2.0)
ROCKET = Kind("r", (9, 14, 9), 2.5, 5.0, True, (0, 0, 54), 16, 4.0, 2.5)
GRAND = Kind("g", (18, 22, 18), 4.0, 10.0, True, (0, 0, 84), 34, 9.0, 3.5, pattern=True)

# The sparkles' colours in turn. Each texture starts at another, so neighbours twinkle apart.
TWINKLE = (249, 255, 208, 250, 255, 208)
TICKS = 3  # 30 to the second


def kind_of(keys: dict[str, str]) -> Kind | None:
    """What a weapon's shot is wrapped as; None for everything that is no bomb and no missile in the air."""

    def on(key: str) -> bool:
        return bool(_integer(keys.get(key, "")) & 1)

    render = _integer(keys.get("rendertype", ""))
    if not keys.get("model") or on("waterweapon"):  # torpedoes and depth charges
        return None
    if render == 6 and on("dropped"):
        return BOMB
    if render != 1 or not on("selfprop"):  # shells, the D-Gun, meteors
        return None
    if on("targetable"):  # what an anti-nuke shoots at: the nuclear, EMP and neutron missiles
        return GRAND
    return ROCKET if on("vlaunch") else SMALL


def _integer(text: str) -> int:
    found = re.match(r"\s*[+-]?\d+", text)
    return int(found.group()) if found else 0


# The weapon files.


@dataclass
class Record:
    name: str
    keys: dict[str, str]
    models: list[tuple[int, int]]  # where the values of its model keys are in the file


def records(content: bytes) -> list[Record]:
    """The weapons of a TDF file (specs/weapons.md, "The TDF text")."""
    # A comment reads as blanks, which leave every offset where it is.
    text = re.sub(r"//[^\n]*|/\*.*?\*/", lambda m: " " * len(m.group()), content.decode("latin-1"), flags=re.DOTALL)
    out: list[Record] = []
    depth = 0
    for m in re.finditer(r"\[([^\]]*)\]\s*\{|(\})|([^=;{}\[\]]+)=([^;]*);", text):
        if m.group(1) is not None:
            if depth == 0:
                out.append(Record(m.group(1).strip(), {}, []))
            depth += 1
        elif m.group(2):
            depth -= 1
            if depth < 0:
                break
        elif depth == 1:
            key, value = m.group(3).strip().lower(), m.group(4)
            out[-1].keys[key] = value.strip()
            if key == "model":
                start = m.start(4) + len(value) - len(value.lstrip())
                out[-1].models.append((start, start + len(value.strip())))
    return out


# The shapes. A present is made standing on its base, its lid up, and then laid as it flies.


def paper(kind: Kind, look: Look, side: str) -> tuple[int, int, bytes]:
    """The picture of one face: two texels to the unit. The ribbon crosses on the lid and the base, and on every side of an
    upright present, whose sides are what shows of it in level flight; the sides of the others have one band."""
    x, y, z = kind.size
    across, down = {"lid": (x, z), "front": (x, y), "side": (z, y)}[side]
    ground = look.paper[("lid", "front", "side").index(side)]
    ribbon = look.ribbon[side == "side"]
    width, height = round(across * 2), round(down * 2)
    out = bytearray()
    for v in range(height):
        for u in range(width):
            du, dv = abs(u + 0.5 - width / 2) / 2, abs(v + 0.5 - height / 2) / 2
            tied = du < kind.band / 2 or (side == "lid" or kind.upright) and dv < kind.band / 2
            dot = kind.pattern and (u // 2 % 4 == 1 and v // 2 % 4 == 1)
            out.append(ribbon if tied else look.dots if dot else ground)
    return width, height, bytes(out)


def texture_name(kind: Kind, number: int, side: str) -> str:
    return f"xg{kind.name}{number}{side}"


def carton(kind: Kind, number: int) -> Shape:
    hx, hy, hz = (c / 2 for c in kind.size)
    shape = Shape([(sx * hx, sy * hy, sz * hz) for sy in (-1, 1) for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
    # Each side's corners start along its upper or lower edge, so its band runs up it.
    for corners, side in (
        ((0, 1, 2, 3), "lid"),
        ((4, 5, 6, 7), "lid"),
        ((0, 1, 5, 4), "front"),
        ((2, 3, 7, 6), "front"),
        ((1, 2, 6, 5), "side"),
        ((3, 0, 4, 7), "side"),
    ):
        face = outward(shape, corners, (0.0, 0.0, 0.0))
        shape.faces.append((face, texture_name(kind, number, side)))
    return shape


def bow(kind: Kind, look: Look, lid_only: bool = False) -> Shape:
    """Four loops that stand up from the middle of the lid, and the knot. With lid_only, what shows only with the lid."""
    lit, shade = look.ribbon
    r, lid = kind.bow, kind.size[1] / 2
    shape = Shape()
    for turn in range(4):
        a = math.pi / 2 * turn + math.pi / 4
        c, s = math.cos(a), math.sin(a)

        def at(out: float, up: float, side: float, c: float = c, s: float = s) -> Point:
            return (c * out - s * side, lid + up, s * out + c * side)

        loop = Shape([at(0.0, 0.2, 0.0), at(r * 0.6, r * 0.62, -r * 0.34), at(r, r * 0.6, 0.0), at(r * 0.6, r * 0.62, r * 0.34)])
        face = outward(loop, (0, 1, 2, 3), (0.0, -1000.0, 0.0))
        loop.faces.append((face, lit if turn % 2 else shade))
        if not lid_only:
            loop.faces.append((face[::-1], shade))
        shape.add(loop)
    k = r * 0.24
    knot = Shape([(-k, lid + k, -k), (k, lid + k, -k), (k, lid + k, k), (-k, lid + k, k)])
    knot.faces.append((outward(knot, (0, 1, 2, 3), (0.0, 0.0, 0.0)), lit))
    shape.add(knot)
    return shape


def sparkles(kind: Kind) -> Shape:
    """Stars that thin out into dots along the trail."""
    x, y, z = kind.trail
    length = math.sqrt(x * x + y * y + z * z)
    first = max(kind.size) * 0.75
    # A missile that climbs has the trail in front of its present on the screen up to about here, so there it is only dots.
    clear = kind.size[0] + max(kind.size[1:]) / 2 if kind.upright else 0.0
    shape = Shape()
    for i in range(kind.sparkles):
        t = i / (kind.sparkles - 1)
        along = first + (length - first) * t**1.15
        a = math.radians(137.5) * i
        stray = kind.spread * (0.45 + 0.55 * t)
        # The trail lies in the plane of up and back; its two ways out are to the side and across it.
        up, back = -z / length, y / length
        middle = (
            x * along / length + math.cos(a) * stray,
            y * along / length + math.sin(a) * stray * up,
            z * along / length + math.sin(a) * stray * back,
        )
        paint = f"xgspark{i % len(TWINKLE)}"
        if i % 3 != 2 and t < 0.75 and along >= clear:
            arm = kind.star * (1 - 0.45 * t)
            for axis in range(3):
                half = tuple(arm if n == axis else 0.5 for n in range(3))
                shape.add(full_box(middle, half, paint))
        else:
            shape.add(full_box(middle, (0.9 - 0.3 * t,) * 3, paint))
    return shape


def moved(shape: Shape, move: Callable[[Point], Point]) -> Shape:
    return Shape([move(p) for p in shape.points], shape.faces)


def present(kind: Kind, number: int) -> bytes:
    look = LOOKS[number]
    whole = bow(kind, look)
    whole.add(carton(kind, number))
    if kind is BOMB:
        whole.add(sparkles(kind))
        return write([("present", whole)])
    over = bow(kind, look, lid_only=True)
    if kind.upright:
        whole, over = (moved(s, lambda p: (p[0], p[2], -p[1])) for s in (whole, over))
    over.add(sparkles(kind))
    return write([(name, moved(s, lambda p: (-p[0], -p[1], p[2]))) for name, s in (("present", whole), ("trail", over))])


def write(pieces: list[tuple[str, Shape]]) -> bytes:
    """A 3DO file (files/src/three_do.rs of btm) of a root piece and, under it, at most one child."""
    out = bytearray(52 * len(pieces))

    def append(blob: bytes) -> int:
        out.extend(bytes(-len(out) % 4))
        at = len(out)
        out.extend(blob)
        return at

    names: dict[str, int] = {}

    def text(name: str) -> int:
        if name not in names:
            names[name] = append(name.encode() + b"\0")
        return names[name]

    for number, (name, shape) in enumerate(pieces):
        primitives = bytearray()
        for face, paint in shape.faces:
            corners = append(struct.pack(f"<{len(face)}H", *face))
            if isinstance(paint, str):
                primitives += struct.pack("<8i", 0, len(face), 0, corners, text(paint), 0, 0, 0)
            else:
                primitives += struct.pack("<8i", paint, len(face), 0, corners, 0, 0, 0, 1)
        vertices = append(b"".join(struct.pack("<3i", *(round(c * ONE) for c in p)) for p in shape.points))
        faces = append(bytes(primitives))
        child = 52 * (number + 1) if number + 1 < len(pieces) else 0
        record = (1, len(shape.points), len(shape.faces), -1, 0, 0, 0, text(name), 0, vertices, faces, 0, child)
        struct.pack_into("<13i", out, 52 * number, *record)
    return bytes(out)


def gaf(entries: list[tuple[str, list[tuple[int, int, bytes]]]]) -> bytes:
    """A GAF file of plain pictures (its layout: files/src/gaf.rs of btm)."""
    out = bytearray(struct.pack("<3I", 0x00010100, len(entries), 0)) + bytes(4 * len(entries))
    for number, (name, frames) in enumerate(entries):
        out.extend(bytes(-len(out) % 4))
        start = len(out)
        struct.pack_into("<I", out, 12 + 4 * number, start)
        out += struct.pack("<HHI32s", len(frames), 1, 0, name.encode()) + bytes(8 * len(frames))
        for f, (width, height, pixels) in enumerate(frames):
            out.extend(bytes(-len(out) % 4))
            at = len(out)
            struct.pack_into("<II", out, start + 40 + 8 * f, at, TICKS)
            out += struct.pack("<HHhhBBHIII", width, height, 0, 0, 9, 0, 0, 0, at + 24, 0) + pixels
    return bytes(out)


def build(ctx: Context) -> list[Part]:
    parts = []
    used: set[tuple[Kind, int]] = set()
    for file in ctx.list("weapons"):
        if not file.endswith(".tdf"):
            continue
        content = ctx.read(f"weapons/{file}")
        changes = []
        for record in records(content):
            kind = kind_of(record.keys)
            if kind is None:
                continue
            number = _integer(record.keys.get("id", "")) % len(LOOKS)
            used.add((kind, number))
            changes += [(start, end, model_name(kind, number)) for start, end in record.models]
        for start, end, name in sorted(changes, reverse=True):
            content = content[:start] + name.encode() + content[end:]
        if changes:
            parts.append(data(f"weapons/{file}", content))
    order = sorted(used, key=lambda u: (u[0].name, u[1]))
    entries = [
        (texture_name(kind, number, side), [paper(kind, LOOKS[number], side)])
        for kind, number in order
        for side in ("lid", "front", "side")
    ]
    for i in range(len(TWINKLE)):
        colours = TWINKLE[i:] + TWINKLE[:i]
        entries.append((f"xgspark{i}", [(8, 8, bytes([c]) * 64) for c in colours]))
    parts.append(data(TEXTURES, gaf(entries)))
    parts += [data(f"objects3d/{model_name(kind, number)}.3do", present(kind, number)) for kind, number in order]
    return parts


def model_name(kind: Kind, number: int) -> str:
    return f"xmasgft{kind.name}{number}"
