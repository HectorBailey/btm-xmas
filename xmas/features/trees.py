"""Christmas lights on every living tree of the maps, and a gold star on top.

The trees are found in the game's own feature files. The bulbs are painted on the picture of the standing tree, the only
one that changes: a tree that burns, falls or is reclaimed plays its own pictures, so its lights go out. The simulation
takes nothing from the standing picture (btm's specs/features.md): a tree's height, footprint and burning come from its
feature file, and the smoke of a fire from the burning pictures, and neither is touched.
"""

from __future__ import annotations

import hashlib
import re

from ..context import Context, Part, data
from ..gaf import Frame, Gaf

# Red, gold, blue and green bulbs: the colour, its glint and its edge.
BULBS = ((249, 211, 203), (208, 192, 197), (226, 99, 228), (250, 232, 235))
# The order of a string's bulbs. Green ones are few, as they show least among leaves.
STRING = (0, 1, 2, 0, 1, 3, 2)
# A bulb's rows, as indices into its colours.
BULB = ((1, 0), (0, 0))
BIG_BULB = ((2, 0, 2), (0, 1, 0), (2, 0, 2))
STAR = (
    "...#...",
    "...#...",
    "-#ooo#-",
    ".#ooo#.",
    "..#o#..",
    ".-#.#-.",
    ".-...-.",
)
BIG_STAR = (
    "....#....",
    "....#....",
    "...#o#...",
    "-##ooo##-",
    ".-#ooo#-.",
    "..#ooo#..",
    "..##o##..",
    ".-#...#-.",
    ".-.....-.",
)
STAR_PAINT = {"#": 208, "o": 192, "-": 197}
BIG = 70  # a tree this wide has the big star, bigger bulbs, and its strings further apart


def trees(ctx: Context) -> dict[str, list[str]]:
    """The sequences of living trees, by the GAF file that holds them."""
    found: dict[str, set[str]] = {}
    names = {name for archive in ctx._namespace().archives for name in archive.files}
    names |= {p.relative_to(ctx.game_dir).as_posix().lower() for p in ctx.game_dir.glob("[Ff][Ee][Aa][Tt][Uu][Rr][Ee][Ss]/**/*")}
    for path in sorted(n for n in names if n.startswith("features/") and n.endswith(".tdf")):
        text = re.sub(r"//[^\n]*", "", re.sub(r"/\*.*?\*/", "", ctx.read(path).decode("latin-1"), flags=re.S))
        for body in re.findall(r"\[[^\]]+\]\s*\{([^}]*)\}", text):
            keys = {k.strip().lower(): v.strip() for k, v in re.findall(r"([^=;{}]+)=([^;]*);", body)}
            if keys.get("category", "").lower() != "trees" or "burnt" in keys.get("description", "").lower():
                continue
            if keys.get("object") or not keys.get("filename") or not keys.get("seqname"):
                raise ValueError(f"{path} has a tree with no picture this can paint")
            found.setdefault(f"anims/{keys['filename'].lower()}.gaf", set()).add(keys["seqname"].lower())
    return {path: sorted(names) for path, names in sorted(found.items())}


def green(palette: bytes) -> list[bool]:
    """Which palette indices are the colours of leaves."""
    return [palette[4 * i + 1] > max(palette[4 * i], palette[4 * i + 2]) for i in range(256)]


