"""Candidate-profile migration and persistence mapping against a real PostgreSQL database.

Set ``JSA_TEST_DATABASE_URL`` to a **disposable** database (async URL). These
tests downgrade it to an empty schema. They are skipped when it is not set;
CI always sets it. All profile data is synthetic.
"""

import asyncio
import json
from collections.abc import Callable, Coroutine
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, Inspector, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession, create_async_engine

from app.modules.candidate_profiles.domain import (
    CandidateFact,
    CandidateProfile,
    Education,
    FactDetails,
    FactProvenance,
    Language,
    LanguageProficiency,
    Link,
    Skill,
    SkillProficiency,
    WorkExperience,
    YearMonth,
)
from app.modules.candidate_profiles.infrastructure import (
    CandidateFactRecord,
    CandidateProfileRecord,
)
from tests.support import disposable_database_url, requires_test_database

pytestmark = requires_test_database

NOW = datetime(2026, 1, 15, 9, 30, tzinfo=UTC)
WORKSPACE_ID = UUID("00000000-0000-0000-0000-0000000000a1")
PROFILE_ID = UUID("00000000-0000-0000-0000-0000000000b1")
WORKSPACES_REVISION = "934839e6a9b7"
CANDIDATE_TABLES_REVISION = "e1bf5a508eb9"


def _run[T](work: Callable[[AsyncConnection], Coroutine[Any, Any, T]]) -> T:
    """Run ``work`` in one transaction that is always rolled back."""

    async def runner() -> T:
        engine = create_async_engine(disposable_database_url())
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


async def _insert_workspace_and_profile(connection: AsyncConnection) -> None:
    await connection.execute(
        text("INSERT INTO workspaces (id, name) VALUES (:id, 'Synthetic')"), {"id": WORKSPACE_ID}
    )
    await connection.execute(
        text(
            "INSERT INTO candidate_profiles (id, workspace_id, display_name) "
            "VALUES (:id, :workspace_id, 'Alex Example')"
        ),
        {"id": PROFILE_ID, "workspace_id": WORKSPACE_ID},
    )


def _valid_fact_row(**overrides: Any) -> dict[str, Any]:
    return {
        "profile_id": PROFILE_ID,
        "kind": "skill",
        "details": json.dumps({"name": "Synthetic skill", "proficiency": None}),
        "source": "user_entered",
        "source_reference": None,
        "verification_status": "verified",
        "verified_at": NOW,
        "created_at": NOW,
        "updated_at": NOW,
        **overrides,
    }


async def _insert_fact(connection: AsyncConnection, row: dict[str, Any]) -> None:
    await connection.execute(
        text(
            "INSERT INTO candidate_facts (id, profile_id, kind, details, source, "
            "source_reference, verification_status, verified_at, created_at, updated_at) "
            "VALUES (gen_random_uuid(), :profile_id, :kind, CAST(:details AS jsonb), :source, "
            ":source_reference, :verification_status, :verified_at, :created_at, :updated_at)"
        ),
        row,
    )


def _describe_keys(inspector: Inspector, table: str) -> dict[str, dict[str, list[str]]]:
    """Unique constraints, and the indexes that do not merely back one."""
    return {
        "unique": {
            str(constraint["name"]): constraint["column_names"]
            for constraint in inspector.get_unique_constraints(table)
        },
        "indexes": {
            str(index["name"]): [str(column) for column in index["column_names"]]
            for index in inspector.get_indexes(table)
            if "duplicates_constraint" not in index
        },
    }


async def _insert_profile(connection: AsyncConnection, workspace_id: UUID) -> None:
    await connection.execute(
        text(
            "INSERT INTO candidate_profiles (id, workspace_id, display_name) "
            "VALUES (gen_random_uuid(), :workspace_id, 'Alex Example')"
        ),
        {"workspace_id": workspace_id},
    )


