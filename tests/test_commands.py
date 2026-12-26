from typing import Any

import pytest
from pydantic import ValidationError

from bot.commands import (
    COMMANDS_PAGE,
    CommandList,
    UnknownCommandError,
    load_commands,
    to_markdown,
)

GUIDANCE = {"does": "Does something.", "use_when": "Something happens."}


def command(name: str, *values: dict[str, Any], **changes: Any) -> dict[str, Any]:
    parameter = {"name": "type", "does": "Picks one.", "values": values} if values else None
    return {"name": name, **GUIDANCE, "parameter": parameter, **changes}


def value(name: str, **changes: Any) -> dict[str, Any]:
    return {"value": name, **GUIDANCE, **changes}


def test_mood_is_one_command_with_a_type() -> None:
    [mood] = [command for command in load_commands().commands if command.name == "mood"]
    assert [text for text, _ in mood.complete()] == [
        "mood combat",
        "mood tavern",
        "mood ambiance",
        "mood boss",
        "mood woods",
        "mood mine",
        "mood town",
        "mood epic",
        "mood solemn",
        "mood cyberpunk",
        "mood stop",
    ]


def test_only_roll_initiative_and_asking_for_a_change_of_the_music_are_instant() -> None:
    instant = {
        phrase: text
        for text, guidance in load_commands().complete()
        for phrase in guidance.instant_phrases
        if text not in ("mood stop", "next-song", "volume up", "volume down")
    }
    misheard = {"ruble initiative", "rule initiative", "role initiative", "rural initiative"}
    assert instant == dict.fromkeys(
        {"roll initiative", "rolling initiative"} | misheard, "initiative"
    )


def test_check_accepts_a_complete_command() -> None:
    load_commands().check("mood combat")


@pytest.mark.parametrize(
    "text", ["", "mood", "combat", "mood party", "!mood combat", "mood combat now"]
)
def test_check_refuses_anything_else(text: str) -> None:
    with pytest.raises(UnknownCommandError):
        load_commands().check(text)


def test_a_value_can_have_several_words() -> None:
    commands = CommandList.model_validate({"commands": [command("mood", value("boss fight"))]})
    commands.check("mood boss fight")
    with pytest.raises(UnknownCommandError):
        commands.check("mood boss")


def test_a_parameter_can_take_any_name() -> None:
    load_commands().check("map The Prancing Pony")


@pytest.mark.parametrize("text", ["map", "map ", "map  inn", "map inn\n!mood stop"])
def test_any_name_still_has_to_be_one_line_of_text(text: str) -> None:
    with pytest.raises(UnknownCommandError):
        load_commands().check(text)


def test_a_command_can_have_no_parameter() -> None:
    commands = CommandList.model_validate({"commands": [command("rest")]})
    commands.check("rest")
    with pytest.raises(UnknownCommandError):
        commands.check("rest long")


@pytest.mark.parametrize(
    ("commands", "message"),
    [
        ([], "at least 1 item"),
        ([command("!mood")], "commands.0.name"),
        ([command("mood", value("combat", does=""))], "commands.0.parameter.values.0.does"),
        ([command("mood", value("combat", instant_phrases=["Fight!"]))], "instant_phrases.0"),
        ([command("mood", value("combat", instant_phrase=["fight"]))], "instant_phrase"),
        ([command("mood", value("combat"), instant_phrases=["fight"])], "'mood' needs a type"),
        ([command("mood", value("combat")), command("mood")], "command 'mood' is listed twice"),
        ([command("mood", value("combat"), value("combat"))], "'mood combat' is listed twice"),
        (
            [
                command(
                    "mood",
                    value("combat", instant_phrases=["fight"]),
                    value("tavern", instant_phrases=["fight"]),
                )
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
