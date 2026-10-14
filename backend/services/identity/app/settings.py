"""Service-local configuration. Validation never includes input values."""

import os
from pathlib import Path

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL, make_url

ENV_FILE = next(
    (
        parent / ".env"
        for parent in Path(__file__).resolve().parents
        if (parent / "openspec/config.yaml").is_file()
    ),
    Path("/nonexistent/.env"),
)


class DatabaseFields(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", hide_input_in_errors=True)
    db_host: str = "127.0.0.1"
    db_port: int = Field(default=5432, ge=1, le=65535)
    db_name: str = "identity"
    db_user: str = "identity_app"
    db_password: SecretStr = Field(
        validation_alias=AliasChoices("DB_PASSWORD", "IDENTITY_DB_PASSWORD")
    )


class Settings:
    def __init__(self, database_url: URL):
        self.database_url = database_url

    def __repr__(self) -> str:
        return "Settings(database_url=<redacted>)"


def load_settings() -> Settings:
    try:
        if "DATABASE_URL" in os.environ:
            if any(key.startswith("DB_") for key in os.environ):
                raise ValueError
            url = make_url(os.environ["DATABASE_URL"])
        else:
            fields = DatabaseFields(_env_file=ENV_FILE)  # type: ignore[call-arg]
            url = URL.create(
                "postgresql+psycopg",
                username=fields.db_user,
                password=fields.db_password.get_secret_value(),
                host=fields.db_host,
                port=fields.db_port,
                database=fields.db_name,
            )
        if (
            url.drivername != "postgresql+psycopg"
            or not url.host
            or not url.database
            or not url.username
            or not url.password
            or url.query
            or not 1 <= (url.port or 5432) <= 65535
        ):
            raise ValueError
        return Settings(url)
    except Exception:
        raise ValueError(
            "Invalid database configuration: check DB_PASSWORD, DB_* or DATABASE_URL"
        ) from None
