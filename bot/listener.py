"""The Discord audio source: hears the DMs in a voice channel.

They start and stop it in Discord with /join and /leave, and /dm sets who they are. The audio
goes to speech-to-text as raw packets, separately for each DM.
"""

import asyncio
import logging
import re
from collections.abc import Set
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol, cast

import discord
import numpy as np
from discord.sinks import Sink
from discord.voice import VoiceClient, VoiceData

from bot.clips import Packet
from bot.settings import Settings
from bot.speech import Sentence
from bot.speech_to_text import Transcribes, transcribe_packets
from bot.state import STATE_FILE, State

_log = logging.getLogger(__name__)

RESTART_DELAY = 1.0


class HasId(Protocol):
    id: int


class SpeakersSink(Sink):
    """Passes on the audio of the chosen people, and drops everyone else's as it arrives."""

    def __init__(self) -> None:
        super().__init__()  # type: ignore[no-untyped-call]
        # Each person has a queue of their own, so that their words don't mix.
        self.queues: dict[int, asyncio.Queue[Packet]] = {}
        self._loop = asyncio.get_running_loop()

    def write(self, data: VoiceData, user: HasId | None) -> None:
        # Pycord calls this from its own thread, and passes no user when it doesn't know
        # who is speaking.
        queue = self.queues.get(user.id) if user else None
        if queue:
            packet = Packet(to_mono(data.pcm), datetime.now(UTC))
            self._loop.call_soon_threadsafe(queue.put_nowait, packet)


def to_mono(stereo: bytes) -> bytes:
    """Convert Discord's 16-bit stereo to mono. Both are at 48 kHz."""
    channels = np.frombuffer(stereo, "<i2").reshape(-1, 2)
    return channels.mean(axis=1).astype("<i2").tobytes()


class Listener:
    """Listens to the chosen people in one voice channel at a time."""

    def __init__(self, transcriber: Transcribes, sentences: asyncio.Queue[Sentence]) -> None:
        self._transcriber = transcriber
        self._sentences = sentences
        self._voice: VoiceClient | None = None
        self._sink: SpeakersSink | None = None
        self._work: dict[int, asyncio.Task[None]] = {}  # One task for each speaker.
        self._lock = asyncio.Lock()

    async def join(self, channel: discord.VoiceChannel, speaker_ids: Set[int]) -> None:
        async with self._lock:
            await self._leave()
            self._voice = await channel.connect(timeout=30)
            self._sink = SpeakersSink()
            self._set_speakers(self._sink, speaker_ids)
            self._record(self._voice, self._sink)

    async def leave(self) -> bool:
        """Stop listening at once, and return whether the bot was listening."""
        async with self._lock:
            return await self._leave()

    async def leave_if_alone(self) -> bool:
        """Leave if no speaker is in the channel any more, and return whether it left."""
        if self._voice is None:
            return False
        channel = cast(discord.VoiceChannel, self._voice.channel)
        if self._work.keys() & channel.voice_states.keys():
            return False
        return await self.leave()

    async def follow(self, speaker_ids: Set[int]) -> bool:
        """Change who to listen to, and return whether the bot is still listening."""
        if self._sink is None:
            return False
        self._set_speakers(self._sink, speaker_ids)
        return not await self.leave_if_alone()

    def _set_speakers(self, sink: SpeakersSink, speaker_ids: Set[int]) -> None:
        for speaker_id in self._work.keys() - speaker_ids:
            self._work.pop(speaker_id).cancel()
        queues = {i: sink.queues.get(i) or asyncio.Queue[Packet]() for i in speaker_ids}
        for speaker_id in speaker_ids - self._work.keys():
            self._work[speaker_id] = asyncio.create_task(
                transcribe_packets(queues[speaker_id], self._sentences, self._transcriber)
            )
        sink.queues = queues

    async def _leave(self) -> bool:
        voice, self._voice, self._sink = self._voice, None, None
        for task in self._work.values():
            task.cancel()
        self._work.clear()
        if voice is None:
            return False
        await voice.disconnect(force=True)
        return True

    def _record(self, voice: VoiceClient, sink: SpeakersSink) -> None:
        async def on_stop(_: Sink) -> None:
            await self._recover(voice, sink)

        # Pycord's types wrongly ask for the deprecated extra arguments here.
        voice.start_recording(sink, on_stop)  # type: ignore[call-arg, arg-type]

    async def _recover(self, voice: VoiceClient, sink: SpeakersSink) -> None:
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


def find_voice_channel(guild: discord.Guild, user_ids: Set[int]) -> discord.VoiceChannel | None:
    """Find a channel with at least one of these people in it."""
    return next((c for c in guild.voice_channels if user_ids & c.voice_states.keys()), None)


