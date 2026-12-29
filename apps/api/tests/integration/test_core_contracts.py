"""Core contracts only. DEV FIXTURE rows and scratch bytes use local services."""

import wave
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from io import BytesIO
from threading import Barrier
from uuid import uuid4

import pytest
from app.core.config import settings
from app.db.session import Session, engine
from app.models.platform import Job, Project, Revision, User
from app.repositories.ideas import (
    ArchivedProject,
    IdeaRepository,
    InvalidIdeaCursor,
    MissingProject,
    StaleIdeaVersion,
)
from app.services.staging import StagingDenied, narration_writer
from app.services.storage import store
from app.tasks.leases import LostLease
from botocore.exceptions import ClientError
from pydantic import ValidationError


@pytest.fixture
def source():
    assert (engine.url.host, engine.url.port, engine.url.database) == ("127.0.0.1", 15432, "unmute")
    uid, other, p = uuid4(), uuid4(), uuid4()
    with Session.begin() as db:
        db.add_all([User(id=uid), User(id=other)])
        db.flush()
        db.add(Project(id=p, owner_id=uid, mode="discover", title="DEV FIXTURE", language="kn-IN"))
    return uid, other, p


def test_owner_cursor_and_archive(source):
    uid, other, p = source
    fields = dict(project_id=p, title="DEV FIXTURE", story=" ಕಥೆ ", language="kn-in")
    with Session.begin() as db:
        repo = IdeaRepository(db)
        with pytest.raises(MissingProject):
            repo.create(owner_id=other, **fields)
        assert repo.get_project(owner_id=other, project_id=p) is None
        for bad in [
            {"title": "x" * 161},
            {"story": "x" * 5001},
            {"story": " "},
            {"language": "bad_tag"},
        ]:
            with pytest.raises(ValidationError):
                repo.create(owner_id=uid, **(fields | bad))
        rows = [repo.create(owner_id=uid, **fields) for _ in range(4)]
        assert len({row.created_at for row in rows}) == 1
        ids = sorted((row.id for row in rows), reverse=True)
        assert rows[0].language == "kn-IN" and rows[0].story == " ಕಥೆ "
        assert rows[0].created_at.tzinfo and rows[0].updated_at.tzinfo
        a, cursor = repo.list_for_owner(owner_id=uid, limit=2, cursor=None)
        assert [r.id for r in a] == ids[:2] and cursor == ids[1]
        assert repo.list_for_owner(owner_id=other, limit=2, cursor=None) == ([], None)
        with pytest.raises(InvalidIdeaCursor):
            repo.list_for_owner(owner_id=other, limit=2, cursor=cursor)
        assert not repo.delete(owner_id=other, idea_id=cursor)
        assert repo.get(owner_id=other, idea_id=cursor) is None
        assert (
            repo.update(
                owner_id=other, idea_id=cursor, expected_version=2, title="test", story="test"
            )
            is None
        )
        assert repo.delete(owner_id=uid, idea_id=cursor)
        assert not repo.delete(owner_id=uid, idea_id=cursor)
        assert repo.get(owner_id=uid, idea_id=cursor) is None
        assert (
            repo.update(
                owner_id=uid, idea_id=cursor, expected_version=1, title="test", story="test"
            )
            is None
        )
        b, end = repo.list_for_owner(owner_id=uid, limit=2, cursor=cursor)
        assert [r.id for r in b] == ids[2:] and end is None
        db.get(Project, p).archived_at = datetime.now(UTC)
        assert repo.get_project(owner_id=uid, project_id=p).archived
        with pytest.raises(ArchivedProject):
            repo.create(owner_id=uid, **fields)
        assert repo.get(owner_id=uid, idea_id=ids[0])
        assert len(repo.list_for_owner(owner_id=uid, limit=8, cursor=None)[0]) == 3


