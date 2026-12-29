from uuid import UUID

from app.core.auth import DB, Owner
from app.media.captions import validate_cues
from app.models.platform import Job
from app.repositories.access import owned
from app.repositories.revisions import append
from app.routers.platform import view
from app.schemas.performance import Performance, Review
from app.schemas.platform import JobView
from app.schemas.revisions import RevisionView, TextDraft
from app.tasks.creation import Creation
from app.tasks.performance import preview_bytes, summary
from fastapi import APIRouter, Header, HTTPException, Response

router = APIRouter(prefix="/projects/{p}/performance", tags=["Perform"])


@router.post("", status_code=202)
def process(
    p: UUID,
    data: Performance,
    user: Owner,
    db: DB,
    idempotency_key: str = Header(min_length=1, max_length=128),
) -> JobView:
    return view(
        Creation(db).submit(
            "performance",
            actor_id=user.id,
            project_id=p,
            payload=data,
            idempotency_key=idempotency_key,
        )
    )


def completed(db, p, j):
    row = db.get(Job, j)
    if (
        not row
        or row.project_id != p
        or row.operation != "performance"
        or row.status != "succeeded"
        or not row.result.get("asset_ids")
    ):
        raise HTTPException(404, "not_found")
    return row


@router.get("/{j}/preview")
def preview(p: UUID, j: UUID, user: Owner, db: DB):
    owned(db, user.id, p)
    row = completed(db, p, j)
    return Response(
        preview_bytes(db, row, True),
        media_type="video/mp4",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.post("/{j}/review", response_model=RevisionView)
def save(p: UUID, j: UUID, data: Review, user: Owner, db: DB):
    project = owned(db, user.id, p, lock=True)
    row = completed(db, p, j)
    req = Performance.model_validate(row.input["request"])
    if req.parent_id != project.head_revision_id:
        raise HTTPException(409, "stale_revision")
    try:
        validate_cues(data.captions, row.result["performance"]["duration_ms"])
        if any(a.end_ms > b.start_ms for a, b in zip(data.captions, data.captions[1:])):
            raise ValueError("overlap")
        content = summary(row, data)
        draft = TextDraft(
            format="performance", body={"text": content}, language=req.language, asset_ids=[]
        )
    except ValueError:
        raise HTTPException(422, "invalid_captions") from None
    rev = append(db, user.id, p, req.parent_id, draft, commit=False)
    row.result = {
        **row.result,
        "revision_id": str(rev.id),
        "performance": {**row.result["performance"], "review": data.model_dump(mode="json")},
    }
    db.commit()
    return rev
