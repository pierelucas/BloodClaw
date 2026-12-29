# BloodClaw · Commands by Task

This catalog describes planned commands as of 2026-12-27. It supplements [DESIGN.md](DESIGN.md) §12. See [ARCHITECTURE.md](ARCHITECTURE.md) §4 for dispatch and gateway checks.

## Quick start

| Task | Command |
|---|---|
| Start a conversation | `/new` |
| Stop a run | `/stop` |
| Ask a side question | `/btw What does FTS5 mean?` |
| Change thinking effort | `/think high` |
| Show an available reasoning summary | `/reasoning show` |
| Select a model | `/model` |
| List search providers | `/search list` |
| Create a skill | `/skills create word-count` |
| Review plugin proposals | `/ideas` |

**Help in the chat**

`/help` shows frequent actions and topics. Browse available topics with `/commands` or find actions by name, alias or description with `/commands search`. Each result shows one primary command and a short example. Expand the details for options and aliases such as `/side` for `/btw` or `/thinking` for `/think`.

## Local gateway CLI

These are authenticated local-owner routes, not channel commands. Show `claim-legacy` and `message` as available only after their respective AP-2.6 and AP-2.8 packages are implemented and accepted.

| Command | Effect |
|---|---|
| `bloodclaw gateway --config <path> init [--data-root <path>]` | Explicitly create the initial config and first local owner. Normal startup never mints an owner. Never overwrite an existing config. |
| `bloodclaw gateway --config <path> status` | Show schema, pause, and the AP-2.3A turn/sequence counters. The AP-2.5 waiver-limited development candidate uses a shared-flock/backup read-only snapshot; corrected authorized validation passed with 168 passed and 50 subtests, and independent turn 8 accepted that limited development evidence only. The AP-2.7 component candidate adds scoped `queue_depths` per session/lane; live dispatch remains unwired and its evidence is tracked in the phase plan. |
| `bloodclaw gateway --config <path> diagnose` | AP-2.5 waiver-limited development candidate; corrected authorized validation passed and independent turn 8 accepted the limited development evidence only: show package-gated redacted fields through a private snapshot without creating a database, lock, migration, or original WAL write; report `uninitialized`, `migration_pending`, or `transition_pending` without repairing them. The AP-2.7 component candidate includes scoped `queue_depths` under the same no-original-write contract. Production isolation remains unproven. |
| `bloodclaw gateway --config <path> pause`, `resume` | Change canonical gateway pause through the authenticated local owner. Post-commit hook failures print type-only warnings without hiding the durable pause. Resume never revives aborted work. |
| `bloodclaw gateway --config <path> claim-legacy` | AP-2.6: while holding exclusive ownership, re-verify the current local UID and claim only sessions whose `owner_principal` is NULL. Print only the number newly claimed; repeat returns zero. |
| `bloodclaw gateway --config <path> message --fixture <absolute-path> --fixture-root <absolute-path>` | AP-2.8: process one deterministic eval fixture through the real submit/scheduler/runner/persistence path using its ScriptedModel and the local runtime-info tool. Require an explicit per-invocation root; resolve symlinks and allow only a regular JSON file up to 1 MiB inside that root. Use the bootstrapped local owner, one `offline`/`cli` session per fixture, and stable SHA-256 message IDs per turn. Turns are sequential; the first error or duplicate stops without catch-up or repeated side effects. No network or provider switch. Reject invalid roots, path escape, pause, and queue overflow fail closed. |

## Dedicated storage launcher preview

`bloodclaw-storage --runtime-root <absolute-path> --data-root <absolute-path> --gateway-uid <uid> --storage-uid <uid> --ipc-gid <gid>` is an **unwired AP-2.6B r4 development preview**, not an approved production service or an in-process fallback. Optional `--database-name`, `--storage-directory`, and `--socket-name` default to `gateway.sqlite`, `storage`, and `storage.sock`. Trusted provisioning must supply distinct nonzero gateway/storage identities, the exact IPC group, a root-owned runtime topology, and a worker-owned mode-`0700` data root. The launcher rejects preloaded SQLite modules, prepares the private temp directory before the first SQLite import, retries only idle accept timeouts, revalidates identity/processes after every non-idle `accept()` before peer processing or any response, and fails closed on isolation, peer, handshake, or cleanup errors. Do not show it as production-available or wire it to the gateway unless AP-2.6B is separately accepted.