def test_upgrade_creates_candidate_tables(migrated: Config) -> None:
    def describe(connection: Connection) -> dict[str, Any]:
        inspector = inspect(connection)
        return {
            table: {
                "columns": {
                    column["name"]: (repr(column["type"]), column["nullable"])
                    for column in inspector.get_columns(table)
                },
                "foreign_keys": [
                    (
                        key["name"],
                        key["constrained_columns"],
                        key["referred_table"],
                        key["options"].get("ondelete"),
                    )
                    for key in inspector.get_foreign_keys(table)
                ],
                **_describe_keys(inspector, table),
                "checks": {check["name"] for check in inspector.get_check_constraints(table)},
            }
            for table in ("candidate_profiles", "candidate_facts")
        }

    async def work(connection: AsyncConnection) -> dict[str, Any]:
        return await connection.run_sync(describe)

    schema = _run(work)

    profiles, facts = schema["candidate_profiles"], schema["candidate_facts"]
    assert profiles["columns"] == {
        "id": ("UUID()", False),
        "workspace_id": ("UUID()", False),
        "display_name": ("VARCHAR(length=100)", False),
        "headline": ("VARCHAR(length=200)", True),
        "created_at": ("TIMESTAMP(timezone=True)", False),
        "updated_at": ("TIMESTAMP(timezone=True)", False),
    }
    assert profiles["foreign_keys"] == [
        (
            "fk_candidate_profiles_workspace_id_workspaces",
            ["workspace_id"],
            "workspaces",
            "RESTRICT",
        )
    ]
    assert profiles["unique"] == {"uq_candidate_profiles_workspace_id": ["workspace_id"]}
    assert profiles["indexes"] == {}
    assert facts["columns"] == {
        "id": ("UUID()", False),
        "profile_id": ("UUID()", False),
        "kind": ("VARCHAR(length=32)", False),
        "details": ("JSONB(astext_type=Text())", False),
        "source": ("VARCHAR(length=32)", False),
        "source_reference": ("VARCHAR(length=200)", True),
        "verification_status": ("VARCHAR(length=32)", False),
        "verified_at": ("TIMESTAMP(timezone=True)", True),
        "created_at": ("TIMESTAMP(timezone=True)", False),
        "updated_at": ("TIMESTAMP(timezone=True)", False),
    }
    assert facts["foreign_keys"] == [
        (
            "fk_candidate_facts_profile_id_candidate_profiles",
            ["profile_id"],
            "candidate_profiles",
            "CASCADE",
        )
    ]
    assert facts["unique"] == {}
    assert facts["indexes"] == {"ix_candidate_facts_profile_id_kind": ["profile_id", "kind"]}
    assert facts["checks"] == {
        "ck_candidate_facts_kind_known",
        "ck_candidate_facts_details_is_object",
        "ck_candidate_facts_source_known",
        "ck_candidate_facts_source_reference_matches_source",
        "ck_candidate_facts_verification_status_known",
        "ck_candidate_facts_verified_at_matches_status",
        "ck_candidate_facts_verified_at_within_lifetime",
        "ck_candidate_facts_updated_at_not_before_created_at",
    }


@pytest.mark.parametrize(
    "details",
    [
        Skill("Synthetic SQL", SkillProficiency.ADVANCED),
        Skill("Synthetic spreadsheets"),
        WorkExperience(
            "Synthetic analyst",
            "Example Org",
            YearMonth(2021, 3),
            end=YearMonth(2024, 11),
            description="Synthetic description.",
        ),
        WorkExperience("Synthetic lead", "Example Org", YearMonth(2024, 12)),
        Education(
            "Example University",
            "BSc",
            field_of_study="Synthetic studies",
            start=YearMonth(2015, 9),
            end=YearMonth(2019, 6),
        ),
        Education("Example Academy", "Certificate"),
        Language("es", LanguageProficiency.NATIVE),
        Link("Portfolio", "https://portfolio.example.org/alex"),
    ],
    ids=lambda details: type(details).__name__,
)
def test_profile_and_fact_round_trip_through_mapping(
    migrated: Config, details: FactDetails
) -> None:
    profile = CandidateProfile(
        id=PROFILE_ID,
        workspace_id=WORKSPACE_ID,
        display_name="Alex Example",
        headline="Synthetic headline",
        created_at=NOW,
        updated_at=NOW,
    )
    imported = CandidateFact.create(
        PROFILE_ID, details, FactProvenance.document_import("synthetic-cv.pdf"), now=NOW
    )
    verified = imported.verify(now=NOW + timedelta(hours=1))

    async def work(
        connection: AsyncConnection,
    ) -> tuple[CandidateProfile, list[CandidateFact]]:
        await connection.execute(
            text("INSERT INTO workspaces (id, name) VALUES (:id, 'Synthetic')"),
            {"id": WORKSPACE_ID},
        )
        other = CandidateFact.create(PROFILE_ID, details, FactProvenance.user_entered(), now=NOW)
        session = AsyncSession(bind=connection)
        session.add(CandidateProfileRecord.from_domain(profile))
        await session.flush()
        session.add_all([CandidateFactRecord.from_domain(fact) for fact in (verified, other)])
        await session.flush()
        session.expunge_all()
        stored_profile = (await session.get_one(CandidateProfileRecord, PROFILE_ID)).to_domain()
        records = await session.scalars(
            select(CandidateFactRecord).order_by(CandidateFactRecord.source)
        )
        return stored_profile, [record.to_domain() for record in records]

    stored_profile, stored_facts = _run(work)

    assert stored_profile == profile
    assert stored_facts[0] == verified
    assert stored_facts[1].details == details
    assert stored_facts[1].provenance == FactProvenance.user_entered()


