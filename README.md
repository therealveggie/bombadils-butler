# Bombadil's Butler

A D&D helper that listens to the game master in Discord and plays music in Roll20 to match the scene.

Status: early. The bot can send commands to Roll20 and the Mod script switches the music. The bot listens in Discord and picks the commands.

## Planned flow

1. A Discord bot listens to the game master in a voice channel.
2. [faster-whisper](https://github.com/SYSTRAN/faster-whisper) transcribes the speech locally on an RTX 3080.
3. Claude Haiku reads the transcript and picks the scene's mood.
4. A Roll20 Mod script plays the matching playlist in the Roll20 jukebox.

Mod scripts need a Roll20 Pro subscription.

## How commands reach Roll20

The bot runs a small server on this PC. A Chrome extension in the game master's Roll20 tab listens to it over Server-Sent Events and sends each command in the game chat with a `!` in front, where the Mod script picks it up. See [extension/README.md](extension/README.md).

## Layout

- `bot/`: the Python bot (Discord, transcription, mood picking)
  - `bot/sources/`: where the bot hears people, for now only Discord
  - `bot/roll20/`: the server that the Chrome extension connects to
- `extension/`: the Chrome extension that passes commands to Roll20
- `roll20/`: the Roll20 Mod script

## Secrets

Copy `.env.example` to `.env` and fill in the values. Git ignores `.env`, so never put keys anywhere else in the repo.
