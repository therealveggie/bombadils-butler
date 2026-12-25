"""The bot. Start it from the repo root with `uv run python -m bot`."""

import asyncio
import contextlib
import logging
import sys

import anthropic
from pydantic import ValidationError

from bot.bridge import CommandStream, serve
from bot.commands import COMMANDS_FILE, CommandList, load_commands
from bot.controls import create_controls
from bot.director import Director, DirectorSettings
from bot.haiku import Haiku
from bot.speech import Sentence


async def run(commands: CommandList) -> None:
    stream = CommandStream()
    # The Discord listener will put what the game master says in here.
    sentences: asyncio.Queue[Sentence] = asyncio.Queue()
    haiku = Haiku(commands, anthropic.AsyncAnthropic())
    director = Director(commands, stream.send, haiku, DirectorSettings())
    async with asyncio.TaskGroup() as tasks:
        directing = tasks.create_task(director.run(sentences))
        await serve(stream, create_controls(director))
        directing.cancel()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    try:
        commands = load_commands()
    except ValidationError as error:
        sys.exit(f"There is a mistake in {COMMANDS_FILE}:\n{error}")
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(run(commands))


if __name__ == "__main__":
    main()
