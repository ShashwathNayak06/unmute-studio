import os
import time
from types import SimpleNamespace
from uuid import UUID, uuid4

import httpx
import jwt
import pytest
from app.core import auth
from app.db.session import Session
from app.main import app
from app.models.platform import Asset, Job
from app.tasks import worker
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient


@pytest.fixture
def api(monkeypatch):
    cfg = auth.settings
    monkeypatch.setattr(cfg, "sarvam_api_key", None)
    assert [(h["host"], h["port"]) for h in cfg.database_url.hosts()] == [("127.0.0.1", 15432)]
    assert cfg.redis_url.host == "127.0.0.1" and cfg.s3_endpoint_url.host == "127.0.0.1"
    private = ec.generate_private_key(ec.SECP256R1())
    monkeypatch.setattr(
        auth,
        "keys",
        SimpleNamespace(
            get_signing_key_from_jwt=lambda token: SimpleNamespace(key=private.public_key())
        ),
    )
    monkeypatch.setattr(cfg, "supabase_jwt_issuer", "https://fixture.invalid/auth/v1")

    def headers(signing_key=private, **kwargs):
        claims = dict(
            sub=str(uuid4()),
            iss=cfg.supabase_jwt_issuer,
            aud=cfg.supabase_jwt_audience,
            role="authenticated",
            exp=int(time.time()) + 90,
        )
        token = jwt.encode(claims | kwargs, signing_key, algorithm="ES256")
        return {"Authorization": "Bearer " + token}

    with TestClient(app, base_url="http://testserver/api/v1/") as client:
        yield client, headers


def test_real_round_trip(api):
    c, headers = api
    user, other = headers(), headers()
    for bad in (
        headers(signing_key=ec.generate_private_key(ec.SECP256R1())),
        headers(exp=1),
        headers(aud="wrong"),
        headers(iss="other"),
        headers(role="anon"),
    ):
        assert c.get("me", headers=bad).status_code == 401
    assert c.get("me", headers=user).status_code == 200
    assert httpx.get(f"{auth.settings.s3_endpoint_url}{auth.settings.s3_bucket}").status_code == 403
    assert c.get("health/ready").status_code == 200
    p = c.post(
        "projects", headers=user, json=dict(mode="perform", title="DEV FIXTURE", language="en-IN")
    ).json()["id"]
    base = f"projects/{p}"
    assert c.get(base, headers=other).status_code == 404
    assert c.patch(base, headers=user, json={"title": "DEV FIXTURE renamed"}).status_code == 200
    upload = c.post(
        base + "/assets", headers=user, files={"file": ("fixture", "DEV FIXTURE", "audio/wav")}
    )
    a = upload.json()["id"]
    assert c.get(f"assets/{a}", headers=other).status_code == 404
    assert c.get(f"assets/{a}/preview", headers=user).status_code == 409
    with Session.begin() as db:
        db.get(Asset, UUID(a)).state = "ready"  # Simulate the future inspector decision only.
    assert c.get(f"assets/{a}/preview", headers=user).content == b"DEV FIXTURE"
    assert c.get(f"assets/{a}/preview", headers=other).status_code == 404

    def submit():
        return c.post(
            base + "/jobs",
            json={"operation": "ping"},
            headers=user | {"Idempotency-Key": "fixture"},
        ).json()["id"]

    j = submit()
    assert submit() == j
    assert c.get(f"jobs/{j}", headers=other).status_code == 404
    for _ in range(100):
        if c.get(f"jobs/{j}", headers=user).json()["status"] == "succeeded":
            break
        time.sleep(0.1)
    else:
        pytest.fail("Worker did not complete ping")
    assert c.post(f"jobs/{j}/cancel", headers=user).status_code == 409
    assert c.delete(base, headers=user).status_code == 204
    assert c.get(base, headers=user).status_code == 404


def test_terminal_states(api, monkeypatch):
    c, headers = api
    user = headers()
    p = c.post(
        "projects", headers=user, json=dict(mode="express", title="DEV FIXTURE", language="kn")
    ).json()["id"]

    def queued():
        with Session.begin() as db:
            row = Job(project_id=UUID(p), operation="ping", idempotency_key=str(uuid4()))
            db.add(row)
            db.flush()
            return str(row.id)

    def cancel():
        assert c.post(f"jobs/{j}/cancel", headers=user).json()["status"] == "cancelled"

    j = queued()
    assert c.get(f"projects/{p}", headers=user).json()["status"] == "processing"
    assert c.delete(f"projects/{p}", headers=user).status_code == 409
    assert c.post(f"jobs/{j}/cancel", headers=headers()).status_code == 404
    cancel()
    cancel()
    worker.ping(j)
    assert c.get(f"jobs/{j}", headers=user).json()["status"] == "cancelled"
    j = queued()
    monkeypatch.setattr(worker, "run_ping", cancel)
    worker.ping(j)
    assert c.get(f"jobs/{j}", headers=user).json()["status"] == "cancelled"
    j = queued()
    monkeypatch.setattr(worker, "run_ping", lambda: 1 / 0)
    worker.ping(j)
    assert c.get(f"jobs/{j}", headers=user).json()["status"] == "failed"
    assert c.get(f"projects/{p}", headers=user).json()["status"] == "failed"
    assert c.delete(f"projects/{p}", headers=user).status_code == 204


def test_dashboard_lifecycle(api):
    c, headers = api
    uid = str(uuid4())
    owner = headers(sub=uid, email="one@example.invalid")
    other = headers()
    assert c.get("me", headers=owner).json() == {"id": uid, "email": "one@example.invalid"}
    owner = headers(sub=uid, email="updated@example.invalid")
    assert c.get("me", headers=owner).json()["email"] == "updated@example.invalid"
    data = dict(mode="discover", title="  DEV FIXTURE  ", language="en")
    row = c.post("projects", headers=owner, json=data).json()
    assert row["status"] == "draft" and row["job_status"] is None
    path = "projects/" + row["id"]
    assert c.get("projects", headers=owner).json()["items"] == [row]
    assert c.get("projects", headers=other).json()["items"] == []
    changes = {"title": "Updated", "language": "kn-in"}
    assert c.patch(path, headers=other, json=changes).status_code == 404
    assert c.delete(path, headers=other).status_code == 404
    for bad in ({}, {"owner_id": uid}, {"mode": "perform"}, {"title": " "}, {"language": None}):
        assert c.patch(path, headers=owner, json=bad).status_code == 422
    edited = c.patch(path, headers=owner, json=changes).json()
    assert edited["title"] == "Updated" and edited["language"] == "kn-IN"
    assert c.delete(path, headers=owner).status_code == 204
    assert c.get("projects", headers=owner).json()["items"] == []
    assert c.get("projects?archived=true", headers=other).json()["items"] == []
    assert c.get("projects?archived=true", headers=owner).json()["items"][0]["status"] == "archived"
    assert c.post(path + "/restore", headers=other).status_code == 404
    assert c.post(path + "/restore", headers=owner).json() == edited
    assert c.delete(path, headers=owner).status_code == 204


