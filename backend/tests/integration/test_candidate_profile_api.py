"""Candidate-profile API against the disposable PostgreSQL test database.

The app starts as it does locally: its startup creates the default workspace,
which every request acts in. All profile data is synthetic.
"""

import asyncio
import json
from collections.abc import Iterator
from typing import Any
from uuid import UUID, uuid7

import pytest
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.main import create_app
from app.modules.workspaces.api import get_current_workspace_id
from tests.support import disposable_database_url, make_settings, requires_test_database

pytestmark = requires_test_database

PROFILE_URL = "/api/v1/candidate-profile"
FACTS_URL = f"{PROFILE_URL}/facts"
OTHER_WORKSPACE_ID = UUID("00000000-0000-0000-0000-0000000000a2")
OTHER_PROFILE_ID = UUID("00000000-0000-0000-0000-0000000000b2")
OTHER_FACT_ID = UUID("00000000-0000-0000-0000-0000000000c2")
UNECHOED_MARKER = "synthetic-unechoed-marker"

FACT_KEYS = {
    "id",
    "details",
    "provenance",
    "verification_status",
    "verified_at",
    "created_at",
    "updated_at",
}


def _sql(statement: str, parameters: dict[str, Any] | None = None) -> list[Any]:
    """Run one committed statement on a separate connection; return any rows."""

    async def run() -> list[Any]:
        engine = create_async_engine(disposable_database_url())
        try:
            async with engine.begin() as connection:
                result = await connection.execute(text(statement), parameters or {})
                return list(result.all()) if result.returns_rows else []
        finally:
            await engine.dispose()

    return asyncio.run(run())


def _count(table: str) -> int:
    count: int = _sql(f"SELECT count(*) FROM {table}")[0][0]  # noqa: S608
    return count


@pytest.fixture
def app(migrated: Config) -> FastAPI:
    return create_app(make_settings(database_url=disposable_database_url()))


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False) as client:
        yield client


@pytest.fixture
def profile(client: TestClient) -> dict[str, Any]:
    response = client.post(PROFILE_URL)
    assert response.status_code == 201
    body: dict[str, Any] = response.json()
    return body


@pytest.fixture
def other_workspace_fact(migrated: Config) -> None:
    """A profile and an unverified fact in a second workspace."""
    _sql("INSERT INTO workspaces (id, name) VALUES (:id, 'Other')", {"id": OTHER_WORKSPACE_ID})
    _sql(
        "INSERT INTO candidate_profiles (id, workspace_id, display_name) "
        "VALUES (:id, :workspace_id, 'Other candidate')",
        {"id": OTHER_PROFILE_ID, "workspace_id": OTHER_WORKSPACE_ID},
    )
    _sql(
        "INSERT INTO candidate_facts (id, profile_id, kind, details, source, source_reference, "
        "verification_status) VALUES (:id, :profile_id, 'skill', CAST(:details AS jsonb), "
        "'document_import', 'other-cv.pdf', 'unverified')",
        {
            "id": OTHER_FACT_ID,
            "profile_id": OTHER_PROFILE_ID,
            "details": json.dumps({"name": "Other skill", "proficiency": None}),
        },
    )


def _add(client: TestClient, details: dict[str, Any], **extra: Any) -> dict[str, Any]:
    response = client.post(FACTS_URL, json={"details": details, **extra})
    assert response.status_code == 201, response.json()
    body: dict[str, Any] = response.json()
    return body


def _error_locations(response_body: dict[str, Any]) -> list[list[str | int]]:
    return [field["location"] for field in response_body["error"]["fields"]]


# --- Profile ------------------------------------------------------------------------


def test_get_profile_is_404_before_creation_and_creates_nothing(client: TestClient) -> None:
    response = client.get(PROFILE_URL)

    assert response.status_code == 404
    assert response.json() == {
        "error": {"code": "not_found", "message": "Candidate profile not found."}
    }
    assert _count("candidate_profiles") == 0


