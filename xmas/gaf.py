"""Reads the game's GAF pictures and puts edited frames in them (the layout: specs/presentation-battle.md of btm, 4.B.2).

An edit appends a new frame record and its pixels to the end of the file and points one place of one sequence's frame
table at it. Every other byte stays where it was, so every other picture, origin, duration and name is untouched.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

Pixels = list[list[int | None]]  # rows of palette indices, None where the picture is transparent


@dataclass
class Frame:
    x: int  # the origin, from the top left corner
    y: int
    key: int  # the transparent index
    pixels: Pixels

    @property
    def width(self) -> int:
        return len(self.pixels[0])

    @property
    def height(self) -> int:
        return len(self.pixels)


class Gaf:
    def __init__(self, data: bytes):
        self.data = bytearray(data)
        self.sequences: dict[str, int] = {}  # each name in lower case, and its record; the first of a name wins
        count = struct.unpack_from("<I", data, 4)[0] & 0xFFFF
        for at in struct.unpack_from(f"<{count}I", data, 12):
            name = bytes(data[at + 8 : at + 40]).split(b"\0")[0].decode("latin-1").lower()
            self.sequences.setdefault(name, at)

    def count(self, sequence: str) -> int:
        return struct.unpack_from("<H", self.data, self.sequences[sequence.lower()])[0]

    def _slot(self, sequence: str, number: int) -> int:
        if not 0 <= number < self.count(sequence):
            raise IndexError(f"{sequence} has no frame {number}")
        return self.sequences[sequence.lower()] + 40 + 8 * number

    def frame(self, sequence: str, number: int) -> Frame:
        at = struct.unpack_from("<I", self.data, self._slot(sequence, number))[0]
        width, height, x, y, key, packed, layers = struct.unpack_from("<HHhhBBB", self.data, at)
        if layers or packed != 1:
            raise ValueError(f"{sequence}:{number} is not a plain packed picture")
        at = struct.unpack_from("<I", self.data, at + 16)[0]
        pixels: Pixels = []
        for _ in range(height):
            size = struct.unpack_from("<H", self.data, at)[0]
            line, at = self.data[at + 2 : at + 2 + size], at + 2 + size
            row: list[int | None] = []
            i = 0
            while i < len(line) and len(row) < width:
                code = line[i]
                i += 1
                if code & 1:
                    row += [None] * (code >> 1)
                elif code & 2:
                    row += [line[i]] * ((code >> 2) + 1)
                    i += 1
                else:
                    n = (code >> 2) + 1
                    row += line[i : i + n]
                    i += n
            pixels.append((row + [None] * width)[:width])
        return Frame(x, y, key, pixels)

    def replace(self, sequence: str, number: int, frame: Frame) -> None:
        slot = self._slot(sequence, number)
        old = struct.unpack_from("<I", self.data, slot)[0]
        record = bytearray(self.data[old : old + 24])
        self.data.extend(bytes(-len(self.data) % 4))
        at = len(self.data)
        struct.pack_into("<HHhhB", record, 0, frame.width, frame.height, frame.x, frame.y, frame.key)
        struct.pack_into("<I", record, 16, at + 24)
        self.data += record + b"".join(_pack(row) for row in frame.pixels)
        struct.pack_into("<I", self.data, slot, at)


def _pack(row: list[int | None]) -> bytes:
    out = bytearray()
    i = 0

    def run(at: int) -> int:
        end = at
        while end < len(row) and row[end] == row[at]:
            end += 1
        return end - at

    while i < len(row):
        n = run(i)
        if row[i] is None:
            while n:
                out.append(min(n, 127) << 1 | 1)
                i += min(n, 127)
                n -= min(n, 127)
        elif n >= 3:
            n = min(n, 64)
            out += bytes(((n - 1) << 2 | 2, row[i]))
            i += n
        else:
            start = i
            while i < len(row) and i - start < 64 and row[i] is not None and run(i) < 3:
                i += 1
            out.append((i - start - 1) << 2)
            out += bytes(row[start:i])
    return struct.pack("<H", len(out)) + bytes(out)
