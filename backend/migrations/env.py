"""Alembic environment using the application's settings and async engine."""

import asyncio

from alembic import context
from sqlalchemy.engine import Connection

# Import each feature module's persistence mappings so autogenerate can see them.
import app.modules.candidate_profiles.infrastructure
import app.modules.workspaces.infrastructure  # noqa: F401
from app.config import get_settings
from app.shared.database import Base, create_engine
from app.shared.logging import configure_logging

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Emit SQL to stdout without connecting (``alembic upgrade head --sql``)."""
    context.configure(
        url=get_settings().database_url.get_secret_value(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def _run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    engine = create_engine(get_settings())
    try:
        async with engine.connect() as connection:
            await connection.run_sync(_run_migrations)
    finally:
        await engine.dispose()


configure_logging(get_settings().log_level)

if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
