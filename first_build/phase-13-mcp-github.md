# Phase 13 — MCP und GitHub

## 1. Metadaten

| Feld | Wert |
|---|---|
| Phase | 13 — MCP und GitHub |
| Ist-Status | Roadmap offen ([BUILD_PLAN.md](../BUILD_PLAN.md) Umsetzungsstand, Zeile „13 · MCP und GitHub“). Kein versionierter MCP-/GitHub-Code vorhanden. `src/bloodclaw/extensions/` existiert unversioniert und enthält ausschließlich `__init__.py`; gemäß [README §1](README.md) ist das keine verbindliche Baseline. |
| Voraussetzungen (erwartete Nachweise) | Phasen 1→12 in der Reihenfolge aus [README §3](README.md). Verbindlich insbesondere: Phase 3 (Policy Engine, Dispatcher, Approval Manager, Migration 6; finalisierte Einstiegssignatur `ToolHandler.call(arguments, *, call_id, model_output_context)`), Phase 4 (Secret-Mutation ausschließlich über `SecretBindingService.set_state`; Modelläufe ausschließlich über `run_turn` mit `model=router.for_turn(...)` als `BoundRouterAdapter` — `stream` delegiert an `stream_with_attribution`, `complete` an die aggregierende `execute_with_attribution`; ein äußerer `execute_with_attribution`-Aufruf um `run_turn` ist verboten und durch `test_no_duplicate_model_call_around_turn` abzusichern; Budget je Versuch intern über `BudgetEnforcer.check_and_reserve(max_cost_usd, *, role, provider, model, max_tokens=None, reference=None, agent_alias=None, task_id=None, goal_id=None)` mit nicht eindeutigem `reference`, Migration 7), Phase 5 (Textual-TUI, Command-Registry, Migration 8), Phase 6 (optionale Web-UI als Gateway-Client, Migration 9), Phase 9 (Subagenten/Delegation mit Tiefenlimit 1 und Vererbungsregeln, Migration 12 — gemäß [README §7](README.md) verbindliche Voraussetzung dieser Phase), Phase 12 (Netzwerk-Allowlists, Pfadregeln, Migration 15). Nachweis je Vorgänger: erfüllte Definition of Done der jeweiligen Phasendatei. |
| Reservierte Migration | **16** in `gateway.sqlite`: „Geprüfte MCP-Toolverträge/Hostzustand und GitHub-Aktionsbindungen“ ([README §6](README.md)). Keine zweite Datenbank, keine Umnummerierung. |
| Äußerste Produktionsgrenze | (a) MCP-Host-Kindprozesse (stdio) über den generischen persistenten Worker-Kanal aus `worker/protocol.py`/`worker/isolation.py` und ausgehende HTTPS-Verbindungen (Streamable HTTP) inklusive aller Tool-Dispatches `<server>__<tool>`; (b) GitHub-REST-Endpunkte und optionaler GitHub-MCP-Weg; (c) Bediengrenzen Textual-TUI bei 80×24 und 120×40 sowie aktivierte Web-UI bei 390 und 1280 Pixeln Breite. |

## 2. Ziel und Nicht-Ziele

**Messbarer Endzustand.**

1. `mcp.servers`, `mcp.mcp_bundles` und `github.connections` sind typisierte, validierte Config-Sektionen; sie sind die einzige Quelle für Profile, Bundles, Zuweisungen und Verbindungsdefinitionen. TUI und aktivierte Web-UI schreiben ausschließlich über dieselben Gateway-Operationen des `McpManager` bzw. `GitHubManager`.
2. Migration 16 ist integriert und auf einer Kopie mit Neustart geprobt; `mcp_tool_contracts`, `mcp_host_state`, `github_action_bindings`, `github_connection_state` existieren mit den in Abschnitt 7 festgelegten Constraints.
3. Ein MCP-Server wird ausschließlich über explizite Bundle-Zuweisung genutzt; effektive Tools sind die Schnittmenge aus aktiven Profilen, Bundle-Zuweisung, geprüften Tool-Verträgen (Schema-Hash-Revision) und aktueller Policy. Unbekannte Namen und Deny verengen; alles Unklare lehnt vor der Nebenwirkung ab (fail closed).
4. Ausschließlich MCP-Protokollversion `2026-07-28` wird akzeptiert; andere Versionen werden vor Capability-Nutzung abgelehnt (`mcp_version_unsupported`).
5. stdio-Server laufen als isolierte Kindprozesse über genau einen generischen persistenten Worker-Kanal (`worker/protocol.py` und `worker/isolation.py`, beide MODIFY in dieser Phase, Vertrag in Abschnitt 6.7) mit `start`/`write`/`read`/`close`, Ready-Signal, Timeout/Cancel und Memory-Limit; absolut geprüfter Programmpfad, ohne Shell-String, ohne Secret-Umgebungsvariablen. Streamable-HTTP-Server laufen gegen feste HTTPS-Endpunkte, deren Zielprüfung ausschließlich über `TargetChecker.check_url` aus `policy/network.py` erfolgt (vor jeder Verbindung, geprüfte Adresse beim Connect gebunden, TLS-Hostname validiert), ohne automatische Weiterleitungen.
6. Autoritätsnahe Server (`authority_sensitive = true`, Default) werden an Subagenten-/Delegationsgrenzen nicht vererbt; der Subagent erhält eine nachweislich verengte Tool-Liste.
7. Native GitHub-REST und der optionale GitHub-MCP-Weg mappen auf denselben typisierten Aktionsvertrag (`extensions/github/contract.py`). Schreibaktionen sind je Aktion einzeln deaktiviert und freigabepflichtig. Direktes Pushen auf den Default-Branch, Force-Push, Schutzregel-Änderungen, Workflow-/Secret-Schreibzugriffe und automatisches Mergen sind strukturell verboten. Bei unklarem Schreibresultat erfolgt nur ein Statusabgleich über die ursprüngliche Auftragskennung, niemals ein Retry.
8. Viewport-Nachweise liegen vor: Textual-Manager bei 80×24 und 120×40 automatisiert, Web-UI bei 390 und 1280 Pixeln als manuelles Protokoll; CSRF- und Origin-Prüfungen der Web-Schreibendpunkte sind automatisiert getestet.

**Ausdrücklich ausgeschlossen (Nicht-Ziele).**

- BloodClaw als MCP-Server (es ist ausschließlich Client).
- Andere MCP-Protokollversionen als `2026-07-28`, inklusive stiller Aushandlung auf ältere Versionen.
- Automatische Aktivierung, Installation oder Rechteausweitung von MCP-Servern oder GitHub-Aktionen durch Agenten, Skills oder Dreaming.
- Web-UI-Schreibendpunkte für Secrets, SSH-Geräte oder andere betreiberlokale Verwaltungen ([README §7](README.md): Mutationen ausschließlich lokale Betreiber-TUI).
- Ein zweiter Konfigurationspfad außerhalb der typisierten Config; Markdown- oder UI-seitige Schattenkopien von Profilen.
- Automatischer Merge von Pull Requests, auch bei grünen Checks; kein Bypass von Branch-Schutzregeln.
- Wiederholung unklarer Schreibnebenwirkungen (GitHub oder MCP) — nur Abgleich.

## 3. Verbindliche Quellen

| Quelle | Abschnitte |
|---|---|
| `AGENTS.md` | Muss-Anforderung „MCP-Manager und GitHub“; Muss-Anforderung „Erweiterbarkeit“ (Drittcode nie im Gateway, autoritätsnahe Server nicht an Delegationsgrenzen vererbt); Muss-Anforderung „Autonomie und Freigaben“; Arbeitsregeln 2, 3, 5, 9, 11, 12, 16, 18. |
| `ARCHITECTURE.md` | §3.5 (Pfad-, Shell-, Netzwerkregeln; MCP-Pfade gegen `working_dir`), §3.8 (Tool-Ausführungslebenszyklus), §4 Tabelle „MCP-/Plugin-Host“ und „Tool Dispatcher & Runtime“, §10.4 (Subagenten: „Autoritätsnahe MCP-Server werden an Delegationsgrenzen nicht vererbt“), §12.1 (MCP-Grundregeln, Namespaces, Bundles), §12.1.1 (MCP-Manager: Zuständigkeitstabelle, Profilschema, stdio/HTTP, Protokoll 2026-07-28, Administrationsablauf, Aktivierung und Widerruf), §12.1.2 (GitHub-Integration: Zugriff, gemeinsame Grenze, Aktionstabelle, Fehler und Daten), §13 „Tool-Aufruf (Detail)“. |
| `DESIGN.md` | §2 (Web-UI optional, Standard aus), §6.2 (Freigaben in der Bedienung), §10.5 (MCP/Plugins/Erweiterbarkeit), §10.5.1 (MCP-Manager in TUI und Web-UI, fünf Bedienschritte), §10.5.2 (GitHub), §13 (Config-Bereiche `mcp`, `github.connections`; Startwerte: MCP aus, keine Zuweisungen), §14 „MCP-Manager“, „GitHub“, „Vertrauensgrenze“, „Secrets“. |
| `COMMANDS.md` | Block „MCP · Server, Tools und Berechtigungen“ (`/mcp …` inklusive `/mcp reload [Server]`, `/reload mcp`, `/reload-mcp`), Block „GitHub · Repositories, Issues und Pull Requests“ (`/github …`), „Bedienregeln und Kanalgrenzen“. |
| `BUILD_PLAN.md` | Etappe 13 „MCP und GitHub“ inkl. Abnahme; Abhängigkeitstabelle „Externe Werkzeuge: 12 und 13 nach 6“; „Prüfungen und Rückweg je PR“. Ausschließlich unveränderte Abnahmequelle: `BUILD_PLAN.md` bleibt in allen Implementierungs-PRs unverändert; Fortschritt wird nur in den first_build-Checklisten und PR-Nachweisen geführt. |
| `first_build/README.md` | §4 Zielstruktur (`extensions/mcp/{host,manager,protocol,stdio,http}.py`, `extensions/github/{adapter,contract,rest}.py`), §5 Datenbesitz, §6 Migrationsregister (Version 16), §7 Querschnittsentscheidungen (MCP-Version ausschließlich `2026-07-28`; Subagenten Phase 9 als Voraussetzung; Geräte/Secrets nur lokale TUI; Speicherfehler fail closed), §8 Template, §9 Verbotsregeln. |

## 4. Bestand und Lücken

Beleglage: vollständiges Lesen der versionierten Dateien bei Commit `bd8eaed`. Unversionierte Entwürfe zählen nicht als Baseline.

| Vorhandener Bestand (Beleg) | Zu schließende Lücke |
|---|---|
| `src/bloodclaw/storage/worker.py`: `Storage`, `SCHEMA_VERSION = 4`, inline Migrationsliste mit Versionen 1–4 (Ist-Stand `bd8eaed`), WAL-Modus. | Verbindlich ab Phase 2 liegen alle Migrationen ausschließlich in `MIGRATIONS: list[str]` in `src/bloodclaw/storage/migrations.py` (ADD-Owner Phase 2); `worker.py` importiert dieses Register und führt es über `apply_migrations` aus Phase 2 aus (`BEGIN IMMEDIATE`, DDL und `schema_version`-Update in einem `executescript`, `COMMIT`; bei Fehler `ROLLBACK`). Migrationen 5–15 stammen aus den Phasen 2–12. Migration 16 fehlt vollständig; kein MCP-/GitHub-Schema vorhanden. |
| `src/bloodclaw/config/loader.py`: `GatewayConfig`, `StorageConfig`, `load_config`, `save_config`, `_KNOWN_TOP_LEVEL = frozenset({"storage", "paused"})`. | Keine `mcp`- oder `github`-Sektionen; unbekannte Schlüssel würden heute abgelehnt. `config/schema.py` und `config/validation.py` aus der Zielstruktur sind noch nicht vorhanden (ADD-Owner Phase 5); Phase 13 erweitert beide als MODIFY. |
| `src/bloodclaw/commands/registry.py`: `Surface`, `CommandRight`, `CommandSpec`, `CommandRegistry.register/resolve/for_surface`, `default_registry()`. | `/mcp` und `/github` sind nicht registriert; keine Handler, keine Flächen-/Rechtezuordnung. |
| `src/bloodclaw/tools/dispatcher.py`: `ToolDispatcher` mit `visible_tools`, `update_profile`, `policy_revision`, `ApprovalManager`-Protocol, `DenyAllApprovals`, `DispatchRecord`. | Keine Assembly von MCP-Tools `<server>__<tool>`; kein Dispatch über MCP-Host; keine Revisionsprüfung vor Dispatch. |
| `src/bloodclaw/policy/engine.py`: `RiskProfile`, `ToolPolicy`, `Principal`, `PolicyContext`, `evaluate`, `check_tool_visibility`, `resolve_path`, `check_path`, `check_command`. | Keine MCP-spezifische Pfadauflösung relativer Argumente gegen `working_dir` (Erweiterung von `check_path` in AP-13.7). Die Netzwerkprüfung für Streamable-HTTP-Endpunkte gehört nicht in dieses Modul, sondern an `TargetChecker` in `policy/network.py` (nächste Zeile). |
| `src/bloodclaw/policy/network.py` (ADD-Owner Phase 3: `NetworkPolicy`; Phase 12 ergänzt `TargetChecker` um `check_url`). | Zielprüfung für Streamable-HTTP-Endpunkte über `TargetChecker.check_url` verdrahten (AP-13.5); keine zweite Netzwerkpolicy und keine Netzwerkprüfung in `policy/engine.py`. |
| `src/bloodclaw/worker/protocol.py` (ADD-Owner Phase 3: `WorkerRuntime`, `WorkerCommand`). | Genau ein generischer persistenter Worker-Kanal (`start`/`write`/`read`/`close`, Ready-Signal, Timeout/Cancel, Memory-Limit) fehlt; Phase 13 erweitert das Modul als MODIFY (AP-13.4, Vertrag in Abschnitt 6.7). |
| `src/bloodclaw/tools/registry.py` (ADD-Owner Phase 3: `ToolSchema`, `ToolArgumentSpec`, `ToolSchemaRegistry`). | Assembly qualifizierter MCP-Toolnamen für den Provider-Request fehlt; Phase 13 erweitert als MODIFY (AP-13.7). |
| `src/bloodclaw/storage/router.py` (ADD-Owner Phase 9). | `run_serial` delegiert an denselben `Storage`-Worker und denselben Thread wie Phase 2 (kein zweiter Writer-Thread); Phase 13 nutzt ihn nur über diesen Worker, keine Änderung an `router.py` in dieser Phase. |
| `src/bloodclaw/worker/isolation.py`: `IsolatedWorker`, `WorkerConfig`, `build_minimal_env`, `_SECRET_PATTERNS`, `WorkerResult`. | Basis für die Isolation vorhanden; der one-shot-`IsolatedWorker.execute` reicht für persistente stdio-Verbindungen nicht aus. Phase 13 erweitert das Modul als MODIFY um genau einen generischen persistenten Worker-Kanal (AP-13.4); ein one-shot-Aufruf darf nicht als stiller Ersatz für diesen Kanal dienen. |
| `src/bloodclaw/usage/budget.py`: `BudgetEnforcer` mit `check_and_reserve(max_cost_usd, *, role, provider, model, max_tokens=None, reference=None, agent_alias=None, task_id=None, goal_id=None)` (kanonische Signatur aus Phase 4/9; `reference` bleibt nicht eindeutig und ist keine Retry-Freigabe), `reconcile`, `reconcile_failed`. | Vorhanden; MCP-/GitHub-Aufrufe müssen darüber budgetiert werden (Verdrahtung fehlt). |
| `integrations/secret_manager.py`: `SecretManager`, Bitwarden-Leseweg (versioniert). | GitHub- und MCP-HTTP-Credentials existieren nur als Konzept; die Secret-Bindung aus Phase 4 ist Voraussetzung, noch nicht Ist: Lesung über `build_authorize_resolver(storage, owner_scope, revocations)`, jede Mutation ausschließlich über `SecretBindingService.set_state` (einziger Secret-Mutationspfad). |
| `src/bloodclaw/extensions/__init__.py` (unversioniert). | Keine Baseline. `extensions/mcp/` und `extensions/github/` existieren nicht; kompletter Neuaufbau nach Zielstruktur. |
| `tests/component/` (14 Dateien, u. a. `test_dispatcher.py`, `test_policy.py`, `test_worker.py`, `test_storage.py`). | Keine MCP-/GitHub-Tests, keine Viewport- oder CSRF-Tests. |
| `pyproject.toml`: `dependencies = []`, dev-group pytest/mypy/ruff. | Keine HTTP-Client-Abhängigkeit für Streamable HTTP (siehe Planungsentscheidung PE-13-2). |

