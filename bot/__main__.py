"""The bot. Start it from the repo root with `uv run python -m bot`."""

import asyncio
import contextlib
import logging

from bot.bridge import CommandStream, serve
from bot.listener import listen
from bot.speech import Sentence


async def show(sentences: asyncio.Queue[Sentence]) -> None:
    """Print what GV says. The director takes over from this."""
    while True:
        sentence = await sentences.get()
        print(f"{sentence.spoken_at.astimezone():%H:%M:%S}  {sentence.text}", flush=True)


async def run() -> None:
    stream = CommandStream()
    sentences: asyncio.Queue[Sentence] = asyncio.Queue()
    async with asyncio.TaskGroup() as tasks:
        others = [tasks.create_task(listen(sentences)), tasks.create_task(show(sentences))]
        await serve(stream)
        # The server returns when the bot has to stop.
        for task in others:
            task.cancel()


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(run())


if __name__ == "__main__":
    main()