def test_revision_lifecycle(api):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    c, headers = api
    user, other = headers(), headers()

    def project():
        return (
            "projects/"
            + c.post(
                "projects",
                headers=user,
                json=dict(mode="discover", title="DEV FIXTURE versions", language="kn-IN"),
            ).json()["id"]
        )

    base = project()
    url = base + "/revisions"
    current = base + "/drafts/current"
    draft = dict(
        format="post", language="kn-IN", body=dict(text="  ನಮಸ್ಕಾರ\nDEV FIXTURE  "), asset_ids=[]
    )
    initial = dict(parent_id=None, draft=draft)
    assert c.get(url).status_code == 401
    assert c.get(current, headers=user).status_code == 404
    assert c.get(url, headers=user).json() == {"items": [], "next_cursor": None}
    assert c.post(url, headers=user, json={"draft": draft}).status_code == 422
    barrier = Barrier(2)

    def race(text):
        barrier.wait(timeout=5)
        return c.post(
            url, headers=user, json=dict(parent_id=None, draft=draft | {"body": {"text": text}})
        )

    with ThreadPoolExecutor(2) as pool:
        responses = list(pool.map(race, ["DEV FIXTURE A", "DEV FIXTURE B"]))
    win, lose = sorted(responses, key=lambda r: r.status_code)
    assert (win.status_code, lose.status_code) == (201, 409)
    assert lose.json()["error"]["code"] == "stale_revision"
    first = win.json()
    assert first["version"] == 1
    one = url + "/" + first["id"]
    second = c.post(url, headers=user, json=dict(parent_id=first["id"], draft=draft)).json()
    assert second["version"] == 2 and second["draft"] == draft
    assert c.get(current, headers=user).json() == second
    assert c.get(one, headers=user).json() == first
    assert c.get(base, headers=user).json()["head_revision_id"] == second["id"]
    for path in [one, url, current]:
        assert c.get(path, headers=other).status_code == 404
    assert c.post(url, headers=other, json=initial).status_code == 404
    assert c.delete(one, headers=other).status_code == 404
    restore = one + "/restore"
    parent = dict(parent_id=second["id"])
    assert c.post(restore, headers=other, json=parent).status_code == 404
    sibling = project() + "/revisions/" + first["id"]
    assert c.get(sibling, headers=user).status_code == 404
    assert c.post(sibling + "/restore", headers=user, json=dict(parent_id=None)).status_code == 404
    assert c.post(restore, headers=user, json=dict(parent_id=first["id"])).status_code == 409
    assert c.delete(one, headers=user).status_code == 409
    third = c.post(restore, headers=user, json=parent).json()
    assert third["draft"] == first["draft"] and third["restored_from_id"] == first["id"]
    assert third["parent_id"] == second["id"] and third["version"] == 3
    page = c.get(url, params={"limit": 2}, headers=user).json()
    assert page["items"] == [third, second]
    assert c.get(url, params={"cursor": page["next_cursor"]}, headers=user).json()["items"] == [
        first
    ]
    assert c.get(url, params={"cursor": str(uuid4())}, headers=user).status_code == 400
    marker = c.delete(url + "/" + third["id"], headers=user).json()
    assert marker["draft"] is None and marker["version"] == 4
    assert c.get(current, headers=user).status_code == 404
    assert c.post(url, headers=user, json=initial).status_code == 409
    assert c.post(restore, headers=user, json=dict(parent_id=marker["id"])).json()["version"] == 5
    assert c.delete(base, headers=user).status_code == 204
    assert c.get(url, headers=user).status_code == 404
    assert c.post(url, headers=user, json=initial).status_code == 404


def test_director_conversation(api, monkeypatch):
    from pathlib import Path

    from app.routers import director as routes
    from app.services import director
    from app.tasks.director import run

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[4] / "scripts"))
    from director_fixture import fixtures

    c, headers = api
    user, other = headers(), headers()

    def project():
        return (
            "projects/"
            + c.post(
                "projects",
                headers=user,
                json=dict(title="DEV FIXTURE", mode="express", language="en"),
            ).json()["id"]
        )

    base = project()
    messages = base + "/messages"
    turn = dict(text="DEV FIXTURE · my story", language="en", base_revision_id=None)
    key = user | {"Idempotency-Key": "one"}
    assert c.post(messages, json=turn, headers=key).status_code == 503
    assert c.get(messages, headers=user).json()["available"] is False
    tools = fixtures()
    monkeypatch.setattr(director, "registry", tools)
    queued = []
    monkeypatch.setattr(routes, "dispatch_director", lambda job: queued.append(job.id))
    assert c.get(messages, headers=other).status_code == 404
    assert c.post(messages, json=turn, headers=other | {"Idempotency-Key": "x"}).status_code == 404
    assert c.post(messages, json=turn | {"steps": []}, headers=key).status_code == 422
    sibling = project()
    asset = c.post(
        sibling + "/assets", headers=user, files={"file": ("fixture", b"DEV FIXTURE", "audio/wav")}
    ).json()["id"]
    assert c.post(messages, json=turn | {"asset_id": asset}, headers=key).status_code == 404
    assert (
        c.post(sibling + "/messages", json=turn | {"asset_id": asset}, headers=key).status_code
        == 409
    )

    def post(data=turn):
        return c.post(messages, json=data, headers=key)

    first = post()
    assert first.status_code == 202
    assert post().json()["id"] == first.json()["id"] and len(queued) == 1
    assert post(turn | {"text": "changed"}).status_code == 409

    def history():
        return c.get(messages, headers=user).json()["items"]

    assert len(history()) == 1
    run(queued[0], tools)
    run(queued[0], tools)
    answer, question = history()
    assert question["text"] == turn["text"] and answer["fixture"]
    assert answer["job"]["progress"] == 100 and answer["plan"]["steps"] == [
        dict(op="draft", format="post")
    ]
    assert c.get(messages + "?cursor=" + answer["id"], headers=user).json()["items"] == [question]
    path = messages + "/" + answer["id"] + "/execute"
    confirm = user | {"Idempotency-Key": "two"}
    assert c.post(path, headers=confirm, json={"confirm": False}).status_code == 422
    assert c.post(path, headers=confirm, json={"confirm": 1}).status_code == 422
    assert c.post(path, headers=confirm, json={"confirm": True, "steps": []}).status_code == 422
    assert (
        c.post(path, headers=other | {"Idempotency-Key": "x"}, json={"confirm": True}).status_code
        == 404
    )
    assert c.post(path, headers=confirm, json={"confirm": True}).status_code == 202
    assert c.post(path, headers=confirm, json={"confirm": True}).status_code == 202
    assert (
        c.post(
            path, headers=user | {"Idempotency-Key": "three"}, json={"confirm": True}
        ).status_code
        == 409
    )
    assert len(queued) == 2
    run(queued[1], tools)
    assert history()[0]["draft"]["body"]["text"].startswith("DEV FIXTURE")
    assert c.get(base + "/revisions", headers=user).json()["items"] == []
    # A completed provider call can lose its lease to cancellation before returning.
    from dataclasses import replace

    key["Idempotency-Key"] = "cancel-plan"
    assert post().status_code == 202
    run(queued[-1], tools)
    confirm_path = messages + "/" + history()[0]["id"] + "/execute"
    key["Idempotency-Key"] = "cancel-execution"
    assert c.post(confirm_path, headers=key, json={"confirm": True}).status_code == 202

    def cancelled_draft(request):
        response = c.post(f"jobs/{request.job_id}/cancel", headers=user)
        assert response.json()["status"] == "cancelled"
        return {
            "draft": {
                "format": "post",
                "language": "en",
                "body": {"text": "late fixture"},
                "asset_ids": [],
            }
        }

    run(queued[-1], replace(tools, tools={"draft": cancelled_draft}))
    assert history()[0]["job"]["status"] == "cancelled"
    assert history()[0]["job"]["result"] is None
    assert "late fixture" not in str(history())
    assert c.get(base + "/revisions", headers=user).json()["items"] == []
    key["Idempotency-Key"] = "new"
    assert post().status_code == 202
    assert (
        c.post(
            base + "/revisions",
            headers=user,
            json=dict(parent_id=None, draft=next(m["draft"] for m in history() if m["draft"])),
        ).status_code
        == 201
    )
    run(queued[-1], tools)
    assert history()[0]["job"]["error"]["code"] == "stale_revision"
    key["Idempotency-Key"] = "stale"
    assert post().status_code == 409