## 5. Datei- und Änderungstabelle

| Pfad | Aktion | Verantwortung |
|---|---|---|
| `src/bloodclaw/extensions/mcp/__init__.py` | ADD | Paketmarker, Re-Export der öffentlichen Typen aus `protocol.py`. |
| `src/bloodclaw/extensions/mcp/protocol.py` | ADD | Protokollvertrag ausschließlich `2026-07-28`: Handshake, Capability-Prüfung, Tool-Deskriptoren, Schema-Hash, paginierte Kataloge, Fehlercodes. |
| `src/bloodclaw/extensions/mcp/stdio.py` | ADD | stdio-Transport als isolierter Kindprozess über den generischen persistenten Worker-Kanal aus `worker/protocol.py`/`worker/isolation.py` (AP-13.4); absoluter geprüfter Programmpfad, Argumentliste, `working_dir`, minimale Umgebung. |
| `src/bloodclaw/extensions/mcp/http.py` | ADD | Streamable-HTTP-Transport: fester HTTPS-Endpunkt, Zielprüfung ausschließlich über `TargetChecker.check_url` aus `policy/network.py` vor jeder Verbindung (geprüfte Adresse binden, TLS-Hostname validieren), keine Redirects, SSE-/Größenlimits, optionale zielgebundene Bearer-Referenz. |
| `src/bloodclaw/extensions/mcp/host.py` | ADD | `McpHost`: Lebenszyklus je Eigentümer und Profilrevision, Verbindungen, laufende Aufrufe, Reconnect mit begrenztem Backoff, Verwerfen später Antworten nach Widerruf. |
| `src/bloodclaw/extensions/mcp/manager.py` | ADD | `McpManager`: die einzigen Gateway-Operationen für beide Oberflächen (Liste, Detail, Validierung, Test, Diff, Speichern, Zuweisung, Status, Stoppen, Entfernen) und `effective_tools` als Schnittmenge. |
| `src/bloodclaw/extensions/github/__init__.py` | ADD | Paketmarker. |
| `src/bloodclaw/extensions/github/contract.py` | ADD | Typisierter Aktionsvertrag `GitHubAction`, `GitHubActionRequest`, `GitHubActionResult`, Schreib-/Verbotsmengen, Mapping-Protocol für native REST und MCP. |
| `src/bloodclaw/extensions/github/rest.py` | ADD | Nativer GitHub-REST-Adapter: nur allowlistete Pfade, Pagination, Rate-Limits, Secret-Auflösung ausschließlich hier, Abgleich statt Retry bei unklarem Resultat. |
| `src/bloodclaw/extensions/github/adapter.py` | ADD | `GitHubManager`: Verbindungen, Repository-Allowlist, Aktionsbindungen, Einzelfreigaben, Wegwahl (nativ vs. MCP) pro Aktion eindeutig. |
| `src/bloodclaw/config/schema.py` | MODIFY | Neue typisierte Modelle `McpConfig`, `McpServerConfig`, `McpBundleConfig`, `GithubConfig`, `GithubConnectionConfig` (Zielvertrag in Abschnitt 6); ADD-Owner ist Phase 5, Phase 13 erweitert als MODIFY. |
| `src/bloodclaw/config/loader.py` | MODIFY | `_KNOWN_TOP_LEVEL` um `mcp`, `github` erweitern; Parsing an `schema.py` delegieren. |
| `src/bloodclaw/config/validation.py` | MODIFY | Validierungsregeln: eindeutige Server-IDs ohne `__`, genau eine Transportvariante, HTTPS-Pflicht, SecretRef-Auflösung, Bundle-Referenzen existieren. ADD-Owner ist Phase 5, Phase 13 erweitert als MODIFY. |
| `src/bloodclaw/storage/migrations.py` | MODIFY | Migration 16 als sechzehnten Eintrag in `MIGRATIONS: list[str]` anhängen; ADD-Owner ist Phase 2, `storage/worker.py` importiert ausschließlich dieses Register und führt es über `apply_migrations` aus Phase 2 aus (PE-13-1, siehe Abschnitt 7). Keine alternative DDL-Ablage in `worker.py`. |
| `src/bloodclaw/worker/protocol.py` | MODIFY | ADD-Owner Phase 3 (`WorkerRuntime`, `WorkerCommand`); Phase 13 erweitert um genau einen generischen persistenten Worker-Kanal: `start`/`write`/`read`/`close`, Ready-Signal, Timeout/Cancel, Memory-Limit (Vertrag in Abschnitt 6.7, Phase-13-Ownership des Kanals). MCP stdio nutzt diesen Kanal; Phase 14 (Plugin-Host) verwendet denselben Kanal unverändert. |
| `src/bloodclaw/worker/isolation.py` | MODIFY | ADD-Owner Phase 3; Phase 13 implementiert den persistenten Kanal auf den vorhandenen Primitiven (`build_minimal_env`, `_SECRET_PATTERNS`, Prozessbaum-Abbruch) und ergänzt das Memory-Limit am Kindprozess. Der one-shot-`IsolatedWorker.execute` bleibt für kurzlebige Phase-3-Aufrufe bestehen, ersetzt den Kanal aber nicht. |
| `src/bloodclaw/commands/registry.py` | MODIFY | `/mcp` und `/github` als reservierte Kernbefehle mit Aliasen, Flächen, Rechten und i18n-Keys gemäß `COMMANDS.md` registrieren; zusätzlich `/reload` um den Unterbefehl `mcp` und den Alias `/reload-mcp` erweitern (Bestand `/reload skills` bleibt unverändert). |
| `src/bloodclaw/commands/dispatcher.py` | MODIFY | Handler-Verdrahtung der `/mcp`-/`/github`-Unterbefehle auf `McpManager`/`GitHubManager` (aus Phase 5) sowie von `/mcp reload [Server]`, `/reload mcp` und `/reload-mcp` auf `McpManager.reload_catalog` (AP-13.6). |
| `src/bloodclaw/tools/registry.py` | MODIFY | Assembly qualifizierter MCP-Toolnamen aus `McpManager.effective_tools` für den Provider-Request. ADD-Owner ist Phase 3 (`ToolSchemaRegistry`), Phase 13 erweitert als MODIFY. |
| `src/bloodclaw/tools/dispatcher.py` | MODIFY | Dispatch qualifizierter MCP-Aufrufe über `McpHost` mit Revisionsprüfung vor Dispatch und bei Ergebnisannahme; GitHub-Aktionen über `GitHubManager`. |
| `src/bloodclaw/policy/engine.py` | MODIFY | Nur MCP-Pfadprüfung relativer Argumente gegen `working_dir` (Erweiterung von `check_path`, AP-13.7). Die Netzwerkprüfung für HTTP-Endpunkte erfolgt ausschließlich über `TargetChecker` in `policy/network.py` (nächste Zeile), nicht in `engine.py`. |
| `src/bloodclaw/policy/network.py` | MODIFY | ADD-Owner Phase 3 (`NetworkPolicy`), Phase 12 ergänzte `TargetChecker`; Phase 13 verdrahtet die Streamable-HTTP-Zielprüfung über `TargetChecker.check_url` (AP-13.5). Keine zweite Netzwerkpolicy. |
| `src/bloodclaw/tui/settings.py` | MODIFY | MCP-Manager-Screen und GitHub-Screen gemäß `DESIGN.md` §10.5.1/§10.5.2 (fünf Bedienschritte). |
| `src/bloodclaw/tui/app.py` | MODIFY | Navigation zu den Manager-Screens; `/mcp` öffnet den Manager. |
| `src/bloodclaw/web/server.py` | MODIFY | Manager-Endpunkte (lesen getrennt vom Verwalten) mit CSRF-Token und Origin-Prüfung; ohne Aktivierung kein Listener. |
| `src/bloodclaw/web/auth.py` | MODIFY | Rollenprüfung für Manager-Schreibzugriffe (Operator-Rolle); Standard keine Rechte für normale Principals. |
| `src/bloodclaw/i18n/locales/de.ftl` | MODIFY | Katalogschlüssel für alle neuen Nutzertexte; Logs/Fehlercodes bleiben Englisch. |
| `src/bloodclaw/i18n/catalog.py` | MODIFY | Registrierung der neuen Schlüssel. |
| `pyproject.toml`, `uv.lock` | MODIFY | Optionale Abhängigkeitgruppe `mcp` mit `httpx` (PE-13-2); Lockfile im selben Paket aktualisieren. |
| `tests/component/test_mcp_protocol.py` | ADD | Protokollversion, Capability-Prüfung, Schema-Hash, Paginierung. |
| `tests/component/test_mcp_stdio.py` | ADD | stdio-Isolation, Pfadprüfung, Umgebungsminimierung. |
| `tests/component/test_mcp_http.py` | ADD | Endpunktprüfung, Redirect-Ablehnung, SSE-Limits, Bearer-Bindung. |
| `tests/component/test_mcp_manager.py` | ADD | Gateway-Operationen, Revisionskonflikte, Schnittmengenbildung. |
| `tests/component/test_mcp_migration16.py` | ADD | Migration 16 gegen echte SQLite-Datenbank. |
| `tests/component/test_github_contract.py` | ADD | Aktionsvertrag, Schreib-/Verbotsmengen, Mapping-Vollständigkeit. |
| `tests/component/test_github_rest.py` | ADD | REST-Adapter gegen simulierte API, Abgleich statt Retry. |
| `tests/component/test_github_migration16.py` | ADD | GitHub-Tabellen der Migration 16 gegen echte SQLite. |
| `tests/integration/test_mcp_dispatch.py` | ADD | Ende-zu-Ende-Dispatch `<server>__<tool>` über Dispatcher und Host mit Mock-Server. |
| `tests/integration/test_mcp_subagent_inheritance.py` | ADD | Vererbungsverengung an der Subagentengrenze (Phase 9). |
| `tests/integration/test_github_action_paths.py` | ADD | Gleiche Aktion über nativen und MCP-Weg mit identischer Policy; nativer Weg bei `mcp.enabled=false` bleibt nachweislich nutzbar (`DESIGN.md` §14 GitHub). |
| `tests/system/test_mcp_manager_tui.py` | ADD | Textual-Manager bei 80×24 und 120×40 (Viewport-Nachweis). |
| `tests/system/test_mcp_manager_web.py` | ADD | CSRF, Origin, Rollen, deaktivierte Web-UI, Konkurrenzkonflikt. |
| `tests/manual/mcp_manager_viewport_protokoll.md` | ADD | Manuelles Protokoll Browser 390/1280 px mit semantischer Renderer-Evidenz. |
| `tests/live/test_mcp_live.py` | ADD | Opt-in-Live-Test gegen echten MCP-Server (nie Standard, nie CI). |
| `tests/live/test_github_live.py` | ADD | Opt-in-Live-Test gegen dediziertes Test-Repository (nie Standard, nie CI). |

Keine DELETE-Aktionen in dieser Phase.

## 6. Datenmodelle und Schnittstellen

Alle Signaturen sind Zielverträge gemäß [README §8](README.md); sie berechtigen nicht zu Stubs. Fehlercodes sind stabile englische Strings.

### 6.1 Config-Modelle (`config/schema.py`, MODIFY auf ADD-Owner Phase 5)

```python
class McpTransport(StrEnum):
    STDIO = "stdio"
    HTTP = "http"

@dataclass(frozen=True)
class McpLimits:
    start_timeout_secs: float = 15.0
    call_timeout_secs: float = 60.0
    max_response_bytes: int = 1_048_576
    max_parallel_calls: int = 4
    max_catalog_pages: int = 20

@dataclass(frozen=True)
class McpStdioConfig:
    program: str                    # absoluter Pfad, vor Start gegen Allowlist geprüft
    args: tuple[str, ...] = ()
    working_dir: str = ""           # absolut; Basis für relative MCP-Pfadargumente
    env_passthrough: tuple[str, ...] = ()   # nie Secret-Muster (_SECRET_PATTERNS)
    worker_profile: str = "mcp-stdio"

@dataclass(frozen=True)
class McpHttpConfig:
    endpoint: str                   # festes https://-Ziel, keine Redirects
    bearer_secret_ref: str | None = None    # nur Handle, zielgebunden
    oauth_client_id_ref: str | None = None  # optional, PKCE, Aussteller/Ressource/Zielgruppe geprüft

@dataclass(frozen=True)
class McpServerConfig:
    server_id: str                  # Regex [a-z][a-z0-9-]{0,62}, "__" verboten
    display_name: str
    enabled: bool = False           # Neu angelegte Profile sind deaktiviert
    transport: McpTransport
    stdio: McpStdioConfig | None = None     # genau eine Variante nicht None
    http: McpHttpConfig | None = None
    limits: McpLimits = McpLimits()
    policy_ref: str = "default"
    authority_sensitive: bool = True        # PE-13-3: Default fail closed

@dataclass(frozen=True)
class McpBundleConfig:
    name: str                       # Regex [a-z][a-z0-9-]{0,62}
    servers: tuple[str, ...]        # Referenzen auf server_id
    denied_tools: tuple[str, ...] = ()      # qualifizierte Namen "<server>__<tool>"

@dataclass(frozen=True)
class McpConfig:
    enabled: bool = False           # Startwert aus (DESIGN.md §13)
    servers: tuple[McpServerConfig, ...] = ()
    bundles: tuple[McpBundleConfig, ...] = ()
    # Agentenzuweisung: agents.<alias>.mcp_bundles: tuple[str, ...] (Phase 2/5)

@dataclass(frozen=True)
class GithubConnectionConfig:
    connection_id: str              # Regex [a-z][a-z0-9-]{0,62}
    auth_kind: str                  # "github_app" | "fine_grained_pat"
    secret_ref: str                 # ausschließlich Handle
    repos: tuple[str, ...] = ()     # "owner/name"-Allowlist mit Anzeigenamen
    agents: tuple[str, ...] = ()    # Agentenzuweisung
    enabled: bool = False

@dataclass(frozen=True)
class GithubConfig:
    connections: tuple[GithubConnectionConfig, ...] = ()   # Startwert leer
```

