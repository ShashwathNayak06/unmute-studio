# Core Platform and Content Studio

Phase 1 delivered the shared shell, API, data services and worker. The checklist tracks broader release outcomes. Hosted login, deployment rehearsal and combined feature execution remain pending.

**Owner** Shashwath · Core through secure exports is published. The combined work is on integration/phase-3. See [verification](../TESTING.md#combined-checkout) and [handoff](../INTEGRATION.md#current-integration-branch-handoff).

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
- [x] Run lint, type checking, production build and [backend and browser checks](#phase-2a-evidence).
- [ ] Complete hosted two-user verification once accounts are available. Confirm project response fields with consumers.

## Phase 2A evidence

Published on feature/core-studio at cf206ca after checkpoint 5ab587c. Only shared Studio and platform files changed. Live two-account authentication and project contract review remain open.

### Authentication and shell

/login and /register support password sign-in, sign-up and confirmation guidance. /forgot-password requests a recovery email and /reset-password updates the password. The browser restores and refreshes Supabase sessions. Protected views wait for GET /api/v1/me. FastAPI verifies the JWT and enforces ownership on private data. It synchronizes the verified identity record on access. The shared sidebar, mobile navigation, account menu, logout, notifications and retry states are available across protected views.

Review the existing project's redirect allowlist for /login and /reset-password at each configured web origin. Keep email confirmation enabled. Verify real confirmation, recovery delivery, refresh, logout and two-account isolation once authorized accounts are available. No hosted settings were changed. References reviewed include [Supabase password flow](https://supabase.com/docs/guides/auth/passwords), [session events](https://supabase.com/docs/reference/javascript/auth-onauthstatechange), [JWTs](https://supabase.com/docs/guides/auth/jwts) and [Next.js authentication](https://nextjs.org/docs/app/guides/authentication).

### Dashboard and Studio

The dashboard at / shows six recent projects by creation time and links to the existing Express, Perform and Discover routes. /projects supports search, filters, drafts and archived records. /studio selects a project and /projects/[id]/studio displays metadata and permits project management. The browser fetches paginated lists before filtering locally, which may need server-side search for large libraries. Processing projects trigger polling every eight seconds.

Under /api/v1, GET and POST /projects list and create projects. GET, PATCH and DELETE /projects/{p} read, edit title or language, and archive. Use archived=true on the list and POST /projects/{p}/restore for recovery. Foreign projects return 404. Active work blocks archival with 409. See [API](../API.md) and [contracts](../../packages/contracts/README.md) for consumer review.

ProjectView adds archived_at, job_status and status. Archived takes precedence, active jobs imply processing, latest failure implies failed and other active projects remain drafts until a publication lifecycle exists. Status uses existing job data. No database migration or storage change was required.

### Verification

- make lint passed Ruff, formatting, TypeScript and frontend lint. make test passed the foundation checks. make build passed the production Next.js build.
- alembic check detected no pending schema operations. pytest -q --tb=short passed 10 tests including 3 integration tests with local PostgreSQL, Redis, Celery and the storage emulator. Coverage includes identity, ownership, project lifecycle and job status. A Starlette TestClient deprecation warning remains.
- node tests/e2e/foundation.mjs with CHROMIUM_PATH set to local Chromium passed. Intercepted Supabase responses and synthetic ES256 tokens exercised registration, login errors, persistence, recovery, logout and protected routes. FastAPI and PostgreSQL were real local services. Browser checks covered navigation, project creation, rename and language edits, filters, Studio resume, archive and restore, 375px layout, 503 retry and 401 handling. Synthetic records may remain locally.

## Phase 2B

Shashwath owns the following work on feature/core-studio.

- [x] Apply [migration a4211b29fe70](../DATABASE.md#phase-2b-storage). Add a same-project head pointer, immutable text snapshots, numeric versions and restoration provenance. Active project ownership is required on every read and write.
- [x] Extend /projects/[id]/studio with an editor, save status, keyboard save, paged history, plain-text preview, clear and restore. All modes can open a manual post draft. Existing metadata and editing controls remain available.
- [x] Compare the submitted parent with the locked head. A 409 leaves the local text in the editor and shows the newest saved version. Keeping local edits requires a separate save. A clear appends an empty marker and retains history.
- [x] Run make lint, make build and make migrate successfully. Ruff, formatting, TypeScript, ESLint and production compilation passed. Alembic found no drift.
- [x] Run 14 unit and 5 integration tests successfully. Two simultaneous first saves yielded one 201 and one 409. Checked foreign users, another project, archived access, pagination, immutable restoration and clearing. A disposable PostgreSQL schema preserved a seeded project through upgrade, downgrade and re-upgrade. The Starlette test client deprecation warning persists.
- [x] Run tests/e2e/foundation.mjs in Chromium against the local API and database with fixture authentication. Phase 2A journeys passed alongside Unicode persistence across reload, explicit conflict retry, preview, restoration, mobile clearing at 375px and failed-save recovery.
- [ ] Complete live Supabase confirmation, recovery and isolation with two authorised accounts. Local Supabase settings are present but the test account pair is unavailable. Obtain consumer review of [revision contracts](../API.md#studio-revisions).

Manual saves persist up to 20,000 characters. Unsaved text lives in memory and can be lost on navigation or session expiry. Other writers are detected at save time. No automatic merge, permanent history deletion, rich media, approval or generation workflow is included. The next implementation scope needs separate approval.

## Phase 2C

Shashwath · feature/core-studio · local verification complete. See [contracts](../API.md#director-conversations), [execution policy](../INTEGRATION.md#director-dispatch) and [fixture startup](../DEVELOPMENT.md#local-director-fixtures).

- [x] Persist project turns, replies, plan snapshots and job status. Require explicit user confirmation of a stored proposal. Bind each request to its owner, project and observed revision.
- [x] Validate typed steps and enforce input order, local budgets, deadlines and approval gates. Use project-scoped idempotency keys and worker leases. Cancellation and stale heads prevent late publication.
- [x] Add the responsive Studio panel alongside the existing editor. Show fixture provenance, failure states and cancellable jobs. Load suggestions into a clean editor for manual review and a separate save.
- [x] Apply b512feb447d0 after a4211b29fe70. Alembic detected no drift. Test schema upgrade, downgrade and re-upgrade retained the seeded project.
- [x] Pass make lint, make build, 25 unit tests and 7 integration tests. Verify invalid tool and argument rejection, ownership, duplicate delivery, expiry, provider retry limits, timeout, stale heads and cancellation during draft completion. The existing Starlette TestClient deprecation warning remains.
- [x] Pass Chromium tests including the 375px Director journey, history reload, plan confirmation, draft review, unsaved-edit protection, explicit save and cancellation. Phase 2A and 2B regressions passed. Tests used local PostgreSQL, Redis and Celery with synthetic JWTs and deterministic fixtures.
- [ ] Obtain consumer review before registering Shreya’s planner, STT and drafting handlers. Confirm language coverage and safe retry semantics. Live account verification remains pending. Translation, narration, rendering and release actions must stay blocked until the corresponding handlers and separate approval, privacy and output checks exist.

The normal deployment has no enabled Director planner. Local simulations are labelled DEV FIXTURE. The sample post echoes synthetic input. Only the text path runs from the panel. Fixture speech is a contract test, not live voice input. Workers never save revisions. No subsequent subphase has been started.

## Shared Discover contracts

- [x] Shashwath completed owner-bound ideas, WAV scratch staging, dispatch ports and channel isolation. See the [handoff](../INTEGRATION.md#discover-core-handoff).
- [x] Director checkpoint e697954 passed 25 unit and 7 integration tests independently. With shared infrastructure, 25 unit and 12 integration tests passed alongside lint, build, migration and Chromium checks. See [test scope](../TESTING.md#discover-infrastructure).
- [ ] Pending separate approval for joint wiring, structured stories, provider handlers, approval checks and durable asset promotion.

## Phase 2D

- [x] Shashwath implemented persistent project preferences, deterministic saved-text scans, contextual review, rejection, custom replacements and immutable redactions. Review warnings cover unscanned and unresolved details. Original media is untouched.
- [x] Serialize review, explicit approval, revocation and invalidation under the project lock. Use migration 450e447fe649 and the [privacy API](../API.md#identity-shield-and-content-approval). Restore, edit, clear, settings changes and archive invalidate consent. Reapproval issues a new identifier.
- [x] Recheck the privacy version in Director jobs. Bind narration staging to the current approval and lease. Provide a [single-segment projection](../INTEGRATION.md#approved-content-projection) for saved posts. No Discover routes or tasks connected.
- [x] [Local verification](../TESTING.md#identity-shield-regression-checks) passed with 38 unit tests, 14 integration tests, seven Chromium checkpoints, lint, type checks, production build and migration cycle.
- [ ] Detection uses limited patterns and contextual names. It can miss details or flag ordinary text. Identity preferences guide review and name suggestions. They cannot anonymise media. No LLM scan, face or voice processing.
- [x] The deferred export authority is implemented below. Hosted Supabase accounts, live providers, richer segments and Stage D remain pending.

## Phase 2E

- [x] Shashwath implemented [private Studio outputs](../API.md#private-studio-outputs), UTF-8 text, three faceless layouts and three aspect ratios. The migration 821cf9beabbc follows 450e447fe649. Existing source media and historical revisions stay unchanged.
- [x] Bind staging and manifest registration to the active lease, verified owner, revision, privacy review and approval. Renew within budget, handle retries and recovery, reconcile abandoned objects and keep only IDs in task messages.
- [x] Provide persistent job history, cancellation, retry, reload polling, narration and cue review, private previews, output-specific consent, revocation and authenticated downloads. Director render proposals still require user-selected settings and explicit confirmation.
- [x] Verify [synthetic fixtures](../TESTING.md#render-and-download-checks) with real local FFmpeg and infrastructure. See [media limits](../ARCHITECTURE.md#media-limits) and [handoff](../INTEGRATION.md#faceless-and-artifact-handoff).
- [x] Local checks passed with 42 unit tests, 20 integration tests, nine Chromium checkpoints, upgrade and rollback checks, zero schema drift, lint, type checks and build. Chromium played both the preview and full downloaded Kannada reel. The restart check used an isolated Celery queue and advanced lease expiry.
- [ ] Review the additive producer contracts with all owners. Only text and faceless final outputs are supported. No live narration, performance rendering, carousel integration, Stage D wiring or hosted two-account evidence. Verify additional languages and long clips before public deployment.

## Remaining release checklist

- [ ] Pin runtimes, validate settings, initialise shared apps, Compose, health checks and private bucket. Test Alembic upgrade and restore on disposable databases.
- [ ] Verify sessions and redirects, clear private state on logout and enforce owner checks. Stream uploads with limits and hashes. Provide authenticated previews and release object URLs.
- [ ] Dispatch IDs, isolate queues, renew leases, recover stranded jobs, deduplicate outputs and enforce cancellation. Handle session expiry and resume polling after reload.
- [x] Bind verified outputs to durable export consent.
- [x] Package text and compose faceless MP4 from approved narration, reviewed cues and trusted visual templates. Strip metadata, decode and verify before approval.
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

## Integrated release candidate

Integrated Discover e4ea5a0 and retained the existing migration chain. Fixed pending upload inspection and recorder cleanup, added project selection for multilingual work and restored approved narration controls after Studio navigation. The shared LLM adapter requests explicit structured fields. Discover permits one replacement for a malformed reply within its existing two-call limit. It preserves the original speech and fails closed if validation fails again.

See [checks](../TESTING.md#release-validation) and [deployment](../DEVELOPMENT.md#linux-production). Both images built with validation settings. Compose configuration and the media systemd unit validated. Beat startup was smoke-tested. Sandboxed Chromium failed in the default container and succeeded on the local host. Run the dedicated host worker and verify it on the production machine before traffic. Live Director tools are transcription and post drafting. Use the explicit multilingual and Studio actions for translation, narration, rendering and export. Pending work includes confirmed hosted identities, real recording and fluent review, target secrets, bucket policy, production smoke tests and release approval.

## Hosted acceptance

Two hosted identities exercised the local integrated app. See [browser evidence](../TESTING.md#hosted-browser-verification). Director can ask a question without creating an executable proposal, consult recent conversation and the saved draft, and propose gated text or faceless rendering. Draft execution reads consented preferences and rechecks the profile version before writing. Translation and narration stay in Discover with separate approval boundaries. No autonomous multi-stage publishing or approval. Hosted verification did not exercise every Director intent or profile change race. Deployment is deferred by the owner.

Final local acceptance passed with 282 backend unit tests, 27 integration tests including live Sarvam, 39 web tests, lint, type checks and a Next production build. Hosted Personality DNA verified suggestions, explicit save, isolation, withdrawal and deletion. After a rejected live Director response, the adapter now requests a single typed action and asks for question text separately only when needed. Hosted clarification, confirmation, revision save, Hindi translation, reapproval, narration, faceless playback and download passed on rerun. Human review of recording quality and translation remains separate.
