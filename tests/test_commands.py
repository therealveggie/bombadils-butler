from typing import Any

import pytest
from pydantic import ValidationError

from bot.bridge import Command
from bot.commands import (
    COMMANDS_PAGE,
    CommandList,
    UnknownCommandError,
    load_commands,
    to_markdown,
)


def entry(command: str, **changes: Any) -> dict[str, Any]:
    return {
        "command": command,
        "does": "Does something.",
        "use_when": "Something happens.",
        "instant_phrases": [],
        "trigger_words": [],
        "examples": [],
        **changes,
    }


def test_the_moods_are_listed() -> None:
    commands = [listed.command for listed in load_commands().commands]
    assert commands == ["mood combat", "mood tavern", "mood ambiance"]


def test_only_roll_initiative_is_instant() -> None:
    instant = {
        phrase: listed.command
        for listed in load_commands().commands
        for phrase in listed.instant_phrases
    }
    assert instant == {"roll initiative": "mood combat", "rolling initiative": "mood combat"}


def test_the_bridge_accepts_every_command() -> None:
    for listed in load_commands().commands:
        assert Command(text=listed.command).text == listed.command


def test_check_returns_the_listed_command() -> None:
    assert load_commands().check("mood combat").does == "Plays the combat playlist."


@pytest.mark.parametrize("command", ["", "mood", "mood party", "!mood combat", "mood combat now"])
def test_check_refuses_anything_else(command: str) -> None:
    with pytest.raises(UnknownCommandError):
        load_commands().check(command)


@pytest.mark.parametrize(
    ("commands", "message"),
    [
        ([], "at least 1 item"),
        ([entry("!mood combat")], "commands.0.command"),
        ([entry("mood combat", does="")], "commands.0.does"),
        ([entry("mood combat", instant_phrases=["Roll initiative!"])], "instant_phrases.0"),
        ([entry("mood combat", instant_phrase=["fight"])], "instant_phrase"),
        ([entry("mood combat"), entry("mood combat")], "'mood combat' is listed twice"),
        (
            [
                entry("mood combat", instant_phrases=["fight"]),
                entry("mood tavern", instant_phrases=["fight"]),
            ],
            "'fight' is used twice, by 'mood combat' and 'mood tavern'",
        ),
    ],
)
def test_mistakes_are_refused(commands: list[dict[str, Any]], message: str) -> None:
    with pytest.raises(ValidationError) as error:
        CommandList.model_validate({"commands": commands})
    assert message in str(error.value)


def test_the_page_is_up_to_date() -> None:
    page = COMMANDS_PAGE.read_text(encoding="utf-8")
    assert page == to_markdown(load_commands()), "Run: uv run python -m bot.commands"
