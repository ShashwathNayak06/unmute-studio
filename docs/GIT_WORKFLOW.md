# Proposed Git workflow

No branch operations are part of Phase 0.

```text
main
└── develop
    ├── feature/backend-infrastructure
    ├── feature/ai-engine
    ├── feature/media-engine
    └── feature/frontend
```

Keep main for reviewed, demo-ready releases. Use develop as the integration branch. Start each feature line from develop after authorisation. Each lane owns its [plan](../devplan.md) and directories. Keep incremental PRs small enough to review and integrate daily.

## Change cycle

1. Announce scope, paths and contract effects before editing. Sync develop at the start of work and before review. Merge shared history without force-pushing team branches.
2. Use focused commits such as `feat(media): validate output duration`, `fix(api): reject stale approvals` or `docs(ai): record language checks`. Keep unrelated formatting separate.
3. Open a PR to develop with checklist item, behaviour, schema impact, test evidence, screenshots or probe summaries where relevant, known gaps and rollback. Remove secrets and user media.
4. Require another lane's review and affected consumer approval for shared interfaces. Resolve conflicts with the file owner. Rerun affected checks after resolution. Merge passing slices regularly and sync other lanes.
5. Promote develop to main through a release PR after the live rehearsal, migration check and P0 acceptance. Revert a broken slice with a reviewed change and coordinate database recovery separately.

## Shared files

Backend coordinates root configuration, infra, CI, API schemas and migration ordering. Frontend coordinates web manifests and lockfile. Nominate one editor per roadmap or shared document change. Land contract updates before dependent implementations using the [compatibility procedure](INTEGRATION.md). Keep test fixtures namespaced and avoid simultaneous lockfile regeneration.
