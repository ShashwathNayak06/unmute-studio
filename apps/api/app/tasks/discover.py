"""Discover interview Celery handler and Core registry binding.

Core imports :func:`register_discover_tasks` from its worker startup after creating
the shared Celery app. The task itself receives only a job ID and reloads all
private state under the Core lease checks.
"""

from datetime import UTC, datetime, timedelta
from hashlib import sha256
from io import BytesIO
from threading import Thread
from time import monotonic, sleep
from uuid import UUID, uuid4

from botocore.exceptions import BotoCoreError, ClientError
from celery import Celery
from sqlalchemy import select

from app.core.config import settings
from app.db.session import Session
from app.models.platform import Asset, Job, Message, Project
from app.providers.sarvam.client import ProviderError, SarvamClient
from app.providers.sarvam.llm import SarvamLLM
from app.providers.sarvam.stt import SaarasSTT
from app.schemas.discover import DiscoverTurnRequest
from app.schemas.platform import StorySuggestion
from app.services.storage import store
from app.tasks.leases import LostLease, claim, locked
from app.tasks.registration import TaskRegistry, feature_tasks
from app.workflows.discover import (
    DiscoverTurnInput,
    DiscoverWorkflow,
    DiscoverWorkflowError,
    InterviewMessage,
)

OPERATIONS = ("interview",)
MAX_ATTEMPTS = 3
TIMEOUT_SECONDS = 75


def _check_binding(project: Project, job: Job, payload: dict) -> None:
    if (
        job.operation != "interview"
        or job.input != payload
        or not payload
        or payload.get("owner") != str(project.owner_id)
        or project.archived_at is not None
        or project.mode != "discover"
        or payload.get("base_revision_id")
        != (str(project.head_revision_id) if project.head_revision_id else None)
    ):
        raise DiscoverWorkflowError("stale_turn", "Interview context changed.")


def _read_asset(asset: tuple[str, str, int, str, str, str]) -> bytes:
    object_key, mime, expected_size, expected_digest, kind, state = asset
    if (
        kind != "original"
        or state != "ready"
        or not mime.startswith("audio/")
        or not 0 < expected_size <= settings.max_upload_bytes
    ):
        raise DiscoverWorkflowError("unsupported_media", "Audio asset is unavailable.")
    chunks = bytearray()
    digest = sha256()
    for block in store.read(object_key):
        if not isinstance(block, bytes) or len(chunks) + len(block) > settings.max_upload_bytes:
            raise DiscoverWorkflowError("unsupported_media", "Audio asset is too large.")
        chunks.extend(block)
        digest.update(block)
    if len(chunks) != expected_size or digest.hexdigest() != expected_digest:
        raise DiscoverWorkflowError("unsupported_media", "Audio asset is incomplete.")
    return bytes(chunks)


def _heartbeat(key: UUID, token: UUID) -> None:
    while True:
        sleep(12)
        try:
            with Session.begin() as db:
                _, row = locked(db, key, token)
                row.lease_until_at = datetime.now(UTC) + timedelta(seconds=45)
        except LostLease:
            return