def test_post_profile_creates_then_returns_the_existing_profile(client: TestClient) -> None:
    created = client.post(PROFILE_URL)
    existing = client.post(PROFILE_URL)
    read = client.get(PROFILE_URL)

    assert created.status_code == 201
    assert existing.status_code == 200
    assert read.status_code == 200
    body = created.json()
    assert set(body) == {"id", "display_name", "headline", "created_at", "updated_at"}
    assert body["display_name"] == "My profile"
    assert body["headline"] is None
    assert existing.json() == body
    assert read.json() == body
    assert _count("candidate_profiles") == 1


def test_profile_is_committed_to_the_default_workspace(
    client: TestClient, profile: dict[str, Any]
) -> None:
    [(profile_id, workspace_id)] = _sql("SELECT id, workspace_id FROM candidate_profiles")

    assert str(profile_id) == profile["id"]
    assert workspace_id == UUID("00000000-0000-0000-0000-000000000001")


# --- Adding facts -------------------------------------------------------------------


@pytest.mark.parametrize(
    "details",
    [
        {"kind": "skill", "name": "Synthetic SQL", "proficiency": "advanced"},
        {"kind": "skill", "name": "Synthetic spreadsheets", "proficiency": None},
        {
            "kind": "work_experience",
            "title": "Synthetic analyst",
            "organization": "Example Org",
            "start": "2021-03",
            "end": "2024-11",
            "description": "Synthetic description.",
        },
        {
            "kind": "work_experience",
            "title": "Synthetic lead",
            "organization": "Example Org",
            "start": "2024-12",
            "end": None,
            "description": None,
        },
        {
            "kind": "education",
            "institution": "Example University",
            "qualification": "BSc",
            "field_of_study": "Synthetic studies",
            "start": "2015-09",
            "end": "2019-06",
        },
        {"kind": "language", "code": "es", "proficiency": "native"},
        {"kind": "link", "label": "Portfolio", "url": "https://portfolio.example.org/alex"},
    ],
    ids=lambda details: details["kind"],
)
def test_user_entered_fact_is_created_verified(
    client: TestClient, profile: dict[str, Any], details: dict[str, Any]
) -> None:
    body = _add(client, details)

    assert set(body) == FACT_KEYS
    returned = body["details"]
    assert {key: returned.get(key) for key in details} == details
    assert body["provenance"] == {"source": "user_entered"}
    assert body["verification_status"] == "verified"
    assert body["verified_at"] == body["created_at"]
    assert _count("candidate_facts") == 1


def test_omitted_optional_details_are_returned_as_null(
    client: TestClient, profile: dict[str, Any]
) -> None:
    body = _add(client, {"kind": "education", "institution": "Example", "qualification": "BSc"})

    assert body["details"] == {
        "kind": "education",
        "institution": "Example",
        "qualification": "BSc",
        "field_of_study": None,
        "start": None,
        "end": None,
    }


def test_surrounding_whitespace_is_removed(client: TestClient, profile: dict[str, Any]) -> None:
    body = _add(client, {"kind": "skill", "name": "  Python \n"})

    assert body["details"]["name"] == "Python"


def test_imported_fact_is_created_unverified_with_its_source(
    client: TestClient, profile: dict[str, Any]
) -> None:
    body = _add(
        client,
        {"kind": "skill", "name": "Python"},
        provenance={"source": "document_import", "reference": "synthetic-cv.pdf"},
    )

    assert body["provenance"] == {"source": "document_import", "reference": "synthetic-cv.pdf"}
    assert body["verification_status"] == "unverified"
    assert body["verified_at"] is None


def test_adding_a_fact_requires_a_profile(client: TestClient) -> None:
    response = client.post(FACTS_URL, json={"details": {"kind": "skill", "name": "Python"}})

    assert response.status_code == 404
    assert response.json()["error"] == {
        "code": "not_found",
        "message": "Candidate profile not found.",
    }


