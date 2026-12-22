"""Candidate-profile domain model. Free of framework and persistence dependencies.

A ``CandidateProfile`` belongs to one workspace and holds no contact details or
other sensitive personal data. The candidate's background is recorded as
``CandidateFact`` entries, each with typed details (a skill, a work experience,
an education entry, a language or a link), its provenance and its verification
state. Only facts the user has verified may later back generated material.
"""

from dataclasses import dataclass, replace
from datetime import datetime
from enum import Enum, StrEnum
from typing import ClassVar
from urllib.parse import urlsplit
from uuid import UUID, uuid7

PROFILE_DISPLAY_NAME_MAX_LENGTH = 100
PROFILE_HEADLINE_MAX_LENGTH = 200
SHORT_TEXT_MAX_LENGTH = 200
DESCRIPTION_MAX_LENGTH = 2000
LINK_URL_MAX_LENGTH = 2048
SOURCE_REFERENCE_MAX_LENGTH = 200

_MIN_YEAR = 1900
_MAX_YEAR = 2999
_MONTHS_IN_YEAR = 12
_LINK_SCHEMES = frozenset({"http", "https"})


class InvalidCandidateProfileError(ValueError):
    """A candidate-profile or candidate-fact value violates a domain invariant."""


class Unchanged(Enum):
    """Marks an edit argument that was not given, as distinct from ``None``."""

    UNCHANGED = "unchanged"


class FactKind(StrEnum):
    SKILL = "skill"
    WORK_EXPERIENCE = "work_experience"
    EDUCATION = "education"
    LANGUAGE = "language"
    LINK = "link"


class FactSource(StrEnum):
    """Where a fact came from."""

    USER_ENTERED = "user_entered"
    DOCUMENT_IMPORT = "document_import"


class VerificationStatus(StrEnum):
    UNVERIFIED = "unverified"
    VERIFIED = "verified"


class SkillProficiency(StrEnum):
    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"
    EXPERT = "expert"


class LanguageProficiency(StrEnum):
    """CEFR levels, plus native or bilingual command of the language."""

    A1 = "A1"
    A2 = "A2"
    B1 = "B1"
    B2 = "B2"
    C1 = "C1"
    C2 = "C2"
    NATIVE = "native"


@dataclass(frozen=True, slots=True, order=True)
class YearMonth:
    """A calendar month: the usual precision of dates on a CV."""

    year: int
    month: int

    def __post_init__(self) -> None:
        if not _MIN_YEAR <= self.year <= _MAX_YEAR:
            raise InvalidCandidateProfileError(f"year must be between {_MIN_YEAR} and {_MAX_YEAR}")
        if not 1 <= self.month <= _MONTHS_IN_YEAR:
            raise InvalidCandidateProfileError("month must be between 1 and 12")


@dataclass(frozen=True, slots=True)
class Skill:
    kind: ClassVar[FactKind] = FactKind.SKILL

    name: str
    proficiency: SkillProficiency | None = None

    def __post_init__(self) -> None:
        _require_text(self.name, "name", SHORT_TEXT_MAX_LENGTH)


@dataclass(frozen=True, slots=True)
class WorkExperience:
    kind: ClassVar[FactKind] = FactKind.WORK_EXPERIENCE

    title: str
    organization: str
    start: YearMonth
    end: YearMonth | None = None
    """``None`` means the position is current."""
    description: str | None = None

    def __post_init__(self) -> None:
        _require_text(self.title, "title", SHORT_TEXT_MAX_LENGTH)
        _require_text(self.organization, "organization", SHORT_TEXT_MAX_LENGTH)
        _optional_text(self.description, "description", DESCRIPTION_MAX_LENGTH)
        _validate_period(self.start, self.end)


@dataclass(frozen=True, slots=True)
class Education:
    kind: ClassVar[FactKind] = FactKind.EDUCATION

    institution: str
    qualification: str
    field_of_study: str | None = None
    start: YearMonth | None = None
    end: YearMonth | None = None

    def __post_init__(self) -> None:
        _require_text(self.institution, "institution", SHORT_TEXT_MAX_LENGTH)
        _require_text(self.qualification, "qualification", SHORT_TEXT_MAX_LENGTH)
        _optional_text(self.field_of_study, "field_of_study", SHORT_TEXT_MAX_LENGTH)
        _validate_period(self.start, self.end)


