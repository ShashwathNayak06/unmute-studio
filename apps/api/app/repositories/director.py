from hashlib import sha256
from uuid import UUID, uuid4

from app.models.platform import Asset, Job, Message, Project, Revision, User
from app.repositories.access import owned
from app.repositories.privacy import current
from app.repositories.profiles import Profiles
from app.repositories.renders import enqueue_render
from app.schemas.director import AssetRef, Plan, Turn, WorkflowRequest
from app.schemas.exports import Render
from app.schemas.privacy import Preferences
from app.services.approvals import authorized_tools
from app.services.director import Blocked, Registry, validate
from app.services.personality import Personality
from app.services.privacy import detect
from fastapi import HTTPException
from sqlalchemy import select, tuple_
from sqlalchemy.orm import Session


def request_for(db: Session, project: Project, job: Job) -> WorkflowRequest:
    turn = Turn.model_validate(job.input["turn"])
    if (
        project.archived_at
        or project.owner_id != UUID(job.input["owner"])
        or db.get(User, project.owner_id).disabled_at
    ):
        raise Blocked("access_denied")
    if project.head_revision_id != turn.base_revision_id:
        raise Blocked("stale_revision")
    if job.input.get("privacy_version", 0) != project.privacy_version:
        raise Blocked("stale_review")
    review, approval = current(db, project)
    prefs = Preferences.model_validate(project.privacy_settings or {})
    draft = None
    if turn.base_revision_id:
        revision = db.get(Revision, turn.base_revision_id)
        if not revision or revision.project_id != project.id:
            raise Blocked("stale_revision")
        draft = revision.draft
        if draft and prefs.enabled and not (review and review.completed_at):
            try:
                findings = detect(draft["body"]["text"], revision.id, prefs)
            except ValueError:
                raise Blocked("review_required") from None
            if findings or review or not prefs.categories:
                raise Blocked("review_required")
    if (
        any(
            step.get("op") in ("translate", "narrate", "render")
            for step in job.input.get("plan", {}).get("steps", [])
        )
        and not approval
    ):
        raise Blocked("approval_required")
    assets = []
    if turn.asset_id:
        asset = db.get(Asset, turn.asset_id)
        if not asset or asset.project_id != project.id:
            raise Blocked("invalid_asset")
        if (
            asset.kind != "original"
            or asset.state != "ready"
            or not asset.mime.startswith(("audio/", "video/"))
        ):
            raise Blocked("unready")
        assets.append(
            AssetRef(
                asset_id=asset.id,
                project_id=project.id,
                mime=asset.mime,
                size_bytes=asset.size_bytes,
                sha256=asset.sha256,
            )
        )
    preferences = {}
    if "profile_version" in job.input:
        db.get(User, project.owner_id, with_for_update=True)
        preferences, version = Personality(Profiles(db)).generation_snapshot(project.owner_id)
        if job.input["profile_version"] != (str(version) if version else None):
            raise Blocked("consent_conflict")
    return WorkflowRequest(
        preferences=preferences,
        job_id=job.id,
        project_id=project.id,
        intent="plan",
        language=turn.language,
        messages=[*job.input["context"], turn.text or ""],
        assets=assets,
        base_revision_id=turn.base_revision_id,
        draft=draft,
    )


def submit(
    db: Session,
    uid: UUID,
    p: UUID,
    key: str,
    handlers: Registry,
    turn: Turn | None = None,
    proposal: UUID | None = None,
    render: Render | None = None,
) -> tuple[Job, bool]:
    project = owned(db, uid, p, lock=True)
    operation = "director_plan" if turn else "director_execute"
    digest = sha256((turn.model_dump_json() if turn else str(proposal)).encode()).hexdigest()
    prior = db.scalar(select(Job).where(Job.project_id == p, Job.idempotency_key == key))
    if (
        prior
        and proposal
        and prior.operation == "render"
        and prior.proposal_id == proposal
        and render
    ):
        return enqueue_render(db, project, render, key, proposal)
    if prior:
        if prior.operation != operation or prior.request_hash != digest:
            raise HTTPException(409, "key_conflict")
        return prior, False
    if not handlers.planner:
        raise HTTPException(503, "planner_unavailable")
    if proposal:
        message = db.get(Message, proposal)
        if (
            not message
            or message.channel != "director"
            or message.project_id != p
            or not message.plan
            or message.role != "assistant"
        ):
            raise HTTPException(404, "not_found")
        source = db.get(Job, message.job_id)
        if source.status != "succeeded" or source.input["fixture"] != handlers.fixture:
            raise HTTPException(409, "invalid_plan")
        if db.scalar(select(Job.id).where(Job.proposal_id == proposal)):
            raise HTTPException(409, "already_confirmed")
        payload = source.input | {"plan": message.plan}
        if not handlers.fixture and any(s["op"] == "draft" for s in message.plan["steps"]):
            _, version = Personality(Profiles(db)).generation_snapshot(uid)
            payload["profile_version"] = str(version) if version else None
        text = "Confirmed the proposed plan."
    else:
        context = db.scalars(
            select(Message.text)
            .join(Job, Job.id == Message.job_id)
            .where(
                Message.project_id == p,
                Message.channel == "director",
                Job.input["fixture"].as_boolean() == handlers.fixture,
                Job.status == "succeeded",
                Job.input["privacy_version"].as_integer() == project.privacy_version,
            )
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(8)
        ).all()
        payload = {
            "turn": turn.model_dump(mode="json"),
            "owner": str(uid),
            "fixture": handlers.fixture,
            "privacy_version": project.privacy_version,
            "context": list(reversed(context)),
        }
        text = turn.text or "Voice input"
    job = Job(
        id=uuid4(),
        project_id=p,
        operation=operation,
        idempotency_key=key,
        request_hash=digest,
        proposal_id=proposal,
        input=payload,
        progress=0,
    )
    try:
        request = request_for(db, project, job)
        if request.language not in handlers.languages:
            raise Blocked("unsupported_language")
        if proposal:
            validate(
                Plan.model_validate(payload["plan"]), request, authorized_tools(handlers, uid, db)
            )
            steps = Plan.model_validate(payload["plan"]).steps
            if steps[0].op == "render":
                if not render or render.format != (
                    "text" if steps[0].format == "post" else "faceless"
                ):
                    raise Blocked("render_options_required")
                return enqueue_render(db, project, render, key, proposal)
            if render:
                raise Blocked("invalid_plan")
    except Blocked as exc:
        raise HTTPException(404 if exc.code == "invalid_asset" else 409, exc.code) from None
    db.add(job)
    db.flush()
    db.add(
        Message(
            project_id=p,
            job_id=job.id,
            channel="director",
            language=request.language,
            role="user",
            text=text,
        )
    )
    db.commit()
    return job, True


def history(db: Session, p: UUID, cursor: UUID | None, limit: int):
    execution = (
        select(Job.id).where(Job.proposal_id == Message.id).correlate(Message).scalar_subquery()
    )
    stmt = (
        select(Message, Job, execution)
        .join(Job, Job.id == Message.job_id)
        .where(Message.project_id == p, Message.channel == "director")
    )
    if cursor:
        before = db.get(Message, cursor)
        if not before or before.project_id != p or before.channel != "director":
            raise HTTPException(400, "invalid_cursor")
        stmt = stmt.where(
            tuple_(Message.created_at, Message.id) < tuple_(before.created_at, before.id)
        )
    return db.execute(
        stmt.order_by(Message.created_at.desc(), Message.id.desc()).limit(limit + 1)
    ).all()