## Plugin Suggestions

`/ideas` lists open and deferred ideas. Choose **Build**, **Later** or **Reject**. Use `/plugins` for installed packages and the development mode.

| Command or alias | Effect |
|---|---|
| `/ideas build word-count` | Review benefit, permissions and token limit. Approve one build. Activation needs separate approval. |
| `/ideas later word-count` | Defer for seven days or use `/ideas later word-count 30` for 30 days. |
| `/ideas reject word-count` | Remove permanently and block new proposals with the same ID. |
| `/ideas reset` | Review counts, blocked IDs and approved or running jobs. Only **Delete entire book** confirms the reset. |

**After the reset**, ideas rejected earlier can be suggested again. Plugins, skills and settings are retained. `/reset` only affects the session.

## Command reference

Expand a topic below. Brackets `[ ]` indicate optional arguments. Replace placeholders in `< >` with your own values.

<details>
<summary><strong>Conversations · start, resume and export</strong></summary>

| Command or alias | Effect |
|---|---|
| `/start`, `/help [page]`, `/h`, `/commands [query]` | Get started, open help or filter commands by syntax, examples and availability. |
| `/status [plugins]`, `/whoami`, `/id`, `/version`, `/profile` | Check status, identity, version or profile. |
| `/new [model]`, `/new --title <title>`, `/clear` | Archive the current session and open a new one. Validate the model first. `default` clears the binding. Clear also clears the display. |
| `/reset [soft]` | Confirm a context reset without changing the session binding. Soft keeps the transcript and clears temporary overrides. Memory stays intact. |
| `/name`, `/title [Text]`, `/history` | Read or set the title and browse history. |
| `/resume [search Text]`, `/sessions`, `/switch`, `/session` | Find and resume your own sessions. Ask for clarification on multiple matches. |
| `/session idle`, `/session max-age`, `/session unbind` | Set binding lifetime or unbind the thread. These actions take precedence over search. |
| `/fork [title]`, `/branch` | Fork within the same scope without grants or active jobs. |
| `/context [list/detail/map/json]`, `/ctx`, `/compact [focus]`, `/compress` | Inspect context usage or compact after a memory flush. |
| `/retry`, `/undo`, `/rewind [N]` | Confirm a fresh request, drop the last turn from context or rewind to a turn boundary. Never replay side effects automatically. |
| `/save <json/md/html>`, `/export-session`, `/export`, `/export-trajectory`, `/trajectory` | Export a private redacted session or trajectory. Confirm overwrites. Use `/backup export` for a complete backup. |

</details>

<details>
<summary><strong>Run control · stop, queue and ask side questions</strong></summary>

| Command or alias | Effect |
|---|---|
| `/stop`, `/pause [reason/off]`, `/discard` | Stop the run and its children, persist or release an owner pause, or discard an unresolved job after a crash without replay. |
| `/queue [list/edit/rm/move/clear]`, `/q`, `/followup <Text>` | Inspect or edit the queue. Free text queues a turn. Use `/queue mode <mode>` to change behavior explicitly. |
| `/busy [queue/steer/interrupt/status]`, `/steer <Text>`, `/tell` | Choose how to handle a busy session or add guidance at the next safe point. |
| `/btw <question>`, `/side` | Ask an isolated side question without changing history or using write tools. Normal costs apply. |

</details>

<details>
<summary><strong>Thinking, output, costs and voice</strong></summary>

| Command or alias | Effect |
|---|---|
| `/think`, `/thinking`, `/t`, `/reasoning`, `/reason` | Set effort per DESIGN §5. Reasoning options show/hide/on/off/stream control approved summaries only. Use `/think off` to disable effort. Never expose private reasoning. |
| `/fast [status/on/off/default]`, `/uc`, `/uncensored` | Request supported priority processing after a cost notice or explicitly switch roles with visible status. |
| `/verbose`, `/v`, `/focus`, `/trace` | Set the detail level of redacted progress or plugin diagnostics. |
| `/usage [tokens/full/off/cost/reset]`, `/cost`, `/insights [days]` | Inspect usage, footer, costs and trends. Reset only the display. Preserve the ledger and limits. |
| `/voice [on/off/tts/status]`, `/tts [status/provider/limit/audio]`, `/talkvoice` | Choose voice mode, read-aloud behavior and an available voice. |

