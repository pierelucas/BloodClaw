# Phase 15 — Agentische Plugin-Entwicklung

## 1. Metadaten

| Feld | Wert |
|---|---|
| Phase | 15 — Agentische Plugin-Entwicklung |
| Ist-Status | Roadmap offen ([BUILD_PLAN.md](../BUILD_PLAN.md) Umsetzungsstand, Zeile „15 · Agentische Plugin-Entwicklung“). Versionierter Bestand: `integrations/plugin_development.py` (`DevelopmentQueue` mit SQLite-Schema `plugin_proposals`/`proposal_epoch` und Markdown-Sicht `PLUGIN_PROPOSALS.md`), `tests/component/test_plugin_development.py` (13 Vertragstests), `skills/plugin-author/SKILL.md`. Noch keine Gateway-, TUI- oder Scheduler-Verdrahtung des Bestands. `BUILD_PLAN.md` bleibt bei allen zukünftigen Implementierungs-PRs unverändert; Fortschritt wird ausschließlich in den first_build-Checklisten und PR-Nachweisen geführt. |
| Voraussetzungen (erwartete Nachweise) | Phasen 1→14 in Reihenfolge ([README §3](README.md)). Verbindlich insbesondere: Phase 3 (Approvals), Phase 4 (`BudgetEnforcer` mit atomarer Reservierung), Phase 5 (Command-Registry, TUI), Phase 6/7 (Kanäle für `/ideas`-Dialoge), Phase 8 (Skill-Lernen, davon getrennt), Phase 9 (Scheduler für Reminder, Lernjobs), Phase 10 (Evidenz mit Cursor), Phase 11 (Idle/Night Dreaming als Bedarfslieferanten), Phase 14 (Plugin-Laufzeit: Entwürfe werden zu Kandidaten, Aktivierung bleibt separat). Abhängigkeit laut `BUILD_PLAN.md`: „15 nach 11 und 14“. Nachweis je Vorgänger: erfüllte Definition of Done. |
| Reservierte Migration | **18** in `gateway.sqlite`: „Migrierte Plugin-Proposals, Proposal Epoch und Entwicklungsfreigaben“ ([README §6](README.md)). Nach der Migration existiert **keine zweite Vorschlagsdatenbank** mehr. |
| Äußerste Produktionsgrenze | (a) `/ideas`-Dialoge in TUI, Kanälen und aktivierter Web-UI inklusive Telegram-Buttons; (b) der Entwicklungsworker, der Modellaufrufe unter Tokenlimit ausführt und Entwürfe schreibt; (c) die Markdown-Sicht `PLUGIN_PROPOSALS.md` als reine Schreibsicht. |

## 2. Ziel und Nicht-Ziele

**Messbarer Endzustand.**

1. **Schema-Migration plus einmaliger Legacy-Import:** Migration 18 legt `plugin_proposals`, `proposal_epoch` und `plugin_development_grants` als Eintrag im Register `MIGRATIONS: list[str]` in `src/bloodclaw/storage/migrations.py` in `gateway.sqlite` an. Der einmalige, owner-only CLI-Befehl `bloodclaw plugins migrate-proposals` überführt den Bestand aus der alten Bestandsdatei mit Zeilenzahl- und Stichprobenvergleich (PE-15-2); danach ist `gateway.sqlite` der einzige Vorschlagsspeicher. `integrations/plugin_development.py` entfällt per `git mv` nach `src/bloodclaw/extensions/plugins/proposals.py` (PE-15-4) — es gibt keinen Kompatibilitätsadapter und keine zweite Vorschlagsdatenbank.
2. Vor **jeder** agentischen Pluginarbeit (direkter Auftrag, Update, Lernjob, delegierter Auftrag, Idle-/Night-Dreaming-Beitrag) wird der effektive Modus aus `plugins.development.mode` geprüft; bei deaktivierter Plugin-Laufzeit gilt effektiv `off`; ungültige Werte blockieren die Config-Übernahme.
3. Modus `approval` (Standard) erzeugt vor dem Go **null zusätzliche Modellaufrufe**: der Vorschlag wird ausschließlich aus bereits vorhandener redigierter Evidenz gebildet und dauerhaft geführt. Modus `auto` reserviert vor der Generierung Budget über die gemeinsame Usage-Reservierung. Modus `off` erzeugt weder Vorschläge noch Erinnerungen noch Entwicklungsaufrufe und lässt das Skill-Review unverändert.
4. `/ideas build|later|reject|reset` sind revisionsgebunden: jede Entscheidung bindet an die angezeigte Revision des Eintrags; veraltete Revisionen, fremde Entscheidungen und falsche Routen werden abgelehnt. `defer` akzeptiert 1–3650 Tage, Default 7.
5. Wiedervorlagen (Reminder) erfolgen nur mit neuer Evidenz (`record_need` mit streng steigendem Evidenzcursor) und unter Beachtung der Ruhefristen (frühestens 7 Tage nach Erfassung bzw. letztem Reminder); derselbe Evidenzcursor zweimal eingespeilt erzeugt höchstens eine Wiedervorlage; die SQLite-Transaktion verbraucht den Erinnerungsgrund genau einmal.
6. Endgültige Ablehnung hinterlässt einen inhaltsfreien Sperrvermerk je Kennung (Kurztext, Erinnerungsgrund, Zeiten, Cursor und Tokenlimit geleert); erneute Vorschläge derselben Kennung werden abgelehnt, auch unter anderem Namen mit identischer Kennung.
7. Reset nur durch den Eigentümer über die Owner-Route gemäß `DESIGN.md` §10.5.4 — `/ideas reset` **oder** die Buchverwaltung unter **Einstellungen → Integrationen → Plugins → Entwicklung** — mit separater, einmaliger Bestätigung binnen 120 Sekunden (`preview_reset` → `reset` mit `authorize_reset`) und Erhöhung des `proposal_epoch`-Floors, sodass alte Buttons und Worker auch bei erneut vergebenen Kennungen ungültig bleiben. Die Route ist nicht auf die lokale TUI/CLI beschränkt; die aktivierte Web-UI erhält denselben Dialog hinter CSRF/Origin/Rolle mit Eigentümer-Recht.
8. Entwicklungsentwürfe folgen `skills/plugin-author/SKILL.md`: ein Plugin je Ordner mit `plugin.toml`, `main.py`, `skills/<slug>/SKILL.md` und `tests/test_plugin.py`; der Ersteller aktiviert niemals selbst (Aktivierung bleibt der unabhängige Freigabeprozess aus Phase 14).
9. Das Tokenlimit je Vorschlag wird vor jedem Modellaufruf über dieselbe Usage-Reservierung wie das Eigentümerbudget geprüft und danach reconciled — jeder Entwicklungsschritt läuft als Turn über `run_turn` mit `model=router.for_turn(..., max_tokens=restlimit, reference=grant_ref)`; der `BoundRouterAdapter` reserviert innerhalb des Views über die **kanonische Signatur** (Phase 4/9): `BudgetEnforcer.check_and_reserve(max_cost_usd, *, role, provider, model, max_tokens=None, reference=None, agent_alias=None, task_id=None, goal_id=None)` (PE-15-5); ein äußerer `execute_with_attribution` um `run_turn` ist verboten (`test_no_duplicate_model_call_around_turn`). Das Tokenlimit wird **nicht** in USD umgerechnet: `max_tokens` trägt das verbleibende Grant-Restlimit in Tokens; `reference` = `grant_ref` (gebildet gemäß Abschnitt 6.1 als `"v1:" + json.dumps(["plugin_development_grants", owner, agent, slug, revision], ensure_ascii=False, separators=(",", ":"))`, `owner_scope` ausschließlich über `PrincipalRegistry.make_owner_scope(owner, agent)`) ist die **Proposal-Korrelation** — ein nicht eindeutiges Korrelationsmerkmal über den Lookup-Index `idx_usage_reservations_reference (owner_scope, reference)`, **kein** Idempotenzschlüssel und **keine** Retry-Freigabe. Proposal/Fallback dürfen mehrere Versuche mit derselben `reference` haben; jeder Versuch erhält eine neue `reservation_id` und wird separat budgetiert, aber niemals automatisch wiederholt (keine `duplicate_reference_conflict`-Prüfung; `reservation_conflict` betrifft nur die doppelte Reconcile derselben `reservation_id`). Die Summe aller Buchungen und aktiven Reservierungen unter derselben `reference` darf `token_limit` nie überschreiten, unbepreiste Tokens zählen voll mit. Der Entwicklungsworker prüft `can_continue` vor jedem Schritt und verwirft späte Ergebnisse (Abbruchpfad).
10. `PLUGIN_PROPOSALS.md` ist ausschließlich eine atomar geschriebene, owner-only Schreibsicht; aus der Datei werden niemals Befehle, Genehmigungen oder Lerndaten eingelesen.

**Ausdrücklich ausgeschlossen (Nicht-Ziele).**

- Automatische Aktivierung, Installation oder Rechteausweitung aus der Entwicklung heraus (Phase 14 Prozess bleibt verbindlich).
- Eine zweite Vorschlagsdatenbank, ein zweites Vorschlagsbuch oder eine zweite Jobverwaltung für Entwicklung (der Scheduler aus Phase 9 bleibt für Lease/Cursor/Recovery zuständig).
- Semantische Duplikaterkennung über Kennungen hinaus (die Vorschau erkennt identische Kennungen, keine semantischen Duplikate — ARCHITECTURE §12.2.4).
- Automatische Löschung durch Agent, Skill oder Dreaming; nur der Eigentümer darf resetten.
- Rückwirkende Genehmigung alter Vorschläge bei Moduswechsel `approval` → `auto`.
- Rekursive Evidenz aus generiertem Code oder Testläufen (lerner-generierte Evidenz bleibt ausgeschlossen).

## 3. Verbindliche Quellen

| Quelle | Abschnitte |
|---|---|
| `AGENTS.md` | Muss-Anforderung „Plugin-Entwicklung“ (Modi, Vorschlagsbuch, Autorenskill, ein Plugin je Ordner, nie Aktivierung durch Ersteller); Muss-Anforderung „Vorschlagsbuch“ (Reset nur Eigentümer mit separater einmaliger Bestätigung); Arbeitsregeln 2, 3, 5, 9, 11, 12, 15, 16, 18. |
| `ARCHITECTURE.md` | §4 „Befehlsverarbeitung und Telegram“ (`/ideas` reservierter Kernbefehl, revisionsgebundene Dialoge), §10.4/§10.6 (Hintergrundarbeit, Preemption), §12.2.3 (Lernpfad: Modus vor Bedarfserkennung, Modi-Tabelle off/approval/auto), §12.2.4 (Vorschläge und Tokenkontrolle: Bestandsbaustein, `PLUGIN_PROPOSALS.md`, Reset mit `preview_reset`/`reset`/`authorize_reset`/120 s/`proposal_epoch`, Wiedervorlage mit `record_need`/`take_reminder`, Moduswechsel-Reconcile, Tokenlimit), §13 Datenflüsse „Evidenz und Lernjob“. |
| `DESIGN.md` | §10.5.4 (Entwicklungsmodus: Auto/Approval/Off mit Bediendetails, Buch vollständig löschen mit 120-s-Bestätigung), §12 (Steuerbefehle), §13 (Config `plugins.development.mode`, Standard `approval`), §14 „Plugin-Abnahme“ (Punkte 4–6: alte Datenbank, Modi, Lerntrace) und „Vorschlagsbuch“. |
| `COMMANDS.md` | Block „Pluginvorschläge“ (`/ideas build/later/reject/reset` mit Revisionen und Tagesangaben), Block „Plugins · Modus, Installation und Aktivierung“ (`/plugins mode [auto\|approval\|off]`, `/plugins create <Aufgabe>`, `/plugins drafts` — ownend Phase 15 gemäß Phase-5-Matrix §4a), Kompatibilitätsblock „ältere Vorschlagsbefehle“ (`/plugins proposals|go|later|reject` → `/ideas …`). |
| `BUILD_PLAN.md` | Etappe 15 „Agentische Plugin-Entwicklung“ inkl. Modus-Tabelle und Abnahme; Ausgangslage-Tabelle Zeilen „DevelopmentQueue“ und „Autorenskill“. |
| `first_build/README.md` | §4 Zielstruktur (`extensions/plugins/{development,proposals}.py`), §5 Datenbesitz („Plugin-Vorschläge: `gateway.sqlite` nach Migration aus dem Bestandsstore; `PLUGIN_PROPOSALS.md` ist ausschließlich eine Schreibsicht“), §6 Migrationsregister (Version 18), §7 Querschnittsentscheidungen („Proposal-Buch: Bestehender Store wird in Phase 15 in `gateway.sqlite` migriert; Markdown wird nie als Eingabe gelesen“; „Plugin-Budget: Proposal-Tokenlimit und Eigentümerbudget werden vor jedem Aufruf über dieselbe Usage-Reservierung geprüft und danach reconciled“), §8 Template. |
| `integrations/plugin_development.py` | Verbindlicher Bestandsvertrag: `Mode`, `Policy.effective()`, `Proposal`, `ResetPreview`, `DevelopmentQueue` mit `propose/book/defer/record_need/take_reminder/decide/claim/can_continue/finish/reconcile/preview_reset/reset/get` und `_render`. Wird gemäß PE-15-4 per `git mv` nach `src/bloodclaw/extensions/plugins/proposals.py` verlagert und dort um die required kwargs `owner`/`agent` erweitert (Präzedenz: Phase 4, PE-4-1 für `integrations/secret_manager.py`; `integrations/` ist gemäß `pyproject.toml` `packages = ["src/bloodclaw"]` nicht im Wheel). |
| `skills/plugin-author/SKILL.md` | Verbindliche Autorenanleitung für jeden Entwicklungsentwurf. |
| `tests/component/test_plugin_development.py` | Ausgangsregression (**13 Tests**) für den Bestandsvertrag; alle 13 werden gemäß PE-15-4 als MODIFY mit fachlich gleichen Assertions auf echte `gateway.sqlite` portiert (keine eigene `state.sqlite`, kein Behaupten unveränderter Tests). |

## 4. Bestand und Lücken

Beleglage: vollständiges Lesen von `integrations/plugin_development.py` (460 Zeilen) und `tests/component/test_plugin_development.py` (272 Zeilen) bei Commit `bd8eaed`.