@dataclass(frozen=True, slots=True)
class Language:
    kind: ClassVar[FactKind] = FactKind.LANGUAGE

    code: str
    """ISO 639 language code in lower case, such as ``es`` or ``en``."""
    proficiency: LanguageProficiency

    def __post_init__(self) -> None:
        if not (2 <= len(self.code) <= 3 and self.code.isascii() and self.code.isalpha()):
            raise InvalidCandidateProfileError("code must be a 2- or 3-letter ISO 639 code")
        if not self.code.islower():
            raise InvalidCandidateProfileError("code must be lower case")


@dataclass(frozen=True, slots=True)
class Link:
    """A public page about the candidate, such as a portfolio. Stored, never fetched."""

    kind: ClassVar[FactKind] = FactKind.LINK

    label: str
    url: str

    def __post_init__(self) -> None:
        _require_text(self.label, "label", SHORT_TEXT_MAX_LENGTH)
        _validate_link_url(self.url)


type FactDetails = Skill | WorkExperience | Education | Language | Link


@dataclass(frozen=True, slots=True)
class FactProvenance:
    """Where a fact came from. A ``reference`` names the source, never its content."""

    source: FactSource
    reference: str | None = None

    def __post_init__(self) -> None:
        if self.source is FactSource.DOCUMENT_IMPORT:
            _require_text(self.reference, "reference", SOURCE_REFERENCE_MAX_LENGTH)
        elif self.reference is not None:
            raise InvalidCandidateProfileError(
                f"reference is only allowed for {FactSource.DOCUMENT_IMPORT} facts"
            )

    @classmethod
    def user_entered(cls) -> FactProvenance:
        return cls(source=FactSource.USER_ENTERED)

    @classmethod
    def document_import(cls, reference: str) -> FactProvenance:
        return cls(source=FactSource.DOCUMENT_IMPORT, reference=reference)


@dataclass(frozen=True, slots=True)
class CandidateProfile:
    """The candidate a workspace's facts describe. Holds no contact details.

    A workspace has at most one profile; the database enforces this.
    """

    id: UUID
    workspace_id: UUID
    display_name: str
    headline: str | None
    created_at: datetime
    updated_at: datetime

    def __post_init__(self) -> None:
        _require_text(self.display_name, "display_name", PROFILE_DISPLAY_NAME_MAX_LENGTH)
        _optional_text(self.headline, "headline", PROFILE_HEADLINE_MAX_LENGTH)
        _validate_timestamps(self.created_at, self.updated_at)

    @classmethod
    def create(
        cls,
        workspace_id: UUID,
        display_name: str,
        *,
        headline: str | None = None,
        now: datetime,
    ) -> CandidateProfile:
        """Create a profile. Surrounding whitespace is removed; a blank headline is dropped."""
        return cls(
            id=uuid7(),
            workspace_id=workspace_id,
            display_name=display_name.strip(),
            headline=_strip_optional(headline),
            created_at=now,
            updated_at=now,
        )

    def edit(
        self,
        *,
        display_name: str | Unchanged = Unchanged.UNCHANGED,
        headline: str | Unchanged | None = Unchanged.UNCHANGED,
        now: datetime,
    ) -> CandidateProfile:
        """Return the profile with the given fields changed; omitted fields are kept.

        Values are normalized as on creation: surrounding whitespace is removed
        and a blank or ``None`` headline clears it. Identity, workspace and
        ``created_at`` never change. If nothing changes, this same profile is
        returned and ``updated_at`` is kept.
        """
        new_display_name = (
            self.display_name
            if display_name is Unchanged.UNCHANGED
            else normalize_display_name(display_name)
        )
        new_headline = (
            self.headline if headline is Unchanged.UNCHANGED else normalize_headline(headline)
        )
        if (new_display_name, new_headline) == (self.display_name, self.headline):
            return self
        return replace(self, display_name=new_display_name, headline=new_headline, updated_at=now)


def normalize_display_name(value: str) -> str:
    """Return a profile display name without surrounding whitespace, or raise if invalid."""
    normalized = value.strip()
    _require_text(normalized, "display_name", PROFILE_DISPLAY_NAME_MAX_LENGTH)
    return normalized


def normalize_headline(value: str | None) -> str | None:
    """Return a headline without surrounding whitespace, ``None`` if blank, or raise."""
    normalized = _strip_optional(value)
    _optional_text(normalized, "headline", PROFILE_HEADLINE_MAX_LENGTH)
    return normalized


