"""Core-only approval projections. Recheck under the project lock at every use."""

from contextlib import nullcontext
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.db.session import Session as Sessions
from app.models.platform import User
from app.repositories.access import owned
from app.repositories.privacy import current
from app.repositories.revisions import lookup
from app.schemas.director import Step
from app.schemas.privacy import ExportGrant
from app.services.director import Registry
from sqlalchemy.orm import Session


@dataclass(frozen=True)
class Segment:
    segment_id: str
    text: str


@dataclass(frozen=True)
class ApprovedRevision:
    revision_id: UUID
    project_id: UUID
    owner_id: UUID
    language: str
    segments: tuple[Segment, ...]
    content_approved_at: datetime


def approved_revision(
    db: Session, *, owner_id: UUID, project_id: UUID, revision_id: UUID
) -> ApprovedRevision | None:
    project = owned(db, owner_id, project_id, lock=True)
    if project.head_revision_id != revision_id or db.get(User, owner_id).disabled_at:
        return None
    _, approval = current(db, project)
    if not approval:
        return None
    content = lookup(db, project_id, revision_id).draft
    if not content or content["format"] not in ("post", "faceless"):
        return None
    return ApprovedRevision(
        revision_id,
        project_id,
        owner_id,
        content["language"],
        (Segment("body.text", content["body"]["text"]),),
        approval.created_at,
    )


class ExportAuthority(Protocol):
    """Trusted server lookup only. Return None for unverified, missing or revoked outputs."""

    def verified_consent(
        self, db: Session, *, project_id: UUID, output_id: UUID
    ) -> ExportGrant | None: ...


def export_allowed(
    db: Session, *, owner_id: UUID, grant: ExportGrant, authority: ExportAuthority | None = None
) -> bool:
    if owner_id != grant.owner_id:
        return False
    project = owned(db, owner_id, grant.project_id, lock=True)
    review, approval = current(db, project)
    if (
        not approval
        or authority is None
        or db.get(User, owner_id).disabled_at
        or grant.authorized_at < approval.created_at
        or approval.id != grant.approval_id
        or approval.revision_id != grant.revision_id
        or review.id != grant.review_id
    ):
        return False
    # Full equality binds the approved asset set and every digest to this exact output.
    return grant == authority.verified_consent(db, project_id=project.id, output_id=grant.output_id)


def authorized_tools(
    registry: Registry, owner_id: UUID, session: Session | None = None
) -> Registry:
    def check(project_id: UUID, revision_id: UUID, step: Step) -> bool:
        if step.op not in ("translate", "narrate", "render"):
            return False
        with nullcontext(session) if session is not None else Sessions() as db:
            projection = approved_revision(
                db, owner_id=owner_id, project_id=project_id, revision_id=revision_id
            )
            if step.op == "render" and projection and step.format == "faceless":
                from app.services.outputs import narrations

                project = owned(db, owner_id, project_id)
                _, approval = current(db, project)
                return bool(
                    narrations(db, project, lookup(db, project_id, revision_id).draft, approval.id)
                )
            return bool(
                projection and (step.op != "narrate" or step.language == projection.language)
            )

    return replace(registry, approved=check)
