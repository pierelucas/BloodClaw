# DESIGN.md - BloodClaw

> **Target specification.** See the [README](README.md) for the current prototype and runnable examples. Features described here may still be planned.

## 1. Product overview

BloodClaw is an always-on **Python** agent that learns from authorized tasks and maintains its memory and skills. OpenClaw informs continuous operation, Dreaming and harness modes. Hermes Agent informs skill learning and maintenance. 0x1337Claw provides concepts for security, autonomy, approvals, jobs, budgets, observability, evidence and evaluation without a runtime dependency. **Idle Dreaming** handles small tasks between conversations. **Night Dreaming** consolidates knowledge overnight.

Guiding principles:

- **Always available:** The agent runs permanently and survives restarts.
- **Learn automatically:** Memory and skills get better without manual care.
- **Transparency.** Show decisions, model roles, memory sources, skill versions, changes from Dreaming, tool receipts and costs.
- **Security.** Separate the trusted control plane from isolated execution. Enforce policy in code, preserve input provenance and fail closed at every layer.
- **Control.** Make autonomy and approvals explicit. Require opt-in for the web UI, Uncensored, MCP, plugins and relationship memory. Make autonomous changes reviewable and reversible.
- **Quiet operation.** Budget idle and overnight tasks strictly. Never block conversation. Interrupt background work immediately when the user returns.
- **Cost awareness.** Track tokens and cost per call. Check budgets before dispatch and show unpriced usage.

**Deployment.** Use a native service or separate gateway and worker containers in Kiri. Keep approval rules, budgets and data formats identical across both targets (ARCHITECTURE.md §14).

## 2. Interfaces

### Terminal UI (mandatory)
- Local control and observation of the always-on agent via the same gateway.
- Chat and sessions including session search (Discovery, Scroll, Browse), history view with visible trim breadcrumb and compaction status.
- Status: active model roles, requested vs. actually serving provider/model, stored and effective thinking mode, fallbacks, uncensored status, autonomy level, active budget.
- Memory view: Core (`MEMORY.md`, `USER.md`), daily notes, origin, pending write accesses, deletion/`forget`, optional relationship memory graph.
- Skill library: index, content, reference files, drafts, pending approvals, history, diff, restore, pin/lock.
- Security & Approvals: Autonomy profile, pending/rejected/expired approvals, approval history, OTP request, policy/sandbox blocking with reason.
- Background work: Cron jobs, SOP runs, delegations/subagents and goals with status, owner, last run, next date, errors and cancellation.
- Costs & Budgets: daily/monthly consumption, remaining budget, `unpriced_tokens`, breakdown by agent/job/task/role, advance warnings.
- Dreaming View: Status of Idle Dreaming (active/inactive, last unit, budget, next cooldown) and Night Dreaming (schedule, phases, candidates, Dream Diary `DREAMS.md`, promotion/rejection explanations).
- Curator View: Usage Metrics, `stale`/`archived`, Ledger, Snapshots, Dry Run.
- Logs and audit events (filtered by `trace_id`, Category, Agent/Task, Severity); thought mode and model roles can be switched as permitted.

### Web UI (optional)
- Default **deactivated** and only turn on via configuration.
- Provides chat, sessions, status, memory overview, skills/workshop, dreaming journal, security/approvals, background work, costs, MCP manager, GitHub and settings.
- Activation requires authentication and secure access restriction; no unprotected public accessibility; binding default loopback.
- Without activation, no web UI endpoints are created. Separately activated channel webhooks provide only the required callback routes.
- Changes to model, thinking mode, autonomy, secrets or ongoing tasks are only allowed with a suitable role (principal/grants).

### Initial establishment and operation

`bloodclaw onboard` guides the operator through local storage, isolation, ownership, agent profile, model, budget and an optional channel. Preview changes and missing prerequisites before saving. On repeat, show redacted values and preserve user files. Use synthetic input for the first local smoke test without a paid provider.

Under **Operation** TUI and activated Web UI show service status, readiness, pending orders, oldest waiting time, integration errors and last checked backup. The detail view lists each problem’s impact, error code, and next safe step. A global pause remains visible until the explicit resumption. Status and termination remain operable when the queue is full.

| Local CLI | Behaviour |
|---|---|
| `bloodclaw install --target native`, `bloodclaw install --target kiri` | Install a tested bundle natively or prepare Kiri handover. `--dry-run` shows the plan. |
| `bloodclaw service status/start/stop/restart` | One service action each. Natively address the service manager. See Kiri status and operator guidance, never tie a runtime socket into the gateway. |
| `bloodclaw health --json` | Exit 0 on standby, 1 on restricted operation, 2 on blocked start or unreachable gateway. |
| `bloodclaw doctor [--deep] [--json]`, `bloodclaw doctor --fix [--dry-run]` | Only check or offer repair plan with consequences, backup and confirmation, no automatic change to permissions or accounts. |
| `bloodclaw backup create`, `verify <archive>`, `restore <archive> --dry-run` | Create, test or sample backup in isolation. All subcommands begin with `bloodclaw backup`. Without a dry run, local confirmation is required before switching. |
| `bloodclaw update check` | Check version and compatibility. Installation requires a separate operator order. |
| `bloodclaw update status`, `bloodclaw update --dry-run --version <Version>`, `bloodclaw update apply --version <Version>` | Display local status, check change or apply the specified version after confirmation. |

The [tooling plan](first_build/tooling.md) covers bootstrapping without an installed CLI. Leave `ops.update.source` unset to prevent external version checks. Diagnostics and previews must leave operational data unchanged.

### Profiles and Private Sessions

Set up profiles separately under **Agents**, check channel binding in advance with synthetic input and explain the selected destination. Show source and destination scope and shared summary before transfer between profiles. Do not forward a message to a standard agent if there is a conflicting assignment.

**Incognito** starts its own empty dialogue. The normal session remains unchanged. A permanently visible hint explains the lack of resumption, learning off, remaining cost booking and the storage limit of external providers. Incognito is only available on private local or secure web interfaces. Quit discards the temporary context. It doesn't delete already saved conversations.

### Files and browsers

For project changes, the interface shows the affected paths and a diff. Before rollback, see per file what is recoverable and which subsequent changes cause a conflict. Chat undo, skill rollback, file checkpoint and full restore are separate actions.

For attachments, display file type, scope, processed pages and omitted areas. Visibly identify missing OCR for image-based pages. The optional browser view shows the shared domain, the active tab, and the next action. Users can stop or take over the login privately. During the takeover, automatic input, screen recording and model access are locked.

## 3. Channels

### Telegram

**Entry and navigation.** Register the native menu per bot and language with `setMyCommands` at start. Order by optional, already registered local entries is `/new`, `/stop`, `/status`, `/model`, `/skill`, `/commands`, `/help`. In case of registration error diagnosis and limited retry, text input remains usable. `/start` only offers pairing to unknowns. Authorized users see the active agent, session title, and quick accesses, and publicly visible menus don't contain private skill names.

- `/commands` shows searchable categories with Back, On and Close. `/model` leads to paginated models via providers, marks the selection and confirms the model selection for the current session. `/skill` offers search and selection, `/skills` additionally management. Without buttons, offer numbered text lists and equivalent commands.
- In groups, by default, only respond to mention, addressed command, or response to the bot. Check group, theme and sender authorization separately. Answers remain in the original topic, even after restart. No dodge delivery to the main chat. Private processing via a new authorized DM dialog without forwarding confidential content.
- Show a typing indicator and an editable preview with a Stop button. Support `off`, `partial` (default), `block` and `progress`. With `off`, send only the final reply and keep `/stop` available. Confirm cancellation and remove the button. On edit failure fall back once to the final message. Render Markdown as safe Telegram HTML. Split long output at paragraph boundaries, closing and reopening code blocks. Use plain text on formatting errors.
- Show an approval card with tool, risk, abbreviated arguments, expiry and actions. Update the card and remove buttons after a decision or timeout. When buttons are unavailable, accept only bound approval commands from an authorized interactive route.

- Receive and respond to messages; session allocation per chat/thread.
- Understand voice and audio messages via `STT`, and optionally output responses via `TTS`.
- Unknown senders are approved via pairing or allowlist; group messages and topics are considered untrusted until sender or allowlist. Group/Thread are explicitly allowedlisted.
- Tool approvals are obtained in the triggering chat with inline buttons (Approve/Deny/Always, if allowed); preview arguments are shortened to `approval_preview_chars`.

### Signal
- Receive and respond to messages; session allocation per contact/group.
- Understand voice and audio messages via `STT`, and optionally output responses via `TTS`.
- Unknown contacts are approved via pairing or allowlist; group messages are considered untrusted until sender or sender is sent. The group is explicitly allowed.
- Tool approvals are obtained in the triggering chat via token response (`<token> approve|deny|always`); an unanswered or undeliverable prompt is considered a rejection.

### WhatsApp

Set up through the official Business Platform. Respond to direct messages and shared media in the existing conversation. Check pre-shipped message windows and template requirements. If a permissible template is missing, block delivery and show reason. No personal WhatsApp web login.

### Slack

Connect one app installation per workspace. Support direct messages and mentions in shared channels. Respond in the original thread. Use interactive buttons for actions. In shared channels, authorize external members separately.

### Discord

Authorize the bot per server and channel. Support direct messages, mentions, threads, and native slash commands. Without access to free message texts, only offer available interactions. Receive responses with delayed processing and then complete them in the same context. No unwanted roles or mass mentions.

### XMPP

Own account and allowed contacts or Configure conference rooms. Treat direct chat and addressed room contributions separately. For clients that evaluate slash inputs themselves, offer the text prefix `!bc `. Anonymous room participants may not grant approvals.

### Matrix

Set up home server and dedicated device. Support direct messages, rooms and threads. Join only after explicit approval. Respond in encrypted rooms only with functional end-to-end encryption and verified device trust. Report missing keys visibly, never avoid unencrypted.

### Threema

Set up Dedicated Threema Gateway ID in end-to-end mode. Allow direct messages and supported media. If the receiver key is changed, lock until the check is repeated. Visibly report missing delivery credits. No automatic delivery via other channels.

### Email via IMAP

Select account, TLS server, authentication reference, and folder. By default, only read new emails and deploy them in a separate mailbox view. Quarantine unknown senders. Only send explicitly permitted content for summaries or draft responses to shared models. Email is not an interactive approval surface. IMAP alone is sufficient for reading.

Activate and check SMTP delivery separately. Confirm draft with sender, An, CC, BCC, Subject, Message and attachments on an authorized interactive interface before each delivery. Highlight different Reply-To. Without SMTP, the draft remains local. In the mailbox, nothing is automatically deleted, moved or marked as read.

### Common channel management

