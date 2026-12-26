"""Core persistence for saved stories."""

import sqlalchemy as sa
from alembic import op

revision = "c70a1ed4b526"
down_revision = "b512feb447d0"


def upgrade() -> None:
    op.create_table(
        "ideas",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("story", sa.Text(), nullable=False),
        sa.Column("language", sa.String(64), nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("version > 0", name="ck_idea_version"),
        sa.CheckConstraint("char_length(story) between 1 and 5000", name="ck_idea_story"),
    )
    op.create_index("ix_ideas_project_page", "ideas", ["project_id", "created_at", "id"])
    op.create_index(
        "ix_ideas_page",
        "ideas",
        ["created_at", "id"],
        postgresql_where=sa.text("deleted_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_table("ideas")
