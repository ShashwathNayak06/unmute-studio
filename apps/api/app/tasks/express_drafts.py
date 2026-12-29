"""Core binds express.draft on the interactive queue. Queue payload is just job_id."""

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from app.providers.sarvam.client import LanguageModel, ProviderError
from app.schemas.express_drafts import DraftInput, Flag, IdeaDraftInput, StructuredDraft
from app.services.express_ideas import reviewed_story
from app.services.ideas import IdeaService, IdeaServiceError
from app.services.personality import Personality
from app.workflows.express import compose_draft


@dataclass(frozen=True)
class DraftWork:
    owner_id: UUID
    project_id: UUID
    request: DraftInput | IdeaDraftInput
    head_id: UUID | None
    previous_text: str | None
    idea_version: int | None = None


class DraftJobs(Protocol):
    def claim(self, job_id: UUID) -> DraftWork | None:
        """Resolve the owner's active Express project and current head under a unique lease."""
        ...

    def active(self, job_id: UUID) -> bool: ...

    def complete(
        self,
        job_id: UUID,
        work: DraftWork,
        post: StructuredDraft,
        flags: list[Flag],
        profile_version: UUID | None,
    ) -> None:
        """Atomically check lease, owner, base, idea and consent versions before append."""
        ...


def _source(work: DraftWork, ideas: IdeaService | None) -> str:
    if isinstance(work.request, DraftInput):
        return work.request.turn.text
    if not ideas or work.idea_version is None:
        raise ProviderError("unavailable")
    try:
        return reviewed_story(
            ideas, work.owner_id, work.project_id, work.request, work.idea_version
        )
    except IdeaServiceError as exc:
        raise ProviderError(exc.code) from None


def generate_draft(
    job_id: UUID,
    *,
    jobs: DraftJobs,
    personality: Personality,
    llm: LanguageModel,
    ideas: IdeaService | None = None,
) -> None:
    work = jobs.claim(job_id)
    if not work or not jobs.active(job_id):
        return
    parent = work.request.turn.base_revision_id if isinstance(work.request, DraftInput) else None
    if work.head_id != parent or (work.head_id is None) != (work.previous_text is None):
        raise ProviderError("stale_revision")
    source = _source(work, ideas)
    preferences, version = personality.generation_snapshot(work.owner_id)
    post, flags = compose_draft(work.request, source, work.previous_text, preferences, llm)
    if not jobs.active(job_id):
        return
    if isinstance(work.request, IdeaDraftInput) and _source(work, ideas) != source:
        raise ProviderError("stale_idea")
    if version is not None and personality.generation_snapshot(work.owner_id)[1] != version:
        raise ProviderError("consent_conflict")
    jobs.complete(job_id, work, post, flags, version)


# Keep the initial Core registration point compatible.
generate_post = generate_draft
