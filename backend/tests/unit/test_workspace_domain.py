from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta
from uuid import uuid7

import pytest

from app.modules.workspaces.domain import (
    WORKSPACE_NAME_MAX_LENGTH,
    InvalidWorkspaceError,
    Workspace,
)

NOW = datetime(2026, 1, 15, 9, 30, tzinfo=UTC)


def make_workspace(**overrides: object) -> Workspace:
    values: dict[str, object] = {
        "id": uuid7(),
        "name": "Synthetic workspace",
        "created_at": NOW,
        "updated_at": NOW,
        **overrides,
    }
    return Workspace(**values)  # type: ignore[arg-type]


def test_create_sets_identity_and_timestamps() -> None:
    workspace = Workspace.create("Personal search", now=NOW)

    assert workspace.name == "Personal search"
    assert workspace.created_at == NOW
    assert workspace.updated_at == NOW
    assert workspace.id.version == 7


def test_create_generates_distinct_ids() -> None:
    first = Workspace.create("First", now=NOW)
    second = Workspace.create("Second", now=NOW)

    assert first.id != second.id


def test_create_strips_surrounding_whitespace() -> None:
    assert Workspace.create("  Personal search \n", now=NOW).name == "Personal search"


@pytest.mark.parametrize("name", ["", "   ", "\t\n"])
def test_rejects_blank_name(name: str) -> None:
    with pytest.raises(InvalidWorkspaceError, match="blank"):
        Workspace.create(name, now=NOW)


def test_rejects_untrimmed_name_when_constructed_directly() -> None:
    with pytest.raises(InvalidWorkspaceError, match="whitespace"):
        make_workspace(name=" Personal search")


def test_accepts_name_at_maximum_length() -> None:
    name = "a" * WORKSPACE_NAME_MAX_LENGTH

    assert Workspace.create(name, now=NOW).name == name


def test_rejects_name_over_maximum_length() -> None:
    with pytest.raises(InvalidWorkspaceError, match="at most"):
        Workspace.create("a" * (WORKSPACE_NAME_MAX_LENGTH + 1), now=NOW)


@pytest.mark.parametrize("field", ["created_at", "updated_at"])
def test_rejects_naive_timestamps(field: str) -> None:
    with pytest.raises(InvalidWorkspaceError, match="timezone-aware"):
        make_workspace(**{field: datetime(2026, 1, 15, 9, 30)})  # noqa: DTZ001


def test_rejects_updated_at_before_created_at() -> None:
    with pytest.raises(InvalidWorkspaceError, match="earlier"):
        make_workspace(updated_at=NOW - timedelta(seconds=1))


def test_is_immutable() -> None:
    workspace = Workspace.create("Personal search", now=NOW)

    with pytest.raises(FrozenInstanceError):
        workspace.name = "Other"  # type: ignore[misc]