def paint(frame: Frame, leaf: list[bool], seed: bytes) -> Frame:
    pixels, wide, high = frame.pixels, frame.width, frame.height

    def solid(x: int, y: int) -> bool:
        return 0 <= x < wide and 0 <= y < high and pixels[y][x] is not None

    big = wide >= BIG
    bulb, star = (BIG_BULB, BIG_STAR) if big else (BULB, STAR)
    size = len(bulb)

    def holds(x: int, y: int) -> bool:
        """Whether a bulb with its corner here lies on leaves, and not on their very edge."""
        if not all(solid(i, j) for j in range(y, y + size) for i in range(x, x + size)):
            return False
        if sum(solid(i, j) for j in range(y - 1, y + size + 1) for i in range(x - 1, x + size + 1)) < (size + 2) ** 2 - 2:
            return False
        near = [pixels[j][i] for j in range(y - 2, y + size + 2) for i in range(x - 2, x + size + 2) if solid(i, j)]
        return sum(leaf[c] for c in near) * 2 >= len(near)

    # The crown: the middle of the leaves' top rows.
    top = next(y for y in range(high) if any(c is not None for c in pixels[y]))
    crown = [x for y in range(top, top + 4) for x in range(wide) if solid(x, y)]
    middle = round(sum(crown) / len(crown))

    across, down = (11, 12) if big else (8, 9)
    apart = across - 1
    slope = (0.22 + seed[0] / 255 * 0.12) * (1 if seed[1] & 1 else -1)
    placed: list[tuple[int, int, int]] = []
    out = [row[:] for row in pixels]
    for line, base in enumerate(range(top + 5 + seed[2] % 3 - wide // 4, high + wide // 4, down)):
        # Every string is wound the other way from the one above it.
        tilt = slope if line % 2 else -slope
        for x in range(wide):
            for nudge in (0, 1, -1, 2, -2):
                y = round(base + (x - middle) * tilt) + nudge
                if not holds(x, y):
                    continue
                if any((x - a) ** 2 + (y - b) ** 2 < apart**2 for a, b, _ in placed):
                    continue
                if abs(x - middle) <= len(star) // 2 and y < top + len(star):
                    continue
                colour = STRING[(len(placed) + line + seed[3]) % len(STRING)]
                near = [c for a, b, c in placed if (x - a) ** 2 + (y - b) ** 2 < (apart + 4) ** 2]
                if colour in near:
                    colour = next((c for c in (0, 1, 2) if c not in near), colour)
                placed.append((x, y, colour))
                break
    if len(placed) < 3:
        raise ValueError("too few leaves to hang lights on")
    for x, y, colour in placed:
        for j, shades in enumerate(bulb):
            for i, shade in enumerate(shades):
                out[y + j][x + i] = BULBS[colour][shade]

    # The star stands on the crown, so the picture grows upwards, and its origin moves with it: the tree stays put.
    span = len(star)
    left, up = middle - span // 2, top - span + 3
    grow_up, grow_left = max(0, -up), max(0, -left)
    grow_right = max(0, left + span - wide)
    out = [[None] * (grow_left + wide + grow_right) for _ in range(grow_up)] + [
        [None] * grow_left + row + [None] * grow_right for row in out
    ]
    for j, line in enumerate(star):
        for i, mark in enumerate(line):
            if mark != ".":
                out[up + grow_up + j][left + grow_left + i] = STAR_PAINT[mark]
    return Frame(frame.x + grow_left, frame.y + grow_up, frame.key, out)


def build(ctx: Context) -> list[Part]:
    leaf = green(ctx.read("palettes/palette.pal"))
    parts = []
    for path, sequences in trees(ctx).items():
        original = ctx.read(path)
        gaf = Gaf(original)
        slots = set()
        for sequence in sequences:
            if gaf.count(sequence) != 1:
                raise ValueError(f"{path}: {sequence} is animated")
            seed = hashlib.sha256(f"{path}:{sequence}".encode()).digest()
            wanted = paint(gaf.frame(sequence, 0), leaf, seed)
            gaf.replace(sequence, 0, wanted)
            if gaf.frame(sequence, 0) != wanted:
                raise ValueError(f"{path}: {sequence} does not read back")
            at = gaf.sequences[sequence] + 40
            slots |= set(range(at, at + 4))
        # Nothing of the file has changed but where the painted sequences look for their picture.
        changed = {i for i, (a, b) in enumerate(zip(original, gaf.data)) if a != b}
        if not changed <= slots:
            raise ValueError(f"{path}: an edit reached another picture")
        parts.append(data(path, bytes(gaf.data)))
    return parts
