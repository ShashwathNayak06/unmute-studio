# Unmute Studio

**You express. We create.** An agentic AI content creation studio for the Sarvam Year-End Hackathon. Target track “Post More Online” awaits eligibility confirmation.

**Phase 0 only.** This repository contains plans and directory markers. No application, services, migrations or runnable demo exist yet.

> We are not helping creators create more. We are helping more people become creators.

A first post can stall over fear of judgement, language, editing skills or simply finding a story. The planned studio starts with a thought, conversation or performance and keeps the creator in control of the final cut.

- **Express** turns speech or text into editable posts, carousel slides and narrated faceless reels.
- **Perform** cleans up a recording, aligns separate tracks and previews a captioned performance beside its original.
- **Discover** interviews the creator in their language and saves promising stories to an Idea Bank.

The Creative Director proposes typed edits. Personality DNA uses approved preferences. Identity Shield keeps drafts private and requires review before download.

## Planned system

A separate Next.js App Router client (TypeScript, Tailwind CSS, shadcn/ui, Lucide) calls a Python FastAPI modular monolith. Supabase Auth supplies JWTs. Pydantic validates inputs, SQLAlchemy and Alembic manage PostgreSQL state. Redis queues Celery work. API and workers share private S3-compatible storage, optionally MinIO locally.

Server adapters connect Saaras transcription, Sarvam LLM drafting, Sarvam Translate localisation and Bulbul narration. FFprobe, FFmpeg, Pedalboard, Librosa, NumPy, SciPy, OpenCV and Playwright handle inspection, processing and rendering. Docker, Compose and GitHub Actions are planned for reproducible builds and checks.

## Repository guide

Start with [agent rules](AGENTS.md), the [parallel roadmap](devplan.md) and the plan for your area.

| Area | Responsibility |
| --- | --- |
| [Backend](docs/plans/BACKEND.md) | apps/api platform, migrations, infra, scripts and .github/workflows |
| [AI](docs/plans/AI_ENGINE.md) | apps/api/app/providers/sarvam and workflows |
| [Media](docs/plans/MEDIA_ENGINE.md) | apps/api/app/media |
| [Frontend](docs/plans/FRONTEND.md) | apps/web and tests/e2e |
| packages/contracts | Future shared schemas and labelled examples |

## Documentation

- [Product and priorities](docs/PROJECT_SPECIFICATION.md) · [Demo walkthrough](docs/DEMO.md)
- [Architecture](docs/ARCHITECTURE.md) · [Software design](docs/SDD.md) · [PostgreSQL design](docs/DATABASE.md)
- [REST reference](docs/API.md) · [Integration contracts](docs/INTEGRATION.md) · [Sarvam adapters](docs/SARVAM.md)
- [Local development](docs/DEVELOPMENT.md) · [Testing](docs/TESTING.md) · [Git workflow](docs/GIT_WORKFLOW.md)
