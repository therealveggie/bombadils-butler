"""Choices made in Discord that the bot remembers after a restart."""

from pathlib import Path
from typing import Self

from pydantic import BaseModel

STATE_FILE = Path("state.json")


class State(BaseModel):
    # The Discord users the bot listens to. While this is empty, that is the bot's owner.
    dm_user_ids: frozenset[int] = frozenset()

    @classmethod
    def load(cls, path: Path) -> Self:
        return cls.model_validate_json(path.read_bytes()) if path.exists() else cls()

    def save(self, path: Path) -> None:
        path.write_text(self.model_dump_json(indent=2), encoding="utf-8")
