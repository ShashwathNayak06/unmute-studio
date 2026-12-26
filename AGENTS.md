# Working in Unmute Studio

Help first-time creators tell their own stories in their own language. Preserve intent, privacy and original recordings. Start with the [team setup guide](README.md). Work only within the Phase 2 scope explicitly authorised for your owner.

## Before editing

Read AGENTS.md, [devplan.md](devplan.md), your assigned feature plan, [integration rules](docs/INTEGRATION.md) and [Git workflow](docs/GIT_WORKFLOW.md). Inspect status and local instructions. Claim a checklist item first. Work only on your assigned feature, including its frontend, backend, endpoints and tests. Coordinate before touching another owner’s files. Preserve unrelated edits.

- [Shreya](docs/plans/EXPRESS.md) owns Express, Personality DNA, STT, LLM, Director plan proposals and carousel rendering.
- [Vishwas](docs/plans/PERFORM.md) owns Perform, inspection, sound, sync and performance video.
- [Sachit](docs/plans/DISCOVER.md) owns Discover, ideas, multilingual controls, Translate and TTS.
- [Shashwath](docs/plans/CORE_STUDIO.md) owns the shared shell, Studio, Director orchestration, privacy, faceless output, data, jobs, infrastructure and deployment.

Each developer owns their route entry under apps/web/src/app and corresponding feature folders. Shreya owns express, Vishwas perform, Sachit discover and Shashwath studio. Change only your entry and feature files for routine work. Follow [shared-file coordination](docs/INTEGRATION.md#shared-file-coordination) for cross-feature changes.

Keep features in apps/web/src/features and feature-specific routers, schemas, services, workflows and tasks in apps/api/app. Routers translate HTTP, services enforce policy and repositories handle SQL. Maintain feature tests under apps/web, apps/api/tests and tests/e2e. Respect existing contracts and reuse the documented provider adapters. Never duplicate integrations. Document changes in packages/contracts and affected guides with consumer review. Coordinate schema, lockfile and shared route edits with Shashwath.

## Constraints

Use Next.js App Router, strict TypeScript, Tailwind CSS, shadcn/ui and Lucide Icons. No Vite. Keep one Python FastAPI domain shared with Celery. Use Pydantic, SQLAlchemy, Alembic, PostgreSQL, Supabase Auth, S3-compatible storage, Redis, Docker Compose and optional GitHub Actions once the core works. Use Saaras STT, Sarvam LLM, Translate and Bulbul TTS through server adapters. Use FFmpeg/FFprobe, Pedalboard, Librosa, NumPy, SciPy, OpenCV and Playwright for media.

Type Python boundaries, use snake_case for wire fields, PascalCase for React components and camelCase for local TS values. Validate external data at entry. Keep functions focused, close resources on failure and use stable error codes. Do not block HTTP handlers with media work.

Verify JWTs and resource ownership on every private access. Keep credentials server-side and logs free of content, signed URLs and tokens. Treat model output and uploads as untrusted. Allowlist typed operations, never execute generated commands. Preserve originals, require consent for learning and explicit export approval. Never auto-publish.

## Before handoff

Add focused success, failure and ownership tests per [testing strategy](docs/TESTING.md). Use labelled mocks offline and opt in to live calls separately. Update affected contracts, documentation and progress with evidence, blockers and checks skipped. Report incomplete and unverified work explicitly. Never claim unrun tests or pass fixtures off as product output.

## Progress documentation

For every subphase update devplan.md for overall progress and the assigned owner's existing plan for implementation details, checks, limitations and pending tasks. Core Studio work belongs in docs/plans/CORE_STUDIO.md. Update affected technical guides and shared contracts. Give completion reports directly in the Codex conversation. Do not create separate subphase Markdown reports or change another owner's plan.
