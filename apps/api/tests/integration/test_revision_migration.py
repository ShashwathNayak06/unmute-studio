"""Run the revision migration cycle in a new local schema only."""

import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

from app.db.session import engine
from sqlalchemy import inspect


def test_revision_migration():
    assert (engine.url.host, engine.url.port, engine.url.database) == ("127.0.0.1", 15432, "unmute")
    schema = "test_revision_" + uuid4().hex

    def migrate(action, target):
        subprocess.run(
            [sys.executable, "-m", "alembic", action, target],
            check=True,
            cwd=Path(__file__).resolve().parents[2],
            env=dict(os.environ, PGOPTIONS=f"-c search_path={schema}"),
        )

    with engine.begin() as connection:
        connection.exec_driver_sql(f"CREATE SCHEMA {schema}")
    try:
        migrate("upgrade", "de13ec03925b")
        assert inspect(engine).has_table("projects", schema=schema)
        uid, pid = uuid4(), uuid4()
        with engine.begin() as connection:
            connection.exec_driver_sql(f"INSERT INTO {schema}.users(id) VALUES (%s)", (uid,))
            connection.exec_driver_sql(
                f"INSERT INTO {schema}.projects(id,owner_id,title,mode,language) VALUES (%s,%s,'DEV FIXTURE','express','en')",
                (pid, uid),
            )
        migrate("upgrade", "c70a1ed4b526")
        jid, mid = uuid4(), uuid4()
        with engine.begin() as connection:
            connection.exec_driver_sql(
                f"INSERT INTO {schema}.jobs(id,project_id,idempotency_key,operation,status,attempts,input) VALUES (%s,%s,'legacy','director_plan','succeeded',1,%s::jsonb)",
                (jid, pid, '{"turn":{"language":"kn-IN"}}'),
            )
            connection.exec_driver_sql(
                f"INSERT INTO {schema}.messages(id,project_id,job_id,role,text) VALUES (%s,%s,%s,'user','DEV FIXTURE')",
                (mid, pid, jid),
            )
        migrate("upgrade", "head")
        with engine.connect() as connection:
            assert connection.exec_driver_sql(
                f"SELECT channel,language FROM {schema}.messages WHERE id=%s", (mid,)
            ).one() == ("director", "kn-IN")
        for action, target in [
            ("downgrade", "de13ec03925b"),
            ("upgrade", "head"),
        ]:
            migrate(action, target)
            inspector = inspect(engine)
            assert inspector.has_table("revisions", schema=schema) == (action == "upgrade")
            assert inspector.has_table("messages", schema=schema) == (action == "upgrade")
            for table in ("privacy_reviews", "content_approvals"):
                assert inspector.has_table(table, schema=schema) == (action == "upgrade")
            for name in ("job_outputs", "export_consents"):
                assert inspector.has_table(name, schema=schema) == (action == "upgrade")
            assert inspector.has_table("ideas", schema=schema) == (action == "upgrade")
            columns = {col["name"] for col in inspector.get_columns("projects", schema=schema)}
            assert ("head_revision_id" in columns) == (action == "upgrade")
            with engine.connect() as connection:
                assert (
                    connection.exec_driver_sql(f"SELECT id FROM {schema}.projects").scalar() == pid
                )
    finally:
        with engine.begin() as connection:
            connection.exec_driver_sql(f"DROP SCHEMA {schema} CASCADE")
