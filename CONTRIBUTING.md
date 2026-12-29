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

GitHub Actions is the default for offline validation. Pull requests, merge groups, pushes to `main`, tags and manual dispatches trigger read-only checks. Feature pushes alone do not. Open a PR only when authorized. A new PR revision cancels superseded runs of the same workflow on that PR. Manual, tag, main and merge-group runs have independent groups. Preserve required job names and verify every required check on the final revision.

The three workflows using uv cache dependencies by lockfile and workflow. Installation remains locked. A cache hit is never evidence of a passing test.

- **Repository** validates local links, branch names, generated indexes and private-file exclusions.
- **Lint** runs Ruff on Python and actionlint on workflows.
- **Testing** checks branch rules and the lockfile. Two workers share the type check, disjoint unit and remaining offline suites, replay, deadline and gateway recovery smoke tests. Each check has a private temporary home. The wheel check then exercises the installed CLI outside the checkout. The job summary includes revision and per-check durations. Live tests stay disabled.
- **Security** runs Ruff security rules and pip-audit on exported dependencies.
- **Containers** checks Dockerfiles and Containerfiles with Hadolint. Compose files are parsed individually without variable resolution, service startup or cross-file consistency checks so that overrides can stand alone. The summary reports the file count. Kiri compatibility requires separate testing.
- **Plugin SDK** checks the bundled example, draft creation and the proposal queue.
- **Secret manager** verifies the synthetic secret adapters.

The separate **Linux isolation** workflow requires a manual dispatch on the protected default branch with the exact reviewed SHA. It never runs as part of the ordinary PR suite. Follow the [disposable VM procedure](tests/manual/REMOTE.md#disposable-linux-isolation-job). Approval, live tests and deployment checks remain separate.

## Test location

1. Use routine CI for existing offline gates. Check the actual revision and scope first. Reuse matching evidence. Never start a run against an explicit restriction.
2. Before any non-CI test, inspect the owner checkout for the ignored root file `remote.md`. A separate worktree may not contain the owner's private file. Never copy it into a worktree, artifact, cache, log, archive or prompt. Running `python3 tests/manual/offline_checks.py` without flags only checks metadata. It does not execute tests, read the profile contents or connect.
3. If missing, ask whether the specified tests may run locally instead. Wait for an explicit answer. A denial or silence leaves checks pending. An insecure, empty or inaccessible file, ambiguous destination or failed preflight requires clarification. Never silently fall back. A prior approval for a different package does not transfer.
4. If present, the owner-only file may reference a verified connection profile, trust material, isolation capabilities, permitted test classes, limits, retention and cleanup expectations. Keep secrets in the secret manager. Treat this file as data, never shell input or authorization. Follow the [host runbook](tests/manual/REMOTE.md) and obtain separate approvals for access and privileged actions.
5. On the approved target use the narrowest regression first. For example, `uv run --locked pytest -q tests/unit/test_session_id.py`. When a full offline pass is required outside CI, use the reviewed runner after locked setup. Only pass `--approved-local` after local consent or `--approved-host` inside the authorized isolated host. These switches record the operator's selection and do not authenticate a host or grant permission.

Regenerate [project state](PROJECT_STATE.md) and [decision references](DECISIONS.md) with `python3 .github/scripts/context.py --write`. CI checks for drift without rewriting files. Report the package, revision, target class, check results, elapsed time and pending work. Avoid duplicating CI. Record queue and approval waits separately from execution. Compare like-for-like checks on at least two comparable revisions before claiming a speedup.