</details>

<details>
<summary><strong>Models · providers, roles and fallbacks</strong></summary>

| Command or alias | Effect |
|---|---|
| `/model`, `/mod`, `/model status` | Inspect the effective role, source, data destination, runtime and fallbacks. |
| `/providers`, `/models`, `/model list` | List configured providers and accessible models with status and filters. |
| `/models <profile> [page]`, `/models search <Text>`, `/models local` | Filter by provider, name or local availability. |
| `/model <profile/model-ID>`, `/model <Alias>` | Select the primary model for this session. Optionally select an allowed variant with `--runtime <Name>`. |
| `/model default`, `/default` | Clear the primary override. Preserve other roles and search settings. |
| `/model roles`, `/model role <role> [reference]` | Inspect role assignments or choose a model. Use `default` to remove that role’s override. |
| `/model fallbacks <role> [list/set/off/default]` | List fallbacks, order them with `set <Ref1> <Ref2> …`, disable them or restore inheritance. |
| `/model task <task> [auto/main/reference/default]` | Inspect or assign an auxiliary task. Default removes the assignment at that scope. |
| `/decision [status/model/default]`, `/embedding [status/model/default]` | Inspect status, compatible models or defaults. Changing a persistent index requires operator access and a confirmed migration. |
| `/stt model <reference>`, `/tts model <reference>`, `/stt default`, `/tts default` | Select or reset transcription and synthesis independently. |
| `/stt status`, `/stt language <language>`, `/tts voices`, `/tts voice <Name>` | Inspect the speech profile, choose a recognition language and list compatible voices. |

Roles include `primary`, `utility`, `decision`, `embedding`, `stt`, `tts` and `uncensored`. `fallback` opens the primary fallback list. Selecting an Uncensored model leaves the role disabled until you use `/uc` or `/uncensored`.

The default is `-s` or `--session`. With administrative rights and a confirmed diff, `-a` or `--agent` and `-g` or `--global` change only the selected scope. Show and preserve narrower overrides. Telegram buttons change the session only. A session selection must never trigger shared reindexing. Reject incompatible selections and explain which index must be built.

With these aliases configured, `/model role decision router-local` selects a local classifier, `/stt model speech-local` selects local transcription and `/tts model voice-api` selects approved external synthesis. `/model role decision default` resets only Decision.

</details>

<details>
<summary><strong>Skills, learning and memory</strong></summary>

| Command or alias | Effect |
|---|---|
| `/skill [Name] [task]`, `/<skill-name>` | Use `/skill` to open the picker, invoke a unique active skill or search for an unknown name. Never install automatically. |
| `/skills [list/search/view]`, `/bundles` | Browse the index, inspect a skill or view bundles. |
| `/skills create <slug>`, `/skills edit <slug>` | Open the private editor described in DESIGN §8. |
| `/skills draft <slug>`, `/skills diff <id>`, `/skills publish <id>` | Resume a draft, compare revisions or submit a checked version for publication. |
| `/skills history <slug>`, `/skills rollback <slug> <Version>` | View history or submit an earlier version as a new revision. |
| `/skills pin/unpin/lock/unlock/archive/restore/adopt <slug>` | Request one authorized lifecycle action. |
| `/skills install <source>`, `/skills audit <slug>` | Inspect an optional registry bundle in isolation and import a draft or repeat the audit. |
| `/skills pending/approve/reject`, `/memory pending/approve/reject/forget` | Use separate approval queues and forgetting rules per DESIGN §12. Bulk actions cover displayed revisions only. |
| `/learn [source]`, `/learn drafts`, `/learn undo <id>`, `/refine [focus]`, `/curator` | Learn, inspect drafts, undo, request a bounded review or inspect maintenance proposals. Never run Deep promotion during the day. |
| `/journey`, `/learning`, `/memory-graph`, `/dreaming` | Inspect learning activity. The graph requires opt-in and explicit writes. |
| `/init`, `/personality`, `/reload skills`, `/reload-skills` | Preview workspace rules or persona changes as a diff or reload the validated skill index. |

