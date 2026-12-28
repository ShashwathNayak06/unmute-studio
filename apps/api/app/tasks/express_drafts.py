"""Core binds express.draft on the interactive queue. Queue payload is just job_id."""

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from app.providers.sarvam.client import LanguageModel, ProviderError
from app.schemas.express_drafts import DraftInput, Flag, PostDraft
from app.services.personality import Personality
from app.workflows.express import compose_post


@dataclass(frozen=True)
class DraftWork:
    owner_id: UUID
    project_id: UUID
    request: DraftInput
    head_id: UUID | None
    previous_text: str | None


class DraftJobs(Protocol):
    def claim(self, job_id: UUID) -> DraftWork | None:
        """Resolve the owner's active Express project and current head under a unique lease."""
        ...

    def active(self, job_id: UUID) -> bool: ...

    def complete(
        self,
        job_id: UUID,
        work: DraftWork,
        post: PostDraft,
        flags: list[Flag],
        profile_version: UUID | None,
    ) -> None:
        """Atomically check lease, owner, base and consent version, append and publish result."""
        ...


def generate_post(
    job_id: UUID, *, jobs: DraftJobs, personality: Personality, llm: LanguageModel
) -> None:
    work = jobs.claim(job_id)
    if not work or not jobs.active(job_id):
        return
    if work.head_id != work.request.turn.base_revision_id or (work.head_id is None) != (
        work.previous_text is None
    ):
        raise ProviderError("stale_revision")
    preferences, version = personality.generation_snapshot(work.owner_id)
    post, flags = compose_post(work.request, work.previous_text, preferences, llm)
    if not jobs.active(job_id):
        return
    if version is not None and personality.generation_snapshot(work.owner_id)[1] != version:
        raise ProviderError("consent_conflict")
    jobs.complete(job_id, work, post, flags, version)
