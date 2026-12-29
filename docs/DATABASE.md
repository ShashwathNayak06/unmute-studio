# PostgreSQL design proposal

Migration de13ec03925b creates users, projects, assets and jobs only. See [migration source](../apps/api/migrations/versions/de13ec03925b_foundation.py) for exact columns. The foundation predates revision pointers. Assets omit probe and lineage. Jobs store operation, status, attempts, lease, idempotency key and error code. A ping has no variable input or artifact result. New operations will require the proposed request hash and richer persistence. Run make migrate to upgrade and check drift.

Phase 2A uses existing users.email, projects.archived_at and job rows. The identity upsert mirrors verified email claims for enabled users. Project.job_status is a correlated SQL expression prioritising active jobs, then newest creation timestamp and UUID. Project.status is derived at read time. Archive listing and restore are separate owner-scoped queries. All other project lookups require active rows. No schema change or migration was required.

## Phase 2B storage

[Migration a4211b29fe70](../apps/api/migrations/versions/a4211b29fe70_revisions.py) adds nullable projects.head_revision_id and revisions with UUID id, created_at timestamptz, project_id, parent_id and restored_from_id UUIDs, positive integer version and nullable JSONB draft. Existing projects start with no head. Composite foreign keys on project and revision IDs prevent cross-project heads, parents and restoration sources. Unique (project_id, version) supports newest-first paging. A null draft records a clear.

The API locks the active owned project with SELECT FOR UPDATE, checks the expected head, inserts the next immutable version and updates the pointer in one transaction. Restore copies content into a new version. Applications must use the same append operation for future producers. Downgrade drops all revision history and the pointer. Back up before rollback. Only rehearse in an isolated database or schema.

## Director persistence

[Migration b512feb447d0](../apps/api/migrations/versions/b512feb447d0_director.py) follows a4211b29fe70. Run `make migrate` before restarting API, workers and beat. Messages store role, text, project, job, optional validated plan and optional text draft. A composite foreign key binds each message to its project's job. Unique (job_id,role) permits one submission and one reply. The initial history index is superseded below.

Jobs add nullable input and result JSONB, request_hash, progress (0–100) and a unique proposal_id for execution deduplication. The job input snapshots the owner, turn, context, fixture provenance and confirmed plan when applicable. The result points to a message. Existing ping rows remain valid. Keep this data private. Back up before rollback. Downgrade removes messages and Director-specific fields. Drain jobs and address incompatible Director operation rows before running older binaries.

## Target schema

 Every table has id uuid primary key and created_at timestamptz default now(). Fields are required unless marked ?. All *_id fields are uuid. Arrows name foreign targets. Use timestamptz for all *_at columns. Validate jsonb with versioned Pydantic schemas.

| Table | Additional columns | Indexes beyond PK |
| --- | --- | --- |
| users | id mirrors verified Supabase subject, email text?, disabled_at? | unique id via PK |
| projects | owner_id → users, title text, mode text, language text, head_revision_id? → revisions, archived_at? | (owner_id, created_at) where active |
| style_profiles | user_id → users, learning_consent boolean default false, consent_at?, tone text, vocabulary text[], storytelling text, languages text[], updated_at | unique (user_id) |
| assets | project_id → projects, kind text, object_key text, mime text, size_bytes bigint, sha256 char(64), state text, probe jsonb?, source_asset_id? → assets | unique (object_key), (project_id, created_at) |
| messages | project_id → projects, role text, text text, asset_id? → assets, job_id? → jobs | (project_id, created_at, id), (job_id) |
| revisions | project_id → projects, parent_id? → revisions, draft jsonb, content_approved_at?, export_approved_at? | (project_id, created_at), (parent_id) |
| jobs | project_id → projects, revision_id? → revisions, operation text, input jsonb, idempotency_key text, request_hash text, status text, progress smallint?, attempts int, lease_until_at?, lease_token uuid?, result jsonb?, error jsonb?, updated_at | unique (project_id, idempotency_key), (status, updated_at), (revision_id) |
| job_outputs | job_id → jobs, project_id → projects, asset_id → assets, position int, purpose text, export_approved_at? | unique (job_id, position), unique (asset_id) |
| ideas | project_id → projects, title text, story text, language text, updated_at | (project_id, created_at) |
| feedback | project_id → projects, revision_id → revisions, rating smallint?, comment text? | (revision_id, created_at) |

Shreya defines style profile semantics, Sachit defines ideas and interview turns, Vishwas defines probe metadata and performance draft fields. Shashwath reviews changes against shared ownership and revision constraints. One database serves all features.

Job status accepts queued, running, succeeded, failed and cancelled (CANCELLED). Cancellation clears the lease in the same transaction. Completion must match a running row and current lease before committing any outputs. Exclude terminal rows from recovery.

## Relationships

```mermaid
erDiagram
  USERS ||--o{ PROJECTS : owns
  USERS ||--o| STYLE_PROFILES : configures
  PROJECTS ||--o{ ASSETS : contains
  PROJECTS ||--o{ MESSAGES : records
  PROJECTS ||--o{ REVISIONS : versions
  PROJECTS ||--o{ JOBS : schedules
  PROJECTS ||--o{ IDEAS : originates
  REVISIONS o|--o{ JOBS : supplies
  REVISIONS ||--o{ FEEDBACK : receives
  JOBS ||--o{ JOB_OUTPUTS : produces
  ASSETS ||--o| JOB_OUTPUTS : identifies
  ASSETS o|--o{ MESSAGES : accompanies
  REVISIONS o|--o{ REVISIONS : precedes
```

