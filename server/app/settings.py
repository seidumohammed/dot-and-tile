"""Settings, read from environment variables or server/.env."""

from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field, field_validator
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
    # The public address, for links in emails. It never comes from a
    # visit, because a visitor could then put their own site in a link.
    # Render sets the second name by itself.
    site_url: str = Field(
        "http://localhost:5680",
        validation_alias=AliasChoices("SITE_URL", "RENDER_EXTERNAL_URL"),
    )
    # The account with this email, once confirmed, becomes the first
    # owner. It does nothing when the shop has an owner.
    owner_email: str = ""
    brevo_api_key: str = ""
    mail_from: str = ""
    # Writes emails to the log. For local work only, because anyone who
    # reads a reset link can use it.
    mail_to_log: bool = False

    # Payments. Only a test key opens the checkout.
    paystack_secret_key: str = ""
    # Tests point this at a stand-in.
    paystack_url: str = "https://api.paystack.co"

    @field_validator("owner_email")
    @classmethod
    def lower_the_email(cls, email: str) -> str:
        return email.strip().lower()

    @field_validator("site_url")
    @classmethod
    def drop_the_last_slash(cls, url: str) -> str:
        return url.rstrip("/")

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
