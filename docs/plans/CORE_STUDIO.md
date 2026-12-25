# Core Platform and Content Studio

Phase 1 delivered the shared shell, API, data services and worker. The checklist tracks broader release outcomes. Hosted login, restore rehearsal, long-running lease renewal and feature execution remain unverified or deferred.

**Owner** Shashwath · **Branch** `feature/core-studio` · **Status** Phase 2A implemented and locally verified. Phase 2B awaits approval.

## Objective

Connect all features through a secure shared platform and a unified editing, preview and export experience.

## Frontend responsibilities

Initialise Next.js App Router with strict TypeScript, Tailwind, shadcn/ui and Lucide. Build navigation, dashboard, login, project management, Studio, Director chat, Identity Shield, progress, cancellation, preview and shared export controls.

## Backend responsibilities

Own FastAPI, Pydantic, SQLAlchemy, PostgreSQL, Alembic, Supabase JWT verification, private S3, Redis and Celery. Manage owners, revisions, validated execution, redaction, approved outputs and faceless rendering.

## Directory and file ownership

Own `apps/web/src/app/studio/page.tsx` and its route subtree. Compose the Studio selector there. The shared project route app/projects/[id]/studio is the metadata workspace. See [shared-file coordination](../INTEGRATION.md#shared-file-coordination).

Own apps/web/src/features/{director,privacy,studio} and shared shell, components, hooks, lib, stores and types under apps/web/src. The Express, Perform and Discover route entries belong to their respective owners. Within apps/api/app own core, db, models and repositories coordination, workflows/studio.py, services/{director,privacy,storage}.py, media/faceless.py, shared task infrastructure and proposed providers/sarvam/client.py coordination. Maintain migrations, infra, scripts, manifests and optional CI. Own matching feature routers, schemas, task handlers, component tests, API unit and integration tests and tests/e2e journeys. Coordinate shared edits using the [ownership matrix](../INTEGRATION.md).

## API and service contracts

Expose health, me, projects, assets, messages, revisions, jobs, cancel and approval routes. Supply typed HTTP client, scoped readers and staging writers. Register WorkflowRequest and MediaRequest handlers. Commit only verified results under an active lease. See [REST v1](../API.md) for project prefixes, authentication and errors.

## Shared dependencies and integration

Use Shreya’s planner and carousel renderer, Vishwas’s inspection and cue utilities and Sachit’s approved narration. Coordinate shared route registration, database changes, deployment and cross-feature tests. Integrate each usable interface immediately using labelled DEV FIXTURE examples until the corresponding service is available.

## Phase 2A progress

- [x] Shared responsive navigation, sign-up, login, recovery and logout. Verify private access with FastAPI /me.
- [x] Dashboard and project selection from real owner-scoped records. Edit title and language, inspect job state, archive and restore.
- [x] Open a metadata-only project workspace. Preserve other teams’ mode routes.
- [x] Run lint, type checking, production build and [backend and browser checks](../PHASE_2A.md).
- [ ] Complete hosted two-user verification once accounts are available. Confirm project response fields with consumers.

## Remaining release checklist

- [ ] Pin runtimes, validate settings, initialise shared apps, Compose, health checks and private bucket. Test Alembic upgrade and restore on disposable databases.
- [ ] Verify sessions and redirects, clear private state on logout and enforce owner checks. Stream uploads with limits and hashes. Provide authenticated previews and release object URLs.
- [ ] Dispatch IDs, isolate queues, renew leases, recover stranded jobs, deduplicate outputs and enforce cancellation. Handle session expiry and resume polling after reload.
- [ ] Validate Director steps, arguments, budgets and references. Reject unknown tools and generated commands. Enforce redaction review, stale-head checks and separate content and export approvals.
- [ ] Package text and compose faceless MP4 from approved narration, reviewed cues and trusted visual templates. Strip metadata, decode and verify before approval.
- [ ] Build web and API/worker images, rehearse staged deployment, database rollback and recovery. Record health, queue and resource metrics.
- [ ] Record PR, checks, blockers and live evidence in the [roadmap](../../devplan.md). See [foundation evidence](../PHASE_1.md). Feature acceptance remains open.

## Testing strategy

Inject stub handlers and isolated test signing keys. Use real disposable state services. Test expired sessions, foreign owners, storage failure, duplicate delivery, orphan cleanup, cancellation races, malicious plans, keyboard access and failed downloads. Run [shared checks](../TESTING.md) including foreign-owner denial, cancellation, keyboard and mobile journeys.

## Acceptance criteria

A clean setup connects all services. Worker restart yields one visible result. No foreign or stale download succeeds. A private faceless MP4 plays with readable subtitles. All modes resume and export through Studio.

## Priorities

- P0 — Shared foundation, Director, privacy, jobs, Studio and faceless MP4.
- P1 — Richer templates, face blur and advanced editing.
- P2 — Analytics, billing, desktop and explicitly authorised publishing.