| Vorhandener Bestand (Beleg) | Zu schließende Lücke |
|---|---|
| `Mode(StrEnum)`: `AUTO`/`APPROVAL`/`OFF`; `Policy(enabled, mode)` mit `effective()` (deaktiviert → `off`; ungültige Typen → `ValueError("invalid_plugin_policy")`). | Der Modus existiert nur im Baustein; keine Config-Sektion `plugins.development.mode`, keine Gateway-weit erzwungene Prüfung vor jeder agentischen Pluginarbeit. |
| `Proposal(slug, revision, summary, token_limit, state, created, deferred_until, last_reminder, reason)`; States `pending/ready/running/rejected/cancelled/done`, Origin `approval/auto`. | Fachlich vollständig; aber Store ist pro Aufrufer-Connection (kein Eigentümer-/Agenten-Scope in den Zeilen) und nicht in `gateway.sqlite`. |
| `DevelopmentQueue.__init__(db, private_dir, policy, authorize, clock=_now, authorize_reset=None)`: legt `plugin_proposals` per `CREATE TABLE IF NOT EXISTS` an (inkl. Legacy-Spaltenerweiterung `created/deferred_until/last_reminder/reason/evidence_cursor` per `ALTER TABLE`) und `proposal_epoch(id=1, floor)`; prüft `private_dir` (absolut, resolved, owner, mode & 0o077 == 0) mit `ValueError("unsafe_proposal_directory")`. | Schema existiert nur zur Laufzeit im Baustein, nicht als versionierte Migration 18; der Konstruktor erhält gemäß PE-15-4 die required kwargs `owner`/`agent` und verliert `CREATE TABLE`/`ALTER TABLE` vollständig (DDL ausschließlich Migration 18 im Register `MIGRATIONS`; Legacy-Umzug ausschließlich über den einmaligen Import PE-15-2). |
| `propose` (Validierung Slug-Regex, Summary ≤ 400 Zeichen druckbar, token_limit 1..2³¹−1; identische Wiederholung → kein neuer Auftrag; abgelehnte Kennung → `None`; Revision aus `proposal_epoch.floor`), `book`, `get`. | Vorhanden; muss in den gateway-eigenen Store mit `(owner, agent)`-Scope portiert werden. |
| `defer(slug, revision, days=7)` mit `authorize(row, f"defer:{days}")`, 1–3650 Tage, Revision+1, verwirft Erinnerungsgrund. | Vorhanden; `/ideas later`-Verdrahtung und Revisionsbindung im Dialog fehlen. |
| `record_need(slug, revision, cursor, reason)` (nur Modus `approval`, streng steigender Cursor, Reason ≤ 240 Zeichen) und `take_reminder()` (genau eine fällige Idee, Ruhefristen 7 Tage, verbraucht Grund genau einmal). | Vorhanden; Anbindung an Evidenz-Cursor aus Phase 10 und an den Scheduler aus Phase 9 fehlt. |
| `decide(slug, revision, action)` (`go`/`reject`, `authorize`, Revision zwingend; `reject` leert Summary/Tokenlimit/Zeiten/Cursor → inhaltsfreier Sperrvermerk), `claim`, `can_continue`, `finish`. | Vorhanden; `/ideas build/reject`-Handler, Telegram-Dialog und Entwicklungsworker-Verdrahtung fehlen. |
| `preview_reset()`/`reset(preview, confirmed)` mit 120-s-Ablauf, Fingerprint über Bestand, `authorize_reset`, `proposal_epoch.floor`-Erhöhung, Löschen der Markdown-Sicht mit SQLite-Rollback bei Dateifehler. | Vorhanden; Eigentümer-Bindung an Gateway-Principal und `/ideas reset`-Dialog fehlen. |
| `reconcile()` bei Start/Moduswechsel (`off` storniert offene Zustände; `approval` setzt auto-started zurück auf `pending` mit Revision+1). | Vorhanden; Aufruf an Config-Reload und Neustart im Gateway fehlt. |
| `_render()`: atomare Markdown-Sicht `PLUGIN_PROPOSALS.md` (Temp-Datei + fsync + `os.replace`, Mode 0600 im Test nachgewiesen), nie als Eingabe gelesen. | Vorhanden; muss im gateway-eigenen Store erhalten bleiben (reine Schreibsicht gemäß [README §5](README.md)). |
| `tests/component/test_plugin_development.py`: **13 Tests** inkl. Reset-Rollback, Stale Grants, Legacy-Store-Upgrade (`test_upgrade_legacy_store`), Reminder-Ruhefristen, Moduswechsel; konstruieren die Queue gegen eine eigene `state.sqlite` und greifen teils direkt über `queue.db.execute` zu. | Ausgangsregression; alle 13 Tests werden als MODIFY mit fachlich gleichen Assertions auf echte `gateway.sqlite` portiert (Konstruktion über den Storage-Worker mit required kwargs `owner`/`agent`, Import aus `bloodclaw.extensions.plugins.proposals`); keine eigene SQLite-Datei, kein Behaupten unveränderter Tests. Neue Scope-/Grant-Fälle kommen in `tests/component/test_proposals_store.py` hinzu. |
| `skills/plugin-author/SKILL.md`: Modusprüfung, Bedarfsklärung, Vier-Dateien-Entwurf, Nutzungsskill-Regeln, „Niemals selbst genehmigen“. | Inhaltlich verbindlich; Durchsetzung der Modi/Budgets im Dienst (nicht nur im Skill-Text) fehlt. |
| `src/bloodclaw/usage/budget.py`: `BudgetEnforcer.check_and_reserve(max_cost_usd)` (Ist); kanonisch ab Phase 4/9: `check_and_reserve(max_cost_usd, *, role, provider, model, max_tokens=None, reference=None, agent_alias=None, task_id=None, goal_id=None)`; `BudgetLimits` mit optional `daily_tokens`/`monthly_tokens`; `usage_reservations` mit `max_tokens`/`reference`/`requested_provider`/`requested_model` und Lookup-Index `idx_usage_reservations_reference`; neue `UsageEntry`-Schreibvorgänge verlangen `reservation_id`. | Tokenlimit-Durchsetzung für Entwicklung noch nicht an die Reservierung gebunden (ARCHITECTURE §12.2.4: „Die Integration in das Kostenledger, den Dispatcher und den Abbruchpfad steht noch aus“). PE-15-5 bildet das Proposal-Tokenlimit über `max_tokens` plus `reference` (Proposal-Korrelation, nicht eindeutig) ab — nicht über USD-only. |
| `src/bloodclaw/extensions/plugins/` (aus Phase 14: `manifest/host/registry/loader`; Phase 14 hat `development.py`/`proposals.py` ausdrücklich nicht angelegt). | `development.py` wird in dieser Phase produktiv added; `proposals.py` entsteht per `git mv` aus `integrations/plugin_development.py` mit der erweiterten `DevelopmentQueue` (PE-15-4) — genau ein Store, keine parallele Store-Klasse. |

## 5. Datei- und Änderungstabelle

| Pfad | Aktion | Verantwortung |
|---|---|---|
| `src/bloodclaw/extensions/plugins/proposals.py` | ADD (per `git mv` aus `integrations/plugin_development.py`) | Einziger Vorschlagsspeicher: die Baseline-Klasse `DevelopmentQueue` mit um required kwargs `owner`/`agent` erweitertem Konstruktor (PE-15-4), `(owner, agent)`-Scope in allen Zeilen und SQL-Statements, Arbeitsweise auf der `gateway.sqlite`-Connection des Storage-Workers (Phase 2; Phase-9-`StorageRouter` delegiert an denselben Worker und denselben Thread, kein zweiter Writer-Thread), inkl. portierter Markdown-Schreibsicht. Kein `CREATE TABLE`/`ALTER TABLE` im Konstruktor — DDL ausschließlich Migration 18. |
| `src/bloodclaw/extensions/plugins/development.py` | ADD | `DevelopmentGate` (Modusprüfung vor jeder agentischen Pluginarbeit) und `DevelopmentWorker` (budgetierter Entwurf mit Abbruchpfad). |
| `integrations/plugin_development.py` | DELETE (durch `git mv`) | Entfällt mit dem Move nach `src/bloodclaw/extensions/plugins/proposals.py`; **kein** Kompatibilitätsadapter, keine Doppelimplementierung, keine zweite SQLite-Datei (Präzedenz Phase 4 PE-4-1; `integrations/` ist nicht im Wheel). |
| `pyproject.toml` | MODIFY | Den Ruff-Per-File-Ignore von `integrations/plugin_development.py` auf `src/bloodclaw/extensions/plugins/proposals.py` umziehen; den Test-Ignore für `tests/component/test_plugin_development.py` beibehalten. Paketzugehörigkeit und Importpfad im selben Diff prüfen. |
| `.github/workflows/plugin-sdk.yml` | MODIFY | Den portierten Unittest-Aufruf mit `PYTHONPATH=src` ausführen, weil dieser Workflow ohne Installation läuft und bisher den Top-Level-Import `integrations.plugin_development` verwendete; keine produktive Laufzeitabhängigkeit. |
| `README.md` | MODIFY | Den Development-Policy-Link von `integrations/plugin_development.py` auf `src/bloodclaw/extensions/plugins/proposals.py` umstellen; `BUILD_PLAN.md` bleibt trotz seines historischen Links unverändert. |
| `src/bloodclaw/storage/migrations.py` | MODIFY | Migration 18 als Eintrag im Register `MIGRATIONS: list[str]` anhängen (PE-15-1: Host ausschließlich dieses Modul, Abschnitt 7). |
| `src/bloodclaw/storage/worker.py` | MODIFY | Ausschließlich `SCHEMA_VERSION` auf 18 heben; importiert `MIGRATIONS` und `apply_migrations` aus `storage/migrations.py` (Phase 2, PE-2-1) — keine DDL in dieser Datei. |
| `src/bloodclaw/config/schema.py`, `loader.py`, `validation.py` | MODIFY | `plugins.development.mode` (`auto`/`approval`/`off`, Standard `approval`), `plugins.development.legacy_db` (optionaler Importpfad, Default unset), Tokenlimit-Defaults. ADD-Owner von `schema.py`/`validation.py` ist Phase 5; Phase 15 ändert nur per MODIFY. |
| `src/bloodclaw/commands/registry.py` | MODIFY | `/ideas` als reservierter Kernbefehl mit `build/later/reject/reset`; **`/plugins mode`, `/plugins create <Aufgabe>`, `/plugins drafts`** gemäß Phase-5-Matrix §4a (ownend Phase 15); Kompatibilitätsaliase `/plugins proposals|go|later|reject` gemäß `COMMANDS.md` auf dieselben Handler. ADD-Owner Phase 5; Registrierung immer zusammen mit den Handlern im selben Paket. |
| `src/bloodclaw/commands/dispatcher.py` | MODIFY | Revisionsgebundene Handler für `/ideas`-Unterbefehle sowie `plugins_mode`/`plugins_create`/`plugins_drafts` (Abschnitt 6.3); Telegram-Dialog lädt Eintrag und bindet Bestätigung an dessen Revision. ADD-Owner Phase 5; Phase 15 nur MODIFY. |
| `src/bloodclaw/cli.py` | MODIFY | Owner-only Unterbefehl `bloodclaw plugins migrate-proposals --from <pfad> --owner <principal> --agent <alias>` (PE-15-2, AP-15.3). Der Befehl bleibt als CLI-Befehl erhalten und wird in Phase 16 (AP-16.3) in die kanonische CLI-Oberfläche aufgenommen. |
| `src/bloodclaw/learning/pipeline.py` (Phase 10) | MODIFY | `record_need`-Aufruf nur aus autorisierter, redigierter Evidenz mit streng steigendem Cursor. |
| `src/bloodclaw/jobs/cron.py` | MODIFY | Reminder-Versand über `take_reminder` im zulässigen privaten Dialog; genau eine fällige Idee pro Lauf. ADD-Owner Phase 9; Phase 15 nur MODIFY. |
| `src/bloodclaw/dreaming/idle.py`, `src/bloodclaw/dreaming/night.py` | MODIFY | Bedarfspunkte für `DevelopmentGate.classify_need` (Idle-Mikroarbeit bzw. Night-Weitergabe). ADD-Owner Phase 11; Phase 15 nur MODIFY. |
| `src/bloodclaw/usage/budget.py` | MODIFY | Keine Signaturänderung — die kanonische Signatur steht bereits aus Phase 4/9: `check_and_reserve(max_cost_usd, *, role, provider, model, max_tokens=None, reference=None, agent_alias=None, task_id=None, goal_id=None)`. Phase 15 ergänzt nur die abgeleitete Sicht `tokens_under_reference(reference) -> int` (Summe gebuchter plus aktiv reservierter Tokens unter derselben `reference` über Ledger und `usage_reservations`; abgeleitete Sicht, keine zweite Kostensumme) für die Grant-Restlimit-Berechnung (PE-15-5). |
| `src/bloodclaw/tui/settings.py`, `tui/app.py` | MODIFY | Vorschläge-Ansicht (offene, dann verschobene Einträge), Entwicklungsmodus-Ansicht und Buchverwaltung (Reset-Route) gemäß `DESIGN.md` §10.5.4. ADD-Owner Phase 5; Phase 15 nur MODIFY. |
| `src/bloodclaw/web/server.py`, `web/auth.py` | MODIFY | Leseansichten und freigegebene Entscheidungen mit CSRF/Origin/Rolle; Reset über die Owner-Route gemäß `DESIGN.md` §10.5.4 (`/ideas reset` oder Buchverwaltung) mit Eigentümer-Recht — nicht still auf lokale TUI/CLI beschränkt. |
| `src/bloodclaw/i18n/locales/de.ftl`, `i18n/catalog.py` | MODIFY | Katalogschlüssel `ideas.*`, `plugins.development.*`, `plugins.mode/*`, `plugins.create/*`, `plugins.drafts/*`. |
| `tests/component/test_plugin_development.py` | MODIFY | **Alle 13 Tests** mit fachlich gleichen Assertions auf echte `gateway.sqlite` portiert: Import aus `bloodclaw.extensions.plugins.proposals`, Konstruktion über den Storage-Worker (Phase 2, auf v18 migriert) mit required kwargs `owner`/`agent`; keine eigene `state.sqlite`; direktere `queue.db`- Zugriffe nur noch über die Worker-Connection im selben Thread. |
| `tests/component/test_proposals_store.py` | ADD | Nur die **neuen** Fälle gegen echte `gateway.sqlite`: `(owner, agent)`-Trennung zweier Eigentümer mit gleicher Kennung (book/get/decide/reset), `grant_development` mit `consumed`-Flag, `render_book`-Schreibsicht, `unsafe_proposal_directory`/`invalid_plugin_policy`-Negativfälle. |
| `tests/component/test_proposals_migration18.py` | ADD | Migration 18 und Legacy-Import mit Zeilenzahl-/Stichprobenvergleich. |
| `tests/component/test_development_modes.py` | ADD | Modi off/approval/auto vor jeder agentischen Pluginarbeit; null Modellaufrufe vor Go. |
| `tests/component/test_ideas_commands.py` | ADD | `/ideas`-Handler, Revisionsbindung, Kompatibilitätsaliase, defer-Grenzen. |
| `tests/integration/test_reminder_flow.py` | ADD | Evidenz → `record_need` → Scheduler → genau eine Wiedervorlage; Ruhefristen. |
| `tests/integration/test_development_worker.py` | ADD | Tokenlimit über Usage-Reservierung, Abbruchpfad, Entwurf nach Autorenskill. |
| `tests/system/test_ideas_dialog.py` | ADD | Telegram-/TUI-Dialog: alte Buttons, fremde Entscheidung, Doppelzustellung, Neustart. |
| `tests/manual/plugin_development_acceptance.md` | ADD | Manuelles Protokoll für `DESIGN.md` §14 Plugin-Abnahme Punkte 4–6 und „Vorschlagsbuch“. |

## 6. Datenmodelle und Schnittstellen

**Uhrenverband:** Proposal-, Grant- und Revocation-Zeitstempel verwenden `WallClock`/`SystemWallClock` aus Phase 3 (Unix UTC); die monotonic `Clock` aus Phase 1 bleibt für Turn-Deadlines. `now` in den Revocation-Aufrufen wird aus der injizierten WallClock gebildet.

Zielverträge gemäß [README §8](README.md); keine Stub-Rümpfe. Die Fachlogik (Validierungen, Zustandsübergänge, Ruhefristen) wird aus dem Bestand `DevelopmentQueue` portiert und ist in Abschnitt 4 zeilenbezogen belegt.

### 6.1 Gateway-eigener Store (`extensions/plugins/proposals.py`)

Die Klasse heißt weiterhin **`DevelopmentQueue`** (Baseline-Name bleibt erhalten, PE-15-4): Sie wird per `git mv` aus `integrations/plugin_development.py` verlagert und ihr Konstruktor um die required kwargs `owner`/`agent` erweitert. Die Methoden-signaturen bleiben die des Bestands — der `(owner, agent)`-Scope liegt in der Instanz, nicht in jedem Methodenaufruf. `Mode`, `Policy`, `Proposal`, `ResetPreview` bleiben unverändert importierbar, nun aus `bloodclaw.extensions.plugins.proposals`.

