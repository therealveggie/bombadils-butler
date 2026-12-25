"""The Discord audio source: hears the DM in a voice channel.

The DM starts and stops it in Discord with /join and /leave. The audio goes to
speech-to-text as raw packets.
"""

import asyncio
import logging
from datetime import UTC, datetime
from typing import Protocol, cast

import discord
import numpy as np
from discord.sinks import Sink
from discord.voice import VoiceClient, VoiceData

from bot.clips import Packet
from bot.settings import Settings
from bot.speech import Sentence
from bot.speech_to_text import Transcribes, transcribe_packets

_log = logging.getLogger(__name__)

RESTART_DELAY = 1.0


class HasId(Protocol):
    id: int


class SpeakerSink(Sink):
    """Passes on the audio of one person, and drops everyone else's as it arrives."""

    def __init__(self, speaker_id: int, packets: asyncio.Queue[Packet]) -> None:
        super().__init__()  # type: ignore[no-untyped-call]
        self._speaker_id = speaker_id
        self._packets = packets
        self._loop = asyncio.get_running_loop()

    def write(self, data: VoiceData, user: HasId | None) -> None:
        # Pycord calls this from its own thread, and passes no user when it doesn't know
        # who is speaking.
        if user is not None and user.id == self._speaker_id:
            packet = Packet(to_mono(data.pcm), datetime.now(UTC))
            self._loop.call_soon_threadsafe(self._packets.put_nowait, packet)


def to_mono(stereo: bytes) -> bytes:
    """Convert Discord's 16-bit stereo to mono. Both are at 48 kHz."""
    channels = np.frombuffer(stereo, "<i2").reshape(-1, 2)
    return channels.mean(axis=1).astype("<i2").tobytes()


class Listener:
    """Listens to one person in one voice channel at a time."""

    def __init__(self, transcriber: Transcribes, sentences: asyncio.Queue[Sentence]) -> None:
        self._transcriber = transcriber
        self._sentences = sentences
        self._voice: VoiceClient | None = None
        self._speaker_id = 0
        self._work: asyncio.Task[None] | None = None
        self._lock = asyncio.Lock()

    async def join(self, channel: discord.VoiceChannel, speaker_id: int) -> None:
        async with self._lock:
            await self._leave()
            voice: VoiceClient = await channel.connect(timeout=30)
            packets: asyncio.Queue[Packet] = asyncio.Queue()
            self._voice = voice
            self._speaker_id = speaker_id
            self._work = asyncio.create_task(
                transcribe_packets(packets, self._sentences, self._transcriber)
            )
            self._record(voice, SpeakerSink(speaker_id, packets))

    async def leave(self) -> bool:
        """Stop listening at once, and return whether the bot was listening."""
        async with self._lock:
            return await self._leave()

    async def leave_if_alone(self) -> bool:
        """Leave if the speaker is no longer in the same channel, and return whether it left."""
        channel = self._voice.channel if self._voice else None
        if channel is None or self._speaker_id in cast(discord.VoiceChannel, channel).voice_states:
            return False
        return await self.leave()

    async def _leave(self) -> bool:
        voice, self._voice = self._voice, None
        if self._work:
            self._work.cancel()
            self._work = None
        if voice is None:
            return False
        await voice.disconnect(force=True)
        return True

    def _record(self, voice: VoiceClient, sink: SpeakerSink) -> None:
        async def on_stop(_: Sink) -> None:
            await self._recover(voice, sink)

        # Pycord's types wrongly ask for the deprecated extra arguments here.
        voice.start_recording(sink, on_stop)  # type: ignore[call-arg, arg-type]

    async def _recover(self, voice: VoiceClient, sink: SpeakerSink) -> None:
        """Start again if Pycord stopped recording by itself, for example after a bad packet."""
        await asyncio.sleep(RESTART_DELAY)
        if voice is not self._voice:
            return  # The bot left on purpose.
        if voice.is_connected():
            _log.warning("Recording stopped by itself. Starting it again.")
            self._record(voice, sink)
        else:
            _log.warning("Discord disconnected the bot from the voice channel.")
            await self.leave()


def create_bot(listener: Listener, dm_user_id: int | None = None) -> discord.Bot:
    """Create the Discord bot. Without a DM's user ID, the bot's owner is the DM."""
    # Neither of these needs a privileged intent.
    intents = discord.Intents(guilds=True, voice_states=True)
    bot = discord.Bot(intents=intents)  # type: ignore[no-untyped-call]

    async def is_dm(context: discord.ApplicationContext) -> bool:
        if dm_user_id is None:
            allowed = await bot.is_owner(context.author)
        else:
            allowed = context.author.id == dm_user_id
        if not allowed:
            await context.respond("Only the DM can do that.", ephemeral=True)
        return allowed

    @bot.slash_command(description="Join your voice channel and listen to you")
    async def join(context: discord.ApplicationContext) -> None:
        if not await is_dm(context):
            return
        voice_state = context.author.voice if isinstance(context.author, discord.Member) else None
        channel = voice_state.channel if voice_state else None
        if not isinstance(channel, discord.VoiceChannel):
            await context.respond("Join a voice channel first.", ephemeral=True)
            return
        await context.defer()  # Connecting can take longer than Discord waits for a reply.
        try:
            await listener.join(channel, context.author.id)
        except (TimeoutError, discord.DiscordException):
            _log.exception("Could not join the voice channel.")
            await listener.leave()
            await context.respond(f"I couldn't join {channel.mention}. Try again.")
            return
        await context.respond(
            f"I'm listening in {channel.mention}, only to {context.author.mention}. "
            "I drop everyone else's audio. Use `/leave` to stop me."
        )

    @bot.slash_command(description="Stop listening and leave the voice channel")
    async def leave(context: discord.ApplicationContext) -> None:
        if not await is_dm(context):
            return
        await context.defer()
        was_listening = await listener.leave()
        await context.respond("I've stopped listening." if was_listening else "I wasn't listening.")

    @bot.event
    async def on_voice_state_update(
        member: discord.Member, before: discord.VoiceState, after: discord.VoiceState
    ) -> None:
        if before.channel != after.channel and await listener.leave_if_alone():
            _log.info("The speaker left the voice channel, so the bot did too.")

    return bot


async def listen(sentences: asyncio.Queue[Sentence]) -> None:
    """Run the Discord bot until it is cancelled, and put what the DM says on the queue."""
    # Importing this takes a while, and the tests don't need it.
    from bot.transcriber import Transcriber

    settings = Settings()
    listener = Listener(await asyncio.to_thread(Transcriber), sentences)
    async with create_bot(listener, settings.dm_user_id) as bot:
        try:
            await bot.start(settings.discord_bot_token.get_secret_value())
        finally:
            await listener.leave()
