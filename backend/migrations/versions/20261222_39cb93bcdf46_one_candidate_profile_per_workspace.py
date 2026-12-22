"""Allow at most one candidate profile per workspace.

Replaces the plain index on ``candidate_profiles.workspace_id`` with a unique
constraint, whose index also serves the foreign key. The upgrade stops with an
error, changing nothing, if a workspace already has more than one profile:
choosing which profile to keep is the user's decision, not the migration's.

Revision ID: 39cb93bcdf46
Revises: e1bf5a508eb9
Create Date: 2026-12-22 14:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "39cb93bcdf46"
down_revision: str | Sequence[str] | None = "e1bf5a508eb9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    duplicated_workspaces = op.get_bind().scalar(
        sa.text(
            "SELECT count(*) FROM ("
            "SELECT workspace_id FROM candidate_profiles "
            "GROUP BY workspace_id HAVING count(*) > 1) AS duplicated"
        )
    )
    if duplicated_workspaces:
        raise RuntimeError(
            f"{duplicated_workspaces} workspace(s) have more than one candidate profile. "
            "Remove the extra profiles before upgrading."
        )
    op.create_unique_constraint(
        op.f("uq_candidate_profiles_workspace_id"), "candidate_profiles", ["workspace_id"]
    )
    op.drop_index(op.f("ix_candidate_profiles_workspace_id"), table_name="candidate_profiles")


def downgrade() -> None:
    op.create_index(
        op.f("ix_candidate_profiles_workspace_id"),
        "candidate_profiles",
        ["workspace_id"],
        unique=False,
    )
    op.drop_constraint(
        op.f("uq_candidate_profiles_workspace_id"), "candidate_profiles", type_="unique"
    )
