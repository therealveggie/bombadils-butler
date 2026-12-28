import asyncio
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock

import discord
import numpy as np
import pytest
from discord.object import Object
from discord.voice import VoiceData

from bot.clips import Clip
from bot.sources import discord_listener as listener_module
from bot.sources.discord_listener import Listener, SpeakersSink, create_bot, to_mono
from bot.sources.discord_state import State
from bot.speech import Sentence
from bot.speech_to_text import SpeechToText

GV = Object(id=1)  # The bot's owner.
PLAYER = Object(id=2)
OTHER_DM = Object(id=3)
A_BOT = Object(id=4)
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

    def start_recording(self, sink: SpeakersSink, on_stop: Any) -> None:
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
    listener = Listener(SpeechToText(FakeTranscriber(), sentences))
    channel = FakeChannel()
    await listener.join(cast(discord.VoiceChannel, channel), {GV.id})
    return listener, channel, sentences


def voice_data(pcm: bytes = SPEECH) -> VoiceData:
    return cast(VoiceData, SimpleNamespace(pcm=pcm))


def test_only_the_speakers_are_heard_and_separately() -> None:
    async def scenario() -> None:
        sink = SpeakersSink()
        sink.queues = {GV.id: asyncio.Queue(), OTHER_DM.id: asyncio.Queue()}
        for user in (PLAYER, None, GV, OTHER_DM, PLAYER):
            sink.write(voice_data(bytes([user.id if user else 0] * 4)), user)
        await asyncio.sleep(0)
        for speaker in (GV, OTHER_DM):
            assert sink.queues[speaker.id].qsize() == 1
            assert sink.queues[speaker.id].get_nowait().pcm == bytes([speaker.id] * 2)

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


def test_stereo_is_mixed_to_mono() -> None:
    stereo = np.array([100, 300, -5, -5], "<i2").tobytes()
    assert to_mono(stereo) == np.array([200, -5], "<i2").tobytes()


def test_changing_the_speakers_during_a_call() -> None:
    async def scenario() -> None:
        listener, channel, _ = await joined()
        sink = channel.voice.sink
        gv_queue = sink.queues[GV.id]

        channel.voice_states[OTHER_DM.id] = None
        assert await listener.follow({GV.id, OTHER_DM.id})
        assert sink.queues.keys() == {GV.id, OTHER_DM.id}
        assert sink.queues[GV.id] is gv_queue

        assert await listener.follow({OTHER_DM.id})
        assert sink.queues.keys() == {OTHER_DM.id}

        assert not await listener.follow({PLAYER.id})
        assert not channel.voice.connected

    asyncio.run(scenario())


async def fetch_member(user_id: int) -> Any:
    return SimpleNamespace(bot=user_id == A_BOT.id)


async def use(state_file: Path, name: str, author: Object, *arguments: str) -> tuple[Any, str]:
    """Use a command in a new bot, and return the bot's listener and its answer."""
    listener = AsyncMock(spec=Listener)
    bot = create_bot(listener, state_file)
    bot.owner_id = GV.id
    bot.application_info = AsyncMock(return_value=SimpleNamespace(owner=GV))  # type: ignore[method-assign]
    channels = [
        SimpleNamespace(voice_states={user.id: None}, mention=f"#{user.id}")
        for user in (GV, OTHER_DM)
    ]
    guild = SimpleNamespace(voice_channels=channels, fetch_member=fetch_member)
    context = AsyncMock(author=author, guild=guild)
    [command] = [c for c in bot.pending_application_commands if c.name == name]
    await cast(Any, command).callback(context, *arguments)
    return listener, context.respond.call_args.args[0]


def test_the_owner_is_the_dm_until_others_are_set(tmp_path: Path) -> None:
    async def scenario() -> None:
        state_file = tmp_path / "state.json"
        listener, _ = await use(state_file, "join", GV)
        assert listener.join.call_args.args[1] == {GV.id}

        listener, answer = await use(state_file, "dm", GV, "<@1> <@!3>")
        listener.follow.assert_awaited_once_with({GV.id, OTHER_DM.id})
        assert answer.startswith("DMs: <@1>, <@3>.")

        # Each use starts a new bot, so this also checks that the choice survives a restart.
        for author in (GV, OTHER_DM):
            listener, _ = await use(state_file, "join", author)
            channel, speakers = listener.join.call_args.args
            assert channel.mention == f"#{author.id}"  # DMs get the bot in their own channel.
            assert speakers == {GV.id, OTHER_DM.id}

    asyncio.run(scenario())


@pytest.mark.parametrize(("name", "arguments"), [("join", []), ("leave", []), ("dm", ["<@2>"])])
def test_other_people_cannot_use_the_commands(
    name: str, arguments: list[str], tmp_path: Path
) -> None:
    listener, answer = asyncio.run(use(tmp_path / "state.json", name, PLAYER, *arguments))
    assert answer.startswith("Only a DM")
    assert listener.mock_calls == []


@pytest.mark.parametrize("users", ["", "Ann", "<@&3>", "<@3> and Ann", "@everyone", "<@3> <@4>"])
def test_only_people_can_be_dms(users: str, tmp_path: Path) -> None:
    state_file = tmp_path / "state.json"
    listener, _ = asyncio.run(use(state_file, "dm", GV, users))
    assert State.load(state_file) == State()
    assert listener.mock_calls == []
