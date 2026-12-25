# Shared foundations v1

Use the running API at /openapi.json as the HTTP source of truth. Mirror wire shapes in apps/web/src/types/platform.ts and apps/api/app/schemas. The DEV FIXTURE file exercises accepted input, successful polling, denial, a draft and idea handoff. Pytest validates these against Pydantic. TypeScript checks structural compatibility during typecheck. Never import these examples into the running UI.

RevisionDraft is an internal flattened transport. For the planned REST revision body, keep parent_id at the top and move format, body, language and asset_ids into draft. Handoff.target_project_id becomes the destination project path parameter. Resolve ownership on both sides. Neither contract grants permission or implements a workflow.

Use Bearer access tokens and opaque UUIDs. Send BCP 47 language tags, snake_case JSON and UTC timestamps. See [API](../../docs/API.md) for availability and [integration](../../docs/INTEGRATION.md) for shared ownership. Change schemas, client types, fixtures and consumer tests in one reviewed PR.
