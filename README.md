# Christmas mod for btm

A Christmas mod for Total Annihilation, played with [btm](https://github.com/ozgb/btm) 0.2.0 or later.

![A bombing run of presents](preview/match-bombing-run.png)

- Snow that falls and settles, with tracks and footprints in it
- Santa hats on the Commanders and elf hats on everything that builds
- Lights on the trees, metal extractors, solar collectors and wind turbines
- Snowballs for bullets, and presents for bombs and missiles
- "Ho Ho Ho" from the D-Gun, jingles when you click a unit, and sleigh bells in the music
- Stars and trees in place of the selection box
- A new unit for both sides: the Snowman, a small robot tower that throws snowballs

[The trailer](preview/christmas-mod-trailer-small.mp4) shows most of it.

## Two mods

| | What it is | Who needs it |
| --- | --- | --- |
| Christmas (`build.py`) | What you see and hear | Only you: load it with `--client-mod` |
| Snowman (`snowman.py`) | The new unit | Everyone in the match: load it with `--mod-set` |

## Playing

You need your own copy of Total Annihilation and [uv](https://docs.astral.sh/uv/). The mod is made from your game's files.

    BTM=path/to/btm GAME=path/to/totala ./play.sh --size native --fullscreen

`BTM` is btm's source folder, with `playtest` built with `--release --features jit,mods`. `play.sh` builds both mods and
starts the game. To play with a released btm, run `build.py` and `snowman.py`, and give it the digests that they print. Each feature has a switch: `--no-music`, `--no-snow`, `--no-tracks`,
`--no-snowman` and so on, for each name in `FEATURES` in `build.py`.

## Credits

- The game, and the art, sounds and music that the mod is made from: Total Annihilation, by Cavedog Entertainment.
- "Ho Ho Ho": https://www.youtube.com/watch?v=8lFjrAj-vrk
- Sleigh bells: https://www.youtube.com/watch?v=VuaUHJFbtkI
- The trailer's lettering: [Anton](https://github.com/googlefonts/AntonFont), SIL Open Font License.
