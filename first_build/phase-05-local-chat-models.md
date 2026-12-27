# Phase 5 · Lokaler Chat, Modelle und Bedienung

## 1. Metadaten

| Feld | Wert |
|---|---|
| Phase | 5 — Lokaler Chat, Modelle und Bedienung |
| Ist-Status | Kern vorhanden (versioniert bei `bd8eaed`): `commands/registry.py` (14 Befehle, keine Handler), `models/catalog.py` (8 Rollen, 6 Thinking-Stufen, Auflösungskette), 19 Komponententests in `tests/component/test_commands_models.py`. Textual-TUI, i18n-Kataloge, Command-Parser/Dispatcher, echte Handler und Provider-Integration fehlen vollständig und sind **Pflichtrestumfang, nicht optional**. |
| Voraussetzungen | Phasen 1–4 gemäß deren Phasendateien abgeschlossen. Erwartete Nachweise: (a) Phase 1: `core/turn.py`-Loop mit Deadline-/Abbruchfehlern, Eval-Replay grün; (b) Phase 2: Migration 5 angewendet (Principals, Queue, Recovery), `gateway/bootstrap.py` mit kanonischer Pause, read-only Diagnose; erwartete Schnittstelle `gateway/queue.py` mit `SessionScheduler` (kanonisch aus Phase 2: `submit(session_id, message_id, lane, principal, enqueued_at) -> QueueItem`, `next_action(active_session_ids: set[str]) -> QueueItem | None`, `complete(queue_id, state, error_code=None)`); (c) Phase 3: Migration 6 angewendet (Approval Requests/Decisions, OTP, Policy-Revisionen), `tools/dispatcher.py` produktiv verdrahtet, Shell-Tool über `worker/isolation.py` registriert, Approval-Store abfragbar über `Storage.list_pending_approvals()`, `policy/leaks.py::LeakDetector` mit `scan()`/`redact()` verfügbar; (d) Phase 4: Migration 7 angewendet (Secret-Metadaten, Usage-Reservierungen, Provider-Versuchsattribution), `usage/budget.py` mit atomarer Reservierung (`check_and_reserve(max_cost_usd, *, role, provider, model, max_tokens=None, reference=None)`), `providers/router.py` mit `for_turn`/`BoundRouterAdapter`/`stream_with_attribution` und Fehlerklassifikation, `GatewayBootstrap.secret_manager()` löst `SecretRef` für Provider-Profile auf und `SecretBindingService.set_state` ist der einzige Secret-Mutationspfad. |
| Reservierte Migration | Gateway-Version **8** — Session-Overrides für Modell, Thinking, Uncensored und Suche. Nummer nicht änderbar (first_build/README.md §6). |
| Äußerste Produktionsgrenze | Lokale Textual-TUI als Prozess am selben Gateway (Unix-Socket, owner-only), CLI `bloodclaw chat`/`bloodclaw models …`; kein Kanal-Adapter, kein Web-Listener in dieser Phase. Nutzeraktionen werden am TUI-Renderer bei 80×24 und 120×40 sowie am CLI-Prozess nachgewiesen. |

## 2. Ziel und Nicht-Ziele

**Messbarer Endzustand:** Ein Betreiber startet `bloodclaw chat`, führt einen budgetierten Dialog über die Textual-TUI gegen das laufende Gateway, wechselt Modell und Thinking-Stufe pro Session, schaltet Uncensored ausschließlich per `/uc` sichtbar um, bricht einen Lauf mit `/stop` ab und setzt die Session nach Gateway-Neustart mit `/resume` fort. Alle Nutzertexte kommen aus zentralen i18n-Katalogen. Jeder in der Registry stehende Befehl hat einen implementierten, über Parser und Dispatcher erreichbaren Handler; ein Startup-Gate schlägt fehl, wenn ein Registry-Eintrag ohne Handler existiert. Alle acht Modellrollen sind über Provider-Protokollfamilien (OpenAI Chat Completions, OpenAI Responses, Anthropic Messages, Gemini, Ollama) sowie lokale Worker ansprechbar; Decision, Embedding, STT und TTS besitzen je einen lokalen und einen API-Weg. TUI-Nachweise liegen bei 80×24 und 120×40 vor.

**Ausdrücklich ausgeschlossen (Nicht-Ziele):**
- Kanal-Adapter (Telegram, Signal, …) — Phase 6/7; die Registry enthält in Phase 5 keine Kanal-Befehle.
- Web-UI, Web-Listener, Webhooks — Phase 6 (optional) bzw. Phase 12.
- Memory-, Skill-, Dreaming-, Job-, Lern-, MCP-, Plugin-, GitHub-Funktionen — Phasen 8–15; deren Befehle werden in Phase 5 **nicht** registriert (Ownership-Matrix in Abschnitt 4a).
- Websuche/Webfetch — Phase 12; die Such-Override-Spalten aus Migration 8 sind reserviert und haben in Phase 5 keine Laufzeitwirkung.
- Echte Provider-Live-Aufrufe in Tests — nur gemockte Transporte; Live-Tests bleiben opt-in (`pytest -m live`, Phase-16-Abnahme).
- Automatische Modell-Downloads — Artefaktbezug nur nach expliziter Auswahl mit Größenanzeige (ARCHITECTURE.md §5.4); Phase 5 liefert Prüfung und Import vorhandener Artefakte, kein Download-UI.

## 3. Verbindliche Quellen

| Quelle | Abschnitte | Bedeutung für diese Phase |
|---|---|---|
| `AGENTS.md` | Muss-Anforderungen „Workspace und Befehle“, „Modellrollen“, „Modellauswahl“, „Provider-Routing“, „Uncensored“, „Thinking Modes“, „Thinking-Auflösung“, „Ultra“, „UI“, „Kosten und Budgets“; Arbeitsregeln 1, 2, 3, 6–9, 11–12, 15–18, 20; High-Throughput Mode | Befehlsdispziplin, Rollenkatalog, Routing-Transparenz, Test- und Nachweisregeln |
| `ARCHITECTURE.md` | §4 „Befehlsverarbeitung und Telegram“ (Registry besitzt Namen/Aliase/Flächen/Rechte/i18n/Handler), §5 Modellrollen inkl. §5.1–5.4 (Provider-Profile, Protokollfamilien, Auflösung/Failover, lokale/entfernte Inferenz, Decision/Embedding/STT/TTS-Ausfallregeln), §6 Thinking Modes inkl. Auflösungsreihenfolge, §11.1 Kosten/Budgets, §11.3 Konfigurationslebenszyklus, §13 Datenfluss „Nachricht → Antwort“, §14.1 Start/Bereitschaft | Verbindliche Zielarchitektur für Router, Thinking-Controller, Provider-Adapter, TUI-Status |
| `DESIGN.md` | §2 Oberflächen (Terminal-UI Pflicht, Statusanzeige), §4 Modellrollen und Bedienung inkl. §4.1 Modellverwaltung und §4.2 unabhängige lokale/entfernte Modelle, §5 Thinking Modes, §12 Steuerbefehle, §13 Konfigurationsbereiche (`thinking`, `providers`/`models`, `ui`, `cost`), §14 Akzeptanzkriterien (Modellauswahl, Routing, Lokale Modelle, Befehle) | UX-Soll für TUI, Statusanzeige, Modellverwaltung, Abnahmekriterien |
| `COMMANDS.md` | Alle Befehlsgruppen (Details-Blöcke), „Bedienregeln und Kanalgrenzen“, „Kompatibilitätsgrenzen“ | Soll-Befehlskatalog; Grundlage der Ownership-Matrix (Abschnitt 4a) |
| `BUILD_PLAN.md` | Umsetzungsstand Etappe 5; Abschnitt „5 · Lokaler Chat, Modelle und Bedienung“ inkl. Abnahme; Abhängigkeitszeile „Lokaler Chat: 4 → 5 nach 3“; Prüfungen-und-Rückweg-Tabelle | Restumfang und Abnahme dieser Phase |
| `first_build/README.md` | §1 Verbindlichkeit/Planungsentscheidungen, §2 Statuskorrektur (Phase-5-Zeile), §3 Integrationsreihenfolge, §4 Zielstruktur, §6 Migrationsregister (Version 8), §7 Querschnittsentscheidungen (Modellrollen, Thinking, Suche, Speicherfehler), §8 Template, §9 Verbotsregeln | Verbindlicher Rahmen dieser Datei |

## 4. Bestand und Lücken

**Versionierter Bestand (Commit `bd8eaed`, verbindlich):**

