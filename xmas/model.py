"""Reads and edits the game's 3DO models, and makes the shapes the mod adds to them.

A model is a tree of pieces, each with vertices and faces (the layout is in files/src/three_do.rs of btm). An edit adds
vertices and faces to a piece it names; the pieces' names, order, origins and selection primitives stay as they are.
write() keeps the file it read and appends the arrays of the edited pieces, so every other byte of the model is untouched.

Coordinates are the file's: x to the side, y up, z backwards (a unit faces -z), 16.16 fixed point, floats out here.
A face is seen from the side its vertices turn counter-clockwise on.
"""

from __future__ import annotations

import math
import struct
from dataclasses import dataclass, field

ONE = 65536
Point = tuple[float, float, float]


@dataclass
class Shape:
    """Faces to add to a piece. A face's paint is a palette index (flat) or a texture's name (four corners only)."""

    points: list[Point] = field(default_factory=list)
    faces: list[tuple[tuple[int, ...], int | str]] = field(default_factory=list)

    def add(self, other: Shape) -> None:
        base = len(self.points)
        self.points += other.points
        self.faces += [(tuple(base + i for i in f), paint) for f, paint in other.faces]


@dataclass
class Piece:
    at: int  # the offset of the piece's record
    name: str
    parent: int  # an index into Model.pieces, -1 for the root
    offset: Point
    selection: int
    vertices: list[tuple[int, int, int]]
    primitives: list[bytes]  # the 32-byte records
    faces: list[tuple[int, ...]]  # each primitive's vertex indices
    textures: list[str]
    added: Shape = field(default_factory=Shape)

    @property
    def points(self) -> list[Point]:
        return [(x / ONE, y / ONE, z / ONE) for x, y, z in self.vertices]


class Model:
    def __init__(self, data: bytes):
        self.data = bytes(data)
        self.pieces: list[Piece] = []
        stack = [(0, -1)]
        while stack:
            at, parent = stack.pop()
            version, nv, np, selection, x, y, z, name, _, v_at, p_at, sibling, child = struct.unpack_from("<13i", data, at)
            if version != 1:
                raise ValueError(f"a piece of version {version}")
            vertices = [struct.unpack_from("<3i", data, v_at + 12 * i) for i in range(nv)]
            primitives = [bytes(data[p_at + 32 * i : p_at + 32 * i + 32]) for i in range(np)]
            faces, textures = [], []
            for p in primitives:
                _, n, _, i_at, t_at = struct.unpack_from("<5i", p)
                faces.append(struct.unpack_from(f"<{n}H", data, i_at))
                textures.append(self._text(t_at) if t_at else "")
            offset = (x / ONE, y / ONE, z / ONE)
            self.pieces.append(Piece(at, self._text(name), parent, offset, selection, vertices, primitives, faces, textures))
            index = len(self.pieces) - 1
            # The game's walk: a piece, its children, then its next sibling.
            if sibling:
                stack.append((sibling, parent))
            if child:
                stack.append((child, index))

    def _text(self, at: int) -> str:
        return self.data[at : self.data.index(0, at)].decode("latin-1")

    def piece(self, name: str) -> Piece:
        for p in self.pieces:
            if p.name.lower() == name.lower():
                return p
        raise KeyError(name)

    def origin(self, piece: Piece) -> Point:
        """Where a piece's origin is in the model at rest."""
        x, y, z = piece.offset
        while piece.parent >= 0:
            piece = self.pieces[piece.parent]
            x, y, z = x + piece.offset[0], y + piece.offset[1], z + piece.offset[2]
        return x, y, z

    def top(self) -> float:
        """The model's height, which the simulation reads (btm's specs/units.md, 5, "The model's size")."""
        ys = [self.origin(p)[1] + y / ONE for p in self.pieces for _, y, _ in p.vertices]
        ys += [self.origin(p)[1] + y for p in self.pieces for _, y, _ in p.added.points]
        return max(ys + [0.0])

    def headroom(self, piece: Piece) -> float:
        """How high a vertex of this piece may be without making the model taller."""
        return self.top() - self.origin(piece)[1]

    def surface(self, x: float, z: float) -> float:
        """How high the original model reaches above a point of the ground, at rest; 0 where there is nothing."""
        best = 0.0
        for piece in self.pieces:
            ox, oy, oz = self.origin(piece)
            points = piece.points
            for number, face in enumerate(piece.faces):
                if number == piece.selection:
                    continue
                ax, ay, az = points[face[0]] if face else (0.0, 0.0, 0.0)
                for i, j in zip(face[1:], face[2:]):
                    (bx, by, bz), (cx, cy, cz) = points[i], points[j]
                    area = (bx - ax) * (cz - az) - (cx - ax) * (bz - az)
                    if abs(area) < 1e-6:
                        continue
                    px, pz = x - ox - ax, z - oz - az
                    u = (px * (cz - az) - (cx - ax) * pz) / area
                    v = ((bx - ax) * pz - px * (bz - az)) / area
                    if u >= -1e-6 and v >= -1e-6 and u + v <= 1 + 1e-6:
                        best = max(best, oy + ay + u * (by - ay) + v * (cy - ay))
        return best

    def write(self) -> bytes:
        out = bytearray(self.data)

        def append(blob: bytes) -> int:
            out.extend(bytes(-len(out) % 4))
            at = len(out)
            out.extend(blob)
            return at

        names: dict[str, int] = {}
        for piece in self.pieces:
            shape = piece.added
            if not shape.faces:
                continue
            first = len(piece.vertices)
            vertices = piece.vertices + [tuple(round(c * ONE) for c in p) for p in shape.points]
            if len(vertices) > 0xFFFF:
                raise ValueError(f"{piece.name} has too many vertices")
            primitives = list(piece.primitives)
            for face, paint in shape.faces:
                i_at = append(struct.pack(f"<{len(face)}H", *(first + i for i in face)))
                if isinstance(paint, str):
                    if len(face) != 4:
                        raise ValueError("only a face of four corners takes a texture")
                    if paint not in names:
                        names[paint] = append(paint.encode("latin-1") + b"\0")
                    primitives.append(struct.pack("<8i", 0, 4, 0, i_at, names[paint], 0, 0, 0))
                else:
                    primitives.append(struct.pack("<8i", paint, len(face), 0, i_at, 0, 0, 0, 1))
            v_at = append(b"".join(struct.pack("<3i", *v) for v in vertices))
            p_at = append(b"".join(primitives))
            struct.pack_into("<2i", out, piece.at + 4, len(vertices), len(primitives))
            struct.pack_into("<2i", out, piece.at + 36, v_at, p_at)
        return bytes(out)


