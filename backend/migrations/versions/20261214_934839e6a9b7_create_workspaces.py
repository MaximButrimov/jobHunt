"""Create the workspaces table: the ownership boundary for user data.

Revision ID: 934839e6a9b7
Revises:
Create Date: 2026-12-14 14:55:22.473506+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "934839e6a9b7"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "workspaces",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("btrim(name) <> ''", name=op.f("ck_workspaces_name_not_blank")),
        sa.CheckConstraint("name = btrim(name)", name=op.f("ck_workspaces_name_trimmed")),
        sa.CheckConstraint(
            "updated_at >= created_at", name=op.f("ck_workspaces_updated_at_not_before_created_at")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_workspaces")),
    )


def downgrade() -> None:
    op.drop_table("workspaces")
