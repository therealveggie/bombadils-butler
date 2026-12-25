"""Decides which Roll20 command fits what the game master says, and sends it.

Clear phrases send their command at once. A trigger word, or time passing during a fight, only
makes the director ask Claude Haiku.

Any command in the list works. Only the music gets extra care: a cooldown, so that it doesn't
flip back and forth, and a regular check whether a fight is over.
"""

import asyncio
import contextlib
import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Protocol

from pydantic import Field, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from bot.bridge import Command
from bot.commands import CommandList, UnknownCommandError
from bot.haiku import SentCommand, Situation
from bot.phrases import PhraseBook, plain_words
from bot.speech import Sentence

MOOD = "mood"
# Starts the combat music too.
INITIATIVE = "initiative"
FIGHT_MUSIC = frozenset({INITIATIVE, "mood combat"})

# Speech-to-text sometimes makes this up during silence.
MADE_UP_SPEECH = "thank you"
# A phrase can go on in the next sentence if that starts this soon after the start of the last one,
# which can take 10 seconds to say.
SPLIT_PHRASE_WINDOW = timedelta(seconds=12)

log = logging.getLogger(__name__)


class DirectorSettings(BaseSettings):
    """Change these in .env, for example DIRECTOR_COOLDOWN_SECONDS=45."""

    model_config = SettingsConfigDict(env_prefix="DIRECTOR_", env_file=".env", extra="ignore")

    cooldown_seconds: float = Field(30, ge=0, description="How long the music stays put")
    fight_check_seconds: float = Field(60, gt=0, description="How often to check on a fight")
    memory_seconds: float = Field(90, gt=0, description="How much speech Haiku gets to read")


class Chooser(Protocol):
    async def choose(self, situation: Situation) -> list[str]: ...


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
        self._sent: list[SentCommand] = []
        self._music: str | None = None
        self._music_changed_at: datetime | None = None
        self._music_checked_at: datetime | None = None
        self._has_new_speech = False  # Since the last time the music was checked.
        self._mood_hinted_at: datetime | None = None
        self._action_hinted_at: datetime | None = None
        self._paused = False
        self._wake = asyncio.Event()

    @property
    def music(self) -> str | None:
        """The command that set the current music."""
        return self._music

    def hear(self, sentence: Sentence) -> None:
        """Take in one sentence. Sends a command right away if it holds a clear phrase."""
        if self._paused or plain_words(sentence.text) == MADE_UP_SPEECH:
            return
        log.info("Heard: %s", sentence.text)
        before = self._just_before(sentence)
        self._remember(sentence)
        command = self._phrases.instant_command(sentence.text, before)
        if command is None:
            self._take_hints(
                self._phrases.triggered_commands(sentence.text, before), sentence.spoken_at
            )
        elif not self._is_repeat(command, sentence.spoken_at):
            self._send(command, sentence.spoken_at)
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
        self._mood_hinted_at = None
        self._action_hinted_at = None

    def resume(self) -> None:
        self._paused = False

    def next_check(self) -> datetime | None:
        """Return when to ask Haiku next, or None if there is nothing to ask about."""
        due = [moment for moment in (self._action_hinted_at, self._next_music_check()) if moment]
        return min(due, default=None)

    async def check(self, now: datetime) -> None:
        """Ask Haiku what fits now, and send its picks."""
        self._action_hinted_at = None
        if not self._is_music_cooling_down(now):
            self._music_checked_at = now
            self._has_new_speech = False
            self._mood_hinted_at = None
        music_changed_at = self._music_changed_at
        self._sent = [sent for sent in self._sent if now - sent.sent_at <= self._memory]
        commands = await self._chooser.choose(
            Situation(
                now=now,
                music=self._music,
                sent=tuple(self._sent),
                speech=tuple(self._recent_speech(now)),
            )
        )
        for command in commands:
            # A pause, a clear phrase or a forced command during the check wins over its answer.
            if self._paused:
                return
            if _is_mood(command) and self._music_changed_at != music_changed_at:
                continue
            if self._fits(command, now):
                self._try_to_send(command, now)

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

    def _take_hints(self, commands: set[str], now: datetime) -> None:
        for command in commands - {self._music}:
            if _is_mood(command):
                self._mood_hinted_at = self._mood_hinted_at or now
            else:
                self._action_hinted_at = self._action_hinted_at or now

    def _next_music_check(self) -> datetime | None:
        changed_at = self._music_changed_at
        if changed_at is None:
            return self._mood_hinted_at
        if self._music in FIGHT_MUSIC:
            # Hints don't count here, or every "attack" in a fight would be a call to Claude.
            if not self._has_new_speech:
                return None
            due = max(changed_at, self._music_checked_at or changed_at) + self._fight_check_interval
        elif self._mood_hinted_at is not None:
            due = self._mood_hinted_at
        else:
            return None
        return max(due, changed_at + self._cooldown)

    def _is_music_cooling_down(self, now: datetime) -> bool:
        return self._music_changed_at is not None and now < self._music_changed_at + self._cooldown

    def _is_repeat(self, command: str, now: datetime) -> bool:
        """Tell whether a clear phrase was only said again, which mustn't roll a new turn order."""
        if _sets_music(command) and command != self._music:
            return False
        return any(
            sent.text == command and now - sent.sent_at < self._cooldown for sent in self._sent
        )

    def _fits(self, command: str, now: datetime) -> bool:
        """Tell whether Haiku may send this command now."""
        if self._music == INITIATIVE and command in FIGHT_MUSIC:
            return False  # The fight is on already, and only a clear phrase may roll again.
        if _is_mood(command):
            return command != self._music and not self._is_music_cooling_down(now)
        # Haiku still sees the words that led to an earlier command.
        return all(sent.text != command for sent in self._sent)

    def _try_to_send(self, command: str, now: datetime) -> None:
        try:
            self._send(command, now)
        except (UnknownCommandError, ValidationError) as error:
            log.warning("Dropped Haiku's answer: %s", error)

    def _send(self, command: str, now: datetime) -> int:
        self._commands.check(command)
        tabs = self._send_to_roll20(Command(text=command))
        if tabs == 0:
            log.warning("No Roll20 tab is connected, so '%s' was not sent", command)
            return 0
        log.info("Sent '%s'", command)
        self._sent.append(SentCommand(text=command, sent_at=now))
        if _sets_music(command):
            self._music = command
            self._music_changed_at = now
            self._mood_hinted_at = None
        self._wake.set()
        return tabs


def _is_mood(command: str) -> bool:
    return command.split(" ")[0] == MOOD


def _sets_music(command: str) -> bool:
    return _is_mood(command) or command == INITIATIVE
