from collections.abc import Callable
from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta
from uuid import uuid7

import pytest

from app.modules.candidate_profiles.domain import (
    DESCRIPTION_MAX_LENGTH,
    PROFILE_DISPLAY_NAME_MAX_LENGTH,
    PROFILE_HEADLINE_MAX_LENGTH,
    CandidateFact,
    CandidateProfile,
    Education,
    FactDetails,
    FactKind,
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
)

NOW = datetime(2026, 1, 15, 9, 30, tzinfo=UTC)
LATER = NOW + timedelta(days=1)
WORKSPACE_ID = uuid7()
PROFILE_ID = uuid7()
IMPORTED = FactProvenance.document_import("synthetic-cv.pdf")


def make_fact(**overrides: object) -> CandidateFact:
    values: dict[str, object] = {
        "id": uuid7(),
        "profile_id": PROFILE_ID,
        "details": Skill("Synthetic skill"),
        "provenance": FactProvenance.user_entered(),
        "verification_status": VerificationStatus.VERIFIED,
        "verified_at": NOW,
        "created_at": NOW,
        "updated_at": NOW,
        **overrides,
    }
    return CandidateFact(**values)  # type: ignore[arg-type]


# --- CandidateProfile ---------------------------------------------------------


def test_create_profile_scopes_it_to_a_workspace() -> None:
    profile = CandidateProfile.create(
        WORKSPACE_ID, "  Alex Example ", headline=" Synthetic engineer ", now=NOW
    )

    assert profile.workspace_id == WORKSPACE_ID
    assert profile.display_name == "Alex Example"
    assert profile.headline == "Synthetic engineer"
    assert (profile.created_at, profile.updated_at) == (NOW, NOW)
    assert profile.id.version == 7


@pytest.mark.parametrize("headline", [None, "", "   "])
def test_create_profile_treats_missing_or_blank_headline_as_absent(headline: str | None) -> None:
    assert (
        CandidateProfile.create(WORKSPACE_ID, "Alex", headline=headline, now=NOW).headline is None
    )


@pytest.mark.parametrize("display_name", ["", "  "])
def test_profile_rejects_blank_display_name(display_name: str) -> None:
    with pytest.raises(InvalidCandidateProfileError, match="blank"):
        CandidateProfile.create(WORKSPACE_ID, display_name, now=NOW)


def test_profile_rejects_display_name_over_maximum_length() -> None:
    with pytest.raises(InvalidCandidateProfileError, match="at most"):
        CandidateProfile.create(WORKSPACE_ID, "a" * (PROFILE_DISPLAY_NAME_MAX_LENGTH + 1), now=NOW)


def test_profile_rejects_naive_timestamps() -> None:
    with pytest.raises(InvalidCandidateProfileError, match="timezone-aware"):
        CandidateProfile.create(WORKSPACE_ID, "Alex", now=datetime(2026, 1, 15))  # noqa: DTZ001


def test_profile_is_immutable() -> None:
    profile = CandidateProfile.create(WORKSPACE_ID, "Alex", now=NOW)

    with pytest.raises(FrozenInstanceError):
        profile.display_name = "Other"  # type: ignore[misc]


# --- Provenance and verification -----------------------------------------------


def test_user_entered_fact_is_verified_on_creation() -> None:
    fact = CandidateFact.create(PROFILE_ID, Skill("Python"), FactProvenance.user_entered(), now=NOW)

    assert fact.is_verified
    assert fact.verification_status is VerificationStatus.VERIFIED
    assert fact.verified_at == NOW
    assert fact.provenance.source is FactSource.USER_ENTERED
    assert fact.kind is FactKind.SKILL


def test_imported_fact_starts_unverified() -> None:
    fact = CandidateFact.create(PROFILE_ID, Skill("Python"), IMPORTED, now=NOW)

    assert not fact.is_verified
    assert fact.verified_at is None
    assert fact.provenance.reference == "synthetic-cv.pdf"


