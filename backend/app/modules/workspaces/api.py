"""Request-scoped workspace resolution for API routes."""

from typing import Annotated
from uuid import UUID

from fastapi import Depends

from app.modules.workspaces.application import DEFAULT_LOCAL_WORKSPACE_ID


def get_current_workspace_id() -> UUID:
    """Return the workspace the request acts in, decided by the server.

    Local mode has one workspace, so every request uses it. Clients never
    choose a workspace; hosted use would resolve it from an authenticated user
    here, which has not been implemented.
    """
    return DEFAULT_LOCAL_WORKSPACE_ID


CurrentWorkspaceId = Annotated[UUID, Depends(get_current_workspace_id)]