In TUI and enabled Web UI under **Settings → Channels** Add, check, activate, pause and remove accounts. Status shows connection, last synchronization, available functions, delivery error and next attempt. Check reception and delivery separately. Test messages only after explicit confirmation. Pause stops reception, delivery and reconnection. Show open orders and pending messages before removal.

For Telegram, Slack and Discord bound buttons, for Signal, WhatsApp, XMPP, Matrix and Threema offer one-time token responses in authorized private chats. If a secure interactive response option is missing, only allow an explicit Approver route, otherwise reject it. Group authorization does not replace personal permission.

All channels use the same agent core. A conversation can be started in the TUI and continued via a channel if sessions are linked. Outgoing channel responses pass through the leak detector, which edits access data before delivery. Approvals can be routed to another channel/receiver via an explicitly configured Approver route (details Section 6); no accessible Approver is rejected. Background learning notifications in channels are off by default and optionally activatable.

## 4. Model roles and selection

| Role | UX task |
|---|---|
| **Primary** | Standard answers and tasks. |
| **Fallback** | Shows the ordered replacement list for primary and the actual candidate used. |
| **Utility** | Supporting tasks such as summarizing, reformatting and review and curation. |
| **Embedding** | Semantic Search in Memory and Skills. |
| **Decision** | Recommend classifications and routing without granting permission. |
| **Uncensored** | Only active after `/uc` or `/uncensored` in the session. |
| **STT** | Speech to text. |
| **TTS** | Text to speech. |

**Uncensored behavior:**
- Standard state: **off**.
- `/uc` or `/uncensored` turns the role on or off for the current session.
- The active state is clearly displayed in TUI and optional Web UI and noted in the audit log.
- New sessions start again in the standard state (off).
- Uncensored does not bypass any tool, policy or security boundaries.

**Provider routing and transparency:**
- Providers are configured as profiles with model, declared capabilities (tools, vision, reasoning levels, streaming, context windows, embeddings), limits and credentials reference. Undeclared/incompatible skills are not accepted.
- Each model role uses an ordered fallback chain and a fallback is visibly marked as such in the status and in logs; the requested and actually operating provider/model appears separately.
- Cancelled calls are never repeated; after visible output or tool calls are executed, no request is sent again. Errors are handled by class (auth, rate limit, timeout, context overflow, provider/policy error).
- Context budget and trims are based on the actually selected provider / model; if a request does not fit into the context window despite trims, it fails before the dispatch with a clear message.
- Named additional routes (e.g. `light`) are explicitly declared; a model change to them requires the approval of the agent profile. Subagents can optionally run on a declared route, but remain in the identity, policy and memory-allowlist of the parent run.

### 4.1 Model management

In TUI and activated Web UI under **Settings → Models**. The CLI offers `bloodclaw models list`, `status`, `scan` and `test` with the same permissions. The catalogue from ARCHITECTURE.md §5 is the common source.

1. **Add provider.** Select template or own endpoint, set region, rate, protocol and authentication. Select an existing Secret reference or create locally. More profiles of the same service are possible. A connected GitHub app or an existing CLI login does not activate a model.
2. **Find models.** Browse profiles, model IDs and aliases. Filter by role, local/API, context, price, tools, vision, thinking, streaming and availability. Configured, not yet tested and locked models with cause distinguish. Allow manual IDs. View the latest update and cost of an optional test call.
3. **Use as a role.** View all compatible roles and utilities for each model. Set first model and ordered replacement list. View choice origin, data destination, expected costs and incompatible features before saving. Changes to Session, Agent or global standard limit. Separate reset per level with preview of the effective route afterwards.
4. **Local models.** Import or confirm model folders. View size, license, test result, runtime, CPU/GPU, memory requirements and state. Load, test, unload and remove dependent roles after testing. Per role can enforce purely local operation without network.
5. **Status.** Selected and actually used model, provider profile, duration, data destination, reason and duration of the last fallback, quota as far as known and display costs. Account identities and keys remain hidden. When switching to the external service, name the data types affected.

**In the chat**, the selection leads from role to provider to paginated models. Telegram offers Back, Next, Status and Default. Without buttons, the same process works via text. Model names and aliases remain unique when catalog changes. An old selection card must not activate a changed assignment. New sessions adopt the agent standard. Changing the chat model leaves special roles and web search unchanged.

### 4.2 Independent local and remote models

Example of a laptop with an external chat model and locally processed support tasks. The combination is freely selectable and not an installation standard.

| Task | Example selection | Optional alternative |
|---|---|---|
| Primary | OpenCode Go with a shared chat model | DeepSeek API as an explicit fallback |
| Decision | Quantized ONNX classifier on CPU | API model with fixed output scheme |
| Embedding | Local multilingual ONNX encoder | DeepInfra with its own compatible index |
| SKD | Local Whisper Model | Explicitly allowed transcription API |
| TTS | Local Piper voice | Approved ElevenLabs voice |

The input of a voice message can be locally transcribed, while the text is then sent to an external chat model. The interface shows both data paths separately. For fully local operation, chat, ancillary tasks and fallbacks must also be locally bound. When the TTS is switched off, the text response is retained.

## 5. Thinking modes

| Mode | Expected behaviour |
|---|---|
| **Off** | Answer immediately, no additional thinking effort, as far as model/route allow. |
| **Low** | Short thought, quick response, low budget. |
| **Moderate** | Balanced default setting for most tasks. |
| **High** | More thorough planning and testing of complex tasks. |
| **Max** | Maximum care, more checking steps and a higher time/cost budget. |
| **Ultra** | Harness mode as with OpenClaw: highest supported effort plus plan/execution/verification loop and optional sub-agent orchestration. |

**Behavior and precedence:**
- The mode is selected per message (inline directive) or per session and displayed in the interface.
- Resolution order: Inline directive → Session override → Agent default → Model default → Global default → Provider fallback.
- An explicitly requested, unsupported level is rejected with a clear message; an inherited/stored level is limited to the next supported level.
- A model change retains the stored preference; the effective level is chosen to match the new model. In the event of a deviation, `/status` shows both stages.
- `Ultra` does not grant any additional tools or rights; it does not make non-reasoning models into reasoning models.
- Higher modes must not use resources unnecessarily for simple tasks; the agent may be economical within the chosen mode.

## 6. Autonomy, approvals and security

### 6.1 Autonomy levels (risk profiles)

Each agent uses a named risk profile:

| Stage | What the agent is allowed | Typical use |
|---|---|---|
| **`readonly`** | Only observational tools with no side effect: Read/list files, memory/web search, `http GET`, time. Write/shell/mutating actions are rejected. | Public Q&A, analysis, testing of a new tool configuration |
| **`supervised`** (default) | Low-risk (read, search, GET) runs automatically; medium-risk (`file_write` in the workspace, shell with allowed commands, `http POST` on allowed domains) asks the operator; high-risk (unknown/forbidden commands, writing outside the workspace, destructive patterns) is blocked. | Normal operation |
| **`full`** | Tools not covered by `always_ask` run without prompting. `always_ask`, `forbidden_paths`, `forbidden_commands` and the sandbox remain in force. | Trustworthy local development/SOP runs |

**Per-tool overrides:**
- `auto_approve`: Tools that run without prompting (also unsupervised).
- `always_ask` requires approval on every call. `always_ask` overrides `full`, `auto_approve` and session-wide “Always” grants. `"*"` requires approval for all tools.
- `excluded_tools`: Tools that are not offered to the model on this surface at all. A per-channel `excluded_tools` applies only to this surface, also under `full`, and is inherited to channel-started delegations/subagents; work that cannot bear the exclusion is rejected there (unless explicitly allowed).
- `allowed_tools`/`deny_all_tools` can further narrow the tool surfaces.

### 6.2 Requesting approval

- By default, a approval request appears in the triggering chat (Telegram buttons, signal tokens, TUI dialogue, optional web UI) with shortened argument preview (`approval_preview_chars`, standard 80, max. 500).
- If `approval_route` sets `approver_channel` and `approver_recipient`, ask only that route. Never fall back to the originating channel.
- **Timeout = rejection** (default 120 s). In the event of missing or unreachable approver or non-interactive destination route, it is rejected. No automatic return to the source channel.
- **Unattended runs** (Cron, Heartbeat, Headless-SOP, Subagents/Delegation, Idle/Night Dreaming, Learning Jobs) never give themselves approvals: what is not automatically allowed is rejected before execution. Only supervised delegation may use the destination route. Session grants are not inherited.
- Blocks, rejections and timeouts are returned to the model as tool errors with understandable reason and made visible in TUI/Log; they are not tool receipts.

### 6.3 Path, shell, sandbox and network rules (user visible)

- The agent works by default only in the workspace (`workspace_only = true`) plus explicitly allowed `allowed_roots`. Certain system and credential paths (e.g., `~/.ssh`, `~/.gnupg`, `~/.aws`, `~/.config`) are always locked; the most specific path hit wins, bans win on tie, symlinks are resolved before checking.
- Shell commands must fit the Allowlist (strict, if not empty), must not be on the prohibition list and must fit the validator. Inline interpreter execution (`python -c`, `node -e`, etc.) is blocked; scripts must be reviewable files.
- The tool process gets a minimal environment; secret variables are never automatically passed through.
- By default, the tool runs in a separate OS environment (own user/container, e.g. Bubblewrap/Systemd service); optional sandbox backends (Landlock, Firejail, Bubblewrap, Seatbelt) are defense-in-depth. The call is rejected instead of executed unsandboxed.
- Network access is off by default; allowed domains come from allowlists, private/link local/metadata destinations are blocked unless expressly allowed.

### 6.4 Additional protection gates and evidence

- **OTP-Gating:** For selected actions, a short-lived one-time code can be requested (rate-limited, non-reusable, fail closed).
- **Prompt injection guard:** Checks model outputs for known injection patterns before tool calls and blocks/escalates suspicious calls.
- **Leak-Detector:** Checks outgoing channel responses for access data (deterministic patterns, optional high-entropy heuristics with `sensitivity`) and edits before delivery.
- **Tool receipts.** Attach an optional HMAC-SHA256 receipt with an ephemeral in-memory key only after successful execution. It helps identify fabricated claims but cannot grant approval, replace verification or serve as an audit log or durable proof.
- **Device/Pairing Guard:** Channel pairing and optional device pairing protect against stolen access data.

### 6.5 Devices via SSH

Under **Settings → Devices → Add SSH Device**, the operator selects aliases, destination, account and existing key reference. It shows separately whether the host is verified, whether login is possible and whether the isolated worker is ready for use. A normal SSH target without a worker remains locked for tools.