@pytest.mark.parametrize(
    ("body", "location"),
    [
        ({"details": {"kind": "salary", "amount": 1}}, ["body", "details"]),
        ({"details": {"name": "Python"}}, ["body", "details"]),
        ({"details": {"kind": "skill", "name": "  "}}, ["body", "details", "skill"]),
        (
            {"details": {"kind": "skill", "name": "Python", "proficiency": "guru"}},
            ["body", "details", "skill", "proficiency"],
        ),
        (
            {"details": {"kind": "skill", "name": "Python", "secret": UNECHOED_MARKER}},
            ["body", "details", "skill", "secret"],
        ),
        (
            {
                "details": {
                    "kind": "work_experience",
                    "title": "Analyst",
                    "organization": "Example Org",
                    "start": "2024-03",
                    "end": "2023-01",
                }
            },
            ["body", "details", "work_experience"],
        ),
        (
            {
                "details": {
                    "kind": "work_experience",
                    "title": "Analyst",
                    "organization": "Example Org",
                    "start": "March 2024",
                }
            },
            ["body", "details", "work_experience", "start"],
        ),
        (
            {
                "details": {
                    "kind": "education",
                    "institution": "X",
                    "qualification": "Y",
                    "start": "2020-13",
                }
            },
            ["body", "details", "education"],
        ),
        (
            {"details": {"kind": "language", "code": "EN", "proficiency": "C1"}},
            ["body", "details", "language"],
        ),
        (
            {"details": {"kind": "link", "label": "Site", "url": f"javascript:{UNECHOED_MARKER}"}},
            ["body", "details", "link"],
        ),
        (
            {
                "details": {"kind": "skill", "name": "Python"},
                "provenance": {"source": "document_import"},
            },
            ["body", "provenance", "document_import", "reference"],
        ),
        (
            {
                "details": {"kind": "skill", "name": "Python"},
                "provenance": {"source": "user_entered", "reference": UNECHOED_MARKER},
            },
            ["body", "provenance", "user_entered", "reference"],
        ),
        (
            {"details": {"kind": "skill", "name": "Python"}, "workspace_id": str(uuid7())},
            ["body", "workspace_id"],
        ),
    ],
)
def test_invalid_facts_are_rejected_without_echoing_input(
    client: TestClient,
    profile: dict[str, Any],
    body: dict[str, Any],
    location: list[str | int],
) -> None:
    response = client.post(FACTS_URL, json=body)

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert location in _error_locations(response.json())
    assert UNECHOED_MARKER not in response.text
    assert _count("candidate_facts") == 0


# --- Listing and verifying ------------------------------------------------------------


def test_facts_are_listed_oldest_first(client: TestClient, profile: dict[str, Any]) -> None:
    first = _add(client, {"kind": "skill", "name": "First"})
    second = _add(
        client,
        {"kind": "language", "code": "en", "proficiency": "C1"},
        provenance={"source": "document_import", "reference": "synthetic-cv.pdf"},
    )

    response = client.get(FACTS_URL)

    assert response.status_code == 200
    assert response.json() == {"facts": [first, second]}


def test_listing_facts_requires_a_profile(client: TestClient) -> None:
    response = client.get(FACTS_URL)

    assert response.status_code == 404
    assert response.json()["error"]["message"] == "Candidate profile not found."


def test_new_profile_has_no_facts(client: TestClient, profile: dict[str, Any]) -> None:
    assert client.get(FACTS_URL).json() == {"facts": []}


def test_verifying_an_imported_fact_persists_and_keeps_provenance(
    client: TestClient, profile: dict[str, Any]
) -> None:
    imported = _add(
        client,
        {"kind": "skill", "name": "Python"},
        provenance={"source": "document_import", "reference": "synthetic-cv.pdf"},
    )

    response = client.post(f"{FACTS_URL}/{imported['id']}/verify")

    assert response.status_code == 200
    verified = response.json()
    assert set(verified) == FACT_KEYS
    assert verified["verification_status"] == "verified"
    assert verified["verified_at"] is not None
    assert verified["provenance"] == imported["provenance"]
    assert verified["created_at"] == imported["created_at"]
    assert client.get(FACTS_URL).json() == {"facts": [verified]}
    assert _sql("SELECT verification_status FROM candidate_facts") == [("verified",)]


