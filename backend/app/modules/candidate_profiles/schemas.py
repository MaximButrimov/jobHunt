"""Pydantic request and response schemas for the candidate-profile API.

Kept separate from the domain model and the persistence mapping. Fact details
and provenance are discriminated unions (by ``kind`` and ``source``). Request
values are checked against the domain rules during validation, so a rule
violation is reported like any other validation error, with its field
location and without echoing the submitted value.
"""

from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.modules.candidate_profiles.domain import (
    CandidateFact,
    CandidateProfile,
    Education,
    FactDetails,
    FactProvenance,
    FactSource,
    InvalidCandidateProfileError,
    Language,
    LanguageProficiency,
    Link,
    Skill,
    SkillProficiency,
    Unchanged,
    VerificationStatus,
    WorkExperience,
    YearMonth,
    normalize_display_name,
    normalize_headline,
)

# A calendar month as ``YYYY-MM``; the domain checks the month and year range.
YearMonthText = Annotated[str, StringConstraints(pattern=r"^\d{4}-\d{2}$")]


def _parse_month(value: YearMonthText) -> YearMonth:
    year, month = value.split("-")
    return YearMonth(int(year), int(month))


def _parse_optional_month(value: YearMonthText | None) -> YearMonth | None:
    return None if value is None else _parse_month(value)


def _format_month(value: YearMonth) -> YearMonthText:
    return f"{value.year:04d}-{value.month:02d}"


def _format_optional_month(value: YearMonth | None) -> YearMonthText | None:
    return None if value is None else _format_month(value)


def _domain_checked[V, R](normalize: Callable[[V], R], value: V) -> R:
    """Apply a domain normalizer, reporting a rule violation as a validation error."""
    try:
        return normalize(value)
    except InvalidCandidateProfileError as error:
        raise ValueError(str(error)) from None


class _Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)


class _DomainChecked(_Schema):
    """A schema whose values must also satisfy the domain rules of ``to_domain``."""

    def to_domain(self) -> object:
        raise NotImplementedError

    @model_validator(mode="after")
    def _satisfies_domain_rules(self) -> Self:
        try:
            self.to_domain()
        except InvalidCandidateProfileError as error:
            raise ValueError(str(error)) from None
        return self


# --- Fact details -------------------------------------------------------------------


class SkillDetails(_DomainChecked):
    kind: Literal["skill"]
    name: str
    proficiency: SkillProficiency | None = None

    def to_domain(self) -> Skill:
        return Skill(name=self.name, proficiency=self.proficiency)


class WorkExperienceDetails(_DomainChecked):
    kind: Literal["work_experience"]
    title: str
    organization: str
    start: YearMonthText
    end: YearMonthText | None = Field(default=None, description="Omit for a current position.")
    description: str | None = None

    def to_domain(self) -> WorkExperience:
        return WorkExperience(
            title=self.title,
            organization=self.organization,
            start=_parse_month(self.start),
            end=_parse_optional_month(self.end),
            description=self.description,
        )


class EducationDetails(_DomainChecked):
    kind: Literal["education"]
    institution: str
    qualification: str
    field_of_study: str | None = None
    start: YearMonthText | None = None
    end: YearMonthText | None = None

    def to_domain(self) -> Education:
        return Education(
            institution=self.institution,
            qualification=self.qualification,
            field_of_study=self.field_of_study,
            start=_parse_optional_month(self.start),
            end=_parse_optional_month(self.end),
        )


class LanguageDetails(_DomainChecked):
    kind: Literal["language"]
    code: str = Field(description="ISO 639 language code in lower case, such as `es`.")
    proficiency: LanguageProficiency

    def to_domain(self) -> Language:
        return Language(code=self.code, proficiency=self.proficiency)


class LinkDetails(_DomainChecked):
    kind: Literal["link"]
    label: str
    url: str = Field(description="An http or https URL. Stored, never fetched.")

    def to_domain(self) -> Link:
        return Link(label=self.label, url=self.url)


FactDetailsSchema = Annotated[
    SkillDetails | WorkExperienceDetails | EducationDetails | LanguageDetails | LinkDetails,
    Field(discriminator="kind"),
]


