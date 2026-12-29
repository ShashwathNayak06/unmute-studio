# Unmute Studio

**You express. We create.** An agentic AI content creation studio for the Sarvam Year-End Hackathon. Target track “Post More Online” awaits eligibility confirmation.

**Combined development** · Work from integration/phase-3. [Start the local stack](docs/DEVELOPMENT.md#integration-checkout), review the [two-session roadmap](devplan.md) and see [Sachit’s handoff](docs/INTEGRATION.md#current-integration-branch-handoff). Express and Perform use Studio for private review and approval. Discover integration is ongoing. Hosted two-account verification remains open.

New teammates start from the [Phase 1 foundation](docs/PHASE_1.md) on `origin/develop` and work on individual branches. The shared API, private storage interface and ping worker run locally. Live Supabase and Sarvam checks require credentials.

> We are not helping creators create more. We are helping more people become creators.

A first post can stall over fear of judgement, language, editing skills or simply finding a story. The planned studio starts with a thought, conversation or performance and keeps the creator in control of the final cut.

- **Express** turns speech or text into editable posts, carousel slides and narrated faceless reels.
- **Perform** cleans up a recording, aligns separate tracks and previews a captioned performance beside its original.
- **Discover** interviews the creator in their language and saves promising stories to an Idea Bank.

The Creative Director proposes typed edits. Personality DNA uses approved preferences. Identity Shield keeps drafts private and requires review before download.

## Technology stack

A separate Next.js App Router client (TypeScript, Tailwind CSS, shadcn/ui, Lucide) calls a Python FastAPI modular monolith. Supabase Auth supplies JWTs. Pydantic validates inputs, SQLAlchemy and Alembic manage PostgreSQL state. Redis queues Celery work. API and workers share private S3-compatible storage, using Floci for local S3 tests.

Server adapters connect Saaras transcription, Sarvam LLM drafting, Sarvam Translate localisation and Bulbul narration. FFprobe, FFmpeg, Pedalboard, Librosa, NumPy, SciPy, OpenCV and Playwright handle inspection, processing and rendering. Docker and Compose support planned local builds. GitHub Actions remains optional until the core works.

## Team and required reading

Before coding, read [AGENTS.md](AGENTS.md), [devplan.md](devplan.md), [integration contracts](docs/INTEGRATION.md), [Git workflow](docs/GIT_WORKFLOW.md) and your linked plan. Each member owns both the frontend and backend of their feature, including tests. Claim your first checklist item and confirm your approved scope.

| Area | Responsibility |
| --- | --- |
| [Express & Personality DNA · Shreya](docs/plans/EXPRESS.md) | Voice and text, Personality DNA, STT, LLM and carousels |
| [Perform Studio · Vishwas](docs/plans/PERFORM.md) | Upload, enhancement, sync, captions and performance MP4 |
| [Discover & Multilingual Content · Sachit](docs/plans/DISCOVER.md) | Interviews, ideas, Translate and narration |
| [Core Platform & Content Studio · Shashwath](docs/plans/CORE_STUDIO.md) | Platform, Director, Identity Shield, faceless rendering and deployment |


Each feature spans apps/web/src/features, apps/api/app and its own tests. All four share one database, broker and worker infrastructure. Core connects private projects, jobs and assets to a unified Studio for editing, previews and approved downloads. Start with [labelled contract fixtures](packages/contracts/README.md) while dependencies are in progress.

## Prerequisites

Use a POSIX shell with GitHub repository access and permission to push your branch. The [local guide](docs/DEVELOPMENT.md) records the tested runtime versions.

| Tool | Requirement for this guide |
| --- | --- |
| Python | 3.14 with `python3.14`, venv and pip. Tested with 3.14.10 |
| Node.js | 24+ per project guide, Dockerfile uses 24. Tested with 26.15.1 |
| npm | Compatible with your Node version, `npm ci` and lockfile v3. Tested with 12.2.3, no exact pin |
| Git | Use 2.23+ for `git switch`. No repository pin |
| Docker | Running engine accessible to your user. No engine version pinned |
| Docker Compose | v2 or newer with `docker compose up --wait` |
| Make | GNU Make with `CURDIR` and exported PATH. No version pinned |

```bash
python3.14 --version
node --version
npm --version
git --version
docker version
docker compose version
make --version
```

## Clone and publish your branch

```bash
git clone https://github.com/ShashwathNayak06/unmute-studio.git
cd unmute-studio
git fetch origin
git branch -a
```

Run **only your own block** if your branch is absent locally and remotely. For an existing branch follow [the Git guide](docs/GIT_WORKFLOW.md). Shashwath already has `feature/core-studio`.

**Shreya**

```bash
git switch --no-track -c feature/express origin/develop
git push -u origin feature/express
```

**Vishwas**

```bash
git switch --no-track -c feature/perform origin/develop
git push -u origin feature/perform
```

**Sachit**

```bash
git switch --no-track -c feature/discover origin/develop
git push -u origin feature/discover
```

`main` is the stable release branch. Open feature pull requests against `develop`, the shared integration branch. Sync regularly. Coordinate shared files with Shashwath before editing, especially router and task registration, migrations, provider interfaces, contracts and lockfiles. See [ownership and review rules](docs/INTEGRATION.md#shared-file-coordination).

## First run

Start Docker. From the repository root, run these in order. Let setup generate the root `.env` with local credentials before editing it. An existing file is preserved.

```bash
make setup
make infra
make migrate
test -f apps/web/.env.local || cp apps/web/.env.example apps/web/.env.local
git check-ignore .env apps/web/.env.local
```

Expect both file paths from the last command. Keep both files local. Setup installs dependencies in `.venv` and `apps/web`. Infrastructure starts PostgreSQL, Redis and Floci and provisions the local bucket. Use synthetic fixtures only in Floci. Migration applies Alembic revisions and checks for drift.

### Shared development configuration

Use the existing Supabase project. Set these three lines in **apps/web/.env.local**. Next.js bundles them for the browser. Only the [publishable key](https://supabase.com/docs/guides/api/api-keys) belongs here.

```dotenv
NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1
NEXT_PUBLIC_SUPABASE_URL=https://pqqzzqlolnjudmwhshbt.supabase.co
NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=sb_publishable_WHy6_TnjbutKw8W5JwYadA_CoGXJfNe
```

Update the matching lines in **.env at repository root** for FastAPI. Preserve the generated database, broker, storage and limit settings. The root file alone cannot configure Next.js.

```dotenv
WEB_ORIGIN=http://localhost:3000
SUPABASE_JWT_ISSUER=https://pqqzzqlolnjudmwhshbt.supabase.co/auth/v1
SUPABASE_JWT_AUDIENCE=authenticated
SUPABASE_JWKS_URL=https://pqqzzqlolnjudmwhshbt.supabase.co/auth/v1/.well-known/jwks.json
```

### Personal Sarvam access

Each teammate has individual hackathon credits. Sign in to the [Sarvam dashboard](https://indus.sarvam.ai/) with your credited account, generate your own API key and paste it after `SARVAM_API_KEY=` in the **root .env** only. Never share it, commit it or put it in the web app. Leave model settings blank pending adapter verification. Offline tests work without this key. Read the [official documentation](https://docs.sarvam.ai/) and [adapter guide](docs/SARVAM.md) before live calls.

## Start the studio

Open four terminals at the repository root. Run one command per terminal and leave it running.

| Terminal | Command | Purpose |
| --- | --- | --- |
| 1 | `make api` | FastAPI on port 8000 |
| 2 | `make worker` | Celery interactive and media queues |
| 3 | `make beat` | One scheduler for periodic job recovery |
| 4 | `make web` | Next.js on port 3000 |

Open [the app](http://localhost:3000). On the Core branch, sign in to see API status in the sidebar. Inspect [liveness](http://localhost:8000/api/v1/health/live), [readiness](http://localhost:8000/api/v1/health/ready), [Swagger UI](http://localhost:8000/docs) or [OpenAPI JSON](http://localhost:8000/openapi.json). Readiness checks local dependencies. Use an authorised development account at [/login](http://localhost:3000/login) for private API access.

## Check your work

```bash
make lint
make test
make integration
make build
```

Lint includes Ruff, TypeScript and ESLint. Unit tests use offline fixtures. Integration needs migrated services and a running worker. Pause beat during cancellation tests. Stop the web dev server before the production build. For [browser checks](docs/DEVELOPMENT.md#checks-and-troubleshooting) on the Core branch, stop the web dev server and leave ports 3014 and 8014 free. The Phase 1 test on develop uses the running web and API servers instead. Review `git status --short` and `git diff --cached` before committing.

## Troubleshooting

- **Setup fails** — Check that `python3.14` and npm are on PATH. An empty pre-created root file skips credential generation. Preserve existing files and consult [environment setup](docs/DEVELOPMENT.md#environment) before changing initialized credentials.
- **Docker unavailable** — Start Docker Desktop or the engine, check `docker info` and user permissions, then retry `make infra`. Inspect `docker compose --env-file .env -f infra/compose.yaml ps`.
- **Address in use** — Check ports 3000, 8000, 15432, 16379 and 19000 for another checkout. Avoid stopping someone else's services. Keep the web origin and API URL aligned.
- **Missing configuration or 401** — Check the two file locations, project match and account session. Restart web and API after changes. Restart the worker after setting your personal Sarvam key.
- **503 or pending jobs** — Check readiness, migrations and the worker queues. See [diagnostics and safe shutdown](docs/DEVELOPMENT.md#checks-and-troubleshooting).

## Documentation

- [Product and priorities](docs/PROJECT_SPECIFICATION.md) · [Demo walkthrough](docs/DEMO.md)
- [Architecture](docs/ARCHITECTURE.md) · [Software design](docs/SDD.md) · [PostgreSQL design](docs/DATABASE.md)
- [REST reference](docs/API.md) · [Integration contracts](docs/INTEGRATION.md) · [Sarvam adapters](docs/SARVAM.md)
- [Local development](docs/DEVELOPMENT.md) · [Testing](docs/TESTING.md) · [Git workflow](docs/GIT_WORKFLOW.md)

## Integrated release candidate

Use `integration/phase-3` for the combined app. Run Python 3.14, install the API requirements and run `.venv/bin/playwright install chromium` as the worker user. Install FFmpeg with libass, FFprobe, util-linux and Noto fonts. Keep Express fixture mode unset. Run the [combined checks](docs/TESTING.md#release-validation) before the [demo](docs/DEMO.md).

In Discover, send a short recording after reviewing it. Save the story in the Idea Bank and select it from Express. Use Studio to review the post and explicitly approve it. Discover → Multilingual accepts an approved post or faceless script. Translation creates a new revision requiring fresh approval. Check caption timing before rendering. Each download requires separate export consent. Identity Shield cannot guarantee anonymity.

The [Linux deployment guide](docs/DEVELOPMENT.md#linux-production) covers the production Compose configuration. Keep production credentials outside the checkout.
