# BloodClaw product requirements and sources

Binding part of [AGENTS.md](AGENTS.md). Consult the relevant sections before changing behavior.

## Project

BloodClaw is an always-on Python agent with automatic memory management and skills that it learns and maintains. Idle Dreaming performs small interruptible tasks. Night Dreaming handles larger consolidation jobs. The requirements below describe the target system. See the [README](README.md) for what runs today.

Design influences as of 2026-12-27 include the following.

- **OpenClaw** provides the concepts behind the trusted gateway, continuous operation, memory provenance, Light/REM/Deep phases, Skill Workshop, thinking directives and Ultra orchestration. Use the archived Dreaming specification at `v2026.12.15` even though later builds removed Dreaming from Memory Core.
- **Hermes Agent** informs the learning loop, bounded curated memory, full-text session search, progressive disclosure of skills, `skill_manage`, `/learn`, background review, write approvals and Curator.
- **0x1337Claw** (Rust, commit `a17e8c804`) informs security, autonomy, approval routing, tool execution and receipts, background jobs, cost controls, observability, evidence, learning, evaluation and validation at the user boundary. Adapt concepts to Python. Never import upstream implementation details, copy code or introduce runtime dependencies on these projects.

## Product requirements

### Operation and interfaces

- Use Python 3.12+, `uv`, a lockfile, a type checker (`pyright` or `mypy`), tests and SQLite with FTS5. Support native and Kiri deployments with separate gateway and tool workers in both. See ARCHITECTURE.md §14.
- Keep message handling, jobs, Idle and Night Dreaming and Curator restart-safe. User requests immediately preempt background work. Verify owner, scope and readiness before the first dispatch. Pause and revocation survive restarts. Keep incognito content ephemeral through compaction. Never automatically repeat uncertain side effects. Recheck deletions and revocations after restore. Follow §14 of both specifications.
- Give each agent and owner a private workspace per ARCHITECTURE.md §14. Support manual skill creation and editing. The required Textual TUI and optional web UI (disabled by default) share one gateway. Telegram follows the short menu and dialogs in DESIGN.md §3. Apply the [command catalog](COMMANDS.md) and DESIGN.md §12 through one dispatcher for every surface and alias. Preserve provenance, approvals, isolation and budgets.
- Support Telegram, Signal, WhatsApp, Slack, Discord, XMPP, Matrix, Threema and email. Enable accounts individually. Authorize senders, groups and threads separately. Accept approvals only through authenticated interactive routes per DESIGN.md §3. Default to read-only IMAP. Enable SMTP separately. Email content cannot issue commands or approvals.

### Trust and execution

- The trusted gateway owns configuration, secrets, sessions and policy. Separate it from untrusted execution. Enforce policy in code. Treat inbound messages, web and tool results and third-party skills as untrusted data.
- Enforce each layer structurally and fail closed on errors or ambiguity. Apply channel access and pairing, autonomy, workspace and path policy, shell policy, OS sandboxing and tool receipts. Additional controls include OTP, prompt injection detection, leak detection and device pairing.
- Support `readonly`, `supervised` (default) and `full`, with `auto_approve`, `always_ask` and `excluded_tools`. Even `full` and session-wide grants must respect `always_ask`. Never weaken path and command denials or sandboxing. Route approvals through the originating channel or an explicit approver route. Deny on timeout, missing or unreachable approvers and non-interactive surfaces. Cron, heartbeat, headless SOPs, delegated tasks, subagents and Dreaming cannot approve their own actions.
- Resolve symlinks before evaluating `allowed_roots` and `forbidden_paths`. Protect system and credential paths by default. The most specific rule wins with denial on ties. Enforce `allowed_commands`, `forbidden_commands` and a validator. Block inline interpreters such as `python -c`, `node -e` and `python -m pip install`. Require reviewable script files.
- Pass only explicitly allowed environment variables. Never inherit secrets. Run tools under a separate OS identity or container, for example via a systemd service. Landlock, Firejail, Bubblewrap and Seatbelt can provide extra isolation. Deny execution if configured isolation fails. Disable networking by default. Require domain allowlists and block private, link-local and metadata destinations unless explicitly authorized.
- Optional OTP checks use short-lived, rate-limited, single-use codes and fail closed. Scan model output for known injection patterns before tool calls. Redact credentials before sending channel replies using deterministic patterns and optional high-entropy checks. Only successful calls may carry a receipt signed with HMAC-SHA256 and an ephemeral in-memory key. Receipts confer no approval, audit history or durable proof.
- Remove excluded tools before prompting and execution. Each call goes through preparation, approval, execution, optional receipt, logging and bounded history. Parallelize only calls without approval requirements or conflicting file mutations. Preserve model call order in results. Cancellation stops dispatch and returns cancellation results only for unfinished calls.

### Integrations

