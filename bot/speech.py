"""What the listener hands to the director."""

from pydantic import AwareDatetime, BaseModel, ConfigDict


class Sentence(BaseModel):
    """One sentence the game master said, and when they started saying it."""

    model_config = ConfigDict(frozen=True)

    text: str
    spoken_at: AwareDatetime