```python
class Mode(StrEnum):
    AUTO = "auto"
    APPROVAL = "approval"
    OFF = "off"

@dataclass(frozen=True)
class Policy:
    enabled: bool = False
    mode: Mode = Mode.APPROVAL
    def effective(self) -> Mode: ...
    """Unverändert aus dem Bestand: deaktiviert → OFF; ungültige Typen →
    ValueError("invalid_plugin_policy")."""

@dataclass(frozen=True)
class Proposal:
    slug: str
    revision: int
    summary: str
    token_limit: int
    state: str            # pending|ready|running|rejected|cancelled|done
    created: int
    deferred_until: int
    last_reminder: int
    reason: str
    owner: str            # NEU: Principal-Handle (PE-15-3)
    agent: str            # NEU: Agenten-Alias (PE-15-3)

@dataclass(frozen=True)
class ResetPreview:
    total: int
    blocked: int
    active: int
    fingerprint: bytes
    expires: int

class DevelopmentQueue:
    """Ein Store je (owner, agent) auf gateway.sqlite; eine Zeile je
    (owner, agent, slug). `db` ist die Connection des Storage-Workers aus
    Phase 2; ALLE Aufrufe laufen im selben Worker-Thread (Phase-9-
    StorageRouter.run_serial delegiert an denselben Worker und denselben
    Thread — kein zweiter Writer-Thread). Der Konstruktor enthält kein
    CREATE TABLE und kein ALTER TABLE mehr: DDL ausschließlich Migration 18,
    Legacy-Umzug ausschließlich über den einmaligen Import (PE-15-2)."""
    def __init__(self, db: sqlite3.Connection, private_dir: Path,
                 policy: Callable[[], Policy],
                 authorize: Callable[[Proposal, str], bool],
                 *, owner: str, agent: str,
                 clock: Callable[[], int] = _now,
                 authorize_reset: Callable[[ResetPreview], bool] | None = None): ...
    """owner/agent sind required kwargs (PE-15-4) und werden gegen die
    PrincipalRegistry aus gateway/identity.py (Phase 2) validiert
    (unbekannter/widerrufener Principal → StorageError("unknown_principal").
    private_dir-Prüfung wie im Bestand → ValueError("unsafe_proposal_directory")."""
    def get(self, slug: str) -> Proposal | None: ...
    def propose(self, slug: str, summary: str, token_limit: int) -> Proposal | None: ...
    def book(self) -> list[Proposal]: ...
    def defer(self, slug: str, revision: int, days: int = 7) -> None: ...
    def record_need(self, slug: str, revision: int, cursor: int, reason: str) -> bool: ...
    def take_reminder(self) -> Proposal | None: ...
    def decide(self, slug: str, revision: int, action: str) -> None: ...
    def claim(self, slug: str, revision: int) -> Proposal: ...
    def can_continue(self, slug: str, revision: int) -> bool: ...
    def finish(self, slug: str, revision: int) -> None: ...
    def reconcile(self) -> None: ...
    def preview_reset(self) -> ResetPreview: ...
    def reset(self, preview: ResetPreview, *, confirmed: bool) -> None: ...
    def grant_development(self, slug: str, revision: int,
                          token_limit: int, granted_by: str) -> None: ...
    """NEU: schreibt plugin_development_grants für den Instanz-Scope;
    einmalig beanspruchbar (consumed-Flag)."""
    def render_book(self) -> None: ...
    """Atomare Schreibsicht PLUGIN_PROPOSALS.md (Bestands-_render portiert,
    auf den Instanz-Scope bezogen); nie Eingabe."""
```

**Uhr und Speicher (verbindlich):** Die Uhr wird injiziert (`clock: Callable[[], int]`, Unix-Epoche in Sekunden für alle persistierten Zeitstempel); die kanonische Uhr-Quelle ist das `Clock`-Protokoll aus `src/bloodclaw/core/turn.py` (Phase 1), die Gateway-Verdrahtung adaptiert `Clock.now()` darauf — niemals wird `time.time()` direkt im Store aufgerufen; Tests injizieren eine feste Uhr. Alle SQLite-Zugriffe laufen über `db` im Storage-Worker-Thread (Phase 2 `Storage`; Phase 9 `StorageRouter` delegiert an denselben Worker und denselben Thread, kein zweiter Writer-Thread); Locks werden nie über Modell-, Netzwerk- oder Approval-Aufrufe gehalten.

**Scope- und Referenzbildung (verbindlich, Phase 2/PE-15-5):**

```python
# gateway/identity.py (Phase 2) — einziger kanonischer Weg, niemals owner + ':' + agent:
owner_scope = PrincipalRegistry.make_owner_scope(owner, agent)
#   = 'v1:' + json.dumps([owner, agent], ensure_ascii=False, separators=(',', ':'))
# validate_owner_scope(value) prüft Prefix + JSON-Array aus genau zwei nicht leeren
# Strings, sonst IdentityError('invalid_owner_scope'); Doppelpunkt-Verkettungen sind
# unzulässig. Alle späteren Komponenten verwenden make_owner_scope.

# PE-15-5 — kollisionsfreie Proposal-Korrelation für usage_reservations.reference:
grant_ref = "v1:" + json.dumps(["plugin_development_grants", owner, agent, slug, revision],
                               ensure_ascii=False, separators=(",", ":"))
# reference bleibt nicht eindeutig (Lookup-Index idx_usage_reservations_reference),
# kein Idempotenzschlüssel, keine Retry-Freigabe.
```

**Grant-Widerruf und Worker-Gate (verbindlich):** Für `plugin_development_grants` gilt nicht der Memory-Kandidaten-Typ, sondern genau `kind="grant"`, `subject_kind="plugin_development_grant"` und `subject_ref=grant_ref` aus dem oben definierten Korrelationswert. Der Widerruf schreibt vor der lokalen Grant-Mutation `revocations.record(*, kind="grant", subject_kind="plugin_development_grant", subject_ref=grant_ref, owner_scope=PrincipalRegistry.make_owner_scope(owner, agent), reason_code="grant_revoked", created_at=now, expires_at=None)`; `DevelopmentWorker.can_continue` prüft vor jedem Schritt zusätzlich `revocations.assert_active(*, kind="grant", subject_kind="plugin_development_grant", subject_ref=grant_ref, owner_scope=PrincipalRegistry.make_owner_scope(owner, agent), now=now)`. `now` stammt aus der injizierten `WallClock` aus Phase 3. Phase 16 verwendet beim Restore exakt denselben Grant-Typ und denselben `grant_ref`, damit ein Widerruf nicht durch einen anderen Hash-Raum umgangen wird.

**RevocationService-Aufrufe (verbindlicher Phase-3-Vertrag, keyword-only, konkrete Klasse `RevocationService` aus `src/bloodclaw/storage/revocations.py` importieren — kein MODIFY, keine neue `kind`-Vokabel):** `kind` ist feste Vokabel `"memory_source"`, `subject_kind` ist der lokale Typ (z. B. `"session"`, `"file"`). Beispiel für die `forget`-Prüfung eines Entwicklungslaufs:

```python
revocations.is_revoked(*, kind="memory_source", subject_kind=source_kind,
                       subject_ref=source_ref, owner_scope=scope.owner_scope, now=now) -> bool
revocations.assert_active(*, kind="memory_source", subject_kind=source_kind,
                          subject_ref=source_ref, owner_scope=scope.owner_scope, now=now)
# Schreibpfad (Phase 8/10, nicht diese Phase):
# revocations.record(*, kind="memory_source", subject_kind=source_kind,
#                    subject_ref=source_ref, owner_scope=scope.owner_scope,
#                    reason_code="forget", created_at=now, expires_at=None) -> revocation_id
```

Die Schutz-DB enthält **keine Rohreferenzen und keine Listenfunktion**: Reconciliation/Restore iteriert lokale Kandidaten (hier: die bekannte Quellsession des Laufs) und ruft `is_revoked` je Kandidat mit dessen `owner_scope` auf — niemals Rohquellen aus der Schutz-DB listen.

Alle Validierungsregeln des Bestands bleiben verbindlich: Slug-Regex `[a-z][a-z0-9]*(?:-[a-z0-9]+)*` max. 63; Summary 1–400 druckbare Zeichen; `token_limit` int 1..2³¹−1; Reason 1–240 druckbar; `days` int 1–3650 (Default 7); Cursor int 0 < cursor < 2⁶³ streng steigend; Reset-Fenster 120 s; `proposal_epoch.floor` als Revisionsuntergrenze.

### 6.2 Modi-Gate und Entwicklungsworker (`extensions/plugins/development.py`)

```python
class DevelopmentGate:
    """Wird vor JEDER agentischen Pluginarbeit aufgerufen (direkter Auftrag, Update,
    Lernjob, Delegation, Idle/Night Dreaming)."""
    def effective_mode(self, owner: str, agent: str) -> Mode: ...
    """plugins.enabled == false → OFF; sonst plugins.development.mode;
    ungültiger Config-Wert blockiert bereits die Config-Übernahme."""
    def classify_need(self, owner: str, agent: str, evidence: EvidenceRef) -> NeedDecision: ...
    """OFF → None (nichts klassifizieren, melden oder speichern).
    APPROVAL → Vorschlag nur aus vorhandener redigierter Evidenz, null zusätzliche
    Modellaufrufe (Zähler im Test).
    AUTO → planbar mit Budgetreservierung vor Generierung."""

class DevelopmentWorker:
    def __init__(self, store: DevelopmentQueue, gate: DevelopmentGate,
                 budget: BudgetEnforcer, router: Router, host: PluginHost,
                 clock: Callable[[], int]): ...
    async def run(self, owner: str, agent: str, slug: str, revision: int) -> DraftResult: ...
    """Ablauf je Schritt: can_continue prüfen → Modellaufruf ausschließlich als
    Turn über `run_turn(turn_input, model=router.for_turn(profile_name=...,
    ctx=..., role="plugin_development",
    owner_scope=PrincipalRegistry.make_owner_scope(owner, agent),
    trace_id=..., boot_id=..., max_tokens=restlimit, reference=grant_ref),
    registry=..., clock=...)` (PE-15-5). `for_turn` liefert den
    `BoundRouterAdapter` als alleinigen `model`-View. Innerhalb von `run_turn`
    gilt die eindeutige Loop-Kette `run_turn` → `BoundRouterAdapter.complete` →
    aggregierende `execute_with_attribution` → `stream_with_attribution` →
    `HttpModelAdapter.stream`; direkte `BoundRouterAdapter.stream`-Nutzung ist
    nur für eigene Streaming-Oberflächen außerhalb von `run_turn` vorgesehen —
    kein zweiter Loop, kein äußerer Router-Aufruf. Die Reservierung über
    `check_and_reserve(max_cost_usd, *, role, provider, model, max_tokens=None,
    reference=None, agent_alias=None, task_id=None, goal_id=None)` mit BEGIN IMMEDIATE in `storage.run_serial` geschieht
    **innerhalb** dieses Views (Tokenlimit über max_tokens gegen Grant-Restlimit
    und optional konfigurierte `BudgetLimits.daily_tokens`/`monthly_tokens`,
    Eigentümerbudget über max_cost_usd). Ein äußerer
    `execute_with_attribution`-Aufruf um `run_turn` ist **verboten**
    (doppelter Modellaufruf) und durch `test_no_duplicate_model_call_around_turn`
    abzusichern. `reference` ist Proposal-Korrelation über den Lookup-Index,
    nicht eindeutig, keine Retry-Freigabe — jeder Versuch erhält eine neue
    `reservation_id` und wird separat budgetiert, niemals automatisch wiederholt.
    Turns tragen das Pflichtfeld `TurnResult.session_id` (Phase 1,
    `validate_session_id`); Tool-Aufrufe laufen über `ToolHandler.call(arguments,
    *, call_id, model_output_context)` (Phase 3). Nach jeder Antwort `reconcile`
    mit `reservation_id`. Abbruch/Moduswechsel/veraltete Revision → verwerfen,
    nichts veröffentlichen. Entwürfe ausschließlich nach
    skills/plugin-author/SKILL.md: ein Ordner je Plugin mit plugin.toml, main.py,
    skills/<slug>/SKILL.md, tests/test_plugin.py im Entwurfsbereich außerhalb
    des Watch-Ordners."""

@dataclass(frozen=True)
class DraftResult:
    slug: str
    revision: int
    draft_dir: Path
    digest: str
    tokens_used: int
    status: str           # "drafted" | "aborted" | "budget_exhausted" | "stale"
```

### 6.3 `/ideas`- und `/plugins`-Handler (`commands/dispatcher.py`)

```python
async def ideas_build(ctx: CommandContext, slug: str) -> CommandResult: ...
"""Lädt den aktuellen Eintrag, zeigt Nutzen/Rechte/Tokenlimit, bindet die Bestätigung
an die angezeigte Revision; decide(..., 'go') + grant_development; Aktivierung bleibt separat."""
async def ideas_later(ctx: CommandContext, slug: str, days: int = 7) -> CommandResult: ...
"""defer mit Revision; days 1–3650, Default 7; Autorisierung an die konkrete Dauer gebunden."""
async def ideas_reject(ctx: CommandContext, slug: str) -> CommandResult: ...
"""decide(..., 'reject') mit Revision; hinterlässt inhaltsfreien Sperrvermerk."""
async def ideas_reset(ctx: CommandContext) -> CommandResult: ...
"""Nur Eigentümer (Owner-Route gemäß DESIGN.md §10.5.4: /ideas reset oder Buchverwaltung):
preview_reset mit Gesamtzahl/Sperren/aktiven Freigaben; Standardaktion Abbrechen;
separate Bestätigung 'Buch vollständig löschen' binnen 120 s → reset."""
async def plugins_mode(ctx: CommandContext, mode: str | None = None) -> CommandResult: ...
"""Ohne Argument: effektiven Modus über Policy.effective() anzeigen (configured vs.
effektiv, deaktivierte Plugin-Laufzeit hat Vorrang). Mit auto|approval|off: Änderung
nur als Betreiber über die Owner-Route; ungültiger Wert → invalid_plugin_policy und
blockierte Config-Übernahme (ConfigError), nie stiller Default."""
async def plugins_create(ctx: CommandContext, aufgabe: str) -> CommandResult: ...
"""Direkter Erstellungswunsch: durchläuft DevelopmentGate.classify_need — Modus off →
proposals_mode_off; approval → genau ein Vorschlag aus vorhandener redigierter Evidenz
(null zusätzliche Modellaufrufe); auto → Einplanung mit Budgetreservierung (PE-15-5).
Ein Skill, der ausreicht, verhindert den Pluginbau; keine Aktivierung."""
async def plugins_drafts(ctx: CommandContext) -> CommandResult: ...
"""Lesende Liste der Entwicklungsentwürfe je (owner, agent, slug) mit DraftResult-Status
(drafted|aborted|budget_exhausted|stale), Digest und Tokens; keine Mutation, keine
Aktivierung."""
```

Kompatibilität gemäß `COMMANDS.md`: `/plugins proposals` → `/ideas`, `/plugins go <Kennung> <Revision>` → `/ideas build <Kennung>`, `/plugins later <Kennung> <Revision> [Tage]` → `/ideas later <Kennung> [Tage]`, `/plugins reject <Kennung> <Revision>` → `/ideas reject <Kennung>`; eine veraltete Revision wird immer abgelehnt. `/plugins mode`, `/plugins create <Aufgabe>` und `/plugins drafts` sind **eigene Befehle dieser Phase** (Ownende Phase 15 gemäß Phase-5-Matrix §4a; die übrigen `/plugins …`-Befehle bleiben Phase 14) und werden in AP-15.5 zusammen mit ihren Handlern registriert.

### 6.4 Fehlercodes (stabil, englisch)

**Bestandscodes — verbatim aus `DevelopmentQueue`/`Policy` (Raise-Stelle in Klammern), sie bleiben stabil:** `invalid_plugin_policy` (`Policy.effective`), `unsafe_proposal_directory` (`DevelopmentQueue.__init__`), `invalid_proposal` (`propose`), `proposal_closed` (`propose`), `deferral_denied` (`defer`), `invalid_evidence` (`record_need`), `decision_denied` (`decide`), `development_disabled` (`claim`), `not_approved` (`claim`), `stale_development` (`finish`), `policy_changed` (`_transaction`), `proposal_reset_denied` (`reset` — **einziger** stabiler Code für jede Reset-Ablehnung: fehlende Bestätigung, `confirmed is not True`, abgelaufenes 120-s-Fenster, veränderter Fingerprint, fehlende/negative `authorize_reset`; der Ablehnungsgrund wird zusätzlich als i18n-Meldung/Log ausgegeben, der Code bleibt `proposal_reset_denied`).

**Neue Codes dieser Phase:** `proposals_mode_off`, `proposal_rejected_locked`, `proposal_revision_stale`, `proposal_decision_denied`, `proposal_budget_exceeded`, `development_not_approved`, `development_stale`, `development_aborted`, `reminder_not_due`, `evidence_cursor_stale`, `legacy_import_ambiguous`, `legacy_import_failed`, `surface_forbidden`, `unknown_principal` (aus Phase 2, bei der owner/agent-Validierung im Konstruktor).

