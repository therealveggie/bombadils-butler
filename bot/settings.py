"""Settings and secrets, read from environment variables or the .env file."""

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_ignore_empty=True, extra="ignore")

    # SecretStr keeps the token out of logs and error messages.
    discord_bot_token: SecretStr
    # The Discord user the bot listens to. Without it, that is the bot's owner.
    dm_user_id: int | None = None
