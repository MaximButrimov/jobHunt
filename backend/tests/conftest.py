import os
from collections.abc import Iterator

import pytest

from app.config import Settings, get_settings
from tests.support import TEST_DATABASE_URL_VARIABLE


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Keep the developer's environment variables and .env file out of every test."""
    for name in list(os.environ):
        if name.startswith("JSA_") and name != TEST_DATABASE_URL_VARIABLE:
            monkeypatch.delenv(name)
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