Validierungsregeln (`config/validation.py`): doppelte `server_id`/`connection_id` ablehnen; Kennungen mit `__` ablehnen; genau eine Transportvariante; `http.endpoint` nur `https`, ohne Userinfo; `stdio.program` absolut und existent; `env_passthrough` ohne Secret-Muster; Bundle-Referenzen müssen auf existierende Server zeigen; unbekannte Schlüssel blockieren den Start.

### 6.2 Protokoll (`extensions/mcp/protocol.py`)

```python
MCP_PROTOCOL_VERSION = "2026-07-28"   # einzig akzeptierte Version

class McpError(RuntimeError):
    """Trägt einen stabilen Fehlercode als alleiniges Argument."""

@dataclass(frozen=True)
class McpToolDescriptor:
    name: str                          # unqualifiziert, vom Server geliefert
    qualified_name: str                # "<server>__<tool>"
    description: str                   # untrusted Text, nie Anweisung
    input_schema: dict[str, object]
    schema_hash: str                   # SHA-256 über kanonisches JSON (PE-13-4)
    risk_class: str                    # "low" | "medium" | "high"

@dataclass(frozen=True)
class McpPage:
    items: tuple[McpToolDescriptor, ...]
    next_cursor: str | None

@dataclass(frozen=True)
class McpCallResult:
    content: tuple[dict[str, object], ...]
    is_error: bool
    truncated: bool

class McpClientTransport(Protocol):
    async def initialize(self, deadline: float) -> str: ...
    """Handshake; liefert die ausgehandelte Version oder wirft mcp_version_unsupported."""
    async def list_tools(self, cursor: str | None, deadline: float) -> McpPage: ...
    async def call_tool(self, name: str, arguments: dict[str, object], deadline: float) -> McpCallResult: ...
    async def close(self) -> None: ...

def canonical_schema_hash(schema: dict[str, object]) -> str: ...
"""SHA-256 über json.dumps(schema, sort_keys=True, separators=(',',':'))."""

def check_version(negotiated: str) -> None: ...
"""Wirft mcp_version_unsupported, außer negotiated == MCP_PROTOCOL_VERSION."""
```

### 6.3 Host und Manager (`extensions/mcp/host.py`, `extensions/mcp/manager.py`)

```python
@dataclass(frozen=True)
class McpServerView:
    server_id: str
    display_name: str
    transport: McpTransport
    enabled: bool
    connection_state: str          # disconnected|connecting|ready|degraded|blocked
    approved_tools: int
    found_tools: int
    last_error_code: str | None

@dataclass(frozen=True)
class CatalogDiff:
    added: tuple[str, ...]
    changed: tuple[str, ...]       # Schema-Hash abweichend
    removed: tuple[str, ...]

class McpHost:
    """Ein Host je (owner, server_id, profile_revision). Nach Neustart neu ermitteln.
    Zeitstempel und Reconnect-Backoff nutzen die injizierbare Clock aus
    core/turn.py (Clock-Protocol/SystemClock), keine eigene Uhr."""
    async def start(self, profile: McpServerConfig, revision: int) -> None: ...
    async def stop(self, reason: str) -> None: ...
    async def list_tools(self, deadline: float) -> tuple[McpToolDescriptor, ...]: ...
    async def call(self, qualified_name: str, arguments: dict[str, object],
                   revision: int, deadline: float) -> McpCallResult: ...
    """Prüft revision vor Dispatch; wirft mcp_revision_conflict bei Abweichung."""

class McpManager:
    """Einziger Schreibpfad für beide Oberflächen (ARCHITECTURE.md §12.1.1)."""
    async def list_servers(self, principal: Principal) -> list[McpServerView]: ...
    async def get_server(self, principal: Principal, server_id: str) -> McpServerView: ...
    async def validate_profile(self, principal: Principal, draft: McpServerConfig,
                               expected_revision: int) -> tuple[str, ...]: ...
    """Liefert Validierungsfehlercodes; ohne Verbindung prüfbar."""
    async def test_connection(self, principal: Principal, server_id: str,
                              expected_revision: int) -> tuple[str, ...]: ...
    """Zeitlich begrenzte Diagnose mit eigener Freigabe; keine fachlichen Tool-Aufrufe."""
    async def diff_catalog(self, principal: Principal, server_id: str) -> CatalogDiff: ...
    async def save_profile(self, principal: Principal, draft: McpServerConfig,
                           expected_revision: int) -> int: ...
    """Atomar mit erwarteter Revision und erneuter Live-Policy-Prüfung; Konflikt → mcp_revision_conflict."""
    async def assign_bundle(self, principal: Principal, bundle: str, agent: str,
                            expected_revision: int) -> None: ...
    async def stop_server(self, principal: Principal, server_id: str,
                          expected_revision: int) -> None: ...
    async def remove_server(self, principal: Principal, server_id: str,
                            expected_revision: int) -> None: ...
    async def reload_catalog(self, principal: Principal, server_id: str | None,
                             expected_revision: int) -> CatalogDiff: ...
    """Lädt den Katalog eines Servers (server_id) oder aller aktiven Server
    (None) über McpHost neu, gleicht ihn gegen mcp_tool_contracts ab und legt
    die Diff zur Prüfung vor; neue und geänderte Tools bleiben approved=0.
    Verdrahtet mit /mcp reload [Server], /reload mcp und /reload-mcp (AP-13.6)."""
    def effective_tools(self, agent: str, channel: str | None,
                        policy_revision: int, context: str = "primary") -> tuple[str, ...]: ...
    """Schnittmenge: aktive Profile ∩ Bundle-Zuweisung ∩ geprüfte Verträge
    (approved=1 und schema_hash aktuell) ∩ Policy-Sichtbarkeit. Deny gewinnt;
    unbekannte Namen verengen. context ist "primary" (Standard) oder
    "subagent"; authority_sensitive-Server werden für context="subagent"
    ausgeschlossen."""
```

### 6.4 GitHub-Vertrag (`extensions/github/contract.py`)

```python
class GitHubAction(StrEnum):
    REPO_READ = "repo.read"
    BRANCH_LIST = "branch.list"
    FILE_READ = "file.read"
    COMMIT_LIST = "commit.list"
    COMPARE_READ = "compare.read"
    RELEASE_LIST = "release.list"
    ISSUE_SEARCH = "issue.search"
    ISSUE_READ = "issue.read"
    ISSUE_CREATE = "issue.create"
    ISSUE_COMMENT = "issue.comment"
    ISSUE_CLOSE = "issue.close"
    ISSUE_REOPEN = "issue.reopen"
    PR_LIST = "pr.list"
    PR_READ = "pr.read"
    PR_DIFF_READ = "pr.diff_read"
    PR_REVIEW_READ = "pr.review_read"
    BRANCH_CREATE = "branch.create"
    FILE_COMMIT = "file.commit"
    PR_CREATE = "pr.create"
    PR_COMMENT = "pr.comment"
    PR_REVIEW_SUBMIT = "pr.review_submit"
    ACTIONS_LIST = "actions.list"
    ACTIONS_LOGS_READ = "actions.logs_read"
    ACTIONS_RERUN = "actions.rerun"
    ACTIONS_CANCEL = "actions.cancel"
    PR_MERGE = "pr.merge"

WRITE_ACTIONS = frozenset({"issue.create", "issue.comment", "issue.close", "issue.reopen",
    "branch.create", "file.commit", "pr.create", "pr.comment", "pr.review_submit",
    "actions.rerun", "actions.cancel", "pr.merge"})

FORBIDDEN_ACTIONS = frozenset({"repo.delete", "branch.force_push", "ruleset.update",
    "workflow_file.write", "secret.write", "default_branch.direct_push",
    "branch_protection.bypass"})

@dataclass(frozen=True)
class GitHubActionRequest:
    action: GitHubAction
    connection_id: str
    repo: str                       # "owner/name", gegen Allowlist geprüft
    target_ref: str                 # Branch, SHA, Issue-/PR-Nummer je Aktion
    payload_hash: str               # SHA-256 über kanonischen Inhalt/Diff
    base_head_sha: str | None = None
    idempotency_key: str = ""       # ursprüngliche Auftragskennung für Abgleich

@dataclass(frozen=True)
class GitHubActionResult:
    action: GitHubAction
    outcome: str                    # "confirmed" | "unclear" | "denied"
    confirmed_url: str | None = None
    observed_state: dict[str, object] | None = None   # Grundlage für Abgleich

class GitHubActionMapping(Protocol):
    """Bildet den typisierten Vertrag auf genau einen Weg ab; None → Sperre."""
    def map_native(self, req: GitHubActionRequest) -> RestCall | None: ...
    def map_mcp(self, req: GitHubActionRequest) -> McpToolCall | None: ...

@dataclass(frozen=True)
class RestCall:
    method: str                     # aus fester Allowlist je Aktion
    path: str                       # aus fester Schablone je Aktion, keine freien Pfade
    body_schema: str                # Name des typisierten Body-Schemas
```

Regeln: `WRITE_ACTIONS` benötigen je Aktion eine aktivierte Bindung (`github_action_bindings.enabled=1`) **und** eine interaktive Einzelfreigabe, gebunden an Repository, Ziel, Aktion, `payload_hash`, `base_head_sha` und Revision. `FORBIDDEN_ACTIONS` sind strukturell nicht abbildbar (`map_native`/`map_mcp` liefern dafür nie einen Aufruf). `PR_MERGE` ist nur als gesondert aktivierte Aktion mit ausdrücklichem Merge-Auftrag, erwarteter Head-SHA, erfüllten Reviews/Checks und ohne Bypass zulässig; automatisches Mergen ist ausgeschlossen. Bei `outcome == "unclear"` wird ausschließlich `GitHubManager.reconcile(req.idempotency_key)` aufgerufen (Statusabfrage), niemals ein erneuter Schreibaufruf.

### 6.5 GitHub-Manager (`extensions/github/adapter.py`)

```python
@dataclass(frozen=True)
class GitHubConnectionView:
    connection_id: str
    auth_kind: str
    state: str                      # disabled|active|blocked|revoked
    repos: tuple[str, ...]
    enabled_actions: tuple[str, ...]
    last_error_code: str | None

class GitHubManager:
    async def list_connections(self, principal: Principal) -> list[GitHubConnectionView]: ...
    async def test_connection(self, principal: Principal, connection_id: str,
                              expected_revision: int) -> tuple[str, ...]: ...
    async def set_action_enabled(self, principal: Principal, connection_id: str,
                                 action: GitHubAction, enabled: bool,
                                 expected_revision: int) -> None: ...
    """Schreibaktionen einzeln; Default disabled; Widerruf sofort wirksam."""
    async def execute(self, principal: Principal, req: GitHubActionRequest,
                      approval: ApprovalResponse | None) -> GitHubActionResult: ...
    """Prüft Allowlist, Aktionsbindung, Policy, Freigabe und Head-SHA vor jedem Aufruf;
    wählt den in der Konfiguration festgelegten Weg (nativ oder MCP), kein automatischer Wechsel."""
    async def reconcile(self, principal: Principal, connection_id: str,
                        idempotency_key: str) -> GitHubActionResult: ...
    """Nur Statusabgleich über die ursprüngliche Auftragskennung."""
```

### 6.6 Fehlercodes (stabil, englisch)

`mcp_version_unsupported`, `mcp_unknown_server`, `mcp_tool_not_approved`, `mcp_schema_changed`, `mcp_bundle_missing`, `mcp_transport_blocked`, `mcp_network_denied`, `mcp_path_denied`, `mcp_host_unavailable`, `mcp_revision_conflict`, `mcp_call_timeout`, `mcp_result_unclear`, `mcp_catalog_truncated`, `mcp_secret_missing`, `github_action_not_mapped`, `github_action_disabled`, `github_approval_required`, `github_repo_not_allowed`, `github_branch_protected`, `github_force_push_denied`, `github_merge_denied`, `github_head_changed`, `github_result_unclear`, `github_secret_missing`, `github_rate_limited`, `config_revision_conflict`, `csrf_token_invalid`, `surface_forbidden`, `role_missing`.

### 6.7 Generischer persistenter Worker-Kanal (`worker/protocol.py`, `worker/isolation.py`, beide MODIFY)

Phase 13 führt genau einen generischen persistenten Worker-Kanal ein (PE-13-8). Beide Module bauen auf dem ADD-Owner Phase 3 auf; MCP stdio (AP-13.4) und der Plugin-Host aus Phase 14 nutzen denselben Kanal unverändert — Phase 14 definiert keinen zweiten Kanal. Ein one-shot-`IsolatedWorker.execute` ist kein Ersatz für diesen Kanal.

```python
@dataclass(frozen=True)
class WorkerChannelConfig:
    argv: tuple[str, ...]              # absoluter geprüfter Programmpfad + Argumente, kein Shell-String
    working_dir: str                   # absolut
    env: dict[str, str]                # über build_minimal_env gefiltert, ohne _SECRET_PATTERNS
    start_timeout_secs: float = 15.0
    call_timeout_secs: float = 60.0
    max_memory_bytes: int = 268_435_456
    max_message_bytes: int = 1_048_576

@runtime_checkable
class PersistentWorkerChannel(Protocol):
    async def start(self, config: WorkerChannelConfig) -> None: ...
    """Startet den isolierten Kindprozess (Isolations-probe Pflicht) und wartet
    auf das Ready-Signal (erste Nachricht des Kinds) innerhalb
    start_timeout_secs. Setzt max_memory_bytes als hartes Limit am Kindprozess.
    Fehlende Isolation → WorkerError("isolation_unavailable"); Ready-Timeout →
    WorkerError("worker_start_timeout"); beides mit Prozessbaum-Abbruch
    (fail closed, kein ungesandboxter Fallback)."""
    async def write(self, message: bytes, deadline: float) -> None: ...
    async def read(self, deadline: float) -> bytes: ...
    """Nachrichten auf max_message_bytes begrenzt. Deadline-Überschreitung →
    WorkerError("worker_timeout"), Cancel → WorkerError("worker_cancelled"),
    Memory-Limit-Verletzung des Kinds → WorkerError("worker_memory_exceeded");
    jeweils Prozessbaum-Abbruch und Verwerfen später Nachrichten."""
    async def close(self, grace_seconds: float) -> None: ...
    """Kooperative Beendigung innerhalb der Grace-Frist, danach Prozessbaum-Abbruch."""
```

Die Implementierung in `worker/isolation.py` nutzt die vorhandenen Primitiven (`build_minimal_env`, `_SECRET_PATTERNS`, Prozessbaum-Abbruch aus `IsolatedWorker`); der one-shot-Pfad bleibt für kurzlebige Phase-3-Aufrufe bestehen. Die Kanal-Fehlercodes `isolation_unavailable`, `worker_start_timeout`, `worker_timeout`, `worker_cancelled`, `worker_memory_exceeded` sind stabile englische Strings.

