"""Decides which Roll20 command fits what the game master says, and sends it.

Clear phrases send their command at once. A trigger word, or time passing during a fight, only
makes the director ask Claude Haiku.
"""

import asyncio
import contextlib
import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Protocol

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from bot.bridge import Command
from bot.commands import CommandList, UnknownCommandError
from bot.haiku import Situation
from bot.phrases import PhraseBook, plain_words
from bot.speech import Sentence

INITIATIVE = "initiative"
# Both start the combat music.
FIGHT_COMMANDS = frozenset({INITIATIVE, "mood combat"})

# Speech-to-text sometimes makes this up during silence.
MADE_UP_SPEECH = "thank you"
# A phrase can go on in the next sentence if that starts this soon after the start of the last one,
# which can take 10 seconds to say.
SPLIT_PHRASE_WINDOW = timedelta(seconds=12)

log = logging.getLogger(__name__)


class DirectorSettings(BaseSettings):
    """Change these in .env, for example DIRECTOR_COOLDOWN_SECONDS=45."""

    model_config = SettingsConfigDict(env_prefix="DIRECTOR_", env_file=".env", extra="ignore")

    cooldown_seconds: float = Field(30, ge=0, description="How long a change stays put")
    fight_check_seconds: float = Field(60, gt=0, description="How often to check on a fight")
    memory_seconds: float = Field(90, gt=0, description="How much speech Haiku gets to read")


class Chooser(Protocol):
    async def choose(self, situation: Situation) -> str | None: ...


class Director:
    """Run it with run(). Use it only from the bot's event loop.

    `send` hands a command to Roll20 and returns how many tabs got it.
    """

    def __init__(
        self,
        commands: CommandList,
        send: Callable[[Command], int],
        chooser: Chooser,
        settings: DirectorSettings,
    ) -> None:
        self._commands = commands
        self._phrases = PhraseBook(commands)
        self._send_to_roll20 = send
        self._chooser = chooser
        self._cooldown = timedelta(seconds=settings.cooldown_seconds)
        self._fight_check_interval = timedelta(seconds=settings.fight_check_seconds)
        self._memory = timedelta(seconds=settings.memory_seconds)

        self._speech: list[Sentence] = []
        self._has_new_speech = False
        self._triggered_at: datetime | None = None
        self._checked_at: datetime | None = None
        self._last_command: str | None = None
        self._changed_at: datetime | None = None
        self._paused = False
        self._wake = asyncio.Event()

    @property
    def last_command(self) -> str | None:
        """The last command that reached Roll20."""
        return self._last_command

    def hear(self, sentence: Sentence) -> None:
        """Take in one sentence. Sends a command right away if it holds a clear phrase."""
        if self._paused or plain_words(sentence.text) == MADE_UP_SPEECH:
            return
        log.info("Heard: %s", sentence.text)
        before = self._just_before(sentence)
        self._remember(sentence)
        command = self._phrases.instant_command(sentence.text, before)
        if command is not None:
            # Saying "roll initiative" twice in a row must not roll a second turn order.
            if command != self._last_command or not self._is_cooling_down(sentence.spoken_at):
                self._send(command, sentence.spoken_at)
        elif self._phrases.triggered_commands(sentence.text, before) - {self._last_command}:
            self._triggered_at = self._triggered_at or sentence.spoken_at
        self._wake.set()

    def force(self, command: str, now: datetime) -> int:
        """Send a command that the game master picked by hand, even when paused.

        Returns how many Roll20 tabs got it. Raises UnknownCommandError if it isn't listed.
        """
        return self._send(command, now)

    def pause(self) -> None:
        """Ignore all speech until resume()."""
        self._paused = True
        self._speech.clear()
        self._has_new_speech = False
        self._triggered_at = None

    def resume(self) -> None:
        self._paused = False

    def next_check(self) -> datetime | None:
        """Return when to ask Haiku next, or None if there is nothing to ask about."""
        if not self._has_new_speech:
            return None
        if self._changed_at is not None and self._last_command in FIGHT_COMMANDS:
            last_look = max(self._changed_at, self._checked_at or self._changed_at)
            due = last_look + self._fight_check_interval
        elif self._triggered_at is not None:
            due = self._triggered_at
        else:
            return None
        return max(due, self._changed_at + self._cooldown) if self._changed_at else due

    async def check(self, now: datetime) -> None:
        """Ask Haiku what fits now, and send its pick."""
        self._checked_at = now
        self._has_new_speech = False
        self._triggered_at = None
        before = self._changed_at
        situation = Situation(
            now=now, last_command=self._last_command, speech=tuple(self._recent_speech(now))
        )
        command = await self._chooser.choose(situation)
        if command is None or self._paused or self._changed_at != before:
            # A clear phrase, a forced command or a pause during the check wins over its answer.
            return
        if command == self._last_command or self._would_repeat_the_fight(command):
            return
        try:
            self._send(command, now)
        except UnknownCommandError as error:
            log.warning("Dropped Haiku's answer: %s", error)

    async def run(self, sentences: asyncio.Queue[Sentence]) -> None:
        """Follow the game master's speech until cancelled."""
        async with asyncio.TaskGroup() as tasks:
            # Apart from the checks, so that a clear phrase never waits for Haiku.
            tasks.create_task(self._listen(sentences))
            tasks.create_task(self._check_when_due())

    async def _listen(self, sentences: asyncio.Queue[Sentence]) -> None:
        while True:
            self.hear(await sentences.get())

    async def _check_when_due(self) -> None:
        while True:
            self._wake.clear()
            now = datetime.now(UTC)
            due = self.next_check()
            if due is not None and due <= now:
                await self.check(now)
                continue
            seconds = (due - now).total_seconds() if due else None
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._wake.wait(), seconds)

    def _just_before(self, sentence: Sentence) -> str:
        """Return the previous sentence, if this one may carry it on."""
        if not self._speech:
            return ""
        previous = self._speech[-1]
        gap = sentence.spoken_at - previous.spoken_at
        return previous.text if gap <= SPLIT_PHRASE_WINDOW else ""

    def _remember(self, sentence: Sentence) -> None:
        self._speech = [*self._recent_speech(sentence.spoken_at), sentence]
        self._has_new_speech = True

    def _recent_speech(self, now: datetime) -> list[Sentence]:
        return [said for said in self._speech if now - said.spoken_at <= self._memory]

    def _is_cooling_down(self, now: datetime) -> bool:
        return self._changed_at is not None and now < self._changed_at + self._cooldown

    def _would_repeat_the_fight(self, command: str) -> bool:
        # Initiative already started the combat music, and only a clear phrase may roll it again.
        return self._last_command == INITIATIVE and command in FIGHT_COMMANDS

    def _send(self, command: str, now: datetime) -> int:
        self._commands.check(command)
        tabs = self._send_to_roll20(Command(text=command))
        if tabs == 0:
            log.warning("No Roll20 tab is connected, so '%s' was not sent", command)
            return 0
        log.info("Sent '%s'", command)
        self._last_command = command
        self._changed_at = now
        self._triggered_at = None
        self._wake.set()
        return tabs
