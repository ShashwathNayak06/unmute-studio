from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from app.core.config import settings
from app.db.session import Session
from app.models.platform import Job
from app.services import director
from app.tasks.director import OPERATIONS, run
from app.tasks.registration import feature_tasks
from app.tasks.render import reconcile, render_job
from celery import Celery
from sqlalchemy import or_, select, update

celery_app = Celery("unmute", broker=str(settings.redis_url))
celery_app.conf.update(
    task_default_queue="interactive",
    task_routes={"media.*": {"queue": "media"}},
    task_ignore_result=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    accept_content=["json"],
    broker_connection_timeout=3,
    task_publish_retry=False,
    beat_schedule={
        "reconcile": {"task": "media.reconcile", "schedule": 1800.0},
        "recover": {"task": "platform.recover", "schedule": 30.0},
    },
)


def claimable():
    return or_(
        Job.status == "queued", (Job.status == "running") & (Job.lease_until_at < datetime.now(UTC))
    )


def run_ping() -> None:
    # Exercising the broker, lease and database round trip is the entire task.
    return None


@celery_app.task(name="platform.ping")
def ping(job_id: str):
    key = UUID(job_id)
    lease = uuid4()
    with Session.begin() as db:
        claimed = db.scalar(
            update(Job)
            .where(Job.id == key, Job.operation == "ping", claimable())
            .values(
                status="running",
                attempts=Job.attempts + 1,
                lease_token=lease,
                lease_until_at=datetime.now(UTC) + timedelta(seconds=60),
            )
            .returning(Job.id)
        )
    if not claimed:
        return
    try:
        run_ping()
        error = None
    except Exception:
        error = "job_failed"
    with Session.begin() as db:
        db.execute(
            update(Job)
            .where(Job.id == key, Job.status == "running", Job.lease_token == lease)
            .values(
                status="failed" if error else "succeeded",
                lease_token=None,
                lease_until_at=None,
                error_code=error,
            )
        )


@celery_app.task(name="platform.recover")
def recover():
    with Session() as db:
        for key in db.scalars(
            select(Job.id).where(Job.operation == "ping", claimable()).limit(100)
        ):
            ping.delay(str(key))
        for row in db.scalars(
            select(Job).where(Job.operation.in_(OPERATIONS), claimable()).limit(100)
        ):
            dispatch_director(row)
        for row in db.scalars(
            select(Job)
            .where(Job.operation == "render", claimable())
            .order_by(Job.created_at)
            .limit(100)
        ):
            dispatch_render(row)
        from app.tasks.creation import OPS

        for row in db.scalars(select(Job).where(Job.operation.in_(OPS), claimable()).limit(100)):
            dispatch_creation(row)
        enabled = feature_tasks.enabled()
        if enabled:
            for row in db.scalars(
                select(Job).where(Job.operation.in_(enabled), claimable()).limit(100)
            ):
                feature_tasks.publish(row)


@celery_app.task(name="platform.director", soft_time_limit=27, time_limit=32)
def director_job(job_id: str):
    if run(UUID(job_id), director.dependencies()):
        with Session() as db:
            row = db.get(Job, UUID(job_id))
            if row.status == "queued":
                dispatch_director(row, delay=2**row.attempts)


def dispatch_director(row: Job, delay: int = 0) -> None:
    queue = "director_fixture" if row.input["fixture"] else "interactive"
    director_job.apply_async(args=[str(row.id)], queue=queue, countdown=delay)


@celery_app.task(name="media.reconcile")
def sweep():
    reconcile()


@celery_app.task(name="media.render", soft_time_limit=165, time_limit=175)
def render_task(job_id: str):
    key = UUID(job_id)
    if render_job(key):
        with Session() as db:
            row = db.get(Job, key)
            if row.status == "queued":
                dispatch_render(row, 2**row.attempts)


def dispatch_render(row: Job, delay: int = 0):
    queue = "director_fixture" if row.input.get("synthetic") else "media"
    render_task.apply_async(args=[str(row.id)], queue=queue, countdown=delay)


def install_discover():
    from importlib.util import find_spec

    if find_spec("app.tasks.discover") is not None:
        from app.tasks.discover import register_discover_tasks

        register_discover_tasks(celery_app, feature_tasks)


install_discover()


@celery_app.task(name="platform.creation", soft_time_limit=275, time_limit=290)
def creation(job_id: str):
    from app.tasks.creation import run_creation

    run_creation(UUID(job_id))


def dispatch_creation(row):
    creation.apply_async(
        args=[str(row.id)],
        queue="media" if row.operation in ("performance", "inspect") else "interactive",
    )
