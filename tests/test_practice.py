import asyncio

import pytest

from bot.commands import load_commands
from bot.director import DirectorSettings
from bot.haiku import Answer, Situation
from bot.practice import SceneResult, load_sessions, play


class ScriptedHaiku:
    """Answers once to each line that changes the scene, the way Haiku should."""

    ANSWERS = (
        ("plains of Kaer Morhen", "mood ambiance"),
        ("enter a lodge", "mood tavern"),
        ("wrap up this combat", "mood ambiance"),
        ("enter a tavern", "mood tavern"),
        ("slow down to a walk", "mood ambiance"),
        ("ambush! Goblins", "mood combat"),
        ("make camp", "mood ambiance"),
        ("leave the inn", "mood ambiance"),
        ("on the house", "mood tavern"),
        ("door of the inn", "mood tavern"),
        ("road north", "mood ambiance"),
    )

    def __init__(self) -> None:
        self.answered: set[str] = set()

    async def choose(self, situation: Situation) -> Answer | None:
        speech = " ".join(sentence.text for sentence in situation.speech)
        for words, command in self.ANSWERS:
            if words in speech and words not in self.answered:
                self.answered.add(words)
                fighting = command == "mood combat"
                return Answer(setting="", fighting=fighting, commands=[command])
        return None


def test_the_long_session_can_be_played_right() -> None:
    session = load_sessions()[0]
    commands = load_commands()
    results = asyncio.run(play(session, commands, ScriptedHaiku(), DirectorSettings()))
    assert [result.scene for result in results if not result.matches] == []


def test_the_practice_sessions_only_expect_listed_commands() -> None:
    commands = load_commands()
    for session in load_sessions():
        for scene in session.scenes:
            for command in (scene.expect, *scene.or_else, *scene.also):
                commands.check(command)


@pytest.mark.parametrize(
    ("expected", "sent", "jumps"),
    [
        ("mood ambiance", ("mood ambiance",), False),
        ("mood ambiance", ("mood tavern", "mood ambiance"), True),
        ("initiative", ("mood combat", "initiative"), False),
        ("mood ambiance", (), False),
    ],
)
def test_other_music_before_the_right_one_is_a_jump(
    expected: str, sent: tuple[str, ...], jumps: bool
) -> None:
    result = SceneResult(scene="", expected=expected, got=expected, sent=sent)
    assert result.jumps == jumps
