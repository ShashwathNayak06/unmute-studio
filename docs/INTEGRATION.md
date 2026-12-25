# Integration agreement v1

[REST](API.md) defines public shapes. [Database](DATABASE.md) defines persistence. After approval Backend coordinates versioned JSON Schema, OpenAPI snapshots and labelled examples in packages/contracts. Generate or check frontend types against those schemas. Keep ORM objects inside repositories. AI and Media use typed Python ports inside the same deployment package.

## Handoffs

| Producer → consumer | Proposed type | Contract |
| --- | --- | --- |
| Web → API | Turn, Draft, JobInput | Send project-scoped IDs, edited values and current parent. Never submit owner or storage keys |
| Backend → AI | WorkflowRequest | job_id, project_id, intent enum (express, discover, edit, localise), language, optional target_language, messages, authorised AssetRef[], optional approved Profile and base Revision |
| AI → Backend | WorkflowResult | assistant_text, optional Draft, idea_suggestions[], flags[], proposed_steps:Step[], optional narration reference |
| Backend → Media | MediaRequest | job_id, project_id, operation (inspect, performance, carousel, faceless), sources:AssetRef[], optional approved Revision, ratio, captions:Cue[], optional offset_ms |
| Media → Backend | MediaResult | probe summary, outputs:Artifact[], warnings[], optional suggested_offset_ms and confidence |
| Backend → Web | Job and Result | Resolve IDs through owner-checked endpoints. Warnings accompany successful results |

AssetRef contains asset_id, project_id, mime, size_bytes and sha256. Backend supplies a scoped reader and a temporary writer. AI stages narration through the writer. Media returns Artifact records with opaque staging_handle, mime, size_bytes, sha256, optional duration_ms and slide_index. Backend verifies, promotes and registers them. No arbitrary URLs or paths. Cue contains start_ms, end_ms, text and language. Times are nonnegative, ordered and bounded by duration. Positive offset delays audio.

Step is a discriminated union of transcribe(asset_id), draft(format), translate(target_language), narrate(language) and render(format). Validate arguments, prerequisites, owner, budgets and approval independently. Reject unknown fields or operations. Only a user request may approve or initiate export. Backend packages plain text directly.

## Job state and errors

Queued → running → succeeded or failed (lowercase wire values). Running may return to queued on bounded transient retry. Progress is optional 0–100, with 100 reserved for success. Terminal records are stable. Poll with backoff and stop at terminal or session expiry. Resume by job ID. Enqueue only IDs and deduplicate effects by job and output position.

Translate provider timeouts to provider_timeout, unsupported input to unsupported_media, unsafe proposals to invalid_plan and outdated edits to stale_revision. Use the [Error](API.md) envelope. Retry only transient failures within budget. Refresh stale drafts before resubmitting. Include request and job IDs in diagnostic events.

## Independent fixtures and gates

Future examples must carry a DEV FIXTURE label in the fixture manifest and UI banner, with source, language and expected outcome. Keep metadata outside strict wire payloads. Disable fixture transports in release builds.

- Backend runs stub ports returning one valid result, duplicate delivery and a timeout.
- AI uses consented short speech, scripted turns and a denied plan against in-memory readers.
- Media uses synthetic sync pulses, a short authorised clip, Unicode slides and known cue timings.
- Frontend replays example HTTP responses for empty, queued, failed, completed, stale and denied states.

G1 checks schema compatibility across fixtures. G2 joins Express through download. G3 joins Discover, Perform and translated renders. G4 removes fixture dependencies and runs [acceptance](TESTING.md).

Propose breaking changes with old and new examples, affected lanes and rollout order. Obtain consumer reviews before merging. Add compatible fields first, update examples and clients, then retire old shapes after migration. Use a new API version for incompatible public contracts.