def test_verifying_an_imported_fact_keeps_its_provenance() -> None:
    fact = CandidateFact.create(PROFILE_ID, Skill("Python"), IMPORTED, now=NOW)

    verified = fact.verify(now=LATER)

    assert verified.is_verified
    assert verified.verified_at == LATER
    assert verified.updated_at == LATER
    assert verified.created_at == NOW
    assert verified.provenance == IMPORTED
    assert not fact.is_verified


def test_verifying_a_verified_fact_changes_nothing() -> None:
    fact = CandidateFact.create(PROFILE_ID, Skill("Python"), FactProvenance.user_entered(), now=NOW)

    assert fact.verify(now=LATER) is fact


def test_document_import_provenance_requires_a_reference() -> None:
    with pytest.raises(InvalidCandidateProfileError, match="reference"):
        FactProvenance(source=FactSource.DOCUMENT_IMPORT)


def test_user_entered_provenance_rejects_a_reference() -> None:
    with pytest.raises(InvalidCandidateProfileError, match="only allowed"):
        FactProvenance(source=FactSource.USER_ENTERED, reference="synthetic-cv.pdf")


def test_verified_fact_requires_verified_at() -> None:
    with pytest.raises(InvalidCandidateProfileError, match="must have verified_at"):
        make_fact(verified_at=None)


def test_unverified_fact_rejects_verified_at() -> None:
    with pytest.raises(InvalidCandidateProfileError, match="must not have verified_at"):
        make_fact(provenance=IMPORTED, verification_status=VerificationStatus.UNVERIFIED)


@pytest.mark.parametrize("verified_at", [NOW - timedelta(seconds=1), LATER])
def test_verified_at_must_fall_within_the_fact_lifetime(verified_at: datetime) -> None:
    with pytest.raises(InvalidCandidateProfileError, match="between"):
        make_fact(verified_at=verified_at)


def test_fact_rejects_updated_at_before_created_at() -> None:
    with pytest.raises(InvalidCandidateProfileError, match="earlier"):
        make_fact(updated_at=NOW - timedelta(seconds=1), verified_at=NOW - timedelta(seconds=1))


# --- Fact details ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("details", "kind"),
    [
        (Skill("SQL", SkillProficiency.ADVANCED), FactKind.SKILL),
        (
            WorkExperience("Synthetic analyst", "Example Org", YearMonth(2020, 1)),
            FactKind.WORK_EXPERIENCE,
        ),
        (Education("Example University", "BSc"), FactKind.EDUCATION),
        (Language("es", LanguageProficiency.NATIVE), FactKind.LANGUAGE),
        (Link("Portfolio", "https://portfolio.example.org/alex"), FactKind.LINK),
    ],
)
def test_each_details_type_declares_its_kind(details: FactDetails, kind: FactKind) -> None:
    assert CandidateFact.create(PROFILE_ID, details, IMPORTED, now=NOW).kind is kind


@pytest.mark.parametrize(("year", "month"), [(2026, 0), (2026, 13), (1899, 1), (3000, 1)])
def test_year_month_rejects_out_of_range_values(year: int, month: int) -> None:
    with pytest.raises(InvalidCandidateProfileError, match="between"):
        YearMonth(year, month)


def test_year_months_order_chronologically() -> None:
    assert YearMonth(2019, 12) < YearMonth(2020, 1) < YearMonth(2020, 2)


def test_work_experience_without_end_is_current() -> None:
    assert WorkExperience("Analyst", "Example Org", YearMonth(2024, 3)).end is None


def test_work_experience_rejects_end_before_start() -> None:
    with pytest.raises(InvalidCandidateProfileError, match="earlier than start"):
        WorkExperience("Analyst", "Example Org", YearMonth(2024, 3), end=YearMonth(2024, 2))


def test_education_rejects_end_before_start() -> None:
    with pytest.raises(InvalidCandidateProfileError, match="earlier than start"):
        Education("Example University", "MSc", start=YearMonth(2020, 9), end=YearMonth(2019, 6))


def test_work_experience_rejects_overlong_description() -> None:
    with pytest.raises(InvalidCandidateProfileError, match="at most"):
        WorkExperience(
            "Analyst",
            "Example Org",
            YearMonth(2024, 3),
            description="a" * (DESCRIPTION_MAX_LENGTH + 1),
        )