## 7. SQLite-Schema und Migration 18

**Planungsentscheidung PE-15-1 (Register-Host — verbindlich aufgelöst):** Die DDL wird als Migration 18 ausschließlich an das Register `MIGRATIONS: list[str]` in `src/bloodclaw/storage/migrations.py` angehängt; `src/bloodclaw/storage/worker.py` importiert Register und `apply_migrations` (Phase 2, PE-2-1) und hebt nur `SCHEMA_VERSION`. Es gibt **keine** `_MIGRATIONS`-Alternativen, **keine** `MIGRATION_x_SQL`-Register und **kein** Oder/bzw.-Owner. Die Anwendung erfolgt ausschließlich über `apply_migrations` aus Phase 2: je Version umschließt **ein** `executescript` nacheinander `BEGIN IMMEDIATE`, die DDL und `UPDATE schema_version SET version=18` sowie `COMMIT`; bei Exception folgt `rollback()` und `MigrationError("migration_failed:18")`, das `worker.py` in `StorageError` mit demselben stabilen Code übersetzt.

**Planungsentscheidung PE-15-3 (Scope-Spalten, Doku-Abgleich erforderlich):** Der Bestand ist ein Store **je** Eigentümer und Agent (die Trennung liegt in der Connection, nicht in den Zeilen). In der gemeinsamen `gateway.sqlite` erhalten `plugin_proposals` und `proposal_epoch` deshalb die Spalten `owner` und `agent` und den Primärschlüssel `(owner, agent, slug)` bzw. `(owner, agent)`. Der Legacy-Import (PE-15-2) verlangt die explizite Angabe von `--owner` und `--agent`; bei mehrdeutiger Zuordnung bricht er mit `legacy_import_ambiguous` ab (fail closed).

**DDL (vollständig):**

```sql
-- Migration 18: Migrierte Plugin-Proposals, Proposal Epoch, Entwicklungsfreigaben

CREATE TABLE plugin_proposals (
    slug            TEXT NOT NULL,
    owner           TEXT NOT NULL,               -- Principal-Handle (PE-15-3)
    agent           TEXT NOT NULL,               -- Agenten-Alias (PE-15-3)
    revision        INTEGER NOT NULL,
    summary         TEXT NOT NULL,
    token_limit     INTEGER NOT NULL,
    state           TEXT NOT NULL CHECK (state IN
                      ('pending','ready','running','rejected','cancelled','done')),
    origin          TEXT NOT NULL CHECK (origin IN ('approval','auto')),
    created         INTEGER NOT NULL DEFAULT 0,
    deferred_until  INTEGER NOT NULL DEFAULT 0,
    last_reminder   INTEGER NOT NULL DEFAULT 0,
    reason          TEXT NOT NULL DEFAULT '',
    evidence_cursor INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (owner, agent, slug)
);

CREATE TABLE proposal_epoch (
    owner   TEXT NOT NULL,
    agent   TEXT NOT NULL,
    floor   INTEGER NOT NULL,
    PRIMARY KEY (owner, agent)
);

CREATE TABLE plugin_development_grants (
    owner       TEXT NOT NULL,
    agent       TEXT NOT NULL,
    slug        TEXT NOT NULL,
    revision    INTEGER NOT NULL,
    token_limit INTEGER NOT NULL,
    granted_at  INTEGER NOT NULL,
    granted_by  TEXT NOT NULL,               -- Principal-Handle des Freigebers
    consumed    INTEGER NOT NULL DEFAULT 0 CHECK (consumed IN (0,1)),
    PRIMARY KEY (owner, agent, slug, revision)
);

CREATE INDEX idx_plugin_proposals_state
    ON plugin_proposals (owner, agent, state, deferred_until);
```

**Legacy-Import (PE-15-2, einmaliger owner-only CLI-Befehl — Variante verbindlich gewählt):**

`bloodclaw plugins migrate-proposals --from <pfad-zur-bestands-db> --owner <principal> --agent <alias>` führt aus: (1) Quelldatei read-only öffnen und Schema prüfen (`plugin_proposals` mit Bestandsspalten, `proposal_epoch` mit `id=1`); (2) transaktional in `gateway.sqlite` übertragen. **Verbindlich gewählte Importvariante** (entspricht der Bestandslogik aus `DevelopmentQueue.__init__` und `test_upgrade_legacy_store`): Zeilen, die in der Quelle die neuen Spalten bereits besitzen, werden mit unveränderter `revision`, `state`, `origin`, `created`, `deferred_until`, `last_reminder`, `reason`, `evidence_cursor` übernommen; fehlt die Legacy-Spaltenextension, gilt exakt: **`created` = Importzeit** (injizierte Uhr) für alle nicht-`rejected`-Zeilen; **`rejected`-Zeilen werden geleert** (`summary=''`, `token_limit=0`, `created=0`, `deferred_until=0`, `last_reminder=0`, `reason=''`, `evidence_cursor=0`); **alle übrigen fehlenden Spalten erhalten Defaults 0 bzw. leere Strings** (`deferred_until=0`, `last_reminder=0`, `reason=''`, `evidence_cursor=0`). `proposal_epoch.floor` je `(owner, agent)` wird als Maximum aus Quell-Floor und max(revision) übernommen. `legacy_import_failed` wird **ausschließlich** bei Schemaabweichung der Quelle oder Vergleichsabweichung geworfen (fail closed vor jeder Ziel-Schreiboperation) — es gibt keine alternative „Ablehnungs“-Importvariante. (3) Zeilenzahl je State und Stichproben (alle Felder von bis zu 5 zufällig ausgewählten, injizierbar deterministischen Zeilen) zwischen Quelle und Ziel vergleichen; (4) bei Abweichung Rollback und `legacy_import_failed`; (5) Erfolg wird in `gateway_state` als erledigt vermerkt (`key='plugin_proposals_legacy_import'`) — der Befehl verweigert danach jede weitere Ausführung, und die Quelldatei wird von keinem Codepfad wieder geöffnet. Der verlagerte `DevelopmentQueue.__init__` enthält kein Legacy-`ALTER TABLE` mehr und wird niemals gegen eine eigene Datei instanziiert. Der CLI-Befehl bleibt erhalten und wird in Phase 16 (AP-16.3) in die kanonische CLI-Oberfläche aufgenommen.

**Upgrade-Pfad:** Transaktional über das Register; Bestandsdatenbanken ab Version 17 werden auf 18 gehoben. Der eigentliche Datenumzug aus einer separaten Bestandsdatei ist der einmalige Import oben und **nicht** Teil der Schema-Migration (Trennung von Schema und Datentransfer).

**Interrupt-Pfad:** Schema-Migration ausschließlich über `apply_migrations` (Phase 2): je Version ein `executescript` mit `BEGIN IMMEDIATE`, DDL, `UPDATE schema_version` und `COMMIT` in einem Script — DDL und Versionsbuchung sind atomar, ein Interrupt hinterlässt genau die letzte committed Version; bei Exception `rollback()` und `MigrationError("migration_failed:18")` (von `worker.py` in `StorageError` übersetzt), Wiederanlauf setzt ab der letzten gebuchten Version fort. Der Legacy-Import läuft in genau einer Transaktion; Abbruch hinterlässt keinen Teilimport (beim Neustart ist der Erledigt-Vermerk nicht gesetzt, der Import kann wiederholt werden).

**Rollback-Pfad:** Keine automatische Rückmigration. Schreibzugriffe stoppen, Bestand samt WAL sichern, Schema-17-Version mit verifizierter Sicherung isoliert starten. Migrierte Vorschlagszeilen bleiben in der Sicherungskopie erhalten; eine alte Version ohne die Tabellen wertet sie nicht aus und reaktiviert nichts. Die verlagerte `DevelopmentQueue` (ab `src/bloodclaw/extensions/plugins/proposals.py`) setzt die Tabellen aus Migration 18 voraus und enthält kein `CREATE TABLE` mehr — ein Start gegen Schema < 18 scheitert fail closed mit `StorageError`.

**Probe:** An einer Kopie mit Neustart; zusätzlich Importprobe mit einer synthetischen Bestandsdatei (aus `tests/component/test_plugin_development.py::test_upgrade_legacy_store` bekanntes Format): Zeilenzahlen je State und Stichproben muss identisch sein. Tests: `tests/component/test_proposals_migration18.py`.

## 8. Arbeitspakete

### AP-15.1 — Migration 18 und Config `plugins.development`

- **Voraussetzungen und Dateien:** Phase 14 integriert. Dateien: `src/bloodclaw/storage/migrations.py` (MODIFY: Register-Eintrag 18 in `MIGRATIONS: list[str]`), `src/bloodclaw/storage/worker.py` (MODIFY: ausschließlich `SCHEMA_VERSION = 18`), `src/bloodclaw/config/schema.py`, `loader.py`, `validation.py` (MODIFY; ADD-Owner von `schema.py`/`validation.py` ist Phase 5), `tests/component/test_proposals_migration18.py`, `tests/component/test_config.py` (MODIFY).
- **Implementierungsschritte (Reihenfolge):**
  1. DDL aus Abschnitt 7 wörtlich als 18. Eintrag in `MIGRATIONS: list[str]` in `src/bloodclaw/storage/migrations.py` anhängen; `src/bloodclaw/storage/worker.py` hebt ausschließlich `SCHEMA_VERSION` auf 18 (Import von `MIGRATIONS`/`apply_migrations` aus Phase 2 unverändert); Anwendung ausschließlich über `apply_migrations` (je Version BEGIN IMMEDIATE + DDL + schema_version-Update in einem executescript, COMMIT, bei Fehler Rollback und `MigrationError("migration_failed:18")`).
  2. Config: `plugins.development.mode` (`auto`/`approval`/`off`, Standard `approval`) und `plugins.development.legacy_db` (optionaler Pfad, Default unset) in `schema.py` einführen; Validierung: ungültige Moduswerte blockieren die Config-Übernahme (`ConfigError`), nicht still auf Default fallen.
  3. Upgrade 17→18 an einer Kopie proben inkl. Unterbruch; Constraint-Negativtests (ungültige `state`/`origin`-Werte, `consumed != 0/1`).
- **Produktive Verdrahtung (Eingang → Senke):** `Storage.open()` → `apply_migrations` → Migration 18 → `DevelopmentQueue` (AP-15.2) arbeitet ausschließlich auf `gateway.sqlite` im Storage-Worker-Thread; `DevelopmentGate.effective_mode` liest die validierte Config.
- **Fehlercodes und Sicherheitsgrenzen:** `StorageError("migration_failed:18")` (aus `MigrationError` übersetzt), `ConfigError` bei ungültigem Modus; fail closed bei Schema-Konflikt.
- **Tests (exakte Pfade, Negativfälle):** `tests/component/test_proposals_migration18.py`: Frischinstallation → 18; Upgrade 17→18; Unterbruch/Wiederanlauf; Constraints; `proposal_epoch`-Primärschlüssel `(owner, agent)` trennt zwei Eigentümer nachweislich. `tests/component/test_config.py` (MODIFY): `mode = "invalid"` → `ConfigError`; fehlender Modus → Default `approval`; `plugins.enabled = false` bleibt mit jedem Modus kombinierbar.
- **Akzeptanzkriterien (messbar):** (1) `schema_version() == 18`; (2) ungültiger Modus blockiert den Start nachweislich; (3) zwei Eigentümer mit gleicher Kennung `slug` interferieren nicht (getrennte Zeilen).
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_proposals_migration18.py tests/component/test_config.py` | Ergebnis: ____ | Boundary-Nachweis: echte SQLite + Config-Ladepfad ____

### AP-15.2 — Gateway-eigener Vorschlagsspeicher (git mv + owner/agent-Scope)

- **Voraussetzungen und Dateien:** AP-15.1. Dateien: `src/bloodclaw/extensions/plugins/proposals.py` (ADD per `git mv` aus `integrations/plugin_development.py`), `integrations/plugin_development.py` (DELETE durch den Move), `pyproject.toml` (MODIFY: Ruff-Pfad), `.github/workflows/plugin-sdk.yml` (MODIFY: `PYTHONPATH=src`), `README.md` (MODIFY: Policy-Link), `tests/component/test_proposals_store.py` (ADD, nur neue Scope-/Grant-Fälle), `tests/component/test_plugin_development.py` (MODIFY: alle 13 Tests).
- **Implementierungsschritte (Reihenfolge):**
  1. `git mv integrations/plugin_development.py src/bloodclaw/extensions/plugins/proposals.py` (Präzedenz Phase 4 PE-4-1; `integrations/` ist nicht im Wheel). Die Klasse behält ihren Namen `DevelopmentQueue` und ihre Fachlogik (Validierungen, Zustandsübergänge, Ruhefristen, Reset-Semantik, `_render`); **keine** fachliche Änderung außer der Scope-Erweiterung.
  2. Konstruktor um die **required kwargs** `*, owner: str, agent: str` erweitern (PE-15-4); `owner`/`agent` gegen die `PrincipalRegistry` aus `gateway/identity.py` (Phase 2) validieren (`unknown_principal` bei unbekanntem/widerrufenem Principal); `private_dir`-Prüfung unverändert (`unsafe_proposal_directory`).
  3. Alle SQL-Statements auf den Instanz-Scope `(owner, agent)` erweitern (Primärschlüssel `(owner, agent, slug)` bzw. `(owner, agent)` gemäß Migration 18); `CREATE TABLE`/`ALTER TABLE` aus dem Konstruktor **vollständig entfernen** — DDL ausschließlich Migration 18, Legacy-Umzug ausschließlich AP-15.3.
  4. `render_book` als reine Schreibsicht portieren (Temp-Datei + fsync + `os.replace`, Verzeichnisprüfung wie im Bestand: absolut, resolved, Owner, `mode & 0o077 == 0`), auf den Instanz-Scope bezogen; die Datei wird von keinem Codepfad gelesen.
  5. `grant_development` implementieren: schreibt `plugin_development_grants` mit `consumed=0`; das Claim-Verfahren markiert `consumed=1` genau einmal (Reservierung einmalig beanspruchbar, ARCHITECTURE §12.2.4).
  6. `reconcile` an Gateway-Start und Config-Reload verdrahten (Moduswechsel-Wirkungen gemäß Bestandslogik: `off` storniert `pending/ready/running`; `approval` setzt auto-started auf `pending` mit Revision+1; `approval` → `auto` genehmigt nichts rückwirkend).
  7. Alle Aufrufe der Queue laufen im Storage-Worker-Thread (Phase 2 `Storage`; Phase-9-`StorageRouter.run_serial` delegiert an denselben Worker und denselben Thread — kein zweiter Writer-Thread); die Uhr kommt injiziert aus dem `Clock`-Protokoll in `core/turn.py`.
  8. Im selben Diff die Import- und Werkzeugpfade migrieren: Testimport auf `bloodclaw.extensions.plugins.proposals`, Ruff-Per-File-Ignore in `pyproject.toml`, `PYTHONPATH=src` im Workflow `plugin-sdk.yml` und den README-Policy-Link. `integrations/__init__.py` bleibt ohne Kompatibilitäts-Export; `BUILD_PLAN.md` wird nicht verändert.
- **Produktive Verdrahtung (Eingang → Senke):** `/ideas`- und `/plugins`-Handler (AP-15.5), Lernpipeline (AP-15.6), Scheduler `jobs/cron.py` (AP-15.6) und Entwicklungsworker (AP-15.8) rufen ausschließlich `DevelopmentQueue`-Methoden im Storage-Worker-Thread auf; die Markdown-Sicht wird nach jeder Transaktion atomar neu geschrieben.
- **Fehlercodes und Sicherheitsgrenzen:** Bestandscodes bleiben stabil und unverändert am Baseline-Ort (`invalid_proposal`, `proposal_closed`, `deferral_denied`, `decision_denied`, `not_approved`, `stale_development`, `development_disabled`, `invalid_evidence`, `invalid_plugin_policy`, `unsafe_proposal_directory`, `proposal_reset_denied`, `policy_changed`); keine zweite Datenbank; Markdown nie Eingabe; der Lösch-/Widerrufsfakt (`forget`/Widerruf) liegt ausschließlich in der geschützten `protection/revocations.sqlite` über `src/bloodclaw/storage/revocations.py` (ADD-Owner Phase 3) — `memory_tombstones` in `gateway.sqlite` wird nicht als zweite Wahrheit geführt. Dabei gilt die Phase-3-Schutzregister-Grenze: `RevocationService.initialize()` legt die Schutz-DB **nur** bei nachweislich frischer Installation ohne `gateway.sqlite` neu an; bei vorhandenem Gateway-Bestand und fehlender Schutz-DB blockiert `revocation_store_missing` den Start, und `is_revoked` wirft bei fehlender/unlesbarer Schutz-DB einen `RevocationError` statt `False` zu liefern — niemals still ein leerer Schutzstand.
- **Tests (exakte Pfade, Negativfälle):** `tests/component/test_plugin_development.py` (MODIFY): **alle 13 Tests** mit fachlich gleichen Assertions gegen echte `gateway.sqlite` — Import von `bloodclaw.extensions.plugins.proposals`, Konstruktion über den Storage-Worker (Phase 2, auf v18 migriert) mit required kwargs `owner`/`agent`, injizierte Uhr; keine eigene `state.sqlite`; die direkten `queue.db.execute`-Zugriffe der Baseline laufen über die Worker-Connection im selben Thread (z. B. legt `test_reset_scope_and_stale_grants` seine `unrelated`-Tabelle weiterhin auf derselben Connection an). `tests/component/test_proposals_store.py` (ADD, nur neue Fälle): zwei Eigentümer mit gleicher Kennung sind vollständig getrennt (book/get/decide/reset); `grant_development` mit `consumed`-Übergang genau einmal; `render_book` schreibt atomar (Mode 0600) und wird nie gelesen; `unsafe_proposal_directory` (relatives/unresolved/fremdes Verzeichnis) und `invalid_plugin_policy` (ungültige Typen) werden abgelehnt.
- **Akzeptanzkriterien (messbar):** (1) Alle 13 portierten Tests grün gegen echte `gateway.sqlite`; (2) `git ls-files integrations/plugin_development.py` ohne Treffer (Bestand vollständig verlagert, kein Adapter); (3) `grep -c "CREATE TABLE" src/bloodclaw/extensions/plugins/proposals.py` == 0 (keine DDL im Store); (4) Eigentümer-Trennung in allen Store-Methoden automatisiert grün; (5) `PYTHONPATH=src python3 -B -m unittest discover -s tests/component -p test_plugin_development.py -v` läuft im Workflow-Grundriss grün, Ruff und README verweisen auf den neuen Pfad und kein produktiver Import zeigt mehr auf `integrations.plugin_development`.
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_proposals_store.py tests/component/test_plugin_development.py` | Ergebnis: ____ | Boundary-Nachweis: echte gateway.sqlite über den Storage-Worker ____
  - [ ] Revision: ____ | Befehl: `git ls-files integrations/plugin_development.py` (Erwartung: keine Ausgabe) sowie `grep -n "CREATE TABLE" src/bloodclaw/extensions/plugins/proposals.py` (Erwartung: keine Treffer) | Ergebnis: ____ | Boundary-Nachweis: ____

