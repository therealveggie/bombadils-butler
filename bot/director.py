"""Decides which Roll20 command fits what the game master says, and sends it.

Clear phrases send their command at once. Claude Haiku reads everything else: right away after a
trigger word, and within a few seconds without one.

Any command in the list works. Only the music gets a cooldown, so that it doesn't flip back and
forth.
"""

import asyncio
import contextlib
import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Protocol

from pydantic import Field, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from bot.commands import CommandList, UnknownCommandError
from bot.haiku import Answer, SentCommand, Situation
from bot.phrases import PhraseBook, plain_words
from bot.roll20.bridge import Command
from bot.speech import Sentence

MOOD = "mood"
SILENCE = "mood stop"
# Starts the combat music too, unless boss music is on.
INITIATIVE = "initiative"
COMBAT_MUSIC = "mood combat"
BOSS_MUSIC = "mood boss"
FIGHT_MUSIC = frozenset({INITIATIVE, COMBAT_MUSIC, BOSS_MUSIC})
# Closes the turn order. Roll20 then brings back the music from before the fight.
END_COMBAT = "end-combat"
MAP = "map"

# Speech-to-text sometimes makes this up during silence.
MADE_UP_SPEECH = "thank you"
# A phrase can go on in the next sentence if that starts this soon after the start of the last one,
# which can take 6 seconds to say.
SPLIT_PHRASE_WINDOW = timedelta(seconds=8)
# Haiku may only open the turn order if a fight was announced this recently.
ANNOUNCEMENT_WINDOW = timedelta(seconds=15)

log = logging.getLogger(__name__)


class DirectorSettings(BaseSettings):
    """Change these in .env, for example DIRECTOR_COOLDOWN_SECONDS=45."""

    model_config = SettingsConfigDict(env_prefix="DIRECTOR_", env_file=".env", extra="ignore")

    cooldown_seconds: float = Field(2, ge=0, description="How long the music stays put")
    check_seconds: float = Field(2, gt=0, description="How long speech may wait for Haiku")
    memory_seconds: float = Field(90, gt=0, description="How much speech Haiku gets to read")


