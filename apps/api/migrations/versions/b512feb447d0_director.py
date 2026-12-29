"""Project conversations and resumable Director jobs."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "b512feb447d0"
down_revision = "a4211b29fe70"


def upgrade() -> None:
    for name, kind in (
        ("progress", sa.Integer()),
        ("request_hash", sa.String()),
        ("input", JSONB()),
        ("result", JSONB()),
        ("proposal_id", sa.Uuid()),
    ):
        op.add_column("jobs", sa.Column(name, kind))
    op.create_unique_constraint("uq_project_job", "jobs", ["project_id", "id"])
    op.create_unique_constraint("uq_job_proposal", "jobs", ["proposal_id"])
    op.create_check_constraint("ck_job_progress", "jobs", "progress between 0 and 100")
    op.create_table(
        "messages",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(), nullable=False),
        sa.Column("text", sa.String(), nullable=False),
        sa.Column("plan", JSONB()),
        sa.Column("draft", JSONB()),
        sa.ForeignKeyConstraint(["project_id", "job_id"], ["jobs.project_id", "jobs.id"]),
        sa.UniqueConstraint("job_id", "role"),
        sa.CheckConstraint("role in ('user','assistant')"),
    )
    op.create_index("ix_message_history", "messages", ["project_id", "created_at", "id"])


def downgrade() -> None:
    op.drop_table("messages")
    for name in ("ck_job_progress", "uq_job_proposal", "uq_project_job"):
        op.drop_constraint(name, "jobs")
    for name in ("proposal_id", "result", "input", "request_hash", "progress"):
        op.drop_column("jobs", name)
