import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, call

import discord
import numpy as np
import pytest
from discord.object import Object
from discord.voice import VoiceData

from bot import listener as listener_module
from bot.clips import Clip, Packet
from bot.listener import Listener, SpeakerSink, create_bot, to_mono
from bot.settings import Settings
from bot.speech import Sentence

GV = Object(id=1)  # The bot's owner.
PLAYER = Object(id=2)
SPEECH = np.full(1920, 8000, np.int16).tobytes()


class FakeTranscriber:
    """Fails on the first clip, then says how many clips it got."""

    def __init__(self) -> None:
        self.clips = 0

    def transcribe(self, clip: Clip) -> list[Sentence]:
        self.clips += 1
        if self.clips == 1:
            raise RuntimeError("GPU trouble")
        return [Sentence(text=f"Clip {self.clips}.", spoken_at=clip.started_at)]


class FakeVoice:
    def __init__(self, channel: "FakeChannel") -> None:
        self.channel = channel
        self.connected = True
        self.recordings = 0

    def start_recording(self, sink: SpeakerSink, on_stop: Any) -> None:
        self.recordings += 1
        self.sink, self.on_stop = sink, on_stop

    def is_connected(self) -> bool:
        return self.connected

    async def disconnect(self, *, force: bool) -> None:
        self.connected = False


class FakeChannel:
    def __init__(self) -> None:
        self.voice_states = {GV.id: None}

    async def connect(self, *, timeout: float) -> FakeVoice:
        self.voice = FakeVoice(self)
        return self.voice


async def joined() -> tuple[Listener, FakeChannel, asyncio.Queue[Sentence]]:
    sentences: asyncio.Queue[Sentence] = asyncio.Queue()
    listener = Listener(FakeTranscriber(), sentences)
    channel = FakeChannel()
    await listener.join(cast(discord.VoiceChannel, channel), GV.id)
    return listener, channel, sentences


def voice_data(pcm: bytes = SPEECH) -> VoiceData:
    return cast(VoiceData, SimpleNamespace(pcm=pcm))


def test_only_the_speaker_is_heard() -> None:
    async def scenario() -> None:
        packets: asyncio.Queue[Packet] = asyncio.Queue()
        sink = SpeakerSink(GV.id, packets)
        for user in (PLAYER, None, GV, PLAYER):
            sink.write(voice_data(bytes([user.id if user else 0] * 4)), user)
        await asyncio.sleep(0)
        assert packets.qsize() == 1
        assert packets.get_nowait().pcm == bytes([GV.id] * 2)

    asyncio.run(scenario())


def test_speech_becomes_sentences_even_after_a_failure() -> None:
    async def scenario() -> None:
        _, channel, sentences = await joined()
        before = datetime.now(UTC)
        channel.voice.sink.write(voice_data(), GV)
        await asyncio.sleep(0.8)
        channel.voice.sink.write(voice_data(), GV)
        sentence = await asyncio.wait_for(sentences.get(), timeout=5)
        assert sentence.text == "Clip 2."
        assert before < sentence.spoken_at < datetime.now(UTC)

    asyncio.run(scenario())


def test_leaving_stops_everything() -> None:
    async def scenario() -> None:
        listener, channel, sentences = await joined()
        channel.voice.sink.write(voice_data(), GV)
        assert await listener.leave()
        assert not channel.voice.connected
        assert not await listener.leave()
        await asyncio.sleep(0.8)
        assert sentences.empty()

    asyncio.run(scenario())


def test_leaves_when_the_speaker_does() -> None:
    async def scenario() -> None:
        listener, channel, _ = await joined()
        assert not await listener.leave_if_alone()
        channel.voice_states.clear()
        assert await listener.leave_if_alone()
        assert not channel.voice.connected

    asyncio.run(scenario())


@pytest.mark.parametrize("connected", [True, False])
def test_recording_restarts_only_while_connected(
    connected: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(listener_module, "RESTART_DELAY", 0)

    async def scenario() -> None:
        listener, channel, _ = await joined()
        channel.voice.connected = connected
        await channel.voice.on_stop(channel.voice.sink)
        assert channel.voice.recordings == (2 if connected else 1)
        assert await listener.leave() == connected

    asyncio.run(scenario())


def test_the_bot_has_the_two_commands() -> None:
    async def scenario() -> None:
        bot = create_bot(Listener(FakeTranscriber(), asyncio.Queue()))
        assert {command.name for command in bot.pending_application_commands} == {"join", "leave"}

    asyncio.run(scenario())


def test_stereo_is_mixed_to_mono() -> None:
    stereo = np.array([100, 300, -5, -5], "<i2").tobytes()
    assert to_mono(stereo) == np.array([200, -5], "<i2").tobytes()


@pytest.mark.parametrize(
    ("dm_user_id", "allowed"), [(None, GV), (PLAYER.id, PLAYER)], ids=["owner", "someone else"]
)
@pytest.mark.parametrize("command_name", ["join", "leave"])
def test_only_the_dm_can_use_the_commands(
    dm_user_id: int | None, allowed: Object, command_name: str
) -> None:
    async def scenario() -> None:
        bot = create_bot(Listener(FakeTranscriber(), asyncio.Queue()), dm_user_id)
        bot.owner_id = GV.id
        [command] = [c for c in bot.pending_application_commands if c.name == command_name]
        for user in (GV, PLAYER):
            context = AsyncMock(author=user)
            await cast(Any, command).callback(context)
            refused = call("Only the DM can do that.", ephemeral=True)
            assert (refused in context.respond.mock_calls) == (user is not allowed)

    asyncio.run(scenario())


@pytest.mark.parametrize(("value", "expected"), [("", None), ("123", 123)])
def test_the_dm_setting(value: str, expected: int | None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DISCORD_BOT_TOKEN", "not-a-real-token")
    monkeypatch.setenv("DM_USER_ID", value)
    assert Settings().dm_user_id == expected