## 7. SQLite-Schema und Migration 16

**Planungsentscheidung PE-13-1 (Register-Host, Doku-Abgleich erforderlich):** Die DDL wird ausschließlich als sechzehnter Eintrag in `MIGRATIONS: list[str]` in `src/bloodclaw/storage/migrations.py` angehängt (ADD-Owner Phase 2, dort PE-2-1). `storage/worker.py` importiert ausschließlich dieses Register und besitzt keine eigene Migrationsliste. Die Ausführung erfolgt über `apply_migrations` aus Phase 2: Jede Version umschließt `BEGIN IMMEDIATE`, die DDL und das `schema_version`-Update in einem gemeinsamen `executescript` mit `COMMIT`; bei Fehler erfolgt `ROLLBACK`. Ein zweites Register, eine `_MIGRATIONS`- oder `MIGRATION_x_SQL`-Alternative oder eine DDL-Ablage in `worker.py` sind verboten. Der Register-Host ist in `ARCHITECTURE.md` §14 sowie `DESIGN.md` §13 zu dokumentieren.

**DDL (vollständig):**

```sql
-- Migration 16: Geprüfte MCP-Toolverträge, Hostzustand, GitHub-Aktionsbindungen

CREATE TABLE mcp_tool_contracts (
    server_id         TEXT NOT NULL,
    profile_revision  INTEGER NOT NULL,
    tool_name         TEXT NOT NULL,              -- unqualifizierter Servername
    qualified_name    TEXT NOT NULL,              -- "<server>__<tool>"
    schema_hash       TEXT NOT NULL,              -- SHA-256 kanonisches JSON (PE-13-4)
    risk_class        TEXT NOT NULL CHECK (risk_class IN ('low','medium','high')),
    approved          INTEGER NOT NULL DEFAULT 0 CHECK (approved IN (0,1)),
    approved_by       TEXT,                       -- Principal-Handle, kein Secret
    approved_at       INTEGER,
    first_seen_at     INTEGER NOT NULL,
    last_seen_at      INTEGER NOT NULL,
    present           INTEGER NOT NULL DEFAULT 1 CHECK (present IN (0,1)),
    PRIMARY KEY (server_id, profile_revision, tool_name)
);

CREATE INDEX idx_mcp_contracts_qualified
    ON mcp_tool_contracts (qualified_name, profile_revision);

CREATE TABLE mcp_host_state (
    server_id         TEXT PRIMARY KEY,
    profile_revision  INTEGER NOT NULL,
    transport         TEXT NOT NULL CHECK (transport IN ('stdio','http')),
    desired_enabled   INTEGER NOT NULL DEFAULT 0 CHECK (desired_enabled IN (0,1)),
    connection_state  TEXT NOT NULL CHECK (connection_state IN
                        ('disconnected','connecting','ready','degraded','blocked')),
    generation_id     TEXT NOT NULL,              -- Gateway-Generation; Neustart ändert sie
    last_error_code   TEXT,
    last_error_at     INTEGER,
    last_ready_at     INTEGER
);

CREATE TABLE github_action_bindings (
    connection_id     TEXT NOT NULL,
    action            TEXT NOT NULL,              -- GitHubAction-Wert aus contract.py
    enabled           INTEGER NOT NULL DEFAULT 0 CHECK (enabled IN (0,1)),
    requires_approval INTEGER NOT NULL DEFAULT 1 CHECK (requires_approval IN (0,1)),
    config_revision   INTEGER NOT NULL,
    approved_by       TEXT,
    approved_at       INTEGER,
    PRIMARY KEY (connection_id, action)
);

CREATE TABLE github_connection_state (
    connection_id     TEXT PRIMARY KEY,
    auth_kind         TEXT NOT NULL CHECK (auth_kind IN ('github_app','fine_grained_pat')),
    secret_handle     TEXT NOT NULL,              -- ausschließlich Handle, niemals Wert
    config_revision   INTEGER NOT NULL,
    state             TEXT NOT NULL CHECK (state IN ('disabled','active','blocked','revoked')),
    last_error_code   TEXT,
    updated_at        INTEGER NOT NULL
);
```

**Upgrade-Pfad:** Die Migration läuft über `apply_migrations` aus Phase 2: Version 16 wird mit `BEGIN IMMEDIATE`, der DDL aus diesem Abschnitt und dem `schema_version`-Update auf 16 in einem gemeinsamen `executescript` ausgeführt und mit `COMMIT` abgeschlossen; bei Fehler erfolgt `ROLLBACK`. Bestehende Datenbanken ab Version 15 werden auf 16 gehoben; leere Tabellen sind der Normalfall (MCP/GitHub standardmäßig aus).

**Interrupt-Pfad:** Da `BEGIN IMMEDIATE`, DDL und `schema_version`-Update in einem einzigen `executescript` mit `COMMIT` laufen und bei Fehler oder Abbruch `ROLLBACK` erfolgt, hinterlässt ein Abbruch weder halbe Tabellen noch eine gebuchte Version 16. Der nächste Start setzt an der letzten committed Version (15) an und wiederholt Version 16 vollständig.

**Rollback-Pfad:** Keine automatische Rückmigration ([README §6](README.md)). Rückweg: Schreibzugriffe stoppen, Bestand samt WAL sichern, letzte kompatible Version (Schema 15) mit verifizierter Sicherung isoliert starten. Die vier neuen Tabellen bleiben in der gesicherten Kopie erhalten und gehen nicht verloren; ein späteres Vorwärtsgehen auf 16 ist erneut möglich.

**Probe:** Vor Integration an einer Kopie der Produktivdatenbank mit anschließendem Neustart ausführen; Zeilenzahlen (0 in allen vier Tabellen beim Neuaufbau) und `schema_version = 16` vergleichen. Tests: `tests/component/test_mcp_migration16.py`, `tests/component/test_github_migration16.py` gegen echte SQLite-Dateien inklusive Unterbruchsfall.

**Datenbesitz und Widerruf:** `mcp_tool_contracts`, `mcp_host_state`, `github_action_bindings` und `github_connection_state` sind operationaler Zustand in `gateway.sqlite`. Der restore-relevante Lösch-/Widerrufsfakt (etwa widerrufene GitHub-Bindungen oder entfernte Server) wird ausschließlich über `RevocationService` in `src/bloodclaw/storage/revocations.py` (ADD-Owner Phase 3, später nur MODIFY) in der geschützten `protection/revocations.sqlite` außerhalb der Daten-/Restore-Wurzel geführt ([README §5](README.md)); `memory_tombstones` in `gateway.sqlite` ist verboten und wird nicht als zweite Wahrheit geführt.

## 8. Arbeitspakete

### AP-13.1 — Config-Schema und Befehlsregistrierung für MCP/GitHub

- **Voraussetzungen und Dateien:** Phase 5 (Config-Schema, ADD-Owner von `config/schema.py`/`config/validation.py`) integriert. Dateien: `src/bloodclaw/config/schema.py`, `src/bloodclaw/config/loader.py`, `src/bloodclaw/config/validation.py`, `src/bloodclaw/commands/registry.py`, `src/bloodclaw/i18n/locales/de.ftl`, `src/bloodclaw/i18n/catalog.py`.
- **Implementierungsschritte (Reihenfolge):**
  1. In `schema.py` die Modelle aus Abschnitt 6.1 als frozen Dataclasses einführen; `McpConfig` und `GithubConfig` in `GatewayConfig` als Felder `mcp`/`github` mit Default „aus/leer“ aufnehmen.
  2. In `loader.py` `_KNOWN_TOP_LEVEL` um `mcp`, `github` erweitern und das Parsing an typisierte Parser `parse_mcp(raw)`, `parse_github(raw)` delegieren.
  3. In `validation.py` die Regeln aus Abschnitt 6.1 als `validate_mcp(config) -> list[str]` und `validate_github(config) -> list[str]` implementieren; Sicherheitsfehler blockieren den Start (`ConfigError`).
  4. In `commands/registry.py` `/mcp` (Unterbefehle `list/status/tools/bundles/add/edit/test/enable/disable/remove/reload`) und `/github` (Unterbefehle `status/repos/use/default/branches/file/commits/releases/issues/issue/prs/pr/checks/actions/logs`) als reservierte Kernbefehle mit `Surface`, `CommandRight` und i18n-Keys gemäß `COMMANDS.md` registrieren; zusätzlich `/reload` um den Unterbefehl `mcp` und den Alias `/reload-mcp` erweitern (Bestand `/reload skills` aus `COMMANDS.md` bleibt unverändert). Die Handler-Verdrahtung auf `McpManager.reload_catalog` erfolgt in AP-13.6.
  5. i18n-Schlüssel `mcp.*` und `github.*` in `de.ftl` anlegen und in `catalog.py` registrieren.
- **Produktive Verdrahtung (Eingang → Senke):** Config-Datei → `load_config` → validierte `GatewayConfig.mcp/github` → `McpManager`/`GitHubManager` lesen ausschließlich diese Sichten; `/mcp list` in TUI → `commands/dispatcher.py` → `McpManager.list_servers` → Renderer.
- **Fehlercodes und Sicherheitsgrenzen:** `config_revision_conflict`, `surface_forbidden`, `role_missing`. Unbekannte Config-Schlüssel blockieren den Start; Secret-Werte niemals als Config-Wert (nur `secret_ref`-Handles); neue Profile default `enabled=false`.
- **Tests (exakte Pfade, Negativfälle):** `tests/component/test_config.py` (MODIFY: neue Sektionen; Negativfälle: unbekannte Schlüssel, `__` in IDs, zwei Transportvarianten, http-Endpoint ohne TLS, Secret-Muster in `env_passthrough` — alles muss ablehnen); `tests/component/test_commands_models.py` (MODIFY: `/mcp`/`/github`-Registrierung, Aliase, Flächenrechte; `/reload mcp` und `/reload-mcp` sind registriert und lösen auf denselben Befehl wie `/mcp reload` auf; unbekannte Unterbefehle erzeugen keinen Modellaufruf).
- **Akzeptanzkriterien (messbar):** (1) `load_config` auf einer Config mit `mcp.servers=[{server_id:"a__b"}]` scheitert mit `ConfigError`; (2) eine valide Config mit einem stdio-Profil lädt und `effective_tools` liefert `()` (keine Bundle-Zuweisung); (3) `/mcp`- und `/github`-Einträge erscheinen in `default_registry().all_commands()` mit korrekten Rechten; (4) `default_registry().resolve("/reload-mcp")` liefert einen registrierten Eintrag für den MCP-Reload, dessen Handler-Verdrahtung in AP-13.6 nachgewiesen wird.
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_config.py tests/component/test_commands_models.py` | Ergebnis: ____ | Boundary-Nachweis: Config-Ladepfad mit valider/ungültiger Datei im CLI-Prozess ____
  - [ ] Revision: ____ | Befehl: `uv run --locked ruff check src/bloodclaw/config/` | Ergebnis: ____ | Boundary-Nachweis: nicht anwendbar (Modultebene), begründet ____

### AP-13.2 — Migration 16 (DDL und Register)

- **Voraussetzungen und Dateien:** AP-13.1. Dateien: `src/bloodclaw/storage/migrations.py` (MODIFY, PE-13-1), `tests/component/test_mcp_migration16.py`, `tests/component/test_github_migration16.py`.
- **Implementierungsschritte (Reihenfolge):**
  1. DDL aus Abschnitt 7 wörtlich als sechzehnten Eintrag in `MIGRATIONS: list[str]` in `src/bloodclaw/storage/migrations.py` anhängen (einziger Register-Owner, ADD-Owner Phase 2).
  2. `SCHEMA_VERSION` in `storage/worker.py` auf 16 heben (Fortschreibung der Konstante aus den Phasen 2–12 um Version 16); `worker.py` importiert das Register und führt keine eigene Migrationsliste.
  3. Migration über `apply_migrations` aus Phase 2 an einer Kopie einer Bestandsdatenbank (Version 15) ausführen, zwischen zwei Statements abbrechen (Process-Kill), erneut öffnen und Vollständigkeit prüfen: wegen `BEGIN IMMEDIATE`/`COMMIT` in einem `executescript` und `ROLLBACK` bei Fehler ist Version 16 entweder vollständig gebucht oder gar nicht.
- **Produktive Verdrahtung (Eingang → Senke):** `StorageRouter` (ADD-Owner Phase 9): `open()` migriert über `apply_migrations` aus Phase 2, alle Zugriffe laufen über `run_serial` an denselben `Storage`-Worker und denselben Thread wie Phase 2 — kein zweiter Writer-Thread → `gateway.sqlite` wird auf Version 16 gehoben → `McpManager`/`GitHubManager` lesen/schreiben die vier Tabellen ausschließlich über diesen serialisierten Storage-Worker; keine Locks über Netzwerk- oder Modellaufrufe.
- **Fehlercodes und Sicherheitsgrenzen:** `StorageError("migration_failed:16")`; fail closed bei Schema-Konflikt (Start blockiert, keine stille Default-Alternative gemäß [README §7](README.md)).
- **Tests (exakte Pfade, Negativfälle):** `tests/component/test_mcp_migration16.py`: Frischinstallation → Version 16; Upgrade 15→16; Unterbruch und Wiederanlauf; Constraint-Verletzungen (ungültige `risk_class`-, `connection_state`-Werte) müssen scheitern. `tests/component/test_github_migration16.py`: `github_action_bindings`/`github_connection_state` inkl. CHECK-Constraints. Alle gegen echte SQLite-Dateien, nie gegen Mocks.
- **Akzeptanzkriterien (messbar):** (1) `schema_version() == 16` nach `open()`; (2) unterbrochene Migration hinterlässt nach `ROLLBACK` genau die Buchung der letzten committed Version (15) ohne halbe Tabellen und konvergiert beim Neustart durch vollständige Wiederholung von Version 16; (3) alle CHECK-Constraints lehnen ungültige Werte mit `sqlite3.IntegrityError` ab.
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_mcp_migration16.py tests/component/test_github_migration16.py` | Ergebnis: ____ | Boundary-Nachweis: echte SQLite-Datei mit Neustart-Probe ____
  - [ ] Revision: ____ | Befehl: Kopie der Bestands-DB migrieren + `sqlite3 <kopie> "SELECT version FROM schema_version;"` | Ergebnis: ____ | Boundary-Nachweis: ____

### AP-13.3 — MCP-Protokollschicht (ausschließlich 2026-07-28)

- **Voraussetzungen und Dateien:** AP-13.1. Dateien: `src/bloodclaw/extensions/mcp/__init__.py`, `src/bloodclaw/extensions/mcp/protocol.py`, `tests/component/test_mcp_protocol.py`.
- **Implementierungsschritte (Reihenfolge):**
  1. `MCP_PROTOCOL_VERSION = "2026-07-28"` und `check_version(negotiated)` implementieren; jede andere Version wirft `McpError("mcp_version_unsupported")` vor jeder Capability-Nutzung.
  2. `canonical_schema_hash(schema)` gemäß PE-13-4 implementieren (SHA-256 über `json.dumps(schema, sort_keys=True, separators=(",", ":"))`).
  3. `McpToolDescriptor`, `McpPage`, `McpCallResult` als frozen Dataclasses; `qualify_name(server_id, tool_name)` mit Validierung (Server-ID und Toolname ohne `__`, Ergebnis `<server>__<tool>`).
  4. JSON-RPC-Rahmung (Request-IDs, Fehlerobjekte) als interne Funktionen `_encode_request`, `_decode_response` mit Größenlimit `max_response_bytes`; unbekannte Felder im Handshake werden abgelehnt statt ignoriert.
  5. Paginierung `list_tools` mit `max_catalog_pages`-Deckel; Überschreitung → `mcp_catalog_truncated` und Katalog gilt als unvollständig (keine Freigabe ableitbar).
