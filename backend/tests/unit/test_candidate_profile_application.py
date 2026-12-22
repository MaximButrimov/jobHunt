"""Candidate-profile use cases against an in-memory fake store. Synthetic data only."""

import asyncio
from collections.abc import Coroutine
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid7

import pytest

from app.modules.candidate_profiles.application import (
    DEFAULT_PROFILE_DISPLAY_NAME,
    CandidateFactNotFoundError,
    CandidateProfileNotFoundError,
    WorkspaceNotFoundError,
    add_fact,
    edit_profile,
    get_or_create_profile,
    get_profile,
    list_facts,
    verify_fact,
)
from app.modules.candidate_profiles.domain import (
    CandidateFact,
    CandidateProfile,
    FactProvenance,
    InvalidCandidateProfileError,
    Language,
    LanguageProficiency,
    Skill,
)

NOW = datetime(2026, 1, 15, 9, 30, tzinfo=UTC)
LATER = NOW + timedelta(hours=1)
WORKSPACE_ID = UUID("00000000-0000-0000-0000-0000000000a1")
OTHER_WORKSPACE_ID = UUID("00000000-0000-0000-0000-0000000000a2")
IMPORTED = FactProvenance.document_import("synthetic-cv.pdf")


class FakeCandidateProfileStore:
    """In-memory ``CandidateProfileStore`` following the port's contract."""

    def __init__(self, workspace_ids: set[UUID]) -> None:
        self.workspace_ids = workspace_ids
        self.profiles: dict[UUID, CandidateProfile] = {}
        self.facts: dict[UUID, CandidateFact] = {}
        self.verification_updates: list[CandidateFact] = []
        self.profile_updates: list[CandidateProfile] = []

    async def add_profile_if_absent(self, profile: CandidateProfile) -> CandidateProfile:
        if profile.workspace_id not in self.workspace_ids:
            raise WorkspaceNotFoundError(str(profile.workspace_id))
        return self.profiles.setdefault(profile.workspace_id, profile)

    async def get_profile(self, workspace_id: UUID) -> CandidateProfile | None:
        return self.profiles.get(workspace_id)

    async def lock_profile(self, workspace_id: UUID) -> CandidateProfile | None:
        return self.profiles.get(workspace_id)

    async def update_profile(self, profile: CandidateProfile) -> None:
        self.profile_updates.append(profile)
        self.profiles[profile.workspace_id] = profile

    async def add_fact(self, fact: CandidateFact) -> None:
        self.facts[fact.id] = fact

    async def list_facts(self, profile_id: UUID) -> list[CandidateFact]:
        facts = [fact for fact in self.facts.values() if fact.profile_id == profile_id]
        return sorted(facts, key=lambda fact: (fact.created_at, fact.id))

    async def lock_fact(self, workspace_id: UUID, fact_id: UUID) -> CandidateFact | None:
        fact = self.facts.get(fact_id)
        profile = self.profiles.get(workspace_id)
        if fact is None or profile is None or fact.profile_id != profile.id:
            return None
        return fact

    async def update_fact_verification(self, fact: CandidateFact) -> None:
        self.verification_updates.append(fact)
        self.facts[fact.id] = fact


def run[T](coroutine: Coroutine[Any, Any, T]) -> T:
    return asyncio.run(coroutine)


@pytest.fixture
def store() -> FakeCandidateProfileStore:
    return FakeCandidateProfileStore({WORKSPACE_ID, OTHER_WORKSPACE_ID})


def with_profile(store: FakeCandidateProfileStore, workspace_id: UUID = WORKSPACE_ID) -> UUID:
    return run(get_or_create_profile(store, workspace_id, now=NOW)).profile.id


# --- get_or_create_profile --------------------------------------------------------


def test_creates_a_profile_for_the_workspace(store: FakeCandidateProfileStore) -> None:
    result = run(get_or_create_profile(store, WORKSPACE_ID, now=NOW))

    assert result.created
    assert result.profile.workspace_id == WORKSPACE_ID
    assert result.profile.display_name == DEFAULT_PROFILE_DISPLAY_NAME
    assert result.profile.headline is None
    assert (result.profile.created_at, result.profile.updated_at) == (NOW, NOW)
    assert store.profiles == {WORKSPACE_ID: result.profile}


