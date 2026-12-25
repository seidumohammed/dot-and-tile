"""Settings, read from environment variables or server/.env."""

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parent.parent / ".env",
        extra="ignore",
    )

    # The default matches the database made by scripts/dev_db.py.
    database_url: str = (
        "postgresql+psycopg://dot_tile:dev_dot_tile@127.0.0.1:5441/dot_tile"
    )
    # Commands that wipe and rebuild data refuse to run without this.
    demo_mode: bool = False

    @field_validator("database_url")
    @classmethod
    def name_the_driver(cls, url: str) -> str:
        """Accept the address as hosts give it, without a driver."""
        scheme, separator, rest = url.partition("://")
        if separator and scheme in {"postgres", "postgresql"}:
            return f"postgresql+psycopg://{rest}"
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
