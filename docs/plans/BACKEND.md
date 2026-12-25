# Backend and infrastructure lane

## Objective and ownership

Deliver a secure FastAPI boundary and durable execution across all modes. Own apps/api/app/{core,routers,schemas,models,db,repositories,services,tasks}, apps/api/migrations, backend test subtrees, infra, scripts and .github/workflows. Coordinate packages/contracts, root settings and Python dependency changes. AI and Media own their engines.

## Internal design and external interfaces

Route → Pydantic DTO → service → repository or scoped object store. Services own transaction boundaries. Celery tasks load jobs and call injected engine ports. Implement [REST v1](../API.md) for Web and supply [typed requests, scoped readers and staging writers](../INTEGRATION.md) to engines. Persist results using the [schema](../DATABASE.md).

## Implementation and progress

- [ ] G1 agree on runtime pins, settings validation and example schemas. Define Compose services, readiness probes, local private bucket and CI checks.
- [ ] G1 configure SQLAlchemy sessions and Alembic chain. Map verified Supabase subjects, reject invalid JWTs and test two independent owners.
- [ ] G1 stream uploads with byte limits and checksums. Reserve immutable keys, queue inspection and gate preview by owner and state.
- [ ] G1 dispatch job IDs through Redis, claim leases, reconcile stuck work and expose polling. Test duplicate requests and worker interruption.
- [ ] G2 implement projects, messages, drafts, revision comparison, content approval and text packaging. Enforce exact export selection and private streaming.
- [ ] G3 wire profile consent, Idea Bank, AI proposals, media jobs and final output registration. Verify archived project behaviour and profile deletion.
- [ ] G4 build API and worker images, isolate queues, test staging migration, restore and deployment rollback. Record health and failure metrics.

## Dependencies and independent testing

Use temporary stub WorkflowResult and MediaResult ports under backend tests while engines develop. Run against disposable real state services and a test signing key with isolated verifier settings. Exercise expired sessions, storage failures, orphan cleanup and duplicate dispatch. Coordinate actual Supabase configuration and web origin with Frontend. Confirm media limits and provider budgets with both engines before staging.

## Acceptance

A fresh environment migrates cleanly. An authenticated upload survives a worker restart with one visible result. A second user cannot access it. A stale edit cannot inherit export approval. All three modes complete through the same API and staging rollback is rehearsed. Track evidence in the [roadmap](../../devplan.md).
