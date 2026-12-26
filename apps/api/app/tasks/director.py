from datetime import UTC, datetime, timedelta
from time import monotonic
from uuid import UUID, uuid4

from app.db.session import Session
from app.models.platform import Job, Message, Project
from app.providers.sarvam.client import ProviderError
from app.repositories.director import request_for
from app.schemas.director import Plan
from app.services.director import TIMEOUT, Blocked, Registry, execute, propose
from sqlalchemy import select
from sqlalchemy.orm import Session as DBSession

OPERATIONS = ("director_plan", "director_execute")
ATTEMPTS = 3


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
    row = db.get(Job, key, with_for_update=True)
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


def run(key: UUID, handlers: Registry) -> bool:
    """Return true only when a bounded transient retry was scheduled."""
    token = uuid4()
    deadline = monotonic() + TIMEOUT
    with Session.begin() as db:
        row = db.get(Job, key, with_for_update=True)
        now = datetime.now(UTC)
        if (
            not row
            or row.operation not in OPERATIONS
            or not (
                row.status == "queued" or (row.status == "running" and row.lease_until_at <= now)
            )
        ):
            return False
        if row.attempts >= ATTEMPTS:
            row.status, row.error_code = "failed", "attempts_exhausted"
            row.lease_token = row.lease_until_at = None
            return False
        row.status = "running"
        row.attempts += 1
        row.progress = 5
        row.lease_token = token
        row.lease_until_at = now + timedelta(seconds=45)
        operation = row.operation
        payload = row.input

    def checkpoint(progress: int):
        with Session.begin() as db:
            project, row = locked(db, key, token)
            if monotonic() >= deadline:
                raise Blocked("timeout")
            row.progress = progress
            return request_for(db, project, row)

    error = None
    retry = False
    plan = draft = None
    try:
        request = checkpoint(10)
        if handlers.fixture != payload["fixture"]:
            raise Blocked("workflow_unavailable")
        if operation == "director_plan":
            plan = propose(request, handlers).model_dump(mode="json")
            text = "Review the proposed steps before running them."
        else:
            result = execute(Plan.model_validate(payload["plan"]), request, handlers, checkpoint)
            draft = result.draft.model_dump(mode="json") if result.draft else None
            text = result.assistant_text or "Review this suggestion before saving."
    except LostLease:
        return False
    except Blocked as exc:
        error = exc.code
    except ProviderError as exc:
        error = "provider_unavailable"
        retry = exc.retryable
    except Exception:
        error = "workflow_failed"

    try:
        with Session.begin() as db:
            project, row = locked(db, key, token)
            try:
                request_for(db, project, row)
                if monotonic() >= deadline:
                    raise Blocked("timeout")
            except Blocked as exc:
                error, retry = exc.code, False
            row.lease_token = row.lease_until_at = None
            if retry and row.attempts < ATTEMPTS:
                row.status = "queued"
                return True
            if error:
                row.status, row.error_code = "failed", error
                return False
            answer = Message(
                id=uuid4(),
                project_id=project.id,
                job_id=key,
                role="assistant",
                text=text,
                plan=plan,
                draft=draft,
            )
            db.add(answer)
            row.status = "succeeded"
            row.progress = 100
            row.result = {"message_ids": [str(answer.id)]}
    except LostLease:
        return False
    return False
