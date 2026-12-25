# Git workflow

The Phase 1 foundation is published at `fb3b2ce`. Keep `main` for releases and `develop` for integration. Each teammate creates and publishes only their own feature branch. Use the [clone and branch commands](../README.md#clone-and-publish-your-branch) for your name. Confirm your approved feature scope before implementation.

## First publication by the owner

| Owner | Branch | Action |
| --- | --- | --- |
| Shreya | `feature/express` | Create from origin/develop and publish |
| Vishwas | `feature/perform` | Create from origin/develop and publish |
| Sachit | `feature/discover` | Create from origin/develop and publish |
| Shashwath | `feature/core-studio` | Already published. Continue on the existing branch |

Start with a clean checkout. Fetch current refs and check for prior work, including any local branch left over from the original setup.

```sh
git status --short
git fetch --prune origin
git branch -a
```

If your branch is absent locally and remotely, replace NAME with your assigned suffix (express, perform or discover) and run both commands in order.

```sh
git switch --no-track -c feature/NAME origin/develop
git push -u origin feature/NAME
```

If a local copy already exists, inspect it with `git log --oneline origin/develop..feature/NAME`. Preserve any work. If it is unchanged from the foundation and the remote branch is absent, switch to it, run `git merge --ff-only origin/develop` and publish with the same push command. If the remote branch already exists or histories diverge, coordinate with the owner before proceeding. Never reset or force-push to resolve a conflict.

## Pull requests

1. Keep UI, API and tests together. From a clean feature branch run `git fetch origin` and `git merge origin/develop` regularly. Confirm your branch with `git branch --show-current` before merging.
2. Announce shared edits first. Use focused commits such as `feat(perform): preview aligned tracks` or `fix(studio): reject stale approval`.
3. Open a small PR into develop with checklist item, contract impact, checks run, screenshots or probe evidence, gaps and rollback. Exclude secrets and recordings.
4. Get peer review and affected consumer approval for shared interfaces. Resolve conflicts with the file owner, retest and merge working increments as soon as ready. Other owners pull develop.
5. Promote develop to main by release PR after P0 checks and rehearsal. Revert regressions through reviewed changes and coordinate database recovery separately.

Shashwath coordinates manifests, lockfiles, infra, shared routing, migrations and root configuration. Use one editor per shared change and follow the [contract procedure](INTEGRATION.md). Run checks locally and attach evidence. GitHub Actions and advanced CI/CD are optional until the core application works.
