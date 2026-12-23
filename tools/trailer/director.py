"""Puts a scene's script in a mod store as a client mod, which gives the orders and moves the camera, and prints its digest."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from build import put

store = Path(sys.argv[1])
script = put(store, Path(sys.argv[2]).read_bytes())
part = {"kind": "lua", "digest": script, "name": "director.lua", "synced": False}
print(put(store, json.dumps({"format": 1, "name": "Director", "version": "1", "requires": {"client_lua": 1}, "parts": [part]}).encode()))
