from datetime import UTC, datetime
from hashlib import sha256
from uuid import UUID, uuid4

from app.core.auth import DB, Owner
from app.core.config import settings
from app.models.platform import Asset, Job, Project
from app.repositories.access import archived_project, owned
from app.repositories.privacy import invalidate
from app.repositories.renders import enqueue_render
from app.routers.exports import derived_preview
from app.schemas.exports import Render
from app.schemas.pages import JobPage, ProjectPage
from app.schemas.platform import (
    AssetView,
    Error,
    Health,
    Identity,
    Inspect,
    JobInput,
    JobView,
    ProjectInput,
    ProjectUpdate,
    ProjectView,
)
from app.services.storage import store
from app.tasks.worker import dispatch_render, ping
from fastapi import APIRouter, Header, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from redis import Redis
from sqlalchemy import select

router = APIRouter()
broker = Redis.from_url(str(settings.redis_url), socket_connect_timeout=2, socket_timeout=2)


@router.get("/health/live")
def live() -> Health:
    return Health(status="ok")


@router.get("/health/ready")
def ready(db: DB) -> Health:
    try:
        db.execute(select(Job.id).limit(1))
        broker.ping()
        store.check()
    except Exception:
        raise HTTPException(503, "unavailable") from None
    return Health(status="ready")


@router.get("/me", response_model=Identity)
def me(user: Owner):
    return user


@router.post("/projects", status_code=201, response_model=ProjectView)
def create(data: ProjectInput, user: Owner, db: DB):
    project = Project(**data.model_dump(), owner_id=user.id)
    db.add(project)
    db.commit()
    return project


def page(db, stmt, model, schema, cursor, limit):
    if cursor:
        stmt = stmt.where(model.id > cursor)
    rows = db.scalars(stmt.order_by(model.id).limit(limit + 1)).all()
    return {
        "items": [schema(row) for row in rows[:limit]],
        "next_cursor": rows[limit - 1].id if len(rows) > limit else None,
    }


@router.get("/projects", response_model=ProjectPage)
def projects(
    user: Owner,
    db: DB,
    archived: bool = False,
    cursor: UUID | None = None,
    limit: int = Query(50, ge=1, le=100),
):
    stmt = select(Project).where(
        Project.owner_id == user.id,
        Project.archived_at.is_not(None) if archived else Project.archived_at.is_(None),
    )
    return page(db, stmt, Project, ProjectView.model_validate, cursor, limit)


@router.get("/projects/{p}", response_model=ProjectView)
def project(p: UUID, user: Owner, db: DB):
    return owned(db, user.id, p)


@router.patch("/projects/{p}", response_model=ProjectView)
def update_project(p: UUID, data: ProjectUpdate, user: Owner, db: DB):
    row = owned(db, user.id, p, lock=True)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(row, field, value)
    db.commit()
    return row


@router.post("/projects/{p}/restore", response_model=ProjectView)
def restore(p: UUID, user: Owner, db: DB):
    row = archived_project(db, user.id, p)
    row.archived_at = None
    db.commit()
    return row


@router.delete("/projects/{p}", status_code=204)
def archive(p: UUID, user: Owner, db: DB):
    row = owned(db, user.id, p, lock=True)
    if db.scalar(select(Job.id).where(Job.project_id == p, Job.status.in_(["queued", "running"]))):
        raise HTTPException(409, "active_job")
    invalidate(db, row)
    row.archived_at = datetime.now(UTC)
    db.commit()


@router.post("/projects/{p}/assets", status_code=201, response_model=AssetView)
def upload(p: UUID, file: UploadFile, user: Owner, db: DB):
    owned(db, user.id, p, lock=True)
    mime = file.content_type or ""
    if not mime.startswith(("audio/", "video/", "image/")):
        raise HTTPException(415, "unsupported_media")
    digest = sha256()
    size = 0
    while block := file.file.read(65536):
        size += len(block)
        if size > settings.max_upload_bytes:
            raise HTTPException(413, "too_large")
        digest.update(block)
    if not size:
        raise HTTPException(422, "empty_file")
    file.file.seek(0)
    key = f"{user.id}/{p}/{uuid4()}"
    store.put(key, file.file)
    asset = Asset(
        project_id=p, object_key=key, mime=mime, size_bytes=size, sha256=digest.hexdigest()
    )
    db.add(asset)
    db.commit()
    return asset


@router.get("/assets/{a}", response_model=AssetView)
def asset(a: UUID, user: Owner, db: DB):
    return owned(db, user.id, a, Asset)


@router.get("/assets/{a}/preview")
def preview(a: UUID, user: Owner, db: DB):
    row = owned(db, user.id, a, Asset)
    if row.kind == "derived":
        return derived_preview(db, user, row)
    if row.state != "ready":
        raise HTTPException(409, "unready")
    return StreamingResponse(
        store.read(row.object_key),
        media_type=row.mime,
        headers={"Content-Security-Policy": "sandbox", "X-Content-Type-Options": "nosniff"},
    )


def view(row: Job) -> JobView:
    result = JobView.model_validate(row)
    if row.error_code:
        result.error = Error(
            code=row.error_code, message="Job failed", retryable=False, request_id=row.id
        )
    return result


@router.post("/projects/{p}/jobs", status_code=202)
def enqueue(
    p: UUID,
    data: JobInput | Render | Inspect,
    user: Owner,
    db: DB,
    idempotency_key: str = Header(min_length=1, max_length=128),
) -> JobView:
    project = owned(db, user.id, p, lock=True)
    if isinstance(data, Inspect):
        from app.tasks.creation import Creation

        return view(
            Creation(db).submit(
                "inspect",
                actor_id=user.id,
                project_id=p,
                payload=data,
                idempotency_key=idempotency_key,
            )
        )
    if isinstance(data, Render):
        row, new = enqueue_render(db, project, data, idempotency_key)
        if new:
            dispatch_render(row)
        return view(row)
    row = db.scalar(select(Job).where(Job.project_id == p, Job.idempotency_key == idempotency_key))
    if row and row.operation != data.operation:
        raise HTTPException(409, "key_conflict")
    if not row:
        row = Job(project_id=p, operation=data.operation, idempotency_key=idempotency_key)
        db.add(row)
    db.commit()
    if row.status == "queued":
        ping.delay(str(row.id))
    return view(row)


@router.get("/projects/{p}/jobs", response_model=JobPage)
def jobs(
    p: UUID,
    user: Owner,
    db: DB,
    status: str | None = None,
    cursor: UUID | None = None,
    limit: int = Query(50, ge=1, le=100),
):
    owned(db, user.id, p)
    stmt = select(Job).where(Job.project_id == p)
    if status:
        stmt = stmt.where(Job.status == status)
    return page(db, stmt, Job, view, cursor, limit)


@router.get("/jobs/{j}")
def job(j: UUID, user: Owner, db: DB) -> JobView:
    return view(owned(db, user.id, j, Job))


@router.post("/jobs/{j}/cancel")
def cancel(j: UUID, user: Owner, db: DB) -> JobView:
    row = owned(db, user.id, j, Job, lock=True)
    if row.status in ("succeeded", "failed"):
        raise HTTPException(409, "already_finished")
    row.status = "cancelled"
    row.lease_token = row.lease_until_at = None
    db.commit()
    return view(row)
