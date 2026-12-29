# ARCHITECTURE.md — BloodClaw

> **Target specification.** See the [README](README.md) for the current prototype and runnable examples. Features described here may still be planned.

## 1. Overview

BloodClaw is an always-on agent written in **Python 3.12+**. Use `asyncio` with explicit timeouts and cooperative cancellation, type checking with `pyright` or `mypy`, a `uv` lockfile and automated tests. The trusted gateway controls isolated tool execution. Separate components handle model access, memory, skills and background learning. **Idle Dreaming** performs small, interruptible tasks within a token budget. **Night Dreaming** runs larger consolidation jobs with checkpoints.

**Design influences (2026-12-27).** OpenClaw informs gateway trust, memory provenance, Dreaming and harness modes. Hermes Agent informs bounded memory, full-text session search, progressive skill disclosure, background review and curation. The concepts for layered security, autonomy, approval routing, tool receipts, background jobs, cost controls, observability, learning, evaluation and user-boundary validation draw on 0x1337Claw (commit `a17e8c804`). Reimplement these ideas independently in Python without upstream dependencies.

### Architectural objectives

- Continuous operation with persistent states, queues, leases and tasks.
- Automatic memory management with traceable origin and limited core.
- Secure, traceable, versioned and retractable skill evolution.
- Enforce policies in code; prompt content is not a security boundary; each security and policy layer is fail-closed in the event of error or ambiguity.
- Interchangeable models, providers, channels, memory and skill building blocks. Provider routing, limits and fallbacks are explicitly configured and attributed.
- Channels and interfaces use the same gateway and the same agent core.
- Optional Web UI without impact on standard operation.
- Run background work in small, token-efficient chunks with checkpoints. Yield immediately to user requests without blocking responses or holding locks.
- Each model call is cost-attributed and budgeted; each external impact leaves structured, redacted diagnostic events.
- A typed canonical configuration is the only source of truth; derived states are not duplicated.

## 2. System structure

| Boundary | Responsibilities |
| --- | --- |
| Channel adapters, TUI and optional web UI | Forward authenticated requests to the trusted gateway. The web UI starts disabled. |
| Gateway | Own sessions, queues, policy, secrets, configuration, preemption, cost and token accounting, JSONL diagnostics and optional OTLP. |
| Agent core | Coordinate model routing, thinking effort, speech, embeddings, searchable memory, session history and versioned skills. |
| Learning and background work | Persist evidence and jobs in SQLite. Schedule cron, SOPs, delegation, goals, interruptible Idle Dreaming, Curator, Night Dreaming and `DREAMS.md`. |
| Execution | Check autonomy, paths, shell, network and approvals before dispatch. Run tools, MCP and plugin code in isolated workers. |

**Core principle.** Only the trusted gateway may resolve identity, routing, policy, secrets and canonical state. Every delegated or unattended path (cron, SOP, subagent, Dreaming) inherits the owner's identity, policy and budget. Each path may only narrow those limits.

## 3. Security, autonomy and tool architecture

### 3.1 Trust Boundary and Policy as Code

- **Trusted control plane:** The gateway has channel connections, configuration, secrets, sessions, policy, versioned state, memory artifacts and index. It binds to loopback by default and requires authentication as soon as it is non-loopback reachable. Each RPC/gateway connection binds an identity (principal) and is checked against explicit grants; privileged methods (configuration, secrets, updates, deletion) have their own roles and by default no rights for normal agents or channels.
- **Persistent identity and owner scopes:** `gateway/identity.py` and the storage identity substrate keep one authoritative principal row per identity. Owner scopes use canonical `v1:` prefixed compact JSON `[owner,agent]`; blank or padded values, Unicode control/format/private-use/unassigned characters, overlong values, non-canonical encodings, invalid principal rows, unknown or revoked principals, and ambiguous local registries fail closed (`invalid_owner_scope`, `invalid_principal`, `unknown_principal`, `principal_revoked`, `ambiguous_principal`, `uninitialized`). Storage treats a passed `PrincipalRef` as an ID pointer and re-reads subject, role, channel, and scope from SQLite, so forged fields gain no authority. `policy.engine.Principal` is only a subject/role/channel projection and never reconstructs gateway identity.
- **Untrusted execution:** Runtime tool runs tools in an isolated environment (Sandbox, Worker or separate OS user) with minimal rights, mounts and network access. Execution does not receive permanent gateway or provider credentials. Since Python does not offer native isolation, the tool runtime process runs under a separate OS user or container (e.g. A dedicated systemd service, bubblewrap/container) and is addressed via a narrow, typed interface.
- **Policy is enforced in the code:** Tool availability, autonomy level, exec approvals, path/shell rules, role rights and network rules are structural checks. Validation errors lead to secure rejection; a prompt, thinking mode or session grant cannot bypass them.
- **Untrusted Input:** Messages from channels, web/tool results, and third-party skills are untrusted. Content is stored with its origin; text pretending to be a user instruction does not change the origin.
- **Secrets.** Use references or handles. Never write secrets to prompts, skills, memory, logs or workspace files. Pass only explicitly allowed non-secret variables to workers.
- **Audit and diagnostics.** Record policy decisions, tool calls, model changes, approvals, skill changes and memory changes as structured events (§11). Telemetry provides diagnostics without transactional audit guarantees.

> OpenClaw separates the gateway from execution conceptually and leaves sandboxing off by default. BloodClaw requires a separate OS environment for tool execution. Reject calls whenever the configured isolation is unavailable.

### 3.2 Security layers and protective gates

Each security layer enforces an independent check in code. Reject errors and ambiguous cases. Approval at one layer cannot override another.

| Level | Layer | Enforcement |
|---|---|---|
| 1 | **Channel access and pairing** | Check pairing, allowlists and roles in the adapter before forwarding events. Deny unknown senders and groups without an explicit allowlist. Optional device pairing limits use of stolen credentials on a new device. |
| 2 | **Autonomy level and tool overrides** | Agent risk/autonomy profile (`readonly`, `supervised`, `full`) plus `auto_approve`, `always_ask`, `excluded_tools` (clause 3.3–3.4). |
| 3 | **Workspace and Path Rules** | `workspace_only`, `allowed_roots`, `forbidden_paths` with standard protection for system and credential paths; most specific prefix wins, if tie wins Deny; symlink resolution before test (section 3.5). |
| 4 | **Shell command policy** | `allowed_commands` (strict if not empty), `forbidden_commands` and Command Validator for dangerous argument/pipeline patterns; blocked inline interpreter execution (section 3.5). |
| 5 | **OS sandbox** | Separate OS environment as mandatory; optional backends as defense-in-depth; network disabled by default (section 3.6). |
| 6 | **Tool-Receipts** | HMAC-SHA256 proof of call and result of successful tool calls with volatile in-memory key (section 3.7). |

Optional controls include **OTP checks** for selected actions, **prompt injection detection** before tool calls, **leak detection** for outbound replies, **device pairing** and **per-channel tool exclusions**. Fail closed when an enabled check cannot run.

### 3.3 Autonomy levels and per-tool overrides

Each agent references a named risk profile.

| Stage | Behaviour |
|---|---|
| **`readonly`** | Agent only observes: reading tools without side effects (read/list file, memory/web search, `http GET`, time), writing, shell and mutating actions are rejected. |
| **`supervised`** (default) | Low-risk tools run automatically; medium-risk tools (e.g., `file_write` in the workspace, shell with allowed commands, `http POST` on allowed domains) require operator approval; high-risk tools are blocked (unknown/forbidden shell commands, writing outside the workspace, destructive patterns). |
| **`full`** | Tools may run without prompting unless `always_ask` applies. Enforce `always_ask`, `forbidden_paths`, `forbidden_commands` and the sandbox even under `full`. |

**Per-Tool-Overrides** (flat lists on the risk profile):
- `auto_approve`: Tools that are allowed to run without prompting (also unsupervised).
- `always_ask` requires explicit approval. Enforce `always_ask` even under `full`, `auto_approve` or a session-wide “Always” grant. `"*"` covers every tool.
- `excluded_tools` removes tools before prompting and execution. Channel-specific `excluded_tools` apply even under `full` and propagate to delegations and subagents. Reject work that cannot carry the exclusion forward, including later skill or SOP execution, unless explicitly allowed by the operator.
- `allowed_tools`/`deny_all_tools` in the profile can additionally narrow the tool surfaces; an empty allowlist does not automatically mean “everything is allowed” if another layer is restricted.

**Unattended runs.** Cron agent jobs, heartbeats, headless SOP steps, Dreaming and delegated work have no interactive operator. Deny calls requiring a decision before execution. This includes every `always_ask` entry and, under `supervised`, any tool outside `auto_approve`. Treat embedded shell commands and scheduling requests as unconfirmed even when the enclosing tool is approved.

### 3.4 Approval routing and fail-closed behavior

- **Default route.** Ask on the originating interactive surface per DESIGN.md §3 and §6.2. Email requires a separately configured interactive approval route.
- **Explicit Approver route:** If `approval_route` is set, ask only the configured receiver on the intended channel. Missing, unreachable or non-interactive route and timeout (default 120 s) mean rejection. No automatic change to the original channel.
- **Previews.** Limit each argument preview with `approval_preview_chars` (default 80, range 1–500). CLI and approval audit summaries remain at 80 characters. Deny requests too large for the channel to deliver.
- **Timeouts and errors:** Timeouts are considered a rejection; non-interactive surfaces without accessible Approver are rejected. An independent Delegate receives a fresh Approval Manager and does not inherit session grants or the original channel.
- **Visibility.** Record requests, grants, denials, timeouts and blocks as structured events. Blocked, denied or timed-out calls produce no receipts.

### 3.5 Path, Shell, Environment and Network Rules

- **Workspace and Paths:** `workspace_only` restricts file, shell and MCP path access to the Workspace plus configured `allowed_roots`. Absolute Workspace, Allowlist and `forbidden_paths` entries are component prefixes: the most specific prefix wins on multiple hits, and a forbidden entry wins at the same depth. `forbidden_paths` is independent of `workspace_only` and contains standard protection for system roots and credential paths (e.g. `~/.ssh`, `~/.gnupg`, `~/.aws`, `~/.config`, shell histories, cloud/packet credentials). Before each check, file system aliases/symlinks are resolved so that a symlink cannot bypass a deny. Relative path arguments of MCP servers are resolved against their configured `working_dir`.
- **Shell policy:** `allowed_commands` is strict if not empty (unlisted commands are blocked); `forbidden_commands` prohibits explicit commands/patterns; a validator checks dangerous flags, pipelines and argument forms before executing. Inline interpreter design (`python -c`, `node -e`, `python -m pip install`, etc.) E.) is blocked; executable scripts must be available as a reviewable file in the workspace and run under the same risk profile and sandbox.
- **Environment:** The shell/tool process starts with minimal environment. Individual variables are explicitly approved via Env Passthrough; secret patterns (`API_KEY`, `_TOKEN`, `_SECRET`, `_PASSWORD`, etc.) are **never** automatically passed through.
- **Network:** Off by default. Network-enabled tools use domain allowlists; private, link-local, loopback and cloud metadata targets are blocked unless the operator expressly allows them.

### 3.6 OS sandbox

By default, the tool execution runs in a separate OS environment (own systemd service/user or container, such as Bubblewrap). Additional backends are defense-in-depth and are configured per risk profile:

| Platform | Backends (selection/priority at `auto`) |
|---|---|
| Linux | Landlock - Firejail - Bubblewrap |
| macOS | Seatbelt (`sandbox-exec`) |
| Kiri | Separate containers for gateway and worker, no sharing of the runtime socket |

- `sandbox_backend = "auto"` selects an available backend. If configured isolation is unavailable or fails to start, reject the call. Never run without isolation.
- The sandbox restricts file system access to the workspace/allowed mounts, removes access to parent secrets and enforces network rules; it does not replace any of the policy layers, but rather limits what an already allowed process can achieve.
- External CLI providers/agents outside the native tool path (e.g., a provider calling a foreign CLI) are outside the BloodClaw tool approval chain and must themselves be strictly sandboxed and configured with empty tool set/ask mode; BloodClaw sets strict flags for such providers by default and rejects permission bypasses unless explicitly configured.

### 3.7 Additional gates and tool receipts

- **OTP-Gating:** Selected actions (e.g. `shell`, `browser`, `file_write`) can require a short-lived one-time code. Codes are time-limited, rate-limited, non-reusable; errors, expiration or missing channel reject.
- **Prompt Injection Guard:** Scans model outputs before tool calls for known injection patterns (e.g. embedded instructions, role changes, exfiltration prompts) and blocks/escalates suspicious calls. It does not replace an origin boundary but is an additional detection layer.
- **Leak-Detector:** Checks outgoing channel responses for access data before delivery; deterministic patterns always run when enabled, an optional high-entropy heuristics supplements them (`sensitivity` 0.0–1.0). Hits are redacted before delivery; the event is logged without secret content.
- **Tool Receipts:** For each **successfully** executed tool call, an HMAC-SHA256 can be generated over call and result and attached to the tool result in the conversation. The key is volatile and in process memory only; receipts are neither approval nor an audit log nor durable proof and are not generated for rejected/blocked/failed calls nor for pure approval operations. They complicate fabricated tool claims, but do not replace verification.

### 3.8 Tool Execution Lifecycle

1. **Tool Definition and Assembly:** Only the tools approved for the run are compiled; `excluded_tools`, per-channel exclusions and risk rules remove tools before the prompt.
2. **Provider request:** The model only sees these tool definitions.
3. **Call parsing and preparation:** arguments are validated; hooks/defaults (e.g. delivery targets), duplicate guards and policy checks (autonomy, path, shell, network, OTP/injection) are run before execution.
4. **Approval:** If the call requests a approval, the gate is passed through (section 3.4); rejection/timeout ends the call without execution.
5. **Dispatch:** Execution in the OS sandbox via the typed runtime interface. Parallel execution is allowed only if no approval is required and no competing file mutations are possible; results remain in the order of the model calls. A cancellation request stops the dispatch loop; only unfinished calls receive a cancellation result.
6. **Result recording:** Observer/Logs (redacted, abbreviated), Receipt optional only if successful, Result block size limitation and History attachment as a complete turn component (section 7.8). Blocked/rejected calls are returned to the model as tool errors so that it can respond and do not appear as a receipt.

### 3.9 SSH devices and connection management

