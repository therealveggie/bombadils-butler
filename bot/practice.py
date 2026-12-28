"""Play made-up sessions to the director and compare its commands with what we expect.

Needs neither Discord nor Roll20, but it asks the real Claude Haiku, so it costs less than a
cent. Run it from the repo root:

    uv run python -m bot.practice
"""

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path

import anthropic
from pydantic import BaseModel, ConfigDict, Field

from bot.commands import CommandList, load_commands
from bot.director import (
    END_COMBAT,
    FIGHT_MUSIC,
    Chooser,
    Director,
    DirectorSettings,
    sets_music,
)
from bot.haiku import Haiku
from bot.roll20.bridge import Command
from bot.speech import Sentence

SESSIONS_FILE = Path(__file__).with_name("practice_sessions.json")
START = datetime(2026, 1, 1, tzinfo=UTC)
# How long to wait after the last line, so that a last fight check can still happen.
CLOSING_SECONDS = 60


class Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Line(Model):
    at: float = Field(description="Seconds since the session began")
    says: str


class Scene(Model):
    name: str
    expect: str = Field(description="The command that set the music by the end of the scene")
    or_else: tuple[str, ...] = Field((), description="Other music that would fit as well")
    also: tuple[str, ...] = Field((), description="Other commands to send, apart from end-combat")
    lines: tuple[Line, ...] = Field(min_length=1)


class Session(Model):
    """Scenes that follow each other. Every session starts without any music."""

    name: str
    maps: tuple[str, ...] = Field((), description="The maps that Roll20 has")
    scenes: tuple[Scene, ...] = Field(min_length=1)

    @property
    def seconds(self) -> float:
        return self.scenes[-1].lines[-1].at


class Sessions(Model):
    sessions: tuple[Session, ...] = Field(min_length=1)


class SceneResult(Model):
    scene: str
    expected: str
    got: str | None
    or_else: tuple[str, ...] = ()
    also: tuple[str, ...] = ()
    sent: tuple[str, ...]

    @property
    def matches(self) -> bool:
        return self.got in (self.expected, *self.or_else) and self.also == tuple(
            text for text in self.sent if not sets_music(text) and text != END_COMBAT
        )

    @property
    def jumps(self) -> bool:
        """Tell whether other music played for a moment before the right one."""
        right = {self.expected, *self.or_else} | (
            FIGHT_MUSIC if self.expected in FIGHT_MUSIC else set()
        )
        return self.matches and any(sets_music(text) and text not in right for text in self.sent)


def load_sessions(path: Path = SESSIONS_FILE) -> tuple[Session, ...]:
    return Sessions.model_validate_json(path.read_bytes()).sessions


async def play(
    session: Session, commands: CommandList, chooser: Chooser, settings: DirectorSettings
) -> list[SceneResult]:
    """Play the session without waiting, using the times written next to the lines."""
    sent: list[str] = []

    def send(command: Command) -> int:
        sent.append(command.text)
        return 1

    director = Director(commands, send, chooser, settings)
    director.set_maps(session.maps)

    async def run_checks_until(seconds: float) -> None:
        moment = START + timedelta(seconds=seconds)
        while (due := director.next_check()) is not None and due <= moment:
            await director.check(due)

    results = []
    next_starts = [scene.lines[0].at for scene in session.scenes[1:]]
    next_starts.append(session.seconds + CLOSING_SECONDS)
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
                or_else=scene.or_else,
                also=scene.also,
                sent=tuple(sent[already_sent:]),
            )
        )
    return results


async def main() -> None:
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    sessions = load_sessions()
    commands = load_commands()
    settings = DirectorSettings()
    async with anthropic.AsyncAnthropic() as client:
        haiku = Haiku(commands, client)
        played = await asyncio.gather(
            *(play(session, commands, haiku, settings) for session in sessions)
        )
    for session, results in zip(sessions, played, strict=True):
        print(session.name)
        for result in results:
            verdict = "JUMP" if result.jumps else "ok  " if result.matches else "MISS"
            print(f"  {verdict} {result.scene}")
            print(f"       sent: {', '.join(result.sent) or 'nothing'}")
            if not result.matches:
                expected = ", ".join([result.expected, *result.also])
                print(f"       expected {expected}, ended with {result.got}")
    scenes = [result for results in played for result in results]
    usage = haiku.usage
    minutes = sum(session.seconds for session in sessions) / 60
    print(
        f"\n{sum(result.matches for result in scenes)} of {len(scenes)} scenes right, "
        f"{sum(result.jumps for result in scenes)} of them after a jump to other music. "
        f"{usage.calls} calls to Haiku for {minutes:.0f} minutes of play: "
        f"{usage.input_tokens} tokens in, {usage.output_tokens} out, ${usage.dollars:.5f}"
    )


if __name__ == "__main__":
    asyncio.run(main())
