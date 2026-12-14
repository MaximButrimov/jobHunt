"""Migration and persistence-mapping tests against a real PostgreSQL database.

Set ``JSA_TEST_DATABASE_URL`` to a **disposable** database (async URL). These
tests downgrade it to an empty schema. They are skipped when it is not set;
CI always sets it.
"""

import asyncio
import os
from collections.abc import Callable, Coroutine, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import Connection, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession, create_async_engine

from app.modules.workspaces.domain import Workspace
from app.modules.workspaces.infrastructure import WorkspaceRecord
from app.shared.database import Base
from tests.support import TEST_DATABASE_URL_VARIABLE

BACKEND_ROOT = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 1, 15, 9, 30, tzinfo=UTC)

pytestmark = pytest.mark.skipif(
    not os.environ.get(TEST_DATABASE_URL_VARIABLE),
    reason=f"{TEST_DATABASE_URL_VARIABLE} is not set",
)


def _database_url() -> str:
    return os.environ[TEST_DATABASE_URL_VARIABLE]


def _alembic_config(monkeypatch: pytest.MonkeyPatch) -> Config:
    monkeypatch.setenv("JSA_DATABASE_URL", _database_url())
    return Config(BACKEND_ROOT / "alembic.ini")


def _run[T](work: Callable[[AsyncConnection], Coroutine[Any, Any, T]]) -> T:
    """Run ``work`` in one transaction that is always rolled back."""

    async def runner() -> T:
        engine = create_async_engine(_database_url())
        try:
            async with engine.connect() as connection:
                transaction = await connection.begin()
                try:
                    return await work(connection)
                finally:
                    await transaction.rollback()
        finally:
            await engine.dispose()

    return asyncio.run(runner())


@pytest.fixture
def migrated(monkeypatch: pytest.MonkeyPatch) -> Iterator[Config]:
    config = _alembic_config(monkeypatch)
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    yield config
    command.downgrade(config, "base")


def test_upgrade_creates_workspaces_table(migrated: Config) -> None:
    def describe(connection: Connection) -> dict[str, Any]:
        inspector = inspect(connection)
        return {
            "columns": {
                column["name"]: (repr(column["type"]), column["nullable"])
                for column in inspector.get_columns("workspaces")
            },
            "primary_key": {
                key: inspector.get_pk_constraint("workspaces")[key]
                for key in ("name", "constrained_columns")
            },
            "checks": {check["name"] for check in inspector.get_check_constraints("workspaces")},
        }

    async def work(connection: AsyncConnection) -> dict[str, Any]:
        return await connection.run_sync(describe)

    schema = _run(work)

    assert schema["columns"] == {
        "id": ("UUID()", False),
        "name": ("VARCHAR(length=100)", False),
        "created_at": ("TIMESTAMP(timezone=True)", False),
        "updated_at": ("TIMESTAMP(timezone=True)", False),
    }
    assert schema["primary_key"] == {"name": "pk_workspaces", "constrained_columns": ["id"]}
    assert schema["checks"] == {
        "ck_workspaces_name_not_blank",
        "ck_workspaces_name_trimmed",
        "ck_workspaces_updated_at_not_before_created_at",
    }


def test_migrations_match_persistence_mappings(migrated: Config) -> None:
    def diff(connection: Connection) -> list[Any]:
        context = MigrationContext.configure(connection, opts={"compare_type": True})
        differences: list[Any] = compare_metadata(context, Base.metadata)
        return differences

    async def work(connection: AsyncConnection) -> list[Any]:
        return await connection.run_sync(diff)

    assert _run(work) == []


def test_workspace_round_trips_through_mapping(migrated: Config) -> None:
    workspace = Workspace.create("Synthetic workspace", now=NOW)

    async def work(connection: AsyncConnection) -> Workspace:
        session = AsyncSession(bind=connection)
        session.add(WorkspaceRecord.from_domain(workspace))
        await session.flush()
        session.expunge_all()
        record = await session.get_one(WorkspaceRecord, workspace.id)
        return record.to_domain()

    assert _run(work) == workspace


def test_timestamps_default_to_database_time(migrated: Config) -> None:
    async def work(connection: AsyncConnection) -> tuple[datetime, datetime]:
        await connection.execute(
            text("INSERT INTO workspaces (id, name) VALUES (gen_random_uuid(), 'Synthetic')")
        )
        row = (
            await connection.execute(text("SELECT created_at, updated_at FROM workspaces"))
        ).one()
        return row.created_at, row.updated_at

    created_at, updated_at = _run(work)

    assert created_at.tzinfo is not None
    assert created_at == updated_at


@pytest.mark.parametrize(
    ("name", "updated_at", "constraint"),
    [
        ("   ", NOW, "ck_workspaces_name_not_blank"),
        (" Synthetic", NOW, "ck_workspaces_name_trimmed"),
        ("Synthetic", NOW - timedelta(seconds=1), "ck_workspaces_updated_at_not_before_created_at"),
    ],
)
def test_database_rejects_invalid_rows(
    migrated: Config, name: str, updated_at: datetime, constraint: str
) -> None:
    async def work(connection: AsyncConnection) -> None:
        await connection.execute(
            text(
                "INSERT INTO workspaces (id, name, created_at, updated_at) "
                "VALUES (gen_random_uuid(), :name, :created_at, :updated_at)"
            ),
            {"name": name, "created_at": NOW, "updated_at": updated_at},
        )

    with pytest.raises(IntegrityError, match=constraint):
        _run(work)


def test_downgrade_removes_workspaces_table(migrated: Config) -> None:
    command.downgrade(migrated, "base")

    async def work(connection: AsyncConnection) -> bool:
        return await connection.run_sync(lambda sync: inspect(sync).has_table("workspaces"))

    assert _run(work) is False