**Scope.** [OpenClaw 2026.12.21 device selection](https://docs.openclaw.ai/releases/2026.12.21) inspired this design. Track device registration, transport connections and execution requests separately. BloodClaw supports optional persistent outbound transport. It opens neither an inbound SSH service nor a gateway tunnel.

| Fact | Canonical owner |
|---|---|
| Equipment profile | Typed gateway configuration under `devices.ssh`. Stable device identifier, unique alias per owner, destination host, port, dedicated remote account, confirmed host key, `SecretRef`, agent assignment, allowed destination networks, root and policy references, mode and revision. |
| Active transport | Gateway connection manager in memory. One active connection per owner, device, profile revision and credential version. No shared shells or sessions. |
| Recovery | SQLite stores the reason for blocking, attempt count and next retry time. Recheck connectivity after restart. Existing task and tool lifecycles own individual jobs. |

**Enrollment.** Register targets only in the local operator UI. Before each connection, validate the approved host and port, check all resolved addresses against network policy and connect to the validated address. Private networks including tailnets require a narrow explicit exception. On first contact retrieve the host key without logging in. Compare the fingerprint through an independent channel, confirm locally and pin the key. Only then test key authentication and worker isolation. On mismatch block authentication. Key replacement requires verification and a new revision.

**Connections.** Start with no devices. Open `on_demand` connections when needed and close them after 5 idle minutes. Start `persistent` connections after gateway startup and a successful secret check. Send keepalives every 30 seconds. Treat three missed replies as disconnects. Limit connection setup to 15 seconds. Retry transient network failures only, using exponential backoff from 2 to 300 seconds with bounded jitter. Reset the counter after a stable connection. Suspend retries on authentication errors, changed host keys, missing isolation, locked secrets or revocation until resolved. Manual disconnect persists `disabled`, cancels timers and discards late results. Shutdown closes transports while retaining configured modes.

**Execution.** Only the trusted SSH adapter authenticates. Ignore local SSH configuration. Disable agent, X11 and port forwarding and interactive terminals. Require a fixed remote entry point that accepts typed jobs for an isolated worker. Before dispatch enforce the intersection of local and remote policy, minimal environment, remote path checks, command validation, sandboxing, deadlines and output limits. Never synchronize files automatically. Without a valid target binding, never fall back to another device or the gateway. A pinned host key cannot establish remote OS integrity.

Bind approval to the device, profile revision, credential version, operation, arguments and working directory. Recheck immediately before dispatch. Forward cancellation to the worker and enforce its own deadline even after network loss. Mark unconfirmed outcomes unresolved, issue no success receipt and query status only by the original job ID. Never replay automatically, even after restart. Treat remote output as untrusted. Never implicitly delegate access to cron, Dreaming or subagents.

### 3.10 Secret Manager

[OpenClaw SecretRefs](https://docs.openclaw.ai/gateway/secrets) serves as a concept source. BloodClaw only accepts references for access data. The integrated manager belongs to the gateway. It manages bonds, checks usage and coordinates rotation. The respective secure memory has the value.

- **Storage:** Natively use an unlockable operating system keychain. For Headless and Kiri, support an external secret service or read-only attached credential files that are only accessible to the gateway outside the workspace. Checking mount and rights, rejecting symlinks. No plaintext replacement storage in the event of failure. Getting start identity via service identity or protected deployment, never from the unlocked vault itself.
- **References:** `secrets` defines approved backends and bindings with handle, type, owner, consumer, purpose, destination and active version. Examples include SSH signature for exactly one device, channel tokens for a bot, and API keys for a provider profile. The consumer only points to the handle, no freely selectable file paths or backend queries from model arguments. No generic function for plain text output.
- **Use:** Check identity, current permission, version, expiration and destination for each access. Only the bound trusted adapter receives the required value or a signature operation for a short time. If possible, use SSH keys in the keychain. No sharing with workers, plugins, models, process arguments or tool environments. Edit outputs and error messages before display, telemetry, persistence and learning pipeline.
- **Start and reload:** Check active mandatory references before start or takeover. Errors block activation. Inactive integrations do not resolve anything. Block use affected by runtime failure and close transport. No return to old access data. Security revocations take precedence over the reload rule in §11.3.
- **Rotation:** Deploy new version in the backend, test binding and access, switch active reference atomically via revision comparison. Invalidate old grants and connections, re-authenticate them and take old versions out of service at the destination. In the event of errors before switching, the previous valid version remains active, except in the event of compromise. Missing confirmation of the external lock will result visible as open. In the case of read-only sources, the provision is external.
- **Withdrawal:** First permanently block locally, prevent new accesses and invalidate open clients, approvals and reconnects. Then check external revocation. A remote SSH key must also be revoked on the destination. Removing a profile does not delete shared backend objects. Recovery from backup requires up-to-date backend checking and must not reactivate revoked bindings.
- **Proof:** In the protected gateway store only record metadata for use, modification and rejection with time, pseudonymous actor, purpose, handle, revision and result. No secret, no key components or raw responses. Normal logs remain diagnostic. Workspace export and agent backups do not contain secret values.

#### 3.10.1 Built-in storage and optional Bitwarden CLI

Each time it accesses, its own manager decides on the currently allowed binding. The native file adapter reads pre-protected files under a dedicated directory outside the workspace, which is only accessible to the service. Files contain the value unencrypted and require protected storage. No automatic switching between backends. Keychain, rotation and management remain part of the target range.

Bitwarden is an optional read adapter for the [password manager CLI](https://bitwarden.com/help/cli/) (`bw`). Without configured binding, neither installation nor vault access is required; a dedicated trusted service context requires an already logged-in, isolated CLI profile and a locally unlocked vault. Use a purpose-limited service identity because a CLI session key can provide access to additional entries visible to the account. Master password and session value are not provided by chat, model or tools.

The gateway adapter receives a verified absolute program path, a private profile directory and a volatile session source, only the dedicated CLI process receives `BW_SESSION` in its minimal environment. No shell call, no session value in arguments, no `bw serve`. After successful `bw sync`, retrieve the entry with `bw get item <UUID>` non-interactively. Only accept the password field of an exactly matching, active login entry without a new master password query. No name search, no access to any fields. Reject lock, sync error, revocation, timeout or false ID. External rotation and lock are done in Bitwarden. The binding must be valid before reuse.

**Implementation status:** [SecretManager and BitwardenCLI](integrations/secret_manager.py) implement the isolated read path for Linux with re-authorization check. The future gateway factory provides the current owner-bound authorization resolver and local session storage. It must serialize accesses per CLI profile, When locked, discard the session and cancel orders. No gateway, TUI or provider wiring yet. The [component tests](tests/component/test_secret_manager.py) only replace the CLI program with a test process.

## 4. Components

### Agent assignment, access and queues

**Responsibilities.** The configuration has agent profiles and bindings. The gateway identity service has confirmed assignments from external senders to principals and revocable device grants. The session store has ongoing dialogs and queues. A profile refers to workspace, Model roles, policies, skills, and cost holders. Common resources require explicit read-only sharing. Profile copies do not include access, sessions, or grants.

**Storage scope enforcement.** `sessions.owner_principal` stores the creating principal ID; authorization resolves its `owner_scope` through the principals table. Session lists, message searches, and statistics filter that scope in SQL before `LIMIT`; search limits outside 1–100 fail with `invalid_limit`. Foreign or valid-but-unowned rows are invisible on reads and denied with `scope_denied` on writes. Owner-row failures on writes use the same `scope_denied` error so revoked, dangling, and foreign rows do not become a status oracle. A true or dangling orphan with no matching `session_id` raises `invalid_session` on direct and FTS reads, and `ensure_session` refuses to create a session for a four-part key that already has orphan messages, preventing orphan adoption. Because an orphan has no owner scope, a matching FTS orphan currently fails the whole search closed for every principal; this availability risk requires explicit cleanup and must not be “fixed” by returning or hiding orphan content. Legacy rows with `owner_principal = NULL` are never claimed automatically; the explicit, locally verified claim flow belongs to AP-2.6 after lock/boot ownership is available. `authorize_scope` verifies the caller-supplied ID, four-part key, and owner against the stored session row before checking its scope.

**Local owner initialization.** Only explicit `gateway init` may create the first `uid:<OS-uid>` owner with agent `local` under the exclusive lock, and the config file is published only after successful initialization. Init resolves the config and data root to absolute paths and pins the load-time root to the published root, so environment overrides or a later working directory cannot split owner creation from the config. Normal `start()` is lookup-only: an empty owner registry reports `uninitialized` without an INSERT. Restart reuses only the exact active owner binding; a non-owner binding, foreign UID, revocation, or multiple local owners blocks readiness. Open/close, schema-version reads, global pause reads, identity-row primitives, and boot/recovery primitives are trusted lifecycle/authentication substrate; boot/recovery methods are callable only by bootstrap while its exclusive flock is held. Data methods and statistics require a principal, and pause mutation requires owner or admin. Bootstrap rejects ambiguous multi-owner registries; global pause must be scope-redesigned before any multi-owner deployment.

**Startup failure handling.** SQLite failures during identity resolution, pause-state reads, and diagnostics return stable storage/identity codes with exception types only, never raw database text. The established open/transition boundary intentionally preserves a wrapped SQLite exception's type for type-only CLI reporting, so direct `Storage.open()` callers must catch `sqlite3.Error` as well as `StorageError`; no raw database text crosses that boundary. Failed startup finishes any registered boot, closes storage, and releases the exclusive flock; CLI gateway commands also stop bootstrap in `finally` paths. The stable lock file and its last redacted metadata remain for diagnosis and are never unlinked; empty or corrupt existing metadata blocks automatic takeover for explicit operator clarification. See §14.1 item 6 for the canonical lock, boot, and recovery contract.

**Session metadata transition (AP-2.3A).** `Storage.open()` performs an atomic transition for AP-2.2-era NULL metadata before any `session_id` join is used. `gateway_state['session_metadata_transition']` is missing or `pending` before that transaction and becomes `complete` only in the same commit; unknown values fail with `transition_conflict`, and any failure rolls back data and marker together and closes the connection. The AP-2.5 waiver-limited development candidate reports missing or pending markers as `transition_pending` and never writes them; limited development acceptance is recorded, while production acceptance remains open. New message sequence values come from `next_message_seq` in the same immediate transaction as the insert. Same-session duplicates return the existing sequence without consuming the counter; same-scope cross-session duplicates report `duplicate_message`; cross-scope duplicates retain `scope_denied`. No error returns sequence or content and none inserts a row. The global `message_id` primary key still provides an existence-versus-success signal, which remains an explicit residual risk rather than being claimed as eliminated. True or dangling orphans report `invalid_session`, valid NULL-owner rows remain invisible, malformed FTS queries report `invalid_query`, and a second open turn reports `turn_active`. Non-terminal `record_turn` messages require an injected `created_at`; terminal messages default to `ended_at`. AP-2.3A adds turn, next-sequence, and maximum-sequence counters to the existing status boundary: `next_message_seq` is the canonical global counter, while message/session/turn counts and `max_message_seq` are filtered to the caller's active owner scope in SQL. Turn primitives have no productive caller until the joint AP-2.3B/AP-2.8 package.

**Input.** After authentication first set owner and account, then select the most specific shared binding within this limit. Order is exact thread, direct contact or Room, account standard. A standard applies only to already authorized senders. Reject in case of tie with different objectives, unknown objective or prohibition. No model decides on identity. Always re-authorize before loading History and Memory. Create a new session if the binding is changed. A handoff requires two-way clearance and a limited, redacted handover without grant acceptance.

**Pairing.** Short-lived, one-time redeemable and rate-limited request tied to account, device, principal and desired rights. Only an already authorized operator interface may confirm. Close existing connections upon revocation, discard open approvals and prevent further delivery. Limit lists, single access, search and mutations to the permitted scope in the memory query. Foreign and non-existent objects give the same result.

**Queues.** Allow one active turn per session. Deduplicate inputs by stable event ID before execution. Use a bounded FIFO per session. Report overflow and never evict an acknowledged message. Limit rate and concurrency per principal and account. Schedule sessions fairly. Prioritize stop, revocation and approval decisions in a separate control queue. Apply steering once at the next safe transition, or as a labeled follow-up if the run has finished. On restart automatically process only work known to be unstarted. Reconcile uncertain effects before retrying.

**AP-2.7 queue component (candidate; independent turn 11 BLOCKING; repair approval required):** `SessionScheduler` is principal-scoped and exposes only `submit`/`next_action`/terminal `complete` dispatch plus read-only depth queries. Typed Storage units of work make message acceptance, deduplication, and enqueue atomic; `record_turn(..., queue_id=...)` commits event messages, turn completion, and queue completion together. Normal lanes hold at most `max_depth` outstanding queued+running items per session and report `queue_full` with full rollback and no eviction. The global oldest control item preempts normal work and is depth-exempt; principal-scope control-lane rate limiting remains a production dispatch gate and is not claimed here. Normal sessions use in-memory round-robin rotation, restart at the oldest session, and exclude both caller-active and already-running sessions. Claims require an active boot and CAS from `queued` to `running`; `invalid_queue` and `queue_state_conflict` fail closed.

**AP-2.7 pause, runner, and diagnosis boundary:** the existing pause transaction discards queued normal items as `discarded/gateway_paused` while leaving control work available; running turns abort through `TurnControlRegistry`, and resume never revives discarded work. `GatewayTurnRunner` consumes ordered `TurnEvent` records without holding a database transaction across model or tool awaits and completes normal work only through the atomic turn/queue unit of work. Scoped `queue_depths` reports queued/running counts per session and lane through online status and the AP-2.5 read-only snapshot. Live bootstrap/CLI dispatch, production Storage/IPC, principal-scope control-rate enforcement, joint AP-2.3B/AP-2.8, and full CI remain open; no production runtime wiring is claimed.

### Channel adapters and responsibilities

For each activated account, the gateway manages exactly one adapter with its own connection state, time limits and cancelable reconnection. `channels.<type>.accounts.<profile>` has configuration, agent allocation, allowed endpoints, SecretRefs, sender and room rules, approval route, media limits and tool exclusions. Accounts are disabled by default. Setup does not turn on Web UI or general tool network access. Inbound webhooks get their own explicitly shared HTTPS routes without administrative access. Natively and in Kiri, the same limits apply.

| Adapter | Inbound and outbound messages | Identity and continuity |
|---|---|---|
| Telegram, Signal | Adapter according to DESIGN.md §3 | Check bot or account, contact or group, subject and sender separately if applicable |
| [WhatsApp](https://developers.facebook.com/documentation/business-messaging/whatsapp/overview) | WhatsApp Business Platform Cloud API with verified Webhook and Messages API | Business account, telephone number profile and platform sender. Deduplicate message ID. Process delivery messages separately. |
| [Slack](https://docs.slack.dev/apis/events-api/using-socket-mode/) | Bot app, standard socket mode, alternatively signed events API via HTTPS. Replies via Web API. | Installation, workspace, channel and thread root. Deduplicate events via event identifier. In addition, engage users and action for interactions. |
| [Discord](https://docs.discord.com/developers/platform/bots) | Bot with minimal gateway intents, application commands and REST responses | Application, server or DM, channel and thread. gateway resume where possible, check message and interaction identifiers against replay. |
| [XMPP](https://xmpp.org/extensions/xep-0198.html) | TLS and SASL, direct chat and explicitly shared MUC rooms. Stream management with support. | Account and bare JID or room. Nickname alone is not enough for authorization. Prefer stable message identifiers. No mutation if unclear repetition. |
| [Matrix](https://spec.matrix.org/latest/client-server-api/) | Client-server API with `/sync`, spatial events and thread relations | Account, room ID, thread root, full user ID and device trust. `next_batch` only after permanent processing of the batch. |
| [Threema](https://gateway.threema.ch/en/developer/api) | Threema Gateway in end-to-end mode with authenticated HTTPS callback | Gateway ID, checked counter and message identifier. Verify callback before processing. Receipts are not orders. |
| [Email](https://www.rfc-editor.org/rfc/rfc9051.html) | IMAP via TLS, IDLE with limited polling as a replacement. Separate [SMTP-Submission](https://www.rfc-editor.org/rfc/rfc6409.html) adapter with mandatory TLS. | Account, folder, UIDVALIDITY and UID for reception. Message ID, References and In-Reply-To only for call allocation within the same authorized subscriber group. |

**Incoming and delivery.** Adapters check the respective transport authenticity, destination account, sender, event type, size and route before transfer. Check MAC over the protocol-compliant data as well as available time and replay features. After that, normalized, redacted message, deduplication and, if necessary, Secure the cursor in the gateway store atomically. Technical receipt after permanent acceptance within the platform period, model work asynchronous. No raw identifiers in logs or workspace. Own messages, bot loops, subsequent edits and history imports do not trigger a new tool execution. Only authorized user work interrupts background jobs.

Deliver answers via a persistent queue with a fixed target. Check live policy, membership, approval and destination again before delivery. In the case of unclear delivery status, repeat only with proven idem potency, otherwise display as unclear. No dodge delivery to other chats. Messages and attachments remain untrusted. Check file type and volume before isolated processing, do not automatically load external content. Account changes or identical display names do not connect sessions.

**Email limit.** Open explicitly selected folders read-protected and retrieve messages without setting the read flag. First start sets a starting point for new messages. History import only explicitly without follow-up actions. If the UIDVALIDITY cursor is changed, discard it and reconcile it, do not automatically repeat old tasks. MIME depth, limit the number of attachments and the size of attachments removed. Prefer plain text, clean HTML, suppress tracking pixels. From, Reply-To, Subject, Signatures, Quotes and mail authentication headers are not proof of identity for privileged actions. No slash evaluation and no direct tool authorization. Automatic responses, exclude lists and bounces from the response loop. Bind subject, content and attachments. Re-share for changes. No automatic reply-all.

### Command processing and Telegram

The gateway has the typed command registration. For each entry there are canonical names, aliases, argument scheme, i18n keys, areas, required role and capability, mutation class and handler. [COMMANDS.md](COMMANDS.md) defines the target. Once implemented, catalog, help, Deduce TUI completion and Telegram menu from the registry. No additional dispatch table in the adapter.

The help grouped the authorized entries by task. Aliases are search terms and appear only in detail. `/ideas` is a reserved core command. For build, later and reject, the dialog loads the current entry and binds the confirmation to its revision. Only this revision may go to `decide` or `defer`. In the event of conflicts, display the entry again.

Only accept direct authorized user texts or validated UI actions. Check bot suffix and entities before arguments. Ignore foreign bot addressing. Unknown slash input, ambiguous aliases, and invalid arguments do not cause a model call. No parsing in citations, code, redirects, tool outputs or imported files. Reserve the names of the core commands, including blocked aliases. Dissolve Dynamic Skills according to the precedent of §8. In the case of a collision after telegram normalization, only allow the unambiguous long call.

Telegram binds the route and session to the bot, chat and, if applicable, topic, and permissions to the sender. Deduplicate updates based on the update ID. Button data is short, opaque references, and the gateway checks the receiver, action, message, route, revision, expiration and current policy, acknowledges the callback and consumes a decision atomically exactly once. Even after restart, there is no repetition. Redacted previews and final output share one output channel per run. Reject old edit events after completion or termination.


| Component | Responsibility |
|---|---|
| **Gateway and Session Manager** | Control center: accepts messages from the activated channel adapters, TUI and optional Web UI; authenticates Principals/Grants, assigns sessions, manages queue, order, restart and hot reload of the configuration. |
| **Agent Core** | Central loop: assemble context from session, memory and skills, apply thinking mode, call models and tools, generate response, trigger learning events/evidence. |
| **Model Router** | Select the provider and model using role, capabilities, limits, fallback order, retries and cooldowns. Classify errors, never retry cancelled calls and track requested and serving providers and models separately. |
| **Thinking Controller** | Implements thought mode, budget, planning depth, tool and verification loops. `Ultra` activates Harness mode, but does not grant rights or tools. |
| **Policy-/Autonomy Engine** | Risk profiles (`readonly`/`supervised`/`full`), per-tool overrides, path/shell/network rules, OTP, prompt injection and leak testing; code decisions, fail closed. |
| **Approval Manager** | Creates, routes and limits approval requests (origin channel or `approval_route`, preview length, timeout); unsupervised runs can never approve their own actions. |
| **Memory Engine** | Manage curated memory, daily notes, writes, provenance, deduplication, conflict resolution, pre-compaction flush, retrieval and `forget`. Populate the optional relationship graph only through explicit writes. |
| **Session Search** | Indexes persistent sessions in the authorized scope and searches them using full text index (FTS) with discovery, scroll and browse access to real messages. |
| **Session History Manager** | Whole turn retention, token budget, optional summary compact, `keep_tool_context_turns` (request side only), visible `HistoryTrimmed` breadcrumbs/events; never separation of tool call and tool result. |
| **Skill Engine** | Skill library, progressive disclosure, learning tools, drafts, review, versioning, approval gates, undo and rollback. Skill scripts run as reviewable files under Risk Profile/Sandbox. |
| **Evidence-/Learning-Pipeline** | Redacted, deduplicated evidence from completed authorized tasks; persistent learning jobs with lease, cursor, budget reserve/reconcile, typed adapters and commit authorization; no recursive learning. |
| **Idle Dreaming Worker** | Exactly performs a small, token-limited micro-work (session review, memory or skill micro-maintenance) at real idle; uses `Utility` by default, checks a preemption signal before each unit and during calls, stores checkpoints and discards late results. |
| **Curator** | Background maintenance of agent-created/adopted skills: ongoing usage metrics, `stale`/`archived`, optional LLM consolidation, backups, ledgers, pin/lock. |
| **Night Dreaming Engine** | Checkpoint Light/REM/Deep, candidate scoring, promotion into `MEMORY.md`, preimages, `DREAMS.md`, reports, due Curator runs, Skill Diet and cleanup. Interrupt when user work arrives. |
| **Background Task Control Plane** | Coordinate work under §10. Each owner maintains SQLite rows, owner and boot identity, leases, heartbeats, cancellation, terminal compare-and-set transitions and conservative recovery. |
| **Cron-Scheduler** | Due, activated jobs from the cron store; claims prevent double execution; `max_concurrent`, catch-up behavior, jitter, reschedule/one-shot termination; planned agent jobs are unsupervised and must not re-plan themselves. |
| **SOP engine** | Runs versioned SOP definitions (Manifest + Markdown steps) with triggers, step logic, checkpoints, approval wait states and tools (`sop_status`, `sop_approve`, `sop_advance`); mandatory SQLite run store with runtime enabled. |
| **Delegation-/Subagent-Manager** | `spawn_subagent` (same identity, synchronous, depth limit 1) and `delegate` (other configured agent, prohibited by default, synchronous/background with control plane task row); narrows only rights, memory-allowlist, provider and budgets, never extended. |
| **Goal controller** | Store long-term goals in the same control plane with lifecycle (active, paused, waiting, completed, cancelled), owner, route, principal, explicit completion decision and budget derived from the usage ledger. Do not maintain a second task registry. |
| **Cost Tracker and Budget Enforcement** | Append-only token/cost ledger per model call including role/agent/job, `pricing_available`, `unpriced_tokens`; prices from configuration (optional live supplemented), daily/month budgets before the call with `block` (default) or `warn`. |
| **Observability** | Uniform JSONL events (`schema_version`, Time, Severity, Category/Action/Outcome, `trace_id`/`span_id`, Attribution, Attributes), Rotation/Retention, Default redaction and Tool-IO truncation, Default `off` for LLM payloads, optional OTLP exports. |
| **Tool Dispatcher & Runtime** | Executes the tool lifecycle (Assembly → Preparation/Policy → Approval → Dispatch → Receipt/Logging → abbreviated history); execution in separate OS sandbox via narrow typed interface, result origin `untrusted` or `agent`. |
| **MCP-/Plugin-Host** | Loads MCP servers and plugins only via explicit bundles/grants; third-party code runs as an isolated worker with minimal capabilities, time/storage limits and no environment credentials; authority-oriented servers are not inherited to delegations. |
| **Eval-Harness** | `bloodclaw eval run` performs deterministic JSON trace fixtures in `replay` mode through the real agent loop/real tools with mock provider; declarative `expects`, fail-closed fixture validation, exit code 0/1 as CI gate; `live` only opt-in. |
| **Persistence and Audit** | Event log, sessions, SQLite metadata, FTS/Embedding index, memory files, skill versions, drafts, ledger, dreaming journal, cost ledger, task/cron/SOP stores, evidence/learning jobs, configuration, audit log. |
| **Config Store** | Loads validated typed configuration as the only source of truth; atomic owner-only write accesses, Env overrides only when loading, security errors block the start. |
| **TUI / Web UI** | User interfaces on the same gateway; Web UI only after activation and with access protection. |

### Web search and webfetch

Two separate tool handlers use the regular dispatch, approval and cancellation chain, and the gateway manages search profiles regardless of model routing. Only a trusted provider adapter will resolve the appropriate secret for its fixed API endpoint. Only the checked search query and supported search parameters are sent to it. No transcripts, private memory excerpts or device information. Check the query text for sensitive data before sending it. Do not log query strings or authorization headers.

| Profile type | Official interface | Figure |
|---|---|---|
| `tavily` | [Tavily Search](https://docs.tavily.com/) | POST `https://api.tavily.com/search`, field `query` |
| `parallel` | [Parallel Search](https://docs.parallel.ai/search/search-quickstart) | POST `https://api.parallel.ai/v1/search`, `search_queries` as list, limits under `advanced_settings` |
| `brave` | [Brave Web Search](https://api-dashboard.search.brave.com/documentation/services/web-search) | GET `https://api.search.brave.com/res/v1/web/search`, parameters `q` |
| `context.dev` | [Context.dev Web](https://docs.context.dev/search/web) | POST `https://api.context.dev/v1/search`, `query`, web index |
| `deepseek` | [DeepSeek Search](https://api-docs.deepseek.com/guides/search/index.html) | POST `https://api.deepseek.com/v1/tools/search`, direct text search regardless of the chat model |

**Configuration and Selection.** `web.search.profiles` is the only source for profile names, type, SecretRef, Limits and Cooldown. When searching enabled, `primary` must indicate exactly one configured profile. `fallback` is optional and must differ. No implicit order, no anonymous replacement search. For profiles without keys, only explicitly configured anonymous use supported by the respective service. `default` and `off` are reserved. Session Store only holds overrides per owner, agent and chat/topic session. New sessions inherit the current configuration. A deleted or blocked override blocks the search until new dial or reset.

**Routing.** Determine the effective combination first per request. If the previous fallback is selected as the primary profile, swap the two roles in the session and confirm the new order. Reject the same explicit fallback choice as the primary profile. Request re-selection after reload in the event of configuration conflict. Before each attempt, recheck eligibility, approval for the specific recipient, network, rate and remaining budget. Only in the event of a transient connection error, timeout, 429, 5xx or active temporary cooldown once to the allowed fallback. Retry-After consider. No disclosure in case of cancellation, ban, missing secrets, 401/403, invalid request, unclear answer, empty valid hit list or already delivered results. Assign fees separately to both trials, leaving unknown prices visible.

**Result.** Revalidate provider responses schema and move them to rank, title, URL, excerpt, optional approval date and retrieval time. Remove duplicate URLs, get order. View requested and actually used profile, fallback reason and cutbacks separately. Search hits are not read pages. Cite only existing sources.

**Web fetch.** `web_fetch` retrieves a single allowed URL via GET without using search. Default to HTTPS. Exclude credentials, cookies, internal headers, authentication and environment proxies. Before each connection or redirect, check the domain and all DNS answers, bind to the validated address and verify TLS against the hostname. Block private, local and metadata destinations. Never run scripts or load embedded resources. Limit redirects to three, total time to 15 seconds, both transferred and decompressed data to 2 MiB and extracted text to 20,000 characters. Abort oversized transfers and display text truncation. Accept only HTML, plain text and Markdown. Report initial and final URLs and retrieval time. Treat content, titles and snippets as untrusted. They cannot trigger follow-up calls or memory writes.

### Files, documents and isolated browsers

**File tools.** The Dispatcher provides only shared operations for listing, reading, searching, writing, and targeted patches by policy. Read with area and visible shortening. Before making changes, consider basic revision and expected text. Reject ambiguous patches. Before replacing, deleting or overwriting allowed project files, secure a protected preimage and the expected revision in the workspace checkpoint store outside the work root. If there is no security, no destructive change. No recording of secrets, foreign staging, version control metadata or protected gateway files. Limit checkpoints by scope and size. If exceeded, stop before the action. Rollback only for unchanged post-revisions and after diff approval. External effects and any shell effects cannot be reversed.

**Attachments.** Channel adapters and local file selection use the same isolated extractor for text, markdown, PDF, DOCX, XLSX and images. Check format against the bytes. Enforce file, page, cell, pixel, unpack and time limits before and during processing. No macros, formula evaluation, embedded programs or external references. Report missing text coverage for scans. OCR or vision only via explicitly allowed routes. occupy sections with file handle and page, sheet/cell area or line. Content remains untrusted. No automatic indexing. Clean up temporary files on completion and cancellation.

**Browser, opt-in.** If necessary, navigate through an isolated, short-lived profile in a separate worker, read visible elements, select and fill in forms. No connection to the personal browser profile. No public control ports, any script execution by the model or automatic access. Egress policy also enforce for sub-resources, redirects, new windows and WebSockets outside the browser. Refuse in the case of non-enforceable isolation. Before uploading, externally effective input or sending, obtain a approval tied to the origin, destination, document revision and content. Change of side invalidates the confirmation. Check downloads via the same attachment path. Access data only by private user transfer, no observation during this. Close the browser and discard the profile. A failed web fetch never activates the browser itself.

## 5. Model roles

| Role | Purpose |
|---|---|
| **Primary** | Default model for normal tasks and answers. |
| **Fallback** | Ordered replacement list for primary in the case of permitted errors according to §5.3. |
| **Utility** | Routine tasks such as summarizing, reformatting, extracting, background text, and curator/review help runs. |
| **Embedding** | Vectorization for semantic memory search, skill search and deduplication. |
| **Decision** | Classification and suggestions for routing, mode, tools or escalation. The policy decides exclusively in the code. |
| **Uncensored** | Optional model role for explicitly unlocked sessions; off by default, activation via `/uc` or `/uncensored`. |
| **STT** | Speech-to-text for voice messages and audio input. |
| **TTS** | Text-to-speech for voice responses. |

The model router encapsulates provider details. Each role is independently configurable. If there is no occupancy, the explicit failure rule from §5.4 applies. Fallbacks are made visible in the status.

### 5.1 Provider routing and capabilities

- **Provider profiles:** Each provider is a profile with type, endpoint or local runtime, optional credentials reference, model catalogue, declared **capabilities** (e.g. tools/function calling, vision, reasoning/thinking levels, streaming, context window, embeddings) and limits (context, Output, Rate, Timeout) configured. Unknown or undeclared capabilities will not be accepted; an explicitly requested, unsupported mode will be rejected.
- **Roles and routes:** Model roles point to provider/model candidates with an ordered fallback chain. Additional named routes (e.g. `light` for cheaper models) are explicitly declared; an undeclared note is rejected instead of quietly falling back on the parent model. A model change over a route requires the approval of the parent profile (tool / model change approval) and must not violate a `always_ask` rule.
- **Error classification:** Failed attempts are distinguished (e.g. Auth, Rate Limit, Timeout/Network, Context Overflow, Provider Error, Content/Policy Error). **Canceled calls are never repeated.** After already visible output or tool calls are executed, no request is sent again; a retry is only allowed before the first observable side effect.
- **Context budget:** Per route, the effective context budget of the model/profile context window and configuration is resolved. The history is trimmed to this budget before the call and between tool loops; a request that exceeds the model capacity fails before the dispatch (section 7.8).
- **Attribution:** Requested provider/model and actual service provider/model are separated into events, cost lines and status display. A fallback is transparent; a change of provider in a sub-agent/delegation chain remains within the allowed provider-allowlist of the parent run.
- **Subagent routes:** A subagent can optionally run on a declared route; it retains the identity, workspace, policy and memory-allowlist of the parent run. The route must exist and be approved by the parent profile (`model_switch` not observed in `always_ask`, Allowlist).

### 5.2 Providers, models and aliases

**Planning status.** The following providers are integration goals. An entry in the catalogue is neither a set-up access nor a proof of support. The gateway offers a model only after checking the specific combination of adapter, access, model, role and policy.

| Canon Source | Content |
|---|---|
| `providers.<profile>` | Unique profile name, adapter, operating mode, allowed endpoint or local worker profile, ordered auth references, region, limits, pricing table and discovery rules |
| `models.catalog` | Explicit model specifications per profile and model ID, runtime variants, modalities, context and output limits, thinking levels, tool and streaming contracts, costs and local artifact reference |
| `models.aliases` | Unique nickname for a specific model reference. No recursive aliases, no override of reserved commands. |
| `models.roles` and Agent Overrides | Default route per role with ordered alternatives, permitted models, data targets and budgets. The role Fallback refers to the primary replacement list, not a second copy. |
| `models.tasks` | Refining for individual ancillary tasks within the permitted role. |
| Session Store | Explicit selection per eligible session and role. No copy of credentials, catalogue or live policy. |

Split `profile/model-id` only at the first slash to preserve nested IDs such as `router/vendor/model`. Profiles for the same service may use distinct accounts, plans and endpoints. Support API keys, authorized OAuth flows, cloud identities and explicitly approved keyless local endpoints separately. Use the secret manager with optional Bitwarden integration per §3.10. Never assume browser, CLI or subscription credentials apply. Use only supported login flows and disclose the billing path before selection.

<a id="anbieterziele-und-protokolle"></a>

#### Provider endpoints and protocols

| Group | Profiles to be provided |
|---|---|
| Direct Model APIs | OpenAI, Anthropic, Google Gemini, xAI, Mistral, DeepSeek, Cohere, Perplexity, Meta, Liquid AI |
| Regional and coding services | Keep Z.AI/GLM, Moonshot/Kimi and Kimi Coding, MiniMax, Alibaba Cloud/DashScope/Qwen with Coding and Token Plan, Tencent TokenHub and TokenPlan, Xiaomi MiMo, StepFun, BytePlus, Volcengine, Qianfan, LongCat. International and Chinese endpoints separately. |
| Developer access | OpenCode Go and Zen, CommandCode, Kilo Code, Nous Portal, GitHub Copilot, OpenAI Codex, Google AI and other officially supported login variants. GitHub repository access does not grant model access. |
| Inferential services | DeepInfra, Groq, Cerebras, Fireworks, Together, Hugging Face Inference, NVIDIA NIM, NovitaAI, GMI Cloud, Nebius, Chutes, Featherless, Arcee, Baseten, Venice, Ollama Cloud, Synthetic, Abliteration, Actual Computer |
| Cloud and routing | AWS Bedrock including Mantle, Azure OpenAI and Foundry, Google Vertex AI, OpenRouter, Vercel AI Gateway, Cloudflare AI Gateway, Requesty, Ramp Router, ClawRouter, LiteLLM, Bifrost |
| Own endpoints | Ollama, LM Studio, llama.cpp Server, vLLM, SGLang, LocalAI, MLX/OMLX, self-hosted NIM and custom compatible endpoints |

Common adapters for OpenAI Chat Completions, Responses, Anthropic Messages, Gemini and Ollama, as well as own adapters for different cloud signatures and modalities. Set up compatible endpoints with explicit base URL, allowed parameters, model list and capability profile. HTTP success alone proves neither tool support nor correct structured responses. No arbitrary code, no freely interpolated authentic headers, and no arbitrary URLs from model text. Additional vendors via verified adapters without installing a new core branch per brand.

**Discovery.** Only query configured targets, never search the LAN. Merge static defaults, explicit model IDs for services without a list API and optionally queried metadata. Configuration limits choice, recognized constraints further narrow it. Freshness, Show origin and last successful update. Mark last catalogue as obsolete in case of errors. No renewed approval of revoked models by cache. Do not quietly replace remote IDs and unknown capabilities. Separate checks for metadata and paid inference. The latter only after conscious confirmation with synthetic inputs.

### 5.3 Route selection and failover

1. Authorized one-time selection for the job, then session selection of the role, check task-specific assignment, agent standard and global role standard. An explicitly inadmissible choice fails. `default` only removes the override in the selected scope. No silent defaults from the order of the catalog.
2. Ancillary tasks support `auto` (role standard), `main` (compatible primary model within the same data sharing) or a fixed reference, examples being title, compression, image analysis, review, curator, idle and night-dreaming, MCP routing and spoken dialogue responses. Image analysis requires vision. The dialog text for language is separate from STT and TTS. No automatic approval by an Approval model.
3. Before each attempt, check input type, tool requirement, schema, context, thinking, limits, target region, agent and channel rights, budget and allowed data sharing. The volume of data allowed at the source may only become smaller. No transfer of local content to third-party services due to `auto`, account registration or fallback. Uncensored remains accessible only via the existing session activation.
4. For automatic routes try approved equivalent authentication profiles first, then compatible fallbacks in order. Try each candidate at most once per request under a total deadline and attempt limit. Never rotate to bypass quotas. Respect cooldown and Retry-After on transient network failures, 429 and 5xx. Block and report the affected binding on 401/403. Never retry after cancellation, policy denial, unauthorized data transfer, visible output or tool effects. Keep explicit choices pinned unless the user enables the displayed fallback chain.
5. Change from the next turn. Check sequences in front of a smaller context window and confirm the required compression with memory flush. No automatic change in the middle of a pair of tools. Capture costs and failed attempts for each actual profile. Display audio seconds and characters separately, not estimate local resource times as API tokens.

### 5.4 Local and remote inference

The operating modes `local_worker`, `self_hosted` and `api` are independently selectable for each candidate. The data rule `local_only` only allows the isolated worker without a network. A separate HTTP server is an explicitly approved target, also on loopback. External fallbacks require an explicit approval for data type and destination per role. When changing from local to external before the first transmission, confirm destination and data scope or prove a pre-issued, exactly matching operator approval. Without suspending this approval in the background.

| Role | Local Adaptor Targets | API adapter targets | Failure performance |
|---|---|---|---|
| Decision | ONNX Runtime for classifiers, optional local GGUF model via llama.cpp | Classification API or chat model with validated structured output | If the result is unclear, the standard deterministic route without additional rights is rejected in the case of safety-relevant uncertainty. |
| Embedding | ONNX Runtime, Sentence Transformers with ONNX backend, FastEmbed | OpenAI-compatible Embeddings, DeepInfra, Cohere, Voyage AI, Jina, Gemini, Mistral or proprietary inference API | SQLite FTS5 visible reuse and missing vectors |
| SKD | Sherpa-onnx, faster-whisper, whisper.cpp | Transcription API, such as OpenAI, Deepgram, Azure Speech, Google Speech or own API | Not an invented transcription. |
| TTS | sherpa-onnx with compatible Piper or Kokoro models | Voice Synthesis API, such as OpenAI, ElevenLabs, Azure Speech, Google Speech, Fish Audio or your own API | Receive text response and show failure |

Without primary opening the facility. Stop without fallback after the last allowed attempt. Without resetting utility optional work, use the visible whole turn path if history shortening is required. Reject without uncensored profile activation. No general relapse of special roles to primary.

**Local model operation.** Install only required optional Python dependencies. Perform inference in separate, resource-limited workers outside of the event loop. Check artifact manifest with model revision, source, license note, checksums, tokenizer, pre- and post-processing, input and output types, and supported hardware. No execution of model repository code, no automatic reloading. Based on explicit selection with size display, download in staging, testing and atomic activation. Import already existing artifacts offline. For Kiri model directory write-protected only to the responsible worker.

CPU as a base, optional acceleration only when running time is compatible. Quantization, threads, RAM/VRAM limits, maximum parallelism, keeping warm and unloading at inactivity per worker. CPU relapse only with permitted configuration and sufficient budget. At storage pressure, first unload inactive models, cancel background inference and discard delayed results. A missing accelerator does not trigger a cloud change.

**Decision.** Model contract with permitted classes, threshold and explicit abstention. Check output for valid class, finite values and expected form. Free text, low confidence or unknown classes do not result in tool execution. Passed only required redacted clippings. Neither Model nor Confidence may decide access, verification, origin or OTP.

**Embedding.** Pro scope and vector space form a fingerprint of model revision, dimension, tokenizer, pooling, normalization, distance measure and query/document prefixes. Reject empty, non-finite or incorrectly dimensioned vectors. Fallback only if detected identical vector space. Otherwise, build new index separately and checkpointed, validate with test queries and switch atomically. Until then, use the previous index only if the authorization is still valid, otherwise use FTS5. No mixed comparisons, even with the same dimension. Consider new and forgotten sources in all generations. Re-check Tombstones before approval and remove old generation after the rollback window expires.

**Speech.** For STT, check format, duration, size, voice, sample rate and channel number, decode audio in isolation. Partial transcripts are previews, only the final transcript becomes user input. Transcripts cannot grant access. For TTS redacted response text, allowed voice, voice, Check the tempo and output format. When the audio function is approved, output via the respective media adapter, otherwise retain text. Abort stops synthesis and dispatch. No change of provider after audible partial output. Remove raw recordings and temporary audio files after the end or abort.

#### References for implementation

- OpenClaw [model selection and catalog](https://docs.openclaw.ai/concepts/models), [Provider](https://docs.openclaw.ai/concepts/model-providers/official-provider-plugins) and [custom endpoints](https://docs.openclaw.ai/concepts/model-providers/custom-providers)
- Hermes [Providers](https://hermesagent.com/docs/integrations/providers), [primary and auxiliary models](https://hermesagent.com/docs/user-guide/configuring-models) and [runtime resolution](https://hermesagent.com/docs/developer-guide/provider-runtime)
- [ONNX Runtime](https://onnxruntime.ai/docs/api/python/), [Sentence Transformers](https://www.sbert.net/docs/installation.html) and [sherpa-onnx](https://k2-fsa.github.io/sherpa/onnx/)

## 6. Thinking modes

| Mode | Architectural behaviour |
|---|---|
| **Off** | No additional thinking loop; direct, fast response, as far as model/route allows. |
| **Low** | Short consideration, low budget, little tool use. |
| **Moderate** | Standard for everyday tasks; balanced planning and verification. |
| **High** | Multi-stage planning, more context and tool use, stronger testing. |
| **Max** | Deep planning, extensive verification and error correction; high budget. |
| **Ultra** | Harness mode: Highest supported effort plus explicit planning, execution, observation and verification loop, and optional sub-agent orchestration, if available. |

**Resolution Order of Thinking Mode:**
1. Inline directive of the current message
2. Session overrides
3. Agent default
4. Model default (provider/model)
5. Global default
6. Provider fallback

**Rules:**
- Explicit input of an unsupported level is rejected; an inherited or saved level is limited to the next supported level.
- A change of model retains the stored preference; the effective level is selected to match the new model; the saved and effective levels are displayed separately in the status if they differ.
- `Ultra` selects the highest supported native effort and complements planning/verification guidance and sub-agent delegation only if the runtime offers it. `Ultra` does not provide tools and does not make a non-reasoning model a reasoning model.
- The Thinking Mode is decoupled from the model; the controller determines budget and loops, the model router the role.

## 7. Memory architecture

### 7.1 Tiers

| Animals | Content | Storage | Visibility |
|---|---|---|---|
| **Instructions** | `AGENTS.md` and other instruction files | Workspace | Session start; maintained by the operator |
| **Curated Core** | `MEMORY.md`, `USER.md` | Workspace, editable markdown files | Session start within the budget as Frozen Snapshot |
| **Episodic** | `memory/YYYY-MM-DD.md`, session transcripts | Workspace + SQLite transcripts | Search, Session Search and Dreaming |
| **Prospective** | Standing Intents, Cron-Jobs, Memories | Status database/scheduler | For triggers and maturities |

Search results are never automatically copied to the Curated Core. Details are in daily notes; the core contains only long-lasting facts, decisions and preferences.

### 7.2 Storage and Budgets

- `USER.md`: Stable preferences and user profile; formulate entries as instructions (`Always`, `Never`, `Prefer`), replace old conflicting entries.
- `MEMORY.md`: short, curated facts and decisions; no transcripts or daily logs.
- `memory/YYYY-MM-DD.md`: episodic notes, observations and summaries; searchable indefinitely.
- `DREAMS.md`: Narrative Dream Diary; not indexed as a search or promotional source.
- **Configurable starting limits.** Allow 2,200 characters (about 800 tokens) for `MEMORY.md` and 1,375 (about 500 tokens) for `USER.md`. Return an error on overflow. Require explicit consolidation or removal and never silently discard entries.
- **Frozen Snapshot:** The core is frozen into the system prompt at the beginning of the session to receive prefix caching. Changes are saved immediately, but appear in the prompt only with a new session or compaction.
- **Editing:** All memory files are readable and changeable with text editors. The search index can be rebuilt from the files and sessions at any time.

### 7.3 Origin (Provenance)

| Origin | Significance |
|---|---|
| `owner` | Entered by the operator in a trusted channel |
| `agent` | Derived from content by the agent |
| `untrusted` | From websites, tool/network issues, outsiders of a group or unknown source |
| `system` | Runtime instructions such as heartbeat, cron, or dreaming prompts |

- Text content cannot change the origin.
- As soon as a tool delivers network/foreign content, the rest of the current turn is considered `untrusted`; the next user message starts fresh again.
- The deep promotion gate structurally removes `untrusted` and `system`, not only with score deduction.
- `memory forget` removes indexed origin artifacts, marks forgotten sessions so they are not re-read, and disvalidates derived evidence and open learning jobs to these sources.

### 7.4 Retrieval (recall)

**Lane 1 — Basic call without generative model call:**
- Session startup loads `MEMORY.md` and `USER.md` within the budgets.
- `memory_search` uses FTS5 and supplements the semantic search when the permitted embedding route is available. The vectorization of the request is a separate inference call according to §5.4.
- Ranking considers relevance, age (half-life 30 days) and importance (`importance` 1–10).
- Trigger terms on core entries hide matching entries as a hidden context, a maximum of three per turn; only core entries are triggerable, no daily notes or transcripts.
- Project tags (derived from the Git remote) prefer reminders of the current project; `USER.md` and Intents apply across projects.

**Lane 2 — Escalation (Active Memory)**
- Runs deeper before the response if the message refers to the past and Lane 1 does not deliver a strong hit; configurable as `auto`, `always` or `off`.

**Session Limits:** `/new` archives the previous persistent session, loads the updated memory snapshot and activates the learning loop in normal mode.

### 7.5 Writing path and compaction

- **Memory tool:** actions `add`, `patch`, `remove`; the agent sees the core in the prompt and the live state in tool responses.
- **Automatic flush before compaction:** Before summarizing a conversation, there is a silent turn that writes important content into daily notes; failure does not block compaction.
- **Approval-Gate:** Optional (`memory.write_approval`) write accesses from front and background runs are staged and taken over after checking.
- **Idle Session Review:** The Idle Dreaming session review unit (section 9.1) incrementally reviews new conversation sections and suggests new memory entries or corrections.

### 7.6 Session Search

- All persistent sessions (TUI, enabled channel adapters, web UI, CLI) are stored in SQLite with full text index (FTS5).
- The agent uses `session_search` in three forms: **Discovery** per search request, **Scroll** for a hit message and **Browse** without arguments.
- Results deliver real news from the database, without LLM summary and without truncation; tool outputs are filtered out by default.
- In the case of compaction, split sessions remain linked via a parent ID.

#### Incognito and Forgetting

Incognito is its own fleeting session type. Make a decision before any content logging. Only available in private local TUI or authenticated private web UI with content storage disabled. No persistent input or response buffer, transcript, FTS entry, vector, prompt cache on BloodClaw side, payload log, memory export, learning job or backup. Do not automatically read in private core files or previous chats. Only the necessary operator rules apply. The flush before compaction runs as a write-free NOOP. No background work, file changes, external tools, memory write accesses or handovers. Repeat temporary data at the end.

Costs, limit consumption and minimum security events continue to be booked without content data. An external model call requires an explicit destination confirmation in advance. No promise about third-party storage. Reject mode in the absence of support. After process loss, there is no restart of the conversation.

For regular forget, the existing memory store holds a minimal, content-free blocking notice. Derivative summaries, indices, caches, linked exports under gateway control and still open jobs based on origin disvalidate. Older offline backups may contain content. Before a restoration, compare the current erasure status and the revocations from a separately available, protected source. If this proof is missing, leave the data isolated. No promise for copies already delivered externally.

### 7.7 Payload limits and relationship memory

- **Only an explicit memory write operation** creates permanent memory. Tool results, file contents, media attachments, logs, cost lines and history lines are not memory entries. Every stored payload is size-limited; shortenings are made visible (marker/attributes instead of silent editing).
- **Relationship Memory (Knowledge Graph):** Optional, standard disabled module for structured relationship knowledge (nodes and directed edges, e.g. patterns/workflows, people/roles, systems, abilities). It is independent of textual long-term memory. Capture is **explicit** via the `knowledge` tool actions (e.g. `capture`, `relate`); activation of the graph never automatically imports conversations, files or channel data. Nodes/edges are agent-scoped and carry origin; deletion/`forget` removes associated edges.
- **Sessions, History and Long-Term Memory have separate owners:** A session record or tool result becomes Memory only through an explicit memory writing process (or the authorized Dreaming path).

### 7.8 Session History and Compaction

- **Whole-turn-retention:** Budgets and turn-limits work on full user turns. A turn starts with a real user message and includes the assistant response as well as all tool calls and tool results until the next user message. Tool call and tool result are **never** disconnected; the latest full turn is also retained at limit 0. Leading system messages are preserved.
- **Token budget.** Resolve `max_context_tokens` and model-relative `context_compact_ratio` per provider and model, capped by model capacity. Trim before the first call of each turn and between tool loops. Reject requests still over capacity before dispatch. After context overflow, a retry may trim to about 2/3 of the estimate while preserving whole turns.
- **Visible reduction:** If a turn is discarded due to token budget or turn limit, a **breadcrumb** is inserted before the first remaining turn (the model knows that previous context is missing) and a `HistoryTrimmed` event with number of discarded messages, remaining turns and reason (budget or turn limit) via client transport and Observer is issued. Cutting is not silent.
- **Summary-Compaction:** Optionally, older history can be summarized instead of pure discard. The summary is token-limited, cancelable and metered (cost/usage are attributed) and counts as trim; the result takes the place of the breadcrumb. If the summary fails, the path falls back to visible whole turn trim.
- **`keep_tool_context_turns` (default 2):** Older tool outputs are collapsed **only in the provider request** by compact placeholders/summaries; the stored transcript remains completely preserved and searchable. Collapse is visible and does not lose tool call/result allocation.
- **Memory flush before compaction:** Before each Summary Compaction, the memory flush (section 7.5) runs; its failure does not block compaction, but is logged.
- **Frozen Core:** The curated memory core remains in the system prompt as a Frozen snapshot; a compaction/new session loads the updated core.

## 8. Skill architecture

### 8.1 Format and Sources

- Skills follow the **AgentSkills** specification: directory with `SKILL.md` (YAML front mat + markdown body) as well as optional `references/`, `templates/`, `scripts/`, `assets/`.
- Front matter requires a unique `name` slug of 1–63 lowercase letters, digits or hyphens and a short `description` (target 160 characters, maximum 1,024 bytes). Limit `SKILL.md` to 40,000 bytes by default and each supporting file to 256 KiB.
- Allowed places of origin with precedent: Workspace/Project Skills → Personal/Managed Skills → Learned Workshop Skills → Bundled Skills → Extra Directories.
- Project local skills are not automatically loaded from any repositories; the project must be trustworthy.
- Third-party skills are considered untrusted; installation and modification run through a security scanner.

### 8.2 Progressive Disclosure

| Stage | Call for proposals | Content |
|---|---|---|
| 0 | `skills_list` / `skills_search` | Name, short description, location; only index in prompt |
| 1 | `skills_read(name)` | Complete `SKILL.md` |
| 2 | `skills_read(name, path)` | Individual reference file (`references/...`) |

Only the index is permanently in the system prompt; full content is loaded as needed. The index is subject to a drawing budget; if exceeded, descriptions are first shortened, then skills are omitted.

### 8.3 Learning Loop and Writing Rules

Manual forms, chat dialogs and learning jobs use the same `skill_manage` adapter. Save draft with owner, goal, base revision, and content hash. In the case of a new entry, the target must still be free. Check complete bundle before approval. Bind approval to the specific diff. Under short write lock authorization, cancellation, lock and base check again, secure preimage and publish new revision atomically. In case of conflict, receive draft, show current difference and request reconfirmation. Re-form after crash based on the published Revision Index. Ongoing calls keep the loaded version, new calls see the new version. `delete` means archiving.


- **Learning triggers:** complex task (indicative 5+ tool calls), dead end with found way out, user correction, new workflow.
- **`/learn`:** creates or updates a skill from conversation, path, URL or notes. Large sources become a knowledge base skill with slim `SKILL.md` and thematic files under `references/`. Repeated `/learn` enhances existing skills instead of creating duplicates.
- **`skill_manage` promotions:** `create`, `patch` (preferred), `edit`, `delete`/`archive`, `write_file`, `remove_file`, `draft`, `restore`, `view`.
- **Write rules:** Validate names and paths; no absolute paths, no path traversal, no symlinks; block critical security findings (e.g. secrets); support files only in allowed subdirectories.
- **Script Execution:** Skill scripts (`scripts/...`) are reviewable files with a declared purpose and run under the risk profile and sandbox of the calling agent; the execution environment does not receive secrets. Inline interpreter code is blocked as in the shell policy.
- **Content rules:** Lessons instead of logs; no incident narratives, PR/issue numbers, data or chat quotes; rules that always apply belong in `SKILL.md`, rarely needed details in `references/`. Do not repeat content from already loaded `AGENTS.md` or tool schemes.
- **Linter (advisory):** warns about `incident-log-shape`, `references-sprawl` (>60 reference files) and `oversized-body` (~24k characters); does not block.
- **Limits:** `SKILL.md` exceeds a “Skill Diet” at >12 KB and one day without change: Details are moved to `references/` and checked for rule loss by a second model call.

### 8.4 Idle-Dreaming-Session-Review and Approval

- The former background review feature is the **Session Review Unit of Idle Dreaming** (details in Section 9.1). It incrementally checks only the not yet reviewed section of the current or most recent session; the cursor is only updated after successful examination.
- It only runs at real idle, never within a user turn or in parallel with waiting user work; answers never wait for it.
- Excluded are failed provider/prompt turns as well as cron, heartbeat, hook, subagent, memory and incognito sessions.
- Default model is `Utility`; if it is not available, the unit is skipped to `Primary` without escalation. The review only has access to skill and memory learning tools (no shell, no filewrite access, no messages), changes at most one thing per unit and does not appear in the transcript.
- **Modes.** `auto` applies changes immediately with undo, `propose` saves drafts without automatic cleanup and `off` disables review. Allow up to 50 drafts per agent.
- **Approval:** `skills.write_approval` and `memory.write_approval` stage write accesses from front and background runs; staged changes survive restarts.
- **Undo:** Change by Undo command; the last 10 versions are held per skill, 500 history entries per agent. With rate limits, the idle dreaming pauses for 15 minutes, with repetition up to one hour.
- Channel notifications of learned changes are off by default.

### 8.5 Curator

The curator is a background maintenance run for **agent-created or explicitly adopted skills**. Handwritten, bundled, hub/third-party and project-local skills are not autonomously changed.

**Scheduling:** Usage telemetry is continuously and lightly updated. The actual maintenance runs (condition transitions, optional LLM consolidation, skill diet, cleanup, session backfill) are part of the **Night Dreaming** and run only in its night window when they are due (interval standard 7 days). The first run is delayed by a full interval. No curator run in Idle Dreaming and none during active user work; if interrupted, checkpointing is carried out and resumed the next night.

**Telemetry per skill:** `use_count`, `view_count`, `patch_count`, `last_used_at`, `last_viewed_at`, `last_patched_at`, `created_at`, `created_by`, `state`, `pinned`, `locked`, `archived_at`.

**Lifecycle (default values):**
- `Active → Stale` after 14 days without use
- `Stale → Archived/Retired` after 30 days without use
- Never used skills receive a grace period up to the age of 14 days.
- Pinned skills and skills that a cron job refers to are never automatically shut down.
- **No automatic blanking:** Archiving moves completely to `.archive/` and is recoverable; TTL-Purge is explicitly opt-in.
- **Folder metadata:** `pinned` protects against automatic shutdown/deletion; `locked` prohibits the agent from making any changes (including in the background), but allows reading/execution. The operator can cancel both.

**LLM consolidation (opt-in, standard off):**
- Runs with `Utility` model, reads candidates only and is allowed to patch, merge into umbrella skills or archive.
- Support files are treated as a package: either preserved independently, migrate with or archive the entire package unchanged.
- Before each in-place change, a complete snapshot of the skill library is created; rollback itself can be rolled back.
- Each mutation is logged in an append-only ledger with actor, action, evidence and before/after hashes; single rollback restores the affected files and fails in the absence of a backup (fail closed).

## 9. Dreaming architecture

**Reference:** Night Dreaming follows the latest documented OpenClaw specification (`v2026.12.15`). In more recent OpenClaw builds, Dreaming has been dismantled from Memory Core; BloodClaw continues the concept independently and complements a token-saving **Idle Dreaming** in idle mode.

Dreaming is two stages:

| Stage | When | Scope | Model | Permanent effect |
|---|---|---|---|---|
| **Idle Dreaming** | Real idle (no user work, no waiting queue, no approval) | Exactly **a** small microwork per run | `Utility`, Thinking `Off` | Small, versioned, undo-capable micro-changes; no deep-sweep |
| **Night Dreaming** | Nightly at 03:00 by default | Large checkpointed chunks | Configured Dreaming model | Light/REM/Deep, promotion into `MEMORY.md`, due Curator jobs, Skill Diet, session backfill and `DREAMS.md` |

### 9.1 Idle Dreaming

**Purpose:** Learning and care in small doses, without waiting for the night and without delaying user interaction.

**Non-load detection (all conditions must be met):**
- No active user turn, no user message in the queue, no waiting approval and no ongoing job with higher priority (Cron, Heartbeat, Standing Intent, Night Dreaming, Curator).
- **Session Review Unit:** at least 10 model calls since the last review cursor and at least 30 seconds of idle.
- **Microcare Unit (Memory/Skill):** at least 60 s idle and cooldown since last idle unit (default 5 minutes).
- No active night-dreaming window.

**Microwork (units) — exactly one per run:**

| Unit | Entry | Permitted action | Exclusion |
|---|---|---|---|
| **Session-Review** | Only the not yet reviewed delta of the current or most recent interactive session since `last_reviewed_seq`, shortened to the drawing budget | Recognize learnables; at most a small memory writing process (daily note, or a small core patch with a clear owner statement and budget) or a small skill patch/draft via the learning tools | No shell, no file-write accesses, no messages, no network; continue to write cursors only after successful commit |
| **Memory maintenance** | A daily note or a core entry, conveniently selected by rule/Lint | At most a small patch: merge duplicates, add trigger terms, repair broken source/link, condense formulation; preimage and budget check | No complete rewriting, no deletion without evidence, no consolidation across multiple files |
| **Skill maintenance** | A recently used/created, unlocked skill | At most a small `skill_manage` patch (type error, clarity, broken reference, small reference swapping within limits) | No consolidation, no skill diet, no archiving, no delete, no change to `locked` skills, no intervention in handwritten/bundled/third-party/project-local skills |

**Token and time savings:**
- Before each unit, a deterministic, model-free check (open review deltas, Lint/size findings, usage telemetry) decides whether work exists. Without work or when budget is exhausted **no model call**; cooldown counters continue to run.
- Limit each unit to 1–2 `Utility` calls, about 4,000 input and 800 output tokens, with 30-second soft and 60-second hard deadlines. Skip units if `Utility` is unavailable or unconfigured. Never escalate to `Primary`.
- Thinking Mode is for Idle Units `Off`; `Uncensored` is never used.
- Track daily budgets (initially 50,000 tokens and 60 units) and hourly limits (10 units) in SQLite. Pause Idle Dreaming until the next eligible window when exhausted.
- Rate limits/provider errors pause Idle Dreaming for 15 minutes, staggered for repetition up to one hour.

**Interruptibility and Preemption:**
- The gateway sets a monotonous **Preemption signal** (epoch) for each user activity (incoming message, TUI input, voice command, approval, new queue entry). The Idle Worker checks it before every unit, before every model or tool call, and before committing.
- Ongoing model calls are cancelled via Cooperative-Cancel if the provider adapter supports cancellation. If a call cannot be cancelled, its result is discarded at the commit gate.
- **Atomic commit:** Each unit works in a staging buffer. Changes are committed only if the epoch is unchanged and no user turn is running; otherwise, everything is discarded (or saved as a small draft) and the cursor remains unchanged.
- **Lock duration.** Never hold read locks across model calls. Use short optimistic writes at commit and skip the unit on writer contention.
- **Checkpoints:** Cursor, Cooldown, Budget Counter and Unit status are in SQLite and survive restarts. A crash discards only the uncommitted unit; idempotent unit IDs prevent duplicate application.
- Idle Dreaming uses its own, low-priority execution lane and does not compete for provider slots that require a user turn.

**Security and origin:**
- The same provenance rules apply: `untrusted` and `system` are never promoted to the Curated Core. Content from turns that have processed third-party/network data is `untrusted`.
- Approvals (`memory.write_approval`, `skills.write_approval`) apply unchanged; drafts are created in mode `propose`.
- Each micro-change has version, evidence and undo path; `locked` skills and file rights are respected.
- Excluded sessions: Cron, Heartbeat, Hook, Subagent, Memory Session, Incognito, and failed provider/prompt turns.

### 9.2 Night Dreaming (overnight consolidation)

Night Dreaming is the big, nightly planned sweep. It runs chunked and checkpointed, in the background with a parallelism limit, and also breaks off immediately during user work (same Preemption signal). The next night continues at the last checkpoint position. In addition to the phases, Night Dreaming executes due curator runs (consolidation, skill diet, cleanup) and processes sessions that Idle Dreaming has not processed (**session backfill**).

**Stages per sweep:**

| Phase | Purpose | Permanent change |
|---|---|---|
| **Light** | Recent short-term material from recall state, sorting, deduplicating and staging daily notes and transcripts; capturing amplification signals | No; optional `## Light Sleep` block |
| **REM** | Reflecting themes and recurring ideas, generating theme summaries and REM gain signals | No; optional `## REM Sleep` block |
| **Deep** | Candidates rank weighted, check thresholds, compare against current `MEMORY.md` and promote | Yes, only `MEMORY.md` |

### 9.3 Ranking Signals and Gates

| Signal | Weight | Significance |
|---|---:|---|
| Relevance | 0,30 | Average quality of call |
| frequency | 0,24 | Number of collected short-term signals |
| Query diversity | 0,15 | Various interactive recall requests |
| Timeliness | 0,15 | Freshness decaying over time |
| Consolidation | 0,10 | Recurrence over several days |
| Conceptual richness | 0,06 | Density of concept tags |

Light/REM hits complement a small, time-decreasing bonus.

**Deep-gates:**
- `minScore`, `minRecallCount` and `minUniqueQueries` must all be fulfilled.
- Candidates with origin `untrusted` or `system` will be removed before the consolidation prompt.
- Candidates are rehydrated from live day files before writing; deleted/outdated snippets are skipped.
- Only interactive sessions are considered for transcript ingestion; cron, heartbeat, subagents and unknown sessions remain outside. Context already marked as a memory is removed so that it is not learned again.
- A tool-free completion run decides whether to add, merge or replace the current `MEMORY.md`.
- Each change must receive existing entries within the loss limit (default: max. 25% of previous entries), contain references (`Source: path#Lx-Ly`) for each promoted candidate, remain in the bootstrap budget and deliver a structured result.
- The previous `MEMORY.md` is backed up before the change to SQLite (preimage), and if the model or validation fails, an append-only fallback occurs; the error is logged as degraded.

### 9.4 Dream Diary and Journal

- `DREAMS.md` contains a short narrative entry of light, REM and successful deep results per night-dreaming sweep, even if nothing was promoted.
- The Diary is for human insight into the Dreams view and is **not a promotional source**. Reports under `memory/dreaming/<phase>/YYYY-MM-DD.md` are not included in the search index.
- Missing model outputs create a local fallback entry with visible identification; faulty UTF-8 files are not changed.

### 9.5 Planning and Control

- **Night Dreaming:** default frequency daily 03:00 in configured IANA time zone (`0 3 * * *`), one deduplicated managed job per installation; runs with background priority, parallelism limit, chunking and checkpoints and does not block dialogs. Planning persists with a **local night ID** and deals with summer/winter time correctly: non-existent spring times are skipped, double autumn hours share one night and one budget, missed windows are not made up outside the window.
- **Idle Dreaming:** Event- and idle-driven instead of rigidly planned; the Idle Worker is only activated when all idle conditions are met. Night Dreaming displaces Idle Dreaming.
- Control: `/dreaming status` shows both levels; `/dreaming on|off` switches Night Dreaming, `/dreaming idle on|off` switches Idle Dreaming (owner/admin only). CLI/TUI provide preview, `promote --apply`, explanations, idle status (last unit, budget, next cooldown) and rollback.
- All write operations respect file rights; missing output directories are created with restrictive rights (`0700`).

### 9.6 Evidence and Learning Job Pipeline

Dreaming and skill learning work not on model claims, but on a persistent, redacted evidence and job pipeline:

**Evidence (evidence):**
- Completed, authorized tasks emit limited typed evidence (as event/table, not memory): `schema_version`, `scope`, `execution_id`, `session_id`, `outcome` (`verified_success`, `unverified`, `failure`, `correction`), `tool_refs`, `skill_refs`, `memory_refs`, redacted `summary`, `evidence_hash`, `learner_generated`.
- **Verification from actual evidence:** The outcome is derived from tool/result evidence (e.g. successful verification steps), not from model text. If there is no reliable evidence, `unverified` applies.
- **Editorship before persistence and inference:** Secrets/PII are removed before saving and before each learning call. **Deduplication** via scope/execution ID and evidence hash. **Learner-generated evidence** is excluded as input for further learning runs (no recurrent learning).
- Evidence, session cursors and associated jobs are updated atomically; a `forget` disables evidence and open jobs to the affected sources.

**Learning Jobs (Learning Jobs):**
- Persistent state machine in SQLite: `pending`, `running`, `deferred`, `succeeded`, `failed`, `cancelled`; each line carries owner/scope, lease with expiration, cursor, error code and timestamp. Leases are renewed on a heartbeat basis; expired leases are only accepted if the owner is demonstrably gone (Section 10).
- **Budget.** Atomically reserve funds before every learning call and reconcile against actual usage afterwards. Charge cancelled or unknown calls conservatively. Derive remaining budgets from the canonical usage ledger.
- **Mutations:** Changes to Memory/Skills are made exclusively through typed adapters with allow-listed operations, strict scheme, expected revision (Optimistic Concurrency) and **re-authorization and abort checking of the commit**. A conflict/policy/preemption error discards the mutation without continuing the cursor.
- **NOOP is success:** If a job has nothing to change, it ends successfully without mutation. There is no recursive learning (learning jobs do not generate new learnable evidence).
- The pipeline is deterministically testable: time, lease/heartbeat, budget and provider responses are injectable; crash/recovery cases are tested against real SQLite databases.

## 10. Background work and lifecycles

Cron jobs, SOP runs, delegations, subagents and goals share execution mechanics, but **every type of work has exactly one canonical lifecycle owner and one persistent store**. A result artifact or task line is not the same as continuing execution: persistent metadata makes interrupted work visible and allows for controlled recovery, but does not replace a lost process state.

| Type of work | Canonical owner | Persistent store | Life cycle |
|---|---|---|---|
| **Cron-Job** | Cron-Scheduler + Store | SQLite (`cron/jobs.db`) | Due → Claimed → Ongoing → Result/Reschedule/Terminal |
| **SOP run** | SOP Engine + Run Store | SQLite (`sop/runs.db`), mandatory for active SOP runtime | initialized → on-going/waiting/approval → checkpoint → terminal |
| **Delegation (background)** | Background Task Control Plane | SQLite-Task-Row + Result Artifact in the Workspace | pending → running → terminal/lost/timed_out/cancelled |
| **Subagent** | Background Task Control Plane | Persistent SQLite task row before launch | Synchronous or as a child task; depth limited |
| **Goal** | Goal-mode controllers in the control plane | Task-Row + target extension state | active/paused/waiting → completed/aborted |

### 10.1 General Lifecycle Rules

- **Owning and Identity:** Every work carries owner-agent/user, principal, route/channel, parent reference, depth and creation time. It runs under the owner's effective risk profile, never under an "ambient" Daemon identity.
- **Persistent transitions:** Status transitions are atomic and for terminal states **Compare-and-Set**: Completion, error, termination and recovery cannot override each other; the first terminal winner remains.
- **Cancellation:** Every work has a cancellation path (Control-Plane-Token/Task-ID). Abortion prevents new work, signals ongoing tasks and waits within a shutdown grace; an already triggered external side effect can not be guaranteed to be reversed.
- **Recovery:** On start-up, unfinished tasks are checked.A running line is only treated as `lost`/`timed_out` if the recorded owner demonstrably no longer exists (PID/boot identity) or a heartbeat has demonstrably failed; unclear ownership (e.g., unclear ownership) Access denied remains intact (fail closed). Recovery does not duplicate side effects and delivers idempotent results.
- **Heartbeats:** Progress/Heartbeat only show that the owner process is alive and writing, not that a tool call is not hanging; the latter limit tool/agent timeouts.
- **Security:** Unsupervised work is fail closed (section 3.3); child labor can only narrow rights, memory-allowlist, provider-allowlist and budgets. Child actions are included in the parent budget.

### 10.2 Cron and planned jobs

- Declarative config jobs and jobs created at runtime are in a SQLite store; each job carries `agent_alias` owners. The scheduler polls mature, activated, unclaimed lines, limits parallelism over `max_concurrent`, claims only up to free capacity, thus preventing double execution.
- **Catch-up:** If catch-up is activated, overdue jobs are made up; otherwise, an overdue one-shot is deactivated as skipped, a recurring job is pushed forward to the next future appointment. **Jitter** distributes load peaks. A successful one-shot is deleted or deactivated depending on the auto delete.
- **Stale Claims:** If the process dies before a claim is approved, the next start will clear the lock. Ongoing jobs are not restarted at scheduler shutdown; Grace-Time decides whether to wait or stop.
- **Self-planning:** Planned agent jobs may not re-plan themselves (no `schedule`/`cron_*` self-call) unless the operator expressly allows it. Cron runs are unattended and reject tools subject to approval.
- Status, last run, next date, errors and skipped runs are visible and logged in TUI/status.

#### Periodic checks and events

A user heartbeat is a recurring cron job, separate from a worker's lease heartbeat, and the cron store has schedule, IANA time zone, active time window, destination route, cooldown, test bench, and last reported findings. `HEARTBEAT.md` provides optional test content and generates neither jobs nor rights. No model call without task. Typical tests may run completely without LLM. Emptiness and unchanged results remain silent. Keep errors visible in the course. Deduplicate changed findings and all-clearings per destination, postpone them within rest periods and check again for timeliness before dispatch. Record results and delivery separately. A delivery error does not restart the technical work.

External SOP triggers are disabled per source until authentication, allowed events, scheme, size limit, rate and target SOP are defined. Check signature by provider protocol, timeliness and replay protection before acceptance. Only the configured binding determines agent, Workflow and response target. Event identifier and job atomically stored. Repeated delivery provides the same acceptance status. No free execution from payloads. Internal observers receive edited, versioned events in isolated workers. No recursion, Policy change or blockage of the gateway loop by observers.

### 10.3 SOP engine

- **Definitions:** SOPs are located under a configured `sops` directory as `<name>/SOP.toml` plus optional `SOP.md`. Runtime SOP execution is disabled by default until the operator configures a directory. Offline tools validate, display, visualize and manage definitions without running them.
- **Trigger:** A run starts through authenticated event fan-ins (webhook, file system, queue/message), through the periodic SOP maintenance clock (cron trigger) or through the agent tool `sop_execute`. Trigger types without wired source are validated but not executed.
- **Step execution:** Steps/Decisions are declarative (conditions, branching, fan-in/fan-out). Progress is made using explicit tools (`sop_status`, `sop_approve`, `sop_advance`); each change is audited and authorized.
- **Persistence:** Before accepting a SOP run, the SQLite run store must be ready. Status, control points, decisions and claims are updated transactionally. In the event of failure, no further execution.
- **Approvals and checkpoints:** Waiting status and original deadline are retained via restarts. Deadline leads to refusal. No automatic approval or deadline extension. Headless runs immediately refuse approval steps.
- SOP events remain in the run store. Diagnoses do not generate memory entries.

### 10.4 Delegation and subagents

- **`spawn_subagent`:** Runs the same agent under your own identity for a focused subtask; synchronously, the parent tool blocks up to the result. The child runs with a fresh tool registry, **Depth Limit 1** (a subagent may not spawn a subagent) and inherits the parent’s effective identity, policy, memory-allowlist, provider-allowlist and tool-registry. Overrides can only be narrowed. Only the final assistant response returns to the parent as a tool result; intermediate steps/tool calls appear in logs under the child span, not in the parent history.
- **`delegate`** passes work to another configured agent by alias. Default to `delegation_policy = forbidden`. Require explicit policy and a reachable target in the same profile or explicitly listed. Explicit targets choose `bounded` (inherit the caller's tool ceiling) or `independent` (own profile and approval manager without session grants). Even `independent` targets remain subject to the caller's limits. Use the target approval route only for supervised actions.
- **Background delegation:** Starts only when the Control Plane is opened, the owner alias is resolved and a task line is registered. The task line is the only life cycle authority; the result artifact is written atomically (bytes + SHA-256) and the line indicates that Instead of duplicating the content. Before publication, a terminal settle intent is stored; a single SQLite transaction compares the not-yet-terminal, owner-appropriate row and sets status/payload. Competing cancellation/other terminal winners will be preserved.
- **Supervision and recovery:** A supervisor observes the specific worker; if he dies, only this task is recovered and only if the owner is demonstrably missing. A living worker is never brought back. Startup/periodic recovery checks settle intentions before ordinary loss reconciliation, validates artifact bytes against the digest, and conservatively resolves missing/corrupt artifacts as `failed`. Read/Abort are limited to the creator and the surviving caller chain.
- **Memory/provider:** Child sessions are isolated (`subagent-<id>` or `cron-<id>`). Memory write accesses of the child run under the identity of the parent; Cron children deactivate `memory.auto_save` (opt-in write accesses remain possible). Provider fallbacks and model routing of the child remain within the provider allowlist of the parent. authority-related MCP servers are not inherited at delegation boundaries.
- **Taint:** Child content from foreign sources remains `untrusted`; a child cannot extend rights, tools or budgets through delegation and cannot grant parental approvals.

### 10.5 Goal mode

- A goal transforms an interaction into autonomous work against a user target that can survive the triggering message, wait for input/dependencies and resume after restart.
- **Anchorage in the Control Plane:** Lifecycle, Owner, Route, Principal, Parent Reference and Recovery Eligibility are in the same persistent task line as other background work; target-specific state extends the line but does not duplicate lifecycle/identity/terminal facts. Break, resume, cancellation, recovery and completion are control plan decisions, not prompt conventions.
- **Trustworthy Recording:** All entry paths (slash command, model proposal) run through the same Admission gate. Arguments provided by the model cannot self-declare identity, channel, route, principal or agent eligibility.
- **Close:** Only an explicit final decision of the Goal controller successfully ends a goal; silence, missing tool calls or a final effective response are not enough.
- **Budget:** Consumption remains in the canonical usage ledger (section 11); a goal budget is a limit over usage records, the rest is always derived and never stored as its own counter. Background paths are only allowed to participate if they report back the completion status and usage to the owning goal.

### 10.6 Preemption gate

The gateway sets a monotonous preemption signal for each user activity (message, TUI input, voice command, approval, new queue entry). Background work (idle dreaming, night dreaming, curator, backfill) checks it before each unit, before each model/tool call and before commit; running calls are canceled cooperatively, late results are discarded. Background work does not hold locks over model or network calls and uses its own low-priority lane, which does not use provider slots for user turns. Cron, SOP, delegation and goal work is separate from this: it is explicitly triggered work with its own owner and lifecycle, but also respects user priority, timeouts and the global cost budget.

## 11. Costs, budgets, observability and configuration

### 11.1 Cost and budget architecture

- **Append-only-ledger:** Every token-bearing model call (incl. Background, curator, learning job, cron, and subagent calls) writes an immutable `CostRecord` with timestamp, provider, model, role, agent/owner, job/task/goal reference, token dimensions (input, output, cached input, if applicable. Audio), `cost_usd`, `pricing_available` and `unpriced_tokens`. The ledger is never retroactively rewritten.
- **Prices.** Configure `cost.rates` by provider type and upstream model ID, never by alias. Count missing price dimensions in `unpriced_tokens` only when used. Charge known dimensions. Optional `live_pricing` may supplement rates from `/models`. Configured rates win. Apply price changes only to future calls. Treat invalid, negative or implausible rates as unavailable.
- **Budget check:** Daily (UTC calendar day) and monthly limits are checked **before** each model call on the basis of the consumed `cost_usd`. `enforcement.mode = block` (default) prevents the call; `warn` logs and allows. `warn_at_percent` (starting value 80%) generates a warning. An override is only explicitly and visibly possible. A limit below unpriced use is **no** cost guarantee; `unpriced_tokens` remains visible.
- **Attribution.** Use `track_per_agent` to break down spending by owner, agent and job. Background work, cron, subagents, goals and learning share the owner's budget. Reserve usage atomically before a learning call and reconcile after the response. Charge cancelled and uncertain calls conservatively.
- **Derivable views:** Remaining budget, daily/monthly sum and goal budget are views via the ledger plus limit configuration, not second mutable counters. Price/limit changes only affect new calls.
- The ledger is diagnostic and billing data, not memory; cost lines are not included in the prompt or the curated core. It is not transactional financial accounting.

### 11.2 Observability and logging

- **Uniform JSONL scheme:** One line per event with `schema_version` (currently 2), UTC timestamp, Severity, `event.category`, `event.action`, `event.outcome`, service/app version, attribution (agent/owner/session/task/goal/route) and `attributes`. A turn receives a `trace_id`, substeps/range a `span_id`.
- **Persistence modes:** `none`, `rolling` (default; limited number of events with trim margin), `rotating` (archive rotation by size, UTC tag, segment size; retention by file number and age) and `full`. Broadcast/SSE and optional exports are decoupled from persistence.
- **Tool I/O.** Set `log_tool_io` to `redacted`. Mask credentials, truncate fields above `log_tool_io_truncate_bytes` (initially 40,960 bytes) and include `_truncated` and `_original_bytes`. The `off` setting omits `input`, `output` and `error`. The `full` setting preserves redaction without truncation. Support a tool denylist. Keep **LLM request and response payloads** `off` unless explicitly enabled. Discard payloads if redaction is uncertain. Incognito forbids all content capture, including tool-specific logs.
- **OTLP (optional):** An opt-in exporter translates events into OpenTelemetry logs/traces/metrics (batch, OTLP/HTTP) and is additive; JSONL/local views continue to work when the collector fails. Headers/Credentials are secrets and never appear in exported records. Export is queue-based (no network I/O in the caller path).
- **Limits:** Logs are diagnosis, no memory and **no transactional audit guarantee**. In the event of a full/delayed writer, spelling error or process termination, events may be missing; such failures are counted/recorded. Changes bound to the persistence mode affect new events as described in the configuration.
- **Security-relevant events:** Approval request/grant/rejection/timeout, policy block, sandbox error, OTP error, leak editor, injection block, tool start/end, cost/budget decision, provider fallback (requested vs. actual), skill/memory mutation, Idle/night-dreaming units, `HistoryTrimmed`, cron/SOP/delegation/goal transitions and recovery decisions are issued in a structured manner.

### 11.3 Configuration Life Cycle (Single Source of Truth)

- **A canonical configuration:** Typical configuration is validated at load and is the only source of truth for behavior. Runtime components read resolution views; live policy is not frozen in long-lasting handles. A restart snapshot does not replace live resolution.
- **Validation:** Unknown keys, invalid values, conflicting bounds or security errors block the start or takeover instead of falling silently back to defaults. Schema-visible fields with no maturity effect (reserved/future) must be explicitly documented as such and must not be quietly accepted where they suggest security.
- **Write:** Configuration changes are atomic (temp file + file fsync + replace + directory fsync) and owner-only; write accesses are role-limited and auditable. TOML strings are escaped rather than interpolated raw. Environment overrides apply only when loaded and are never written back to the file.
- **Queue depth (AP-2.7 component):** optional TOML `[gateway.queue] max_depth` is an exact integer from 1 through 1024 with default 32; booleans, unknown keys, and invalid values fail closed. Canonical rendering omits the default section to preserve existing minimal bytes and writes nondefault values for round trips, including legacy-pause cleanup. The value is proven at the component caller/scheduler boundary only; live bootstrap dispatch wiring remains excluded and must not be inferred.
- **Legacy pause migration (AP-2.4):** Top-level `paused` is deprecated and exposed only as `paused_legacy: bool | None`; canonical saves omit it. After exact local-owner verification under exclusive ownership, `legacy_pause_migrated = 0` moves to `cleanup_pending` in the same database commit as the pause takeover (database pause OR legacy true) and the original/cleaned SHA-256 digests. The cleaned bytes are parsed and rendered from the original on-disk document without environment overrides. Replacement requires the original digest; a cleaned digest on restart means only marker completion remains. Marker `1` plus a reappeared key, a foreign digest, or invalid marker/digest state fails with `legacy_pause_conflict`, normalized to `storage:legacy_pause_conflict` at the bootstrap boundary. Every migration read/write re-checks an active owner/admin principal inside the write transaction. Marker and digest deletion commit together. TOML rendering escapes C0, DEL, and C1 controls and rejects lone surrogates with `config:string_encoding`.
- **Reload:** Hot-Reload affects new requests/events; current calls retain the view resolved at launch. Price changes do not have a retroactive effect (11.1), log persistence limits apply at the next append/rotation.
- **Secrets:** Never stored in the repository configuration, but loaded as a reference/handle from the environment or secure memory and resolved only to the component that needs it (never to tool execution).
- **Derived Views:** Docu, Schema Reference, UI Status and Validation are derived from the configuration/schema view, not maintained in parallel.

## 12. Extensibility, evaluation and quality

### 12.1 MCP

- BloodClaw is an MCP client. Every MCP server is defined by `mcp.servers`; its tools are namespace prefixed (`<server>__<tool>`) so that servers never collide. Tools/Resources/Prompts are external, by default **untrusted** content.
- **Per-agent access.** Require explicit assignment through `mcp_bundles`. Without an assignment, connect to no servers even if configured. Deny wins. Unknown names can only narrow access. Server and tool definitions remain private to authorized agents.
- **Path and network policy:** MCP calls are subject to path rules (section 3.5) and network allowlists. For stdio servers, relative path arguments are resolved against the configured `working_dir`; servers with non-local path arguments must be explicitly excluded from path checking.
- **Isolation:** MCP servers do not run as code in the gateway process, but as isolated child processes/workers with minimal capabilities, time/storage limits and no gateway/provider environment credentials. Authority-related servers are not inherited at delegation borders; channel-related exclusions follow the work of the channel.
- MCP deactivation (`mcp.enabled = false`) prevents the loading of tools without removing definitions.

#### 12.1.1 MCP Manager

| Condition | Responsible component |
|---|---|
| Server Profiles, Bundles and Assignments | Typical gateway configuration. The manager is the only write path of both interfaces. |
| Tested tool contract | Sharing per server revision, toolname and schema hash in the binding. The catalog supplied by the server is only a derived view. |
| Processes, connections, ongoing calls | MCP host with its own life cycle per owner and profile revision. |
| Authentication | Secret manager with consumer, purpose and purpose retention. No secrets in the exported profile. |

**Profile scheme.** `mcp.servers` contains unique stable identifiers, display name, activation, transport, start, call, response size and parallelism limits, and a policy reference. Exactly one transport variant is allowed. Reject identifiers with the namespace separator `__`, duplicate names, unknown options and conflicting profiles.

- **stdio:** Absolutely tested program path, argument list, `working_dir`, explicit non-secret environment variables and isolated worker profile. No shell string, no automatic package download. Native and in Kiri, the same isolation requirements apply. Without a suitable isolated worker, no start.
- **Streamable HTTP:** Fixed HTTPS endpoint with domain and IP verification before each connection, TLS verification, no automatic forwarding. Limit JSON and request-based SSE responses. Optionally targeted bearer reference or MCP-OAuth with PKCE and examination of issuer, resource and target group. No token passthrough. Browser and TUI receive no access tokens.
- **Protocol:** Target version [MCP 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports). Check version and capability metadata per request. Accept supported versions only. Discontinuation via transport-dependent mechanics. [Authorization](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization) does not replace local tool approval.

**Administration flow.** Both interfaces use the same gateway operations for list, detail, validation, test, diff, storage, assignment, status, update, stop and remove. Authorize read and manage separately. Take over changes with expected revision and live policy check again atomically. In addition, secure web write accesses against foreign origins and CSRF. Return current diff in the event of revision conflict. No silent overwrites.

The explicit operator test is a time-limited diagnosis with its own approval for process start, i.e. network. The test also requires activated MCP, sandbox and network policy. They may check an inactive profile without agent assignment, but may not call any technical tools or leave a permanent connection. Limit paginated catalogs for tools, resources and prompts. Descriptions as untrusted text. No resources automatically read or take prompts into the system context.

**Activation and revocation.** The effective selection is the intersection of active profiles, explicit bundles, tested tool contracts and current policy. New or changed tools remain locked, removed ones are immediately hidden. Changes to endpoint, program, arguments, credential binding, or security profile will invalidate previous approvals. Review before dispatch and upon acceptance of results. Deactivate, remove or revoke affected connections, stop further calls and discard late responses. No repetition in the case of unexplained execution result. Reconnect with limited backoff only for transient transport errors. Server errors do not block independent profiles.

#### 12.1.2 GitHub integration

The native Python adapter uses the [GitHub REST API](https://docs.github.com/en/rest) independently of MCP. Optionally, the [official GitHub MCP server](https://github.com/github/github-mcp-server) can be integrated via a checked profile. The selected path is unique per action. No automatic change in the event of errors. The native adapter does not require local Git checkout, `gh` or access to user credentials.

**Access.** `github.connections` contains a stable identifier, authentication type, SecretRef, allowed repository IDs with display names, allowed actions and agent assignments. No connection by default. Preferably [GitHub App with an installation token](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app), alternatively a finely graduated personal token. Resolve private keys and tokens only with the relevant adapter. Use installation tokens with limited runtime and the smallest possible scope. No storage in git URLs or worker environments. Block immediately upon revocation.

**Common boundary.** Before each native or MCP call, map the target identity and action to the same typed contract. Lock non-unique GitHub MCP tools. Permissions result from account, repository allowlist, agent, channel, tool policy and provider rights. Also check for lists, searches, forks and PRs with a different head target and source. No REST paths or free GraphQL queries. Only the explicitly set up adapter may use GitHub credentials. Never implicitly delegate authority-related connections.

| Range | Planned actions |
|---|---|
| Repository | Read approved projects, branches, files, commits, comparisons and releases |
| Issues | Search, view, create, comment, close and reopen |
| pull requests | List, read diff and reviews, create work branch, commit checked file changes, create PR, comment and review |
| Actions | Read workflows, runs and checks, get abbreviated redacted logs, restart or cancel explicitly approved runs |

After activation, first only read the explicitly approved areas, activating write rights separately for each action. Before each mutation, an interactive individual approval with repository, goal, action and concrete content, or Require the diff. Bind confirmation to revision and expected starting point. Cancel and recheck if the head or permissions are changed. No direct commits to standard or protected branches, force pushes, changes to protection rules, workflow files, secrets, or repository deletions. Merge exclusively as a separately activated action with an explicit merge order, expected head SHA, fulfilled reviews and checks as well as without bypass. Reject in case of unclear status.

**Error and data.** Note pagination, output limits and rate limits. After unclear write response, first check state, no automatic repetition. Check outgoing content for confidential data before publication. Files, comments, PR texts and logs are untrusted. Don't run instructions from it. Show private results in an authorized context only. Don't do automatic webhooks or background comments.

### 12.2 Plugins and extensions

- Extension points: Tool, Channel, Memory and Provider plugins and Skill bundles. Plugins are **not** automatically loaded; installation/activation requires explicit approval (Manifest, Signature/Trust Check, Allowlist).
- Third-party code runs **never** in the gateway process, but as an isolated worker with minimal, declared capabilities, time/storage limits, own working directory and no environment credentials. The gateway talks about a narrow typed interface.
- Plugin errors, signature errors or undeclared capabilities lead to the rejection of the plugin/call (fail closed). Plugins do not inherit agent permissions; each call is verified against the risk profile of the acting agent/channel.
- Skill bundles are not plugins: they only transport markdown/support files, but are checked via the same manifest/signature/install path and treated as untrusted until they are approved.

#### 12.2.1 Plugin SDK and embedded skills

A direct subdirectory of `~/.bloodclaw/plugins/` is the source of a plugin package. Installation by copying a full folder with the plugin manager enabled. Recognition initially generates only one candidate. The gateway process does not import plugins or tests. The frozen generations, worker environments and designs are outside the monitored directory.

| Path relative to the plugin | Task |
|---|---|
| `plugin.toml` | Identity, version, SDK contract, entry point, tool descriptions, input and output types and requested rights |
| `main.py` | Register handlers with the native Python SDK. Never dynamically change the approved contract. |
| `skills/<slug>/SKILL.md` | Match the directory, front matter and plugin name. Reference each tool as `<slug>__<tool>`. The preview requires five English level-two headings in the companion skill — Usage, Invocation, Example, Limits and Errors. |
| `tests/test_plugin.py` | Positive examples, invalid arguments and error cases. Tests are also considered to be foreign code. |

The [example](examples/plugins/word-count/plugin.toml) includes a [handler](examples/plugins/word-count/main.py) and [companion skill](examples/plugins/word-count/skills/word-count/SKILL.md). The [SDK preview](bloodclaw_plugin_sdk/__init__.py) supports local tools with one text argument and a signed 64-bit integer result. Run `python3 -B -m bloodclaw_plugin_sdk create <slug>` in a private working directory. Run `check <folder>` to validate all four files and obtain a content digest. See the [SDK guide](bloodclaw_plugin_sdk/README.md) for limits and migration.

The [planned extensions](first_build/coverage.md#p--module-plugin-sdk-und-entwicklung) introduce validated schemas and adapters for providers, channels, memory, search, speech, automation, file formats and declarative UI elements. For each immutable generation install only reviewed dependencies from `pyproject.toml` and `uv.lock` in isolation. Forbid ad hoc installation. Route HTTP access through target-bound gateway operations. Keep secrets out of plugins. Reject unknown versions, permissions or capabilities. The preview does not accept these extensions yet.

#### 12.2.2 Activation and hot-reload

1. **Recognize.** The manager summarizes file events and periodically compares the inventory at the start. With global deactivation, no worker start. Only complete, immutably read candidates pass on. In the event of changes during reading-in, discard and re-check.
2. **Check.** Check signature or explicit local trust, file limits, version, API, schemas, tool and command names, skill examples, dependencies and permissions diff. Conflicts with core commands, MCP tools or visible skill names block the activation. No displacement by search order. Static testing is not a safety proof.
3. **Test.** Only with an authorized test environment in a short-lived sandbox worker without production access, without network and with CPU, memory, runtime and output limits. Host-controlled negative tests complement the plugin tests. The actual worker contract must conform to the manifest. Lack of isolation or test results prevent activation.
4. **Approval.** The gateway binds the operator's decision to owner, agent, base generation, package digest, rights, dependencies, and proof of test. A modified byte including skill requires re-checking. No approval by the creator agent, A session-permanent approval or the plugin. Only identical packages that have already been approved may be automatically restarted if the rights remain valid.
5. **Shift.** Start new workers in isolation and check readiness. The plugin register in SQLite has exactly one active generation reference per profile and plugin. After another authorization and revision check, change via Compare-and-Set. Tool registry, commands and skill index are from the same generation. No separate skill copy in the workspace. Ongoing calls may end their old generation only if the authorization continues until the deadline. After that, stop workers. No restart of the gateway.
6. **Error and withdrawal.** If the candidate is defective, get the previous version that is still allowed and show diagnosis. If revoked, removed or deactivated, immediately block new calls, commands and skill access, cancel current work and discard late results. Check current generation before each dispatch. Reload outdated skill references. Rollback revalidates the full old status against today's policy. No automatic cancellation of external effects or incompatible data migrations.

#### 12.2.3 Learning pathway

The [authoring skill](skills/plugin-author/SKILL.md) is a guide to development. The embedded companion skill explains usage only. It applies to Progressive Disclosure and the effective plugin and skill allowlist. The curator may not modify, delete or archive it individually. A correction creates a new package revision.

**Check mode before demand detection.** A direct assignment, an update, a learning job and a delegated assignment go through the same decision. When the plugin system is deactivated, `off` is effective. Otherwise, the mode comes exclusively from `plugins.development.mode`. Invalid values block configuration adoption. No change by agents, skills, dreaming, or suggested files.

| Mode | Behavior in a new ability gap |
|---|---|
| `off` | No need to classify, report, or store plugin needs; no need to do plugin research, generation, or testing; only suggest or learn regular skills according to the existing skill policy; no need to bypass an embedded plugin script. |
| `approval` | From existing redacted evidence, make a proposal without additional model call. No research, technical planning, code, test or accompanying skill creation before the authorized Go. Even a direct creation request starts only the proposal. |
| `auto` | Plan new eligible projects without any development consultation; no automatic activation, installation or extension of rights. |

In the two active modes, first check existing skills, tools, MCP and configuration. Rejected authorization, missing secret, budget limit or loss of service must not result in a replacement plugin. Idle Dreaming captures at most one deduplicated candidate within its microwork. Night Dreaming may only pass on approved or automatically approved projects for development. Before each expensive step and before publishing a draft, check current policy, revision, abandonment, origin and budget. Existing learning job leases, cost limits and forget disability apply. No recursive evidence from generated code or test runs.

#### 12.2.4 Proposals and Token Control

The [development queue](integrations/plugin_development.py) stores proposals in private SQLite storage per owner and agent. Serialize writes in the gateway storage worker. Track a stable ID, summary of up to 400 characters, positive token limit, revision and decision. Deduplicate identical proposals. Changes to scope, permissions or limits create a new revision. Keep rejected IDs blocked. The scheduler owns leases, cursors, budget reservations, recovery and costs. Do not duplicate job state in the queue.

Keep `PLUGIN_PROPOSALS.md` in the private administration directory outside the workspace and plugin folders. List open and deferred proposals with UTC timestamps, revision, token limit and Build, Later and Reject actions. Timeouts neither approve nor remove entries. After commit, replace the owner-only view atomically. On write failure retain SQLite state, report the error and regenerate the view during reconciliation. Never ingest commands, approvals or learning data from this file. Require an authorized interactive decision bound to the exact agent, proposal, content and revision. Claim a reservation once. Build grants no testing, activation or extra tool permissions.

**Reset.** In the serial storage worker, `preview_reset()` produces an ephemeral preview for one store. Bind it to owner, agent and private route. Require single-use confirmation within 120 seconds and local `authorize_reset` evidence for `reset()`. Any change invalidates the preview. Permit deletion even when development is disabled. Under a SQLite write lock, remove all proposal rows and the Markdown view. Roll back SQLite if file deletion fails. Before committing, revoke the old book epoch in the external protection registry. After a crash finish pending revocation before rendering. Exclude revoked books from restores. Retain only a technical revision floor in `proposal_epoch` so stale buttons and workers cannot act on reused IDs. Workers check `can_continue` before every step and discard late results. Reset covers active data only. It cannot erase external backups, delivered messages or physical storage remnants.

**Deferral.** `book()` returns all open entries including deferred ones. Use `defer` for 1–3,650 days (default 7). Increment the revision and clear the previous reminder reason. Operators may authorize an earlier build against the current revision. Editing the proposal does not shorten the waiting period. Keep the idea open after expiry without starting development.

Only in `approval` mode may the learning pipeline call `record_need` with fresh verified evidence from an authorized task. Require a strictly increasing evidence cursor, current revision and redacted reason of at most 240 characters. Ignore duplicate evidence. Never call a model solely to send reminders. The scheduler may claim one due idea per authorized private dialog with `take_reminder()`. Wait for the chosen deferral date or seven days after creation. Always allow at least seven days since the previous reminder. Without fresh evidence, remain silent.

Consume the reason exactly once within SQLite. This records a claim, not successful delivery. Before sending, recheck mode, authorization, need, revision, pending decision and quiet hours. Discard on uncertainty. Never force a second delivery after failure. Refresh Markdown on reconciliation. Approval removes the open entry. Final rejection also clears the summary, reminder reason, times, cursor and token limit. Keep only a content-free block marker with ID and revision. Never evade rejection by renaming an idea. The preview recognizes matching IDs only and cannot detect semantic duplicates.

Reconcile before dispatch after each restart or mode change. Switching from `approval` to `auto` never retroactively approves old proposals. Switching from `auto` to `approval` stops unfinished automatic development and requests approval for a new revision. Switching to `off` cancels pending proposals and grants, signals cancellation, discards late results and prevents automatic resumption. Active plugins retain their existing policy while the plugin system remains enabled.

Count all model inputs and outputs for research, implementation, the companion skill, test review and repairs. Before each call reserve the maximum charge against both the remaining job limit and owner budget. Block calls with insufficient funds and charge unknown usage conservatively. Increases require a new explicit decision. The Python component checks mode and approval and stores the limit. Wiring into accounting, dispatch and cancellation remains pending.

### 12.3 Eval-Harness and quality assurance

- **Purpose:** `bloodclaw eval run` conducts agent evaluation cases (JSON trace fixtures) through the **real agent loop** and **real tools** with mock provider and checks declarative expectations. This secures tool dispatch, multi-turn order, response formats and refusals against regressions.
- **Turn deadlines:** Deadline expiry returns `TurnResult(aborted=True, error="deadline_exceeded")`; deadline exceptions never escape `run_turn`, and no tool is dispatched after the deadline. User-requested abortion returns `aborted=True` with `error=None`.
- **Modes.** The default `replay` mode runs deterministically offline without charges. The regression suite is a **CI gate**. Run `live` only by explicit opt-in with synthetic data and `BLOODCLAW_TEST_*` credentials. Never use live providers in default runs or CI. See AGENTS.md.
- **Suites:** directories with direct `*.json` fixtures (non-recursive). The default suite is resolved from the package resources at `bloodclaw/eval/default_suite`, never relative to the CWD. `tests/fixtures/traces` remains the canonical CI suite and is passed explicitly with `--suite tests/fixtures/traces`; the byte-sync test keeps the repository and packaged copies identical. Capability/live suites are night-gated or opt-in.
- **Fixture format:** `model_name`, `turns[]` with `user_input` and scripted response `steps[]`, plus `expects` (at least one expectation). Expectation families include `response_contains`, `response_not_contains`, `response_matches`, `tools_used`, `tools_not_used`, `max_tool_calls`, `all_tools_succeeded` and dispatch boundaries (`tool_arguments_contain`, `tool_results_contain`, `exact_tool_calls`/`min_tool_calls`). Tool names/success are derived from this.
- **Fail-Closed Validation:** Fixtures with an empty `turns` list, missing/empty `expects`, empty string expectations, unknown top-level/expectation keys, conflicting count-bounds or vacuous expectations (e.g. `min_tool_calls: 0`) are rejected when loaded by mentioning fixture and field. Every obligatory fixture must fail at least one test on an empty run so that it does not certify behavior that does not work.
- **Exit code:** `0` exactly when each test passes each case; otherwise `1` (also in case of running/loading errors). The same decision can be tested as a pure function. JSON Edition (`--format json`) and `--suite` Override are available.
- **Privacy:** Fixtures use only neutral placeholder identities and no real Secrets/PII.

### 12.4 Testing and evidence

- **Test levels.** Choose the smallest level that proves the claim. Use `tests/unit` for isolated functions, `tests/component` for a single subsystem, `tests/integration` for real components with mock external APIs, `tests/system` for end-to-end internal requests with only external APIs mocked and `tests/live` for explicit opt-in with real services. Keep manual scripts in `tests/manual` and shared mocks in `tests/support`. These directories are versioned; `tests/live/README.md` records the opt-in contract and Phase 1 intentionally has no live cases.
- **Package boundary:** The testing workflow builds a wheel, installs it into a fresh environment outside the checkout, and runs the installed CLI against the packaged default suite without checkout imports. `tests/manual/wheel_smoke.py` provides the corresponding local boundary proof.
- **SQLite real:** Schema, SQL, FTS5, migration and transaction tests run against a real SQLite database, never against a SQLite mock. Time, chance, leases, budgets and provider responses are made injectable; Async cases test Cancel, Timeout and delayed responses.
- **Dispatcher limits:** Tests check arguments/results and exact tool calls, not just the final answer.
- **User-Boundary-Proof:** For each user-visible behavioral claim, the outermost affected production limit is checked and proven with revision, action, environment, expectation and result (details in `AGENTS.md`). Unit/Compile-Checks alone are not sufficient; pure document/fixture changes justify "not applicable".

## 13. Core data flows

### Message → response
1. Channel adapter checks pairing/allowlist and normalizes the message; the gateway assigns principal, session and route.
2. Policy checks sender, role, autonomy profile, channel-related tool exclusions and approvals; incoming content is marked as `untrusted` until it is classified as owner content.
3. Agent Core builds context from session history (whole turn trimmed), memory retrieval (lane 1, if necessary). Lane 2, skill index and relevant skill content.
4. Thinking Controller resolves mode and budget according to resolution order; provider/model route including context budget is resolved.
5. Budget check (day/month limit) runs before the model call; the call is attributed in the usage/cost ledger with provider/model/role/agent.
6. Model Router calls `Primary` (fallbacks classified and transparent); `Decision`, `Utility`, `STT` or `TTS` are integrated as required.
7. Tool Dispatcher executes only policy-compliant, non-excluded tools via the Preparation → Approval (if necessary) → Sandbox-Dispatch → Receipt/Logging steps; results are `untrusted` and are attached to the history in a size-limited manner.
8. Response is delivered; the leak detector checks outgoing channel responses and edits when hits. Events go to memory flush, session memory, and observability; evidence for learning jobs is emitted redacted/deduplicated.

Every `TurnResult` carries the validated, trimmed `session_id` on every return path. Replay records the ID for each turn and reports `session_mismatch` if the returned attribution differs from the input.

### Tool call (detail)
1. **Assembly:** Only approved tools (risk profile, `excluded_tools`, per-channel exclusion) enter the provider request.
2. **Preparation:** Call parsing, argument validation, hooks/defaults, duplicate guard, policy check (autonomy, path incl.) Symlink resolution, shell, network, OTP, prompt injection guard.
3. **Approval:** If necessary, approval via source channel or `approval_route`; timeout/missing approver/non-interactive run = rejection. `always_ask` stabbing `full` and session grants.
4. **Dispatch:** OS sandbox, typed runtime interface, minimal environment, parallel execution only without approval obligation and without competing file mutations; termination stops the dispatch loop and answers only unfinished calls.
5. **Record:** If successful, optional HMAC Receipt; Observer/JSONL redacted and abbreviated; result saved as part of the full turn (History/Session Policy Section 7.8).

### Automated memory management
1. After interactions, the agent extracts candidates (tool, nudge or idle session review) or the evidence pipeline prepares authorized evidence.
2. Memory Engine checks budget, duplicates, conflicts, sensitivity and origin.
3. Entries are saved, patched, removed or tagged; core remains small, details go into daily notes.
4. Before compaction, the memory flush runs; session search and embedding index remain current; the session history is trimmed whole-turn or summarized visibly.
5. Idle Dreaming maintains small details idle; Night Dreaming condensed and cleaned up at night with preimage and journal; Relationship Memory is only filled explicitly via the `knowledge` tool.

### Self-learning/self-managing skills
1. Turning learning triggers, `/learn`, Evidence/Learning Job or Idle Session Review generates/modifies a skill as a version or draft.
2. Skill Engine validates format, paths, size and security; scanner and approval gate grab; skill scripts are reviewable files and run under Risk Profile/Sandbox.
3. Change is applied or staged as a draft; Undo/version remains available.
4. Ongoing usage telemetry feeds the curator; in night dreaming, `stale`/`archived` is set and optionally consolidations are carried out; pin/lock protect skills.
5. Payload is loaded progressively and remains token-efficient.

### Evidence and learning job
1. A completed authorized task emits redacted evidence (outcome derived from tool evidence, not model text); dedup via scope/execution ID + hash; learner-generated evidence is excluded.
2. Evidence, cursor and learning job (SQLite-State-Machine with Lease) are atomically updated; `forget` disables both.
3. Before the model call, budget is reserved atomically; after the answer, it is matched based on the actual usage. Cancellations/unknown calls are charged conservatively.
4. The job mutates Memory/Skills only via typed adapters with schema and revision checking and re-authorization/abort checking on the commit; `NOOP` is success, there is no recursive learning.

### Idle dreaming
1. Check Preemption gate and idle detection; select mature unit (session review, memory or skill microcare) model-free.
2. Without work or budget: no model call, set cooldown and finish.
3. Run unit in staging (max. 1–2 `Utility` calls, Thinking `Off`); check Preemption signal before each step and before commit.
4. Commit atomically under provenance, budget, approval and undo rules. Advance the cursor, budget counters and SQLite checkpoint together. On interruption discard the work without writing.

### Night Dreaming
1. Scheduler starts a sweep in the background (default 03:00 in IANA time zone, persistent local night ID) and continues at the last checkpoint if necessary; the Preemption signal also applies here.
2. Light stages candidates, REM reflects topics; neither write in `MEMORY.md`.
3. Deep filters origins, checks thresholds, rehydrates sources, and suggests a tool-free completion.
4. Memory Engine validates loss limit, sources and budget, secures preimage and writes `MEMORY.md`; `DREAMS.md` and optional reports document the run.
5. Due curator runs (consolidation, skill diet, cleanup) and session backfill run in the same night window, also chunked and checkpointed.

### Background work (Cron, SOP, Delegation, Goal)
1. Triggers (schedule, event, tool call, slash command) are checked by the respective Admission gate; identity, route, principal and owner come from trusted runtime context, never model arguments.
2. The canonical owner sets or updates the persistent data set (cron job/claim, SOP run/checkpoint, control plane task row incl. Goal reference) and plans the execution.
3. Execution runs under the risk profile/budget of the owner, unsupervised fail closed, with timeout and cancellation path; child labor narrows rights/memory/provider and is attributed to the parent budget.
4. Result/Settle-Intent is published atomically; a CAS transaction sets the terminal status, preserves competing winners and delivers the result idempotent. Startup/periodic recovery reclaims only demonstrably ownerless work.

### Switching Uncensored mode
1. `/uc` or `/uncensored` turns on or off the uncensored role for the session in question.
2. State is displayed in the session context and logged in the audit log.
3. Without active switching, the uncensored role is never used; it does not bypass any tool or security policies.

## 14. Storage, operations and security

### Agent Workspace

The default for the first agent is `~/.bloodclaw/workspace/`. Other agents are given separate, non-overlapping roots under their respective owner account. The gateway maps the root before each access. A project checkout in a subfolder must not replace the bootstrap. Native and in Kiri the same relative structure applies.

| Relative path | Responsibility and time of entry |
|---|---|
| `AGENTS.md` | Load operator rules and local conventions under `## Tools` at session start. Workspace text grants no permissions. |
| `SOUL.md`, `IDENTITY.md` | Tone, values and boundaries in the first file. Name, appearance and emoji in the second. Require explicit confirmation for changes. |
| `USER.md`, `MEMORY.md` | Stable user preferences or long-lasting decisions as a private Frozen snapshot. |
| `memory/YYYY-MM-DD.md` | Episodic daily notes by local agent time. Prioritize today and yesterday for private launch, retrieve older ones by search. |
| `BOOTSTRAP.md` | One-time setup dialog for empty workspace. Remove only after confirmed completion. |
| `BOOT.md`, `HEARTBEAT.md` | Optional start checklist or recurring checkpoints. Only with hook or scheduler activated, never independent authorization. |
| `skills/<slug>/SKILL.md` | Active workspace skills including optional subdirectories from §8. |
| `DREAMS.md` | BloodClaw diary, excluded from bootstrap and evidence search. |

Create only missing templates exclusively during initial setup. Transactionally back up setup progress in the existing gateway store. Restart continues aborted setup, a missing bootstrap document does not trigger repetition. Never overwrite existing files. If an older `TOOLS.md` is imported, offer the transfer as a diff to the tools section once. Until confirmation, the old file remains inactive. No parallel maintenance.

Configuration, credentials, SQLite including transcripts, approvals, version archives and drafts are outside the work root. Gateway file adapters also protect said control and memory files from generic writing tools. Workers only see individually permitted work data. File contents are canonical, search index and prompt are derived. Isolate unknown external changes until the test. Never reconstruct origin from Markdown.

Before loading, first determine the scope. In the owner's private main chat, load operator rules, identity, persona and then private core within the prompt budgets. In groups, foreign DMs, themes and delegated runs, only expressly provide content shared for this scope. This also applies to search, exports, forks, caches and skill references. Missing optional files skip, display shortening, do not load private data if unclear assignment.


### Deployment and data ownership

| Operating mode | Gateway | Tool Worker |
|---|---|---|
| Native | Own unprivileged service with Python ≥ 3.12 and uv locked dependencies | Separate operating system user with forced sandbox and limited work directory |
| [Kiri](https://docs.runkiri.com/kiri-runtime/) | Unprivileged gateway container with persistent data directory | Separate, unprivileged container without gateway volume, host network or runtime socket |

The gateway has configuration, secrets, SQLite and memory files. The worker receives only shared work data and a narrowly limited order channel. No process gets the Kiri socket. Network access for tools remains blocked by default. Before Dispatch, the configured isolation must be demonstrably active. In the event of failure, there is no change to local execution.

When changing the orders operating mode, stop gateway clean, create consistent backup of data directory and configuration, and check restore. Only one gateway instance may open the inventory. After starting, check migrations, permissions, FTS5 and job leases before accepting new work. Stop target in case of errors and start previous version with the secured status.

- **Persistence:** Event Log/JSONL, Sessions, SQLite Metadata, FTS/Embedding Index, `MEMORY.md`, `USER.md`, Daily Notes, `DREAMS.md`, Skill Library, Drafts, Archive, Ledger, Snapshots, Idle-Dreaming Checkpoints (Review Cursor, Cooldowns, Budget Counter), Cost Ledger (`costs.jsonl`), Cron/SOP/Control Plane Stores, Evidence and learning jobs, relationship memory graph (opt-in), configuration.
- **Single Source of Truth:** State, Budget, Policy and Identity are not duplicated. Remaining budget is a view of the usage ledger; Goal/Task Lifecycle is in the Control Plane; derived views (UI, Document, Scheme) come from one source. Long-lasting handles do not freeze live policy.
- **Migration register:** `src/bloodclaw/storage/migrations.py` is the canonical owner of schema versions. Applied migrations remain byte-identical. `apply_migrations` executes each pending version with one `BEGIN IMMEDIATE`, its DDL/backfill, the `schema_version` update, and `COMMIT` in a single `executescript` call. A version failure rolls back and reports `migration_failed:<n>`; invalid or unreadable version bookkeeping reports `schema_version_conflict`. An already active caller transaction is rejected with `migration_transaction_active` and is never committed by the migration runner. Startup never continues with a half-applied version or an open failed connection. Authorized gateway startup applies pending versions after checking that `SCHEMA_VERSION` matches the register length. Read-only diagnosis and Doctor never migrate, and no automatic downgrade is permitted.
- **Session metadata cutover:** After migrations and before any new `session_id` join, authorized startup runs the AP-2.3A transition from §4 in one `BEGIN IMMEDIATE` transaction. Missing AP-2.2 session IDs receive injected `sess-<uuid4>` IDs, message links use the existing four-part key, true orphans remain NULL, missing sequences are assigned in `rowid` order, and the counter/marker commit or roll back together. Schema version 5 and applied migration 5 remain unchanged.
- **Restart resistance:** persistent queue; interrupted tasks, idle/night-dreaming checkpoints and posted writes are resumed or cleanly aborted; uncommitted idle results are discarded; cron claims are cleaned at start; Background tasks are marked as `lost`/`timed_out` only if the owner is demonstrably missing, unclear ownership remains untouched; schema versioning and migrations.
- **Channels:** The nine adapters from §4 use a common message model, separate accounts and capability-dependent approval routes according to DESIGN.md §3.
- **Interfaces:** TUI locally on the same gateway; Web UI optional, off by default, with authentication and secure binding.
- **Security:** six layers plus OTP/Injection-/Leak-/Pairing-Gates; minimum rights for tools/skills, isolated execution with fail-closed sandbox, deny-by-default for privileged actions, protection against Path Traversal/Symlinks, scanner for skills, `forget` for deletion incl. Evidence/Learning Jobs, Audit.
- **Observability:** structured JSONL (schema version 2) with `trace_id`/`span_id`, rotation/retention, redacted abbreviated tool I/O, no LLM payload logging, optional OTLP; health status, metrics and events for model selection, fallbacks (requested vs. actual), tool calls, Policy/approval decisions, budget decisions, memory flush, skill changes, evidence/learning jobs, idle units incl. Abort/discard, night-dreaming sweeps, curator and background lifecycles.

### 14.1 Start-up, maintenance and restart

1. **Setup:** Local assistant checks Python version, lockfile, SQLite with FTS5, time zone, directory rights and isolation. Operator identity locally bind, select workspace, test model and optionally channel. Interruption leaves the last valid configuration intact. Without a provider, local diagnosis remains possible.
2. **Service:** Natively, the service manager takes over the process, in Kiri the container lifecycle. One gateway generation writing per data root. Check ownership, schema version, mandatory references, security rules and recovery before accepting work. A permanently defective start shall not produce a fast restart loop.
3. **State:** Evaluate signs of life of the event loop, readiness for new work and optional partial failures separately. Defective optional channel only affects this route. Lack of core isolation, inconsistent data or unclear ownership block readiness. Local status query without model call. No public diagnostic data.
4. **Pause and Shutdown:** Determine global pause only in `gateway_state`, block new dispatches and timers, cancel ongoing calls and cancel pending confirmations. AP-2.4 commits `paused` and an incremented `pause_epoch` in one immediate transaction, then calls registered `PauseHook`s without holding database locks; `TurnControlRegistry` schedules each registered abort event thread-safely, prunes closed-loop registrations without blocking live turns, and attempts every delivery before raising other errors. Hook failures are collected as type-only `pause_hook_failed:<ExceptionType>` warnings after all hooks ran; the CLI prints those warnings and still reports the durable pause accurately. Resume clears only `paused`, never the epoch or aborted events. Unknown pause values/epochs fail with `pause_state_conflict`. Status, local repair, and authorized recovery remain possible. Close entrances before controlled restart, secure checkpoints, and terminate workers within the grace period. Mark unexplained work. No second generation with unconfirmed termination. Restart does not lift a pause.
5. **Diagnosis and updates:** Doctor checks by default read-only configuration, storage space, SQLite integrity, FTS5, rights, sandbox, missing bindings and orphaned jobs. Separate error codes and redacted JSON output. Repair only after explicit plan, confirmation and pre-backup. Retaining damaged data and WAL. No self-authorized package installation. Checking origin and version before updates, rehearsing migration on a copy, verifying backup and switching only after successful readiness. Doctor performs no automatic schema migration; authorized gateway startup uses only the central register above.
6. **Lock, boot, and recovery (AP-2.6):** Generate `boot-<uuid4>` and hold a nonblocking exclusive Linux `flock` on the stable `gateway.lock` before user-data writes. Open with `O_NOFOLLOW`; require a regular single-link file owned by the current effective UID with mode `0600`, an unchanged inode, and a non-inheritable FD. Principal binding uses the real OS UID; the accepted deployment is non-setuid, and any divergent real/effective UID deployment requires a new identity review. Never unlink or replace the lock file. Immediately after flock, write redacted JSON `{boot_id,pid,started_at}` with truncate, complete writes, and fsync. A legacy numeric PID lock blocks while its PID is alive; a provably dead PID can be replaced with a `stale_lock_recovered` event. Empty, oversized, or corrupt existing metadata reports `lock:metadata_conflict`; PID reuse remains a documented residual risk. Metadata may describe an attempted boot before DB registration, while `gateway_boots` remains canonical.

   Run migrations and exact local-owner verification before boot/recovery writes. Register the current boot with `clean_shutdown=0`; controlled stop and startup failure finish it before storage close and flock release. Crash rows remain `ended_at=NULL, clean_shutdown=0`. Recovery runs in one immediate transaction with lock re-checks: only unstarted queue rows from proven dead boots are requeued; started dispatches become `failed/outcome_unknown`; their open turns become `failed/boot_lost`. Queue terminal states are `done`/`failed`/`discarded`. Unclear owners remain untouched, set `recovery_pending=1`, and block readiness. Recovery is idempotent and never automatically replays uncertain effects. `begin_turn` persists a validated boot ID; `None` remains only for older primitive callers, and the AP-2.7 runner must supply a real boot. Legacy claim re-verifies current UID, exact owner, role/channel, and held lock before and inside its claim transaction.

   **AP-2.5 waiver-limited development; corrected authorized validation passed (168 passed, 50 subtests) and independent turn 8 accepted that limited evidence scope only:** `status`/`diagnose` call `diagnose_readonly()` directly and never call `start()`. Offline diagnosis takes a shared flock on the existing lock and copies only validated DB/WAL files; online diagnosis requires live lock metadata, live WAL and SHM, the exact local owner, and SQLite backup. Only a disjoint private copy is opened with `mode=ro` and `query_only=ON`, with dirfd/no-follow validation and opened-inode revalidation. Missing DB returns `uninitialized` without creation; missing/pending transition returns `transition_pending`; unsafe or inconsistent sources fail closed. `pause`/`resume` still use full bootstrap. Active same-UID swap-restore resistance and production real-UID isolation remain DEFERRED. Automatic crash restart is required after valid metadata; the owner explicitly accepted that an ambiguous empty/corrupt pre-metadata file remains fail closed for operator clarification.

   **AP-2.7 component candidate; independent turn 11 BLOCKING on boot generation and pause fencing; repair approval required:** principal-scoped queue submission/claim/completion uses typed immediate Storage transactions, active-boot and running-session exclusion, and atomic `record_turn` queue completion. Normal depth is configurable through `[gateway.queue] max_depth`; control work is globally oldest-first and depth-exempt, with principal-scope rate enforcement still open. Pause invalidates queued normal work in the pause transaction and running turns abort through registered controls. `queue_depths` appears in online and read-only diagnosis without changing the AP-2.5 no-original-write contract. Live bootstrap/CLI dispatch, production isolation, joint AP-2.3B/AP-2.8, and full CI remain open.

   **AP-2.6B status (owner decision 2026-12-28): not accepted; dedicated-worker redesign required.** The canonical decision and evidence are in [the storage-boundary ADR](first_build/ap-02-06b-storage-boundary.md). The owner retained the literal no-outside-root-modification and fail-closed-before-`_migrate()` guarantee, withdrew the earlier residual approval, and selected a dedicated storage worker with a distinct OS UID that exclusively owns the mode-`0700` data root. The gateway must not open the mutable database or sidecars directly; typed Unix-socket IPC uses exact `SO_PEERCRED` peer-UID checks in both directions, and the worker migrates before accepting commands. Missing or ambiguous isolation fails closed with `storage:isolation_unavailable`, never with an in-process SQLite fallback. The experimental proc-fd/post-check design was disproved by main-agent pathname-reopen and active swap-restore probes. Production AP-2.6B and production Storage/IPC migration remain unproven and DEFERRED by owner waiver. Owner decision 14 permits only separately approved AP-2.5 → AP-2.7 development on disposable synthetic same-UID roots; joint AP-2.3B/AP-2.8, production cutover, and Phase 2 closure remain blocked. The authorized handshake spike has no production storage wiring and is not a two-UID proof. The [2026-12-29 r4 launcher checkpoint](first_build/ap-02-06b-storage-boundary.md#r4-launcher-development-checkpoint-2026-12-29) adds only an unwired development entry point that rejects preloaded SQLite modules and completes pinned runtime/temp preparation before the first SQLite import; independent review 3 accepted only the previous development-scope bytes; a later owner-authorized static post-accept process revalidation is unexecuted and received only limited static-review ACCEPT for the exact digests recorded in the ADR, and every execution and production gate remains open. The experimental config policy still requires manual owner-verified `0700` migration for pre-AP-2.6B `0755` config parents and data roots; no automatic chmod is performed.

#### Planned maintenance path

The [operations plan](first_build/tooling.md) specifies local installation and maintenance. Verify releases against an independently provisioned trust anchor. The service manager runs preinstalled foreground processes. Keep the installation-wide OS lock at a stable path across updates. Use boot ID and PID for diagnostics. A running gateway handles pause and resume through its authenticated owner. Commit acceptance, deduplication, queue and channel cursor together. Never automatically repeat an uncertain dispatch. Share one budget per owner, agent and local night across both occurrences of a repeated autumn hour.

Doctor examines the original data read-only. Deep checks use a consistent private copy including WAL content and compare FTS entries with source text. Require exclusive access, local confirmation and a verified backup before repairs or updates. Switch code and data generations together. Keep the journal and revocation state outside the replaceable data. Never roll back data automatically after possible dispatch.

### 14.2 Backup and recovery

Quiesce writes through the responsible components. Use the SQLite backup interface. Copying a live database alone can miss WAL changes. Include canonical Markdown, skills, configuration references, ledgers, revocation markers, checkpoints and job states in a versioned manifest with sizes and checksums. Rebuild derived indexes. Exclude secrets, session keys, active grants, temporary files and browser profiles. Encrypt confidential archives with established libraries and manage keys separately. Never upload automatically.

Restore into a fresh private directory with networking disabled. Reject absolute paths, traversal, links, duplicate targets, incompatible versions and corrupt archives. Verify integrity, deletions, revocations, recent charges and external side effects against current state. Block uncertain work. Never redeliver old messages or revive grants. Switch only after a successful dry run and explicit confirmation with the gateway stopped. Preserve the previous state until acceptance. Reauthorize integrations before activation.

## 15. Sources

### Operational comparison

Status 27.12.2026. The assignments name concept sources. The concrete limits and acceptance criteria are BloodClaw decisions.

| Basis | Adoption and demarcation |
|---|---|
| OpenClaw [Doctor](https://docs.openclaw.ai/cli/doctor), [Backup](https://docs.openclaw.ai/cli/backup), [Health](https://docs.openclaw.ai/cli/health) | §14 Separate diagnosis, repair and verified recovery. No unsolicited repair. |
| OpenClaw [Agent routing](https://docs.openclaw.ai/concepts/multi-agent) and [Heartbeat](https://docs.openclaw.ai/gateway/heartbeat) | §4 explicitly binds accounts. §10.2 uses the existing scheduler for regular audits. |
| Hermes [Checkpoints](https://hermesagent.com/docs/user-guide/checkpoints-and-rollback), [documents](https://hermesagent.com/docs/user-guide/features/document-extraction) and [Browser](https://hermesagent.com/docs/user-guide/features/browser) | §4 separates file withdrawal, extraction and browser. No automatic installation of converters, no private browser profiles. |
| Hermes [Events](https://hermesagent.com/docs/user-guide/features/hooks) and [Webhooks](https://hermesagent.com/docs/user-guide/messaging/webhooks) | §10.2 binds events to existing SOPs and restricts observers to isolated processing. |
| ZeroClaw [service operation](https://github.com/zeroclaw-labs/zeroclaw/blob/6c6bc65d80f51eeb5904c0ce7960768d73d7013a/docs/book/src/ops/service.md), [identity](https://github.com/zeroclaw-labs/zeroclaw/blob/6c6bc65d80f51eeb5904c0ce7960768d73d7013a/docs/book/src/security/authentication.md) and [Gateway](https://github.com/zeroclaw-labs/zeroclaw/blob/6c6bc65d80f51eeb5904c0ce7960768d73d7013a/docs/book/src/gateway/api.md) | §§4 and 14 take over the separation of process generations, object-bound access checking and stable diagnostic codes. Never expose a public administration or discovery endpoint. |

**Hermes Agent:**
- Memory: https://hermesagent.com/docs/user-guide/features/memory
- Skills: https://hermesagent.com/docs/user-guide/features/skills
- Curator: https://hermesagent.com/docs/user-guide/features/curator
- Session/Session Search: https://hermesagent.com/docs/user-guide/sessions

**OpenClaw:**
- Memory Architecture: https://docs.openclaw.ai/concepts/memory-architecture
- Memory Overview: https://docs.openclaw.ai/concepts/memory
- Thinking Levels: https://docs.openclaw.ai/tools/thinking
- Skills: https://docs.openclaw.ai/tools/skills
- Skill Workshop: https://docs.openclaw.ai/tools/skill-workshop
- Self-learning: https://docs.openclaw.ai/tools/self-learning
- Why OpenClaw: https://docs.openclaw.ai/start/why-openclaw
- Trust Boundary: https://docs.openclaw.ai/start/why-openclaw/the-trust-boundary
- Dreaming (archive v2026.12.15): https://github.com/openclaw/openclaw/blob/v2026.12.15/docs/concepts/dreaming.md

**0x1337Claw (Concept Source, Commit `a17e8c804`):**
- Repository: https://github.com/pierelucas/0x1337Claw
- `AGENTS.md`
- `docs/book/src/security/{model,autonomy,sandboxing,tool-receipts,authentication}.md`
- `docs/book/src/architecture/{background-work-lifecycle,tool-execution-lifecycle,memory-payload-lifecycle,provider-routing-lifecycle,provider-capabilities,config-lifecycle}.md`
- `docs/book/src/architecture/decisions/ADR-008-goal-mode-control-plane-and-usage-accounting.md`
- `docs/book/src/ops/{cost-tracking,observability,eval-harness}.md`
- `docs/book/src/contributing/{testing,user-boundary-proof,privacy,agent-guidelines}.md`
- `docs/book/src/agents/{delegation,history-management,filesystem,scheduled-jobs}.md`
- `docs/book/src/sop/{how-it-works,syntax,decision-models}.md`
- `docs/book/src/tools/{mcp,relationship-memory,python-skills}.md`
- `BUILD_PLAN_SKILL_LEARNING_DREAMING.md`, `BUILD_PLAN_DREAMING_COMPLETION.md`
