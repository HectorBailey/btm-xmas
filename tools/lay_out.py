"""Writes a built mod out as a folder that can be published: mod.json and every file it names.

    uv run tools/lay_out.py DIGEST out/publish/christmas

The folder is laid out as btm-lobby's docs/MOD_AUTHORS.md asks. The bytes are the store's own, so the digest stays the same.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from build import default_store, digest


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("digest", help="the mod's digest, as build.py and snowman.py print it")
    ap.add_argument("folder", type=Path, help="a folder that is empty or not there yet")
    ap.add_argument("--store", type=Path, default=default_store())
    args = ap.parse_args()
    if args.folder.exists() and any(args.folder.iterdir()):
        raise SystemExit(f"{args.folder} is not empty")

    def blob(d: str) -> bytes:
        content = (args.store.expanduser() / "blobs" / d[:2] / d).read_bytes()
        if digest(content) != d:
            raise SystemExit(f"the store's file {d} is damaged")
        return content

    raw = blob(args.digest)
    size = 0
    for part in json.loads(raw)["parts"]:
        name = Path(part.get("path") or part["name"])
        if name.is_absolute() or ".." in name.parts:
            raise SystemExit(f"{name} is outside the folder")
        target = args.folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        content = blob(part["digest"])
        target.write_bytes(content)
        size += len(content)
    args.folder.mkdir(parents=True, exist_ok=True)
    (args.folder / "mod.json").write_bytes(raw)
    print(f"{args.folder}: {size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