- **Produktive Verdrahtung (Eingang → Senke):** `McpHost.start` → Transport-`initialize` → `check_version` → `list_tools` → Deskriptoren mit `schema_hash` → `McpManager.diff_catalog` → `mcp_tool_contracts` (über Storage-Worker).
- **Fehlercodes und Sicherheitsgrenzen:** `mcp_version_unsupported`, `mcp_catalog_truncated`, `mcp_result_unclear`. Serverbeschreibungen gelten als untrusted Text; keine Ressourcen automatisch lesen, keine Prompts in den Systemkontext übernehmen.
- **Tests (exakte Pfade, Negativfälle):** `tests/component/test_mcp_protocol.py`: Handshake mit Version `2026-07-28` akzeptiert; Versionen `2025-06-18`, `2024-11-05`, leerer String und fehlendes Feld abgelehnt (`mcp_version_unsupported`); Schema-Hash deterministisch und änderungssensitiv (ein geändertes Feld ändert den Hash); Paginierungsdeckel; übergroße Antwort → Fehler statt stillem Abschneiden.
- **Akzeptanzkriterien (messbar):** (1) 100 % der Nicht-`2026-07-28`-Fälle enden mit `mcp_version_unsupported` vor dem ersten `list_tools`; (2) `canonical_schema_hash` liefert bei gleichem Schema über zwei Prozesse denselben Wert; (3) Katalog mit mehr Seiten als `max_catalog_pages` wird als truncated markiert.
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_mcp_protocol.py` | Ergebnis: ____ | Boundary-Nachweis: Handshake gegen Mock-Transport (Component-Ebene) ____
  - [ ] Revision: ____ | Befehl: `uv run --locked ruff check src/bloodclaw/extensions/mcp/protocol.py` | Ergebnis: ____ | Boundary-Nachweis: nicht anwendbar (reine Modultebene), begründet ____

### AP-13.4 — stdio-Transport isoliert

- **Voraussetzungen und Dateien:** AP-13.3, Phase 3 (`worker/isolation.py`, `worker/protocol.py` als ADD-Owner). Dateien: `src/bloodclaw/worker/protocol.py` (MODIFY), `src/bloodclaw/worker/isolation.py` (MODIFY), `src/bloodclaw/extensions/mcp/stdio.py` (ADD), `tests/component/test_mcp_stdio.py` (ADD), `tests/component/test_worker.py` (MODIFY, Kanal-Regression).
- **Implementierungsschritte (Reihenfolge):**
  1. Genau einen generischen persistenten Worker-Kanal gemäß Abschnitt 6.7 einführen: Vertrag `PersistentWorkerChannel`/`WorkerChannelConfig` in `worker/protocol.py` (MODIFY), Implementierung in `worker/isolation.py` (MODIFY) auf den vorhandenen Primitiven (`build_minimal_env`, `_SECRET_PATTERNS`, Prozessbaum-Abbruch) mit `start`/`write`/`read`/`close`, Ready-Signal, Timeout/Cancel und Memory-Limit am Kindprozess. Dieser Kanal ist die einzige verbindungshaltende Worker-Mechanik dieser Phase; ein one-shot-`IsolatedWorker.execute` darf nicht als stiller Ersatz verwendet werden.
  2. `StdioTransport(McpClientTransport)` implementieren: Start über `PersistentWorkerChannel.start` mit `WorkerChannelConfig` (absoluter geprüfter Programmpfad, Argumentliste, `working_dir`, Limits aus `McpLimits` und `McpStdioConfig.worker_profile`); Ready-Signal abgleichen.
  3. Vor Start `program` gegen absolute Pfadpflicht und Ausführbarkeit prüfen; relative Pfade, Shell-Strings und automatisches Nachladen von Paketen ablehnen (`mcp_transport_blocked`).
  4. Umgebung über `build_minimal_env` mit explizitem `env_passthrough`; Secret-Muster (`_SECRET_PATTERNS`) werden strukturell herausgefiltert.
  5. JSON-RPC über den Kanal (`write`/`read`) mit `start_timeout_secs`/`call_timeout_secs`-Deadlines; Timeout oder Cancel terminiert den Prozessbaum und verwirft späte Nachrichten.
  6. Relative Pfadargumente in Tool-Aufrufen werden vor Versand gegen `working_dir` aufgelöst und der Pfadpolicy unterzogen (Verdrahtung mit `check_path` aus `policy/engine.py` in AP-13.7).
- **Produktive Verdrahtung (Eingang → Senke):** `McpManager.test_connection`/`McpHost.start` → `StdioTransport.initialize` → `PersistentWorkerChannel.start` → isolierter Kindprozess → `list_tools`/`call_tool` über `write`/`read` desselben Kanals → Ergebnis zurück über denselben Kanal; kein Gateway-interner Import von Servercode.
- **Fehlercodes und Sicherheitsgrenzen:** `mcp_transport_blocked`, `mcp_host_unavailable`, `mcp_call_timeout`, `mcp_path_denied` sowie die Kanal-Codes aus Abschnitt 6.7 (`isolation_unavailable`, `worker_start_timeout`, `worker_timeout`, `worker_cancelled`, `worker_memory_exceeded`). Ohne nachweisbare Isolation kein Start (fail closed); kein automatischer Paketdownload.
- **Tests (exakte Pfade, Negativfälle):** `tests/component/test_mcp_stdio.py` mit synthetischem Testserver aus `tests/support/`: Start erfolgreich über den persistenten Kanal; mehrere aufeinanderfolgende `write`/`read` auf demselben Kanal (Persistenznachweis, kein One-shot); relatives `program` abgelehnt; Shell-String (`"sh -c ..."`) abgelehnt; Secret-artige Umgebungsvariable erreicht den Kindprozess nicht; **fehlende Sandbox** (expliziter Fall aus `DESIGN.md` §14 MCP-Manager): Isolation nicht nachweisbar → `isolation_unavailable`/`mcp_transport_blocked` ohne Prozessstart; Ready-Timeout beim Handshake bricht den Prozessbaum ab (`worker_start_timeout`); Cancel während `read` → `worker_cancelled`; Memory-Limit-Überschreitung des Kinds → `worker_memory_exceeded`; Pfadargument `../../etc/passwd` wird von der Pfadpolicy abgelehnt. `tests/component/test_worker.py` (MODIFY): Kanal-Regression (`start`/`write`/`read`/`close`, Timeout, Cancel) neben den unveränderten Bestandsfällen.
- **Akzeptanzkriterien (messbar):** (1) Der Kindprozess läuft nachweislich mit minimaler Umgebung (Test liest `/proc/<pid>/environ` des Testservers und prüft Abwesenheit des Secret-Markers); (2) jeder Negativfall endet mit dem genannten Fehlercode und ohne Tool-Ausführung; (3) Abbruch hinterlässt keinen Kindprozess (Prozesstabelle geprüft); (4) derselbe Kanal bedient nachweislich mindestens zwei aufeinanderfolgende Aufrufe (Persistenz), und der Fall „fehlende Sandbox“ startet keinen Prozess.
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_mcp_stdio.py` | Ergebnis: ____ | Boundary-Nachweis: echter Kindprozess, `/proc/<pid>/environ`-Prüfung ____
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_worker.py` (Regression Isolation) | Ergebnis: ____ | Boundary-Nachweis: ____

### AP-13.5 — Streamable-HTTP-Transport isoliert

- **Voraussetzungen und Dateien:** AP-13.3, PE-13-2 (Abhängigkeit). Dateien: `src/bloodclaw/extensions/mcp/http.py`, `pyproject.toml`, `uv.lock`, `tests/component/test_mcp_http.py`.
- **Implementierungsschritte (Reihenfolge):**
  1. Optionale Abhängigkeitgruppe `mcp = ["httpx>=0.27,<1"]` in `pyproject.toml` aufnehmen und `uv.lock` im selben Paket aktualisieren (PE-13-2). Fehlt die Gruppe zur Laufzeit bei konfiguriertem HTTP-Profil: Start ablehnen mit `mcp_transport_blocked` (fail closed), stdio bleibt nutzbar.
  2. `HttpTransport(McpClientTransport)` implementieren: fester HTTPS-Endpunkt; Zielprüfung ausschließlich über `TargetChecker.check_url` aus `policy/network.py` (Bestand: `NetworkPolicy` aus Phase 3, `TargetChecker` aus Phase 12) vor **jeder** Verbindung — alle DNS-Antworten gegen die NetworkPolicy prüfen (Domain-Allowlist; private, Link-Local-, Loopback- und Metadaten-Ziele gesperrt, sofern nicht ausdrücklich erlaubt), geprüfte Adresse beim Verbinden binden (Rebinding-Schutz), TLS gegen den Hostnamen validieren. Keine Netzwerkprüfung in `policy/engine.py` und keine zweite Netzwerkpolicy.
  3. Weiterleitungen strukturell ablehnen (Limit 0 Redirects; eine Weiterleitung wird nicht einmal über `TargetChecker` verfolgt); JSON- und anfragegebundene SSE-Antworten auf `max_response_bytes` begrenzen; Gesamtdeadline `call_timeout_secs`.
  4. Optionale Authentifizierung ausschließlich über zielgebundene `bearer_secret_ref` (Auflösung nur im Transport über den Phase-4-Resolver `build_authorize_resolver`; jede Mutation der Bindung ausschließlich über `SecretBindingService.set_state`) oder MCP-OAuth mit PKCE und Prüfung von Aussteller, Ressource und Zielgruppe; kein Token-Passthrough, keine Tokens in Browser/TUI.
  5. Abbruch über transportabhängige Mechanik (Request-Cancel) mit Deadline auch bei Netzverlust.
- **Produktive Verdrahtung (Eingang → Senke):** `McpHost.start` → `HttpTransport.initialize` → geprüfte HTTPS-Verbindung → `list_tools`/`call_tool`; Secret-Wert existiert nur kurzzeitig im Transportprozessspeicher und erscheint nie in Logs, Argumenten oder Umgebungsvariablen.
- **Fehlercodes und Sicherheitsgrenzen:** `mcp_network_denied` (trägt den `TargetChecker`-Ursachencode als Detail, z. B. `ip_blocked`, `dns_rebinding`, `tls_invalid`, `redirect_blocked`, `scheme_not_allowed`, `url_credentials`), `mcp_transport_blocked`, `mcp_call_timeout`, `mcp_secret_missing`. Bei DNS-Wechsel auf gesperrtes Ziel vor Verbindungsaufbau ablehnen.
- **Tests (exakte Pfade, Negativfälle):** `tests/component/test_mcp_http.py` mit simuliertem HTTPS-Gegenüber aus `tests/support/`: gültiger Endpunkt akzeptiert; **ungültige URL** (expliziter Fall aus `DESIGN.md` §14 MCP-Manager): nicht-HTTPS-Schema, Userinfo/Credentials in der URL oder nicht allowlistete Domain → Ablehnung vor jeder Verbindung über `TargetChecker` mit `mcp_network_denied`; Redirect (301/302) abgelehnt; DNS-Antwort mit privater IP abgelehnt; DNS-Rebinding zwischen Prüfung und Connect abgelehnt; ungültiges TLS-Zertifikat abgelehnt; übergroße SSE-Antwort auf Transportebene abgebrochen; Bearer-Wert erscheint nicht in Logs/Fehlertexten; fehlende `httpx`-Gruppe bei HTTP-Profil → `mcp_transport_blocked`.
- **Akzeptanzkriterien (messbar):** (1) Alle Negativfälle enden mit dem genannten Code und ohne Tool-Aufruf; (2) ein synthetischer Secret-Marker fehlt in sämtlichen Log-Ausgaben des Transports (Test durchsucht captured Logs); (3) bereits ein einzelner Redirect wird abgelehnt (Limit ist 0 Redirects).
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_mcp_http.py` | Ergebnis: ____ | Boundary-Nachweis: simulierter HTTPS-Endpunkt, Log-Durchsuchung ____
  - [ ] Revision: ____ | Befehl: `uv lock --check` und `uv sync --locked` | Ergebnis: ____ | Boundary-Nachweis: Lockfile-Konsistenz ____

### AP-13.6 — MCP-Host und Manager (Gateway-Operationen, Schnittmenge)

- **Voraussetzungen und Dateien:** AP-13.2, AP-13.4, AP-13.5. Dateien: `src/bloodclaw/extensions/mcp/host.py`, `src/bloodclaw/extensions/mcp/manager.py`, `src/bloodclaw/commands/dispatcher.py` (MODIFY, Reload-Verdrahtung), `tests/component/test_mcp_manager.py`.
- **Implementierungsschritte (Reihenfolge):**
  1. `McpHost` gemäß Abschnitt 6.3 implementieren: ein Host je `(owner, server_id, profile_revision)`; Zustände aus `mcp_host_state`; nach Neustart Verfügbarkeit neu ermitteln (keine übernommenen Verbindungen); Reconnect nur bei transienten Transportfehlern mit begrenztem Backoff (2–300 s mit Zufallsanteil); Zeitstempel (`last_ready_at`, `last_error_at`) und Backoff nutzen die injizierbare `Clock` aus `core/turn.py` (`Clock`-Protocol/`SystemClock`), keine eigene Uhr; Fehler eines Servers blockieren keine unabhängigen Profile.
  2. `McpHost.call` prüft `profile_revision` und `schema_hash` gegen `mcp_tool_contracts` **vor** Dispatch und bei Ergebnisannahme; Abweichung → `mcp_revision_conflict`/`mcp_schema_changed`, spätes Ergebnis verwerfen.
  3. `McpManager` mit allen Operationen aus Abschnitt 6.3 implementieren; Lesen und Verwalten getrennt autorisieren (Operator-Rolle für Schreiboperationen); jede Schreiboperation mit `expected_revision` und erneuter Live-Policy-Prüfung, atomar über den Storage-Worker; Konflikt → aktuelle Diff-Sicht zurückgeben (`mcp_revision_conflict`), keine stillen Überschreibungen.
  4. `test_connection` als zeitlich begrenzte Diagnose mit eigener Freigabe für Prozessstart bzw. Netzwerkzugriff implementieren; darf inaktive Profile ohne Agentenzuweisung prüfen, aber keine fachlichen Tools aufrufen und keine dauerhafte Verbindung hinterlassen.
  5. `effective_tools(agent, channel, policy_revision, context: str = "primary")` als reine Funktion über Config + `mcp_tool_contracts` + Policy implementieren: Schnittmenge aktiver Profile, Bundle-Zuweisung des Agenten, approved-Verträge mit aktuellem Schema-Hash und Policy-Sichtbarkeit; `denied_tools` und `excluded_tools` gewinnen; unbekannte Namen verengen; `authority_sensitive`-Server werden bei `context="subagent"` ausgeschlossen.
  6. Aktivierung/Widerruf: Deaktivieren, Entfernen oder Widerruf beendet betroffene Verbindungen, stoppt weitere Aufrufe und verwirft späte Antworten; neue oder geänderte Tools bleiben gesperrt (`approved=0`), entfernte werden sofort ausgeblendet (`present=0`); Änderungen an Endpoint, Programm, Argumenten, Credential-Bindung oder Sicherheitsprofil invalidieren bisherige Freigaben (Freigaben bleiben an die alte Revision gebunden und wirken nicht für die neue). Restore-relevante Widerrufsfakten gehen ausschließlich über `RevocationService` (`storage/revocations.py`) in `protection/revocations.sqlite` (Datenbesitz-Hinweis in Abschnitt 7).
  7. `reload_catalog` gemäß Abschnitt 6.3 implementieren und in `commands/dispatcher.py` verdrahten: `/mcp reload [Server]`, `/reload mcp` und `/reload-mcp` rufen dieselbe Operation auf; Katalogänderungen werden als `CatalogDiff` zur Prüfung vorgelegt, neue und geänderte Tools bleiben `approved=0`.
