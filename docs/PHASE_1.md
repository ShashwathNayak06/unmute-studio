# Phase 1 · Common foundation

**Phase 1 and scope audit approved. Phase 2 awaits explicit approval.** Baseline bd51b3e on main was clean. The repository had empty feature directories, proposed endpoints and a Phase 0 implementation hold. Approval superseded the hold for shared work only. No team assignments changed.

## What runs

- A single Next.js App Router app with strict TypeScript, Tailwind, shadcn/ui configuration, a shared Radix-based button, Lucide navigation, responsive placeholders and error/loading boundaries. The sidebar reads API readiness. Account supports Supabase password sign-in and protected identity verification when configured.
- FastAPI registers shared v1 routes with dependency injection, Pydantic validation, origin-specific CORS, request IDs, JSON log events and an error envelope. Swagger and OpenAPI expose the running subset. See [API availability](API.md).
- PostgreSQL migration de13ec03925b covers users, projects, assets and jobs. Owner checks apply to project reads, edits, archive, assets, job status and cancellation. Asset uploads use generated keys and SHA-256. Original files remain pending until a future inspector validates them.
- Redis carries Celery IDs. The interactive queue runs ping, and media is reserved. PostgreSQL holds leases and terminal status. Cancellation invalidates a worker’s lease. Optional beat recovers stranded queued and expired ping jobs. Longer tasks need renewal and bounded recovery policies before reuse.
- The shared Sarvam transport uses server-only credentials, connection retry, no automatic replay of read timeouts, normalised errors and injected test transport. Four protocols leave operation implementations with their assigned owners.

## Verification

| Check | Evidence |
| --- | --- |
| Clean setup | In a separate copy without local credentials, dependencies or build caches, make setup, make lint and make build passed |
| Local start | Next.js, Uvicorn and a two-process Celery worker started. API returned ok and ready. OpenAPI exposed 11 path templates |
| Browser | Chromium reached API readiness, checked navigation, reload and Back home on all four static placeholders and checked 375px layout without page errors |
| Quality | ESLint, strict tsc, Ruff check and format, Next production build passed. Both web and API Docker images built locally. Neither image was deployed or runtime-tested |
| Offline | Seven unit cases passed for public and private access, readiness failure, wire fixtures and mocked provider success, rejection, throttling, transport recovery and timeout |
| Local integration | Two scenarios passed using signed fixture JWTs and real PostgreSQL, S3 emulator, Redis and Celery. Covered invalid signature, issuer, audience, expiry and role, owner isolation, asset bytes, ping replay, failure and cancellation races |
| Recovery | A separate recovery task sent through Redis completed a stranded queued ping and an expired running ping while leaving a cancelled job untouched |
| Infrastructure | Compose config validated, three services healthy, migration upgrade and Alembic drift check passed. Anonymous bucket listing denied with 403 |

The asset test marks one synthetic fixture ready directly in the test database to exercise byte retrieval. No media inspection runs. Failure and cancellation races run the task synchronously under test control. Successful ping uses the real worker. Starlette emits an HTTPX TestClient deprecation warning. No live Sarvam call, hosted Supabase sign-in, remote JWKS refresh, hosted storage policy check, migration rollback or sustained worker recovery test was performed.

## Decisions and remaining setup

MinIO image pulls failed at Docker Hub and Quay. Local Compose uses Floci 2.7.0 with S3 enforcement enabled and loopback ports. Its test identity is public knowledge. Keep real recordings out of this environment. Use a private S3-compatible bucket with scoped credentials for deployment. Configure HTTPS Supabase issuer and JWKS, audience and matching public web settings. Verify live sign-in with two accounts. Agree on test languages, provider access and benchmark-based limits before feature integration.

The upload size limit applies to file bytes after multipart parsing. Add ingress limits before deployment. MIME headers are untrusted. Pending assets cannot be previewed. Ranges, downloads, revisions, approval, media processing, AI generation and creative workflows remain outside this foundation.

## Parallel development readiness

The former dynamic page was replaced with app/express/page.tsx, app/perform/page.tsx, app/discover/page.tsx and app/studio/page.tsx under apps/web/src. Each entry renders the original static content through components/shared/mode-placeholder.tsx. The production manifest contains four independent mode routes and zero dynamic routes. No feature workflow was added.