def normal(points: list[Point]) -> Point:
    """The unit normal of a face (Newell's sum, so a bent or partly collapsed quad has one too)."""
    n = [0.0, 0.0, 0.0]
    for (ax, ay, az), (bx, by, bz) in zip(points, points[1:] + points[:1]):
        n[0] += (ay - by) * (az + bz)
        n[1] += (az - bz) * (ax + bx)
        n[2] += (ax - bx) * (ay + by)
    size = math.sqrt(sum(c * c for c in n))
    return (n[0] / size, n[1] / size, n[2] / size) if size > 1e-9 else (0.0, 0.0, 0.0)


def outward(shape: Shape, corners: tuple[int, ...], inside: Point) -> tuple[int, ...]:
    """The corners in the order that shows the face to someone looking at it from outside."""
    points = [shape.points[i] for i in corners]
    n = normal(points)
    middle = [sum(c) / len(points) for c in zip(*points)]
    away = sum(a * (m - i) for a, m, i in zip(n, middle, inside))
    return corners if away >= 0 else corners[::-1]


def box(centre: Point, half: Point, paint: int | str) -> Shape:
    """A box without its underside, which is never seen."""
    cx, cy, cz = centre
    hx, hy, hz = half
    shape = Shape([(cx + sx * hx, cy + sy * hy, cz + sz * hz) for sy in (-1, 1) for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
    for corners in ((4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
        shape.faces.append((outward(shape, corners, centre), paint))
    return shape


def full_box(centre: Point, half: Point, paint: int | str) -> Shape:
    """A box with all six faces, for a piece that turns over."""
    shape = box(centre, half, paint)
    shape.faces.append((outward(shape, (0, 1, 2, 3), centre), paint))
    return shape


def along(path: list[Point], count: int, closed: bool = False) -> list[Point]:
    """Points spread evenly along a path: on both its ends, or all round it when it is closed."""
    if closed:
        path = path + path[:1]
    lengths = [math.dist(a, b) for a, b in zip(path, path[1:])]
    step = sum(lengths) / (count if closed else max(count - 1, 1))
    out = []
    for i in range(count):
        want = i * step
        for a, b, size in zip(path, path[1:], lengths):
            if want <= size + 1e-9:
                t = want / size if size else 0.0
                out.append(tuple(p + (q - p) * t for p, q in zip(a, b)))
                break
            want -= size
        else:
            out.append(path[-1])
    return out


def widest(points: list[Point], angle: float) -> float:
    """How far points reach in a direction on the ground (radians)."""
    c, s = math.cos(angle), math.sin(angle)
    return max((x * c + z * s for x, _, z in points), default=0.0)


def moves_centre(piece: Piece) -> float:
    """How far the added points reach past the piece's own outline, at any heading, in units.

    Weapons aim at the middle of the box round a unit's SweetSpot piece (btm's specs/scripts.md, GetSweetSpot), so a shape
    added to that piece keeps inside the piece's outline: 0 means that the aim point stays where it was.
    """
    if not piece.added.points:
        return 0.0
    old, new = piece.points + [(0.0, 0.0, 0.0)], piece.added.points
    over = max(widest(new, a * math.pi / 180) - widest(old, a * math.pi / 180) for a in range(360))
    over = max(over, max(p[1] for p in new) - max(p[1] for p in old), min(p[1] for p in old) - min(p[1] for p in new))
    return max(over, 0.0)
