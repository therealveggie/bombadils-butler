import asyncio
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest

from bot.commands import CommandList, ListedCommand, Parameter, UnknownCommandError, load_commands
from bot.director import FIGHT_MUSIC, Director, DirectorSettings
from bot.haiku import Answer, Situation
from bot.roll20.bridge import Command
from bot.speech import Sentence

COMMANDS = load_commands()
# With an instant phrase and a trigger word that the real list doesn't have.
MORE_COMMANDS = CommandList(
    commands=(
        # Stand-ins for the real map and party, so these tests keep their own phrases.
        *(command for command in COMMANDS.commands if command.name not in ("map", "party")),
        ListedCommand(
            name="party",
            does="Puts the party on the map.",
            use_when="The game master wants the party on the map.",
            instant_phrases=("place the party",),
            trigger_words=("party",),
        ),
        ListedCommand(
            name="map",
            does="Moves the players to another map.",
            use_when="The party goes somewhere.",
            parameter=Parameter(name="name", does="The name of the map."),
            trigger_words=("arrive",),
        ),
    )
)
Picks = str | tuple[str, ...] | None
SETTINGS = DirectorSettings(cooldown_seconds=30, check_seconds=15, memory_seconds=90)


def at(seconds: float) -> datetime:
    return datetime(2026, 1, 1, tzinfo=UTC) + timedelta(seconds=seconds)


class FakeHaiku:
    """Stands in for Claude: gives the prepared answers and keeps what it was asked."""

    def __init__(self, *answers: Picks) -> None:
        self.answers = list(answers)
        self.asked: list[Situation] = []
        self.fighting = True
        self.meanwhile: Callable[[], object] = lambda: None

    async def choose(self, situation: Situation) -> Answer | None:
        self.asked.append(situation)
        self.meanwhile()
        picks = self.answers.pop(0) or ()
        commands = [picks] if isinstance(picks, str) else list(picks)
        return Answer(
            setting=f"setting {len(self.asked)}", fighting=self.fighting, commands=commands
        )


class Table:
    """A director with a stand-in for Haiku and for Roll20."""

    def __init__(self, *answers: Picks, commands: CommandList = COMMANDS) -> None:
        self.haiku = FakeHaiku(*answers)
        self.sent: list[str] = []
        self.tabs = 1
        self.director = Director(commands, self.send, self.haiku, SETTINGS)
        self.director.set_maps(("Bree", "Rivendell", "Prancing Pony"))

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


def test_fight_music_is_listed() -> None:
    assert set(dict(COMMANDS.complete())) >= FIGHT_MUSIC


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


def test_open_turn_order_is_not_rolled_again() -> None:
    table = Table()
    table.say(0, "Roll initiative!")
    table.say(10, "Rolling initiative for the goblins.")
    assert table.sent == ["initiative"]
    table.say(40, "Did everybody roll initiative?")
    assert table.sent == ["initiative"]
    table.director.end_fight(at(50))
    table.say(60, "Roll initiative!")
    assert table.sent == ["initiative", "initiative"]


def test_announced_fight_opens_the_turn_order_once() -> None:
    table = Table("initiative")
    table.say(0, "All right, let's enter combat.")
    assert table.director.next_check() == at(0)
    table.check()
    table.say(40, "Okay, everybody roll initiative!")
    assert table.sent == ["initiative"]


def test_attack_in_the_story_never_opens_the_turn_order() -> None:
    table = Table(None, "initiative")
    table.say(0, "That was a hard fight last week.")
    table.check()
    table.say(20, "A dwarf swings a chair and hits you in the back.")
    table.check()
    assert table.sent == ["mood combat"]


def test_fight_with_only_music_still_gets_its_turn_order() -> None:
    table = Table("mood combat")
    table.say(0, "Goblins leap out and attack.")
    table.check()
    table.say(5, "Roll initiative!")
    assert table.sent == ["mood combat", "initiative"]


def test_new_fight_after_an_unnoticed_ending_gets_a_new_turn_order() -> None:
    table = Table(None, ("end-combat", "initiative"))
    table.say(0, "Roll initiative!")
    table.check()
    table.say(200, "A new fight starts, roll initiative!")
    assert table.sent == ["initiative"]
    table.check()
    assert table.haiku.asked[1].turn_order_open
    assert table.sent == ["initiative", "end-combat", "initiative"]


