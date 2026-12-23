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

## Playing it

Everyone in the match needs the same mod, as it adds a unit. There are two versions:

| | What it has | How to get it |
| --- | --- | --- |
| Shareable, in [`christmas/`](christmas) | Snow, tracks, nano spray, stars and trees, presents, "Ho Ho Ho" and the Snowman | [btm-lobby](https://github.com/ozgb/btm-lobby), or by hand as btm's [user guide](https://github.com/ozgb/btm/blob/v0.2.0/USER_GUIDE.md#loading-a-mod) says, with `--mod-set` |
| Whole | All of the above | Built from your own copy of the game, below |

To build the whole mod you need [uv](https://docs.astral.sh/uv/) and Total Annihilation:

    uv run build.py --game path/to/totala

It puts the mod in btm's mod store and prints the digest to give to `--mod-set`. `play.sh` does that and starts a btm that was
built from source.

## The whole mod in a lobby room

A room's mod is the shareable one, which everyone downloads. The rest is only looks and sounds, so each player can add it for
themselves, whatever the others have:

    LOBBY=path/to/btm-lobby GAME=path/to/totala ./lobby.sh

It builds the hats, lights, snowballs, jingles and music from your game, and starts btm-lobby so that its matches load them. To do
it by hand, give btm the digest that `build.py --extras` prints, as a `--client-mod`.

## Switching features off

**F10** in a match opens btm's mod menu. The snow, the tracks, the nano spray and the stars and trees change at once. The others
swap files of the game, so they are set before it starts, for example:

    btm-playtest --mod-set DIGEST --client-setting DIGEST:ho_ho_ho=0

`play.sh` has short names for them, such as `--no-music`. The switches are each player's own. The Snowman has none, as he is
part of the match: `build.py --skip snowman` makes a mod without him, for `--client-mod`, which others needn't have.

## Credits

- The game, and the art, sounds and music that the whole mod is made from: Total Annihilation, by Cavedog Entertainment. The
  Snowman's definition and his bullets start from the game's own, and his build picture shows its textures.
- "Ho Ho Ho": https://www.youtube.com/watch?v=8lFjrAj-vrk
- Sleigh bells: https://www.youtube.com/watch?v=VuaUHJFbtkI
- The trailer's lettering: [Anton](https://github.com/googlefonts/AntonFont), SIL Open Font License.
