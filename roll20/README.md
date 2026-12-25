# roll20

`butler.js` is the Roll20 Mod script that switches the music. It runs in the game's Mod script sandbox and only listens to the GM.

| Command | What it does |
| --- | --- |
| `!mood <playlist>` | Fades from the current music to that jukebox playlist, shuffled, until the next command |
| `!mood stop` | Fades out all jukebox music |

- **Adding a mood:** make a jukebox playlist with a lowercase name of one or more words, other than `stop`, and add it to [`bot/commands.json`](../bot/commands.json) so the bot can pick it. The script needs no change.
- **Replies:** it only whispers to the GM when there is no such playlist. Everything else goes to the Mod script console.
- **Roll20's playlist functions:** `playJukeboxPlaylist` and `stopJukeboxPlaylist` have no effect in the current jukebox, so the script plays the tracks one at a time.
- **Volumes:** a fade starts after 1 second, takes 3 more, and changes the tracks' volume sliders, then puts them back.
- **Playlists started by hand:** a command stops their music, but the jukebox keeps listing the playlist under "Now Playing", because scripts can't change that list.

## Install

On the game's **Mod (API) Scripts** page, paste `butler.js` into a script and save.

## Test

The tests use a stand-in for Roll20. In the repo root, run:

```bash
uvx --from nodejs-wheel node --test 'roll20/*.test.js'
```