The [coordination table](INTEGRATION.md#shared-file-coordination) identifies editors for shared FastAPI registration, Sarvam protocols, wire types, Alembic revisions and task registration. Follow the [credential guide](DEVELOPMENT.md#credential-setup-and-verification) for Supabase and Sarvam. The web local environment is absent and server issuer, JWKS and Sarvam key are unset. No live calls were attempted.

The initial build found a stale generated route declaration. Moving the obsolete cache entry aside restored type checking. The browser test now uses an explicit base URL for path assertions. The rerun passed. The running API confirmed 15 operations over 11 distinct paths.

## Team handoff

Follow [local setup](DEVELOPMENT.md) and review [contract examples](../packages/contracts/README.md). After approval and a coordinated baseline merge, branch from develop using the [Git workflow](GIT_WORKFLOW.md). Keep shared changes small and review them with consumers.

| Owner | Planned Phase 2 boundary |
| --- | --- |
| [Shreya](plans/EXPRESS.md) | Express and personality UI, STT and LLM adapters and plan proposals |
| [Vishwas](plans/PERFORM.md) | Perform UI, probe, captions and performance processing |
| [Sachit](plans/DISCOVER.md) | Discover and multilingual UI, ideas, translation and TTS adapters |
| [Shashwath](plans/CORE_STUDIO.md) | Shared route registration, Studio, orchestration, privacy and faceless output |

The foundation review must confirm shared examples and caption cues. Start with labelled fixtures and integrate each working boundary early. Never bypass owner checks or replace a missing external integration with a production mock.

## Git inventory at handoff

Uncommitted on main at bd51b3e. No changes staged or pushed and no branches created. Counts cover all Phase 1 changes, including this readiness pass. The former dynamic route was untracked and therefore produces no tracked deletion.

The candidate tree was checked against local passwords, credential URL and token patterns, private keys, and build output paths. Both example files have blank credentials. Local environments, caches, dependencies and the Next-generated nested agent guide are excluded. The package lock, pinned Python requirements and Alembic revision are intentional reproducibility inputs. Recheck the staged diff before committing.

### Modified · 18 files

- `.env.example`
- `.gitignore`
- `AGENTS.md`
- `README.md`
- `devplan.md`
- `docs/API.md`
- `docs/ARCHITECTURE.md`
- `docs/DATABASE.md`
- `docs/DEVELOPMENT.md`
- `docs/GIT_WORKFLOW.md`
- `docs/INTEGRATION.md`
- `docs/SARVAM.md`
- `docs/SDD.md`
- `docs/TESTING.md`
- `docs/plans/CORE_STUDIO.md`
- `docs/plans/DISCOVER.md`
- `docs/plans/EXPRESS.md`
- `docs/plans/PERFORM.md`

### Created and untracked · 60 files

- `Makefile`
- `apps/api/.dockerignore`
- `apps/api/Dockerfile`
- `apps/api/alembic.ini`
- `apps/api/app/__init__.py`
- `apps/api/app/core/auth.py`
- `apps/api/app/core/config.py`
- `apps/api/app/db/session.py`
- `apps/api/app/main.py`
- `apps/api/app/models/platform.py`
- `apps/api/app/providers/sarvam/client.py`
- `apps/api/app/repositories/access.py`
- `apps/api/app/routers/platform.py`
- `apps/api/app/schemas/pages.py`
- `apps/api/app/schemas/platform.py`
- `apps/api/app/services/storage.py`
- `apps/api/app/tasks/worker.py`
- `apps/api/migrations/env.py`
- `apps/api/migrations/script.py.mako`
- `apps/api/migrations/versions/de13ec03925b_foundation.py`
- `apps/api/pyproject.toml`
- `apps/api/requirements.in`
- `apps/api/requirements.txt`
- `apps/api/tests/integration/test_platform.py`
- `apps/api/tests/unit/test_contracts.py`
- `apps/web/.dockerignore`
- `apps/web/.env.example`
- `apps/web/.npmrc`
- `apps/web/Dockerfile`
- `apps/web/components.json`
- `apps/web/eslint.config.mjs`
- `apps/web/package-lock.json`
- `apps/web/package.json`
- `apps/web/postcss.config.mjs`
- `apps/web/src/app/discover/page.tsx`
- `apps/web/src/app/error.tsx`
- `apps/web/src/app/express/page.tsx`
- `apps/web/src/app/globals.css`
- `apps/web/src/app/layout.tsx`
- `apps/web/src/app/loading.tsx`
- `apps/web/src/app/login/page.tsx`
- `apps/web/src/app/page.tsx`
- `apps/web/src/app/perform/page.tsx`
- `apps/web/src/app/studio/page.tsx`
- `apps/web/src/components/layout/navigation.tsx`
- `apps/web/src/components/shared/mode-placeholder.tsx`
- `apps/web/src/components/ui/button.tsx`
- `apps/web/src/lib/api.ts`
- `apps/web/src/lib/auth.ts`
- `apps/web/src/lib/modes.ts`
- `apps/web/src/lib/utils.ts`
- `apps/web/src/types/fixture.test.ts`
- `apps/web/src/types/platform.ts`
- `apps/web/tsconfig.json`
- `docs/PHASE_1.md`
- `infra/compose.yaml`
- `packages/contracts/README.md`
- `packages/contracts/dev-fixture.json`
- `scripts/setup.py`
- `tests/e2e/foundation.mjs`
