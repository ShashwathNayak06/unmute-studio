# Software design document

Phase 1 delivers the infrastructure subset described in the [report](PHASE_1.md). Ping jobs use a fixed 60-second lease. Renewal, staging reconciliation, model planning and creative workflows below are design targets.

## Requirements and decisions

P0 must transform speech, text or recordings into editable private content, retain ideas and revisions, respect style consent and produce approved downloads. Map journeys to [requirements](PROJECT_SPECIFICATION.md) and [acceptance tests](TESTING.md). P1 editing and P2 publishing stay outside the initial execution vocabulary.

| Quality | Design decision | Verification |
| --- | --- | --- |
| Responsiveness | HTTP commits intent and returns a job ID for expensive work | Delay providers and confirm polling and unrelated reads continue |
| Durability | PostgreSQL owns progress, S3 holds originals and derivatives separately | Restart workers and compare source hashes |
| Isolation | Owner-scoped services and private previews | Attempt every reference with a second account |
| Accessibility | Keyboard review, readable status text, captions and language-aware fonts | Traverse without mouse and inspect sample scripts |
| Cost | Bound input sizes, model steps, retries, worker concurrency and scratch use | Benchmark representative fixtures before setting limits |

## Components and data

A modular monolith keeps policy and transactions shared between FastAPI and Celery. Separate processes isolate long-running codecs. Next.js owns session interaction, view state and polling. API routers map [v1 DTOs](API.md) to services. Repositories own SQL. Shreya supplies typed Director proposals, STT and LLM. Sachit uses these for interviews and provides translation and speech synthesis. Vishwas processes performances. Shashwath validates plans and manages project state. Each feature owns its UI, handlers and tests. Renderers return staged artifacts.

A user has an optional style profile and many projects. Each project contains messages, ideas, assets, revisions and jobs. A draft is the body of a revision. A head pointer avoids competing current copies. Successful jobs link ordered assets through job_outputs. Feedback attaches to revisions and grants no learning permission. See [constraints](DATABASE.md).

## Orchestration and concurrency

1. Authenticate, resolve owner and validate typed input. Reject mismatched uploads, language tags or stale parents. Stage originals under generated immutable keys.
2. Commit job input and request hash before dispatch. A recovery sweep requeues unclaimed rows. A worker atomically claims a lease and renews it during work. Reject writes from a superseded lease. Cancellation atomically marks CANCELLED and invalidates the lease. Stop further steps, clean scratch files and discard late responses. Already issued provider charges may remain.
3. For a conversational turn, fetch only relevant approved context. Validate the proposed [steps](INTEGRATION.md) against mode, references and budget before dispatch. Ask for missing intent. Never interpret free text as executable instructions.
4. Save a proposed edit as a new revision using a head comparison. A changed head returns stale_revision. Preserve the earlier revision and require a fresh approval. Recheck consent before using or saving learned traits.
5. After content approval, prepare translation, narration or rendering as requested. Validate outputs, record assets and complete the job in one database transaction. Preview is private. Check exact output selection and current head again on download.

## Failure and security model

A broker outage leaves committed jobs recoverable. Use bounded exponential backoff with jitter for transient failures and respect provider retry guidance. Treat malformed plans and unsupported formats as terminal. Record safe error codes and correlation IDs. Reconcile orphaned objects after a grace period. Provider calls may incur duplicate charges after ambiguous timeouts. Track attempts and stop uncertain expensive retries for review.

Reject untrusted filenames, remote media URLs, HTML templates and model-supplied command fragments. Use fixed executable paths, argument arrays, restricted scratch directories and timeouts. Disable network access for template rendering. Redact logs and restrict CORS to configured web origins. Scope JWT verification to configured trusted keys. Keep private uploads and bearer tokens out of telemetry.

## Capacity and residual risks

Separate interactive and render queues to avoid starvation. Size worker pools by memory and scratch benchmarks, cap database pools per replica and stream large transfers. Monitor queue age and failure rates before scaling. Mistranslation and invented claims require source comparison. Drift and clipping require measured media checks. Font gaps require visual review. Unconfirmed language support, deletion periods and latency targets remain release decisions.
