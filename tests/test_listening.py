import asyncio

import pytest
from pydantic import SecretStr

from bot.clips import Clip
from bot.listening import find_sources, listen
from bot.settings import Settings
from bot.speech import Sentence
from bot.speech_to_text import SpeechToText


class SilentTranscriber:
    def transcribe(self, clip: Clip) -> list[Sentence]:
        return []


@pytest.mark.parametrize(("token", "count"), [("", 0), ("secret", 1)])
def test_discord_is_only_used_with_a_token(token: str, count: int) -> None:
    assert len(find_sources(Settings(discord_bot_token=SecretStr(token)))) == count


def test_all_sources_share_one_speech_model() -> None:
    loaded: list[SilentTranscriber] = []
    used: list[SpeechToText] = []

    def load() -> SilentTranscriber:
        loaded.append(SilentTranscriber())
        return loaded[-1]

    async def source(speech_to_text: SpeechToText) -> None:
        used.append(speech_to_text)

    asyncio.run(listen([source, source], asyncio.Queue(), load))
    assert len(loaded) == 1
    assert len(used) == 2
    assert used[0] is used[1]


def test_without_sources_the_speech_model_is_not_loaded() -> None:
    def load() -> SilentTranscriber:
        raise AssertionError("The model takes GPU memory")

    asyncio.run(listen([], asyncio.Queue(), load))
