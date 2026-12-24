#!/bin/sh
# Builds the Christmas mod and starts btm with it. A feature is switched off with --no-NAME, and everything else goes to
# btm-playtest:
#
#     ./play.sh
#     ./play.sh --no-music --fullscreen
#
# Snow on the ground is off unless --settle switches it on.
#
# Everyone in a match needs the same mod, as it has a new unit, the Snowman; --no-snowman leaves him out, to play with people
# who don't have the mod. In a match, F10 opens btm's mod menu, which switches the snow, tracks, nano spray and selection.
#
# GAME is the game directory (~/.rwe/Data) and BTM the btm checkout (../btm).
set -eu
cd "$(dirname "$0")"
game=${GAME:-$HOME/.rwe/Data}
btm=${BTM:-../btm}/playtest/target/release/btm-playtest
[ -x "$btm" ] || { echo "no $btm: build it with --features jit,mods" >&2; exit 1; }
skip= kind=--mod-set
for a in "$@"; do
  [ "$a" = --no-snowman ] && skip="--skip snowman" kind=--client-mod
done
# shellcheck disable=SC2086
mod=$(uv run build.py --game "$game" $skip)
n=$#
while [ "$n" -gt 0 ]; do
  a=$1
  shift
  n=$((n - 1))
  case $a in
  --no-snowman) continue ;;
  --no-snow) a=falling_snow ;;
  --settle) set -- "$@" --client-setting "$mod:snow_on_the_ground=1"; continue ;;
  --no-tracks) a=tracks_in_the_snow ;;
  --no-nano) a=red_and_green_nano_spray ;;
  --no-selection) a=stars_and_trees_on_selected ;;
  --no-presents) a=presents_for_bombs ;;
  --no-dgun) a=ho_ho_ho ;;
  --no-hats) a=santa_hats ;;
  --no-elves) a=elf_hats ;;
  --no-lights) a=lights_on_buildings ;;
  --no-trees) a=lights_on_trees ;;
  --no-snowballs) a=snowballs ;;
  --no-select) a=jingles ;;
  --no-music) a=music ;;
  *) set -- "$@" "$a"; continue ;;
  esac
  set -- "$@" --client-setting "$mod:$a=0"
done
exec "$btm" --game "$game" "$kind" "$mod" "$@"
