"""Core can inject a process-owned transport or use these per-job adapter bindings."""

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from app.providers.sarvam.client import ProviderError, SarvamClient, Transport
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


def live_director():
    from app.db.session import Session
    from app.schemas.express import _CODES
    from app.schemas.express_drafts import DraftInput
    from app.services.director import Registry
    from app.services.express_planner import PlanContext, propose_steps
    from app.tasks.creation import original, speech
    from app.workflows.express import compose_draft

    def plan(req):
        if not req.assets:
            history = []
            if req.draft:
                history.append(
                    {
                        "role": "assistant",
                        "text": req.draft.body.text[:12000],
                        "language": req.draft.language,
                    }
                )
            if len(req.messages) >= 3:
                history.extend(
                    {"role": role, "text": text, "language": req.language}
                    for role, text in zip(("user", "assistant"), req.messages[-3:-1], strict=True)
                    if text.strip()
                )
            with provider() as client:
                model = SarvamLLM(client)
                context = {
                    "language": req.language,
                    "user_text": req.messages[-1],
                    "history": history,
                }
                for attempt in range(2):
                    try:
                        decision = model.compose("director", context)
                        if decision["action"] != "clarify" and decision["question"].strip():
                            raise ProviderError("invalid_provider_response")
                        break
                    except ProviderError as exc:
                        if attempt or exc.code != "invalid_provider_response":
                            raise
            if decision["action"] == "clarify":
                question = decision["question"].strip()
                if not question or len(question) > 500 or "\0" in question:
                    question = (
                        "What story would you like to tell, or what should I change in your post?"
                    )
                return dict(assistant_text=question)
            if (
                decision["action"] in ("render_text", "render_faceless")
                and not decision["question"].strip()
            ):
                return dict(
                    proposed_steps=[
                        dict(
                            op="render",
                            format="post" if decision["action"] == "render_text" else "faceless",
                        )
                    ]
                )
            if decision["action"] != "draft" or decision["question"].strip():
                raise ProviderError("invalid_plan")
            return dict(proposed_steps=[dict(op="draft", format="post")])
        context = PlanContext(
            req.project_id,
            req.language,
            req.messages[-1],
            "post",
            speech=tuple((a.project_id, a.asset_id) for a in req.assets),
        )
        with provider() as client:
            return dict(
                proposed_steps=[s.model_dump() for s in propose_steps(context, SarvamLLM(client))]
            )

    def post(req):
        text = req.messages[-1]
        data = DraftInput(
            language=req.language, format="post", turn=dict(text=text, language=req.language)
        )
        with provider() as client:
            draft, _ = compose_draft(
                data,
                text,
                req.draft.body.text if req.draft else None,
                req.preferences,
                SarvamLLM(client),
            )
            return dict(draft={**draft.model_dump(), "language": req.language})

    def transcript(req):
        with Session() as db:
            asset = original(db, req.project_id, req.assets[0].asset_id)
            if asset.state != "ready":
                raise ValueError
            with speech(asset) as (stream, _), provider() as client:
                return dict(
                    assistant_text=SaarasSTT(client).transcribe(stream, "audio/wav", req.language)[
                        "transcript"
                    ]
                )

    return Registry(
        planner=plan,
        tools={"draft": post, "transcribe": transcript},
        languages=frozenset(_CODES.values()) | frozenset(k.split("-")[0] for k in _CODES),
    )