def test_director_leases(api, monkeypatch):
    from dataclasses import replace
    from datetime import UTC, datetime, timedelta

    from app.providers.sarvam.client import ProviderError
    from app.routers import director as routes
    from app.services import director
    from app.tasks import director as tasks

    c, headers = api
    user = headers()
    base = (
        "projects/"
        + c.post(
            "projects", headers=user, json=dict(title="DEV FIXTURE", mode="perform", language="en")
        ).json()["id"]
    )
    tools = director.Registry(
        planner=lambda req: {"proposed_steps": [dict(op="draft", format="post")]},
        tools={"draft": lambda req: {}},
        languages=frozenset({"en"}),
        fixture=True,
    )
    monkeypatch.setattr(director, "registry", tools)
    monkeypatch.setattr(routes, "dispatch_director", lambda row: None)

    def submit():
        response = c.post(
            base + "/messages",
            headers=user | {"Idempotency-Key": str(uuid4())},
            json=dict(text="DEV FIXTURE", language="en"),
        )
        return UUID(response.json()["id"])

    def state():
        return c.get("jobs/" + str(j), headers=user).json()

    def cancel(req=None):
        assert c.post(f"jobs/{j}/cancel", headers=user).json()["status"] == "cancelled"
        return tools.planner(req)

    j = submit()
    cancel()
    tasks.run(j, tools)
    assert state()["status"] == "cancelled"
    j = submit()
    tasks.run(j, replace(tools, planner=cancel))
    assert state()["result"] is None and state()["status"] == "cancelled"

    def expire(req):
        with Session.begin() as db:
            db.get(Job, j).lease_until_at = datetime.now(UTC) - timedelta(seconds=1)
        return tools.planner(req)

    j = submit()
    tasks.run(j, replace(tools, planner=expire))
    assert state()["result"] is None
    tasks.run(j, tools)
    assert state()["status"] == "succeeded"

    def fail(req):
        raise ProviderError("sensitive fixture detail", True)

    j = submit()
    assert [tasks.run(j, replace(tools, planner=fail)) for _ in range(3)] == [True, True, False]
    assert state()["error"]["code"] == "provider_unavailable" and "sensitive" not in str(state())
    j = submit()

    def slow(req):
        monkeypatch.setattr(tasks, "monotonic", lambda: float("inf"))
        return tools.planner(req)

    tasks.run(j, replace(tools, planner=slow))
    assert state()["error"]["code"] == "timeout"
    assert c.get(base + "/revisions", headers=user).json()["items"] == []


def test_privacy_workflow(api, monkeypatch):
    from datetime import datetime

    from app.routers import director as routes
    from app.schemas.director import Plan
    from app.schemas.privacy import ExportGrant
    from app.services import director
    from app.services.approvals import approved_revision, authorized_tools, export_allowed
    from app.tasks import director as tasks

    c, headers = api
    owner = uuid4()
    user, foreign = headers(sub=str(owner)), headers()

    def project():
        return c.post(
            "projects", headers=user, json=dict(title="DEV FIXTURE", mode="express", language="en")
        ).json()["id"]

    p = project()
    base = f"projects/{p}"
    path = base + "/privacy"
    original = "🪶 My name is Alex Smith, mail dev@example.invalid or @tester"
    draft = dict(format="post", language="en", body=dict(text=original), asset_ids=[])
    r = c.post(base + "/revisions", headers=user, json=dict(parent_id=None, draft=draft)).json()[
        "id"
    ]

    def read():
        return c.get(path, headers=user).json()

    def change(s, action, code=200, **extra):
        response = c.post(
            path,
            headers=user,
            json=dict(action=action, revision_id=s["revision_id"], version=s["version"], **extra),
        )
        assert response.status_code == code, response.text
        return response.json()

    assert c.get(path, headers=foreign).status_code == 404
    assert (
        c.post(
            path, headers=foreign, json=dict(action="scan", revision_id=r, version=1)
        ).status_code
        == 404
    )
    s = read()
    sibling = project()
    assert (
        c.post(
            f"projects/{sibling}/privacy",
            headers=user,
            json=dict(action="scan", revision_id=r, version=0),
        ).status_code
        == 409
    )
    s = change(s, "configure", settings=dict(identity="pseudonymous"))
    assert read()["settings"]["identity"] == "pseudonymous"
    s = change(s, "scan")
    assert len(s["findings"]) == 3 and s["findings"][0]["suggestion"] == "[alias]"
    rid = s["review_id"]
    change(s, "approve", 409, review_id=rid, confirm=True)
    choices = [
        dict(id=f["id"], choice=a)
        for f, a in zip(s["findings"], ["custom", "accept", "reject"], strict=True)
    ]
    choices[0]["replacement"] = "Sky"
    change(s, "review", 409, review_id=str(uuid4()), decisions=choices)
    out = change(s, "review", review_id=rid, decisions=choices)
    text = "🪶 My name is Sky, mail [email] or @tester"
    assert out["revision"]["draft"]["body"]["text"] == text
    assert out["revision"]["parent_id"] == r and not out["reviewed"]
    assert c.get(base + "/revisions/" + r, headers=user).json()["draft"] == draft
    change(s, "review", 409, review_id=rid, decisions=choices)
    s = change(out, "scan")
    rid = s["review_id"]
    choices = [dict(id=f["id"], choice="unresolved") for f in s["findings"]]
    change(s, "review", 422, review_id=rid, decisions=choices)
    reviewed = change(s, "review", review_id=rid, decisions=choices, acknowledge=True)
    change(reviewed, "approve", 409, review_id=rid, confirm=False)
    s = change(reviewed, "approve", review_id=rid, confirm=True)
    assert s["approved_at"] and not s["export_ready"]
    args = dict(owner_id=owner, project_id=UUID(p), revision_id=UUID(s["revision_id"]))
    step = Plan(steps=[dict(op="narrate", language="en")]).steps[0]
    gate = authorized_tools(director.Registry(), owner).approved
    assert gate(UUID(p), args["revision_id"], step)
    with Session() as db:
        projection = approved_revision(db, **args)
        assert projection.content_approved_at == datetime.fromisoformat(s["approved_at"])
        assert [(x.segment_id, x.text) for x in projection.segments] == [("body.text", text)]
        grant = ExportGrant(
            **args,
            approval_id=s["approval_id"],
            review_id=rid,
            output_id=uuid4(),
            asset_hashes={uuid4(): "a" * 64},
            authorized_at=projection.content_approved_at,
        )
        assert not export_allowed(db, owner_id=owner, grant=grant)
        # Synthetic server record, no live export authority or output route.
        authority = SimpleNamespace(verified_consent=lambda *a, **k: grant)
        assert export_allowed(db, owner_id=owner, grant=grant, authority=authority)
        altered = grant.model_copy(update={"asset_hashes": {uuid4(): "b" * 64}})
        assert not export_allowed(db, owner_id=owner, grant=altered, authority=authority)

    def revoke(req):
        change(s, "revoke", approval_id=s["approval_id"])
        return {"proposed_steps": [dict(op="draft", format="post")]}

    tools = director.Registry(
        planner=revoke, tools={"draft": lambda _: {}}, languages=frozenset({"en"}), fixture=True
    )
    monkeypatch.setattr(director, "registry", tools)
    monkeypatch.setattr(routes, "dispatch_director", lambda row: None)
    job = c.post(
        base + "/messages",
        headers=user | {"Idempotency-Key": "privacy"},
        json=dict(language="en", text="DEV FIXTURE", base_revision_id=s["revision_id"]),
    ).json()
    tasks.run(UUID(job["id"]), tools)
    status = c.get("jobs/" + job["id"], headers=user).json()
    assert status["error"]["code"] == "stale_review" and not status["result"]
    assert not gate(UUID(p), args["revision_id"], step)
    s = change(read(), "approve", review_id=rid, confirm=True)
    assert s["approval_id"] != str(grant.approval_id)
    with Session() as db:
        assert not export_allowed(db, owner_id=owner, grant=grant, authority=authority)
    assert (
        c.post(
            base + "/revisions/" + r + "/restore",
            headers=user,
            json=dict(parent_id=s["revision_id"]),
        ).status_code
        == 201
    )
    assert read()["stale"] and not read()["approval_id"]
    blocked = c.post(
        base + "/messages",
        headers=user | {"Idempotency-Key": "restored"},
        json=dict(language="en", text="DEV FIXTURE", base_revision_id=read()["revision_id"]),
    )
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "review_required"
    assert not gate(UUID(p), args["revision_id"], step)
    assert c.delete(base, headers=user).status_code == 204
    assert c.get(path, headers=user).status_code == 404
    change(s, "scan", 404)


