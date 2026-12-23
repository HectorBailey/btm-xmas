#!/bin/sh
# Starts btm-lobby so that its matches have the whole Christmas mod for this player. The room's own mod is the shareable one, which
# everyone downloads; the hats, lights, snowballs, jingles and music are built here from the player's own game, and are loaded
# beside it as a client mod, which the others in the room needn't have.
#
#     ./lobby.sh
#
# GAME is the game directory (~/.rwe/Data) and LOBBY the btm-lobby program.
set -eu
cd "$(dirname "$0")"
extras=$(uv run build.py --game "${GAME:-$HOME/.rwe/Data}" --extras)
export BTM_LOBBY_EXTRA_ARGS="--client-mod $extras ${BTM_LOBBY_EXTRA_ARGS:-}"
exec "${LOBBY:-$HOME/.cache/btm-lobby-build/release/btm-lobby}" "$@"