def test_atomic_update(source):
    uid, _, p = source
    with Session.begin() as db:
        first = IdeaRepository(db).create(
            owner_id=uid, project_id=p, title="DEV FIXTURE", story="a", language="en"
        )
    barrier = Barrier(2)

    def race(title):
        with Session.begin() as db:
            barrier.wait(timeout=5)
            try:
                return IdeaRepository(db).update(
                    owner_id=uid, idea_id=first.id, expected_version=1, title=title, story=title
                )
            except StaleIdeaVersion:
                return None

    with ThreadPoolExecutor(2) as pool:
        result = list(pool.map(race, ["one", "two"]))
    assert result.count(None) == 1
    winner = next(r for r in result if r)
    assert first.version == 1 and winner.version == 2 and winner.updated_at > first.updated_at
    with Session.begin() as db:
        assert IdeaRepository(db).get(owner_id=uid, idea_id=first.id) == winner


def test_staging(source, monkeypatch):
    assert (settings.s3_endpoint_url.host, settings.s3_endpoint_url.port) == ("127.0.0.1", 19000)
    uid, other, p = source
    token, j, r = uuid4(), uuid4(), uuid4()
    with Session.begin() as db:
        db.add(
            Revision(
                id=r,
                project_id=p,
                version=1,
                draft={
                    "format": "post",
                    "body": {"text": "DEV FIXTURE"},
                    "language": "en",
                    "asset_ids": [],
                },
            )
        )
        db.flush()
        db.get(Project, p).head_revision_id = r
        db.add(
            Job(
                id=j,
                project_id=p,
                idempotency_key=str(uuid4()),
                operation="narrate",
                status="running",
                lease_token=token,
                lease_until_at=datetime.now(UTC) + timedelta(minutes=2),
                input={"owner": str(uid), "revision_id": str(r)},
            )
        )
    scope = dict(owner_id=uid, project_id=p, job_id=j, lease_token=token)
    with pytest.raises(StagingDenied), narration_writer(**scope):
        pytest.fail("missing approval")
    scope["approved"] = lambda job, rev: job == j and rev == r
    with pytest.raises(StagingDenied), narration_writer(**scope):
        pytest.fail("callback cannot replace persisted approval")
    from app.models.platform import ContentApproval, PrivacyReview

    with Session.begin() as db:
        review = PrivacyReview(
            project_id=p,
            revision_id=r,
            settings={},
            findings=[],
            decisions=[],
            acknowledged=False,
            completed_at=datetime.now(UTC),
        )
        db.add(review)
        db.flush()
        approval = ContentApproval(project_id=p, revision_id=r, review_id=review.id, owner_id=uid)
        db.add(approval)
        db.flush()
        job = db.get(Job, j)
        job.input = {**job.input, "approval_id": str(approval.id)}
    for change, reason in [
        ({"owner_id": other}, StagingDenied),
        ({"project_id": uuid4()}, StagingDenied),
        ({"lease_token": uuid4()}, LostLease),
    ]:
        with pytest.raises(reason), narration_writer(**(scope | change)):
            pytest.fail("invalid scope")
    with Session.begin() as db:
        db.get(Job, j).lease_until_at = datetime.now(UTC) - timedelta(seconds=1)
    with pytest.raises(LostLease), narration_writer(**scope):
        pytest.fail("expired lease")
    with Session.begin() as db:
        db.get(Job, j).lease_until_at = datetime.now(UTC) + timedelta(minutes=2)
        db.get(Project, p).head_revision_id = None
    with pytest.raises(StagingDenied), narration_writer(**scope):
        pytest.fail("stale revision")
    with Session.begin() as db:
        db.get(Project, p).head_revision_id = r
    audio = BytesIO()
    with wave.open(audio, "wb") as wav:
        wav.setparams((1, 2, 8000, 0, "NONE", "NONE"))
        wav.writeframes(bytes(1600))
    params = dict(
        project_id=p, data=audio.getvalue(), mime="audio/wav", filename_hint="../../unsafe.wav"
    )
    with narration_writer(**scope) as writer:
        with pytest.raises(StagingDenied):
            writer.stage(**(params | {"project_id": uuid4()}))
        for bad in [
            {"mime": "audio/mpeg"},
            {"mime": "text/html"},
            {"data": b""},
            {"data": b"DEV FIXTURE"},
            {"data": audio.getvalue()[:-4]},
        ]:
            with pytest.raises(ValueError):
                writer.stage(**(params | bad))
        artifact = writer.stage(**params)
        assert artifact.duration_ms == 100 and isinstance(artifact.staging_handle, str)
        assert artifact.sha256 == sha256(params["data"]).hexdigest()
        key = f"staging/{p}/{j}/{artifact.staging_handle}"
        assert b"".join(store.read(key)) == params["data"]

    def absent(key):
        with pytest.raises(ClientError) as err:
            list(store.read(key))
        assert err.value.response["ResponseMetadata"]["HTTPStatusCode"] == 404

    absent(key)
    with pytest.raises(StagingDenied):
        writer.stage(**params)
    uploaded = []
    put = store.put

    def fail_after_write(key, stream):
        put(key, stream)
        uploaded.append(key)
        raise OSError("fixture failure")

    monkeypatch.setattr(store, "put", fail_after_write)
    with narration_writer(**scope) as writer:
        with pytest.raises(OSError):
            writer.stage(**params)
        absent(uploaded.pop())

    def cancel(key, stream):
        put(key, stream)
        uploaded.append(key)
        with Session.begin() as db:
            db.get(Job, j).status = "cancelled"

    monkeypatch.setattr(store, "put", cancel)
    with narration_writer(**scope) as writer:
        with pytest.raises(LostLease):
            writer.stage(**params)
        absent(uploaded[0])


