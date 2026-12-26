from hashlib import sha256
from uuid import UUID

from app.models.platform import Job, Project
from app.schemas.exports import Render
from app.services.outputs import resolve
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session


def enqueue_render(
    db: Session, project: Project, data: Render, key: str, proposal: UUID | None = None
) -> tuple[Job, bool]:
    _, _, voice = resolve(db, project, data)
    digest = sha256(data.model_dump_json().encode()).hexdigest()
    jobs = select(Job).where(Job.project_id == project.id)
    prior = db.scalar(jobs.where(Job.idempotency_key == key))
    if prior:
        if (
            prior.operation != "render"
            or prior.request_hash != digest
            or prior.proposal_id != proposal
        ):
            raise HTTPException(409, "key_conflict")
        return prior, False
    same = db.scalar(
        jobs.where(
            Job.operation == "render",
            Job.request_hash == digest,
            Job.status.in_(("queued", "running", "succeeded")),
        )
    )
    if same:
        return same, False
    row = Job(
        project_id=project.id,
        operation="render",
        request_hash=digest,
        idempotency_key=key,
        progress=0,
        proposal_id=proposal,
        input={
            "owner": str(project.owner_id),
            "synthetic": bool(voice and (voice.fixture or voice.synthetic)),
            "request": data.model_dump(mode="json"),
        },
    )
    db.add(row)
    db.commit()
    return row, True