def test_haiku_cannot_reopen_a_turn_order_closed_during_the_check() -> None:
    table = Table("initiative")
    table.director.force("mood combat", at(0))
    table.say(5, "I need initiative from everyone.")
    table.haiku.meanwhile = lambda: table.director.end_fight(at(6))
    table.check()
    assert table.sent == ["mood combat"]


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


def test_other_speech_is_checked_a_little_later() -> None:
    table = Table("mood tavern")
    table.say(0, "You step into a warm room.")
    table.say(10, "A bard is singing.")
    assert table.director.next_check() == at(15)
    table.check()
    assert table.sent == ["mood tavern"]
    assert table.director.next_check() is None


def test_trigger_for_the_current_mood_is_not_urgent() -> None:
    table = Table()
    table.director.force("mood tavern", at(0))
    table.say(40, "The inn is still busy.")
    assert table.director.next_check() == at(55)


def test_trigger_during_the_cooldown_waits_for_its_end() -> None:
    table = Table(None)
    table.director.force("mood tavern", at(0))
    table.say(10, "You set up camp.")
    assert table.director.next_check() == at(30)
    table.check()
    assert table.sent == ["mood tavern"]


def test_fight_can_end_without_a_trigger_word() -> None:
    table = Table(None, "mood ambiance")
    table.say(0, "Roll initiative!")
    table.say(40, "Another attack, that hits.")
    assert table.director.next_check() == at(30)
    table.check()
    assert table.director.next_check() is None  # Nothing new was said.

    table.say(50, "The last goblin falls.")
    assert table.director.next_check() == at(65)
    table.check()
    assert table.sent == ["initiative", "mood ambiance"]


def test_leaving_a_fight_is_checked_at_once() -> None:
    table = Table("mood ambiance")
    table.director.force("initiative", at(0))
    table.say(40, "As you wrap up this combat, it's time to return to the outside world.")
    assert table.director.next_check() == at(40)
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
    assert table.director.music is None


def test_run_follows_the_queue_while_haiku_is_thinking() -> None:
    async def scenario() -> None:
        table = Table()
        asked, never = asyncio.Event(), asyncio.Event()

        async def think(situation: Situation) -> Answer | None:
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


def test_haiku_reads_late_sentences_in_the_order_they_were_said() -> None:
    # With two DMs, a long sentence can arrive after a short one that began later.
    table = Table(None)
    table.say(5, "He takes a seat.")
    table.say(2, "A stranger walks in from the rain.")
    assert table.director.next_check() == at(17)
    table.check()
    assert [said.spoken_at for said in table.haiku.asked[0].speech] == [at(2), at(5)]


def test_late_sentence_does_not_carry_on_a_later_one() -> None:
    table = Table()
    table.say(5, "Now roll")
    table.say(2, "initiative is a strange word.")
    assert table.sent == []


def test_split_phrase_is_found_when_a_later_sentence_arrived_first() -> None:
    table = Table()
    table.say(0, "Now roll")
    table.say(4, "Nice.")
    table.say(2, "initiative, everyone.")
    assert table.sent == ["initiative"]


def test_made_up_speech_does_not_cost_a_check() -> None:
    table = Table()
    table.director.force("initiative", at(0))
    table.say(5, "Thank you.")
    assert table.director.next_check() is None


def test_any_listed_command_works_by_voice() -> None:
    table = Table("map Rivendell", commands=MORE_COMMANDS)
    table.say(0, "Place the party!")
    table.say(5, "After three days, you arrive in Rivendell.")
    table.check()
    assert table.sent == ["party", "map Rivendell"]


def test_one_check_can_send_several_commands() -> None:
    table = Table(("map Prancing Pony", "mood tavern"), commands=MORE_COMMANDS)
    table.say(0, "You arrive at the inn.")
    table.check()
    assert table.sent == ["map Prancing Pony", "mood tavern"]


def test_other_commands_do_not_wait_for_the_music() -> None:
    table = Table(("map Bree", "mood tavern"), "mood tavern", commands=MORE_COMMANDS)
    table.director.force("mood ambiance", at(0))
    table.say(5, "You arrive at the inn in Bree.")
    assert table.director.next_check() == at(5)
    table.check()
    assert table.sent == ["mood ambiance", "map Bree"]
    assert table.director.next_check() == at(30)  # The inn isn't forgotten.
    table.check()
    assert table.sent == ["mood ambiance", "map Bree", "mood tavern"]