### AP-15.3 — Legacy-Import aus dem Bestandsstore

- **Voraussetzungen und Dateien:** AP-15.2. Dateien: `src/bloodclaw/extensions/plugins/proposals.py` (Importfunktion), `src/bloodclaw/cli.py` (MODIFY: Unterbefehl), `tests/component/test_proposals_migration18.py` (ADD).
- **Implementierungsschritte (Reihenfolge):**
  1. `import_legacy(db_path: Path, owner: str, agent: str, storage: Storage) -> ImportReport` gemäß Abschnitt 7 (PE-15-2, **verbindlich gewählte Variante**: `created` = Importzeit für nicht-`rejected`, `rejected` geleert, übrige Defaults 0/leere Strings) implementieren: read-only Öffnen der Quelle, Schemaprüfung, transaktionaler Transfer, Zeilenzahl- und Stichprobenvergleich, Erledigt-Vermerk in `gateway_state`.
  2. CLI-Unterbefehl `bloodclaw plugins migrate-proposals --from <pfad> --owner <principal> --agent <alias>` verdrahten; nur lokal, owner-only; Ausgabe: übernommene Zeilenzahl je State und Vergleichsergebnis. **Der Befehl bleibt als CLI-Befehl erhalten** und wird in Phase 16 (AP-16.3) in die kanonische CLI-Oberfläche aufgenommen.
  3. Wiederholungsaufruf nach Erfolg → Ablehnung mit Hinweis auf den Erledigt-Vermerk; Quelldatei wird danach von keinem Codepfad geöffnet.
  4. Mehrdeutigkeitsfälle: fehlende `--owner`/`--agent`, Quelle ohne `proposal_epoch`, Schemaabweichung → Abbruch mit `legacy_import_ambiguous` bzw. `legacy_import_failed` vor jeder Schreiboperation am Ziel.
- **Produktive Verdrahtung (Eingang → Senke):** CLI-Prozess → `import_legacy` → Quelle (read-only) → eine Transaktion auf `gateway.sqlite` → Vergleich → Erledigt-Vermerk; danach existiert nur noch `gateway.sqlite` als Vorschlagsspeicher.
- **Fehlercodes und Sicherheitsgrenzen:** `legacy_import_ambiguous`, `legacy_import_failed`; fail closed bei jeder Unklarheit; kein automatischer Import beim Start (expliziter Betreiberauftrag).
- **Tests (exakte Pfade, Negativfälle):** `tests/component/test_proposals_migration18.py` (ADD): synthetische Bestandsdatei im Format aus `test_upgrade_legacy_store` (inkl. Legacy-Spaltenlack) importieren → Zeilenzahlen je State identisch, Stichproben feldgleich, Floor übernommen; **Varianten-Nachweis je Feld**: nicht-`rejected`-Zeile ohne `created`-Spalte erhält `created` == Importzeit (injizierte Uhr), `rejected`-Zeile wird geleert (`summary=''`, `token_limit=0`, `created=0`, `deferred_until=0`, `last_reminder=0`, `reason=''`, `evidence_cursor=0`), übrige fehlende Spalten stehen auf 0/leeren Strings; Import zweimal → zweite Ausführung abgelehnt; Quelle mit unbekanntem Schema → `legacy_import_failed` und Ziel unverändert; fehlender Owner-Parameter → `legacy_import_ambiguous`; Abbruch mitten in der Transaktion (injizierter Fehler) → kein Teilimport, Wiederholung möglich.
- **Akzeptanzkriterien (messbar):** (1) `DESIGN.md` §14 Plugin-Abnahme Punkt 4 „Alte Datenbank übernehmen“ automatisiert grün; (2) nach Import liefert `DevelopmentQueue.book` exakt die migrierten offenen Einträge mit unveränderten Revisionen; (3) die Quelldatei wird nach Erfolg nicht mehr geöffnet (Dateizugriffszähler im Test).
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_proposals_migration18.py` | Ergebnis: ____ | Boundary-Nachweis: echter CLI-Prozess mit synthetischer Bestandsdatei ____

### AP-15.4 — Modi-Gate vor jeder agentischen Pluginarbeit

- **Voraussetzungen und Dateien:** AP-15.2, Phase 10 (Evidenz), Phase 11 (Dreaming). Dateien: `src/bloodclaw/extensions/plugins/development.py`, `src/bloodclaw/learning/pipeline.py` (MODIFY), `src/bloodclaw/dreaming/idle.py` und `src/bloodclaw/dreaming/night.py` (MODIFY an den Bedarfspunkten; ADD-Owner Phase 11), `tests/component/test_development_modes.py`.
- **Implementierungsschritte (Reihenfolge):**
  1. `DevelopmentGate.effective_mode` implementieren: `plugins.enabled == false` → `OFF` unabhängig vom konfigurierten Modus; sonst `plugins.development.mode`; Aufruf vor jeder agentischen Pluginarbeit.
  2. `classify_need` implementieren mit den Modusregeln aus ARCHITECTURE §12.2.3: `OFF` → keine Klassifikation, keine Meldung, keine Speicherung, keine Plugin-Recherche/Generierung/Tests (nur reguläre Skills nach Skill-Policy); `APPROVAL` → Vorschlag ausschließlich aus bereits vorhandener redigierter Evidenz über `propose` auf der scope-eigenen `DevelopmentQueue`-Instanz (Summary ≤ 400, Reason ≤ 240), **null zusätzliche Modellaufrufe** (kein Recherche-, Planungs-, Code- oder Skill-Aufruf vor dem Go; auch ein direkter Erstellungswunsch startet nur den Vorschlag); `AUTO` → Vorhaben einplanbar, Budgetreservierung vor Generierung (AP-15.8), keine automatische Aktivierung.
  3. Vorabprüfung in beiden aktiven Modi: vorhandene Skills, Tools, MCP-Bundles und Konfiguration prüfen; ist ein Skill ausreichend, kein Pluginbau; aus verweigerter Berechtigung, fehlendem Secret, Budgetlimit oder Dienstausfall entsteht kein Ersatz-Plugin.
  4. Idle Dreaming erfasst höchstens einen deduplizierten Kandidaten innerhalb seiner Mikroarbeit; Night Dreaming gibt nur freigegebene bzw. automatisch zugelassene Vorhaben weiter; bestehende Lernjob-Leases, Kostenlimits und Forget-Invalidierung gelten; keine rekursive Evidenz aus generiertem Code oder Testläufen.
  5. Moduswechsel-Wirkungen über `reconcile` auf der scope-eigenen `DevelopmentQueue`-Instanz an Config-Reload und Neustart verdrahten (Bestandslogik, Abschnitt 4).
- **Produktive Verdrahtung (Eingang → Senke):** Bedarfsauslöser (Turn, `/plugins create`, Lernjob, Delegation, Idle/Night) → `DevelopmentGate.classify_need` → je nach Modus: nichts / `propose` + `render_book` auf der `DevelopmentQueue`-Instanz / Einplanung mit Reservierung → sichtbare Ansichten (AP-15.8 Oberflächenanteil).
- **Fehlercodes und Sicherheitsgrenzen:** `proposals_mode_off`, `invalid_proposal`, `proposal_rejected_locked`; der Modus kommt ausschließlich aus der typisierten Config — keine Änderung durch Agenten, Skills, Dreaming oder vorgeschlagene Dateien.
- **Tests (exakte Pfade, Negativfälle):** `tests/component/test_development_modes.py` mit zählendem Mock-Modeladapter: dieselbe Ausgangsaufgabe in allen drei Modi; `OFF` → null Proposals, null Modellaufrufe, Skill-Review unverändert; `APPROVAL` → genau ein Datenbankeintrag und **null** zusätzliche Modellaufrufe vor Go (Zähler == 0), Vorschlag dauerhaft im Buch; `AUTO` → planbar mit reserviertem Budget, keine Aktivierung; `plugins.enabled=false` mit `mode=auto` → effektiv `OFF`; Moduswechsel `auto`→`approval` stoppt offene automatische Entwicklung und fordert mit neuer Revision ein Go an; `approval`→`auto` genehmigt alte Vorschläge nicht rückwirkend; abgelehnte Kennung bleibt in allen Modi gesperrt.
- **Akzeptanzkriterien (messbar):** (1) `DESIGN.md` §14 Plugin-Abnahme Punkt 5 „Dieselbe Ausgangsaufgabe in allen Modi prüfen. Auto ist direkt planbar. Approval erzeugt vor Go null zusätzliche Modellaufrufe und nur einen Dateieintrag. Off erzeugt weder Pluginvorschlag noch Entwicklungsaufruf und lässt Skill-Review unverändert.“ automatisiert grün; (2) `BUILD_PLAN.md` Etappe 15 Modus-Tabelle vollständig abgedeckt.
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_development_modes.py` | Ergebnis: ____ | Boundary-Nachweis: Modellaufrufzähler am Mock-Provider ____

### AP-15.5 — `/ideas`- und `/plugins`-Befehle revisionsgebunden

- **Voraussetzungen und Dateien:** AP-15.2, AP-15.4, Phase 5/6/7 (Command-Dispatcher, Kanäle). Dateien: `src/bloodclaw/commands/registry.py` (MODIFY; ADD-Owner Phase 5), `src/bloodclaw/commands/dispatcher.py` (MODIFY; ADD-Owner Phase 5), `src/bloodclaw/tui/settings.py`, `src/bloodclaw/web/server.py`, `src/bloodclaw/i18n/locales/de.ftl`, `tests/component/test_ideas_commands.py`, `tests/system/test_ideas_dialog.py`.
- **Implementierungsschritte (Reihenfolge):**
  1. `/ideas` als reservierten Kernbefehl mit `build/later/reject/reset` registrieren; Kompatibilitätsaliase aus `COMMANDS.md` (`/plugins proposals|go|later|reject`) auf **denselben Handlern** abbilden.
  2. **`/plugins mode`, `/plugins create <Aufgabe>`, `/plugins drafts`** gemäß Phase-5-Matrix §4a registrieren (ownend Phase 15) — immer zusammen mit ihren Handlern aus Abschnitt 6.3 im selben Paket (`CommandDispatcher.assert_complete()` blockiert Registry-Einträge ohne Handler).
  3. Handler gemäß Abschnitt 6.3 implementieren: jeder Dialog lädt den aktuellen Eintrag und bindet die Bestätigung an dessen Revision (ARCHITECTURE §4 „Befehlsverarbeitung und Telegram“); nur diese Revision darf an `decide`/`defer` gehen; bei Konflikt Eintrag erneut anzeigen.
  4. `ideas_build`: zeigt Nutzen, Rechte und Tokenlimit; bei Bestätigung `decide(..., 'go')` + `grant_development` (einmalig beanspruchbar); ein Go erteilt keine Test-, Aktivierungs- oder zusätzlichen Toolrechte.
  5. `ideas_later`: `defer` mit Revision, `days` 1–3650 Default 7; die Autorisierung ist an die konkrete Dauer gebunden (`authorize(row, f"defer:{days}")` aus dem Bestand).
  6. `ideas_reject`: `decide(..., 'reject')` mit Revision; hinterlässt den inhaltsfreien Sperrvermerk (Bestandslogik: Summary/Reason/Zeiten/Cursor/Tokenlimit geleert).
  7. `ideas_reset`: nur Eigentümer über die **Owner-Route gemäß `DESIGN.md` §10.5.4** (`/ideas reset` oder Buchverwaltung unter Einstellungen → Integrationen → Plugins → Entwicklung); `preview_reset` zeigt Gesamtzahl, gesperrte Kennungen und freigegebene/laufende Arbeiten; Standardaktion **Abbrechen**; separate Bestätigung „Buch vollständig löschen“ binnen 120 s → `reset` mit `authorize_reset`; alte Entscheidungen und laufende Freigaben verlieren ihre Gültigkeit.
  8. Oberflächen: TUI-Vorschlagsansicht (zuerst offene, dann verschobene Einträge) und Web-UI-Leseansicht mit denselben Entscheidungen hinter CSRF/Origin/Rolle; Reset über dieselbe Owner-Route in TUI, Kanal und aktivierter Web-UI (mit Eigentümer-Recht) — nicht auf lokale TUI/CLI beschränkt.
