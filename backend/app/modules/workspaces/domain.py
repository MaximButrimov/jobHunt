"""Workspace domain model. Free of framework and persistence dependencies."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid7

WORKSPACE_NAME_MAX_LENGTH = 100


class InvalidWorkspaceError(ValueError):
    """A workspace value violates a domain invariant."""


@dataclass(frozen=True, slots=True)
class Workspace:
    """Owner of user data. Records in other modules are scoped to a workspace id."""

    id: UUID
    name: str
    created_at: datetime
    updated_at: datetime

    def __post_init__(self) -> None:
        _validate_name(self.name)
        for field_name in ("created_at", "updated_at"):
            if getattr(self, field_name).utcoffset() is None:
                raise InvalidWorkspaceError(f"{field_name} must be timezone-aware")
        if self.updated_at < self.created_at:
            raise InvalidWorkspaceError("updated_at must not be earlier than created_at")

    @classmethod
    def create(cls, name: str, *, now: datetime) -> Workspace:
        """Create a new workspace. Surrounding whitespace in ``name`` is removed."""
        return cls(id=uuid7(), name=name.strip(), created_at=now, updated_at=now)


def _validate_name(name: str) -> None:
    if not name.strip():
        raise InvalidWorkspaceError("name must not be blank")
    if name != name.strip():
        raise InvalidWorkspaceError("name must not have surrounding whitespace")
    if len(name) > WORKSPACE_NAME_MAX_LENGTH:
        raise InvalidWorkspaceError(f"name must be at most {WORKSPACE_NAME_MAX_LENGTH} characters")
