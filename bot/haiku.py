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
You run the background music and turn order for a Dungeons & Dragons game. You get what the game \
master said in the last minute or so, transcribed from speech, so expect a few wrong words and sentences cut in two. \
Decide whether one of the commands below should be sent now.

Answer with a command only when the scene at the table has really changed, or the game master \
asks for it. Answer null when the last command still fits, or when you are not sure. Jokes, \
rules talk, memories, plans, and places or fights that are only mentioned don't change the scene.

During a fight, check whether it is over: the enemies are dead, fled or surrendered, or the party \
got away. If it is over, pick the mood that fits where the party is now. A pause, a joke or one \
dead enemy doesn't end a fight.

Write a command exactly as it is listed.

Commands:
"""

log = logging.getLogger(__name__)


class Situation(BaseModel):
    """What Haiku needs to know to decide."""

    model_config = ConfigDict(frozen=True)

    now: datetime
    last_command: str | None
    speech: tuple[Sentence, ...]


class Answer(BaseModel):
    command: str | None = Field(description="A complete command from the list, or null")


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

    async def choose(self, situation: Situation) -> str | None:
        """Return Haiku's command, unchecked, or None for no change or no usable answer."""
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
        return answer.command

    def _is_signed_in(self) -> bool:
        # Without this check, the client raises a bare TypeError on every request.
        client = self._client
        return any((client.api_key, client.auth_token, client.credentials))


def describe(commands: CommandList) -> str:
    """List every complete command with its guidance."""
    lines = []
    for text, guidance in commands.complete():
        lines.append(f"- {text}: {guidance.does} Use when: {guidance.use_when}")
        lines += [f'  Example: "{example}"' for example in guidance.examples]
    return "\n".join(lines)


def to_prompt(situation: Situation) -> str:
    speech = "\n".join(
        f"[{(situation.now - sentence.spoken_at).total_seconds():.0f} s ago] {sentence.text}"
        for sentence in situation.speech
    )
    return (
        f"Last command: {situation.last_command or 'none yet'}\n\n"
        f"The game master said, oldest first:\n{speech}"
    )