- Require a gateway secret manager with purpose-bound references. Keep Bitwarden CLI support optional and disabled by default. Persist verified SSH device profiles and optionally connections. A connection grants no execution rights. Require explicitly bound targets and isolated remote workers. Never automatically replay after disconnect. Revocation affects open connections and pending actions. See ARCHITECTURE.md §§3.9–3.10.
- Keep `web_search` and `web_fetch` separate and disabled by default. Support Tavily, Parallel, Brave, Context.dev and DeepSeek with a primary profile and optional fallback. Chat overrides are session-scoped. Default clears both. Web data remains untrusted.
- Manage MCP server profiles, bundles, agent assignments and GitHub connections through the same gateway in both UIs. Require opt-in, inspection and specific grants. Recheck tool schema changes. Apply identical repository and action policies to native GitHub and MCP access. Never write directly to the default branch or bypass protections. Obtain credentials only through the secret manager.

### Memory and history

- Automate capture, compaction, retrieval and maintenance across Instructions, Curated Core (`USER.md`, `MEMORY.md`), Episodic (`memory/YYYY-MM-DD.md`, transcripts) and Prospective (intents, cron). Load a bounded frozen core snapshot. Keep the entire episodic archive searchable.
- Attribute each entry to `owner`, `agent`, `untrusted` or `system`. Content cannot change provenance. Never automatically promote untrusted or system data. Flush memory before compaction. Support write approvals. `forget` removes indexed sources, derived evidence and pending learning jobs and prevents reingestion of forgotten sessions.
- Only explicit memory writes create durable entries. Bound tool results, files, media, logs, costs and history. Show truncation. Populate the optional relationship graph only through explicit writes. Never mine conversations into it automatically.
- Keep entire user turns and tool call/result pairs together under token and turn limits. Show a breadcrumb and emit `HistoryTrimmed` for trimming or summarization. Meter, bound and support cancellation of summaries. On failure, visibly trim whole turns.

### Learning and Dreaming

- Follow AgentSkills with YAML front matter and progressive loading from index to `SKILL.md` to references. Learn during turns, Idle Dreaming reviews and `/learn`. Support `auto`, `propose`, `off`, versions, drafts, undo, rollback and usage tracking. Run reviewable skill scripts under the agent's risk profile and sandbox.
- Move skills from candidate or draft through active and outdated to retired or archived. Never automatically hard-delete. Pinning prevents automatic retirement. Locking blocks agent writes. Autonomously curate only agent-created or explicitly adopted skills. Schedule consolidation, Skill Diet and cleanup during Night Dreaming.
- **Idle Dreaming** requires genuine idle time. Incrementally review the current or most recent session and perform exactly one token-bounded task per run. Choose a session review for memory or skill candidates and small corrections, minor memory maintenance or minor skill maintenance. No sweeps, Deep promotion or consolidation. Default to Utility. Skip model calls without work or budget. Immediately interrupt on user input, queued work or approvals. Preserve cursor, budget and cooldown checkpoints. Discard uncommitted changes and late results.
- **Night Dreaming** defaults to 03:00 local time. Run Light → REM → Deep, due Curator work, session backfill and `DREAMS.md`. Only Deep may promote into `MEMORY.md`. Require weighted thresholds and exclude `untrusted` and `system`. Save a preimage before each change and enforce the loss limit for older entries and bootstrap budget. Never promote from the diary. Checkpoint each chunk and immediately yield to user work. Use an IANA zone and persisted local night ID. Skip nonexistent spring times, share one night and budget across repeated autumn hours and never catch up outside the window.
- Completed authorized tasks generate redacted, deduplicated evidence with `schema_version`, scope, execution/session ID, outcome (`verified_success`, `unverified`, `failure`, `correction`), tool/skill/memory references, summary and hash. Exclude learner-generated evidence. Require real tool evidence for verification. Advance evidence, cursor and job atomically.
- Persist learning jobs with states `pending`, `running`, `deferred`, `succeeded`, `failed`, `cancelled`, plus lease, cursor and error code. Reserve budget atomically before calls and reconcile afterwards. Charge cancelled or uncertain calls conservatively. Use typed mutation adapters, allowlisted operations, strict schemas and revision checks. Recheck authorization and cancellation at commit. Treat `NOOP` as success and forbid recursive learning.

### Models and resources

