"""verified_outputs

Revision ID: 821cf9beabbc
Revises: 450e447fe649
Create Date: 2026-12-26 15:00:09.798403

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "821cf9beabbc"
down_revision: Union[str, Sequence[str], None] = "450e447fe649"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_unique_constraint("uq_asset_project", "assets", ["project_id", "id"])
    op.create_unique_constraint(
        "uq_consent_source",
        "content_approvals",
        ["project_id", "revision_id", "review_id", "owner_id", "id"],
    )
    op.create_table(
        "job_outputs",
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("revision_id", sa.Uuid(), nullable=False),
        sa.Column("review_id", sa.Uuid(), nullable=False),
        sa.Column("approval_id", sa.Uuid(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("asset_id", sa.Uuid(), nullable=False),
        sa.Column("format", sa.String(), nullable=False),
        sa.Column("language", sa.String(), nullable=False),
        sa.Column("sha256", sa.String(), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("manifest", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("size_bytes > 0"),
        sa.ForeignKeyConstraint(
            ["project_id", "asset_id"],
            ["assets.project_id", "assets.id"],
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "job_id"],
            ["jobs.project_id", "jobs.id"],
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "revision_id", "review_id", "owner_id", "approval_id"],
            [
                "content_approvals.project_id",
                "content_approvals.revision_id",
                "content_approvals.review_id",
                "content_approvals.owner_id",
                "content_approvals.id",
            ],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("asset_id"),
        sa.UniqueConstraint("job_id"),
        sa.UniqueConstraint("project_id", "id"),
    )
    op.create_index("ix_outputs_source", "job_outputs", ["project_id", "approval_id"], unique=False)
    op.create_table(
        "export_consents",
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("output_id", sa.Uuid(), nullable=False),
        sa.Column("grant_data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "output_id"],
            ["job_outputs.project_id", "job_outputs.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_output_consent",
        "export_consents",
        ["output_id"],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        "uq_output_consent",
        table_name="export_consents",
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.drop_table("export_consents")
    op.drop_index("ix_outputs_source", table_name="job_outputs")
    op.drop_table("job_outputs")
    op.drop_constraint("uq_consent_source", "content_approvals", type_="unique")
    op.drop_constraint("uq_asset_project", "assets", type_="unique")
