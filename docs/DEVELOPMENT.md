# Local development · Core Studio

Use a POSIX shell, Make, Python 3.14 with venv and pip, Node.js 24+ with npm, and Docker Compose v2 or newer. The tested host used Python 3.14.10, Node 26.15.1 and npm 12.2.3. Keep the working directory at repository root. Use a clean local checkout.

## First run

```sh
make setup
make infra
make migrate
```

Setup generates an ignored root .env only if absent, creates .venv and installs pinned requirements and npm dependencies. If using uv instead, run python3.14 scripts/setup.py, uv venv --python 3.14, uv pip install -r apps/api/requirements.txt and npm ci inside apps/web for the last command only. Avoid replacing credentials after a volume has initialised.

Compose binds PostgreSQL on 15432, Redis on 16379 and Floci S3 on 19000 to loopback. The storage bootstrap provisions a local bucket only. Use synthetic fixtures only. The emulator has well-known test credentials and is unsuitable for sensitive content. Run the following in separate terminals.

```sh
make api
make worker
make beat
make web
```

Run one beat scheduler for periodic recovery. Ordinary ping delivery works with the worker alone. Open http://localhost:3000 and http://localhost:8000/docs. The authenticated sidebar polls /api/v1/health/ready. Liveness checks the API process only. Readiness checks the jobs table, broker and bucket. It does not certify the worker or external providers.

