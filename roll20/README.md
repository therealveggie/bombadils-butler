# roll20

The Roll20 Mod script. It runs in the game's Mod script sandbox and only listens to the GM.

| Command | What it does |
| --- | --- |
| `!mood <playlist>` | Fades from the current music to that jukebox playlist, shuffled, until the next command |
| `!mood stop` | Fades out all jukebox music |
| `!next-song` | Fades to another song of the current playlist |
| `!volume up`, `!volume down` | Makes all jukebox music one step louder or quieter |
| `!initiative` | Fades to the combat playlist, clears the turn order, and rolls for the non-player characters on the players' map |
| `!end-combat` | Closes the turn order and fades from the combat playlist to the music from before the fight |
| `!map <name>` | Moves all the players to the map with that name, whatever its capitals |
| `!party` | Puts the token of every player's character on the players' map |

- **Adding a mood:** make a jukebox playlist with a lowercase name of one or more words, other than `stop`, and add it to [`bot/commands.json`](../bot/commands.json) so the bot can pick it. The script needs no change.
- **Replies:** it only whispers to the GM when a command has nothing to work with, such as an unknown playlist or map, or when it waits for a monster's stats. Everything else goes to the Mod script console.
- **Roll20's playlist functions:** `playJukeboxPlaylist` and `stopJukeboxPlaylist` have no effect in the current jukebox, so the script plays the tracks one at a time.
- **Volumes:** a fade starts after 1 second, takes 3 more, and changes the tracks' volume sliders, then puts them back.
- **Louder and quieter:** a step makes every track half as loud again, or takes that away, by moving the sliders of all tracks. So tracks keep their differences, except at the loudest or quietest level, and later music has the new level too. During a fade it is heard as the fade goes on.
- **Playlists started by hand:** a command stops their music, but the jukebox keeps listing the playlist under "Now Playing", because scripts can't change that list.
- **Initiative:** players add their own rolls. A non-player character is one that no player controls. Its token gets a d20 roll plus the `initiative_bonus` from its character sheet, or plus 0 without one. A monster that was just dragged in from the compendium needs about 10 seconds to get its stats, so it joins the turn order later. It never gets them if its sheet is closed too early. Tokens on the GM layer or without a character are left out.
- **Fight music:** the playlists `combat` and `boss`. Another one can be added to `FIGHT_MOODS` in `src/mood.ts`. `!initiative` leaves the `boss` playlist on.
- **End of a fight:** closing the turn order by hand does the same as `!end-combat`. Music picked during the fight keeps playing.
- **Party:** a player's character is one that a player is listed under "Can be edited & controlled by" for. It needs a default token, with a picture from your Roll20 library. The tokens land in a row in the middle, and characters that are already on the map stay where they are.

## Files

The script is written in TypeScript and bundled into one JavaScript file, because Roll20 only runs JavaScript.

- `src/butler.ts`: the main file, which hands each chat command to its own file
- `src/mood.ts`: the `!mood` and `!next-song` commands
- `src/volume.ts`: the `!volume` command
- `src/initiative.ts`: the `!initiative` command
- `src/end-combat.ts`: the `!end-combat` command, and noticing that the turn order was closed
- `src/map.ts`: the `!map` command
- `src/party.ts`: the `!party` command
- `src/characters.ts`: tells players' characters from the others
- `src/chat.ts`: whispers to the GM
- `src/saved-state.ts`: what the script remembers when the sandbox restarts, with a section for each feature
- `src/roll20.d.ts`: types for the parts of Roll20's API that the script uses
- `test/`: tests that run the bundle against a stand-in for Roll20
- `dist/butler.js`: the bundle, which Git ignores

To add a command, give it a file in `src/`, add it to `COMMANDS` in `src/butler.ts` and to [`bot/commands.json`](../bot/commands.json).

## Build and test

Node comes with the Python tools, so [uv](https://docs.astral.sh/uv/) is all you need. In this folder, run this once:

```bash
uv run npm ci
```

After each change, this builds `dist/butler.js`, checks the types and runs the tests:

```bash
uv run npm test
```

## Install

On the game's **Mod (API) Scripts** page, replace the contents of the `butler.js` script with `dist/butler.js` and save.
