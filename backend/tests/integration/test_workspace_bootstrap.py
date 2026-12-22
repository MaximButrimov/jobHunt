"""Default-workspace initialization against the disposable PostgreSQL database."""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.modules.workspaces.application import (
    DEFAULT_LOCAL_WORKSPACE_ID,
    DEFAULT_LOCAL_WORKSPACE_NAME,
    ensure_default_workspace,
)
from app.modules.workspaces.domain import Workspace
from app.modules.workspaces.infrastructure import SqlAlchemyWorkspaceStore
from app.shared.database import create_engine, create_session_factory
from tests.support import disposable_database_url, make_settings, requires_test_database

pytestmark = requires_test_database

NOW = datetime(2026, 1, 15, 9, 30, tzinfo=UTC)
CONCURRENT_CALLS = 10


def _with_engine[T](work: Callable[[AsyncEngine], Awaitable[T]]) -> T:
    async def runner() -> T:
        engine = create_engine(make_settings(database_url=disposable_database_url()))
        try:
            return await work(engine)
        finally:
            await engine.dispose()

    return asyncio.run(runner())


async def _ensure_in_own_transaction(
    session_factory: async_sessionmaker[AsyncSession], now: datetime
) -> Workspace:
    async with session_factory() as session, session.begin():
        return await ensure_default_workspace(SqlAlchemyWorkspaceStore(session), now=now)


async def _workspace_count(engine: AsyncEngine) -> int:
    async with engine.connect() as connection:
        count: int = (
            await connection.execute(text("SELECT count(*) FROM workspaces"))
        ).scalar_one()
        return count


def test_creates_default_workspace_on_first_call(migrated: Config) -> None:
    async def work(engine: AsyncEngine) -> tuple[Workspace, int]:
        workspace = await _ensure_in_own_transaction(create_session_factory(engine), NOW)
        return workspace, await _workspace_count(engine)

    workspace, count = _with_engine(work)

    assert workspace == Workspace(
        id=DEFAULT_LOCAL_WORKSPACE_ID,
        name=DEFAULT_LOCAL_WORKSPACE_NAME,
        created_at=NOW,
        updated_at=NOW,
    )
    assert count == 1


def test_repeated_calls_return_the_same_workspace(migrated: Config) -> None:
    async def work(engine: AsyncEngine) -> tuple[list[Workspace], int]:
        session_factory = create_session_factory(engine)
        results = [
            await _ensure_in_own_transaction(session_factory, NOW + timedelta(minutes=i))
            for i in range(3)
        ]
        return results, await _workspace_count(engine)

    results, count = _with_engine(work)

    assert results == [results[0]] * 3
    assert results[0].created_at == NOW
    assert count == 1


def test_concurrent_calls_return_the_same_workspace(migrated: Config) -> None:
    async def work(engine: AsyncEngine) -> tuple[list[Workspace], int]:
        session_factory = create_session_factory(engine)
        # Each call has its own connection and transaction, racing to insert.
        results = await asyncio.gather(
            *(
                _ensure_in_own_transaction(session_factory, NOW + timedelta(seconds=i))
                for i in range(CONCURRENT_CALLS)
            )
        )
        return list(results), await _workspace_count(engine)

    results, count = _with_engine(work)

    assert len(set(results)) == 1
    assert results[0].id == DEFAULT_LOCAL_WORKSPACE_ID
    assert count == 1


def test_existing_workspace_is_returned_unchanged(migrated: Config) -> None:
    earlier = NOW - timedelta(days=30)

    async def work(engine: AsyncEngine) -> Workspace:
        async with engine.begin() as connection:
            await connection.execute(
                text(
                    "INSERT INTO workspaces (id, name, created_at, updated_at) "
                    "VALUES (:id, 'Renamed by user', :at, :at)"
                ),
                {"id": DEFAULT_LOCAL_WORKSPACE_ID, "at": earlier},
            )
        return await _ensure_in_own_transaction(create_session_factory(engine), NOW)

    workspace = _with_engine(work)

    assert workspace.name == "Renamed by user"
    assert workspace.created_at == earlier


def test_rolled_back_initialization_leaves_no_workspace(migrated: Config) -> None:
    async def work(engine: AsyncEngine) -> int:
        async with create_session_factory(engine)() as session:
            await ensure_default_workspace(SqlAlchemyWorkspaceStore(session), now=NOW)
            await session.rollback()
        return await _workspace_count(engine)

    assert _with_engine(work) == 0
