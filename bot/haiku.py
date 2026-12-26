"""Asks Claude Haiku which command fits what the game master said."""

import logging
from datetime import datetime

import anthropic
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from bot.commands import CommandList
from bot.speech import Sentence

MODEL = "claude-haiku-5-5"
# US dollars per million tokens, for prompts up to 100,000 tokens (December 2026).
INPUT_PRICE = 0.10
OUTPUT_PRICE = 0.50

INSTRUCTIONS = """\
You run the game table for a Dungeons & Dragons game: the background music, the turn order and \
whatever else the commands below do. You get what the game master said in the last minute or so, \
transcribed from speech, so expect a few wrong words and sentences cut in two. Decide which of \
the commands should be sent now.

First write down the setting: where the party is now and what is going on, in a few words, such \
as "common room of an inn, quiet evening" or "bandit ambush on the forest road". You get your \
last answer back each time, because you only see recent speech. Copy it if nothing changed. During \
a fight, keep the place in it, because the party is usually still there when the fight ends.

Then compare the old and the new setting, and answer with the commands in the order to send them. \
Most of the time that is none. Pick one only when the scene at the table has really changed, or \
the game master asks for it. Leave out what was already sent for the same words, music \
that still fits, and anything you are not sure about. Jokes, rules talk, memories, plans, and \
places or fights that are only mentioned don't change the scene.

While no music has been set yet, a hint of where the party is is enough to pick a mood, even if \
the words are garbled: "a wind or a forest" is a forest.

If the music was set by "mood stop", the game master wants silence. Keep it silent while the \
party stays in the same place or the same fight, whatever is said about it. Only a move to \
another place, a new fight or a request for music ends the silence.

Leaving a place does change the scene, even if the game master doesn't say where the party goes. \
After "so you head out of the shop", they are outside and on their way, so the music of the \
place they left no longer fits. Pick "mood ambiance" until you know more.

Also say whether a fight is going on. It is on from the first attack or the call for initiative. \
A threat, such as a hand on a sword, is not an attack yet. \
It is over when all enemies are dead, fled, gave up or beg for their lives, the party got \
away, the game master wraps it up, or the party is at another place or scene. The game master \
often ends it in a few words and never described the enemies: "that was the last of them", \
"as you wrap up this combat" and "and we return to the plains" all end it.

A kill alone never ends a fight, even if you only heard about one enemy, because there may be \
more. "That kills it" and "he goes down" only mean one enemy less, until the game master makes \
clear that it was the last one. When in doubt, the fight goes on. A break, a joke or a rules \
question doesn't end a fight either. Neither does a place that is only part of it, such as \
someone who runs for the inn door, or enemies who come in from the forest.

There are two ways into a fight. When the game master says out loud that a fight or combat \
starts, as in "let's enter combat", or calls for initiative, send "initiative". It also starts \
the combat music, so don't add "mood combat". When enemies only attack in the story, send "mood \
combat", because the game master may still be placing them on the map. Talk about initiative \
itself, such as "what's your initiative bonus?" or a feat that adds to it, starts nothing.

A fight against a major villain or a very powerful monster gets "mood boss" instead of "mood \
combat". If the turn order should open too, send "mood boss" first and then "initiative". A \
single ogre or bandit captain is no boss. An ordinary fight can also turn into a boss fight.

"mood combat" and "initiative" don't fit while the turn order is open: that fight is on \
already. If the game master then clearly starts another fight, the last one is over, so send \
"end-combat" and then "initiative".

An attack always wins over a new place. If something grabs or bites the party on the way down into \
a dungeon, that is a fight, so send the fight music and not the dungeon's. Only the setting names \
the place.

When a fight is over, send "end-combat" at once, without waiting for the game master to ask. It \
also brings back the music from before the fight. Check whether that music fits the place where \
the party is now, because they may have moved just before the fight, during it or after it. If it \
doesn't, add the mood that fits after "end-combat". For example, tavern music doesn't fit if the \
fight ended in a cave. If the music was set by "mood stop", it stays silent after the fight too, \
so only add a mood if the party has moved to another place.

If the turn order was closed, the fight is over, whatever was said before that. The music from \
before the fight is back already, so only change it if the party is somewhere else now.

"volume up", "volume down" and "next-song" keep the mood. Asking for them doesn't change the \
scene, and after "mood stop" it isn't a request for music.

"map" and "party" move the players, so only send them when the game master asks for the map or \
the tokens. A story that takes the party to a new place is not enough. For "map", only use a name \
from the maps in Roll20, spelled the same way. If none of them is the one that the game master \
means, don't send it.

Write a command exactly as it is listed. Only replace a part in <angle brackets>, with a \
name.

Commands:
"""

