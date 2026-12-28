"""Runs the audio sources that are set up. They all share one speech-to-text."""

import asyncio
import logging
from collections.abc import Callable, Coroutine, Sequence
from functools import partial

from bot.settings import Settings
from bot.sources import discord_listener
from bot.speech import Sentence
from bot.speech_to_text import SpeechToText, Transcribes

_log = logging.getLogger(__name__)

# Runs until it is cancelled, and gives each person's audio to speech-to-text.
Source = Callable[[SpeechToText], Coroutine[None, None, None]]


def find_sources(settings: Settings) -> list[Source]:
    """Return every source that has what it needs in .env. Add new sources here."""
    sources: list[Source] = []
    if token := settings.discord_bot_token.get_secret_value():
        sources.append(partial(discord_listener.listen, token=token))
    else:
        _log.warning("DISCORD_BOT_TOKEN is not set, so the bot doesn't listen in Discord.")
    return sources


def load_transcriber() -> Transcribes:
    # Importing this takes a while, and the tests don't need it.
    from bot.transcriber import Transcriber

    return Transcriber()


async def listen(
    sources: Sequence[Source],
    sentences: asyncio.Queue[Sentence],
    load: Callable[[], Transcribes] = load_transcriber,
) -> None:
    """Run the sources until cancelled, and put what is said on the queue."""
    if not sources:
        return
    speech_to_text = SpeechToText(await asyncio.to_thread(load), sentences)
    async with asyncio.TaskGroup() as tasks:
        for source in sources:
            tasks.create_task(source(speech_to_text))
