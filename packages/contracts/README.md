# Shared foundations v1

Use the running API at /openapi.json as the HTTP source of truth. Mirror wire shapes in apps/web/src/types/platform.ts and apps/api/app/schemas. The DEV FIXTURE file exercises accepted input, successful polling, denial, a draft and idea handoff. Pytest validates these against Pydantic. TypeScript checks structural compatibility during typecheck. Never import these examples into the running UI.

RevisionDraft is an internal flattened transport. For the REST revision body, keep parent_id at the top and move format, body, language and asset_ids into draft. Handoff.target_project_id becomes the destination project path parameter. Resolve ownership on both sides. Neither contract grants permission or implements a workflow.

Use Bearer access tokens and opaque UUIDs. Send BCP 47 language tags, snake_case JSON and UTC timestamps. See [API](../../docs/API.md) for availability and [integration](../../docs/INTEGRATION.md) for shared ownership. Change schemas, client types, fixtures and consumer tests in one reviewed PR.

## Core Studio · Phase 2A

ProjectView adds status (draft, processing, failed or archived), nullable job_status and nullable archived_at. ProjectInput is unchanged. ProjectUpdate accepts title or language or both. Pass archived=true for archived records only. POST /projects/{id}/restore returns an active ProjectView. Never infer ownership from a URL or use mode as a permission. Reference [API semantics](../../docs/API.md#dashboard-behavior) before consuming. Shashwath coordinates these additive changes. Consumer review remains pending.

## Studio text revisions

Use RevisionInput for writes and Revision for responses. The [offline example](dev-fixture.json) supplies a first save. ProjectView.head_revision_id is nullable. Pass that observed value as parent_id even after clearing. Keep version numbers for display and use UUIDs for concurrency checks. Only post text with no assets is supported. A null draft in history marks a clear. See [API details](../../docs/API.md#studio-revisions) and [producer coordination](../../docs/INTEGRATION.md#studio-text-handoff). Consumer review remains pending.

## Director handoff

See [conversation endpoints](../../docs/API.md#director-conversations) and [step dependencies](../../docs/INTEGRATION.md#director-dispatch). TypeScript exposes Step, DirectorMessage and Conversation. Job.operation also accepts director_plan and director_execute with optional progress and result.message_ids. Client submission of steps, handler names, owner IDs, approval flags or fixture switches is forbidden. A Turn references the observed saved head. A separate user confirmation names the persisted assistant message.

A minimal offline planner response for an English DEV FIXTURE text turn is `{"proposed_steps":[{"op":"draft","format":"post"}]}`. Core validates the proposal and supplies a project-scoped WorkflowRequest. A drafting handler returns only a validated TextDraft inside WorkflowResult.draft. Consumers should review the [Python contracts](../../apps/api/app/schemas/director.py) before wiring any live operation. Never treat a Director response as an approved or saved revision.

The [Discover Core handoff](../../docs/INTEGRATION.md#discover-core-handoff) specifies owner-bound repository methods, request types, dispatch queues, scratch artifact lifetime and pending story representation. The shared JobResult accepts the published string list. Structured stories need a coordinated contract revision.

## Identity Shield

The Preferences example in [dev-fixture.json](dev-fixture.json) is synthetic. See [privacy commands](../../docs/API.md#identity-shield-and-content-approval) and [ApprovedRevision and ExportGrant](../../docs/INTEGRATION.md#approved-content-projection). Use Unicode code points for source offsets. Fetch the current version before writing. No producer can set approval timestamps or inherit approval on a new revision.

## Render contracts

The synthetic Render and Cue entries in dev-fixture.json exercise [Core schemas](../../apps/api/app/schemas/exports.py). Replace example UUIDs only with the authenticated project's live head and approval. The fixture selector is accepted only for the exact script in a locally installed fixture registry. See [API actions](../../docs/API.md#private-studio-outputs) and [producer coordination](../../docs/INTEGRATION.md#faceless-and-artifact-handoff). A staged handle, job ID, output ID, asset ID and consent ID serve distinct purposes. Only a verified derived asset UUID can be requested for download.

## Integrated creator contracts

Use [creator requests](../../docs/API.md#integrated-creator-endpoints) and [Discover task registration](../../docs/INTEGRATION.md#current-integration-branch-handoff). Job operations add inspect, transcribe, express and performance. Optional results add transcript and performance. Structured idea_suggestions contain id, title, story, language, grounded and source_quotes. Legacy strings remain readable. Render formats include carousel and performance. PNG manifests contain ordered_assets matching result.asset_ids, with one-based output positions and independent export grants.

Discover uses the [integrated endpoints](../../docs/API.md#integrated-creator-endpoints) and the existing JobView. An upload acknowledgement does not establish speech readiness. Validate the same project and asset after inspection. Translation changes the project head and invalidates prior approval. Narration cue timing is estimated and requires review. The consumer can restore the current approved script from Studio after a reload. No migration or new wire fields are required.
