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
- [ ] Translate approved text preserving names, numbers and segment IDs. Require renewed approval after edits.
- [ ] Stage reviewed Bulbul audio through the shared writer. Measure duration, warn on missing timing, verify playback and report redacted usage.
- [ ] Record PR, checks, blockers and live evidence in the [roadmap](../../devplan.md). See [foundation evidence](../PHASE_1.md). Feature acceptance remains open.

### Current integration note

- Core PR #4 is merged to `develop` as `af9713c`; the latest `develop` also contains Perform PR #2 (`f6b5784`). `feature/discover` is still based on the earlier develop commit and has not yet integrated that newer merge.
- Discover's API dependencies now adapt Core's owner-scoped SQL repository and job dispatcher. The interview worker is implemented in `apps/api/app/tasks/discover.py` and exports `register_discover_tasks` for Core worker startup.
- The web workspace now loads the owner's Discover project and saved ideas through the private API, submits text or recorded voice turns and polls jobs, and uses API-backed idea create, edit, delete and handoff checks. Voice is recorded locally and uploaded only after the creator sends it. Multilingual translation/narration remains a clearly labelled fixture flow.
- Shared startup registration is still pending: Core's `app/main.py` does not include the Discover router, and `app/tasks/worker.py` does not import/call `register_discover_tasks`. Coordinate those shared-file edits with Shashwath.
- Localisation and narration remain blocked: Core's dispatcher currently returns `unavailable` for both operations, and they are not enabled in the shared task registry.
- Focused Discover API tests passed in the Python 3.14 Docker image; after the voice upload UI change, web typecheck, lint and production build pass. The host Python 3.13 cannot collect API tests because the merged API uses Python 3.14 syntax.

## Testing strategy

Replay scripted turns and in-memory audio. Test empty speech, repeated questions, language mismatch, unsupported voices, throttling, missing timing, cross-user conversion and stale revisions. Review live translation and narration with a fluent listener. Run [shared checks](../TESTING.md) including foreign-owner denial, cancellation, keyboard and mobile journeys.

## Acceptance criteria

A real voice conversation yields a relevant follow-up. A story survives reload and opens as an editable Express draft. A verified language pair produces intelligible private narration usable by Studio.

## Priorities

- P0 — Voice interviews, durable ideas, handoff, translation and narration.
- P1 — Richer interview editing and multilingual templates.
- P2 — Voice cloning only after separate consent and product review.
