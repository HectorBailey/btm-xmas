# The trailer

`preview/christmas-mod-trailer.mp4` is cut from real matches: `scenes/N.txt` sets a match up, and `scenes/N.lua` gives the
orders and moves the camera. Everything is made in a work folder, `out/trailer` or `TRAILER_WORK`.

1. Build both mods (`build.py`, `snowman.py`) and note their digests. For snow that lies deep from the start, as in the
   trailer, first lower `LONG` in `xmas/settle.lua` for this build only.
2. Film: `BTM=path/to/btm-playtest ./shoot.sh SNOWMAN_DIGEST CHRISTMAS_DIGEST 1 2 3 4 5 6 7 9`.
3. The mod's sounds: `uv run build.py --game DIR --out out/trailer/snd`.
4. The music: `uv run tools/preview_music.py 4 out/trailer/music.wav --from 17.914 --seconds 42`.
5. Cut: `./render.sh OUT.mp4`. The shots, words and times are at the top of `edit.py`.

The lettering is Anton, under the SIL Open Font License (`font/OFL.txt`).
