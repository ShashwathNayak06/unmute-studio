from uuid import UUID

from app.models.platform import Project
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session


def owned(db: Session, uid: UUID, key: UUID, model: type = Project, lock: bool = False):
    stmt = select(model)
    if model is not Project:
        stmt = stmt.join(Project)
    stmt = stmt.where(model.id == key, Project.owner_id == uid, Project.archived_at.is_(None))
    item = db.scalar(stmt.with_for_update() if lock else stmt)
    if item is None:
        raise HTTPException(404, "not_found")
    return item


def archived_project(db: Session, uid: UUID, key: UUID) -> Project:
    row = db.scalar(
        select(Project)
        .where(Project.id == key, Project.owner_id == uid, Project.archived_at.is_not(None))
        .with_for_update()
    )
    if row is None:
        raise HTTPException(404, "not_found")
    return row
