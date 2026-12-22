"""HTTP routes for the candidate profile and its facts.

The workspace is resolved on the server; clients never send one. Handlers own
the transaction: each write commits explicitly after its use case succeeds,
and anything else is rolled back by the session dependency.
"""

from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response

from app.modules.candidate_profiles.application import (
    CandidateFactNotFoundError,
    CandidateProfileNotFoundError,
    WorkspaceNotFoundError,
    add_fact,
    edit_profile,
    get_or_create_profile,
    get_profile,
    list_facts,
    verify_fact,
)
from app.modules.candidate_profiles.domain import InvalidCandidateProfileError
from app.modules.candidate_profiles.infrastructure import SqlAlchemyCandidateProfileStore
from app.modules.candidate_profiles.schemas import (
    AddFactRequest,
    CandidateFactListResponse,
    CandidateFactResponse,
    CandidateProfileResponse,
    EditProfileRequest,
)
from app.modules.workspaces.api import CurrentWorkspaceId
from app.shared.database import DbSession
from app.shared.errors import ErrorResponse

router = APIRouter(prefix="/candidate-profile", tags=["candidate-profile"])

type _Responses = dict[int | str, dict[str, Any]]

_NOT_FOUND: _Responses = {HTTPStatus.NOT_FOUND.value: {"model": ErrorResponse}}
_UNPROCESSABLE: _Responses = {HTTPStatus.UNPROCESSABLE_CONTENT.value: {"model": ErrorResponse}}
_PROFILE_NOT_FOUND = "Candidate profile not found."
_FACT_NOT_FOUND = "Fact not found."
_WORKSPACE_NOT_FOUND = "Workspace not found."


def _not_found(message: str) -> HTTPException:
    return HTTPException(HTTPStatus.NOT_FOUND, detail=message)


@router.get("", responses=_NOT_FOUND)
async def read_candidate_profile(
    session: DbSession, workspace_id: CurrentWorkspaceId
) -> CandidateProfileResponse:
    """Return the workspace's candidate profile. Never creates one."""
    try:
        profile = await get_profile(SqlAlchemyCandidateProfileStore(session), workspace_id)
    except CandidateProfileNotFoundError:
        raise _not_found(_PROFILE_NOT_FOUND) from None
    return CandidateProfileResponse.from_domain(profile)


@router.post(
    "",
    responses={
        HTTPStatus.CREATED.value: {
            "model": CandidateProfileResponse,
            "description": "The profile was created.",
        },
        **_NOT_FOUND,
    },
)
async def create_candidate_profile(
    session: DbSession, workspace_id: CurrentWorkspaceId, response: Response
) -> CandidateProfileResponse:
    """Return the workspace's profile, creating it first if needed (201 when created)."""
    try:
        result = await get_or_create_profile(
            SqlAlchemyCandidateProfileStore(session), workspace_id, now=datetime.now(UTC)
        )
    except WorkspaceNotFoundError:
        raise _not_found(_WORKSPACE_NOT_FOUND) from None
    await session.commit()
    if result.created:
        response.status_code = HTTPStatus.CREATED
    return CandidateProfileResponse.from_domain(result.profile)


@router.patch("", responses={**_NOT_FOUND, **_UNPROCESSABLE})
async def edit_candidate_profile(
    request: EditProfileRequest, session: DbSession, workspace_id: CurrentWorkspaceId
) -> CandidateProfileResponse:
    """Change the display name and/or headline. Omitted fields are kept; a null headline
    clears it."""
    try:
        profile = await edit_profile(
            SqlAlchemyCandidateProfileStore(session),
            workspace_id,
            display_name=request.display_name_change(),
            headline=request.headline_change(),
            now=datetime.now(UTC),
        )
    except CandidateProfileNotFoundError:
        raise _not_found(_PROFILE_NOT_FOUND) from None
    except InvalidCandidateProfileError as error:
        # Only reachable if the clock moved back past the profile's creation time.
        raise HTTPException(HTTPStatus.UNPROCESSABLE_CONTENT, detail=str(error)) from None
    await session.commit()
    return CandidateProfileResponse.from_domain(profile)


@router.get("/facts", responses=_NOT_FOUND)
async def read_candidate_facts(
    session: DbSession, workspace_id: CurrentWorkspaceId
) -> CandidateFactListResponse:
    """List the profile's facts, oldest first."""
    try:
        facts = await list_facts(SqlAlchemyCandidateProfileStore(session), workspace_id)
    except CandidateProfileNotFoundError:
        raise _not_found(_PROFILE_NOT_FOUND) from None
    return CandidateFactListResponse(facts=[CandidateFactResponse.from_domain(f) for f in facts])


@router.post("/facts", status_code=HTTPStatus.CREATED, responses=_NOT_FOUND)
async def create_candidate_fact(
    request: AddFactRequest, session: DbSession, workspace_id: CurrentWorkspaceId
) -> CandidateFactResponse:
    """Add a fact. User-entered facts are verified on creation; imported facts are not."""
    try:
        fact = await add_fact(
            SqlAlchemyCandidateProfileStore(session),
            workspace_id,
            request.details.to_domain(),
            request.provenance.to_domain(),
            now=datetime.now(UTC),
        )
    except CandidateProfileNotFoundError:
        raise _not_found(_PROFILE_NOT_FOUND) from None
    await session.commit()
    return CandidateFactResponse.from_domain(fact)


@router.post(
    "/facts/{fact_id}/verify",
    responses={**_NOT_FOUND, **_UNPROCESSABLE},
)
async def verify_candidate_fact(
    fact_id: UUID, session: DbSession, workspace_id: CurrentWorkspaceId
) -> CandidateFactResponse:
    """Mark a fact as confirmed by the user. Verifying a verified fact changes nothing."""
    try:
        fact = await verify_fact(
            SqlAlchemyCandidateProfileStore(session), workspace_id, fact_id, now=datetime.now(UTC)
        )
    except CandidateFactNotFoundError:
        raise _not_found(_FACT_NOT_FOUND) from None
    except InvalidCandidateProfileError as error:
        # Only reachable if the clock moved back past the fact's creation time.
        raise HTTPException(HTTPStatus.UNPROCESSABLE_CONTENT, detail=str(error)) from None
    await session.commit()
    return CandidateFactResponse.from_domain(fact)
