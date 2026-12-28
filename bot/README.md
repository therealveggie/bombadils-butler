# bot

The Python bot. It listens to the DMs in Discord, turns their words into text, picks Roll20 commands that fit and sends them.

## Set up

This runs in WSL Ubuntu 24.04 with an NVIDIA GPU. The Windows NVIDIA driver already covers WSL, so don't install a Linux display driver in Ubuntu.

1. Install the audio tools: `sudo apt-get update && sudo apt-get install -y ffmpeg libopus0`
2. Install [uv](https://docs.astral.sh/uv/getting-started/installation/), which manages the Python environment.
3. In the repo root, run `uv sync`. It creates `.venv` (about 2.5 GB, mostly NVIDIA's CUDA libraries).
4. Run `uv run python -m bot.check_setup`. The first run downloads the speech model to `~/.cache/huggingface` (about 1.6 GB).

The check tests FFmpeg, Opus and Pycord, then transcribes a short public-domain clip on the GPU. It does not connect to Discord.

## Run

`uv run python -m bot` starts the bot, and Ctrl+C stops it. To listen in Discord, it needs `DISCORD_BOT_TOKEN` in `.env`. Without it, the bot still runs, but it hears nothing. The Chrome extension connects to it at `localhost:8765/events`, see [extension/README.md](../extension/README.md). While it runs, steer it from another terminal:

| Command | What it does |
| --- | --- |
| `curl -d "mood combat" localhost:8765/send` | Forces a command from the list, even during the cooldown or while paused |
| `curl -X POST localhost:8765/pause` | Ignores all speech, so the music stays as it is |
| `curl -X POST localhost:8765/resume` | Listens again |
| `curl -d "You enter the inn." localhost:8765/hear` | Pretends that you said this, to try the director without Discord |

With no Roll20 tab connected, a command is dropped, not sent later.

## Director

`bot/director.py` reads `Sentence`s (`bot/speech.py`) from the queue that `bot/__main__.py` creates, and decides what to send:

1. An instant phrase, such as "roll initiative" or "stop the music", sends its command at once and breaks the cooldown. While the turn order is open, "roll initiative" doesn't roll it again. A phrase still counts if a hesitation splits it over two sentences.
2. Claude Haiku 5.5 judges everything else. It reads the last 90 seconds of speech, the command list and its own last note on where the party is. It answers with a new note and the commands to send, usually none. When you announce a fight, as in "let's enter combat", the bot sends `initiative`, which opens the turn order. When enemies only attack in the story, it starts the combat music and leaves the turn order to you. When a fight is over, the bot sends `end-combat`, which closes the turn order and brings back the music from before the fight. If the party has moved on, the music for the new place follows. Trigger words, such as "inn" or "enter", make the bot ask at once. Other speech waits up to 2 seconds, so that several sentences share one call.

Every command in the list works this way, so a new one needs no change to the director. Only the music has a cooldown: after a change, Haiku can't change it again for 2 seconds. After "stop the music", it stays silent until the party moves on, a new fight starts or the game master asks for music.

Closing the turn order in Roll20 by hand ends the fight for the bot too (`bot/roll20/turn_order.py`).

"Turn the music down" and "turn the music up" change the volume by one step at once, as often as you say it. "Next song" skips to another song in the same playlist. None of them changes the mood.

`map` and `party` move the players, so Haiku only sends them when the game master asks. It can only pick a map that exists. The browser extension reports their names (`bot/roll20/maps.py`), and until then no map is sent by voice.

Haiku can't send the same command again while it still sees the words that led to it. Answers that aren't in the command list are dropped. If Claude can't be reached, nothing changes.

The phrases are in [`commands.json`](commands.json). To change the times, set `DIRECTOR_COOLDOWN_SECONDS`, `DIRECTOR_CHECK_SECONDS` or `DIRECTOR_MEMORY_SECONDS` in `.env`.

### Claude sign-in

The bot uses the sign-in of the [`ant` command line tool](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart): run `ant auth login` once. Leave `ANTHROPIC_API_KEY` unset, because it would be used instead.

### Practice run

`uv run python -m bot.practice` plays the made-up sessions in [`practice_sessions.json`](practice_sessions.json) to the director without waiting, compares each scene with the expected command, and prints the number of Haiku calls and their cost. It needs neither Discord nor Roll20, but it uses the real Claude.

## Listening in Discord

Once a DM is in a voice channel, type `/join` in the server. `/leave` stops the bot, and it also leaves when the last DM leaves its channel. The bot is in the voice channel only while it listens.

`/dm @Ann @Bob` sets who the DMs are, and replaces the earlier list. It also works during a call. Until someone uses it, the only DM is the bot's owner. The list is kept in `state.json`, which Git ignores.

Only the DMs and the bot's owner can use the commands. Each DM's speech is turned into text separately, but the sentences don't say who spoke. With several DMs, sentences can arrive slightly out of order, so the director sorts them by the time they were said.

`bot/sources/discord_listener.py` is the only part that knows about Discord. It drops everyone's audio except the DMs' as it arrives, and passes the rest on to speech-to-text.

## Speech-to-text

`SpeechToText` in `bot/speech_to_text.py` takes raw audio from any source and gives sentences. `bot/listening.py` starts the sources, and they share one speech model. To add a source, such as a phone app, write a `listen` function in `bot/sources/` that calls `follow` with a queue for each person, and add it to `find_sources`.

- **In:** for `follow`, a queue of `Packet` from `bot/clips.py`, with the audio of one person. Each packet holds about 20 ms of 16-bit signed little-endian mono PCM at 48 kHz, and the time it arrived. A source may stop sending during silence, or keep sending.
- **Out:** a queue of `Sentence` from `bot/speech.py`, with the text and the time it was said. `bot/__main__.py` creates this queue.

`bot/clips.py` cuts the audio at pauses of 0.6 seconds. Speech without a pause is cut after 6 seconds at most, at the quietest moment. `bot/transcriber.py` then turns each clip into text on the GPU.

Audio is only held in memory, and is dropped once it has become text. The director prints each sentence it hears.

On the RTX 3080, a clip of 1 to 10 seconds takes 0.15 to 0.3 seconds, so text is ready about a second after a pause.

## Day to day

- `uv run ruff format .` formats the code, and `uv run ruff check .` lints it.
- `uv run mypy` checks types.
- `uv run pytest` runs the tests.

Call `load_cuda_libraries()` from `bot/cuda.py` before creating a `WhisperModel`, or it won't find the CUDA libraries.

## Commands

[`commands.json`](commands.json) is the only list of commands the bot may send to Roll20, and [`commands.md`](commands.md) is a readable page generated from it. A command such as `mood` can take one parameter, and each allowed value has its own description, so a new mood is one more value. To add or change something, edit the JSON file and run `uv run python -m bot.commands`. The tests fail if the page is out of date.

In code, `load_commands()` from `bot/commands.py` loads the list, and its `check()` refuses anything that isn't a complete command from it, such as `mood combat`.

## Speech model

`large-v3-turbo` with `float16` is the default. Measured on the RTX 3080 (10 GB) on 2026-12-24, with an 11-second clip and about 2.6 GB already used by Windows and other apps:

| Model | Compute type | Time after warm-up | GPU memory added |
| --- | --- | --- | --- |
| large-v3-turbo | float16 | 0.27 s | about 2.0 GB |
| large-v3-turbo | int8_float16 | 0.28 s | about 1.1 GB |
| small.en | float16 | 0.28 s | about 0.7 GB |

If GPU memory gets tight, use `int8_float16`.

## Recording from Discord

`uv run python -m bot.voice_test` checks that the bot can hear you. Join a voice channel first, then run it and talk. It needs `DISCORD_BOT_TOKEN` in `.env`. It records the bot's owner only, drops everyone else's audio as it arrives, and saves `recordings/voice-test.wav`, which Git ignores. To transcribe the result, run `uv run python -m bot.check_setup --audio recordings/voice-test.wav`.

Tested on 2026-12-24 in an end-to-end encrypted call with one person speaking:

- The recording transcribed into sensible sentences.
- 52 of the first 62 packets, about a second of sound, could not be decrypted right after the bot joined. The 494 packets after that all arrived.
- Discord sends nothing while someone is silent, so pauses are cut out of the recording. The code that splits speech into sentences has to use packet times to find them.

## Why some versions are pinned

- **Pycord** is pinned to a commit on its master branch. Discord encrypts voice calls end to end (DAVE), and no Pycord release up to 2.8.1 can receive that audio. The support was merged on 2026-12-07 in [PR 3159](https://github.com/Pycord-Development/pycord/pull/3159). Move to a normal release once one after 2.8.1 includes it. It works in a real call, see [Recording from Discord](#recording-from-discord).
- **davey**, the DAVE library, must stay below 0.2.0. Pycord requires this, because [version 0.2.0 broke its voice connection](https://github.com/Pycord-Development/pycord/issues/3442).
- **PyAV** (`av`) must stay below 17 for now. faster-whisper 1.2.1 fails to open audio files with 19.1.0, and 16.1.0 works.
