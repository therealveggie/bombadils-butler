"""Passes commands from the bot to the Roll20 tab, through the browser extension.

The bot's parts share one CommandStream and send commands with it:

    stream.send(Command(text="mood combat"))
"""

import asyncio
from collections.abc import AsyncIterator
from typing import Annotated

import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import PlainTextResponse
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

HOST = "127.0.0.1"
PORT = 8765
ROLL20_ORIGIN = "https://app.roll20.net"


class Command(BaseModel):
    """A complete Roll20 command without its "!", such as "mood combat"."""

    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=200)

    @field_validator("text")
    @classmethod
    def check_single_line(cls, text: str) -> str:
        if not text.isprintable():
            raise ValueError("must be a single line of plain text")
        return text


class CommandStream:
    """Hands each command to every connected Roll20 tab.

    Use it only from the bot's event loop. From another thread, go through
    `loop.call_soon_threadsafe(stream.send, command)`.
    """

    def __init__(self) -> None:
        self._tabs: set[asyncio.Queue[Command]] = set()

    def send(self, command: Command) -> int:
        """Send a command and return how many tabs it went to."""
        for tab in self._tabs:
            tab.put_nowait(command)
        return len(self._tabs)

    async def listen(self) -> AsyncIterator[Command]:
        """Yield the commands sent from now on, until the tab disconnects."""
        tab: asyncio.Queue[Command] = asyncio.Queue()
        self._tabs.add(tab)
        try:
            while True:
                yield await tab.get()
        finally:
            self._tabs.discard(tab)


Origin = Annotated[str | None, Header()]


def require_roll20(origin: Origin = None) -> None:
    if origin != ROLL20_ORIGIN:
        raise HTTPException(403, "Only the Roll20 game page can listen")


def refuse_websites(origin: Origin = None) -> None:
    # Browsers add an Origin header to every POST, and curl doesn't.
    if origin is not None:
        raise HTTPException(403, "Websites can't send commands")


async def read_command(request: Request) -> Command:
    try:
        return Command(text=(await request.body()).decode())
    except (UnicodeDecodeError, ValidationError) as error:
        raise HTTPException(422, "Send one short line, such as: mood combat") from error


def create_app(stream: CommandStream) -> FastAPI:
    app = FastAPI(title="Bombadil's Butler", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(CORSMiddleware, allow_origins=[ROLL20_ORIGIN])
    # Stops a website from reaching this server through a domain name of its own.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

    @app.get("/events", response_class=EventSourceResponse, dependencies=[Depends(require_roll20)])
    async def events() -> AsyncIterator[ServerSentEvent]:
        async for command in stream.listen():
            yield ServerSentEvent(raw_data=command.text)

    # For trying commands by hand. The bot itself calls stream.send().
    @app.post("/send", response_class=PlainTextResponse, dependencies=[Depends(refuse_websites)])
    async def send(command: Annotated[Command, Depends(read_command)]) -> str:
        tabs = stream.send(command)
        if tabs == 0:
            raise HTTPException(503, "No Roll20 tab is connected")
        return f"Sent '{command.text}' to {tabs} tab(s)\n"

    return app


async def serve(stream: CommandStream, port: int = PORT) -> None:
    """Serve the stream on this PC until the bot stops."""
    # The event streams never end by themselves, so don't wait long for them on Ctrl+C.
    config = uvicorn.Config(create_app(stream), host=HOST, port=port, timeout_graceful_shutdown=1)
    await uvicorn.Server(config).serve()
