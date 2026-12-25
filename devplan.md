# Parallel delivery roadmap

Phase numbers describe timing. P0 describes required hackathon outcomes, P1 optional improvements and P2 later product work. See [scope](docs/PROJECT_SPECIFICATION.md). Only Phase 0 is authorised.

## Phase 0 · shared baseline

- [x] Inspect root and add trackable module directories, ignore rules and blank credential template.
- [x] Propose boundaries, REST and storage contracts, acceptance gates and [branch policy](docs/GIT_WORKFLOW.md).
- [x] Prepare independent work queues below.
- [ ] Obtain explicit approval to start Phase 1.

## Phase 1 · common foundation, concurrent starts

After approval, agree on contract v1 examples, runtime versions and a fixture language pair. Each lane can start with local examples while infrastructure is pending.

| Lane and checklist | Foundation exit | Next parallel slice | Status / evidence |
| --- | --- | --- | --- |
| [Backend](docs/plans/BACKEND.md) | API health, verified identity, migrated DB, private upload, queued test job | Persist revisions and gate downloads | Planned |
| [AI](docs/plans/AI_ENGINE.md) | Typed provider ports, offline cases, first live transcript | Express, interview, translation and narration | Planned |
| [Media](docs/plans/MEDIA_ENGINE.md) | Probe fixture and validate derivative | Perform, carousel, faceless render | Planned |
| [Frontend](docs/plans/FRONTEND.md) | App shell, session and fixture client | Three modes, Studio and settings | Planned |

- [ ] G1 contract gate. All lanes consume the same success and failure examples. Clean local setup works and a worker records a result visible through the API.
- [ ] G2 vertical slice. Authenticated voice upload reaches real Saaras and LLM, editable post and approved text download. AI proceeds to Discover while Media benchmarks Perform.
- [ ] G3 parallel joins. Save and reopen an interview idea, convert it into content, align and enhance a performance, render carousel PNGs and a translated Bulbul reel. Exercise consent withdrawal and stale export rejection across modes.
- [ ] G4 release candidate. Run [test matrix](docs/TESTING.md), resolve P0 failures and record timings on demo hardware. All live paths must pass without fixture substitution.

## Deployment and readiness

- [ ] Backend prepares separate web, API and worker releases, managed state, secret injection and migration rollback rehearsal. Frontend verifies allowed origin and auth redirects.
- [ ] Deploy to staging after G3. Check readiness, queue recovery, private storage and cross-user denial. Restore prior builds on regression with compatible schema.
- [ ] Confirm track eligibility, recording permissions, provider budget and demo languages. Rehearse [seven steps](docs/DEMO.md) after G4 and tag only an approved build.

## Tracking and blockers

At daily integration, lane owners update their plan boxes and the table with PR, test evidence, next dependency and blocker owner. Use Planned → Active → Blocked or Verified. A gate closes only with linked evidence from affected lanes.

Backend needs Supabase configuration, storage and host capacity for live deployment. AI needs server credentials and verified provider support. Media needs authorised fixtures and measured limits. Frontend needs redirect URLs and agreed wire examples. Use [offline contracts](docs/INTEGRATION.md) until dependencies arrive. Escalate unresolved P0 blockers at the next sync. Defer P1/P2 work until gates pass.
