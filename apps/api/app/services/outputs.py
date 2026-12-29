"""Private output identity, verified reads and approval-bound sources."""

from hashlib import sha256
from uuid import UUID

from app.media.faceless import LIMIT, SAMPLES, sample, validate_cues
from app.models.platform import Asset, ExportConsent, Job, Output, Project, Revision, User
from app.repositories.privacy import current
from app.schemas.exports import Narration, Render
from app.schemas.privacy import ExportGrant
from app.services import director
from app.services.storage import store
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

MIME = {
    "performance": "video/mp4",
    "carousel": "image/png",
    "text": "text/plain",
    "faceless": "video/mp4",
    "narration": "audio/wav",
}


def checked_bytes(key: str, digest: str, size: int) -> bytes:
    data = bytearray()
    if not 0 < size <= LIMIT:
        raise ValueError("size")
    for block in store.read(key):
        data.extend(block)
        if len(data) > size:
            raise ValueError("size")
    if len(data) != size or sha256(data).hexdigest() != digest:
        raise ValueError("integrity")
    return bytes(data)


def source(db: Session, project: Project, revision_id: UUID, approval_id: UUID):
    review, approval = current(db, project)
    if (
        project.archived_at
        or project.head_revision_id != revision_id
        or db.get(User, project.owner_id).disabled_at
    ):
        raise HTTPException(409, "stale_revision")
    if not approval or approval.id != approval_id or not review.completed_at:
        raise HTTPException(409, "approval_required")
    revision = db.get(Revision, revision_id)
    if not revision or revision.project_id != project.id or not revision.draft:
        raise HTTPException(409, "stale_revision")
    return revision.draft, approval


def verified(db: Session, project: Project, out: Output) -> Asset:
    if not out or out.project_id != project.id or out.owner_id != project.owner_id:
        raise HTTPException(404, "not_found")
    draft, approval = source(db, project, out.revision_id, out.approval_id)
    asset = db.get(Asset, out.asset_id)
    job = db.get(Job, out.job_id)
    if (
        out.review_id != approval.review_id
        or draft["language"] != out.language
        or not asset
        or asset.project_id != project.id
        or asset.kind != "derived"
        or asset.state != "ready"
        or asset.mime != MIME.get(out.format)
        or asset.sha256 != out.sha256
        or asset.size_bytes != out.size_bytes
        or asset.object_key != f"outputs/{project.id}/{out.job_id}/{asset.id}"
        or not job
        or job.status != "succeeded"
        or job.project_id != project.id
        or not job.input
        or job.input.get("owner") != str(project.owner_id)
        or job.operation != ("narrate" if out.format == "narration" else "render")
        or (job.input.get("request", job.input)).get("approval_id") != str(out.approval_id)
        or (job.input.get("request", job.input)).get("revision_id") != str(out.revision_id)
        or (job.operation == "render" and job.input["request"].get("format") != out.format)
        or not job.result
        or job.result.get("asset_ids", [])[out.position - 1 : out.position] != [str(asset.id)]
        or (
            out.format == "carousel"
            and job.result["asset_ids"] != out.manifest.get("ordered_assets")
        )
        or job.result.get("revision_id") != str(out.revision_id)
        or (job.operation == "render" and job.input.get("synthetic") != out.manifest.get("fixture"))
        or not out.manifest.get("verified")
        or out.manifest.get("fixture")
        and not director.dependencies().fixture
    ):
        raise HTTPException(409, "invalid_manifest")
    return asset


def consent(db: Session, out: Output) -> ExportConsent | None:
    return db.scalar(
        select(ExportConsent).where(
            ExportConsent.output_id == out.id,
            ExportConsent.project_id == out.project_id,
            ExportConsent.revoked_at.is_(None),
        )
    )


class DatabaseAuthority:
    def verified_consent(
        self, db: Session, *, project_id: UUID, output_id: UUID
    ) -> ExportGrant | None:
        out = db.get(Output, output_id)
        if not out or out.project_id != project_id:
            return None
        verified(db, db.get(Project, project_id), out)
        row = consent(db, out)
        if not row:
            return None
        grant = ExportGrant.model_validate(row.grant_data)
        return grant if grant == grant_for(out, row.created_at) else None


def grant_for(out: Output, stamp) -> ExportGrant:
    return ExportGrant(
        project_id=out.project_id,
        owner_id=out.owner_id,
        revision_id=out.revision_id,
        review_id=out.review_id,
        approval_id=out.approval_id,
        output_id=out.id,
        asset_hashes={out.asset_id: out.sha256},
        authorized_at=stamp,
    )


def narrations(db: Session, project: Project, draft: dict, approval_id: UUID) -> list[Narration]:
    language = draft["language"]
    text = draft["body"]["text"]
    result = []
    key = language.split("-")[0]
    if director.dependencies().fixture and key in SAMPLES:
        n, _ = sample(key, language)
        if text == " ".join(c.text for c in n.captions):
            result.append(n)
    for row in db.scalars(
        select(Output).where(
            Output.project_id == project.id,
            Output.approval_id == approval_id,
            Output.format == "narration",
        )
    ):
        if row.manifest.get("fixture") and not director.dependencies().fixture:
            continue
        verified(db, project, row)
        n = Narration(
            asset_id=row.asset_id,
            synthetic=row.manifest["fixture"],
            fixture=None,
            language=row.language,
            duration_ms=row.manifest["duration_ms"],
            captions=row.manifest["captions"],
        )
        validate_cues(n.captions, text, language, n.duration_ms)
        result.append(n)
    return result


def resolve(db: Session, project: Project, data: Render):
    draft, approval = source(db, project, data.revision_id, data.approval_id)
    if data.format == "performance" and (
        project.mode != "perform"
        or draft["format"] != "performance"
        or not db.scalar(
            select(Job.id).where(
                Job.project_id == project.id,
                Job.operation == "performance",
                Job.status == "succeeded",
                Job.result["revision_id"].astext == str(approval.revision_id),
            )
        )
    ):
        raise HTTPException(409, "review_required")
    if data.format == "carousel" and draft["format"] != "carousel":
        raise HTTPException(409, "invalid_format")
    if data.format in ("text", "carousel", "performance"):
        return draft, approval, None
    for n in narrations(db, project, draft, approval.id):
        if n.fixture == data.fixture and n.asset_id == data.narration_asset_id:
            return draft, approval, n
    raise HTTPException(404, "not_found")


def approved_assets(db: Session, project: Project) -> list[UUID]:
    """Metadata only. Byte integrity is checked again before download."""
    _, approval = current(db, project)
    if not approval:
        return []
    result = []
    for out in db.scalars(
        select(Output).where(
            Output.approval_id == approval.id,
            Output.project_id == project.id,
            Output.format.in_(("text", "carousel", "performance", "faceless")),
        )
    ):
        if out.manifest.get("fixture") and not director.dependencies().fixture:
            continue
        if DatabaseAuthority().verified_consent(db, project_id=project.id, output_id=out.id):
            result.append(out.asset_id)
    return result
