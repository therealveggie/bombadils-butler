"""Passes commands from the bot to the Roll20 tab, through the browser extension.

The director sends its commands with `CommandStream.send`.
"""

import asyncio
from collections.abc import AsyncIterator
from typing import Annotated

import uvicorn
from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, ConfigDict, Field, field_validator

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
        raise HTTPException(403, "Only the Roll20 game page can use this")


def create_app(stream: CommandStream, *routers: APIRouter) -> FastAPI:
    app = FastAPI(title="Bombadil's Butler", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(CORSMiddleware, allow_origins=[ROLL20_ORIGIN])
    # Stops a website from reaching this server through a domain name of its own.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

    @app.get("/events", response_class=EventSourceResponse, dependencies=[Depends(require_roll20)])
    async def events() -> AsyncIterator[ServerSentEvent]:
        async for command in stream.listen():
            yield ServerSentEvent(raw_data=command.text)

    for router in routers:
        app.include_router(router)
    return app


async def serve(stream: CommandStream, *routers: APIRouter, port: int = PORT) -> None:
    """Serve the stream, and any other routes, on this PC until the bot stops."""
    # The event streams never end by themselves, so don't wait long for them on Ctrl+C.
    app = create_app(stream, *routers)
    config = uvicorn.Config(app, host=HOST, port=port, timeout_graceful_shutdown=1)
    await uvicorn.Server(config).serve()
