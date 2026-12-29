"""Core can inject a process-owned transport or use these per-job adapter bindings."""

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from app.providers.sarvam.client import SarvamClient, Transport
from app.providers.sarvam.llm import SarvamLLM
from app.providers.sarvam.stt import SaarasSTT
from app.services.ideas import IdeaService
from app.services.personality import Personality
from app.tasks.express import TranscriptJobs, transcribe
from app.tasks.express_drafts import DraftJobs, generate_draft


@contextmanager
def provider(shared: Transport | None = None) -> Iterator[Transport]:
    if shared is not None:
        yield shared
        return
    client = SarvamClient()
    try:
        yield client
    finally:
        client.close()


def run_transcription(
    job_id: UUID, *, jobs: TranscriptJobs, transport: Transport | None = None
) -> None:
    with provider(transport) as client:
        transcribe(job_id, jobs=jobs, stt=SaarasSTT(client))


def run_draft(
    job_id: UUID,
    *,
    jobs: DraftJobs,
    personality: Personality,
    ideas: IdeaService | None = None,
    transport: Transport | None = None,
) -> None:
    with provider(transport) as client:
        generate_draft(
            job_id, jobs=jobs, personality=personality, ideas=ideas, llm=SarvamLLM(client)
        )
