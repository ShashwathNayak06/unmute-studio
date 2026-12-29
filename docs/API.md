# REST v1

## Phase 2E availability

The running API implements only the following subset. The full design table below also includes proposed operations.

| Route family | Available operations and limits |
| --- | --- |
| /health/live, /health/ready | Public GET. Readiness checks the migrated jobs table, Redis and S3 bucket |
| /me | GET authenticated subject and nullable email |
| /projects, /projects/{p} | POST create, GET list or detail, PATCH title and/or language, DELETE archive and POST /projects/{p}/restore. Includes nullable head_revision_id |
| /projects/{p}/revisions, /projects/{p}/drafts/current | Authenticated text editing, history, restore and clear as described below |
| /projects/{p}/assets, /assets/{a}, /assets/{a}/preview | POST multipart file, GET metadata and GET owner-only bytes for ready assets. No Range support yet. Uploaded originals remain pending until successful speech inspection or feature-specific processing |
| /projects/{p}/jobs, /jobs/{j}, /jobs/{j}/cancel | POST with {"operation":"ping"} and Idempotency-Key, GET list or detail and POST cancellation. Observe status and optional error. Director jobs also report progress and result message IDs. Render and speech inspection supported |
| /projects/{p}/messages | GET history, POST turn and POST /{m}/execute for confirmed server proposals. Shared planner available with server credentials |
| /projects/{p}/privacy | GET current state and POST a revision-bound privacy action |
| /projects/{p}/outputs, /revisions/{r}/approve-export, /assets/{a}/download | Verified outputs, explicit export consent and private downloads described below |

Private access requires a verified Supabase user. Missing token gives 401. Configuring neither issuer nor keys disables verification and returns 503 for supplied tokens. UUID cursors are exclusive, limits are 1–100 and malformed inputs return 422. Lists return items and nullable next_cursor. Missing and foreign resources return 404. The server returns X-Request-ID and disables response caching. See [wire examples](../packages/contracts/README.md).

### Director conversations

Use the authenticated /api/v1/projects/{p}/messages collection. Returned messages include language and channel `director`. Discover cursors are invalid here. All operations require the active project owner. Missing or foreign projects return 404. Supply an Idempotency-Key of 1–128 characters on both POST operations. Reuse the same key and payload on uncertain delivery. A changed payload or operation with the same key gives 409 key_conflict.