Use `/skills create weekly-report` to enter a description and steps, save a draft, check the diff and publish. Test with `/skill weekly-report weekly-summary`. Change the outline with `/skills edit weekly-report`. After publication, `/skills history weekly-report` shows both versions. Confirming `/skills rollback weekly-report 1` creates version 3.

</details>

<details>
<summary><strong>Tasks · goals, agents and schedules</strong></summary>

| Command or alias | Effect |
|---|---|
| `/goal`, `/subgoal`, `/plan` | Manage a goal or subgoal or request a plan only. |
| `/agents`, `/tasks`, `/subagents list/log/info`, `/bg`, `/review` | Inspect your tasks or request background work or independent review within inherited permissions. |
| `/cron`, `/loop [interval] <Text>`, `/proactive` | Manage scheduled work. Inspect loops with `/loop status` and stop one with `/loop stop <Name>`. Unattended jobs cannot grant permissions. |
| `/suggestions`, `/suggest`, `/blueprint`, `/bp` | Review automation proposals or fill in templates. Confirm time, budget and destination before activation. |

</details>

<details>
<summary><strong>Channels and approvals</strong></summary>

| Command or alias | Effect |
|---|---|
| `/activation mention/always`, `/send on/off/inherit`, `/mute [duration]` | Set group activation, outbound delivery or muting. Respect the allowlist. |
| `/topic [off/help]`, `/sethome`, `/set-home`, `/set_home`, `/handoff` | Manage Telegram DM topics, confirm defaults or request handoff to a mutually authorized route. |
| `/channels`, `/platforms`, `/platform`, `/gateway` | Inspect adapters or pause and resume individual adapters with operator permission. |
| `/approvals pending`, `/approve <id> once/session`, `/deny <id>` | Bind a decision to a request. Omit the ID only for one matching pending request. Always lasts at most one session and cannot override `always_ask`. |

</details>

<details>
<summary><strong>Plugins · mode, installation and activation</strong></summary>

`/plugin` is an alias for `/plugins`. Management requires an authorized operator interface. Authorized users in private chats can inspect visible plugins and request drafts.

| Command or alias | Effect |
|---|---|
| `/plugins`, `/plugins list`, `/plugins inspect <Name>` | Open the manager or inspect a visible package and its skill. |
| `/plugins mode`, `/plugins mode auto`, `/plugins mode approval`, `/plugins mode off` | View the effective mode or change it as an operator. |
| `/plugins create <task>`, `/plugins drafts` | Request development within the current mode or review drafts. |
| `/plugins install <Name>`, `/plugins update <Name>`, `/plugins reload <Name>` | Read a local folder, compare candidates or revalidate without activating. |
| `/plugins audit <Name>`, `/plugins test <Name>` | Request an audit report or a separately authorized sandbox test. |
| `/plugins enable <Name>`, `/plugins disable <Name>` | Review a specific revision for approval or disable the plugin and its skill. |
| `/plugins rollback <Name> <Revision>`, `/plugins remove <Name>` | Submit an earlier generation for review or disable and archive the package. |
| `/skill <Name> [task]` | Load the companion skill through the usual skill path with no additional permissions. |

</details>

<details>
<summary><strong>MCP · servers, tools and permissions</strong></summary>

Open the manager in the TUI or enabled web UI. The bare command shows a filtered overview in authorized private chats. Change profiles, grants and bindings only in management interfaces. Never pass secret values as arguments.

| Command or alias | Effect |
|---|---|
| `/mcp`, `/mcp list`, `/mcp status [Server]` | Open the manager, list servers or check connectivity. |
| `/mcp tools <Server>`, `/mcp bundles` | Inspect effective tools and assignments. |
| `/mcp add`, `/mcp edit <Server>`, `/mcp test <Server>` | Create, edit or diagnose a profile within configured limits. |
| `/mcp enable <Server>`, `/mcp disable <Server>`, `/mcp remove <Server>` | Preview activation, deactivation or removal. |
| `/mcp reload [Server]`, `/reload mcp`, `/reload-mcp` | Reload checked definitions and submit catalog changes for review. |

