"""Application lifespan and the per-request session dependency, against the
disposable PostgreSQL database. Test-only routes exercise the dependency; the
application itself adds no endpoints that use it yet."""

import asyncio
from collections.abc import Iterator
from typing import cast
from uuid import UUID

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import QueuePool, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from app.main import create_app
from app.modules.workspaces.application import DEFAULT_LOCAL_WORKSPACE_ID
from app.shared.database import DbSession
from tests.support import disposable_database_url, make_settings, requires_test_database

pytestmark = requires_test_database

INSERT_WORKSPACE = text(
    "INSERT INTO workspaces (id, name) VALUES (gen_random_uuid(), 'Synthetic request')"
)


def _workspace_ids() -> list[UUID]:
    async def query() -> list[UUID]:
        engine = create_async_engine(disposable_database_url())
        try:
            async with engine.connect() as connection:
                result = await connection.execute(text("SELECT id FROM workspaces ORDER BY id"))
                return list(result.scalars())
        finally:
            await engine.dispose()

    return asyncio.run(query())


def _add_test_routes(app: FastAPI, sessions: list[AsyncSession]) -> None:
    @app.post("/test/write-without-commit")
    async def write_without_commit(session: DbSession) -> None:
        sessions.append(session)
        await session.execute(INSERT_WORKSPACE)

    @app.post("/test/write-and-commit")
    async def write_and_commit(session: DbSession) -> None:
        sessions.append(session)
        await session.execute(INSERT_WORKSPACE)
        await session.commit()

    @app.post("/test/write-then-fail")
    async def write_then_fail(session: DbSession) -> None:
        sessions.append(session)
        await session.execute(INSERT_WORKSPACE)
        raise RuntimeError("synthetic failure")

    @app.get("/test/same-session")
    async def same_session(first: DbSession, second: DbSession) -> bool:
        sessions.append(first)
        return first is second


@pytest.fixture
def sessions() -> list[AsyncSession]:
    return []


@pytest.fixture
def client(migrated: Config, sessions: list[AsyncSession]) -> Iterator[TestClient]:
    app = create_app(make_settings(database_url=disposable_database_url()))
    _add_test_routes(app, sessions)
    with TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False) as client:
        yield client


def _checked_out_connections(client: TestClient) -> int:
    engine: AsyncEngine = cast(FastAPI, client.app).state.engine
    return cast(QueuePool, engine.sync_engine.pool).checkedout()


def test_startup_creates_default_workspace(client: TestClient) -> None:
    assert _workspace_ids() == [DEFAULT_LOCAL_WORKSPACE_ID]


def test_restart_keeps_single_default_workspace(client: TestClient) -> None:
    second_app = create_app(make_settings(database_url=disposable_database_url()))
    with TestClient(second_app, base_url="http://127.0.0.1"):
        pass

    assert _workspace_ids() == [DEFAULT_LOCAL_WORKSPACE_ID]


def test_health_still_reports_ok(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_dependency_does_not_commit_implicitly(
    client: TestClient, sessions: list[AsyncSession]
) -> None:
    response = client.post("/test/write-without-commit")

    assert response.status_code == 200
    assert _workspace_ids() == [DEFAULT_LOCAL_WORKSPACE_ID]
    assert not sessions[0].in_transaction()
    assert _checked_out_connections(client) == 0


def test_explicit_commit_persists_changes(client: TestClient, sessions: list[AsyncSession]) -> None:
    response = client.post("/test/write-and-commit")

    assert response.status_code == 200
    assert len(_workspace_ids()) == 2
    assert _checked_out_connections(client) == 0


def test_failure_rolls_back_and_releases_connection(
    client: TestClient, sessions: list[AsyncSession]
) -> None:
    response = client.post("/test/write-then-fail")

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert _workspace_ids() == [DEFAULT_LOCAL_WORKSPACE_ID]
    assert not sessions[0].in_transaction()
    assert _checked_out_connections(client) == 0


def test_one_session_per_request(client: TestClient, sessions: list[AsyncSession]) -> None:
    first = client.get("/test/same-session")
    second = client.get("/test/same-session")

    assert first.json() is True
    assert second.json() is True
    assert sessions[0] is not sessions[1]


def test_startup_fails_without_migrated_schema(migrated: Config) -> None:
    command.downgrade(migrated, "base")
    app = create_app(make_settings(database_url=disposable_database_url()))

    with pytest.raises(ProgrammingError, match="workspaces"), TestClient(app):
        pass
