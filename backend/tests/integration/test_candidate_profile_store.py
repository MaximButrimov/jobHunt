"""Candidate-profile use cases with the PostgreSQL store, against the disposable test database.

Each use-case call runs in its own session and transaction, as a request would.
All profile data is synthetic.
"""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid7

import pytest
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.modules.candidate_profiles.application import (
    CandidateFactNotFoundError,
    GetOrCreateProfileResult,
    WorkspaceNotFoundError,
    add_fact,
    edit_profile,
    get_or_create_profile,
    list_facts,
    verify_fact,
)
from app.modules.candidate_profiles.domain import (
    CandidateFact,
    CandidateProfile,
    Education,
    FactDetails,
    FactProvenance,
    Link,
    Skill,
    WorkExperience,
    YearMonth,
)
from app.modules.candidate_profiles.infrastructure import SqlAlchemyCandidateProfileStore
from app.shared.database import create_engine, create_session_factory
from tests.support import disposable_database_url, make_settings, requires_test_database

pytestmark = requires_test_database

NOW = datetime(2026, 1, 15, 9, 30, tzinfo=UTC)
WORKSPACE_ID = UUID("00000000-0000-0000-0000-0000000000a1")
OTHER_WORKSPACE_ID = UUID("00000000-0000-0000-0000-0000000000a2")
IMPORTED = FactProvenance.document_import("synthetic-cv.pdf")
CONCURRENT_CALLS = 10

type Sessions = async_sessionmaker[AsyncSession]


def _with_sessions[T](work: Callable[[AsyncEngine, Sessions], Awaitable[T]]) -> T:
    """Create the two synthetic workspaces, then run ``work``."""

    async def runner() -> T:
        engine = create_engine(make_settings(database_url=disposable_database_url()))
        try:
            async with engine.begin() as connection:
                await connection.execute(
                    text("INSERT INTO workspaces (id, name) VALUES (:a, 'First'), (:b, 'Second')"),
                    {"a": WORKSPACE_ID, "b": OTHER_WORKSPACE_ID},
                )
            return await work(engine, create_session_factory(engine))
        finally:
            await engine.dispose()

    return asyncio.run(runner())


async def _in_transaction[T](
    sessions: Sessions, use_case: Callable[[SqlAlchemyCandidateProfileStore], Awaitable[T]]
) -> T:
    async with sessions() as session, session.begin():
        return await use_case(SqlAlchemyCandidateProfileStore(session))


async def _get_or_create(
    sessions: Sessions, workspace_id: UUID = WORKSPACE_ID, now: datetime = NOW
) -> GetOrCreateProfileResult:
    return await _in_transaction(
        sessions, lambda store: get_or_create_profile(store, workspace_id, now=now)
    )


type UseCase[T] = Callable[[SqlAlchemyCandidateProfileStore], Awaitable[T]]


def _adding(
    details: FactDetails, provenance: FactProvenance, *, now: datetime
) -> UseCase[CandidateFact]:
    return lambda store: add_fact(store, WORKSPACE_ID, details, provenance, now=now)


def _verifying(fact_id: UUID, *, now: datetime) -> UseCase[CandidateFact]:
    return lambda store: verify_fact(store, WORKSPACE_ID, fact_id, now=now)


async def _count(engine: AsyncEngine, table: str) -> int:
    async with engine.connect() as connection:
        count: int = (
            await connection.execute(text(f"SELECT count(*) FROM {table}"))  # noqa: S608
        ).scalar_one()
        return count


# --- get_or_create_profile --------------------------------------------------------


def test_creates_and_persists_a_profile(migrated: Config) -> None:
    async def work(
        engine: AsyncEngine, sessions: Sessions
    ) -> tuple[GetOrCreateProfileResult, CandidateProfile | None]:
        result = await _get_or_create(sessions)
        async with sessions() as session:
            stored = await SqlAlchemyCandidateProfileStore(session).get_profile(WORKSPACE_ID)
        return result, stored

    result, stored = _with_sessions(work)

    assert result.created
    assert stored == result.profile


def test_repeated_calls_return_the_same_profile(migrated: Config) -> None:
    async def work(engine: AsyncEngine, sessions: Sessions) -> list[GetOrCreateProfileResult]:
        return [await _get_or_create(sessions, now=NOW + timedelta(minutes=i)) for i in range(3)]

    results = _with_sessions(work)

    assert [result.created for result in results] == [True, False, False]
    assert {result.profile for result in results} == {results[0].profile}
    assert results[0].profile.created_at == NOW


