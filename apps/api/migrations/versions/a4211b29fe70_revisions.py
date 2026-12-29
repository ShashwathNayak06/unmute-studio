"""Immutable project text history with same-project references."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "a4211b29fe70"
down_revision = "de13ec03925b"


def upgrade() -> None:
    op.create_table(
        "revisions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("parent_id", sa.Uuid()),
        sa.Column("restored_from_id", sa.Uuid()),
        sa.Column("draft", JSONB()),
        sa.UniqueConstraint("project_id", "id"),
        sa.UniqueConstraint("project_id", "version"),
        sa.CheckConstraint("version > 0"),
        sa.ForeignKeyConstraint(
            ["project_id", "parent_id"], ["revisions.project_id", "revisions.id"]
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "restored_from_id"], ["revisions.project_id", "revisions.id"]
        ),
    )
    op.add_column("projects", sa.Column("head_revision_id", sa.Uuid()))
    op.create_foreign_key(
        "fk_project_head", "projects", "revisions", ["id", "head_revision_id"], ["project_id", "id"]
    )


def downgrade() -> None:
    op.drop_constraint("fk_project_head", "projects", type_="foreignkey")
    op.drop_column("projects", "head_revision_id")
    op.drop_table("revisions")
