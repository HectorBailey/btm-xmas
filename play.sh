#!/bin/sh
# Builds the Christmas mod and starts btm with it. A feature is switched off with --no-NAME, and everything else goes to
# btm-playtest:
#
#     ./play.sh
#     ./play.sh --no-music --fullscreen
#
# The Snowman unit (snowman.py) comes with it, as a mod that every player of a match needs; --no-snowman leaves him out, to play
# with people who don't have him.
#
# GAME is the game directory (~/.rwe/Data) and BTM the btm checkout (../btm).
set -eu
cd "$(dirname "$0")"
game=${GAME:-$HOME/.rwe/Data}
btm=${BTM:-../btm}/playtest/target/release/btm-playtest
[ -x "$btm" ] || { echo "no $btm: build it with --features jit,mods" >&2; exit 1; }
mod=$(uv run build.py --game "$game")
snowman=$(uv run snowman.py --game "$game")
n=$#
while [ "$n" -gt 0 ]; do
  a=$1
  shift
  n=$((n - 1))
  case $a in
  --no-hats|--no-elves|--no-lights|--no-trees|--no-dgun|--no-select|--no-music|--no-snow|--no-settle|--no-presents|--no-snowballs|--no-selection|--no-tracks) set -- "$@" --client-setting "$mod:${a#--no-}=0" ;;
  --no-snowman) snowman= ;;
  *) set -- "$@" "$a" ;;
  esac
done
exec "$btm" --game "$game" ${snowman:+--mod-set "$snowman"} --client-mod "$mod" "$@"
