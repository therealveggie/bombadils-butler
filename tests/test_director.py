import asyncio
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest

from bot.bridge import Command
from bot.commands import UnknownCommandError, load_commands
from bot.director import FIGHT_COMMANDS, Director, DirectorSettings
from bot.haiku import Situation
from bot.speech import Sentence

COMMANDS = load_commands()
SETTINGS = DirectorSettings(cooldown_seconds=30, fight_check_seconds=60, memory_seconds=90)


def at(seconds: float) -> datetime:
    return datetime(2026, 1, 1, tzinfo=UTC) + timedelta(seconds=seconds)


class FakeHaiku:
    """Stands in for Claude: gives the prepared answers and keeps what it was asked."""

    def __init__(self, *answers: str | None) -> None:
        self.answers = list(answers)
        self.asked: list[Situation] = []
        self.meanwhile: Callable[[], object] = lambda: None

    async def choose(self, situation: Situation) -> str | None:
        self.asked.append(situation)
        self.meanwhile()
        return self.answers.pop(0)


class Table:
    """A director with a stand-in for Haiku and for Roll20."""

    def __init__(self, *answers: str | None) -> None:
        self.haiku = FakeHaiku(*answers)
        self.sent: list[str] = []
        self.tabs = 1
        self.director = Director(COMMANDS, self.send, self.haiku, SETTINGS)

    def send(self, command: Command) -> int:
        if self.tabs:
            self.sent.append(command.text)
        return self.tabs

    def say(self, seconds: float, text: str) -> None:
        self.director.hear(Sentence(text=text, spoken_at=at(seconds)))

    def check(self) -> None:
        due = self.director.next_check()
        assert due is not None
        asyncio.run(self.director.check(due))


def test_fight_commands_are_listed() -> None:
    assert set(dict(COMMANDS.complete())) >= FIGHT_COMMANDS


def test_clear_phrase_is_sent_without_haiku() -> None:
    table = Table()
    table.say(0, "Roll initiative!")
    assert table.sent == ["initiative"]
    assert table.haiku.asked == []


def test_clear_phrase_breaks_the_cooldown() -> None:
    table = Table()
    table.director.force("mood tavern", at(0))
    table.say(1, "Roll initiative!")
    assert table.sent == ["mood tavern", "initiative"]


def test_repeated_clear_phrase_rolls_once_per_cooldown() -> None:
    table = Table()
    table.say(0, "Roll initiative!")
    table.say(10, "Rolling initiative for the goblins.")
    assert table.sent == ["initiative"]
    table.say(40, "New fight, roll initiative!")
    assert table.sent == ["initiative", "initiative"]


def test_trigger_word_asks_haiku_at_once() -> None:
    table = Table("mood tavern")
    table.say(0, "It is late.")
    table.say(5, "You push open the door of the inn.")
    assert table.director.next_check() == at(5)
    table.check()
    assert table.sent == ["mood tavern"]
    assert [said.text for said in table.haiku.asked[0].speech] == [
        "It is late.",
        "You push open the door of the inn.",
    ]
    assert table.director.next_check() is None


def test_other_speech_costs_nothing() -> None:
    table = Table()
    table.say(0, "Pass me the crisps.")
    assert table.director.next_check() is None


def test_trigger_for_the_current_mood_is_ignored() -> None:
    table = Table()
    table.director.force("mood tavern", at(0))
    table.say(40, "The inn is still busy.")
    assert table.director.next_check() is None


def test_trigger_during_the_cooldown_waits_for_its_end() -> None:
    table = Table(None)
    table.director.force("mood tavern", at(0))
    table.say(10, "You set up camp.")
    assert table.director.next_check() == at(30)
    table.check()
    assert table.sent == ["mood tavern"]


