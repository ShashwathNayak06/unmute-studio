# Proposed verification strategy

Run make test, make integration and make lint from the root. Use node tests/e2e/foundation.mjs with migrated local infrastructure and no existing Next dev server in this checkout. See [authentication coverage](plans/CORE_STUDIO.md#phase-2a-evidence) and [revision checks](plans/CORE_STUDIO.md#phase-2b). The migration test creates and removes a uniquely named schema in local PostgreSQL. Use a development user with schema creation rights. Never downgrade the working database to test rollback. Browser tests use a test-only signing key and intercepted Supabase responses. Real API calls use local PostgreSQL. Integration tests leave archived synthetic projects and fixture objects in the local stack. Keep beat stopped during deterministic cancellation tests. For future features separate deterministic offline checks from explicit live gates. Use pytest under apps/api/tests, component tests under apps/web and Playwright journeys in tests/e2e. Local checks and any optional CI should block network calls to paid providers by default.

| Layer | Cases | Pass condition |
| --- | --- | --- |
| Unit | Owner checks, revision comparison, plan validation, consent filtering, cue timing, UI state transitions | Success and rejection asserted without external services |
| Contract | Validate shared request, result and error examples with Pydantic and web types | Producers and consumers accept valid examples and reject invalid variants |
| Integration | Disposable PostgreSQL, Redis, worker and private S3 store with mocked Sarvam | Migrate cleanly, recover interrupted work, deduplicate outputs and survive reload |
| Browser | Sign in, complete each mode, edit, approve, download and reopen | Correct file and current revision, keyboard access and recoverable failure UI |
| Live | Explicit staging-only Saaras, LLM, Translate and Bulbul calls | Reviewer confirms meaning, supported language and playable speech |

## Feature evidence

Each owner maintains component, API, ownership and browser tests for their feature. Shreya covers Express, learning consent, PNGs and planner schemas. Vishwas covers Perform audio, alignment and MP4. Sachit covers interviews, idea conversion, translation and narration. Shashwath covers platform access, Director enforcement, faceless rendering and cross-feature journeys.

Test queued and running cancellation, repeated cancellation, foreign owners, completion races, reload and late worker delivery. CANCELLED must stop polling and retries, preserve inputs and expose no outputs. A successful job that wins the race remains successful.

## Fixtures and media

Use labelled development fixtures with licence or consent, expected transcript, language, checksum and cleanup owner. Include speech with names and numbers, original singing, a known audio offset with sync markers near both ends, silence, corrupt input, portrait and landscape, Unicode slides and overlapping cues. Keep private recordings out of Git. Mock throttling, malformed output, absent timing data and provider timeouts.

Probe codec, resolution, ratio, streams, timestamps and duration. Decode the full MP4 and inspect beginning, middle and end. Proposed sync target is within one output frame at both markers on the controlled fixture. Compare level, clipping and intelligibility against original, confirm no new clipping and obtain listening approval. Check captions for bounds, readable contrast and glyph coverage. Confirm ordered PNGs open and text is UTF-8. Compare original hashes after retry.

## Security and release gates

Test missing, expired and wrong-project JWTs, cross-user asset and job IDs, private bucket denial, oversized and spoofed uploads, path traversal, injected tool names, shell fragments, revoked learning consent and stale approvals. Verify logs omit secrets, generated metadata excludes source location and download fails until explicitly approved.

Run offline checks on PRs. Run live smoke tests using [Sarvam procedure](SARVAM.md) with protected credentials and budget approval. Capture build ID, environment, timings, outcome and redacted evidence. G4 requires all [demo steps](DEMO.md), two-account isolation, clean setup and recovery checks to pass. A mock-only run cannot close G4. Track P1/P2 experiments separately.

## Director verification

Run the same unit, integration and browser commands above with the latest migration. Unit tests use injected adapters and reject unknown operations, extra fields, shell fragments in tool arguments, missing inputs, invalid order, unsupported languages, budget overflow and missing approvals. Production settings must reject fixture installation. Integration tests use direct worker invocation for deterministic lease loss, cancellation, provider errors, stale heads and replay. The browser test runs the dedicated Redis/Celery fixture queue. It checks that a proposal needs confirmation and a returned suggestion cannot overwrite unsaved edits. Test data is synthetic and may persist in the local database. This coverage does not certify live AI, real email authentication or export approval.

## Discover infrastructure

On local development services, run make migrate, make lint, make test and make build. Run pytest -q tests/integration from apps/api with the root virtual environment active and a local worker consuming interactive and media. Run node tests/e2e/foundation.mjs from the root with CHROMIUM_PATH set to the installed Chromium executable.

The Director-only checkpoint passed 25 unit and 7 integration tests. Shared infrastructure passed 25 unit and 12 integration tests, Ruff formatting and lint, TypeScript, ESLint, production build and six Chromium checkpoints. Alembic reported no drift. A disposable PostgreSQL schema verified legacy message language backfill, downgrade and re-upgrade. Core tests cover owner isolation, concurrent writes, cursor ties, archives, soft deletion, Floci WAV staging, failed and cancelled uploads, lease loss, recovery and cross-channel history. Browser authentication and Director output use fixtures. A recording task verifies Discover publication arguments without invoking feature code. Static signature and field comparison against 42f0f0f does not establish combined execution. Hosted two-account auth, live providers and joint worker tests remain pending.

## Identity Shield regression checks

Run make migrate, make lint, make test, make integration (local worker required), make build and the Chromium command above. For Phase 2D, 38 unit tests and 14 local integration tests passed. Alembic reported no drift. The disposable PostgreSQL schema upgraded through 450e447fe649, rolled back and upgraded again. Lint, formatting, TypeScript, production build and all seven browser checkpoints passed.

- Synthetic Unicode cases check contact, name, address, identifier and financial hints, overlapping patterns, false positives, custom text, risk acknowledgement and immutable redaction.
- Signed test identities check foreign access, mismatched project heads, archived projects, restored drafts, edit/approval races and actual database timestamps. The Director worker test revokes consent mid-plan and expects no result. Staging requires persisted approval even with a positive test callback.
- A synthetic export authority checks exact asset binding and rejects an altered digest or superseded approval. There is no production output verifier. Browser coverage includes mobile width, keyboard approval, reload and revocation. Supabase authentication is simulated. Live hosted isolation, providers and combined Discover execution remain unverified.

## Render and download checks

Use Linux with FFmpeg and FFprobe on PATH, libx264, AAC, libass with shaping, drawtext, fontconfig, Noto Sans including Kannada and Devanagari, and util-linux prlimit. Use a Chromium build that decodes H.264 and AAC. Run make infra, make migrate and make worker in the development setup. Keep beat stopped during deterministic recovery tests. Run make lint, make test, make integration, make build and node tests/e2e/foundation.mjs. The integration suite creates synthetic rows and private objects. Never point it at hosted storage.

For a manual reel, use the [isolated development launcher](DEVELOPMENT.md#local-director-fixtures) and a project/draft in the matching language. Select one exact original line below. Save, scan, complete review and approve. Choose Faceless reel and listen to the labelled voice. Check both cue timings, render, review the watermarked preview, approve that specific output, download and revoke. Use the regular media worker for text packaging.

| Language | Exact synthetic script | Cue split / end in ms |
| --- | --- | --- |
| en | Every story starts with one small step. | 1147 / 2274 |
| hi | मेरी कहानी आज शुरू होती है। | 804 / 1997 |
| kn | ನನ್ನ ಕಥೆ ಇಂದು ಆರಂಭವಾಗುತ್ತದೆ. | 650 / 2089 |

The three small PCM test WAVs in apps/api/app/media/fixtures were generated offline with eSpeak NG using espeakng-loader 0.2.4. They contain original test sentences, no recordings or music. The generator is not a runtime dependency. File digests are pinned in faceless.py. The normal service does not offer these samples. The sample label is burned into video. Live Sarvam voice quality and linguistic accuracy are outside this fixture test.

The media tests run the actual encoders, check every stream and fully decode both variants. Vertical Kannada, square Hindi and landscape English measured 2.120, 2.000 and 2.280 seconds of video respectively. Chromium verified the downloaded full vertical video and the separate 360 × 640 preview. Core integration uses local PostgreSQL, Redis, Celery and Floci with signed synthetic identities. Fault tests inject a storage error, simulate lease loss during promotion, cancel during FFmpeg execution and force a short initial lease. The restart test exits a dedicated solo worker after claim, advances the test lease expiry, invokes recovery and checks one registered output from a replacement worker. It does not test a production outage or network partition. Export tests include duplicate jobs, manifest checks, changed bytes, foreign access, revoked approval, stale head and explicit grant removal. The narration handoff test uses Core-only fixtures. No teammate handler, hosted authentication or live provider is exercised.

Phase 2E local results on migration 821cf9beabbc were 42 unit tests and 20 integration tests passed, nine Chromium checkpoints passed, Ruff checks and formatting passed, ESLint and TypeScript passed, Next.js production build passed, no Alembic drift and successful disposable downgrade/re-upgrade. FastAPI TestClient emitted a Starlette deprecation warning about httpx. Hosted two-account checks are pending because authorised credentials were unavailable.

## Combined checkout

The integrated suite passed 302 backend tests with one optional installed-Chrome test skipped. A separate integration test rendered real PNGs using Playwright Chromium, a mock LLM and signed fixture accounts. Real FFmpeg exercised all faceless presets, separate video and enhanced audio with mock cue timestamps, private preview, reviewed captions and full MP4 download decoding. PostgreSQL migration rollback and re-upgrade used a disposable schema. Alembic check reported no drift at 991ca35eae23. Ruff, TypeScript, ESLint and the Next production build passed.

The foundation browser suite passed ten checkpoints using mock Supabase and local API, PostgreSQL, S3 emulator, Redis and Celery. Chromium played the downloaded 1080 × 1920 Kannada fixture and completed mobile Perform through download. The five standalone feature journeys passed with fixture authentication and a synthetic microphone. For those tests start Next dev on localhost:3000 with NEXT_PUBLIC_SUPABASE_URL=https://fixture.invalid, NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=fixture-public and NEXT_PUBLIC_EXPRESS_FIXTURES=on. Run the express, express-drafts, express-structured, personality and perform scripts under tests/e2e with Node.

Live synthetic probes succeeded for Saaras STT, translation, narration, post and carousel generation. Two malformed post responses were rejected before a valid result. These are adapter checks. Hosted two-account authentication, sustained provider reliability and complete Discover journeys remain open. Keep mixes and original tracks under 32 MiB each. Use speech clips of at most 30 seconds. When no validated timestamps are returned, manually enter and review cue times. Studio supports single-file approval for each PNG in a batch.

## Release validation

On 2026-12-29 with migration 991ca35eae23, Alembic check found no drift. Start a dedicated worker on both queues. Keep beat stopped for fault injection. Run the following on a local synthetic database and bucket only. The final command spends API credits and sends synthetic speech and text to Sarvam. Omit UNMUTE_LIVE for offline checks.

```sh
make lint
EXPRESS_RENDER_TEST=1 make test
(cd apps/web && node --test tests/*.mjs)
make build
UNMUTE_LIVE=1 make integration
```

280 unit, 39 Node and 27 integration tests passed, including one opt-in live workflow. With the live switch off, 26 integration tests passed and one was skipped. The live test uses synthetic signed identities, Bulbul audio, inspection, Saaras, an interview, translation to Hindi, fresh approval, private narration, foreign access rejection, Idea Bank handoff, an Express post and a confirmed Director draft. Earlier malformed model responses were rejected. Two extended live runs passed after the prompt changes. This does not establish sustained reliability. The Starlette TestClient deprecation warning remains.

The foundation browser suite passed ten checkpoints. All five standalone feature scripts above passed. Run `node tests/e2e/discover.mjs` against the same fixture web server for the mobile recording lifecycle, inspection ordering, foreign asset rejection and narration after reload. Browser authentication and microphone input are synthetic. Perform and faceless playback use local media tests. No fluent review or hosted user acceptance is implied.

## Hosted browser verification

Use the production web build on localhost:3000, local API and private development services with live Sarvam and two dedicated confirmed Supabase accounts. Keep TEST_EMAIL_1, TEST_PASSWORD_1, TEST_EMAIL_2 and TEST_PASSWORD_2 in the ignored root environment. These checks spend credits, create persistent synthetic test data and sign out the test users. Use a clean dedicated Discover workspace and a short synthetic speech WAV.

```sh
UNMUTE_LIVE=1 node tests/e2e/hosted.mjs
UNMUTE_LIVE=1 HOSTED_STORY=1 SYNTHETIC_WAV=/absolute/path/to/synthetic.wav node tests/e2e/hosted.mjs
UNMUTE_LIVE=1 HOSTED_CAROUSEL=1 node tests/e2e/hosted.mjs
```

Across separate Chromium runs both accounts signed in, reloaded and logged out. Checked owner access, foreign denial, redaction, Perform, preview, export grant and revocation, Director post drafting, Hindi translation and reapproval, narration, faceless download, synthetic microphone interview, Idea Bank to Express and ordered PNG downloads. The backend and storage were local. The model occasionally returned invalid responses. No human-language or real-recording quality acceptance is implied.

For the opt-in live Personality DNA check run `UNMUTE_LIVE=1 HOSTED_PROFILE=1 node tests/e2e/hosted.mjs` with two dedicated accounts without profiles. The script uses synthetic text, verifies that a suggestion stays unsaved until selected and saved, checks isolation, withdraws consent and deletes the test profile. Never use personal accounts. The Director classifies intent separately from question generation. Invalid decisions cannot create a plan.
