"""DEV FIXTURE. Isolated Express router with SQLite and synthetic worker inputs."""

from contextlib import contextmanager
from datetime import UTC, datetime
from io import BytesIO
from unittest.mock import Mock
from uuid import uuid4

import pytest
from app.core.auth import current_user, database
from app.models.platform import Asset, Base, Project, User
from app.providers.sarvam.client import ProviderError
from app.routers.express import (
    StaleRevision,
    get_dispatcher,
    get_draft_dispatcher,
    get_express_ideas,
    router,
)
from app.schemas.express_drafts import DraftJob
from app.schemas.express_transcripts import TranscriptInput, TranscriptJob
from app.services.ideas import IdeaRecord, IdeaService, ProjectSummary
from app.tasks.express import InspectedSpeech, transcribe
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool


@pytest.fixture
def workspace():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(
        engine,
        tables=[User.__table__, Project.__table__, Asset.__table__, Base.metadata.tables["jobs"]],
    )
    app = FastAPI()
    app.include_router(router)
    with Session(engine, expire_on_commit=False) as db:
        user = User(id=uuid4())
        project = Project(
            id=uuid4(), owner_id=user.id, title="test", mode="express", language="en-IN"
        )
        asset = Asset(
            id=uuid4(),
            project_id=project.id,
            mime="audio/webm",
            object_key="fixture",
            sha256="0" * 64,
            size_bytes=4,
            state="ready",
        )
        db.add_all([user, project, asset])
        db.commit()
        dispatcher = Mock()
        dispatcher.enqueue_transcript.return_value = TranscriptJob(
            id=uuid4(), project_id=project.id, operation="transcribe", status="queued"
        )
        app.dependency_overrides[database] = lambda: db
        app.dependency_overrides[get_dispatcher] = lambda: dispatcher
        with TestClient(app) as client:
            yield app, client, db, user, project, asset, dispatcher
    engine.dispose()


@pytest.mark.parametrize(
    "case,status",
    [
        ("reviewed", 202),
        ("missing", 422),
        ("changed", 409),
        ("foreign", 404),
        ("mixed", 422),
        ("unbound", 503),
        ("foreign_target", 404),
    ],
)
def test_reviewed_idea_submission(workspace, case, status):
    app, client, db, user, project, _, dispatcher = workspace
    app.dependency_overrides[current_user] = lambda: user
    app.dependency_overrides[get_draft_dispatcher] = lambda: dispatcher
    repo, projects = Mock(), Mock()
    now = datetime.now(UTC)
    idea_id = uuid4()
    repo.get.return_value = IdeaRecord(
        idea_id,
        uuid4() if case == "foreign" else user.id,
        uuid4(),
        "Title",
        "Reviewed",
        "en-IN",
        3,
        now,
        now,
        False,
    )
    projects.get_project.return_value = ProjectSummary(project.id, user.id, "express", "en-IN")
    if case == "foreign_target":
        project.owner_id = uuid4()
        db.commit()
    if case == "unbound":
        app.dependency_overrides[get_express_ideas] = lambda: None
    else:
        app.dependency_overrides[get_express_ideas] = lambda: IdeaService(repo, projects)
    payload = {"idea_id": str(idea_id), "language": "en-IN", "format": "carousel"}
    if case == "mixed":
        payload["turn"] = {"text": "Injected", "language": "en-IN", "base_revision_id": None}
    dispatcher.enqueue_draft.return_value = DraftJob(
        id=uuid4(), project_id=project.id, operation="express", status="queued"
    )
    response = client.post(
        f"/projects/{project.id}/drafts",
        json=payload,
        params={} if case == "missing" else {"expected_version": 2 if case == "changed" else 3},
        headers={"Idempotency-Key": "fixture"},
    )
    assert response.status_code == status
    if status == 202:
        dispatcher.enqueue_draft.assert_called_once()
        kwargs = dispatcher.enqueue_draft.call_args.kwargs
        assert kwargs["idea_version"] == 3 and kwargs["actor_id"] == user.id
        assert kwargs["payload"].model_dump(mode="json") == payload
    else:
        dispatcher.enqueue_draft.assert_not_called()