- **If necessary**, the device saves over restarts. **Permanently connected** also keeps the transport active and connects again after network outages. **Trace** also deactivates the automatic restart. **Remove** shows dependent jobs and asks before deletion. Affected jobs remain blocked until they are explicitly reassigned.
- The device view shows aliases, mode, connection state, last successful check, next attempt, and redacted blocking reason. Device management and host key change remain local.
- **One-time selection:** In private chat, `/devices` opens a filtered list. In the TUI, the alias is inserted as an editable target. Telegram shows a preview after selection with goal, task, send and cancel. Without buttons, `/devices use <alias> <task>` works. Termination, expiration or change of session discard the selection. A modified selection must be re-validated. No transfer to the next message.
- Example with the alias `labor` and the task "Show the free space". The approval card identifies the target, operation, work directory and risk. The result indicates the device actually used. If unreachable, there is an error message. The local workspace and chat presets remain unchanged.

### 6.6 Secret Manager

**Settings → Secrets** in the local TUI shows only authorized handles, type, memory, consumer, validity, last check and need for rotation. Actions are creating, connecting reference, testing, rotating, locking and removing. Enter only in the protected local dialog without echo, history or plaintext preview or directly at the external provider. No displaying or copying stored values.

Display devices, channels and providers affected by rotation or lock before rotation. After blocking, indicate local effect and confirmation of the external revocation separately. When the memory is blocked, it can lead to unblocking at the operator device in a targeted manner. Chat, Telegram and Signal never ask for access data. Intercept and request rotation of misguided inputs before session storage and model call.

### 6.7 Web search and page access

In **Settings → Web search**, configure and test profiles for Tavily, Parallel, Brave, Context.dev and DeepSeek. Choose a primary provider and an optional fallback. No provider is preselected. Only an authorized configuration change updates the defaults. In **Secrets**, bind a native reference or optional Bitwarden item ID per profile. For locked bindings show local recovery instructions. Never request keys in chat.

In the TUI, authorized interactive chats and optional web UI, `/search` lists every configured profile available to the sender, including unavailable profiles, with type, status, defaults, current role and cooldown. Hide secret details. Support buttons and text. Keep Telegram’s short menu and provide a separate selection card for primary, fallback and default. Selection and reset make no search calls. Default removes both session overrides and follows future configuration changes. In shared chats require session management rights.

With Brave as primary and Tavily as fallback, `/search use parallel` selects Parallel for this session and retains Tavily. `/search fallback deepseek` replaces the fallback. `/search default` restores Brave and Tavily. Use `/search query Python asyncio` to search for sources and `/fetch https://example.com/` to retrieve an allowed page directly. Results and errors distinguish search, fetch and provider switches.

## 7. Automatic memory management

### 7.1 Tiers and storage

At the first private facility, the assistant asks for name, tone, emoji, and user preferences. Before saving, it shows the changes per file. Skip and resume later are possible. The Workspace view shows for each legitimate file purpose, load status, shortening and revision according to ARCHITECTURE.md §14. Persona adjustments apply from the next session. Private Core content appears exclusively in the main private context shared for it.


| Animals | File/Source | Behaviour |
|---|---|---|
| **Instructions** | `AGENTS.md` and others | Always valid rules; maintained by the operator |
| **Curated Core** | `USER.md`, `MEMORY.md` | Small, curated, loaded as Frozen snapshot at the beginning of the session |
| **Episodic** | `memory/YYYY-MM-DD.md`, session transcripts | Unlimited searchable; details and raw context |
| **Prospective** | Standing Intents, Cron Jobs | Become active at trigger/due |

- `USER.md` contains stable preferences as `Always`-/`Never`-/`Prefer` statements; old conflicting entries are replaced.
- `MEMORY.md` contains long-lasting facts and decisions, not transcripts.
- Daily notes record details; only long-lasting ones are moved to the core.
- Memory files are editable markdown files; the agent can maintain them via the memory tool (`add`, `patch`, `remove`).

### 7.2 Acquisition and writing
- After conversations and tasks, potentially relevant facts, preferences, decisions and experiences are automatically extracted.
- A silent memory flush runs before a compaction, which backs up important content in daily notes; a failure does not block the compaction.
- The core is frozen at the beginning of the session so that the prompt cache remains stable. Changes are stored immediately and are visible via tools, but in the system prompt only after a new session or compaction.
- `/new` sets a natural session limit: the updated core loads, the session becomes shorter and the learning loop of remembering, looking up and learning takes hold.
- **Configurable core limits.** Start with 2,200 characters for `MEMORY.md` and 1,375 for `USER.md`. Return an error if a write exceeds the budget. The agent must consolidate or remove entries explicitly. Never silently drop them.

### 7.3 Requests
- **Retrieve:** Session startup loads the core without a model call. Full text search works without a model. Active semantic search generates the query vector via the configured embedding route. Ranking uses relevance, age (half-life 30 days) and importance (1–10).
- **Trigger:** Core entries can carry trigger terms; matching entries are displayed as a hidden context, maximum three per turn.
- **Active lookup:** If the message refers to the past and the default search does not provide a strong hit, a deeper search runs before the answer (configurable `auto`/`always`/`off`).
- **Project reference:** Reminders are tagged with the current Git project and preferred in the search; `USER.md` and Standing Intents apply across projects.

### 7.4 Session Search
- Only persistent sessions in the authorized scope are searched by full text index. Incognito is excluded.
- The agent can search specifically (Discovery), scroll a site (Scroll) or browse through recent sessions (Browse).
- Returns contain real messages instead of LLM summaries; by default, user and assistant roles are searched, tool outputs only on request.
- The search is fast, with no model cost, and fills the gap between limited core and unlimited history.

### 7.5 Origin, trust and approval
- Each entry has a source: `owner`, `agent`, `untrusted` or `system`.
- `untrusted` (web, third-party content, tool/network output) and `system` (cron, heartbeat) are never automatically promoted to the curated core; text content cannot change the origin.
- Optional `memory.write_approval` checks write accesses from foreground and background runs.
- Users can see in TUI and optional Web UI what the agent remembers, corrects, deletes or removes by `forget`. `forget` also prevents forgotten sessions from being re-read, and disvalidates derived evidence and open learning jobs to these sources.
- Learning notifications (`off`/`on`/`verbose`) control whether and in how detail the agent informs about automatic memory/skill changes.
- Memory is not a policy mechanism: hard boundaries are enforced through roles, approvals and sandboxes.

### 7.6 Payload Limits and Relationship Memory
- Only an explicit memory write operation generates permanent memory. Tool results, file contents, media, logs, cost lines and history are not memory; stored payloads are limited and cutbacks are visible.
- **Relationship Memory (Knowledge Graph)** is an optional, standard disabled module for structured relationship knowledge (nodes and directed edges, e.g. workflows, roles, systems, capabilities). Capture only explicitly via the `knowledge` tool (`capture`, `relate`); activation never automatically imports conversations, files or channel data. Entries are agent-scoped, origin-marked and can be deleted via `forget`.
- Sessions, History and Long-Term Memory have separate owners: A session or tool dataset becomes Memory only through an explicit memory writing process (or authorized dreaming path).

### 7.7 Session History and Compaction
- **Whole turn retention:** Token budget and turn limit only cut entire user turns; tool call and tool result are never separated, the latest full turn remains at limit 0, leading system messages are preserved.
- **Visible shortening:** When trimming, a breadcrumb note appears in context (“past messages have been shortened”) and a `HistoryTrimmed` event with number of discarded messages, remaining turns and reason (budget or turn limit) in UI/Logs. Cutting is never silent.
- **Context budget:** The budget depends on the selected provider/model (`max_context_tokens`/`context_compact_ratio`, capped by the model capacity). If a request does not fit despite trimming, it fails before the dispatch with a clear message.
- **Summary compaction.** Optionally replace older turns with a token-limited, cancellable, metered summary. Count it as trimming and use it in place of the breadcrumb. On failure visibly trim whole turns.
- **`keep_tool_context_turns` (default 2):** Older tool outputs are only collapsed in the provider request by compact placeholders; the stored transcript remains complete and searchable.
- Before each compaction, the memory flush runs; `/new` loads the updated memory snapshot.

## 8. Skill learning and maintenance

### 8.1 Format and progressive disclosure

**Manual editor.** Open Skills → New or Edit in the TUI or optional web UI. In a private Telegram chat use `/skills create <slug>` or `/skills edit <slug>`. Collect description, instructions and optional references separately. Show the complete diff including removed files, validation notes and base version. Offer Save draft, Publish and Cancel. Cancellation leaves the active version unchanged. Drafts remain private and cannot run.

Keep IDs stable during editing. To rename a skill, copy it under a new ID and archive the previous version separately. Explicitly adopt third-party or bundled skills before editing or copy them to a private draft. Agents may only read locked skills. Never run scripts on save. Rollback shows a diff and publishes a new revision after review. Manual editing remains available when learning is disabled.

- Skills are directories with `SKILL.md` (YAML frontmatter + Markdown) and optional `references/`, `templates/`, `scripts/`, `assets/`.
- Use a unique `name` slug (1–63 lowercase letters, digits or hyphens) and a short `description` (target 160 characters, maximum 1,024 bytes).
- **Level 0:** Index of name, short description and location; only this index is in the prompt.
- **Stage 1:** `SKILL.md` is loaded as required.
- **Stage 2:** Individual reference file loaded as needed.
- So many skills remain token-efficient usable; support files cost nothing until they are needed.

### 8.2 When to Learn
- After complex tasks (indicative value 5+ tool calls), after dead ends with a found way out, after user corrections and in new workflows.
- **`/learn [source|focus]`:** creates or updates a skill of conversation, path, URL or notes. Large sources are built as a knowledge base skill with slim `SKILL.md` and thematic `references/` files; new `/learn` expands existing skills instead of creating duplicates.
- **Idle-Dreaming-Session-Review:** incrementally checks the idle conversation and saves what was not learned in the turn.
- **Curator (Night Dreaming, opt-in):** can consolidate overlapping agent-created skills into Umbrella skills.

### 8.3 Idle-dreaming session review
- The session review is a unit of the Idle Dreaming (section 9.1) and incrementally checks only the not yet reviewed delta of the current or most recent session since the last cursor.
- It becomes due after a threshold of model calls (starting value 10) and short idle (starting value 30 s); responses never wait for it.
- By default, it uses the `Utility` model with Thinking `Off`, has its own context and no chat response. If `Utility` is not available, it is skipped (no escalation to `Primary`).
- It must use only learning tools for memory and skills: no shell, no file-write access, no messages, no network.
- It changes at most one thing per unit; most runs do not change anything. The cursor is only updated after successful commit.
- Cron, Heartbeat, Hook, Subagent, Memory, and Incognito sessions, as well as faulty provider/prompt turns, will not be reviewed.
- New user work interrupts the unit immediately; uncommitted results are discarded. After rate limit errors, the idle dreaming pauses for 15 minutes, if repeated up to an hour.

