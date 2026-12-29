"""Typed Director boundary. All provider output is untrusted data."""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol
from uuid import UUID

from app.schemas.director import MediaRequest, Plan, Step, WorkflowRequest, WorkflowResult
from app.schemas.revisions import TextDraft
from pydantic import ValidationError


class Blocked(Exception):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


class ApprovalGate(Protocol):
    def __call__(self, project_id: UUID, revision_id: UUID, step: Step) -> bool: ...


def deny(project_id: UUID, revision_id: UUID, step: Step) -> bool:
    return False


@dataclass(frozen=True)
class Registry:
    planner: Callable[[WorkflowRequest], object] | None = None
    tools: dict[str, Callable[[WorkflowRequest], object]] = field(default_factory=dict)
    renderer: Callable[[MediaRequest], object] | None = None
    languages: frozenset[str] = frozenset()
    fixture: bool = False
    approved: ApprovalGate = deny


registry = Registry()


def dependencies() -> Registry:
    from app.core.config import settings

    if not registry.fixture and not registry.planner and settings.sarvam_api_key:
        from app.services.express_runtime import live_director

        return live_director()
    return registry


COST = {"transcribe": 3, "draft": 2, "translate": 2, "narrate": 3, "render": 5}
BUDGET = 10
TIMEOUT = 25


def validate(plan: Plan, request: WorkflowRequest, handlers: Registry) -> None:
    if sum(COST[s.op] for s in plan.steps) > BUDGET:
        raise Blocked("budget_exceeded")
    if request.language not in handlers.languages:
        raise Blocked("unsupported_language")
    seen = set()
    language = request.draft.language if request.draft else request.language
    gated: list[Step] = []
    text = bool(request.messages and request.messages[-1].strip())
    draft = request.draft
    for step in plan.steps:
        if step.op in seen or "render" in seen:
            raise Blocked("invalid_plan")
        seen.add(step.op)
        if step.op == "transcribe":
            if len(seen) != 1 or not any(
                a.asset_id == step.asset_id and a.project_id == request.project_id
                for a in request.assets
            ):
                raise Blocked("invalid_asset")
            text = True
        elif step.op == "draft":
            if not text or seen - {"transcribe", "draft"}:
                raise Blocked("missing_input")
            if step.format != "post":
                raise Blocked("unsupported_format")
        else:
            # Only a persisted, reviewed revision can enter these operations.
            if not request.base_revision_id or not draft or "draft" in seen or "transcribe" in seen:
                raise Blocked("missing_revision")
            if step.op == "translate":
                if "narrate" in seen or step.target_language not in handlers.languages:
                    raise Blocked("unsupported_language")
                language = step.target_language
            if step.op == "narrate" and (
                step.language != language or step.language not in handlers.languages
            ):
                raise Blocked("unsupported_language")
            if step.op == "render" and len(plan.steps) == 1 and step.format in ("post", "faceless"):
                if handlers.approved(request.project_id, request.base_revision_id, step):
                    return  # Proposal only. Explicit confirmation supplies the render settings.
                raise Blocked(
                    "missing_narration" if step.format == "faceless" else "approval_required"
                )
            if step.op == "render" and (step.format != "faceless" or "narrate" not in seen):
                raise Blocked("missing_narration")
            gated.append(step)
            continue
        if step.op not in handlers.tools:
            raise Blocked("workflow_unavailable")
    if gated:
        if not request.base_revision_id or not all(
            handlers.approved(request.project_id, request.base_revision_id, step) for step in gated
        ):
            raise Blocked("approval_required")
        # Even a positive consent decision cannot authorize missing privacy and output gates.
        raise Blocked("workflow_unavailable")


def propose(request: WorkflowRequest, handlers: Registry) -> Plan | str:
    if not handlers.planner:
        raise Blocked("planner_unavailable")
    try:
        result = WorkflowResult.model_validate(handlers.planner(request))
        if result.assistant_text and not result.draft and not result.proposed_steps:
            question = result.assistant_text.strip()
            if question and len(question) <= 500 and "\0" not in question:
                return question
            raise Blocked("invalid_plan")
        if result.draft or result.assistant_text or not result.proposed_steps:
            raise Blocked("invalid_plan")
        plan = Plan(steps=result.proposed_steps)
    except ValidationError:
        raise Blocked("invalid_plan") from None
    validate(plan, request, handlers)
    return plan


def execute(
    plan: Plan, request: WorkflowRequest, handlers: Registry, checkpoint: Callable[[int], None]
) -> WorkflowResult:
    validate(plan, request, handlers)
    for i, step in enumerate(plan.steps):
        checkpoint(10 + 80 * i // len(plan.steps))
        if step.op not in ("transcribe", "draft"):
            raise Blocked("approval_required")
        intent = "express" if step.op == "draft" else "transcribe"
        call = request.model_copy(update={"intent": intent})
        try:
            result = WorkflowResult.model_validate(handlers.tools[step.op](call))
        except ValidationError:
            raise Blocked("invalid_provider_response") from None
        if result.proposed_steps:
            raise Blocked("invalid_provider_response")
        if step.op == "transcribe":
            if (
                not result.assistant_text
                or not result.assistant_text.strip()
                or "\0" in result.assistant_text
                or result.draft
            ):
                raise Blocked("invalid_provider_response")
            request = request.model_copy(
                update={"messages": [*request.messages, result.assistant_text]}
            )
        elif (
            not isinstance(result.draft, TextDraft)
            or result.draft.language != request.language
            or result.assistant_text
        ):
            raise Blocked("invalid_provider_response")
    return result
