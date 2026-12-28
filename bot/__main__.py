"""The bot. Start it from the repo root with `uv run python -m bot`."""

import asyncio
import contextlib
import logging
import sys
from datetime import UTC, datetime

import anthropic
from pydantic import ValidationError

from bot.commands import COMMANDS_FILE, CommandList, load_commands
from bot.controls import create_controls
from bot.director import Director, DirectorSettings
from bot.haiku import Haiku
from bot.listening import find_sources, listen
from bot.roll20.bridge import CommandStream, serve
from bot.roll20.maps import create_maps_route
from bot.roll20.turn_order import create_turn_order_route
from bot.settings import Settings
from bot.speech import Sentence


async def run(commands: CommandList) -> None:
    stream = CommandStream()
    sentences: asyncio.Queue[Sentence] = asyncio.Queue()
    haiku = Haiku(commands, anthropic.AsyncAnthropic())
    director = Director(commands, stream.send, haiku, DirectorSettings())
    async with asyncio.TaskGroup() as tasks:
        others = [
            tasks.create_task(listen(find_sources(Settings()), sentences)),
            tasks.create_task(director.run(sentences)),
        ]
        turn_order = create_turn_order_route(lambda: director.end_fight(datetime.now(UTC)))
        maps = create_maps_route(director.set_maps)
        await serve(stream, create_controls(director), turn_order, maps)
        # The server returns when the bot has to stop.
        for task in others:
            task.cancel()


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