### 8.4 Review Modes, Drafts and Undo
- **`auto`** applies idle session review changes. Undo through the change view, “undo” or `/learn undo <id>`. Show notices in the UI by default and keep them out of the channel.
- **`propose`:** The Idle Session Review stores complete drafts with justification; they are not loaded and not announced. Review via `/learn drafts`, `/learn drafts <skill>` or in the skill workshop view; maximum 50 drafts per agent. Automatic cleanup is off in this mode.
- **`off`:** Idle-dreaming session review and automatic cleanup are off; manual `/learn` remains possible.
- **Approval gate:** `skills.write_approval` stages every `skill_manage` write access (create, patch/edit, delete, write_file, remove_file); staged changes survive restarts and are approved or rejected by diff.
- **Versioning:** The last 10 versions are kept per skill, 500 history entries per agent. Restore saves the current copy first, so that an undo can be undone itself. New skills are archived instead of restores.

### 8.5 Lifecycle and Curator

| Condition/flag | Significance |
|---|---|
| **Candidate/Draft** | Proposed or posted change; not actively loaded |
| **Active** | Available for use and indexed |
| **Stale** | Longer unused, still usable; candidate for decommissioning |
| **Retired/archived** | No longer loaded automatically. Fully recoverable. |
| **Pinned** | Never retire or delete automatically. The agent may continue to improve the content. |
| **Locked** | Agent may not modify or delete the skill; read/run remains allowed; only operator cancels |

**Curator starting values (configurable):**
- Interval 7 days; maintenance runs are part of the Night Dreaming and run only in its night window. No curator run in Idle Dreaming and none during an active turn; if interrupted, checkpointing is done and resuming the next night.
- First run only after a full interval so that the operator can check the library.
- Move from `Active → Stale` after 14 days of inactivity and `Stale → Archived` after 30 days. Allow never-used skills a grace period through day 14.
- Pinned skills and cron-referenced skills are never automatically shut down.
- **No automatic blanking:** Archive is recoverable; TTL-Purge is explicitly opt-in.
- Only agent-created or adopted skills are curator-managed; handwritten, bundled, hub/third party and project-local skills remain untouched.
- **Use telemetry:** Views, patches, last use, origin, status, pin/lock.
- **LLM consolidation** is off by default and uses the `Utility` model. Before in-place changes, a snapshot of the library is created; a rollback is self-rollable.
- **Audit ledger:** Each mutation is logged with actor, action, evidence, and before/after hashes; single rollback restores the affected files and fails if there is no backup. Dry-Run shows planned changes without mutation.

### 8.6 Quality and safety
- Skills include lessons, no logs: no incident narratives, PR/issue numbers, data or chat quotes. rules that always apply are in `SKILL.md`; rare details in `references/`.
- Linter warns of incident log form, excessive reference growth (>60 files) and overlong body (~24k characters).
- **Unused skills.** Curator archives unused learned skills after 30 days. Operators can restore them.
- **Skill Diet:** `SKILL.md` over 12 KB, which is unchanged one day, is divided into `SKILL.md` + `references/` daily; a second model call checks that no rule was lost. In the event of failure, the skill remains unchanged.
- Files only in allowed subdirectories; no absolute paths, no path traversal, no symlinks; critical security findings such as secrets block.
- Skill scripts are reviewable files with a declared purpose and run under the agent's risk profile and sandbox; the execution environment does not receive secrets. Inline code in calls is blocked as in the shell policy.
- Third-party skills are untrusted and scanned before activation; agent-allowlists limit which skills an agent may use.

## 9. Dreaming

Dreaming is the automatic background maintenance of memory and skills. It is two-stage, inspired by OpenClaw (Night Dreaming; reference: last documented specification `v2026.12.15`):

- **Idle Dreaming** — small, always interruptible micro runs in real idle.
- **Night Dreaming** — the big consolidation run at night.

### 9.1 Idle Dreaming

**When it runs:**
- Only in real idle: no active user turn, no waiting message or task, no open approval, no ongoing job with higher priority and no active night-dreaming window.
- Session review is due after 10 model calls since the last review and 30 s idle.
- Memory/Skill microcare is due after 60 s of idle and cooldown (starting value 5 minutes).
- Any user activity (message, TUI input, voice, approval) immediately interrupts; the agent is available for tasks at any time.

**What it does — exactly one micro work per run:**
1. **Session Review:** only checks the not yet reviewed section of the current or most recent session for learnables (facts, preferences, decisions, skills improvements). At most, this results in a small change: a memory entry (daily note, or a small core patch if the owner is clear and budgeted) or a small skill patch/draft.
2. **Memory microcare:** a small patch on a daily note or core entry — e.g. merge duplicates, add trigger terms, repair broken source, condense formulation.
3. **Minor skill maintenance.** Apply one small `skill_manage` patch to a recently used or created unlocked skill. Fix a typo, clarify wording, repair a reference or move a short passage into a reference file.

Not in Idle Dreaming: Deep promotion, big consolidation, skill diet, archiving, deletion, curator runs, backfill of old sessions.

**Token savings and limits (starting values, configurable):**
- Before each unit, a model-free check checks whether work exists. If there is nothing to do or the budget is exhausted, **no model call** is made.
- Model is `Utility` with Thinking Mode `Off`; no escalation to `Primary`, no `Uncensored`. If `Utility` is not available, the unit is skipped.
- Allow at most 1–2 `Utility` calls per unit, about 4,000 input and 800 output tokens, with a 30-second soft and 60-second hard deadline.
- Limit activity to 10 units per hour, 60 units per day and 50,000 tokens per day.

**Interruptibility:**
- New user work immediately stops the run; ongoing model calls are cancelled cooperatively, late results are discarded.
- Each unit works in a staging buffer and is committed atomically only if the Preemption status remains unchanged. When interrupted, nothing is half-written; the review cursor stops and is only updated after successful commit.
- Background work does not hold any locks that block a user response; there are no long runs and no visible waiting time for the user.

**Security and Visibility:**
- Provenance, Approval and Undo rules apply: `untrusted`/`system` does not enter the Curated Core; locked skills are never changed; every change is versioned and rollable.
- Cron, Heartbeat, Hook, Subagent, Memory, and Incognito sessions, as well as faulty turns, are not reviewed.
- In the TUI, the Dreaming view shows whether Idle Dreaming is active, which unit was last running, how much budget was used and when the next unit is due.

### 9.2 Night Dreaming (overnight consolidation)

Night Dreaming is the large, night-planned consolidation. It covers the three phases **Light → REM → Deep**, executes due curator runs (consolidation, skill diet, cleanup) and processes sessions that have not been reviewed in everyday life (session backfill).

| Phase | What happens | Writing permanently? |
|---|---|---|
| **Light** | Recent short-term signals, daily notes and transcripts sort, deduplicate, stage candidates, collect amplification signals | No |
| **REM** | Reflecting themes and recurring ideas, generating summaries and REM signals | No |
| **Deep** | Evaluate candidates weighted, check thresholds, compare with `MEMORY.md`, promote | Yes, only `MEMORY.md` |

Process Night Dreaming in chunks with checkpoints. Resume from the last checkpoint the next night. Interrupt immediately on user activity.

### 9.3 Rating and Gates (Night Dreaming)

- Weight relevance at 0.30, frequency at 0.24, query diversity at 0.15, recency at 0.15, consolidation at 0.10 and conceptual richness at 0.06. Light and REM hits add a small freshness bonus.
- Minimum score, minimum number of recalls and minimum number of different queries must all be met.
- `untrusted` and `system` candidates are excluded before deep consolidation.
- Only interactive sessions are considered for transcript ingestion; cron, heartbeat, subagents and unknown sessions remain outside.
- Before writing, sources from live day files are rehydrated; deleted or obsolete snippets are skipped.
- A promotion receives references; existing entries are received within the loss limit (default max. 25 %) and the core budget is adhered to.
- The previous `MEMORY.md` is backed up before any change. If the model fails or the validation fails, an append-only fallback with visible degradation takes effect.

### 9.4 Dream Diary

- `DREAMS.md` summarizes light, REM and deep results of each night-dreaming sweep as a short narrative entry, even if nothing was promoted.
- The diary serves the human view and is not a promotional or search source; phase reports are not indexed.
- Missing model outputs create a local fallback entry.

### 9.5 Planning and Transparency

- Night Dreaming: Standard daily 03:00 in configured IANA time zone; a managed, deduplicated sweep; in the background with parallelism limit. Night Dreaming displaces Idle Dreaming. Planning uses a persistent local night ID: Non-existent springtimes are skipped, double autumn hours share a night and a budget, missed windows are not made up outside the window.
- Idle Dreaming: not rigidly planned, but idle-wheeled and event-driven.
- Users see the status of both levels in TUI and optional Web UI, idle budget and last unit, night candidates, promotional decisions and rejection reasons; Dry-Run/Preview is possible.
- Dreaming does not block dialogues and does not change critical data without backup and journaling.

### 9.6 Evidence and learning jobs

- Completed, Authorized Tasks Generate Redacted, deduplicated Evidence (Outcome) `verified_success` / `unverified` / `failure` / `correction`, Tool/Skill/Memory references, Summary, Hash. The outcome is derived from actual tool evidence, not model text; if evidence is missing, then the following applies: `unverified` Learner-generated evidence is excluded for further learning (no recursive learning).
- Evidence drives skill/memory learning jobs that run as a persistent SQLite state machine (`pending`, `running`, `deferred`, `succeeded`, `failed`, `cancelled`) with lease, cursor, and error code.
- Before each learning job call, budget is reserved atomically and then matched based on actual usage; cancelled/unknown calls are loaded conservatively.
- Mutations run via typed adapters with strict scheme, revision check and re-authorization/delet check on the commit. Without change, a job ends as a successful `NOOP`. `forget` disables evidence and open jobs.
- In the TUI, evidence/job status, error codes and pending runs are visible; technical details remain in logs, not in user chat.

## 10. Background work, goals and extensibility

Background work runs permanently and persistent, but has a canonical lifecycle owner and persistent store per type of work. Each work has owner, status, cancellation path and timeout; user work has priority, and unsupervised runs are fail closed (Section 6).

### 10.1 Cron and planned jobs
- Cron jobs are created declaratively or at runtime and stored in SQLite; each job belongs to an agent/owner and runs under their risk profile.
- Execution with parallelism limit (`max_concurrent`), claims against double execution, optional catch-up, jitter, one-shot auto delete and rescheduling of recurring jobs.
- Overdue one-shots are deactivated as skipped without catch-up; recurring jobs move to the next appointment.
- Scheduled agent jobs are unsupervised: tools subject to approval are rejected; they may not re-plan themselves unless expressly permitted.
- TUI/status show next run, last status, errors and skipped runs; cancellation prevents new starts and waits within a grace time.

#### Periodic checks