def test_fight_is_checked_every_minute_when_there_is_new_speech() -> None:
    table = Table(None, "mood ambiance")
    table.say(0, "Roll initiative!")
    table.check()
    assert table.haiku.asked[0].now == at(60)
    assert table.director.next_check() is None  # Nothing new was said.

    table.say(70, "Another attack, that hits.")
    table.say(80, "The last goblin falls.")
    assert table.director.next_check() == at(120)
    table.check()
    assert table.sent == ["initiative", "mood ambiance"]


@pytest.mark.parametrize("answer", ["mood party", "!mood tavern", "mood", ""])
def test_unlisted_answer_is_dropped(answer: str) -> None:
    table = Table(answer)
    table.say(0, "The inn is full.")
    table.check()
    assert table.sent == []


@pytest.mark.parametrize("answer", ["initiative", "mood combat"])
def test_haiku_cannot_restart_a_fight_with_initiative(answer: str) -> None:
    table = Table(answer)
    table.say(0, "Roll initiative!")
    table.check()
    assert table.sent == ["initiative"]


def test_clear_phrase_during_a_check_wins() -> None:
    table = Table("mood tavern")
    table.say(0, "The inn is full.")
    table.haiku.meanwhile = lambda: table.say(1, "Roll initiative!")
    table.check()
    assert table.sent == ["initiative"]


def test_haiku_only_reads_recent_speech() -> None:
    table = Table(None)
    table.say(0, "Long ago.")
    table.say(100, "The inn is full.")
    table.check()
    assert [said.text for said in table.haiku.asked[0].speech] == ["The inn is full."]


def test_paused_bot_only_obeys_force() -> None:
    table = Table()
    table.say(0, "The inn is full.")
    table.director.pause()
    table.say(1, "Roll initiative!")
    assert table.director.next_check() is None
    table.director.force("mood ambiance", at(2))
    assert table.sent == ["mood ambiance"]
    table.director.resume()
    table.say(3, "Roll initiative!")
    assert table.sent == ["mood ambiance", "initiative"]


def test_pause_during_a_check_wins() -> None:
    table = Table("mood tavern")
    table.say(0, "The inn is full.")
    table.haiku.meanwhile = table.director.pause
    table.check()
    assert table.sent == []


def test_forced_command_must_be_listed() -> None:
    with pytest.raises(UnknownCommandError):
        Table().director.force("mood party", at(0))


def test_command_without_a_tab_is_not_remembered() -> None:
    table = Table()
    table.tabs = 0
    table.say(0, "Roll initiative!")
    assert table.director.last_command is None


def test_run_follows_the_queue_while_haiku_is_thinking() -> None:
    async def scenario() -> None:
        table = Table()
        asked, never = asyncio.Event(), asyncio.Event()

        async def think(situation: Situation) -> str | None:
            asked.set()
            await never.wait()
            return None

        table.haiku.choose = think  # type: ignore[method-assign]
        sentences: asyncio.Queue[Sentence] = asyncio.Queue()
        running = asyncio.create_task(table.director.run(sentences))
        sentences.put_nowait(Sentence(text="The inn is full.", spoken_at=datetime.now(UTC)))
        await asked.wait()
        sentences.put_nowait(Sentence(text="Roll initiative!", spoken_at=datetime.now(UTC)))
        while not table.sent:
            await asyncio.sleep(0)
        assert table.sent == ["initiative"]
        running.cancel()

    asyncio.run(asyncio.wait_for(scenario(), timeout=5))


def test_clear_phrase_can_be_split_by_a_hesitation() -> None:
    table = Table()
    table.say(0, "Okay, roll.")
    table.say(1, "Thank you.")
    table.say(2, "Initiative.")
    assert table.sent == ["initiative"]


def test_sentences_far_apart_are_not_joined() -> None:
    table = Table()
    table.say(0, "Okay, roll.")
    table.say(20, "Initiative.")
    assert table.sent == []


def test_made_up_speech_does_not_cost_a_check() -> None:
    table = Table()
    table.director.force("initiative", at(0))
    table.say(5, "Thank you.")
    assert table.director.next_check() is None
