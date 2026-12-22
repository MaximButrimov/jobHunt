"""SQLAlchemy persistence mapping and storage for workspaces.

Internal to the workspaces module: other modules reference a workspace by id
(foreign key to ``workspaces.id``) and must not use this mapping directly.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, String, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from app.modules.workspaces.domain import WORKSPACE_NAME_MAX_LENGTH, Workspace
from app.shared.database import Base


class WorkspaceRecord(Base):
    __tablename__ = "workspaces"
    __table_args__ = (
        CheckConstraint("btrim(name) <> ''", name="name_not_blank"),
        CheckConstraint("name = btrim(name)", name="name_trimmed"),
        CheckConstraint("updated_at >= created_at", name="updated_at_not_before_created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(WORKSPACE_NAME_MAX_LENGTH))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    @classmethod
    def from_domain(cls, workspace: Workspace) -> WorkspaceRecord:
        return cls(
            id=workspace.id,
            name=workspace.name,
            created_at=workspace.created_at,
            updated_at=workspace.updated_at,
        )

    def to_domain(self) -> Workspace:
        return Workspace(
            id=self.id,
            name=self.name,
            created_at=self.created_at,
            updated_at=self.updated_at,
        )


class SqlAlchemyWorkspaceStore:
    """PostgreSQL implementation of ``WorkspaceStore`` within the caller's session."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_if_absent(self, workspace: Workspace) -> Workspace:
        # INSERT ... ON CONFLICT DO NOTHING is atomic under concurrency: a
        # competing insert waits for the first transaction, then skips. The
        # follow-up SELECT (a new snapshot under READ COMMITTED) sees the row.
        await self._session.execute(
            insert(WorkspaceRecord)
            .values(
                id=workspace.id,
                name=workspace.name,
                created_at=workspace.created_at,
                updated_at=workspace.updated_at,
            )
            .on_conflict_do_nothing(index_elements=[WorkspaceRecord.id])
        )
        record = (
            await self._session.scalars(
                select(WorkspaceRecord)
                .where(WorkspaceRecord.id == workspace.id)
                .execution_options(populate_existing=True)
            )
        ).one()
        return record.to_domain()
