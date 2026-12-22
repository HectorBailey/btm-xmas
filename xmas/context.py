"""What every feature of the mod is given, and what it gives back.

A feature is a module in xmas/features/ with one function:

    def build(ctx: Context) -> list[Part]

It reads the player's own game files through ctx and returns the files the mod adds or replaces. Nothing a feature
returns is committed: the build writes it to the mod store.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Part:
    """One file of the mod (specs/mods.md of btm, section 2, "A part")."""

    kind: str  # "data" or "lua"
    data: bytes
    # kind "data": where the file sits in the game's namespace, with "/" between components, as "objects3d/armcom.3do"
    path: str = ""
    # kind "lua": the script's name, as "snow.lua", and whether it is synced
    name: str = ""
    synced: bool = True


def data(path: str, content: bytes) -> Part:
    return Part(kind="data", data=bytes(content), path=path)


def lua(name: str, text: str | bytes, synced: bool = True) -> Part:
    content = text.encode() if isinstance(text, str) else bytes(text)
    return Part(kind="lua", data=content, name=name, synced=synced)


@dataclass
class Context:
    """The player's game directory, read as the game reads it."""

    game_dir: Path
    # Where features may keep files that are slow to make (decoded music, say), keyed by their inputs' digests.
    cache_dir: Path
    # What the command line switched on or off, for features with choices.
    options: dict = field(default_factory=dict)
    _files: object = None

    def _namespace(self):
        if self._files is None:
            from . import gamedata

            self._files = gamedata.Namespace(self.game_dir)
        return self._files

    def read(self, path: str) -> bytes:
        """The bytes of a file of the game's data, by its name in the game's namespace ("gamedata/sound.tdf",
        "objects3d/armcom.3do"), whatever its case and whichever archive holds it. KeyError when there is none."""
        return self._namespace().read(path)

    def exists(self, path: str) -> bool:
        return self._namespace().exists(path)

    def list(self, directory: str) -> list[str]:
        """The names of the files in a directory of the namespace ("weapons"), without the directory, in lower case."""
        return self._namespace().list(directory)

    def loose(self, relative: str) -> Path:
        """A file that sits loose in the game directory and in no archive, as music/0.mp3."""
        return self.game_dir / relative
