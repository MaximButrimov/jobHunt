"""Create candidate profiles and their verifiable, provenance-tracked facts.

Revision ID: e1bf5a508eb9
Revises: 934839e6a9b7
Create Date: 2026-12-22 10:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e1bf5a508eb9"
down_revision: str | Sequence[str] | None = "934839e6a9b7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "candidate_profiles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("display_name", sa.String(length=100), nullable=False),
        sa.Column("headline", sa.String(length=200), nullable=True),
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
        sa.CheckConstraint(
            "btrim(display_name) <> ''", name=op.f("ck_candidate_profiles_display_name_not_blank")
        ),
        sa.CheckConstraint(
            "display_name = btrim(display_name)",
            name=op.f("ck_candidate_profiles_display_name_trimmed"),
        ),
        sa.CheckConstraint(
            "headline IS NULL OR (btrim(headline) <> '' AND headline = btrim(headline))",
            name=op.f("ck_candidate_profiles_headline_not_blank_and_trimmed"),
        ),
        sa.CheckConstraint(
            "updated_at >= created_at",
            name=op.f("ck_candidate_profiles_updated_at_not_before_created_at"),
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name=op.f("fk_candidate_profiles_workspace_id_workspaces"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_candidate_profiles")),
    )
    op.create_index(
        op.f("ix_candidate_profiles_workspace_id"),
        "candidate_profiles",
        ["workspace_id"],
        unique=False,
    )

    op.create_table(
        "candidate_facts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("profile_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("source_reference", sa.String(length=200), nullable=True),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.CheckConstraint(
            "kind IN ('skill', 'work_experience', 'education', 'language', 'link')",
            name=op.f("ck_candidate_facts_kind_known"),
        ),
        sa.CheckConstraint(
            "jsonb_typeof(details) = 'object'", name=op.f("ck_candidate_facts_details_is_object")
        ),
        sa.CheckConstraint(
            "source IN ('user_entered', 'document_import')",
            name=op.f("ck_candidate_facts_source_known"),
        ),
        sa.CheckConstraint(
            "(source = 'document_import') = (source_reference IS NOT NULL)",
            name=op.f("ck_candidate_facts_source_reference_matches_source"),
        ),
        sa.CheckConstraint(
            "verification_status IN ('unverified', 'verified')",
            name=op.f("ck_candidate_facts_verification_status_known"),
        ),
        sa.CheckConstraint(
            "(verification_status = 'verified') = (verified_at IS NOT NULL)",
            name=op.f("ck_candidate_facts_verified_at_matches_status"),
        ),
        sa.CheckConstraint(
            "verified_at IS NULL OR verified_at BETWEEN created_at AND updated_at",
            name=op.f("ck_candidate_facts_verified_at_within_lifetime"),
        ),
        sa.CheckConstraint(
            "updated_at >= created_at",
            name=op.f("ck_candidate_facts_updated_at_not_before_created_at"),
        ),
        sa.ForeignKeyConstraint(
            ["profile_id"],
            ["candidate_profiles.id"],
            name=op.f("fk_candidate_facts_profile_id_candidate_profiles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_candidate_facts")),
    )
    op.create_index(
        "ix_candidate_facts_profile_id_kind",
        "candidate_facts",
        ["profile_id", "kind"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_candidate_facts_profile_id_kind", table_name="candidate_facts")
    op.drop_table("candidate_facts")
    op.drop_index(op.f("ix_candidate_profiles_workspace_id"), table_name="candidate_profiles")
    op.drop_table("candidate_profiles")
