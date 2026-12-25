"""Settings and secrets, read from environment variables or the .env file."""

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # SecretStr keeps the token out of logs and error messages.
    discord_bot_token: SecretStr
