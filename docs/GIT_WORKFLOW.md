# Proposed Git workflow

Phase 1 and its scope audit are approved. Commit and push still require explicit approval. Branches below describe the team strategy. After the reviewed foundation commit is available, create develop at that commit and create all four branches from the same develop tip. Coordinate one person to publish branches when authorised. Each teammate then tracks only their assigned branch locally. Wait for Phase 2 approval before feature work.

```text
main
└── develop
    ├── feature/express
    ├── feature/perform
    ├── feature/discover
    └── feature/core-studio
```

1. After authorisation, start from develop. Shreya owns express, Vishwas perform, Sachit discover and Shashwath core-studio. Keep UI, API and tests together. Sync develop regularly without force-pushing shared history.
2. Announce shared edits first. Use focused commits such as `feat(perform): preview aligned tracks` or `fix(studio): reject stale approval`.
3. Open a small PR into develop with checklist item, contract impact, checks run, screenshots or probe evidence, gaps and rollback. Exclude secrets and recordings.
4. Get peer review and affected consumer approval for shared interfaces. Resolve conflicts with the file owner, retest and merge working increments as soon as ready. Other owners pull develop.
5. Promote develop to main by release PR after P0 checks and rehearsal. Revert regressions through reviewed changes and coordinate database recovery separately.

Shashwath coordinates manifests, lockfiles, infra, shared routing, migrations and root configuration. Use one editor per shared change and follow the [contract procedure](INTEGRATION.md). Run checks locally and attach evidence. GitHub Actions and advanced CI/CD are optional until the core application works.
