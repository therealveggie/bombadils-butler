# Bombadil's Butler

A D&D helper that listens to the game master in Discord and plays music in Roll20 to match the scene.

Status: project setup. The bot and the Mod script are not written yet.

## Planned flow

1. A Discord bot listens to the game master in a voice channel.
2. [faster-whisper](https://github.com/SYSTRAN/faster-whisper) transcribes the speech locally on an RTX 3080.
3. Claude Haiku reads the transcript and picks the scene's mood.
4. A Roll20 Mod script plays the matching playlist in the Roll20 jukebox.

Mod scripts need a Roll20 Pro subscription.

## Open question

How commands get from the bot into Roll20 is not decided yet.

## Layout

- `bot/`: the Python bot (Discord, transcription, mood picking)
- `roll20/`: the Roll20 Mod script

## Secrets

Copy `.env.example` to `.env` and fill in the values. Git ignores `.env`, so never put keys anywhere else in the repo.