- **Produktive Verdrahtung (Eingang → Senke):** TUI `/mcp` und Web-Endpunkte (AP-13.10) → ausschließlich `McpManager`-Operationen → typisierte Config (Schreiben atomar owner-only) + `mcp_tool_contracts`/`mcp_host_state` (über Storage-Worker) → `effective_tools` → `tools/registry.py` (AP-13.7) → Provider-Request.
- **Fehlercodes und Sicherheitsgrenzen:** `mcp_revision_conflict`, `mcp_tool_not_approved`, `mcp_bundle_missing`, `mcp_unknown_server`, `role_missing`, `surface_forbidden`. Kein direkter Config-Zugriff der Oberflächen am Manager vorbei; keine Locks über Netzwerkaufrufe.
- **Tests (exakte Pfade, Negativfälle):** `tests/component/test_mcp_manager.py` mit echter SQLite: Liste/Detail lesen; Speichern mit veralteter `expected_revision` → `mcp_revision_conflict` und unveränderter Bestand; `effective_tools` ohne Bundle → `()`; mit Bundle, aber nicht approbiertem Tool → Tool fehlt; Schemawechsel → Tool gesperrt bis erneute Freigabe; Deny-Eintrag gewinnt gegen Bundle; unbekannter Toolname verengt; `authority_sensitive`-Server fehlt bei `effective_tools(..., context="subagent")`, ist bei `context="primary"` (Default) enthalten; Widerruf bei laufendem Aufruf verwirft das späte Ergebnis; Testverbindung hinterlässt keinen Host-Zustand `ready`; `reload_catalog` legt eine injizierte Katalogänderung als `CatalogDiff` vor und lässt neue Tools `approved=0`; `/reload mcp` und `/reload-mcp` erreichen nachweislich dieselbe Operation wie `/mcp reload` (Handler-Spy in `commands/dispatcher.py`).
- **Akzeptanzkriterien (messbar):** (1) Die in `DESIGN.md` §14 geforderten Fälle „Konkurrenzkonflikt, Schemawechsel, Timeout und Widerruf bei laufendem Aufruf“ sind automatisiert grün; (2) `effective_tools` ist für drei Agenten mit unterschiedlichen Bundles nachweislich korrekt disjunkt; (3) nach `remove_server` existieren keine Zeilen mehr mit diesem `server_id` in `mcp_host_state`, und laufende Aufrufe enden mit `mcp_host_unavailable`.
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_mcp_manager.py` | Ergebnis: ____ | Boundary-Nachweis: Manager-Operationen über echte SQLite + Mock-Transporte ____
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_mcp_manager.py -k "revision or schema or revoke"` | Ergebnis: ____ | Boundary-Nachweis: Negativfälle einzeln benannt ____

### AP-13.7 — Dispatcher-, Registry- und Subagenten-Verdrahtung

- **Voraussetzungen und Dateien:** AP-13.6, Phase 3 (Dispatcher), Phase 9 (Subagenten). Dateien: `src/bloodclaw/tools/registry.py`, `src/bloodclaw/tools/dispatcher.py`, `src/bloodclaw/policy/engine.py`, `tests/integration/test_mcp_dispatch.py`, `tests/integration/test_mcp_subagent_inheritance.py`.
- **Implementierungsschritte (Reihenfolge):**
  1. `tools/registry.py` (ADD-Owner Phase 3): `assemble_mcp_tools(manager: McpManager, agent: str, channel: str | None, context: str = "primary") -> list[ToolDefinition]` implementieren; nur `effective_tools(..., context=context)` gelangen in den Provider-Request; Definitionen tragen `qualified_name`, `input_schema` (aus geprüftem Vertrag) und Risikoattribut.
  2. `tools/dispatcher.py`: Dispatch qualifizierter Namen `<server>__<tool>` an `McpHost.call` mit Revisionsprüfung; Vorbereitung (Argumentvalidierung gegen `input_schema`), Approval nach Risikoklasse, Execution, optionales Receipt nur bei Erfolg, Logging redigiert/gekürzt, History als ganzer Turn; Ergebnisherkunft `untrusted`. Der Einstieg aus dem Turn erfolgt über die finalisierte Phase-3-Signatur `ToolHandler.call(arguments, *, call_id, model_output_context)` (Adapter aus `DispatcherToolRegistry`): `ToolCall(call_id, name, arguments)` und der flüchtige `model_output_context` werden unverändert an `ToolDispatcher.dispatch` durchgereicht (Injection-Gate), keine optionale Kompatibilitätsvariante.
  3. `policy/engine.py`: `check_path` um MCP-Kontext erweitern — relative Pfadargumente gegen das `working_dir` des Servers auflösen, bevor die Pfadregeln laufen; Server mit nicht-lokalen Pfadargumenten müssen explizit von der Pfadprüfung ausgenommen sein (Config-Flag, Default aus). Netzwerkprüfungen bleiben außen vor und laufen ausschließlich über `TargetChecker` in `policy/network.py` (AP-13.5).
  4. Subagentengrenze (Phase 9): Bei `spawn_subagent`/`delegate` wird die Tool-Liste des Kindes aus `effective_tools` mit `context="subagent"` gebildet; `authority_sensitive`-Server und deren Tools fehlen strukturell; Kind-Overrides dürfen nur verengen.
  5. Budget und Modellaufruf-Verdrahtung: Token-tragende Folgemodellaufrufe nach MCP-Ergebnissen laufen im selben `run_turn` über den dort ausschließlich als `model` injizierten View `router.for_turn(...)` aus Phase 4 (`BoundRouterAdapter`; `stream` delegiert an `stream_with_attribution`, `complete` an die aggregierende `execute_with_attribution`). Je Versuch läuft dort intern `BudgetEnforcer.check_and_reserve(max_cost_usd, *, role, provider, model, max_tokens=None, reference=None, agent_alias=None, task_id=None, goal_id=None)` mit anschließendem `reconcile`/`reconcile_failed`; `reference` bleibt nicht eindeutig und ist keine Retry-Freigabe. Ein äußerer `execute_with_attribution`-Aufruf um `run_turn` oder um einzelne MCP-Folgeaufrufe ist verboten — Phase 13 verdrahtet keinen solchen Zusatzaufruf; der Negativnachweis gegen doppelten Modellaufruf erfolgt über `test_no_duplicate_model_call_around_turn` (Phase 4) und den Aufrufzähler am Mock-Adapter in `tests/integration/test_mcp_dispatch.py`. Reine Tool-Aufrufe werden als Diagnoseereignis attribuiert.
- **Produktive Verdrahtung (Eingang → Senke):** Modellaufruf mit Tool-Wunsch `<server>__<tool>` → `ToolDispatcher` → Policy (Sichtbarkeit und Pfad über `policy/engine.py`, Netzwerk über `TargetChecker` aus `policy/network.py`, Approval) → `McpHost.call` → isolierter Transport über den persistenten Worker-Kanal (Abschnitt 6.7) → Ergebnis (`untrusted`) → redigiertes Logging → History; Subagent: Eltern-Tool `spawn_subagent` → Kind-Registry über `effective_tools(..., context="subagent")` ohne autoritätsnahe Server.
- **Fehlercodes und Sicherheitsgrenzen:** `mcp_tool_not_approved`, `mcp_path_denied`, `mcp_network_denied`, `mcp_revision_conflict`, `mcp_result_unclear`. Bei ungeklärtem Ausführungsergebnis keine Wiederholung; blockierte/abgelehnte Aufrufe sind keine Receipts.
- **Tests (exakte Pfade, Negativfälle):** `tests/integration/test_mcp_dispatch.py`: kompletter Pfad durch `run_turn` mit `model=router.for_turn(...)` (`BoundRouterAdapter` aus Phase 4) → Dispatch → Mock-MCP-Server → Ergebnis in History; **Negativfall doppelter Modellaufruf**: kein äußerer `execute_with_attribution` um `run_turn`, Aufrufzähler am Mock-Adapter == 1 je Turn-Schritt (Abgleich mit `test_no_duplicate_model_call_around_turn` aus Phase 4); unbekannter qualifizierter Name → `mcp_unknown_server` ohne Ausführung; nicht approbiertes Tool → `mcp_tool_not_approved` vor Dispatch; Schemawechsel zwischen Assembly und Dispatch → `mcp_schema_changed`; Approval-Timeout → Ablehnung ohne Ausführung; Abbruch liefert nur unfertigen Aufrufen ein Abbruchergebnis. `tests/integration/test_mcp_subagent_inheritance.py`: Subagent mit laufendem autoritätsnahen Server im Elternkontext erhält nachweislich weniger Tools; Kind kann keine Freigabe für den Parent erteilen; Verengung durch Kind-Override akzeptiert, Erweiterung abgelehnt.
- **Akzeptanzkriterien (messbar):** (1) Die in `BUILD_PLAN.md` Etappe 13 geforderten Nachweise „Unbekannte Tools bleiben gesperrt“ und „Autoritätsnahe Server fehlen im Subagenten“ sind automatisiert grün; (2) kein Receipt für abgelehnte/blockierte Aufrufe (Dispatch-History geprüft); (3) Ergebnisse bleiben in der Reihenfolge der Modellaufrufe.
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/integration/test_mcp_dispatch.py tests/integration/test_mcp_subagent_inheritance.py` | Ergebnis: ____ | Boundary-Nachweis: Dispatch über echten Dispatcher + Mock-Server; Subagentengrenze ____
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_dispatcher.py` (Regression) | Ergebnis: ____ | Boundary-Nachweis: ____

### AP-13.8 — GitHub-Aktionsvertrag und Manager

- **Voraussetzungen und Dateien:** AP-13.1, AP-13.2, Phase 3 (Approvals), Phase 4 (`SecretBindingService.set_state` als einziger Secret-Mutationspfad). Dateien: `src/bloodclaw/extensions/github/__init__.py`, `src/bloodclaw/extensions/github/contract.py`, `src/bloodclaw/extensions/github/adapter.py`, `tests/component/test_github_contract.py`.
- **Implementierungsschritte (Reihenfolge):**
  1. `GitHubAction`-Enum, `WRITE_ACTIONS`, `FORBIDDEN_ACTIONS` und die Dataclasses aus Abschnitt 6.4 implementieren.
  2. `GitHubActionMapping` als Protocol mit zwei produktiven Implementierungen: `NativeMapping` (in `rest.py`, AP-13.9) und `McpMapping` (bildet auf qualifizierte Tools des geprüften GitHub-MCP-Profils ab; nicht eindeutig abbildbare Tools → `None` → Sperre `github_action_not_mapped`).
  3. `GitHubManager` gemäß Abschnitt 6.5 implementieren: Verbindungen aus `github.connections`; `set_action_enabled` nur für `WRITE_ACTIONS` relevant, Default `enabled=0`, `requires_approval=1`; lesende Aktionen sind nach Aktivierung der Verbindung im Rahmen der Allowlist nutzbar.
  4. `execute` prüft in dieser Reihenfolge: Verbindung aktiv und nicht widerrufen → Repository in Allowlist → Aktion in Bindungen enabled → Aktion nicht in `FORBIDDEN_ACTIONS` → bei `WRITE_ACTIONS` vorliegende interaktive Einzelfreigabe gebunden an `(connection_id, repo, action, target_ref, payload_hash, base_head_sha, config_revision)` → Head-SHA noch aktuell → erst dann Wegwahl und Aufruf. Jede Verletzung bricht vor der Nebenwirkung ab.
  5. `PR_MERGE` zusätzlich: ausdrücklicher Merge-Auftrag, erwarteter Head-SHA, erfüllte Reviews und Checks, kein Bypass; fehlender Nachweis → `github_merge_denied`. Automatischer Merge bei grünen Checks ist strukturell ausgeschlossen (kein Hintergrundpfad ruft `PR_MERGE` auf).
  6. Bei Transportfehler nach möglichem Schreibzugriff: `outcome="unclear"` mit `observed_state=None`; der einzige Folgepfad ist `reconcile(idempotency_key)` (Statusabfrage über die ursprüngliche Auftragskennung); ein zweiter Schreibaufruf mit derselben oder neuer Kennung ist verboten (`github_result_unclear`).
- **Produktive Verdrahtung (Eingang → Senke):** `/github`-Dialog oder Modell-Toolwunsch → `GitHubManager.execute` → Policy/Approval (Phase 3) → `NativeMapping`/`McpMapping` → `rest.py` bzw. `McpHost` → GitHub; Ergebnis `confirmed` mit von GitHub bestätigtem Link/Status oder `unclear` → Abgleich-Dialog.
- **Fehlercodes und Sicherheitsgrenzen:** alle `github_*`-Codes aus Abschnitt 6.6; `github_branch_protected`, `github_force_push_denied` für Default-Branch-/Force-Push-Versuche; Credentials nur über `secret_ref` im zuständigen Adapter; keine Speicherung in Git-URLs oder Worker-Umgebungen; Widerruf sofort wirksam (`state='revoked'` sperrt alle Aufrufe).
- **Tests (exakte Pfade, Negativfälle):** `tests/component/test_github_contract.py`: Vollständigkeit der Abbildung jeder `GitHubAction` auf mindestens einen Weg (oder begründete Sperre); jede `FORBIDDEN_ACTION` ist auf beiden Wegen nicht abbildbar; Schreibaktion ohne aktivierte Bindung → `github_action_disabled`; ohne Freigabe → `github_approval_required`; geänderte Head-SHA nach Freigabe → `github_head_changed`; fremdes Repository → `github_repo_not_allowed`; Default-Branch-Commit → `github_branch_protected`; Force-Push → `github_force_push_denied`; Merge ohne gesonderte Aktivierung → `github_merge_denied`; unklares Resultat → genau ein `reconcile`, kein zweiter Schreibaufruf (Aufrufzähler am Mock).
- **Akzeptanzkriterien (messbar):** (1) Die `DESIGN.md` §14 GitHub-Forderungen „denselben erlaubten Lesezugriff und dieselben Verbote für fremdes Repository, fremden Fork, direkte Änderung von main und fehlende Freigabe“, „Geänderte Head-SHA invalidiert die Bestätigung“, „Nach verlorener Antwort auf PR-Erstellung darf kein zweiter PR entstehen“, „Kein automatischer Merge bei grünen Checks“ und „Bei deaktiviertem MCP bleibt der native Adapter nutzbar“ sind automatisiert grün — letzterer Nachweis über den benannten Fall in `tests/component/test_github_rest.py` (AP-13.9) und `tests/integration/test_github_action_paths.py`; (2) `WRITE_ACTIONS`-Aufrufe ohne Approval haben nachweislich null Netzwerkaufrufe.
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_github_contract.py` | Ergebnis: ____ | Boundary-Nachweis: Vertragsprüfung mit Aufrufzählern am Mock ____
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_github_contract.py -k "forbidden or merge or head"` | Ergebnis: ____ | Boundary-Nachweis: Negativfälle einzeln benannt ____

