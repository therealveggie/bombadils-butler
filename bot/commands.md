# Commands

Generated from `commands.json` by `uv run python -m bot.commands`. Don't edit it by hand.

## `mood`

Changes the background music.

- **Use when:** The scene changes to a different mood.

Takes a **type**: The type of mood to set.

### `mood combat`

Plays the combat playlist.

- **Use when:** A fight starts.
- **Makes Haiku check:** "attack", "ambush"
- **Examples for Haiku:** "The goblins leap out from behind the trees."

### `mood tavern`

Plays the tavern playlist.

- **Use when:** The party is in an inn or tavern.
- **Makes Haiku check:** "tavern", "inn"
- **Examples for Haiku:** "You push open the door of the inn."

### `mood ambiance`

Plays the ambiance playlist.

- **Use when:** The scene is calm, or the party is exploring.
- **Makes Haiku check:** "travel", "camp"
- **Examples for Haiku:** "You follow the river north as the sun sets."

### `mood stop`

Stops the music.

- **Use when:** The game master wants silence.
- **Makes Haiku check:** "stop the music"
- **Examples for Haiku:** "Stop the music for a moment."

## `initiative`

Starts the combat music and a new turn order, and rolls for the non-player characters.

- **Use when:** The game master asks for initiative.
- **Sent at once on:** "roll initiative", "rolling initiative"
- **Makes Haiku check:** "initiative"
- **Examples for Haiku:** "Alright, that's a fight, let's get initiative from everyone."

## `map`

Moves all the players to another map.

- **Use when:** The game master says that the party goes to a place, or asks for a map.
- **Makes Haiku check:** "map", "arrive"
- **Examples for Haiku:** "After three days on the road, you arrive in Rivendell."

Takes a **name**: The name of the map in Roll20. Capitals don't matter.

## `party`

Puts every player's token on the map that the players see.

- **Use when:** The game master wants the party on the map.
- **Makes Haiku check:** "party", "tokens"
- **Examples for Haiku:** "Let me put the party on the map."
