# Unmute Studio

**You express. We create.** An agentic AI content creation studio for the Sarvam Year-End Hackathon. Target track “Post More Online” awaits eligibility confirmation.

**Phase 1 · shared foundation.** [Set up the workspace](docs/DEVELOPMENT.md) and review the [verification report](docs/PHASE_1.md). The web shell, protected project API, private storage interface and ping worker run locally. Creation modes remain placeholders. Live Supabase and Sarvam checks require credentials.

> We are not helping creators create more. We are helping more people become creators.

A first post can stall over fear of judgement, language, editing skills or simply finding a story. The planned studio starts with a thought, conversation or performance and keeps the creator in control of the final cut.

- **Express** turns speech or text into editable posts, carousel slides and narrated faceless reels.
- **Perform** cleans up a recording, aligns separate tracks and previews a captioned performance beside its original.
- **Discover** interviews the creator in their language and saves promising stories to an Idea Bank.

The Creative Director proposes typed edits. Personality DNA uses approved preferences. Identity Shield keeps drafts private and requires review before download.

## Planned system

A separate Next.js App Router client (TypeScript, Tailwind CSS, shadcn/ui, Lucide) calls a Python FastAPI modular monolith. Supabase Auth supplies JWTs. Pydantic validates inputs, SQLAlchemy and Alembic manage PostgreSQL state. Redis queues Celery work. API and workers share private S3-compatible storage, using Floci for local S3 tests.

Server adapters connect Saaras transcription, Sarvam LLM drafting, Sarvam Translate localisation and Bulbul narration. FFprobe, FFmpeg, Pedalboard, Librosa, NumPy, SciPy, OpenCV and Playwright handle inspection, processing and rendering. Docker and Compose support planned local builds. GitHub Actions remains optional until the core works.

## Repository guide

Start with [agent rules](AGENTS.md), the [parallel roadmap](devplan.md) and the plan for your area.

| Area | Responsibility |
| --- | --- |
| [Express · Shreya](docs/plans/EXPRESS.md) | Voice and text, Personality DNA, STT, LLM and carousels |
| [Perform · Vishwas](docs/plans/PERFORM.md) | Upload, enhancement, sync, captions and performance MP4 |
| [Discover · Sachit](docs/plans/DISCOVER.md) | Interviews, ideas, Translate and narration |
| [Core Studio · Shashwath](docs/plans/CORE_STUDIO.md) | Platform, Director, Identity Shield, faceless rendering and deployment |
| packages/contracts | Shared contract guide and labelled examples |

Each feature spans apps/web/src/features, apps/api/app and its own tests. All four share one database, broker and worker infrastructure.

## Documentation

- [Product and priorities](docs/PROJECT_SPECIFICATION.md) · [Demo walkthrough](docs/DEMO.md)
- [Architecture](docs/ARCHITECTURE.md) · [Software design](docs/SDD.md) · [PostgreSQL design](docs/DATABASE.md)
- [REST reference](docs/API.md) · [Integration contracts](docs/INTEGRATION.md) · [Sarvam adapters](docs/SARVAM.md)
- [Local development](docs/DEVELOPMENT.md) · [Testing](docs/TESTING.md) · [Git workflow](docs/GIT_WORKFLOW.md)
