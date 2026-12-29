"""Isolated router and schema tests for Sachit's Discover API surface."""

from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from app.db.session import database
from app.routers import discover as discover_router
from app.routers.discover import (
    DiscoverDispatchError,
    get_actor_id,
    get_idea_service,
    get_job_dispatcher,
    router,
)
from app.schemas.discover import (
    DiscoverJobView,
    DiscoverTurnRequest,
    IdeaInput,
    IdeaUpdate,
    LocaliseRequest,
    NarrationRequest,
)
from app.services.ideas import IdeaRecord, IdeaService, ProjectSummary
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

OWNER_A = UUID("00000000-0000-0000-0000-000000000001")
OWNER_B = UUID("00000000-0000-0000-0000-000000000002")
NOW = datetime(2026, 12, 26, 4, 0, tzinfo=timezone.utc)


class _Repo:
    def __init__(self):
        self.rows: dict[UUID, IdeaRecord] = {}

    def create(self, *, owner_id, project_id, title, story, language) -> IdeaRecord:
        rec = IdeaRecord(
            id=uuid4(),
            owner_id=owner_id,
            project_id=project_id,
            title=title,
            story=story,
            language=language,
            version=1,
            created_at=NOW,
            updated_at=NOW,
        )
        self.rows[rec.id] = rec
        return rec

    def list_for_owner(self, *, owner_id, limit, cursor):
        rows = sorted(
            (r for r in self.rows.values() if r.owner_id == owner_id),
            key=lambda r: r.id,
        )
        if cursor is not None:
            rows = [r for r in rows if r.id > cursor]
        return rows[:limit], rows[limit - 1].id if len(rows) > limit else None

    def get(self, idea_id):
        return self.rows.get(idea_id)

    def update(self, *, idea_id, expected_version, title, story):
        cur = self.rows.get(idea_id)
        if cur is None or cur.version != expected_version:
            return None
        upd = IdeaRecord(
            id=cur.id,
            owner_id=cur.owner_id,
            project_id=cur.project_id,
            title=title,
            story=story,
            language=cur.language,
            version=cur.version + 1,
            created_at=cur.created_at,
            updated_at=NOW,
            source_archived=cur.source_archived,
        )
        self.rows[idea_id] = upd
        return upd

    def delete(self, *, idea_id, owner_id):
        cur = self.rows.get(idea_id)
        if cur is None or cur.owner_id != owner_id:
            return False
        del self.rows[idea_id]
        return True


class _Projects:
    def __init__(self, items: dict[UUID, ProjectSummary]):
        self.items = items

    def get_project(self, project_id: UUID):
        return self.items.get(project_id)


class _FakeDispatcher:
    def __init__(self, *, fail_code: str | None = None):
        self.fail_code = fail_code
        self.seen_keys: dict[tuple[UUID, str], str] = {}

    def _enqueue(self, op: str, actor_id: UUID, project_id: UUID, key: str) -> DiscoverJobView:
        if self.fail_code:
            raise DiscoverDispatchError(self.fail_code)
        prior = self.seen_keys.get((project_id, key))
        if prior is not None and prior != op:
            raise DiscoverDispatchError("key_conflict")
        self.seen_keys[(project_id, key)] = op
        return DiscoverJobView(
            id=uuid4(),
            project_id=project_id,
            operation=op,  # type: ignore[arg-type]
            status="queued",
        )

    def enqueue_interview(self, *, actor_id, project_id, payload, idempotency_key):
        return self._enqueue("interview", actor_id, project_id, idempotency_key)

    def enqueue_localise(self, *, actor_id, project_id, payload, idempotency_key):
        return self._enqueue("localise", actor_id, project_id, idempotency_key)

    def enqueue_narration(self, *, actor_id, project_id, payload, idempotency_key):
        return self._enqueue("narrate", actor_id, project_id, idempotency_key)