- Share one model catalog across CLI, TUI, web and channels. Roles are Primary, Fallback, Utility, Embedding, Decision, Uncensored, STT and TTS. Independently support local workers, self-hosted endpoints and external APIs for Decision, Embedding, STT and TTS. Never silently switch from local to remote. Decision may advise only. Keep incompatible embedding spaces separate. Apply ARCHITECTURE.md §5.
- Configure provider capabilities, model, ordered fallbacks, limits, retries and cooldowns. Classify failures. Never retry cancelled calls or replay after visible output or tool execution. Record and display requested and serving providers and models separately.
- Default Uncensored to off. Enable only via `/uc` or `/uncensored`. Make active status visible and traceable. Thinking levels are Off, Low, Moderate, High, Max and Ultra. Resolve inline directive → session override → agent default → model default → global default → provider fallback. Reject unsupported explicit levels and clamp inherited levels to the nearest supported one. Ultra combines the highest supported effort with planning, execution, verification and optional subagent coordination. It grants no additional tools or permissions.
- Append every token-bearing call to usage history with provider, model, role, agent, job, token dimensions, `cost_usd`, `pricing_available` and `unpriced_tokens`. Configured prices take precedence over optional live data. Never reprice historical usage. Check UTC daily and monthly limits before calls using `block` (default) or `warn`. Warn at 80%. Require explicit overrides. Display unpriced usage and explain that limits cannot guarantee its cost. Background jobs, cron and subagents share the owner's budget.
- Use rotating JSONL logs with retention, timestamp, severity, category, action, outcome, `trace_id`, `span_id`, service version, attribution, attributes and `schema_version`. Redact and truncate tool and payload data by default. LLM payload logging defaults to `off`. OTLP export is optional. Logs serve diagnostics only and provide no transactional audit guarantees.
- Give cron, SOP runs, delegation and subagents one canonical lifecycle owner and persistent SQLite store each. Track owner, lease, cancellation and terminal compare-and-set transitions. Mark work lost only after confirming owner loss. Preserve uncertain ownership. Fail closed for unattended cron and SOP jobs. Forbid self-rescheduling unless explicitly allowed. Default delegation to denied. Subagents inherit identity, policy, memory allowlist and budgets and may only narrow them.

### Extensibility and configuration

- Check `plugins.development.mode` before any agent-driven plugin work. Allow budgeted drafts in `auto`. In `approval` (default), submit only a short proposal until a revision-bound decision authorizes development. In `off`, neither propose nor develop plugins. Ordinary skills follow independent rules. Keep open and deferred ideas in a private proposal book. Remind only after the cooldown and fresh evidence of need. Final rejection removes the entry and blocks the same ID.
- Only the owner may reset the entire book after separate single-use confirmation. Invalidate previous decisions and outstanding approvals. Never let agents, skills or Dreaming reset it automatically.
- Follow the [authoring skill](skills/plugin-author/SKILL.md) for authorized drafts. One folder per plugin includes tests and a versioned companion skill. Discovery and static checks must never execute code. Agents and learning jobs may only write drafts. Activation and rollback require independent approval and must switch code and skill together.
- Keep channels, providers, memory, skills, voice, MCP, plugins and thinking orchestration modular. Default MCP and plugin access to denied. Require explicit bundles, give denial priority and narrow on unknown names. Run third-party code only in isolated workers with minimal capabilities, time and memory limits and no inherited credentials. Never delegate authority-bearing MCP servers implicitly. Run deterministic JSON traces through the real loop with `bloodclaw eval run` as a CI gate.
- Maintain one canonical typed configuration. Use atomic owner-only writes. Apply environment overrides at load time only. Never persist them. Block startup on security errors. Label schema fields with no runtime effect.

## Documents

- [Architecture](ARCHITECTURE.md) covers trust boundaries, components, data flows, lifecycles, models, learning, costs and evaluation.
- [Design](DESIGN.md) covers product behavior, interfaces, commands, configuration and acceptance criteria.
- [Commands](COMMANDS.md) covers command names, aliases, surfaces and compatibility.
- [Operational comparison](ARCHITECTURE.md#operational-comparison) explains the sources and design choices for isolation and recovery.

## Sources

**Hermes Agent:**
- https://hermesagent.com/docs/user-guide/features/memory
- https://hermesagent.com/docs/user-guide/features/skills
- https://hermesagent.com/docs/user-guide/features/curator
- https://hermesagent.com/docs/user-guide/sessions

**OpenClaw:**
- https://docs.openclaw.ai/concepts/memory-architecture
- https://docs.openclaw.ai/concepts/memory
- https://docs.openclaw.ai/tools/thinking
- https://docs.openclaw.ai/tools/skills
- https://docs.openclaw.ai/tools/skill-workshop
- https://docs.openclaw.ai/tools/self-learning
- https://docs.openclaw.ai/start/why-openclaw
- https://docs.openclaw.ai/start/why-openclaw/the-trust-boundary
- Dreaming (archive, v2026.12.15): https://github.com/openclaw/openclaw/blob/v2026.12.15/docs/concepts/dreaming.md

**0x1337Claw (concept source, commit `a17e8c804`):**
- Repository: https://github.com/pierelucas/0x1337Claw
- `AGENTS.md` (workflow, security, validation and single source of truth rules)
- `docs/book/src/security/{model,autonomy,sandboxing,tool-receipts}.md`
- `docs/book/src/architecture/{background-work-lifecycle,tool-execution-lifecycle,memory-payload-lifecycle,provider-routing-lifecycle,config-lifecycle}.md`
- `docs/book/src/ops/{cost-tracking,observability,eval-harness}.md`
- `docs/book/src/contributing/{testing,user-boundary-proof,privacy,agent-guidelines}.md`
- `docs/book/src/agents/{delegation,history-management,filesystem,scheduled-jobs}.md`
- `docs/book/src/sop/{how-it-works,syntax,decision-models}.md`
- `docs/book/src/tools/{mcp,relationship-memory,python-skills}.md`
- `BUILD_PLAN_SKILL_LEARNING_DREAMING.md`, `BUILD_PLAN_DREAMING_COMPLETION.md`
