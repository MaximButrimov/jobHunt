"""Version 1 API router. Feature modules contribute their routers here."""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from app import __version__
from app.modules.candidate_profiles.api import router as candidate_profile_router

api_v1_router = APIRouter()
api_v1_router.include_router(candidate_profile_router)


class HealthResponse(BaseModel):
    status: Literal["ok"]
    version: str


@api_v1_router.get("/health", tags=["system"])
async def get_health() -> HealthResponse:
    """Liveness check. Does not touch the database or any external service."""
    return HealthResponse(status="ok", version=__version__)
