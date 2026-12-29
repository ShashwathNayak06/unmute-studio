"""Express worker handler for Core registration. Only job_id crosses the queue."""

from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import BinaryIO, Protocol
from uuid import UUID

from app.providers.sarvam.client import ProviderError, SpeechToText
from app.schemas.express_transcripts import TranscriptInput


@dataclass(frozen=True)
class InspectedSpeech:
    project_id: UUID
    request: TranscriptInput
    duration_ms: int
    mime: str
    stream: BinaryIO


class TranscriptJobs(Protocol):
    def open_speech(self, job_id: UUID) -> AbstractContextManager[InspectedSpeech]:
        """Claim once and resolve an inspected original with current owner and project checks."""
        ...

    def active(self, job_id: UUID) -> bool: ...

    def complete(self, job_id: UUID, project_id: UUID, text: str) -> None:
        """Atomically recheck the lease, save a user message and publish result.message_ids."""
        ...


def transcribe(job_id: UUID, *, jobs: TranscriptJobs, stt: SpeechToText) -> None:
    with jobs.open_speech(job_id) as source:
        if not 0 < source.duration_ms <= 30_000:
            raise ProviderError("unsupported_media")
        if not jobs.active(job_id):
            return
        reply = stt.transcribe(source.stream, source.mime, source.request.language)
        text = reply.get("transcript")
        if not isinstance(text, str) or not text.strip():
            raise ProviderError("empty_speech")
        if jobs.active(job_id):
            jobs.complete(job_id, source.project_id, text.strip())
