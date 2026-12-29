from time import monotonic
from uuid import UUID, uuid4

from app.db.session import Session
from app.models.platform import Message
from app.providers.sarvam.client import ProviderError
from app.repositories.director import request_for
from app.schemas.director import Plan
from app.services.approvals import authorized_tools
from app.services.director import TIMEOUT, Blocked, Registry, execute, propose
from app.tasks.leases import LostLease, claim, locked

OPERATIONS = ("director_plan", "director_execute")
ATTEMPTS = 3


def run(key: UUID, handlers: Registry) -> bool:
    """Return true only when a bounded transient retry was scheduled."""
    token = uuid4()
    deadline = monotonic() + TIMEOUT
    with Session.begin() as db:
        row = claim(db, key, token, operations=OPERATIONS, max_attempts=ATTEMPTS)
        if row is None:
            return False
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
        handlers = authorized_tools(handlers, UUID(payload["owner"]))
        if handlers.fixture != payload["fixture"]:
            raise Blocked("workflow_unavailable")
        if operation == "director_plan":
            proposal = propose(request, handlers)
            if isinstance(proposal, str):
                text = proposal
            else:
                plan = proposal.model_dump(mode="json")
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
                channel="director",
                language=request.language,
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
