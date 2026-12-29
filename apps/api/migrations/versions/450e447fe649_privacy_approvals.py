"""privacy_approvals

Revision ID: 450e447fe649
Revises: d3b95ae170f2
Create Date: 2026-12-26 14:28:36.430150

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "450e447fe649"
down_revision: Union[str, Sequence[str], None] = "d3b95ae170f2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "privacy_reviews",
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("revision_id", sa.Uuid(), nullable=False),
        sa.Column("settings", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("findings", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("decisions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("acknowledged", sa.Boolean(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("invalidated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "revision_id"],
            ["revisions.project_id", "revisions.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "revision_id", "id"),
    )
    op.create_index(
        "uq_active_review",
        "privacy_reviews",
        ["project_id"],
        unique=True,
        postgresql_where=sa.text("invalidated_at IS NULL"),
    )
    op.create_table(
        "content_approvals",
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("revision_id", sa.Uuid(), nullable=False),
        sa.Column("review_id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("invalidated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "revision_id", "review_id"],
            ["privacy_reviews.project_id", "privacy_reviews.revision_id", "privacy_reviews.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_active_approval",
        "content_approvals",
        ["project_id"],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL AND invalidated_at IS NULL"),
    )
    op.add_column(
        "projects",
        sa.Column("privacy_settings", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "projects", sa.Column("privacy_version", sa.Integer(), server_default="0", nullable=False)
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("projects", "privacy_version")
    op.drop_column("projects", "privacy_settings")
    op.drop_index(
        "uq_active_approval",
        table_name="content_approvals",
        postgresql_where=sa.text("revoked_at IS NULL AND invalidated_at IS NULL"),
    )
    op.drop_table("content_approvals")
    op.drop_index(
        "uq_active_review",
        table_name="privacy_reviews",
        postgresql_where=sa.text("invalidated_at IS NULL"),
    )
    op.drop_table("privacy_reviews")
