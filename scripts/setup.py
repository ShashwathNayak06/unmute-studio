"""Create local-only development settings without replacing existing files."""

import secrets
from pathlib import Path

pg, redis = [secrets.token_hex(24) for _ in range(2)]
values = dict(
    POSTGRES_PASSWORD=pg,
    REDIS_PASSWORD=redis,
    DATABASE_URL=f"postgresql+psycopg://unmute:{pg}@127.0.0.1:15432/unmute",
    REDIS_URL=f"redis://:{redis}@127.0.0.1:16379/0",
    S3_ACCESS_KEY_ID="test",
    S3_SECRET_ACCESS_KEY="test",
)
env = Path(".env")
if not env.exists():
    env.touch(mode=0o600, exist_ok=False)
    env.write_text(
        "".join(
            f"{line}{values.get(line.rstrip('='), '')}\n"
            for line in Path(".env.example").read_text().splitlines()
        )
    )