def test_bound_idea_contract(source):
    from app.repositories.ideas import DiscoverRepositoryAdapter, IdeaAccessError

    uid, other, p = source
    with Session.begin() as db:
        repo = DiscoverRepositoryAdapter(db, owner_id=uid)
        foreign = DiscoverRepositoryAdapter(db, owner_id=other)
        args = dict(owner_id=uid, project_id=p, title="DEV FIXTURE", story="test", language="en")
        assert repo.get_project(p).owner_id == uid and foreign.get_project(p) is None
        with pytest.raises(IdeaAccessError) as denied:
            foreign.create(**args)
        assert denied.value.code == "not_found"
        row = repo.create(**args)
        assert row.owner_id == uid and not row.source_archived
        assert repo.get(row.id) == row and foreign.get(row.id) is None
        change = dict(idea_id=row.id, expected_version=1, title="second", story="new")
        assert repo.update(**change).version == 2
        for bound, code in [(repo, "stale_revision"), (foreign, "not_found")]:
            with pytest.raises(IdeaAccessError) as err:
                bound.update(**change)
            assert err.value.code == code
        db.get(Project, p).archived_at = datetime.now(UTC)
        assert repo.get_project(p).archived
        assert repo.get(row.id).source_archived
        assert repo.list_for_owner(owner_id=uid, limit=10, cursor=None)[0][0].source_archived
        with pytest.raises(IdeaAccessError) as archived:
            repo.create(**args)
        assert archived.value.code == "archived_source"
        assert repo.delete(owner_id=uid, idea_id=row.id)
        with pytest.raises(IdeaAccessError) as deleted:
            repo.update(**change)
        assert deleted.value.code == "not_found"


