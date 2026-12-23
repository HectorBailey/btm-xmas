#!/bin/sh
# Mixes the sound and renders the trailer in eight pieces at once: render.sh OUT.mp4
set -eu
here=$(cd "$(dirname "$0")" && pwd)
export TRAILER_WORK="${TRAILER_WORK:-$here/../../out/trailer}" OMP_NUM_THREADS=1
w=$TRAILER_WORK
edit() { uv run --project "$here/../.." --with pillow python "$here/edit.py" "$@"; }
edit x sound
for k in 0 1 2 3 4 5 6 7; do edit "$w/part$k.mp4" $k 8 >/dev/null & done
wait
for k in 0 1 2 3 4 5 6 7; do echo "file part$k.mp4"; done >"$w/parts.txt"
ffmpeg -loglevel error -y -f concat -i "$w/parts.txt" -i "$w/mix.wav" -c:v copy -c:a aac -b:a 224k -movflags +faststart -shortest "$1"
rm -f "$w"/part?.mp4
