"""Profile consent versions and ordered output sets."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "991ca35eae23"
down_revision = "821cf9beabbc"


def upgrade():
    op.create_table(
        "style_profiles",
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("version", sa.Uuid(), nullable=False),
        sa.Column("preferences", JSONB(), nullable=False),
    )
    op.add_column(
        "job_outputs", sa.Column("position", sa.Integer(), server_default="1", nullable=False)
    )
    op.create_unique_constraint("uq_output_position", "job_outputs", ["job_id", "position"])
    op.drop_constraint("job_outputs_job_id_key", "job_outputs", type_="unique")


def downgrade():
    op.create_unique_constraint("job_outputs_job_id_key", "job_outputs", ["job_id"])
    op.drop_constraint("uq_output_position", "job_outputs", type_="unique")
    op.drop_column("job_outputs", "position")
    op.drop_table("style_profiles")