class Chooser(Protocol):
    async def choose(self, situation: Situation) -> Answer | None: ...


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
        self._longest_wait = timedelta(seconds=settings.check_seconds)
        self._memory = timedelta(seconds=settings.memory_seconds)

        self._speech: list[Sentence] = []
        self._sent: list[SentCommand] = []
        self._setting: str | None = None
        self._music: str | None = None
        self._music_before_fight: str | None = None
        self._music_changed_at: datetime | None = None
        self._in_fight = False
        # Stays closed in a fight that only got its music.
        self._turn_order_open = False
        self._fight_started_at: datetime | None = None
        self._fight_ended_at: datetime | None = None
        self._maps: tuple[str, ...] = ()
        # When the oldest speech was said that no music check has covered yet.
        self._unchecked_since: datetime | None = None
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
        elif command == INITIATIVE and self._turn_order_open:
            log.info("The turn order is open already, so it isn't rolled again")
        else:
            self._send(command, sentence.spoken_at)
        self._wake.set()

    def force(self, command: str, now: datetime) -> int:
        """Send a command that the game master picked by hand, even when paused.

        Returns how many Roll20 tabs got it. Raises UnknownCommandError if it isn't listed.
        """
        return self._send(command, now)

    def end_fight(self, now: datetime) -> None:
        """Take in that the turn order was closed. Roll20 has already put the earlier music back.

        Haiku is asked at once whether that music still fits, because the party may have moved on.
        """
        if not self._in_fight:
            return
        log.info("The turn order was closed, so the fight is over")
        self._leave_fight(now)
        if not self._paused:
            self._unchecked_since = self._mood_hinted_at = now
        self._wake.set()

    def set_maps(self, names: tuple[str, ...]) -> None:
        """Take in the names of all the maps in Roll20. Haiku can only pick one of these."""
        log.info("Roll20 has %d maps", len(names))
        self._maps = names

    def pause(self) -> None:
        """Ignore all speech until resume()."""
        self._paused = True
        self._speech.clear()
        self._unchecked_since = None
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
            self._unchecked_since = None
            self._mood_hinted_at = None
        music_changed_at = self._music_changed_at
        if self._fight_ended_at and now - self._fight_ended_at > self._memory:
            self._fight_ended_at = None
        self._sent = [sent for sent in self._sent if now - sent.sent_at <= self._memory]
        answer = await self._chooser.choose(
            Situation(
                now=now,
                setting=self._setting,
                music=self._music,
                music_before_fight=self._music_before_fight,
                turn_order_open=self._turn_order_open,
                fight_started_at=self._fight_started_at,
                fight_ended_at=self._fight_ended_at,
                sent=tuple(self._sent),
                speech=tuple(self._recent_speech(now)),
                maps=self._maps,
            )
        )
        if answer is None:
            return
        if answer.setting != self._setting:
            log.info("Setting: %s", answer.setting)
            self._setting = answer.setting
        for pick in self._with_end_of_fight(answer):
            # An attack that is only part of the story must not touch the turn order.
            unannounced = pick == INITIATIVE and not self._is_fight_announced(now)
            command = COMBAT_MUSIC if unannounced else pick
            # A pause, a clear phrase or a forced command during the check wins over its answer.
            if self._paused:
                return
            touches_music = sets_music(command) or command == END_COMBAT
            if touches_music and self._music_changed_at != music_changed_at:
                continue
            if self._fits(command, now):
                self._try_to_send(command, now)
                music_changed_at = self._music_changed_at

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
        """Return the sentence said before this one, if this one may carry it on."""
        earlier = [said for said in self._speech if said.spoken_at <= sentence.spoken_at]
        if not earlier:
            return ""
        gap = sentence.spoken_at - earlier[-1].spoken_at
        return earlier[-1].text if gap <= SPLIT_PHRASE_WINDOW else ""

    def _remember(self, sentence: Sentence) -> None:
        # With several DMs, a sentence can arrive after one that was said later.
        speech = [*self._recent_speech(sentence.spoken_at), sentence]
        self._speech = sorted(speech, key=lambda said: said.spoken_at)
        self._unchecked_since = min(self._unchecked_since or sentence.spoken_at, sentence.spoken_at)

    def _recent_speech(self, now: datetime) -> list[Sentence]:
        return [said for said in self._speech if now - said.spoken_at <= self._memory]

    def _take_hints(self, commands: set[str], now: datetime) -> None:
        # Every "attack" in a fight would otherwise be a call to Claude.
        known = (
            {self._music, COMBAT_MUSIC, BOSS_MUSIC} if self._music in FIGHT_MUSIC else {self._music}
        )
        for command in commands - known:
            if _is_mood(command):
                self._mood_hinted_at = self._mood_hinted_at or now
            else:
                self._action_hinted_at = self._action_hinted_at or now

    def _next_music_check(self) -> datetime | None:
        if self._unchecked_since is None:
            return None
        due = self._mood_hinted_at or self._unchecked_since + self._longest_wait
        return max(due, self._music_changed_at + self._cooldown) if self._music_changed_at else due

    def _is_music_cooling_down(self, now: datetime) -> bool:
        return self._music_changed_at is not None and now < self._music_changed_at + self._cooldown

    def _fits(self, command: str, now: datetime) -> bool:
        """Tell whether Haiku may send this command now."""
        if command == INITIATIVE and self._turn_order_open:
            return False  # It would clear the rolls of the fight that is on.
        if command == COMBAT_MUSIC and self._music in FIGHT_MUSIC:
            return False  # A fight has its music already, and a boss keeps his to the end.
        if _is_mood(command):
            return command != self._music and not self._is_music_cooling_down(now)
        if command == END_COMBAT:
            wanted = self._in_fight or self._fight_ended_at is None
            return wanted and not self._is_music_cooling_down(now)
        if command.startswith(f"{MAP} ") and not self._has_map(command.removeprefix(f"{MAP} ")):
            log.warning("Roll20 has no map for '%s'", command)
            return False
        # Haiku still sees the words that led to an earlier command.
        return all(sent.text != command for sent in self._sent)

    def _is_fight_announced(self, now: datetime) -> bool:
        return any(
            INITIATIVE in self._phrases.triggered_commands(said.text)
            for said in self._speech
            if now - said.spoken_at <= ANNOUNCEMENT_WINDOW
        )

    def _has_map(self, name: str) -> bool:
        return name.casefold() in {known.casefold() for known in self._maps}

    def _with_end_of_fight(self, answer: Answer) -> list[str]:
        """Make sure that a fight ends in Roll20 first, before any new mood."""
        if answer.fighting or not self._in_fight:
            return answer.commands
        if not self._has_speech_since_fight_started():
            # Haiku went by the words that ended an earlier fight.
            log.info("Nothing was said since the fight started, so it goes on")
            return [text for text in answer.commands if text != END_COMBAT and not sets_music(text)]
        others = [text for text in answer.commands if text not in {END_COMBAT, *FIGHT_MUSIC}]
        return [END_COMBAT, *others]

    def _has_speech_since_fight_started(self) -> bool:
        started = self._fight_started_at
        return started is None or any(said.spoken_at > started for said in self._speech)

    def _leave_fight(self, now: datetime) -> None:
        """Take in that Roll20 closed the turn order and brought the earlier music back."""
        self._in_fight = False
        self._turn_order_open = False
        self._fight_started_at = None
        self._fight_ended_at = now
        if self._music in FIGHT_MUSIC:
            self._music = self._music_before_fight
            self._music_before_fight = None
            self._music_changed_at = None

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
        if sets_music(command):
            if command not in FIGHT_MUSIC:
                self._music_before_fight = None
            elif self._music not in FIGHT_MUSIC:
                self._music_before_fight = self._music
            if command in FIGHT_MUSIC:
                if command == INITIATIVE or not self._in_fight:
                    self._fight_started_at = now
                self._in_fight = True
                self._fight_ended_at = None
            if not (command == INITIATIVE and self._music == BOSS_MUSIC):
                self._music = command
            self._music_changed_at = now
            self._mood_hinted_at = None
        if command == INITIATIVE:
            self._turn_order_open = True
        if command == END_COMBAT:
            self._leave_fight(now)
        if command == SILENCE:
            # Otherwise Haiku could bring the music back because of what was said before.
            self._speech.clear()
            self._unchecked_since = None
        self._wake.set()
        return tabs


def _is_mood(command: str) -> bool:
    return command.split(" ")[0] == MOOD


def sets_music(command: str) -> bool:
    return _is_mood(command) or command == INITIATIVE
