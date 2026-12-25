"""Turns raw audio into sentences, wherever the audio comes from.

An audio source, such as the Discord listener, puts one person's audio on a queue as `Packet`s.
This part knows nothing about the source, so it can run on another machine later.
"""

import asyncio
import logging
from typing import Protocol

from bot.clips import Clip, Packet, cut_clips
from bot.speech import Sentence

_log = logging.getLogger(__name__)


class Transcribes(Protocol):
    def transcribe(self, clip: Clip) -> list[Sentence]: ...


async def transcribe_packets(
    packets: asyncio.Queue[Packet], sentences: asyncio.Queue[Sentence], transcriber: Transcribes
) -> None:
    """Put what is said on the queue, in order, until cancelled. The audio is never saved."""
    async for clip in cut_clips(packets):
        try:
            heard = await asyncio.to_thread(transcriber.transcribe, clip)
        except Exception:
            _log.exception("Could not turn a clip into text. Skipping it.")
            continue
        for sentence in heard:
            sentences.put_nowait(sentence)