def test_approval_edit_race(api):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    c, headers = api
    user = headers()
    p = c.post(
        "projects", headers=user, json=dict(title="DEV FIXTURE", mode="perform", language="en")
    ).json()["id"]
    path = f"projects/{p}/privacy"
    revisions = f"projects/{p}/revisions"
    draft = dict(format="post", language="en", body=dict(text="DEV FIXTURE"), asset_ids=[])
    r = c.post(revisions, headers=user, json=dict(parent_id=None, draft=draft)).json()["id"]
    s = c.get(path, headers=user).json()
    for action, fields in [("configure", {"settings": {"enabled": False}}), ("scan", {})]:
        s = c.post(
            path,
            headers=user,
            json=dict(action=action, revision_id=r, version=s["version"], **fields),
        ).json()
    review = dict(
        action="review", revision_id=r, version=s["version"], review_id=s["review_id"], decisions=[]
    )
    assert c.post(path, headers=user, json=review).status_code == 409
    s = c.post(path, headers=user, json=review | {"acknowledge": True}).json()
    barrier = Barrier(2)

    def send(url, data):
        barrier.wait(timeout=5)
        return c.post(url, headers=user, json=data).status_code

    with ThreadPoolExecutor(2) as pool:
        a = pool.submit(
            send,
            path,
            dict(
                action="approve",
                revision_id=r,
                version=s["version"],
                review_id=s["review_id"],
                confirm=True,
            ),
        )
        b = pool.submit(send, revisions, dict(parent_id=r, draft=draft))
        assert b.result() == 201 and a.result() in (200, 409)
    end = c.get(path, headers=user).json()
    assert end["revision_id"] != r and not end["approved_at"] and not end["reviewed"]


@pytest.fixture
def approved_export(api):
    c, headers = api
    user, other = headers(), headers()
    p = c.post(
        "projects", headers=user, json=dict(title="DEV FIXTURE", mode="express", language="hi")
    ).json()["id"]
    base = "projects/" + p
    text = "मेरी कहानी आज शुरू होती है।"
    draft = dict(format="post", language="hi", body=dict(text=text), asset_ids=[])
    r = c.post(base + "/revisions", headers=user, json=dict(parent_id=None, draft=draft)).json()[
        "id"
    ]
    path = base + "/privacy"
    s = c.get(path, headers=user).json()
    for op in ("scan", "review", "approve"):
        extra = {} if op == "scan" else dict(review_id=s["review_id"])
        if op == "review":
            extra["decisions"] = []
        if op == "approve":
            extra["confirm"] = True
        s = c.post(
            path, headers=user, json=dict(action=op, revision_id=r, version=s["version"], **extra)
        ).json()
    payload = dict(operation="render", revision_id=r, approval_id=s["approval_id"], format="text")

    def enqueue(key="test", **changes):
        return c.post(
            base + "/jobs", headers=user | {"Idempotency-Key": key}, json=payload | changes
        )

    return SimpleNamespace(
        c=c,
        user=user,
        other=other,
        p=p,
        base=base,
        text=text,
        draft=draft,
        r=r,
        s=s,
        enqueue=enqueue,
        payload=payload,
    )


