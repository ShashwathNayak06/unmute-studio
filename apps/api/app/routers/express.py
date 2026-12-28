"""Core includes this router under /api/v1 and supplies the job dispatcher."""

from typing import Annotated, Protocol
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException

from app.core.auth import DB, Owner
from app.models.platform import Asset
from app.repositories.access import owned
from app.schemas.express_drafts import DraftInput, DraftJob
from app.schemas.express_transcripts import TranscriptInput, TranscriptJob

router = APIRouter(tags=["express"])


class TranscriptDispatcher(Protocol):
    def enqueue_transcript(
        self, *, actor_id: UUID, project_id: UUID, payload: TranscriptInput, idempotency_key: str
    ) -> TranscriptJob:
        """Recheck access atomically, deduplicate by key, enqueue only the job ID."""
        ...


def get_dispatcher() -> TranscriptDispatcher:
    raise HTTPException(503, "unavailable")


@router.post("/projects/{p}/transcripts", status_code=202)
def submit_transcript(
    p: UUID,
    payload: TranscriptInput,
    user: Owner,
    db: DB,
    dispatcher: Annotated[TranscriptDispatcher, Depends(get_dispatcher)],
    idempotency_key: Annotated[str, Header(min_length=1, max_length=128, pattern=r"^\S+$")],
) -> TranscriptJob:
    project = owned(db, user.id, p)
    asset = owned(db, user.id, payload.asset_id, Asset)
    if project.mode != "express" or asset.project_id != p:
        raise HTTPException(404, "not_found")
    if asset.state != "ready":
        raise HTTPException(409, "asset_unready")
    if asset.kind != "original" or not asset.mime.startswith("audio/"):
        raise HTTPException(415, "unsupported_media")
    job = dispatcher.enqueue_transcript(
        actor_id=user.id, project_id=p, payload=payload, idempotency_key=idempotency_key
    )
    if job.project_id != p:
        raise HTTPException(503, "unavailable")
    return job


class DraftDispatcher(Protocol):
    def enqueue_draft(
        self, *, actor_id: UUID, project_id: UUID, payload: DraftInput, idempotency_key: str
    ) -> DraftJob:
        """Check ownership, deduplicate and compare the base atomically before dispatch."""
        ...


class StaleRevision(Exception):
    """The supplied parent is no longer the current project head."""


def get_draft_dispatcher() -> DraftDispatcher:
    raise HTTPException(503, "unavailable")


@router.post("/projects/{p}/drafts", status_code=202)
def submit_post(
    p: UUID,
    payload: DraftInput,
    user: Owner,
    db: DB,
    dispatcher: Annotated[DraftDispatcher, Depends(get_draft_dispatcher)],
    idempotency_key: Annotated[str, Header(min_length=1, max_length=128, pattern=r"^\S+$")],
) -> DraftJob:
    if owned(db, user.id, p).mode != "express":
        raise HTTPException(404, "not_found")
    try:
        job = dispatcher.enqueue_draft(
            actor_id=user.id, project_id=p, payload=payload, idempotency_key=idempotency_key
        )
    except StaleRevision:
        raise HTTPException(409, "stale_revision") from None
    if job.project_id != p:
        raise HTTPException(503, "unavailable")
    return job