## Integrity and access

Derive owner from verified subject. Every child query joins projects and checks owner_id and active status except for owner-scoped Idea Bank access to saved stories from archived sources. Scope profile writes by user_id. Resolve idea conversion across projects only after checking both owners. Preserve saved ideas from archived projects in the owner's bank. Hard deletion requires an explicit retention policy.

Add unique (project_id,id) to assets, jobs and revisions for composite FKs on child references including parent, source, job output and feedback. Link (projects.id,head_revision_id) to revisions(project_id,id) after both tables exist. Check JSON asset IDs against project membership in services. Use restrictive deletes for originals and referenced history.

Constrain modes, roles, kinds, states and operations to contract enums. Check progress between 0 and 100 and sizes positive. Store immutable draft bodies. Lock project head on edits and approvals. Approve only final-purpose outputs of successful render jobs for the approved head. Replace selected output approvals atomically and derive export_asset_ids from those rows. Interim assets never qualify. Delete profile on request and invalidate cached preferences.

## Alembic rollout

Shashwath coordinates models, repositories and a single migration chain. Create users and projects first, then independent children, jobs and dependent rows, then circular head constraints. Test upgrade on empty and populated disposable databases, verify indexes and cross-project failures and rehearse rollback. Expand nullable fields, backfill, deploy readers and only then tighten constraints. Back up before destructive changes and test object reconciliation separately.

## Shared persistence after Director

Run make migrate before restarting services. The single chain continues from b512feb447d0 through c70a1ed4b526 (ideas) to d3b95ae170f2 (message channels). The ideas table uses UUID id and project FK, title varchar(160), story text up to 5000 characters, language varchar(64), positive integer version starting at one and timezone-aware created_at, updated_at and nullable deleted_at. Derive owner and archive status from the project. Archive blocks creation but preserves saved ideas. Version checks happen in the update statement. Deletion increments version and hides the row. Project and live page indexes support descending (created_at,id) pagination. An owned deleted cursor still locates its boundary.

Messages require channel (director or discover) and language. Legacy rows become director with turn language falling back to project language. The history index covers project_id, channel, created_at and id. Downgrade refuses to remove channel isolation while Discover messages exist. Rolling back the idea migration drops saved stories. Back up first and use disposable schemas for rollback tests.

## Privacy and approvals

Migration `450e447fe649` follows `d3b95ae170f2`. Run make migrate before starting API and workers. Existing projects read default settings and start at privacy_version zero. No content is pre-approved.

- projects adds privacy_settings (nullable JSONB) and privacy_version (integer). The project row lock serializes review changes, approvals, archive and revision writes. The version fences stale UI actions and queued Director jobs.
- privacy_reviews stores UUID id, project_id and revision_id, settings snapshot, findings and decisions as JSONB, acknowledged, created_at, completed_at and invalidated_at. The composite FK targets the project's revision. Findings use offsets. Decisions may contain private custom replacements.
- content_approvals stores UUID id, owner_id referencing users, project_id, revision_id, review_id, created_at (approval time), revoked_at and invalidated_at. A composite FK binds all three review coordinates. Active queries also require the verified project owner and head.
- Partial unique indexes allow one current review and one active approval per project. Changes to the head, settings or archival invalidate current records in the same transaction. Restoration never revives approval. Revocation retains the completed review. All times are timezone-aware.

The following migration installs the output manifest store. Back up before downgrade, which removes privacy settings and approval history. Never infer approval from restored draft data.

## Verified outputs

Run make migrate to apply `821cf9beabbc` after `450e447fe649`. Existing assets and approvals gain composite unique keys. No previous migration is edited.

- job_outputs stores one verified final or narration per producing job and unique derived asset. Composite foreign keys bind the same project, revision, content approval, review, owner, job and asset. It records format, language, size and SHA-256. JSONB manifest metadata includes verification, synthetic provenance, duration, template, ratio, narration reference and separate preview hash/size where applicable. Narration manifests retain private cues.
- export_consents references a project/output pair, snapshots the full ExportGrant as JSONB and preserves created_at and revoked_at. A partial unique index permits one unrevoked grant per output. A grant becomes ineffective whenever the linked content approval becomes invalid, even after reapproval of the same revision.
- jobs.input stores the server-derived identity and validated request. Request hashes deduplicate matching queued, running and successful jobs under the project lock. Progress and leases use existing job columns. Only the final transaction registers the derived asset, manifest and successful job result together.

The application never exposes a scratch key. Cleanup removes failed writes and reconciles abandoned objects. Back up manifests and private storage before rollback. Downgrade removes output and consent tables without deleting object bytes.

## Integrated creator storage

991ca35eae23 follows 821cf9beabbc. style_profiles holds one owner FK, a rotating version UUID and JSONB preferences. Writes compare versions under the user lock. job_outputs uses a unique (job_id, position) with one-based positions and retains unique asset IDs. An ordered PNG set commits in one transaction. Downgrade to single-output uniqueness will fail safely with multi-slide jobs present. Exercise rollback on a disposable schema only.

Job input carries owner and validated request. Performance preview assets stay private and lack export manifests. Successful review ties the preview job to a revision and its cues. Final rendering checks that link and the current content grant before registering a new output.
