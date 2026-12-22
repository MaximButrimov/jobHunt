"""Workspace use cases and the storage port they depend on."""

from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.modules.workspaces.domain import Workspace

# Local mode has exactly one workspace. A fixed id lets the primary key make
# its creation idempotent and race-safe without extra schema.
DEFAULT_LOCAL_WORKSPACE_ID = UUID("00000000-0000-0000-0000-000000000001")
DEFAULT_LOCAL_WORKSPACE_NAME = "Local workspace"


class WorkspaceStore(Protocol):
    async def add_if_absent(self, workspace: Workspace) -> Workspace:
        """Insert ``workspace`` unless its id exists; return the stored workspace."""
        ...


async def ensure_default_workspace(store: WorkspaceStore, *, now: datetime) -> Workspace:
    """Return the default local workspace, creating it on first use.

    Safe to call repeatedly and concurrently: an existing workspace is returned
    unchanged. The caller owns the transaction and must commit it.
    """
    candidate = Workspace(
        id=DEFAULT_LOCAL_WORKSPACE_ID,
        name=DEFAULT_LOCAL_WORKSPACE_NAME,
        created_at=now,
        updated_at=now,
    )
    return await store.add_if_absent(candidate)