def interview_job(key: UUID) -> bool:
    """Run one private interview turn; return true only when retry should be queued."""
    token = uuid4()
    deadline = monotonic() + TIMEOUT_SECONDS
    with Session.begin() as db:
        row = claim(db, key, token, operations=OPERATIONS, max_attempts=MAX_ATTEMPTS)
        if row is None:
            return False
        payload = dict(row.input or {})
    Thread(target=_heartbeat, args=(key, token), daemon=True).start()

    error: str | None = None
    retry = False
    user_text = ""
    try:
        request_data = {field: payload.get(field) for field in DiscoverTurnRequest.model_fields}
        request = DiscoverTurnRequest.model_validate(request_data)

        def checkpoint(
            progress: int,
        ) -> tuple[
            tuple[InterviewMessage, ...],
            tuple[str, str, int, str, str, str] | None,
        ]:
            with Session.begin() as db:
                project, job = locked(db, key, token)
                if monotonic() >= deadline:
                    raise DiscoverWorkflowError("provider_timeout", "Interview timed out.")
                _check_binding(project, job, payload)
                job.progress = progress
                job.lease_until_at = datetime.now(UTC) + timedelta(seconds=45)
                history_rows = db.scalars(
                    select(Message)
                    .where(Message.project_id == project.id, Message.channel == "discover")
                    .order_by(Message.created_at.desc(), Message.id.desc())
                    .limit(20)
                ).all()
                history = tuple(
                    InterviewMessage(role=row.role, text=row.text, language=row.language)
                    for row in reversed(history_rows)
                )
                asset_ref = None
                if request.asset_id is not None:
                    asset = db.get(Asset, request.asset_id)
                    if asset is None or asset.project_id != project.id:
                        raise DiscoverWorkflowError("not_found", "Audio asset not found.")
                    asset_ref = (
                        asset.object_key,
                        asset.mime,
                        asset.size_bytes,
                        asset.sha256,
                        asset.kind,
                        asset.state,
                    )
                return history, asset_ref

        history, asset_ref = checkpoint(12)
        audio = _read_asset(asset_ref) if asset_ref is not None else None
        speech_mime = asset_ref[1] if asset_ref is not None else None
        user_text = request.text or ""
        client = SarvamClient()
        try:
            workflow = DiscoverWorkflow(SaarasSTT(client), SarvamLLM(client))
            result = workflow.run_turn(
                DiscoverTurnInput(
                    language=request.language,
                    text=request.text,
                    speech=BytesIO(audio) if audio is not None else None,
                    speech_mime=speech_mime,
                    history=history,
                    speak_reply=False,
                )
            )
            user_text = result.user_text
        finally:
            client.close()
        with Session.begin() as db:
            project, job = locked(db, key, token)
            if monotonic() >= deadline:
                raise DiscoverWorkflowError("provider_timeout", "Interview timed out.")
            _check_binding(project, job, payload)
            user_message = Message(
                project_id=project.id,
                job_id=job.id,
                channel="discover",
                language=request.language,
                role="user",
                text=user_text,
            )
            assistant_message = Message(
                project_id=project.id,
                job_id=job.id,
                channel="discover",
                language=request.language,
                role="assistant",
                text=result.assistant_question,
            )
            db.add_all([user_message, assistant_message])
            db.flush()
            job.result = {
                "message_ids": [str(user_message.id), str(assistant_message.id)],
                "idea_suggestions": [
                    StorySuggestion.model_validate(
                        dict(
                            id=uuid4(),
                            language=request.language,
                            title=item.title,
                            story=item.story,
                            grounded=item.grounded,
                            source_quotes=item.source_quotes,
                        )
                    ).model_dump(mode="json")
                    for item in result.idea_suggestions
                ],
                "flags": list(result.flags),
                "warnings": list(result.warnings),
            }
            job.status = "succeeded"
            job.progress = 100
            job.lease_token = job.lease_until_at = None
    except LostLease:
        return False
    except ProviderError as exc:
        error = exc.code
        retry = exc.retryable
    except BotoCoreError, ClientError, OSError:
        error = "storage_unavailable"
        retry = True
    except DiscoverWorkflowError as exc:
        error = exc.code
    except Exception:
        error = "workflow_failed"

    try:
        with Session.begin() as db:
            _, job = locked(db, key, token)
            retry = retry and job.attempts < MAX_ATTEMPTS
            job.status = "queued" if retry else "failed"
            job.error_code = None if retry else (error or "workflow_failed")
            job.lease_token = job.lease_until_at = None
            if retry:
                job.progress = 0
        return retry
    except LostLease:
        return False


def register_discover_tasks(celery_app: Celery, registry: TaskRegistry | None = None) -> None:
    """Register Discover interview and multilingual handlers with Core's allowlist."""

    def interview_task(job_id: str) -> None:
        _run_and_retry(celery_app, job_id)

    task = celery_app.task(
        name="discover.interview", soft_time_limit=TIMEOUT_SECONDS, time_limit=TIMEOUT_SECONDS + 5
    )(interview_task)
    bindings = registry or feature_tasks
    bindings.register("interview", task=task, request=DiscoverTurnRequest)
    from app.tasks.multilingual import register_multilingual_tasks

    register_multilingual_tasks(celery_app, bindings)


def _run_and_retry(celery_app: Celery, job_id: str) -> None:
    try:
        key = UUID(job_id)
    except ValueError, TypeError:
        return
    if interview_job(key):
        with Session() as db:
            row = db.get(Job, key)
            if row is not None and row.status == "queued":
                task = celery_app.tasks["discover.interview"]
                task.apply_async(args=[job_id], queue="interactive", countdown=2**row.attempts)