def test_other_commands_do_not_end_the_fight() -> None:
    table = Table("party", "mood ambiance", commands=MORE_COMMANDS)
    table.say(0, "Roll initiative!")
    table.say(10, "Let me get the party on there.")
    assert table.director.next_check() == at(10)
    table.check()
    table.say(20, "The last goblin falls.")
    assert table.director.next_check() == at(30)
    table.check()
    assert table.sent == ["initiative", "party", "mood ambiance"]


def test_haiku_does_not_repeat_a_command_for_the_same_words() -> None:
    table = Table("party", "party", commands=MORE_COMMANDS)
    table.say(0, "Put the party on the map.")
    table.check()
    table.say(40, "The party looks around.")
    table.check()
    assert table.sent == ["party"]
    assert [sent.text for sent in table.haiku.asked[1].sent] == ["party"]


def test_asking_for_initiative_works_during_combat_music() -> None:
    table = Table("initiative")
    table.director.force("mood combat", at(0))
    table.say(5, "I need initiative from everyone.")
    assert table.director.next_check() == at(5)
    table.check()
    assert table.sent == ["mood combat", "initiative"]


def test_unusable_name_is_dropped() -> None:
    table = Table("map " + "x" * 300, commands=MORE_COMMANDS)
    table.say(0, "You arrive.")
    table.check()
    assert table.sent == []


def test_haiku_gets_its_last_setting_back() -> None:
    table = Table(None, None)
    table.say(0, "You enter the cave.")
    table.check()
    table.say(300, "You enter the next room.")
    table.check()
    assert [situation.setting for situation in table.haiku.asked] == [None, "setting 1"]


def test_haiku_knows_the_music_from_before_the_fight() -> None:
    table = Table(None, "mood tavern", None)
    table.director.force("mood tavern", at(0))
    table.say(40, "Roll initiative!")
    table.director.force("mood combat", at(45))
    table.check()
    table.say(100, "That was the last one.")
    table.check()
    table.say(200, "You order another ale.")
    table.check()
    before = [situation.music_before_fight for situation in table.haiku.asked]
    assert before == ["mood tavern", "mood tavern", None]


def test_closing_the_turn_order_ends_the_fight() -> None:
    table = Table("mood ambiance")
    table.director.force("mood tavern", at(0))
    table.say(40, "Roll initiative!")
    table.director.end_fight(at(50))
    assert table.director.music == "mood tavern"
    assert table.director.next_check() == at(50)
    table.check()
    assert table.haiku.asked[0].fight_ended_at == at(50)
    assert table.sent == ["mood tavern", "initiative", "mood ambiance"]


def test_closing_the_turn_order_outside_a_fight_changes_nothing() -> None:
    table = Table()
    table.director.force("mood tavern", at(0))
    table.director.end_fight(at(50))
    assert table.director.music == "mood tavern"
    assert table.director.next_check() is None


def test_answer_from_before_the_turn_order_closed_is_dropped() -> None:
    table = Table("mood ambiance", None)
    table.director.force("mood tavern", at(0))
    table.director.force("mood combat", at(1))
    table.say(40, "One more goblin.")
    table.haiku.meanwhile = lambda: table.director.end_fight(at(51))
    table.check()
    assert table.sent == ["mood tavern", "mood combat"]
    assert table.director.next_check() == at(51)


def test_a_new_fight_forgets_that_the_last_one_ended() -> None:
    table = Table(None)
    table.say(0, "Roll initiative!")
    table.director.end_fight(at(40))
    table.say(50, "Roll initiative!")
    table.check()
    assert table.haiku.asked[0].fight_ended_at is None


def test_earlier_music_comes_back_when_haiku_only_says_that_the_fight_is_over() -> None:
    table = Table(None)
    table.haiku.fighting = False
    table.director.force("mood tavern", at(0))
    table.director.force("mood combat", at(40))
    table.say(80, "And that kills it.")
    table.check()
    assert table.sent == ["mood tavern", "mood combat", "end-combat"]
    assert table.director.music == "mood tavern"