def test_returns_the_existing_profile_unchanged(store: FakeCandidateProfileStore) -> None:
    first = run(get_or_create_profile(store, WORKSPACE_ID, now=NOW))
    second = run(get_or_create_profile(store, WORKSPACE_ID, now=LATER))

    assert not second.created
    assert second.profile == first.profile
    assert second.profile.created_at == NOW


def test_each_workspace_gets_its_own_profile(store: FakeCandidateProfileStore) -> None:
    first = run(get_or_create_profile(store, WORKSPACE_ID, now=NOW))
    second = run(get_or_create_profile(store, OTHER_WORKSPACE_ID, now=NOW))

    assert second.created
    assert first.profile.id != second.profile.id


def test_unknown_workspace_is_reported(store: FakeCandidateProfileStore) -> None:
    with pytest.raises(WorkspaceNotFoundError):
        run(get_or_create_profile(store, uuid7(), now=NOW))


# --- add_fact -----------------------------------------------------------------------


def test_user_entered_fact_is_stored_verified(store: FakeCandidateProfileStore) -> None:
    profile_id = with_profile(store)

    fact = run(
        add_fact(store, WORKSPACE_ID, Skill("Python"), FactProvenance.user_entered(), now=LATER)
    )

    assert fact.profile_id == profile_id
    assert fact.is_verified
    assert fact.verified_at == LATER
    assert store.facts == {fact.id: fact}


def test_imported_fact_is_stored_unverified_with_its_source(
    store: FakeCandidateProfileStore,
) -> None:
    with_profile(store)

    fact = run(add_fact(store, WORKSPACE_ID, Skill("Python"), IMPORTED, now=LATER))

    assert not fact.is_verified
    assert fact.provenance == IMPORTED
    assert store.facts[fact.id] == fact


def test_add_fact_requires_a_profile(store: FakeCandidateProfileStore) -> None:
    with pytest.raises(CandidateProfileNotFoundError):
        run(add_fact(store, WORKSPACE_ID, Skill("Python"), IMPORTED, now=NOW))

    assert store.facts == {}


# --- list_facts ---------------------------------------------------------------------


def test_lists_only_the_workspace_facts_oldest_first(store: FakeCandidateProfileStore) -> None:
    with_profile(store)
    with_profile(store, OTHER_WORKSPACE_ID)
    newer = run(add_fact(store, WORKSPACE_ID, Skill("SQL"), IMPORTED, now=LATER))
    older = run(
        add_fact(
            store,
            WORKSPACE_ID,
            Language("es", LanguageProficiency.NATIVE),
            FactProvenance.user_entered(),
            now=NOW,
        )
    )
    run(add_fact(store, OTHER_WORKSPACE_ID, Skill("Other"), IMPORTED, now=NOW))

    assert run(list_facts(store, WORKSPACE_ID)) == [older, newer]


def test_lists_no_facts_for_a_new_profile(store: FakeCandidateProfileStore) -> None:
    with_profile(store)

    assert run(list_facts(store, WORKSPACE_ID)) == []


def test_list_facts_requires_a_profile(store: FakeCandidateProfileStore) -> None:
    with pytest.raises(CandidateProfileNotFoundError):
        run(list_facts(store, WORKSPACE_ID))


# --- verify_fact --------------------------------------------------------------------


def test_verifies_an_imported_fact_and_keeps_its_provenance(
    store: FakeCandidateProfileStore,
) -> None:
    with_profile(store)
    imported = run(add_fact(store, WORKSPACE_ID, Skill("Python"), IMPORTED, now=NOW))

    verified = run(verify_fact(store, WORKSPACE_ID, imported.id, now=LATER))

    assert verified.is_verified
    assert verified.verified_at == LATER
    assert verified.provenance == IMPORTED
    assert store.facts[imported.id] == verified
    assert store.verification_updates == [verified]


