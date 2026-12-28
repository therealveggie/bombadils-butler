"""Record a few seconds of the bot owner's voice in Discord, to check that receiving audio works.

Join a voice channel first, then run this from the repo root and talk:

    uv run python -m bot.voice_test
"""

import argparse
import asyncio
import contextlib
import logging
import time
import wave
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Protocol

import discord
from discord.opus import Decoder
from discord.sinks import Sink
from discord.voice import VoiceData

from bot.settings import Settings

BYTES_PER_SECOND = Decoder.SAMPLING_RATE * Decoder.SAMPLE_SIZE
SEQUENCE_NUMBERS = 2**16  # Discord's packet counter starts over after this many.


class HasId(Protocol):
    id: int


class OneSpeakerSink(Sink):
    """Keeps the audio of one person, and drops everyone else's as it arrives."""

    def __init__(self, speaker_id: int) -> None:
        super().__init__()  # type: ignore[no-untyped-call]
        self.speaker_id = speaker_id
        self.pcm = bytearray()
        self.packets = 0
        self.missing_packets = 0
        self._last_sequence: int | None = None

    @property
    def duration(self) -> float:
        return len(self.pcm) / BYTES_PER_SECOND

    def write(self, data: VoiceData, user: HasId | None) -> None:
        # Pycord passes no user when it doesn't know who is speaking.
        if user is None or user.id != self.speaker_id:
            return
        self.pcm += data.pcm
        self.packets += 1
        self._count_missing(data.packet.sequence)

    def _count_missing(self, sequence: int) -> None:
        if self._last_sequence is not None:
            gap = (sequence - self._last_sequence) % SEQUENCE_NUMBERS
            # A gap of more than half the range is a packet that arrived late.
            if gap > SEQUENCE_NUMBERS // 2:
                self.missing_packets = max(0, self.missing_packets - 1)
                return
            self.missing_packets += max(0, gap - 1)
        self._last_sequence = sequence

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(path), "wb") as file:
            file.setnchannels(Decoder.CHANNELS)
            file.setsampwidth(Decoder.SAMPLE_SIZE // Decoder.CHANNELS)
            file.setframerate(Decoder.SAMPLING_RATE)
            file.writeframes(self.pcm)


def find_voice_channel(client: discord.Client, user_id: int) -> discord.VoiceChannel | None:
    for guild in client.guilds:
        for channel in guild.voice_channels:
            if user_id in channel.voice_states:
                return channel
    return None


async def record(
    channel: discord.VoiceChannel, speaker_id: int, seconds: float, timeout: float
) -> OneSpeakerSink:
    """Record until there is enough speech, or until the timeout."""
    sink = OneSpeakerSink(speaker_id)
    voice: discord.VoiceClient = await channel.connect(timeout=30, reconnect=False)
    try:
        voice.start_recording(sink)
        print(f"Listening in {channel.name}. Talk now.")
        deadline = time.monotonic() + timeout
        while sink.duration < seconds and time.monotonic() < deadline:
            await asyncio.sleep(0.1)
        print(f"End-to-end encrypted call: {voice.is_dave_connection()}")
        if voice.is_recording():
            voice.stop_recording()
    finally:
        await voice.disconnect(force=True)
    return sink


@contextlib.asynccontextmanager
async def signed_in_client() -> AsyncIterator[discord.Client]:
    """Sign in to Discord, and sign out at the end."""
    token = Settings().discord_bot_token.get_secret_value()
    if not token:
        raise SystemExit("Put DISCORD_BOT_TOKEN in .env first.")
    # Neither of these needs a privileged intent.
    client = discord.Client(intents=discord.Intents(guilds=True, voice_states=True))
    async with client:
        await client.login(token)
        connection = asyncio.create_task(client.connect(reconnect=False))
        try:
            await asyncio.wait_for(client.wait_until_ready(), timeout=30)
            yield client
        finally:
            # Stop this first, or Pycord tries to reconnect while the client closes.
            connection.cancel()
            await asyncio.gather(connection, return_exceptions=True)


async def run(seconds: float, timeout: float, output: Path) -> None:
    async with signed_in_client() as client:
        owner = (await client.application_info()).owner
        if owner is None:
            raise SystemExit("Discord did not say who owns the bot.")
        channel = find_voice_channel(client, owner.id)
        if channel is None:
            raise SystemExit("The bot's owner is not in a voice channel that the bot can see.")
        sink = await record(channel, owner.id, seconds, timeout)

    if not sink.packets:
        raise SystemExit("No audio arrived from the bot's owner.")
    sink.save(output)
    print(
        f"Saved {sink.duration:.1f} s to {output} "
        f"({sink.packets} packets received, {sink.missing_packets} missing)"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seconds", type=float, default=10, help="how much speech to record")
    parser.add_argument("--timeout", type=float, default=60, help="when to give up")
    parser.add_argument("--output", type=Path, default=Path("recordings/voice-test.wav"))
    parser.add_argument("--debug", action="store_true", help="log what the receiver does")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO)
    if args.debug:
        # Only the receiver: Pycord's connection logs can include session keys.
        logging.getLogger("discord.voice.receive").setLevel(logging.DEBUG)
    asyncio.run(run(args.seconds, args.timeout, args.output))


if __name__ == "__main__":
    main()