@dataclass(frozen=True, slots=True)
class CandidateFact:
    """One fact about the candidate, with provenance and verification state.

    Facts the user enters are verified on creation: entering them is the
    confirmation. Imported facts start unverified and keep their provenance
    once verified.
    """

    id: UUID
    profile_id: UUID
    details: FactDetails
    provenance: FactProvenance
    verification_status: VerificationStatus
    verified_at: datetime | None
    created_at: datetime
    updated_at: datetime

    def __post_init__(self) -> None:
        _validate_timestamps(self.created_at, self.updated_at)
        if self.verification_status is VerificationStatus.VERIFIED:
            if self.verified_at is None:
                raise InvalidCandidateProfileError("a verified fact must have verified_at")
            _require_aware(self.verified_at, "verified_at")
            if not self.created_at <= self.verified_at <= self.updated_at:
                raise InvalidCandidateProfileError(
                    "verified_at must be between created_at and updated_at"
                )
        elif self.verified_at is not None:
            raise InvalidCandidateProfileError("an unverified fact must not have verified_at")

    @property
    def kind(self) -> FactKind:
        return self.details.kind

    @property
    def is_verified(self) -> bool:
        return self.verification_status is VerificationStatus.VERIFIED

    @classmethod
    def create(
        cls,
        profile_id: UUID,
        details: FactDetails,
        provenance: FactProvenance,
        *,
        now: datetime,
    ) -> CandidateFact:
        user_entered = provenance.source is FactSource.USER_ENTERED
        return cls(
            id=uuid7(),
            profile_id=profile_id,
            details=details,
            provenance=provenance,
            verification_status=(
                VerificationStatus.VERIFIED if user_entered else VerificationStatus.UNVERIFIED
            ),
            verified_at=now if user_entered else None,
            created_at=now,
            updated_at=now,
        )

    def verify(self, *, now: datetime) -> CandidateFact:
        """Return this fact as confirmed by the user. Verifying again changes nothing."""
        if self.is_verified:
            return self
        return replace(
            self,
            verification_status=VerificationStatus.VERIFIED,
            verified_at=now,
            updated_at=now,
        )


def _strip_optional(value: str | None) -> str | None:
    if value is None:
        return None
    return value.strip() or None


def _require_text(value: str | None, field_name: str, max_length: int) -> None:
    if value is None or not value.strip():
        raise InvalidCandidateProfileError(f"{field_name} must not be blank")
    _optional_text(value, field_name, max_length)


def _optional_text(value: str | None, field_name: str, max_length: int) -> None:
    if value is None:
        return
    if not value.strip():
        raise InvalidCandidateProfileError(f"{field_name} must be omitted rather than blank")
    if value != value.strip():
        raise InvalidCandidateProfileError(f"{field_name} must not have surrounding whitespace")
    if len(value) > max_length:
        raise InvalidCandidateProfileError(f"{field_name} must be at most {max_length} characters")


def _validate_period(start: YearMonth | None, end: YearMonth | None) -> None:
    if start is not None and end is not None and end < start:
        raise InvalidCandidateProfileError("end must not be earlier than start")


def _require_aware(value: datetime, field_name: str) -> None:
    if value.utcoffset() is None:
        raise InvalidCandidateProfileError(f"{field_name} must be timezone-aware")


def _validate_timestamps(created_at: datetime, updated_at: datetime) -> None:
    _require_aware(created_at, "created_at")
    _require_aware(updated_at, "updated_at")
    if updated_at < created_at:
        raise InvalidCandidateProfileError("updated_at must not be earlier than created_at")


def _validate_link_url(url: str) -> None:
    if len(url) > LINK_URL_MAX_LENGTH:
        raise InvalidCandidateProfileError(f"url must be at most {LINK_URL_MAX_LENGTH} characters")
    if url != url.strip() or any(character.isspace() for character in url):
        raise InvalidCandidateProfileError("url must not contain whitespace")
    try:
        parts = urlsplit(url)
        hostname = parts.hostname
    except ValueError as error:
        raise InvalidCandidateProfileError("url is not a valid URL") from error
    if parts.scheme not in _LINK_SCHEMES:
        raise InvalidCandidateProfileError("url must use http or https")
    if not hostname:
        raise InvalidCandidateProfileError("url must include a host")
    if parts.username is not None or parts.password is not None:
        raise InvalidCandidateProfileError("url must not include credentials")
