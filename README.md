# Christmas mod for btm

A Christmas mod for Total Annihilation, played with [btm](https://github.com/ozgb/btm) 0.2.0 or later.

![A bombing run of presents](preview/match-bombing-run.png)

- Falling snow, and if you switch it on, snow that settles on the ground with tracks and footprints in it
- Santa hats on the Commanders and elf hats on everything that builds
- Lights on the trees, metal extractors, solar collectors and wind turbines
- Snowballs for bullets, and presents for bombs and missiles
- "Ho Ho Ho" from the D-Gun, jingles when you click a unit, and sleigh bells in the music
- Stars and trees in place of the selection box
- A new unit for both sides: the Snowman, a small robot tower that throws snowballs

[The trailer](preview/christmas-mod-trailer-small.mp4) shows most of it.

## Playing it

You need your own copy of Total Annihilation. Everyone in the match needs the same version of the mod, as it adds a unit.

- With [btm-lobby](https://github.com/ozgb/btm-lobby): find "Christmas" under Mods and add it to the room.
- By hand: load the [`christmas/`](christmas) folder as btm's
  [user guide](https://github.com/ozgb/btm/blob/v0.2.0/USER_GUIDE.md#loading-a-mod) says, with `--mod-set`.

To build the mod from its source you need [uv](https://docs.astral.sh/uv/):

    uv run build.py --game path/to/totala

It puts the mod in btm's mod store and prints its digest. `play.sh` does that and starts a btm that was built from source, and
`tools/release.sh` makes a new version in `christmas/` and pushes it.

## Switching features off

Everything is on to begin with except the snow on the ground, which the mod menu switches on.

**F10** in a match opens btm's mod menu. The snow, the tracks, the nano spray and the stars and trees change at once. The others
swap files of the game, so they are set before it starts, for example:

    btm-playtest --mod-set DIGEST --client-setting DIGEST:ho_ho_ho=0

`play.sh` has short names for them, such as `--no-music`. The switches are each player's own. The Snowman has none, as he is
part of the match: `build.py --skip snowman` makes a mod without him, for `--client-mod`, which others needn't have.

## Credits

- The game, and the art, sounds and music that the mod is made from: Total Annihilation, by Cavedog Entertainment. The
  Snowman's definition and his bullets start from the game's own, and his build picture shows its textures.
- "Ho Ho Ho": https://www.youtube.com/watch?v=8lFjrAj-vrk
- Sleigh bells: https://www.youtube.com/watch?v=VuaUHJFbtkI
- The trailer's lettering: [Anton](https://github.com/googlefonts/AntonFont), SIL Open Font License.