def test_private_text(approved_export):
    from hashlib import sha256
    from io import BytesIO

    from app.services.storage import store
    from app.tasks.render import render_job

    t = approved_export
    c = t.c
    job = t.enqueue().json()
    assert t.enqueue().json()["id"] == job["id"]
    assert t.enqueue("another").json()["id"] == job["id"]
    for _ in range(120):
        state = c.get("jobs/" + job["id"], headers=t.user).json()
        if state["status"] == "succeeded":
            break
        time.sleep(0.1)
    assert state["status"] == "succeeded", state
    assert not render_job(UUID(job["id"]))
    assert c.post("jobs/" + job["id"] + "/retry", headers=t.user).status_code == 409
    (out,) = c.get(t.base + "/outputs", headers=t.user).json()["outputs"]
    assert out["sha256"] == sha256(t.text.encode()).hexdigest()
    assert c.get(t.base + "/outputs", headers=t.other).status_code == 404
    asset = "assets/" + out["asset_id"]
    url = asset + "/download?revision_id=" + t.r
    assert c.get(asset + "/preview", headers=t.user).status_code == 404
    assert c.get(url, headers=t.user).status_code == 403
    assert c.get(url, headers=t.other).status_code == 404
    assert c.get(asset + "/download?revision_id=" + str(uuid4()), headers=t.user).status_code == 409
    original = c.post(
        t.base + "/assets", headers=t.user, files={"file": ("x", b"DEV FIXTURE", "audio/wav")}
    ).json()
    assert (
        c.get(
            "assets/" + original["id"] + "/download?revision_id=" + t.r, headers=t.user
        ).status_code
        == 404
    )
    path = "revisions/" + t.r + "/approve-export"
    body = dict(
        output_id=out["id"], asset_ids=[out["asset_id"]], sha256=out["sha256"], confirm=True
    )
    assert c.post(path, headers=t.other, json=body).status_code == 404
    assert c.post(path, headers=t.user, json=body | {"sha256": "a" * 64}).status_code == 409
    assert c.post(path, headers=t.user, json=body).status_code == 204
    assert c.get(t.base + "/drafts/current", headers=t.user).json()["export_asset_ids"] == [
        out["asset_id"]
    ]
    assert c.get(t.base + "/privacy", headers=t.user).json()["export_ready"]
    response = c.get(url, headers=t.user)
    assert response.content == t.text.encode() and response.headers["content-language"] == "hi"
    cid = c.get(t.base + "/outputs", headers=t.user).json()["outputs"][0]["consent_id"]
    assert (
        c.post(path, headers=t.user, json=body | dict(confirm=False, consent_id=cid)).status_code
        == 204
    )
    assert c.get(url, headers=t.user).status_code == 403
    assert c.post(path, headers=t.user, json=body).status_code == 204
    with Session() as db:
        key = db.get(Asset, UUID(out["asset_id"])).object_key
    store.put(key, BytesIO(b"x" * len(t.text.encode())))
    assert c.get(url, headers=t.user).status_code == 409
    store.put(key, BytesIO(t.text.encode()))
    assert (
        c.post(
            t.base + "/privacy",
            headers=t.user,
            json=dict(
                action="revoke",
                revision_id=t.r,
                approval_id=t.s["approval_id"],
                version=t.s["version"],
            ),
        ).status_code
        == 200
    )
    assert c.get(url, headers=t.user).status_code == 409
    assert (
        c.post(
            t.base + "/revisions", headers=t.user, json=dict(parent_id=t.r, draft=t.draft)
        ).status_code
        == 201
    )
    assert c.get(url, headers=t.user).status_code == 409


def test_render_recovery(approved_export, monkeypatch):
    from datetime import UTC, datetime, timedelta

    from app.routers import platform
    from app.services.storage import store
    from app.tasks import render
    from app.tasks.leases import claim
    from botocore.exceptions import ClientError

    t = approved_export
    monkeypatch.setattr(platform, "dispatch_render", lambda row: None)
    jid = UUID(t.enqueue().json()["id"])
    with Session.begin() as db:
        row = claim(db, jid, uuid4(), operations=("render",))
        row.lease_until_at = datetime.now(UTC) - timedelta(seconds=1)
    seen = []
    monkeypatch.setattr(worker, "dispatch_render", lambda job: seen.append(job.id))
    worker.recover.run()
    assert jid in seen
    put = store.put
    uploaded = []

    def fail(key, stream):
        put(key, stream)
        uploaded.append(key)
        if key.startswith("outputs/"):
            raise OSError("DEV FIXTURE")

    monkeypatch.setattr(store, "put", fail)
    assert render.render_job(jid)
    assert len(uploaded) == 2
    for key in uploaded:
        with pytest.raises(ClientError):
            list(store.read(key))
    monkeypatch.setattr(store, "put", put)
    assert not render.render_job(jid)
    with Session() as db:
        row = db.get(Job, jid)
        assert row.status == "succeeded" and row.attempts == 3


def test_render_fences(approved_export, monkeypatch):
    from datetime import UTC, datetime, timedelta

    from app.media import faceless
    from app.routers import platform
    from app.services import director
    from app.services.storage import store
    from app.tasks import render
    from botocore.exceptions import ClientError

    t = approved_export
    options = dict(format="faceless", fixture="hi", captions_reviewed=True)
    assert t.enqueue(**options).status_code == 404
    monkeypatch.setattr(director, "registry", director.Registry(fixture=True))
    monkeypatch.setattr(platform, "dispatch_render", lambda row: None)
    assert t.enqueue(**(options | dict(captions_reviewed=False))).status_code == 422
    assert t.enqueue(**(options | dict(fixture="en"))).status_code == 404
    jid = UUID(t.enqueue(**options).json()["id"])
    original = faceless.subprocess.Popen
    processes = []

    def launch(*args, **kwargs):
        proc = original(*args, **kwargs)
        processes.append(proc)
        t.c.post(f"jobs/{jid}/cancel", headers=t.user)
        return proc

    monkeypatch.setattr(faceless.subprocess, "Popen", launch)
    render.render_job(jid)
    assert processes and all(proc.poll() is not None for proc in processes)
    assert t.c.get(f"jobs/{jid}", headers=t.user).json()["status"] == "cancelled"
    monkeypatch.setattr(faceless.subprocess, "Popen", original)
    jid = UUID(t.enqueue("late").json()["id"])
    keys = []
    put = store.put

    def expire(k, stream):
        put(k, stream)
        keys.append(k)
        if k.startswith("outputs/"):
            with Session.begin() as db:
                db.get(Job, jid).lease_until_at = datetime.now(UTC) - timedelta(seconds=1)

    monkeypatch.setattr(store, "put", expire)
    assert not render.render_job(jid)
    assert len(keys) == 2
    for key in keys:
        with pytest.raises(ClientError):
            list(store.read(key))
    assert not t.c.get(t.base + "/outputs", headers=t.user).json()["outputs"]
    t.c.post(f"jobs/{jid}/cancel", headers=t.user)


