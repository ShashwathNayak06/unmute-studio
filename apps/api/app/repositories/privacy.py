"""Serialize review transitions with revision writes using the project row lock."""

from datetime import UTC, datetime
from uuid import UUID

from app.models.platform import ContentApproval, PrivacyReview, Project
from sqlalchemy import select, update
from sqlalchemy.orm import Session


def invalidate(db: Session, project: Project) -> None:
    project.privacy_version += 1
    now = datetime.now(UTC)
    for model in (ContentApproval, PrivacyReview):
        stmt = update(model).where(model.project_id == project.id, model.invalidated_at.is_(None))
        if model is ContentApproval:
            stmt = stmt.where(ContentApproval.revoked_at.is_(None))
        db.execute(stmt.values(invalidated_at=now))


def current(db: Session, project: Project) -> tuple[PrivacyReview | None, ContentApproval | None]:
    review = db.scalar(
        select(PrivacyReview).where(
            PrivacyReview.project_id == project.id,
            PrivacyReview.revision_id == project.head_revision_id,
            PrivacyReview.invalidated_at.is_(None),
        )
    )
    if not review or not review.completed_at:
        return review, None
    approval = db.scalar(
        select(ContentApproval).where(
            ContentApproval.project_id == project.id,
            ContentApproval.owner_id == project.owner_id,
            ContentApproval.revision_id == project.head_revision_id,
            ContentApproval.review_id == review.id,
            ContentApproval.revoked_at.is_(None),
            ContentApproval.invalidated_at.is_(None),
        )
    )
    return review, approval


def previously_approved(db: Session, p: UUID) -> bool:
    return (
        db.scalar(
            select(ContentApproval.id)
            .where(ContentApproval.project_id == p, ContentApproval.invalidated_at.is_not(None))
            .limit(1)
        )
        is not None
    )