- POST accepts a Turn with language, optional text (1–4000 nonblank characters), optional asset_id and base_revision_id. Supply at least text or a ready project audio/video asset. Send the editor's observed head, including a clear marker. An omitted base means null. A stale base gives 409 stale_revision. The response is a 202 director_plan Job.
- GET returns {items,next_cursor,fixture,available}. Results are newest first with exclusive UUID cursor and limit 1–100 (default 30). Unknown cursors return 400. Each Message includes id, role, text, created_at, fixture, base_revision_id, embedded job and nullable plan, draft and execution_id. Check each message's fixture marker separately from current service availability.
- For drafting, POST /{m}/execute accepts only `{"confirm":true}` for a stored assistant proposal. The response is a 202 director_execute Job. For render proposals use the [output confirmation](#private-studio-outputs) instead. No client-supplied steps are accepted. Reusing a proposal with a new key gives 409 already_confirmed. Submit a new turn after failure or cancellation.
- Missing planner returns 503 planner_unavailable. Unsupported languages and unready assets return 409. Invalid request shapes return 422. Asynchronous failures return a safe Job.error through history or GET /api/v1/jobs/{j}. A successful result includes message_ids pointing to the assistant response. Cancel via POST /api/v1/jobs/{j}/cancel.
- [Tool validation](INTEGRATION.md#director-dispatch) runs before proposal publication, on confirmation and before execution. A successful suggestion creates no revision. Review it in the editor, then explicitly save against the same head using the existing revision endpoint.

### Studio revisions

All operations require the active project's owner. Use /api/v1/projects/{p} as the prefix. Missing, foreign and archived resources return 404. Invalid inputs return 422. See [example payload](../packages/contracts/dev-fixture.json) and [persistence rules](DATABASE.md).

| Method and suffix | Request | Success |
| --- | --- | --- |
| POST /revisions | RevisionInput with explicit parent_id and draft | 201 Revision for a first save or edit |
| GET /revisions | Optional limit (default 20, range 1–100) and exclusive UUID cursor | 200 page, newest version first including clear markers. Unknown cursor gives 400 |
| GET /revisions/{r} | None | 200 immutable Revision |
| GET /drafts/current | None | 200 latest Revision or 404 before first save or after clear |
| POST /revisions/{r}/restore | JSON with parent_id equal to the current head | 201 new copy with restored_from_id set to r. A clear marker gives 409 empty_revision |
| DELETE /revisions/{r} | Current head ID in path | 200 new Revision with draft null. Clearing an already empty head gives 404 |

The first parent_id must be null. Each later mutation must reference the exact head UUID, including after a clear. Stale writes return 409 stale_revision. Fetch the first history page, compare the latest text with local edits and require an explicit decision before retrying. Historical revisions remain available. There is no permanent erasure endpoint.

Revision adds positive version, created_at and nullable restored_from_id. A text draft requires format post, language (BCP 47), body containing only text (1–20,000 Unicode code points, nonblank, no NUL) and empty asset_ids. Preserve original spacing. export_asset_ids lists assets with current export consent at read time. Recheck at download.

### Dashboard behavior

GET /projects defaults to active projects. Supply archived=true for the owner’s archive only. Restore takes no body and returns a Project. Active-only reads and writes return 404 for archived rows. Restore returns 404 for active, foreign or missing IDs. Archive returns 409 if work is active. PATCH accepts a nonempty subset of title and language. Null values, mode changes and owner changes return 422.

Responses include archived_at and job_status (both nullable) and status. Archive takes precedence, then queued or running jobs give processing. Otherwise the most recent failed job gives failed. All other projects are drafts. See [shared examples](../packages/contracts/README.md). Current completion of a ping carries no publication meaning.

## Target contracts

All paths below are relative to `/api/v1`. The local app serves OpenAPI at /openapi.json and Swagger UI at /docs. JSON uses snake_case, UUID identifiers, UTC ISO timestamps and BCP 47 language tags internally. Braces denote objects, ? marks optional fields, [] denotes arrays. List responses use {items:T[],next_cursor?:string} with optional cursor and limit query. Binary transfers are identified separately.

**Auth** Public requires no token. User requires Authorization Bearer Supabase access JWT verified by FastAPI and owner-scoped lookup through every parent. Every User row can return 401 invalid session or 404 absent or inaccessible resource. Every row also supports 422 invalid input, 429 throttled and 503 dependency unavailable. Additional errors appear below. Sync completes in the response. Async returns a queued Job for polling. Require Idempotency-Key on async submissions, replay the original job for identical requests and return 409 for changed input under the same key.

## Wire types

- Project {id,title,mode:express|perform|discover,language,status,job_status,archived_at,head_revision_id:uuid|null,created_at}. ProjectInput {title:string,mode,language}.
- Asset {id,project_id,kind:original|derived,mime:string,size_bytes:int,state:pending|ready|rejected}. File references use IDs only.
- Message {id,role:user|assistant,text:string,created_at}. Turn {text?:string,asset_id?:uuid,language,base_revision_id?:uuid}. Require text or speech.
- Draft {format:post|carousel|faceless|performance,language,body:object,asset_ids:uuid[]}. Body holds text, ordered slide texts, narration script or track offsets and cut intervals in milliseconds respectively. Validate by format.
- Revision {id,project_id,parent_id?:uuid,draft:Draft,content_approved_at?:timestamp,export_asset_ids:uuid[]}. Empty export list means no approved files.
- Job {id,project_id,operation,status,progress?:int,result?:Result,error?:Error}. Result {revision_id?:uuid,message_ids?:uuid[],asset_ids?:uuid[],idea_suggestions?:string[],flags?:Flag[],warnings:string[]}. Status rules in [integration](INTEGRATION.md).
- Flag {kind:personal_detail|unsupported_claim,field:string,excerpt:string,suggestion?:string}. Redactions require a user-confirmed revision.
- Profile {learning_consent:boolean,tone:string,vocabulary:string[],storytelling:string,languages:string[]}. IdeaInput {project_id:uuid,title:string,story:string,language}. Idea adds id and created_at.
- Failure envelope {error:Error} where Error is {code:string,message:string,retryable:boolean,request_id:uuid}. Never include provider payloads.

## Route ownership

Shashwath owns shared routes, including Director messages, revisions, inspection and render dispatch, polling, cancellation and downloads. Shreya owns drafts generation, profile, transcription and carousel handlers. Vishwas owns performance analysis and rendering. Sachit owns ideas, interview, localisation and narration. Each owner maintains their feature router, schemas, client and tests. Shared jobs dispatch by operation and approved format through [registered handlers](INTEGRATION.md).

## Routes

Here p, a, r, j and i are project, asset, revision, job and idea UUIDs. A dash indicates no body. Lists use the pagination convention above.

| Method and path | Request | Success | Auth | Timing | Extra errors |
| --- | --- | --- | --- | --- | --- |
| GET /health/live | — | 200 {status:"ok"} | Public | Sync | 500 runtime failure |
| GET /health/ready | — | 200 {status:"ready"} | Public | Sync | 503 DB, broker or storage |
| GET /me | — | 200 {id,email?:string} | User | Sync | 403 disabled |
| POST /projects | ProjectInput | 201 Project | User | Sync | 409 duplicate request |
| GET /projects | list query, archived?:boolean | 200 list Project | User | Sync | 422 cursor |
| GET /projects/{p} | — | 200 Project | User | Sync | 404 project |
| PATCH /projects/{p} | {title?:string,language?:string} | 200 Project | User | Sync | 404 archived, 422 invalid update |
| POST /projects/{p}/restore | — | 200 Project | User | Sync | 404 absent or active |
| DELETE /projects/{p} | — | 204 archived | User | Sync | 409 active job |
| POST /projects/{p}/assets | multipart file | 201 Asset pending | User | Sync | 413 size, 415 type |
| GET /assets/{a} | — | 200 Asset | User | Sync | 404 asset |
| GET /assets/{a}/preview | optional Range header | 200 or 206 inline bytes | User | Sync | 409 unready, 416 range |
| GET /assets/{a}/download | revision_id query | 200 attachment bytes | User | Sync | 403 approval missing, 409 stale |
| POST /projects/{p}/messages | Turn | 202 Job | User | Async | 409 stale turn |
| GET /projects/{p}/messages | list query | 200 list Message | User | Sync | 400 cursor |
| POST /projects/{p}/transcripts | {asset_id,language} | 202 Job | User | Async | 409 asset unready |
| POST /projects/{p}/performance | {asset_ids:uuid[],enhance:boolean,offset_ms?:int} | 202 Job | User | Async | 409 unready, 415 type |
| POST /projects/{p}/interview | Turn | 202 Job | User | Async | 409 stale turn |
| POST /projects/{p}/localise | {revision_id,target_language} | 202 Job | User | Async | 409 unapproved |
| POST /projects/{p}/narration | {revision_id,voice:string} | 202 Job | User | Async | 409 unapproved |
| POST /projects/{p}/drafts | {idea_id?:uuid,turn?:Turn,format,language} | 202 Job | User | Async | 409 input unready |
| GET /projects/{p}/drafts/current | — | 200 Revision | User | Sync | 404 no draft |
| POST /projects/{p}/revisions | {parent_id:uuid or null,draft:Draft} | 201 Revision | User | Sync | 409 head changed |
| GET /projects/{p}/revisions | list query | 200 list Revision | User | Sync | 400 cursor |
| GET /projects/{p}/revisions/{r} | — | 200 Revision | User | Sync | 404 revision |
| POST /revisions/{r}/approve-content | — | 200 Revision | User | Sync | 409 stale |
| POST /revisions/{r}/approve-export | Consent below | 204 | User | Sync | 409 stale or mismatched outputs |
| POST /projects/{p}/jobs | JobInput below | 202 Job | User | Async | 409 missing prerequisite |
| GET /projects/{p}/jobs | list query, optional status | 200 list Job | User | Sync | 400 cursor |
| GET /jobs/{j} | — | 200 Job | User | Sync | 404 job |
| POST /jobs/{j}/cancel | — | 200 Job | User | Sync | 409 already succeeded or failed |
| GET /profile | — | 200 Profile | User | Sync | 404 unset |
| PUT /profile | Profile | 200 Profile | User | Sync | 409 consent conflict |
| DELETE /profile | — | 204 removed | User | Sync | 404 unset |
| POST /ideas | IdeaInput | 201 Idea | User | Sync | 409 archived source |
| GET /ideas | list query | 200 list Idea | User | Sync | 400 cursor |
| GET /ideas/{i} | — | 200 Idea | User | Sync | 404 idea |
| PATCH /ideas/{i} | {expected_version:int,title?:string,story?:string} | 200 Idea | User | Sync | 409 concurrent edit |
| DELETE /ideas/{i} | — | 204 removed | User | Sync | 404 idea |

Job.status is queued, running, succeeded, failed or cancelled. CANCELLED is terminal. Repeating cancellation returns the same cancelled job. Stop polling and discard late worker responses. Cancellation does not guarantee interruption of an external call.

Transcription jobs return result.transcript, interviews return message_ids and structured idea_suggestions. See the integrated creator endpoints below for performance review.

POST /projects/{p}/jobs accepts ping, inspect and approved render requests.

For example, a client submits a voice Turn, polls the returned job until succeeded, loads its assistant message and submits a draft. A failed job still returns HTTP 200 on status reads. Display its safe error and issue a new key only for an intentional new attempt.

### Discover compatibility

The shared job view supports interview, localise and narrate. See [handler registration](INTEGRATION.md#current-integration-branch-handoff) for availability.

## Identity Shield and content approval

GET and POST `/api/v1/projects/{p}/privacy` require the authenticated owner of an active project. Both return 200 with the current state. GET supplies `revision_id` (nullable head), `version` (project privacy counter independent of revision number), settings, review_id, findings, decisions, acknowledged, reviewed, approval_id, approved_at, stale and export_ready. IDs and timestamp are nullable. A successful redaction also returns the newly saved Revision as `revision`. Stale indicates an earlier invalidated approval with no current grant. export_ready indicates at least one currently consented output.

POST must contain the observed revision_id, version and one action plus the listed fields. Never send owner or timestamps.

| action | Additional fields and effect |
| --- | --- |
| configure | settings with enabled, identity (anonymous, pseudonymous or personal) and categories. Invalidates previous review and approval. Available before the first draft. |
| scan | No additional fields. Starts a review of saved text. With scanning disabled this starts manual review. Revoke an existing approval before rescanning. |
| review | review_id, decisions and acknowledge. Send each finding ID exactly once with choice accept, reject, custom or unresolved. Custom requires a nonblank replacement of up to 200 characters. Acknowledge unresolved findings or a disabled/empty scan explicitly. Changed text creates a new draft requiring fresh review. |
| approve | review_id and boolean confirm set to true. Requires completed review of this exact revision. |
| revoke | Current approval_id. Removes authorisation immediately and retains history. Reapproval issues a new ID. |

Findings use id, revision_id, category, start, end, suggestion and confidence. Positions count Unicode code points with exclusive end. Confidence is high or possible. Render context from the saved source rather than storing matched text again. A maximum of 500 findings is supported. Exceeding it fails the scan. Review smaller drafts or explicitly choose manual review.

401 requires login. Missing, foreign and archived projects return 404. A mismatched version or revision returns 409 stale_review. Refresh and compare before retrying. Missing prerequisites also return 409. Invalid input, decisions, acknowledgement or oversized text return 422 or 409 for a missing manual acknowledgement. Export requires a separate action below.

## Private Studio outputs

All paths use /api/v1 and require the authenticated owner of an active project. Requests referencing drafts from other projects never confer access. Responses are private and non-cacheable.

| Request | Contract |
| --- | --- |
| GET /projects/{p}/outputs | Current revision_id and approval_id, eligible narrations with ordered captions, and verified outputs including IDs, format, size_bytes, language, SHA-256, fixture marker, render metadata and nullable consent_id. No keys or signed URLs. |
| POST /projects/{p}/jobs | Idempotency-Key and Render JSON. Returns 202 Job. Use the observed approval_id as well as revision_id. |
| GET /projects/{p}/jobs | Job history with exclusive cursor. JobView adds optional created_at. Poll queued/running work. A render result contains revision_id, asset_ids and warnings. |
| POST /jobs/{j}/cancel or /retry | Cancel invalidates the lease. Retry creates or reuses a render for failed/cancelled work if its original approval still holds. |
| GET /projects/{p}/outputs/audio/{ref} | Owner-only narration preview. Use the returned narration asset UUID or local sample code. |
| GET /assets/{a}/preview | Current derived faceless video serves a separate watermarked MP4. Review text from the approved draft. |
| POST /revisions/{r}/approve-export | Send output_id, asset_ids containing the single exact final UUID, sha256 and confirm=true. To revoke send confirm=false and the current consent_id. Returns 204. |
| GET /assets/{a}/download?revision_id={r} | Owner-only UTF-8 TXT or MP4 attachment, with Content-Language, generated filename and nosniff. The server checks current consent and hashes the bounded object before streaming bytes. No range support. |

Text render example shape is `{"operation":"render","format":"text","revision_id":"<uuid>","approval_id":"<uuid>"}`. For faceless use format faceless, one narration_asset_id, captions_reviewed=true, aspect_ratio (9:16, 1:1, 16:9) and template_id (minimal, story, lesson). In local fixture mode only, substitute the returned fixture code for the narration ID. Never pass paths or caption text. Repeating an identical active or successful request reuses its job. A changed request with an existing key conflicts.

A single approved Director render proposal uses POST /projects/{p}/messages/{m}/execute with `{"confirm":true,"render":<Render>}` and Idempotency-Key. The server checks the saved plan, privacy version and output type. Only the separate user consent route can authorize download.

Missing/foreign assets and originals requested as exports return 404. Missing export permission returns 403. Stale versions, invalid manifests, corrupt bytes and changed approval return 409. Invalid shapes return 422. Refresh after conflicts and require user review.

## Integrated creator endpoints

These routes supersede earlier proposals. All paths below use /api/v1 and require the owner token. Send Idempotency-Key on job submissions. Poll GET /jobs/{id}, cancel with POST /jobs/{id}/cancel and use a fresh key for an intentional retry after failure. Reuse the same key and body on transport uncertainty.

- Express uploads a private original via POST /projects/{p}/assets and submits {operation:"inspect",asset_id} to POST /projects/{p}/jobs. POST /projects/{p}/transcripts accepts asset_id and language. Read result.transcript on the transcribe job. The transcript stays outside Director history.
- POST /projects/{p}/drafts accepts format, language and turn with text, language and optional base_revision_id. Reviewed ideas use idea_id instead of turn and expected_version in the query. Read result.revision_id and flags. GET, PUT and DELETE /profile handle private preferences. POST /profile/suggestions returns an unsaved proposal.
- Studio persists post, carousel and faceless scripts as body.text. Blank lines separate carousel slides. Performance revisions come only from the reviewed mix endpoint. Generic text edits to performance summaries create independent posts. Redaction or restoration requires a renewed mix review before another performance render.
- POST /projects/{p}/performance accepts parent_id, ordered tracks [{asset_id,role}], enhance, aspect_ratio, optional offset_ms, start_ms, end_ms, transcribe and language. Roles are video, vocal, instrumental and other. Progress, warnings, settings, duration_ms, sync and optional transcript live on the performance job. GET /projects/{p}/performance/{job}/preview returns a private reduced MP4. POST /projects/{p}/performance/{job}/review accepts confirm=true and captions [{start_ms,end_ms,text,language}] on the output clock. It creates an unapproved revision under the original expected head.
- Use the approved render job shape above with format carousel and aspect_ratio 1:1, or format performance with the reviewed mix ratio already bound. GET /projects/{p}/outputs returns slide_index for each carousel PNG. Each verified file needs its own exact asset ID and digest for approval. Preview assets are ineligible for download.
- For a pending Discover recording, POST /projects/{p}/jobs with operation inspect, asset_id and an Idempotency-Key. Poll GET /jobs/{id} and recheck GET /assets/{a} for a ready original audio asset in the same project. The server measures up to 30 seconds of decoded speech.
- POST /projects/{p}/localise accepts revision_id and target_language. Its result.revision_id references a new unapproved post. POST /projects/{p}/narration accepts revision_id and voice. Both require the current approved revision and an Idempotency-Key. Fetch private WAV bytes via GET /projects/{p}/outputs/audio/{asset_id} with the first result.asset_ids entry.

Director clarification is an assistant message without a plan. It has no execution authority. Only a persisted proposal may be confirmed. A changed style consent version invalidates an in-flight Director draft.