def _make_app(actor_id: UUID, ideas: IdeaService, dispatcher: _FakeDispatcher) -> TestClient:
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[get_actor_id] = lambda: actor_id
    app.dependency_overrides[get_idea_service] = lambda: ideas
    app.dependency_overrides[get_job_dispatcher] = lambda: dispatcher
    return TestClient(app)


# ---------------------------------------------------------------------------
# Schema validation tests
# ---------------------------------------------------------------------------


def test_discover_schemas_reject_invalid_and_extra_fields():
    with pytest.raises(ValidationError):
        DiscoverTurnRequest(language="en-IN")
    with pytest.raises(ValidationError):
        DiscoverTurnRequest(text="Hi", language="en-IN", speak_reply=True)
    with pytest.raises(ValidationError):
        DiscoverTurnRequest(text="Hi", language="en-IN", owner_id="injected")
    with pytest.raises(ValidationError):
        IdeaUpdate(expected_version=1)
    with pytest.raises(ValidationError):
        IdeaUpdate(expected_version=0, title="Bad")
    with pytest.raises(ValidationError):
        LocaliseRequest(revision_id=uuid4(), target_language="hi-IN", extra_field="no")
    with pytest.raises(ValidationError):
        NarrationRequest(revision_id=uuid4(), voice="   ")
    assert IdeaInput(project_id=uuid4(), title="T", story="S", language="hi-IN").language == "hi-IN"


# ---------------------------------------------------------------------------
# Idea Bank router tests
# ---------------------------------------------------------------------------


def test_idea_routes_crud_ownership_and_handoff():
    discover_id, express_id, foreign_id = uuid4(), uuid4(), uuid4()
    archived_id = uuid4()
    ideas = IdeaService(
        _Repo(),
        _Projects(
            {
                discover_id: ProjectSummary(discover_id, OWNER_A, "discover", "hi-IN"),
                express_id: ProjectSummary(express_id, OWNER_A, "express", "hi-IN"),
                foreign_id: ProjectSummary(foreign_id, OWNER_B, "express", "hi-IN"),
                archived_id: ProjectSummary(archived_id, OWNER_A, "discover", "hi-IN", True),
            }
        ),
    )
    client_a = _make_app(OWNER_A, ideas, _FakeDispatcher())
    client_b = _make_app(OWNER_B, ideas, _FakeDispatcher())

    created = client_a.post(
        "/api/v1/ideas",
        json={
            "project_id": str(discover_id),
            "title": "First reel",
            "story": "Shared my first recipe.",
            "language": "hi-IN",
        },
    )
    assert created.status_code == 201
    idea_id = created.json()["id"]
    assert created.json()["version"] == 1

    assert client_a.get("/api/v1/ideas").json()["items"][0]["id"] == idea_id
    assert client_b.get(f"/api/v1/ideas/{idea_id}").status_code == 404

    patched = client_a.patch(
        f"/api/v1/ideas/{idea_id}",
        json={"expected_version": 1, "title": "My first reel"},
    )
    assert patched.status_code == 200
    assert patched.json()["version"] == 2

    stale = client_a.patch(
        f"/api/v1/ideas/{idea_id}",
        json={"expected_version": 1, "title": "Stale"},
    )
    assert stale.status_code == 409
    assert stale.json()["detail"] == "stale_revision"

    archived = client_a.post(
        "/api/v1/ideas",
        json={
            "project_id": str(archived_id),
            "title": "Blocked",
            "story": "Nope",
            "language": "hi-IN",
        },
    )
    assert archived.status_code == 409

    bad_handoff = client_a.post(
        f"/api/v1/ideas/{idea_id}/handoff",
        json={"target_project_id": str(discover_id)},
    )
    assert bad_handoff.status_code == 409

    foreign_handoff = client_a.post(
        f"/api/v1/ideas/{idea_id}/handoff",
        json={"target_project_id": str(foreign_id)},
    )
    assert foreign_handoff.status_code == 404

    ok_handoff = client_a.post(
        f"/api/v1/ideas/{idea_id}/handoff",
        json={"target_project_id": str(express_id)},
    )
    assert ok_handoff.status_code == 200
    assert ok_handoff.json()["title"] == "My first reel"

    assert client_a.delete(f"/api/v1/ideas/{idea_id}").status_code == 204
    assert client_a.get(f"/api/v1/ideas/{idea_id}").status_code == 404


