"""What the listener hands to the director."""

from pydantic import AwareDatetime, BaseModel, ConfigDict


class Sentence(BaseModel):
    """Something GV said."""

    model_config = ConfigDict(frozen=True)

    text: str
    spoken_at: AwareDatetime  # When GV started saying it.
