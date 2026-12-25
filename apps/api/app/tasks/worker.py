from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from app.core.config import settings
from app.db.session import Session
from app.models.platform import Job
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
    beat_schedule={"recover": {"task": "platform.recover", "schedule": 30.0}},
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
