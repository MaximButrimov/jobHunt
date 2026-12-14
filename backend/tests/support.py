"""Shared synthetic test data and builders."""

from typing import Any

from pydantic import SecretStr

from app.config import Settings

# Synthetic, local-only value. Unit and API tests never connect to it.
TEST_DATABASE_URL = "postgresql+asyncpg://jsa_test:synthetic-password@127.0.0.1:5432/jsa_test"


def make_settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {"database_url": SecretStr(TEST_DATABASE_URL), **overrides}
    return Settings(_env_file=None, **values)


# Disposable PostgreSQL database (async URL) for migration tests. Kept by the
# environment-isolation fixture; tests skip when it is not set.
TEST_DATABASE_URL_VARIABLE = "JSA_TEST_DATABASE_URL"
