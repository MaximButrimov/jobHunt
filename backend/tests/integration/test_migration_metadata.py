"""The migrated schema matches every module's persistence mappings.

Imports each mapping module (as ``migrations/env.py`` does) so the comparison
covers the whole schema regardless of which tests run.
"""

import asyncio
from typing import Any

from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import Connection
from sqlalchemy.ext.asyncio import create_async_engine

import app.modules.candidate_profiles.infrastructure
import app.modules.workspaces.infrastructure  # noqa: F401
from app.shared.database import Base
from tests.support import disposable_database_url, requires_test_database

pytestmark = requires_test_database


def test_migrations_match_persistence_mappings(migrated: Config) -> None:
    def diff(connection: Connection) -> list[Any]:
        context = MigrationContext.configure(connection, opts={"compare_type": True})
        differences: list[Any] = compare_metadata(context, Base.metadata)
        return differences

    async def run() -> list[Any]:
        engine = create_async_engine(disposable_database_url())
        try:
            async with engine.connect() as connection:
                return await connection.run_sync(diff)
        finally:
            await engine.dispose()

    assert asyncio.run(run()) == []
