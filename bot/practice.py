"""Play a made-up session to the director and compare its commands with what we expect.

Needs neither Discord nor Roll20, but it asks the real Claude Haiku, so it costs a fraction of a
cent. Run it from the repo root:

    uv run python -m bot.practice
"""

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path

import anthropic
from pydantic import BaseModel, ConfigDict, Field

from bot.bridge import Command
from bot.commands import CommandList, load_commands
from bot.director import Chooser, Director, DirectorSettings
from bot.haiku import Haiku
from bot.speech import Sentence

SESSION_FILE = Path(__file__).with_name("practice_session.json")
START = datetime(2026, 1, 1, tzinfo=UTC)
# How long to wait after the last line, so that a last fight check can still happen.
CLOSING_SECONDS = 300


class Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Line(Model):
    at: float = Field(description="Seconds since the session began")
    says: str


class Scene(Model):
    name: str
    expect: str = Field(description="The command that set the music by the end of the scene")
    lines: tuple[Line, ...] = Field(min_length=1)


class Session(Model):
    scenes: tuple[Scene, ...] = Field(min_length=1)


class SceneResult(Model):
    scene: str
    expected: str
    got: str | None
    sent: tuple[str, ...]

    @property
    def matches(self) -> bool:
        return self.got == self.expected


def load_session(path: Path = SESSION_FILE) -> Session:
    return Session.model_validate_json(path.read_bytes())


async def play(
    session: Session, commands: CommandList, chooser: Chooser, settings: DirectorSettings
) -> list[SceneResult]:
    """Play the session without waiting, using the times written next to the lines."""
    sent: list[str] = []

    def send(command: Command) -> int:
        sent.append(command.text)
        return 1

    director = Director(commands, send, chooser, settings)

    async def run_checks_until(seconds: float) -> None:
        moment = START + timedelta(seconds=seconds)
        while (due := director.next_check()) is not None and due <= moment:
            await director.check(due)

    results = []
    next_starts = [scene.lines[0].at for scene in session.scenes[1:]]
    next_starts.append(session.scenes[-1].lines[-1].at + CLOSING_SECONDS)
    for scene, next_start in zip(session.scenes, next_starts, strict=True):
        already_sent = len(sent)
        for line in scene.lines:
            await run_checks_until(line.at)
            director.hear(Sentence(text=line.says, spoken_at=START + timedelta(seconds=line.at)))
        await run_checks_until(next_start)
        results.append(
            SceneResult(
                scene=scene.name,
                expected=scene.expect,
                got=director.music,
                sent=tuple(sent[already_sent:]),
            )
        )
    return results


async def main() -> None:
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    session = load_session()
    commands = load_commands()
    async with anthropic.AsyncAnthropic() as client:
        haiku = Haiku(commands, client)
        results = await play(session, commands, haiku, DirectorSettings())
    for result in results:
        print(f"{'ok  ' if result.matches else 'MISS'} {result.scene}")
        print(f"     sent: {', '.join(result.sent) or 'nothing'}")
        if not result.matches:
            print(f"     expected {result.expected}, got {result.got}")
    usage = haiku.usage
    minutes = session.scenes[-1].lines[-1].at / 60
    print(
        f"\n{usage.calls} calls to Haiku for {minutes:.0f} minutes of play: "
        f"{usage.input_tokens} tokens in, {usage.output_tokens} out, ${usage.dollars:.5f}"
    )


if __name__ == "__main__":
    asyncio.run(main())
