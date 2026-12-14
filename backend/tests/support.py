"""Shared synthetic test data and builders."""

import os
from typing import Any

import pytest
from pydantic import SecretStr

from app.config import Settings

# Synthetic, local-only value. Unit and API tests never connect to it.
TEST_DATABASE_URL = "postgresql+asyncpg://jsa_test:synthetic-password@127.0.0.1:5432/jsa_test"

# Disposable PostgreSQL database (async URL) for database tests. Kept by the
# environment-isolation fixture; tests skip when it is not set. Those tests
# reset its schema, so it must never point at a real database.
TEST_DATABASE_URL_VARIABLE = "JSA_TEST_DATABASE_URL"

requires_test_database = pytest.mark.skipif(
    not os.environ.get(TEST_DATABASE_URL_VARIABLE),
    reason=f"{TEST_DATABASE_URL_VARIABLE} is not set",
)


def disposable_database_url() -> str:
    return os.environ[TEST_DATABASE_URL_VARIABLE]


def make_settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {"database_url": SecretStr(TEST_DATABASE_URL), **overrides}
    return Settings(_env_file=None, **values)