log = logging.getLogger(__name__)


class SentCommand(BaseModel):
    model_config = ConfigDict(frozen=True)

    text: str
    sent_at: datetime


class Situation(BaseModel):
    """What Haiku needs to know to decide."""

    model_config = ConfigDict(frozen=True)

    now: datetime
    setting: str | None = Field(description="Haiku's last note on where the party is")
    music: str | None = Field(description="The command that set the current music")
    music_before_fight: str | None = Field(None, description="Known only while a fight is on")
    turn_order_open: bool = False
    fight_started_at: datetime | None = Field(None, description="Known only while a fight is on")
    fight_ended_at: datetime | None = Field(
        None, description="When the game master closed the turn order"
    )
    sent: tuple[SentCommand, ...] = Field((), description="What was sent lately, oldest first")
    speech: tuple[Sentence, ...]
    maps: tuple[str, ...] = Field((), description="The names of all the maps in Roll20")


class Answer(BaseModel):
    setting: str = Field(description="Where the party is now and what is going on, in a few words")
    fighting: bool = Field(description="Whether a fight is going on now")
    commands: list[str] = Field(description="Complete commands to send now, or an empty list")


class Usage(BaseModel):
    """What the calls so far have used."""

    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0

    @property
    def dollars(self) -> float:
        return (self.input_tokens * INPUT_PRICE + self.output_tokens * OUTPUT_PRICE) / 1_000_000


class Haiku:
    def __init__(self, commands: CommandList, client: anthropic.AsyncAnthropic) -> None:
        self.usage = Usage()
        self._instructions = INSTRUCTIONS + describe(commands)
        self._client = client.with_options(timeout=10, max_retries=1)

    async def choose(self, situation: Situation) -> Answer | None:
        """Return Haiku's answer, with its commands unchecked, or None without a usable one."""
        if not self._is_signed_in():
            log.warning("Not signed in to Claude, so nothing changes. Run: ant auth login")
            return None
        try:
            response = await self._client.messages.parse(
                model=MODEL,
                # Leaves room for a little thinking before the short answer.
                max_tokens=1024,
                output_config={"effort": "low"},
                system=self._instructions,
                messages=[{"role": "user", "content": to_prompt(situation)}],
                output_format=Answer,
            )
        except (anthropic.AnthropicError, ValidationError) as error:
            log.warning("No answer from Claude, so nothing changes: %s", error)
            return None
        self.usage.calls += 1
        self.usage.input_tokens += response.usage.input_tokens
        self.usage.output_tokens += response.usage.output_tokens
        answer = response.parsed_output
        if response.stop_reason != "end_turn" or answer is None:
            log.warning("No usable answer from Claude (%s)", response.stop_reason)
            return None
        return answer

    def _is_signed_in(self) -> bool:
        # Without this check, the client raises a bare TypeError on every request.
        client = self._client
        return any((client.api_key, client.auth_token, client.credentials))


def describe(commands: CommandList) -> str:
    """List every command with its guidance."""
    lines = []
    for text, guidance in commands.guidance():
        lines.append(f"- {text}: {guidance.does} Use when: {guidance.use_when}")
        lines += [f'  Example: "{example}"' for example in guidance.examples]
    return "\n".join(lines)


def to_prompt(situation: Situation) -> str:
    def ago(moment: datetime) -> str:
        return f"[{(situation.now - moment).total_seconds():.0f} s ago]"

    before = situation.music_before_fight
    before_fight = [f"Music before the fight: {before}"] if before else []
    started = situation.fight_started_at
    fight_started = (
        [f"{ago(started)} This fight started. Nothing said before that ends it."] if started else []
    )
    ended = situation.fight_ended_at
    fight_ended = [f"{ago(ended)} The turn order was closed: that fight is over."] if ended else []
    sent = [f"{ago(command.sent_at)} {command.text}" for command in situation.sent]
    speech = [f"{ago(sentence.spoken_at)} {sentence.text}" for sentence in situation.speech]
    return "\n".join(
        [
            f"Maps in Roll20: {', '.join(situation.maps) or 'none known'}",
            f"Setting so far: {situation.setting or 'not known yet'}",
            f"Music set by: {situation.music or 'nothing yet'}",
            *before_fight,
            f"Turn order: {'open' if situation.turn_order_open else 'closed'}",
            *fight_started,
            *fight_ended,
            "",
            "Already sent:",
            *(sent or ["nothing lately"]),
            "",
            "The game master said, oldest first:",
            *speech,
        ]
    )