def details_from_domain(details: FactDetails) -> FactDetailsSchema:
    match details:
        case Skill():
            return SkillDetails(kind="skill", name=details.name, proficiency=details.proficiency)
        case WorkExperience():
            return WorkExperienceDetails(
                kind="work_experience",
                title=details.title,
                organization=details.organization,
                start=_format_month(details.start),
                end=_format_optional_month(details.end),
                description=details.description,
            )
        case Education():
            return EducationDetails(
                kind="education",
                institution=details.institution,
                qualification=details.qualification,
                field_of_study=details.field_of_study,
                start=_format_optional_month(details.start),
                end=_format_optional_month(details.end),
            )
        case Language():
            return LanguageDetails(
                kind="language", code=details.code, proficiency=details.proficiency
            )
        case Link():
            return LinkDetails(kind="link", label=details.label, url=details.url)


# --- Provenance ---------------------------------------------------------------------


class UserEnteredProvenance(_Schema):
    source: Literal["user_entered"]

    def to_domain(self) -> FactProvenance:
        return FactProvenance.user_entered()


class DocumentImportProvenance(_DomainChecked):
    source: Literal["document_import"]
    reference: str = Field(description="Names the source document; never its content.")

    def to_domain(self) -> FactProvenance:
        return FactProvenance.document_import(self.reference)


ProvenanceSchema = Annotated[
    UserEnteredProvenance | DocumentImportProvenance, Field(discriminator="source")
]


def provenance_from_domain(provenance: FactProvenance) -> ProvenanceSchema:
    # The domain guarantees a reference exactly for imported facts.
    if provenance.source is FactSource.DOCUMENT_IMPORT and provenance.reference is not None:
        return DocumentImportProvenance(source="document_import", reference=provenance.reference)
    return UserEnteredProvenance(source="user_entered")


# --- Requests -----------------------------------------------------------------------


class AddFactRequest(_Schema):
    details: FactDetailsSchema
    provenance: ProvenanceSchema = Field(
        default=UserEnteredProvenance(source="user_entered"),
        description="Defaults to user-entered. User-entered facts are verified on creation; "
        "imported facts start unverified.",
    )


class EditProfileRequest(_Schema):
    """A partial update: omitted fields are kept."""

    display_name: str | None = Field(default=None, description="Cannot be null or blank.")
    headline: str | None = Field(default=None, description="`null` or blank clears it.")

    @field_validator("display_name")
    @classmethod
    def _valid_display_name(cls, value: str | None) -> str:
        # Runs only when the field is given, so an explicit null is rejected here.
        if value is None:
            raise ValueError("display_name must not be null")
        return _domain_checked(normalize_display_name, value)

    @field_validator("headline")
    @classmethod
    def _valid_headline(cls, value: str | None) -> str | None:
        return _domain_checked(normalize_headline, value)

    def display_name_change(self) -> str | Unchanged:
        if "display_name" not in self.model_fields_set or self.display_name is None:
            return Unchanged.UNCHANGED
        return self.display_name

    def headline_change(self) -> str | Unchanged | None:
        if "headline" not in self.model_fields_set:
            return Unchanged.UNCHANGED
        return self.headline


# --- Responses ----------------------------------------------------------------------


class CandidateProfileResponse(_Schema):
    id: UUID
    display_name: str
    headline: str | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_domain(cls, profile: CandidateProfile) -> CandidateProfileResponse:
        return cls(
            id=profile.id,
            display_name=profile.display_name,
            headline=profile.headline,
            created_at=profile.created_at,
            updated_at=profile.updated_at,
        )


class CandidateFactResponse(_Schema):
    id: UUID
    details: FactDetailsSchema
    provenance: ProvenanceSchema
    verification_status: VerificationStatus
    verified_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_domain(cls, fact: CandidateFact) -> CandidateFactResponse:
        return cls(
            id=fact.id,
            details=details_from_domain(fact.details),
            provenance=provenance_from_domain(fact.provenance),
            verification_status=fact.verification_status,
            verified_at=fact.verified_at,
            created_at=fact.created_at,
            updated_at=fact.updated_at,
        )


class CandidateFactListResponse(_Schema):
    facts: list[CandidateFactResponse] = Field(description="Oldest first.")
