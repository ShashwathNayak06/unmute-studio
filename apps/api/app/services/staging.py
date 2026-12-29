"""Worker-only private scratch space. Core injects the writer, never a bucket client."""

import wave
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from typing import Protocol
from uuid import UUID, uuid4

from app.core.config import settings
from app.db.session import Session
from app.models.platform import Revision, User
from app.repositories.privacy import current
from app.services.storage import store
from app.tasks.leases import locked


@dataclass(frozen=True)
class StagedArtifact:
    staging_handle: str
    mime: str
    size_bytes: int
    sha256: str
    duration_ms: int | None = None


class ArtifactWriter(Protocol):
    def stage(
        self, *, project_id: UUID, data: bytes, mime: str, filename_hint: str
    ) -> StagedArtifact: ...


def wav_duration(data: bytes) -> int:
    try:
        with wave.open(BytesIO(data), "rb") as wav:
            rate, frames = wav.getframerate(), wav.getnframes()
            if not rate or not frames or frames > settings.max_media_duration_seconds * rate:
                raise ValueError("Invalid WAV length")
            size = frames * wav.getnchannels() * wav.getsampwidth()
            if size > len(data) or len(wav.readframes(frames)) != size:
                raise ValueError("Incomplete WAV")
            return round(1000 * frames / rate)
    except wave.Error, EOFError:
        raise ValueError("Invalid WAV") from None


class StagingDenied(Exception):
    pass


def _deny(job_id: UUID, revision_id: UUID) -> bool:
    return False


@contextmanager
def narration_writer(
    *,
    owner_id: UUID,
    project_id: UUID,
    job_id: UUID,
    lease_token: UUID,
    approved: Callable[[UUID, UUID], bool] = _deny,
) -> Iterator[ArtifactWriter]:
    """Only a trusted Core worker can supply an approval check bound to the job."""

    def authorize() -> None:
        with Session.begin() as db:
            project, job = locked(db, job_id, lease_token)
            revision_id = project.head_revision_id
            _, approval = current(db, project)
            if (
                project.id != project_id
                or project.owner_id != owner_id
                or project.archived_at
                or db.get(User, owner_id).disabled_at
                or job.operation != "narrate"
                or not job.input
                or job.input.get("owner") != str(owner_id)
                or not revision_id
                or job.input.get("revision_id") != str(revision_id)
                or not db.get(Revision, revision_id).draft
                or not approval
                or job.input.get("approval_id") != str(approval.id)
                or not approved(job_id, revision_id)
            ):
                raise StagingDenied

    authorize()
    closed = False
    bound_project = project_id
    cleanup = ExitStack()

    class Writer:
        def stage(
            self, *, project_id: UUID, data: bytes, mime: str, filename_hint: str
        ) -> StagedArtifact:
            if closed or project_id != bound_project:
                raise StagingDenied
            if not isinstance(data, bytes) or not 0 < len(data) <= settings.max_upload_bytes:
                raise ValueError("Invalid audio size")
            if mime != "audio/wav":
                raise ValueError("Unsupported narration MIME")
            # The untrusted filename never enters keys, metadata or logs.
            artifact = StagedArtifact(
                str(uuid4()), mime, len(data), sha256(data).hexdigest(), wav_duration(data)
            )
            key = f"staging/{project_id}/{job_id}/{artifact.staging_handle}"
            authorize()
            try:
                store.put(key, BytesIO(data))
                authorize()
            except Exception:
                store.discard(key)
                raise
            cleanup.callback(store.discard, key)
            return artifact

    try:
        yield Writer()
    finally:
        closed = True
        cleanup.close()
