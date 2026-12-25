# Planned architecture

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
  C --> M[Media engine]
```

Deploy Next.js separately. FastAPI and Celery run the same modular monolith in distinct processes. The browser uses Supabase for sign-in and refresh. API dependencies verify token signature, issuer, audience and expiry against configured project keys, map subject to user and scope all reads and writes. Server-rendered requests forward only the current session. Keep private responses out of shared caches.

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
  Worker->>DB: Commit verified output references and success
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

Use Compose locally for PostgreSQL, Redis and optionally MinIO alongside app processes. Build web and shared API/worker images through GitHub Actions. In staging route HTTPS to web and API, isolate broker, database and workers on private networks and restrict storage credentials to required objects. Run Alembic once per release before compatible replicas roll out. Scale media workers separately from conversational work. Monitor queue age, provider errors, render time and scratch utilisation.
