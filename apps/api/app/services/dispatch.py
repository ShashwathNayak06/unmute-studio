"""Request-scoped Core port for the published DiscoverJobDispatcher protocol."""

import json
from hashlib import sha256
from uuid import UUID

from app.models.platform import Asset, Job
from app.repositories.access import owned
from app.repositories.privacy import current
from app.schemas.platform import Error, JobView, Wire
from app.services.approvals import approved_revision
from app.tasks.registration import Operation, TaskRegistry, feature_tasks
from sqlalchemy import select
from sqlalchemy.orm import Session


class DispatchError(Exception):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


class DiscoverJobDispatcher:
    """Only trusted startup code may inject a registry or feature response/error types."""

    def __init__(
        self,
        db: Session,
        *,
        owner_id: UUID,
        registry: TaskRegistry = feature_tasks,
        error_type: type[Exception] = DispatchError,
        view_type: type[Wire] = JobView,
    ):
        self.db = db
        self.owner = owner_id
        self.registry = registry
        self.error = error_type
        self.view = view_type

    def enqueue_interview(
        self, *, actor_id: UUID, project_id: UUID, payload: Wire, idempotency_key: str
    ) -> Wire:
        return self._submit("interview", actor_id, project_id, payload, idempotency_key)

    def enqueue_localise(
        self, *, actor_id: UUID, project_id: UUID, payload: Wire, idempotency_key: str
    ) -> Wire:
        return self._submit("localise", actor_id, project_id, payload, idempotency_key)

    def enqueue_narration(
        self, *, actor_id: UUID, project_id: UUID, payload: Wire, idempotency_key: str
    ) -> Wire:
        return self._submit("narrate", actor_id, project_id, payload, idempotency_key)

    def _response(self, row: Job) -> Wire:
        view = JobView.model_validate(row)
        if row.error_code:
            view.error = Error(
                code=row.error_code, message="Job failed", retryable=False, request_id=row.id
            )
        return self.view.model_validate(
            view.model_dump(include=set(self.view.model_fields), exclude_none=True)
        )

    def _submit(self, operation: Operation, actor: UUID, p: UUID, payload: Wire, key: str) -> Wire:
        if actor != self.owner:
            raise self.error("not_found")
        if not key.strip() or len(key) > 128 or not isinstance(payload, Wire):
            raise self.error("invalid_request")
        project = owned(self.db, self.owner, p, lock=True)
        data = payload.model_dump(mode="json")
        digest = sha256(
            json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        existing = self.db.scalar(
            select(Job).where(Job.project_id == p, Job.idempotency_key == key)
        )
        if existing:
            if existing.operation != operation or existing.request_hash != digest:
                raise self.error("key_conflict")
            return self._response(existing)
        if operation in ("localise", "narrate"):
            if not project.head_revision_id or data.get("revision_id") != str(
                project.head_revision_id
            ):
                raise self.error("stale_revision")
            # A saved revision alone is not authority to perform these operations.
            if not approved_revision(
                self.db, owner_id=actor, project_id=p, revision_id=project.head_revision_id
            ):
                raise self.error("unapproved_revision")
            data["approval_id"] = str(current(self.db, project)[1].id)
        elif project.mode != "discover":
            raise self.error("invalid_request")
        binding = self.registry.resolve(operation)
        if not binding or operation not in self.registry.enabled():
            raise self.error("unavailable")
        if type(payload) is not binding.request:
            raise self.error("invalid_request")
        if data.get("speak_reply"):
            raise self.error("unapproved")
        if operation == "interview" and data.get("base_revision_id") != (
            str(project.head_revision_id) if project.head_revision_id else None
        ):
            raise self.error("stale_turn")
        if data.get("asset_id"):
            asset = self.db.get(Asset, UUID(data["asset_id"]))
            if not asset or asset.project_id != p:
                raise self.error("not_found")
            if (
                asset.kind != "original"
                or asset.state != "ready"
                or not asset.mime.startswith(("audio/", "video/"))
            ):
                raise self.error("unsupported_media")
        row = Job(
            project_id=p,
            operation=operation,
            idempotency_key=key,
            request_hash=digest,
            input={**data, "owner": str(self.owner)},
            progress=0,
        )
        self.db.add(row)
        self.db.commit()
        self.registry.publish(row)
        return self._response(row)


def approved_input(db, key: UUID, token: UUID):
    """Call within a transaction before provider use and again at completion."""
    from app.services.outputs import source
    from app.tasks.leases import LostLease, locked

    project, row = locked(db, key, token)
    if row.operation not in ("localise", "narrate") or row.input["owner"] != str(project.owner_id):
        raise LostLease
    revision = UUID(row.input["revision_id"])
    source(db, project, revision, UUID(row.input["approval_id"]))
    result = approved_revision(
        db, owner_id=project.owner_id, project_id=project.id, revision_id=revision
    )
    if not result:
        raise LostLease
    return result


def save_translation(db, key: UUID, token: UUID, draft):
    from app.repositories.revisions import append
    from app.schemas.revisions import TextDraft
    from app.tasks.leases import LostLease

    base = approved_input(db, key, token)
    row = db.get(Job, key)
    if (
        row.operation != "localise"
        or draft.base_revision_id != base.revision_id
        or draft.project_id != base.project_id
        or draft.source_language != base.language
        or draft.target_language != row.input["target_language"]
        or [s.segment_id for s in draft.segments] != ["body.text"]
    ):
        raise LostLease
    content = TextDraft(
        format="post",
        language=draft.target_language,
        asset_ids=[],
        body={"text": draft.segments[0].text},
    )
    rev = append(db, base.owner_id, base.project_id, base.revision_id, content, commit=False)
    row.status, row.progress, row.result = "succeeded", 100, {"revision_id": str(rev.id)}
    row.lease_token = row.lease_until_at = None
    return rev.id


def narration_session(key: UUID, token: UUID):
    """Only pass the writer to the producer. Keep promotion in the leased task."""
    from app.db.session import Session
    from app.tasks.leases import LostLease
    from app.tasks.render import narration_output

    with Session.begin() as db:
        revision = approved_input(db, key, token)
        if db.get(Job, key).operation != "narrate":
            raise LostLease
    return narration_output(
        owner_id=revision.owner_id,
        project_id=revision.project_id,
        job_id=key,
        lease_token=token,
        approved=lambda j, r: j == key and r == revision.revision_id,
    )
