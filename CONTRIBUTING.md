# Contributing to BloodClaw

Read [AGENTS.md](AGENTS.md) first. Use English throughout the repository, including code comments, docstrings, examples, tests and pull requests. Only `BUILD_PLAN.md` and `first_build/` remain in German. Submit every change to `main` through a pull request. Never push directly or merge without authorization.

## Branch names

Use one branch per task in the form `type/short-description`. Use lowercase English letters, digits and single hyphens with exactly one slash. CI reads the allowed prefixes from this table.

| Prefix | Purpose | Example |
|---|---|---|
| `feat/` | New feature | `feat/idle-review` |
| `fix/` | Bug fix | `fix/job-recovery` |
| `security/` | Security fix | `security/isolate-workers` |
| `docs/` | Documentation | `docs/kiri-setup` |
| `chore/` | Maintenance | `chore/clean-assets` |
| `refactor/` | Refactoring without behavior changes | `refactor/tool-dispatch` |
| `perf/` | Performance | `perf/fts5-search` |
| `test/` | Tests and fixtures | `test/approval-timeout` |
| `ci/` | GitHub Actions | `ci/check-links` |
| `build/` | Packaging and builds | `build/python-wheel` |

These conventions draw on [0x1337Claw](https://github.com/pierelucas/0x1337Claw/blob/master/CONTRIBUTING.md). BloodClaw is independent and has no fork synchronization process.

## Worktrees

Inspect your branch, worktrees, remotes, index and local edits first. Give each parallel session a separate worktree outside the project directory. Start from the root of your clone.

```bash
git status --short --branch
git worktree list
git remote -v
git fetch --prune origin
git worktree add -b feat/idle-review ../BloodClaw-feat-idle-review origin/main
cd ../BloodClaw-feat-idle-review
```

Preserve other contributors' edits and staging. Obtain permission before renaming branches. Never stash, discard or publish someone else's work. Stage specific paths and review `git diff --cached` before committing. Inspect the entire branch before pushing.

```bash
git branch --show-current
git status --short --branch
git diff --check origin/main...HEAD
git diff origin/main...HEAD
git push -u origin HEAD
```

Document behavior, tests, risks and rollback in the PR. After merging, remove only your own clean worktree from the main checkout with `git worktree remove ../BloodClaw-feat-idle-review`. Never force removal.

## Automated checks

Pushes, pull requests and manual runs trigger read-only checks.

- **Repository** validates local documentation targets and branch names.
- **Lint** runs Ruff on Python and actionlint on workflows.
- **Testing** checks branch rules, the lockfile, types, offline tests and evaluation replay. Live tests stay disabled.
- **Security** runs Ruff security rules and pip-audit on exported dependencies.
- **Containers** checks Dockerfiles and Containerfiles with Hadolint. Compose files are parsed individually without variable resolution, service startup or cross-file consistency checks so that overrides can stand alone. The summary reports the file count. Kiri compatibility requires separate testing.
- **Plugin SDK** checks the bundled example, draft creation and the proposal queue.

For quick local checks, run `python3 .github/scripts/test_checks.py` and `uvx ruff@0.14.10 check . .github/scripts`.