def parse_mentions(text: str) -> frozenset[int]:
    """Read text such as "@Ann @Bob", which Discord sends as "<@1> <@2>"."""
    if not re.fullmatch(r"(\s*<@!?\d+>[\s,]*)+", text):
        raise ValueError("not a list of people")
    return frozenset(map(int, re.findall(r"\d+", text)))


def mention(user_ids: Set[int]) -> str:
    return ", ".join(f"<@{user_id}>" for user_id in sorted(user_ids))


def create_bot(listener: Listener, state_file: Path) -> discord.Bot:
    # Neither of these needs a privileged intent.
    intents = discord.Intents(guilds=True, voice_states=True)
    bot = discord.Bot(  # type: ignore[no-untyped-call]
        intents=intents, default_command_contexts={discord.InteractionContextType.guild}
    )
    state = State.load(state_file)

    async def get_dm_ids() -> Set[int]:
        if state.dm_user_ids:
            return state.dm_user_ids
        owner = (await bot.application_info()).owner
        if owner is None:
            raise RuntimeError("Discord did not say who owns the bot.")
        return {owner.id}

    async def is_allowed(context: discord.ApplicationContext) -> bool:
        if context.author.id in state.dm_user_ids or await bot.is_owner(context.author):
            return True
        await context.respond("Only a DM or the bot's owner can do that.", ephemeral=True)
        return False

    async def is_person(guild: discord.Guild, user_id: int) -> bool:
        try:
            return not (await guild.fetch_member(user_id)).bot
        except discord.NotFound:
            return False

    @bot.slash_command(description="Join the DMs' voice channel and listen to them")
    async def join(context: discord.ApplicationContext) -> None:
        if not await is_allowed(context):
            return
        guild = cast(discord.Guild, context.guild)  # The commands only exist in servers.
        dm_ids = await get_dm_ids()
        # DMs can be in different channels, so the one who asks comes first.
        channel = find_voice_channel(guild, dm_ids & {context.author.id})
        channel = channel or find_voice_channel(guild, dm_ids)
        if channel is None:
            await context.respond(
                f"A DM has to join a voice channel first: {mention(dm_ids)}.", ephemeral=True
            )
            return
        await context.defer()  # Connecting can take longer than Discord waits for a reply.
        try:
            await listener.join(channel, dm_ids)
        except (TimeoutError, discord.DiscordException):
            _log.exception("Could not join the voice channel.")
            await listener.leave()
            await context.respond(f"I couldn't join {channel.mention}. Try again.")
            return
        await context.respond(
            f"I'm listening in {channel.mention}, only to {mention(dm_ids)}. "
            "I drop everyone else's audio. Use `/leave` to stop me."
        )

    @bot.slash_command(description="Stop listening and leave the voice channel")
    async def leave(context: discord.ApplicationContext) -> None:
        if not await is_allowed(context):
            return
        await context.defer()
        was_listening = await listener.leave()
        await context.respond("I've stopped listening." if was_listening else "I wasn't listening.")

    @bot.slash_command(description="Set who the DMs are. I listen to all of them, and only to them")
    @discord.option("users", str, description="Everyone who is a DM, such as @Ann @Bob")  # type: ignore[no-untyped-call, untyped-decorator]
    async def dm(context: discord.ApplicationContext, users: str) -> None:
        if not await is_allowed(context):
            return
        try:
            dm_ids = parse_mentions(users)
        except ValueError:
            await context.respond("Mention each DM, such as `/dm @Ann @Bob`.", ephemeral=True)
            return
        await context.defer()
        guild = cast(discord.Guild, context.guild)
        strangers = {i for i in dm_ids if not await is_person(guild, i)}
        if strangers:
            await context.respond(f"Not a person in this server: {mention(strangers)}.")
            return
        state.dm_user_ids = dm_ids
        state.save(state_file)
        if await listener.follow(dm_ids):
            await context.respond(f"DMs: {mention(dm_ids)}. I'm now listening only to them.")
        else:
            await context.respond(f"DMs: {mention(dm_ids)}. Use `/join` when you're ready.")

    @bot.event
    async def on_voice_state_update(
        member: discord.Member, before: discord.VoiceState, after: discord.VoiceState
    ) -> None:
        if before.channel != after.channel and await listener.leave_if_alone():
            _log.info("The last DM left the voice channel, so the bot did too.")

    return bot


async def listen(sentences: asyncio.Queue[Sentence]) -> None:
    """Run the Discord bot until it is cancelled, and put what the DMs say on the queue."""
    # Importing this takes a while, and the tests don't need it.
    from bot.transcriber import Transcriber

    token = Settings().discord_bot_token.get_secret_value()
    listener = Listener(await asyncio.to_thread(Transcriber), sentences)
    async with create_bot(listener, STATE_FILE) as bot:
        try:
            await bot.start(token)
        finally:
            await listener.leave()