def test_dispatch_and_channel_isolation(source, monkeypatch):
    from unittest.mock import Mock

    from app.models.platform import Message
    from app.repositories.director import history
    from app.schemas.director import Turn
    from app.schemas.platform import JobView
    from app.services.dispatch import DiscoverJobDispatcher, DispatchError
    from app.tasks import worker
    from app.tasks.leases import claim
    from app.tasks.registration import TaskRegistry
    from fastapi import HTTPException

    class Interview(Turn):
        speak_reply: bool = False
        voice: str | None = None

    uid, other, p = source
    args = dict(
        actor_id=uid,
        project_id=p,
        payload=Interview(text="DEV FIXTURE", language="kn-IN"),
        idempotency_key="fixture",
    )
    registry = TaskRegistry()
    task = Mock()
    task.name = "discover.interview"
    with Session() as db:
        dispatcher = DiscoverJobDispatcher(db, owner_id=uid, registry=registry)
        send = dispatcher.enqueue_interview
        with pytest.raises(DispatchError, match="unavailable"):
            send(**args)
        registry.register("interview", task=task, request=Interview)
        with pytest.raises(ValueError):
            registry.register("interview", task=task, request=Interview)
        with pytest.raises(DispatchError, match="not_found"):
            send(**{**args, "actor_id": other})
        for change, code in [
            ({"base_revision_id": uuid4()}, "stale_turn"),
            ({"speak_reply": True}, "unapproved"),
            ({"asset_id": uuid4()}, "not_found"),
        ]:
            with pytest.raises(DispatchError, match=code):
                send(**{**args, "payload": args["payload"].model_copy(update=change)})
        job = send(**args)
        assert isinstance(job, JobView) and job.operation == "interview"
        assert send(**args) == job
        task.apply_async.assert_called_once_with(args=[str(job.id)], queue="interactive")
        with pytest.raises(DispatchError, match="key_conflict"):
            send(**{**args, "payload": Interview(text="different", language="en")})
    monkeypatch.setattr(worker, "feature_tasks", registry)
    worker.recover.run()
    assert task.apply_async.call_count == 2
    with Session.begin() as db:
        op = ("interview",)
        row = claim(db, job.id, uuid4(), operations=op)
        assert row.attempts == 1
        assert claim(db, job.id, uuid4(), operations=op) is None
        row.lease_until_at = datetime.now(UTC) - timedelta(seconds=1)
        db.flush()
        row = claim(db, job.id, uuid4(), operations=op)
        assert row.attempts == 2
        row.status = "succeeded"
        message = Message(
            project_id=p,
            job_id=job.id,
            channel="discover",
            role="assistant",
            language="kn-IN",
            text="DEV FIXTURE",
        )
        db.add(message)
        db.flush()
        row.result = dict(
            message_ids=[str(message.id)], idea_suggestions=["DEV FIXTURE"], warnings=[]
        )
        assert JobView.model_validate(row).result.message_ids == [message.id]
        assert history(db, p, None, 5) == []
        with pytest.raises(HTTPException) as err:
            history(db, p, message.id, 5)
        assert err.value.status_code == 400
    with Session() as db:
        with pytest.raises(HTTPException) as err:
            DiscoverJobDispatcher(db, owner_id=other, registry=registry).enqueue_interview(
                **{**args, "actor_id": other}
            )
        assert err.value.status_code == 404


def test_discover_binding(source, monkeypatch):
    from app.tasks.registration import feature_tasks

    assert feature_tasks.resolve("interview").task.name == "discover.interview"
    monkeypatch.setattr(feature_tasks, "_bindings", {})
    from app.core.auth import current_user
    from app.main import app
    from fastapi.testclient import TestClient

    uid, other, p = source
    with TestClient(app) as client:
        assert client.get("/api/v1/ideas").status_code == 401
        app.dependency_overrides[current_user] = lambda: User(id=uid)
        try:
            r = client.post(
                "/api/v1/ideas",
                json=dict(project_id=str(p), title="Test", story="Story", language="en"),
            )
            assert r.status_code == 201, r.text
            path = "/api/v1/ideas/" + r.json()["id"]
            assert client.get(path).status_code == 200
            assert (
                client.post(
                    f"/api/v1/projects/{p}/interview",
                    headers={"Idempotency-Key": "test"},
                    json=dict(language="en", text="Test"),
                ).status_code
                == 503
            )
            app.dependency_overrides[current_user] = lambda: User(id=other)
            assert client.get(path).status_code == 404
        finally:
            app.dependency_overrides.pop(current_user)
