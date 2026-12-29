from uuid import UUID

from app.core.auth import DB, Owner
from app.repositories import revisions
from app.repositories.access import owned
from app.schemas.revisions import RevisionBase, RevisionInput, RevisionPage, RevisionView
from app.services.outputs import approved_assets
from fastapi import APIRouter, HTTPException, Query

router = APIRouter(prefix="/projects/{p}", tags=["Studio"])


@router.get("/drafts/current", response_model=RevisionView)
def current(p: UUID, user: Owner, db: DB):
    project = owned(db, user.id, p)
    if not project.head_revision_id:
        raise HTTPException(404, "not_found")
    row = revisions.lookup(db, p, project.head_revision_id)
    if row.draft is None:
        raise HTTPException(404, "not_found")
    row.export_asset_ids = approved_assets(db, project)
    return row


@router.get("/revisions", response_model=RevisionPage)
def history(
    p: UUID, user: Owner, db: DB, cursor: UUID | None = None, limit: int = Query(20, ge=1, le=100)
):
    project = owned(db, user.id, p)
    page = revisions.history(db, p, cursor, limit)
    for row in page["items"]:
        if row.id == project.head_revision_id:
            row.export_asset_ids = approved_assets(db, project)
    return page


@router.get("/revisions/{r}", response_model=RevisionView)
def revision(p: UUID, r: UUID, user: Owner, db: DB):
    project = owned(db, user.id, p)
    row = revisions.lookup(db, p, r)
    if r == project.head_revision_id:
        row.export_asset_ids = approved_assets(db, project)
    return row


@router.post("/revisions", response_model=RevisionView, status_code=201)
def save(p: UUID, data: RevisionInput, user: Owner, db: DB):
    return revisions.append(db, user.id, p, data.parent_id, draft=data.draft)


@router.post("/revisions/{r}/restore", response_model=RevisionView, status_code=201)
def restore(p: UUID, r: UUID, data: RevisionBase, user: Owner, db: DB):
    return revisions.append(db, user.id, p, data.parent_id, restore=r)


@router.delete("/revisions/{r}", response_model=RevisionView)
def remove(p: UUID, r: UUID, user: Owner, db: DB):
    return revisions.append(db, user.id, p, r)
