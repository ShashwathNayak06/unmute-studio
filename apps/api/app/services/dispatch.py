"""Request-scoped Core port for the published DiscoverJobDispatcher protocol."""

import json
from hashlib import sha256
from uuid import UUID

from app.models.platform import Asset, Job
from app.repositories.access import owned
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
        return self.view.model_validate(view.model_dump(include=set(self.view.model_fields)))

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
            raise self.error("unavailable")
        if project.mode != "discover":
            raise self.error("invalid_request")
        binding = self.registry.resolve(operation)
        if not binding or operation not in self.registry.enabled():
            raise self.error("unavailable")
        if type(payload) is not binding.request:
            raise self.error("invalid_request")
        if data.get("speak_reply"):
            raise self.error("unapproved")
        if data.get("base_revision_id") != (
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
