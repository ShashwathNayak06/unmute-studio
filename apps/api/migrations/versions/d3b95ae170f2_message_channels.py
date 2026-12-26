"""Keep pre-existing conversations in the Director channel."""

import sqlalchemy as sa
from alembic import op

revision = "d3b95ae170f2"
down_revision = "c70a1ed4b526"


def upgrade() -> None:
    op.add_column(
        "messages", sa.Column("channel", sa.String(), nullable=False, server_default="director")
    )
    op.add_column("messages", sa.Column("language", sa.String(64)))
    op.execute("""UPDATE messages AS m SET language =
        COALESCE(NULLIF(j.input->'turn'->>'language',''),p.language)
        FROM jobs j JOIN projects p ON j.project_id=p.id WHERE j.id=m.job_id""")
    op.alter_column("messages", "language", nullable=False)
    op.alter_column("messages", "channel", server_default=None)
    op.create_check_constraint(
        "ck_message_channel", "messages", "channel in ('director','discover')"
    )
    op.drop_index("ix_message_history", table_name="messages")
    op.create_index("ix_message_history", "messages", ["project_id", "channel", "created_at", "id"])


def downgrade() -> None:
    if op.get_bind().scalar(
        sa.text("SELECT EXISTS(SELECT 1 FROM messages WHERE channel='discover')")
    ):
        raise RuntimeError(
            "Archive Discover conversations separately before removing channel isolation"
        )
    op.drop_index("ix_message_history", table_name="messages")
    op.create_index("ix_message_history", "messages", ["project_id", "created_at", "id"])
    op.drop_constraint("ck_message_channel", "messages", type_="check")
    op.drop_column("messages", "language")
    op.drop_column("messages", "channel")
