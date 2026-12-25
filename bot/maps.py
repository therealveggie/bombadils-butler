"""Hears from the browser extension which maps the Roll20 game has."""

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field, StringConstraints, TypeAdapter, ValidationError

from bot.bridge import require_roll20

MapName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=190)]
MAP_NAMES: TypeAdapter[tuple[str, ...]] = TypeAdapter(
    Annotated[tuple[MapName, ...], Field(max_length=500)]
)


async def read_names(request: Request) -> tuple[str, ...]:
    # Not a normal JSON body, because browsers would ask for permission before sending one.
    try:
        return MAP_NAMES.validate_json(await request.body())
    except ValidationError as error:
        raise HTTPException(422, "Send a JSON list of map names") from error


def create_maps_route(on_maps: Callable[[tuple[str, ...]], None]) -> APIRouter:
    """Call `on_maps` with the names of all maps, each time the extension reports them."""
    router = APIRouter(dependencies=[Depends(require_roll20)])

    @router.post("/maps", status_code=204)
    async def maps(names: Annotated[tuple[str, ...], Depends(read_names)]) -> None:
        on_maps(names)

    return router
