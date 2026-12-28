"""Hears from the browser extension which maps the Roll20 game has."""

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import TypeAdapter, ValidationError

from bot.roll20.bridge import require_roll20

# A new map in Roll20 has no name yet.
MAP_NAMES: TypeAdapter[tuple[str | None, ...]] = TypeAdapter(tuple[str | None, ...])


async def read_names(request: Request) -> tuple[str, ...]:
    # Not a normal JSON body, because browsers would ask for permission before sending one.
    try:
        names = MAP_NAMES.validate_json(await request.body())
    except ValidationError as error:
        raise HTTPException(422, "Send a JSON list of map names") from error
    return tuple(name.strip() for name in names if name and name.strip())


def create_maps_route(on_maps: Callable[[tuple[str, ...]], None]) -> APIRouter:
    """Call `on_maps` with the names of all maps, each time the extension reports them."""
    router = APIRouter(dependencies=[Depends(require_roll20)])

    @router.post("/maps", status_code=204)
    async def maps(names: Annotated[tuple[str, ...], Depends(read_names)]) -> None:
        on_maps(names)

    return router