### AP-13.9 — Native GitHub-REST-Implementierung

- **Voraussetzungen und Dateien:** AP-13.8, Phase 4 (`SecretBindingService` als einziger Secret-Mutationspfad). Dateien: `src/bloodclaw/extensions/github/rest.py`, `tests/component/test_github_rest.py`.
- **Implementierungsschritte (Reihenfolge):**
  1. `NativeMapping(GitHubActionMapping)` implementieren: je lesender Aktion ein fester REST-Pfad aus einer Schablonen-Allowlist (z. B. `GET /repos/{owner}/{repo}/branches`); keine freien REST-Pfade, keine GraphQL-Abfragen; jeder Pfadparameter wird gegen die Allowlist und das Zielschema validiert.
  2. `GitHubRestClient` implementieren: HTTPS gegen `api.github.com` (fester Host), Secret-Auflösung ausschließlich hier über den Phase-4-Resolver `build_authorize_resolver` (lesend; Mutationen der Bindung nur über `SecretBindingService.set_state`; Installationstoken mit begrenzter Laufzeit und kleinstem Scope bevorzugt, fein abgestuftes Token alternativ); Pagination mit Ausgabelimits; Rate-Limit-Header beachten (`github_rate_limited` mit Retry-After als Cooldown, kein blindes Wiederholen).
  3. Schreibaufrufe nur über die in AP-13.8 geprüften Freigaben; Request-Body aus typisierten Schemas; ausgehender Inhalt vor Veröffentlichung auf vertrauliche Daten prüfen (Leak-Muster); Dateien, Kommentare, PR-Texte und Logs als `untrusted` behandeln.
  4. Fehlerklassifikation: 401/403 → Bindung sperren und melden; 404 bei fremden Objekten → gleiches Ergebnis wie nicht vorhanden (keine Existenzpreisgabe); Timeout/5xx vor sichtbarer Nebenwirkung → klassifizierter Fehler; nach möglicherweise sichtbarer Nebenwirkung → `unclear` + Abgleichpfad.
  5. Logs abrufen nur gekürzt und redigiert (`ACTIONS_LOGS_READ`); keine automatischen Webhooks oder Hintergrundkommentare.
- **Produktive Verdrahtung (Eingang → Senke):** `GitHubManager.execute` → `NativeMapping.map_native` → `GitHubRestClient` → GitHub REST; Secret-Wert nur im Client-Speicher; Antwort → schema-validiert → `GitHubActionResult`.
- **Fehlercodes und Sicherheitsgrenzen:** `github_secret_missing`, `github_rate_limited`, `github_result_unclear`, `github_repo_not_allowed`. Kein lokaler Git-Checkout, kein `gh`, kein Zugriff auf Benutzer-Credentials außerhalb des Phase-4-Secret-Pfads (lesend `build_authorize_resolver`, mutierend ausschließlich `SecretBindingService.set_state`).
- **Tests (exakte Pfade, Negativfälle):** `tests/component/test_github_rest.py` gegen simulierte REST-Gegenstelle aus `tests/support/`: lesender Aufruf mit Pagination über zwei Seiten; 401 sperrt die Bindung; 404 bei fremder Issue-Nummer liefert dasselbe Ergebnis wie nicht existent; Rate-Limit 429 mit `Retry-After` führt zu Cooldown ohne zweiten Sofortversuch; Schreibaufruf mit ungültigem Body-Schema wird vor Versand abgelehnt; Secret-Marker fehlt in Prozessargumenten, Logs und Fehlertexten; Timeout nach gesendetem Schreibrequest erzeugt `unclear` und genau einen anschließenden Statusabgleich; **nativer GitHub-Adapter bei deaktiviertem MCP** (expliziter Fall aus `DESIGN.md` §14 GitHub „Bei deaktiviertem MCP bleibt der native Adapter nutzbar“): bei `mcp.enabled=false` läuft dieselbe Aktion über `NativeMapping`/`GitHubRestClient` mit identischer Policy, der MCP-Weg wird nicht aufgerufen (Aufrufzähler am `McpHost`-Mock == 0); **ungültige Repository-Angabe**: nicht `owner/name`, nicht in der Allowlist oder URL mit Credentials/fremdem Host → `github_repo_not_allowed` vor jedem Netzwerkaufruf.
- **Akzeptanzkriterien (messbar):** (1) Alle Negativfälle grün; (2) der synthetische Secret-Marker kommt in keiner captured Ausgabe vor; (3) bei „verlorener Antwort auf PR-Erstellung“ entsteht nachweislich kein zweiter PR (Zähler an der Gegenstelle == 1).
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_github_rest.py` | Ergebnis: ____ | Boundary-Nachweis: simulierte REST-Gegenstelle, Secret-Marker-Suche ____
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_secret_manager.py` (Regression Phase 4) | Ergebnis: ____ | Boundary-Nachweis: ____

### AP-13.10 — Manager-Oberflächen TUI und Web-UI (Viewport und CSRF konkret)