@pytest.mark.parametrize(
    "case,status",
    [
        ("ok", 202),
        ("owner", 404),
        ("wrong_mode", 404),
        ("anonymous", 401),
        ("stale", 409),
        ("profile", 422),
        ("owner_override", 422),
        ("no_key", 422),
        ("wrong_language", 422),
        ("empty", 422),
        ("wrong_job", 503),
    ],
)
def test_draft_submission(workspace, case, status):
    app, client, db, user, project, _, dispatcher = workspace
    if case != "anonymous":
        app.dependency_overrides[current_user] = lambda: user
    app.dependency_overrides[get_draft_dispatcher] = lambda: dispatcher
    if case == "owner":
        project.owner_id = uuid4()
    if case == "wrong_mode":
        project.mode = "perform"
    db.commit()
    parent = uuid4()
    payload = {
        "language": "kn-IN",
        "format": "post",
        "turn": {"language": "kn", "text": "ನನ್ನ first post", "base_revision_id": str(parent)},
    }
    if case == "profile":
        payload["approved_profile"] = {"learning_consent": True}
    if case == "owner_override":
        payload["owner_id"] = str(uuid4())
    if case == "wrong_language":
        payload["language"] = "ta"
    if case == "empty":
        payload["turn"]["text"] = " "
    dispatcher.enqueue_draft.return_value = DraftJob(
        id=uuid4(),
        project_id=uuid4() if case == "wrong_job" else project.id,
        operation="express",
        status="queued",
    )
    if case == "stale":
        dispatcher.enqueue_draft.side_effect = StaleRevision
    response = client.post(
        f"/projects/{project.id}/drafts",
        json=payload,
        headers={} if case == "no_key" else {"Idempotency-Key": "one"},
    )
    assert response.status_code == status
    if case == "ok":
        args = dispatcher.enqueue_draft.call_args.kwargs
        assert args["actor_id"] == user.id and args["project_id"] == project.id
        assert args["payload"].turn.base_revision_id == parent
        assert args["idempotency_key"] == "one"
    elif case == "stale":
        assert response.json()["detail"] == "stale_revision"
    elif case != "wrong_job":
        dispatcher.enqueue_draft.assert_not_called()


@pytest.mark.parametrize(
    "case,status",
    [
        ("valid", 202),
        ("anonymous", 401),
        ("foreign", 404),
        ("wrong_project", 404),
        ("pending", 409),
        ("unsupported", 415),
        ("bad_language", 422),
        ("missing_key", 422),
    ],
)
def test_submission(workspace, case, status):
    app, client, db, user, project, asset, dispatcher = workspace
    if case != "anonymous":
        app.dependency_overrides[current_user] = lambda: user
    if case == "foreign":
        project.owner_id = uuid4()
    if case == "wrong_project":
        other = Project(
            id=uuid4(), owner_id=user.id, title="other", mode="express", language="en-IN"
        )
        db.add(other)
        asset.project_id = other.id
    if case == "pending":
        asset.state = "pending"
    if case == "unsupported":
        asset.mime = "video/mp4"
    db.commit()
    response = client.post(
        f"/projects/{project.id}/transcripts",
        headers={} if case == "missing_key" else {"Idempotency-Key": "fixture"},
        json={"asset_id": str(asset.id), "language": "fr" if case == "bad_language" else "hi"},
    )
    assert response.status_code == status
    if status == 202:
        assert response.json()["operation"] == "transcribe"
        dispatcher.enqueue_transcript.assert_called_once_with(
            actor_id=user.id,
            project_id=project.id,
            payload=TranscriptInput(asset_id=asset.id, language="hi-IN"),
            idempotency_key="fixture",
        )
    else:
        dispatcher.enqueue_transcript.assert_not_called()


@pytest.mark.parametrize("case", ["success", "cancelled", "late", "too_long", "timeout", "empty"])
def test_worker(case):
    job, p = uuid4(), uuid4()
    jobs, stt = Mock(), Mock()
    stream = BytesIO(b"fixture")

    @contextmanager
    def open_speech(_):
        with stream:
            yield InspectedSpeech(
                p,
                TranscriptInput(asset_id=uuid4(), language="hi-IN"),
                30001 if case == "too_long" else 4000,
                "audio/wav",
                stream,
            )

    jobs.open_speech.side_effect = open_speech
    jobs.active.side_effect = [case != "cancelled", case != "late"]
    stt.transcribe.return_value = {"transcript": "" if case == "empty" else "नमस्ते"}
    if case == "timeout":
        stt.transcribe.side_effect = ProviderError("provider_timeout")
    errors = {
        "timeout": "provider_timeout",
        "too_long": "unsupported_media",
        "empty": "empty_speech",
    }
    if case in errors:
        with pytest.raises(ProviderError, match=errors[case]):
            transcribe(job, jobs=jobs, stt=stt)
    else:
        transcribe(job, jobs=jobs, stt=stt)
    assert stream.closed
    if case == "success":
        jobs.complete.assert_called_once_with(job, p, "नमस्ते")
    else:
        jobs.complete.assert_not_called()
    if case in ("cancelled", "too_long"):
        stt.transcribe.assert_not_called()