def test_profile_requires_an_existing_workspace(migrated: Config) -> None:
    async def work(connection: AsyncConnection) -> None:
        await connection.execute(
            text(
                "INSERT INTO candidate_profiles (id, workspace_id, display_name) "
                "VALUES (gen_random_uuid(), gen_random_uuid(), 'Alex Example')"
            )
        )

    with pytest.raises(IntegrityError, match="fk_candidate_profiles_workspace_id_workspaces"):
        _run(work)


def test_workspace_with_profiles_cannot_be_deleted(migrated: Config) -> None:
    async def work(connection: AsyncConnection) -> None:
        await _insert_workspace_and_profile(connection)
        await connection.execute(text("DELETE FROM workspaces"))

    with pytest.raises(IntegrityError, match="fk_candidate_profiles_workspace_id_workspaces"):
        _run(work)


def test_deleting_a_profile_deletes_its_facts(migrated: Config) -> None:
    async def work(connection: AsyncConnection) -> int:
        await _insert_workspace_and_profile(connection)
        await _insert_fact(connection, _valid_fact_row())
        await connection.execute(text("DELETE FROM candidate_profiles"))
        count: int = (
            await connection.execute(text("SELECT count(*) FROM candidate_facts"))
        ).scalar_one()
        return count

    assert _run(work) == 0


@pytest.mark.parametrize(
    ("overrides", "constraint"),
    [
        ({"kind": "salary"}, "ck_candidate_facts_kind_known"),
        ({"details": json.dumps(["Synthetic"])}, "ck_candidate_facts_details_is_object"),
        ({"source": "web_scrape"}, "ck_candidate_facts_source_known"),
        (
            {"source": "document_import", "source_reference": None},
            "ck_candidate_facts_source_reference_matches_source",
        ),
        (
            {"source_reference": "synthetic-cv.pdf"},
            "ck_candidate_facts_source_reference_matches_source",
        ),
        ({"verification_status": "assumed"}, "ck_candidate_facts_verification_status_known"),
        ({"verified_at": None}, "ck_candidate_facts_verified_at_matches_status"),
        (
            {"verification_status": "unverified"},
            "ck_candidate_facts_verified_at_matches_status",
        ),
        (
            {"verified_at": NOW - timedelta(seconds=1)},
            "ck_candidate_facts_verified_at_within_lifetime",
        ),
        (
            {
                "updated_at": NOW - timedelta(seconds=1),
                "verified_at": None,
                "verification_status": "unverified",
            },
            "ck_candidate_facts_updated_at_not_before_created_at",
        ),
        ({"profile_id": UUID(int=0)}, "fk_candidate_facts_profile_id_candidate_profiles"),
    ],
)
def test_database_rejects_invalid_facts(
    migrated: Config, overrides: dict[str, Any], constraint: str
) -> None:
    async def work(connection: AsyncConnection) -> None:
        await _insert_workspace_and_profile(connection)
        await _insert_fact(connection, _valid_fact_row(**overrides))

    with pytest.raises(IntegrityError, match=constraint):
        _run(work)


@pytest.mark.parametrize(
    ("display_name", "headline", "constraint"),
    [
        ("  ", None, "ck_candidate_profiles_display_name_not_blank"),
        (" Alex", None, "ck_candidate_profiles_display_name_trimmed"),
        ("Alex", " ", "ck_candidate_profiles_headline_not_blank_and_trimmed"),
        ("Alex", "Analyst ", "ck_candidate_profiles_headline_not_blank_and_trimmed"),
    ],
)
def test_database_rejects_invalid_profiles(
    migrated: Config, display_name: str, headline: str | None, constraint: str
) -> None:
    async def work(connection: AsyncConnection) -> None:
        await connection.execute(
            text("INSERT INTO workspaces (id, name) VALUES (:id, 'Synthetic')"),
            {"id": WORKSPACE_ID},
        )
        await connection.execute(
            text(
                "INSERT INTO candidate_profiles (id, workspace_id, display_name, headline) "
                "VALUES (gen_random_uuid(), :workspace_id, :display_name, :headline)"
            ),
            {"workspace_id": WORKSPACE_ID, "display_name": display_name, "headline": headline},
        )

    with pytest.raises(IntegrityError, match=constraint):
        _run(work)


