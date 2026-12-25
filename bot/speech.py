"""What speech-to-text hands to the director."""

from pydantic import AwareDatetime, BaseModel, ConfigDict


class Sentence(BaseModel):
    """Something the speaker said."""

    model_config = ConfigDict(frozen=True)

    text: str
    spoken_at: AwareDatetime  # When they started saying it.