def test_concurrent_calls_create_exactly_one_profile(migrated: Config) -> None:
    async def work(
        engine: AsyncEngine, sessions: Sessions
    ) -> tuple[list[GetOrCreateProfileResult], int]:
        # Each call has its own connection and transaction, racing to insert.
        results = await asyncio.gather(
            *(
                _get_or_create(sessions, now=NOW + timedelta(seconds=i))
                for i in range(CONCURRENT_CALLS)
            )
        )
        return list(results), await _count(engine, "candidate_profiles")

    results, count = _with_sessions(work)

    assert count == 1
    assert len({result.profile for result in results}) == 1
    assert sum(result.created for result in results) == 1


def test_existing_profile_is_returned_unchanged(migrated: Config) -> None:
    earlier = NOW - timedelta(days=30)

    async def work(engine: AsyncEngine, sessions: Sessions) -> GetOrCreateProfileResult:
        async with engine.begin() as connection:
            await connection.execute(
                text(
                    "INSERT INTO candidate_profiles "
                    "(id, workspace_id, display_name, created_at, updated_at) "
                    "VALUES (gen_random_uuid(), :workspace_id, 'Named by user', :at, :at)"
                ),
                {"workspace_id": WORKSPACE_ID, "at": earlier},
            )
        return await _get_or_create(sessions)

    result = _with_sessions(work)

    assert not result.created
    assert result.profile.display_name == "Named by user"
    assert result.profile.created_at == earlier


def test_each_workspace_gets_its_own_profile(migrated: Config) -> None:
    async def work(engine: AsyncEngine, sessions: Sessions) -> tuple[UUID, UUID, int]:
        first = await _get_or_create(sessions, WORKSPACE_ID)
        second = await _get_or_create(sessions, OTHER_WORKSPACE_ID)
        return (
            first.profile.workspace_id,
            second.profile.workspace_id,
            await _count(engine, "candidate_profiles"),
        )

    assert _with_sessions(work) == (WORKSPACE_ID, OTHER_WORKSPACE_ID, 2)


def test_unknown_workspace_is_reported_and_the_transaction_stays_usable(
    migrated: Config,
) -> None:
    async def work(engine: AsyncEngine, sessions: Sessions) -> int:
        async with sessions() as session, session.begin():
            store = SqlAlchemyCandidateProfileStore(session)
            with pytest.raises(WorkspaceNotFoundError):
                await get_or_create_profile(store, uuid7(), now=NOW)
            # The savepoint rolled back only the failed insert.
            await get_or_create_profile(store, WORKSPACE_ID, now=NOW)
        return await _count(engine, "candidate_profiles")

    assert _with_sessions(work) == 1


def test_uncommitted_work_is_rolled_back(migrated: Config) -> None:
    async def work(engine: AsyncEngine, sessions: Sessions) -> tuple[int, int]:
        async with sessions() as session:
            store = SqlAlchemyCandidateProfileStore(session)
            await get_or_create_profile(store, WORKSPACE_ID, now=NOW)
            await add_fact(store, WORKSPACE_ID, Skill("Python"), IMPORTED, now=NOW)
            await session.rollback()
        return await _count(engine, "candidate_profiles"), await _count(engine, "candidate_facts")

    assert _with_sessions(work) == (0, 0)


# --- Facts --------------------------------------------------------------------------


def test_added_facts_are_listed_oldest_first_for_their_workspace_only(migrated: Config) -> None:
    details: list[FactDetails] = [
        WorkExperience("Synthetic analyst", "Example Org", YearMonth(2021, 3)),
        Education("Example University", "BSc", start=YearMonth(2015, 9)),
        Link("Portfolio", "https://portfolio.example.org/alex"),
    ]

    async def work(
        engine: AsyncEngine, sessions: Sessions
    ) -> tuple[list[CandidateFact], list[CandidateFact], CandidateFact, list[CandidateFact]]:
        await _get_or_create(sessions, WORKSPACE_ID)
        await _get_or_create(sessions, OTHER_WORKSPACE_ID)
        added = [
            await _in_transaction(
                sessions,
                _adding(
                    item,
                    IMPORTED if i % 2 else FactProvenance.user_entered(),
                    # Added newest first, so listing order is not insertion order.
                    now=NOW + timedelta(minutes=10 - i),
                ),
            )
            for i, item in enumerate(details)
        ]
        other = await _in_transaction(
            sessions,
            lambda store: add_fact(store, OTHER_WORKSPACE_ID, Skill("Other"), IMPORTED, now=NOW),
        )
        listed = await _in_transaction(sessions, lambda store: list_facts(store, WORKSPACE_ID))
        others = await _in_transaction(
            sessions, lambda store: list_facts(store, OTHER_WORKSPACE_ID)
        )
        return added, listed, other, others

    added, listed, other, others = _with_sessions(work)

    assert listed == sorted(added, key=lambda fact: fact.created_at)
    assert [fact.is_verified for fact in added] == [True, False, True]
    assert others == [other]


