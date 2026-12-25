# Express and Personality DNA

**Owner** Shreya · **Branch** `feature/express` · **Status** Phase 1 foundation available. Feature delivery awaits Phase 2 approval.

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

- [ ] Verify official provider settings, typed responses, language mapping and safe errors. Exercise a short live transcript.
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