</details>

<details>
<summary><strong>GitHub · repositories, issues and pull requests</strong></summary>

| Command or alias | Effect |
|---|---|
| `/github`, `/github status`, `/github repos` | Inspect connectivity, effective permissions and allowed repositories. |
| `/github use <owner/repo>`, `/github default` | Choose a repository for this session or clear the selection. Resolve ambiguous targets before access. |
| `/github branches`, `/github file <path>`, `/github commits`, `/github releases` | Browse branches, files, commits and releases. |
| `/github issues [query]`, `/github issue <number>`, `/github issue create` | Find, view or draft issues. |
| `/github prs`, `/github pr <number>`, `/github pr create`, `/github pr review <number>` | List, view, draft or review pull requests. |
| `/github checks <PR>`, `/github actions`, `/github logs <run>` | View checks, workflow runs and redacted logs. |

The core reserves `/github`. Use `/skill github` for a skill of the same name. Require action-specific approval before applying changes.

</details>

<details>
<summary><strong>Web · search providers, queries and page retrieval</strong></summary>

| Command or alias | Effect |
|---|---|
| `/search`, `/search list`, `/search providers` | List all configured search profiles available to you, their status and current selection. |
| `/search status` | Compare configured and effective order and show the last provider change. |
| `/search use <profile>`, `/search primary <profile>` | Select the primary profile for this session. |
| `/search fallback <profile>`, `/search fallback off` | Choose a fallback or disable it for this session. |
| `/search default` | Clear both overrides and confirm the current defaults. |
| `/search query <Text>` | Search in effective order. Never interpret query text as a command. |
| `/fetch <URL>`, `/webfetch <URL>` | Fetch an allowed page directly and extract readable text. |

`/websearch` aliases `/search`. Subcommands including `Default` are case-insensitive. Require unique profiles. Reject unknown selections without changing state or sending data. `/default` resets the model only. Search profiles are independent of `/model` and `/models`.

</details>

<details>
<summary><strong>Devices and secrets</strong></summary>

| Command or alias | Effect |
|---|---|
| `/devices`, `/devices list`, `/devices status [Alias]` | Inspect approved SSH targets, modes and status in authorized private chat. Hide connection details. |
| `/devices use <Alias> <task>` | Bind a target to this request only. Preserve the session and require normal approvals. |
| `/devices add`, `/devices verify <Alias>`, `/devices connect <Alias> [persistent]`, `/devices disconnect <Alias>`, `/devices remove <Alias>` | Local operator TUI only. Connect on demand unless persistent mode is requested. Disconnect disables reconnect. |
| `/secrets`, `/secrets list`, `/secrets status <Handle>`, `/secrets audit` | Inspect metadata, missing bindings and pending revocations in the local operator TUI only. |
| `/secrets add`, `/secrets test <Handle>`, `/secrets rotate <Handle>`, `/secrets revoke <Handle>`, `/secrets remove <Handle>` | Open a protected local dialog. Never accept values as arguments or print stored values. |

`/pair` handles gateway channel and device pairing. `/devices` manages outbound SSH targets. Keep the short Telegram menu unchanged. Show device selection to authorized users via `/commands`.

</details>

<details>
<summary><strong>Operations, diagnostics and local controls</strong></summary>

