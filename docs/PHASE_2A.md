# Phase 2A completion report

Shashwath · feature/core-studio · local implementation complete, hosted authentication pending. No commit or publication.

## Authentication and shell

/login and /register support password sign-in, sign-up and confirmation guidance. /forgot-password requests a recovery email and /reset-password updates the password. The browser restores and refreshes Supabase sessions. Protected views wait for GET /api/v1/me. FastAPI verifies the JWT and enforces ownership on private data. It synchronizes the verified identity record on access. The shared sidebar, mobile navigation, account menu, logout, notifications and retry states are available across protected views.

Review the existing project's redirect allowlist for /login and /reset-password at each configured web origin. Keep email confirmation enabled. Verify real confirmation, recovery delivery, refresh, logout and two-account isolation once authorized accounts are available. No hosted settings were changed. References reviewed include [Supabase password flow](https://supabase.com/docs/guides/auth/passwords), [session events](https://supabase.com/docs/reference/javascript/auth-onauthstatechange), [JWTs](https://supabase.com/docs/guides/auth/jwts) and [Next.js authentication](https://nextjs.org/docs/app/guides/authentication).

## Dashboard and Studio

The dashboard at / shows six recent projects by creation time and links to the existing Express, Perform and Discover routes. /projects supports search, filters, drafts and archived records. /studio selects a project and /projects/[id]/studio displays metadata and permits project management. The browser fetches paginated lists before filtering locally, which may need server-side search for large libraries. Processing projects trigger polling every eight seconds.

Under /api/v1, GET and POST /projects list and create projects. GET, PATCH and DELETE /projects/{p} read, edit title or language, and archive. Use archived=true on the list and POST /projects/{p}/restore for recovery. Foreign projects return 404. Active work blocks archival with 409. See [API](API.md) and [contracts](../packages/contracts/README.md) for consumer review.

ProjectView adds archived_at, job_status and status. Archived takes precedence, active jobs imply processing, latest failure implies failed and other active projects remain drafts until a publication lifecycle exists. Status uses existing job data. No database migration or storage change was required.

## Verification

- make lint passed Ruff, formatting, TypeScript and frontend lint. make test passed the foundation checks. make build passed the production Next.js build.
- alembic check detected no pending schema operations. pytest -q --tb=short passed 10 tests including 3 integration tests with local PostgreSQL, Redis, Celery and the storage emulator. Coverage includes identity, ownership, project lifecycle and job status. A Starlette TestClient deprecation warning remains.
- node tests/e2e/foundation.mjs with CHROMIUM_PATH set to local Chromium passed. Intercepted Supabase responses and synthetic ES256 tokens exercised registration, login errors, persistence, recovery, logout and protected routes. FastAPI and PostgreSQL were real local services. Browser checks covered navigation, project creation, rename and language edits, filters, Studio resume, archive and restore, 375px layout, 503 retry and 401 handling. Synthetic records may remain locally.

## Handoff

No feature-owner routes or feature implementations changed. Review the new project response fields with consumers. After approval, prioritize revision history and concurrent edit protection in 2B. Full editing, job controls, Director orchestration, Identity Shield, faceless rendering and exports remain future work. See the [Core Studio plan](plans/CORE_STUDIO.md).

## Changed files
- `README.md`
- `apps/api/app/core/auth.py`
- `apps/api/app/models/platform.py`
- `apps/api/app/repositories/access.py`
- `apps/api/app/routers/platform.py`
- `apps/api/app/schemas/platform.py`
- `apps/api/tests/integration/test_platform.py`
- `apps/api/tests/unit/test_contracts.py`
- `apps/web/src/app/forgot-password/page.tsx`
- `apps/web/src/app/globals.css`
- `apps/web/src/app/layout.tsx`
- `apps/web/src/app/login/page.tsx`
- `apps/web/src/app/page.tsx`
- `apps/web/src/app/projects/[id]/studio/page.tsx`
- `apps/web/src/app/projects/page.tsx`
- `apps/web/src/app/register/page.tsx`
- `apps/web/src/app/reset-password/page.tsx`
- `apps/web/src/app/studio/page.tsx`
- `apps/web/src/components/auth/auth-form.tsx`
- `apps/web/src/components/auth/session.tsx`
- `apps/web/src/components/layout/navigation.tsx`
- `apps/web/src/components/shared/art.tsx`
- `apps/web/src/components/shared/brand.tsx`
- `apps/web/src/components/shared/mode-placeholder.tsx`
- `apps/web/src/components/ui/button.tsx`
- `apps/web/src/features/studio/dashboard.tsx`
- `apps/web/src/features/studio/project-dialog.tsx`
- `apps/web/src/features/studio/projects.ts`
- `apps/web/src/lib/auth.ts`
- `apps/web/src/types/fixture.test.ts`
- `apps/web/src/types/platform.ts`
- `devplan.md`
- `docs/API.md`
- `docs/ARCHITECTURE.md`
- `docs/DATABASE.md`
- `docs/DEVELOPMENT.md`
- `docs/INTEGRATION.md`
- `docs/PHASE_2A.md`
- `docs/TESTING.md`
- `docs/plans/CORE_STUDIO.md`
- `packages/contracts/README.md`
- `packages/contracts/dev-fixture.json`
- `tests/e2e/fixture_api.py`
- `tests/e2e/foundation.mjs`
