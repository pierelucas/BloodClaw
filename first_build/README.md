# BloodClaw · first_build Masterplan

## 1. Zweck und Verbindlichkeit

Dieser Ordner enthält den ausführbaren Implementierungsplan für BloodClaw. [../BUILD_PLAN.md](../BUILD_PLAN.md) bleibt unverändert die übergeordnete Roadmap und historische Planungsdokumentation. Die Dateien `phase-01-*.md` bis `phase-16-*.md` präzisieren jede Etappe so, dass eine Coding-Session ohne erneute Architekturinterpretation arbeiten kann.

Es gilt die Projekthierarchie: `AGENTS.md` vor `ARCHITECTURE.md` vor `DESIGN.md`; `COMMANDS.md` konkretisiert die Bedienung nach `DESIGN.md` §12. Dieser Masterplan löst ausdrücklich benannte Unbestimmtheiten als Planungsentscheidungen. Eine Planungsentscheidung, die Spezifikationstext ändert oder ergänzt, muss im ersten Implementierungspaket der betroffenen Phase in `ARCHITECTURE.md` und `DESIGN.md` synchronisiert werden. Sicherheitsanforderungen dürfen dabei nicht abgeschwächt werden.

**Planungsbasis:** Commit `bd8eaed` (`main` und Branch `docs/first-build-plan`). Der Ist-Stand wurde durch vollständiges Lesen der Spezifikation, des Build-Plans, der versionierten Quelldateien und Tests sowie durch vier unabhängige Inventuren geprüft. `BUILD_PLAN.md` nennt mit `ab816c7` eine ältere historische Planungsbasis; für `first_build` ist ausschließlich der tatsächlich geprüfte Stand `bd8eaed` maßgeblich. Die Roadmap bleibt unverändert, Statusabweichungen werden in diesen Phasenplänen und ihren Checklisten statt durch Umschreiben der Roadmap geführt.

**Nicht verbindliche Baseline:** Die beim Planen vorhandenen unversionierten Dateien unter `src/bloodclaw/channels/`, `dreaming/`, `extensions/`, `jobs/`, `learning/`, `memory/` und `web/` sind keine freigegebene Ausgangsbasis. Sie dürfen nicht still übernommen, überschrieben oder als Nachweis gezählt werden. Fremde uncommittete Änderungen bleiben stets unangetastet. **Verbindliches Zielpfad-Gate:** Prüft ein Arbeitspaket vor dem Anlegen einen unversionierten Bestand am Zielpfad, bricht es mit `unversioned_target_conflict` ab und schreibt nichts. Der Eigentümer muss diesen Bestand selbst sichern/entfernen oder ausdrücklich eine Übernahme freigeben. Erst ein dokumentierter Übernahme-Review gegen den Phasenplan, mit Diff, vollständiger Verdrahtung und Tests, verwandelt das Paket in ein `MODIFY`; bis dahin bleibt die Aktion `ADD` blockiert.

**Review auf `d5a5de3`.** Der [Teilplan für Installation, Updates und Doctor](tooling.md) gehört zur Betriebsfreigabe. Die unten reservierten Versionen 5–19 sind noch nicht im v4-Code ausgeliefert. Bei bereits migrierten Zwischenständen eine eigene vorwärts gerichtete Migration planen, niemals historische Einträge nachträglich anwenden.

**Verbindlicher Abgleich** — [Spezifikation, Phasen und tatsächlicher Code](coverage.md) ordnet die zusätzlichen Anforderungen den bestehenden Paketen zu. W, M, C, L, P und S gehören zur jeweiligen Definition of Done. Die Vollständigkeit einer Phase setzt die dort aufgeführten Nachweise voraus. Die 71 Abnahmepunkte ersetzen keine fehlenden Einzeltests.

## 2. Ausgangslage und Statuskorrektur

Die Roadmap markiert Etappen 1–5 als abgeschlossen. Die Codeinventur bestätigt vorhandene Module und deren isolierte Komponententests, aber nicht sämtliche der Roadmap behaupteten End-to-End-Eigenschaften. Die Phasenpläne behandeln daher Bestand und Restumfang getrennt.

| Phase | Vorhandener Beleg | Verbindliche Konsequenz |
|---|---|---|
| 1 | Turn, Replay, CLI, drei Fixtures, 31 Komponententests | Bestand behalten; Deadline-/Abbruchfehler und Paketgrenzen in Phase 1 schließen |
| 2 | Config, SQLite v4, Bootstrap, 38 Komponententests | Principal, Queue, Recovery, read-only Diagnose und kanonische Pause vervollständigen |
| 3 | Policy, Dispatcher, Worker, 44 Komponententests | Produktiv verdrahten; echte OS-Isolation, Approval-Timeout, OTP und Receipts vervollständigen |
| 4 | Budget und Router, 19 Komponententests | Secret-Factory, konkreten Streaming-Adapter, atomare Reservierung und Observability verdrahten |
| 5 | Command-Registry und Modellkatalog, 19 Komponententests | Nur Kern vorhanden; Textual-TUI, Handler, i18n und Provider-Integration sind Pflichtrestumfang |
| 6–16 | Roadmap offen; teilweise unversionierte In-Memory-Entwürfe | Vollständig nach den Phasenplänen implementieren und an echten Grenzen nachweisen |

