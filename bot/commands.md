# Commands

Generated from `commands.json` by `uv run python -m bot.commands`. Don't edit it by hand.

## `mood`

Changes the background music.

- **Use when:** The scene changes to a different mood.

Takes a **type**: The type of mood to set.

### `mood combat`

Plays the combat playlist.

- **Use when:** A fight starts.
- **Makes Haiku check:** "attack", "attacks", "attacking", "ambush", "ambushed", "fight", "battle", "draw your weapons"
- **Examples for Haiku:** "The goblins leap out from behind the trees."

### `mood tavern`

Plays the tavern playlist.

- **Use when:** The party is in an inn, a tavern or a similar cosy place, such as a lodge.
- **Makes Haiku check:** "tavern", "inn", "innkeeper", "bartender", "barkeep", "lodge", "enter", "arrive", "return"
- **Examples for Haiku:** "You push open the door of the inn."

### `mood ambiance`

Plays the ambiance playlist.

- **Use when:** The scene is calm, or the party is exploring.
- **Makes Haiku check:** "travel", "camp", "journey", "road", "forest", "leave", "enter", "arrive", "return", "outside", "plains", "wrap up", "combat is over", "combat's over", "fight is over"
- **Examples for Haiku:** "You follow the river north as the sun sets.", "And we return to the plains."

### `mood stop`

Stops the music.

- **Use when:** The game master wants silence.
- **Sent at once on:** "stop the music", "stop music", "stop playing music", "turn off the music", "turn the music off", "kill the music", "cut the music", "music off", "no more music"
- **Makes Haiku check:** "music"
- **Examples for Haiku:** "Can we have some quiet for this part?"

## `initiative`

Starts the combat music and a new turn order, and rolls for the non-player characters.

- **Use when:** The game master asks for initiative.
- **Sent at once on:** "roll initiative", "rolling initiative", "ruble initiative", "rule initiative", "role initiative", "rural initiative"
- **Makes Haiku check:** "initiative"
- **Examples for Haiku:** "Alright, that's a fight, let's get initiative from everyone."

## `end-combat`

Closes the turn order and goes back to the music from before the fight.

- **Use when:** A fight is over, and the scene doesn't call for a different mood.
- **Makes Haiku check:** "combat", "fight"
- **Examples for Haiku:** "The last goblin falls, and the forest is quiet again."
