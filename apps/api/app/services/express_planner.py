"""Core supplies trusted project facts and independently validates every suggestion."""

import json
from dataclasses import dataclass
from uuid import UUID

from pydantic import ValidationError

from app.providers.sarvam.client import LanguageModel, ProviderError
from app.schemas.express import language_tag
from app.schemas.express_drafts import ExpressFormat
from app.schemas.express_plan import Plan, Step


@dataclass(frozen=True)
class PlanContext:
    project_id: UUID
    language: str
    text: str
    format: ExpressFormat
    # Only owner-checked, inspected speech from Core. Pairs are (project_id, asset_id).
    speech: tuple[tuple[UUID, UUID], ...] = ()
    reviewed_revision_id: UUID | None = None
    target_language: str | None = None
    narration_ready: bool = False
    render_requested: bool = False
    budget: int = 10


_COST = {"transcribe": 3, "draft": 2, "translate": 2, "narrate": 3, "render": 5}


def validate_steps(raw: object, context: PlanContext) -> list[Step]:
    try:
        plan = Plan.model_validate(raw)
    except ValidationError:
        raise ProviderError("invalid_plan") from None
    language = language_tag(context.language)
    seen: set[str] = set()
    remaining = min(context.budget, 10)
    for step in plan.steps:
        remaining -= _COST[step.op]
        if remaining < 0 or step.op in seen or "render" in seen:
            raise ProviderError("invalid_plan")
        if step.op == "transcribe":
            valid = not seen and (context.project_id, step.asset_id) in context.speech
        elif step.op == "draft":
            valid = (
                step.format == context.format
                and not seen - {"transcribe"}
                and bool(context.text.strip() or "transcribe" in seen)
            )
        elif not context.reviewed_revision_id or seen & {"draft", "transcribe"}:
            valid = False
        elif step.op == "translate":
            valid = (
                not seen
                and step.target_language == context.target_language
                and step.target_language != language
                and _canonical(step.target_language)
            )
            language = step.target_language
        elif step.op == "narrate":
            valid = (
                step.language == language
                and context.format == "faceless"
                and (not context.target_language or context.target_language == language)
            )
        else:
            valid = (
                context.render_requested
                and step.format == context.format
                and (not context.target_language or context.target_language == language)
                and (
                    step.format != "faceless"
                    or "narrate" in seen
                    or (context.narration_ready and not seen)
                )
                and ("translate" not in seen or "narrate" in seen)
            )
        if not valid:
            raise ProviderError("invalid_plan")
        seen.add(step.op)
    return plan.steps


def _canonical(tag: str) -> bool:
    try:
        return language_tag(tag) == tag
    except ProviderError:
        return False


def propose_steps(context: PlanContext, llm: LanguageModel) -> list[Step]:
    """Return data only. The caller owns authorization, confirmations and dispatch."""
    if len(context.text) > 4000 or "\x00" in context.text:
        raise ProviderError("invalid_request")
    facts = {
        "request": context.text,
        "format": context.format,
        "speech_ids": [str(a) for p, a in context.speech if p == context.project_id],
        "reviewed": context.reviewed_revision_id is not None,
        "target_language": context.target_language,
        "narration_ready": context.narration_ready,
        "render_requested": context.render_requested,
    }
    try:
        reply = llm.compose(
            "plan",
            {
                "language": language_tag(context.language),
                "user_text": json.dumps(facts, ensure_ascii=False),
            },
        )
    except ProviderError as exc:
        if exc.code == "invalid_provider_response":
            raise ProviderError("invalid_plan") from None
        raise
    return validate_steps(reply, context)