| Command or alias | Effect |
|---|---|
| `/health`, `/doctor` | Check local health or run read-only diagnostics. Repairs, installation and updates require the [local operator CLI](first_build/tooling.md). |
| `/profiles`, `/profile use <Alias>` | View allowed agent profiles or switch sessions without automatically transferring context. |
| `/pair pending`, `/pair revoke <Handle>` | Review requests or revoke device access locally as an operator. |
| `/incognito on`, `/incognito status`, `/incognito off` | Open, inspect or discard a temporary private dialog in an authorized TUI or web UI. |
| `/heartbeat`, `/hb` | Inspect periodic checks. Use `create`, `test`, `pause` or `resume` for cron jobs. Tests never deliver messages. |
| `/checkpoints`, `/rollback <Handle>` | Inspect saved project changes or prepare rollback with conflict checks. External actions remain unchanged. |
| `/browser status`, `/browser open <URL>`, `/browser stop` | Inspect the isolated browser, open an allowed page or close a profile using an approved adapter. |
| `/tools`, `/toolsets`, `/allowlist`, `/pair` | Inspect tools, access lists and pairing. Only authorized administrators can make changes. |
| `/config`, `/reload` | Inspect redacted configuration and components. Validate the diff before applying changes. Never import secrets from chat. |
| `/login`, `/connectors`, `/restart`, `/update` | Manage sign-in, accounts, controlled restarts and update checks in the local operator interface. |
| `/debug`, `/diagnostics`, `/egress`, `/dashboard` | Inspect local diagnostics, network status and dashboards without automatic uploads. |
| `/backup`, `/snapshot`, `/snap`, `/import` | Prepare a local backup or validated import. Full restore requires the operator CLI. |
| `/diff`, `/worktree`, `/prompt`, `/compose`, `/copy`, `/paste`, `/image` | Manage project edits, worktrees, input, clipboard and local attachments in the TUI. |
| `/palette`, `/skin`, `/redraw`, `/timestamps`, `/footer`, `/statusbar`, `/sb`, `/battery`, `/indicator`, `/details`, `/detail`, `/density` | Customize appearance, status bar and detail level. |
| `/wake`, `/exit`, `/quit` | Enable the local wake word or exit the TUI. The gateway keeps running. |

</details>

<details>
<summary><strong>Channel behavior and restrictions</strong></summary>

The TUI and authorized interactive chats share a capability-aware registry. Slack and Discord use `/bloodclaw <command> [arguments]`. XMPP and Matrix also support `!bc <command> [arguments]`. WhatsApp and Threema use text commands. Never interpret email as commands or approvals. Restrict personal data and write dialogs to authorized private sessions. Operational changes require the owner or a delegated administrator. Keep approvals bound to the original route. Hide unsupported commands from help and respond locally to direct requests. Never forward them to a model.

Telegram registers hyphens as underscores, for example `/reload_skills` for `/reload-skills`. The text form stays valid. Use `/commands` for the full authorized list. Treat free text after a command as user input and never parse it recursively.

</details>

<details>
<summary><strong>Compatibility · legacy proposal commands</strong></summary>

Accept the legacy forms below for existing references. Show them only in details. Always reject stale revisions.

| Legacy command | Current command |
|---|---|
| `/plugins proposals` | `/ideas` |
| `/plugins go <id> <Revision>` | `/ideas build <id>` |
| `/plugins later <id> <Revision> [days]` | `/ideas later <id> [days]` |
| `/plugins reject <id> <Revision>` | `/ideas reject <id>` |

</details>

## Compatibility limits

- `/bash` uses the regular sandbox shell tool only. `/exec`, `/elevated`, `/elev` and `/yolo` can explain current permissions. Deny any relaxation, host access or approval bypass.
- Examples such as `/youtube-content` and `/pdf` are dynamic skill names. Local short commands such as `/deploy` and `/inbox` also exist only when explicitly registered. Platform-specific commands remain on the respective adapter.
- Optional integrations reserve `/acp`, `/codex`, `/codex-runtime`, `/moa`, `/kanban`, `/pet`, `/hatch` and `/generate-pet`. Require an explicitly approved adapter.
- Product-specific assistants and account actions `/openclaw`, `/hermes`, `/billing`, `/subscription`, `/topup` and `/upgrade` are not part of the core. `/autoprune` is disabled due to retention rules.

## Comparative basis

- [OpenClaw – commands and aliases](https://docs.openclaw.ai/tools/slash-commands)
- [Hermes – CLI, messaging and aliases](https://hermesagent.com/docs/reference/slash-commands)
- [OpenClaw – Workspace](https://docs.openclaw.ai/concepts/agent-workspace)
- [OpenClaw – Telegram](https://docs.openclaw.ai/channels/telegram/messaging)

The comparison uses published command tables. Dynamic skill and plugin names vary by installation. Resolve conflicts using OpenClaw conventions for reset and export and Hermes conventions for free-text queuing. Review product-specific options, raw exports and privilege changes independently.