**Zusätzliche Abnahme** — TUI, Web-UI und beide GitHub-Zugänge mit denselben Berechtigungsfällen abnehmen. [Vertrag S](coverage.md#s--sicherheits--und-integrationsgrenzen).

- **Voraussetzungen und Dateien:** AP-13.6, AP-13.8, Phase 5 (TUI), Phase 6 (Web-UI). Dateien: `src/bloodclaw/tui/settings.py`, `src/bloodclaw/tui/app.py`, `src/bloodclaw/web/server.py`, `src/bloodclaw/web/auth.py`, `src/bloodclaw/i18n/locales/de.ftl`, `tests/system/test_mcp_manager_tui.py`, `tests/system/test_mcp_manager_web.py`, `tests/manual/mcp_manager_viewport_protokoll.md`.
- **Implementierungsschritte (Reihenfolge):**
  1. TUI: `McpManagerScreen` und `GitHubScreen` in `tui/settings.py` gemäß den fünf Bedienschritten aus `DESIGN.md` §10.5.1 implementieren (Übersicht mit Filter → Hinzufügen/Bearbeiten → Prüfen → Freigeben mit Diff-Vorschau → Betreiben); alle Dialoge tastaturbedienbar; Status und Fehler auch ohne Farben verständlich; in schmalen Terminals Details auf eigener Seite.
  2. TUI-Navigation in `tui/app.py`: `/mcp` öffnet den Manager; `/github` öffnet die GitHub-Ansicht; in autorisierten privaten Kanalchats zeigt der nackte Befehl eine gefilterte Leseübersicht.
  3. Web-UI: Endpunkte unter `/ui/mcp/*` und `/ui/github/*` in `web/server.py`; Lesendpunkte und Verwaltungsendpunkte getrennt; jede schreibende Route verlangt (a) authentifizierten Principal mit Operator-Rolle (`web/auth.py`), (b) gültiges CSRF-Token (Double-Submit-Cookie oder Header-Token, pro Session), (c) gleiche Origin (`Origin`/`Referer`-Prüfung gegen die konfigurierte Bindung); Verletzung → `403` mit `csrf_token_invalid` bzw. `role_missing` und **ohne** Zustandsänderung.
  4. Ohne `ui.web.enabled=true` existiert kein Listener und keine Route (Startprüfung).
  5. Beide Oberflächen rufen ausschließlich `McpManager`/`GitHubManager`-Operationen auf; bei Konkurrenzkonflikt wird der aktuelle Diff angezeigt und der lokale Entwurf behalten.
- **Produktive Verdrahtung (Eingang → Senke):** Tastatureingabe (TUI) bzw. HTTPS-Request (Web) → Oberflächen-Handler → `McpManager`/`GitHubManager` → Config/SQLite → Antwort an Renderer; kein direkter Dateizugriff der Oberflächen auf Config oder Datenbank.
- **Fehlercodes und Sicherheitsgrenzen:** `csrf_token_invalid`, `role_missing`, `surface_forbidden`, `config_revision_conflict`. Web-Schreibzugriffe zusätzlich gegen fremde Origins abgesichert; Secret-Werte sind keine Argumente und erscheinen nie in Oberflächen.
- **Tests (exakte Pfade, Negativfälle):**
  - `tests/system/test_mcp_manager_tui.py` (Textual `Pilot`): Profil anlegen, testen, gezielt zuweisen, ändern und entfernen bei **80×24** und bei **120×40** (`async with app.run_test(size=(80, 24))` bzw. `(120, 40)`); in 80×24 sind Details auf einer eigenen Seite erreichbar; dieselbe Revision wird anschließend über die Manager-Operationen (zweite Oberfläche) nachgewiesen; Konkurrenzeingriff während offener Bearbeitung → Diff-Ansicht statt Überschreiben.
  - `tests/system/test_mcp_manager_web.py` (echter Web-Server, HTTP-Client): schreibender Request ohne CSRF-Token → 403 und unveränderter Config-Stand; mit ungültigem Token → 403; mit gültigem Token, aber falscher `Origin` → 403; mit fehlender Rolle → 403; deaktivierte Web-UI → Verbindung abgelehnt (kein Listener); gültiger Ablauf ändert genau eine Revision; Konkurrenzkonflikt → 409 mit Diff.
  - `tests/manual/mcp_manager_viewport_protokoll.md`: Protokoll für aktivierten Browser bei **390 px** und **1280 px** Breite (Profil anlegen, testen, zuweisen, ändern, entfernen; semantische Renderer-Evidenz statt Screenshots mit personenbezogenen Daten; Eintrag je Schritt: Revision, Umgebung, Aktion, Soll, Ist).
- **Akzeptanzkriterien (messbar):** (1) Die `DESIGN.md` §14 MCP-Manager-Forderung ist vollständig abgedeckt: Textual 80×24 und 120×40 sowie Browser 390/1280 px, Revisionsnachweis in der zweiten Oberfläche, Konkurrenzkonflikt, CSRF, fehlende Rolle, deaktivierte Web-UI (`tests/system/test_mcp_manager_web.py`), **fehlende Sandbox** (`tests/component/test_mcp_stdio.py`, benannter Fall aus AP-13.4), **ungültige URL** (`tests/component/test_mcp_http.py`, benannter Fall aus AP-13.5), Schemawechsel (`tests/component/test_mcp_manager.py`), Timeout (`tests/component/test_mcp_stdio.py`/`test_mcp_http.py`), Widerruf bei laufendem Aufruf (`tests/component/test_mcp_manager.py`) — jeder Fall mit benanntem Test oder Protokollzeile; (2) kein schreibender Web-Request ohne gültiges CSRF-Token ändert irgendeinen Zustand (Vorher/Nachher-Vergleich der Config-Datei und der SQLite-Tabellen).
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/system/test_mcp_manager_tui.py` | Ergebnis: ____ | Boundary-Nachweis: Textual-Renderer bei 80×24 und 120×40 ____
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/system/test_mcp_manager_web.py` | Ergebnis: ____ | Boundary-Nachweis: echter HTTP-Endpunkt, CSRF-Negativfälle ____
  - [ ] Revision: ____ | Befehl: manuelles Protokoll `tests/manual/mcp_manager_viewport_protokoll.md` bei 390/1280 px ausführen | Ergebnis: ____ | Boundary-Nachweis: Browser-Renderer, semantische Evidenz ____

## 9. End-to-End-Abläufe

1. **Hauptpfad MCP (Profil bis Tool-Nutzung):** Betreiber öffnet TUI `/mcp` → `McpManager.list_servers` → Dialog „Hinzufügen“ → `validate_profile` (ohne Verbindung) → Speichern mit `expected_revision` (Profil bleibt `enabled=false`) → `test_connection` mit eigener Diagnose-Freigabe → Katalog wird in `mcp_tool_contracts` mit `approved=0` geschrieben → Betreiber gibt einzelnes Tool frei (Schema-Hash-Revision gebunden) → Bundle-Zuweisung an Agenten → `effective_tools` enthält `<server>__<tool>` → Modellaufruf mit Toolwunsch → Dispatcher (Policy, Approval nach Risikoklasse) → `McpHost.call` mit Revisionsprüfung → isolierter Transport → Ergebnis `untrusted` in History.
2. **Fehlerpfad Schemawechsel:** Server liefert beim Katalogabgleich geändertes `input_schema` → `diff_catalog` zeigt `changed` → bestehender Vertrag bleibt an alter Revision gebunden, Tool ist in `effective_tools` nicht enthalten → Dispatchversuch endet mit `mcp_schema_changed` vor jeder Nebenwirkung → erneute Prüfung und Freigabe durch Betreiber erforderlich.
3. **Abbruch/Widerruf bei laufendem Aufruf:** Betreiber deaktiviert den Server → `McpManager.stop_server` beendet Verbindung und Host → laufender `call_tool` wird abgebrochen, spätes Ergebnis verworfen → Dispatcher liefert dem Modell ein Abbruchergebnis → keine Wiederholung.
4. **Neustart:** Gateway startet neu → `generation_id` wechselt → `mcp_host_state` wird neu ermittelt (keine übernommenen Verbindungen) → `desired_enabled`-Profile werden nach Secret- und Isolationsprüfung wieder bereit, andernfalls `blocked` mit Fehlercode → Pause-Zustand bleibt unberührt.
5. **Hauptpfad GitHub lesend:** `/github use owner/repo` → `GitHubManager.execute` mit lesender Aktion → Allowlist- und Bindungsprüfung → `NativeMapping` → REST-Gegenstelle → `confirmed` mit Link/Status.
6. **GitHub schreibend mit unklarem Resultat:** Freigegebener `pr.create` → Request gesendet, Antwort verloren → `outcome="unclear"` → einziger Folgepfad `reconcile(idempotency_key)` fragt den Status ab → bei bestätigter Erstellung Ausgabe des bestätigten Links, bei unbestätigtem Zustand sichtbar „ungeklärt“ → **kein** zweiter PR-Erstellungsaufruf.
7. **GitHub verbotene Aktion:** Modell versucht Commit auf `main` → `GitHubManager.execute` prüft `FORBIDDEN_ACTIONS`/Branch-Schutz vor dem Mapping → `github_branch_protected` → null Netzwerkaufrufe → Modell erhält Tool-Fehler mit Grund.
8. **Katalog-Reload:** Betreiber ruft `/reload mcp` (oder `/reload-mcp` bzw. `/mcp reload <Server>`) auf → `commands/dispatcher.py` → `McpManager.reload_catalog` → `McpHost.list_tools` über den persistenten Worker-Kanal → Abgleich gegen `mcp_tool_contracts` → `CatalogDiff` mit `added`/`changed`/`removed` wird zur Prüfung vorgelegt; neue und geänderte Tools bleiben `approved=0` und erscheinen nicht in `effective_tools`, bis der Betreiber sie einzeln freigibt.

## 10. High-Throughput-Teststrategie

- **Gebündelte Änderungen:** Config-Schema, Migration und Protokollschicht werden als zusammenhängender Satz gelesen und in einem Durchgang umgesetzt; mechanische Registrierungen (Command-Einträge, i18n-Schlüssel) in einem reproduzierbaren Durchgang mit Diff-Kontrolle.
- **Gezielte Paketprüfungen:** Pro Arbeitspaket genau die in seiner Checkliste genannten Testdateien; keine projektweiten Läufe zwischen Einzeländerungen; Ruff/Typprüfer nur auf betroffene Pfade.
- **Abschlusslauf pro PR:** vollständige Typprüfung, Offline-Suite (`-m "not live"`) und Replay gemäß `BUILD_PLAN.md` „Prüfungen und Rückweg je PR“; Live-Tests (`tests/live/test_mcp_live.py`, `tests/live/test_github_live.py`) nur explizit opt-in mit `BLOODCLAW_TEST_*`-Credentials und dedizierten Testkonten, nie in CI.
- **Echte SQLite-Nutzung:** Alle Migrations-, Vertrags- und Manager-Tests laufen gegen echte SQLite-Dateien (WAL), nie gegen Mocks; Unterbruchs- und Neustartfälle werden mit echten Dateioperationen getestet.
- **Injizierte Zeit/Zufall/Provider:** Uhren, Backoff-Zufall, DNS-Antworten, TLS-Material und HTTP-/MCP-Gegenstellen sind über `tests/support/` injizierbar; Cancel-, Timeout- und Spätantwort-Fälle sind Pflichtbestandteil jeder Transport-Testdatei.

## 11. User-Boundary-Matrix

| Nutzeraktion | Äußerste Grenze | Umgebung/Viewport | Erwartung | Erforderlicher Beweis |
|---|---|---|---|---|
| MCP-Profil in TUI anlegen, testen, zuweisen, ändern, entfernen | Textual-Renderer + `McpManager` | TUI 80×24 | Alle fünf Bedienschritte tastaturbedienbar; Details auf eigener Seite; neue Profile deaktiviert | `tests/system/test_mcp_manager_tui.py` (80×24-Lauf) |
| Derselbe Ablauf in TUI | Textual-Renderer + `McpManager` | TUI 120×40 | Identische Revision wie bei 80×24 nachweisbar | `tests/system/test_mcp_manager_tui.py` (120×40-Lauf) + Revisionsvergleich |
| MCP-Profil in Web-UI verwalten | HTTPS-Endpunkt + CSRF/Origin/Rolle | Browser 390 px | Formular bedienbar; schreibende Aktionen nur mit Token und Operator-Rolle | `tests/manual/mcp_manager_viewport_protokoll.md` + `tests/system/test_mcp_manager_web.py` |
| MCP-Profil in Web-UI verwalten | HTTPS-Endpunkt + CSRF/Origin/Rolle | Browser 1280 px | Wie 390 px; zweite Oberfläche zeigt dieselbe Revision | Protokoll + `test_mcp_manager_web.py` |
| Schreibender Web-Request ohne/mit ungültigem CSRF-Token | Web-Server | HTTP-Client | 403 `csrf_token_invalid`, kein Zustandsunterschied | `tests/system/test_mcp_manager_web.py` (Vorher/Nachher-Vergleich) |
| `/mcp list` im autorisierten privaten Kanalchat | Kanaladapter + Command-Dispatcher | simulierter Kanal (Phase 6/7) | Nur gefilterte Leseübersicht; keine Verwaltung | Integrationstest der Kanalphase + `tests/component/test_commands_models.py` |
| Tool-Freigabe für neues MCP-Tool | Approval-Frontdoor (Phase 3) | TUI/Kanal | Freigabe an Schema-Hash und Revision gebunden; Schemawechsel invalidiert | `tests/component/test_mcp_manager.py` + Approval-Integrationstest |
| Modellaufruf `<server>__<tool>` | Tool-Dispatcher + MCP-Host | Integration | Nur effektive Tools sichtbar; unbekannte/denied Namen schlagen fehl | `tests/integration/test_mcp_dispatch.py` |
| Subagent mit autoritätsnahem Server im Elternkontext | Subagentengrenze (Phase 9) | Integration | Autoritätsnahe Tools fehlen im Kind strukturell | `tests/integration/test_mcp_subagent_inheritance.py` |
| GitHub-Schreibaktion (z. B. `pr.create`) | `GitHubManager` + Approval + REST/MCP-Weg | Integration | Einzelfreigabe gebunden an Repo/Ziel/Inhalt/Head-SHA; unklares Resultat → nur Abgleich | `tests/component/test_github_contract.py`, `tests/component/test_github_rest.py`, `tests/integration/test_github_action_paths.py` |
| Direkter Commit auf Default-Branch / Force-Push / Merge ohne Auftrag | `GitHubManager` | Integration | Strukturelle Ablehnung vor Netzwerk | `tests/component/test_github_contract.py` |
| Widerruf einer GitHub-Verbindung bei offenem Aufruf | `GitHubManager` + Host | Integration | Sofortige Sperre; laufender Aufruf wird nicht fortgesetzt; kein Reconnect | `tests/component/test_github_contract.py` (Widerrufsfall) |

## 12. Definition of Done und sitzungsübergreifende Checkliste

**Definition of Done (Phase 13):** Alle Arbeitspakete AP-13.1 bis AP-13.10 sind umgesetzt, produktiv verdrahtet und an der jeweils äußersten Grenze nachgewiesen; Migration 16 ist an einer Kopie mit Neustart geprobt; die Abnahmepunkte aus `BUILD_PLAN.md` Etappe 13 („In beiden Oberflächen einen Server ändern und deaktivieren. Unbekannte Tools bleiben gesperrt. Autoritätsnahe Server fehlen im Subagenten. Gleiche GitHub-Aktion über beide Zugänge mit identischer Policy testen. Bei unklarem Schreibresultat keine automatische Wiederholung.“) sind mit benannten Tests belegt; die `DESIGN.md` §14-Zeilen „MCP-Manager“ und „GitHub“ sind in der Abnahmematrix aus Phase 16 mit Ist-Werten hinterlegt; Dokumentation ist synchronisiert.

**Sitzungsübergreifende Checkliste:**

- [ ] AP-13.1 Config-Schema und Befehlsregistrierung — Revision: ____ Ergebnis: ____
- [ ] AP-13.2 Migration 16 — Revision: ____ Ergebnis: ____
- [ ] AP-13.3 Protokollschicht 2026-07-28 — Revision: ____ Ergebnis: ____
- [ ] AP-13.4 stdio-Transport — Revision: ____ Ergebnis: ____
- [ ] AP-13.5 HTTP-Transport — Revision: ____ Ergebnis: ____
- [ ] AP-13.6 Host und Manager — Revision: ____ Ergebnis: ____
- [ ] AP-13.7 Dispatcher-/Subagenten-Verdrahtung — Revision: ____ Ergebnis: ____
- [ ] AP-13.8 GitHub-Vertrag und Manager — Revision: ____ Ergebnis: ____
- [ ] AP-13.9 Native REST — Revision: ____ Ergebnis: ____
- [ ] AP-13.10 Oberflächen, Viewport, CSRF — Revision: ____ Ergebnis: ____
- [ ] `BUILD_PLAN.md`-Abnahme Etappe 13 vollständig belegt — Revision: ____ Ergebnis: ____
- [ ] Offene Fremdnachweise: Live-Tests MCP/GitHub (opt-in) — Status: ____ Blocker: ____
- [ ] Doku-Abgleich durchgeführt (Abschnitt 13) — Revision: ____ Ergebnis: ____

## 13. Rollback, Dokumentationsabgleich und Handoff

**Rollback (konkret):** Ohne Schemaänderung (AP-13.1, AP-13.3–AP-13.10 ohne Migrationsanteil): Revert des betreffenden PR; Config-Sektionen `mcp`/`github` bleiben als ungenutzte, validierte Daten bestehen und richten keinen Schaden an, da Default „aus“. Mit Migration 16: keine automatische Rückmigration; Schreibzugriffe stoppen, Bestand samt WAL sichern, letzte kompatible Version (Schema 15) mit verifizierter Sicherung isoliert starten; die vier neuen Tabellen bleiben in der Sicherungskopie erhalten. Bereits erteilte Tool-Freigaben und GitHub-Aktionsbindungen werden durch das Zurückrollen auf Schema 15 nicht reaktiviert, da die alte Version die Tabellen nicht auswertet; bei erneutem Vorwärtsgehen auf 16 gilt der Revisionsabgleich (geänderte Profile invalidieren Freigaben ohnehin). Ungeklärte externe Nebenwirkungen (bereits gesendete GitHub-Schreibaufrufe) werden nicht zurückgedreht, sondern über `reconcile` abgeglichen.

**Dokumentationsabgleich (verpflichtend im ersten Implementierungspaket):**

1. `ARCHITECTURE.md` §12.1.1 Profilschema um das Feld `authority_sensitive` (Default `true`) ergänzen — Planungsentscheidung PE-13-3.
2. `ARCHITECTURE.md` §12.1.1 Protokollabsatz um die Festlegung „Schema-Hash = SHA-256 über kanonisches JSON“ ergänzen — PE-13-4.
3. `ARCHITECTURE.md` §12.1.2 um die verbindliche Aktionsenum-Referenz (`extensions/github/contract.py` als kanonische Liste) ergänzen — PE-13-5.
4. `ARCHITECTURE.md` §14 und `DESIGN.md` §13 um den Migrationsregister-Host (PE-13-1: ausschließlich `MIGRATIONS: list[str]` in `storage/migrations.py`, Ausführung über `apply_migrations` aus Phase 2) und die optionale Abhängigkeitgruppe `mcp` (PE-13-2) ergänzen.
5. `ARCHITECTURE.md` §4 (Tabelle „MCP-/Plugin-Host“) und §12.1.1 um den generischen persistenten Worker-Kanal aus `worker/protocol.py`/`worker/isolation.py` (PE-13-8) sowie um den `context`-Parameter von `effective_tools` (Abschnitt 6.3) ergänzen; die HTTP-Zielprüfung ist dort auf `TargetChecker` aus `policy/network.py` zu verweisen.
6. `DESIGN.md` §14 bleibt unverändert; die Nachweisführung erfolgt in der Matrix aus Phase 16.
7. `COMMANDS.md` ist durch die Registrierung aus AP-13.1 bereits Soll (inklusive `/mcp reload [Server]`, `/reload mcp`, `/reload-mcp`); Abweichungen beim Implementieren sind mit `COMMANDS.md` abzugleichen.
8. `BUILD_PLAN.md` bleibt in diesem und allen zukünftigen Implementierungs-PRs unverändert und wird ausschließlich als Abnahmequelle zitiert; Fortschritt wird nur in den first_build-Checklisten (Abschnitt 12) und den PR-Nachweisen geführt.

**Handoff (verpflichtender Abschlussbericht gemäß `AGENTS.md` Regel 20):** geänderte Dateien (gegen Abschnitt 5 prüfen), tatsächlich ausgeführte Befehle mit Ergebnissen (aus den Fortschrittschecklisten), Verhalten an den User-Boundaries (Abschnitt 11), Risiken und Nebenwirkungen (insbesondere externe GitHub-Wirkungen und laufende MCP-Verbindungen), Rollback-Pfad (oben), offene Punkte und Blocker (insbesondere fehlende Live-/Kiri-Nachweise, die in Phase 16 als blockierend geführt werden). Keine Behauptung „fertig“ oder „getestet“ ohne Evidenz.

---

**Bewusste Planungsentscheidungen dieser Phase (mit Doku-Abgleich):**

- **PE-13-1:** Migrationsregister-Hostmodul ist verbindlich `storage/migrations.py` mit `MIGRATIONS: list[str]` (ADD-Owner Phase 2, dort PE-2-1); `storage/worker.py` importiert ausschließlich dieses Register. Die Ausführung läuft über `apply_migrations` aus Phase 2: jede Version mit `BEGIN IMMEDIATE`, DDL und `schema_version`-Update in einem `executescript`, `COMMIT`; bei Fehler `ROLLBACK`. Phase 13 erweitert ausschließlich dieses eine Register — keine `_MIGRATIONS`-, `MIGRATION_x_SQL`- oder sonstige Alternativablage.
- **PE-13-2:** Streamable HTTP nutzt `httpx` als explizite optionale Abhängigkeitgruppe `mcp` in `pyproject.toml`/`uv.lock`; ohne installierte Gruppe wird ein konfiguriertes HTTP-Profil fail closed abgelehnt (`mcp_transport_blocked`), stdio bleibt mit Stdlib betriebbar.
- **PE-13-3:** `authority_sensitive: bool = True` je MCP-Profil steuert die Subagenten-Vererbungssperre; Default fail closed, nur explizit `false` für nachweislich nicht-authoritätsnahe Server.
- **PE-13-4:** Schema-Hash = SHA-256 über `json.dumps(schema, sort_keys=True, separators=(",", ":"))`; Freigaben binden an `(server_id, profile_revision, tool_name, schema_hash)`.
- **PE-13-5:** Der typisierte GitHub-Aktionsvertrag (`GitHubAction`-Enum in `extensions/github/contract.py`) ist die kanonische Aktionsliste; native REST und MCP mappen darauf, nicht abbildbare Aktionen sind gesperrt.
- **PE-13-6:** Bei unklarem Schreibresultat ist `reconcile(idempotency_key)` (Statusabgleich über die ursprüngliche Auftragskennung) der einzige Folgepfad; ein Retry ist strukturell ausgeschlossen.
- **PE-13-7:** Viewport-Nachweise: Textual 80×24/120×40 automatisiert über `Pilot.run_test(size=...)`; Browser 390/1280 px als manuelles Protokoll mit semantischer Renderer-Evidenz (datenschutzsicher, keine Screenshots mit personenbezogenen Daten).
- **PE-13-8:** Genau ein generischer persistenter Worker-Kanal (Vertrag `PersistentWorkerChannel`/`WorkerChannelConfig` in `worker/protocol.py`, Implementierung in `worker/isolation.py`, beide MODIFY auf ADD-Owner Phase 3) mit `start`/`write`/`read`/`close`, Ready-Signal, Timeout/Cancel und Memory-Limit (Abschnitt 6.7). Die Ownership des Kanals (Vertrag und Implementierung) liegt bei Phase 13; MCP stdio nutzt ihn ab Phase 13, der Plugin-Host aus Phase 14 verwendet denselben Kanal unverändert unter Phase-13-Ownership; ein one-shot-`IsolatedWorker.execute` ist kein Ersatz und Phase 14 führt keinen zweiten Kanal ein.
