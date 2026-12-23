#!/bin/sh
# Films scenes into the work folder: shoot.sh SNOWMAN_DIGEST CHRISTMAS_DIGEST SCENE...
# BTM is the btm-playtest to film with, STORE the mod store that holds both mods. Needs about 1 GB for each scene.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
work=${TRAILER_WORK:-$repo/out/trailer}
store=${STORE:-$HOME/.local/share/btm/store}
snowman=$1 christmas=$2
shift 2
mkdir -p "$work"
for i in "$@"; do
  director=$(cd "$repo" && uv run python "$here/director.py" "$store" "$here/scenes/$i.lua")
  rm -rf "$work/c$i"
  mkdir "$work/c$i"
  "$BTM" --game "${TA_DIR:-$HOME/.rwe/Data}" --size 1088x604 --host --players 1 --scenario "$here/scenes/$i.txt" --lan --auto-start \
    --headless --realtime --script "$here/frames.txt" --shots "$work/c$i" --frames 431 --net-out "$work/c$i/net" --mod-store "$store" \
    --mod-set "$snowman" --client-mod "$christmas" --client-mod "$director" >"$work/c$i/log" 2>&1
  echo "scene $i filmed"
done
