"""Lets the game master steer the director by hand, with curl on this PC."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import PlainTextResponse
from pydantic import ValidationError

from bot.commands import UnknownCommandError
from bot.director import Director
from bot.roll20.bridge import Command
from bot.speech import Sentence


def refuse_websites(origin: Annotated[str | None, Header()] = None) -> None:
    # Browsers add an Origin header to every POST, and curl doesn't.
    if origin is not None:
        raise HTTPException(403, "Websites can't control the bot")


async def read_line(request: Request) -> str:
    try:
        return Command(text=(await request.body()).decode()).text
    except (UnicodeDecodeError, ValidationError) as error:
        raise HTTPException(422, "Send one short line, such as: mood combat") from error


Line = Annotated[str, Depends(read_line)]


def create_controls(director: Director) -> APIRouter:
    router = APIRouter(
        dependencies=[Depends(refuse_websites)], default_response_class=PlainTextResponse
    )

    @router.post("/send")
    async def send(line: Line) -> str:
        """Force a command, whatever the director thinks."""
        try:
            tabs = director.force(line, datetime.now(UTC))
        except UnknownCommandError as error:
            raise HTTPException(422, str(error)) from error
        if tabs == 0:
            raise HTTPException(503, "No Roll20 tab is connected")
        return f"Sent '{line}' to {tabs} tab(s)\n"

    @router.post("/hear")
    async def hear(line: Line) -> str:
        """Pretend that the game master said something, to try the director without Discord."""
        director.hear(Sentence(text=line, spoken_at=datetime.now(UTC)))
        return "Heard\n"

    @router.post("/pause")
    async def pause() -> str:
        director.pause()
        return "Paused. The music stays as it is.\n"

    @router.post("/resume")
    async def resume() -> str:
        director.resume()
        return "Listening again\n"

    return router
