"""Builds the Christmas mod from the player's own game files and puts it in a btm mod store.

    uv run build.py --game ~/.rwe/Data

It prints the mod's digest, which btm-playtest takes as --client-mod: the mod only changes what one player sees and hears, so
each player of a match may have it or not. Every feature has a switch of its own (--client-setting DIGEST:music=0 keeps the
game's own tracks). play.sh builds the mod and starts the game with it. The mod's files are made here and never committed:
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
VERSION = "0.1"
# In load order of the parts. A feature that fails stops the build unless --skip names it.
FEATURES = ["hats", "elves", "lights", "trees", "presents", "snowballs", "dgun", "select", "music", "snow", "settle", "tracks", "selection"]

# The game and its display each number the units, sounds and more from these, and must read the same ones (btm's specs/mods.md, 2).
SHARED = (".TDF", ".FBI", ".COB", ".OTA", ".TNT")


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


def manifest(features: dict[str, list[Part]]) -> bytes:
    """Every part is unsynced, so that no file reaches the simulation, and is used when its feature's switch is on."""
    entries = []
    seen = set()
    for feature, p in ((f, p) for f, parts in features.items() for p in parts):
        unsynced = {"synced": False, "when": feature}
        if p.kind == "data":
            if fold(p.path).endswith(SHARED):
                raise SystemExit(f"{feature} makes {p.path}, a definition file, which no client mod may change")
            if fold(p.path) in seen:
                raise SystemExit(f"two features both make {p.path}")
            seen.add(fold(p.path))
            entries.append({"kind": "data", "digest": digest(p.data), "path": p.path, **unsynced})
        elif p.kind == "lua":
            if p.synced:
                raise SystemExit(f"the script {p.name} is synced, and this mod is each player's own")
            entries.append({"kind": "lua", "digest": digest(p.data), "name": p.name, **unsynced})
        else:
            raise SystemExit(f"unknown part kind {p.kind}")
    if len(entries) > 4096:
        raise SystemExit(f"{len(entries)} parts, and a mod holds at most 4096")
    switches = [{"name": f, "type": "bool", "default": True, "scope": "client"} for f in features]
    doc = {"format": 1, "name": NAME, "version": VERSION, "parts": entries, "settings": switches}
    if any(e["kind"] == "lua" for e in entries):
        doc["requires"] = {"client_lua": 1}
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
    features: dict[str, list[Part]] = {}
    for name in names:
        feature = importlib.import_module(f"xmas.features.{name}")
        made = feature.build(ctx)
        size = sum(len(p.data) for p in made)
        print(f"{name}: {len(made)} files, {size / 1e6:.1f} MB", file=sys.stderr)
        features[name] = made

    store = args.store.expanduser()
    for p in (p for parts in features.values() for p in parts):
        put(store, p.data)
        if args.out and p.kind == "data":
            target = args.out / p.path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(p.data)
    print(f"store: {store}", file=sys.stderr)
    print(put(store, manifest(features)))


if __name__ == "__main__":
    main()
