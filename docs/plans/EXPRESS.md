# Express and Personality DNA

**Owner** Shreya · **Branch** `feature/express` · **Status** Phase 2A published at `728bebe`. Shreya claims the recording, correction and clarification portion of the second checklist item for Phase 2B. Draft generation remains deferred.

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

**DEV FIXTURE** is the default in Next development. The browser records real audio locally and loads authored sample text only on request. English, Hindi and Kannada samples demonstrate editing. Other selections show the labelled English example. The fixture sends no recording to a provider. Production disables fixture mode. Set `NEXT_PUBLIC_EXPRESS_FIXTURES=off` in the web development environment only when testing the private API path. Takes, corrections and retry IDs are held in tab memory and are lost on reload. Production transcription uploads a private original and creates a server-side transcript. Corrections remain local in 2B.

#### Core handoff

- Shashwath registers `app.routers.express.router` once under `/api/v1` and provides `get_dispatcher`. The authenticated `POST /projects/{p}/transcripts` takes asset_id, language and an Idempotency-Key. Recheck owner and project state atomically and return a 202 transcribe job. The unbound dispatcher fails closed.
- Register `app.tasks.express.transcribe` as `express.transcribe` on the interactive queue. Pass only job_id over the broker, injecting TranscriptJobs and SaarasSTT in the worker. Claim once, check the lease and atomically return a single user message ID in result.message_ids. The web client uses privateApi, uploads the original, requests inspect for pending assets, polls jobs with backoff and retrieves the matching message. It can cancel and resume a failed poll in the same tab.
- Vishwas and Core supply inspected audio, accurate duration and a scoped reader. Core must enable inspect, transcribe and owner-scoped message retrieval before the end-to-end live path is available. Coordinate the shared foundation browser test with Shashwath because it still expects the Express placeholder.

#### Verification

The isolated API suite passed 14 router and worker cases using synthetic inputs, including foreign ownership, wrong project, unready audio and cancellation. The 62 adapter tests passed. Nine Node contract tests passed via `node --test apps/web/tests/express.test.mjs`. Ruff, web typecheck, ESLint and the production build passed.

Run `node tests/e2e/express.mjs` against the development server with Playwright Chromium or CHROMIUM_PATH. EXPRESS_URL overrides the default localhost port 3000. Headless Chrome passed the DEV FIXTURE journey with a simulated microphone, keyboard focus, pause/resume, playback, multiple takes, cancellation, Hindi editing, prompt answers, denied permission and 375 px width. No live provider calls, physical microphone, shared worker, real Supabase session or end-to-end private transcription were tested in 2B.

### Feature checklist

- [x] Verify official provider settings, typed responses, language mapping and safe errors. Exercise a short live transcript.
- [ ] Connect recording to correction and draft generation. Clarify missing context, preserve chosen code-switching and support edits against a base revision.
- [ ] Filter context by consent. Propose vocabulary, tone and storytelling changes for explicit review. Compare names, numbers, dates and first-person claims to source and flag unsupported additions.
- [ ] Generate post, slide and narration script structures. Reject malformed planner output. Keep all authority to execute in Core.
- [ ] Render escaped slide text in isolated Playwright templates with network disabled. Verify fonts, overflow, PNG order and approved downloads.
- [ ] Record PR, checks, blockers and live evidence in the [roadmap](../../devplan.md). See [foundation evidence](../PHASE_1.md). Feature acceptance remains open.

## Testing strategy

Use consented short speech and scripted provider doubles. Test empty audio, denied microphone, injected transcript instructions, malformed JSON, invented numbers, timeout, consent withdrawal and Unicode slides. Verify live Saaras and LLM results with a fluent reviewer. Run [shared checks](../TESTING.md) including foreign-owner denial, cancellation, keyboard and mobile journeys.

## Acceptance criteria

A corrected voice or text draft retains meaning and editable style. Deleted preferences disappear from generation context. A saved idea becomes an editable post. Approved UTF-8 text and ordered PNGs open locally.

## Priorities

- P0 — Basic personality, STT, LLM, posts and carousels.
- P1 — Richer personality memory, slide templates and editing.
- P2 — Opt-in publishing integration only after separate product review.
