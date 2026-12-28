"""Hears from the browser extension when Roll20's turn order is opened or closed."""

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request

from bot.roll20.bridge import require_roll20


async def read_is_open(request: Request) -> bool:
    match await request.body():
        case b"open":
            return True
        case b"closed":
            return False
    raise HTTPException(422, "Send open or closed")


def create_turn_order_route(on_closed: Callable[[], None]) -> APIRouter:
    """Call `on_closed` each time the turn order goes from open to closed.

    The extension also reports the turn order each time it connects. So the first report, or the
    same one from a second tab, isn't a change.
    """
    router = APIRouter(dependencies=[Depends(require_roll20)])
    was_open = False

    @router.post("/turn-order", status_code=204)
    async def turn_order(is_open: Annotated[bool, Depends(read_is_open)]) -> None:
        nonlocal was_open
        closed_now = was_open and not is_open
        was_open = is_open
        if closed_now:
            on_closed()

    return router