def test_verifying_again_keeps_the_original_verification(
    client: TestClient, profile: dict[str, Any]
) -> None:
    fact = _add(client, {"kind": "skill", "name": "Python"})

    response = client.post(f"{FACTS_URL}/{fact['id']}/verify")

    assert response.status_code == 200
    assert response.json() == fact


def test_verifying_an_unknown_fact_is_404(client: TestClient, profile: dict[str, Any]) -> None:
    response = client.post(f"{FACTS_URL}/{uuid7()}/verify")

    assert response.status_code == 404
    assert response.json()["error"] == {"code": "not_found", "message": "Fact not found."}


def test_verifying_requires_a_valid_fact_id(client: TestClient, profile: dict[str, Any]) -> None:
    response = client.post(f"{FACTS_URL}/{UNECHOED_MARKER}/verify")

    assert response.status_code == 422
    assert _error_locations(response.json()) == [["path", "fact_id"]]
    assert UNECHOED_MARKER not in response.text


# --- Workspace isolation --------------------------------------------------------------


@pytest.mark.usefixtures("other_workspace_fact")
def test_another_workspace_profile_and_facts_are_not_visible(client: TestClient) -> None:
    assert client.get(PROFILE_URL).status_code == 404
    assert client.get(FACTS_URL).status_code == 404

    client.post(PROFILE_URL)

    assert client.get(FACTS_URL).json() == {"facts": []}


@pytest.mark.usefixtures("other_workspace_fact")
def test_another_workspace_fact_cannot_be_verified(
    client: TestClient, profile: dict[str, Any]
) -> None:
    response = client.post(f"{FACTS_URL}/{OTHER_FACT_ID}/verify")

    assert response.status_code == 404
    assert response.json()["error"]["message"] == "Fact not found."
    assert _sql(
        "SELECT verification_status FROM candidate_facts WHERE id = :id", {"id": OTHER_FACT_ID}
    ) == [("unverified",)]


@pytest.mark.usefixtures("other_workspace_fact")
def test_the_server_resolved_workspace_scopes_every_request(
    app: FastAPI, client: TestClient
) -> None:
    app.dependency_overrides[get_current_workspace_id] = lambda: OTHER_WORKSPACE_ID

    profile = client.get(PROFILE_URL).json()
    facts = client.get(FACTS_URL).json()["facts"]

    assert profile["id"] == str(OTHER_PROFILE_ID)
    assert [fact["id"] for fact in facts] == [str(OTHER_FACT_ID)]


def test_workspace_query_parameters_are_ignored(client: TestClient) -> None:
    other = {"workspace_id": str(OTHER_WORKSPACE_ID)}

    assert client.post(PROFILE_URL, params=other).status_code == 201
    [(workspace_id,)] = _sql("SELECT workspace_id FROM candidate_profiles")
    assert workspace_id != OTHER_WORKSPACE_ID


# --- Transactions -----------------------------------------------------------------------


def test_reads_leave_no_open_transaction_or_connection(
    app: FastAPI, client: TestClient, profile: dict[str, Any]
) -> None:
    client.get(PROFILE_URL)
    client.get(FACTS_URL)

    assert app.state.engine.sync_engine.pool.checkedout() == 0


def test_failed_fact_request_writes_nothing(client: TestClient, profile: dict[str, Any]) -> None:
    client.post(FACTS_URL, json={"details": {"kind": "skill", "name": ""}})
    client.post(f"{FACTS_URL}/{uuid7()}/verify")

    assert _count("candidate_facts") == 0


def test_writes_are_committed_and_visible_to_other_connections(
    client: TestClient, profile: dict[str, Any]
) -> None:
    fact = _add(
        client,
        {"kind": "link", "label": "Portfolio", "url": "https://portfolio.example.org/alex"},
    )

    rows = _sql("SELECT id, kind, details FROM candidate_facts")

    assert [(str(row.id), row.kind, row.details["url"]) for row in rows] == [
        (fact["id"], "link", "https://portfolio.example.org/alex")
    ]


# --- Editing the profile ----------------------------------------------------------------


