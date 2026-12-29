"""Discover localisation and narration workers bound to Core's safe task ports."""

import re
from datetime import UTC, datetime, timedelta
from threading import Thread
from time import monotonic, sleep
from uuid import UUID, uuid4

from app.db.session import Session
from app.models.platform import Job
from app.providers.sarvam.client import ProviderError, SarvamClient
from app.providers.sarvam.translate import SarvamTranslator
from app.providers.sarvam.tts import SarvamNarrator
from app.schemas.director import Cue
from app.schemas.discover import LocaliseRequest, NarrationRequest
from app.services.dispatch import approved_input, narration_session, save_translation
from app.services.multilingual import MultilingualError, MultilingualService
from app.services.staging import StagingDenied
from app.tasks.leases import LostLease, claim, locked
from app.tasks.registration import ROUTES, TaskRegistry, feature_tasks
from celery import Celery
from fastapi import HTTPException

MAX_ATTEMPTS = 3
TIMEOUT_SECONDS = 75


def _heartbeat(key: UUID, token: UUID) -> None:
    while True:
        sleep(12)
        try:
            with Session.begin() as db:
                _, row = locked(db, key, token)
                row.lease_until_at = datetime.now(UTC) + timedelta(seconds=45)
        except LostLease:
            return


def _start(key: UUID, operation: str) -> tuple[UUID, dict] | None:
    token = uuid4()
    with Session.begin() as db:
        row = claim(db, key, token, operations=(operation,), max_attempts=MAX_ATTEMPTS)
        if row is None:
            return None
        payload = dict(row.input or {})
    Thread(target=_heartbeat, args=(key, token), daemon=True).start()
    return token, payload


def _request(model, payload: dict):
    return model.model_validate({name: payload.get(name) for name in model.model_fields})


def _approved(key: UUID, token: UUID):
    with Session.begin() as db:
        return approved_input(db, key, token)


def _fail(key: UUID, token: UUID, code: str, retry: bool) -> bool:
    try:
        with Session.begin() as db:
            _, row = locked(db, key, token)
            retry = retry and row.attempts < MAX_ATTEMPTS
            row.status = "queued" if retry else "failed"
            row.error_code = None if retry else code
            row.lease_token = row.lease_until_at = None
            if retry:
                row.progress = 0
        return retry
    except LostLease:
        return False


class _ChunkingTranslator:
    """Bound approved long text to the provider limit and retain boundary whitespace."""

    def __init__(self, translator: SarvamTranslator) -> None:
        self.translator = translator

    def localise(self, segments: list[str], source: str, target: str) -> list[str]:
        result: list[str] = []
        for segment in segments:
            words = list(re.finditer(r"\S+", segment))
            chunks: list[str] = []
            boundaries: list[str] = []
            current_start = current_end = 0
            for match in words:
                word = match.group()
                if len(word) > self.translator.max_chars:
                    raise MultilingualError(
                        "invalid_request", "A text word exceeds the translation limit."
                    )
                candidate = segment[current_start : match.end()]
                if current_start == current_end:
                    candidate = word
                if current_start != current_end and len(candidate) > self.translator.max_chars:
                    chunks.append(segment[current_start:current_end])
                    boundaries.append(segment[current_end : match.start()])
                    current_start = match.start()
                current_end = match.end()
            if current_end > current_start:
                chunks.append(segment[current_start:current_end])
            if not chunks:
                result.append(segment)
                continue
            translated = self.translator.localise(chunks, source, target)
            if len(translated) != len(chunks):
                raise ProviderError("invalid_provider_response")
            combined = translated[0]
            for index in range(1, len(translated)):
                combined += boundaries[index - 1] + translated[index]
            result.append(combined)
        return result


def localise_job(key: UUID) -> bool:
    started = _start(key, "localise")
    if started is None:
        return False
    token, payload = started
    deadline = monotonic() + TIMEOUT_SECONDS
    try:
        request = _request(LocaliseRequest, payload)
        revision = _approved(key, token)
        if revision.revision_id != request.revision_id:
            raise MultilingualError(
                "stale_revision", "Revision changed; refresh before proceeding."
            )
        with Session.begin() as db:
            _, row = locked(db, key, token)
            row.progress = 20

        client = SarvamClient()
        try:
            translator = _ChunkingTranslator(SarvamTranslator(client))
            service = MultilingualService(translator)
            draft = service.localise_revision(
                revision,
                actor_id=revision.owner_id,
                target_language=request.target_language,
            )
            if monotonic() >= deadline:
                raise MultilingualError("provider_timeout", "Translation timed out.")
        finally:
            client.close()

        with Session.begin() as db:
            save_translation(db, key, token, draft)
        return False
    except LostLease:
        return False
    except HTTPException as exc:
        code = (
            exc.detail
            if isinstance(exc.detail, str) and exc.detail in {"stale_revision", "approval_required"}
            else "workflow_failed"
        )
        return _fail(key, token, code, False)
    except ProviderError as exc:
        return _fail(key, token, exc.code, exc.retryable)
    except MultilingualError as exc:
        return _fail(key, token, exc.code, False)
    except Exception:
        return _fail(key, token, "workflow_failed", False)


