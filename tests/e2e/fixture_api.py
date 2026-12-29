"""Test-only API process. No production imports this module."""

import os
from types import SimpleNamespace

import jwt
import uvicorn
from app.core import auth
from app.main import app

if __name__ == "__main__":
    from director_fixture import install

    install()
    config = auth.settings
    if (
        [(h["host"], h["port"]) for h in config.database_url.hosts()] != [("127.0.0.1", 15432)]
        or config.database_url.path != "/unmute"
        or config.supabase_jwt_issuer != "https://fixture.invalid/auth/v1"
        or config.redis_url.host != "127.0.0.1"
        or config.s3_endpoint_url.host != "127.0.0.1"
    ):
        raise SystemExit("DEV FIXTURE requires isolated local services")
    public = jwt.PyJWK.from_json(os.environ["FIXTURE_PUBLIC_KEY"])
    auth.keys = SimpleNamespace(get_signing_key_from_jwt=lambda token: public)
    uvicorn.run(app, host="127.0.0.1", port=8014, access_log=False)
