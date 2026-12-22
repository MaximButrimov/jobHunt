"""Candidate-profile use cases and the storage port they depend on.

Every use case is scoped by workspace id: a fact is only reachable through the
profile of the workspace it belongs to. Use cases never commit; the caller
owns the transaction and must commit it.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.modules.candidate_profiles.domain import (
    CandidateFact,
    CandidateProfile,
    FactDetails,
    FactProvenance,
    Unchanged,
)

# A new profile needs a display name before the user has given one; the user
# can change it with ``edit_profile``.
DEFAULT_PROFILE_DISPLAY_NAME = "My profile"


class CandidateProfileError(Exception):
    """A candidate-profile use case could not be carried out."""


class WorkspaceNotFoundError(CandidateProfileError):
    """The workspace does not exist."""


class CandidateProfileNotFoundError(CandidateProfileError):
    """The workspace has no candidate profile yet."""


class CandidateFactNotFoundError(CandidateProfileError):
    """No fact with this id belongs to the workspace's profile."""


@dataclass(frozen=True, slots=True)
class GetOrCreateProfileResult:
    profile: CandidateProfile
    created: bool
    """``False`` when the workspace already had this profile."""


class CandidateProfileStore(Protocol):
    async def add_profile_if_absent(self, profile: CandidateProfile) -> CandidateProfile:
        """Insert ``profile`` unless its workspace has one; return the workspace's profile.

        Safe under concurrency: never fails because another transaction created
        the workspace's profile first. Raises ``WorkspaceNotFoundError`` if the
        workspace does not exist, leaving the caller's transaction usable.
        """
        ...

    async def get_profile(self, workspace_id: UUID) -> CandidateProfile | None: ...

    async def lock_profile(self, workspace_id: UUID) -> CandidateProfile | None:
        """Return the workspace's profile, locked against concurrent changes until the
        transaction ends, or ``None`` if the workspace has no profile."""
        ...

    async def update_profile(self, profile: CandidateProfile) -> None:
        """Persist ``profile``'s display name, headline and ``updated_at``."""
        ...

    async def add_fact(self, fact: CandidateFact) -> None: ...

    async def list_facts(self, profile_id: UUID) -> list[CandidateFact]:
        """Return the profile's facts, oldest first."""
        ...

    async def lock_fact(self, workspace_id: UUID, fact_id: UUID) -> CandidateFact | None:
        """Return the workspace's fact, locked against concurrent changes until the
        transaction ends, or ``None`` if the workspace has no such fact."""
        ...

    async def update_fact_verification(self, fact: CandidateFact) -> None:
        """Persist ``fact``'s verification status, ``verified_at`` and ``updated_at``."""
        ...


async def get_or_create_profile(
    store: CandidateProfileStore, workspace_id: UUID, *, now: datetime
) -> GetOrCreateProfileResult:
    """Return the workspace's candidate profile, creating it on first use.

    Safe to call repeatedly and concurrently: an existing profile is returned
    unchanged and ``created`` is ``False``.
    """
    candidate = CandidateProfile.create(workspace_id, DEFAULT_PROFILE_DISPLAY_NAME, now=now)
    stored = await store.add_profile_if_absent(candidate)
    return GetOrCreateProfileResult(profile=stored, created=stored.id == candidate.id)


async def get_profile(store: CandidateProfileStore, workspace_id: UUID) -> CandidateProfile:
    """Return the workspace's candidate profile without creating one."""
    return await _require_profile(store, workspace_id)


async def edit_profile(
    store: CandidateProfileStore,
    workspace_id: UUID,
    *,
    display_name: str | Unchanged = Unchanged.UNCHANGED,
    headline: str | Unchanged | None = Unchanged.UNCHANGED,
    now: datetime,
) -> CandidateProfile:
    """Change the workspace profile's display name and/or headline.

    Omitted fields are kept; ``headline=None`` clears the headline. The profile
    is locked while it is edited, so concurrent edits of different fields do
    not overwrite each other. An edit that changes nothing writes nothing and
    keeps ``updated_at``.
    """
    profile = await store.lock_profile(workspace_id)
    if profile is None:
        raise CandidateProfileNotFoundError(str(workspace_id))
    edited = profile.edit(display_name=display_name, headline=headline, now=now)
    if edited is not profile:
        await store.update_profile(edited)
    return edited


async def add_fact(
    store: CandidateProfileStore,
    workspace_id: UUID,
    details: FactDetails,
    provenance: FactProvenance,
    *,
    now: datetime,
) -> CandidateFact:
    """Add a fact to the workspace's profile.

    User-entered facts are verified on creation; imported facts start
    unverified and must name their source.
    """
    profile = await _require_profile(store, workspace_id)
    fact = CandidateFact.create(profile.id, details, provenance, now=now)
    await store.add_fact(fact)
    return fact


async def list_facts(store: CandidateProfileStore, workspace_id: UUID) -> list[CandidateFact]:
    """Return the facts of the workspace's profile, oldest first."""
    profile = await _require_profile(store, workspace_id)
    return await store.list_facts(profile.id)


async def verify_fact(
    store: CandidateProfileStore, workspace_id: UUID, fact_id: UUID, *, now: datetime
) -> CandidateFact:
    """Mark the workspace's fact as confirmed by the user.

    Verifying an already verified fact returns it unchanged, keeping its
    original ``verified_at``.
    """
    fact = await store.lock_fact(workspace_id, fact_id)
    if fact is None:
        raise CandidateFactNotFoundError(str(fact_id))
    verified = fact.verify(now=now)
    if verified is not fact:
        await store.update_fact_verification(verified)
    return verified


async def _require_profile(store: CandidateProfileStore, workspace_id: UUID) -> CandidateProfile:
    profile = await store.get_profile(workspace_id)
    if profile is None:
        raise CandidateProfileNotFoundError(str(workspace_id))
    return profile
