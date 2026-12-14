"""Explicit, environment-driven configuration.

Settings are read from ``JSA_``-prefixed environment variables and, for local
development, from the repository-root ``.env`` file. Required values have no
defaults: the application refuses to start rather than guessing credentials.
"""

from functools import lru_cache
from ipaddress import ip_address
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
ASYNC_POSTGRES_SCHEME = "postgresql+asyncpg://"

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="JSA_",
        env_file=REPOSITORY_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    database_url: SecretStr = Field(
        description="SQLAlchemy async URL, e.g. postgresql+asyncpg://user:pass@127.0.0.1:5432/db",
    )
    api_host: str = "127.0.0.1"
    api_port: int = Field(default=8000, ge=1, le=65535)
    allowed_hosts: list[str] = Field(default_factory=lambda: ["127.0.0.1", "localhost"])
    cors_allowed_origins: list[str] = Field(
        default_factory=lambda: ["http://127.0.0.1:5173", "http://localhost:5173"],
    )
    log_level: LogLevel = "INFO"

    @field_validator("database_url")
    @classmethod
    def _require_async_postgres(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().startswith(ASYNC_POSTGRES_SCHEME):
            raise ValueError(f"must start with '{ASYNC_POSTGRES_SCHEME}'")
        return value

    @field_validator("api_host")
    @classmethod
    def _require_loopback_host(cls, value: str) -> str:
        # Local mode only: hosted exposure needs a separate security design.
        if value == "localhost":
            return value
        try:
            is_loopback = ip_address(value).is_loopback
        except ValueError:
            is_loopback = False
        if not is_loopback:
            raise ValueError("local mode binds to a loopback address only")
        return value

    @field_validator("allowed_hosts", "cors_allowed_origins")
    @classmethod
    def _reject_wildcards(cls, values: list[str]) -> list[str]:
        if not values:
            raise ValueError("must not be empty")
        if any("*" in value for value in values):
            raise ValueError("wildcards are not allowed")
        return values


@lru_cache
def get_settings() -> Settings:
    """Load settings once per process. Raises ``ValidationError`` if invalid."""
    return Settings()  # Required values come from the environment.
