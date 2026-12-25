"""The Roll20 commands the Butler may send, loaded from commands.json.

After changing commands.json, update the readable page with `uv run python -m bot.commands`.
"""

from pathlib import Path
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

COMMANDS_FILE = Path(__file__).with_name("commands.json")
COMMANDS_PAGE = Path(__file__).with_name("commands.md")

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
CommandText = Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]+( [a-z0-9-]+)*$")]
# Lowercase words without punctuation, so that phrases can be compared directly.
Phrase = Annotated[str, StringConstraints(pattern=r"^[a-z0-9']+( [a-z0-9']+)*$")]


class UnknownCommandError(ValueError):
    """The command is not in the list, so it must not be sent."""


class ListedCommand(BaseModel):
    """One complete command, and how to tell when to send it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    command: CommandText = Field(description='Complete, without the "!", such as "mood combat"')
    does: Text
    use_when: Text
    instant_phrases: tuple[Phrase, ...] = Field(description="Send the command without asking Haiku")
    trigger_words: tuple[Phrase, ...] = Field(description="Only start a Haiku check")
    examples: tuple[Text, ...] = Field(description="Only help Haiku decide, never matched")


class CommandList(BaseModel):
    """Every command the Butler may send."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    commands: tuple[ListedCommand, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def check_no_duplicates(self) -> Self:
        commands: set[str] = set()
        phrases: dict[str, str] = {}
        for listed in self.commands:
            if listed.command in commands:
                raise ValueError(f"'{listed.command}' is listed twice")
            commands.add(listed.command)
            for phrase in listed.instant_phrases:
                if phrase in phrases:
                    raise ValueError(
                        f"instant phrase '{phrase}' is used twice, "
                        f"by '{phrases[phrase]}' and '{listed.command}'"
                    )
                phrases[phrase] = listed.command
        return self

    def check(self, command: str) -> ListedCommand:
        """Return the list entry for a complete command, or raise UnknownCommandError."""
        for listed in self.commands:
            if listed.command == command:
                return listed
        raise UnknownCommandError(f"{command!r} is not in the command list")


def load_commands(path: Path = COMMANDS_FILE) -> CommandList:
    """Load the list. A mistake in the file raises an error that says where it is."""
    return CommandList.model_validate_json(path.read_bytes())


def to_markdown(command_list: CommandList) -> str:
    """Describe the list as a page for people."""
    lines = [
        "# Commands",
        "",
        "Generated from `commands.json` by `uv run python -m bot.commands`. Don't edit it by hand.",
    ]
    for listed in command_list.commands:
        lines += [
            "",
            f"## `{listed.command}`",
            "",
            listed.does,
            "",
            f"- **Use when:** {listed.use_when}",
            f"- **Sent at once on:** {_join(listed.instant_phrases)}",
            f"- **Makes Haiku check:** {_join(listed.trigger_words)}",
            f"- **Examples for Haiku:** {_join(listed.examples)}",
        ]
    return "\n".join(lines) + "\n"


def _join(items: tuple[str, ...]) -> str:
    return ", ".join(f'"{item}"' for item in items) or "none"


if __name__ == "__main__":
    COMMANDS_PAGE.write_text(to_markdown(load_commands()), encoding="utf-8")
    print(f"Wrote {COMMANDS_PAGE}")