def test_downgrade_removes_candidate_tables_and_keeps_workspaces(migrated: Config) -> None:
    command.downgrade(migrated, WORKSPACES_REVISION)

    async def work(connection: AsyncConnection) -> dict[str, bool]:
        def tables(sync: Connection) -> dict[str, bool]:
            inspector = inspect(sync)
            return {
                name: inspector.has_table(name)
                for name in ("workspaces", "candidate_profiles", "candidate_facts")
            }

        return await connection.run_sync(tables)

    assert _run(work) == {
        "workspaces": True,
        "candidate_profiles": False,
        "candidate_facts": False,
    }


# --- One candidate profile per workspace (revision 39cb93bcdf46) ----------------

OTHER_WORKSPACE_ID = UUID("00000000-0000-0000-0000-0000000000a2")


async def _insert_workspaces(connection: AsyncConnection) -> None:
    await connection.execute(
        text("INSERT INTO workspaces (id, name) VALUES (:first, 'First'), (:second, 'Second')"),
        {"first": WORKSPACE_ID, "second": OTHER_WORKSPACE_ID},
    )


def _commit(work: Callable[[AsyncConnection], Coroutine[Any, Any, None]]) -> None:
    """Run ``work`` in one committed transaction."""

    async def runner() -> None:
        engine = create_async_engine(disposable_database_url())
        try:
            async with engine.begin() as connection:
                await work(connection)
        finally:
            await engine.dispose()

    asyncio.run(runner())


def _profile_keys() -> dict[str, dict[str, list[str]]]:
    async def work(connection: AsyncConnection) -> dict[str, dict[str, list[str]]]:
        return await connection.run_sync(
            lambda sync: _describe_keys(inspect(sync), "candidate_profiles")
        )

    return _run(work)


def test_workspace_cannot_have_a_second_profile(migrated: Config) -> None:
    async def work(connection: AsyncConnection) -> None:
        await _insert_workspaces(connection)
        await _insert_profile(connection, WORKSPACE_ID)
        await _insert_profile(connection, WORKSPACE_ID)

    with pytest.raises(IntegrityError, match="uq_candidate_profiles_workspace_id"):
        _run(work)


def test_each_workspace_can_have_its_own_profile(migrated: Config) -> None:
    async def work(connection: AsyncConnection) -> int:
        await _insert_workspaces(connection)
        await _insert_profile(connection, WORKSPACE_ID)
        await _insert_profile(connection, OTHER_WORKSPACE_ID)
        count: int = (
            await connection.execute(text("SELECT count(*) FROM candidate_profiles"))
        ).scalar_one()
        return count

    assert _run(work) == 2


def test_downgrade_restores_index_and_allows_several_profiles(migrated: Config) -> None:
    command.downgrade(migrated, CANDIDATE_TABLES_REVISION)

    async def work(connection: AsyncConnection) -> int:
        await _insert_workspaces(connection)
        await _insert_profile(connection, WORKSPACE_ID)
        await _insert_profile(connection, WORKSPACE_ID)
        count: int = (
            await connection.execute(text("SELECT count(*) FROM candidate_profiles"))
        ).scalar_one()
        return count

    assert _profile_keys() == {
        "unique": {},
        "indexes": {"ix_candidate_profiles_workspace_id": ["workspace_id"]},
    }
    assert _run(work) == 2


def test_upgrade_refuses_a_workspace_with_several_profiles(migrated: Config) -> None:
    command.downgrade(migrated, CANDIDATE_TABLES_REVISION)

    async def seed(connection: AsyncConnection) -> None:
        await _insert_workspaces(connection)
        await _insert_profile(connection, WORKSPACE_ID)
        await _insert_profile(connection, WORKSPACE_ID)
        await _insert_profile(connection, OTHER_WORKSPACE_ID)

    _commit(seed)

    with pytest.raises(RuntimeError, match=r"1 workspace\(s\) have more than one"):
        command.upgrade(migrated, "head")

    # The failed upgrade changed nothing: the schema is still at the old revision.
    assert _profile_keys() == {
        "unique": {},
        "indexes": {"ix_candidate_profiles_workspace_id": ["workspace_id"]},
    }
