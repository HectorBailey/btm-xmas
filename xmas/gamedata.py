"""Reads the game's archives (HAPI files: .hpi, .ufo, .ccx, .gp3) in the order btm mounts them (specs/files.md, section 5).

The first archive that holds a name wins: rev31.gp3, then every .ccx, every .ufo, and at most ten .hpi, each group sorted
with a to z taken as A to Z. A loose file in the game directory comes before them all.
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

CHUNK = 65536
MAX_HPI = 10


class BadArchive(Exception):
    pass


def _lz77(src: bytes, size: int) -> bytes:
    window = bytearray(4096)
    at = 1
    out = bytearray()
    i = 0
    while i < len(src):
        tag = src[i]
        i += 1
        for bit in range(8):
            if not tag >> bit & 1:
                if i >= len(src):
                    return bytes(out)
                b = src[i]
                i += 1
                out.append(b)
                window[at] = b
                at = at + 1 & 0xFFF
            else:
                word = src[i] | src[i + 1] << 8
                i += 2
                pos = word >> 4
                if pos == 0:
                    return bytes(out)
                for _ in range((word & 0xF) + 2):
                    b = window[pos]
                    out.append(b)
                    window[at] = b
                    pos = pos + 1 & 0xFFF
                    at = at + 1 & 0xFFF
        if len(out) > size + 4096:
            raise BadArchive("an LZ77 chunk runs past its size")
    return bytes(out)


class Archive:
    def __init__(self, path: Path):
        self.path = path
        self.raw = path.read_bytes()
        if len(self.raw) < 20 or self.raw[:4] != b"HAPI":
            raise BadArchive(f"{path.name} is not an archive")
        version, dir_size, key, start = struct.unpack_from("<IIII", self.raw, 4)
        if version != 0x00010000:
            raise BadArchive(f"{path.name} has version {version:#x}")
        self.key = ~((key << 2) | (key >> 6)) & 0xFF if key else 0
        self.files: dict[str, tuple[int, int, int]] = {}
        # Offsets in the directory are from the start of the file.
        self.dir = bytes(start) + self._plain(start, dir_size - start)
        self._walk(start, "")

    def _plain(self, at: int, size: int) -> bytes:
        part = self.raw[at : at + size]
        if not self.key:
            return part
        k = self.key
        return bytes(((at + i) ^ k ^ ~b) & 0xFF for i, b in enumerate(part))

    def _name(self, at: int) -> str:
        return self.dir[at : self.dir.index(0, at)].decode("latin-1")

    def _walk(self, at: int, prefix: str) -> None:
        count, entries = struct.unpack_from("<II", self.dir, at)
        for i in range(count):
            name_at, data_at, is_dir = struct.unpack_from("<IIB", self.dir, entries + 9 * i)
            name = prefix + self._name(name_at).lower()
            if is_dir & 1:
                self._walk(data_at, name + "/")
            else:
                self.files.setdefault(name, struct.unpack_from("<IIB", self.dir, data_at))

    def read(self, name: str) -> bytes:
        at, size, method = self.files[name]
        if method == 0:
            return self._plain(at, size)
        chunks = (size + CHUNK - 1) // CHUNK
        sizes = struct.unpack(f"<{chunks}I", self._plain(at, 4 * chunks))
        at += 4 * chunks
        out = bytearray()
        for n in sizes:
            chunk = self._plain(at, n)
            at += n
            if chunk[:4] != b"SQSH":
                raise BadArchive(f"{self.path.name}: {name}: a chunk has no SQSH mark")
            _, how, scrambled, packed, plain, checksum = struct.unpack_from("<BBBIII", chunk, 4)
            body = chunk[19 : 19 + packed]
            if sum(body) & 0xFFFFFFFF != checksum:
                raise BadArchive(f"{self.path.name}: {name}: a chunk's checksum is wrong")
            if scrambled:
                body = bytes(((b - i) ^ i) & 0xFF for i, b in enumerate(body))
            if how == 1:
                body = _lz77(body, plain)
            elif how == 2:
                body = zlib.decompress(body)
            if len(body) != plain:
                raise BadArchive(f"{self.path.name}: {name}: a chunk is {len(body)} bytes, not {plain}")
            out += body
        if len(out) != size:
            raise BadArchive(f"{self.path.name}: {name}: {len(out)} bytes, not {size}")
        return bytes(out)


def fold(name: str) -> str:
    return name.replace("\\", "/").strip("/").lower()


class Namespace:
    def __init__(self, game_dir: Path):
        if not game_dir.is_dir():
            raise SystemExit(f"no game directory at {game_dir} (give it with --game)")
        self.game_dir = game_dir
        listing = sorted((p for p in game_dir.iterdir() if p.is_file()), key=lambda p: p.name.upper())
        groups = [[p for p in listing if p.name.lower() == "rev31.gp3"]]
        groups += [[p for p in listing if p.name.lower().endswith(ext)] for ext in (".ccx", ".ufo", ".hpi")]
        self.archives: list[Archive] = []
        for g, group in enumerate(groups):
            mounted = 0
            for p in group:
                if g == 3 and mounted == MAX_HPI:
                    break
                try:
                    self.archives.append(Archive(p))
                    mounted += 1
                except BadArchive:
                    continue
        if not self.archives:
            raise SystemExit(f"{game_dir} holds no game archives")

    def _loose(self, name: str) -> Path | None:
        at = self.game_dir
        for part in name.split("/"):
            if not at.is_dir():
                return None
            found = [p for p in at.iterdir() if p.name.lower() == part]
            if not found:
                return None
            at = found[0]
        return at if at.is_file() else None

    def where(self, name: str) -> str | None:
        name = fold(name)
        if self._loose(name):
            return "disk"
        return next((a.path.name for a in self.archives if name in a.files), None)

    def read(self, name: str) -> bytes:
        name = fold(name)
        loose = self._loose(name)
        if loose:
            return loose.read_bytes()
        for a in self.archives:
            if name in a.files:
                return a.read(name)
        raise KeyError(name)

    def exists(self, name: str) -> bool:
        return self.where(name) is not None

    def list(self, directory: str) -> list[str]:
        prefix = fold(directory) + "/"
        names = {n[len(prefix) :] for a in self.archives for n in a.files if n.startswith(prefix)}
        return sorted(n for n in names if "/" not in n)
