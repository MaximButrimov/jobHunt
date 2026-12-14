from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from tests.support import disposable_database_url

BACKEND_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def migrated(monkeypatch: pytest.MonkeyPatch) -> Iterator[Config]:
    """Reset the disposable test database to an empty schema at the latest revision."""
    monkeypatch.setenv("JSA_DATABASE_URL", disposable_database_url())
    config = Config(BACKEND_ROOT / "alembic.ini")
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    yield config
    command.downgrade(config, "base")
