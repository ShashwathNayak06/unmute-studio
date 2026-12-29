from datetime import UTC, datetime
from uuid import UUID

from app.core.auth import DB, Owner
from app.models.platform import ContentApproval, PrivacyReview, Project, Revision
from app.repositories import revisions
from app.repositories.access import owned
from app.repositories.privacy import current, invalidate, previously_approved
from app.schemas.privacy import (
    Approve,
    Command,
    Configure,
    Finding,
    Preferences,
    Review,
    Revoke,
    Scan,
    State,
)
from app.schemas.revisions import TextDraft
from app.services.outputs import approved_assets
from app.services.privacy import detect, sanitize
from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

router = APIRouter(prefix="/projects/{p}/privacy", tags=["Identity Shield"])


def state(db: Session, project: Project, new: Revision | None = None) -> State:
    review, approval = current(db, project)
    return State(
        revision_id=project.head_revision_id,
        version=project.privacy_version,
        settings=project.privacy_settings or {},
        review_id=review.id if review else None,
        findings=review.findings if review else [],
        decisions=review.decisions if review else [],
        acknowledged=bool(review and review.acknowledged),
        reviewed=bool(review and review.completed_at),
        approval_id=approval.id if approval else None,
        approved_at=approval.created_at if approval else None,
        export_ready=bool(approval and approved_assets(db, project)),
        stale=not approval and previously_approved(db, project.id),
        revision=new,
    )


@router.get("")
def read(p: UUID, user: Owner, db: DB) -> State:
    return state(db, owned(db, user.id, p, lock=True))


@router.post("")
def change(p: UUID, data: Command, user: Owner, db: DB) -> State:
    project = owned(db, user.id, p, lock=True)
    if data.revision_id != project.head_revision_id or data.version != project.privacy_version:
        raise HTTPException(409, "stale_review")
    review, approval = current(db, project)
    new = None
    now = datetime.now(UTC)
    if isinstance(data, Configure):
        invalidate(db, project)
        project.privacy_settings = data.settings.model_dump()
    elif isinstance(data, Revoke):
        if not approval or approval.id != data.approval_id:
            raise HTTPException(409, "stale_approval")
        approval.revoked_at = now
        project.privacy_version += 1
    else:
        if approval:
            raise HTTPException(409, "revoke_first")
        if not data.revision_id:
            raise HTTPException(409, "draft_required")
        revision = revisions.lookup(db, p, data.revision_id)
        if not revision.draft:
            raise HTTPException(409, "draft_required")
        draft = TextDraft.model_validate(revision.draft)
        prefs = Preferences.model_validate(project.privacy_settings or {})
        if isinstance(data, Scan):
            invalidate(db, project)
            try:
                findings = detect(draft.body.text, revision.id, prefs)
            except ValueError:
                raise HTTPException(422, "review_limit") from None
            db.add(
                PrivacyReview(
                    project_id=p,
                    revision_id=revision.id,
                    settings=prefs.model_dump(),
                    findings=[f.model_dump(mode="json") for f in findings],
                    decisions=[],
                    acknowledged=False,
                )
            )
        elif not review or review.id != data.review_id:
            raise HTTPException(409, "review_required")
        elif isinstance(data, Review):
            if review.completed_at:
                raise HTTPException(409, "stale_review")
            if (not prefs.enabled or not prefs.categories) and not data.acknowledge:
                raise HTTPException(409, "acknowledgement_required")
            try:
                text = sanitize(
                    draft.body.text,
                    [Finding.model_validate(f) for f in review.findings],
                    data.decisions,
                    data.acknowledge,
                )
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from None
            review.decisions = [d.model_dump(mode="json") for d in data.decisions]
            review.acknowledged = data.acknowledge
            review.completed_at = now
            if text != draft.body.text:
                if len(text) > 20000:
                    raise HTTPException(422, "draft_too_long")
                draft.body.text = text
                new = revisions.append(db, user.id, p, revision.id, draft, commit=False)
            else:
                project.privacy_version += 1
        elif isinstance(data, Approve):
            if not data.confirm or not review.completed_at:
                raise HTTPException(409, "review_required")
            db.add(
                ContentApproval(
                    project_id=p,
                    owner_id=user.id,
                    revision_id=revision.id,
                    review_id=review.id,
                    created_at=now,
                )
            )
            project.privacy_version += 1
    db.flush()
    result = state(db, project, new)
    db.commit()
    return result