def test_verification_is_persisted(migrated: Config) -> None:
    later = NOW + timedelta(hours=1)

    async def work(
        engine: AsyncEngine, sessions: Sessions
    ) -> tuple[CandidateFact, list[CandidateFact]]:
        await _get_or_create(sessions)
        imported = await _in_transaction(
            sessions, lambda store: add_fact(store, WORKSPACE_ID, Skill("SQL"), IMPORTED, now=NOW)
        )
        verified = await _in_transaction(
            sessions, lambda store: verify_fact(store, WORKSPACE_ID, imported.id, now=later)
        )
        return verified, await _in_transaction(
            sessions, lambda store: list_facts(store, WORKSPACE_ID)
        )

    verified, listed = _with_sessions(work)

    assert verified.is_verified
    assert verified.verified_at == later
    assert verified.provenance == IMPORTED
    assert listed == [verified]


def test_cannot_verify_another_workspace_fact(migrated: Config) -> None:
    async def work(engine: AsyncEngine, sessions: Sessions) -> list[CandidateFact]:
        await _get_or_create(sessions, WORKSPACE_ID)
        await _get_or_create(sessions, OTHER_WORKSPACE_ID)
        other = await _in_transaction(
            sessions,
            lambda store: add_fact(store, OTHER_WORKSPACE_ID, Skill("SQL"), IMPORTED, now=NOW),
        )
        with pytest.raises(CandidateFactNotFoundError):
            await _in_transaction(
                sessions, lambda store: verify_fact(store, WORKSPACE_ID, other.id, now=NOW)
            )
        return await _in_transaction(sessions, lambda store: list_facts(store, OTHER_WORKSPACE_ID))

    [other] = _with_sessions(work)

    assert not other.is_verified


def test_concurrent_verifications_agree_on_one_verified_at(migrated: Config) -> None:
    async def work(
        engine: AsyncEngine, sessions: Sessions
    ) -> tuple[list[CandidateFact], list[CandidateFact]]:
        await _get_or_create(sessions)
        imported = await _in_transaction(
            sessions, lambda store: add_fact(store, WORKSPACE_ID, Skill("SQL"), IMPORTED, now=NOW)
        )
        # The row lock makes later verifications see the first one and keep it.
        results = await asyncio.gather(
            *(
                _in_transaction(
                    sessions, _verifying(imported.id, now=NOW + timedelta(minutes=i + 1))
                )
                for i in range(CONCURRENT_CALLS)
            )
        )
        stored = await _in_transaction(sessions, lambda store: list_facts(store, WORKSPACE_ID))
        return list(results), stored

    results, [stored] = _with_sessions(work)

    assert stored.is_verified
    assert all(result == stored for result in results)


# --- Editing the profile ------------------------------------------------------------


def test_edit_is_persisted_and_keeps_identity(migrated: Config) -> None:
    later = NOW + timedelta(hours=1)

    async def work(
        engine: AsyncEngine, sessions: Sessions
    ) -> tuple[CandidateProfile, CandidateProfile, CandidateProfile | None]:
        created = (await _get_or_create(sessions)).profile
        edited = await _in_transaction(
            sessions,
            lambda store: edit_profile(
                store, WORKSPACE_ID, display_name="Alex", headline="Analyst", now=later
            ),
        )
        async with sessions() as session:
            stored = await SqlAlchemyCandidateProfileStore(session).get_profile(WORKSPACE_ID)
        return created, edited, stored

    created, edited, stored = _with_sessions(work)

    assert stored == edited
    assert (edited.display_name, edited.headline, edited.updated_at) == ("Alex", "Analyst", later)
    assert (edited.id, edited.workspace_id, edited.created_at) == (
        created.id,
        created.workspace_id,
        created.created_at,
    )


def test_concurrent_edits_of_different_fields_are_all_kept(migrated: Config) -> None:
    async def work(engine: AsyncEngine, sessions: Sessions) -> CandidateProfile | None:
        await _get_or_create(sessions)
        later = NOW + timedelta(hours=1)

        async def rename(store: SqlAlchemyCandidateProfileStore) -> CandidateProfile:
            return await edit_profile(store, WORKSPACE_ID, display_name="Alex", now=later)

        async def set_headline(store: SqlAlchemyCandidateProfileStore) -> CandidateProfile:
            return await edit_profile(store, WORKSPACE_ID, headline="Analyst", now=later)

        # The row lock serializes the edits, so neither overwrites the other.
        await asyncio.gather(
            _in_transaction(sessions, rename), _in_transaction(sessions, set_headline)
        )
        async with sessions() as session:
            return await SqlAlchemyCandidateProfileStore(session).get_profile(WORKSPACE_ID)

    stored = _with_sessions(work)

    assert stored is not None
    assert (stored.display_name, stored.headline) == ("Alex", "Analyst")