| Datei | Vorhandene Symbole | Beleglage |
|---|---|---|
| `src/bloodclaw/commands/registry.py` | `Surface` (CLI/TUI/TELEGRAM/WEB/ALL), `CommandRight` (READ/WRITE/ADMIN/OWNER), `CommandSpec(name, description, aliases, surfaces, right, i18n_key, args)`, `CommandRegistry.register/resolve/is_known/for_surface/all_commands`, `default_registry()` mit 14 Einträgen: `help (?)`, `status (s)`, `model (m)`, `thinking`, `reasoning`, `abort (stop)`, `cost`, `pause`, `resume`, `btw`, `side`, `uncensored (uc)`, `eval`, `gateway` | 9 Registry-Tests in `tests/component/test_commands_models.py` |
| `src/bloodclaw/models/catalog.py` | `ModelRole` (8 Werte), `ThinkingLevel` (6 Werte), `resolve_thinking(inline, session_override, agent_default, model_default, global_default, supported_levels)` → `ThinkingResolution(level, source, clamped, original)`, `ThinkingError`, `ModelAssignment(role, provider, model, local)`, `ModelCatalog.assign/get/roles/require` | 10 Thinking-/Katalog-Tests ebenda (6 Thinking + 4 Katalog) |
| `src/bloodclaw/storage/worker.py` | Bei `bd8eaed`: `SCHEMA_VERSION = 4`, `_MIGRATIONS` (v1 `gateway_state`, v2 `sessions`, v3 `messages` mit globalem `message_id TEXT PRIMARY KEY`, v4 `messages_fts` + Trigger) inline; `Storage.open/close/_migrate/schema_version/is_paused/set_paused/ensure_session/list_sessions/accept_message/get_message/search_messages/stats`, `SessionKey(account, channel, conversation, topic)`, `IncomingMessage`, `StorageError`. **Verbindlicher Zwischenstand nach Phase 2 (Voraussetzung dieser Phase):** Die Inline-Liste `_MIGRATIONS` ist bytetreu nach `src/bloodclaw/storage/migrations.py` als zentrales Register `MIGRATIONS: list[str]` verschoben; `worker.py` importiert ausschließlich dieses Register und führt die Migrationen über `apply_migrations` aus (je Version ein `executescript` mit `BEGIN IMMEDIATE`, DDL und `schema_version`-Update in einem Script, `COMMIT`; bei Fehler `Rollback`); `SCHEMA_VERSION = 7` nach Phase 4 | `tests/component/test_storage.py` (echte SQLite) |
| `src/bloodclaw/core/turn.py` | Bei `bd8eaed`: `run_turn(turn_input, model, registry, clock, max_steps, timeout_seconds, abort_event)`, `TurnInput(user_input, session_id)`, `TurnResult`, `ModelResponse`, `ToolCall`, `ToolResult`, Protokolle `ModelAdapter`, `ToolHandler`, `ToolRegistry`, `Clock`, `SystemClock`. **Verbindlicher Zwischenstand nach Phasen 1/3/4 (Voraussetzung):** `TurnResult.session_id` ist Pflichtfeld ohne leeren Default (Phase 1, mit `validate_session_id`); `ToolHandler.call(arguments, *, call_id, model_output_context)` und `_dispatch(call, registry, *, model_output_context)` (Phase 3); `ModelAdapter` wird aus `providers/adapter.py` importiert (Phase 4, keine Dublette in `core/turn.py`) | `tests/component/test_turn.py` |
| `src/bloodclaw/providers/router.py` | `ProviderProfile(name, model, capabilities, max_cost_per_call_usd, data_sharing_allowed, fallback_chain)`, `ProviderCapabilities(streaming, tool_calls, local)`, `RouteContext`, `RouteDecision` (ALLOW/DENY_CAPABILITY/DENY_DATA_SHARING/DENY_COST/DENY_LOCAL_ONLY), `check_route`, `Router.resolve/resolve_with_fallback`, `ModelCallResult` (requested/serving getrennt), `ProviderError`. **Nach Phase 4 (Voraussetzung, verbindlicher Vertrag Abschnitt 6 dort):** `Router.for_turn(*, profile_name, ctx, role, owner_scope, trace_id, boot_id, max_tokens=None, reference=None) -> ModelAdapter` liefert einen `BoundRouterAdapter` mit immutablem Turn-Kontext — `run_turn` erhält **ausschließlich diesen View als `model`**; `BoundRouterAdapter.stream` delegiert an `Router.stream_with_attribution` (kanonischer Ausführungsweg je Modellschritt: check_route → Reservierung → Adapter-Stream → `provider_attempts` → reconcile/reconcile_failed → Fallback; `on_result` genau einmal), `complete` an die aggregierende `execute_with_attribution` („kein zweiter Modellaufruf"); ein **äußerer** `execute_with_attribution`-Aufruf um `run_turn` ist verboten und durch `test_no_duplicate_model_call_around_turn` abzusichern | `tests/component/test_budget_router.py` |
| `src/bloodclaw/usage/budget.py` | `BudgetEnforcer.check_and_reserve/reconcile/reconcile_failed/remaining_today/status`, `BudgetLimits`, `TokenUsage`, `BudgetReservation`, `UsageEntry`, JSONL-Ledger append-only. **Nach Phase 4 (Voraussetzung):** verbindliche Signatur `check_and_reserve(max_cost_usd, *, role, provider, model, max_tokens=None, reference=None)` in `storage.run_serial` mit `BEGIN IMMEDIATE`/`COMMIT`; `reference` bleibt Korrelationsmerkmal und ist **nicht eindeutig** (kein Eindeutigkeitsanspruch, keine Retry-Freigabe) | `tests/component/test_budget_router.py` |
| `src/bloodclaw/gateway/bootstrap.py` | `GatewayBootstrap.start/stop/pause/resume/is_paused/diagnose`, `Readiness`, `BootstrapResult`, Lockfile `gateway.lock` (O_EXCL) | `tests/component/test_gateway_bootstrap.py` |
| `src/bloodclaw/config/loader.py` | `GatewayConfig(storage, paused, extra)`, `StorageConfig(data_root, database_name)`, `load_config/save_config`, `ConfigError`; bekannte Top-Level-Keys nur `storage`, `paused` | `tests/component/test_config.py` |
| `src/bloodclaw/cli.py` | `main()` mit `eval run`, `gateway init/status/pause/resume/diagnose` | `tests/component/test_cli_eval.py` |
| `src/bloodclaw/tools/dispatcher.py` | `ToolDispatcher.dispatch/visible_tools/update_profile/history`, `ApprovalRequest(tool_name, arguments, principal, deadline, revision)`, `ApprovalResponse(outcome, revision)`, `ApprovalOutcome`, `ApprovalManager`-Protokoll, `DenyAllApprovals` | `tests/component/test_dispatcher.py` |
| `src/bloodclaw/policy/engine.py` | `Principal(subject, role, channel)`, `RiskProfile`, `evaluate`, `check_path`, `check_command`, `check_tool_visibility` | `tests/component/test_policy.py` |
| `src/bloodclaw/worker/isolation.py` | `IsolatedWorker`, `WorkerConfig`, `WorkerResult`, `build_minimal_env` | `tests/component/test_worker.py` |

**Belegte Lücken (jeweils zu schließen in dieser Phase):**

1. **Keine Handler:** `default_registry()` registriert 14 Befehle, aber es existieren kein Parser, kein Dispatcher und keine Handler-Funktion. Jeder registrierte Name ist derzeit eine Scheinfunktionalität im Sinne von first_build/README.md §9.
2. **Keine i18n-Kataloge:** `i18n_key`-Felder zeigen auf nicht existierende Kataloge; Nutzertexte sind verstreute Literale (z. B. `description="Hilfe zu Befehlen"`).
3. **Keine TUI:** `tui/` existiert nicht; `textual` ist keine Abhängigkeit (`pyproject.toml` `dependencies = []`).
4. **Provider-Adapter unvollständig:** `providers/adapter.py` (kanonischer `ModelAdapter`-Vertrag mit `stream()`/`complete()`) und `providers/http.py` (`HttpModelAdapter`, OpenAI-kompatible Chat-Completions mit SSE) existieren bereits aus **Phase 4 (ADD)** und werden in dieser Phase nur als **MODIFY** erweitert — nicht neu angelegt. Es fehlen die weiteren Protokollfamilien (OpenAI Responses, Anthropic Messages, Gemini, Ollama), der Produktivtransport `UrllibTransport` sowie `local.py`, `artifacts.py`, `decision.py`, `embedding.py`, `stt.py`, `tts.py`.
5. **Keine Session-Overrides:** Migration 8 fehlt; `Storage` besitzt keine Override-Methoden; `resolve_thinking` wird von niemandem mit Session-Werten gefüttert.
6. **Kein Agent-Core:** `core/agent.py`, `core/context.py`, `core/thinking.py` fehlen; `run_turn` wird nur vom Eval-Replay aufgerufen, nicht von einem produktiven Eingang.
7. **Kein Gateway-Dienst:** `gateway/server.py` und `gateway/rpc.py` fehlen; `gateway/identity.py` existiert bereits aus Phase 2 (`PrincipalRegistry`, `PrincipalRef`, `IdentityError`) und muss in dieser Phase nur um die lokale OS-UID-Auflösung erweitert werden (MODIFY, kein ADD); TUI und CLI haben keinen produktiven Zugang zum Gateway außer über `GatewayBootstrap` im selben Prozess.
8. **Config-Schema zu klein:** `config/loader.py` akzeptiert nur `storage` und `paused`; die Sektionen `providers`, `models`, `thinking`, `ui`, `cost` aus DESIGN.md §13 sind unbekannt und würden den Start blockieren (`unknown_keys`).
9. **CLI ohne Chat:** `bloodclaw chat` und `bloodclaw models …` fehlen.
10. **Befehlskatalog unvollständig:** COMMANDS.md definiert etwa 150 Aufrufe; die Ownership-Matrix (Abschnitt 4a) fehlt als verbindliche Zuordnung.

**Nicht-Baseline:** Unversionierte Entwürfe unter `src/bloodclaw/channels/`, `dreaming/`, `extensions/`, `jobs/`, `learning/`, `memory/`, `web/` (Status `??` in `git status`) sind gemäß first_build/README.md §1 keine freigegebene Ausgangsbasis. Sie werden in dieser Phase nicht gelesen, nicht übernommen und nicht als Nachweis gezählt.

### 4a. Verbindliche Ownership-Matrix der Befehlsgruppen aus COMMANDS.md

Regeln: (1) Die Registry enthält am Ende von Phase 5 **ausschließlich** die in der Spalte „Ownende Phase = 5“ genannten Befehle — jeder mit Handler im selben Paket. (2) Jede spätere Phase registriert ihre Befehle im ersten ihrer Arbeitspakete **zusammen mit** den Handlern; ein Registry-Eintrag ohne Handler blockiert den Start (`CommandDispatcher.assert_complete()`). (3) Unbekannte oder nicht registrierte Befehle werden lokal mit i18n-Hinweis abgelehnt, niemals an ein Modell weitergereicht. (4) Die Matrix ist eine Planungsentscheidung und wird im ersten Implementierungspaket (AP-5.1) mit `COMMANDS.md` synchronisiert, soweit sie von dessen Soll abweicht (Abweichungen in Abschnitt 13 genannt).

| Befehlsgruppe (COMMANDS.md) | Konkrete Aufrufe | Ownende Phase | Begründung/Grenze |
|---|---|---|---|
| Schnellstart/Hilfe | `/start`, `/help [Seite]`, `/h`, `/commands [Suche]` | **5** | Einstieg und Katalog ohne Feature-Abhängigkeit |
| Unterhaltungen (Kern) | `/status [plugins]`, `/whoami`, `/id`, `/version`, `/profile`, `/profiles`, `/profile use <Alias>`, `/new [Modell]`, `/new --title`, `/clear`, `/reset [soft]`, `/name`, `/title [Text]`, `/history`, `/resume [search]`, `/sessions`, `/switch`, `/session [idle/max-age/unbind]`, `/fork [Titel]`, `/branch`, `/context [list/detail/map/json]`, `/ctx` | **5** | Session-Store und Principal stehen ab Phase 2; `/status [plugins]` zeigt in Phase 5 den i18n-Hinweis „Plugins nicht registriert“, Plugin-Details erst Phase 14 |
| Unterhaltungen (Kontext) | `/compact [Fokus]`, `/compress` | **8** | Benötigt Memory-Flush und Compaction (Migration 11) |
| Unterhaltungen (Turn-Korrektur) | `/retry`, `/undo`, `/rewind [N]` | **5** | Reine Kontextoperationen auf ganzen Turns; keine automatische Wiederholung von Nebenwirkungen (`/retry` bestätigt die letzte Eingabe als neuen Auftrag) |
| Unterhaltungen (Export) | `/save <json/md/html>`, `/export-session`, `/export` | **5** | Privater, redigierter Export aus dem Session-Store; Überschreiben nur mit Bestätigung |
| Unterhaltungen (Trajectory) | `/export-trajectory`, `/trajectory` | **5** | Export der Dispatch-Liste aus `ToolDispatcher.history()` und Eval-Replay-Daten |
| Vollständige Sicherung | `/backup`, `/snapshot`, `/snap`, `/import` | **16** | Backup/Restore-Manifeste (Migration 19) |
| Laufsteuerung | `/stop`, `/pause [Grund/off]`, `/discard`, `/queue [list/edit/rm/move/clear/mode]`, `/q`, `/followup <Text>`, `/busy [queue/steer/interrupt/status]`, `/steer <Text>`, `/tell`, `/btw <Frage>`, `/side` | **5** | Queue ausschließlich über `SessionScheduler.submit`/`next_action`/`complete` und Pause aus Phase 2; `/discard` verwirft ungeklärte Aufträge ohne Wiederholung; `/btw`/`/side` isolierte Nebenfrage ohne History-Mutation und ohne Schreibtools, mit regulärer Kostenbuchung |
| Denkaufwand | `/think`, `/thinking`, `/t`, `/reasoning`, `/reason` | **5** | `resolve_thinking` + Migration 8; `/reasoning` steuert nur verfügbare freigegebene Zusammenfassungen (show/hide/on/off/stream) |
| Priorität | `/fast [status/on/off/default]` | **5** | Bildet auf deklarierte benannte Route (`model_route` in Migration 8, z. B. `light`) ab; ohne deklarierte Route lokalisierte Ablehnung. Planungsentscheidung PE-5-1 (Abschnitt 13) |
| Uncensored | `/uc`, `/uncensored` | **5** | Einziger Schreibpfad für `session_overrides.uncensored`; Modellauswahl aktiviert die Rolle nicht |
| Ausgabe/Diagnose | `/verbose`, `/v`, `/focus` | **5** | TUI-Anzeigedichte (redigierter Fortschritt) |
| Plugin-Diagnose | `/trace` | **14** | Plugin-Laufzeit erforderlich |
| Verbrauch | `/usage [tokens/full/off/cost/reset]`, `/cost`, `/insights [Tage]` | **5** | Usage-Ledger aus Phase 4; Reset betrifft nur die Anzeige |
| Stimme | `/voice [on/off/tts/status]`, `/tts [status/provider/limit/audio]`, `/talkvoice` | **5** | STT/TTS-Rollen werden in dieser Phase verdrahtet; Schalter flüchtig (PE-5-6) |
| Modelle (gesamt) | `/model`, `/mod`, `/model status`, `/providers`, `/models`, `/model list`, `/models <Profil> [Seite]`, `/models search <Text>`, `/models local`, `/model <Profil/Modell-ID>`, `/model <Alias>`, `/model --runtime`, `/model default`, `/default`, `/model roles`, `/model role <Rolle> [Referenz/default]`, `/model fallbacks <Rolle> [list/set/off/default]`, `/model task <Aufgabe> [auto/main/Referenz/default]`, `/decision [status/model/default]`, `/embedding [status/model/default]`, `/stt model/status/language/default`, `/tts model/status/voices/voice/default` | **5** | Rollenkatalog + Router + Migration 8; `-a/--agent` und `-g/--global` nur mit Verwaltungsrecht und bestätigtem Diff; Telegram-Buttons erst Phase 6; ein Wechsel des dauerhaften Embedding-Index wird in Phase 5 mit `index_rebuild_required` (Hinweis Phase 8) abgelehnt, die Rollenzuordnung selbst ist implementiert |
| Skills/Lernen/Gedächtnis | `/skill [Name] [Aufgabe]`, `/<skill-name>`, `/skills [list/search/view/create/edit/draft/diff/publish/history/rollback/pin/unpin/lock/unlock/archive/restore/adopt/install/audit/pending/approve/reject]`, `/bundles`, `/learn [Quelle]`, `/learn drafts`, `/learn undo <id>`, `/refine [Fokus]`, `/memory pending/approve/reject/forget`, `/journey`, `/learning`, `/memory-graph`, `/init`, `/personality`, `/reload skills` (Unterbefehl von `/reload`; die Formen `/reload-skills` und `/reload_skills` normalisieren darauf) | **8** | Memory- und Skill-Subsysteme (Migration 11) |
| Curator/Dreaming | `/curator`, `/dreaming [status/on/off/idle]` | **11** | Curator-Läufe und Dreaming-Steuerung |
| Aufgaben | `/goal`, `/subgoal`, `/plan`, `/agents`, `/tasks`, `/subagents list/log/info`, `/bg`, `/review`, `/cron`, `/loop [Intervall] <Text>`, `/proactive`, `/suggestions`, `/suggest`, `/blueprint`, `/bp`, `/heartbeat`, `/hb` | **9** | Control Plane, Cron, SOP, Delegation, Goals (Migration 12) |
| Kanäle (Status) | `/channels`, `/platforms`, `/platform` | **6** | Adapterstatus ab Phase 6; pausieren/fortsetzen nur mit Betriebsrecht |
| Kanäle (Gruppen) | `/activation mention/always`, `/send on/off/inherit`, `/mute [Dauer]` | **6** | Gruppenregeln der Kanal-Adapter |
| Kanäle (Telegram) | `/topic [off/help]`, `/sethome`, `/set-home`, `/set_home`, `/handoff` | **6** | Telegram-Themen und Sessionübergabe |
| Freigaben | `/approvals pending`, `/approve <id> once/session`, `/deny <id>` | **5** (TUI/CLI-Flächen), **6** (Kanal-Flächen) | Handler in Phase 5 gegen Approval-Store aus Migration 6; Kanal-Buttons/Token-Antworten in Phase 6 am selben Handler; `always` nie bei `always_ask` |
| Gateway-Verwaltung | `/gateway [status/pause/resume/diagnose]` | **5** | Bestehender Registry-Eintrag `gateway` (ADMIN) wird mit Handlern auf `GatewayBootstrap` verdrahtet. Planungsentscheidung PE-5-2: Der COMMANDS.md-Alias `/gateway` für Kanalstatus wird **nicht** übernommen (Kollision mit dem bestehenden Gateway-Befehl); Kanalstatus läuft über `/channels` (Phase 6) |
| Plugins | `/plugins`, `/plugin`, `/plugins list/inspect/mode/create/drafts/install/update/reload/audit/test/enable/disable/rollback/remove` | **14** (Manager/Laufzeit), **15** (`mode`, `create`, `drafts`, Entwicklungsdialoge) | Plugin-Laufzeit bzw. agentische Entwicklung |
| Plugin-Kompats | `/plugins proposals`, `/plugins go <Kennung> <Revision>`, `/plugins later …`, `/plugins reject …` | **15** | Laufen auf `/ideas`-Handlern mit Revisionsprüfung |
| Ideen | `/ideas [build/later/reject/reset]` | **15** | Vorschlagsbuch (Migration 18) |
| MCP | `/mcp [list/status/tools/bundles/add/edit/test/enable/disable/remove/reload]`, `/reload mcp`, `/reload-mcp` | **13** | MCP-Manager (Migration 16) |
| GitHub | `/github [status/repos/use/default/branches/file/commits/releases/issues/issue/prs/pr/checks/actions/logs]` | **13** | GitHub-Integration (Migration 16) |
| Web | `/search [list/providers/status/use/primary/fallback/default/query]`, `/websearch`, `/fetch <URL>`, `/webfetch <URL>` | **12** | Suchprofile und Fetch-Tools; Such-Override-Spalten aus Migration 8 sind bis dahin reserviert |
| Geräte | `/devices [list/status/use/add/verify/connect/disconnect/remove]` | **12** | SSH-Geräte (Migration 15); Mutationen nur lokale Betreiber-TUI |
| Secrets | `/secrets [list/status/audit/add/test/rotate/revoke/remove]` | **12** | Secret-Metadaten aus Phase 4; Befehlsfläche zusammen mit der Geräteverwaltung; Mutationen nur lokale Betreiber-TUI, keine Werte als Argumente |
| Pairing | `/pair [pending/revoke] <Handle>` | **6** (Kanal-Pairing), **12** (Geräte-Pairing) | Pairing-Tabellen aus Migration 9 bzw. 15 |
| Inkognito | `/incognito [on/status/off]` | **8** | Flüchtiger Sitzungstyp des Memory-Subsystems; nur TUI/Web-UI |
| Checkpoints | `/checkpoints`, `/rollback <Handle>` | **12** | Datei-Checkpoints (Migration 15) |
| Browser | `/browser [status/open/stop]` | **12** | Optionaler isolierter Browser |
| Werkzeuge | `/tools`, `/toolsets`, `/allowlist` | **5** | Read-only-Sicht auf effektive Tools aus `ToolDispatcher.visible_tools()` und Risk-Profil; Änderungen nur über autorisierte Verwaltung (Phase 16) |
| Konfiguration | `/config` | **5** | Redigierte Lesesicht der typisierten Konfiguration, nur lokale TUI/CLI |
| Reload | `/reload` | **5** | Konfigurations-Reload mit validiertem Diff über das Gateway; kanonisch ist `/reload` mit Unterbefehl — `/reload skills` (Phase 8) und `/reload mcp` (Phase 13) sind Unterbefehle dieses Phase-5-Befehls; die Schreibformen `/reload-skills`, `/reload_skills` und `/reload-mcp` normalisieren auf denselben Unterbefehl (Details in phase-08 Abschnitt 6.8); der Phase-5-`ReloadHandler` delegiert die Unterbefehle an die Handler der eigenen Phasen |
| Betrieb | `/health`, `/doctor`, `/login`, `/connectors`, `/restart`, `/update`, `/debug`, `/diagnostics`, `/egress`, `/dashboard` | **16** | Betriebs-/Diagnose-Oberfläche nur mit Ops-Paket |
| TUI-Projekt | `/diff`, `/worktree` | **12** | Projektänderungen/Datei-Checkpoints |
| TUI-Eingabe | `/prompt`, `/compose`, `/copy`, `/paste` | **5** | Eingabeeditor und Zwischenablage der TUI |
| TUI-Anhänge | `/image` | **6** | Lokale Anhänge über den Dokumentenextraktor aus Phase 6 |
| TUI-Darstellung | `/palette`, `/skin`, `/redraw`, `/timestamps`, `/footer`, `/statusbar`, `/sb`, `/battery`, `/indicator`, `/details`, `/detail`, `/density` | **5** | Reine TUI-Darstellung, Handler in `tui/app.py` registriert |
| TUI-Ende | `/wake`, `/exit`, `/quit` | **5** | `/exit`/`/quit` verlassen die TUI (Gateway läuft weiter); `/wake` ist in Phase 5 als `reserved` markiert (PE-5-3) |
| Shell-Kompat | `/bash` | **5** | Ausschließlich Oberfläche für das reguläre Sandbox-Shelltool aus Phase 3; Handler dispatcht über `ToolDispatcher`, Policy gilt unverändert |
| Rechte-Kompat | `/exec`, `/elevated`, `/elev`, `/yolo` | **5** | Erklären den effektiven Status (Autonomiestufe, `always_ask`, Sandbox); jede Lockerung wird mit i18n-Hinweis abgelehnt; kein Hostzugriff |
| Plattform-Einstiege | `/bloodclaw <Befehl>` (Slack/Discord), `!bc <Befehl>` (XMPP/Matrix), Telegram-Unterstrich-Normalisierung (`/reload_skills`) | **7** bzw. **6** (Telegram) | Adapter-spezifische Eingangsnormalisierung |
| Reservierte Namen | `/acp`, `/codex`, `/codex-runtime`, `/moa`, `/kanban`, `/pet`, `/hatch`, `/generate-pet` | **14** (nur bei explizit freigegebenem Adapter) | Ohne Adapter unregistriert → lokale Ablehnung |
| Produktspezifisch | `/openclaw`, `/hermes`, `/billing`, `/subscription`, `/topup`, `/upgrade`, `/autoprune` | **keine** | Bleiben unregistriert; die Unknown-Command-Ablehnung meldet die fehlende Unterstützung lokalisiert |
| Dynamische Namen | `/<skill-name>`, `/youtube-content`, `/pdf`, `/deploy`, `/inbox` | **8** (Skill-Namen), **14** (Plugin-Namen) | Auflösung nach Skill-Präzedenz erst ab Phase 8; Kollision mit Kernbefehlen wird abgelehnt |

## 5. Datei- und Änderungstabelle

Legende: `ADD` = neu anlegen, `MODIFY` = erweitern (bestehende öffentliche Typen werden erweitert, keine Dubletten), `DELETE` = entfernen. Keine Datei außerhalb dieser Tabelle wird geändert.

| Pfad | Aktion | Verantwortung in dieser Phase |
|---|---|---|
| `src/bloodclaw/storage/worker.py` | MODIFY | Importiert das zentrale Register `MIGRATIONS` aus `storage/migrations.py`; `SCHEMA_VERSION = 8`; Methoden `get_session_overrides/set_session_overrides/clear_session_override`; Migrationen 5–7 werden als bereits angewendet vorausgesetzt |
| `src/bloodclaw/storage/migrations.py` | MODIFY | Zentrales Register `MIGRATIONS: list[str]` aus Phase 2 um den achten Eintrag (Version 8, Index 7) mit der DDL aus Abschnitt 7 erweitern; keine separate DDL-Konstante und keine Migrationsliste in `worker.py` |
| `src/bloodclaw/i18n/catalog.py` | ADD | Minimaler, deterministischer Katalog: Laden von `locales/*.ftl`, Schlüsselvalidierung, `format(key, **params)` fail closed bei fehlendem Schlüssel |
| `src/bloodclaw/i18n/locales/de.ftl` | ADD | Zentraler deutscher Katalog aller Phase-5-Nutzertexte (Befehlshilfen, Fehler, Statuszeilen, TUI-Beschriftungen) |
| `src/bloodclaw/commands/registry.py` | MODIFY | `CommandSpec` um `handler_id: str` und `mutating: bool` erweitern; `default_registry()` auf die Phase-5-Befehle aus Abschnitt 4a erweitern; kanonischer Name `stop` mit Alias `abort` (PE-5-5) |
| `src/bloodclaw/commands/parser.py` | ADD | `parse_command(text, surface, registry, bot_username=None)` → `ParsedCommand`; wirft `CommandParseError` mit stabilem Code |
| `src/bloodclaw/commands/dispatcher.py` | ADD | `CommandDispatcher`, `CommandContext`, `CommandResult`, `CommandHandler`-Protokoll, `assert_complete()`-Startup-Gate, Handler-Klassen aus Abschnitt 6.4 (außer Modell-Handler in `models/routes.py` und TUI-lokale in `tui/app.py`) |
| `src/bloodclaw/models/catalog.py` | MODIFY | `ModelCapabilities` (deklarierte Thinking-Stufen, Vision, Tools, Streaming, Kontextfenster, Modalitäten) ergänzen; `ModelAssignment` um `runtime` und `route` erweitern |
| `src/bloodclaw/models/routes.py` | ADD | `ModelRouteService`: löst Rollen→Provider/Modell inkl. Session-Overrides, benannter Routen, Fallback-Kette und Attribution auf; `ModelCommandHandler` für `/model*`, `/decision`, `/embedding`, `/stt`, `/tts` |
| `src/bloodclaw/core/thinking.py` | ADD | `ThinkingController`: verbindet `resolve_thinking` mit Session-Overrides, Agent-/Modell-/Global-Defaults und Provider-Capabilities; `apply()` mappt die Stufe auf Provider-Parameter; Ultra ohne Mehrrechte |
| `src/bloodclaw/core/context.py` | ADD | `ContextBuilder`: baut Nachrichtenliste aus Session-History (ganze Turns), Systemprompt; bricht bei Kontextüberlauf vor dem Dispatch mit `context_overflow` ab |
| `src/bloodclaw/core/agent.py` | ADD | `AgentCore.run(...)`: produktive Schleife, die `run_turn` ausschließlich den von `router.for_turn(...)` gelieferten `BoundRouterAdapter` als `model` übergibt (Phase 4; kein äußerer `execute_with_attribution` um den Loop) + `ToolDispatcher` (Phase-3-`ToolHandler.call`-Signatur) + `ThinkingController` + `ContextBuilder`; `TurnResult.session_id`-Attribution (Phase 1); Abbruch und Attribution über `BoundRouterAdapter.result()` |
| `src/bloodclaw/providers/adapter.py` | MODIFY | ADD war Phase 4 (kanonischer `ModelAdapter`-Vertrag mit `stream()` als Async-Iterator über `ModelStreamEvent` plus `complete()`); Phase 5 erweitert den vorhandenen Vertrag um `ProviderProtocol`-Enum (5 HTTP-Familien + `local_worker`), `ProviderRequest`, `ProviderEvent` — keine Neuanlage, keine Dublette zum Phase-4-`ModelAdapter` |
| `src/bloodclaw/providers/http.py` | MODIFY | ADD war Phase 4 (`HttpModelAdapter`: OpenAI-kompatible Chat-Completions, SSE-Streaming, Tool-Calls, Fehlerklassifikation, injizierbarer Transport); Phase 5 erweitert dieselbe Datei um `OpenAIResponsesAdapter`, `AnthropicMessagesAdapter`, `GeminiAdapter`, `OllamaAdapter` (je mit Request-Schema, Response-Parsing, Fehlerklassifikation, Streaming) und den Produktivtransport `UrllibTransport` (Standardbibliothek); HTTP-Transport bleibt injiziert (Test: Mock-Transport, kein Netz) |
| `src/bloodclaw/providers/local.py` | ADD | `LocalWorkerAdapter` (llama.cpp-Server/Ollama auf explizit freigegebenem Loopback-Ziel), `OnnxLocalAdapter` (ONNX Runtime, optionale Dependency-Gruppe); Ressourcenlimits, Warmhalten/Entladen |
| `src/bloodclaw/providers/artifacts.py` | ADD | `ArtifactManifest`, `verify_artifact()` (Revision, Quelle, Lizenzhinweis, SHA-256, Tokenizer, Ein-/Ausgabetypen, Hardware), `import_existing_artifact()`; kein automatisches Nachladen |
| `src/bloodclaw/providers/decision.py` | ADD | `DecisionClassifier`-Protokoll, `OnnxDecisionClassifier` (lokal), `ApiDecisionClassifier` (strukturierte Ausgabe, schema-validiert); Enthaltungsfall; erteilt nie Rechte |
| `src/bloodclaw/providers/embedding.py` | ADD | `Embedder`-Protokoll, `OnnxEmbedder`, `ApiEmbedder`, `VectorSpaceFingerprint`; leere/falsch dimensionierte Vektoren ablehnen |
| `src/bloodclaw/providers/stt.py` | ADD | `Transcriber`-Protokoll, `LocalTranscriber` (sherpa-onnx/faster-whisper), `ApiTranscriber`; Format-/Dauer-/Größenprüfung; nur finales Transkript wird Nutzereingabe |
| `src/bloodclaw/providers/tts.py` | ADD | `Synthesizer`-Protokoll, `LocalSynthesizer` (Piper/Kokoro via sherpa-onnx), `ApiSynthesizer`; redigierter Text, erlaubte Stimme; Abbruch stoppt Synthese |
| `src/bloodclaw/gateway/identity.py` | MODIFY | ADD war Phase 2 (dort `PrincipalRegistry` mit `ensure_owner`/`make_owner_scope`/`validate_owner_scope`/`to_policy_principal`, `PrincipalRef`, `IdentityError`); Phase 5 erweitert denselben Dienst um `PrincipalResolver.resolve_local(os_uid, channel)`: lokale OS-Identität → `Principal(subject, role="owner", channel="tui"/"cli")` über `PrincipalRegistry.to_policy_principal`; owner_scope ausschließlich via `PrincipalRegistry.make_owner_scope(owner, agent)` ('v1:' + kompaktes JSON-Array, mit `validate_owner_scope` geprüft, keine Doppelpunkt-Verkettung); Kanal-Principal-Auflösung (Phase 6) erweitert denselben Dienst erneut als MODIFY |
| `src/bloodclaw/gateway/rpc.py` | ADD | Typisierte RPC-Definitionen (`RpcMethod`, `RpcRequest`, `RpcResponse`, Fehlercodes) sowie `GatewayService`-Protokoll und produktiver `UnixGatewayClient` für TUI/CLI-Zugriff auf Session-, Modell-, Status-, Approval- und Config-Operationen |
| `src/bloodclaw/gateway/server.py` | ADD | `GatewayServer`: Unix-Socket unter `data_root` (Modus 0600, owner-only), typisierte Methoden, Principal-Bindung pro Verbindung, ein aktiver Turn je Session, Abbruchweiterreichung; kein TCP-Listener in Phase 5 |
| `src/bloodclaw/tui/app.py` | ADD | `BloodClawApp` (Textual): Chat-Ansicht, Befehlseingabe mit Vervollständigung aus der Registry, Statusleiste, Approval-Dialog, Einstellungsseiten; registriert TUI-lokale Display-Handler |
| `src/bloodclaw/tui/chat.py` | ADD | `ChatView`: Nachrichtenliste, Streaming-Anzeige, `/btw`-Nebenansicht ohne History-Mutation |
| `src/bloodclaw/tui/status.py` | ADD | `StatusBar`: angefragter vs. bedienender Provider/Modell, gespeicherter vs. effektiver Thinking Mode, Uncensored-Sichtbarkeit, Autonomiestufe, Budgetlage |
| `src/bloodclaw/tui/settings.py` | ADD | `SettingsScreens`: Modellverwaltung (Anbieter→Modell→Rolle), Thinking-Defaults, Darstellungsoptionen; schreibende Aktionen nur mit passender Rolle und Diff-Bestätigung |
| `src/bloodclaw/tui/widgets.py` | ADD | Wiederverwendbare Widgets: `CommandInput`, `ApprovalCard`, `ModelPicker`, `BudgetMeter` |
| `src/bloodclaw/config/loader.py` | MODIFY | Neue typisierte Sektionen `providers`, `models`, `thinking`, `ui`, `cost` (DESIGN.md §13) mit Validierung; unbekannte Keys blockieren weiterhin den Start; Env-Overrides nur lesend |
| `src/bloodclaw/config/schema.py` | ADD | Schema-Definitionen und Defaults für die neuen Sektionen (einzige Quelle für Validierung und Doku-Sicht) |
| `src/bloodclaw/config/validation.py` | ADD | Kreuzvalidierungen: Rollen verweisen auf existierende Profile, Fallback-Ketten zyklusfrei, `local_only` ohne externe Fallbacks, Thinking-Defaults in erlaubter Menge |
| `src/bloodclaw/cli.py` | MODIFY | `bloodclaw chat` (startet TUI gegen Gateway), `bloodclaw models list/status/scan/test` (DESIGN.md §4.1, gleiche Berechtigungen); bestehendes `eval`/`gateway` unverändert |
| `src/bloodclaw/tools/registry.py` | MODIFY | Erweitert das in Phase 3 angelegte `ToolSchemaRegistry` um Prompt-Definitionen und produktive Handler-Bindungen für `runtime_info` und `shell`; einziger Eingang für `ToolDispatcher`, keine zweite Registry |
| `pyproject.toml` + `uv.lock` | MODIFY | Pflichtdependence `textual` (AP-5.9); optionale Gruppen `onnx` (`onnxruntime`), `stt` (`sherpa-onnx`, `faster-whisper`), `tts` (`sherpa-onnx`) nur in den Paketen, die sie nutzen; Lockfile im selben Paket aktualisieren |
| `tests/component/test_commands_models.py` | MODIFY | Bestehende Tests bleiben grün (Namensmigration `abort`→`stop` gemeinsam); neue Fälle für Handler-Pflicht und Ownership |
| `tests/component/test_storage.py` | MODIFY | Migration-8-Tests: Upgrade von v7-Kopie, Interrupt/Wiederanlauf, Override-CAS |
| `tests/component/test_i18n_catalog.py` | ADD | Katalogladen, fehlender Schlüssel fail closed, Parameter-Ersetzung, de.ftl-Vollständigkeit gegen Registry-i18n-Keys |
| `tests/component/test_command_parser.py` | ADD | Parser-Positiv-/Negativfälle (AP-5.3) |
| `tests/component/test_command_dispatcher.py` | ADD | Dispatcher- und Handler-Tests inkl. Rechte-/Flächen-Grenzen |
| `tests/component/test_session_overrides.py` | ADD | Override-CRUD gegen echte SQLite, CAS-Konflikt, Neustart-Persistenz |
| `tests/component/test_thinking_controller.py` | ADD | Auflösungskette mit Session-Overrides, Clamping, Ultra ohne Mehrrechte |
| `tests/component/test_provider_adapters.py` | ADD | Alle fünf Protokollfamilien gegen Mock-Transport: Schema, Streaming, Fehlerklassen, kein Replay nach erstem Token/Tool-Call/Abbruch |
| `tests/component/test_local_provider_paths.py` | ADD | Decision/Embedding/STT/TTS je lokal (Mock-Runtime) und API (Mock-HTTP); `local_only` ohne Netz; Artefaktprüfung negativ |
| `tests/component/test_agent_core.py` | ADD | `AgentCore.run` mit Mock-Provider: Budget vor Aufruf, Attribution, Abbruch, `/btw`-Isolation |
| `tests/component/test_gateway_server.py` | ADD | Unix-Socket, Principal-Bindung, ein Turn je Session, unbekannte RPC-Methode fail closed, Startup-Gate |
| `tests/system/test_tui_boundary.py` | ADD | Textual-Pilot-Nachweise bei 80×24 und 120×40 (Abschnitt 11) |
| `tests/manual/tui-80x24.md`, `tests/manual/tui-120x40.md` | ADD | Manuelle Screenshot-Protokolle (datenschutzsicher, synthetische Inhalte) |
| `tests/fixtures/traces/04_session_overrides.json` | ADD | Replay-Fixture: Thinking-Override wirkt im Loop, unbekannter Befehl erzeugt keinen Modellaufruf |
| `ARCHITECTURE.md`, `DESIGN.md`, `COMMANDS.md` | MODIFY | Nur die in Abschnitt 13 genannten Planungsentscheidungen synchronisieren (AP-5.1); keine Sicherheitsabschwächung |

## 6. Datenmodelle und Schnittstellen

Signaturen sind Zielverträge (first_build/README.md §8). Jede produktive Funktion wird im selben oder einem ausdrücklich abhängigen Paket implementiert, aufgerufen und über einen echten Eingang erreicht. Fehlercodes sind stabil und englisch; Nutzertexte laufen über i18n-Schlüssel.

### 6.1 Migration 8 und Session-Overrides (`storage/`)

```python
# storage/worker.py (MODIFY)
SCHEMA_VERSION = 8

@dataclass(frozen=True)
class SessionOverrides:
    model_ref: str | None          # "profil/modell-id", nur am ersten '/' trennen; None = erben
    model_route: str | None        # deklarierte benannte Route (z. B. "light"); None = keine
    thinking_level: str | None     # off|low|moderate|high|max|ultra; None = erben
    uncensored: bool               # ausschließlich über den /uc-Handler schreibbar
    search_primary: str | None     # RESERVIERT für Phase 12, in Phase 5 ohne Laufzeitwirkung
    search_fallback: str | None    # RESERVIERT für Phase 12, in Phase 5 ohne Laufzeitwirkung
    revision: int                  # optimistische Nebenläufigkeit

class Storage:
    def get_session_overrides(self, session: SessionKey) -> SessionOverrides: ...
    def set_session_overrides(self, session: SessionKey, overrides: SessionOverrides, *, expected_revision: int) -> int:
        """Compare-and-Set auf (account, channel, conversation, topic) + revision.
        Wirft StorageError('override_revision_conflict') bei veralteter Revision;
        gibt die neue Revision zurück."""
    def clear_session_override(self, session: SessionKey, field: str, *, expected_revision: int) -> int:
        """field aus {'model_ref','model_route','thinking_level','uncensored','search_primary','search_fallback'};
        unbekanntes field -> StorageError('unknown_override_field')."""
```

Validierungsregeln: `model_ref` wird gegen den `ModelCatalog` geprüft (unbekannte Referenz → `unknown_model_ref` bereits im Handler, nicht in der DB); `thinking_level` gegen die `ThinkingLevel`-Werte (zusätzlich CHECK-Constraint in der DDL); `uncensored` nur 0/1; die Such-Felder werden in Phase 5 von keinem Handler geschrieben (reserviert).

### 6.2 i18n (`i18n/`)

```python
# i18n/catalog.py
class CatalogError(ValueError): ...   # Codes: missing_key, invalid_locale_file, duplicate_key, missing_param

class Catalog:
    def __init__(self, locale: str, messages: dict[str, str]) -> None: ...
    def format(self, key: str, **params: object) -> str:
        """Wirft CatalogError('missing_key:<key>') bei fehlendem Schlüssel (fail closed).
        Platzhalter im Format: {name}; fehlender Parameter -> CatalogError('missing_param:<name>')."""
    def has(self, key: str) -> bool: ...

def load_catalog(locale: str, locales_dir: Path) -> Catalog:
    """Lädt <locales_dir>/<locale>.ftl. Format (Planungsentscheidung PE-5-4, Abschnitt 13):
    eine Zeile pro Eintrag 'key = Text', '#' kommentiert, Leerzeilen erlaubt,
    Schlüsselsyntax [a-z0-9_.], Platzhalter {name}. Doppelte Schlüssel ->
    CatalogError('duplicate_key'). Bewusst keine externe Fluent-Abhängigkeit in
    Phase 5 (AGENTS.md Regel 18 nennt Fluent nur als Beispiel)."""
```

`de.ftl` muss jeden `i18n_key` aus `default_registry()` sowie alle in Abschnitt 6.4 genannten Ergebnis-Keys enthalten; `tests/component/test_i18n_catalog.py` prüft die Vollständigkeit automatisiert (Registry-Keys ⊆ Katalog-Keys; Handler exportieren ihre Key-Liste als Klassenattribut `MESSAGE_KEYS`).

### 6.3 Parser und Dispatcher (`commands/`)

```python
# commands/parser.py
class CommandParseError(ValueError):
    """Stabile Codes: not_a_command, unknown_command, ambiguous_alias,
    invalid_arguments, surface_not_allowed, empty_command."""

@dataclass(frozen=True)
class ParsedCommand:
    name: str                 # kanonischer Name aus der Registry
    raw_name: str             # wie eingegeben (für Diagnose)
    args: tuple[str, ...]
    flags: dict[str, str]     # --key value bzw. --key=value
    surface: Surface

def parse_command(text: str, *, surface: Surface, registry: CommandRegistry,
                  bot_username: str | None = None) -> ParsedCommand:
    """Regeln: (1) Nur Texte, die mit '/' beginnen und deren erstes Token ein
    registrierter Name/Alias ist, werden geparst; alles andere ist Freitext.
    (2) Optionales Bot-Suffix '@name' wird nur akzeptiert, wenn bot_username
    gesetzt und gleich; fremde Adressierung -> CommandParseError('not_a_command').
    (3) Aliase werden über registry.resolve aufgelöst; Mehrdeutigkeit ->
    'ambiguous_alias'. (4) Subkommandos sind case-insensitiv (COMMANDS.md),
    Profilnamen validierte Lowercase-Slugs. (5) Argumentzahl gegen
    CommandSpec.args prüfen; Verstoß -> 'invalid_arguments'. (6) Fläche gegen
    CommandSpec.surfaces prüfen -> 'surface_not_allowed'. (7) Kein Parsen in
    Zitaten, Codeblöcken oder Weiterleitungen: Text in ``` ... ``` oder in
    '> '-Zeilen wird nicht geparst."""

# commands/dispatcher.py
@dataclass(frozen=True)
class CommandContext:
    principal: Principal
    session: SessionKey
    surface: Surface
    storage: Storage
    catalog: ModelCatalog
    routes: ModelRouteService
    budget: BudgetEnforcer
    gateway: GatewayService      # RPC-Client (gateway/rpc.py)
    messages: Catalog            # i18n-Katalog
    responder: CommandResponder  # flächenspezifischer Ausgang (TUI-View; Kanal-Outbox ab Phase 6)

@dataclass(frozen=True)
class CommandResult:
    ok: bool
    message_key: str            # i18n-Schlüssel, niemals Literal
    params: dict[str, object]
    error_code: str | None = None  # stabiler englischer Code bei ok=False

class CommandHandler(Protocol):
    MESSAGE_KEYS: tuple[str, ...]
    async def handle(self, parsed: ParsedCommand, ctx: CommandContext) -> CommandResult: ...

class CommandResponder(Protocol):
    def send(self, message_key: str, params: dict[str, object]) -> None: ...
    def send_error(self, error_code: str, message_key: str, params: dict[str, object]) -> None: ...

class CommandDispatcher:
    def __init__(self, registry: CommandRegistry) -> None: ...
    def register_handler(self, name: str, handler: CommandHandler) -> None:
        """Wirft ValueError('duplicate_handler:<name>'), wenn der Name schon einen Handler hat."""
    def assert_complete(self) -> None:
        """Startup-Gate: für jeden Registry-Eintrag muss genau ein Handler registriert sein.
        Fehlt einer -> ValueError('handler_missing:<name>'); das Gateway startet nicht."""
    async def dispatch(self, parsed: ParsedCommand, ctx: CommandContext) -> CommandResult:
        """Prüft das Right des Principals gegen CommandSpec.right (Hierarchie
        read < write < admin < owner; Verletzung -> CommandResult(ok=False,
        error_code='right_required')). Ruft den Handler. Eine Handler-Exception wird zu
        CommandResult(ok=False, error_code='handler_error:<Type>') und als strukturiertes
        Ereignis protokolliert; keine stille Verschluckung."""
```

Principal-Rollen-Mapping (verbindlich): `Principal.role` aus `policy/engine.py` wird auf `CommandRight` abgebildet: `"owner"`→OWNER, `"admin"`→ADMIN, `"user"`→WRITE, `"anonymous"`→READ; jede andere Rolle → fail closed `right_required`.

### 6.4 Phase-5-Handler (verbindliche Liste)

Alle Handler werden im selben AP implementiert, registriert und über Parser→Dispatcher→echten Eingang (TUI-Eingabezeile oder CLI) erreicht. Ablage: `commands/dispatcher.py`, außer `ModelCommandHandler` in `models/routes.py` und den TUI-lokalen Handlern in `tui/app.py`.

| Handler-Klasse | Befehle | Senke/Wirkung | Fehlercodes |
|---|---|---|---|
| `HelpHandler` | `help`, `start`, `commands` | Katalogsicht aus Registry + i18n, nach Right gefiltert | `help_page_invalid` |
| `StatusHandler` | `status`, `whoami`, `id`, `version`, `profile`, `profiles` | Lesesicht: Gateway-Status, Principal, effektive Rollen (angefragt/tatsächlich), Thinking gespeichert/effektiv, Uncensored, Autonomie, Budget | `profile_unknown` |
| `SessionLifecycleHandler` | `new`, `clear`, `reset`, `name`, `title`, `history`, `resume`, `sessions`, `switch`, `session`, `fork`, `branch` | `Storage.ensure_session`, Session-Metadaten aus Migration 5; `/reset soft` löst temporäre Overrides über `clear_session_override`; `/fork` kopiert ohne Grants und aktive Jobs | `session_not_found`, `override_revision_conflict`, `ambiguous_session` |
| `ContextHandler` | `context`, `ctx` | `ContextBuilder`-Sicht (list/detail/map/json) | `context_unavailable` |
| `TurnCorrectionHandler` | `retry`, `undo`, `rewind` | Letzte Eingabe als neuen Auftrag bestätigen / letzten ganzen Turn aus dem aktiven Kontext nehmen / zu einer Turn-Grenze zurückgehen; niemals Tool-Nebenwirkungen wiederholen | `nothing_to_retry`, `turn_boundary_invalid` |
| `ExportHandler` | `save`, `export-session`, `export`, `export-trajectory`, `trajectory` | Redigierter Export (Secret-Muster geschwärzt über `LeakDetector.redact()`) in owner-only Datei; Überschreiben nur nach Bestätigung | `export_exists`, `export_redaction_failed` |
| `LiveControlHandler` | `stop`, `pause`, `discard`, `queue`, `q`, `followup`, `busy`, `steer`, `tell` | `GatewayServer`-Abbruch-Token, `Storage.set_paused`, Queue-Operationen ausschließlich über die kanonische `SessionScheduler`-Schnittstelle aus Phase 2 (`submit`/`next_action`/`complete`, `gateway/queue.py`); `/pause off` hebt die Pause mit ADMIN-Recht auf; `/discard` markiert ungeklärten Auftrag als verworfen ohne Wiederholung | `no_active_turn`, `queue_full`, `pause_requires_admin` |
| `SideQuestionHandler` | `btw`, `side` | Isolierter Nebenlauf: eigene flüchtige Session-Kennung `side-<uuid>`, keine History-Mutation, nur lesende Tools (ToolDispatcher mit Readonly-Sicht), reguläre Budgetbuchung über `BudgetEnforcer` | `side_question_failed` |
| `ThinkingHandler` | `think`, `thinking`, `t`, `reasoning`, `reason` | `set_session_overrides(thinking_level=…)` mit CAS; `/reasoning show/hide/on/off/stream` nur für vom Provider deklarierte Zusammenfassungen | `unsupported_explicit_level`, `reasoning_not_supported` |
| `FastRouteHandler` | `fast` | Setzt/löst `model_route` auf eine deklarierte Route (PE-5-1); ohne deklarierte Route Ablehnung | `route_not_declared` |
| `UncensoredHandler` | `uc`, `uncensored` | Einziger Schreibpfad für `uncensored`; sichtbarer Status in der `StatusBar` und strukturiertes Ereignis `uncensored.toggled`; neue Sessions starten aus (Default 0) | `uncensored_profile_missing` |
| `VerbosityHandler` | `verbose`, `v`, `focus` | TUI-Anzeigedichte (flüchtig, pro TUI-Prozess) | `verbosity_invalid` |
| `UsageHandler` | `usage`, `cost`, `insights` | `BudgetEnforcer.status()` und Ledger-Sichten; `reset` nur Anzeige | `usage_unavailable` |
| `VoiceHandler` | `voice`, `talkvoice` | Sprachmodus und TTS-Wiedergabe umschalten; Schalter flüchtig in Phase 5 (PE-5-6), `/voice status` zeigt effektiv „aus“ mit Grund; sämtliche `/stt…`- und `/tts…`-Modell- und Provider-Unterbefehle gehören ausschließlich zu `ModelCommandHandler` | `stt_not_configured`, `tts_not_configured`, `voice_not_allowed` |
| `CompatStatusHandler` | `exec`, `elevated`, `elev`, `yolo` | Erklärt den effektiven Status aus `RiskProfile`; jede Lockerungsargumentation → `CommandResult(ok=False, error_code='privilege_escalation_rejected')` | `privilege_escalation_rejected` |
| `BashHandler` | `bash` | Reicht den Text als `shell`-Tool-Call durch `ToolDispatcher.dispatch` (Policy, Approval, Sandbox unverändert) | `shell_tool_unavailable`, `policy_deny:*` |
| `ToolsViewHandler` | `tools`, `toolsets`, `allowlist` | Read-only-Sicht `ToolDispatcher.visible_tools()` + Risk-Profil | `tools_unavailable` |
| `ConfigViewHandler` | `config` | Redigierte Konfig-Sicht (Secret-Werte nie, nur Referenzen); nur Surface TUI/CLI | `config_redacted_unavailable`, `surface_not_allowed` |
| `ReloadHandler` | `reload` | Validierter Konfig-Diff + Reload über `GatewayServer`; laufende Aufrufe behalten ihre Sicht; **Unterbefehl-Delegation:** `reload skills` (ab Phase 8) wird an `ReloadSkillsHandler`, `reload mcp` (ab Phase 13) an den MCP-Reload-Handler delegiert — `/reload` bleibt der einzige kanonische Top-Level-Befehl, die Formen `/reload-skills`/`/reload_skills`/`/reload-mcp` normalisiert der Parser auf (`reload`, `<unterbefehl>`) | `reload_validation_failed`, `reload_requires_admin` |
| `GatewayCommandHandler` | `gateway` | `status/pause/resume/diagnose` auf `GatewayBootstrap` (PE-5-2) | `gateway_not_started` |
| `ApprovalCommandHandler` | `approvals`, `approve`, `deny` | Listet/entscheidet Approval-Requests aus Migration 6 über `GatewayServer`; Entscheidung revisionsgebunden (`ApprovalResponse.revision`); `always` wird bei `always_ask` abgelehnt; Kanal-Flächen folgen in Phase 6 am selben Handler | `approval_not_found`, `approval_revision_conflict`, `approval_already_decided`, `always_ask_violation` |
| `ModelCommandHandler` (in `models/routes.py`) | `model`, `mod`, `models`, `providers`, `default`, `decision`, `embedding`, `stt`, `tts` (Modell-Unterbefehle) | `ModelRouteService` (Abschnitt 6.5); Session-Ebene ohne Flag, `-a/-g` nur mit ADMIN/OWNER und bestätigtem Diff | `unknown_model_ref`, `role_not_configured`, `route_not_declared`, `runtime_not_allowed`, `index_rebuild_required` |
| TUI-lokale Handler (in `tui/app.py` registriert) | `palette`, `skin`, `redraw`, `timestamps`, `footer`, `statusbar`, `sb`, `battery`, `indicator`, `details`, `detail`, `density`, `prompt`, `compose`, `copy`, `paste`, `wake`, `exit`, `quit` | Ausschließlich TUI-Zustand; `/exit`/`/quit` beenden die TUI-App, nicht das Gateway; `/wake` antwortet mit dem i18n-Hinweis „reserviert“ (PE-5-3) | `display_option_invalid`, `option_reserved` |

### 6.5 Modellrouten (`models/routes.py`)

```python
@dataclass(frozen=True)
class ModelCapabilities:
    thinking_levels: tuple[ThinkingLevel, ...]
    vision: bool
    tool_calls: bool
    streaming: bool
    context_window_tokens: int
    modalities: tuple[str, ...]      # text|audio|image|embedding

@dataclass(frozen=True)
class RouteResolution:
    role: ModelRole
    requested_provider: str
    requested_model: str
    serving_provider: str
    serving_model: str
    route_name: str | None
    data_target: str               # local|self_hosted|api
    fallback_used: bool
    reason: str

class ModelRouteService:
    def __init__(self, catalog: ModelCatalog, router: Router, storage: Storage) -> None: ...
    def resolve_role(self, role: ModelRole, session: SessionKey, *,
                     data_classification: str, local_only: bool) -> RouteResolution:
        """Reihenfolge (ARCHITECTURE.md §5.3): autorisierte Einmalauswahl →
        Session-Override (Migration 8) → aufgabenspezifische Zuordnung →
        Agentenstandard → globaler Rollenstandard. 'default' entfernt nur den
        Override im gewählten Geltungsbereich. Eine explizit unzulässige Wahl
        scheitert mit 'unknown_model_ref'/'role_not_configured'. Keine stillen
        Defaults aus Katalogreihenfolge. Fallback ist die geordnete Ersatzliste
        von primary, kein zweites Standardmodell (first_build/README.md §7)."""
```

### 6.6 Provider (`providers/`)

```python
# providers/adapter.py (MODIFY — ADD war Phase 4; Bestand: kanonischer
# ModelAdapter-Vertrag mit stream() als Async-Iterator über ModelStreamEvent
# plus complete(); core/turn.py und providers/router.py importieren ihn von
# dort). Phase 5 ERWEITERT diesen Vertrag um die folgenden Typen — das
# Phase-4-ModelAdapter-Protokoll bleibt die einzige ModelAdapter-Definition:
class ProviderProtocol(StrEnum):
    OPENAI_CHAT = "openai_chat_completions"
    OPENAI_RESPONSES = "openai_responses"
    ANTHROPIC = "anthropic_messages"
    GEMINI = "gemini_generate"
    OLLAMA = "ollama"
    LOCAL_WORKER = "local_worker"

@dataclass(frozen=True)
class ProviderRequest:
    protocol: ProviderProtocol
    endpoint: str                 # geprüfte Basis-URL; lokale Ziele nur explizit freigegeben
    model: str
    messages: list[dict[str, object]]
    tools: list[dict[str, object]]
    thinking: ThinkingLevel
    stream: bool
    timeout_seconds: float
    secret_ref: str | None        # nur Handle; lesende Auflösung ausschließlich über GatewayBootstrap.secret_manager() im Adapter (Phase 4); Mutationen ausschließlich über SecretBindingService.set_state (Phase 4)

@dataclass(frozen=True)
class ProviderEvent:
    kind: str                     # token|tool_call|done|error
    text: str | None = None
    tool_call: ToolCall | None = None
    error_class: str | None = None  # auth|rate_limit|timeout|network|context_overflow|provider|policy

class ProviderAdapter(Protocol):
    """Erweitert den Phase-4-ModelAdapter-Vertrag (providers/adapter.py) um
    die typisierte Request-/Event-Sicht; Implementierungen erfüllen beide
    Sichten über dieselbe Klasse (keine zweite Adapter-Hierarchie)."""
    protocol: ProviderProtocol
    async def complete(self, request: ProviderRequest, cancel: asyncio.Event) -> ModelCallResult: ...
    async def stream(self, request: ProviderRequest, cancel: asyncio.Event) -> AsyncIterator[ProviderEvent]: ...

# providers/http.py (MODIFY — ADD war Phase 4; Bestand: HttpModelAdapter mit
# SSE-Streaming, Tool-Calls, Fehlerklassifikation, injizierbarem Transport).
# Phase 5 erweitert dieselbe Datei um die weiteren Familien und den
# Produktivtransport — je Adapter: build_request(), parse_response(),
# parse_stream_event(), classify_error(); gemeinsam: kein Replay nach erstem
# sichtbarem Token/Tool-Call/Abbruch (Router-Regel), Requested/Serving-
# Attribution in ModelCallResult. Transport als injiziertes Protokoll:
@dataclass(frozen=True)
class HttpResponse:
    status_code: int
    headers: dict[str, str]
    body: bytes

class HttpTransport(Protocol):
    async def post(self, url: str, headers: dict[str, str], body: bytes,
                   cancel: asyncio.Event) -> HttpResponse: ...
class UrllibTransport:
    """Produktivimplementierung mit Standardbibliothek; jeder blockierende
    Aufruf läuft via asyncio.to_thread außerhalb des Event-Loops, mit
    Timeout und Cancel-Prüfung vor Start sowie zwischen Response-Blöcken."""
class OpenAIChatAdapter: ...       # POST {endpoint}/chat/completions
class OpenAIResponsesAdapter: ...  # POST {endpoint}/responses
class AnthropicMessagesAdapter: ...# POST {endpoint}/messages
class GeminiAdapter: ...           # POST {endpoint}/models/{model}:generateContent
class OllamaAdapter: ...           # POST {endpoint}/api/chat

# providers/local.py
class LocalWorkerAdapter:
    """Spricht einen lokal laufenden Inferenzserver (llama.cpp/Ollama)
    ausschließlich über ein explizit konfiguriertes Loopback-Ziel an. Ein
    eigener HTTP-Server ist ein explizit freizugebendes Ziel, auch auf
    Loopback (ARCHITECTURE.md §5.4). Bei local_only und ausgefallenem Worker
    findet kein API-Aufruf statt (Fail closed, Router DENY_LOCAL_ONLY)."""
class OnnxLocalAdapter:
    """ONNX-Runtime-Inferenz in separatem, ressourcenbegrenztem Worker
    außerhalb des Event-Loops; optionale Dependency-Gruppe 'onnx'; Artefakt
    vorher über artifacts.verify_artifact prüfen."""

# providers/artifacts.py
@dataclass(frozen=True)
class ArtifactManifest:
    model_revision: str
    source: str
    license_note: str
    sha256: str
    tokenizer: str
    preprocessing: str
    input_types: tuple[str, ...]
    output_types: tuple[str, ...]
    hardware: tuple[str, ...]
@dataclass(frozen=True)
class ArtifactReport:
    ok: bool
    checks: tuple[str, ...]
    error_code: str | None = None  # checksum_mismatch|manifest_invalid|artifact_missing
def verify_artifact(manifest_path: Path, artifact_path: Path) -> ArtifactReport: ...
def import_existing_artifact(manifest_path: Path, artifact_path: Path, data_root: Path) -> Path: ...
# Kein Ausführung von Modell-Repository-Code, kein automatisches Nachladen,
# kein Download; Import nur nach erfolgreicher Prüfung.

# providers/decision.py
class DecisionClassifier(Protocol):
    async def classify(self, redacted_excerpt: str, allowed_classes: tuple[str, ...],
                       cancel: asyncio.Event) -> DecisionResult: ...
@dataclass(frozen=True)
class DecisionResult:
    label: str | None             # None = Enthaltung
    confidence: float
    abstained: bool
class OnnxDecisionClassifier: ...  # lokal, CPU
class ApiDecisionClassifier: ...   # API mit validierter strukturierter Ausgabe
# Regeln: Ausgabe gegen erlaubte Klassen/Schwelle/Form prüfen; Freitext, geringe
# Konfidenz oder unbekannte Klassen lösen keine Tool-Ausführung aus; bei
# sicherheitsrelevanter Unsicherheit ablehnen; Decision erteilt niemals Rechte
# (ARCHITECTURE.md §5.4).

# providers/embedding.py
class Embedder(Protocol):
    def fingerprint(self) -> VectorSpaceFingerprint: ...
    async def embed(self, texts: list[str], cancel: asyncio.Event) -> list[list[float]]: ...
@dataclass(frozen=True)
class VectorSpaceFingerprint:
    model_revision: str
    dimension: int
    tokenizer: str
    pooling: str
    normalization: str
    distance: str
    query_prefix: str
    document_prefix: str
class OnnxEmbedder: ...   # lokal
class ApiEmbedder: ...    # OpenAI-kompatible Embeddings u. a.
# Leere, nicht endliche oder falsch dimensionierte Vektoren ablehnen
# (ValueError('invalid_vector')). Fallback nur bei nachgewiesen identischem
# Vektorraum (Fingerprint-Vergleich); sonst FTS5 weiterverwenden. Niemals
# Vektorräume mischen, auch bei gleicher Dimension.

# providers/stt.py
@dataclass(frozen=True)
class AudioInput:
    data: bytes
    mime_type: str
    duration_seconds: float
    sample_rate: int
    channels: int
@dataclass(frozen=True)
class TranscriptResult:
    text: str
    final: bool                  # nur final=True wird Nutzereingabe; partielle sind Vorschau
class Transcriber(Protocol):
    async def transcribe(self, audio: AudioInput, cancel: asyncio.Event) -> TranscriptResult: ...
class LocalTranscriber: ...      # sherpa-onnx / faster-whisper, isoliert dekodiert
class ApiTranscriber: ...        # Transkriptions-API über geprüfte Route
# Format, Dauer, Größe, Sprache, Abtastrate, Kanalzahl vor Verarbeitung prüfen;
# keine erfundene Transkription; Ausfall -> Texteingabe anbieten (i18n-Hinweis).

# providers/tts.py
@dataclass(frozen=True)
class AudioOutput:
    data: bytes
    mime_type: str
    duration_seconds: float
class Synthesizer(Protocol):
    async def synthesize(self, redacted_text: str, voice: str,
                         cancel: asyncio.Event) -> AudioOutput: ...
class LocalSynthesizer: ...      # Piper/Kokoro über sherpa-onnx
class ApiSynthesizer: ...        # Sprachsynthese-API über geprüfte Route
# Nur redigierter Antworttext, erlaubte Stimme/Sprache/Tempo/Format; Abbruch
# stoppt Synthese und Versand; kein Providerwechsel nach hörbarer Teilausgabe;
# Textantwort bleibt bei Ausfall erhalten und der Ausfall wird angezeigt.
```

### 6.7 Thinking-Controller, Agent-Core, Gateway (`core/`, `gateway/`)

```python
# core/thinking.py
@dataclass(frozen=True)
class ThinkingDefaults:
    agent_default: ThinkingLevel | None
    global_default: ThinkingLevel

class ThinkingController:
    def __init__(self, defaults: ThinkingDefaults) -> None: ...
    def resolve(self, *, inline: ThinkingLevel | None, session: SessionKey,
                storage: Storage, model_default: ThinkingLevel | None,
                supported: tuple[ThinkingLevel, ...]) -> ThinkingResolution:
        """Füttert resolve_thinking aus models/catalog.py mit:
        inline → session_override (Migration 8) → agent_default → model_default →
        global_default → Provider-Fallback (supported als Capability-Grenze).
        Explizit nicht unterstützte Stufe -> ThinkingError (Ablehnung);
        geerbte Stufe -> Clamping mit sichtbarem Flag."""
    def apply(self, resolution: ThinkingResolution, request: ProviderRequest) -> ProviderRequest:
        """Mappt die Stufe auf Provider-Parameter je Protokollfamilie (Tabelle in
        AP-5.7 Schritt 6). Ultra: höchster unterstützter nativer Aufwand plus
        Plan-/Ausführungs-/Beobachtungs-/Verifikations-Guidance im Systemprompt;
        Ultra fügt keine Werkzeuge hinzu und ändert kein Risk-Profil.
        Gespeicherte und effektive Stufe bleiben getrennt sichtbar."""

# core/context.py
class ContextBuilder:
    def __init__(self, storage: Storage, max_context_tokens: int) -> None: ...
    def build(self, session: SessionKey, system_prompt: str) -> list[dict[str, object]]:
        """Lädt ganze Nutzer-Turns (Tool-Call/Result bleiben zusammen) aus dem
        Session-Store; die führende Systemnachricht bleibt erhalten. Passt der
        Request nicht ins Fenster, scheitert er VOR dem Dispatch mit
        ValueError('context_overflow'). Whole-Turn-Trimming und Summary-
        Compaction sind Phase 8; Phase 5 kürzt nicht still."""

# core/agent.py
class AgentCore:
    def __init__(self, router: Router, budget: BudgetEnforcer, tools: ToolDispatcher,
                 thinking: ThinkingController, context: ContextBuilder,
                 storage: Storage, clock: Clock) -> None: ...
    async def run(self, turn_input: TurnInput, *, session: SessionKey,
                  principal: Principal, cancel: asyncio.Event) -> TurnResult:
        """Produktiver Eingang unter den finalisierten Zentralverträgen aus
        Phasen 1/3/4: (1) Overrides laden, Thinking auflösen;
        (2) Route auflösen (ModelRouteService.resolve_role) inkl.
        local_only/Data-Sharing; (3) genau EINEN ModelAdapter für den Turn
        bauen: model = router.for_turn(profile_name=…, ctx=…,
        role=…, owner_scope=… (aus principal_ref.owner_scope; erzeugt
        ausschließlich via PrincipalRegistry.make_owner_scope(owner, agent),
        Phase 2), trace_id=…, boot_id=…,
        max_tokens=…, reference=…) — ein BoundRouterAdapter mit
        immutablem Turn-Kontext (Phase 4); (4) ContextBuilder;
        (5) run_turn erhält AUSSCHLIESSLICH diesen View als model:
        BoundRouterAdapter.stream delegiert an
        Router.stream_with_attribution (kanonischer Ausführungsweg je
        Modellschritt: check_route → BudgetEnforcer.check_and_reserve(
        max_cost_usd, *, role, provider, model, max_tokens=None,
        reference=None) VOR dem Aufruf → Adapter-Stream → provider_attempts
        mit attempt_id/reservation_id/trace_id/boot_id → reconcile oder
        reconcile_failed → erst danach Fallback-Entscheid; Replay-Sperre nach
        erstem Token/Tool-Call/Abbruch; reference bleibt Korrelation und ist
        nicht eindeutig), BoundRouterAdapter.complete delegiert an die
        aggregierende Router.execute_with_attribution (laut Phase 4 „kein
        zweiter Modellaufruf"); ein ÄUSSERER execute_with_attribution-
        Aufruf um run_turn ist verboten und durch
        test_no_duplicate_model_call_around_turn abzusichern;
        (6) run_turn mit ToolDispatcher-gestütztem ToolRegistry, dessen
        Adapter die Phase-3-Signatur ToolHandler.call(arguments, *,
        call_id, model_output_context) implementieren
        (DispatcherToolRegistry, keine Kompatibilitätsvariante);
        (7) TurnResult.session_id wird aus turn_input.session_id
        attribuiert — Pflichtfeld ohne leeren Default (Phase 1,
        validate_session_id); Attribution requested/serving über
        BoundRouterAdapter.result() (ModelCallResult); (8) bei Abbruch: kein
        Replay, reconcile_failed konservativ. Secret-Zugriff ausschließlich
        lesend über GatewayBootstrap.secret_manager() (Phase 4);
        Secret-Mutationen laufen ausschließlich über
        SecretBindingService.set_state (Phase 4) — Phase 5 führt keinen
        eigenen Secret-Schreibpfad ein."""

# gateway/identity.py (MODIFY — ADD war Phase 2; Bestand: PrincipalRef,
# PrincipalRegistry mit ensure_owner/get/revoke/authorize_scope,
# make_owner_scope/validate_owner_scope und to_policy_principal, IdentityError)
class PrincipalResolver:
    """Erweitert den Phase-2-Identitätsdienst um die lokale OS-UID-Auflösung;
    keine zweite Registry, keine Dublette zu PrincipalRegistry."""
    def __init__(self, registry: PrincipalRegistry, owner_uid: int) -> None: ...
    def resolve_local(self, os_uid: int, channel: str) -> Principal:
        """Lokale TUI/CLI: OS-UID gegen die konfigurierte Owner-UID prüfen;
        Abweichung -> IdentityError('unknown_local_principal') (fail closed).
        Erfolg → owner_scope AUSSCHLIESSLICH über
        PrincipalRegistry.make_owner_scope(owner, agent) erzeugen
        ('v1:' + kompaktes JSON-Array [owner, agent], ensure_ascii=False,
        separators=(',', ':'); Doppelpunkt-Verkettung unzulässig) und vor
        dem INSERT mit PrincipalRegistry.validate_owner_scope prüfen,
        dann PrincipalRegistry.ensure_owner(subject, channel, owner_scope,
        created_at) und Rückgabe über
        PrincipalRegistry.to_policy_principal(ref).
        Kanal-Auflösung (Phase 6) erweitert denselben Dienst um
        Sender→Principal-Bindings (dort MODIFY)."""

# gateway/rpc.py
class RpcMethod(StrEnum):
    SESSION_LIST = "session.list"
    SESSION_GET = "session.get"
    TURN_RUN = "turn.run"
    TURN_CANCEL = "turn.cancel"
    OVERRIDES_GET = "overrides.get"
    OVERRIDES_SET = "overrides.set"
    STATUS_GET = "status.get"
    APPROVAL_LIST = "approval.list"
    APPROVAL_DECIDE = "approval.decide"
    CONFIG_GET = "config.get"
    CONFIG_RELOAD = "config.reload"
    MODELS_LIST = "models.list"

@dataclass(frozen=True)
class RpcRequest:
    request_id: str
    method: RpcMethod
    params: dict[str, object]
    principal: Principal

@dataclass(frozen=True)
class RpcResponse:
    request_id: str
    ok: bool
    result: object | None = None
    error_code: str | None = None  # unknown_method|right_required|invalid_params|session_busy|internal_error

class GatewayService(Protocol):
    """Vom CommandDispatcher verwendeter RPC-Client; die Principal-Bindung
    erfolgt einmal beim Verbindungsaufbau, nicht als Modell- oder Handlerargument."""
    async def call(self, method: RpcMethod, params: dict[str, object]) -> RpcResponse: ...

class UnixGatewayClient:
    def __init__(self, socket_path: Path, principal: Principal) -> None: ...
    async def call(self, method: RpcMethod, params: dict[str, object]) -> RpcResponse:
        """Erzeugt request_id und RpcRequest mit der beim Connect gebundenen
        Principal, sendet über den owner-only Unix-Socket und validiert die
        Antwort/request_id; Timeout oder Protokollfehler -> RpcResponse(ok=False,
        error_code='gateway_unavailable' bzw. 'invalid_response')."""

# gateway/server.py
class GatewayServer:
    def __init__(self, bootstrap: GatewayBootstrap, agent: AgentCore,
                 dispatcher: CommandDispatcher, resolver: PrincipalResolver,
                 socket_path: Path) -> None: ...
    async def serve(self, cancel: asyncio.Event) -> None:
        """Unix-Socket unter data_root (0600, owner-only); kein TCP in Phase 5.
        Pro Verbindung Principal binden; privilegierte Methoden (config.reload,
        approval.decide) rollenprüfen. Pro Session höchstens ein aktiver Turn;
        zweite parallele turn.run -> error_code 'session_busy'. turn.cancel
        setzt das Abbruch-Event des laufenden Turns. overrides.set ist eine
        interne Methode, die nur der CommandDispatcher nach Right-Prüfung
        aufruft; externe Clients erhalten 'right_required'."""
    async def handle(self, request: RpcRequest) -> RpcResponse: ...
```

### 6.8 Fehlercode-Übersicht (stabil, englisch)

| Code | Bedeutung | Verwendete in |
|---|---|---|
| `override_revision_conflict` | CAS auf Session-Overrides verloren | `Storage.set_session_overrides` |
| `unknown_override_field` | Unbekanntes Override-Feld | `Storage.clear_session_override` |
| `unknown_model_ref` | Modellreferenz nicht im Katalog | `ModelRouteService`, Handler |
| `role_not_configured` | Rolle ohne Belegung | `ModelCatalog.require` (Bestand) |
| `route_not_declared` | Benannte Route nicht deklariert | `FastRouteHandler`, `ModelRouteService` |
| `unsupported_explicit_level` | Explizite Thinking-Stufe nicht unterstützt | `resolve_thinking` (Bestand) |
| `reasoning_not_supported` | Provider deklariert keine Zusammenfassungen | `ThinkingHandler` |
| `uncensored_profile_missing` | Kein Uncensored-Profil konfiguriert | `UncensoredHandler` |
| `handler_missing:<name>` | Registry-Eintrag ohne Handler | `CommandDispatcher.assert_complete` |
| `right_required` | Principal-Rolle reicht nicht | `CommandDispatcher.dispatch`, `GatewayServer` |
| `surface_not_allowed` | Befehl auf dieser Fläche nicht registriert | Parser/Dispatcher |
| `session_busy` | Paralleler Turn auf derselben Session | `GatewayServer` |
| `context_overflow` | Request passt nicht ins Fenster | `ContextBuilder` |
| `checksum_mismatch` / `manifest_invalid` / `artifact_missing` | Artefaktprüfung fehlgeschlagen | `verify_artifact` |
| `invalid_vector` | Embedding-Vektor leer/nicht endlich/falsch dimensioniert | `Embedder`-Implementierungen |
| `privilege_escalation_rejected` | `/exec` u. a. Lockerungsversuch | `CompatStatusHandler` |
| `always_ask_violation` | Session-„Always“ bei `always_ask` | `ApprovalCommandHandler` |
| `local_only_violation` | Externer Aufruf bei `local_only` | `Router` (Bestand, DENY_LOCAL_ONLY) |
| `unknown_local_principal` | OS-UID nicht als Owner konfiguriert | `PrincipalResolver` |
| `option_reserved` | Reservierter Befehl ohne Laufzeitwirkung aufgerufen | TUI-lokale Handler (`/wake`) |

## 7. SQLite-Schema und Migration

**Reservierte Version: 8.** Vorbedingung: Version 7 ist angewendet (reserviert für Phase 4). Die Migration ergänzt das in Phase 2 eingerichtete zentrale Register `MIGRATIONS: list[str]` in `storage/migrations.py` um genau einen achten Eintrag (Index 7); `SCHEMA_VERSION` wird auf 8 gesetzt. `worker.py` importiert ausschließlich dieses Register und besitzt keine eigene Migrationsliste oder versionspezifische DDL-Konstante. Der Register-Eintrag enthält genau die DDL aus dem folgenden Block; die Transaktionsumschlagung (`BEGIN IMMEDIATE`, DDL, `UPDATE schema_version SET version = 8`, `COMMIT` in einem einzigen `executescript`; bei Fehler `Rollback`) kommt aus `apply_migrations` aus Phase 2 und wird nicht pro Phase neu definiert.

```sql
-- Migration 8: Session-Overrides für Modell, Thinking, Uncensored und Suche.
-- Such-Spalten sind für Phase 12 reserviert und haben in Phase 5 keine
-- Laufzeitwirkung (first_build/README.md §6 reservierter Umfang; §9
-- 'reserved'-Kennzeichnung).
CREATE TABLE IF NOT EXISTS session_overrides (
    account         TEXT NOT NULL,
    channel         TEXT NOT NULL,
    conversation    TEXT NOT NULL,
    topic           TEXT NOT NULL DEFAULT '',
    model_ref       TEXT,               -- 'profil/modell-id', NULL = erben
    model_route     TEXT,               -- deklarierte benannte Route (z. B. 'light'), NULL = keine
    thinking_level  TEXT CHECK (thinking_level IS NULL OR thinking_level IN
                        ('off','low','moderate','high','max','ultra')),
    uncensored      INTEGER NOT NULL DEFAULT 0 CHECK (uncensored IN (0,1)),
    search_primary  TEXT,               -- RESERVIERT Phase 12
    search_fallback TEXT,               -- RESERVIERT Phase 12
    revision        INTEGER NOT NULL DEFAULT 1,
    updated_at      INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (account, channel, conversation, topic)
);
CREATE INDEX IF NOT EXISTS idx_session_overrides_updated
    ON session_overrides (updated_at);
```

**Begründung im Umfang:** Genau die vier im Migrationsregister reservierten Override-Familien (Modell inkl. benannter Route, Thinking, Uncensored, Suche). Keine weiteren Tabellen in Version 8.

**Upgrade-Pfad:** `Storage.open()` ruft `apply_migrations` (Phase 2). Für eine Datenbank auf Version 7 führt `apply_migrations` genau den achten Register-Eintrag in einem einzigen `executescript` aus, das `BEGIN IMMEDIATE`, die DDL aus Abschnitt 7 und `UPDATE schema_version SET version = 8` umschließt, mit `COMMIT` am Scriptende; bei jedem Fehler erfolgt `Rollback` und `StorageError('migration_failed')`. Bestehende `sessions`-Zeilen bleiben unverändert; Overrides entstehen erst bei erster Änderung (NULL/Defaults = Erben).

**Interrupt-Pfad:** Da DDL und `schema_version`-Update in demselben `executescript` mit `BEGIN IMMEDIATE`/`COMMIT` laufen, hinterlässt ein Abbruch entweder den vollständigen Stand vor Version 8 (Rollback) oder den vollständigen Stand 8 — niemals DDL ohne Versionsupdate oder ein Versionsupdate ohne DDL. Ein Neustart führt den Register-Eintrag erneut aus (`CREATE TABLE IF NOT EXISTS` idempotent). Test: Migration an einer Kopie abbrechen (Prozessabbruch während des Scripts), Neustart, Version 8 und Tabelle vorhanden, keine doppelten Zeilen.

**Rollback-Pfad:** Keine automatische Rückmigration (first_build/README.md §6). Rückweg: Schreibzugriffe stoppen, Gateway kontrolliert stoppen, Bestand samt WAL sichern (Dateikopie bei gestopptem Gateway oder SQLite-Backup-API), letzte kompatible Version (Schema 7) mit verifizierter Sicherung isoliert starten. Die Tabelle `session_overrides` bleibt in der gesicherten Datei erhalten und geht nicht verloren; ein altes Binary ignoriert sie. Vor dem Umschalten Zeilenzahlen und Stichproben vergleichen.

**Probe:** Migration an einer Kopie der Produktivdatenbank proben, anschließend Neustart und `Storage.stats()`-Abgleich (Schema-Version 8, `sessions`-Zeilenzahl unverändert).

## 8. Arbeitspakete

Reihenfolge ist verbindlich. Pakete mit disjunkten Dateien dürfen parallel laufen, sobald die Schnittstellen aus Abschnitt 6 eingefroren sind; Änderungen an `storage/worker.py`, `storage/migrations.py`, `commands/registry.py`, `gateway/server.py` werden vor den abhängigen Paketen gemergt (first_build/README.md §3).

---

### AP-5.1 Migration 8 und Storage-Erweiterung

- **Voraussetzungen/Dateien:** Phasen 2–4 abgeschlossen (Migration 7 angewendet). Dateien: `src/bloodclaw/storage/migrations.py` (MODIFY), `src/bloodclaw/storage/worker.py` (MODIFY), `tests/component/test_storage.py` (MODIFY), `tests/component/test_session_overrides.py` (ADD). Erstes Paket dieser Phase: synchronisiert die Planungsentscheidungen PE-5-1 bis PE-5-6 aus Abschnitt 13 in `ARCHITECTURE.md`/`DESIGN.md`/`COMMANDS.md`/`first_build/README.md` (nur ergänzende Präzisierung, keine Sicherheitsabschwächung).
- **Implementierungsschritte:**
  1. `storage/migrations.py`: zentrales Register `MIGRATIONS` um den achten Eintrag mit der DDL exakt nach Abschnitt 7 ergänzen (Index 7); der Eintrag enthält nur die DDL — `BEGIN IMMEDIATE`/`COMMIT` und das `schema_version`-Update umschließt `apply_migrations` aus Phase 2.
  2. `worker.py`: importiert `MIGRATIONS` aus `storage/migrations.py` und führt die Migrationen ausschließlich über `apply_migrations` aus (ein `executescript` je Version mit `BEGIN IMMEDIATE`, DDL und `schema_version`-Update, `COMMIT`; bei Fehler `Rollback`); besitzt keine eigene Liste; `SCHEMA_VERSION = 8`.
  3. `SessionOverrides`-Dataclass und die drei Methoden aus Abschnitt 6.1 implementieren; CAS über `UPDATE … WHERE revision = ?` mit `rowcount`-Prüfung.
  4. `clear_session_override` mit Feld-Allowlist; unbekanntes Feld → `StorageError('unknown_override_field')`.
- **Produktive Verdrahtung:** `GatewayServer` (AP-5.8) ruft `get_session_overrides` bei jedem Turn-Start; `ThinkingHandler`/`ModelCommandHandler`/`UncensoredHandler` (AP-5.6) schreiben über `set_session_overrides`; die TUI-Statusleiste liest über `overrides.get`-RPC.
- **Fehlerbehandlung/Sicherheitsgrenzen:** Revisionskonflikt → `override_revision_conflict`, kein Überschreiben; `uncensored` wird ausschließlich vom `UncensoredHandler` gesetzt (in `ModelCommandHandler` explizit ausgeschlossen, Negativtest in AP-5.6); Such-Felder werden von keinem Phase-5-Handler geschrieben.
- **Tests:** `tests/component/test_storage.py::test_migration_8_from_v7_copy` (echte SQLite-Kopie auf v7 bringen, migrieren, Version 8, `sessions`-Zeilen unverändert), `::test_migration_8_interrupt_resume` (Prozessabbruch während des Version-8-Scripts → Rollback auf Version 7 oder vollständiger Stand 8, niemals halb; Neustart, idempotent), `tests/component/test_session_overrides.py::test_cas_conflict` (zwei Schreiber, eine Revision, genau ein Erfolg), `::test_restart_persistence` (Override nach close/open noch vorhanden), `::test_unknown_field_rejected`, `::test_uncensored_default_off` (neue Session → 0). Negativ: unzulässiger `thinking_level`-Wert verletzt den CHECK-Constraint → `sqlite3.IntegrityError` wird zu `StorageError('constraint_violation')`.
- **Akzeptanzkriterien:** (1) Frische DB startet auf Version 8; (2) v7-Kopie migriert ohne Datenverlust (Zeilenzahl `sessions`/`messages` vorher/nachher gleich); (3) CAS lässt genau einen Schreiber gewinnen; (4) Overrides überleben Neustart; (5) Doku-Abgleich PE-5-1..P5-6 im selben PR committed.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____` (Commit-SHA des Pakets)
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_storage.py tests/component/test_session_overrides.py`
  - [ ] Beobachtetes Ergebnis: `_____` (Anzahl bestanden/fehlgeschlagen, Schema-Version aus `stats()`)
  - [ ] User-Boundary-Nachweis: `_____` (CLI `bloodclaw gateway status` zeigt `schema_version: 8` am echten Prozess; Revision, Umgebung, Aktion, Soll/Ist)

---

### AP-5.2 Zentrale i18n-Kataloge

- **Voraussetzungen/Dateien:** AP-5.1 gemergt (Registry-i18n-Keys stabil). Dateien: `src/bloodclaw/i18n/catalog.py` (ADD), `src/bloodclaw/i18n/locales/de.ftl` (ADD), `tests/component/test_i18n_catalog.py` (ADD).
- **Implementierungsschritte:**
  1. `Catalog`/`load_catalog` nach Abschnitt 6.2 implementieren (deterministischer Parser, fail closed).
  2. `de.ftl` mit allen Schlüsseln anlegen: jede `CommandSpec.i18n_key` aus der erweiterten Registry (AP-5.4 liefert die Liste), alle `CommandResult.message_key`-Werte aus Abschnitt 6.4, Statusleisten-Texte (`status.model_requested`, `status.model_serving`, `status.thinking_stored`, `status.thinking_effective`, `status.uncensored_on`, `status.uncensored_off`, `status.budget_remaining`), TUI-Beschriftungen (`tui.input_placeholder`, `tui.approval_title`), Fehlermeldungen je Fehlercode aus Abschnitt 6.8 (`error.override_revision_conflict` usw.).
  3. Literal-Texte in `commands/registry.py` bereinigen: `CommandSpec.description` wird zur Ladezeit aus dem Katalog über `i18n_key` befüllt und nicht mehr manuell gepflegt (keine Doppelpflege).
- **Produktive Verdrahtung:** `CommandDispatcher` und alle Handler erhalten den `Catalog` über `CommandContext.messages`; TUI-Widgets formatieren ausschließlich über `Catalog.format`; Texte werden als Key+Parameter über RPC übertragen und clientseitig formatiert (die TUI bleibt locale-fähig); fehlender Key auf Clientseite → Anzeige des Keys mit Fehlermarker, kein Absturz.
- **Fehlerbehandlung/Sicherheitsgrenzen:** Fehlender Schlüssel → `CatalogError('missing_key:<key>')`; im Produktivpfad wird der Fehler als strukturiertes Ereignis protokolliert und der technische Key angezeigt (kein stiller Fallback auf verstreute Literale). Keine Secrets/PII in Katalogtexten (AGENTS.md Regel 2); die Katalogdatei ist zur Laufzeit nicht schreibbar.
- **Tests:** `tests/component/test_i18n_catalog.py`: `test_load_de_catalog`, `test_missing_key_fails_closed`, `test_duplicate_key_rejected`, `test_missing_param_rejected`, `test_registry_keys_complete` (alle `i18n_key` aus `default_registry()` im Katalog), `test_result_keys_complete` (alle `MESSAGE_KEYS` der Handler im Katalog). Negativ: beschädigte `.ftl`-Datei (ungültige Zeile) → `CatalogError('invalid_locale_file')`.
- **Akzeptanzkriterien:** (1) Katalog lädt fehlerfrei; (2) Vollständigkeitstests grün; (3) kein Nutzertext in Phase-5-Code als Literal (Grep-Nachweis im PR über `src/bloodclaw/tui` und `src/bloodclaw/commands` ohne Befund außer Logs/Fehlercodes).
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_i18n_catalog.py`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (TUI zeigt `/help`-Ausgabe vollständig auf Deutsch aus dem Katalog; Screenshot-Protokoll `tests/manual/tui-80x24.md`)

---

### AP-5.3 Command-Parser

- **Voraussetzungen/Dateien:** AP-5.1, AP-5.2. Dateien: `src/bloodclaw/commands/parser.py` (ADD), `tests/component/test_command_parser.py` (ADD).
- **Implementierungsschritte:** `parse_command` exakt nach den sieben Regeln in Abschnitt 6.3 implementieren: Slash-Erkennung, Bot-Suffix-Handling, Alias-Auflösung über `registry.resolve`, Case-insensitivität der Subkommandos, Argumentzahlprüfung gegen `CommandSpec.args`, Flag-Parsing (`--key value`, `--key=value`), Flächenprüfung, Quote-/Codeblock-Ausschluss.
- **Produktive Verdrahtung:** TUI-Eingabezeile (AP-5.9) und CLI (`bloodclaw chat`) rufen `parse_command` vor jedem Dispatch; Kanal-Adapter (Phase 6) nutzen denselben Parser mit `bot_username`.
- **Fehlerbehandlung/Sicherheitsgrenzen:** Jeder Parse-Fehler ist eine lokale Ablehnung mit stabilem Code; unbekannte Slash-Eingaben erzeugen **keinen** Modellaufruf und **keinen** Tool-Call (Negativtest Pflicht). Freitext nach dem Befehl ist Nutzereingabe, keine rekursive Befehlsfolge (COMMANDS.md Bedienregeln).
- **Tests:** `tests/component/test_command_parser.py`: Positiv: `/think high`; `/model profil/hersteller/modell` (Modell-ID mit weiteren Schrägstrichen bleibt vollständig erhalten); `/uc`; Alias `/t` → `thinking`; `/models search Text mit Leerzeichen`; `--runtime name`-Flag; `/think@MyBot high` mit passendem `bot_username` → gültig. Negativ: `/nonexistent` → `unknown_command`; `/think` ohne Pflichtargument → `invalid_arguments`; ein nur auf TUI registrierter Befehl auf Surface TELEGRAM → `surface_not_allowed`; `/think high` innerhalb eines ``` Codeblocks ``` → `not_a_command`; `/think@OtherBot high` → `not_a_command`; mehrdeutiger Alias → `ambiguous_alias` (künstlich registrierter Konflikt in einer Test-Registry); `/search query x` in Phase 5 → `unknown_command` (Such-Befehl erst Phase 12, Test dokumentiert die Ownership-Grenze).
- **Akzeptanzkriterien:** (1) Alle Positiv-/Negativfälle grün; (2) kein Parse-Pfad erreicht einen Modellaufruf (durch Konstruktion plus Negativtest mit zählendem Mock-Provider in AP-5.5).
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_command_parser.py`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (TUI: Eingabe `/nonexistent` zeigt lokalisierten Hinweis; JSONL-Log weist keinen Modellaufruf nach)

---

### AP-5.4 Registry-Erweiterung und Ownership-Matrix

- **Voraussetzungen/Dateien:** AP-5.1–5.3. Dateien: `src/bloodclaw/commands/registry.py` (MODIFY), `tests/component/test_commands_models.py` (MODIFY).
- **Implementierungsschritte:**
  1. `CommandSpec` um `handler_id: str` (eindeutiger technischer Schlüssel, z. B. `"session.lifecycle"`) und `mutating: bool` erweitern; die bestehenden 14 Einträge gemeinsam migrieren (keine Dubletten).
  2. `default_registry()` auf genau die Phase-5-Befehle aus Abschnitt 4a erweitern (vollständige Liste in Abschnitt 6.4, Spalte „Befehle“). **Nicht** aufnehmen: alle in Abschnitt 4a den Phasen 6–16 zugeordneten Befehle.
  3. Namensmigration: kanonischer Name `stop` (COMMANDS.md) mit Alias `abort` (PE-5-5); `uncensored` mit Alias `uc` bleibt; `gateway` bleibt kanonisch für die Gateway-Verwaltung (PE-5-2); alle Aufrufstellen in Tests gemeinsam migrieren.
  4. Flächen: Phase-5-Befehle auf `(TUI, CLI)` bzw. `(ALL)`; TELEGRAM/WEB-Flächen werden erst in Phase 6/7 in `surfaces` aufgenommen — der Parser lehnt auf nicht gelisteten Flächen ab.
- **Produktive Verdrahtung:** `GatewayServer`-Start (AP-5.8) baut `default_registry()`, registriert alle Handler (AP-5.5/5.6) und ruft `assert_complete()`; TUI-Vervollständigung sowie `/help`/`/commands` leiten sich ausschließlich aus der Registry ab (ARCHITECTURE.md §4: Katalog, Hilfe, Vervollständigung aus einer Quelle).
- **Fehlerbehandlung/Sicherheitsgrenzen:** Doppelte Namen/Aliase werfen beim Registrieren (`duplicate_command`/`duplicate_alias`, Bestand); `assert_complete()` blockiert den Start bei fehlendem Handler; die Ownership-Matrix wird durch einen Test abgesichert (Negativliste unten).
- **Tests:** `tests/component/test_commands_models.py` erweitern: `test_phase5_command_set_complete` (Soll-Liste aus Abschnitt 6.4 == Registry-Namen), `test_no_phase6plus_commands_registered` (die Namen `skills`, `skill`, `learn`, `memory`, `search`, `websearch`, `fetch`, `mcp`, `github`, `plugins`, `ideas`, `cron`, `goal`, `devices`, `secrets`, `browser`, `dreaming`, `curator`, `channels`, `topic`, `incognito`, `compact`, `heartbeat`, `pair`, `backup`, `health`, `doctor` sind **nicht** in `default_registry()` enthalten), `test_every_spec_has_handler_id`, `test_stop_canonical_abort_alias`, `test_gateway_keeps_canonical` (PE-5-2). Die 19 Bestands-Tests (davon 9 Registry-Tests) nach der Namensmigration anpassen, nicht löschen.
- **Akzeptanzkriterien:** (1) Registry == Phase-5-Sollmenge; (2) keine Phase-6+-Befehle registriert; (3) alle Bestands-Tests nach gemeinsamer Migration grün.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_commands_models.py`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (TUI-Vervollständigung zeigt genau die Phase-5-Befehle; `/commands`-Ausgabe ohne Skill-/Memory-Befehle)

---

### AP-5.5 Handler-Paket A: Session, Laufsteuerung, Export, Approvals, Kompat

- **Voraussetzungen/Dateien:** AP-5.4 (Registry eingefroren), AP-5.1 (Overrides), Phase-2/3-Schnittstellen (`SessionScheduler.submit`/`next_action`/`complete` aus `gateway/queue.py`, Approval-Store, `LeakDetector.redact`) als Voraussetzung. Dateien: `src/bloodclaw/commands/dispatcher.py` (ADD: `CommandDispatcher` plus die Handler-Klassen `HelpHandler`, `StatusHandler`, `SessionLifecycleHandler`, `ContextHandler`, `TurnCorrectionHandler`, `ExportHandler`, `LiveControlHandler`, `SideQuestionHandler`, `VerbosityHandler`, `UsageHandler`, `CompatStatusHandler`, `BashHandler`, `ToolsViewHandler`, `ConfigViewHandler`, `ReloadHandler`, `GatewayCommandHandler`, `ApprovalCommandHandler` aus Abschnitt 6.4), `tests/component/test_command_dispatcher.py` (ADD).
- **Implementierungsschritte:**
  1. `CommandDispatcher`, `CommandContext`, `CommandResult`, Protokolle `CommandHandler`/`CommandResponder` nach Abschnitt 6.3 implementieren.
  2. Handler-Klassen mit `MESSAGE_KEYS`-Klassenattribut und `handle()` implementieren; jede Senke konkret: `SessionLifecycleHandler` → `Storage.ensure_session` + Session-Metadaten aus Migration 5; `LiveControlHandler.stop` → `GatewayServer`-Cancel-Token; `LiveControlHandler.pause` → `Storage.set_paused(True)` (Right ADMIN); `SideQuestionHandler` → `AgentCore.run` mit flüchtiger Session-Kennung `side-<uuid>` und `ToolDispatcher` in Readonly-Sicht; `ExportHandler` → redigierter Export über `LeakDetector.redact()`; `ApprovalCommandHandler` → RPC `approval.list`/`approval.decide` mit Revisionsbindung; `BashHandler` → `ToolDispatcher.dispatch(ToolCall(name="shell", …))`.
  3. Rechtehierarchie in `CommandDispatcher.dispatch` nach dem Mapping in Abschnitt 6.3 durchsetzen.
- **Produktive Verdrahtung:** Eingang TUI-Eingabezeile/CLI → `parse_command` → `CommandDispatcher.dispatch` → Handler → Senke (Storage/GatewayServer/BudgetEnforcer/ToolDispatcher). Jeder Handler ist über mindestens einen echten Eingang erreichbar; `/btw` ist über TUI und CLI erreichbar und verändert nachweisbar nicht die Hauptsession (Test vergleicht History vorher/nachher).
- **Fehlerbehandlung/Sicherheitsgrenzen:** `/discard` ohne Wiederholung; `/retry` nur als Bestätigung der letzten Eingabe (kein automatischer Re-Dispatch von Tool-Aufrufen); `/approve always` bei `always_ask` → `always_ask_violation`; Export redigiert vor dem Schreiben; `/config` nur TUI/CLI und redigiert; unbekannte Principal-Rolle fail closed.
- **Tests:** `tests/component/test_command_dispatcher.py`: `test_dispatch_unknown_right_denied`, `test_stop_cancels_active_turn` (GatewayServer-Mock mit gesetztem Cancel-Event), `test_pause_requires_admin`, `test_btw_does_not_mutate_history` (Storage-History vorher/nachher identisch, Budgetbuchung vorhanden), `test_retry_confirms_instead_of_replaying` (kein zweiter Tool-Call), `test_approve_always_ask_violation`, `test_approve_revision_conflict`, `test_export_redacts_secret_marker` (synthetischer Marker `sk-test-123` fehlt in der Exportdatei), `test_bash_routes_through_dispatcher` (Policy-Deny bleibt Deny), `test_exec_escalation_rejected`, `test_config_surface_restricted`, `test_unknown_command_triggers_no_model_call` (zählender Mock-Provider bleibt bei 0). Negativ: Handler-Wurf → `handler_error:*` plus strukturiertes Ereignis, kein Absturz des Dispatchers.
- **Akzeptanzkriterien:** (1) Alle Handler über Parser+Dispatcher aufrufbar; (2) Negativtests grün; (3) `/btw`-Isolation und Export-Redaktion an echter SQLite und echtem Dispatcher nachgewiesen.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_command_dispatcher.py`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (CLI-Prozess: `bloodclaw chat` → `/stop` bricht den sichtbaren Lauf ab; Protokoll mit Revision/Aktion/Soll/Ist)

---

### AP-5.6 Handler-Paket B: Modell, Thinking, Uncensored, Voice

- **Voraussetzungen/Dateien:** AP-5.5, AP-5.1. Dateien: `src/bloodclaw/models/catalog.py` (MODIFY), `src/bloodclaw/models/routes.py` (ADD), `src/bloodclaw/commands/dispatcher.py` (MODIFY: `ThinkingHandler`, `FastRouteHandler`, `UncensoredHandler`, `VoiceHandler`), `tests/component/test_command_dispatcher.py` (MODIFY), `tests/component/test_session_overrides.py` (MODIFY).
- **Implementierungsschritte:**
  1. `models/catalog.py`: `ModelCapabilities` sowie `ModelAssignment.runtime/route` ergänzen.
  2. `models/routes.py`: `ModelRouteService` nach Abschnitt 6.5 mit Auflösungsreihenfolge, benannten Routen und Fallback-Attribution; `ModelCommandHandler` mit allen Unterbefehlen aus Abschnitt 6.4 (Auswahl, Status, Rollen, Fallbacks, Tasks, Decision/Embedding/STT/TTS); `-a/-g`-Flags nur mit ADMIN/OWNER und bestätigtem Diff (Diff-Anzeige vor dem Schreibzugriff, Bestätigung im selben Dialog).
  3. `ThinkingHandler`: `/think <stufe|default>` schreibt `thinking_level` per CAS; `/think default` ruft `clear_session_override('thinking_level')`; ungültige Stufe → `unsupported_explicit_level` mit i18n-Meldung; `/reasoning show|hide|on|off|stream` prüft die `ModelCapabilities` des effektiven Modells.
  4. `UncensoredHandler`: `/uc` toggelt `uncensored` per CAS; vor dem Einschalten prüfen, ob ein Uncensored-Profil konfiguriert ist (sonst `uncensored_profile_missing`); strukturiertes Ereignis `uncensored.toggled` mit Session-Attribution; Status dauerhaft sichtbar (AP-5.9 `StatusBar`).
  5. `FastRouteHandler`: `/fast on` setzt `model_route` auf die im Profil deklarierte Route mit Namen `fast` oder `light` (eindeutige Auflösung, sonst `route_not_declared`); `/fast default` löscht den Override.
  6. `VoiceHandler`: ausschließlich `/voice on|off|tts|status` und `/talkvoice` — Schalter flüchtig in Phase 5 (PE-5-6); `/voice status` zeigt effektiv „aus“ mit Grund. Sämtliche `/stt…`- und `/tts…`-Unterbefehle einschließlich `status|provider|limit|audio|voices|voice <name>|model <Referenz>|default` werden allein von `ModelCommandHandler` verarbeitet; eine zweite Registrierung oder Handler-Zuständigkeit ist durch `assert_complete()` ausgeschlossen.
- **Produktive Verdrahtung:** Alle Handler schreiben über `Storage.set_session_overrides`/`clear_session_override` (echte SQLite) und lesen über `ModelRouteService`; wirksam werden die Overrides im nächsten Turn über `AgentCore.run` (AP-5.7) — Nachweis: ein Turn nach `/think high` läuft mit aufgelöster Stufe `high` (Test mit aufzeichnendem Mock-Provider).
- **Fehlerbehandlung/Sicherheitsgrenzen:** Uncensored ausschließlich über `/uc` (Test: `/model role uncensored <ref>` aktiviert die Rolle nicht — `uncensored` bleibt 0); `-g`-Wechsel ohne ADMIN → `right_required`; Embedding-Index-Wechsel → `index_rebuild_required` mit Hinweis auf Phase 8 (die Rollenzuordnung selbst wird gespeichert); Ultra ändert keine Rechte (Test in AP-5.7).
- **Tests:** `tests/component/test_command_dispatcher.py` erweitern: `test_think_sets_override_and_applies_next_turn`, `test_think_default_clears`, `test_think_unsupported_rejected`, `test_uc_toggles_visible_and_logged`, `test_model_role_uncensored_does_not_activate`, `test_fast_route_not_declared_rejected`, `test_model_global_requires_admin`, `test_embedding_index_rebuild_deferred`, `test_reasoning_not_supported_rejected`, `test_voice_status_shows_effective_off`. `tests/component/test_session_overrides.py`: `test_thinking_override_roundtrip`, `test_uncensored_writable_only_via_uc_handler` (Dispatcher-Ebene: kein anderer registrierter Handler setzt das Feld `uncensored`).
- **Akzeptanzkriterien:** (1) `/think` wirkt im Folgeturn nachweisbar; (2) `/uc` sichtbar und protokolliert, Default aus, neue Session aus; (3) kein Handler außer `UncensoredHandler` schreibt `uncensored`; (4) `-a/-g` nur mit Recht und Diff.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_command_dispatcher.py tests/component/test_session_overrides.py`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (TUI 80×24: `/uc` schaltet die Statusleisten-Anzeige sichtbar um; Vorher/Nachher-Screenshot-Protokolle)

---

### AP-5.7 Provider-Integration und Agent-Core

**Zusätzliche Abnahme** — Die fünf Protokollfamilien sind der erste Ausbauschritt. Alle Anbieterziele, Auth-Varianten und Rollenpfade einzeln zuordnen und belegen. [Vertrag M](coverage.md#m--modelle-anbieter-und-sprache).

- **Voraussetzungen/Dateien:** AP-5.1, AP-5.6 (Rollen/Overrides stabil), Phase 4 (Router mit `for_turn`/`BoundRouterAdapter`/`stream_with_attribution`, Budget mit `check_and_reserve(max_cost_usd, *, role, provider, model, max_tokens=None, reference=None)`, `GatewayBootstrap.secret_manager()` und `SecretBindingService`, `providers/adapter.py`+`http.py` als ADD-Bestand). Dateien: `src/bloodclaw/providers/adapter.py`, `http.py` (beide MODIFY — ADD war Phase 4), `local.py`, `artifacts.py`, `decision.py`, `embedding.py`, `stt.py`, `tts.py` (ADD), `src/bloodclaw/core/thinking.py`, `context.py`, `agent.py` (ADD), `src/bloodclaw/tools/registry.py` (MODIFY: Phase-3-Register erweitern), `tests/component/test_provider_adapters.py`, `test_local_provider_paths.py`, `test_thinking_controller.py`, `test_agent_core.py` (ADD), `tests/support/mock_transport.py` (ADD), `pyproject.toml`+`uv.lock` (MODIFY: optionale Gruppen `onnx`, `stt`, `tts`).
- **Implementierungsschritte:**
  1. `providers/adapter.py`: den Phase-4-Vertrag (kanonischer `ModelAdapter` mit `stream()`/`complete()`) um die Protokolle/Enums/Dataclasses aus Abschnitt 6.6 ERWEITERN — keine Neuanlage, keine zweite `ModelAdapter`-Definition (`grep -rn "class ModelAdapter" src/bloodclaw` bleibt bei genau einem Treffer in `providers/adapter.py`).
  2. `providers/http.py`: die vorhandene Datei um die fünf Familien-Adapter mit je `build_request`/`parse_response`/`parse_stream_event`/`classify_error` ERWEITERN (Bestand `HttpModelAdapter` bleibt die OpenAI-Chat-Completions-Implementierung); injiziertes `HttpTransport`-Protokoll; Produktivimplementierung `UrllibTransport` (Standardbibliothek, keine neue Pflichtdependence). Jeder blockierende urllib-Aufruf läuft über `asyncio.to_thread` außerhalb des Event-Loops; das Cancel-Event wird vor dem Start und zwischen Response-Blöcken geprüft, ein bereits blockierender Socket-Read erhält ein konfiguriertes Timeout und wird nach Cancel geschlossen. `MockTransport` liegt in `tests/support/`; Secret-Auflösung nur lesend im Adapter über `GatewayBootstrap.secret_manager()` (Phase 4), Secret-Mutationen ausschließlich über `SecretBindingService.set_state` (Phase 4) — kein eigener Schreibpfad; Header werden nie geloggt.
  3. `providers/local.py`: `LocalWorkerAdapter` (HTTP gegen explizit konfiguriertes Loopback-Ziel, gleiches Adapter-Protokoll), `OnnxLocalAdapter` (ONNX Runtime im separaten Worker-Prozess über die `worker/isolation.py`-Mechanik, ressourcenbegrenzt).
  4. `providers/artifacts.py`: `verify_artifact` mit SHA-256 und Pflichtfeldprüfung; `import_existing_artifact` kopiert ein vorhandenes Artefakt nach Prüfung in die Datenwurzel (kein Download).
  5. `providers/decision.py`, `embedding.py`, `stt.py`, `tts.py`: je Protokoll plus lokale und API-Implementierung nach Abschnitt 6.6 inkl. aller Validierungsregeln.
  6. `core/thinking.py`: `ThinkingController` nach Abschnitt 6.7; `apply()` mit Protokoll-Tabelle: OpenAI Chat/Responses → `reasoning_effort`-Mapping (off→Parameter weglassen, low→`low`, moderate→`medium`, high→`high`, max→`high` mit erhöhtem Budget, ultra→höchster deklarierter nativer Wert); Anthropic → `thinking`-Budget-Token-Mapping; Gemini → `thinkingConfig`; Ollama/lokale Modelle ohne Reasoning-Support → Stufe wird auf die höchste unterstützte geclampt und gespeichert/effektiv getrennt angezeigt. Ultra: zusätzlich Harness-Guidance-Block im Systemprompt (Plan→Ausführen→Beobachten→Verifizieren), **keine** zusätzlichen Tools, kein geändertes Risk-Profil.
  7. `core/context.py`, `core/agent.py`: nach Abschnitt 6.7; `AgentCore.run` baut genau einen `BoundRouterAdapter` über `router.for_turn(...)` (Phase 4) und übergibt ihn als **einziges** `model` an `run_turn` — kein äußerer `execute_with_attribution`-Aufruf um den Loop; dazu `ToolDispatcher` (Phase-3-`ToolHandler.call(arguments, *, call_id, model_output_context)`) + `ThinkingController` + `ContextBuilder`; `TurnResult.session_id` wird attribuiert (Phase 1, Pflichtfeld ohne leeren Default), Attribution über `BoundRouterAdapter.result()`.
  8. `tools/registry.py`: das in Phase 3 angelegte `ToolSchemaRegistry` um Prompt-Definitionen und Handler-Bindungen für `runtime_info` (Bestand) und `shell` (Phase 3) erweitern; einziger Eingang für `ToolDispatcher` und `run_turn`, keine zweite Registry.
- **Produktive Verdrahtung:** Eingang ist `GatewayServer.turn.run` (AP-5.8) → `AgentCore.run` → `ModelRouteService.resolve_role` → `router.for_turn(...)` liefert den `BoundRouterAdapter` als **einziges** `model` für `run_turn` (Phase 4) → `run_turn`-Schleife: `BoundRouterAdapter.complete` → `execute_with_attribution` (Aggregation) → `Router.stream_with_attribution` (je Versuch `check_route` → `check_and_reserve(max_cost_usd, *, role, provider, model, max_tokens=None, reference=None)` → ProviderAdapter `http.py`/`local.py` → `provider_attempts` → reconcile/reconcile_failed → Fallback; Replay-Sperre) bzw. `complete` → aggregierendes `execute_with_attribution` (kein zweiter Modellaufruf) → Tool-Calls mit Phase-3-`ToolHandler.call(arguments, *, call_id, model_output_context)` über den `ToolDispatcher` → `TurnResult.session_id` attribuiert (Phase 1) → Attribution über `BoundRouterAdapter.result()`. Ein äußerer `execute_with_attribution`-Aufruf um `run_turn` ist verboten (Negativtest `test_no_duplicate_model_call_around_turn`). Decision/Embedding/STT/TTS werden über dieselbe Rollen-Auflösung erreicht (`/stt model …` wählt die Route; Sprachnachrichten folgen erst in Phase 6; in Phase 5 über das CLI-Kommando `bloodclaw models test --role stt` mit synthetischer Audiodatei erreichbar).
- **Fehlerbehandlung/Sicherheitsgrenzen:** Kein Replay nach erstem Token/Tool-Call/Abbruch (Router-Regel, Test); `local_only` plus ausgefallener Worker → kein API-Aufruf (Test mit zählendem Mock-Transport); Fehlerklassifikation auth/rate_limit/timeout/network/context_overflow/provider/policy; 401/403 sperren die Bindung und melden; Artefaktprüfung vor jedem Laden; Decision-Ausgabe validiert, Enthaltung möglich, nie rechteverleihend; Embedding-Vektorräume nie mischen (Fingerprint-Vergleich, sonst FTS5); STT nur finales Transkript; TTS-Abbruch stoppt die Synthese; keine Locks über Modell-/Netzwerkaufrufe.
- **Tests:** `tests/component/test_provider_adapters.py`: je Familie `test_<familie>_request_schema`, `test_<familie>_parse_stream`, `test_<familie>_error_classification` (für openai_chat, openai_responses, anthropic, gemini, ollama), dazu übergreifend `test_no_replay_after_first_token`, `test_no_replay_after_tool_call`, `test_no_replay_after_cancel`, `test_requested_vs_serving_attribution`. `tests/component/test_local_provider_paths.py`: `test_decision_local_onnx` (Mock-ONNX-Runtime), `test_decision_api_schema_validated`, `test_decision_abstain_triggers_no_tool_execution`, `test_embedding_fingerprint_mismatch_rejected`, `test_embedding_invalid_vector_rejected`, `test_stt_local_final_only`, `test_stt_api_mock`, `test_tts_local_abort_stops`, `test_local_only_no_network` (zählender Transport, kein externer Aufruf), `test_artifact_checksum_mismatch_rejected`, `test_artifact_manifest_invalid`. `tests/component/test_thinking_controller.py`: `test_chain_inline_to_provider_fallback`, `test_explicit_unsupported_rejected`, `test_inherited_clamped_visible`, `test_ultra_no_extra_tools` (Tool-Liste vor/nach Ultra identisch), `test_ultra_no_right_change` (Risk-Profil unverändert), `test_stored_vs_effective_visible`. `tests/component/test_agent_core.py`: `test_budget_reserved_before_call`, `test_attribution_recorded`, `test_cancel_no_replay`, `test_context_overflow_before_dispatch`, `test_shell_tool_through_dispatcher`, `test_turn_result_session_id_attributed` (Phase 1: `TurnResult.session_id` entspricht `TurnInput.session_id`, kein leerer Default), `test_tool_handler_call_receives_call_id_and_model_output_context` (Phase 3: aufzeichnender Handler prüft beide Pflicht-kwargs), `test_no_duplicate_model_call_around_turn` (Phase 4: zählender Provider belegt genau einen Modellaufruf pro Turn — `run_turn` erhält ausschließlich den `BoundRouterAdapter` aus `router.for_turn(...)`, kein äußerer `execute_with_attribution`-Zusatzaufruf; `check_and_reserve` erhält die volle Phase-4-Signatur), `test_for_turn_adapter_result_attribution` (`BoundRouterAdapter.result()` liefert das aggregierte `ModelCallResult` mit requested/serving).
- **Akzeptanzkriterien:** (1) Alle fünf Protokollfamilien gegen Mock-Transport grün; (2) Decision/Embedding/STT/TTS je lokal und API nachweisbar; (3) `local_only` ohne Netz; (4) Ultra ohne Mehrrechte; (5) Budget vor jedem Aufruf; (6) Attribution requested/serving in Ledger und Status.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_provider_adapters.py tests/component/test_local_provider_paths.py tests/component/test_thinking_controller.py tests/component/test_agent_core.py`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (CLI `bloodclaw models test --role decision` mit synthetischem Artefakt am echten Prozess; Ausgabe mit angefragter/tatsächlicher Route)

---

### AP-5.8 Gateway-Dienst, Identity und RPC

- **Voraussetzungen/Dateien:** AP-5.7 (AgentCore steht), AP-5.5/5.6 (Handler stehen). Dateien: `src/bloodclaw/gateway/identity.py` (MODIFY — ADD war Phase 2), `rpc.py`, `server.py` (ADD), `tests/component/test_gateway_server.py` (ADD).
- **Implementierungsschritte:**
  1. `gateway/identity.py`: `PrincipalResolver.resolve_local` nach Abschnitt 6.7 als Erweiterung des Phase-2-Dienstes (`PrincipalRegistry` mit `ensure_owner`/`make_owner_scope`/`validate_owner_scope`/`to_policy_principal`, `PrincipalRef`; OS-UID-Abgleich gegen die konfigurierte Owner-UID; Abweichung fail closed mit `IdentityError('unknown_local_principal')`; owner_scope ausschließlich via `make_owner_scope(owner, agent)` mit `validate_owner_scope`-Prüfung, keine Doppelpunkt-Verkettung).
  2. `gateway/rpc.py`: `RpcMethod`-Enum, `RpcRequest`/`RpcResponse`, Fehlercodes, `GatewayService`-Protokoll und produktiven `UnixGatewayClient` nach Abschnitt 6.7 implementieren; der Client bindet die Principal beim Connect und erzeugt/validiert `request_id` und Antworten.
  3. `gateway/server.py`: `GatewayServer.serve` über Unix-Socket (`data_root/gateway.sock`, Modus 0600); pro Verbindung Principal binden; Methoden implementieren: `session.list/get`, `turn.run` (startet `AgentCore.run` als Task, ein aktiver Turn je Session, `session_busy` bei Kollision), `turn.cancel`, `overrides.get`, `overrides.set` (nur intern aus dem `CommandDispatcher`-Kontext nach Right-Prüfung; externe Clients erhalten `right_required`), `status.get`, `approval.list/decide`, `config.get/reload`, `models.list`.
  4. Startup-Sequenz erweitern: `GatewayBootstrap.start()` → Config → Storage → `PrincipalResolver` → `AgentCore` → `CommandDispatcher` mit allen Handlern und einem `UnixGatewayClient` als `GatewayService` → `assert_complete()` → `GatewayServer.serve`. Die Bereitschaft (`Readiness.READY`) wird erst nach erfolgreichem Gate gemeldet.
- **Produktive Verdrahtung:** TUI (AP-5.9) und CLI verbinden sich über den Unix-Socket; jeder Befehl und jeder Turn läuft über diese eine Control Plane (ARCHITECTURE.md §2 Kernprinzip). Kein zweiter Dispatch-Pfad.
- **Fehlerbehandlung/Sicherheitsgrenzen:** Unbekannte RPC-Methode → `unknown_method`; Rechtverletzung → `right_required`; Socket-Rechte falsch → Start blockiert (`BootstrapError('socket_permissions')`); keine Locks über Modellaufrufe; Abbruch wird an den laufenden Turn weitergereicht; späte Ergebnisse nach Abbruch werden verworfen.
- **Tests:** `tests/component/test_gateway_server.py`: `test_socket_owner_only` (Rechte 0600), `test_unknown_method_rejected`, `test_right_required_on_privileged`, `test_session_busy_on_parallel_turn`, `test_cancel_reaches_running_turn`, `test_overrides_set_external_denied`, `test_startup_gate_blocks_missing_handler` (Registry-Eintrag ohne Handler → Start schlägt fehl mit `handler_missing:<name>`), `test_readiness_only_after_gate`, `test_client_rejects_mismatched_response_id` und `test_client_timeout_maps_to_gateway_unavailable`. Negativ: Verbindung mit falscher OS-UID → `unknown_local_principal`.
- **Akzeptanzkriterien:** (1) Gateway startet nur mit vollständiger Handler-Verdrahtung; (2) ein aktiver Turn je Session erzwungen; (3) privilegierte Methoden rollengebunden; (4) Socket owner-only.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_gateway_server.py`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (zwei echte Prozesse: Gateway plus CLI-Client; `/status` über den Socket; Protokoll mit Revision/Umgebung/Soll/Ist)

---

### AP-5.9 Textual-TUI

- **Voraussetzungen/Dateien:** AP-5.8 (Gateway-Dienst steht), AP-5.2 (Katalog). Dateien: `src/bloodclaw/tui/app.py`, `chat.py`, `status.py`, `settings.py`, `widgets.py` (ADD), `tests/system/test_tui_boundary.py` (ADD), `tests/manual/tui-80x24.md`, `tests/manual/tui-120x40.md` (ADD), `pyproject.toml`/`uv.lock` (MODIFY: `textual` als Pflichtdependence).
- **Implementierungsschritte:**
  1. `tui/app.py`: `BloodClawApp(App)` mit Layout aus `ChatView` (Mitte), `StatusBar` (Fuß), `CommandInput` (Eingabe). Start verbindet per Unix-Socket mit `GatewayServer`, lädt Katalog und Registry-Sicht über RPC; registriert die TUI-lokalen Display-Handler aus Abschnitt 6.4 in einem clientseitigen `CommandDispatcher` (TUI-lokale Befehle werden lokal dispatched, Gateway-Befehle gehen per RPC an denselben serverseitigen Dispatcher).
  2. `tui/chat.py`: `ChatView` rendert Nutzer-/Assistenten-Turns, Streaming-Text, redigierten Tool-Fortschritt; `/btw`-Nebenansicht als eigener, klar getrennter Bereich ohne Schreibzugriff auf die Haupt-History.
  3. `tui/status.py`: `StatusBar` mit den Pflichtangaben aus DESIGN.md §2: aktive Modellrollen, angefragter vs. bedienender Provider/Modell, gespeicherter vs. effektiver Thinking Mode (bei Abweichung beide), Uncensored-Status (deutlich sichtbar bei Aktivierung), Autonomiestufe, Budgetlage (Tagesrest, `unpriced_tokens`-Hinweis bei Bedarf).
  4. `tui/settings.py`: Einstellungsseiten Modelle (Anbieter→paginierte Modelle→Rolle, Status/Filter), Thinking-Defaults, Darstellung; schreibende Aktionen nur mit passender Rolle und Diff-Bestätigung; keine Secret-Eingabefelder.
  5. `tui/widgets.py`: `CommandInput` (Vervollständigung aus der Registry, nur für die aktuelle Fläche und Rolle sichtbare Befehle), `ApprovalCard` (Tool, Risiko, gekürzte Vorschau `approval_preview_chars`, Ablauf, Entscheidungen), `ModelPicker`, `BudgetMeter`.
  6. Approval-Fluss: `ApprovalCard` erscheint bei ausstehender Freigabe; Entscheidung `/approve <id> once|session` oder `/deny <id>` über denselben Dispatcher; Timeout wird sichtbar.
- **Produktive Verdrahtung:** Echter Eingang = Tastatureingabe in `CommandInput` → Parser → Dispatcher (lokal oder RPC) → Handler → Gateway → Senke; Antwort-Streaming zurück über RPC-Events in `ChatView`. `/stop` bricht den sichtbaren Lauf ab und entfernt die Stop-Schaltfläche.
- **Fehlerbehandlung/Sicherheitsgrenzen:** Gateway nicht erreichbar → TUI zeigt einen blockierenden Hinweis und bleibt für lokale Diagnose bedienbar (kein stiller Offline-Modus mit Modellaufrufen); fehlender i18n-Key → Key mit Fehlermarker; keine Secrets in Widgets; Inkognito ist in Phase 5 nicht verfügbar (`/incognito` unregistriert → lokale Ablehnung, Phase 8).
- **Tests:** `tests/system/test_tui_boundary.py` mit Textual-Pilot: `test_tui_80x24_status_bar_visible` (`async with app.run_test(size=(80, 24))`: StatusBar zeigt Modell/Thinking/Uncensored/Budget ohne Überlauf; semantische Renderer-Evidenz über abgefragten Widget-Text), `test_tui_120x40_chat_and_completion` (`size=(120, 40)`: ChatView plus Vervollständigung sichtbar), `test_tui_80x24_approval_card_fits` (ApprovalCard bei 80×24 vollständig sichtbar, Buttons erreichbar), `test_tui_command_unknown_shows_i18n_hint`, `test_tui_uc_toggles_status_visible`, `test_tui_stop_aborts_visible_run` (Aktion plus beobachtetes Ergebnis). Manuelle Protokolle `tests/manual/tui-80x24.md` und `tests/manual/tui-120x40.md` mit datenschutzsicheren Screenshots (synthetische Inhalte) und den Feldern Revision/Aktion/Umgebung/Soll/Ist.
- **Akzeptanzkriterien:** (1) Pilot-Nachweise bei beiden Viewport-Größen grün; (2) StatusBar-Pflichtangaben bei 80×24 vollständig sichtbar; (3) `/uc`-Umschaltung sichtbar; (4) `/stop` bricht sichtbar ab; (5) manuelle Protokolle ausgefüllt.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/system/test_tui_boundary.py`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (die Pilot-Tests sind der Boundary-Nachweis am TUI-Renderer; zusätzlich manuelles Protokoll je Viewport)

---

### AP-5.10 CLI-Verdrahtung, Fixtures und Dokumentationsabgleich

- **Voraussetzungen/Dateien:** AP-5.9. Dateien: `src/bloodclaw/cli.py` (MODIFY), `tests/fixtures/traces/04_session_overrides.json` (ADD), `tests/component/test_cli_eval.py` (MODIFY), `ARCHITECTURE.md`/`DESIGN.md`/`COMMANDS.md` (MODIFY, nur die Abschnitt-13-Punkte, falls in AP-5.1 nicht bereits erfolgt).
- **Implementierungsschritte:**
  1. `cli.py`: `bloodclaw chat` startet bei nicht laufendem Gateway dieses im selben Prozess über `GatewayBootstrap` + `GatewayServer` und verbindet die TUI darauf; bei laufendem Gateway verbindet es sich über den Socket (eine zweite Generation wird vom Lockfile abgewiesen, die TUI verbindet sich stattdessen mit der laufenden). `bloodclaw models list|status|scan|test` mit denselben Berechtigungen wie die TUI-Verwaltung (DESIGN.md §4.1); `scan` fragt nur konfigurierte Ziele ab (nie eine LAN-Durchsuchung), `test` nur mit synthetischen Eingaben und bei kostenpflichtiger Inferenz nach bewusster Bestätigung.
  2. Replay-Fixture `04_session_overrides.json`: Turn mit Inline-Thinking-Direktive und Session-Override; `expects` prüfen, dass die aufgelöste Stufe im Mock-Provider ankommt und dass ein unbekannter Slash-Befehl keinen Modellaufruf erzeugt (erwartete Provider-Aufrufzahl plus `response_not_contains` des Fehlertextes).
  3. `test_cli_eval.py` um Positiv-/Negativfälle für `chat`/`models` ergänzen (Subprozess-Grenze mit `S603`-Kommentar wie im Bestand).
  4. Dokumentationsabgleich: Abschnitt 13 vollständig abarbeiten; `BUILD_PLAN.md` bleibt bei allen Implementierungs-PR dieser Phase unverändert — Fortschritt wird ausschließlich in den first_build-Fortschrittschecklisten und den PR-Nachweisen geführt (first_build/README.md §1).
- **Produktive Verdrahtung:** CLI-Prozess → TUI/Gateway wie AP-5.8/5.9; `models test` → `ModelRouteService` → ProviderAdapter mit synthetischer Eingabe → Ausgabe mit Attribution.
- **Fehlerbehandlung/Sicherheitsgrenzen:** `models test` ohne Bestätigung bei kostenpflichtigem Profil → Ablehnung; `scan` nur konfigurierte Endpoints; keine Secret-Ausgabe; Exit-Codes: 0 Erfolg, 1 Fehler, 2 blockierter Start (DESIGN.md §2).
- **Tests:** `tests/component/test_cli_eval.py::test_cli_chat_help`, `::test_cli_models_list`, `::test_cli_models_test_requires_confirmation`, `::test_cli_scan_only_configured`; Replay: `uv run --locked bloodclaw eval run` grün inkl. neuer Fixture; die neue Pflichtfixture scheitert nachweisbar an einem leeren Lauf (Bestandsregel, Nachweis im PR).
- **Akzeptanzkriterien:** (1) CLI-Befehle am echten Prozess nachgewiesen; (2) Replay-Suite grün; (3) Doku-Abgleich committed; (4) Definition of Done (Abschnitt 12) vollständig abhakbar.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_cli_eval.py && uv run --locked bloodclaw eval run`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (CLI-Prozess-Protokolle für `chat` und `models`)

---

## 9. End-to-End-Abläufe

### 9.1 Hauptpfad: Lokaler Chat-Turn mit Modell- und Thinking-Wechsel

1. Betreiber startet `bloodclaw chat`; die CLI prüft das Lockfile: kein Gateway → startet `GatewayBootstrap` + `GatewayServer` im selben Prozess; Socket `data_root/gateway.sock` (0600) wird geöffnet; `assert_complete()` passiert.
2. Die TUI verbindet sich, `PrincipalResolver.resolve_local` bindet den Owner; `status.get` liefert Rollen/Overrides; die `StatusBar` rendert angefragt/tatsächlich, Thinking gespeichert/effektiv, Uncensored aus, Budget.
3. Betreiber tippt `/model profil/modell-a` → Parser → `ModelCommandHandler` → `ModelRouteService` validiert die Referenz → `set_session_overrides(model_ref=…)` per CAS → Bestätigung über i18n-Key in `ChatView`.
4. Betreiber tippt `/think high` → `ThinkingHandler` → CAS auf `thinking_level='high'`.
5. Betreiber tippt Freitext → kein Slash → Turn-Eingang: `GatewayServer.turn.run` → `AgentCore.run`: Overrides laden, `ThinkingController.resolve` (Session-Override `high`), `ModelRouteService.resolve_role(primary)` → `router.for_turn(...)` baut den `BoundRouterAdapter` als einziges `model` → `run_turn`: `BoundRouterAdapter.complete` delegiert an `execute_with_attribution`, dessen Aggregation `stream_with_attribution` aufruft (je Versuch `check_route` → `check_and_reserve(max_cost_usd, *, role, provider, model, max_tokens=None, reference=None)` → ProviderAdapter-Stream → `provider_attempts`) → `ContextBuilder` speist die Nachrichten → ggf. Tool-Call über `ToolDispatcher` mit Phase-3-Signatur `ToolHandler.call(arguments, *, call_id, model_output_context)` (Policy → Approval über `ApprovalCard` → Sandbox) → `TurnResult.session_id` attribuiert → Attribution über `BoundRouterAdapter.result()` in Ledger und `StatusBar` (serving vs. requested). Kein äußerer `execute_with_attribution` um `run_turn`.
6. Die Antwort streamt in `ChatView`; der Leak-Detector (Phase 3) prüft ausgehende Texte vor der Anzeige.

### 9.2 Fehlerpfad: Provider fällt aus, Fallback und Attribution

1. Turn läuft wie 9.1; der Provider antwortet 429 (rate_limit).
2. `Router.stream_with_attribution` (aufgerufen vom `BoundRouterAdapter` im Turn) klassifiziert den Fehler je Versuch; vor der ersten sichtbaren Ausgabe ist genau ein Wechsel auf den nächsten erlaubten Fallback-Kandidaten zulässig; jeder Kandidat höchstens einmal; Cooldown/Retry-After werden beachtet; nach erstem Token/Tool-Call/Abbruch gilt die Replay-Sperre (kein erneuter Request).
3. Der Fallback bedient; `ModelCallResult` trägt `requested_provider/model` und `serving_provider/model` getrennt; die `StatusBar` zeigt den Wechsel transparent; das Ledger bucht beide Versuche getrennt.
4. Bei 401/403: Die Bindung wird gesperrt und gemeldet; kein weiterer Versuch. Bei `local_only`: kein externer Fallback (`DENY_LOCAL_ONLY`), sichtbare Fehlermeldung, Texteingabe bleibt möglich.

### 9.3 Abbruch: `/stop` während des Laufs

1. Betreiber tippt `/stop` während der Streaming-Antwort.
2. Parser → `LiveControlHandler` → `GatewayServer.turn.cancel` setzt das Cancel-Event des laufenden Turns.
3. `run_turn` stoppt an der nächsten Prüfstelle; der Provider-Adapter bricht den Stream ab; **kein Replay**; `BudgetEnforcer.reconcile_failed` bucht konservativ.
4. Die TUI entfernt die Stop-Schaltfläche und zeigt die lokalisierte Abbruchbestätigung; unfertige Tool-Aufrufe erhalten ein Abbruchergebnis; bereits ausgeführte Nebenwirkungen werden nicht wiederholt; eine nicht mögliche Rücknahme wird als ungeklärt ausgewiesen.

### 9.4 Neustart: Session fortsetzen

1. Das Gateway wird kontrolliert gestoppt (`stop()` schließt Storage, gibt das Lock frei) und neu gestartet; Migration 8 ist angewendet, `session_overrides` ist persistent.
2. Betreiber startet `bloodclaw chat` erneut und tippt `/resume` → `SessionLifecycleHandler` listet Sessions über `session.list`; die Auswahl setzt die Session-Bindung.
3. Overrides (Modell, Thinking, Uncensored) werden aus `session_overrides` geladen und in der `StatusBar` angezeigt; neue Sessions starten mit Defaults (Uncensored aus).
4. Eine gesetzte Pause überlebt den Neustart (`Storage.is_paused`); `/pause off` hebt sie nur mit ADMIN-Recht über `LiveControlHandler` auf. `/resume` bleibt ausschließlich der Session-Fortsetzung in `SessionLifecycleHandler` vorbehalten.

## 10. High-Throughput-Teststrategie

- **Gebündelte Änderungen:** Jedes AP ändert seine Dateien in einem Durchgang; mechanische Änderungen an mehr als fünf Dateien (z. B. die Registry-Migration `abort`→`stop` in AP-5.4) in einem reproduzierbaren Durchgang mit Diff-Kontrolle. Keine Builds oder Testläufe zwischen Einzeldatei-Änderungen.
- **Während der Umsetzung:** Nur betroffene Pfade mit Ruff oder dem Typprüfer prüfen, z. B. `uv run --locked ruff check src/bloodclaw/commands/parser.py`. Keine projektweiten Scans zwischen Paketen.
- **Paketende:** Einmal die kleinste aussagekräftige Auswahl je AP (steht in jeder Checkliste). Negativtests und User-Boundary-Nachweis bleiben Pflicht und werden nicht übersprungen.
- **Abschlusslauf pro PR:** Ein PR enthält genau einen zusammenhängenden Ablauf samt Fehlerpfad; vor dem PR einmal: `uv sync --locked && uv run --locked ruff check . && .venv/bin/pyright && .venv/bin/pytest -m "not live" --ignore=tests/live && .venv/bin/bloodclaw eval run` (lokaler Ersatz nur, wenn CI die Prüfung nicht ausführt; CI-Ergebnisse nicht duplizieren).
- **Echte SQLite-Nutzung:** Alle Migrations-, Override-, CAS- und FTS-Tests laufen gegen echte SQLite-Dateien in `tempfile.TemporaryDirectory` (Bestandsmuster aus `test_storage.py`), niemals gegen Mocks.
- **Injizierte Zeit/Zufall/Provider:** `Clock`-Protokoll (Bestand) für Zeit; die `BudgetEnforcer`-Clock ist injizierbar (Bestand); Provider über `MockTransport`/`MockProviderAdapter` in `tests/support/`; Zufall (Reservations-IDs) über injizierbaren Generator in Tests.
- **Async-Fälle:** Cancel, Timeout und verspätete Antworten werden in `test_agent_core.py` und `test_gateway_server.py` mit `asyncio.Event` und kontrollierter Uhr getestet.
- **Fixtures:** Neue Trace-Fixtures validieren fail closed; jede Pflichtfixture muss an einem leeren Lauf scheitern (Nachweis im PR).

## 11. User-Boundary-Matrix

| Nutzeraktion | Äußerste Grenze | Umgebung/Viewport | Erwartung | Erforderlicher Beweis |
|---|---|---|---|---|
| `bloodclaw chat` starten | CLI-Prozess + Unix-Socket | Lokales Terminal, 80×24 | TUI erscheint, StatusBar sichtbar, Gateway bereit | Pilot-Test `test_tui_80x24_status_bar_visible` + manuelles Protokoll `tests/manual/tui-80x24.md` |
| Freitext senden, Antwort streamen | TUI-Renderer ↔ Gateway-Socket ↔ Mock-Provider | 80×24 und 120×40 | Streaming sichtbar, Attribution in der StatusBar | Pilot `test_tui_120x40_chat_and_completion` + Systemtest mit aufzeichnendem Provider |
| `/model profil/modell` setzen | Parser→Dispatcher→Storage (echte SQLite) | 80×24 | Override gespeichert, nächster Turn nutzt das neue Modell | `test_model_global_requires_admin` plus Modellauswahl-Fall in `test_command_dispatcher.py` + TUI-Protokoll |
| `/think high`, dann Turn | Storage + `ThinkingController` | 80×24 | Effektiv `high` im Provider-Request nachweisbar | `test_think_sets_override_and_applies_next_turn` + Provider-Aufzeichnung |
| `/uc` umschalten | Handler→Storage→StatusBar | 80×24 und 120×40 | Sichtbarer Statuswechsel, Ereignis im JSONL | Pilot `test_tui_uc_toggles_status_visible` + Log-Nachweis |
| `/stop` während Streaming | TUI→Gateway-Cancel→Provider-Abbruch | 80×24 | Lauf bricht sichtbar ab, kein Replay | Pilot `test_tui_stop_aborts_visible_run` + Provider-Zähler |
| `/btw <Frage>` | SideQuestionHandler→AgentCore (isoliert) | 120×40 | Hauptsession-History unverändert, Kosten gebucht | `test_btw_does_not_mutate_history` |
| `/approve <id> once` auf ApprovalCard | ApprovalCard→RPC→Approval-Store | 80×24 | Genau eine Ausführung nach Entscheidung; Timeout = Ablehnung | `test_tui_80x24_approval_card_fits` + `test_approve_revision_conflict` |
| Unbekannter Befehl `/foo` | Parser (lokal) | 80×24 | Lokalisierter Hinweis, kein Modellaufruf | Pilot `test_tui_command_unknown_shows_i18n_hint` + Provider-Zähler 0 |
| `/resume` nach Neustart | CLI-Prozessneustart + Storage | 120×40 | Session und Overrides wieder vorhanden | E2E-Ablauf 9.4 als manuelles Protokoll mit Revision |
| `bloodclaw models list/status/test` | CLI-Prozess | Beliebiges Terminal | Liste/Status mit Attribution; `test` nur mit Bestätigung | `test_cli_models_list`, `test_cli_models_test_requires_confirmation` am Subprozess |
| Gateway-Neustart mit Pause | `GatewayBootstrap` + Storage | CLI | Pause bleibt aktiv | `test_restart_persistence` + manuelles Protokoll |

## 12. Definition of Done und sitzungsübergreifende Checkliste

**Pakete:**
- [ ] AP-5.1 Migration 8 + Storage (inkl. Doku-Abgleich PE-5-1..P5-6)
- [ ] AP-5.2 i18n-Kataloge vollständig
- [ ] AP-5.3 Command-Parser mit Negativtests
- [ ] AP-5.4 Registry == Ownership-Matrix Phase 5, keine Phase-6+-Befehle
- [ ] AP-5.5 Handler-Paket A produktiv verdrahtet
- [ ] AP-5.6 Handler-Paket B (Modell/Thinking/Uncensored/Voice) produktiv verdrahtet
- [ ] AP-5.7 Provider-Integration (5 Familien + lokal + 4 Spezialrollen) und Agent-Core
- [ ] AP-5.8 Gateway-Dienst mit Startup-Gate
- [ ] AP-5.9 Textual-TUI mit Nachweisen bei 80×24 und 120×40
- [ ] AP-5.10 CLI, Fixtures, Doku-Abgleich

**Migrationen:**
- [ ] Version 8 an einer echten SQLite-Kopie von v7 geprobt (Upgrade, Interrupt, Neustart)
- [ ] `SCHEMA_VERSION = 8`, `stats()` bestätigt
- [ ] Rollback-Pfad dokumentiert und an einer Sicherungskopie geübt

**Fixtures/Tests:**
- [ ] `tests/fixtures/traces/04_session_overrides.json` grün und an einem leeren Lauf scheiternd nachgewiesen
- [ ] Alle in Abschnitt 8 genannten Testdateien existieren und sind grün
- [ ] Negativtests je Paket vorhanden (Rechte, Revision, Fläche, local_only, Replay, Eskalation)
- [ ] Pilot-Nachweise 80×24 und 120×40 sowie manuelle Protokolle ausgefüllt

**Doku:**
- [ ] Planungsentscheidungen PE-5-1..P5-6 in `ARCHITECTURE.md`/`DESIGN.md`/`COMMANDS.md` synchronisiert (AP-5.1)
- [ ] Alle Nutzertexte über i18n-Keys (Grep-Nachweis im PR)
- [ ] Abschlussbericht nach AGENTS.md Regel 20 (geänderte Dateien, tatsächlich ausgeführte Befehle und Ergebnisse, Verhalten, Risiken, Nebenwirkungen, Rollback-Pfad, offene Punkte)

**Offene Fremdnachweise (blockieren die Abnahme, wenn nicht geliefert):**
- [ ] Phase-2-Nachweis: `gateway/queue.py` mit `SessionScheduler` (kanonische Schnittstelle `submit`/`next_action`/`complete`) produktiv (Voraussetzung für `LiveControlHandler`)
- [ ] Phase-3-Nachweis: Approval-Store-Abfrage `Storage.list_pending_approvals()`, Shell-Tool-Registrierung und `policy/leaks.py::LeakDetector` mit `scan()`/`redact()` produktiv
- [ ] Phase-4-Nachweis: `GatewayBootstrap.secret_manager()` löst `SecretRef` für Provider-Profile auf, `SecretBindingService.set_state` ist der einzige Mutationspfad, `Router.for_turn`/`BoundRouterAdapter` produktiv; Migrationen 5–7 angewendet

## 13. Rollback, Dokumentationsabgleich und Handoff

**Rollback (konkret):**
1. Ohne Schemaänderung (Pakete 5.2–5.10 außer 5.1): den betroffenen PR per Revert zurücknehmen; keine Datenmigration nötig.
2. Mit Migration 8 (AP-5.1): Schreibzugriffe stoppen, Gateway kontrolliert stoppen, Bestand samt WAL sichern (Dateikopie bei gestopptem Gateway oder SQLite-Backup-API), die letzte kompatible Version (Schema 7) mit verifizierter Sicherung in isolierter Datenwurzel starten. `session_overrides` bleibt in der gesicherten Datei erhalten; ein altes Binary ignoriert die Tabelle. Keine automatische Rückmigration, keine erneute Ausführung unklarer Aufträge. Vor dem Umschalten Zeilenzahlen (`sessions`, `messages`, `session_overrides`) und Stichproben vergleichen.
3. TUI/Provider-Pakete: Die Deinstallation betrifft nur Code; die `textual`-Dependence bleibt in `pyproject.toml`/`uv.lock` konsistent (ein Revert ändert beide gemeinsam).

**Dokumentationsabgleich (verpflichtend, erstes Paket AP-5.1):** Folgende Planungsentscheidungen ändern oder präzisieren Spezifikationstext und müssen in `ARCHITECTURE.md`, `DESIGN.md`, `COMMANDS.md` sowie ggf. `first_build/README.md` synchronisiert werden (keine Sicherheitsabschwächung):

- **PE-5-1 `/fast` auf benannte Route:** `/fast on/off/default` wird als Session-Override `model_route` in Migration 8 gespeichert und wählt eine im Provider-Profil deklarierte benannte Route (Namen `fast` oder `light`, eindeutige Auflösung). Ohne deklarierte Route wird abgelehnt. Betrifft: `ARCHITECTURE.md` §5.1 (benannte Routen) um den Session-Override ergänzen; `DESIGN.md` §13 (`models.model_routes`); `COMMANDS.md` Denkaufwand-Tabelle; `first_build/README.md` §6 Migrationsregister Zeile 8 (Umfang „Modell“ präzisieren: inkl. benannter Route). Sicherheitsrelevanz: keine (eine Route ändert keine Rechte; `always_ask` und Datenfreigaben gelten weiter).
- **PE-5-2 `/gateway`-Namenskollision:** Der bestehende Registry-Befehl `gateway` (Gateway-Verwaltung, ADMIN) behält den kanonischen Namen; der COMMANDS.md-Alias `/gateway` für den Kanalstatus wird nicht registriert — Kanalstatus läuft ab Phase 6 über `/channels` mit den Aliasen `/platforms`, `/platform`. Betrifft: `COMMANDS.md` Kanäle-Tabelle (Alias streichen oder auf `/channels` verweisen), `ARCHITECTURE.md` §4 Befehlsverarbeitung (Namensreservierung präzisieren).
- **PE-5-3 `/wake` reserviert:** `/wake` wird in Phase 5 registriert, aber als `reserved` markiert (Config-Feld ohne Laufzeitwirkung bis Phase 16); die Nutzung antwortet mit dem i18n-Hinweis `option_reserved` (first_build/README.md §9 „Keine Scheinfunktionalität“). Betrifft: `COMMANDS.md` Betrieb-Tabelle, `DESIGN.md` §13 (`ui`).
- **PE-5-4 Eigenes minimales Katalogformat statt Fluent-Bibliothek:** `i18n/catalog.py` implementiert ein deterministisches Key=Text-Format mit `{param}`-Platzhaltern statt einer externen Fluent-Abhängigkeit (AGENTS.md Regel 18 nennt Fluent nur als Beispiel „z. B.“). Betrifft: `AGENTS.md` Regel 18 (Präzisierung), `DESIGN.md` §13 (`ui.i18n`).
- **PE-5-5 `stop` kanonisch, `abort` Alias:** COMMANDS.md führt `/stop`; der Bestandsname `abort` wird zum Alias, alle Aufrufstellen werden gemeinsam migriert (first_build/README.md §7 „Bestehender Code“). Betrifft: interne Registry-Doku und Bestands-Tests.
- **PE-5-6 Voice-Schalter flüchtig in Phase 5:** `/voice on/off` und die `/tts`-Schalter sind TUI-lokale, nicht persistierte Einstellungen in Phase 5; persistierte Kanal-Audio-Einstellungen folgen in Phase 6. `/voice status` zeigt effektiv „aus“ mit Grund (keine Scheinfunktionalität). Betrifft: `DESIGN.md` §4/§13 (`voice`), `COMMANDS.md` Denkaufwand-Tabelle.
- **Übergabepunkt an Phase 3 (kein eigener Beschluss):** Falls `policy/leaks.py::LeakDetector` mit `scan()`/`redact()` und `Storage.list_pending_approvals()` im Phase-3-Restumfang nicht geliefert werden, holt AP-5.5 bzw. AP-5.8 sie nach; der Phase-3-Plan ist entsprechend zu synchronisieren.

**Handoff (verpflichtender Abschlussbericht gemäß AGENTS.md Regel 20):** Geänderte Dateien (aus Abschnitt 5), tatsächlich ausgeführte Validierungen mit Befehlen und Ergebnissen (aus den Checklisten), Verhalten (E2E-Abläufe 9.1–9.4 mit beobachtetem Ergebnis), Risiken (Provider-Adapter gegen Mock-Transport, nicht gegen Live-APIs; lokale ONNX-Pfade nur mit Mock-Runtime nachgewiesen — Live-Nachweise bleiben der Phase-16-Abnahme vorbehalten), Nebenwirkungen (neue Pflichtdependence `textual`, optionale Gruppen `onnx`/`stt`/`tts`, `uv.lock` geändert), Rollback-Pfad (oben), offene Punkte und Blocker (Fremdnachweise aus Abschnitt 12). Keine Behauptung „fertig“ oder „getestet“ ohne Evidenz.
