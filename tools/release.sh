#!/bin/sh
# Makes a new version of the shareable mod, pushes it, and prints the link to publish in btm-lobby:
#
#     tools/release.sh 1.1
#
# Commit other changes first. Publish the link with the same mod id as before. Old versions stay in the history, where the lobby
# still finds them, so never rewrite it.
set -eu
cd "$(dirname "$0")/.."
version=${1:?usage: tools/release.sh VERSION}
case $version in *[!0-9.]*) echo "a version is digits and dots, as 1.1" >&2; exit 1 ;; esac
[ -z "$(git status --porcelain)" ] || { echo "commit your other changes first" >&2; exit 1; }
grep -q "^VERSION = \"$version\"\$" build.py && { echo "$version is the version now; give a higher one" >&2; exit 1; }
sed -i "s/^VERSION = .*/VERSION = \"$version\"/" build.py
digest=$(uv run build.py --game "${GAME:-$HOME/.rwe/Data}" --shareable)
new=$(mktemp -d)
uv run tools/lay_out.py "$digest" "$new/christmas" >&2
rm -r christmas
mv "$new/christmas" christmas
rmdir "$new"
git add -A build.py christmas
git commit -q -m "Bump: Christmas mod to $version"
git push -q
echo "https://raw.githubusercontent.com/HectorBailey/btm-xmas/$(git rev-parse HEAD)/christmas/mod.json"