- **Produktive Verdrahtung (Eingang → Senke):** Nutzereingabe (TUI/Telegram-Button/Web) → Command-Dispatcher → Handler → `DevelopmentQueue` (Storage-Worker-Thread) → atomare Markdown-Sicht + Antwort an die Oberfläche; Telegram-Buttons sind kurze opake Verweise, das Gateway prüft Empfänger, Aktion, Revision, Ablauf und Policy und verbraucht eine Entscheidung atomar genau einmal.
- **Fehlercodes und Sicherheitsgrenzen:** `proposal_revision_stale`, `proposal_decision_denied`, `deferral_denied`, `decision_denied`, `proposal_reset_denied` (einziger Reset-Code gemäß Baseline, inkl. abgelaufenem 120-s-Fenster), `invalid_plugin_policy` (bei `/plugins mode` mit ungültigem Wert), `proposals_mode_off` (bei `/plugins create` im Modus off), `surface_forbidden`; Nachrichten- oder Button-Timeouts erteilen keine Freigabe und löschen nichts.
- **Tests (exakte Pfade, Negativfälle):** `tests/component/test_ideas_commands.py`: build/later/reject mit korrekter Revision erfolgreich; veraltete Revision → `proposal_revision_stale` und unveränderter Bestand; `later` mit 0 oder 3651 Tagen → Ablehnung; Default 7 Tage; Kompatibilitätsaliase liefern identisches Ergebnis wie die `/ideas`-Formen; **`/plugins mode`** zeigt den effektiven Modus und ändert ihn nur als Betreiber (Nicht-Berechtigter → Ablehnung; ungültiger Wert → `invalid_plugin_policy`); **`/plugins create`** im Modus `approval` → genau ein Vorschlag mit null Modellaufrufen (Zähler), im Modus `off` → `proposals_mode_off`; **`/plugins drafts`** listet Entwürfe lesend ohne Mutation. `tests/system/test_ideas_dialog.py` (simulierter Telegram-Adapter + TUI): alter Button nach Revisionerhöhung → wirkungslos; fremder Benutzer → `proposal_decision_denied`; Doppelzustellung desselben Buttons → genau eine Wirkung; Neustart zwischen Anzeige und Decision → alte Revision ungültig; Reset ohne separate Bestätigung → nichts gelöscht; Reset mit Bestätigung nach 121 s → `proposal_reset_denied` (Baseline-Code).
- **Akzeptanzkriterien (messbar):** (1) `DESIGN.md` §14 „Vorschlagsbuch“ („Kurzbefehle ohne Revision und veraltete Buttons prüfen. Abbruch, falsche Route, fremder Benutzer, geänderter Bestand, Timeout und Wiederholung dürfen nichts löschen. Nach bestätigtem Reset und Neustart bleiben Buch und Sperren leer. Alte Freigaben bleiben auch bei gleicher Kennung ungültig.“) automatisiert grün; (2) `COMMANDS.md`-Bereibtabelle `/ideas` vollständig implementiert.
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_ideas_commands.py tests/system/test_ideas_dialog.py` | Ergebnis: ____ | Boundary-Nachweis: simulierter Kanal-Adapter + TUI-Renderer ____

### AP-15.6 — Reminder nur mit neuer Evidenz und Ruhefristen

- **Voraussetzungen und Dateien:** AP-15.2, AP-15.4, Phase 9 (Scheduler), Phase 10 (Evidenz-Cursor). Dateien: `src/bloodclaw/learning/pipeline.py` (MODIFY), `src/bloodclaw/jobs/cron.py` (MODIFY; ADD-Owner Phase 9), `src/bloodclaw/extensions/plugins/proposals.py` (Feinschliff), `tests/integration/test_reminder_flow.py`.
- **Implementierungsschritte (Reihenfolge):**
  1. Lernpipeline: nach autorisierter abgeschlossener Aufgabe mit verifiziertem Bedarf `record_need(slug, revision, cursor, reason)` auf der scope-eigenen `DevelopmentQueue`-Instanz aufrufen — nur im Modus `approval`, nur mit streng steigendem Evidenzcursor aus dem geordneten Lernstrom, Reason ≤ 240 Zeichen redigiert; eine Wiederholung derselben Evidenz zählt nicht. Die Evidenz selbst wird in Phase 10 vor Anlage über `RevocationService.is_revoked` fail closed geprüft (fehlende/unlesbare Schutz-DB → `RevocationError`, nie `False`; `revocation_store_missing` blockiert bei vorhandenem Gateway-Bestand bereits den Start).
  2. Scheduler `jobs/cron.py` (Phase 9): im zulässigen privaten Dialog höchstens eine fällige Idee pro Lauf über `take_reminder` beanspruchen; die SQLite-Transaktion verbraucht den Erinnerungsgrund genau einmal (Beleg der Bereitstellung, nicht der Zustellung).
  3. Ruhefristen durchsetzen (Bestandslogik): ohne Verschiebung frühestens 7 Tage nach Erfassung, sonst zum gewählten Zeitpunkt, in beiden Fällen frühestens 7 Tage nach der letzten Wiedervorlage; vor Versand Modus, Berechtigung, Bedarf, Revision, offene Entscheidung und Ruhezeiten erneut prüfen; bei Unsicherheit verwerfen.
  4. Kein zweiter Versand bei fehlgeschlagener Zustellung; die Markdown-Sicht wird beim Abgleich aktualisiert; ohne neuen Bedarf bleibt der Agent still (kein wiederkehrendes Nachfragen allein wegen Zeitablaufs).
  5. Nach endgültiger Ablehnung: weder Buchinhalt noch Wiedervorlage für die Kennung (`record_need` und `take_reminder` wirken nicht auf `rejected`).
- **Produktive Verdrahtung (Eingang → Senke):** Abgeschlossener Turn → Evidenz (Phase 10) → `record_need` → `plugin_proposals.reason/evidence_cursor` → Scheduler-Takt → `take_reminder` → private Dialognachricht mit den drei Aktionen Go/Später/Ablehnen.
- **Fehlercodes und Sicherheitsgrenzen:** `reminder_not_due`, `evidence_cursor_stale`, `invalid_evidence`, `proposals_mode_off`; keine separaten Modellaufrufe für die Wiedervorlage.
- **Tests (exakte Pfade, Negativfälle):** `tests/integration/test_reminder_flow.py` mit injizierter Uhr: Vorschlag ein Jahr unbeantwortet lassen → vor Fristablauf kein Hinweis; nach Neustart zurückstellen möglich; neue Evidenz mit Cursor 4 → Reminder nach Ruhefrist; dieselbe Evidenz (Cursor 4) zweimal einspielen → höchstens eine Wiedervorlage; Cursor 5 mit noch laufender Ruhefrist → kein Reminder; nach Ablehnung weder `record_need`-Wirkung noch Reminder; Modi `auto`/`off` → `record_need` false und `take_reminder` `None`.
- **Akzeptanzkriterien (messbar):** (1) `DESIGN.md` §14 Plugin-Abnahme Punkt 4 („Vor Fristablauf kein Hinweis, danach nur mit neuer Evidenz. Dieselbe Evidenz zweimal einspielen, höchstens eine Wiedervorlage erwarten.“) automatisiert grün; (2) `BUILD_PLAN.md` Etappe 15 Abnahme „Über `/ideas` verschieben, nach neuem Bedarf erneut anbieten“ belegt.
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/integration/test_reminder_flow.py` | Ergebnis: ____ | Boundary-Nachweis: injizierte Uhr + echter Scheduler-Lauf ____

### AP-15.7 — Reset mit 120-s-Bestätigung und `proposal_epoch`

- **Voraussetzungen und Dateien:** AP-15.5. Dateien: `src/bloodclaw/extensions/plugins/proposals.py` (Reset-Pfad), `src/bloodclaw/commands/dispatcher.py` (`ideas_reset`), `tests/component/test_proposals_store.py` (MODIFY), `tests/system/test_ideas_dialog.py` (MODIFY).
- **Implementierungsschritte (Reihenfolge):**
  1. Bestandsprüfung für die Bestätigung portieren und an die Gateway-Identität binden: `preview_reset()` auf der scope-eigenen Instanz erzeugt eine flüchtige Vorschau (Gesamtzahl, Sperren, aktive Freigaben, Fingerprint über den Bestand des `(owner, agent)`-Scopes, Ablauf in 120 s), gebunden an Eigentümer, Agent und Owner-Route.
  2. `reset(preview, *, confirmed=True)` verlangt: identisches Preview-Objekt, `confirmed is True`, Uhr < `expires`, unveränderter Fingerprint (jede Bestandsänderung invalidiert), `authorize_reset(preview) is True`; **jede** Ablehnung wirft `PermissionError("proposal_reset_denied")` — das ist gemäß Baseline der einzige stabile Reset-Code (inkl. abgelaufenem 120-s-Fenster und verändertem Fingerprint); der konkrete Grund wird als i18n-Meldung/Log ausgegeben.
  3. Im seriellen Besitzer unter SQLite-Schreibsperre die alte `proposal_epoch.floor` lesen, bei fehlender Zeile gilt 1. Neue Untergrenze als `max(floor, max(revision)) + 1` je Scope berechnen. Markdown und temporäre Sicht zuerst entfernen. Bei Dateifehler zurückrollen, kein Widerruf. Danach mit `RevocationService.record(kind="grant", subject_kind="proposal_book_epoch", subject_ref=str(old_floor), owner_scope=scope, reason_code="book_reset", created_at=now)` ohne Ablauf nur den gehashten alten Epochenschlüssel sperren. Erst nach bestätigtem Eintrag alle Vorschläge und Entwicklungsfreigaben des Scopes entfernen und neue Untergrenze im Gateway-Store committen. Kein Modell- oder Netzwerkaufruf in dieser Sequenz.
  4. Bei einem Fehler vor dem Widerruf aus dem gültigen Stand neu rendern. Nach dem dauerhaften Widerruf ist der Vorgang unwiderruflich. Vor Ansicht, Dispatch und nach Crash die lokale Epoche prüfen. Ist sie gesperrt, die Bereinigung aus dem noch vorhandenen Bestand abschließen, ohne einen zusätzlichen Reset auszulösen. Kein Wiederaufbau aus Markdown. Beim Restore einer älteren gesperrten Epoche das Buch verwerfen und nur eine verifizierte neuere Untergrenze aus dem aktuellen Bestand übernehmen. Ohne belegte sichere Untergrenze den betroffenen Scope sperren. Kein Rückfall auf 1.
  5. Worker prüfen `can_continue` vor jedem weiteren Schritt und verwerfen späte Ergebnisse; alte Buttons und Worker bleiben auch bei erneut verwendeten Kennungen ungültig (Floor-Wirkung in AP-15.5 getestet).