def _patch(client: TestClient, body: dict[str, Any]) -> dict[str, Any]:
    response = client.patch(PROFILE_URL, json=body)
    assert response.status_code == 200, response.json()
    result: dict[str, Any] = response.json()
    return result


def test_patch_changes_only_the_display_name(client: TestClient, profile: dict[str, Any]) -> None:
    _patch(client, {"headline": "Synthetic analyst"})

    edited = _patch(client, {"display_name": "  Alex Example "})

    assert set(edited) == {"id", "display_name", "headline", "created_at", "updated_at"}
    assert edited["display_name"] == "Alex Example"
    assert edited["headline"] == "Synthetic analyst"
    assert edited["id"] == profile["id"]
    assert edited["created_at"] == profile["created_at"]
    assert edited["updated_at"] > profile["updated_at"]


def test_patch_changes_only_the_headline(client: TestClient, profile: dict[str, Any]) -> None:
    edited = _patch(client, {"headline": "Synthetic analyst"})

    assert edited["headline"] == "Synthetic analyst"
    assert edited["display_name"] == profile["display_name"]


@pytest.mark.parametrize("headline", [None, "  "])
def test_patch_clears_the_headline(
    client: TestClient, profile: dict[str, Any], headline: str | None
) -> None:
    _patch(client, {"headline": "Synthetic analyst"})

    edited = _patch(client, {"headline": headline})

    assert edited["headline"] is None


def test_patch_is_persisted_and_keeps_identity(client: TestClient, profile: dict[str, Any]) -> None:
    edited = _patch(client, {"display_name": "Alex", "headline": "Analyst"})

    assert client.get(PROFILE_URL).json() == edited
    [row] = _sql("SELECT id, workspace_id, display_name, headline FROM candidate_profiles")
    assert (str(row.id), row.display_name, row.headline) == (profile["id"], "Alex", "Analyst")
    assert row.workspace_id == UUID("00000000-0000-0000-0000-000000000001")


@pytest.mark.parametrize("body", [{}, {"display_name": "My profile", "headline": None}])
def test_patch_without_a_change_keeps_updated_at(
    client: TestClient, profile: dict[str, Any], body: dict[str, Any]
) -> None:
    assert _patch(client, body) == profile


@pytest.mark.parametrize(
    ("body", "location"),
    [
        ({"display_name": None}, ["body", "display_name"]),
        ({"display_name": "   "}, ["body", "display_name"]),
        ({"display_name": "a" * 101}, ["body", "display_name"]),
        ({"display_name": 42}, ["body", "display_name"]),
        ({"headline": "a" * 201}, ["body", "headline"]),
        ({"headline": "Analyst", "workspace_id": UNECHOED_MARKER}, ["body", "workspace_id"]),
        ({"id": UNECHOED_MARKER}, ["body", "id"]),
    ],
)
def test_patch_rejects_invalid_values_and_changes_nothing(
    client: TestClient,
    profile: dict[str, Any],
    body: dict[str, Any],
    location: list[str | int],
) -> None:
    response = client.patch(PROFILE_URL, json=body)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert location in _error_locations(response.json())
    assert UNECHOED_MARKER not in response.text
    assert client.get(PROFILE_URL).json() == profile


def test_patch_requires_a_json_body(client: TestClient, profile: dict[str, Any]) -> None:
    response = client.patch(PROFILE_URL)

    assert response.status_code == 422
    assert ["body"] in _error_locations(response.json())


def test_patch_is_404_without_a_profile(client: TestClient) -> None:
    response = client.patch(PROFILE_URL, json={"display_name": "Alex"})

    assert response.status_code == 404
    assert response.json() == {
        "error": {"code": "not_found", "message": "Candidate profile not found."}
    }
    assert _count("candidate_profiles") == 0


@pytest.mark.usefixtures("other_workspace_fact")
def test_patch_only_changes_the_default_workspace_profile(
    client: TestClient, profile: dict[str, Any]
) -> None:
    _patch(client, {"display_name": "Alex"})

    assert _sql(
        "SELECT display_name FROM candidate_profiles WHERE id = :id", {"id": OTHER_PROFILE_ID}
    ) == [("Other candidate",)]