In the job view, create a heartbeat with checklist, time window, time zone, destination and rest periods. A trial run shows the planned delivery without delivery. Example: A local service changes from ready to disrupted. Identical follow-up runs remain silent and recovery creates an all-clear. Job history varies by skipping, unchanged, reported and failed delivery. No second planning next to Cron.

Configure event triggers under fixed workflow automations and allowed event types. The preview shows only redacted fields. A test event checks assignment and schema without side effects.

### 10.2 SOP runs
- SOPs are versioned sequences of manifest and markdown steps with triggers (e.g. authenticated webhook/file/queue event, cron clock or agent tool `sop_execute`) and declarative decisions/branches.
- Runtime SOPs are disabled by default until a `sops_dir` is configured. CLI tools list, validate, show, and manage definitions offline.
- A run is updated via `sop_status`, `sop_approve` and `sop_advance`; each change is authorized and audited.
- Active SOPs require SQLite. Persist the run, revision and claim before the first step. Block execution if storage is unavailable.
- Approval timeouts are fail closed; headless steps do not grant any approvals.

### 10.3 Delegation and subagents
- **Subagent (`spawn_subagent`):** runs the same agent synchronously for a focused subtask, with fresh tool set, depth limit 1 and inherited narrow-only identity/policy/memory-allowlist/provider-allowlist. Only the final answer returns to the parental context; intermediate steps remain in logs/debug view.
- **Delegation (`delegate`):** passes to another configured agent. Standard is **forbidden**; the operator explicitly allows it per risk profile and target (same profile or explicit entry `bounded`/`independent`). `independent` uses the profile of the target and a fresh approval manager without inherited session grants; the approval route of the target profile must be reachable (otherwise deny).
- **Background delegation:** receives a task line in the control plane that has the life cycle; the result is published as an artifact with Digest atomic and delivered idempotent. Abortion, completion, and recovery compete over nuclear status transitions; only demonstrably ownerless work is marked as lost.
- Child labor can never expand rights, tools, provider-allowlist and budgets; their actions are counted towards the parent budget. Authority-oriented MCP servers are not inherited.

### 10.4 Goal mode
- **`/goal <goal>`** starts (with a suitable role) autonomous work on a longer-term goal; `/goal status`, `/goal pause`, `/goal resume`, `/goal cancel` control it. Model proposals for a goal run through the same admission gate; model arguments cannot determine identity/route/principal themselves.
- Persist goals in the control plane across restarts with active, paused, waiting, completed and cancelled states. Only an **explicit completion decision** can finish a goal. Silence or a final-sounding response cannot close it.
- The goal budget is a limit above the usage ledger; used costs remain attributed there, the rest is derived. Background work, delegations and subagents report status and usage back to the owning goal.
- In the TUI, the goal, status, progress, last action, budget and cancellation are visible.

### 10.5 MCP, plugins and extensibility
- **MCP servers** are defined and approved via explicit `mcp_bundles` per agent; without a bundle, the agent does not connect a server. Tools are namespace prefixed (`<server>__<tool>`), deny wins, constrict unknown names. MCP calls are untrusted and are subject to path/network rules.
- **Plugins** (tools, channels, memory, providers) are not loaded by default; activation only with manifest/approval check (signature/allowlist). Third-party code never runs in the gateway process, but as an isolated worker with minimal capabilities, time/storage limits and no environmental credentials. Mistakes lead to rejection (fail closed).
- **Skill bundles** are pure file bundles and run through the same manifest/installation path; third-party content is considered untrusted.
- All extensions are optional; no additional attack surface is created without configuration. Extensibility must not bypass core security limits.

#### 10.5.1 MCP Manager in TUI and Web UI

Under **Settings → Integrations → MCP servers**, both interfaces offer the same actions. In TUI, `/mcp` also leads directly to the manager. The Web UI remains deactivated by default. All dialogs can be operated by keyboard, status and errors can be understood even without colors.

1. **Overview.** Filter by name, transport, agent and status. Show activation, connection state, approved and discovered tools, the last check and redacted errors. Use a separate detail view in narrow terminals.
2. **Add or edit:** Select transport, display suitable fields from ARCHITECTURE.md §12.1.1, select limits and existing secret reference. New definitions are deactivated. Save without connection or expressly test. No free input of access data.
3. **Check:** Show process start or external destination in advance. List tools offered after testing with parameters, risk class, resources and prompts separately. Highlight new, modified and removed entries. Testing does not grant permission to use.
4. **Approval:** Assign individual tested tools to a named bundle and assign them to agents. Preview shows the effectively available and blocked tools for each agent with reason. Save and activate only after diff confirmation.
5. **Operate:** Update, reconnect, deactivate or remove catalog. View dependent bundles and agents before removal. Remove references only together with the confirmed change. When changing competitively, keep local design and offer comparison.

#### 10.5.2 GitHub

Under **Settings → Integrations → GitHub** Set up connection via GitHub app or finely graduated token. Select already created secret reference, test connection, select reachable repositories and assign reading ranges. Show missing remote rights and local prohibitions separately. Write operations remain turned off individually until the operator activates them. Optional GitHub MCP access separately in the MCP Manager.

The Project View offers repository selection, branches, files, issues, pull requests, checks, and actions. PR details show base, head, diff, review and review status. Before an action, the preview from ARCHITECTURE.md §12.1.2 appears. After success, issue the link or status confirmed by GitHub. In the event of an unclear outcome, offer an adjustment. A repository change does not change local worktree or other chats.

#### 10.5.3 Plugin Manager and Accompanying Skills

In TUI and enabled Web UI under **Settings → Integrations → Plugins**, local folders, agent designs and active revisions are distinguished. For each package, the origin, agent assignment, version, tools, companion skill, required rights, test status and last change are visible. Active and submitted for examination can be different revisions at the same time.

- **Create.** Ask what capability is missing and check whether better guidance for existing tools would suffice. Only after development authorization may the agent draft code, a manifest, tests and a usage skill. Report unsupported SDK requirements explicitly.
- **Check:** The view shows the code and manual changes side by side, sample call and expected response, additional data destinations and rights, and real test results. Missing results are marked as unchecked. Request, reject, or approve changes for selected agents.
- **Use.** Try `/skill word-count one two three`. The skill describes the counting rule and how to call `word-count__count_words`. Report a count only after a successful call. Hide disabled plugins from the skill picker and tool list.
- **Update:** File changes create a new auditable revision. The previous version allowed remains active until the confirmed change. Hot reload and rollback change plugin and guide together. Remove shows dependent jobs and archives through the administration, without automatically deleting user data.

**Current status.** The SDK includes a draft generator, static checks and a working example. Companion skills require the English headings Usage, Invocation, Example, Limits and Errors. See the [migration guide](bloodclaw_plugin_sdk/README.md). Manager flows, Dreaming, isolated workers, approvals and hot reload describe the planned runtime.

#### 10.5.4 Development mode

Under **Settings → Integrations → Plugins → Development**, the operator chooses between **Auto**, **Approval** (default) and **Off**. The view shows the configured and effectively allowed setting. A deactivated plugin runtime takes precedence. The existing skill review mode remains independent.

- **Auto:** The agent creates permissible drafts within the available budgets independently. Confirm activation separately.
- **Approval.** Show each ID, revision, redacted benefit and required permissions, and token limit in **Proposals** and `PLUGIN_PROPOSALS.md`. Only **Start development** or the matching approval authorizes work. Keep unanswered proposals indefinitely. Show open items before deferred items. **Later** defaults to seven days. The operator can approve during deferral. **Reject permanently** removes the entry and blocks reminders for its ID. Require new evidence for reminders and offer the same three actions. Elapsed time alone cannot trigger a reminder.
- **Delete entire book** — Only the owner may reset all entries, deferrals, reminders, rejection blocks and completed decisions via `/ideas reset` or the manager. Default to **Cancel**. Require a separate confirmation within 120 seconds. Revoke ongoing development approvals. Provide no instant reset. Preserve installed plugins, skills, mode and cost history.
- **Off:** Only learn or propose independent skills. No new plugin ideas, notifications or development jobs. Before the change, indicate which ongoing projects are stopped. Existing installations, the manual SDK generator and normal skill settings remain unchanged.

### 10.6 Eval-Harness
- **`bloodclaw eval run [--suite <dir>] [--mode replay|live] [--format json]`** runs JSON Trace fixtures through the real agent loop and real tools with mock provider and checks declarative expectations.
- Deadline expiry returns `TurnResult(aborted=True, error="deadline_exceeded")` and never propagates a deadline exception. User-requested abortion keeps `error=None`; no tool is dispatched after the deadline.
- The default suite comes from `bloodclaw/eval/default_suite` package resources. Resolution order is explicit `--suite`, then absolute `BLOODCLAW_EVAL_SUITE`, then the packaged default; relative environment paths fail with `suite_not_found`.
- `replay` is deterministic, free and the CI gate (the canonical `tests/fixtures/traces` suite is passed explicitly, exit code `0` only at 100% success, otherwise `1`). `live` only runs opt-in with `BLOODCLAW_TEST_*` credentials and never in CI.
- Fixtures include `model_name`, `turns[]` (`user_input`, scripted `steps[]`) and `expects` (including `response_contains`, `response_not_contains`, `response_matches`, `tools_used`, `tools_not_used`, `max_tool_calls`, `all_tools_succeeded`, dispatch expectations such as `tool_arguments_contain`, `tool_results_contain`, `exact_tool_calls`). Invalid, empty or vacuous fixtures are rejected fail closed; fixtures only use placeholder identities.

## 11. Costs, budgets and observability

### 11.1 Costs and Budgets
- **Usage ledger.** Append every token-bearing model call with provider, model, role, agent, owner, job, task or goal reference, token dimensions, `cost_usd`, `pricing_available` and `unpriced_tokens`. Never rewrite historical entries.
- Prices are configured per provider type and upstream model ID; optional live prices only add missing dimensions, configuration wins. Price changes are only applicable to future views. Invalid rates are considered unavailable.
- Daily (UTC) and monthly budgets are checked **before** every model call. Standard is `block`; `warn` only logs; `warn_at_percent` (starting value 80%) warns in advance. An override is only explicit and visible.
- Partially/incompletely priced calls are priced with known share and shown as `unpriced_tokens`. A limit below unpriced use is not a cost guarantee.
- Background, cron, sub-agent, goal and learning job work divides the owner’s budget; optional per-agent breakdown shows consumption.
- TUI/status shows daily/monthly consumption, remaining budget, advance warnings, `unpriced_tokens` and costs per agent/job. Remaining budget is always a derived view of ledger and limit, not a separate meter.

