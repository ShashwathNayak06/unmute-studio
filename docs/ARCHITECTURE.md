# Planned architecture

The diagrams describe the target system. Phase 1 implements the app shell, platform routes, optional Supabase session, PostgreSQL, Redis, local Floci S3 and Celery ping. Provider operations, feature handlers and renderers remain future work.

Phase 2A uses the Supabase browser SDK for session persistence, token refresh and account events. The shell waits for /me before mounting private views. No private data is placed in static pages. The browser sends access tokens to FastAPI through privateApi. The API verifies JWTs and resource ownership for every request. Any future server-side reads must independently enforce access.

Phase 2B keeps [revision management](API.md#studio-revisions) synchronous in FastAPI. Studio uses privateApi to read paged history and submit the last observed parent with each draft. PostgreSQL serializes writes on the project row. The API returns a new immutable revision or rejects a stale write. No background job or provider is required.

## Runtime topology

```mermaid
flowchart LR
  U[Browser] --> W[Next.js App Router]
  U --> S[Supabase Auth]
  W -->|REST with JWT| A[FastAPI]
  U -->|REST with JWT| A
  A -->|verification keys| S
  A --> P[(PostgreSQL)]
  A --> B[(Private S3)]
  A --> R[Redis broker]
  R --> C[Celery workers]
  C --> P
  C --> B
  A --> D[Server adapters]
  C --> D
  D --> V[Sarvam]
  C --> M[Feature renderers]
```

Deploy Next.js separately. FastAPI and Celery run the same modular monolith in distinct processes. The browser uses Supabase for sign-in and refresh. API dependencies verify token signature, issuer, audience and expiry against configured project keys, map subject to user and scope all reads and writes. Server-rendered requests forward only the current session. Keep private responses out of shared caches.

## Full-stack ownership

```mermaid
flowchart LR
  W[One Next.js shell] --> A[One FastAPI application]
  A --> E[Shreya · Express and Personality]
  A --> P[Vishwas · Perform]
  A --> D[Sachit · Discover and multilingual]
  A --> S[Shashwath · Core Studio]
  D -->|idea| E
  E -->|proposed steps| S
  S -->|approved script| D
  D -->|narration| S
  P -->|speech captions| STT[Shreya · STT]
  D --> STT
  D --> L[Shreya · LLM]
```

Each feature includes web controls and Python handlers. Arrows between features describe in-process contracts. Shashwath registers handlers on the shared task infrastructure. Shreya renders carousels, Vishwas renders performances and Shashwath renders faceless video.

## Component boundaries

Routers parse Pydantic contracts. Services authorise actions and manage transactions through SQLAlchemy repositories. A dispatcher passes typed requests to workflows or media. Workflows call provider ports, return proposals and never grant permission. The API stores uploads in a private bucket and records immutable references. Workers resolve references within the job owner’s scope. PostgreSQL holds authoritative state, Redis transports job IDs.

## Background execution

```mermaid
sequenceDiagram
  participant UI
  participant API
  participant DB
  participant Broker
  participant Worker
  UI->>API: Submit operation with idempotency key
  API->>DB: Commit queued job and input references
  API->>Broker: Enqueue job ID
  API-->>UI: 202 and job ID
  Broker->>Worker: Deliver ID
  Worker->>DB: Claim lease and read authorised inputs
  Worker->>Worker: Call provider or render in scratch space
  alt Cancellation wins
    UI->>API: Cancel job
    API->>DB: Mark CANCELLED and invalidate lease
    Worker->>Worker: Discard staged outputs
  else Completion wins
    Worker->>DB: Commit verified outputs and success atomically
  end
  UI->>API: Poll job
  API->>DB: Read scoped status
  API-->>UI: Result references or safe error
```

Workers upload derived bytes before committing references. Retry dispatch of stranded queued rows and reclaim expired leases. Deduplicate delivery and remove unreferenced scratch outputs. See [design](SDD.md) for failure handling.

## Creation paths

```mermaid
flowchart TD
  Voice --> STT[Saaras STT]
  STT --> Transcript
  Transcript --> Express
  Text --> Express
  Transcript --> Interview[Discover interview via LLM]
  Interview --> Question[Follow-up]
  Question --> Voice
  Interview --> Idea[Saved idea]
  Idea --> Express
  Express --> Draft[Sarvam LLM draft]
  Draft --> Review[Edit and approve content]
  Review --> Translate[Sarvam Translate]
  Translate --> TTS[Bulbul TTS]
  TTS --> Reel[Faceless render]
  Review --> Slides[Carousel render]
  Review --> Post[Text export preparation]
  Recording --> Probe[FFprobe]
  Probe --> Align[Sync and enhance]
  Align --> Cut[Perform edit and captions]
  Cut --> Preview
  Reel --> Preview
  Slides --> Preview
  Post --> Preview
  Preview --> Approval[Approve exact revision and outputs]
  Approval --> Download
```

Perform stores an editable cut description before rendering. Inspect duration, streams and timestamps, analyse sound with Librosa, NumPy and SciPy, process with Pedalboard and compose with FFmpeg. OpenCV assists frame checks. Playwright renders trusted slide layouts with bundled fonts. Probe and decode derivatives before exposing previews. Keep interim narration private.

## Deployment

Use Compose locally for PostgreSQL, Redis and Floci S3 alongside app processes. Build web and shared API/worker images locally or later through optional GitHub Actions. In staging route HTTPS to web and API, isolate broker, database and workers on private networks and restrict storage credentials to required objects. Run Alembic once per release before compatible replicas roll out. Scale media workers separately from conversational work. Monitor queue age, provider errors, render time and scratch utilisation.

## Discover infrastructure boundary

The API persists authorised inputs in PostgreSQL before queue publication. A worker receives only the job UUID. Core shares lease fencing and recovery with Director and isolates messages by project and channel. Discover handlers remain disconnected. Private WAV staging checks the active job and current approval before and after upload. See the [registration and approval gates](INTEGRATION.md#future-registration-and-review-gates).

## Privacy lifecycle

Studio sends expected head and privacy version to Core. The deterministic scanner supplies review hints for saved text. A future detector must implement the Detector interface and coordinate any external processing through the shared adapter. No provider receives text for this scan. The server resolves choices against its own finding offsets and writes through the existing revision repository.

```mermaid
flowchart LR
  Draft --> Scan[Automatic or manual review]
  Scan --> Decisions
  Decisions -->|Text changed| Draft
  Decisions -->|Completed without edits| Reviewed
  Reviewed -->|Explicit approval| Approved
  Approved -->|Revoke| Reviewed
  Approved -->|Edit or restore| Draft
  Approved -->|Separate grant and verified output required| Blocked[Export unavailable]
```

Director snapshots privacy_version and filters context by it. It rechecks ownership, head and version under the worker lease before completion. When enabled, detected details, incomplete review or an empty scan selection require review before using saved text. Planning and drafting confer no approval. Translation and narration require a current grant even if scanning is disabled. Studio suggestions still require manual saving.