@pytest.mark.parametrize(
    ("details_factory", "message"),
    [
        (lambda: Skill(" Python"), "whitespace"),
        (lambda: Skill(""), "blank"),
        (lambda: WorkExperience("Analyst", "", YearMonth(2024, 3)), "blank"),
        (lambda: Education("Example University", "BSc", field_of_study=" "), "omitted"),
        (lambda: Link("", "https://example.org"), "blank"),
    ],
)
def test_details_reject_blank_or_untrimmed_text(
    details_factory: Callable[[], FactDetails], message: str
) -> None:
    with pytest.raises(InvalidCandidateProfileError, match=message):
        details_factory()


@pytest.mark.parametrize("code", ["e", "spa1", "es-ES", "ñe", ""])
def test_language_rejects_invalid_codes(code: str) -> None:
    with pytest.raises(InvalidCandidateProfileError, match="ISO 639"):
        Language(code, LanguageProficiency.B2)


def test_language_rejects_upper_case_code() -> None:
    with pytest.raises(InvalidCandidateProfileError, match="lower case"):
        Language("EN", LanguageProficiency.C1)


@pytest.mark.parametrize(
    ("url", "message"),
    [
        ("ftp://example.org/cv", "http or https"),
        ("javascript:alert(1)", "http or https"),
        ("example.org/alex", "http or https"),
        ("https:///path-only", "host"),
        ("https://user:secret@example.org", "credentials"),
        ("https://example.org/a b", "whitespace"),
        ("https://[invalid/", "valid URL"),
    ],
)
def test_link_rejects_unsafe_or_malformed_urls(url: str, message: str) -> None:
    with pytest.raises(InvalidCandidateProfileError, match=message):
        Link("Portfolio", url)


def test_link_accepts_http_and_https() -> None:
    assert Link("Site", "http://example.org").url == "http://example.org"
    assert Link("Site", "https://example.org/a?b=c").url == "https://example.org/a?b=c"


# --- Editing a profile --------------------------------------------------------------


def make_profile() -> CandidateProfile:
    return CandidateProfile.create(WORKSPACE_ID, "Alex", headline="Synthetic analyst", now=NOW)


def test_edit_changes_only_the_display_name() -> None:
    profile = make_profile()

    edited = profile.edit(display_name="  Alex Example ", now=LATER)

    assert edited.display_name == "Alex Example"
    assert edited.headline == "Synthetic analyst"
    assert edited.updated_at == LATER
    assert (edited.id, edited.workspace_id, edited.created_at) == (
        profile.id,
        profile.workspace_id,
        profile.created_at,
    )


def test_edit_changes_only_the_headline() -> None:
    edited = make_profile().edit(headline=" Synthetic engineer ", now=LATER)

    assert edited.display_name == "Alex"
    assert edited.headline == "Synthetic engineer"


@pytest.mark.parametrize("headline", [None, "", "   "])
def test_edit_clears_the_headline(headline: str | None) -> None:
    assert make_profile().edit(headline=headline, now=LATER).headline is None


@pytest.mark.parametrize(
    "changes",
    [
        {},
        {"display_name": Unchanged.UNCHANGED, "headline": Unchanged.UNCHANGED},
        {"display_name": " Alex ", "headline": "Synthetic analyst"},
    ],
)
def test_edit_without_a_change_returns_the_same_profile(changes: dict[str, object]) -> None:
    profile = make_profile()

    assert profile.edit(**changes, now=LATER) is profile  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"display_name": "  "}, "blank"),
        ({"display_name": "a" * (PROFILE_DISPLAY_NAME_MAX_LENGTH + 1)}, "at most"),
        ({"headline": "a" * (PROFILE_HEADLINE_MAX_LENGTH + 1)}, "at most"),
    ],
)
def test_edit_rejects_invalid_values(changes: dict[str, str], message: str) -> None:
    with pytest.raises(InvalidCandidateProfileError, match=message):
        make_profile().edit(**changes, now=LATER)


def test_edit_rejects_a_time_before_creation() -> None:
    with pytest.raises(InvalidCandidateProfileError, match="earlier"):
        make_profile().edit(display_name="Other", now=NOW - timedelta(seconds=1))
