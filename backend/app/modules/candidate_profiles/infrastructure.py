"""SQLAlchemy persistence mapping and storage for candidate profiles and their facts.

Internal to the candidate_profiles module. Each fact's typed details are stored
as a JSON object in ``candidate_facts.details``, discriminated by ``kind``; the
domain model validates them when a row is mapped back (ADR 0005).
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, func, select, update
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from app.modules.candidate_profiles.application import WorkspaceNotFoundError
from app.modules.candidate_profiles.domain import (
    PROFILE_DISPLAY_NAME_MAX_LENGTH,
    PROFILE_HEADLINE_MAX_LENGTH,
    SOURCE_REFERENCE_MAX_LENGTH,
    CandidateFact,
    CandidateProfile,
    Education,
    FactDetails,
    FactKind,
    FactProvenance,
    FactSource,
    Language,
    LanguageProficiency,
    Link,
    Skill,
    SkillProficiency,
    VerificationStatus,
    WorkExperience,
    YearMonth,
)
from app.shared.database import Base

_ENUM_COLUMN_LENGTH = 32
_WORKSPACE_FOREIGN_KEY = "fk_candidate_profiles_workspace_id_workspaces"


def _one_of(column: str, values: type[FactKind | FactSource | VerificationStatus]) -> str:
    allowed = ", ".join(f"'{value}'" for value in values)
    return f"{column} IN ({allowed})"


class CandidateProfileRecord(Base):
    __tablename__ = "candidate_profiles"
    __table_args__ = (
        CheckConstraint("btrim(display_name) <> ''", name="display_name_not_blank"),
        CheckConstraint("display_name = btrim(display_name)", name="display_name_trimmed"),
        CheckConstraint(
            "headline IS NULL OR (btrim(headline) <> '' AND headline = btrim(headline))",
            name="headline_not_blank_and_trimmed",
        ),
        CheckConstraint("updated_at >= created_at", name="updated_at_not_before_created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    # No cascade: removing a workspace must be an explicit use case that
    # deletes its data deliberately, not a side effect. Unique: a workspace
    # describes one candidate; its index also serves the foreign key.
    workspace_id: Mapped[UUID] = mapped_column(
        ForeignKey("workspaces.id", ondelete="RESTRICT"), unique=True
    )
    display_name: Mapped[str] = mapped_column(String(PROFILE_DISPLAY_NAME_MAX_LENGTH))
    headline: Mapped[str | None] = mapped_column(String(PROFILE_HEADLINE_MAX_LENGTH))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    @classmethod
    def from_domain(cls, profile: CandidateProfile) -> CandidateProfileRecord:
        return cls(
            id=profile.id,
            workspace_id=profile.workspace_id,
            display_name=profile.display_name,
            headline=profile.headline,
            created_at=profile.created_at,
            updated_at=profile.updated_at,
        )

    def to_domain(self) -> CandidateProfile:
        return CandidateProfile(
            id=self.id,
            workspace_id=self.workspace_id,
            display_name=self.display_name,
            headline=self.headline,
            created_at=self.created_at,
            updated_at=self.updated_at,
        )


class CandidateFactRecord(Base):
    __tablename__ = "candidate_facts"
    __table_args__ = (
        CheckConstraint(_one_of("kind", FactKind), name="kind_known"),
        CheckConstraint("jsonb_typeof(details) = 'object'", name="details_is_object"),
        CheckConstraint(_one_of("source", FactSource), name="source_known"),
        CheckConstraint(
            f"(source = '{FactSource.DOCUMENT_IMPORT}') = (source_reference IS NOT NULL)",
            name="source_reference_matches_source",
        ),
        CheckConstraint(
            _one_of("verification_status", VerificationStatus), name="verification_status_known"
        ),
        CheckConstraint(
            f"(verification_status = '{VerificationStatus.VERIFIED}') = (verified_at IS NOT NULL)",
            name="verified_at_matches_status",
        ),
        CheckConstraint(
            "verified_at IS NULL OR verified_at BETWEEN created_at AND updated_at",
            name="verified_at_within_lifetime",
        ),
        CheckConstraint("updated_at >= created_at", name="updated_at_not_before_created_at"),
        # Serves the foreign key and listing a profile's facts by kind.
        Index("ix_candidate_facts_profile_id_kind", "profile_id", "kind"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    # Facts are part of their profile: deleting the profile deletes them.
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE")
    )
    kind: Mapped[str] = mapped_column(String(_ENUM_COLUMN_LENGTH))
    details: Mapped[dict[str, Any]] = mapped_column(JSONB)
    source: Mapped[str] = mapped_column(String(_ENUM_COLUMN_LENGTH))
    source_reference: Mapped[str | None] = mapped_column(String(SOURCE_REFERENCE_MAX_LENGTH))
    verification_status: Mapped[str] = mapped_column(String(_ENUM_COLUMN_LENGTH))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    @classmethod
    def from_domain(cls, fact: CandidateFact) -> CandidateFactRecord:
        return cls(
            id=fact.id,
            profile_id=fact.profile_id,
            kind=fact.kind.value,
            details=details_to_json(fact.details),
            source=fact.provenance.source.value,
            source_reference=fact.provenance.reference,
            verification_status=fact.verification_status.value,
            verified_at=fact.verified_at,
            created_at=fact.created_at,
            updated_at=fact.updated_at,
        )

    def to_domain(self) -> CandidateFact:
        return CandidateFact(
            id=self.id,
            profile_id=self.profile_id,
            details=details_from_json(FactKind(self.kind), self.details),
            provenance=FactProvenance(
                source=FactSource(self.source), reference=self.source_reference
            ),
            verification_status=VerificationStatus(self.verification_status),
            verified_at=self.verified_at,
            created_at=self.created_at,
            updated_at=self.updated_at,
        )


class SqlAlchemyCandidateProfileStore:
    """PostgreSQL implementation of ``CandidateProfileStore`` within the caller's session."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_profile_if_absent(self, profile: CandidateProfile) -> CandidateProfile:
        # INSERT ... ON CONFLICT DO NOTHING on the one-profile-per-workspace
        # constraint is atomic under concurrency: a competing insert waits for
        # the first transaction, then skips. The follow-up SELECT (a new
        # snapshot under READ COMMITTED) sees the winning row. The savepoint
        # keeps the caller's transaction usable if the workspace is missing.
        try:
            async with self._session.begin_nested():
                await self._session.execute(
                    insert(CandidateProfileRecord)
                    .values(
                        id=profile.id,
                        workspace_id=profile.workspace_id,
                        display_name=profile.display_name,
                        headline=profile.headline,
                        created_at=profile.created_at,
                        updated_at=profile.updated_at,
                    )
                    .on_conflict_do_nothing(index_elements=[CandidateProfileRecord.workspace_id])
                )
        except IntegrityError as error:
            if _WORKSPACE_FOREIGN_KEY in str(error.orig):
                raise WorkspaceNotFoundError(str(profile.workspace_id)) from None
            raise
        stored = await self.get_profile(profile.workspace_id)
        if stored is None:  # Unreachable: the row was just inserted or already existed.
            raise RuntimeError("candidate profile missing after insert")
        return stored

    async def get_profile(self, workspace_id: UUID) -> CandidateProfile | None:
        record = (
            await self._session.scalars(
                select(CandidateProfileRecord)
                .where(CandidateProfileRecord.workspace_id == workspace_id)
                .execution_options(populate_existing=True)
            )
        ).one_or_none()
        return None if record is None else record.to_domain()

    async def lock_profile(self, workspace_id: UUID) -> CandidateProfile | None:
        record = (
            await self._session.scalars(
                select(CandidateProfileRecord)
                .where(CandidateProfileRecord.workspace_id == workspace_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        ).one_or_none()
        return None if record is None else record.to_domain()

    async def update_profile(self, profile: CandidateProfile) -> None:
        await self._session.execute(
            update(CandidateProfileRecord)
            .where(CandidateProfileRecord.id == profile.id)
            .values(
                display_name=profile.display_name,
                headline=profile.headline,
                updated_at=profile.updated_at,
            )
        )

    async def add_fact(self, fact: CandidateFact) -> None:
        self._session.add(CandidateFactRecord.from_domain(fact))
        await self._session.flush()

    async def list_facts(self, profile_id: UUID) -> list[CandidateFact]:
        records = await self._session.scalars(
            select(CandidateFactRecord)
            .where(CandidateFactRecord.profile_id == profile_id)
            .order_by(CandidateFactRecord.created_at, CandidateFactRecord.id)
            .execution_options(populate_existing=True)
        )
        return [record.to_domain() for record in records]

    async def lock_fact(self, workspace_id: UUID, fact_id: UUID) -> CandidateFact | None:
        record = (
            await self._session.scalars(
                select(CandidateFactRecord)
                .join(
                    CandidateProfileRecord,
                    CandidateProfileRecord.id == CandidateFactRecord.profile_id,
                )
                .where(
                    CandidateFactRecord.id == fact_id,
                    CandidateProfileRecord.workspace_id == workspace_id,
                )
                .with_for_update(of=CandidateFactRecord)
                .execution_options(populate_existing=True)
            )
        ).one_or_none()
        return None if record is None else record.to_domain()

    async def update_fact_verification(self, fact: CandidateFact) -> None:
        await self._session.execute(
            update(CandidateFactRecord)
            .where(CandidateFactRecord.id == fact.id)
            .values(
                verification_status=fact.verification_status.value,
                verified_at=fact.verified_at,
                updated_at=fact.updated_at,
            )
        )


def details_to_json(details: FactDetails) -> dict[str, Any]:
    match details:
        case Skill(name=name, proficiency=proficiency):
            return {"name": name, "proficiency": _enum_value(proficiency)}
        case WorkExperience():
            return {
                "title": details.title,
                "organization": details.organization,
                "start": _month_to_json(details.start),
                "end": _month_to_json(details.end),
                "description": details.description,
            }
        case Education():
            return {
                "institution": details.institution,
                "qualification": details.qualification,
                "field_of_study": details.field_of_study,
                "start": _month_to_json(details.start),
                "end": _month_to_json(details.end),
            }
        case Language(code=code, proficiency=proficiency):
            return {"code": code, "proficiency": proficiency.value}
        case Link(label=label, url=url):
            return {"label": label, "url": url}


def details_from_json(kind: FactKind, data: dict[str, Any]) -> FactDetails:
    match kind:
        case FactKind.SKILL:
            proficiency = data["proficiency"]
            return Skill(
                name=data["name"],
                proficiency=None if proficiency is None else SkillProficiency(proficiency),
            )
        case FactKind.WORK_EXPERIENCE:
            start = _month_from_json(data["start"])
            if start is None:
                raise ValueError("work experience details must have a start month")
            return WorkExperience(
                title=data["title"],
                organization=data["organization"],
                start=start,
                end=_month_from_json(data["end"]),
                description=data["description"],
            )
        case FactKind.EDUCATION:
            return Education(
                institution=data["institution"],
                qualification=data["qualification"],
                field_of_study=data["field_of_study"],
                start=_month_from_json(data["start"]),
                end=_month_from_json(data["end"]),
            )
        case FactKind.LANGUAGE:
            return Language(code=data["code"], proficiency=LanguageProficiency(data["proficiency"]))
        case FactKind.LINK:
            return Link(label=data["label"], url=data["url"])


def _enum_value(value: SkillProficiency | None) -> str | None:
    return None if value is None else value.value


def _month_to_json(value: YearMonth | None) -> str | None:
    return None if value is None else f"{value.year:04d}-{value.month:02d}"


def _month_from_json(value: str | None) -> YearMonth | None:
    if value is None:
        return None
    year, month = value.split("-")
    return YearMonth(int(year), int(month))
