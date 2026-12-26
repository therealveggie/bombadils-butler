# Commands

Generated from `commands.json` by `uv run python -m bot.commands`. Don't edit it by hand.

## `mood`

Changes the background music.

- **Use when:** The scene changes to a different mood.

Takes a **type**: The type of mood to set.

### `mood combat`

Plays the combat playlist.

- **Use when:** Enemies attack in the story, and the game master hasn't announced a fight or asked for initiative yet.
- **Makes Haiku check:** "attack", "attacks", "attacking", "ambush", "ambushed", "fight", "battle", "draw your weapons"
- **Examples for Haiku:** "The goblins leap out from behind the trees."

### `mood tavern`

Plays the tavern playlist.

- **Use when:** The party is inside an inn, a tavern or a similar cosy place, such as a lodge. A town, its gate or its streets are not enough.
- **Makes Haiku check:** "tavern", "inn", "innkeeper", "bartender", "barkeep", "lodge", "enter", "arrive", "return"
- **Examples for Haiku:** "You push open the door of the inn."

### `mood ambiance`

Plays the ambiance playlist.

- **Use when:** The scene is calm and none of the other moods fits, or it isn't clear yet where the party is.
- **Makes Haiku check:** "leave", "outside", "wrap up", "combat is over", "combat's over", "fight is over"
- **Examples for Haiku:** "So you all get up and leave."

### `mood boss`

Plays the boss fight playlist.

- **Use when:** A fight starts against a major villain or a very powerful monster, such as a dragon.
- **Makes Haiku check:** "boss", "dragon"
- **Examples for Haiku:** "The lich rises from his throne and raises his staff at you."

### `mood woods`

Plays calm music for the outdoors.

- **Use when:** The party travels or explores outdoors, such as on a road, in a forest or in the mountains, and is not in danger.
- **Makes Haiku check:** "woods", "forest", "travel", "journey", "road", "camp", "plains", "mountains", "leave", "return", "outside"
- **Examples for Haiku:** "You follow the river north as the sun sets.", "And we return to the plains.", "You leave the city through the north gate."

### `mood mine`

Plays dark, tense music.

- **Use when:** The party is in a mine, a cave, a dungeon or another dark or tense place, or is sneaking.
- **Makes Haiku check:** "mine", "cave", "dungeon", "crypt", "tunnel", "sneak", "enter"
- **Examples for Haiku:** "You climb down into the dark."

### `mood town`

Plays music for towns.

- **Use when:** The party walks through a town, a city or a market, and isn't inside an inn.
- **Makes Haiku check:** "town", "city", "village", "market", "bazaar", "street", "streets", "enter", "arrive"
- **Examples for Haiku:** "You walk past the stalls on the market square."

### `mood epic`

Plays grand music.

- **Use when:** A big moment in the story outside a fight, such as a grand arrival, a reveal or a great victory. Winning an ordinary fight is not enough.
- **Examples for Haiku:** "The clouds part, and below you lies the lost city of the giants."

### `mood solemn`

Plays sad, quiet music.

- **Use when:** A sad or quiet moment, such as the death of a friend, a funeral or a farewell.
- **Makes Haiku check:** "funeral", "grave", "farewell"
- **Examples for Haiku:** "You lay him to rest under the old oak."

### `mood cyberpunk`

Plays cyberpunk music. It never fits the middle ages.

- **Use when:** The game master clearly asks for cyberpunk music, or the scene is clearly science fiction.
- **Makes Haiku check:** "cyberpunk"
- **Examples for Haiku:** "Neon signs flicker over the wet street, and a drone follows you."

### `mood stop`

Stops the music.

- **Use when:** The game master wants silence.
- **Sent at once on:** "stop the music", "stop music", "stop playing music", "turn off the music", "turn the music off", "kill the music", "cut the music", "music off", "no more music"
- **Makes Haiku check:** "music"
- **Examples for Haiku:** "Can we have some quiet for this part?"

## `next-song`

Skips to another song of the playlist that is on, so the mood stays the same.

- **Use when:** The game master asks for another song. Songs in the story don't count.
- **Sent at once on:** "next song", "next track", "skip this song", "skip the song", "skip this track", "skip song", "play another song", "change the song"
- **Makes Haiku check:** "song", "music"
- **Examples for Haiku:** "This one doesn't fit, can we get a different song?"

## `volume`

Makes the music louder or quieter.

- **Use when:** The game master asks for it. Loud or quiet things in the story don't count.

Takes a **direction**: Which way to change the volume, by one step.

### `volume up`

Makes the music louder.

- **Use when:** The game master asks for louder music, or can't hear it.
- **Sent at once on:** "turn up the music", "turn the music up", "music up", "turn up the volume", "turn the volume up", "volume up", "make the music louder", "louder music"
- **Makes Haiku check:** "music", "volume", "louder", "turn it up"
- **Examples for Haiku:** "Can we get that a bit louder?"

### `volume down`

Makes the music quieter, but doesn't stop it.

- **Use when:** The game master asks for quieter music, or says it is too loud.
- **Sent at once on:** "turn down the music", "turn the music down", "music down", "turn down the volume", "turn the volume down", "volume down", "make the music quieter", "quieter music"
- **Makes Haiku check:** "music", "volume", "quieter", "too loud", "turn it down"
- **Examples for Haiku:** "The music's a bit much, I can't hear anyone."

## `initiative`

Starts the combat music and a new turn order, and rolls for the non-player characters.

- **Use when:** The game master calls for initiative, or says that a fight or combat starts. A question about an initiative bonus or rule doesn't count.
- **Sent at once on:** "roll initiative", "rolling initiative", "ruble initiative", "rule initiative", "role initiative", "rural initiative"
- **Makes Haiku check:** "initiative", "turn order", "combat", "fight", "battle"
- **Examples for Haiku:** "Alright, that's a fight, let's get initiative from everyone.", "All right, let's enter combat."

## `end-combat`

Closes the turn order and goes back to the music from before the fight.

- **Use when:** A fight is over.
- **Makes Haiku check:** "end combat", "end of combat", "combat is over", "fight is over", "last of them", "last one"
- **Examples for Haiku:** "And that was the last of them.", "Now we end combat."

## `map`

Moves all the players to another map.

- **Use when:** The game master clearly asks to change the map or move the players to it. A new place in the story alone is not enough.
- **Makes Haiku check:** "map", "move everyone", "bring everyone", "take everyone"
- **Examples for Haiku:** "Let's switch to the Rivendell map.", "Okay, moving everyone over to the old mine."

Takes a **name**: The name of the map in Roll20. Capitals don't matter.

## `party`

Puts every player's token on the map that the players see.

- **Use when:** The game master clearly asks to put the party or their tokens on the map.
- **Makes Haiku check:** "tokens", "party on the map", "everyone on the map", "bring in the party"
- **Examples for Haiku:** "Let me put the party on the map.", "Can we get everybody's tokens in here?"