Eine Phase gilt erst als abgeschlossen, wenn alle ihre Arbeitspakete, Negativtests, User-Boundary-Nachweise und Dokumentationsabgleiche vorliegen. Isolierte Unit- oder Komponententests allein genügen nicht.

## 3. Integrationsreihenfolge und Parallelität

Die verbindliche Integrationsreihenfolge ist **1 → 2 → 3 → 4 → 5 → 6 → 7 → 8 → 9 → 10 → 11 → 12 → 13 → 14 → 15 → 16**. Sie erfüllt alle Abhängigkeiten der Roadmap und beseitigt ungeklärte Schema- und Abnahmereihenfolgen.

- Innerhalb einer Phase dürfen Arbeitspakete parallel laufen, wenn sie disjunkte Dateien besitzen, keine gemeinsame SQLite-Migration verwenden und ihre Schnittstellen vorher eingefroren sind.
- Änderungen an `storage/worker.py`, dem Migrationsregister, `commands/registry.py`, `gateway/bootstrap.py` oder gemeinsamen Protokollen werden vor den abhängigen Adapter-Paketen gemergt.
- Eine Phase mit reservierter höherer Gateway-Migration darf nicht vor einer Phase mit niedrigerer Migration integriert werden. Nicht schemarelevante Arbeit darf vorgezogen werden, ihr Merge wartet jedoch auf die Reihenfolge.
- Pro Aufgabe gilt `CONTRIBUTING.md`: eigener Branch, bei parallelen Sessions eigener Worktree, kein direkter Push nach `main`, kein eigenmächtiger Merge oder Release.
- Pro PR wird genau ein zusammenhängender Ablauf samt Fehlerpfad, Tests, Verdrahtung und Dokumentation geliefert.

### 3.1 Ausführung und Nachweise

