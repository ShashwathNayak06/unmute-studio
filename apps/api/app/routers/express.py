"""Core includes this router under /api/v1 and supplies the job dispatcher."""

from typing import Annotated, Protocol
from uuid import UUID

from app.core.auth import DB, Owner
from app.models.platform import Asset
from app.providers.sarvam.client import ProviderError
from app.repositories.access import owned
from app.schemas.express_drafts import DraftInput, DraftJob, IdeaDraftInput
from app.schemas.express_transcripts import TranscriptInput, TranscriptJob
from app.services.express_ideas import reviewed_story, scoped_ideas
from app.services.ideas import IdeaService, IdeaServiceError
from fastapi import APIRouter, Depends, Header, HTTPException, Query

router = APIRouter(tags=["express"])


class TranscriptDispatcher(Protocol):
    def enqueue_transcript(
        self, *, actor_id: UUID, project_id: UUID, payload: TranscriptInput, idempotency_key: str
    ) -> TranscriptJob:
        """Recheck access atomically, deduplicate by key, enqueue only the job ID."""
        ...


def get_dispatcher(db: DB) -> TranscriptDispatcher:
    from app.tasks.creation import Creation

    return Creation(db)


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
        self,
        *,
        actor_id: UUID,
        project_id: UUID,
        payload: DraftInput | IdeaDraftInput,
        idempotency_key: str,
        idea_version: int | None = None,
    ) -> DraftJob:
        """Check ownership, deduplicate and compare the base atomically before dispatch."""
        ...


class StaleRevision(Exception):
    """The supplied parent is no longer the current project head."""


def get_draft_dispatcher(db: DB) -> DraftDispatcher:
    from app.tasks.creation import Creation

    return Creation(db)


def get_express_ideas(user: Owner, db: DB) -> IdeaService | None:
    return scoped_ideas(db, user.id)


@router.post("/projects/{p}/drafts", status_code=202)
def submit_draft(
    p: UUID,
    payload: DraftInput | IdeaDraftInput,
    user: Owner,
    db: DB,
    dispatcher: Annotated[DraftDispatcher, Depends(get_draft_dispatcher)],
    ideas: Annotated[IdeaService | None, Depends(get_express_ideas)],
    idempotency_key: Annotated[str, Header(min_length=1, max_length=128, pattern=r"^\S+$")],
    expected_version: Annotated[int | None, Query(ge=1)] = None,
) -> DraftJob:
    if owned(db, user.id, p).mode != "express":
        raise HTTPException(404, "not_found")
    if isinstance(payload, IdeaDraftInput):
        if expected_version is None:
            raise HTTPException(422, "review_required")
        if ideas is None:
            raise HTTPException(503, "unavailable")
        try:
            reviewed_story(ideas, user.id, p, payload, expected_version)
        except IdeaServiceError as exc:
            codes = {
                "not_found": 404,
                "archived_source": 409,
                "stale_idea": 409,
                "invalid_handoff": 422,
            }
            if exc.code in codes:
                raise HTTPException(codes[exc.code], exc.code) from None
            raise HTTPException(503, "unavailable") from None
        except ProviderError:
            raise HTTPException(422, "unsupported_language") from None
    elif expected_version is not None:
        raise HTTPException(422, "invalid_request")
    try:
        job = dispatcher.enqueue_draft(
            actor_id=user.id,
            project_id=p,
            payload=payload,
            idempotency_key=idempotency_key,
            idea_version=expected_version,
        )
    except StaleRevision:
        raise HTTPException(409, "stale_revision") from None
    if job.project_id != p:
        raise HTTPException(503, "unavailable")
    return job
