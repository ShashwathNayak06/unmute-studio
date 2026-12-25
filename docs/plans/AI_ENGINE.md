# AI engine lane

## Objective and ownership

Turn speech, thoughts and interviews into grounded, personalised material. Own apps/api/app/providers/sarvam, apps/api/app/workflows and AI subdirectories of apps/api/tests/{unit,integration}. Maintain [provider notes](../SARVAM.md). Coordinate schema changes with Backend. Leave storage, auth, task dispatch and final rendering to their owners.

## Internal design and interfaces

WorkflowRequest → context and consent filter → intent classifier → typed plan validator → adapter calls → authenticity checks → WorkflowResult. Use the [shared ports](../INTEGRATION.md). Return draft proposals, questions, warnings, idea suggestions or staged narration. Backend authorises each action. Media receives narration by reference.

## Implementation and progress

- [ ] G1 define typed provider input and result models, language mapping and stable error translation. Verify official documentation and a short live Saaras example.
- [ ] G1 validate discriminated plans, reject unknown operations and enforce step budgets. Test instructions embedded in transcripts as untrusted input.
- [ ] G2 implement Express text and voice paths. Ask for missing context, preserve code-switching where requested and generate editable post, slide and script structures.
- [ ] G2 apply approved tone and vocabulary. Compare source names, dates, numbers and first-person claims to draft. Flag uncertain additions for review.
- [ ] G3 implement Discover turn selection, avoid repeated questions, summarise stories and propose ideas for explicit saving and later conversion.
- [ ] G3 support conversational edits against a base revision. Suggest preference changes only with consent and require review before persistence.
- [ ] G3 localise approved scripts with Translate and stage Bulbul narration. Preserve segment order and warn on unavailable timing or unsupported choices.
- [ ] G4 run all four live adapters, record redacted usage and reviewer findings, and confirm recovery from rate limits.

## Dependencies and independent tests

Backend supplies approved context, job IDs, scoped streams and secret configuration. Frontend displays questions and flags. Media verifies staged audio. Start with labelled scripted turns, in-memory audio readers and deterministic provider doubles. Test missing consent, changed preferences, malformed JSON, language mismatch, invented numbers, empty speech and timeouts. Compare meaning with a fluent reviewer on live fixtures.

## Acceptance

A real voice turn produces a grounded editable draft. An interview yields a reusable story. Deleted preferences disappear from context. Unsafe plans never reach dispatch. Translated speech decodes and retains the reviewed meaning. Link live evidence to [G4](../../devplan.md).
