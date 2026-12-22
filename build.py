"""Builds the Christmas mod from the player's own game files and puts it in a btm mod store.

    uv run build.py --game ~/.rwe/Data

It makes two mods and prints a line for each, its digest and its name: "Christmas", and "Christmas music", which is apart
so that a player can leave it out and keep the game's own tracks. btm-playtest takes the digests, joined by a comma, as
--mod-set. The mods' files are made here and never committed:
they are edits of the game's own models, sounds and music.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
import sys
from pathlib import Path

from xmas.context import Context, Part

NAME = "Christmas"
# The features that are mods of their own, and those mods' names.
APART = {"music": "Christmas music"}
VERSION = "0.1"
# In load order of the parts. A feature that fails stops the build unless --skip names it.
FEATURES = ["hats", "elves", "lights", "trees", "presents", "dgun", "select", "music", "snow"]


def default_store() -> Path:
    env = os.environ.get("BTM_MOD_STORE")
    if env:
        return Path(env)
    data = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local/share")
    return Path(data) / "btm" / "store"


def digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def put(store: Path, content: bytes) -> str:
    """Writes a file into the store under its digest (specs/mods.md, section 4.2) and returns the digest."""
    d = digest(content)
    target = store / "blobs" / d[:2] / d
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = store / f".tmp-{os.getpid()}-{d}"
        tmp.write_bytes(content)
        tmp.replace(target)
    return d


def fold(path: str) -> str:
    return path.replace("\\", "/").upper()


def manifest(name: str, parts: list[Part]) -> bytes:
    entries = []
    seen = set()
    for p in parts:
        if p.kind == "data":
            if fold(p.path) in seen:
                raise SystemExit(f"two features both make {p.path}")
            seen.add(fold(p.path))
            entries.append({"kind": "data", "digest": digest(p.data), "path": p.path})
        elif p.kind == "lua":
            entry = {"kind": "lua", "digest": digest(p.data), "name": p.name}
            if not p.synced:
                entry["synced"] = False
            entries.append(entry)
        else:
            raise SystemExit(f"unknown part kind {p.kind}")
    if len(entries) > 4096:
        raise SystemExit(f"{len(entries)} parts, and a mod holds at most 4096")
    doc = {"format": 1, "name": name, "version": VERSION, "parts": entries}
    if any(p.kind == "lua" for p in parts):
        doc["requires"] = {"lua": 1}
    return (json.dumps(doc, indent=1) + "\n").encode()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game", type=Path, default=Path(os.environ.get("TA_DIR", Path.home() / ".ta")), help="the game directory")
    ap.add_argument("--store", type=Path, default=default_store(), help="the mod store to write to")
    ap.add_argument("--only", action="append", default=[], help="build only this feature (may repeat)")
    ap.add_argument("--skip", action="append", default=[], help="leave this feature out (may repeat)")
    ap.add_argument("--out", type=Path, help="also write every data part as a plain file under this folder, to look at")
    args = ap.parse_args()

    ctx = Context(game_dir=args.game.expanduser(), cache_dir=Path(__file__).parent / ".cache")
    ctx.cache_dir.mkdir(exist_ok=True)
    names = [f for f in FEATURES if (not args.only or f in args.only) and f not in args.skip]
    mods: dict[str, list[Part]] = {}
    for name in names:
        feature = importlib.import_module(f"xmas.features.{name}")
        made = feature.build(ctx)
        size = sum(len(p.data) for p in made)
        print(f"{name}: {len(made)} files, {size / 1e6:.1f} MB", file=sys.stderr)
        mods.setdefault(APART.get(name, NAME), []).extend(made)

    store = args.store.expanduser()
    for p in (p for parts in mods.values() for p in parts):
        put(store, p.data)
        if args.out and p.kind == "data":
            target = args.out / p.path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(p.data)
    print(f"store: {store}", file=sys.stderr)
    for name, parts in mods.items():
        print(put(store, manifest(name, parts)), name)


if __name__ == "__main__":
    main()