- **Produktive Verdrahtung (Eingang → Senke):** `/ideas reset` **oder Buchverwaltung** (Owner-Route gemäß `DESIGN.md` §10.5.4, nur Eigentümer — in TUI, Kanal und aktivierter Web-UI hinter CSRF/Origin/Rolle, nicht auf lokale TUI/CLI beschränkt) → Vorschau-Dialog → separate Bestätigung „Buch vollständig löschen“ → `reset` → Storage-Worker-Transaktion → gelöschte Sicht + erhöhter Floor.
- **Fehlercodes und Sicherheitsgrenzen:** `proposal_reset_denied` (einziger Code); auch bei deaktivierter Entwicklung ist die Löschung zulässig (Bestandsverhalten); keine automatische Löschung durch Agent, Skill oder Dreaming.
- **Tests (exakte Pfade, Negativfälle):** `tests/component/test_proposals_store.py` (MODIFY): Reset ohne Bestätigung, mit `confirmed=False`, nach 120 s, nach Bestandsänderung zwischen Preview und Reset, durch Nicht-Eigentümer — alles mit `proposal_reset_denied` abgelehnt und Bestand unverändert; erfolgreicher Reset leert Buch und Sperren, erhöht den Floor; neuer Vorschlag mit alter Revision wird abgelehnt; `tests/system/test_ideas_dialog.py` (MODIFY): Reset-Dialog mit Standardaktion Abbrechen über beide Owner-Routen (`/ideas reset` und Buchverwaltung); nach bestätigtem Reset und Neustart bleiben Buch und Sperren leer; alte Freigaben (Grants mit `consumed=0`) werden durch den Reset invalidiert (`can_continue` false). Zusätzlich `tests/integration/test_proposal_reset_restore.py` mit Absturz vor und nach externem Widerruf, fremdem Scope, älterer Sicherung und Wiederanlage derselben Kennung. Kein alter Button, kein alter Worker und kein erneuter Hinweis aus dem alten Buch.
- **Akzeptanzkriterien (messbar):** (1) `AGENTS.md` „Vorschlagsbuch“ („Nur der Eigentümer darf es nach separater, einmaliger Bestätigung vollständig zurücksetzen. Alte Entscheidungen und laufende Freigaben verlieren ihre Gültigkeit.“) strukturell nachgewiesen; (2) `DESIGN.md` §10.5.4 „Buch vollständig löschen“ inkl. 120-s-Fenster und Standardaktion Abbrechen automatisiert grün.
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_proposals_store.py -k reset` | Ergebnis: ____ | Boundary-Nachweis: echter Storage-Worker + injizierte Uhr ____

### AP-15.8 — Entwicklungsworker: Tokenlimit, Abbruchpfad, Entwürfe nach Autorenskill

**Zusätzliche Abnahme** — Die Modusmatrix, Budgetgrenzen und die phasenübergreifende Lernkette aus Abschnitt L am tatsächlichen Entwicklungsworker prüfen. [Vertrag P](coverage.md#p--module-plugin-sdk-und-entwicklung).

- **Voraussetzungen und Dateien:** AP-15.4, AP-15.5, Phase 14 (`PluginHost`), Phase 4 (`BudgetEnforcer` mit kanonischer Signatur, `Router.for_turn`/`BoundRouterAdapter`), Phase 9 (Attribution `agent_alias`/`task_id`/`goal_id` an `check_and_reserve`), Phase 1 (`TurnResult.session_id` Pflichtfeld), Phase 3 (`ToolHandler.call(arguments, *, call_id, model_output_context)`). Dateien: `src/bloodclaw/extensions/plugins/development.py` (`DevelopmentWorker`), `src/bloodclaw/usage/budget.py` (MODIFY: nur abgeleitete Sicht `tokens_under_reference`, PE-15-5), `src/bloodclaw/tui/settings.py`/`web/server.py` (Entwurfsansichten), `tests/integration/test_development_worker.py`, `tests/manual/plugin_development_acceptance.md`.
- **Implementierungsschritte (Reihenfolge):**
  1. `DevelopmentWorker.run` implementieren: Start nur nach `claim` (Go bzw. auto-Planung) und `grant_development`; vor **jedem** Modellaufruf `can_continue` prüfen (Abbruchpfad, Instanz-Scope) und jeden Schritt ausschließlich als Turn über `run_turn(..., model=router.for_turn(profile_name=..., ctx=..., role="plugin_development", owner_scope=PrincipalRegistry.make_owner_scope(owner, agent), trace_id=..., boot_id=..., max_tokens=restlimit, reference=grant_ref), ...)` ausführen — innerhalb von `run_turn` gilt die eindeutige Loop-Kette `run_turn` → `BoundRouterAdapter.complete` → aggregierende `execute_with_attribution` → `stream_with_attribution` → `HttpModelAdapter.stream` (direkte `BoundRouterAdapter.stream`-Nutzung nur für eigene Streaming-Oberflächen außerhalb von `run_turn`; kein zweiter Loop, kein äußerer Router-Aufruf); der `BoundRouterAdapter` reserviert darin über `BudgetEnforcer.check_and_reserve(max_cost_usd, *, role, provider, model, max_tokens=None, reference=None, agent_alias=None, task_id=None, goal_id=None)` in `storage.run_serial` mit BEGIN IMMEDIATE die maximale Belastung gegen Rest-Tokenlimit (über `max_tokens`, zusätzlich gegen optional konfigurierte `BudgetLimits.daily_tokens`/`monthly_tokens`) **und** Eigentümerbudget (über `max_cost_usd`) (PE-15-5); ohne ausreichendes Budget keinen Aufruf starten (`proposal_budget_exceeded` bzw. `token_reservation_exceeded`/`daily_tokens_exceeded`/`monthly_tokens_exceeded` aus Phase 4). Ein äußerer `execute_with_attribution`-Aufruf um `run_turn` (oder um `AgentCore`) ist **verboten** und durch `test_no_duplicate_model_call_around_turn` abzusichern. `reference` = `grant_ref` (gebildet als `"v1:" + json.dumps(["plugin_development_grants", owner, agent, slug, revision], ensure_ascii=False, separators=(",", ":"))`) ist Proposal-Korrelation über den Lookup-Index `idx_usage_reservations_reference`, **nicht eindeutig**, kein Idempotenzschlüssel, keine Retry-Freigabe: mehrere Versuche (auch Fallback) mit derselben `reference` sind zulässig, jeder erhält eine neue `reservation_id` und wird separat budgetiert, aber **niemals automatisch wiederholt**; es gibt keine `duplicate_reference_conflict`-Prüfung.
  2. Nach jeder Antwort `reconcile` mit tatsächlicher Usage und `reservation_id` (jeder neue `UsageEntry`-Schreibvorgang verlangt `reservation_id`, sonst `reservation_id_required`); `agent_alias`/`task_id`/`goal_id`/`requested_provider`/`requested_model` werden von `reconcile`/`reconcile_failed` aus der Reservierung übernommen (Phase 9), nicht separat neu übergeben; abgebrochene/unbekannte Aufrufe konservativ belasten (`reconcile_failed`); tatsächliche Tokens über dem reservierten `max_tokens` werden voll gebucht und als `token_reservation_exceeded` sichtbar gemeldet, nie abgeschnitten; das Limit umfasst Eingabe- und Ausgabetokens aller beteiligten Aufrufe einschließlich Rechercheauswertung, Code, Begleit-Skill, Testauswertung und Korrekturen; eine Erhöhung erfordert eine neue explizite Entscheidung (neue Revision + Go).
  3. Entwürfe ausschließlich nach `skills/plugin-author/SKILL.md` erzeugen: frischer privater Arbeitsordner außerhalb des Watch-Ordners und außerhalb des aktiven Pluginpfads; ein Plugin je Ordner mit `plugin.toml`, `main.py`, `skills/<slug>/SKILL.md`, `tests/test_plugin.py`; bei Anforderungen über den SDK-Vertrag hinaus (api_version 1) den fehlenden Vertrag benennen und zur Prüfung vorlegen statt eigene Erweiterungen einzubauen.
  4. Vor jedem teuren Schritt und vor Veröffentlichung des Entwurfs aktuelle Policy, Revision, Abbruch, Herkunft und Budget erneut prüfen; Moduswechsel, Widerruf oder erschöpftes Budget stoppen den Lauf; späte Ergebnisse werden verworfen; kein Lernjob verwendet eigene Tests als Betreiberfreigabe.
  5. Übergang zur Laufzeit: der fertige Entwurf wird über den Phasen-14-Pfad (`PluginLoader.scan` auf einem Entwurfsordner bzw. `/plugins install`) zum **Kandidaten**; Aktivierung bleibt der unabhängige Freigabeprozess aus Phase 14 AP-14.7 — der Ersteller aktiviert niemals selbst.
  6. Oberflächen: Entwurfsansicht in TUI/Web-UI (Diff Code ↔ Anleitung, Beispielaufruf, erwartete Antwort, Rechte, echte Testresultate; fehlende Ergebnisse als ungeprüft gekennzeichnet); `tests/manual/plugin_development_acceptance.md` als Protokoll für die `DESIGN.md` §14 Plugin-Abnahme Punkte 4–6.
- **Produktive Verdrahtung (Eingang → Senke):** Go (`/ideas build`) oder auto-Planung → `claim` + `grant_development` → `DevelopmentWorker.run` → pro Schritt: `can_continue` → `run_turn` mit `model=router.for_turn(..., max_tokens=restlimit, reference=grant_ref)` → Loop-Kette `BoundRouterAdapter.complete` → `execute_with_attribution` → `stream_with_attribution` → `HttpModelAdapter.stream` (darin `check_and_reserve` mit BEGIN IMMEDIATE in `run_serial`; kein zweiter Loop, kein äußerer Router-Aufruf) → `reconcile` mit `reservation_id` → Datei schreiben im Entwurfsordner → `finish` → Kandidat für Phase 14.
- **Fehlercodes und Sicherheitsgrenzen:** `proposal_budget_exceeded`, `token_reservation_exceeded`, `daily_tokens_exceeded`, `monthly_tokens_exceeded`, `reservation_id_required`, `development_not_approved`, `development_stale`, `development_aborted`, `not_approved`, `stale_development`; keine Aktivierung durch den Ersteller; keine Rechteausweitung durch Thinking/Ultra/Uncensored/Dreaming/Delegation; `reference` löst nie eine automatische Wiederholung aus.
- **Tests (exakte Pfade, Negativfälle):** `tests/integration/test_development_worker.py` mit zählendem Mock-Provider und injizierter Uhr: Go mit Tokenlimit 500 → Worker bricht beim Überschreiten ab (`proposal_budget_exceeded`/`token_reservation_exceeded`), Ledger zeigt konservative Belastung mit `reservation_id` je Eintrag; Eigentümerbudget erschöpft → kein Aufruf; **kein doppelter Modellaufruf**: `test_no_duplicate_model_call_around_turn` sichert ab, dass um `run_turn` kein äußerer `execute_with_attribution`-Aufruf liegt (Zähler == Anzahl tatsächlicher Turns); **Reference-Semantik**: zwei nacheinander autorisierte Versuche mit derselben `reference` erhalten je eine eigene `reservation_id` und werden separat budgetiert (Summe unter `reference` über `tokens_under_reference` nachweisbar), eine wiederholte `reference` löst **keine** automatische Wiederholung aus; Moduswechsel mitten im Lauf → Abbruch und Verwerfen des Entwurfsstands; veraltete Revision nach zwischenzeitlichem `defer` → `development_stale`; Nutzerunterbrechung (Preemption) → Abbruch ohne Veröffentlichung; `forget` auf die Quellsession invalidiert den Lauf — geprüft ausschließlich über den keyword-only Phase-3-Vertrag `revocations.is_revoked(*, kind="memory_source", subject_kind="session", subject_ref=<ref-der-quellsession>, owner_scope=scope.owner_scope, now=now)` (konkrete Klasse `RevocationService` aus `src/bloodclaw/storage/revocations.py`, ADD-Owner Phase 3; kandidatenbasiert über die bekannte Quellsession, niemals Rohquellen aus der Schutz-DB listen) gegen die geschützte `protection/revocations.sqlite`, fail closed (fehlende/unlesbare Schutz-DB → `RevocationError` statt `False`; bei vorhandenem Gateway-Bestand und fehlender Schutz-DB blockiert `revocation_store_missing` bereits den Start, niemals still ein leerer Schutzstand), nicht über `memory_tombstones`; Entwurf enthält genau die vier Pflichtdateien und besteht `ManifestChecker.check` (Phase 14); Turns tragen `TurnResult.session_id`, Tool-Aufrufe laufen über `ToolHandler.call(arguments, *, call_id, model_output_context)`; Lerntrace mit wiederholtem Bedarf erzeugt höchstens einen Kandidaten; ein abgelehnter Tool-Aufruf erzeugt keinen (`DESIGN.md` §14 Punkt 6).
- **Akzeptanzkriterien (messbar):** (1) `DESIGN.md` §14 Plugin-Abnahme Punkte 5–6 („Manipulierte Datei, veraltetes Go, Doppelzustellung, Neustart, Moduswechsel im Lauf und erschöpftes Limit testen“; „Lerntrace mit wiederholtem Bedarf erzeugt höchstens einen Kandidaten. Ein abgelehnter Tool-Aufruf erzeugt keinen. Nutzerunterbrechung und Forget verhindern Veröffentlichung. Kein Lernjob darf eigene Tests als Betreiberfreigabe verwenden.“) automatisiert grün; (2) `BUILD_PLAN.md` Etappe 15 Abnahme „Nach Neustart fehlen Vorschläge und Sperren. Alte Buttons und Worker bleiben auch bei gleicher Kennung ungültig. Bereits installierte Plugins bleiben bestehen.“ belegt (letzteres über Phasen-14-Regressionstests).
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/integration/test_development_worker.py` | Ergebnis: ____ | Boundary-Nachweis: echter Worker-Lauf mit Mock-Provider und Ledger ____
  - [ ] Revision: ____ | Befehl: Protokoll `tests/manual/plugin_development_acceptance.md` ausführen | Ergebnis: ____ | Boundary-Nachweis: ____

## 9. End-to-End-Abläufe

1. **Hauptpfad approval:** Autorisierter Turn mit verifiziertem Bedarf → Evidenz → `DevelopmentGate.classify_need` (Modus `approval`) → `DevelopmentQueue.propose` aus vorhandener Evidenz (null Modellaufrufe) → `render_book` → Betreiber öffnet `/ideas` → `/ideas build <slug>` mit Revision → `decide('go')` + `grant_development` → `DevelopmentWorker.run` mit Reservierung je Schritt über `run_turn` mit `model=router.for_turn(..., max_tokens=restlimit, reference=grant_ref)` → Entwurf im privaten Ordner → `finish` → Kandidat über Phasen-14-Pfad → unabhängige Aktivierungsfreigabe (Phase 14) — nicht durch den Ersteller.
2. **Fehlerpfad erschöpftes Limit:** Worker reserviert vor dem nächsten Aufruf → Restlimit reicht nicht → `proposal_budget_exceeded`/`token_reservation_exceeded` → Lauf endet sichtbar, bisherige Teilergebnisse bleiben Entwurf, keine Veröffentlichung; Erhöhung nur über neue Revision mit expliziter Entscheidung.
3. **Abbruch durch Moduswechsel:** `auto` → `approval` während der Entwicklung → `reconcile` setzt den Eintrag auf `pending` mit Revision+1 → `can_continue` false → Worker verwirft späte Ergebnisse → Betreiber muss mit neuer Revision ein Go erteilen.
4. **Neustart:** Gateway startet → `reconcile` je `(owner, agent)` → offene Vorschläge und Sperren aus `gateway.sqlite` wieder da; Markdown-Sicht wird aus dem Bestand neu erzeugt; laufende Entwicklung wird nicht automatisch fortgesetzt (Claim erforderlich).
5. **Reminder:** Neue Evidenz mit höherem Cursor → `record_need` → Ruhefrist abwarten → Scheduler `jobs/cron.py` ruft `take_reminder` → genau eine private Nachricht mit Go/Später/Ablehnen → Grund verbraucht; fehlgeschlagene Zustellung erzwingt keinen zweiten Versand.
6. **Endgültige Ablehnung:** `/ideas reject <slug>` mit Revision → inhaltsfreier Sperrvermerk (Summary/Reason/Zeiten/Cursor/Tokenlimit geleert) → zukünftige `propose`/`record_need`/`take_reminder` für die Kennung wirkungslos.
7. **Reset:** Eigentümer über die Owner-Route (`/ideas reset` **oder** Buchverwaltung gemäß `DESIGN.md` §10.5.4) → Vorschau (Gesamtzahl/Sperren/aktive Freigaben) → separate Bestätigung binnen 120 s → Transaktion: Floor erhöht, Zeilen gelöscht, Sicht entfernt → alte Buttons/Grants ungültig; Plugins, Skills, Modus und Kostenhistorie bleiben unverändert.

## 10. High-Throughput-Teststrategie

- **Gebündelte Änderungen:** git mv, Scope-Erweiterung und Migration werden als zusammenhängender Satz gelesen (Bestandsdatei vollständig) und in einem Durchgang umgesetzt; die 13 portierten Tests dienen als sofortige Regression nach jedem Teilschritt.
- **Gezielte Paketprüfungen:** Pro Arbeitspaket genau die genannten Testdateien; Bestandsregression über `python3 -B -m unittest discover -s tests/component -p 'test_plugin_development.py'` (Muster aus `BUILD_PLAN.md`); keine projektweiten Läufe zwischen Einzeländerungen.
- **Abschlusslauf pro PR:** vollständige Typprüfung, Offline-Suite (`-m "not live"`) und Replay gemäß `BUILD_PLAN.md`.
- **Echte SQLite-Nutzung:** Alle Store-, Migrations- und Import-Tests gegen echte `gateway.sqlite`-Dateien (WAL); Transaktions- und Rollbackfälle mit echten Dateioperationen (u. a. Verzeichnis-statt-Datei-Fall aus dem Bestands test).
- **Injizierte Zeit/Zufall/Provider:** Uhr für Ruhefristen/120-s-Fenster, deterministischer Stichproben-Zufall für den Importvergleich, zählender Mock-Provider für die Null-Modellaufrufe-Aussage und Budgetfälle; Cancel-/Timeout-/Spätantwort-Fälle Pflicht in `test_development_worker.py`.

## 11. User-Boundary-Matrix

| Nutzeraktion | Äußerste Grenze | Umgebung/Viewport | Erwartung | Erforderlicher Beweis |
|---|---|---|---|---|
| `/ideas` öffnen (Buch mit offenen/verschobenen Ideen) | Command-Dispatcher + `DevelopmentQueue` | TUI 80×24, Kanal | Offene vor verschobenen Einträgen; Revision je Eintrag sichtbar | `tests/system/test_ideas_dialog.py` |
| `/ideas build <slug>` mit Revision | Approval-Frontdoor + Store | TUI/Kanal | Go nur für angezeigte Revision; Grant einmalig beanspruchbar; keine Aktivierung | `tests/component/test_ideas_commands.py` |
| `/ideas later <slug> [Tage]` | Store | TUI/Kanal | Default 7; 1–3650; Revision+1; Erinnerungsgrund verworfen | `tests/component/test_ideas_commands.py` |
| `/ideas reject <slug>` | Store | TUI/Kanal | Inhaltsfreier Sperrvermerk; keine weiteren Hinweise | `tests/component/test_proposals_store.py` |
| `/ideas reset` **oder Buchverwaltung** mit separater Bestätigung | Eigentümer-Dialog (Owner-Route gemäß DESIGN §10.5.4) + Store | TUI/Kanal/aktivierte Web-UI mit Eigentümer-Recht | Vorschau mit Zahlen; Abbrechen ist Default; 120-s-Fenster; Floor steigt; alle Ablehnungen mit `proposal_reset_denied` | `tests/component/test_proposals_store.py` + `tests/system/test_ideas_dialog.py` |
| `/plugins mode [auto\|approval\|off]` | Command-Dispatcher + Config | TUI/Kanal | Effektiven Modus anzeigen; Änderung nur als Betreiber; ungültiger Wert → `invalid_plugin_policy` | `tests/component/test_ideas_commands.py` |
| `/plugins create <Aufgabe>` | `DevelopmentGate` + Store | TUI/Kanal | Modus beachtet: approval → genau ein Vorschlag mit null Modellaufrufen; off → `proposals_mode_off`; keine Aktivierung | `tests/component/test_ideas_commands.py` + `tests/component/test_development_modes.py` |
| `/plugins drafts` | `DevelopmentWorker`-Sicht (lesend) | TUI/Kanal/Web | Entwürfe mit DraftResult-Status, Digest und Tokens; keine Mutation | `tests/component/test_ideas_commands.py` |
| Alter Telegram-Button nach Revisionerhöhung | Kanaladapter + Gateway-Prüfung | simulierter Kanal | Wirkungslos; genau-einmal-Verbrauch | `tests/system/test_ideas_dialog.py` |
| Reminder-Nachricht im privaten Dialog | Scheduler `jobs/cron.py` + Store | simulierter Kanal | Nur mit neuer Evidenz und nach Ruhefrist; genau eine Idee pro Lauf | `tests/integration/test_reminder_flow.py` |
| Entwicklungslauf mit Tokenlimit | `DevelopmentWorker` + `run_turn` mit `router.for_turn(...)` (`BoundRouterAdapter`) + `BudgetEnforcer` | Integration | Reservierung vor jedem Aufruf innerhalb des Bound-Views über `check_and_reserve(max_cost_usd, *, role, provider, model, max_tokens=None, reference=None, agent_alias=None, task_id=None, goal_id=None)`; kein äußerer `execute_with_attribution` um `run_turn` (`test_no_duplicate_model_call_around_turn`); `reference` als nicht eindeutige Proposal-Korrelation (jeder Versuch neue `reservation_id`, keine automatische Wiederholung); Abbruch bei Erschöpfung; konservative Belastung | `tests/integration/test_development_worker.py` |
| Entwurf nach Go | Dateisystem + `ManifestChecker` | Integration | Genau vier Pflichtdateien im privaten Ordner; besteht statische Prüfung; keine Aktivierung | `tests/integration/test_development_worker.py` |
| Kompatibilitätsaufruf `/plugins go <slug> <rev>` | Command-Registry | TUI/Kanal | Identischer Handler wie `/ideas build`; veraltete Revision abgelehnt | `tests/component/test_ideas_commands.py` |

