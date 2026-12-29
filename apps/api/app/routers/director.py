from typing import Annotated
from uuid import UUID

from app.core.auth import DB, Owner
from app.repositories.access import owned
from app.repositories.director import history, submit
from app.routers.platform import view
from app.schemas.director import Confirmation, Messages, MessageView, Turn
from app.schemas.exports import Render
from app.schemas.platform import JobView
from app.services.director import Registry, dependencies
from app.tasks.worker import dispatch_director, dispatch_render
from fastapi import APIRouter, Depends, Header, Query

router = APIRouter(prefix="/projects/{p}/messages", tags=["Director"])
Key = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128)]
Tools = Annotated[Registry, Depends(dependencies)]


@router.post("", status_code=202)
def send(p: UUID, data: Turn, user: Owner, db: DB, key: Key, tools: Tools) -> JobView:
    row, new = submit(db, user.id, p, key, tools, turn=data)
    if new:
        (dispatch_render if row.operation == "render" else dispatch_director)(row)
    return view(row)


class Execute(Confirmation):
    render: Render | None = None


@router.post("/{m}/execute", status_code=202)
def confirm(
    p: UUID, m: UUID, confirmation: Execute, user: Owner, db: DB, key: Key, tools: Tools
) -> JobView:
    row, new = submit(db, user.id, p, key, tools, proposal=m, render=confirmation.render)
    if new:
        (dispatch_render if row.operation == "render" else dispatch_director)(row)
    return view(row)


@router.get("")
def messages(
    p: UUID,
    user: Owner,
    db: DB,
    tools: Tools,
    cursor: UUID | None = None,
    limit: int = Query(30, ge=1, le=100),
) -> Messages:
    owned(db, user.id, p)
    rows = history(db, p, cursor, limit)
    return Messages(
        items=[
            MessageView(
                id=m.id,
                channel=m.channel,
                language=m.language,
                role=m.role,
                text=m.text,
                created_at=m.created_at,
                job=view(job),
                fixture=job.input["fixture"],
                base_revision_id=job.input["turn"]["base_revision_id"],
                plan=m.plan,
                draft=m.draft,
                execution_id=execution,
            )
            for m, job, execution in rows[:limit]
        ],
        next_cursor=rows[limit - 1][0].id if len(rows) > limit else None,
        fixture=tools.fixture,
        available=bool(tools.planner),
    )