def test_narration_handoff(approved_export, monkeypatch):
    from dataclasses import replace

    from app.media import faceless
    from app.routers import platform
    from app.services import director
    from app.services.staging import StagingDenied
    from app.tasks import leases, render

    t = approved_export
    monkeypatch.setattr(director, "registry", director.Registry(fixture=True))
    monkeypatch.setattr(platform, "dispatch_render", lambda row: None)
    n, audio = faceless.sample("hi", "hi")
    p, jid, token = UUID(t.p), uuid4(), uuid4()
    with Session.begin() as db:
        from app.models.platform import Project

        uid = db.get(Project, p).owner_id
        db.add(
            Job(
                id=jid,
                project_id=p,
                operation="narrate",
                idempotency_key="DEV FIXTURE",
                input=dict(owner=str(uid), revision_id=t.r, approval_id=t.s["approval_id"]),
            )
        )
        db.flush()
        leases.claim(db, jid, token, operations=("narrate",))
    with render.narration_output(
        owner_id=uid,
        project_id=p,
        job_id=jid,
        lease_token=token,
        approved=lambda j, r: j == jid and str(r) == t.r,
        fixture=True,
    ) as (writer, promote):
        item = writer.stage(project_id=p, data=audio, mime="audio/wav", filename_hint="../ignored")
        with pytest.raises(StagingDenied):
            promote(replace(item, staging_handle=str(uuid4())), language="hi", captions=n.captions)
        aid = promote(item, language="hi", captions=n.captions)
    assert t.c.get(t.base + "/outputs/audio/" + str(aid), headers=t.user).content[:4] == b"RIFF"
    req = dict(format="faceless", narration_asset_id=str(aid), captions_reviewed=True)
    assert t.enqueue(**(req | dict(narration_asset_id=item.staging_handle))).status_code == 404
    key = UUID(t.enqueue(**req).json()["id"])
    claim = render.claim
    from datetime import UTC, datetime, timedelta

    def short(*args, **kwargs):
        row = claim(*args, **kwargs)
        row.lease_until_at = datetime.now(UTC) + timedelta(seconds=2)
        return row

    monkeypatch.setattr(render, "claim", short)
    encode = faceless.render
    renewed = []

    def observe(*args, **kwargs):
        with Session() as db:
            renewed.append((db.get(Job, key).lease_until_at - datetime.now(UTC)).total_seconds())
        return encode(*args, **kwargs)

    monkeypatch.setattr(faceless, "render", observe)
    render.render_job(key)
    assert renewed[0] > 20
    (out,) = t.c.get(t.base + "/outputs", headers=t.user).json()["outputs"]
    assert out["fixture"] and out["format"] == "faceless" and out["duration_ms"] == 1997
    assert t.c.get("assets/" + out["asset_id"] + "/preview", headers=t.other).status_code == 404
    assert t.c.get("assets/" + out["asset_id"] + "/preview", headers=t.user).content[4:8] == b"ftyp"


def test_director_export_boundary(approved_export, monkeypatch):
    from app.routers import director as routes
    from app.services import director
    from app.tasks import director as tasks
    from app.tasks import render

    t = approved_export
    tools = director.Registry(
        planner=lambda _: {"proposed_steps": [{"op": "render", "format": "post"}]},
        fixture=True,
        languages=frozenset({"hi"}),
    )
    monkeypatch.setattr(director, "registry", tools)
    monkeypatch.setattr(routes, "dispatch_director", lambda _: None)
    monkeypatch.setattr(routes, "dispatch_render", lambda _: None)
    path = t.base + "/messages"
    job = t.c.post(
        path,
        headers=t.user | {"Idempotency-Key": "director"},
        json=dict(language="hi", text="DEV FIXTURE", base_revision_id=t.r),
    ).json()
    tasks.run(UUID(job["id"]), tools)
    message = t.c.get(path, headers=t.user).json()["items"][0]
    assert message["plan"]["steps"][0]["op"] == "render"

    def confirm(**data):
        return t.c.post(
            path + "/" + message["id"] + "/execute",
            headers=t.user | {"Idempotency-Key": "render-confirmation"},
            json=data,
        )

    assert confirm(confirm=True).status_code == 409
    assert confirm(confirm=True, render=t.payload, authorize=True).status_code == 422
    job = confirm(confirm=True, render=t.payload).json()
    assert job["operation"] == "render"
    render.render_job(UUID(job["id"]))
    (out,) = t.c.get(t.base + "/outputs", headers=t.user).json()["outputs"]
    assert not out["consent_id"]


