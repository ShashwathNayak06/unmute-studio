import json
from pathlib import Path

import httpx
import pytest
from app.db.session import database
from app.main import app
from app.providers.sarvam.client import ProviderError, SarvamClient
from app.schemas.director import Cue
from app.schemas.exports import Render
from app.schemas.platform import (
    Failure,
    Handoff,
    JobView,
    ProjectInput,
    ProjectUpdate,
    ProjectView,
    RevisionDraft,
)
from app.schemas.privacy import Preferences
from app.schemas.revisions import RevisionInput
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

client = TestClient(app)


def test_public_and_private(monkeypatch):
    assert client.get("/api/v1/health/live").json() == {"status": "ok"}
    assert client.get("/api/v1/me").status_code == 401
    monkeypatch.setattr("app.core.auth.keys", None)
    assert client.get("/api/v1/me", headers={"Authorization": "Bearer fake"}).status_code == 503
    app.dependency_overrides[database] = lambda: None
    try:
        assert client.get("/api/v1/health/ready").status_code == 503
    finally:
        app.dependency_overrides.clear()


def test_contracts():
    examples = json.loads(
        (Path(__file__).resolve().parents[4] / "packages/contracts/dev-fixture.json").read_text()
    )
    for schema in (
        ProjectInput,
        ProjectView,
        ProjectUpdate,
        JobView,
        Failure,
        Handoff,
        RevisionDraft,
        RevisionInput,
        Preferences,
        Cue,
        Render,
    ):
        schema.model_validate(examples[schema.__name__])
    with pytest.raises(ValidationError):
        ProjectInput(title="Test", mode="express", language="bad_tag")
    with pytest.raises(ValidationError):
        ProjectInput(**examples["ProjectInput"], owner_id="unauthorised")


@pytest.mark.parametrize(
    "status,code",
    [
        (200, None),
        (429, "provider_throttled"),
        (500, "provider_unavailable"),
        (400, "provider_rejected"),
    ],
)
def test_transport(status, code):
    def mock(request):
        assert request.headers["api-subscription-key"] == "fixture"
        assert request.url.host == "api.sarvam.ai"
        return httpx.Response(status, json={"fixture": True})

    provider = SarvamClient(SecretStr("fixture"), httpx.MockTransport(mock))
    try:
        if code:
            with pytest.raises(ProviderError, match=code):
                provider.post("/fixture", json={})
        else:
            assert provider.post("/fixture", json={}) == {"fixture": True}
        with pytest.raises(ProviderError):
            provider.post("https://example.com")
    finally:
        provider.close()


def test_timeout():
    calls = []

    def mock(request):
        calls.append(request)
        if len(calls) == 1:
            raise httpx.ConnectError("offline")
        raise httpx.ReadTimeout("slow")

    provider = SarvamClient(SecretStr("fixture"), httpx.MockTransport(mock))
    with pytest.raises(ProviderError, match="provider_timeout"):
        provider.post("/fixture")
    provider.close()
    assert len(calls) == 2


@pytest.mark.parametrize(
    "change",
    [
        {"body": {"text": "  "}},
        {"body": {"text": "x" * 20001}},
        {"body": {"text": "bad\x00"}},
        {"body": {"text": "ok", "html": "unsafe"}},
        {"language": "bad_tag"},
        {"asset_ids": ["00000000-0000-4000-8000-000000000001"]},
        {"format": "performance"},
    ],
)
def test_reject_invalid_revision(change):

    draft = dict(format="post", language="en", body=dict(text="DEV FIXTURE"), asset_ids=[])
    with pytest.raises(ValidationError):
        RevisionInput(parent_id=None, draft=draft | change)
