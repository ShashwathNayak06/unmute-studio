# Full-stack delivery roadmap

See [team onboarding](README.md) and the [approved Phase 1 foundation](docs/PHASE_1.md). Shashwath implemented Phase 2A on `feature/core-studio`. See [local checks and live gaps](docs/plans/CORE_STUDIO.md#phase-2a-evidence). The [Studio editor and revisions](docs/plans/CORE_STUDIO.md#phase-2b) are verified locally. Phases describe delivery timing. [P0](docs/PROJECT_SPECIFICATION.md) covers all three creation modes, live Sarvam, basic personality and privacy, enhanced performances, multilingual narration, faceless video, carousels and approved downloads. P1 improvements and P2 product extensions remain optional.

## Phase 0 — Shared scaffolding and planning · complete

- [x] Establish one monorepo, architecture, data contracts and empty directories.
- [x] Revise ownership around four end-to-end features and [feature branches](docs/GIT_WORKFLOW.md).
- [x] Obtain explicit approval before starting Phase 1.

## Phase 1 — Shared runnable foundation

- [x] Shashwath initialises one Next.js App Router application and one FastAPI application. Agree on runtime pins, shared navigation, accessible controls, error states and typed HTTP conventions.
- [x] Configure local PostgreSQL, Alembic, Supabase verification, private storage, Redis and Celery. Check health, fixture authentication, owner-scoped upload and job polling.
- [x] Publish common contracts, feature boundaries, labelled fixtures and local tests. Verify with signed fixture JWTs. Live Supabase login awaits two confirmed test accounts.
- [ ] All owners agree on [interfaces](docs/INTEGRATION.md), labelled fixtures, cancellation, provider client and caption cues. Choose an authorised test language pair.
- [x] G1 technical checks pass locally. Web reaches the API, a worker records a visible result and shared success and failure examples validate. Owner sign-off remains open.

## Team readiness · Shashwath

- [x] Separate /express, /perform, /discover and /studio entry points with unchanged placeholders. See [assigned routes and registration rules](docs/INTEGRATION.md#shared-file-coordination).
- [x] Document [credential setup](docs/DEVELOPMENT.md#credential-setup-and-verification). Local secrets remain outside Git. Live authentication and Sarvam checks are pending configuration.
- [x] Repeat backend suites, lint, type checks, web production build and browser navigation. Review the [handoff report](docs/PHASE_1.md).
- [x] Publish the approved foundation at `fb3b2ce` on main and develop. Preserve the existing feature/core-studio branch.
- [x] Transfer branch creation and publication to each [feature owner](docs/GIT_WORKFLOW.md). Shreya, Vishwas and Sachit each start from origin/develop. Confirm assigned scope before implementation. Core Studio implementation approval extends through 2E.

## Phase 2 — Parallel feature development

Each owner delivers UI, endpoints, business logic and tests in one feature branch. Follow the linked checklists.

| Owner and plan | First independent milestone | P0 exit | Status |
| --- | --- | --- | --- |
| Shreya · [Express](docs/plans/EXPRESS.md) | Correct a transcript and review style suggestions | Download a grounded post and ordered carousel | Planned |
| Vishwas · [Perform](docs/plans/PERFORM.md) | Inspect and align controlled tracks | Compare sound and download a validated captioned MP4 | Planned |
| Sachit · [Discover](docs/plans/DISCOVER.md) | Save and reopen an interview story | Reuse it in Express and preview localised narration | Planned |
| Shashwath · [Core Studio](docs/plans/CORE_STUDIO.md) | Resume a private project and cancel a job | Enforce approvals and export a faceless reel | 2E implemented locally, live integrations pending |

### Core Studio · Phase 2A

- [x] Connect persistent Supabase auth, confirmation guidance, recovery, session verification, sign-out and protected navigation.
- [x] Connect the dashboard, project metadata, status, filters, archive, restore and Studio entry to FastAPI.
- [x] Check local ownership with signed fixtures and run Playwright against the actual local project API.
- [ ] Verify hosted confirmation, email redirects, recovery and isolation with two authorised accounts. Request consumer review of the [project contract](packages/contracts/README.md).
- [x] Received Phase 2B approval for text editing and revision management.

### Core Studio · Phase 2B

- [x] Shashwath implemented owner-scoped version history, a manual text editor, preview, restore and stale-edit comparison on feature/core-studio.
- [x] Checked schema upgrade and rollback in isolation, concurrent writes, access denial, UI regressions and production build. See [verification details](docs/plans/CORE_STUDIO.md#phase-2b).
- [ ] Review the [text handoff](docs/INTEGRATION.md#studio-text-handoff) with affected consumers. Hosted two-account authentication is still pending.

### Core Studio · Phase 2C

- [x] Shashwath implemented [Director orchestration](docs/plans/CORE_STUDIO.md#phase-2c) on feature/core-studio with private messages, plan review, leased dispatch, cancellation and manual revision handoff.
- [x] Core delivered [Discover shared infrastructure A–C](docs/INTEGRATION.md#discover-core-handoff). Independent checks passed with 25 unit tests, 12 integration tests and six browser checkpoints. Combined Discover execution awaits approval.
- [x] Verify migration, 25 unit and 7 integration tests, browser regressions with fixtures, lint, type checks and production build. Live AI is unavailable.
- [ ] Review [shared interfaces](docs/INTEGRATION.md#director-dispatch) with adapter owners. Keep unavailable handlers and missing approvals blocked. Further implementation requires explicit approval.

### Core Studio · Phase 2D

- [x] Implement [Identity Shield](docs/plans/CORE_STUDIO.md#phase-2d), immutable text redaction, review and explicit revision approval with revocation. Provide an approved text projection and a separate export contract.
- [x] Verify 38 unit tests, 14 local integration tests, seven browser checkpoints, schema migration cycle, lint and production build.
- [ ] Hosted authentication and joint feature acceptance remain open. Phase 2D was published at b6d1fdf.

### Core Studio · Phase 2E

- [x] Implement [faceless rendering and private exports](docs/plans/CORE_STUDIO.md#phase-2e), active lease checks, durable manifests, separate consent and Studio job history.
- [x] Verify real H.264/AAC render and playback using synthetic speech, text integrity, worker recovery, revocation and access denial. See [local evidence](docs/TESTING.md#render-and-download-checks).
- [ ] Await explicit approval for publication and separate cross-feature integration. Hosted two-account verification, live Sarvam and combined producer acceptance remain open.

## Phase 3 — Incremental integration

Begin during Phase 2 as soon as any interface is usable. Merge small reviewed changes into develop daily where possible.

- [ ] Connect feature routes, shared adapters, project and asset references and job handlers incrementally. Exercise cancellation and recovery on each path.
- [ ] G2 demonstrates live Saaras and LLM through Express to approved text download.
- [ ] G3 verifies Discover → Express, performance sync and captions, carousel PNGs and Translate → Bulbul → faceless MP4. Verify consent withdrawal and stale approvals. Parallel joins can precede G2.

## Phase 4 — Testing and polish

- [ ] Run [browser and security checks](docs/TESTING.md), verify all four live adapters, validate media and unify mobile, keyboard and multilingual UI behaviour.
- [ ] Fix P0 failures, repeat tests on demo hardware and record timings. G4 requires all journeys with real services and no fixture substitution.

## Phase 5 — Hackathon readiness

- [ ] Shashwath deploys compatible web, API and worker builds with protected secrets. Verify redirects, storage, queue recovery and rehearse migration rollback and restore.
- [ ] Confirm track eligibility and recording permissions. Rehearse the [demo](docs/DEMO.md), update setup and limitations, repeat final checks on the deployed build and prepare submission materials.

## Tracking and blockers

At each sync update plan boxes and table with Planned, Active, Blocked or Verified, PR, test evidence and next dependency. Shashwath coordinates hosting and Supabase. Shreya and Sachit verify provider access, language coverage and budget. Vishwas benchmarks authorised media and proposes limits. Use offline fixtures while blocked and escalate unresolved P0 risks at the next sync.
