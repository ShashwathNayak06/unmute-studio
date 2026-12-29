from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import pytest
from app.schemas.director import AssetRef, Plan, WorkflowRequest
from app.schemas.revisions import TextDraft
from app.services import director
from pydantic import ValidationError


@pytest.fixture
def request_data():
    return WorkflowRequest(
        job_id=uuid4(),
        project_id=uuid4(),
        intent="plan",
        language="en",
        messages=["DEV FIXTURE"],
        assets=[],
        base_revision_id=None,
        draft=None,
    )


@pytest.fixture
def tools(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[4] / "scripts"))
    from director_fixture import fixtures

    return fixtures()


@pytest.mark.parametrize(
    "step",
    [
        {"op": "shell", "command": "anything"},
        {"op": "draft", "format": "post", "code": "print(1)"},
        {"op": "draft", "format": "post; anything"},
        {"op": "transcribe", "asset_id": "file:///tmp/example"},
        {"op": "narrate", "language": "en && cmd"},
        {"op": "render", "format": "raw"},
        {"op": "translate", "target_language": "invalid_code"},
    ],
)
def test_shape_rejected(step):
    with pytest.raises(ValidationError):
        Plan(steps=[step])


def test_plan_limits_and_gates(request_data, tools):
    draft = dict(op="draft", format="post")
    with pytest.raises(ValidationError):
        Plan(steps=[draft] * 6)
    with pytest.raises(ValidationError):
        Plan(steps=[])
    for steps, code in [
        ([draft, draft], "invalid_plan"),
        ([dict(op="transcribe", asset_id=uuid4())], "invalid_asset"),
        ([dict(op="draft", format="performance")], "unsupported_format"),
        ([dict(op="translate", target_language="hi")], "missing_revision"),
        (
            [
                dict(op="transcribe", asset_id=uuid4()),
                draft,
                dict(op="translate", target_language="hi"),
                dict(op="render", format="post"),
            ],
            "budget_exceeded",
        ),
    ]:
        with pytest.raises(director.Blocked, match=code):
            director.validate(Plan(steps=steps), request_data, tools)
    request_data.base_revision_id = uuid4()
    request_data.draft = TextDraft(
        format="post", language="en", body={"text": "test"}, asset_ids=[]
    )
    for step, code in [
        (dict(op="translate", target_language="fr"), "unsupported_language"),
        (dict(op="narrate", language="en"), "approval_required"),
        (dict(op="render", format="faceless"), "missing_narration"),
    ]:
        with pytest.raises(director.Blocked, match=code):
            director.validate(Plan(steps=[step]), request_data, tools)
    with pytest.raises(director.Blocked, match="invalid_plan"):
        director.propose(
            request_data,
            replace(tools, planner=lambda req: {"proposed_steps": [draft], "shell": "bad"}),
        )


def test_speech_dependency(request_data, tools):
    request_data.messages = [""]
    with pytest.raises(director.Blocked, match="missing_input"):
        director.propose(request_data, tools)
    request_data.assets = [
        AssetRef(
            asset_id=uuid4(),
            project_id=request_data.project_id,
            mime="audio/wav",
            size_bytes=1,
            sha256="a" * 64,
        )
    ]
    plan = director.propose(request_data, tools)
    progress = []
    result = director.execute(plan, request_data, tools, progress.append)
    assert progress == [10, 50]
    assert "sample transcript" in result.draft.body.text


def test_production_disabled(monkeypatch, tools):
    from app.core.config import settings
    from director_fixture import install

    monkeypatch.setattr(settings, "sarvam_api_key", None)
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DIRECTOR_FIXTURE", "1")
    with pytest.raises(RuntimeError):
        install()
    assert not director.dependencies().fixture and director.dependencies().planner is None


def test_approval_does_not_grant_export(request_data, tools):
    request_data.base_revision_id = uuid4()
    request_data.draft = TextDraft(
        format="post", language="en", body={"text": "test"}, asset_ids=[]
    )
    plan = Plan(
        steps=[
            {"op": "translate", "target_language": "hi"},
            {"op": "narrate", "language": "hi"},
            {"op": "render", "format": "faceless"},
        ]
    )
    with pytest.raises(director.Blocked, match="approval_required"):
        director.validate(plan, request_data, tools)
    with pytest.raises(director.Blocked, match="workflow_unavailable"):
        director.validate(plan, request_data, replace(tools, approved=lambda *_: True))


def test_clarification_is_only_a_message(request_data, tools):
    for answer in ("What happened?", "   ", "x" * 501):
        handlers = replace(tools, planner=lambda _: {"assistant_text": answer})
        if answer == "What happened?":
            assert director.propose(request_data, handlers) == answer
        else:
            with pytest.raises(director.Blocked):
                director.propose(request_data, handlers)
    mixed = replace(
        tools,
        planner=lambda _: {
            "assistant_text": "What?",
            "proposed_steps": [{"op": "draft", "format": "post"}],
        },
    )
    with pytest.raises(director.Blocked):
        director.propose(request_data, mixed)


def test_live_planner_empty_clarification_never_executes(request_data, monkeypatch):
    from contextlib import nullcontext

    from app.providers.sarvam.llm import SarvamLLM
    from app.services import express_runtime

    monkeypatch.setattr(express_runtime, "provider", lambda: nullcontext(None))
    monkeypatch.setattr(
        SarvamLLM,
        "compose",
        lambda _, task, ctx: (
            {"action": "clarify"} if task == "director" else {"assistant_text": ""}
        ),
    )
    answer = director.propose(request_data, express_runtime.live_director())
    assert isinstance(answer, str) and answer.endswith("?")
