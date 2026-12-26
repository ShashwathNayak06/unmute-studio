# Integration agreement v1

Phase 1 supplies [typed examples](../packages/contracts/README.md), shared API and job state. Phase 2C implements a [Director subset](#director-dispatch) of the workflow contracts. Broader staging and feature handoffs remain proposals. See [available routes](API.md). Use apps/web/src/lib/api.ts and privateApi in lib/auth.ts. Route owners add a separate APIRouter and coordinate inclusion in app/main.py. Keep queue registration in app/tasks/worker.py.

[REST](API.md) defines public shapes. [Database](DATABASE.md) defines persistence. Shashwath coordinates versioned JSON Schema, OpenAPI snapshots and labelled examples in packages/contracts. Generate or check frontend types against those schemas. Keep ORM objects inside repositories. Feature handlers use typed Python ports inside the same deployment package.

## Shared-file coordination

Phase 2A protects all four entries with a shared session gate. Use privateApi from lib/auth.ts for authenticated calls. Project responses now include status, job_status and archived_at. Only Studio has replaced its placeholder. Each owner can replace the placeholder import with their own feature component after Phase 2 approval. Paths below are relative to apps/web/src.

| Owner | Route entry and subtree | Feature directories | Branch |
| --- | --- | --- | --- |
| Shreya | app/express/page.tsx | features/express, features/personality | feature/express |
| Vishwas | app/perform/page.tsx | features/perform | feature/perform |
| Sachit | app/discover/page.tsx | features/discover, features/multilingual | feature/discover |
| Shashwath | app/studio/page.tsx | features/studio, features/director, features/privacy | feature/core-studio |

Shashwath maintains the root shell, shared controls, lib/modes.ts, navigation, HTTP and authentication clients. Each owner keeps feature tests, local types, router, schemas and handlers in feature-named files. After replacing a placeholder, scope browser tests to the owner's route. Coordinate edits to tests/e2e/foundation.mjs with Shashwath. No developer needs to edit another feature to build or test locally.

| Shared surface | Change procedure |
| --- | --- |
| FastAPI registration | Owner exports an APIRouter from apps/api/app/routers/<feature>.py and tests it in isolation. Send paths, methods and auth requirements to Shashwath, who registers it once in app/main.py under /api/v1 and checks duplicate routes and OpenAPI. Keep routers/platform.py for common operations. |
| Sarvam client | Shashwath coordinates app/providers/sarvam/client.py. Shreya and Sachit review transport, error or protocol changes. Add mocked success and failure cases. Each implements only their assigned adapters and consumers reuse them. |
| Wire contracts | Feature owners maintain local schemas and types. Shashwath coordinates app/schemas/platform.py, app/schemas/pages.py, apps/web/src/types/platform.ts and packages/contracts. Submit before/after examples and get affected consumer review. Validate with pytest and tsc. |
| PostgreSQL | Propose model, ownership, indexes, migration and rollback impact to Shashwath. He sequences Alembic revisions from the current develop head, checks upgrade and drift on a disposable database and confirms one head. Never rewrite a shared applied revision. |
| Celery registration | Owner supplies app/tasks/<feature>.py, a unique feature-prefixed name, queue and typed payload. Shashwath registers imports, routing and permitted operations in app/tasks/worker.py and shared schemas. Test duplicate delivery, failures and cancellation before exposing the action. Send IDs only. |

Backend app paths above are relative to apps/api. Request shared changes in the PR before editing. Name one editor for each shared file. Merge compatible contracts first, sync develop, then connect consumers. Use labelled test doubles while waiting. Follow the [branch workflow](GIT_WORKFLOW.md).

## Ownership and dependency matrix

All filenames below are planned under apps/api/app. Each owner maintains the matching apps/web/src/features directories, feature-named routers, schemas, tasks and tests. Shashwath registers routes and tasks once, coordinates packages/contracts, models, repositories and migrations, and maintains shared UI and HTTP primitives.

| Owner | Web features | Python responsibility | Consumers |
| --- | --- | --- | --- |
| Shreya | express, personality | workflows/express.py, services/personality.py and authenticity.py, media/carousel.py | Discover uses approved style, Studio requests PNGs |
| Shreya | Express voice and planning | providers/sarvam/stt.py and llm.py including typed plan proposals | Discover uses both, Perform uses STT, Director uses LLM |
| Vishwas | perform | workflows/perform.py, media/probe.py, audio.py, sync.py and performance.py | Core uses inspection for uploads and performance rendering for exports |
| Sachit | discover, multilingual | workflows/discover.py, services/ideas.py and multilingual.py, providers/sarvam/translate.py and tts.py | Express receives stories, Studio receives narration, Perform can localise cues |
| Shashwath | director, privacy, studio | core, db, services/director.py, privacy.py and storage.py, workflows/studio.py, media/faceless.py | All features share auth, projects, jobs, revisions, private previews and exports |

Proposed shared file coordination follows usage. Shashwath maintains providers/sarvam/client.py with Shreya and Sachit reviewing transport changes. Vishwas maintains media/captions.py with Sachit and Shashwath reviewing cue compatibility. One implementation per operation. See [adapter signatures](SARVAM.md).

## Director dispatch

Shashwath owns the [Director service](../apps/api/app/services/director.py), registry, worker and [wire definitions](../apps/api/app/schemas/director.py). The current WorkflowRequest carries project/job IDs, intent, language, optional target_language, up to eight preceding successful message texts from the same fixture mode plus the turn, scoped assets, observed base ID and nullable text draft. Transcription may append one transcript. Keep all strings as data. No command, code, URL or executable field exists in Step.

Shreya's planner should return a WorkflowResult with only proposed_steps. Each object uses an op discriminator and one argument. Submit sample success and rejection cases before registration. The five steps and local cost weights are transcribe(asset_id) 3, draft(format) 2, translate(target_language) 2, narrate(language) 3 and render(format) 5. A plan allows 1–5 unique ordered steps, at most 10 cost units. These are local policy weights, not provider billing units. Validate the entire plan before calling tools.

- Transcribe must come first with an authorised ready asset. Draft requires text or a preceding transcript. Only post text is executable with fixtures. Shreya owns transcribe and compose. The Studio voice control stays unavailable.
- Translation and narration need a reviewed persisted revision. Narration must match the selected language. Faceless rendering requires narration. Missing approval, privacy and output checks block these operations even in fixture mode. Sachit owns localisation and narration. Coordinate MediaRequest with Vishwas for media inputs and Shashwath for future faceless rendering. The current MediaRequest is a typed boundary only.
- The worker rechecks project, active user, asset, head and lease before steps and publication. A 25-second processing budget, 27/32-second Celery soft/hard limits and 45-second lease bound each attempt. Retry transient provider errors up to three total attempts. Beat redelivers queued and expired work every 30 seconds. The database guards final effects. Future external handlers should deduplicate calls by job and step because delivery can repeat after worker loss.
- Only proposal IDs can be confirmed. Cancellation invalidates the lease. Completion publishes an assistant message atomically with success. Neither approval nor a revision is written by the worker. See [conversation API](API.md#director-conversations).

## Studio text handoff

Core owns the [revision routes](API.md#studio-revisions). Express, Perform and Discover can open /projects/{id}/studio for an owned project. For a future reviewed text result, send [RevisionInput](../packages/contracts/dev-fixture.json) using the head captured when work began. Use the returned revision ID for the next edit. Surface 409 conflicts for user review. Never blindly rebase generated text. Studio accepts post text from any mode. Richer formats, files and approvals need separate contract review. No producer workflow is required to test manual editing.

## Handoffs

| Producer → consumer | Proposed type | Contract |
| --- | --- | --- |
| Web → API | Turn, Draft, JobInput | Send project-scoped IDs, edited values and current parent. Never submit owner or storage keys |
| Core → Express or Discover | WorkflowRequest | job_id, project_id, intent enum (transcribe, express, discover, edit, plan, localise, narrate), language, optional target_language and voice, messages, authorised AssetRef[], optional approved Profile and base Revision |
| Express or Discover → Core | WorkflowResult | optional assistant_text, optional Draft, idea_suggestions[], flags[], proposed_steps:Step[], optional narration reference |
| Core → feature renderer or probe | MediaRequest | job_id, project_id, operation (inspect, analyse_performance, performance, carousel, faceless), sources:AssetRef[], optional approved Revision, ratio, captions:Cue[], optional offset_ms, enhance and template_id |
| Renderer or probe → Core | MediaResult | optional probe summary and proposed Draft, outputs:Artifact[], warnings[], optional suggested_offset_ms and confidence |
| Core → Web | Job and Result | Resolve IDs through owner-checked endpoints. Warnings accompany successful results |

AssetRef contains asset_id, project_id, mime, size_bytes and sha256. Core supplies a scoped reader and a temporary writer. Sachit stages narration through the writer. Each renderer returns Artifact records with opaque staging_handle, mime, size_bytes, sha256, optional duration_ms and slide_index. Core verifies, promotes and registers them. No arbitrary URLs or paths. Cue contains start_ms, end_ms, text and language. Times are nonnegative, ordered and bounded by duration. Positive offset delays audio.

Step is a discriminated union of transcribe(asset_id), draft(format), translate(target_language), narrate(language) and render(format). Validate arguments, prerequisites, owner, budgets and approval independently. Reject unknown fields or operations. Only a user request may approve or initiate export. Core packages plain text directly.

Shreya’s planner returns Step[] only. Shashwath validates and dispatches. Sachit’s interview returns suggestions until explicit save. To convert, create an Express project and submit the chosen idea_id to its drafts endpoint. Check both owners, copy reviewed story text and keep source media private. For faceless output use narration bound to the approved revision, language and voice, plus reviewed cues and a trusted template. Reject stale references.

## Job state and errors

QUEUED → RUNNING → SUCCEEDED or FAILED. QUEUED and RUNNING may also transition to CANCELLED. Wire and database values are lowercase. Core checks ownership and atomically invalidates the lease on cancellation. Workers check before costly steps and output commit, discard late results and clean staging. Never retry cancelled work. Running may return to queued on bounded transient retry. Progress is optional 0–100, with 100 reserved for success. Terminal records are stable. Poll with backoff and stop at terminal or session expiry. Resume by job ID. Enqueue only IDs and deduplicate effects by job and output position.

Translate provider timeouts to provider_timeout, unsupported input to unsupported_media, unsafe proposals to invalid_plan and outdated edits to stale_revision. Use the [Error](API.md) envelope. Retry only transient failures within budget. Refresh stale drafts before resubmitting. Include request and job IDs in diagnostic events.

## Independent fixtures and gates

Future examples must carry a DEV FIXTURE label in the fixture manifest and UI banner, with source, language and expected outcome. Keep metadata outside strict wire payloads. Disable fixture transports in release builds.

- Shreya tests consented short speech, denied plans and Unicode slides with in-memory readers.
- Vishwas exercises sync pulses, an authorised clip and known caption timing.
- Sachit replays scripted voice turns, saved stories and staged narration.
- Shashwath tests stub handlers, duplicate delivery, timeout and cancellation races.
- Each owner replays empty, queued, failed, cancelled, completed, stale and denied HTTP responses in their own UI.

Start integration with the first compatible interfaces during Phase 2. G1 checks schema compatibility across fixtures. G2 joins Express through download. G3 joins Discover, Perform and translated renders. G4 removes fixture dependencies and runs [acceptance](TESTING.md).

Propose breaking changes with old and new examples, affected features and rollout order. Obtain consumer reviews before merging. Add compatible fields first, update examples and clients, then retire old shapes after migration. Use a new API version for incompatible public contracts.
