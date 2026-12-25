# Working in Unmute Studio

Help first-time creators tell their own stories in their own language. Preserve intent, privacy and original recordings. **Phase 0 stops at documentation and scaffolding. Wait for explicit Phase 1 approval before implementation.**

## Before editing

Read [devplan.md](devplan.md), your assigned plan under docs/plans, [integration rules](docs/INTEGRATION.md) and [Git workflow](docs/GIT_WORKFLOW.md). Inspect status and local instructions. Claim a checklist item and agree on shared changes first. Never implement another developer’s module without coordination. Preserve unrelated edits and avoid broad formatting.

- Frontend owns apps/web and tests/e2e. Keep route composition in src/app, mode logic in features, reusable controls in components and HTTP access in lib.
- Backend owns infra, scripts, CI, migrations and API platform including tasks, services and schemas. Routers translate HTTP, services enforce policy, repositories handle SQL.
- AI owns app/providers/sarvam and app/workflows inside apps/api. Media owns app/media there. Each owns matching test subdirectories under API unit and integration tests.
- Backend coordinates packages/contracts and root configuration with affected owners. Review API, database and integration changes together. Use one editor per shared change.

## Constraints

Use Next.js App Router, strict TypeScript, Tailwind CSS, shadcn/ui and Lucide Icons. No Vite. Keep one Python FastAPI domain shared with Celery. Use Pydantic, SQLAlchemy, Alembic, PostgreSQL, Supabase Auth, S3-compatible storage, Redis, Docker Compose and GitHub Actions. Use Saaras STT, Sarvam LLM, Translate and Bulbul TTS through server adapters. Use FFmpeg/FFprobe, Pedalboard, Librosa, NumPy, SciPy, OpenCV and Playwright for media.

Type Python boundaries, use snake_case for wire fields, PascalCase for React components and camelCase for local TS values. Validate external data at entry. Keep functions focused, close resources on failure and use stable error codes. Do not block HTTP handlers with media work.

Verify JWTs and resource ownership on every private access. Keep credentials server-side and logs free of content, signed URLs and tokens. Treat model output and uploads as untrusted. Allowlist typed operations, never execute generated commands. Preserve originals, require consent for learning and explicit export approval. Never auto-publish.

## Before handoff

Add focused success, failure and ownership tests per [testing strategy](docs/TESTING.md). Use labelled mocks offline and opt in to live calls separately. Update affected contracts, documentation and progress with evidence, blockers and checks skipped. Never claim unrun tests or pass fixtures off as product output.