# ---------------------------------------------------------------------------
# Async 202 job dispatch router tests
# ---------------------------------------------------------------------------


def test_async_discover_routes_require_idempotency_and_map_errors():
    project_id, rev_id = uuid4(), uuid4()
    ideas = IdeaService(_Repo(), _Projects({}))
    dispatcher = _FakeDispatcher()
    client = _make_app(OWNER_A, ideas, dispatcher)

    missing_key = client.post(
        f"/api/v1/projects/{project_id}/interview",
        json={"text": "Hello", "language": "hi-IN"},
    )
    assert missing_key.status_code == 422

    interview = client.post(
        f"/api/v1/projects/{project_id}/interview",
        headers={"Idempotency-Key": "k-1"},
        json={"text": "Hello", "language": "hi-IN"},
    )
    assert interview.status_code == 202
    assert interview.json()["operation"] == "interview"
    assert interview.json()["status"] == "queued"

    conflict = client.post(
        f"/api/v1/projects/{project_id}/localise",
        headers={"Idempotency-Key": "k-1"},
        json={"revision_id": str(rev_id), "target_language": "kn-IN"},
    )
    assert conflict.status_code == 409
    assert conflict.json()["detail"] == "key_conflict"

    localise = client.post(
        f"/api/v1/projects/{project_id}/localise",
        headers={"Idempotency-Key": "k-2"},
        json={"revision_id": str(rev_id), "target_language": "kn-IN"},
    )
    assert localise.status_code == 202
    assert localise.json()["operation"] == "localise"

    narrate = client.post(
        f"/api/v1/projects/{project_id}/narration",
        headers={"Idempotency-Key": "k-3"},
        json={"revision_id": str(rev_id), "voice": "shubh"},
    )
    assert narrate.status_code == 202
    assert narrate.json()["operation"] == "narrate"

    unapproved_client = _make_app(OWNER_A, ideas, _FakeDispatcher(fail_code="unapproved"))
    unapproved = unapproved_client.post(
        f"/api/v1/projects/{project_id}/narration",
        headers={"Idempotency-Key": "k-4"},
        json={"revision_id": str(rev_id), "voice": "shubh"},
    )
    assert unapproved.status_code == 409
    assert unapproved.json()["detail"] == "unapproved"


def test_discover_messages_are_owner_scoped_and_return_in_conversation_order(monkeypatch):
    project_id = uuid4()
    rows = [
        SimpleNamespace(
            id=uuid4(),
            role="assistant",
            language="hi-IN",
            text="What happened next?",
            created_at=NOW.replace(microsecond=2),
        ),
        SimpleNamespace(
            id=uuid4(),
            role="user",
            language="hi-IN",
            text="I shared the recipe.",
            created_at=NOW.replace(microsecond=1),
        ),
    ]

    class _MessageDB:
        def scalars(self, _statement):
            return self

        def all(self):
            return rows

    def owned(_db, actor_id, key):
        if actor_id != OWNER_A or key != project_id:
            from fastapi import HTTPException

            raise HTTPException(404, "not_found")
        return SimpleNamespace(id=key)

    monkeypatch.setattr(discover_router, "owned", owned)
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[get_actor_id] = lambda: OWNER_A
    app.dependency_overrides[database] = _MessageDB
    client = TestClient(app)

    response = client.get(f"/api/v1/projects/{project_id}/discover/messages")

    assert response.status_code == 200
    assert [message["role"] for message in response.json()["items"]] == ["user", "assistant"]
    assert response.json()["items"][0]["text"] == "I shared the recipe."
    denied = client.get(f"/api/v1/projects/{uuid4()}/discover/messages")
    assert denied.status_code == 404
