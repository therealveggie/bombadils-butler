"""The Roll20 commands the Butler may send, loaded from commands.json.

After changing commands.json, update the readable page with `uv run python -m bot.commands`.
"""

from collections.abc import Iterator
from pathlib import Path
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

COMMANDS_FILE = Path(__file__).with_name("commands.json")
COMMANDS_PAGE = Path(__file__).with_name("commands.md")

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Word = Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]+$")]
# One or more words, such as "boss fight".
Words = Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]+( [a-z0-9-]+)*$")]
# Lowercase words without punctuation, so that phrases can be compared directly.
Phrase = Annotated[str, StringConstraints(pattern=r"^[a-z0-9']+( [a-z0-9']+)*$")]


class UnknownCommandError(ValueError):
    """The command is not in the list, so it must not be sent."""


class Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Guidance(Model):
    """What something does, and how to tell when to use it."""

    does: Text
    use_when: Text
    instant_phrases: tuple[Phrase, ...] = Field((), description="Send it without asking Haiku")
    trigger_words: tuple[Phrase, ...] = Field((), description="Only start a Haiku check")
    examples: tuple[Text, ...] = Field((), description="Only help Haiku decide, never matched")


class ParameterValue(Guidance):
    """One allowed value, such as "combat" or "boss fight"."""

    value: Words


class Parameter(Model):
    """The text that follows a command's name."""

    name: Word
    does: Text
    values: tuple[ParameterValue, ...] = Field(
        (), description="Leave out if any name goes, such as a map's. Roll20 then checks it."
    )


class ListedCommand(Guidance):
    """A command such as "mood", without the "!"."""

    name: Word
    parameter: Parameter | None = None

    @model_validator(mode="after")
    def check_instant_phrases_are_complete(self) -> Self:
        if self.parameter and self.instant_phrases:
            raise ValueError(
                f"'{self.name}' needs a {self.parameter.name}, "
                "so put its instant phrases on the values"
            )
        return self

    def accepts(self, text: str) -> bool:
        """Tell whether this is a complete version of the command, such as "mood combat"."""
        if self.parameter is None or self.parameter.values:
            return text in dict(self.complete())
        name, _, value = text.partition(" ")
        return name == self.name and bool(value) and value == value.strip() and value.isprintable()

    def complete(self) -> Iterator[tuple[str, Guidance]]:
        """Yield each complete command, such as "mood combat", with its guidance.

        Commands that take any name have no fixed list, so they yield nothing.
        """
        if self.parameter is None:
            yield self.name, self
            return
        for value in self.parameter.values:
            yield f"{self.name} {value.value}", value


class CommandList(Model):
    """Every command the Butler may send."""

    commands: tuple[ListedCommand, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def check_no_duplicates(self) -> Self:
        names: set[str] = set()
        for command in self.commands:
            if command.name in names:
                raise ValueError(f"command '{command.name}' is listed twice")
            names.add(command.name)

        texts: set[str] = set()
        phrases: dict[str, str] = {}
        for text, guidance in self.complete():
            if text in texts:
                raise ValueError(f"'{text}' is listed twice")
            texts.add(text)
            for phrase in guidance.instant_phrases:
                if phrase in phrases:
                    raise ValueError(
                        f"instant phrase '{phrase}' is used twice, "
                        f"by '{phrases[phrase]}' and '{text}'"
                    )
                phrases[phrase] = text
        return self

    def complete(self) -> Iterator[tuple[str, Guidance]]:
        """Yield every complete command that is listed, with its guidance."""
        for command in self.commands:
            yield from command.complete()

    def guidance(self) -> Iterator[tuple[str, Guidance]]:
        """Like complete(), but also yield commands that take any name, such as "map <name>"."""
        for command in self.commands:
            if command.parameter and not command.parameter.values:
                yield f"{command.name} <{command.parameter.name}>", command
            else:
                yield from command.complete()

    def check(self, text: str) -> None:
        """Raise UnknownCommandError unless this is a complete command from the list."""
        if not any(command.accepts(text) for command in self.commands):
            raise UnknownCommandError(f"{text!r} is not in the command list")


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
    for command in command_list.commands:
        lines += ["", f"## `{command.name}`", "", *_guidance(command)]
        if command.parameter:
            lines += ["", f"Takes a **{command.parameter.name}**: {command.parameter.does}"]
            for value in command.parameter.values:
                lines += ["", f"### `{command.name} {value.value}`", "", *_guidance(value)]
    return "\n".join(lines) + "\n"


def _guidance(guidance: Guidance) -> list[str]:
    lists = {
        "Sent at once on": guidance.instant_phrases,
        "Makes Haiku check": guidance.trigger_words,
        "Examples for Haiku": guidance.examples,
    }
    return [
        guidance.does,
        "",
        f"- **Use when:** {guidance.use_when}",
        *(f"- **{label}:** {_join(items)}" for label, items in lists.items() if items),
    ]


def _join(items: tuple[str, ...]) -> str:
    return ", ".join(f'"{item}"' for item in items)


if __name__ == "__main__":
    COMMANDS_PAGE.write_text(to_markdown(load_commands()), encoding="utf-8")
    print(f"Wrote {COMMANDS_PAGE}")
