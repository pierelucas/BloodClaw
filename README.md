<div align="center">
  <img src="assets/bloodclaw.png" width="154" alt="BloodClaw — a crimson B shaped by three claws">
  <h1>BloodClaw</h1>
  <p><strong>A Python agent designed to learn between conversations.</strong></p>
  <p><a href="#try-the-offline-prototype">Quick start</a> · <a href="DESIGN.md">Design</a> · <a href="ARCHITECTURE.md">Architecture</a> · <a href="COMMANDS.md">Commands</a> · <a href="CONTRIBUTING.md">Contributing</a></p>
</div>

**Early development · Python 3.12+ · SQLite with FTS5**

You can run the agent loop against scripted conversations, inspect gateway state and create plugin drafts today. The always-on service, live chat channels, learning pipeline and deployment tooling are still in development.

## Try the offline prototype

From a checkout with [uv](https://docs.astral.sh/uv/) installed, run these commands at the repository root.

```bash
uv sync --locked
uv run --locked bloodclaw eval run
uv run --locked bloodclaw gateway --help
```

The [three trace fixtures](https://github.com/pierelucas/BloodClaw/tree/main/tests/fixtures/traces) cover a runtime query, a blocked file read and two tool calls. The replay uses the real turn loop with a scripted model and a single local tool. It needs no API key. Expect `3/3 fixtures passed`. Add `--format json` to the evaluation command for a machine-readable report.

## What works today

| Component | What you can inspect or run |
| --- | --- |
| [Gateway CLI](src/bloodclaw/cli.py) | Initialize a configuration, inspect readiness, pause, resume and run read-only diagnostics. |
| [Storage launcher preview](src/bloodclaw/storage/launcher.py) | Inspect the unwired AP-2.6B clean-launch sequence and synthetic boundary probes. This is not an approved production worker or a gateway storage fallback. |
| [Tool dispatcher](src/bloodclaw/tools/dispatcher.py) | Follow policy checks and approval decisions through the tool lifecycle. |
| [Model catalog](src/bloodclaw/models/catalog.py) | Explore roles and thinking levels alongside [routing](src/bloodclaw/providers/router.py) and [budget accounting](src/bloodclaw/usage/budget.py). |
| [Secret manager](integrations/secret_manager.py) | Inspect the standalone adapter for protected files and optional Bitwarden CLI reads. |
| [Plugin SDK preview](bloodclaw_plugin_sdk/README.md) | Create a draft and validate its manifest, handlers, tests and companion skill without loading the plugin. |

### Inspect a plugin

```bash
uv run --locked python -B -m bloodclaw_plugin_sdk check examples/plugins/word-count
```

Compare the [word counter](examples/plugins/word-count/main.py) with its [usage skill](examples/plugins/word-count/skills/word-count/SKILL.md). The check returns a content digest. Activating a plugin will require a separate review of the exact revision.

The [proposal queue](integrations/plugin_development.py) supports three development modes. **Approval** keeps ideas in a private `PLUGIN_PROPOSALS.md` until the owner decides. **Auto** allows budgeted drafts. **Off** disables plugin suggestions and development while leaving skill learning independent. The [authoring guide](skills/plugin-author/SKILL.md) explains the workflow.

## Where BloodClaw is headed

Imagine correcting a weekly report. During the conversation, BloodClaw should record the source of the correction. **Idle Dreaming** can then propose a small skill update and yield immediately when you return. **Night Dreaming** reviews the evidence, consolidates eligible memories and keeps a copy for rollback.

- **Workspace and skills.** Each owner and agent gets a private workspace, versioned skills and searchable history. Each plugin lives in one folder. Approved updates should reload code and guidance together without restarting the agent.
- **Models and voice.** Choose separate local, self-hosted or API models for decisions, embeddings, transcription and speech. Local-only routes must stay local when a worker fails.
- **Interfaces.** A Textual terminal and optional web UI share the gateway with Telegram, Signal, WhatsApp, Slack, Discord, XMPP, Matrix, Threema and email. IMAP reading and SMTP sending have separate permissions.
- **Integrations.** Manage MCP servers, GitHub access and persistent SSH device profiles. Choose primary and fallback search providers separately from page retrieval.
- **Operations.** Native and [Kiri](https://docs.runkiri.com/kiri-runtime/) deployments will separate the trusted gateway from isolated tool workers. Installation, updates, rollback and BloodClaw Doctor are [planned](first_build/tooling.md).

## Working with a coding agent

Use [private execution profiles](CONTRIBUTING.md#test-location) to tell your agent where to run builds, tests and development servers. Choose `local.md` when the agent is already on the execution host, including a server workspace. Choose `remote.md` when the agent needs SSH. Both files stay outside version control. Your agent should explain the options before the first run outside CI.

## Project guide

Read the [product specification](DESIGN.md), [trust boundaries](ARCHITECTURE.md) and [command catalog](COMMANDS.md) for target behavior. The [project rules](AGENTS.md) and [contribution guide](CONTRIBUTING.md) apply to every change. English is the repository language. Only the temporary [roadmap](BUILD_PLAN.md) and [detailed build plan](first_build/README.md) remain in German.
