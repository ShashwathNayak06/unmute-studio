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
