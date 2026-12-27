<div align="center">
  <img src="assets/bloodclaw.png" width="154" alt="BloodClaw — a crimson B shaped by three claws">
  <h1>BloodClaw</h1>
  <p><strong>An always-on agent that learns between conversations.</strong></p>
  <p><a href="ARCHITECTURE.md">Architecture</a> · <a href="DESIGN.md">Product design</a> · <a href="BUILD_PLAN.md">Implementation plan</a> · <a href="CONTRIBUTING.md">Contributing</a></p>
</div>

> **Design stage** · This repository contains the specification, project checks, a plugin SDK preview and a standalone [secret manager adapter](integrations/secret_manager.py) for protected files and optional Bitwarden CLI reads. There is no runnable agent, installation package or container image yet.

## What happens between messages?

Imagine correcting the way your agent prepares a weekly report. BloodClaw is designed to keep the correction connected to its source, propose a reusable skill change and let you roll it back.

| When | What BloodClaw is designed to do |
| --- | --- |
| During a conversation | Use a bounded memory snapshot, retrieve relevant sessions and ask before sensitive actions. |
| While idle | Review one small piece of recent work within a token budget. A new message interrupts the review and invalidates late results. |
| At night | Consolidate evidence, review aging skills and promote eligible memories during the Deep phase. Keep a recoverable copy before changes. |

## Who controls the tools?

A trusted gateway owns identity, policy, approvals and budgets. Isolated workers receive only the access needed for an approved task. A webpage cannot grant permission or promote its own text into trusted memory.

The planned Textual terminal and optional web interface share that gateway with nine channels.

- **Messaging** — Telegram, Signal, WhatsApp Business and Threema Gateway
- **Team chat** — Slack and Discord
- **Federated chat** — XMPP and Matrix
- **Email** — IMAP for reading, with optional SMTP submission for approved replies

Each account is enabled separately. Background jobs cannot approve their own requests.

## Choose where each task runs

The design lets you pair a hosted chat model with a local ONNX classifier, a multilingual embedding model and offline speech recognition and synthesis. Each role can also use its own API. Local-only routes stay offline if a model fails. The [model catalog and routing specification](ARCHITECTURE.md) covers provider profiles, aliases, task overrides and ordered fallbacks.

## Plugin SDK preview

Each plugin ships with a companion skill explaining when to use its tools, how to call them and what to do if they fail. Explore the [word counter](examples/plugins/word-count/main.py), its [usage skill](examples/plugins/word-count/skills/word-count/SKILL.md) and the [authoring workflow](skills/plugin-author/SKILL.md). The [Python SDK preview](bloodclaw_plugin_sdk/README.md) creates and checks drafts. The [development policy](integrations/plugin_development.py) supports three modes. **Approval** queues a short proposal in `PLUGIN_PROPOSALS.md` before development, **Auto** allows budgeted drafts and **Off** keeps ordinary skill learning available without plugin suggestions. Approval is the default when plugins are enabled. Unanswered proposals stay in the book. You can defer them, approve them later or reject them permanently. A new reminder requires fresh evidence of need. The gateway, proactive delivery, model budget enforcement and live activation are still at the design stage.

## Integrations

The planned MCP manager in the terminal and optional web interface lets you test local or remote servers, inspect their tools and grant access per agent. A native GitHub connector covers repositories, issues, pull requests and Actions. It works independently of MCP. Both integrations start disabled.

## Operating an always-on agent

The [operations design](ARCHITECTURE.md#vergleich-der-betriebsfunktionen) covers account isolation, scheduled checks, read-only diagnostics and recovery after an interrupted task. File checkpoints protect project edits. A separate backup and restore process covers the agent’s persistent state.

## Deployment targets

| Native | [Kiri](https://docs.runkiri.com/kiri-runtime/) |
| --- | --- |
| Run the gateway as an unprivileged host service. A separate OS identity runs sandboxed tools. | Run the gateway and workers in separate containers. Only the gateway mounts persistent agent state. |

Both paths target Python 3.12+, uv and SQLite with FTS5. If isolation fails, tool execution stops.

## Explore the design

The detailed specifications are in German. Start with [product behavior and acceptance criteria](DESIGN.md) and the [slash command catalog](COMMANDS.md), then follow the [data flows and trust boundaries](ARCHITECTURE.md). The design draws on OpenClaw, Hermes Agent and 0x1337Claw. Each specification lists its sources.

For changes, read the [project rules](AGENTS.md) and [branch and worktree guide](CONTRIBUTING.md). Run `python3 .github/scripts/check.py` to check the documentation locally.
