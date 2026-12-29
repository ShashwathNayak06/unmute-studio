"""Isolated FastAPI router for Discover Mode, Idea Bank and Multilingual endpoints.

Owner: Sachit (Discover & Multilingual Content).
Registration: Shashwath includes `router` once under `/api/v1` in `app/main.py`
and wires the three dependency providers below during Phase 3 integration:
  - `get_actor_id` -> verified Supabase user UUID (from `app.core.auth.Owner`)
  - `get_idea_service` -> SQLAlchemy-backed `IdeaService`
  - `get_job_dispatcher` -> Celery/DB-backed `DiscoverJobDispatcher`

Paths follow docs/API.md:
  - POST   /projects/{p}/interview    (202, Idempotency-Key)
  - POST   /projects/{p}/localise     (202, Idempotency-Key)
  - POST   /projects/{p}/narration    (202, Idempotency-Key)
  - POST   /ideas                     (201)
  - GET    /ideas                     (200, cursor/limit)
  - GET    /ideas/{i}                 (200)
  - PATCH  /ideas/{i}                 (200, optimistic concurrency via expected_version)
  - DELETE /ideas/{i}                 (204)
  - POST   /ideas/{i}/handoff         (200, proposed dual-owner Express handoff check)
"""

from collections.abc import Iterator
from typing import Annotated, Protocol
from uuid import UUID

from app.core.auth import DB, Owner
from app.models.platform import Message
from app.repositories.access import owned
from app.repositories.ideas import DiscoverRepositoryAdapter
from app.schemas.discover import (
    DiscoverJobView,
    DiscoverMessagePage,
    DiscoverMessageView,
    DiscoverTurnRequest,
    IdeaHandoffInput,
    IdeaHandoffView,
    IdeaInput,
    IdeaPage,
    IdeaUpdate,
    IdeaView,
    LocaliseRequest,
    NarrationRequest,
)
from app.services.dispatch import DiscoverJobDispatcher as CoreDiscoverJobDispatcher
from app.services.ideas import IdeaService, IdeaServiceError
from app.services.multilingual import MultilingualError
from app.tasks.registration import feature_tasks
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import select

router = APIRouter(tags=["discover"])

_ERROR_STATUS: dict[str, int] = {
    "not_found": 404,
    "forbidden": 403,
    "archived_source": 409,
    "stale_revision": 409,
    "unapproved_revision": 409,
    "unapproved": 409,
    "stale_turn": 409,
    "key_conflict": 409,
    "invalid_handoff": 409,
    "unsupported_media": 415,
    "invalid_request": 422,
    "unsupported_language": 422,
    "unsupported_voice": 422,
    "empty_speech": 422,
    "provider_throttled": 429,
    "invalid_cursor": 422,
}


class DiscoverDispatchError(Exception):
    """Raised by the job dispatcher for owner/state/idempotency errors."""

    def __init__(self, code: str, message: str = "") -> None:
        self.code = code
        self.message = message or code
        super().__init__(self.message)


class DiscoverJobDispatcher(Protocol):
    """Typed port for enqueueing owner-checked Discover/Multilingual jobs."""

    def enqueue_interview(
        self,
        *,
        actor_id: UUID,
        project_id: UUID,
        payload: DiscoverTurnRequest,
        idempotency_key: str,
    ) -> DiscoverJobView: ...

    def enqueue_localise(
        self,
        *,
        actor_id: UUID,
        project_id: UUID,
        payload: LocaliseRequest,
        idempotency_key: str,
    ) -> DiscoverJobView: ...

    def enqueue_narration(
        self,
        *,
        actor_id: UUID,
        project_id: UUID,
        payload: NarrationRequest,
        idempotency_key: str,
    ) -> DiscoverJobView: ...


def get_actor_id(owner: Owner) -> UUID:
    """Expose the verified Supabase subject as the Discover actor ID."""
    return owner.id


def get_idea_service(db: DB, owner: Owner) -> Iterator[IdeaService]:
    """Use Core's owner-scoped SQL repository and commit successful Idea writes."""
    adapter = DiscoverRepositoryAdapter(db, owner_id=owner.id, error_type=IdeaServiceError)
    try:
        yield IdeaService(adapter, adapter)
        db.commit()
    except Exception:
        db.rollback()
        raise


def get_job_dispatcher(db: DB, owner: Owner) -> DiscoverJobDispatcher:
    """Build the Core request-scoped dispatcher with Discover's stable wire view."""
    return CoreDiscoverJobDispatcher(
        db,
        owner_id=owner.id,
        registry=feature_tasks,
        error_type=DiscoverDispatchError,
        view_type=DiscoverJobView,
    )


ActorId = Annotated[UUID, Depends(get_actor_id)]
Ideas = Annotated[IdeaService, Depends(get_idea_service, scope="function")]
Dispatcher = Annotated[DiscoverJobDispatcher, Depends(get_job_dispatcher)]
IdempotencyKey = Annotated[str, Header(min_length=1, max_length=128)]


