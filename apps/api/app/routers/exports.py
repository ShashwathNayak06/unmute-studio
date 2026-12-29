from datetime import UTC, datetime
from uuid import UUID

from app.core.auth import DB, Owner
from app.media.faceless import sample
from app.models.platform import Asset, ExportConsent, Job, Output
from app.repositories.access import owned
from app.repositories.privacy import current
from app.schemas.exports import Consent, OutputView, Workspace
from app.services.approvals import export_allowed
from app.services.outputs import (
    DatabaseAuthority,
    checked_bytes,
    consent,
    grant_for,
    narrations,
    source,
    verified,
)
from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import select

router = APIRouter(tags=["Outputs"])
SAFE = {"Content-Security-Policy": "sandbox", "X-Content-Type-Options": "nosniff"}


def read_verified(asset: Asset, out: Output, preview=False) -> bytes:
    try:
        if preview:
            return checked_bytes(
                asset.object_key + ".preview",
                out.manifest["preview_sha256"],
                out.manifest["preview_size"],
            )
        return checked_bytes(asset.object_key, out.sha256, out.size_bytes)
    except Exception:
        raise HTTPException(409, "integrity_failed") from None


@router.get("/projects/{p}/outputs")
def workspace(p: UUID, user: Owner, db: DB) -> Workspace:
    project = owned(db, user.id, p, lock=True)
    _, approval = current(db, project)
    result = Workspace(
        revision_id=project.head_revision_id,
        approval_id=approval.id if approval else None,
        outputs=[],
        narrations=[],
    )
    if not approval:
        return result
    draft, _ = source(db, project, approval.revision_id, approval.id)
    result.narrations = narrations(db, project, draft, approval.id)
    for out in db.scalars(
        select(Output)
        .where(
            Output.project_id == p,
            Output.approval_id == approval.id,
            Output.format.in_(("text", "carousel", "performance", "faceless")),
        )
        .order_by(Output.created_at.desc(), Output.job_id, Output.position)
    ):
        if out.manifest["fixture"]:
            from app.services.director import dependencies

            if not dependencies().fixture:
                continue
        verified(db, project, out)
        record = consent(db, out)
        result.outputs.append(
            OutputView(
                id=out.id,
                slide_index=out.position if out.format == "carousel" else None,
                job_id=out.job_id,
                asset_id=out.asset_id,
                revision_id=out.revision_id,
                format=out.format,
                language=out.language,
                sha256=out.sha256,
                size_bytes=out.size_bytes,
                created_at=out.created_at,
                consent_id=record.id if record else None,
                **{k: out.manifest[k] for k in ("fixture", "duration_ms", "ratio", "template_id")},
            )
        )
    return result


@router.get("/projects/{p}/outputs/audio/{ref}")
def listen(p: UUID, ref: str, user: Owner, db: DB):
    project = owned(db, user.id, p, lock=True)
    for n in workspace(p, user, db).narrations:
        if n.fixture and n.fixture == ref:
            return Response(sample(n.fixture, n.language)[1], media_type="audio/wav", headers=SAFE)
        if n.asset_id and str(n.asset_id) == ref:
            out = db.scalar(select(Output).where(Output.asset_id == n.asset_id))
            return Response(
                read_verified(verified(db, project, out), out, True),
                media_type="audio/wav",
                headers=SAFE,
            )
    raise HTTPException(404, "not_found")


@router.post("/revisions/{r}/approve-export", status_code=204)
def authorize(r: UUID, data: Consent, user: Owner, db: DB):
    out = db.scalar(
        select(Output).where(
            Output.id == data.output_id, Output.owner_id == user.id, Output.revision_id == r
        )
    )
    if not out or out.format not in ("text", "carousel", "performance", "faceless"):
        raise HTTPException(404, "not_found")
    project = owned(db, user.id, out.project_id, lock=True)
    if data.asset_ids != [out.asset_id] or data.sha256 != out.sha256:
        raise HTTPException(409, "invalid_manifest")
    record = consent(db, out)
    now = datetime.now(UTC)
    if data.confirm:
        if data.consent_id or record:
            raise HTTPException(409, "already_approved")
        read_verified(verified(db, project, out), out)
        db.add(
            ExportConsent(
                project_id=out.project_id,
                output_id=out.id,
                created_at=now,
                grant_data=grant_for(out, now).model_dump(mode="json"),
            )
        )
    else:
        if not record or record.id != data.consent_id:
            raise HTTPException(409, "stale_approval")
        record.revoked_at = now
    db.commit()


def derived_preview(db, user, asset):
    project = owned(db, user.id, asset.project_id, lock=True)
    out = db.scalar(select(Output).where(Output.asset_id == asset.id))
    verified(db, project, out)
    if out.format not in ("faceless", "performance"):
        raise HTTPException(404, "not_found")
    return Response(read_verified(asset, out, True), media_type="video/mp4", headers=SAFE)


@router.get("/assets/{a}/download")
def download(a: UUID, revision_id: UUID, user: Owner, db: DB):
    asset = owned(db, user.id, a, Asset)
    project = owned(db, user.id, asset.project_id, lock=True)
    out = db.scalar(select(Output).where(Output.asset_id == a, Output.project_id == project.id))
    if not out or out.format not in ("text", "carousel", "performance", "faceless"):
        raise HTTPException(404, "not_found")
    if out.revision_id != revision_id:
        raise HTTPException(409, "stale_revision")
    verified(db, project, out)
    record = consent(db, out)
    if not record or not export_allowed(
        db, owner_id=user.id, grant=grant_for(out, record.created_at), authority=DatabaseAuthority()
    ):
        raise HTTPException(403, "export_required")
    data = read_verified(asset, out)
    ext = {"text": "txt", "carousel": "png"}.get(out.format, "mp4")
    headers = {
        **SAFE,
        "Content-Disposition": f'attachment; filename="unmute-{revision_id}-{a}.{ext}"',
        "Content-Length": str(len(data)),
        "Content-Language": out.language,
    }
    db.commit()
    return StreamingResponse(
        (data[i : i + 65536] for i in range(0, len(data), 65536)),
        media_type=asset.mime,
        headers=headers,
    )


@router.post("/jobs/{j}/retry", status_code=202)
def retry(j: UUID, user: Owner, db: DB):
    from app.repositories.renders import enqueue_render
    from app.routers.platform import view
    from app.schemas.exports import Render
    from app.tasks.worker import dispatch_render

    job = owned(db, user.id, j, Job)
    project = owned(db, user.id, job.project_id, lock=True)
    if job.operation != "render" or job.status not in ("failed", "cancelled"):
        raise HTTPException(409, "not_retryable")
    row, new = enqueue_render(
        db, project, Render.model_validate(job.input["request"]), "retry-" + str(j)
    )
    if new:
        dispatch_render(row)
    return view(row)
