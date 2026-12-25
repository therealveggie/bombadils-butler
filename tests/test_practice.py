import asyncio

from bot.commands import load_commands
from bot.director import DirectorSettings
from bot.haiku import Situation
from bot.practice import load_session, play


class ScriptedHaiku:
    """Answers from words in the last minute of speech, the way Haiku should."""

    ANSWERS = (
        ("slow down to a walk", "mood ambiance"),
        ("ambush! Goblins", "mood combat"),
        ("make camp", "mood ambiance"),
        ("leave the inn", "mood ambiance"),
        ("on the house", "mood tavern"),
        ("door of the inn", "mood tavern"),
        ("road north", "mood ambiance"),
    )

    async def choose(self, situation: Situation) -> str | None:
        speech = " ".join(sentence.text for sentence in situation.speech)
        return next((command for words, command in self.ANSWERS if words in speech), None)


def test_every_scene_can_be_played_right() -> None:
    session = load_session()
    commands = load_commands()
    results = asyncio.run(play(session, commands, ScriptedHaiku(), DirectorSettings()))
    assert [result.scene for result in results if not result.matches] == []


def test_the_practice_session_only_expects_listed_commands() -> None:
    commands = load_commands()
    for scene in load_session().scenes:
        commands.check(scene.expect)
