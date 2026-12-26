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