After pulling Phase 2B, run `make migrate` before starting the API or worker. Open an owned project in Studio, save a draft and reload. To check concurrency, open two tabs at the same version and save different edits. The second tab should offer comparison before a retry. See [revision storage](DATABASE.md#phase-2b-storage) before any database rollback.

## Environment

- Root .env supplies DATABASE_URL (postgresql+psycopg), REDIS_URL, POSTGRES_PASSWORD, REDIS_PASSWORD, WEB_ORIGIN, S3_ENDPOINT_URL, S3_REGION, S3_BUCKET, S3_ACCESS_KEY_ID and S3_SECRET_ACCESS_KEY. Keep URLs consistent with Compose credentials. Preserve all positive upload, duration, pixel, timeout and concurrency settings from .env.example. Only the upload limit is applied to incoming files in this phase.
- For real authentication, use an asymmetric Supabase project. Set SUPABASE_JWT_ISSUER to the project URL plus /auth/v1, SUPABASE_JWKS_URL to the issuer plus /.well-known/jwks.json and SUPABASE_JWT_AUDIENCE to authenticated. Use an existing email/password account. No service role key is required.
- Copy apps/web/.env.example to apps/web/.env.local for custom NEXT_PUBLIC_API_URL or the Supabase project URL and publishable key. Never copy server settings into the web directory. Restart after configuration changes. Public values are bundled at build time.
- SARVAM_API_KEY stays server-side and is optional for setup. Leave model choices unset until adapter owners verify them. Read [provider guidance](SARVAM.md).
- Without public Supabase configuration, the shell displays a configuration notice. Protected endpoints reject anonymous calls and signed verification stays unavailable. There is no development auth bypass.

### Credential setup and verification

1. Run make setup once. Keep root .env private (mode 600 on Unix). Copy apps/web/.env.example to apps/web/.env.local only if the destination is absent. Next reads the web file. Public entries in the root example alone do not configure Next.
2. From one Supabase development project, use its HTTPS project URL and [publishable key](https://supabase.com/docs/guides/api/api-keys) in the web file. Use the same project for the following settings. Substitute the project reference locally.

```dotenv
# apps/web/.env.local
NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1
NEXT_PUBLIC_SUPABASE_URL=https://pqqzzqlolnjudmwhshbt.supabase.co
NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=sb_publishable_WHy6_TnjbutKw8W5JwYadA_CoGXJfNe
```

```dotenv
# Root .env only
WEB_ORIGIN=http://localhost:3000
SUPABASE_JWT_ISSUER=https://pqqzzqlolnjudmwhshbt.supabase.co/auth/v1
SUPABASE_JWKS_URL=https://pqqzzqlolnjudmwhshbt.supabase.co/auth/v1/.well-known/jwks.json
SUPABASE_JWT_AUDIENCE=authenticated
SARVAM_API_KEY=<server-only-development-key>
```

3. Confirm [asymmetric signing and JWKS](https://supabase.com/docs/guides/auth/jwts) with the project administrator. The verifier accepts ES256 or RS256. Never copy a signing secret, private key, service role or secret API key into the browser. Allow the exact frontend return URLs http://localhost:3000/login and http://localhost:3000/reset-password in the existing Supabase project and add the equivalent HTTPS URLs for each deployed origin. Keep confirmation enabled. Restart API and web. Register at /register, follow the confirmation email and sign in at /login. Session verification calls /me automatically. Use /forgot-password to test the reset email and /reset-password callback. Test owner isolation with a second account. Do not log bearer tokens.
4. Obtain the Sarvam key through the team's secret manager or provider dashboard. The [server transport](SARVAM.md) supplies the subscription header. Never prefix it with NEXT_PUBLIC_, pass it as a web build argument or paste it into a PR. Leave unset for offline tests. Restart API and worker after changing it. make test checks mocks only. Live usage requires separate authorisation and verified adapter settings.
5. Store deployment secrets in the runtime secret manager. Rotate exposed keys immediately. Before staging, run git check-ignore .env apps/web/.env.local, review git status --short -uall and inspect the staged diff locally. Never force-add ignored files.

## Checks and troubleshooting

```sh
make lint
make test
make integration
make build
(cd apps/web && npx playwright install chromium)
node tests/e2e/foundation.mjs
docker compose --env-file .env -f infra/compose.yaml config -q
```

Integration needs migrated local services and the worker. For browser checks keep infrastructure running, stop any Next dev process in this checkout and leave 3014 and 8014 free. The test launches temporary web and API processes with a mock identity provider. Set CHROMIUM_PATH to use an existing executable. Format with .venv/bin/ruff format --config apps/api/pyproject.toml apps/api scripts and npm run format in apps/web.

If stale TypeScript errors mention the removed dynamic route, stop the dev server, move apps/web/.next outside the checkout and rebuild. Never edit generated route declarations.

For 401 check the issuer, audience, time and session. For 503 check migrations, bucket and Redis settings. For queued jobs check the interactive queue, beat and worker logs. Stop native processes with Ctrl+C and use docker compose --env-file .env -f infra/compose.yaml stop to preserve volumes.

Shashwath coordinates Alembic changes. Activate .venv and run alembic revision --autogenerate -m "description" in apps/api, review SQL, then run make migrate from root. Rehearse rollback on a disposable database. Native development is the default. Optional Dockerfiles use apps/api and apps/web as respective build contexts. Supply server configuration at runtime and public web settings as build arguments. Container hosts must resolve their services instead of using host loopback.

## Feature work after approval

Follow [feature ownership](INTEGRATION.md). Coordinate shared shell and router registration, database and package changes before editing. Run component and endpoint checks with labelled examples before connecting real providers. Do not duplicate adapters or add independent service stacks.

## Local Director fixtures

Normal API and worker startup leaves live planning unavailable. To exercise the Director with synthetic content, run make infra and make migrate first. Stop the normal API on port 8000. Run the following in two separate terminals from repository root.

```sh
PYTHONPATH=apps/api .venv/bin/python scripts/director_fixture.py api
```

```sh
PYTHONPATH=apps/api .venv/bin/python scripts/director_fixture.py worker
```

Keep make web and make beat running. Use make worker separately for ping jobs. The fixture worker consumes only director_fixture. Sign in with a development account and open a project in en, en-IN, hi, hi-IN, kn or kn-IN. These tags describe fixture coverage only. Look for DEV FIXTURE, submit text, confirm the plan, review the sample and save manually. No live AI or provider credits are used. Use synthetic inputs only. The launcher checks local service endpoints and refuses production settings. It is excluded from the API image. Stop both development processes and restart make api to return to the default configuration.

For credential-free browser verification, use the foundation Playwright command above. It starts its own fixture API, worker and web server. The API uses test-only signed authentication. Keep other Next dev processes stopped.

## Integration checkout

Use integration/phase-3 for combined development. Refresh dependencies with make setup and run .venv/bin/playwright install chromium as the local worker user. Use a sandbox-capable, unprivileged Chromium environment, FFmpeg with libass, FFprobe, util-linux prlimit and Noto fonts. Start make infra, make migrate, then make api, make worker, make beat and make web in separate terminals. Restart both API and workers after task registration changes. Only synthetic data belongs in the local storage emulator. Keep NEXT_PUBLIC_EXPRESS_FIXTURES unset for real provider checks.

## Linux production

Use a Linux host with Docker Compose, an HTTPS reverse proxy and private PostgreSQL, Redis and S3-compatible services. Use a dedicated database and bucket. Block all public bucket access, scope credentials to the bucket and verify unsigned reads fail. Require encrypted connections to external services. Never use Floci or local credentials for production.

Store a mode 0600 file at /etc/unmute/api.env outside the checkout with the server settings from .env.example. Set WEB_ORIGIN to the HTTPS app origin. Configure Supabase issuer, audience and matching JWKS URL, Sarvam key, private service URLs, storage credentials and media limits. Configure the site's auth redirects in Supabase. Store RELEASE_TAG (reviewed commit), SERVER_ENV=/etc/unmute/api.env and the three NEXT_PUBLIC values in /etc/unmute/compose.env. Set NEXT_PUBLIC_API_URL to the public HTTPS origin plus /api/v1. Only the publishable key belongs in the frontend. Leave all fixture switches unset.

The Compose worker consumes interactive jobs. The media queue runs separately under infra/unmute-media.service because the default local Docker sandbox prevented Chromium from starting. On the target Linux server provision a dedicated unprivileged unmute user and group, a clean read-only checkout in /srv/unmute and a Python 3.14 virtual environment there with apps/api/requirements.txt installed. Install FFmpeg with libass, FFprobe, util-linux, Chromium system libraries and Noto fonts. Create /var/lib/unmute owned by the service account. Install Playwright Chromium as that user with PLAYWRIGHT_BROWSERS_PATH=/var/lib/unmute/browsers. The host and containers must reach the same private services through the same DNS names. Keep local .env files out of the production checkout.

After release approval, back up the database and use the reviewed checkout. Keep the prior images for rollback. Validate the environment without printing the expanded configuration.

```sh
unmute_compose() { docker compose --env-file /etc/unmute/compose.env -f infra/production.yaml "$@"; }
unmute_compose config -q
unmute_compose build api web
unmute_compose run --rm api alembic upgrade head
unmute_compose run --rm api alembic check
unmute_compose up -d --wait
sudo install -m 0644 infra/unmute-media.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable unmute-media
sudo systemctl restart unmute-media
sudo systemctl is-active unmute-media
```

Route /api/v1/ unchanged to loopback port 8000 and other paths to loopback port 3000. Enforce HTTPS, request size limits and redacted logs at the proxy. Run one beat instance. Verify the worker can launch sandboxed Chromium as an unprivileged user on this host. Do not disable its sandbox. Check readiness, worker queues, real playback, both account boundaries and download revocation before opening traffic. If verification fails, close traffic and restore compatible prior images. Review schema compatibility before any database recovery.
