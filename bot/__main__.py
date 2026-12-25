"""The bot. Start it from the repo root with `uv run python -m bot`."""

import asyncio
import contextlib

from bot.bridge import CommandStream, serve


async def run() -> None:
    stream = CommandStream()
    # The Discord listener and the director will run next to the server and share the stream.
    await serve(stream)


def main() -> None:
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(run())


if __name__ == "__main__":
    main()