## 12. Definition of Done und sitzungsübergreifende Checkliste

**Definition of Done (Phase 15):** AP-15.1 bis AP-15.8 umgesetzt und an der äußersten Grenze nachgewiesen; Migration 18 integriert und Legacy-Import mit Vergleich nachgewiesen; danach existiert keine zweite Vorschlagsdatenbank (`grep`-Nachweis und Architekturprüfung) und `integrations/plugin_development.py` ist per `git mv` vollständig verlagert (`git ls-files` ohne Treffer); die Abnahme aus `BUILD_PLAN.md` Etappe 15 und die `DESIGN.md` §14 Plugin-Abnahme Punkte 4–6 sowie „Vorschlagsbuch“ sind mit benannten Tests oder Protokollzeilen belegt und in der Matrix aus Phase 16 hinterlegt; **alle 13 Tests** aus `tests/component/test_plugin_development.py` sind als MODIFY mit fachlich gleichen Assertions auf echte `gateway.sqlite` portiert und grün (kein Behaupten unveränderter Tests); `/plugins mode`, `/plugins create`, `/plugins drafts` sind registriert und an der Grenze nachgewiesen; `BUILD_PLAN.md` bleibt unverändert — Fortschritt nur in diesen Checklisten und PR-Nachweisen; Dokumentation synchronisiert.

**Sitzungsübergreifende Checkliste:**

- [ ] AP-15.1 Migration 18 und Config — Revision: ____ Ergebnis: ____
- [ ] AP-15.2 Store (git mv + owner/agent-Scope) — Revision: ____ Ergebnis: ____
- [ ] AP-15.3 Legacy-Import — Revision: ____ Ergebnis: ____
- [ ] AP-15.4 Modi-Gate — Revision: ____ Ergebnis: ____
- [ ] AP-15.5 `/ideas`- und `/plugins`-Befehle (mode/create/drafts) — Revision: ____ Ergebnis: ____
- [ ] AP-15.6 Reminder — Revision: ____ Ergebnis: ____
- [ ] AP-15.7 Reset — Revision: ____ Ergebnis: ____
- [ ] AP-15.8 Entwicklungsworker — Revision: ____ Ergebnis: ____
- [ ] `BUILD_PLAN.md`-Abnahme Etappe 15 vollständig belegt — Revision: ____ Ergebnis: ____
- [ ] `DESIGN.md` §14 Plugin-Abnahme Punkte 4–6 + Vorschlagsbuch in Matrix Phase 16 hinterlegt — Revision: ____ Ergebnis: ____
- [ ] Doku-Abgleich durchgeführt (Abschnitt 13) — Revision: ____ Ergebnis: ____

## 13. Rollback, Dokumentationsabgleich und Handoff

**Rollback (konkret):** Vor der Migration 18: Revert des PR; der Bestandsbaustein `integrations/plugin_development.py` bleibt unverändert nutzbar (der `git mv` wird mit dem Revert rückgängig). Nach der Migration 18: keine automatische Rückmigration; Schreibzugriffe stoppen, Bestand samt WAL sichern, Schema-17-Version mit verifizierter Sicherung isoliert starten; die migrierten Vorschlagszeilen bleiben in der Sicherungskopie und werden nicht reaktiviert (die alte Version kennt die Tabellen nicht); die verlagerte `DevelopmentQueue` setzt die Tabellen aus Migration 18 voraus und enthält kein `CREATE TABLE` — ein Start gegen Schema < 18 scheitert fail closed mit `StorageError`. Für eine Rückkehr auf den Bestandsbaustein wären die Zeilen aus `gateway.sqlite` in eine Bestandsdatei rückzuübertragen — das ist ein eigener, ausdrücklich zu beauftragender Migrationslauf mit demselben Vergleichsverfahren wie PE-15-2, kein automatischer Rückweg. Laufende Entwicklungen beim Rollback: Worker stoppen, Entwürfe bleiben als Dateien erhalten, Claims werden nicht wiederholt.

**Dokumentationsabgleich (verpflichtend im ersten Implementierungspaket):**

1. `ARCHITECTURE.md` §12.2.4 um den gateway-eigenen Store mit `(owner, agent)`-Scope (Klasse `DevelopmentQueue` jetzt in `src/bloodclaw/extensions/plugins/proposals.py`), die Tabelle `plugin_development_grants` und den einmaligen Legacy-Importbefehl ergänzen — PE-15-2/PE-15-3/PE-15-4.
2. `ARCHITECTURE.md` §12.2.4 Absatz „Tokenkontrolle“ um die konkrete Reservierungsverdrahtung ergänzen — PE-15-5: jeder Entwicklungsschritt läuft als Turn über `run_turn` mit `model=router.for_turn(profile_name=..., ctx=..., role="plugin_development", owner_scope=..., trace_id=..., boot_id=..., max_tokens=restlimit, reference=grant_ref)`; innerhalb von `run_turn` gilt die eindeutige Loop-Kette `run_turn` → `BoundRouterAdapter.complete` → aggregierende `execute_with_attribution` → `stream_with_attribution` → `HttpModelAdapter.stream` (direkte `BoundRouterAdapter.stream`-Nutzung nur für eigene Streaming-Oberflächen außerhalb von `run_turn`; kein zweiter Loop, kein äußerer Router-Aufruf), die Reservierung erfolgt innerhalb des Views über `BudgetEnforcer.check_and_reserve(max_cost_usd, *, role, provider, model, max_tokens=None, reference=None, agent_alias=None, task_id=None, goal_id=None)` (kanonische Signatur aus Phase 4/9) — ein äußerer `execute_with_attribution` um `run_turn`/`AgentCore` ist verboten (`test_no_duplicate_model_call_around_turn`); `reference` als nicht eindeutige Proposal-Korrelation über den Lookup-Index `idx_usage_reservations_reference` (kein Idempotenzschlüssel, keine Retry-Freigabe, jeder Versuch neue `reservation_id`), `tokens_under_reference(reference)` als abgeleitete Restlimit-Sicht, `can_continue` vor jedem Schritt; der Satz „Die Integration in das Kostenledger, den Dispatcher und den Abbruchpfad steht noch aus“ ist danach zu entfernen.
3. Migrationsregister-Host: verbindlich `src/bloodclaw/storage/migrations.py` mit `MIGRATIONS: list[str]` gemäß Phase 2 (PE-2-1) — kein eigener Doku-Abgleich mehr nötig; falls `ARCHITECTURE.md` §5/§14 oder `DESIGN.md` §13 noch `worker.py` als Register-Host nennen, ist das dort zu synchronisieren (PE-15-1).
4. `DESIGN.md` §10.5.4 bleibt Soll; die Reset-Owner-Route (`/ideas reset` **oder** Buchverwaltung) ist durch AP-15.5/AP-15.7 bereits Soll — Abweichungen beim Implementieren sind mit `DESIGN.md` abzugleichen.
5. `COMMANDS.md`-Kompatibilitätsblock ist durch AP-15.5 bereits Soll; die Befehls-Ownership (`/plugins mode`, `/plugins create`, `/plugins drafts` → Phase 15) folgt der Phase-5-Matrix §4a (PE-15-7).
6. `integrations/plugin_development.py` entfällt durch den `git mv` (PE-15-4) — der Verweis auf den neuen Pfad `src/bloodclaw/extensions/plugins/proposals.py` ist in `ARCHITECTURE.md` §12.2.4 und `README.md` zu synchronisieren; `pyproject.toml` und `.github/workflows/plugin-sdk.yml` werden gemäß AP-15.2 mit migriert. **`BUILD_PLAN.md` bleibt bei allen zukünftigen Implementierungs-PRs unverändert**, Fortschritt wird ausschließlich in den first_build-Checklisten und PR-Nachweisen geführt.

**Handoff (verpflichtender Abschlussbericht gemäß `AGENTS.md` Regel 20):** geänderte Dateien (gegen Abschnitt 5), tatsächlich ausgeführte Befehle mit Ergebnissen, Verhalten an den User-Boundaries (Abschnitt 11), Risiken (laufende Entwicklungen bei Moduswechsel, Import einmalig), Nebenwirkungen, Rollback-Pfad, offene Punkte und Blocker. Keine Behauptung „fertig“ oder „getestet“ ohne Evidenz.

---

**Bewusste Planungsentscheidungen dieser Phase (mit Doku-Abgleich):**

- **PE-15-1:** Migrationsregister-Host ist ausschließlich `src/bloodclaw/storage/migrations.py` mit `MIGRATIONS: list[str]`; `storage/worker.py` importiert Register und `apply_migrations` (Phase 2, PE-2-1) und hebt nur `SCHEMA_VERSION`. Keine `_MIGRATIONS`-Alternativen, keine `MIGRATION_x_SQL`-Register, kein Oder/bzw.-Owner. `apply_migrations` umschließt je Version `BEGIN IMMEDIATE` + DDL + `schema_version`-Update in **einem** `executescript` mit `COMMIT`; bei Fehler `rollback()` und `MigrationError("migration_failed:<n>")`.
- **PE-15-2:** Legacy-Import als einmaliger, expliziter owner-only CLI-Befehl `bloodclaw plugins migrate-proposals --from <pfad> --owner <principal> --agent <alias>` mit transaktionalem Transfer, Zeilenzahl-/Stichprobenvergleich und Erledigt-Vermerk in `gateway_state`; danach wird die Quelldatei von keinem Codepfad wieder geöffnet; kein automatischer Import beim Start. **Verbindlich gewählte Importvariante:** `created` = Importzeit für nicht-`rejected`-Zeilen, `rejected`-Zeilen werden geleert (`summary=''`, `token_limit=0`, `created=0`, `deferred_until=0`, `last_reminder=0`, `reason=''`, `evidence_cursor=0`), übrige fehlende Spalten erhalten Defaults 0/leere Strings; `legacy_import_failed` nur bei Schemaabweichung/Vergleichsabweichung (fail closed). Der Befehl bleibt als CLI-Befehl erhalten und wird in Phase 16 (AP-16.3) in die kanonische CLI-Oberfläche aufgenommen.
- **PE-15-3:** `owner`-/`agent`-Spalten und zusammengesetzte Primärschlüssel in `plugin_proposals`/`proposal_epoch`, weil der Bestand die Trennung über die Connection statt über Zeilen realisiert hat; Import ohne eindeutige Zuordnung bricht fail closed ab.
- **PE-15-4:** Kein Kompatibilitätsadapter. `integrations/plugin_development.py` wird per `git mv` nach `src/bloodclaw/extensions/plugins/proposals.py` verlagert (Präzedenz Phase 4 PE-4-1; `integrations/` ist gemäß `pyproject.toml` nicht im Wheel); die Klasse behält den Namen `DevelopmentQueue` und ihre Fachlogik, der Konstruktor erhält die **required kwargs** `*, owner: str, agent: str` (gegen `PrincipalRegistry` aus `gateway/identity.py` validiert) und verliert `CREATE TABLE`/`ALTER TABLE` vollständig. Alle **13** Tests aus `tests/component/test_plugin_development.py` werden als MODIFY mit fachlich gleichen Assertions auf echte `gateway.sqlite` portiert — keine eigene `state.sqlite`, kein Behaupten unveränderter Tests; neue Scope-/Grant-Fälle liegen in `tests/component/test_proposals_store.py`.
- **PE-15-5:** Tokenlimit-Durchsetzung über die gemeinsame Usage-Reservierung mit der kanonischen Signatur `check_and_reserve(max_cost_usd, *, role, provider, model, max_tokens=None, reference=None, agent_alias=None, task_id=None, goal_id=None)` (Phase 4/9). Jeder Entwicklungsschritt läuft als Turn über `run_turn` mit `model=router.for_turn(..., role="plugin_development", owner_scope=PrincipalRegistry.make_owner_scope(owner, agent), trace_id=..., boot_id=..., max_tokens=restlimit, reference=grant_ref)`; innerhalb von `run_turn` gilt die eindeutige Loop-Kette `run_turn` → `BoundRouterAdapter.complete` → aggregierende `execute_with_attribution` → `stream_with_attribution` → `HttpModelAdapter.stream` (direkte `BoundRouterAdapter.stream`-Nutzung nur für eigene Streaming-Oberflächen außerhalb von `run_turn`), die Reservierung erfolgt innerhalb des Views — ein äußerer `execute_with_attribution`-Aufruf um `run_turn`/`AgentCore` ist verboten und durch `test_no_duplicate_model_call_around_turn` abzusichern; kein zweiter Loop, kein äußerer Router-Aufruf. `reference` = `grant_ref` (`"v1:" + json.dumps(["plugin_development_grants", owner, agent, slug, revision], ensure_ascii=False, separators=(",", ":"))`, siehe Abschnitt 6.1) ist **Proposal-Korrelation**: nicht eindeutig (Lookup-Index `idx_usage_reservations_reference`), kein Idempotenzschlüssel, keine Retry-Freigabe — mehrere Versuche mit derselben `reference` sind zulässig, jeder erhält eine neue `reservation_id` und wird separat budgetiert, niemals automatisch wiederholt; keine `duplicate_reference_conflict`-Prüfung. Tokenlimit über `max_tokens` (Grant-Restlimit aus der abgeleiteten Sicht `tokens_under_reference(reference)`) gegen optional konfigurierte `BudgetLimits.daily_tokens`/`monthly_tokens`, Eigentümerbudget über `max_cost_usd`; jeder neue `UsageEntry` verlangt `reservation_id`; `reconcile`/`reconcile_failed` übernehmen `agent_alias`/`task_id`/`goal_id`/`requested_provider`/`requested_model` aus der Reservierung; `can_continue` vor jedem Schritt als Abbruchpfad.
- **PE-15-6:** Reminder-Versand über den bestehenden Scheduler `src/bloodclaw/jobs/cron.py` aus Phase 9 im zulässigen privaten Dialog; `take_reminder` verbraucht den Erinnerungsgrund genau einmal; fehlgeschlagene Zustellung erzwingt keinen zweiten Versand.
- **PE-15-7:** Befehls-Ownership gemäß Phase-5-Matrix §4a: Phase 15 besitzt `/plugins mode`, `/plugins create <Aufgabe>`, `/plugins drafts` (übrige `/plugins …`-Befehle bleiben Phase 14) sowie `/ideas` und die Plugin-Kompats; Registrierung immer zusammen mit den Handlern im selben Paket (AP-15.5). Reset erfolgt über die Owner-Route gemäß `DESIGN.md` §10.5.4 (`/ideas reset` **oder** Buchverwaltung), nicht still auf lokale TUI/CLI beschränkt.
- **PE-15-8:** Schutzregister-Grenze und Aufrufvertrag aus Phase 3 werden eingehalten: Lösch-/Widerrufsprüfungen (`forget`, Evidenz, Memory-Quellen des Worker-Abbruchs) laufen ausschließlich über `RevocationService` aus `src/bloodclaw/storage/revocations.py` (konkrete Klasse importieren, keyword-only Aufrufe, kein MODIFY, keine neue `kind`-Vokabel: für Memory-Quellen `kind="memory_source"` mit lokalem `subject_kind` wie `"session"`/`"file"`; für Plugin-Grants ausschließlich `kind="grant"` mit `subject_kind="plugin_development_grant"` gemäß Abschnitt 6.1) gegen `protection/revocations.sqlite` — kandidatenbasiert über `is_revoked(*, kind, subject_kind, subject_ref, owner_scope, now)` je lokalem Kandidaten, niemals Rohquellen aus der Schutz-DB listen (die Schutz-DB enthält keine Rohreferenzen und keine Listenfunktion); fail closed (fehlende/unlesbare Schutz-DB → `RevocationError` statt `False`); `RevocationService.initialize()` legt die Schutz-DB nur bei nachweislich frischer Installation ohne `gateway.sqlite` neu an — bei vorhandenem Gateway-Bestand und fehlender Schutz-DB blockiert `revocation_store_missing` den Start, niemals still ein leerer Schutzstand; `memory_tombstones` in `gateway.sqlite` ist keine zweite Wahrheit. `owner_scope` wird ausschließlich über `PrincipalRegistry.make_owner_scope(owner, agent)` aus Phase 2 gebildet (niemals `owner + ':' + agent`).