def test_render_worker_restart(approved_export, monkeypatch):
    """Exit a dedicated solo worker after claiming, then recover with a fresh worker."""
    import subprocess
    import sys
    from datetime import UTC, datetime, timedelta

    from app.models.platform import Output
    from app.routers import platform
    from sqlalchemy import select

    t = approved_export
    queue = "restart_" + uuid4().hex
    monkeypatch.setattr(platform, "dispatch_render", lambda _: None)
    key = UUID(t.enqueue().json()["id"])
    # Use a unique local test queue. Leave shared workers and their queues alone.
    program = """
from app.tasks import render,worker
import os,sys
if sys.argv[2]=="exit":
    render.resolve=lambda *args:os._exit(17)
worker.celery_app.worker_main(["worker","--pool=solo","-Q",sys.argv[1],"--hostname="+sys.argv[1]+"@%h","--without-gossip","--without-mingle","--without-heartbeat"])
"""

    def start(mode):
        return subprocess.Popen(
            [sys.executable, "-c", program, queue, mode],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def send(row):
        if row.id == key:
            worker.render_task.apply_async(args=[str(key)], queue=queue)

    monkeypatch.setattr(worker, "dispatch_render", send)
    first = start("exit")
    try:
        worker.recover.run()
        assert first.wait(timeout=20) == 17
    finally:
        if first.poll() is None:
            first.terminate()
            first.wait(timeout=10)
    with Session.begin() as db:
        job = db.get(Job, key)
        assert job.status == "running" and job.attempts == 1
        job.lease_until_at = datetime.now(UTC) - timedelta(seconds=1)
    second = start("recover")
    try:
        worker.recover.run()
        for _ in range(150):
            with Session() as db:
                job = db.get(Job, key)
                if job.status == "succeeded":
                    assert job.attempts == 2
                    assert len(db.scalars(select(Output).where(Output.job_id == key)).all()) == 1
                    break
            time.sleep(0.1)
        else:
            pytest.fail("worker did not recover")
    finally:
        second.terminate()
        second.wait(timeout=10)


def approve_created(c, user, path, rev):
    state = c.get(path + "/privacy", headers=user).json()
    for op in ("scan", "review", "approve"):
        extra = {} if op == "scan" else dict(review_id=state["review_id"])
        if op == "review":
            extra["decisions"] = []
        if op == "approve":
            extra["confirm"] = True
        res = c.post(
            path + "/privacy",
            headers=user,
            json=dict(action=op, revision_id=rev, version=state["version"], **extra),
        )
        assert res.status_code == 200, res.text
        state = res.json()
    return state["approval_id"]


def test_creator_carousel(api, monkeypatch):
    from contextlib import nullcontext
    from unittest.mock import Mock

    from app.providers.sarvam.llm import SarvamLLM
    from app.services import express_runtime
    from app.tasks.creation import run_creation
    from app.tasks.render import render_job

    monkeypatch.setattr(express_runtime, "provider", lambda *_: nullcontext(Mock()))
    monkeypatch.setattr(
        SarvamLLM, "compose", lambda *args: {"slides": ["First page", "Second page"]}
    )
    monkeypatch.setattr(worker, "dispatch_creation", lambda row: None)
    from app.routers import platform

    monkeypatch.setattr(platform, "dispatch_render", lambda row: None)
    c, headers = api
    user = headers()
    p = c.post(
        "projects", headers=user, json=dict(title="DEV FIXTURE", mode="express", language="en-IN")
    ).json()["id"]
    path = "projects/" + p
    resp = c.post(
        path + "/drafts",
        headers=user | {"Idempotency-Key": "draft"},
        json=dict(
            format="carousel",
            language="en-IN",
            turn=dict(language="en-IN", text="First page. Second page."),
        ),
    )
    assert resp.status_code == 202, resp.text
    job = resp.json()["id"]
    run_creation(UUID(job))
    row = c.get("jobs/" + job, headers=user).json()
    assert row["status"] == "succeeded", row
    rev = row["result"]["revision_id"]
    approval = approve_created(c, user, path, rev)
    job = c.post(
        path + "/jobs",
        headers=user | {"Idempotency-Key": "slides"},
        json=dict(
            operation="render",
            revision_id=rev,
            approval_id=approval,
            format="carousel",
            aspect_ratio="1:1",
        ),
    ).json()["id"]
    render_job(UUID(job))
    rows = c.get(path + "/outputs", headers=user).json()["outputs"]
    assert sorted(x["slide_index"] for x in rows) == [1, 2]
    o = rows[0]
    response = c.post(
        "revisions/" + rev + "/approve-export",
        headers=user,
        json=dict(output_id=o["id"], asset_ids=[o["asset_id"]], sha256=o["sha256"], confirm=True),
    )
    assert response.status_code == 204
    for item, status in zip(rows, [200, 403], strict=True):
        assert (
            c.get(
                "assets/" + item["asset_id"] + "/download?revision_id=" + rev, headers=user
            ).status_code
            == status
        )


def test_creator_perform(api, monkeypatch, tmp_path):
    import subprocess
    from pathlib import Path

    from app.routers import platform
    from app.tasks.creation import run_creation
    from app.tasks.render import render_job

    monkeypatch.setattr(worker, "dispatch_creation", lambda row: None)
    monkeypatch.setattr(platform, "dispatch_render", lambda row: None)
    c, headers = api
    user, other = headers(), headers()
    p = c.post(
        "projects", headers=user, json=dict(title="DEV FIXTURE", mode="perform", language="en-IN")
    ).json()["id"]
    path = "projects/" + p
    a = c.post(
        path + "/assets",
        headers=user,
        files={"file": ("voice.wav", Path("app/media/fixtures/en.wav").read_bytes(), "audio/wav")},
    ).json()["id"]
    data = dict(
        parent_id=None, tracks=[dict(asset_id=a, role="vocal")], enhance=True, aspect_ratio="1:1"
    )
    resp = c.post(path + "/performance", headers=user | {"Idempotency-Key": "mix"}, json=data)
    assert resp.status_code == 202, resp.text
    key = resp.json()["id"]
    run_creation(UUID(key))
    result = c.get("jobs/" + key, headers=user).json()
    assert result["status"] == "succeeded", result["error"]
    url = path + "/performance/" + key
    assert c.get(url + "/preview", headers=other).status_code == 404
    assert c.get(url + "/preview", headers=user).content[4:8] == b"ftyp"
    cue = dict(start_ms=0, end_ms=450, text="Hello", language="en-IN")
    resp = c.post(url + "/review", headers=user, json=dict(captions=[cue], confirm=True))
    assert resp.status_code == 200, resp.text
    rev = resp.json()["id"]
    approval = approve_created(c, user, path, rev)
    job = c.post(
        path + "/jobs",
        headers=user | {"Idempotency-Key": "final"},
        json=dict(operation="render", revision_id=rev, approval_id=approval, format="performance"),
    ).json()["id"]
    render_job(UUID(job))
    o = c.get(path + "/outputs", headers=user).json()["outputs"][0]
    download = "assets/" + o["asset_id"] + "/download?revision_id=" + rev
    assert c.get(download, headers=user).status_code == 403
    assert (
        c.post(
            "revisions/" + rev + "/approve-export",
            headers=user,
            json=dict(
                output_id=o["id"], asset_ids=[o["asset_id"]], sha256=o["sha256"], confirm=True
            ),
        ).status_code
        == 204
    )
    video = tmp_path / "test.mp4"
    video.write_bytes(c.get(download, headers=user).content)
    subprocess.run(
        ["ffmpeg", "-v", "error", "-xerror", "-i", str(video), "-f", "null", "-"], check=True
    )


def test_creator_voice_profile(api, monkeypatch):
    from contextlib import nullcontext
    from pathlib import Path
    from unittest.mock import Mock

    from app.providers.sarvam.stt import SaarasSTT
    from app.services import express_runtime
    from app.tasks.creation import run_creation

    monkeypatch.setattr(express_runtime, "provider", lambda *_: nullcontext(Mock()))
    monkeypatch.setattr(SaarasSTT, "transcribe", lambda *_: dict(transcript="Synthetic speech"))
    monkeypatch.setattr(worker, "dispatch_creation", lambda row: None)
    c, headers = api
    user, other = headers(), headers()
    prefs = dict(
        tone="Friendly", vocabulary=[], languages=["en-IN"], storytelling="", learning_consent=True
    )
    assert c.put("profile?expected=unset", headers=user, json=prefs).status_code == 200
    assert c.get("profile", headers=user).json() == prefs
    assert c.get("profile", headers=other).status_code == 404
    assert c.delete("profile", headers=user).status_code == 204
    p = c.post(
        "projects", headers=user, json=dict(title="DEV FIXTURE", mode="express", language="en-IN")
    ).json()["id"]
    path = "projects/" + p
    a = c.post(
        path + "/assets",
        headers=user,
        files={"file": ("voice.wav", Path("app/media/fixtures/en.wav").read_bytes(), "audio/wav")},
    ).json()["id"]
    for route, body in [
        ("/jobs", dict(operation="inspect")),
        ("/transcripts", dict(language="en-IN")),
    ]:
        h = user | {"Idempotency-Key": route}
        resp = c.post(path + route, headers=h, json=body | dict(asset_id=a))
        assert resp.status_code == 202, resp.text
        key = resp.json()["id"]
        run_creation(UUID(key))
        job = c.get("jobs/" + key, headers=user).json()
        assert job["status"] == "succeeded", job["error"]
        assert c.get("jobs/" + key, headers=other).status_code == 404
        assert c.post(path + route, headers=h, json=body | dict(asset_id=a)).status_code == 202
    assert job["result"]["transcript"] == "Synthetic speech"


def test_registered_localisation_boundary(approved_export):
    from unittest.mock import Mock

    from app.models.platform import Project
    from app.schemas.discover import DiscoverJobView, LocaliseRequest
    from app.services.dispatch import DiscoverJobDispatcher, approved_input, save_translation
    from app.services.multilingual import LocalisedRevisionDraft, Segment
    from app.tasks.leases import claim
    from app.tasks.registration import TaskRegistry

    t = approved_export
    p = UUID(t.p)
    registry = TaskRegistry()
    task = Mock()
    task.name = "discover.localise"
    registry.register("localise", task=task, request=LocaliseRequest)
    with Session() as db:
        uid = db.get(Project, p).owner_id
        dispatch = DiscoverJobDispatcher(
            db, owner_id=uid, registry=registry, view_type=DiscoverJobView
        )
        args = dict(
            actor_id=uid,
            project_id=p,
            idempotency_key="localise",
            payload=LocaliseRequest(revision_id=t.r, target_language="en"),
        )
        job = dispatch.enqueue_localise(**args)
        task.apply_async.assert_called_once_with(args=[str(job.id)], queue="interactive")
    token = uuid4()
    with Session.begin() as db:
        claim(db, job.id, token, operations=("localise",))
    with Session.begin() as db:
        base = approved_input(db, job.id, token)
        assert base.content_approved_at
        rev = save_translation(
            db,
            job.id,
            token,
            LocalisedRevisionDraft(
                base.revision_id, p, "hi", "en", (Segment("body.text", "DEV FIXTURE"),)
            ),
        )
    with Session() as db:
        replay = DiscoverJobDispatcher(
            db, owner_id=uid, registry=registry, view_type=DiscoverJobView
        ).enqueue_localise(**args)
        assert replay.result.revision_id == rev
    assert not t.c.get(t.base + "/privacy", headers=t.user).json()["approval_id"]


def test_creator_video_mix(api, monkeypatch, tmp_path):
    import subprocess
    from contextlib import nullcontext
    from pathlib import Path
    from unittest.mock import Mock

    from app.providers.sarvam.stt import SaarasSTT
    from app.services import express_runtime
    from app.tasks.creation import run_creation

    monkeypatch.setattr(express_runtime, "provider", lambda *_: nullcontext(Mock()))
    monkeypatch.setattr("app.tasks.performance.provider", lambda *_: nullcontext(Mock()))
    monkeypatch.setattr(
        SaarasSTT,
        "transcribe",
        lambda *_: dict(
            transcript="Synthetic speech",
            segments=[dict(start_ms=100, end_ms=500, text="Synthetic speech")],
        ),
    )
    monkeypatch.setattr(worker, "dispatch_creation", lambda row: None)
    c, headers = api
    user, other = headers(), headers()

    def create(h):
        return (
            "projects/"
            + c.post(
                "projects",
                headers=h,
                json=dict(title="DEV FIXTURE", mode="perform", language="en-IN"),
            ).json()["id"]
        )

    base = create(user)
    video = tmp_path / "test.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=blue:size=320x240:duration=2",
            "-c:v",
            "libx264",
            str(video),
        ],
        check=True,
    )

    def upload(path, mime):
        return c.post(
            base + "/assets", headers=user, files={"file": (path.name, path.read_bytes(), mime)}
        ).json()["id"]

    tracks = [
        dict(asset_id=upload(video, "video/mp4"), role="video"),
        dict(asset_id=upload(Path("app/media/fixtures/en.wav"), "audio/wav"), role="vocal"),
    ]
    payload = dict(
        parent_id=None,
        tracks=tracks,
        aspect_ratio="4:5",
        offset_ms=0,
        enhance=True,
        transcribe=True,
    )

    def enqueue(p, h, k):
        return c.post(p + "/performance", headers=h | {"Idempotency-Key": k}, json=payload)

    assert enqueue(create(other), other, "external").status_code == 404
    jid = enqueue(base, user, "cancel").json()["id"]
    c.post("jobs/" + jid + "/cancel", headers=user)
    run_creation(UUID(jid))
    assert c.get("jobs/" + jid, headers=user).json()["status"] == "cancelled"
    key = enqueue(base, user, "retry").json()["id"]
    run_creation(UUID(key))
    run_creation(UUID(key))
    result = c.get("jobs/" + key, headers=user).json()
    assert result["status"] == "succeeded", result["error"]
    assert result["result"]["performance"]["transcript"]["cues"][0]["start_ms"] == 100


