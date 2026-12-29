# BloodClaw DevTools

Use Python 3.12+ from the repository root. No installation, model, vector database or provider key is needed. Only `ci` contacts GitHub through an already authenticated GitHub CLI. Other Git queries are local. Commands never start tests, edit a goal, dispatch jobs or grant permission.

| Command | Result |
| --- | --- |
| `python3 tools/dev.py status` | Actual local revision, changed file count and checklist progress |
| `python3 tools/dev.py next` | First pending checklist entry with open prerequisites considered first |
| `python3 tools/dev.py context AP-2.6B` | Ranked source excerpts, affected paths, security and acceptance references |
| `python3 tools/context.py package AP-2.6B` | Equivalent context shortcut |
| `python3 tools/dev.py dependencies AP-2.6B` | Earlier phase gates and referenced prerequisites |
| `python3 tools/dev.py evidence AP-2.6B` | Missing revision, command, result and boundary markers |
| `python3 tools/dev.py affected-tests` | Suggested existing offline test files for staged, unstaged and untracked paths |
| `python3 tools/dev.py ci` | Up to 50 workflow runs on the exact committed HEAD, excluding local changes |
| `python3 tools/dev.py handoff` | Replace only the generated private root snapshot `SESSION_HANDOFF.md` |
| `python3 .github/scripts/context.py --write` | Refresh all three public indexes after editing the plans |

The phase plans own the facts. DevTools reads them directly. The generated [state](../PROJECT_STATE.md), [decision references](../DECISIONS.md) and [machine index](../CONTEXT_MAP.json) are derived views. CI compares them with the current source. Avoid loading the JSON into an agent prompt. Each JSON row identifies its plan, inclusive lines, prerequisite references, explicit Python paths or documentation-only targets, open evidence fields and checklist marker. The two sections of the joint phase 2 delivery share its checklist entry. Counted headings are not effort estimates.

Treat the ordering as guidance. The parser reads section 12, explicit package headings, prerequisite lines and same-phase ranges. Phase 2 follows the owner's checklist sequence. Forward references are possible. Dependencies expressed solely in prose, shorthand paths and implicit imports can require manual inspection. Check the original requirements and phase gates before work. Never use a missing mapping to skip CI. The evidence command checks markers, not underlying artifacts or successful execution.

The context view quotes original planning text at runtime, capped at 100 lines and 12,000 characters with explicit clipping. Review the referenced sections and full security requirements for decisions. Routine output omits raw Git diffs, full logs and private notes. For a failed CI job, inspect only its failing step. Reuse unchanged evidence only at its verified revision.

The private goal contains intent and limits. The handoff is a disposable local snapshot, mode 0600. Neither authorizes work. Keep both out of staging. Follow [test routing](../CONTRIBUTING.md#test-location) and [agent rules](../AGENTS.md). Before setup, builds, tests or development servers outside CI, explain and apply the [private profile selection rules](../CONTRIBUTING.md#test-location).
