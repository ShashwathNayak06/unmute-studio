"""DEV FIXTURE. Isolated Express router with SQLite and synthetic worker inputs."""

from contextlib import contextmanager
from io import BytesIO
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.auth import current_user, database
from app.models.platform import Asset, Base, Project, User
from app.providers.sarvam.client import ProviderError
from app.routers.express import get_dispatcher, router
from app.schemas.express_transcripts import TranscriptInput, TranscriptJob
from app.tasks.express import InspectedSpeech, transcribe


@pytest.fixture
def workspace():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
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