@pytest.mark.skipif(os.getenv("UNMUTE_LIVE") != "1", reason="Opt-in paid Sarvam calls")
def test_live_discover(api, monkeypatch):
    """Synthetic story and signed test identities. Requires a separate real worker."""
    from app.core.config import Settings
    from app.providers.sarvam.client import SarvamClient
    from app.providers.sarvam.tts import SarvamNarrator

    monkeypatch.setattr(auth.settings, "sarvam_api_key", Settings().sarvam_api_key)
    c, headers = api
    user, other = headers(), headers()
    p = c.post(
        "projects",
        headers=user,
        json=dict(title="Live synthetic", mode="discover", language="en-IN"),
    ).json()["id"]
    path = "projects/" + p

    def submit(endpoint, **fields):
        response = c.post(
            path + endpoint, headers=user | {"Idempotency-Key": str(uuid4())}, json=fields
        )
        assert response.status_code == 202, (endpoint, response.status_code)
        url = "jobs/" + response.json()["id"]
        assert c.get(url, headers=other).status_code == 404
        for _ in range(120):
            job = c.get(url, headers=user).json()
            if job["status"] == "succeeded":
                return job["result"]
            if job["status"] in ("failed", "cancelled"):
                pytest.fail(f"{endpoint} {job.get('error', {}).get('code')}")
            time.sleep(1)
        pytest.fail(endpoint + " timeout")

    story = "Last Sunday I planted a mango tree with my family in the garden."
    client = SarvamClient(key=auth.settings.sarvam_api_key)
    try:
        audio = SarvamNarrator(client).narrate(story, "en-IN", "shubh")["audio_bytes"]
    finally:
        client.close()
    asset = c.post(
        path + "/assets", headers=user, files={"file": ("voice.wav", audio, "audio/wav")}
    ).json()["id"]
    submit("/jobs", operation="inspect", asset_id=asset)
    submit("/interview", asset_id=asset, language="en-IN")
    assert len(c.get(path + "/discover/messages", headers=user).json()["items"]) == 2
    draft = dict(format="post", language="en-IN", body=dict(text=story), asset_ids=[])
    rev = c.post(path + "/revisions", headers=user, json=dict(parent_id=None, draft=draft)).json()[
        "id"
    ]
    approve_created(c, user, path, rev)
    translated = submit("/localise", revision_id=rev, target_language="hi-IN")["revision_id"]
    approval = approve_created(c, user, path, translated)
    aid = submit("/narration", revision_id=translated, voice="shubh")["asset_ids"][0]
    assert c.get(path + "/outputs/audio/" + aid, headers=user).content.startswith(b"RIFF")
    assert c.get(path + "/outputs/audio/" + aid, headers=other).status_code == 404
    assert approval
    idea = c.post(
        "ideas",
        headers=user,
        json=dict(project_id=p, title="Garden", story=story, language="en-IN"),
    ).json()
    idea_url = "ideas/" + idea["id"]
    assert c.get(idea_url, headers=other).status_code == 404
    target = c.post(
        "projects",
        headers=user,
        json=dict(title="Synthetic post", mode="express", language="en-IN"),
    ).json()["id"]
    assert (
        c.post(idea_url + "/handoff", headers=user, json=dict(target_project_id=target)).status_code
        == 200
    )
    path = "projects/" + target
    result = submit(
        "/drafts?expected_version=" + str(idea["version"]),
        idea_id=idea["id"],
        format="post",
        language="en-IN",
    )
    assert result["revision_id"]
    submit(
        "/messages",
        text="Draft a short post about planting a mango tree with my family.",
        language="en-IN",
        base_revision_id=result["revision_id"],
    )
    proposal = c.get(path + "/messages", headers=user).json()["items"][0]
    assert proposal["plan"]["steps"] == [dict(op="draft", format="post")]
    submit("/messages/" + proposal["id"] + "/execute", confirm=True)
    assert c.get(path + "/messages", headers=user).json()["items"][0]["draft"]