def test_verifying_a_verified_fact_writes_nothing(store: FakeCandidateProfileStore) -> None:
    with_profile(store)
    fact = run(
        add_fact(store, WORKSPACE_ID, Skill("Python"), FactProvenance.user_entered(), now=NOW)
    )

    assert run(verify_fact(store, WORKSPACE_ID, fact.id, now=LATER)) == fact
    assert store.verification_updates == []


def test_cannot_verify_another_workspace_fact(store: FakeCandidateProfileStore) -> None:
    with_profile(store)
    with_profile(store, OTHER_WORKSPACE_ID)
    other = run(add_fact(store, OTHER_WORKSPACE_ID, Skill("Python"), IMPORTED, now=NOW))

    with pytest.raises(CandidateFactNotFoundError):
        run(verify_fact(store, WORKSPACE_ID, other.id, now=LATER))

    assert not store.facts[other.id].is_verified


def test_cannot_verify_an_unknown_fact(store: FakeCandidateProfileStore) -> None:
    with_profile(store)

    with pytest.raises(CandidateFactNotFoundError):
        run(verify_fact(store, WORKSPACE_ID, uuid7(), now=LATER))


def test_verification_time_cannot_precede_the_fact(store: FakeCandidateProfileStore) -> None:
    with_profile(store)
    imported = run(add_fact(store, WORKSPACE_ID, Skill("Python"), IMPORTED, now=LATER))

    with pytest.raises(InvalidCandidateProfileError):
        run(verify_fact(store, WORKSPACE_ID, imported.id, now=NOW))

    assert store.verification_updates == []


# --- get_profile --------------------------------------------------------------------


def test_get_profile_returns_the_workspace_profile(store: FakeCandidateProfileStore) -> None:
    created = run(get_or_create_profile(store, WORKSPACE_ID, now=NOW)).profile

    assert run(get_profile(store, WORKSPACE_ID)) == created


def test_get_profile_does_not_create_one(store: FakeCandidateProfileStore) -> None:
    with pytest.raises(CandidateProfileNotFoundError):
        run(get_profile(store, WORKSPACE_ID))

    assert store.profiles == {}


# --- edit_profile -------------------------------------------------------------------


def test_edit_profile_persists_the_change(store: FakeCandidateProfileStore) -> None:
    created = run(get_or_create_profile(store, WORKSPACE_ID, now=NOW)).profile

    edited = run(
        edit_profile(store, WORKSPACE_ID, display_name="Alex", headline="Analyst", now=LATER)
    )

    assert (edited.display_name, edited.headline, edited.updated_at) == ("Alex", "Analyst", LATER)
    assert (edited.id, edited.created_at) == (created.id, created.created_at)
    assert store.profiles[WORKSPACE_ID] == edited
    assert store.profile_updates == [edited]


def test_edit_profile_keeps_omitted_fields(store: FakeCandidateProfileStore) -> None:
    run(get_or_create_profile(store, WORKSPACE_ID, now=NOW))
    run(edit_profile(store, WORKSPACE_ID, headline="Analyst", now=LATER))

    edited = run(edit_profile(store, WORKSPACE_ID, display_name="Alex", now=LATER))

    assert (edited.display_name, edited.headline) == ("Alex", "Analyst")


def test_edit_profile_without_a_change_writes_nothing(store: FakeCandidateProfileStore) -> None:
    created = run(get_or_create_profile(store, WORKSPACE_ID, now=NOW)).profile

    assert run(edit_profile(store, WORKSPACE_ID, now=LATER)) == created
    assert store.profile_updates == []


def test_edit_profile_requires_a_profile(store: FakeCandidateProfileStore) -> None:
    with pytest.raises(CandidateProfileNotFoundError):
        run(edit_profile(store, WORKSPACE_ID, display_name="Alex", now=NOW))


def test_edit_profile_rejects_invalid_values_without_writing(
    store: FakeCandidateProfileStore,
) -> None:
    run(get_or_create_profile(store, WORKSPACE_ID, now=NOW))

    with pytest.raises(InvalidCandidateProfileError):
        run(edit_profile(store, WORKSPACE_ID, display_name=" ", now=LATER))

    assert store.profile_updates == []