def _raise_http(code: str) -> HTTPException:
    status = _ERROR_STATUS.get(code, 503)
    detail = code if status != 503 else "unavailable"
    return HTTPException(status_code=status, detail=detail)


@router.post("/projects/{p}/interview", status_code=202, response_model=DiscoverJobView)
def start_interview(
    p: UUID,
    data: DiscoverTurnRequest,
    actor_id: ActorId,
    dispatcher: Dispatcher,
    idempotency_key: IdempotencyKey,
) -> DiscoverJobView:
    try:
        return dispatcher.enqueue_interview(
            actor_id=actor_id,
            project_id=p,
            payload=data,
            idempotency_key=idempotency_key,
        )
    except (DiscoverDispatchError, MultilingualError) as exc:
        raise _raise_http(exc.code) from None


@router.post("/projects/{p}/localise", status_code=202, response_model=DiscoverJobView)
def start_localise(
    p: UUID,
    data: LocaliseRequest,
    actor_id: ActorId,
    dispatcher: Dispatcher,
    idempotency_key: IdempotencyKey,
) -> DiscoverJobView:
    try:
        return dispatcher.enqueue_localise(
            actor_id=actor_id,
            project_id=p,
            payload=data,
            idempotency_key=idempotency_key,
        )
    except (DiscoverDispatchError, MultilingualError) as exc:
        raise _raise_http(exc.code) from None


@router.post("/projects/{p}/narration", status_code=202, response_model=DiscoverJobView)
def start_narration(
    p: UUID,
    data: NarrationRequest,
    actor_id: ActorId,
    dispatcher: Dispatcher,
    idempotency_key: IdempotencyKey,
) -> DiscoverJobView:
    try:
        return dispatcher.enqueue_narration(
            actor_id=actor_id,
            project_id=p,
            payload=data,
            idempotency_key=idempotency_key,
        )
    except (DiscoverDispatchError, MultilingualError) as exc:
        raise _raise_http(exc.code) from None


@router.get("/projects/{p}/discover/messages", response_model=DiscoverMessagePage)
def list_discover_messages(p: UUID, actor_id: ActorId, db: DB) -> DiscoverMessagePage:
    """Return recent persisted interview turns for the verified project owner."""
    project = owned(db, actor_id, p)
    rows = list(
        db.scalars(
            select(Message)
            .where(Message.project_id == project.id, Message.channel == "discover")
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(100)
        ).all()
    )
    rows.reverse()
    return DiscoverMessagePage(items=[DiscoverMessageView.model_validate(row) for row in rows])


@router.post("/ideas", status_code=201, response_model=IdeaView)
def create_idea(data: IdeaInput, actor_id: ActorId, ideas: Ideas) -> IdeaView:
    try:
        record = ideas.create_idea(
            actor_id,
            project_id=data.project_id,
            title=data.title,
            story=data.story,
            language=data.language,
        )
    except IdeaServiceError as exc:
        raise _raise_http(exc.code) from None
    return IdeaView.model_validate(record)


@router.get("/ideas", response_model=IdeaPage)
def list_ideas(
    actor_id: ActorId,
    ideas: Ideas,
    cursor: UUID | None = None,
    limit: int = Query(50, ge=1, le=100),
) -> IdeaPage:
    try:
        items, next_cursor = ideas.list_ideas(actor_id, limit=limit, cursor=cursor)
    except IdeaServiceError as exc:
        raise _raise_http(exc.code) from None
    return IdeaPage(
        items=[IdeaView.model_validate(item) for item in items],
        next_cursor=next_cursor,
    )


@router.get("/ideas/{i}", response_model=IdeaView)
def get_idea(i: UUID, actor_id: ActorId, ideas: Ideas) -> IdeaView:
    try:
        record = ideas.get_idea(actor_id, i)
    except IdeaServiceError as exc:
        raise _raise_http(exc.code) from None
    return IdeaView.model_validate(record)


@router.patch("/ideas/{i}", response_model=IdeaView)
def update_idea(i: UUID, data: IdeaUpdate, actor_id: ActorId, ideas: Ideas) -> IdeaView:
    try:
        record = ideas.update_idea(
            actor_id,
            i,
            expected_version=data.expected_version,
            title=data.title,
            story=data.story,
        )
    except IdeaServiceError as exc:
        raise _raise_http(exc.code) from None
    return IdeaView.model_validate(record)


@router.delete("/ideas/{i}", status_code=204)
def delete_idea(i: UUID, actor_id: ActorId, ideas: Ideas) -> None:
    try:
        ideas.delete_idea(actor_id, i)
    except IdeaServiceError as exc:
        raise _raise_http(exc.code) from None


@router.post("/ideas/{i}/handoff", response_model=IdeaHandoffView)
def handoff_idea(
    i: UUID, data: IdeaHandoffInput, actor_id: ActorId, ideas: Ideas
) -> IdeaHandoffView:
    try:
        handoff = ideas.prepare_express_handoff(
            actor_id,
            idea_id=i,
            target_project_id=data.target_project_id,
        )
    except IdeaServiceError as exc:
        raise _raise_http(exc.code) from None
    return IdeaHandoffView.model_validate(handoff)