### 11.2 Observability and Logs
- All events use a uniform JSONL scheme (version 2): UTC time, severity, category/action/outcome, service version, attribution (agent/owner/session/task/goal/route), attributes and `trace_id` per turn and `span_id` per substep. Tool-I/O is redacted and shortened by default; full LLM payloads are off by default.
- Persistence modes: `none`, `rolling` (default, limited number), `rotating` (archive rotation by size/tag/segments, retention by number/age) and `full`. Broadcast/streaming and optional OTLP exports remain usable even when persistence is out.
- Configure tool I/O as `off`, `redacted` with truncation or `full` without truncation. Redaction still applies in full mode. Support a tool denylist. Require opt-in for LLM payloads. Discard content whenever redaction is uncertain.
- **OTLP export** is optional and additive; credentials/headers never appear in exported records. Export runs buffered without blocking the caller.
- Logs are diagnostic, **no memory** and **no transactional audit guarantee**: in the event of misspelling errors / process termination, events may be missing; this is counted/recorded visibly.
- TUI/Logs view filters by `trace_id`, category, agent/task, time and severity, and shows policy/approval/budget/fallback/historytrimmed/dreaming events.

## 12. Commands

See the [complete command catalog](COMMANDS.md) for aliases and precedence rules. The table below summarizes the core operations.


| Command | Effect |
|---|---|
| `/uc`, `/uncensored` | Toggle Uncensored for the current session. |
| `/think <off\|low\|moderate\|high\|max\|ultra>` | Set session effort. `/think default` removes the override. |
| `/status` | Show roles, requested and actual provider, stored and effective thinking effort, autonomy, budget and Uncensored status. |
| `/new` | Start a session with a fresh memory snapshot. |
| `/learn [source\|focus]` | Learn a skill from a conversation, path, URL or notes. |
| `/learn drafts [skill]` | Review proposed skill drafts. |
| `/learn undo <id>` | Undo changes from idle session review. |
| `/memory pending`, `/memory approve <id\|all>`, `/memory reject <id\|all>` | Review staged memory writes. |
| `/memory forget <id>` | Delete a memory or session source, prevent reingestion and invalidate derived evidence and jobs. |
| `/skills pending`, `/skills diff <id>`, `/skills approve <id\|all>`, `/skills reject <id\|all>` | Review staged skill writes. |
| `/dreaming status` | Show current activity, last unit, budget and next run for both Dreaming modes. |
| `/dreaming on\|off` | Enable or disable Night Dreaming as owner or administrator. |
| `/dreaming idle on\|off` | Enable or disable Idle Dreaming as owner or administrator. |
| `/goal <goal>` | Start an autonomous goal with the required role. Manage it with `/goal status\|pause\|resume\|cancel`. |
| `/cost [agent\|job]` | Show costs and budget breakdown including `unpriced_tokens`. |
| `/approvals pending` | List pending tool approvals on interactive surfaces. Accept decisions only on the bound route via prompt or validated approval command. |

Local gateway commands use the same authenticated owner dispatcher and the catalog above. `gateway init` is the only first-owner creation route. AP-2.6 adds a stable `O_NOFOLLOW`/`flock` ownership file with redacted boot metadata, persistent boot history, and atomic recovery: only proven unstarted work is requeued, started dispatches become `failed/outcome_unknown`, open turns become `failed/boot_lost`, and unclear ownership blocks readiness without automatic replay. `gateway claim-legacy` requires held exclusive ownership, a fresh local-UID and exact-owner check, and NULL-owner rows only. The AP-2.5 waiver-limited development candidate routes `status`/`diagnose` through private read-only snapshots rather than full bootstrap; corrected authorized validation passed with **168 passed, 50 subtests**, and independent turn 8 accepted the limited development evidence only, while `pause`/`resume` retain full bootstrap. Under owner decision 14, AP-2.5 explicitly includes the Config/DB/Sidecar no-follow and opened-inode development negatives before limited-scope acceptance; active same-UID swap-restore resistance and production real-UID proof remain DEFERRED and must not be claimed. The AP-2.7 component candidate adds principal-scoped FIFO/control scheduling, atomic queue/turn completion, ordered `TurnEvent` persistence, typed `gateway.queue.max_depth`, and scoped `queue_depths` in status/diagnosis; independent turn 11 returned BLOCKING for recovered-dead-boot acceptance and missing pause fencing, so repair approval is required before validation; live bootstrap/CLI dispatch, principal-scope control-rate enforcement, and production isolation remain open. AP-2.8 adds `gateway message --fixture <absolute-path> --fixture-root <absolute-path>` as an explicitly offline vertical path: an existing deterministic eval fixture inside the explicitly authorized, symlink-resolved root supplies the ScriptedModel and user turns, stable per-turn SHA-256 IDs drive the real queue/runner/storage chain, and the first error or duplicate stops without catch-up or repeated side effects. These package-gated commands are not advertised as available before their acceptance evidence exists.

## 13. Configuration

The configuration is typed, validated at load and is the only source of truth. It shall include at least:

- Agent bindings, queue limits, optional browsers, extraction limits and file checkpoints according to ARCHITECTURE.md §4. Profiles may only constrict tool, network and budget rules.
- Heartbeats as existing cron definitions, event sources as existing SOP triggers. No second scheduling. External triggers and browsers by default.

