"""FastAPI application factory.

Run locally with ``uv run python -m app``. On startup the app connects to the
database and ensures the default local workspace exists, so migrations must
be applied first. There is no module-level app instance, so importing this
module has no configuration or database side effects.
"""

import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from datetime import UTC, datetime

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import __version__
from app.api.v1.router import api_v1_router
from app.config import Settings, get_settings
from app.modules.workspaces.application import ensure_default_workspace
from app.modules.workspaces.infrastructure import SqlAlchemyWorkspaceStore
from app.shared.database import create_engine, create_session_factory
from app.shared.errors import register_error_handlers
from app.shared.logging import configure_logging

logger = logging.getLogger(__name__)

API_V1_PREFIX = "/api/v1"

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


async def _add_security_headers(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    response = await call_next(request)
    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    return response


async def _initialize_default_workspace(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    try:
        async with session_factory() as session, session.begin():
            workspace = await ensure_default_workspace(
                SqlAlchemyWorkspaceStore(session), now=datetime.now(UTC)
            )
    except SQLAlchemyError as error:
        logger.error(
            "Database initialization failed (%s). Check JSA_DATABASE_URL and run "
            "`uv run alembic upgrade head`.",
            type(error).__name__,
        )
        raise
    logger.info("Default workspace ready: %s", workspace.id)


def _lifespan(settings: Settings) -> Callable[[FastAPI], AbstractAsyncContextManager[None]]:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # The application's only engine and session factory.
        engine = create_engine(settings)
        try:
            session_factory = create_session_factory(engine)
            await _initialize_default_workspace(session_factory)
            app.state.engine = engine
            app.state.session_factory = session_factory
            yield
        finally:
            await engine.dispose()

    return lifespan


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title="Job Search Assistant API",
        version=__version__,
        openapi_url=f"{API_V1_PREFIX}/openapi.json",
        docs_url=f"{API_V1_PREFIX}/docs",
        redoc_url=None,
        lifespan=_lifespan(settings),
    )
    app.state.settings = settings

    app.middleware("http")(_add_security_headers)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type"],
    )
    # Rejects unexpected Host headers (DNS-rebinding protection for a loopback service).
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)

    register_error_handlers(app)
    app.include_router(api_v1_router, prefix=API_V1_PREFIX)
    return app