def _narration_cues(text: str, language: str, duration_ms: int) -> list[Cue]:
    """Build script-aligned timing hints; Studio must review them before rendering."""
    words = text.split()
    if not words or any(
        len(word) > 21 or any(ord(char) < 32 or char in "{}\\" for char in word) for word in words
    ):
        raise MultilingualError("invalid_request", "Approved text cannot be captioned safely.")
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = word if not current else f"{current} {word}"
        if len(candidate) > 72:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    if not 500 <= duration_ms or duration_ms < len(lines) * 400:
        raise MultilingualError("invalid_provider_response", "Narration timing is unavailable.")

    weights = [len(line) for line in lines]
    remaining = duration_ms - len(lines) * 400
    total = sum(weights)
    start = 0
    cues: list[Cue] = []
    for index, (line, weight) in enumerate(zip(lines, weights)):
        end = (
            duration_ms if index == len(lines) - 1 else start + 400 + (remaining * weight // total)
        )
        cues.append(Cue(start_ms=start, end_ms=end, text=line, language=language))
        start = end
    return cues


def narrate_job(key: UUID) -> bool:
    started = _start(key, "narrate")
    if started is None:
        return False
    token, payload = started
    deadline = monotonic() + TIMEOUT_SECONDS
    try:
        request = _request(NarrationRequest, payload)
        revision = _approved(key, token)
        if revision.revision_id != request.revision_id:
            raise MultilingualError(
                "stale_revision", "Revision changed; refresh before proceeding."
            )
        with Session.begin() as db:
            _, row = locked(db, key, token)
            row.progress = 20

        client = SarvamClient()
        try:
            service = MultilingualService(SarvamTranslator(client), SarvamNarrator(client))
            with narration_session(key, token) as (writer, promote):
                outcome = service.narrate_revision(
                    revision,
                    actor_id=revision.owner_id,
                    voice=request.voice,
                    writer=writer,
                    expected_revision_id=request.revision_id,
                )
                duration_ms = outcome.artifact.duration_ms
                if duration_ms is None:
                    raise MultilingualError(
                        "invalid_provider_response", "Narration duration is missing."
                    )
                captions = _narration_cues(
                    " ".join(segment.text.strip() for segment in revision.segments),
                    revision.language,
                    duration_ms,
                )
                if monotonic() >= deadline:
                    raise MultilingualError("provider_timeout", "Narration timed out.")
                promote(outcome.artifact, language=revision.language, captions=captions)
        finally:
            client.close()

        # Core's promotion writes the private output and completes the job. Add a
        # visible warning because caption timings are estimates pending Studio review.
        with Session.begin() as db:
            row = db.get(Job, key, with_for_update=True)
            if row is not None and row.status == "succeeded" and row.result is not None:
                row.result = {
                    **row.result,
                    "warnings": [*row.result.get("warnings", []), "caption_timing_needs_review"],
                }
        return False
    except LostLease:
        return False
    except StagingDenied:
        return _fail(key, token, "stale_revision", False)
    except HTTPException as exc:
        code = (
            exc.detail
            if isinstance(exc.detail, str) and exc.detail in {"stale_revision", "approval_required"}
            else "workflow_failed"
        )
        return _fail(key, token, code, False)
    except ProviderError as exc:
        return _fail(key, token, exc.code, exc.retryable)
    except MultilingualError as exc:
        return _fail(key, token, exc.code, False)
    except Exception:
        return _fail(key, token, "workflow_failed", False)


def register_multilingual_tasks(celery_app: Celery, registry: TaskRegistry | None = None) -> None:
    bindings = registry or feature_tasks

    def localise_task(job_id: str) -> None:
        _run_and_retry(celery_app, "localise", job_id)

    def narrate_task(job_id: str) -> None:
        _run_and_retry(celery_app, "narrate", job_id)

    localise = celery_app.task(
        name="discover.localise", soft_time_limit=TIMEOUT_SECONDS, time_limit=TIMEOUT_SECONDS + 5
    )(localise_task)
    narrate = celery_app.task(
        name="discover.narrate", soft_time_limit=TIMEOUT_SECONDS, time_limit=TIMEOUT_SECONDS + 5
    )(narrate_task)
    bindings.register("localise", task=localise, request=LocaliseRequest)
    bindings.register("narrate", task=narrate, request=NarrationRequest)


def _run_and_retry(celery_app: Celery, operation: str, job_id: str) -> None:
    try:
        key = UUID(job_id)
    except ValueError, TypeError:
        return
    retry = localise_job(key) if operation == "localise" else narrate_job(key)
    if retry:
        with Session() as db:
            row = db.get(Job, key)
            if row is not None and row.status == "queued":
                task_name, queue = ROUTES[operation]
                celery_app.tasks[task_name].apply_async(
                    args=[job_id], queue=queue, countdown=2**row.attempts
                )
