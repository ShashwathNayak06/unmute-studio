from uuid import UUID

from app.models.platform import Revision
from app.repositories.access import owned
from app.repositories.privacy import invalidate
from app.schemas.revisions import TextDraft
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session


def lookup(db: Session, project_id: UUID, key: UUID, missing: int = 404) -> Revision:
    row = db.scalar(select(Revision).where(Revision.project_id == project_id, Revision.id == key))
    if not row:
        raise HTTPException(missing, "invalid_cursor" if missing == 400 else "not_found")
    return row


def history(db: Session, project_id: UUID, cursor: UUID | None, limit: int) -> dict:
    stmt = select(Revision).where(Revision.project_id == project_id)
    if cursor:
        stmt = stmt.where(Revision.version < lookup(db, project_id, cursor, 400).version)
    rows = db.scalars(stmt.order_by(Revision.version.desc()).limit(limit + 1)).all()
    return {"items": rows[:limit], "next_cursor": rows[limit - 1].id if len(rows) > limit else None}


def append(
    db: Session,
    uid: UUID,
    project_id: UUID,
    parent: UUID | None,
    draft: TextDraft | None = None,
    restore: UUID | None = None,
    *,
    commit: bool = True,
) -> Revision:
    # Serialize even the first two writers, when no revision exists to lock.
    project = owned(db, uid, project_id, lock=True)
    if project.head_revision_id != parent:
        raise HTTPException(409, "stale_revision")
    previous = lookup(db, project_id, parent) if parent else None
    if restore:
        content = lookup(db, project_id, restore).draft
        if content is None:
            raise HTTPException(409, "empty_revision")
    elif draft:
        content = draft.model_dump(mode="json")
    else:
        if not previous or previous.draft is None:
            raise HTTPException(404, "not_found")
        content = None
    row = Revision(
        project_id=project_id,
        parent_id=parent,
        restored_from_id=restore,
        version=previous.version + 1 if previous else 1,
        draft=content,
    )
    db.add(row)
    db.flush()
    invalidate(db, project)
    project.head_revision_id = row.id
    if commit:
        db.commit()
    return row
