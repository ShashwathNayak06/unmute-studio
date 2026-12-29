"""DEV FIXTURE. No database or live Sarvam access."""

import json
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.auth import current_user
from app.models.platform import User
from app.providers.sarvam.client import ProviderError
from app.providers.sarvam.llm import SarvamLLM
from app.routers.personality import get_personality, get_style_model, router
from app.schemas.personality import Profile
from app.services.personality import ConsentConflict, Personality, Snapshot

DATA = {
    "tone": "Calm",
    "vocabulary": ["hello"],
    "storytelling": "Start with a memory",
    "languages": ["kn-IN"],
    "learning_consent": True,
}
SAMPLE = {"text": "A private writing sample.", "language": "en"}
PROPOSAL = {"tone": "Warm", "vocabulary": ["small moments"], "storytelling": "Lead with a scene."}


class FixtureProfiles:
    def __init__(self):
        self.rows: dict[UUID, Snapshot] = {}

    def read(self, owner: UUID) -> Snapshot | None:
        return self.rows.get(owner)

    def write(self, owner: UUID, profile: Profile, expected: UUID | None) -> None:
        row = self.read(owner)
        if (row.version if row else None) != expected:
            raise ConsentConflict
        self.rows[owner] = Snapshot(profile, uuid4())

    def delete(self, owner: UUID, expected: UUID) -> None:
        if owner not in self.rows or self.rows[owner].version != expected:
            raise ConsentConflict
        del self.rows[owner]


@pytest.fixture
def workspace():
    app = FastAPI()
    app.include_router(router)
    service = Personality(FixtureProfiles())
    owner = User(id=uuid4())
    model = Mock()
    model.compose.return_value = PROPOSAL
    app.dependency_overrides[get_personality] = lambda: service
    app.dependency_overrides[get_style_model] = lambda: model
    app.dependency_overrides[current_user] = lambda: owner
    with TestClient(app) as client:
        yield client, service, owner.id, model, app


def test_profile_lifecycle(workspace):
    client, service, owner, _, _ = workspace
    assert client.get("/profile").status_code == 404
    assert service.generation_context(owner) == {}
    inactive = {**DATA, "learning_consent": False}
    assert client.put("/profile?expected=unset", json=inactive).json() == inactive
    assert service.generation_context(owner) == {}
    assert client.put("/profile?expected=disabled", json=DATA).json() == DATA
    assert service.generation_context(owner) == {"approved_profile": DATA}
    edited = {**DATA, "vocabulary": [], "storytelling": "", "tone": "Clear"}
    assert client.put("/profile", json=edited).json() == edited
    assert service.generation_context(owner) == {
        "approved_profile": {"learning_consent": True, "tone": "Clear", "languages": ["kn-IN"]}
    }
    assert client.delete("/profile").status_code == 204
    assert service.generation_context(owner) == {}
    assert client.put("/profile?expected=enabled", json=DATA).status_code == 409
    assert client.delete("/profile").status_code == 404


def test_withdrawal_blocks_suggestions_and_stale_save(workspace):
    client, service, owner, model, _ = workspace
    for profile in (None, DATA, {**DATA, "learning_consent": False}):
        if profile:
            client.put("/profile", json=profile)
        if profile == DATA:
            continue
        assert client.post("/profile/suggestions", json=SAMPLE).status_code == 409
        assert service.generation_context(owner) == {}
    assert client.put("/profile?expected=enabled", json=DATA).status_code == 409
    model.compose.assert_not_called()


def test_preview_requires_separate_save(workspace):
    client, service, owner, model, _ = workspace
    client.put("/profile", json=DATA)
    assert client.post("/profile/suggestions", json=SAMPLE).json() == PROPOSAL
    model.compose.assert_called_once_with(
        "style", {"language": "en-IN", "user_text": SAMPLE["text"]}
    )
    assert client.get("/profile").json() == DATA
    assert service.generation_context(owner) == {"approved_profile": DATA}
    selected = {**DATA, "tone": PROPOSAL["tone"]}
    client.put("/profile?expected=enabled", json=selected)
    assert service.generation_context(owner) == {"approved_profile": selected}


def test_foreign_profile_cannot_be_read_or_changed(workspace):
    client, service, owner, model, app = workspace
    client.put("/profile", json=DATA)
    other = User(id=uuid4())
    app.dependency_overrides[current_user] = lambda: other
    assert client.get("/profile").status_code == 404
    assert client.delete("/profile").status_code == 404
    assert client.post("/profile/suggestions", json=SAMPLE).status_code == 409
    model.compose.assert_not_called()
    assert client.put("/profile", json={**DATA, "tone": "Other"}).status_code == 200
    assert service.generation_context(owner) == {"approved_profile": DATA}


@pytest.mark.parametrize("action", ["withdraw", "delete", "reenable"])
def test_discard_late_result(workspace, action):
    client, service, owner, model, _ = workspace
    client.put("/profile", json=DATA)

    def change(*args):
        if action == "delete":
            service.delete(owner)
        else:
            service.save(owner, Profile(**{**DATA, "learning_consent": False}), "enabled")
            if action == "reenable":
                service.save(owner, Profile(**DATA), "disabled")
        return PROPOSAL

    model.compose.side_effect = change
    response = client.post("/profile/suggestions", json=SAMPLE)
    assert response.status_code == 409 and PROPOSAL["tone"] not in response.text


@pytest.mark.parametrize(
    "bad",
    [
        {"learning_consent": 1},
        {"learning_consent": "true"},
        {"owner_id": str(uuid4())},
        {"languages": ["xx"]},
        {"vocabulary": [" "]},
        {"tone": "x" * 101},
    ],
)
def test_bad_profile(workspace, bad):
    client, *_ = workspace
    assert client.put("/profile", json={**DATA, **bad}).status_code == 422
    assert client.get("/profile").status_code == 404


def test_auth_required(workspace):
    client, _, _, _, app = workspace
    del app.dependency_overrides[current_user]
    for method, url, payload in [
        ("GET", "/profile", None),
        ("PUT", "/profile", DATA),
        ("DELETE", "/profile", None),
        ("POST", "/profile/suggestions", SAMPLE),
    ]:
        assert client.request(method, url, json=payload).status_code == 401


@pytest.mark.parametrize("bad", [False, True])
def test_style_schema(workspace, monkeypatch, bad):
    client, _, _, _, app = workspace
    monkeypatch.setenv("SARVAM_LLM_MODEL", "sarvam-105b")
    transport = Mock()
    reply = {**PROPOSAL, "learning_consent": True} if bad else PROPOSAL
    transport.post.return_value = {
        "choices": [
            {
                "finish_reason": "stop",
                "message": {"role": "assistant", "content": json.dumps(reply)},
            }
        ]
    }
    app.dependency_overrides[get_style_model] = lambda: SarvamLLM(transport)
    client.put("/profile", json=DATA)
    response = client.post("/profile/suggestions", json=SAMPLE)
    assert response.status_code == (502 if bad else 200)
    spec = transport.post.call_args.kwargs["json"]["response_format"]["json_schema"]
    assert spec["name"] == "style" and spec["strict"] is True
    assert set(spec["schema"]["required"]) == set(PROPOSAL)
    assert client.get("/profile").json() == DATA


def test_safe_failure(workspace):
    client, _, _, model, _ = workspace
    client.put("/profile", json=DATA)
    model.compose.side_effect = ProviderError("provider_timeout")
    result = client.post("/profile/suggestions", json=SAMPLE)
    assert result.status_code == 504
    assert SAMPLE["text"] not in result.text