- `storage`: `data_root` and `database_name`. The canonical schema register is `src/bloodclaw/storage/migrations.py`; authorized gateway startup applies each pending version and its version bookkeeping atomically with `BEGIN IMMEDIATE`/`COMMIT`. Version failures roll back with `migration_failed:<n>`, invalid version bookkeeping reports `schema_version_conflict`, and an active caller transaction is rejected with `migration_transaction_active` rather than committed. Backfilled orphan messages are rejected with `invalid_session` by both direct reads and FTS search. Status/Doctor read-only paths never migrate, and applied versions are never rewritten or automatically downgraded.
- `gateway.queue` (AP-2.7 component): optional `[gateway.queue] max_depth` defaults to 32 and accepts only exact integers 1–1024. Unknown keys and invalid values fail closed; default rendering remains minimal and nondefault values survive save/load and legacy cleanup. It bounds outstanding normal-lane queued+running work per session, while control work is depth-exempt. Component callers inject the validated value into `SessionScheduler`; no live bootstrap runtime effect or principal-scope control-rate enforcement is claimed.
- `storage.open` (AP-2.6B, not accepted): the [storage-boundary ADR](first_build/ap-02-06b-storage-boundary.md) records the owner-selected dedicated-worker redesign and the disproving pathname-reopen/swap-restore evidence. The literal no-outside-root-modification and fail-closed-before-`_migrate()` guarantee remains. A distinct storage UID exclusively owns the mode-`0700` data root; the gateway uses typed Unix-socket IPC with exact `SO_PEERCRED` checks in both directions and never opens the mutable database or sidecars directly. The worker validates its identity/root and migrates before accepting commands. Missing or ambiguous isolation reports `storage:isolation_unavailable` with no in-process fallback. Owner decision 14 permits only separately approved AP-2.5 → AP-2.7 development on disposable synthetic same-UID roots; real two-UID proof and production Storage/IPC migration remain DEFERRED/open, and joint AP-2.3B/AP-2.8, production cutover, and Phase 2 closure remain blocked. The handshake spike is not production wiring or a two-UID proof. The [r4 launcher checkpoint](first_build/ap-02-06b-storage-boundary.md#r4-launcher-development-checkpoint-2026-12-29) is likewise an unwired, nonproduction development preview; a later owner-authorized static post-accept process revalidation is unexecuted and received only limited static-review ACCEPT for the exact digests recorded in the ADR. Neither revision closes AP-2.6B or satisfies production acceptance; any AP-2.5/AP-2.7 progress is only the separately approved waiver-limited development path in owner decision 14. Experimental config `0755` parents still require explicit owner-verified `0700` migration; no automatic permission change occurs.
- `session_metadata` (AP-2.3A): an atomic open-time transition backfills AP-2.2 NULL `session_id`/`seq` values and sets `gateway_state['session_metadata_transition']` to `complete` in the same commit; failures roll back data and marker together and close the connection. The AP-2.5 read-only waiver-limited development candidate reports missing or pending markers as `transition_pending` and never writes them; limited development acceptance is recorded, while production acceptance remains open. Sequence allocation and message insertion share one immediate transaction. Same-session duplicates return the existing sequence without consuming the counter; same-scope cross-session duplicates report `duplicate_message`; cross-scope duplicates keep `scope_denied`. Errors return no sequence or content and insert nothing. The global message-ID existence signal remains documented as a residual risk. The existing status boundary now includes scoped turn/message/session/max-sequence counters and the canonical global `next_message_seq`. Non-terminal `record_turn` messages require `created_at`, while terminal messages default to `ended_at`; `GatewayTurnRunner` consumes them only at the AP-2.7 component boundary, and productive callers remain with joint AP-2.3B/AP-2.8.
- `gateway.pause` (AP-2.4): top-level `paused` is deprecated as `paused_legacy: bool | None` and canonical saves omit it. After exact local-owner verification, `legacy_pause_migrated` moves from `0` through `cleanup_pending` to `1`; pause takeover and original/cleaned SHA-256 digests commit together, and marker completion deletes the digests together. Cleanup renders from original on-disk bytes without environment overrides, requires the original digest before replace, resumes after replace from the cleaned digest, and rejects foreign changes or marker `1` plus a legacy key with `legacy_pause_conflict`. Writes use TOML escaping plus file and directory fsync. Runtime pause exists only in `gateway_state`; pause increments `pause_epoch` in the same immediate transaction before post-commit `PauseHook` calls, while resume changes no epoch or abort event. AP-2.7 also discards queued normal items as `discarded/gateway_paused` in that transaction, leaves control work available, and never revives discarded items on resume; running turns abort through registered controls. Invalid pause state reports `pause_state_conflict`. Migration methods re-check owner/admin principals, cleanup conflicts normalize to `storage:legacy_pause_conflict`, TOML escapes C0/DEL/C1 controls, and lone surrogates report `config:string_encoding`. Closed-loop turn registrations are pruned without blocking live deliveries. Hook failures produce type-only `pause_hook_failed:<ExceptionType>` warnings after all hooks ran; the CLI prints the warnings and the durable paused status.
- `identity`: persistent principals from `gateway/identity.py`, with canonical `v1:` JSON owner scopes and authoritative SQLite identity rows. Only explicit `gateway init` creates the first `uid:<OS-uid>` owner with agent `local`, using an absolute published data root pinned against environment overrides; normal startup is lookup-only and reports `uninitialized` without creating an owner when none exists. Restart reuses the exact active owner, while a non-owner binding, foreign UID, revocation, or ambiguity blocks startup. Data methods require a principal. Foreign and valid-but-unowned rows are invisible on reads and denied with `scope_denied` on writes; true orphans raise `invalid_session`, and session creation cannot adopt an orphan key. Legacy rows are never claimed automatically.
- `gateway`: Binding (default loopback), authentication, roles/grants, permitted methods
- `providers` / `models`: Profiles, catalogue, aliases, roles, auxiliary tasks and local runtimes according to ARCHITECTURE.md §5.2–5.4 with an ordered fallback chain; roles `primary`, `fallback`, `utility`, `embedding`, `decision`, `uncensored`, `stt`, `tts`; optional declared `model_routes` (e.g. `light`)
- `thinking`: Standard mode, allowed modes (`off`, `low`, `moderate`, `high`, `max`, `ultra`), defaults per agent/model
- `channels`: `telegram`, `signal`, `whatsapp`, `slack`, `discord`, `xmpp`, `matrix`, `threema`, `email` with accounts according to ARCHITECTURE.md §4, Pairing/Allowlist, Access Rights, Approval Timeout and optional Per-Channel-`excluded_tools`
- `risk_profiles`: level of autonomy (`readonly`/`supervised`/`full`), `auto_approve`, `always_ask`, `excluded_tools`, `allowed_tools`, `deny_all_tools`, `approval_preview_chars` (80), `approval_route` (`approver_channel`, `approver_recipient`, `timeout_secs` 120), `workspace_only` (true), `allowed_roots`, `forbidden_paths`, shell policy (`allowed_commands`, `forbidden_commands`, validator), `env_passthrough`, sandbox (`sandbox_enabled`, `sandbox_backend = "auto"`), network allowlist, OTP gating; agents refer to it via `risk_profile`
- `web.search.enabled`, `web.search.profiles`, `web.search.primary`, `web.search.fallback` and `web.fetch.enabled`. Both tools are available by default, and existing network rules apply additionally. Concrete limits in ARCHITECTURE.md §4.

- `devices.ssh` and `secrets` according to ARCHITECTURE.md §§3.9–3.10. By default, no remote destinations or secret grants. The fields shall describe the planned maturity.

- `security`: optional OTP rules (`gated_actions`), `leak_detection` (`enabled`, `sensitivity` 0.0–1.0, `high_entropy_tokens`), prompt injection guard; secrets only as reference/handle
- `ui`: Terminal UI active; Web UI with `enabled: false` by default
- `memory`: Core budgets, rules of origin, search, `write_approval`, `memory_flush` before compaction, session search, notifications, optional `knowledge` (Relationship Memory, `enabled: false`)
- `history` / `sessions`: `max_history_turns` (default 50; latest turn always remains), `max_context_tokens`, `context_compact_ratio`, `keep_tool_context_turns` (default 2), Summary-Compaction (opt-in), Retention. Every turn result carries a validated, trimmed `session_id`; replay records session IDs and rejects mismatches.
- `skills`: `write_approval`, review mode (`auto`/`propose`/`off`), thresholds, limits, allowlists, draft limit, skill script sandbox (inherits risk profile)
- `curator`: `enabled`, interval, `stale_after_days`, `archive_after_days`, `consolidate` (default off), `prune_builtins` (default off), backup number, ledger limit; runs in night dreaming
- `dreaming.idle`: `enabled`, idle threshold, session review threshold (default 10 calls / 30 s), cooldown, units/hour, daily budget (tokens/units), time limit, model (`Utility`), thinking (`off`)
- `dreaming.night`: `enabled`, IANA time zone, schedule, model, thresholds, maximum loss rate, session backfill, diary/reports, persistent local night ID/DST behavior
- `learning`: Evidence/Learning Job Budgets, Lease/Heartbeat Duration, Job Parallelity, Approval Thresholds, `forget` Disability
- `scheduler` / `cron`: `max_concurrent`, catch-up, jitter, auto-delete for one-shots, self-planning permission (default off), shutdown grace
- `sop`: `sops_dir` (default unset = runtime off), `run_state_dir`, trigger fan-in and approval timeout policy (fail closed)
- `delegation`: Standard `forbidden`; explicit `delegates` entries (`bounded`/`independent`), depth limit 1, background/subagent limits, provider-allowlist inheritance
- `goals`: `enabled`, allowed roles/principals, standard budget, maximum active goals, admission rules
- `cost`: `enabled`, `rates` per provider type/upstream model ID (input/output/cached input), `daily_limit_usd` (UTC), `monthly_limit_usd`, `enforcement.mode` (`block` standard or `warn`), `warn_at_percent` (80), `track_per_agent`, `live_pricing`
- `observability`: `log_persistence` (`none`/`rolling` standard/`rotating`/`full`), retention (entries/bytes/days), `log_tool_io` (`redacted` standard, `off`, `full`), `log_tool_io_truncate_bytes` (40 960), tool-denylist, `log_llm_request_payload` (default `off`), optional OTLP (endpoint, service name, header as secrets)
- `mcp`: `enabled`, `servers`, `mcp_bundles` according to ARCHITECTURE.md §12.1.1. By default, no assignments.
- `github.connections`: Profiles according to ARCHITECTURE.md §12.1.2. By default, empty.
- `plugins`: `enabled` (default off), `development.mode` (`auto`, `approval` by default, `off`), trust/signature and allowlist rules, worker limits
- `eval`: `suite_dir` (`tests/fixtures/traces` for the canonical repository CI suite), `mode` (`replay` standard, `live` only opt-in). CLI suite resolution is `--suite` → absolute `BLOODCLAW_EVAL_SUITE` → packaged `bloodclaw/eval/default_suite`; relative environment paths are rejected with `suite_not_found`.

**Configurable defaults for new installations.** Use `supervised`, `workspace_only = true`, mandatory OS isolation (fail closed), network and OTP off, `approval_preview_chars` 80 and a 120-second approval timeout. Keep 50 turns with `keep_tool_context_turns` 2. Schedule Idle Dreaming session review after 10 model calls and 30 idle seconds. Set a 5-minute maintenance cooldown, 10 units per hour, 60 units and 50,000 tokens per day, 30/60-second soft/hard deadlines and `Utility` thinking `Off`. Schedule Night Dreaming daily at 03:00. Run Curator every 7 days, mark `stale` after 14 days and `archived` after 30. Allow 2,200 characters in `MEMORY.md` and 1,375 in `USER.md`. Warn at 80% of the cost limit and enforce `block`. Use `rolling` logs of 200 events, `redacted` tool I/O capped at 40,960 bytes and LLM payloads `off`. Forbid delegation and disable the SOP runtime, MCP, plugins, relationship memory and web UI.

The configuration is written atomically and owner-only; environment overrides apply only when loaded and are never written back. Security errors block the start. Schema-visible fields with no maturity effect are explicitly documented as reserved. Secrets are not stored in the configuration file in the repository, but are loaded from the environment or secure memory as a reference/handle.

## 14. Acceptance criteria

The [additional acceptance scenarios](first_build/coverage.md) expand these checks. Restoring an archive created before a proposal book reset must never restore old ideas or development permissions.

### Operational and restoration tests

| Demonstration of evidence | Action and expected outcome |
|---|---|
| Installation and update | Secondary installation gets existing. Defective bundle does not stop service. After a discontinued change, only one generation remains writing. |
| Doctor | Detecting outdated FTS index despite the same number of rows, but no repair if the confirmation or backup fails. |
| Establishment and diagnosis | Run CLI twice on the same inventory. Get existing files. Missing sandbox blocks readiness, disrupted optional channel only its route. Doctor without fix does not change data. |
| Changes in service | Natively and in Kiri simulate restart during tool call. No second owner, no automatic repetition of an unexplained effect. Pause survives restart. |
| Rights and routing | Test two accounts with the same display name and overlapping threads. Reject Ambiguous Binding. Check open connection, search, export and pending approvals after revocation. Unrelated objects remain invisible. |
| Queue | Feed in two parallel sessions, full queue and double event, showing sequence per session, one-time processing, visible overload and instant stop processing. AP-2.7 independent turn 11 returned BLOCKING on boot generation and pause fencing; repair approval is required before the tests in `tests/component/test_gateway_queue.py` can support acceptance. Live dispatch and principal-scope control-rate enforcement remain open. |
| Incognito | Unique synthetic markers resulting from compaction and process termination. No hit in SQLite including WAL, FTS, memory, caches, learning jobs, logs or backup. Cost booking without content is retained. |
| SOP and subagents | Store failure before dispatch, restart during approval and deadline with controlled clock. Without persistent registration no execution, after timeout no approval or evasion route. |
| Heartbeat and Webhook | Simulate identical checks, rest time, all-clear, duplicate events and invalid signature. Start only authorized unique work. Failed delivery does not repeat any task. |
| Project files | After an agent change, add a user change. Rollback refuses to overwrite and keeps staging unchanged. Check success case with unchanged revision. |
| Media and browsers | Test scanned PDF, oversized archive and external table reference. In isolated browser, check for unallowed destination, changed form and stop during upload. No unauthorized delivery. |
| Data protection | With real SQLite WAL, then forget source and revoke grant. Restore must not reactivate both. Manipulated archive, missing erasure status and failed migration leave the previous data unchanged. |

### Plugin acceptance

- Start CLI in empty directory, check new package and refuse re-installation without overwriting. Outdated tool reference, missing instructions, link, unauthorized rights and unknown handler fail without importing plugin code.
- With real worker isolation and SQLite, check that a faulty update receives the active version. Watch the call running in parallel and the new turn when the update is valid. No mixed tool and manual, no gateway restart. Check rollback and revocation during a call.
- Compare drafts in the TUI and web UI, reject changes and require fresh approval after changes to guidance. Old selection cards must stop working after removal.
- Adopt old database, leave proposal unanswered for one year and postpone after restart. No indication before the deadline, then only with new evidence. import the same evidence twice, expect at most a resubmission. Old revision, foreign decision and premature authorized start check separately. After rejection, neither book content nor resubmission for the identifier.
- Test the same initial task in all modes. Auto is straightforwardly scheduleable. Approval generates zero additional model calls before Go and only one file entry. Off generates neither plugin suggestion nor development call and leaves skill review unchanged. Double delivery, restart, mode change in run and exhausted limit test.
- Learning Trace with repeated need generates at most one candidate. A rejected tool call does not generate one. User interruption and forget prevent publication. No learning job may use its own tests as operator approval.

### Further acceptance criteria

- **Model selection:** Check TUI, Web UI and Telegram with two profiles of the same provider. Alias, Model ID with further slashes, Runtime change, role filter, obsolete selection card, missing rights for global change and reset after changing default. Control origin of effective choice.
- **Routing:** With simulated APIs Auth profile change, 429 with cooldown, strict individual selection, cost per attempt and check ordered fallbacks. Cancel, partial output or executed tool no second request. Lack of vision or tool capability must be noticeable before delivery.
- **Local Models:** For Decision, Embedding, STT and TTS, check one CPU run with a small local test artifact and one simulated API run. If the network is locked, including DNS, no external request in local mode. Invalid checksum, missing runtime, memory limit, timeout, Cover cancellation and deactivated external sharing. Decision must not approve a denied action.
- **Index and audio.** Use real SQLite to test two incompatible vector spaces of equal dimension, interrupted reindexing and deletion during a rebuild. Verify transcription, text replies, audible output, cancellation and temporary file cleanup in Telegram and Signal. Only final STT results may start a turn.

- **MCP Manager:** Create, test, assign, modify and remove profile in textual at 80×24 and 120×40 as well as in the activated browser at 390 and 1280 pixels width. Detecting the same revision in the second surface. Check competition conflict, CSRF, missing role, deactivated web UI, missing sandbox, invalid URL, change of schema, timeout and revocation during ongoing call.
- **GitHub:** Using simulated API and MCP counterparts, check the same allowed read access and the same bans on third-party repository, third-party fork, direct modification of main and missing approval. Modified Head-SHA invalidates the confirmation. After a lost response to PR creation, no second PR must be created. No automatic merge for green checks. When the MCP is deactivated, the native adapter remains usable.

- **Search.** Check mapping and sources with five simulated providers. Show every profile in both the TUI and Telegram. Verify primary selection, swapping, disabled fallback, default after configuration changes and isolation between two topics. A 429 triggers exactly one permitted switch. Never send another request after 403, cancellation, an empty list, revocation or insufficient budget.
- **Web fetch:** Forwarding to locked target, DNS change, invalid TLS, decompression exceeding, and reject timeout. HTML with embedded instructions does not generate a follow-up action. Direct retrieval remains possible with search disabled.
- **Bitwarden:** Without CLI, the native read path works. Optional adapters with simulated process check for exact entry identifier, isolated environment, locked session, error, timeout, cancellation and revocation. Live test only explicitly with separate test safe.

- **Devices:** In TUI and Telegram with isolated SSH test server and synthetic accounts check selection, cancellation, destination display and follow-up request without destination. Open only persistent connections when restarted. Injected clock backoff, manual disconnection and connection loss check according to Dispatch. No double mutation and no local replacement run.
- **Trust Limit:** Deviated host key, unallowed destination address, missing worker, path breakout, wrong sender, and stale approval must fail before the affected action. There is no client authentication when changing hosts.
- **Secrets:** Native and in Kiri with synthetic check missing mandatory reference, incorrect consumer, defective mount, locked vault, failed rotation and revocation during Reconnect testing. Check value must not occur in Worker environment, chat, transcript, prompt, memory, export, error text or telemetry.

- **Workspace:** Check freshness and existing installation, interrupted setup and restart. A private test feature must not appear in the prompt, search, export or response after changing to group, topic or sub-agent.
- **Skills:** Create via TUI and Telegram, reopen draft, publish, call, change and roll back. Second editor with old revision, Symlink, invalid front mat, locked skill and expired approval must not change the active version.
- **Telegram:** With mocked bot API menu sequence, model selection, paginated skills, text fallback, format error, stop before last edit and check two separate topics. Wrong sender, replay and expired buttons are without effect.
- **Commands:** Check per registered name and alias dispatch, arguments and inadmissible area. Detect target handlers for conflicts in COMMANDS.md. Unknown commands and rights extensions are not allowed to start either model or tool.
- **Suggestion book** – Check short commands without revision and obsolete buttons. Cancellation, wrong route, foreign user, changed inventory, timeout and repetition must not delete anything. After confirmed reset and restart, book and locks remain empty. Old approvals remain invalid even if the same identifier is used.

- **Deployment:** Create a session and a job in both operating modes, restart (replace containers at Kiri) and check exactly one sequel. Worker access to secrets, gateway data and runtime socket must fail. In the absence of isolation, a tool call without side effect must be rejected. Check switching and returning with synthetic backup.

- BloodClaw starts as an always-on process and remains functional over restarts.
- The gateway is the only control plane; channels, TUI and optional web UI use it; web UI is off by default and only reachable after activation.
- Test all nine adapters against simulated peers for receipt, unauthorized senders, wrong accounts, duplicate delivery, restart and redacted replies. Require enabled SMTP for sending email. Protected calls must not start without an approval route.
- Reject WhatsApp signature errors and missing template, foreign Slack interaction, Discord thread change, XMPP nick change, missing matrix keys, and invalid Threema callback at the respective adapter boundary. Real accounts exclusively in explicit live tests.
- Check IMAP with IDLE cancellation, UIDVALIDITY change and identical subject of different senders. Manipulated Reply-To, embedded `/approve`, tracking pixel, plus-size ZIP, modified design and SMTP timeout must not trigger automatic approval or double delivery.
- Tool execution is separate from gateway credentials; policy decisions are enforced and logged in the code; an isolation error leads to rejection, not unsandboxed execution.
- The three autonomy levels `readonly`/`supervised`/`full` are effective; `always_ask` cuts `full`, `auto_approve` and session grants; `excluded_tools` hides tools before prompt and execution (also via channel and inherited).
- Request approval through the source channel or a configured `approval_route`. Deny on timeout, missing or unreachable approvers and non-interactive routes. Cron, heartbeat, SOP, subagent, Dreaming and learning jobs cannot approve themselves.
- Path rules (`workspace_only`, `allowed_roots`, `forbidden_paths` incl.) Standard credential protections enforce the most specific prefix, deny at tie and symlink resolution; shell policy blocks unknown/forbidden commands and inline interpreters; the environment is minimally passed with explicit passthrough.
- Optional OTP gates, prompt injection guard and leak detector work fail closed; tool receipts are generated only for successful calls with volatile key and are not audit/approval proof.
- The tool lifecycle (Assembly → Preparation/Policy → Approval → Dispatch → optional Receipt → Logging → History) is complete; parallel execution only without approval obligation and without competing file mutations; cancellation only delivers an cancellation result to unfinished calls.
- All eight model roles are configurable; provider profiles declare capabilities and limits; fallbacks are visible and attributed separately (requested vs. actual); cancelled calls and calls for visible output/tool calls are never repeated; context overflow is detected before dispatch.
- `/uc` and `/uncensored` turn Uncensored visible and logged; default is off; new sessions start off.
- All six Thinking Modes are selectable; resolution order and capability limitation work; `Ultra` runs Harness mode and grants no additional rights.
- Memory exists in four tiers; core budgets are enforced; `untrusted`/`system` never automatically enters the curated core; origin is visible; only explicit memory writing generates memory.
- Relationship Memory is opt-in, only explicitly fillable and `forget` removed associated nodes/edges.
- Session history holds entire turns together (tool call and tool result never separated), trims by token budget/turn limit, shows Breadcrumb and `HistoryTrimmed`, collapses older tool outputs only in request (`keep_tool_context_turns`), executes the memory flush before compaction and returns to visible whole turn trimming if the summary fails.
- Optional write-approval gates and `forget` (including disability of evidence and learning jobs) work; session search delivers real messages via full text search.
- Skills follow AgentSkills/`SKILL.md` and are loaded progressively; `/learn`, Idle-Session-Review and `auto`/`propose`/`off` work; skill scripts run only as reviewable files under Risk-Profile/Sandbox.
- Learned skills are versioned, draftable, retractable via Undo/Restore and protected from unauthorized changes by Approval/Pin/Lock.
- The curator maintains only agent-created/adopted skills, archives recoverable, never automatically deletes and logs mutations in the ledger.
- Idle Dreaming only runs at real idle, performs exactly one microwork per run (session review, memory or skill microcare), is strictly budgeted (`Utility`, Thinking `Off`, 1–2 views, no model call without work) and is immediately interrupted by any user activity; Uncommitted results are rejected.
- The idle session review incrementally checks only the non-reviewed delta and only continues the cursor after successful commit; deep promotion, consolidation, skill diet and archiving do not take place there.
- Night Dreaming runs at night in the phases Light → REM → Deep, performs additional curator runs (consolidation, skill diet, cleanup) and session backfill, writes permanently only about the deep promotion in `MEMORY.md`, saves preimages and runs `DREAMS.md` as a non-indexed diary; Planning utilizes IANA time zone and local night ID (DST secure, no catch-up outside the window).
- Night Dreaming is chunked and checkpointed, does not block dialogues and respects thresholds, origin gate, loss limit, bootstrap budget and source information.
- Evidence is redacted/deduplicated from completed tool evidence (not model text), excludes learner-generated evidence, and learning jobs run as a persistent state machine with lease, cursor, atomic budget reserve/reconcile, typed adapters, revision check and commit authorization; `NOOP` is success, not recursive learning.
- Cron jobs and SOP runs have persistent stores/owners, claims against double execution, catch-up/jitter/shutdown behavior and fail-closed approvals; SOP runtime is out without `sops_dir`.
- Subagents are limited to depth 1, inherit identity/policy/memory-allowlist/provider-allowlist and can not extend anything; delegation is prohibited by default, `bounded`/`independent` act; background delegations have a control plane task line, atomic result publication with digest, Abortion and owner-bound recovery.
- Goals are anchored in the Control Plane, survive restarts, pause/resume/cancel in a controlled manner, request an explicit final decision and derive their budget from the usage ledger.
- MCP servers are only approved via explicit `mcp_bundles`; plugins/MCP/third-party code never run in the gateway process, but as isolated workers with minimal capabilities/limits and no environment credentials; narrow unknown/denied names.
- Each token-bearing model call ends up append-only in the cost ledger including `unpriced_tokens`; prices are not retroactively changed; daily/month budgets reach `block` (default) or `warn` before the call, warning threshold 80%, overrides only explicitly; background/cron/subagent/goal work splits the owner’s budget.
- Observability specifies JSONL with schema version, `trace_id`/`span_id`, attribution and categories; rotation/retention work; tool I/O is redacted/truncated by default, LLM payloads are out, OTLP is optional additive; logs are not a memory and are not a transactional audit guarantee.
- `bloodclaw eval run` guides replay fixtures deterministically through the real agent loop with real tools/mock provider, validates fixtures fail closed, checks dispatch limits and delivers exit code 0/1 as CI gate; live mode is opt-in.
- The installed wheel is exercised outside the checkout with no checkout imports and must pass the packaged default suite. Deadline and post-deadline tool-dispatch cases return controlled results, and the five-level test taxonomy is present with live tests explicitly opt-in.
- The typed configuration is the only source of truth; atomic owner-only writes, env overrides only when loading, start blocked in the event of security errors, no silent defaults; schema fields with no runtime effect are marked as reserved.
- Tests use the five-level taxonomy, test SQLite/FTS5/migrations/transactions against real SQLite databases, inject time/random/providers and cover cancel/timeout/delayed responses; user-visible claims are proven at the extremely affected production limit (user-boundary proof).

## 15. Sources

**Hermes Agent:**
- Memory: https://hermesagent.com/docs/user-guide/features/memory
- Skills: https://hermesagent.com/docs/user-guide/features/skills
- Curator: https://hermesagent.com/docs/user-guide/features/curator
- Sessions: https://hermesagent.com/docs/user-guide/sessions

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