- [High-Throughput Mode 3.0](../AGENTS.md#high-throughput-mode) gilt für alle Phasen. Der Lead friert Schnittstellen und Dateizuständigkeiten ein. Implementierung und QA können danach getrennt arbeiten. Ein unabhängiger Review bewertet den integrierten Stand. Gemeinsame Migrationen, Protokolle und Testressourcen bleiben serialisiert.
- Einstieg mit `python3 tools/dev.py status`, `next` und `context <AP-ID>` gemäß [DevTools](../tools/README.md). Die generierte `CONTEXT_MAP.json` dient Werkzeugen und gehört nicht vollständig in den Prompt. Ergänzend [Projektstand](../PROJECT_STATE.md) und [Entscheidungsindex](../DECISIONS.md). Abschnitt 12 jeder Phase bleibt für die Checklisten maßgeblich. Nach Änderungen alle drei Indizes mit `python3 .github/scripts/context.py --write` aktualisieren. Die Zähler belegen keine Abnahme.
- Reguläre Offline-Prüfungen laufen in GitHub Actions. Für Prüfungen außerhalb der CI gilt die [Wahl der Testumgebung](../CONTRIBUTING.md#test-location). Vor dem ersten Lauf die Profile für Builds, Tests und Entwicklungsserver erklären. `local.md` (auch `lokal.md`) gilt direkt auf dem Zielsystem, `remote.md` für SSH. Ein einzelnes Profil lesen. Bei mehreren vor dem Lesen nach der Auswahl fragen und nur die gewählte Datei lesen. Fehlen alle Profile, zuerst fragen, ob für dieses Paket lokal getestet werden darf. Ohne Zustimmung bleibt die Prüfung offen. Eine reine Durchsicht löst keinen Testlauf aus.
- Je Paket gezielt prüfen und den vollständigen Lauf je integrierter Revision bündeln. Laufzeit, Wartezeit, Reparaturversuche und Nachweisgrenze getrennt erfassen. Gleiche Pakete mit gleichem Prüfumfang und Cache-Zustand vergleichen. Zeitgewinn erst nach Messung ausweisen.
- Frühere Hostangaben und Freigaben sind historische Nachweise. Für neue Ziele gelten eine eigene Inventur und neue Freigaben. Der Umzug ändert weder die Abhängigkeitskette noch die offenen Nachweise von AP-2.6B.

## 4. Verbindliche Zielstruktur

Die Phasenpläne präzisieren Dateien innerhalb dieser Struktur. Es werden keine parallelen Top-Level-Pakete oder alternativen Dispatch-, Policy-, Job- oder Speicherimplementierungen eingeführt.

```text
src/bloodclaw/
├── cli.py
├── i18n/
│   ├── catalog.py
│   └── locales/de.ftl
├── core/
│   ├── turn.py
│   ├── agent.py
│   ├── context.py
│   └── thinking.py
├── config/
│   ├── loader.py
│   ├── schema.py
│   └── validation.py
├── gateway/
│   ├── bootstrap.py
│   ├── server.py
│   ├── identity.py
│   ├── queue.py
│   ├── secrets.py
│   ├── rpc.py
│   └── preemption.py
├── storage/
│   ├── worker.py
│   ├── migrations.py
│   ├── router.py
│   ├── revocations.py
│   └── backup.py
├── policy/
│   ├── engine.py
│   ├── approvals.py
│   ├── otp.py
│   ├── injection.py
│   ├── leaks.py
│   ├── receipts.py
│   └── network.py
├── worker/
│   ├── isolation.py
│   ├── protocol.py
│   ├── sandbox.py
│   ├── resources.py
│   └── documents.py
├── tools/
│   ├── dispatcher.py
│   ├── registry.py
│   ├── runtime_info.py
│   └── files.py
├── usage/
│   ├── budget.py
│   ├── ledger.py
│   ├── observability.py
│   └── otlp.py
├── providers/
│   ├── router.py
│   ├── adapter.py
│   ├── http.py
│   ├── local.py
│   ├── artifacts.py
│   ├── decision.py
│   ├── embedding.py
│   ├── stt.py
│   └── tts.py
├── models/
│   ├── catalog.py
│   └── routes.py
├── commands/
│   ├── registry.py
│   ├── parser.py
│   └── dispatcher.py
├── tui/
│   ├── app.py
│   ├── chat.py
│   ├── status.py
│   ├── settings.py
│   └── widgets.py
├── channels/
│   ├── contract.py
│   ├── identity.py
│   ├── outbox.py
│   ├── telegram.py
│   ├── signal.py
│   ├── whatsapp.py
│   ├── slack.py
│   ├── discord.py
│   ├── xmpp.py
│   ├── matrix.py
│   ├── threema.py
│   └── email.py
├── web/
│   ├── server.py
│   ├── auth.py
│   ├── search.py
│   ├── fetch.py
│   ├── browser.py
│   └── ssh.py
├── memory/
│   ├── engine.py
│   ├── tiers.py
│   ├── store.py
│   ├── recall.py
│   ├── history.py
│   ├── compaction.py
│   ├── forget.py
│   ├── knowledge.py
│   └── session_search.py
├── skills/
│   ├── engine.py
│   ├── frontmatter.py
│   ├── validation.py
│   ├── versions.py
│   ├── drafts.py
│   ├── scripts.py
│   └── curator.py
├── jobs/
│   ├── control_plane.py
│   ├── lifecycle.py
│   ├── cron.py
│   ├── heartbeat.py
│   ├── sop.py
│   ├── delegation.py
│   ├── goals.py
│   └── recovery.py
├── learning/
│   ├── evidence.py
│   ├── pipeline.py
│   ├── jobs.py
│   ├── adapters.py
│   └── budget.py
├── dreaming/
│   ├── idle.py
│   ├── night.py
│   ├── schedule.py
│   ├── ranking.py
│   └── diary.py
├── extensions/
│   ├── mcp/
│   │   ├── host.py
│   │   ├── manager.py
│   │   ├── protocol.py
│   │   ├── stdio.py
│   │   └── http.py
│   ├── github/
│   │   ├── adapter.py
│   │   ├── contract.py
│   │   └── rest.py
│   └── plugins/
│       ├── manifest.py
│       ├── host.py
│       ├── registry.py
│       ├── loader.py
│       ├── development.py
│       └── proposals.py
├── ops/
│   ├── install.py
│   ├── release.py
│   ├── maintenance.py
│   ├── onboard.py
│   ├── service.py
│   ├── health.py
│   ├── doctor.py
│   ├── backup.py
│   ├── restore.py
│   └── update.py
└── eval/
    ├── replay.py
    ├── fixtures.py
    └── default_suite/
        ├── 01_runtime_info.json
        ├── 02_locked_tool.json
        └── 03_two_tool_calls.json

tests/
├── unit/
├── component/
├── integration/
├── system/
├── live/
├── manual/
├── support/
└── fixtures/traces/

deploy/
├── native/
│   ├── bloodclaw-gateway.service
│   └── bloodclaw-worker.service
└── kiri/
    ├── gateway.container
    ├── worker.container
    └── bloodclaw.compose.yaml
```

Optionale Modelllaufzeiten, Kanal-SDKs, Browser-, Dokument- und MCP-Abhängigkeiten werden nur in der Phase und als explizite Abhängigkeitgruppe hinzugefügt, die sie benötigt. `uv.lock` wird im selben Paket aktualisiert. Keine spontane Paketinstallation zur Laufzeit.

## 5. Datenbesitz und Store-Topologie

| Fakt | Kanonischer Besitzer und Ort | Abgeleitete Sichten |
|---|---|---|
| Konfiguration und Live-Policy | Typisierte Config über `config/schema.py`, atomar owner-only | UI, Schema-Doku, validierte Laufzeitsichten |
| Pause | `gateway_state` in `gateway.sqlite` | CLI/TUI/Web-Status; Legacy-Config nur einmalige Migration |
| Sessions, Nachrichten, Principals, Queues | Serialisierter Gateway-Store in `gateway.sqlite` | FTS, Session Search, UI-History |
| Memory-Inhalte | `USER.md`, `MEMORY.md`, `memory/YYYY-MM-DD.md` | Prompt-Snapshot, FTS-/Vektorindex, Recall-Ranking |
| Skill-Inhalte | `skills/<slug>/` und `skills/.archive/<slug>/` | Skill-Index, Diff-Ansichten, Prompt |
| Skill-Metadaten und Versionszeiger | `gateway.sqlite` | Curator-/TUI-Ansichten |
| Cron | `cron/jobs.db`, Owner `jobs/cron.py` | Jobübersicht, Heartbeat-Ansicht |
| SOP-Läufe | `sop/runs.db`, Owner `jobs/sop.py` | SOP-Status und Diagnose |
| Delegation, Subagenten, Goals | Control-Plane-Taskzeilen in `gateway.sqlite` | Task-/Goal-Ansichten; Ergebnisartefakte mit SHA-256 |
| Evidenz und Lernjobs | `gateway.sqlite`, Owner `learning/` | Lern- und Jobstatus |
| Idle-/Night-Checkpoints | `gateway.sqlite`, Owner `dreaming/` | Dreaming-Ansicht; `DREAMS.md` ist nur Diary |
| Kostenfakten | Append-only `costs.jsonl` | Budgets, Goal-Restbudget, Kostenansichten |
| Aktive Budgetreservierungen | Kurzlebige Zeilen in `gateway.sqlite` | Nach Reconcile entfernt; keine zweite Kostensumme |
| Secret-Werte | Ausschließlich gebundener Secret-Store | Nur Metadaten in `gateway.sqlite` |
| Lösch- und Widerrufsstand | Ausschließlich `RevocationService` in `storage/revocations.py` und die geschützte `protection/revocations.sqlite` außerhalb der Daten-/Restore-Wurzel; nur mit Length-Prefix gehashte Subjektreferenzen | Restore-Gate, `forget`, Approvals, Secrets, Pairing und SSH; `memory_tombstones` in `gateway.sqlite` ist verboten; niemals aus altem Backup reaktiviert |
| Plugin-Vorschläge | `gateway.sqlite` nach Migration aus dem Bestandsstore | `PLUGIN_PROPOSALS.md` ist ausschließlich eine Schreibsicht |
| Plugin-Paketdateien | Unveränderliche Generationsverzeichnisse außerhalb des Watch-Ordners | Toolregister und Skill-Index aus derselben Generation |
| Diagnoseereignisse | JSONL Schema Version 2, optional OTLP | Logs-UI; niemals Memory oder transaktionales Audit |

`storage/worker.py` stellt ab Phase 2 mit `Storage` den einen serialisierten Worker für `gateway.sqlite` bereit; alle öffentlichen Storage-Methoden laufen über denselben Worker und dieselbe Verbindung. `storage/router.py` wird in Phase 9 hinzugefügt und erweitert **diesen vorhandenen Worker** um `cron/jobs.db` und `sop/runs.db`, ohne einen zweiten Writer-Thread oder Schreibpfad einzuführen. Die drei physischen Datenbanken besitzen eigene versionierte Migrationen. Niemals Locks über Modell-, Netzwerk- oder Approval-Aufrufe halten.

## 6. Reserviertes Migrationsregister

Die genauen DDL-Statements und Rückwege stehen in der jeweiligen Phasendatei. Versionen sind reserviert und dürfen nicht umnummeriert werden, nachdem sie integriert wurden.

| Gateway-Version | Phase | Verbindlicher Umfang |
|---|---:|---|
| 4 | Bestand | `gateway_state`, `sessions`, `messages`, `messages_fts` |
| 5 | 2 | Principals, Session-/Turn-Metadaten, Queue, Boot-/Recovery-Zustand, Legacy-Pause-Migration |
| 6 | 3 | Approval Requests/Decisions, OTP, Policy-Revisionen |
| 7 | 4 | Secret-Metadaten, USD-/Token-Usage-Reservierungen mit `reservation_id`/`reference`, Provider-Versuchsattribution mit Attempt-/Reservierungsverknüpfung |
| 8 | 5 | Session-Overrides für Modell, Thinking, Uncensored und Suche |
| 9 | 6 | Channel Accounts/Cursors, Outbox, Pairing, Media, Kanal-Approval-Bindungen, komponierter Dedup-Schlüssel |
| 10 | 7 | E-Mail-UID/Zuordnung/Quarantäne/Entwürfe und kanal-spezifische Zustellregeln |
| 11 | 8 | Memory-Metadaten/Recall/Staged Writes/Preimages, Skills/Versionen/Drafts/Curator, Knowledge Graph; Tombstones ausschließlich im separaten Schutzregister aus Phase 3 |
| 12 | 9 | Control-Plane-Tasks, Goal-Extensions und Goal-/Task-Attribution an `usage_reservations`; zusätzlich erste Migrationen in `cron/jobs.db` und `sop/runs.db` |
| 13 | 10 | Evidence, Learning Jobs, Job-Cursor und Budget-Reservierungsreferenzen |
| 14 | 11 | Idle-/Night-State, Units, Kandidaten und Nachtplanung; verwendet Memory-Preimages aus Phase 8 |
| 15 | 12 | SSH-Geräte-Laufzeitzustand, Datei-Checkpoints, Browser-Scopes; Web-Session-Overrides bleiben ausschließlich in Migration 8 |
| 16 | 13 | Geprüfte MCP-Toolverträge/Hostzustand und GitHub-Aktionsbindungen |
| 17 | 14 | Plugin-Pakete, unveränderliche Generationsverweise und Aktivierungsnachweise |
| 18 | 15 | Migrierte Plugin-Proposals, Proposal Epoch und Entwicklungsfreigaben |
| 19 | 16 | Backup-/Restore-Manifeste und Wiederherstellungsentscheidungen |

Jede Migration läuft gegen eine echte SQLite-Datenbank, ist vorwärts versioniert, unterbricht sicher und wird an einer Kopie mit anschließendem Neustart geprobt. Alle Register (`MIGRATIONS`, `MIGRATIONS_CRON`, `MIGRATIONS_SOP`, `REVOCATION_MIGRATIONS`) liegen ausschließlich in `storage/migrations.py` und verwenden das `apply_migrations` aus Phase 2: pro Version ein `executescript` mit `BEGIN IMMEDIATE`, DDL, `schema_version`-Update und `COMMIT`; bei Fehler Rollback und `migration_failed:<version>`. Keine top-level Transaktionskontrollen in Register-Einträgen und keine automatische Rückmigration. Vor destruktiven Tabellenumbauten werden Bestand samt WAL gesichert, neue Tabellen transaktional befüllt, FTS neu aufgebaut und Zeilenzahlen sowie Stichproben verglichen.

## 7. Verbindliche Querschnittsentscheidungen

Diese Entscheidungen sind für alle Phasenpläne bindend und verhindern widersprüchliche Implementierungen.

| Thema | Festgelegte Auflösung |
|---|---|
| Bestehender Code | Vorhandene öffentliche Typen werden erweitert oder alle Aufrufstellen gemeinsam migriert; keine parallelen Dubletten |
| In-Memory-Entwürfe | Sie erfüllen keine Persistenzanforderung und gelten nicht als Teilerfüllung |
| Web-Tools | `web.search.enabled=false` und `web.fetch.enabled=false`; bis zur Aktivierung zusätzlich `excluded_tools`; `readonly` hebt die Sperre nicht auf |
| Modellrollen | Acht Rollen einschließlich `fallback`; `fallback` ist die geordnete Ersatzliste von `primary`, kein zweites Standardmodell |
| Thinking | Vollständige Kette Inline → Session → Agent → Modell → global → Provider-Fallback |
| Anhänge | Gemeinsamer Vertrag und Basisextraktor in Phase 6; Phase 12 erweitert denselben `worker/documents.py`-Registry-Pfad |
| Subagenten bei MCP | Phase 9 ist wegen der Vererbungsabnahme verbindliche Voraussetzung von Phase 13 |
| CLI | Phase 16 ergänzt `install`, `onboard`, `service`, `health`, `doctor`, `backup`, `update`; alte `gateway`-Aufrufe bleiben Aliase auf denselben Handlern |
| Browser-Config | `browser.enabled=false`, `allowed_domains=[]`, `worker_profile`, `max_session_seconds=900`, `max_download_bytes=2097152` |
| SSH-Zeitwerte | Konfigurierbar unter `devices.ssh.timings` mit Defaults 5 min Idle, 30 s Keepalive, 15 s Connect, 2–300 s Backoff |
| Nachtfenster | `dreaming.night.window_start="03:00"`, `window_end="05:00"`, IANA-Zeitzone; Standardmodell `Utility` |
| Nacht-ID | Lokales Datum des Fensterbeginns als `YYYY-MM-DD`; pro validiertem Owner-/Agenten-Scope genau eine Zeile, beide Herbst-Folds teilen ID und Budget; CAS erlaubt höchstens einen Sweep |
| DST | Nicht existierende Startzeit wird übersprungen; verpasste Fenster werden nicht außerhalb des Fensters nachgeholt |
| Deep-Defaults | `min_score=0.60`, `min_recall_count=3`, `min_unique_queries=2`, `max_entry_loss_ratio=0.25`, `bootstrap_budget_chars=2200` |
| Idle-Limits | Hart maximal 2 Utility-Aufrufe, 4.000 Eingabe- und 800 Ausgabe-Tokens je Unit; 30 s weich/60 s hart |
| Review-Cursor | `messages.seq` ist Cursor; die Schwelle von 10 wird separat über `model_calls_since_review` gezählt |
| Idle-Auslöser | Deterministisch aus reviewfähigen, unreviewten Messages und Modellaufrufzähler; Evidenz steuert Lernjobs, nicht die Session-Review |
| Skill-Lifecycle | `draft`, `active`, `stale`, `archived`; `pinned` und `locked` sind SQLite-Spalten in `skill_meta`, keine zweiten Metadatendateien |
| Skill Diet | Berechtigungsprüfung täglich im Nachtfenster; übrige Curator-Läufe im 7-Tage-Intervall; zweiter Prüfaufruf mit `Utility` |
| Uhren | `Clock`/`SystemClock` aus Phase 1 ist monotonic und nur für Turn-Deadlines; `WallClock`/`SystemWallClock` aus Phase 3 liefert Unix-UTC-Sekunden für persistente Zeitstempel, Boot-/Lease-Felder und jedes Revocation-`now` (`created_at`/`expires_at`). Hintergrundpläne injizieren diese Uhr an jeder persistenten Zeitgrenze; nie still mischen |
| Preemption | `(generation_id, epoch)`; jede Nutzeraktivität erhöht Epoch, jeder Neustart ändert `generation_id`; späte alte Ergebnisse werden verworfen |
| Inkognito | Kein Summary-Compaction und kein Flush; nur flüchtiges Whole-Turn-Trimmen mit sichtbarem Hinweis |
| Recall-State | `recall_events` speichert Entry-, Scope- und Query-Hash statt Rohquery; Retention 90 Tage; Inkognito ausgeschlossen |
| Prospective Memory | Standing Intents sind Cron-Jobs der Art `standing_intent`; keine Duplikattabelle |
| Evidence | Autorisierte nicht-inkognito Aufgaben einschließlich Cron/Subagent können Evidenz erzeugen; Learning-/Dreaming-/Plugin-Eigenarbeit ist `learner_generated=true` und ausgeschlossen |
| Correction | Nur eine explizite autorisierte Nutzerkorrektur setzt `outcome=correction`; Modelltext setzt niemals `verified_success` |
| Proposal-Buch | Bestehender Store wird in Phase 15 in `gateway.sqlite` migriert; Markdown wird nie als Eingabe gelesen |
| Plugin-Budget | Proposal-Tokenlimit und Eigentümerbudget werden vor jedem Aufruf über dieselbe Usage-Reservierung geprüft und danach reconciled |
| Suche | `/search use` und `/search primary` sind Synonyme; Profilnamen sind validierte Lowercase-Slugs; Subkommandos sind case-insensitiv |
| Geräte und Secrets | Mutationen ausschließlich lokale Betreiber-TUI; die Web-UI erhält keine entsprechenden Schreibendpunkte |
| MCP-Version | Ausschließlich `2026-07-28`; andere Versionen werden vor Capability-Nutzung abgelehnt |
| Kiri-Freigabe | Statische Containerdateiprüfungen ersetzen keinen Laufzeitsnachweis; ohne echten Kiri-Wiederanlauf bleibt die Betriebsfreigabe blockiert |
| Schutzregister-Start | Frische Installation darf `protection/revocations.sqlite` anlegen; bei vorhandenem Gateway-Bestand und fehlender Datei blockiert `revocation_store_missing`, niemals still leer initialisieren |
| Owner-Scope | Ausschließlich `PrincipalRegistry.make_owner_scope(owner, agent)` = `v1:` + kompaktes JSON-Array; `validate_owner_scope` vor INSERT, keine Doppelpunkt-Verkettung |
| Modell-Turn | `router.for_turn(...)` liefert `BoundRouterAdapter` als einziges `model` für `run_turn`; kein äußerer `execute_with_attribution` um den Loop, Negativtest auf doppelte Modellaufrufe |
| Grant-Revocation | Plugin-Development-Grants verwenden ausschließlich `kind="grant"`, `subject_kind="plugin_development_grant"` und `subject_ref=grant_ref` aus Phase 15; Worker-Gate und Restore-Revalidierung verwenden denselben Hash-Raum, Memory-Kandidaten bleiben `kind="memory_source"` |
| Revocation-Reconciliation | Schutz-DB enthält keine Rohreferenzen; Start/Restore iteriert lokale Kandidaten und prüft jeden per `is_revoked` mit dessen `owner_scope` |
| Migrationsausführung | Zentral nur `storage/migrations.py` + `apply_migrations` aus Phase 2; `BEGIN IMMEDIATE` vor DDL/Versionsbuchung, Rollback bei Fehler |
| Pause | `gateway_state['paused']` plus monotone `pause_epoch`; Pause bricht aktive Turns über `TurnControlRegistry` ab und entwertet pending Approvals über `PauseHook`; Resume reaktiviert nichts |
| Queue-Eingang | Öffentlich nur `SessionScheduler.submit/next_action/complete`; Storage-Methoden sind Persistenzprimitive, kein zweiter Dispatch-Eingang |
| Turn-Persistenz | Einziger Owner `GatewayTurnRunner`; `Storage.record_turn(turn_id, session_id, messages, principal)` schreibt den ganzen Turn transaktional |
| Router | `StorageRouter.run_serial` delegiert an denselben Storage-Worker aus Phase 2; cron/sop-Connections nur in diesem Thread, `connection_thread_affine` sonst |
| Linux-Sandbox | Bubblewrap ist die verbindliche Grundisolation; Abweichung von ARCHITECTURE §3.6-`auto` ist ausdrücklich mit Verfügbarkeitsrisiko zu dokumentieren, kein stiller Fallback auf schwächere oder keine Isolation |
| Persistenter Worker-Kanal | Phase 13 führt genau einen generischen Kanal in `worker/protocol.py`/`worker/isolation.py` ein; Phase 14 und MCP/plugin-Hosts verwenden ihn unverändert |
| Speicherfehler | Fail closed; keine stille Default-, Backend-, Provider-, Kanal- oder Sandbox-Alternative |

### Gemeinsame Abnahmeregeln für die Phasen

- Jede schreibende SQLite-Verbindung aktiviert und prüft `PRAGMA foreign_keys=ON` vor der ersten Transaktion. Migrationen mit befülltem v4-Bestand durchgängig bis zum Zielstand prüfen. Für jeden Store Fremdschlüssel und Integrität prüfen, für FTS zusätzlich MATCH und den [Inhaltsabgleich](tooling.md#diagnose).
- Genau ein Gateway-Besitzer je Installation. Bei unklarer externer Wirkung kein automatischer Wiederholungsversuch. Eingangs-Dedup, Queue und gegebenenfalls Cursor teilen einen Commit. Nur der lokale Einrichtungsweg darf den ersten Eigentümer anlegen.
- Vor der ersten Erzeugung einer Datenbank den Schutzstand klären. Der Wartungsprozess verwaltet generationenübergreifend Installation und aktive Version. Er besitzt keine zweite Live-Policy und erteilt keine Agentenfreigaben.

## 8. Verbindlicher Aufbau jeder Phasendatei

Jede Phasendatei muss alle folgenden Abschnitte in dieser Reihenfolge enthalten. Aussagen wie „wie oben“, „analog“ oder „geeignet behandeln“ sind nicht zulässig; der konkrete Vertrag steht in der Datei.

1. **Metadaten:** Phasennummer/Titel, Ist-Status, Voraussetzungen mit erwarteten Nachweisen, reservierte Migration, äußerste Produktionsgrenze.
2. **Ziel und Nicht-Ziele:** messbarer Endzustand und ausdrücklich ausgeschlossener Umfang.
3. **Verbindliche Quellen:** konkrete Abschnitte aus `AGENTS.md`, `ARCHITECTURE.md`, `DESIGN.md`, `COMMANDS.md` und `BUILD_PLAN.md`.
4. **Bestand und Lücken:** vorhandene Dateien/Symbole und die jeweils zu schließende belegte Lücke.
5. **Datei- und Änderungstabelle:** jeder Pfad mit `ADD`, `MODIFY` oder `DELETE` und seiner Verantwortung.
6. **Datenmodelle und Schnittstellen:** konkrete Python-Signaturen, Protokolle, Enumerationen, Validierungsregeln und Fehlercodes.
7. **SQLite-Schema und Migration:** vollständige DDL für neue Tabellen/Indizes/Trigger oder begründet „keine Migration“; Upgrade-, Interrupt- und Rollbackpfad.
8. **Arbeitspakete AP-x.y:** meist sechs bis zehn Pakete in verbindlicher Reihenfolge. Jedes Paket enthält:
   - Voraussetzungen und genaue Dateien,
   - Implementierungsschritte mit Klassen/Methoden,
   - produktive Verdrahtung vom echten Eingang bis zur Senke,
   - Fehlerbehandlung und Sicherheitsgrenzen,
   - kleinste ausreichende Testebenen mit exakten Testpfaden und Negativfällen,
   - prüfbare Akzeptanzkriterien,
   - Fortschrittscheckliste mit Feldern für Revision, Befehl, beobachtetes Ergebnis und User-Boundary-Nachweis.
9. **End-to-End-Abläufe:** nummerierte Abläufe für Hauptpfad, Fehlerpfad, Abbruch und Neustart.
10. **High-Throughput-Teststrategie:** gebündelte Änderungen, gezielte Paketprüfungen, ein Abschlusslauf pro PR, echte SQLite-Nutzung und injizierte Zeit/Zufall/Provider.
11. **User-Boundary-Matrix:** Nutzeraktion, äußerste Grenze, Umgebung/Viewport, Erwartung und erforderlicher Beweis.
12. **Definition of Done und sitzungsübergreifende Checkliste:** alle Pakete, Migrationen, Fixtures, Doku und offenen Fremdnachweise.
13. **Rollback, Dokumentationsabgleich und Handoff:** konkreter Rückweg, zu synchronisierende Dokumente und verpflichtender Abschlussbericht.

Signaturen in den Plänen sind Zielverträge. Sie berechtigen nicht zu Stubs. Jede aufgeführte produktive Funktion muss im selben oder einem ausdrücklich abhängigen Paket implementiert, aufgerufen und über einen echten Eingang erreichbar sein.

## 9. Verbindliche Verbots- und Qualitätsregeln

- **Keine Platzhalter, Stubs oder unverdrahteten Funktionen:** kein `pass`, `NotImplementedError`, nur lesender Schema-Eintrag oder ungenutzter Handler als vermeintlicher Abschluss. Ausnahmen sind ausschließlich abstrakte `Protocol`-Methoden mit mindestens einer produktiven Implementierung im selben Paket.
- **Keine Scheinfunktionalität:** Config-Felder ohne Laufzeitwirkung werden als `reserved` markiert und blockieren sicherheitsrelevante Nutzung; sie werden nicht als aktiv dargestellt.
- **Keine doppelte Wahrheit:** keine zweite Policy, Jobverwaltung, Vorschlagsdatenbank, Budgetsumme, Dedup-Liste oder Sessionzuordnung.
- **Fail closed:** unklare Identität, Revision, Herkunft, Isolation, Approval-, Secret-, Netzwerk- oder Speicherlage lehnt vor der Nebenwirkung ab.
- **Keine Geheimnisse oder echten personenbezogenen Daten** in Code, Fixtures, Doku, Logs, Screenshots oder Testkonten; nur neutrale Handles und synthetische Marker.
- **Keine automatischen Wiederholungen unklarer Nebenwirkungen**, keine Selbstfreigabe unbeaufsichtiger Läufe und keine Rechteerweiterung durch Thinking, Ultra, Uncensored, Dreaming oder Delegation.
- **Whole Turns und Herkunft:** Tool-Call/Result bleiben zusammen; `untrusted` und `system` werden nie automatisch in den Curated Core befördert.
- **High Throughput:** keine projektweiten Builds zwischen Einzeländerungen; am Paketende die kleinste aussagekräftige Auswahl; Negativtests und User-Boundary-Proof bleiben Pflicht; ein Abschlusslauf pro PR.
- **Dokumentation:** Nutzertexte über zentrale i18n-Katalogschlüssel; Logs, Tracing-Felder und stabile Fehlercodes bleiben Englisch; Implementierungsdoku auf Deutsch.

## 10. Phasenindex

| Phase | Datei | Hauptscope | Gateway-Migration |
|---:|---|---|---:|
| 1 | [Offline-Agent-Loop](phase-01-offline-agent-loop.md) | Turn, Eval, Paketgrenze, Bestandsfehler | keine |
| 2 | [Gateway und persistenter Zustand](phase-02-gateway-storage.md) | Config, Principal, Queue, Recovery, Pause | 5 |
| 3 | [Freigaben und Worker-Isolation](phase-03-policy-worker.md) | Policy, Approvals, Sandbox, Receipts | 6 |
| 4 | [Secrets, Kosten und Provider](phase-04-secrets-costs-provider.md) | Secret-Factory, Ledger, Streaming, Observability | 7 |
| 5 | [Lokaler Chat, Modelle und Bedienung](phase-05-local-chat-models.md) | TUI, Commands, i18n, Modellrollen | 8 |
| 6 | [Telegram, Signal und Web-UI](phase-06-telegram-signal-web.md) | Channel-Vertrag, zwei Adapter, optionale Web-UI | 9 |
| 7 | [Weitere Kanäle](phase-07-channels.md) | WhatsApp, Slack, Discord, XMPP, Matrix, Threema, E-Mail | 10 |
| 8 | [Memory, History und Skills](phase-08-memory-history-skills.md) | Vier Tiers, Compaction, Skill-Lifecycle | 11 |
| 9 | [Dauerbetrieb und Hintergrundjobs](phase-09-background-jobs.md) | Cron, SOP, Delegation, Subagenten, Goals | 12 |
| 10 | [Evidenz und Skill-Lernen](phase-10-evidence-learning.md) | Evidence, Lernjobs, typisierte Mutationen | 13 |
| 11 | [Idle und Night Dreaming](phase-11-dreaming.md) | Preemption, Mikrounits, Light/REM/Deep, Curator | 14 |
| 12 | [Web, Dokumente, Browser und SSH](phase-12-web-documents-browser-ssh.md) | Suche, Fetch, Extraktion, Browser, Geräte | 15 |
| 13 | [MCP und GitHub](phase-13-mcp-github.md) | Manager, isolierte Hosts, gemeinsame Aktionspolicy | 16 |
| 14 | [Plugin-Laufzeit und Hot-Reload](phase-14-plugin-runtime.md) | Paketprüfung, Worker, gemeinsame Generation | 17 |
| 15 | [Agentische Plugin-Entwicklung](phase-15-plugin-development.md) | Modi, Vorschlagsbuch, Budgets, Entwürfe | 18 |
| 16 | [Betrieb, Wiederherstellung und Freigabe](phase-16-operations-recovery.md) | [Install, Update, Doctor](tooling.md), Native/Kiri, Backup/Restore, Abnahmematrix | 19 |

## 11. Gesamtabnahme

Der Gesamtplan ist umgesetzt, wenn jede Phasendatei ihre Definition of Done erfüllt und Phase 16 eine vollständige Matrix aus `DESIGN.md` §14 mit Revision, Umgebung, Nutzeraktion, Erwartung und beobachtetem Ergebnis vorlegt. Fehlende Live- oder Kiri-Nachweise werden als blockierend für die betroffene Freigabe geführt, nicht durch statische Prüfungen ersetzt. Der Abschlussbericht nennt geänderte Dateien, tatsächlich ausgeführte Befehle und Ergebnisse, Verhalten, Risiken, Nebenwirkungen, Rollback-Pfad sowie offene Punkte und Blocker gemäß `AGENTS.md` Regel 20.
