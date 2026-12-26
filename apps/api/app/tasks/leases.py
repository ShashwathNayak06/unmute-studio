"""Shared ownership of the active job lease. Use inside a short transaction."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from app.models.platform import Job, Project
from sqlalchemy import select
from sqlalchemy.orm import Session as DBSession


class LostLease(Exception):
    pass


def locked(db: DBSession, key: UUID, token: UUID) -> tuple[Project, Job]:
    # Lock in project-then-job order, as for submission and archive.
    project = db.scalar(
        select(Project)
        .join(Job, Job.project_id == Project.id)
        .where(Job.id == key)
        .with_for_update(of=Project)
    )
    row = db.get(Job, key, with_for_update=True, populate_existing=True)
    if (
        not project
        or not row
        or row.status != "running"
        or not token
        or row.lease_token != token
        or row.lease_until_at is None
        or row.lease_until_at <= datetime.now(UTC)
    ):
        raise LostLease
    return project, row


def claim(
    db: DBSession, key: UUID, token: UUID, *, operations: tuple[str, ...], max_attempts: int = 3
) -> Job | None:
    """Call inside a short transaction. Only the winner gets a running job."""
    row = db.get(Job, key, with_for_update=True, populate_existing=True)
    now = datetime.now(UTC)
    if (
        not row
        or row.operation not in operations
        or not (
            row.status == "queued"
            or (
                row.status == "running"
                and row.lease_until_at is not None
                and row.lease_until_at <= now
            )
        )
    ):
        return None
    if row.attempts >= max_attempts:
        row.status, row.error_code = "failed", "attempts_exhausted"
        row.lease_token = row.lease_until_at = None
        return None
    row.status = "running"
    row.attempts += 1
    row.progress = 5
    row.lease_token = token
    row.lease_until_at = now + timedelta(seconds=45)
    return row
