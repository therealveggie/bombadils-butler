import pytest

from bot.commands import load_commands
from bot.phrases import PhraseBook

PHRASES = PhraseBook(load_commands())


@pytest.mark.parametrize(
    "speech", ["roll initiative", "Okay, everybody: Roll initiative!", "I'm ROLLING, initiative..."]
)
def test_instant_phrase_ignores_capitals_and_punctuation(speech: str) -> None:
    assert PHRASES.instant_command(speech) == "initiative"


@pytest.mark.parametrize("speech", ["", "...", "roll for perception", "troll initiative"])
def test_other_speech_is_not_instant(speech: str) -> None:
    assert PHRASES.instant_command(speech) is None


def test_trigger_words_name_their_commands() -> None:
    assert PHRASES.triggered_commands("Goblins ATTACK the inn!") == {"mood combat", "mood tavern"}


def test_trigger_words_are_whole_words() -> None:
    assert PHRASES.triggered_commands("Your inner voice is quiet.") == set()
