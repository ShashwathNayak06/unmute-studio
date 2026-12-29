# Express and Personality DNA

**Original owner** Shreya · Shashwath connected provider workers, consented PostgreSQL profiles, revision persistence, the Director plan and draft ports, and ordered PNG exports on integration/phase-3. See [checks and limits](../TESTING.md#combined-checkout).

## Objective

Turn native-language voice or text into grounded, editable posts and ordered carousel images.

## Frontend responsibilities

Build microphone capture with denied-permission text fallback, editable transcripts and follow-up prompts. Provide a personalised editor, onboarding and preference settings. Let users inspect, edit, withdraw consent and delete preferences. Support slide reordering, preview and approved text and PNG downloads.

## Backend responsibilities

Own Saaras transcribe and LLM compose, structured Director plan proposals, consent-aware style extraction, authenticity checks and Playwright slide rendering.

## Directory and file ownership

Own `apps/web/src/app/express/page.tsx` and its route subtree. Compose your feature there after Phase 2 approval. See [shared-file coordination](../INTEGRATION.md#shared-file-coordination).

Within apps/web/src/features own express and personality. Within apps/api/app own workflows/express.py, services/personality.py and authenticity.py, providers/sarvam/stt.py and llm.py, media/carousel.py. Own matching feature routers, schemas, task handlers, component tests, API unit and integration tests and tests/e2e journeys. Coordinate shared edits using the [ownership matrix](../INTEGRATION.md).

## API and service contracts

POST transcripts returns message_ids for correction. POST drafts accepts a corrected Turn or idea_id and returns a Job pointing to a Revision. GET, PUT and DELETE /profile manage approved preferences. Expose WorkflowResult, typed Step[] proposals and ordered carousel Artifacts. See [REST v1](../API.md) for project prefixes, authentication and errors.

## Shared dependencies and integration

Publish STT and LLM examples early for Sachit and Vishwas. Pass plan proposals to Shashwath for validation and execution. Consume Sachit’s owned story handoff and Core’s scoped readers, revision and download services. Integrate each usable interface immediately using labelled DEV FIXTURE examples until the corresponding service is available.

## Implementation checklist and progress

### Phase 2A provider handoff · 2026-12-28

Shreya verified the [Saaras REST reference](https://docs.sarvam.ai/api-reference/speech-to-text/transcribe) and [chat v2 reference](https://docs.sarvam.ai/api-reference/chat/chat-completions-v2). Server defaults are `SARVAM_STT_MODEL=saaras:v4` and `SARVAM_LLM_MODEL=sarvam-105b`. Other model IDs require adapter review. The shared client reads the server-only key.

Inject the same process-owned SarvamClient into both adapters and close it on shutdown. Only pass authorised, inspected audio up to 30 seconds. The caller checks duration and owns the stream. An empty segments list means no timing was supplied. Review transcript text before composing. Pass only approved preferences with explicit learning consent.

```python
# DEV FIXTURE usage with a mock client and synthetic Hindi speech stream
from app.providers.sarvam.stt import SaarasSTT
from app.providers.sarvam.llm import SarvamLLM

speech = SaarasSTT(client).transcribe(stream, "audio/wav", "hi-IN")
context = {"language": "hi-IN", "user_text": "मैंने 3 किताबें पढ़ीं।"}
draft = SarvamLLM(client).compose("draft", context)
```

STT returns transcript, language and optional timings in milliseconds. Draft returns text, question returns assistant_text, and discover returns assistant_text and idea_suggestions. Director proposals remain outside 2A. Handle ProviderError by code. A read timeout must not trigger automatic replay.

#### Consumer integration

- Sachit can inject `DiscoverWorkflow(SaarasSTT(client), SarvamLLM(client))`. Send a language and user_text, up to 20 history turns, and only approved preferences with Boolean learning_consent set to true. Omit profiles without consent. Validate quoted evidence before saving a suggestion.
- Vishwas can pass an inspected, owner-scoped binary reader positioned at the beginning to `transcribe`. Omit the language hint for detection. Compare returned language with the requested language and check segment bounds against the actual clip. Missing timings need separate alignment or reviewed manual cues.
- Shashwath can provide one shared client per worker process and close it on shutdown. Keep ownership, consent checks, concurrency limits, cancellation and retry budgets in the caller. Use only draft, question or discover. Director plan calls are unavailable in 2A.

Offline evidence on Python 3.14.10 with synthetic data includes 38 Express and 24 Discover adapter tests, including a mocked Discover voice turn, strict consent, partial stream reads and schema rejection. Ruff checks cover the four Python files.

#### Redacted live verification · 2026-12-28 10:41:05 UTC

Local Phase 2A changes based on `c336479`. Two authorised calls with fictional English input and retries disabled. The draft used the approved reference text independently of the transcript. Timings are elapsed client times.

| Operation | HTTP | Latency | Usage | Validation |
| --- | --- | --- | --- | --- |
| Saaras v4 | 200 | 624 ms | 4.254 s synthetic WAV input, billing units unknown | One valid segment. Hint `en` resolved to `en-IN` and matched the returned language. Number, subject and time unit matched. Expected name variants did not match. |
| Sarvam 105B draft | 200 | 183 ms | 148 prompt + 33 completion = 181 tokens | Adapter returned `invalid_provider_response`. Structured draft and language unverified. |

The runner discarded response bodies. The original failing envelope or draft field cannot be identified. The original request used JSON object mode with the schema only in the prompt. Offline examples confirmed that syntactically valid JSON with a wrong field, nested text or extra properties fails validation.

#### Structured draft retest · 2026-12-28 10:43:48 UTC

Following [Sarvam's structured output guide](https://docs.sarvam.ai/api/token-factory/chat-completions), the adapter now sends the task's Pydantic schema under `response_format.json_schema.schema` with `strict: true`. The same adapter validates the returned JSON string locally. Envelope, refusal and closed object checks remain in force.

One authorised Sarvam 105B draft request reused the fictional reference text with the English hint. The diagnostic capped generation at 256 tokens instead of the adapter default of 2048. No retries. HTTP 200 in 463 ms, with 90 prompt and 18 completion tokens (108 total). One assistant choice, stop finish, null refusal and string content passed both envelope and strict draft validation. Only structural metadata and aggregate usage were retained. This verifies the draft shape only. Question and Discover schemas have offline coverage. Name accuracy and fluent review remain open. No additional STT request was made.

### Phase 2B · Ready for review with Core integration pending

Open `/express` in a secure browser context (localhost works). Start, pause, resume or stop a short recording. The timer leaves a small margin below the 30-second REST limit. Listen to earlier takes, select the language and review the transcript. Typing works without microphone permission. Existing words are preserved until the creator chooses to append a transcript. Optional prompts help clarify details locally. Editing resets the local review state. Review does not approve an export.

**DEV FIXTURE** requires `NEXT_PUBLIC_EXPRESS_FIXTURES=on` before starting Next development as of Phase 2G. English, Hindi and Kannada samples demonstrate editing. Other selections show the labelled English example. Fixture recordings stay local. Unset the switch for private API requests. Production disables fixtures. Takes, corrections and retry IDs are held in tab memory and are lost on reload.

#### Core handoff

- Shashwath registers `app.routers.express.router` once under `/api/v1` and provides `get_dispatcher`. The authenticated `POST /projects/{p}/transcripts` takes asset_id, language and an Idempotency-Key. Recheck owner and project state atomically and return a 202 transcribe job. The unbound dispatcher fails closed.
- Register `app.tasks.express.transcribe` as `express.transcribe` on the interactive queue. Pass only job_id over the broker, injecting TranscriptJobs and SaarasSTT in the worker. Claim once, check the lease and atomically return a single user message ID in result.message_ids. The web client uses privateApi, uploads the original, requests inspect for pending assets, polls jobs with backoff and retrieves the matching message. It can cancel and resume a failed poll in the same tab.
- Vishwas and Core supply inspected audio, accurate duration and a scoped reader. Core must enable inspect, transcribe and owner-scoped message retrieval before the end-to-end live path is available. Coordinate the shared foundation browser test with Shashwath because it still expects the Express placeholder.

#### Verification

The isolated API suite passed 14 router and worker cases using synthetic inputs, including foreign ownership, wrong project, unready audio and cancellation. The 62 adapter tests passed. Nine Node contract tests passed via `node --test apps/web/tests/express.test.mjs`. Ruff, web typecheck, ESLint and the production build passed.

Run `node tests/e2e/express.mjs` against the development server with Playwright Chromium or CHROMIUM_PATH. EXPRESS_URL overrides the default localhost port 3000. Headless Chrome passed the DEV FIXTURE journey with a simulated microphone, keyboard focus, pause/resume, playback, multiple takes, cancellation, Hindi editing, prompt answers, denied permission and 375 px width. No live provider calls, physical microphone, shared worker, real Supabase session or end-to-end private transcription were tested in 2B.

### Phase 2C · Personality DNA ready for review

The optional panel on `/express` starts closed. Creators may save manual preferences with learning off. Allow learning enables approved preferences for future generation. Requesting suggestions sends only the selected language and current writing sample (up to 4,000 characters) to the style adapter. The service checks consent before the call and discards replies after a profile change. No inference writes a profile. Select individual suggestions, apply them to the editable form, then save. Closing without saving discards edits. Withdrawal keeps the saved profile available for inspection but excludes it from generation. Deletion removes it.

**DEV FIXTURE** uses a profile in component memory and authored example suggestions. It loses state on navigation or reload. Phase 2G uses the same explicit Express fixture switch for profile, recording, Idea Bank and drafts to keep consent state consistent. The previous independent Personality switch no longer selects a mode.

#### Coordination request for Shashwath and consumers

- Include `app.routers.personality.router` once under `/api/v1` and bind `get_personality` to a request-scoped Personality service. Bind `get_style_model` to the managed SarvamLLM with provider admission limits. The unbound dependencies return 503. No shared registration or migration was edited.
- Implement ProfileRepository for the proposed `style_profiles` table in [DATABASE.md](../DATABASE.md). Use the verified user ID as the unique foreign key. Default consent to false, set consent_at on opt-in and clear it on withdrawal. Include a fresh UUID version for each write. Read committed state afresh before and after provider requests. Compare the expected version atomically on replacement and deletion, require absence for creation, and raise ConsentConflict on races. Invalidate cached state on every mutation. Coordinate one migration on develop, test upgrade, drift and rollback on disposable data, and flag that dropping this table would destroy saved preferences.
- Review the [Profile contract](../API.md) with Core and Discover. GET and PUT return the five profile fields. Missing GET or DELETE returns 404 profile_unset. DELETE succeeds with 204. Proposed optional PUT query `expected=unset|disabled|enabled` guards against a stale consent state and returns 409 consent_conflict on mismatch. Proposed POST `/profile/suggestions` accepts text and language and returns unsaved tone, vocabulary and storytelling. Review these additions before publishing shared contracts.
- Express and Discover should merge `Personality.generation_context(owner_id)` into fresh server-built context immediately before composing. It returns only nonempty approved fields under approved_profile, or an empty mapping. Never accept a client-provided profile in a generation request or persist a profile snapshot in a queued task.

#### Checks and gaps

93 focused Python tests passed including 17 Personality tests. 15 Node tests passed including six Personality tests. Ruff, ESLint, TypeScript and production build passed. Both Playwright journeys passed sequentially in one headless Chrome instance after precompiling Express. Tests covered skipping setup, selecting traits, discarding unsaved suggestions, explicit save, withdrawal, deletion, mobile width and preserving Express text. The backend used owner-scoped fixture storage and mocked provider responses. Real PostgreSQL persistence, shared registration, cross-session Supabase integration and live style generation remain unverified. Phase 2D drafting and authenticity are outside this change.

### Phase 2D · Grounded posts ready for review

Mark typed words or a corrected transcript as reviewed, then choose Generate post. Changing the source or language requires another review. The editor keeps the source separate, shows potential unsupported details and lets the creator select an excerpt, undo edits or restore the source. Saving manual changes uses the current parent. Comparing a stale revision leaves local edits intact until the creator chooses which text to use. Review does not approve an export.

**DEV FIXTURE** uses local paragraph formatting and in-memory revisions. Approved short or concise style preferences can change paragraph breaks. It makes no model calls. Production and development with `NEXT_PUBLIC_EXPRESS_FIXTURES=off` use authenticated API requests. Use the real profile integration with the real draft path. Local edits and pending job IDs do not survive a reload.

#### Core coordination request

- Bind `app.routers.express.get_draft_dispatcher` under the existing Express router. For `POST /api/v1/projects/{p}/drafts`, send an Idempotency-Key and the documented post format, language and corrected turn (text, language, optional base_revision_id). Reject owner, profile and command fields. Text starts a private Express project. Voice reuses its transcription project. The idea_id handoff is deferred to 2E.
- Check the verified owner, active project, idempotency key and parent atomically. Replay an identical request and return 409 stale_revision on a changed head. Return a 202 Job with proposed operation `express`. Core must review and register this operation, the `express.draft` interactive handler and job result schema. Pass only job_id to `app.tasks.express_drafts.generate_post`. Supply DraftJobs, Personality and the managed SarvamLLM. No shared registration or database files changed.
- Claim once, resolve the current owner-scoped post, and provide its text and head ID. The worker checks consent at generation time and discards results on profile version changes. In DraftJobs.complete atomically recheck owner, lease, base revision and any profile version, append an unapproved post and publish result.revision_id, flags and warnings. Map stale heads to stale_revision. The client uses Core's polling, cancellation, revision lookup, current draft and manual revision endpoints.

#### Verification and limits

127 focused Python and 29 Node tests passed offline. Coverage includes consent withdrawal during generation, ignored duplicate jobs, input and output validation, ownership, exact parent comparison, retries, cancellation, missing scripts and unsupported facts. The three Chrome journeys ran sequentially in one headless browser with a simulated microphone and development fixtures. They covered corrected Hindi speech input, mixed-language typing, cancellation, warning selection and acknowledgement, correction, saving, HTML as plain text and mobile width. Run `tests/e2e/express-drafts.mjs` against the warmed development server using the same environment as the 2B tests.

Checks are heuristic. Capitalisation and selected Indic name markers, numeric and month patterns and first-person sentences can miss claims or flag legitimate paraphrases. Script presence cannot guarantee fluent code-switching or unchanged meaning. No new live Sarvam calls were made. Live quality review, the shared worker, persistence and the complete authenticated journey remain open.

### Phase 2E · Structured drafts, proposals and saved stories

The format picker keeps edits separate. A post uses `body.text`, a carousel uses `body.slides` (2–10 distinct strings in reading order, up to 600 characters each), and faceless narration uses `body.script` (up to 4,000 characters). All three produce editable text with empty `asset_ids`. Warnings identify the corresponding body field. Slide rendering and downloads remain outside this phase.

#### Integration requests for review

- **Sachit** · Confirm the private `GET /api/v1/ideas?limit=25` page and UUID cursor with the Express picker. It shows a story for explicit review. Express calls the existing `IdeaService.prepare_express_handoff` and checks the reviewed version with `get_idea`. No recording, source asset or profile travels in the draft request. An archived or changed story requires a fresh review.
- **Shashwath** · Review the proposed version query and formats in the shared contracts before enabling them. For a new, empty Express project send `POST /api/v1/projects/{p}/drafts?expected_version=3` with an Idempotency-Key and `{"idea_id":"360b59fa-24a8-4aa3-9bde-71b20a21f858","format":"carousel","language":"en-IN"}` using fixture values. For corrected input omit the query and use `turn` instead of `idea_id`. Bind `get_express_ideas` to Discover's service and inject the same service in `generate_draft`. Bind the dispatcher and worker, include the version in idempotency checks and recheck both owners, archive state, idea version, project head, lease and consent atomically on append. Extend the shared post-only revision handling for carousel and faceless drafts. Unbound dependencies fail closed.
- **Core Director** · Supply trusted project facts in `PlanContext` and call `app.services.express_planner.propose_steps(context, llm)`. Serialize the returned typed list as `proposed_steps` using `step.model_dump(mode="json")`. Only project-scoped inspected speech can be transcribed. Drafting requires text or prior transcription. Translation, narration and rendering require an existing reviewed revision. Rendering must be requested and last. Invalid operations, arguments, order or budget fail with `invalid_plan`. Core must independently validate, authorize, obtain confirmations and execute. Express has no executor.
- **Vishwas** · Narration yields script text only. Any audio or performance work must use Core's approved downstream flow.

#### Offline evidence · 2026-12-28

198 API unit tests and 33 Express and Personality Node tests passed. Ruff, TypeScript, ESLint and the production build passed. With the Express page precompiled, the four Chrome journeys ran sequentially in one headless instance. The new `tests/e2e/express-structured.mjs` covered duplicate slides, claim review, revision saves, format switching, narration edits, explicit story review, source isolation and mobile width. Browser results use labelled development fixtures. The service tests use Discover's real handoff logic with synthetic repositories. Live Sarvam support for the new schemas, authenticated persistence, shared registration and Director dispatch remain unverified.

### Phase 2F · Carousel rendering and approved downloads

Choose Carousel, generate from reviewed words or a saved idea, and edit each slide. Previous and Next change the preview. Move earlier and Move later keep the moved slide selected. Save revision persists the ordered strings. The square minimal template uses local fonts, a violet waveform, a numbered progress strip and a 912 × 684 text area. Preview and worker fit text from 88 down to 36 px. Shorten flagged slides before saving or exporting. The worker checks the final layout independently and raises `slide_overflow` with a one-based index before staging any image.

#### Core handoff for Shashwath

1. Register `app.media.carousel.render_carousel` on the media worker. Validate `CarouselRequest.model_validate(media_request.model_dump())` with operation `carousel`, ratio `1:1`, template_id `minimal`, no sources or captions and the job, project and revision IDs. Supply `approved(request)` that returns a validated `CarouselDraft` only for the current authorized job, owner, lease, privacy approval and revision. Return `None` on cancellation, archive or approval changes. The renderer rechecks this binding during capture and staging. Only Core can dispatch the job.
2. Inject a job-scoped `writer.stage(project_id, data, mime, filename_hint)` using keyword arguments. Each 1080 × 1080 PNG has a one-based `slide_index` and filename hint from `slide-01.png` through `slide-10.png`. The result carries opaque staging handles, byte counts and SHA-256 hashes. Validate and promote the complete ordered set atomically under a fresh authorization check. Clean up all temporary objects on failure. Core packages UTF-8 post text directly.
3. Core branch `a4ccf80` still needs carousel support in render dispatch, revision validation, staged artifacts, output storage, listing and download. Preserve `slide_index` in each output and group by job. The client reads `GET /projects/{p}/outputs`, requires the current revision and approval, then submits user-requested `POST /projects/{p}/jobs` with an idempotency key, operation `render`, format `text` or `carousel`, revision_id and approval_id. Carousel adds aspect_ratio `1:1` and template_id `minimal`. Refresh outputs after processing.
4. Approve or revoke each verified output with `POST /revisions/{r}/approve-export`. Core must reauthorize `GET /assets/{a}/download?revision_id={r}` on every request. The client checks the refreshed consent, MIME type, byte count, SHA-256 and PNG dimensions before saving. Bring in Core's binary `privateApi` overload with registration. This branch's shared JSON-only helper cannot deliver blobs. DEV FIXTURE mode offers no download bypass.
5. Coordinate Python Playwright (tested with 1.66.1), matching Chromium and local Noto fonts for supported scripts in the worker image. Use a sandbox-capable non-root worker, block external egress and apply Core's job timeout. Browser content uses escaped text, restrictive CSP, offline mode, disabled document scripts and service workers, and an abort-all request handler. No fonts or templates are fetched. Preview wrapping can vary with local fonts.

#### Verification · 2026-12-29

With `EXPRESS_RENDER_TEST=1` and local Chrome, 209 API unit tests passed including real PNG capture, Kannada and Hindi font use, literal markup, blocked network access, overflow, order, approval changes and browser cleanup. Run `python -m pytest apps/api/tests/unit/test_express_carousel.py` for the focused suite. 39 Node tests passed including simulated Core consent, revocation, stale revisions, mixed batches and byte tampering. The four sequential Chrome journeys passed on rerun after a microphone denial timeout. `tests/e2e/express-structured.mjs` covers keyboard-accessible navigation controls, reordering, saving, escaping, overflow and mobile width. Real authenticated exports, production Linux font coverage and live Sarvam generation remain unverified. Shared schema and dependency files are unchanged.

### Phase 2G · Integration evidence · 2026-12-29 IST

**Live provider check** · Three initially approved requests and one separately authorized carousel retest, no retries. The source was a 5.5 s computer-generated English WAV and its manually specified corrected reference. The worker wrappers used real adapters, a synthetic consented profile, in-memory job ports and a request cap. No real user profile, microphone recording, JWT, production storage or queue was involved.

| Operation | HTTP | Latency | Prompt / completion tokens | Result |
| --- | --- | ---: | --- | --- |
| Saaras v4 | 200 | 763 ms | Unreported | Typed transcript, en-IN, lexical match after case, punctuation and digit normalization |
| Sarvam 105B post | 200 | 297 ms | 182 / 27 | Corrected text and approved tone present in the request, typed post, one authenticity warning |
| Sarvam 105B carousel | 200 | 3,368 ms | 154 / 2,048 | Strict validation rejected the response. No slide output was accepted or staged. |
| Sarvam 105B carousel retest | 200 | 664 ms | 174 / 44 | Finish reason `stop`, 218 total tokens. Two distinct en-IN slides passed strict validation. |

The initial carousel consumed its entire completion budget. Its finish reason and content were not retained, so the cause is uncertain. Following the [Sarvam token and thinking controls](https://docs.sarvam.ai/api/token-factory/chat-completions), the revised request sets `reasoning_effort` to JSON null and asks for concise slides. The separately authorized retest at 00:57:02 UTC on 2026-12-29 used the same corrected English input and synthetic profile. Exactly one request left the client. The 2,048-token cap and strict schema were unchanged. The slides contained 44 and 43 characters. The authenticity checker raised five warnings. Human review remains required. A regression test rejects a length stop even with otherwise valid JSON and checks that no replay occurs.

**Real renderer, simulated Core approval and storage** · Isolated Chrome rendered the validated slides in memory as `slide-01.png` and `slide-02.png` (260,837 and 252,322 bytes). Both fit at 1080 × 1080. PNG signatures, chunk CRCs, decompressed pixel stream lengths, distinct bytes, one-based ordering and SHA-256 receipts passed. Separate offline Chrome tests verified Kannada and Hindi font use, literal untrusted markup and rejection of overflowing text. The English provider run does not establish multilingual generation quality. No user export was authorized or published.

**Offline verification** · 212 API unit tests passed with `EXPRESS_RENDER_TEST=1` and local Chrome. One Starlette TestClient deprecation warning remains. 39 Express and Personality Node tests, Ruff, typecheck, ESLint and the production build passed. The production page contains the editor and recording controls without fixture labels. All four browser scripts in this guide passed sequentially in one headless Chrome after warming `/express` with the fixture switch on. Browser coverage includes simulated audio, denied permission, correction, consent withdrawal, deletion, cancellation, claim review, editing, reordering, overflow and mobile layout.

An additional in-memory journey used synthetic speech, simulated STT and LLM responses, a corrected transcript, consented preferences and a deliberately unsupported claim. The real renderer produced two ordered PNGs. The actual download client verified identical bytes from a simulated Core service and denied access before approval and after revocation. Unit tests cover account isolation at service boundaries, cancellation, stale drafts, stale approvals and late consent withdrawal. This does not verify real authenticated downloads.

**Team compatibility** · Inspected `origin/develop` at `c336479`, Discover at `42f0f0f`, Core at `a4ccf80` and Perform at `c336479`. An isolated SQLite check used Core's unmodified model and repository code from its Git archive, temporary SQLite compatibility mappings for JSONB and char_length, Discover's IdeaService and Express's scoped_ideas. A reviewed story succeeded. Foreign source and destination reads and a stale version failed. No shared database, migration or branch changed.

#### Local pull request draft · feature/express → develop

**Title** · Express voice and text drafting, consent-aware Personality DNA and secure carousel exports

**Scope** · Review the Express route, server adapters, profile and draft contracts, proposal-only Director planning, Discover story handoff and the square carousel renderer. Phase 2G connects worker adapters, resets private state on account changes, makes fixtures opt-in and verifies the revised carousel request. Use the verification table and offline results above as evidence.

**Remaining Core integration blockers and owner requests**

- **Shashwath / Core** — Register Express, Personality and Discover routers under `/api/v1` with verified owners. Bind `get_personality` to owner-scoped versioned persistence with conditional writes, deletion and fresh consent reads. Review the profile schema and migrations, draft formats, error codes, Idempotency-Key and expected_version with the feature owners. The style endpoint now manages a per-request Sarvam client unless overridden.
- **Shashwath / workers** — Bind `get_dispatcher` and `get_draft_dispatcher`. Add inspect, transcribe and express operations to job requests and views, route ID-only tasks, implement TranscriptJobs and DraftJobs leases, and connect `app.services.express_runtime.run_transcription` and `run_draft`. Pass a managed shared transport if available. Persist user transcript messages retrievable by result.message_ids, revisions, parent IDs, warnings and flags. Enforce cancellation, approval, current head, ownership and consent versions atomically. Core currently exposes Director messages and post-only revisions.
- **Shashwath / Studio** — Bind the Director registry and its independent execution gates, reviewed revision privacy checks, binary API client, UTF-8 text packaging and full PNG staging, promotion, per-output consent and revocation from the 2F handoff. Supply worker Chromium, local fonts, isolated networking and production dependency pins. Exercise Supabase, PostgreSQL, private storage and Celery together before acceptance.
- **Sachit / Discover** — Register the private idea listing and shared database-backed service with Core. Confirm language tags, owner checks, cursor and optimistic versions. Express now uses Core's DiscoverRepositoryAdapter when installed and fails closed without it. Inject `scoped_ideas(db, owner_id)` in the draft worker for saved stories. Confirm server adapter compatibility for shared STT and LLM consumers.
- **Vishwas / Perform** — Coordinate the original audio inspection handler with Core. Verify actual codec, duration, ownership and ready or rejected state before transcription. Exercise a real private upload and inspected stream with Express.
- **Shreya / Express** — Review flagged claims and run one consented authenticated journey through Studio review, rendering, artifact approval, download, revocation, cross-owner denial and cancellation after registration. Verify production Indic fonts and obtain fluent review. Keep release acceptance open until these pass.

**Rollback** · Revert the Express feature changes and remove corresponding Core registrations through the owner. Preserve original assets, private revisions and consent history. No shared schema changes are included here.

### Feature checklist

- [x] Verify official provider settings, typed responses, language mapping and safe errors. Exercise a short live transcript.
- [ ] Connect recording to correction and draft generation. Clarify missing context, preserve chosen code-switching and support edits against a base revision.
- [ ] Filter context by consent. Propose vocabulary, tone and storytelling changes for explicit review. Compare names, numbers, dates and first-person claims to source and flag unsupported additions.
- [x] Generate post, slide and narration script structures. Reject malformed planner output. Keep all authority to execute in Core.
- [x] Render escaped slide text in isolated Playwright templates with network disabled. Verify fonts, overflow and PNG order.
- [x] Verify approved text and PNG downloads with local fixture authentication.
- [ ] Record PR, checks, blockers and live evidence in the [roadmap](../../devplan.md). See [foundation evidence](../PHASE_1.md). Feature acceptance remains open.

## Testing strategy

Use consented short speech and scripted provider doubles. Test empty audio, denied microphone, injected transcript instructions, malformed JSON, invented numbers, timeout, consent withdrawal and Unicode slides. Verify live Saaras and LLM results with a fluent reviewer. Run [shared checks](../TESTING.md) including foreign-owner denial, cancellation, keyboard and mobile journeys.

## Acceptance criteria

A corrected voice or text draft retains meaning and editable style. Deleted preferences disappear from generation context. A saved idea becomes an editable post. Approved UTF-8 text and ordered PNGs open locally.

## Priorities

- P0 — Basic personality, STT, LLM, posts and carousels.
- P1 — Richer personality memory, slide templates and editing.
- P2 — Opt-in publishing integration only after separate product review.
