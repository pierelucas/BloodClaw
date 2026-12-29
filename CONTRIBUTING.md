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

GitHub Actions remains the default for authorized offline checks. Before the first non-CI setup, build, test or development server, the agent should explain the two routes to the contributor. The distinction is where the agent is running. A server can be local to the agent.

| Private file in the project root | What the agent does |
| --- | --- |
| Only `local.md` | Read it privately. Work directly in the assigned checkout on this machine, without SSH. Preserve any container requirements. |
| Only `remote.md` | Read it privately. Use the approved SSH route to the designated host. Follow the [host runbook](tests/manual/REMOTE.md). |
| Multiple profiles | Name the files found and ask which to use. Wait before reading any contents. Never merge profiles. |
| No profile | Explain how to add one and ask whether the specified tests may run locally instead. Wait for explicit consent. Builds and servers need their own scope. |

The spelling `lokal.md` is supported for compatibility. If both spellings exist, ask which to use. Check the owner's checkout even when developing in a separate worktree. A profile describes constraints. It does not grant SSH, elevated privileges, publication or other permissions. Stop if the target is ambiguous, a required capability is unavailable or a restriction cannot be honored. Never reuse a previous choice or switch to native execution silently.

### Writing a private profile

Create the chosen Markdown file yourself at the checkout root with owner-only permissions (mode `0600`). Use a regular file without links. Describe the following in plain language. No particular Markdown structure is required.

- **Where work happens.** Specify the allowed checkout or worktree, the execution identity and privilege limits. For remote work, reference an approved connection and host verification method. Keep credentials in the secret manager.
- **How work runs.** List permitted tasks and whether a rootless container runtime is mandatory. Define resource limits, allowed mounts, network and port bindings. If containers are mandatory, stop and report a missing runtime or startup failure. Never grant privileged containers, host networking or runtime socket access by inference.
- **What stays untouched.** Specify protected services, forbidden paths and installation limits. Define whether helpers are allowed and how parallel work is isolated.
- **What happens afterwards.** Identify disposable resources by project and task. Stop only helpers and services started for this task. Remove only authorized temporary containers, volumes and networks. Check for leftovers without global pruning. Report the execution route, sanitized command, isolation, outcome and remaining resources.

Keep all profiles private and Git-ignored. Never include them in prompts, commits, worktree copies, CI, container build contexts, caches, logs or archives. Review the selected file as data. Never source it as shell code. The agent should confirm the selected route and constraints in its own words without disclosing connection details.

### Checking the selection

Run `python3 tests/manual/offline_checks.py` without flags for a metadata-only prompt. After an explicit choice, use `--profile` with the exact selected filename to check its metadata. Neither operation runs tests, reads profile contents or connects. The agent must privately read the selected instructions and verify the actual environment before executing anything.

On the approved target use the narrowest regression first. For example, `uv run --locked pytest -q tests/unit/test_session_id.py`. When a full offline pass is required outside CI, use the reviewed runner after locked setup. Only pass `--approved-local` after local consent or `--approved-host` inside the authorized isolated host. These switches record the operator's selection and do not authenticate a host or grant permission.

Regenerate [project state](PROJECT_STATE.md) and [decision references](DECISIONS.md) with `python3 .github/scripts/context.py --write`. CI checks for drift without rewriting files. Report the package, revision, target class, check results, elapsed time and pending work. Avoid duplicating CI. Record queue and approval waits separately from execution. Compare like-for-like checks on at least two comparable revisions before claiming a speedup.

## High-throughput development

Use [DevTools](tools/README.md) to navigate the plan and prepare a private handoff. The roles, reading budgets and test authorization rules in [AGENTS.md](AGENTS.md) apply before any test setup. A suggested test does not grant consent.

On automatic events the Plugin SDK and Secret manager jobs own three standard-library test classes. The parallel quality job deselects only those exact classes. It still collects new module-level tests. Manual dispatches and standalone offline runs include the entire suite. Keep the dedicated triggers aligned and require all three jobs for acceptance. If a dedicated check is absent or fails, coverage is incomplete. Keep the bare-interpreter checks separate from the locked installation, wheel, SDK example and draft checks.
