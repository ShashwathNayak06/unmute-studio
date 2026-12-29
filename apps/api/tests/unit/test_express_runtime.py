"""DEV FIXTURE. Real handlers and adapters with in-memory service boundaries."""

import json
from contextlib import nullcontext
from io import BytesIO
from unittest.mock import Mock
from uuid import uuid4

import pytest

from app.routers.personality import get_style_model
from app.schemas.express_drafts import DraftInput
from app.schemas.express_transcripts import TranscriptInput
from app.schemas.personality import Profile
from app.services import express_runtime as runtime
from app.services.personality import Personality, Snapshot
from app.tasks.express import InspectedSpeech
from app.tasks.express_drafts import DraftWork


def test_owned_client_lifecycle(monkeypatch):
    client = Mock()
    monkeypatch.setattr(runtime, "SarvamClient", lambda: client)
    with pytest.raises(RuntimeError):
        with runtime.provider() as transport:
            assert transport is client
            raise RuntimeError
    client.close.assert_called_once()
    client.reset_mock()
    model = get_style_model()
    assert next(model).transport is client
    model.close()
    client.close.assert_called_once()


def test_corrected_input_and_withdrawal():
    actor, project = uuid4(), uuid4()
    client, speech, jobs, repo = Mock(), Mock(), Mock(), Mock()
    speech.open_speech.return_value = nullcontext(
        InspectedSpeech(
            project,
            TranscriptInput(asset_id=uuid4(), language="en"),
            1200,
            "audio/wav",
            BytesIO(b"fixture"),
        )
    )
    client.post.return_value = {"transcript": "I planted trees.", "language_code": "en-IN"}
    runtime.run_transcription(uuid4(), jobs=speech, transport=client)
    corrected = speech.complete.call_args.args[2].replace("trees", "seeds")
    profile = Profile(
        learning_consent=True, tone="Warm", vocabulary=[], storytelling="", languages=["en"]
    )
    personality = Personality(repo)
    for enabled in [True, False]:
        repo.read.return_value = Snapshot(
            profile.model_copy(update={"learning_consent": enabled}), uuid4()
        )
        req = DraftInput(format="post", language="en", turn={"text": corrected, "language": "en"})
        jobs.claim.return_value = DraftWork(actor, project, req, None, None)
        client.post.return_value = {
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {
                        "role": "assistant",
                        "content": json.dumps({"text": "I planted 50 seeds."}),
                    },
                }
            ]
        }
        runtime.run_draft(uuid4(), jobs=jobs, personality=personality, transport=client)
        context = json.loads(client.post.call_args.kwargs["json"]["messages"][1]["content"])
        assert context["user_text"] == "I planted seeds."
        assert ("approved_profile" in context) == enabled
        assert any(f.excerpt == "50" for f in jobs.complete.call_args.args[3])
    client.close.assert_not_called()
