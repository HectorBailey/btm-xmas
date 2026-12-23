"""Builds the Christmas mod from the player's own game files and puts it in a btm mod store.

    uv run build.py --game ~/.rwe/Data

It prints the mod's digest, which btm-playtest takes as --mod-set. The Snowman is a new unit, so everyone in a match needs the
mod; built with --skip snowman it only changes what one player sees and hears, and is a --client-mod. Every other feature has
a switch of its own for each player: --client-setting DIGEST:music=0, or the game's mod menu (F10) for those made of scripts
alone. play.sh builds the mod and starts the game with it.

With --shareable the mod has only the features that hold none of the game's own models, sounds or pictures. That is the one in
christmas/, which btm-lobby finds. With --extras it has only the others, as a --client-mod to play beside that one: lobby.sh
does so. The files of the whole mod are edits of the game's own, and are never committed.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
import sys
from collections.abc import Callable
from pathlib import Path

from xmas.context import Context, Part

NAME = "Christmas"
VERSION = "1.0"
# In load order of the parts, each with the name of its switch, which players see in the mod menu: those that the menu can
# change during a match first. A feature that fails stops the build unless --skip names it.
FEATURES = {
    "snow": "falling_snow",
    "settle": "snow_on_the_ground",
    "tracks": "tracks_in_the_snow",
    "nano": "red_and_green_nano_spray",
    "selection": "stars_and_trees_on_selected",
    "presents": "presents_for_bombs",
    "dgun": "ho_ho_ho",
    "hats": "santa_hats",
    "elves": "elf_hats",
    "lights": "lights_on_buildings",
    "trees": "lights_on_trees",
    "snowballs": "snowballs",
    "select": "jingles",
    "music": "music",
    "snowman": "",
}
SHAREABLE = ("snow", "settle", "tracks", "nano", "selection", "presents", "dgun", "snowman")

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


def manifest(name: str, features: dict[str, list[Part]], new: Callable[[str], bool]) -> bytes:
    """The Snowman's parts are the match's, and he has no switch. Every other part is unsynced, so that it never reaches the
    simulation, and is used when its feature's switch is on. A file that is new to the game is there in any case, as nothing
    but the feature uses it: the mod menu can't change a switch that a data part hangs on during a match."""
    entries = []
    seen = set()
    for feature, p in ((f, p) for f, parts in features.items() for p in parts):
        switch = FEATURES[feature]
        unsynced = {"synced": False, "when": switch} if switch else {}
        if p.kind == "data":
            if switch and new(p.path):
                del unsynced["when"]
            if switch and fold(p.path).endswith(SHARED):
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
    switches = [{"name": FEATURES[f], "type": "bool", "default": True, "scope": "client"} for f in features if FEATURES[f]]
    doc = {"format": 1, "name": name, "version": VERSION, "parts": entries, "settings": switches}
    if any(e["kind"] == "lua" for e in entries):
        doc["requires"] = {"client_lua": 1}
    return (json.dumps(doc, indent=1) + "\n").encode()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game", type=Path, default=Path(os.environ.get("TA_DIR", Path.home() / ".ta")), help="the game directory")
    ap.add_argument("--store", type=Path, default=default_store(), help="the mod store to write to")
    ap.add_argument("--only", action="append", default=[], help="build only this feature (may repeat)")
    ap.add_argument("--skip", action="append", default=[], help="leave this feature out (may repeat)")
    which = ap.add_mutually_exclusive_group()
    which.add_argument("--shareable", action="store_true", help="only the features that hold none of the game's own files")
    which.add_argument("--extras", action="store_true", help="only the features that --shareable leaves out")
    ap.add_argument("--out", type=Path, help="also write every data part as a plain file under this folder, to look at")
    args = ap.parse_args()

    ctx = Context(game_dir=args.game.expanduser(), cache_dir=Path(__file__).parent / ".cache", options={"shareable": args.shareable})
    ctx.cache_dir.mkdir(exist_ok=True)
    names = [f for f in FEATURES if (not args.only or f in args.only) and f not in args.skip and not (args.shareable and f not in SHAREABLE or args.extras and f in SHAREABLE)]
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
    print(put(store, manifest(f"{NAME} extras" if args.extras else NAME, features, lambda path: not ctx.exists(path))))


if __name__ == "__main__":
    main()
