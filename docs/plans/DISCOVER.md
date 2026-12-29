# Discover and Multilingual Content

**Owner** Sachit · **Branch** `feature/discover` · **Status** Phase 1 foundation available. Feature delivery awaits Phase 2 approval.

## Objective

Discover authentic stories through voice interviews and supply reusable localisation and narration.

## Frontend responsibilities

Build native-language interviewer chat, voice turns, content suggestions, editable Idea Bank and conversion into Express projects. Provide shared language and voice selectors, translated text review and private narration preview.

## Backend responsibilities

Own interview logic, personalised follow-ups, story extraction, idea persistence rules, Translate and Bulbul adapters, multilingual segment mapping and narration staging.

## Directory and file ownership

Own `apps/web/src/app/discover/page.tsx` and its route subtree. Compose your feature there after Phase 2 approval. See [shared-file coordination](../INTEGRATION.md#shared-file-coordination).

Within apps/web/src/features own discover and multilingual. Within apps/api/app own workflows/discover.py, services/ideas.py and multilingual.py, providers/sarvam/translate.py and tts.py. Own matching feature routers, schemas, task handlers, component tests, API unit and integration tests and tests/e2e journeys. Coordinate shared edits using the [ownership matrix](../INTEGRATION.md).

## API and service contracts

POST interview returns message_ids and idea_suggestions through Job; GET `/projects/{p}/discover/messages` reloads persisted interview turns. Use /ideas CRUD for explicit saves. POST localise creates a reviewable revision. POST narration accepts an approved revision and voice and returns private audio IDs. Expose localise and narrate via WorkflowResult. See [REST v1](../API.md) for project prefixes, authentication and errors.

## Shared dependencies and integration

Reuse Shreya’s transcribe, compose and approved profile context. Create an Express project via Core and submit the chosen idea_id to Shreya’s drafts endpoint. Supply scoped narration to Shashwath and localised cues to Vishwas. Integrate each usable interface immediately using labelled DEV FIXTURE examples until the corresponding service is available.

## Implementation checklist and progress

- [ ] Verify language pairs, voices, formats and safe provider errors. Share typed examples before live access.
- [ ] Ask one contextual question at a time, avoid repeats and distinguish source facts from suggestions. Let the creator correct the story before saving.
- [ ] Persist and reopen ideas, handle archived sources and check both owners during handoff. Keep original recordings private.
- [x] Translate approved text through the registered Discover worker and save a new reviewable Studio revision. The UI reads the server approval state and never treats a local checkbox as approval.
- [ ] Verify live translation with a fluent listener, including preservation of names and numbers across long-text chunks.
- [ ] Stage reviewed Bulbul audio through the shared writer. Measure duration, warn on missing timing, verify playback and report redacted usage.
- [ ] Record PR, checks, blockers and live evidence in the [roadmap](../../devplan.md). See [foundation evidence](../PHASE_1.md). Feature acceptance remains open.

### Current integration note

- Core PR #4 and Perform PR #2 are on `develop`; `integration/phase-3` adds shared Discover startup wiring in `18f630c` and is now merged into this branch.
- Discover's API dependencies now adapt Core's owner-scoped SQL repository and job dispatcher. The interview worker is implemented in `apps/api/app/tasks/discover.py` and exports `register_discover_tasks` for Core worker startup.
- The web workspace loads the owner's Discover project and saved ideas through the private API, submits text or recorded voice turns and polls jobs, and uses API-backed idea create, edit, delete and handoff checks. Voice is recorded locally and uploaded only after the creator sends it.
- Shared startup wiring now mounts the Discover router and imports its interview task. The task registration accepts the shared registry and has been smoke-tested in the merged Core worker.
- Localisation and narration are now registered on Core's interactive and media queues. Localisation uses the approved revision gate, Sarvam Translate adapter and Core's save_translation port. Narration uses the approved revision gate, Bulbul adapter and Core's lease-scoped staging and promotion port.
- The multilingual UI now reads the current approved revision, submits and polls real API jobs, shows translated revisions as needing Studio approval, rechecks approval before narration, and fetches private narration audio as an authenticated blob URL.
- Narration captions are timestamp estimates pending creator review in Studio. Live provider calls and fluent-reader review remain open; no provider output or timing is claimed as accepted.
- Verification: API image build passed; focused Discover router, worker, service and adapter tests passed (36 passed); web typecheck, lint and production build passed. Host Python 3.13 cannot collect the API suite because this repository uses Python 3.14 syntax. Docker checks ran in the Python 3.14 image. Full Compose and hosted-owner acceptance checks remain open.

## Testing strategy

Replay scripted turns and in-memory audio. Test empty speech, repeated questions, language mismatch, unsupported voices, throttling, missing timing, cross-user conversion and stale revisions. Review live translation and narration with a fluent listener. Run [shared checks](../TESTING.md) including foreign-owner denial, cancellation, keyboard and mobile journeys.

## Acceptance criteria

A real voice conversation yields a relevant follow-up. A story survives reload and opens as an editable Express draft. A verified language pair produces intelligible private narration usable by Studio.

## Priorities

- P0 — Voice interviews, durable ideas, handoff, translation and narration.
- P1 — Richer interview editing and multilingual templates.
- P2 — Voice cloning only after separate consent and product review.