def test_haikus_pick_for_a_new_place_wins_over_the_earlier_music() -> None:
    table = Table("mood ambiance")
    table.haiku.fighting = False
    table.director.force("mood tavern", at(0))
    table.director.force("mood combat", at(40))
    table.say(80, "You leave the dead bandits behind and ride off.")
    table.check()
    assert table.sent == ["mood tavern", "mood combat", "end-combat", "mood ambiance"]


def test_misheard_initiative_counts() -> None:
    table = Table()
    table.say(0, "ruble initiative.")
    assert table.sent == ["initiative"]


@pytest.mark.parametrize("words", ["Stop the music.", "Okay, kill the music please."])
def test_music_stops_at_once_and_old_speech_does_not_bring_it_back(words: str) -> None:
    table = Table(None)
    table.director.force("mood tavern", at(0))
    table.say(1, "The inn is packed.")
    table.say(2, words)
    assert table.sent == ["mood tavern", "mood stop"]
    assert table.director.next_check() is None
    table.say(40, "He pours you an ale.")
    table.check()
    assert [said.text for said in table.haiku.asked[0].speech] == ["He pours you an ale."]


def test_a_second_fight_can_end_soon_after_the_first() -> None:
    table = Table("end-combat", "end-combat")
    table.haiku.fighting = False
    table.director.force("mood tavern", at(0))
    for start in (0, 40):
        table.say(start, "Roll initiative!")
        table.say(start + 31, "That was the last of them.")
        table.check()
    assert table.sent == ["mood tavern", "initiative", "end-combat", "initiative", "end-combat"]
    assert table.director.music == "mood tavern"


def test_a_silent_fight_ends_in_silence() -> None:
    table = Table(None)
    table.haiku.fighting = False
    table.say(0, "Roll initiative!")
    table.say(5, "Stop the music.")
    table.say(50, "They are all dead.")
    table.check()
    assert table.sent == ["initiative", "mood stop", "end-combat"]
    assert table.director.music == "mood stop"


def test_a_fight_that_starts_during_the_check_is_not_ended() -> None:
    table = Table("end-combat")
    table.haiku.fighting = False
    table.say(0, "The inn is quiet.")
    table.haiku.meanwhile = lambda: table.say(14, "Roll initiative!")
    table.check()
    assert table.sent == ["initiative"]


@pytest.mark.parametrize("name", ["bree", "Mordor"])
def test_only_existing_maps_are_sent(name: str) -> None:
    table = Table(f"map {name}")
    table.say(0, f"Let's go to the {name} map.")
    table.check()
    assert table.sent == (["map bree"] if name == "bree" else [])
    assert table.haiku.asked[0].maps == ("Bree", "Rivendell", "Prancing Pony")


def test_volume_and_song_change_each_time_and_keep_the_mood() -> None:
    table = Table()
    table.director.force("mood tavern", at(0))
    table.say(5, "Turn the music down.")
    table.say(8, "Turn down the music.")
    table.say(12, "Turn the volume up again.")
    table.say(15, "Next song.")
    table.say(17, "Next song.")
    volume = ["volume down", "volume down", "volume up"]
    assert table.sent == ["mood tavern", *volume, "next-song", "next-song"]
    assert table.director.music == "mood tavern"


def test_a_boss_keeps_the_boss_music_until_the_fight_ends() -> None:
    table = Table(("mood boss", "initiative"), "mood combat", None)
    table.director.force("mood mine", at(0))
    table.say(40, "The lich attacks, roll for combat!")
    table.check()
    assert table.director.music == "mood boss"
    table.say(80, "He attacks again.")
    table.check()
    assert table.sent == ["mood mine", "mood boss", "initiative"]
    table.haiku.fighting = False
    table.say(120, "The lich is dead.")
    table.check()
    assert table.sent[-1] == "end-combat"
    assert table.director.music == "mood mine"


def test_words_from_before_a_fight_cannot_end_it() -> None:
    table = Table(("end-combat", "mood tavern"), None)
    table.haiku.fighting = False
    table.director.force("mood tavern", at(0))
    table.say(40, "And that's the end of combat.")
    table.say(45, "Roll initiative!")
    table.check()
    assert table.haiku.asked[0].fight_started_at == at(45)
    assert table.sent == ["mood tavern", "initiative"]
    table.say(90, "They are all dead.")
    table.check()
    assert table.sent == ["mood tavern", "initiative", "end-combat"]
