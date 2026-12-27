# Phase 9 · Dauerbetrieb und Hintergrundjobs

## 1. Metadaten

| Feld | Wert |
|---|---|
| Phase | 9 · Dauerbetrieb und Hintergrundjobs |
| Ist-Status | Offen. Versionierter Bestand (Commit `bd8eaed`) enthält nur Phasen 1–5. Unter `src/bloodclaw/jobs/` liegen unversionierte In-Memory-Entwürfe (`__init__.py`, `lifecycle.py`), die gemäß `first_build/README.md` §1 **keine verbindliche Baseline** sind und nicht still übernommen werden dürfen. |
| Voraussetzungen (erwartete Nachweise) | Phasen 1–5 abgeschlossen gemäß `BUILD_PLAN.md`-Umsetzungsstand. Phasen 6–8 integriert in der Reihenfolge 1→…→16 (`first_build/README.md` §3) mit: Gateway-Schema-Version 11 (Migration 11 aus Phase 8: Memory-Metadaten/Recall/Staged Writes/Preimages, Skills/Versionen/Drafts/Curator, Knowledge Graph; Löschfakten ausschließlich im separaten Schutzregister aus Phase 3), Channel-Accounts/Cursors/Outbox (Migrationen 9/10), Principal-/Queue-Tabellen sowie Boot-/Recovery-Zustand (Migration 5), Approval-Tabellen (Migration 6), Secret-Metadaten und Usage-Reservierungen als kurzlebige Zeilen in `gateway.sqlite` (Migration 7), Session-Overrides (Migration 8) — jeweils mit Migrationstests gegen echte SQLite-Kopien und Neustart-Probe. |
| Reservierte Migration | Gateway-Version **12** (`first_build/README.md` §6): Control-Plane-Tasks und Goal-Extensions; zusätzlich **erste Migrationen (Version 1)** in den physischen Datenbanken `cron/jobs.db` und `sop/runs.db`. Versionen sind reserviert und dürfen nicht umnummeriert werden. |
| Äußerste Produktionsgrenze | Gateway-Prozess (Control Plane): Startsequenz in `gateway/bootstrap.py`, serialisierter SQLite-Zugriff über `storage/router.py`, Cron-Scheduler, SOP-Run-Store, Control-Plane-Taskzeilen, Preemption-Signal. Tool-Ausführung bleibt in der isolierten Worker-Umgebung aus Phase 3; diese Phase öffnet keine neue Ausführungsfläche. |

## 2. Ziel und Nicht-Ziele

**Messbarer Endzustand:** Jede Hintergrundarbeitsart (Cron-Job, Heartbeat, SOP-Lauf, Delegation, Subagent, Goal) besitzt genau einen kanonischen Owner, einen persistenten Store und eine **eigene State-Machine** — es gibt kein einheitliches `JobState` für alle Arten. Alle SQLite-Zugriffe auf `gateway.sqlite`, `cron/jobs.db` und `sop/runs.db` laufen serialisiert über `storage/router.py`. Terminale Übergänge sind Compare-and-Set; Recovery markiert Arbeit nur dann als verloren, wenn der Besitzer nachweislich weg ist (Boot-ID + Lease/Heartbeat); Ergebnisse werden über Settle-Intent und Artefakt-Digest (SHA-256) atomar veröffentlicht. Cron unterstützt Claims, `max_concurrent`, Catch-up, Jitter, One-Shot und ein Selbstplanungs-Verbot. Heartbeat ist eine Cron-Jobart. SOP-Läufe haben Trigger, Checkpoints und Approval-Deadlines. Subagenten sind auf Tiefe 1 begrenzt; Delegation ist standardmäßig `forbidden` mit den Modi `bounded`/`independent`. Goals leben auf Control-Plane-Taskzeilen, enden nur durch explizite Abschlussentscheidung und leiten ihr Budget als Sicht aus dem Usage-Ledger ab. Nutzerarbeit unterbricht Hintergrundarbeit vor deren nächstem Commit (Preemption mit `generation_id` + `epoch`).

**Nicht-Ziele:**
- Keine Evidenz-/Lernjob-Pipeline (Phase 10, Migration 13) und kein Dreaming (Phase 11, Migration 14); diese Phasen bauen auf den hier geschaffenen Stores auf.
- Keine MCP-/GitHub- oder Plugin-Laufzeit (Phasen 13–15). `spawn_subagent`/`delegate` werden als Werkzeuge verdrahtet, aber autoritätsnahe MCP-Vererbung ist erst in Phase 13 abzunehmen.
- Keine TUI-Neuentwicklung: Die TUI aus Phase 5 wird nur um die Hintergrundansichten erweitert.
- Keine Übernahme unversionierter Entwürfe: `src/bloodclaw/jobs/lifecycle.py` (unversioniert, einheitliches `JobState`, In-Memory-`JobStore`) wird nicht übernommen; seine einheitliche State-Machine verletzt die Vorgabe „eigene State-Machine je Arbeitsart“.
- Keine automatische Wiederholung unklarer Nebenwirkungen, keine Selbstfreigabe unbeaufsichtigter Läufe, keine Rechteerweiterung durch Hintergrundarbeit.

## 3. Verbindliche Quellen

| Quelle | Abschnitte |
|---|---|
| `AGENTS.md` | Muss-Anforderungen „Betrieb und Datenschutz“, „Autonomie und Freigaben“ (unbeaufsichtigte Läufe), „Hintergrundarbeit“ (kanonischer Owner, Lease, CAS, Recovery nur bei nachweislich wegem Besitzer, Delegation default verboten, Subagenten nur verengen), „Kosten und Budgets“ (Hintergrundarbeit teilt Eigentümerbudget), Arbeitsregeln 3, 5, 9, 11, 12, 16. |
| `ARCHITECTURE.md` | §2 (Background Task Control Plane), §3.3 (unbeaufsichtigte Läufe fail closed), §4 Komponenten (Cron-Scheduler, SOP-Engine, Delegation-/Subagent-Manager, Goal-Mode-Controller), §10 komplett (§10.1 Lifecycle-Regeln, §10.2 Cron inkl. Heartbeat und externen Triggern, §10.3 SOP-Engine, §10.4 Delegation/Subagenten inkl. Settle-Intent/Artefakt-Digest, §10.5 Goal Mode, §10.6 Preemption Gate), §11.1 (Attribution), §13 Datenfluss „Hintergrundarbeit“, §14.1 Start/Wiederanlauf. |
| `DESIGN.md` | §2 Oberflächen (Hintergrundarbeit-Ansicht), §6.2 (unbeaufsichtigte Läufe), §10.1 Cron/Heartbeat, §10.2 SOP-Läufe, §10.3 Delegation/Subagenten, §10.4 Goal Mode, §13 Konfigurationsbereiche (`scheduler`/`cron`, `sop`, `delegation`, `goals`), §14 Akzeptanzkriterien (SOP und Subagenten; Heartbeat und Webhook; Deployment). |
| `COMMANDS.md` | Befehlsreferenz „Aufgaben · Ziele, Agenten und Zeitpläne“ (`/goal`, `/subgoal`, `/plan`, `/agents`, `/tasks`, `/subagents list/log/info`, `/bg`, `/review`, `/cron`, `/loop`, `/proactive`), „Betrieb“ (`/heartbeat`, `/hb`), Bedienregeln und Kanalgrenzen. |
| `BUILD_PLAN.md` | Etappe 9 „Dauerbetrieb und Hintergrundjobs“ inkl. Abnahme; Reihenfolge und Abhängigkeiten („Lernender Agent: 8 und 9 nach 5, dann 10 → 11“); Prüfungen und Rückweg je PR. |
| `first_build/README.md` | §3 Integrationsreihenfolge, §4 Zielstruktur (`storage/router.py`, `storage/migrations.py`, `gateway/preemption.py`, `jobs/*`), §5 Datenbesitz (Cron → `cron/jobs.db` Owner `jobs/cron.py`; SOP → `sop/runs.db` Owner `jobs/sop.py`; Delegation/Subagenten/Goals → Control-Plane-Taskzeilen in `gateway.sqlite`; Kostenfakten → `costs.jsonl`; aktive Reservierungen → kurzlebige Zeilen in `gateway.sqlite`), §6 Migrationsregister (v12), §7 Querschnittsentscheidungen (Preemption `(generation_id, epoch)`; Prospective Memory = Cron-Jobart `standing_intent`; Speicherfehler fail closed), §8 Template, §9 Verbotsregeln. |

## 4. Bestand und Lücken

**Versionierter Bestand (verbindlich, Commit `bd8eaed`):**

| Vorhandene Datei/Symbol | Was vorhanden ist | Zu schließende Lücke |
|---|---|---|
| `src/bloodclaw/storage/worker.py` (`Storage`, `SCHEMA_VERSION = 4`, `_MIGRATIONS` v1–v4 inline, `schema_version` außerhalb der Migrationsliste) | Serieller SQLite-Zugriff auf genau eine Datenbank (`gateway.sqlite`), FTS5, Sessions, Nachrichten-Dedup, persistierte Pause. | Nur eine physische DB; kein `storage/router.py` (wird in AP-9.1 angelegt); `storage/migrations.py` wird von Phase 2 angelegt (dort PE-2-1) und hier um v12/cron/sop erweitert; keine zweiten Datenbanken `cron/jobs.db`/`sop/runs.db`. |
| `src/bloodclaw/gateway/bootstrap.py` (`GatewayBootstrap.start/stop/pause/resume/diagnose`, Lockfile `gateway.lock` mit PID) | Startreihenfolge Config → Datenwurzel → exklusive Besitznahme → Migrationen → Bereitschaft; zweite Generation wird abgelehnt. | Kein Router, kein Boot-ID-Konzept über PID hinaus, keine Recovery von Hintergrundarbeit, kein Scheduler-Start, keine SOP-Store-Bereitschaftsprüfung. |
| `src/bloodclaw/usage/budget.py` (`BudgetEnforcer.check_and_reserve/reconcile/reconcile_failed`, `UsageEntry` ohne Agent-/Job-Attribution, Reservierungen nur im Prozessspeicher) | Atomare Reserve/Reconcile gegen JSONL-Ledger, konservative Buchung unbekannter Verbräuche. | Reservierungen müssen als kurzlebige Zeilen in `gateway.sqlite` liegen (Migration 7, Phase 4 — erwarteter Nachweis); `UsageEntry` besitzt keine `agent_alias`/`task_id`/`goal_id`-Attribution für Goal-Ledger-Sichten. |
| `src/bloodclaw/tools/dispatcher.py` (`ToolDispatcher` mit `unattended`-Flag, `DenyAllApprovals`) | Pipeline Sichtbarkeit → Policy → Pfad → Command → Approval → Ausführung → Receipt → History; `unattended` lehnt approval-pflichtige Aufrufe ab. | Keine Werkzeugregistrierung für Job-Werkzeuge (`sop_*`, `spawn_subagent`, `delegate`, `cron_*`); `tools/registry.py` fehlt. |
| `src/bloodclaw/policy/engine.py` (`evaluate` mit `unattended`, `RiskProfile`, `Principal`) | Fail-closed-Policy inkl. `unattended_always_ask`/`unattended_requires_approval`. | Keine Delegationspolicy (`forbidden`/`bounded`/`independent`) und keine Tiefenprüfung für Subagenten im Policy-Kontext. |
| `src/bloodclaw/commands/registry.py` (`CommandRegistry`, `default_registry()` mit 14 Kernbefehlen) | Zentrale Registrierung mit Namen/Aliasen/Flächen/Rechten/i18n-Keys. | Befehle `/goal`, `/cron`, `/loop`, `/tasks`, `/agents`, `/heartbeat`, `/subagents` fehlen. |
| `src/bloodclaw/core/turn.py` (`TurnInput` nur `user_input`+`session_id`) | Asynchroner Turn mit injizierbaren Model/Clock/ToolRegistry. | Kein Ausführungskontext für Hintergrundläufe (Besitzer, Route, Parent, Tiefe, Preemption-Token). |
| `src/bloodclaw/config/loader.py` (`GatewayConfig` nur mit `StorageConfig`) | Typisierte Config mit Fail-closed-Laden. | Sektionen `scheduler`/`cron`, `sop`, `delegation`, `goals` fehlen. |

**Unversionierte Entwürfe (keine Baseline, README §1):**

| Datei | Befund | Verbindliche Konsequenz |
|---|---|---|
| `src/bloodclaw/jobs/lifecycle.py` | In-Memory-`JobStore` und einheitlicher `JobState`, keine Persistenz. | Nicht übernehmen. Am Zielpfad gilt `unversioned_target_conflict`: abbrechen und nichts schreiben. Erst Eigentümerfreigabe plus dokumentierter Übernahme-Review mit Diff, Verdrahtung und Tests erlaubt `MODIFY`; fremde uncommittete Änderungen bleiben unangetastet. |
| `src/bloodclaw/jobs/__init__.py`, `src/bloodclaw/learning/__init__.py`, `src/bloodclaw/dreaming/__init__.py`, `src/bloodclaw/web/__init__.py` | Nur Docstring, unversioniert. | Keine Laufzeitwirkung und keine Baseline. Bei geplantem Schreibzugriff `unversioned_target_conflict`; nicht überschreiben. |

## 5. Datei- und Änderungstabelle

Änderungen beziehen sich auf den versionierten Bestand. `ADD` ist nur bei fehlendem Zielpfad zulässig. Existiert dort ein unversionierter Bestand, bricht das Paket mit `unversioned_target_conflict` ab und schreibt nichts; erst Eigentümerfreigabe plus dokumentierter Übernahme-Review mit Diff, Verdrahtung und Tests erlaubt ein ausdrückliches `MODIFY`. Fremde uncommittete Dateien bleiben in jedem Fall unangetastet.

| Pfad | Änderung | Verantwortung |
|---|---|---|
| `src/bloodclaw/storage/migrations.py` | MODIFY | Das Register aus Phase 2 wird nur um `MIGRATIONS[11]` (v12), `MIGRATIONS_CRON[0]` und `MIGRATIONS_SOP[0]` erweitert. `apply_migrations` existiert bereits aus Phase 2 und wird unverändert verwendet. |
| `src/bloodclaw/storage/worker.py` | MODIFY | `VersionedDatabase` für cron/sop ergänzt; deren Connections werden ausschließlich im vorhandenen Storage-Worker geöffnet, benutzt und geschlossen. `Storage` und sein Worker bleiben die einzige Serialisierungsinstanz. |
| `src/bloodclaw/storage/router.py` | ADD | `StorageRouter`: delegiert `run_serial` an denselben `Storage`-Worker aus Phase 2 und erweitert genau diesen um cron/sop-Connections; kein eigener Writer-Thread, keine zweite Queue und kein zweiter Schreibpfad. |
| `src/bloodclaw/gateway/preemption.py` | ADD | `PreemptionSignal` mit `(generation_id, epoch)`; jede Nutzeraktivität erhöht `epoch`, jeder Neustart ändert `generation_id`; späte alte Ergebnisse werden verworfen. |
| `src/bloodclaw/gateway/bootstrap.py` | MODIFY | Startsequenz erweitert: Storage öffnen (gateway.sqlite inkl. v12), Router für cron/sop öffnen und migrieren, Boot-Identität erzeugen, Recovery-Lauf, Cron-Scheduler und SOP-Store-Bereitschaft vor `READY`; Shutdown mit Grace-Frist. |
| `src/bloodclaw/jobs/lifecycle.py` | ADD (nur bei freiem Zielpfad, sonst `unversioned_target_conflict`) | Technische Primitive `Lease`, `BootIdentity`, `cas_transition`; `Clock` aus `core/turn.py` bleibt für monotone Timeouts; persistente Boot-/Lease-Zeitstempel verwenden `WallClock` aus `storage/revocations.py` (Phase 3). Keine eigene Uhr und kein `JobState`-Enum. |
| `src/bloodclaw/jobs/control_plane.py` | ADD | Owner der Control-Plane-Taskzeilen in `gateway.sqlite`: Task-Anlage, Lease/Heartbeat, CAS-terminale Übergänge, Settle-Intent, Artefakt-Digest, Abbruchpfad. |
| `src/bloodclaw/jobs/cron.py` | ADD | Kanonischer Owner von `cron/jobs.db`: `CronStore`, Scheduler (Claims, `max_concurrent`, Catch-up, Jitter, One-Shot, Reschedule), eigene Cron-Run-State-Machine, Selbstplanungs-Verbot. |
| `src/bloodclaw/jobs/heartbeat.py` | ADD | Heartbeat als Cron-Jobart `heartbeat`: Prüfinhalte aus `HEARTBEAT.md`, Befund-Dedup, Ruhezeiten, getrennte Ergebnis-/Zustellbuchung. Zeitplan bleibt im Cron-Store (`jobs/cron.py`). |
| `src/bloodclaw/jobs/sop.py` | ADD | Kanonischer Owner von `sop/runs.db`: SOP-Definitionen, Trigger-Bindings, Run-State-Machine, Checkpoints, Approval-Deadlines, Werkzeuge `sop_status`/`sop_approve`/`sop_advance`/`sop_execute`. |
| `src/bloodclaw/jobs/delegation.py` | ADD | `spawn_subagent` (synchron, Tiefe 1) und `delegate` (`forbidden`/`bounded`/`independent`), Hintergrundelegation mit Task-Zeile und Artefakt. |
| `src/bloodclaw/jobs/goals.py` | ADD | Goal-Mode-Controller: Admission-Gate, Goal-Lifecycle auf Taskzeilen, explizite Abschlussentscheidung, Budget als Ledger-Sicht. |
| `src/bloodclaw/jobs/recovery.py` | ADD | Start-/periodische Recovery über alle drei Stores: Settle-Intents vor Lost-Reconciliation, Artefakt-Digest-Validierung, Recovery nur bei nachweislich wegem Besitzer. |
| `src/bloodclaw/tools/registry.py` | MODIFY | Die aus Phase 3 vorhandene zentrale Schema-/Werkzeugregistrierung wird um Job-Werkzeuge erweitert; keine zweite Dispatch-Tabelle. |
| `src/bloodclaw/usage/budget.py` | MODIFY | `BudgetReservation`, `UsageEntry` und `check_and_reserve` um optionale Attribution `agent_alias`, `task_id`, `goal_id` erweitern; die Attribute werden bei der Reservierung persistiert und von `reconcile`/`reconcile_failed` aus derselben Reservierung übernommen, nicht separat neu übergeben. |
| `src/bloodclaw/usage/ledger.py` | MODIFY | `CostLedger` (aus Phase 4) um die abgeleitete Sicht `spent_for_goal(goal_id)` erweitern (Filter über `read_all()` nach `goal_id`, Summe `cost_usd`). Keine zweite Kostensumme; `costs.jsonl` bleibt kanonisch. |
| `src/bloodclaw/core/turn.py` | MODIFY | `RunContext` (Besitzer, Principal, Route, Parent, Tiefe, Preemption-Token) als vertrauenswürdiger Ausführungskontext für Hintergrundläufe (PE-9-6). |
| `src/bloodclaw/config/loader.py` | MODIFY | Einlesen der neuen Sektionen `SchedulerConfig`, `SopConfig`, `DelegationConfig`, `GoalsConfig` (Typen in `config/schema.py`, Validierung in `config/validation.py`, siehe PE-9-7). |
| `src/bloodclaw/config/schema.py` | MODIFY | Die aus Phase 5 vorhandene Datei wird um `SchedulerConfig`, `SopConfig`, `DelegationConfig`, `GoalsConfig` erweitert. |
| `src/bloodclaw/config/validation.py` | MODIFY | Die aus Phase 5 vorhandenen Validatoren werden um die vier Sektionen ergänzt; unbekannte Schlüssel/Werte blockieren den Start. |
| `src/bloodclaw/commands/registry.py` | MODIFY | Registrierung von `/goal`, `/subgoal`, `/plan`, `/cron`, `/loop`, `/proactive`, `/tasks`, `/agents`, `/subagents`, `/bg`, `/review` (WRITE: Review-Task anfordern), `/suggestions` (READ), `/suggest`, `/blueprint`, `/bp` (WRITE: Vorschlag anlegen, Aktivierung separat bestätigen) und `/heartbeat`/`/hb` mit Flächen/Rechten/i18n-Keys gemäß COMMANDS.md. |
| `src/bloodclaw/i18n/locales/de.ftl` | MODIFY | Neue Katalogschlüssel `cmd.goal`, `cmd.cron`, `cmd.loop`, `cmd.tasks`, `cmd.heartbeat`, `cmd.subagents` usw. (Nutzertexte nur über i18n, AGENTS.md Regel 18). |
| `src/bloodclaw/i18n/catalog.py` | MODIFY | Von Phase 5 angelegt; Katalogzugriff für die neuen Schlüssel (Vollständigkeitstest aus Phase 5 erweitern). |
| `tests/component/test_storage_router.py` | ADD | Router-Serialisierung, drei DBs, Migrationslauf, Fail-closed bei Speicherfehler. |
| `tests/component/test_migration_12.py` | ADD | Migration 12 + cron v1 + sop v1: Upgrade, Interrupt, Wiederanlauf an Kopien, Zeilenzahl-/Stichprobenvergleich. |
| `tests/component/test_control_plane.py` | ADD | Task-CAS, Settle-Intent, Artefakt-Digest, Lease. |
| `tests/component/test_cron.py` | ADD | Claims, Catch-up, Jitter, One-Shot, Selbstplanungs-Verbot, State-Machine. |
| `tests/component/test_heartbeat.py` | ADD | Befund-Dedup, Ruhezeiten, Zustellfehler startet Arbeit nicht neu. |
| `tests/component/test_sop.py` | ADD | Trigger, Checkpoints, Approval-Deadline, Headless-Ablehnung, Store-Ausfall. |
| `tests/component/test_delegation.py` | ADD | Tiefe 1, `forbidden`/`bounded`/`independent`, Verengung statt Erweiterung. |
| `tests/component/test_goals.py` | ADD | Admission, expliziter Abschluss, Ledger-Sicht, Neustart. |
| `tests/component/test_recovery.py` | ADD | Recovery nur bei nachweislich wegem Besitzer; unklare Lage bleibt unangetastet. |
| `tests/component/test_preemption.py` | ADD | `generation_id`/`epoch`, verworfene späte Ergebnisse. |
| `tests/component/test_commands_jobs.py` | ADD | Befehlsdispatch, Rechte, unbekannte Befehle lösen keinen Modellaufruf aus. |
| `tests/component/test_budget_router.py` | MODIFY | Neue Attributions- und `spent_for_goal`-Fälle; Bestandsfälle unverändert. |
| `tests/integration/test_background_stores.py` | ADD | Router + alle drei Stores real, externe Anteile gemockt. |
| `tests/system/test_background_jobs_e2e.py` | ADD | Request→Response über alle internen Grenzen: Cron-Lauf, SOP-Lauf, Delegation, Goal, Abbruch, Neustart. |
| `tests/support/fake_clock.py` | ADD | Injizierbare Uhr/Zufall für Lease-, Jitter-, Backoff- und Deadline-Tests (gemeinsame Mock-Infrastruktur). |

Keine Datei wird gelöscht (`DELETE` entfällt in dieser Phase).

## 6. Datenmodelle und Schnittstellen

Alle Signaturen sind Zielverträge (README §8). Sie enthalten keine Stub-Rümpfe; jede produktive Funktion wird im selben oder einem ausdrücklich abhängigen Paket implementiert und über einen echten Eingang erreicht.

### 6.1 Eigene State-Machines je Arbeitsart (kein gemeinsames `JobState`)

```python
# jobs/cron.py — Cron-Run-Lifecycle (Owner: jobs/cron.py, Store: cron/jobs.db)
class CronRunState(StrEnum):
    DUE = "due"; CLAIMED = "claimed"; RUNNING = "running"
    SUCCEEDED = "succeeded"; FAILED = "failed"; SKIPPED = "skipped"
    CANCELLED = "cancelled"; LOST = "lost"

# jobs/sop.py — SOP-Run-Lifecycle (Owner: jobs/sop.py, Store: sop/runs.db)
class SopRunState(StrEnum):
    INITIALIZED = "initialized"; RUNNING = "running"
    WAITING_APPROVAL = "waiting_approval"; CHECKPOINTED = "checkpointed"
    SUCCEEDED = "succeeded"; FAILED = "failed"
    CANCELLED = "cancelled"; TIMED_OUT = "timed_out"

# jobs/control_plane.py — Delegations-/Subagenten-Task-Lifecycle (Store: gateway.sqlite)
class TaskState(StrEnum):
    PENDING = "pending"; RUNNING = "running"
    SUCCEEDED = "succeeded"; FAILED = "failed"; CANCELLED = "cancelled"
    TIMED_OUT = "timed_out"; LOST = "lost"

# jobs/goals.py — Goal-Lifecycle auf derselben Taskzeile (task_kind='goal')
class GoalState(StrEnum):
    ACTIVE = "active"; PAUSED = "paused"; WAITING = "waiting"
    COMPLETED = "completed"; ABORTED = "aborted"

# jobs/delegation.py
class DelegationMode(StrEnum):
    FORBIDDEN = "forbidden"; BOUNDED = "bounded"; INDEPENDENT = "independent"
```

Verbindliche Übergangstabellen (im Code als Konstanten je Owner-Modul):

| Arbeitsart | Erlaubte Übergänge | Terminale CAS-Bedingung |
|---|---|---|
| Cron-Run | `due→claimed→running→{succeeded,failed,cancelled,lost}`; `due→skipped` (One-Shot ohne Catch-up); `claimed→due` (Claim-Verfall vor Start) | `UPDATE cron_runs SET state=?, revision=revision+1, terminal_at=? WHERE run_id=? AND revision=? AND state NOT IN ('succeeded','failed','skipped','cancelled','lost')` — erster terminaler Gewinner bleibt |
| SOP-Run | `initialized→running→{waiting_approval,checkpointed}→running→…→{succeeded,failed,cancelled,timed_out}`; `waiting_approval→failed` bei Fristablauf | CAS auf `sop_runs`: `UPDATE sop_runs SET state=?, revision=revision+1, terminal_at=? WHERE run_id=? AND revision=? AND terminal_at IS NULL` — genau eine Zeile |
| Task (Delegation/Subagent) | `pending→running→{succeeded,failed,cancelled,timed_out,lost}` | CAS auf `control_plane_tasks`: `UPDATE control_plane_tasks SET state=?, revision=revision+1, terminal_at=? WHERE task_id=? AND revision=? AND terminal_at IS NULL` |
| Goal | `active↔paused`, `active↔waiting`, `{active,paused,waiting}→completed` nur durch explizite Abschlussentscheidung, `{active,paused,waiting}→aborted` durch Abbruch | CAS auf `control_plane_tasks` (task_kind='goal') wie in der Task-Zeile; `completed` niemals aus Stille oder finaler Antwort ableitbar |

### 6.2 Technische Primitive (`jobs/lifecycle.py`)

```python
# Clock aus bloodclaw.core.turn nur für monotone Timeouts.
# WallClock aus bloodclaw.storage.revocations für persistente Unix-UTC-Zeitstempel;
# jobs/lifecycle.py definiert keine eigene Uhr.
from bloodclaw.storage.revocations import WallClock

@dataclass(frozen=True)
class BootIdentity:
    boot_id: str                                      # zufällig pro Gateway-Generation (secrets.token_hex(16))
    pid: int
    started_at: float                                 # Unix UTC aus WallClock

@dataclass(frozen=True)
class Lease:
    holder: str                                       # boot_id des Halters
    expires_at: float                                 # Unix UTC aus WallClock
    heartbeat_at: float                               # Unix UTC aus WallClock

def cas_transition(conn: sqlite3.Connection, table: str, row_id: str,
                   expected_revision: int, new_state: str,
                   terminal_states: frozenset[str], *,
                   error_code: str | None = None) -> bool:
    """Ein einzelnes UPDATE ... WHERE revision=? AND state NOT IN terminale.
    True genau dann, wenn genau eine Zeile gewechselt hat."""

def owner_proven_gone(row_boot_id: str, row_lease: Lease, current: BootIdentity,
                      clock: WallClock, pid_alive: Callable[[int], bool]) -> bool:
    """True nur wenn row_boot_id != current.boot_id UND (PID nachweislich tot
    ODER Heartbeat älter als Lease-Ablauf). Bei Zugriffsverweigerung oder
    unklarer Lage: False (fail closed, Zeile bleibt unangetastet)."""
```

### 6.3 `storage/router.py`

```python
class RouterError(RuntimeError):
    """Stabile Codes: router_not_open, router_already_open,
    migration_failed:<version>, serial_queue_closed, connection_thread_affine."""

class StorageRouter:
    def __init__(self, storage: Storage, data_root: Path) -> None:
        """storage ist die bereits geöffnete Instanz aus Phase 2. Der Router
        besitzt weder Thread noch Queue noch eine eigene gateway-Connection."""
    def open(self) -> None:
        """Innerhalb storage.run_serial: cron/jobs.db und sop/runs.db über
        VersionedDatabase öffnen und mit apply_migrations migrieren. Die
        gateway.sqlite ist bereits durch Storage.open() migriert."""
    def close(self) -> None:
        """Auxiliary Connections im selben Worker-Thread schließen."""
    def run_serial(self, fn: Callable[[], T]) -> T:
        """Genau eine Delegation: return self.gateway.run_serial(fn).
        Reentrale Aufrufe werden vom Storage-Worker direkt ausgeführt."""
    @property
    def gateway(self) -> Storage: ...
    def cron_connection(self) -> sqlite3.Connection:
        """Nur im Storage-Worker-Thread gültig, sonst connection_thread_affine."""
    def sop_connection(self) -> sqlite3.Connection:
        """Nur im Storage-Worker-Thread gültig, sonst connection_thread_affine."""
```

`VersionedDatabase` öffnet seine Connection ebenfalls nur innerhalb des an `StorageRouter.open/close/run_serial` delegierten Worker-Jobs. `Storage.connection()` aus Phase 2 liefert die Gateway-Connection ausschließlich am selben Thread und lehnt jeden anderen Thread mit `connection_thread_affine` ab. Alle drei Stores verwenden daher denselben Thread und dieselbe serielle Reihenfolge; es gibt keinen zweiten Writer und keine Connection über Threadgrenzen. Niemals Locks über Modell-, Netzwerk- oder Approval-Aufrufe halten.

### 6.4 `gateway/preemption.py`

```python
@dataclass(frozen=True)
class PreemptionToken:
    generation_id: str
    epoch: int

class PreemptionSignal:
    def __init__(self, boot: BootIdentity) -> None: ...
    def current(self) -> PreemptionToken: ...
    def notify_user_activity(self) -> PreemptionToken:
        """Erhöht epoch um 1. Aufzurufen bei jeder Nutzeraktivität:
        eingehende Nachricht, TUI-Eingabe, Sprachbefehl, Freigabe, neuer Queue-Eintrag."""
    def is_current(self, token: PreemptionToken) -> bool:
        """True genau dann, wenn generation_id und epoch unverändert sind.
        generation_changed/preemption_epoch_changed sind keine Fehlercodes:
        False führt am Commit-Ort zum Verwerfen ohne Exception."""
```

### 6.5 `jobs/control_plane.py`

```python
@dataclass(frozen=True)
class TaskRow:
    task_id: str
    task_kind: str            # 'delegation' | 'subagent' | 'goal'
    owner_agent: str
    owner_principal: str
    route_channel: str
    route_target: str
    parent_task_id: str | None
    depth: int
    state: str
    revision: int
    lease: Lease | None
    boot_id: str | None
    settle_intent: str | None     # JSON, vor Publikation gespeichert
    artifact_path: str | None
    artifact_sha256: str | None
    error_code: str | None

class ControlPlaneError(RuntimeError):
    """Codes: cas_conflict, terminal_already_set, lease_expired,
    owner_not_proven_gone, artifact_digest_mismatch, artifact_missing,
    settle_intent_conflict, depth_exceeded, unknown_task."""

class ControlPlaneStore:
    def __init__(self, router: StorageRouter, clock: WallClock) -> None: ...
    def create_task(self, row: TaskRow) -> None: ...
    def acquire_lease(self, task_id: str, boot: BootIdentity, lease_seconds: float) -> Lease: ...
    def heartbeat(self, task_id: str, boot: BootIdentity) -> bool: ...
    def store_settle_intent(self, task_id: str, boot: BootIdentity, intent_json: str,
                            expected_revision: int) -> bool: ...
    def settle(self, task_id: str, boot: BootIdentity, new_state: str,
               expected_revision: int, artifact_path: str, artifact_sha256: str) -> bool:
        """Eine einzige SQLite-Transaktion: vergleicht nicht-terminale,
        besitzerpassende Zeile mit gespeichertem Settle-Intent und setzt
        Status/Payload per CAS. Konkurrierende Cancellation bleibt Gewinner."""
    def get(self, task_id: str) -> TaskRow | None: ...
    def write_artifact(self, task_id: str, content: bytes) -> tuple[str, str]:
        """Schreibt Bytes atomar (Temp+Sync+Rename) unter den Workspace-Artefaktpfad,
        liefert (pfad, sha256). Die Zeile referenziert nur Pfad+Digest."""
```

### 6.6 `jobs/cron.py`

```python
@dataclass(frozen=True)
class CronJob:
    job_id: str
    job_kind: str            # 'agent'|'heartbeat'|'standing_intent'|'sop_maintenance'|'night_dreaming'
    owner_agent: str
    owner_principal: str
    schedule: str            # Cron-Ausdruck oder Intervall, validiert
    timezone: str            # IANA-Name, validiert gegen zoneinfo
    payload_json: str        # typisiert je job_kind, redigiert
    enabled: bool
    max_concurrent: int
    catch_up: bool
    jitter_seconds: int
    one_shot: bool
    auto_delete: bool
    allow_self_schedule: bool   # Default false
    next_run_at: float
    revision: int

class CronError(RuntimeError):
    """Codes: claim_conflict, capacity_reached, invalid_schedule,
    invalid_timezone, self_schedule_forbidden, unattended_approval_required,
    duplicate_job, unknown_job, unknown_run."""

@dataclass(frozen=True)
class CronClaim:
    claim_id: str
    run_id: str
    job_id: str
    scheduled_for: float

class CronStore:
    """Owner von cron/jobs.db. Alle Aufrufe über router.run_serial."""
    def __init__(self, router: StorageRouter, clock: WallClock,
                 random: Callable[[float, float], float] | None = None) -> None: ...
    def upsert_job(self, job: CronJob) -> None: ...
    def due_jobs(self, now: float, free_slots: int) -> list[CronJob]: ...
    def claim(self, job_id: str, boot: BootIdentity, now: float,
              lease_seconds: float, scheduled_for: float) -> CronClaim | None:
        """EINE Transaktion: Kapazität/Due-Zustand prüfen, cron_claims INSERT,
        cron_runs INSERT (zunächst due, gefolgt von claimed im selben Transaction)
        und Rückgabe beider IDs. Bei Konflikt/Capacity None bzw. claim_conflict;
        es existiert kein Run ohne Claim und kein Claim ohne Run."""
    def start_run(self, run_id: str, boot: BootIdentity, now: float) -> bool:
        """CAS claimed→running, started_at und cron_claims.run_started_at setzen;
        nur der claimende Boot, sonst false/claim_conflict."""
    def complete_run(self, run_id: str, state: CronRunState,
                     error_code: str | None, now: float) -> bool: ...
        """Terminaler CAS über run_id + revision; zweiter Abschluss wirkungslos."""
    def reschedule(self, job_id: str, now: float, *, skipped: bool) -> None:
        """Catch-up aus: überfälliger One-Shot → skipped+deaktiviert;
        wiederkehrend → nächster zukünftiger Termin. Catch-up an: nachholen."""

class CronScheduler:
    """Pollt fällige, aktivierte, ungeclaimte Zeilen; max_concurrent; Jitter
    aus injizierbarer Zufallsquelle; Shutdown-Grace entscheidet Warten/Abbruch."""
    def __init__(self, store: CronStore, router: StorageRouter,
                 preemption: PreemptionSignal, clock: WallClock,
                 max_concurrent: int, shutdown_grace_seconds: float) -> None: ...
    async def run_due(self, now: float) -> list[str]: ...   # gestartete run_ids
    async def shutdown(self) -> None: ...
```

Selbstplanung: Ein laufender Cron-Agent-Job, dessen Werkzeugaufruf `cron_create`/`cron_update`/`schedule` auf die eigene `job_id` zielt, wird mit `self_schedule_forbidden` abgelehnt, sofern `allow_self_schedule=false` (Default). Die Prüfung erfolgt im Werkzeug-Handler gegen die Task-/Run-Herkunft, nicht gegen Modelltext.

### 6.7 `jobs/heartbeat.py`

```python
@dataclass(frozen=True)
class HeartbeatFinding:
    finding_hash: str
    summary_redacted: str
    changed: bool

class HeartbeatError(RuntimeError):
    """Codes: no_work_no_model_call, quiet_hours_active, delivery_failed,
    stale_finding."""

class HeartbeatRunner:
    """Fachlicher Owner der Jobart 'heartbeat'; Zeitplan/Claims bleiben CronStore."""
    def __init__(self, cron: CronStore, clock: WallClock) -> None: ...
    def evaluate(self, job: CronJob, now: float) -> HeartbeatFinding | None:
        """Ohne Aufgabe kein Modellaufruf (None). Leere/unveränderte Ergebnisse
        bleiben still (None). Geänderte Befunde werden je Ziel dedupliziert
        (finding_hash) und innerhalb von Ruhezeiten zurückgestellt."""
    def record_delivery(self, run_id: str, delivery_state: str) -> None:
        """Ergebnis und Zustellung getrennt verbuchen; ein Zustellfehler
        startet die fachliche Arbeit nicht neu."""
```

### 6.8 `jobs/sop.py`

```python
@dataclass(frozen=True)
class SopTriggerBinding:
    binding_id: str
    source: str
    sop_name: str
    allowed_events: tuple[str, ...]
    schema_hash: str
    size_limit_bytes: int
    rate_limit_per_minute: int
    target_route: str
    enabled: bool             # Default false: pro Quelle deaktiviert bis definiert
    secret_ref: str | None

class SopError(RuntimeError):
    """Codes: sop_store_unavailable, sop_runtime_disabled, trigger_disabled,
    invalid_signature, replay_detected, schema_mismatch, size_exceeded,
    rate_exceeded, approval_deadline_expired, headless_approval_required,
    revision_conflict, unknown_step."""

class SopStore:
    """Owner von sop/runs.db. Vor Annahme eines Laufs muss der Store bereit
    sein; bei Ausfall keine weitere Ausführung."""
    def __init__(self, router: StorageRouter, clock: WallClock) -> None: ...
    def register_definition(self, name: str, revision: int, manifest_hash: str,
                            definition_json: str) -> None: ...
    def accept_trigger(self, binding: SopTriggerBinding, event_id: str,
                       payload_hash: str, now: float) -> str:
        """Ereigniskennung und Auftrag atomar speichern; wiederholte Zustellung
        liefert denselben Annahmestatus (kein zweiter Run)."""
    def start_run(self, sop_name: str, revision: int, trigger_type: str,
                  requested_by: str, owner_agent: str, route: tuple[str, str],
                  boot: BootIdentity) -> str: ...
    def checkpoint(self, run_id: str, step_id: str, seq: int,
                   payload_hash: str, expected_revision: int) -> bool: ...
    def set_approval_deadline(self, run_id: str, deadline_at: float,
                              expected_revision: int) -> bool: ...
    def decide_approval(self, run_id: str, decision: str, principal: str,
                        expected_revision: int, now: float) -> bool:
        """Fristablauf → Ablehnung (fail closed). Keine automatische
        Genehmigung oder Fristverlängerung."""
```

SOP-Werkzeuge (über `tools/registry.py`, Dispatcher-Pipeline aus Phase 3): `sop_status(run_id)`, `sop_approve(run_id, decision)`, `sop_advance(run_id, step_id)`, `sop_execute(sop_name, revision)`. Jede Änderung ist revisionsgeprüft und autorisiert; Headless-Läufe lehnen freigabepflichtige Schritte sofort mit `headless_approval_required` ab.

### 6.9 `jobs/delegation.py`

```python
@dataclass(frozen=True)
class DelegationTarget:
    agent_alias: str
    mode: DelegationMode      # bounded | independent

class DelegationError(RuntimeError):
    """Codes: delegation_forbidden, unknown_target, depth_exceeded,
    unreachable_target, approval_route_unreachable, widening_attempt."""

class SubagentManager:
    def __init__(self, control_plane: ControlPlaneStore, clock: WallClock) -> None: ...
    async def spawn_subagent(self, parent_ctx: RunContext, task: str,
                             route: str | None) -> str:
        """Synchron; Tiefenlimit 1 (parent_ctx.depth >= 1 → depth_exceeded).
        Kind erbt Identität, Policy, Memory-Allowlist und Provider-Allowlist.
        Es erhält ein frisches, aus der Parent-Registry verengtes Tool-Set statt
        einer geteilten veränderlichen Registry; Overrides nur verengend
        (widening_attempt). Autoritätsnahe MCP-Server werden ausgeschlossen.
        Nur die finale Assistentenantwort kehrt als Tool-Ergebnis zurück."""

class DelegationManager:
    def __init__(self, control_plane: ControlPlaneStore, config: DelegationConfig,
                 clock: WallClock) -> None: ...
    async def delegate(self, parent_ctx: RunContext, target_alias: str,
                       task: str, background: bool) -> str:
        """Default forbidden → delegation_forbidden. bounded: Tool-Obergrenze
        des Aufrufers gilt weiter. independent: eigenes Profil, frischer
        Approval-Manager ohne Session-Grants; Grenzen des Aufrufers bleiben
        bindend; nicht erreichbare Freigaberoute → approval_route_unreachable.
        Hintergrund: Task-Zeile vor Start; Ergebnis als Artefakt+Digest."""
```

### 6.10 `jobs/goals.py`

```python
@dataclass(frozen=True)
class GoalAdmission:
    goal_text: str
    requested_by_principal: str     # aus vertrauenswürdigem Kontext, nie aus Modellargumenten
    owner_agent: str
    route: tuple[str, str]
    budget_limit_usd: float | None
    admission_source: str           # 'slash' | 'model_proposal'

class GoalError(RuntimeError):
    """Codes: goal_admission_denied, goals_disabled, max_active_goals,
    goal_completion_required, unknown_goal, budget_limit_exceeded."""

class GoalController:
    """Owner der Goal-Extensions auf Control-Plane-Taskzeilen (task_kind='goal')."""
    def __init__(self, control_plane: ControlPlaneStore, budget: BudgetEnforcer,
                 ledger: CostLedger, config: GoalsConfig, clock: WallClock) -> None: ...
    def admit(self, admission: GoalAdmission) -> str:
        """Alle Einstiegspfade (Slash, Modellvorschlag) durch dasselbe Gate;
        Modellargumente können Identität/Kanal/Route/Principal nicht deklarieren."""
    def pause(self, goal_id: str, principal: str, expected_revision: int) -> bool: ...
    def resume(self, goal_id: str, principal: str, expected_revision: int) -> bool: ...
    def cancel(self, goal_id: str, principal: str, expected_revision: int) -> bool: ...
    def complete(self, goal_id: str, principal: str, expected_revision: int) -> bool:
        """Einzige erfolgreiche Beendigung: explizite Abschlussentscheidung.
        Stille, ausbleibende Tool-Calls oder eine final wirkende Antwort
        genügen nicht (goal_completion_required)."""
    def remaining_budget_usd(self, goal_id: str) -> float | None:
        """Abgeleitete Sicht: budget_limit_usd minus CostLedger.spent_for_goal(goal_id)
        (Phase 4). Niemals als eigener Zähler gespeichert."""
```

### 6.11 `jobs/recovery.py`

```python
@dataclass(frozen=True)
class RecoveryReport:
    recovered: tuple[str, ...]
    left_untouched: tuple[str, ...]     # unklare Besitzverhältnisse
    failed_artifacts: tuple[str, ...]

class RecoveryService:
    def __init__(self, router: StorageRouter, control_plane: ControlPlaneStore,
                 cron: CronStore, sop: SopStore, boot: BootIdentity,
                 clock: WallClock, pid_alive: Callable[[int], bool]) -> None: ...
    def run_startup_recovery(self) -> RecoveryReport:
        """Reihenfolge: (1) Settle-Intents prüfen und Artefakt-Bytes gegen
        Digest validieren (fehlend/korrupt → konservativ failed),
        (2) erst danach gewöhnliche Lost-Reconciliation,
        (3) Cron-Claims des toten Boot aufräumen,
        (4) unklare Besitzverhältnisse unangetastet lassen."""
```

### 6.12 Fehlercodes (stabil, Englisch, über alle Module)

`router_not_open`, `router_already_open`, `migration_failed:<v>`, `serial_queue_closed`, `connection_thread_affine`, `cas_conflict`, `terminal_already_set`, `lease_expired`, `owner_not_proven_gone`, `artifact_digest_mismatch`, `artifact_missing`, `settle_intent_conflict`, `unknown_task`, `claim_conflict`, `capacity_reached`, `invalid_schedule`, `invalid_timezone`, `self_schedule_forbidden`, `unattended_approval_required`, `duplicate_job`, `unknown_job`, `unknown_run`, `no_work_no_model_call`, `quiet_hours_active`, `delivery_failed`, `stale_finding`, `sop_store_unavailable`, `sop_runtime_disabled`, `trigger_disabled`, `invalid_signature`, `replay_detected`, `schema_mismatch`, `size_exceeded`, `rate_exceeded`, `approval_deadline_expired`, `headless_approval_required`, `revision_conflict`, `unknown_step`, `delegation_forbidden`, `unknown_target`, `depth_exceeded`, `unreachable_target`, `approval_route_unreachable`, `widening_attempt`, `goal_admission_denied`, `goals_disabled`, `max_active_goals`, `goal_completion_required`, `unknown_goal`, `budget_limit_exceeded`.
`generation_changed` und `preemption_epoch_changed` sind ausdrücklich **keine** Fehlercodes: `PreemptionSignal.is_current()` liefert `False`, und der jeweilige Owner verwirft die Staging-Änderung vor dem Commit ohne Exception.

## 7. SQLite-Schema und Migration

Alle DDL läuft gegen echte SQLite-Datenbanken (AGENTS.md Regel 12). `schema_version` wird je physischer DB außerhalb der Migrationsliste verwaltet. Seit Phase 2 führt `apply_migrations` je Version `BEGIN IMMEDIATE`, DDL, Versionsupdate und `COMMIT` in einem `executescript` aus; bei Fehler folgt Rollback. Keine automatische Rückmigration.

### 7.1 Gateway-Migration 12 (`gateway.sqlite`, Owner: `jobs/control_plane.py` + `jobs/goals.py`)

```sql
-- Version 12: Control-Plane-Tasks und Goal-Extensions
CREATE TABLE IF NOT EXISTS control_plane_tasks (
    task_id TEXT PRIMARY KEY,
    task_kind TEXT NOT NULL CHECK (task_kind IN ('delegation','subagent','goal')),
    owner_agent TEXT NOT NULL,
    owner_principal TEXT NOT NULL,
    route_channel TEXT NOT NULL,
    route_target TEXT NOT NULL,
    parent_task_id TEXT,
    depth INTEGER NOT NULL DEFAULT 0 CHECK (depth >= 0),
    state TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 0,
    lease_holder TEXT,
    lease_expires_at REAL,
    heartbeat_at REAL,
    boot_id TEXT,
    settle_intent TEXT,
    artifact_path TEXT,
    artifact_sha256 TEXT,
    error_code TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    terminal_at REAL
);
CREATE INDEX IF NOT EXISTS idx_cpt_owner_state
    ON control_plane_tasks (owner_agent, state);
CREATE INDEX IF NOT EXISTS idx_cpt_lease
    ON control_plane_tasks (lease_expires_at) WHERE lease_holder IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_cpt_parent
    ON control_plane_tasks (parent_task_id);

CREATE TABLE IF NOT EXISTS goal_extensions (
    task_id TEXT PRIMARY KEY REFERENCES control_plane_tasks(task_id),
    goal_text TEXT NOT NULL,
    budget_limit_usd REAL,
    admission_source TEXT NOT NULL CHECK (admission_source IN ('slash','model_proposal')),
    admission_revision INTEGER NOT NULL,
    waiting_reason TEXT,
    completed_by TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

-- Goal-/Task-Attribution bereits an der aktiven Reservierung (Phase 4).
ALTER TABLE usage_reservations ADD COLUMN agent_alias TEXT;
ALTER TABLE usage_reservations ADD COLUMN task_id TEXT;
ALTER TABLE usage_reservations ADD COLUMN goal_id TEXT;
CREATE INDEX IF NOT EXISTS idx_usage_reservations_goal
    ON usage_reservations (goal_id, state);
```

Designentscheidungen zur DDL: Der Goal-Lifecycle (`active/paused/waiting/completed/aborted`) liegt in `control_plane_tasks.state` für `task_kind='goal'`; `goal_extensions` dupliziert keine Lifecycle-/Identitäts-/Terminal-Fakten (ARCHITECTURE.md §10.5), sondern hält nur zielspezifische Fakten. `completed_by` attributiert die explizite Abschlussentscheidung, der terminale Zustand selbst bleibt ausschließlich in `control_plane_tasks`. Es gibt bewusst keine Foreign Keys auf Tabellen anderer Phasen (z. B. `sessions`, `principals`): referenzielle Integrität wird im Code über den Router durchgesetzt, damit Migrationsreihenfolgen der Phasen 2–8 nicht rückwirkend koppeln (**Planungsentscheidung PE-9-1**, Doku-Abgleich ARCHITECTURE.md §10.5/§14).

### 7.2 Erste Migration `cron/jobs.db` Version 1 (Owner: `jobs/cron.py`)

```sql
-- Version 1: Cron-Jobs, Claims, Runs
CREATE TABLE IF NOT EXISTS cron_jobs (
    job_id TEXT PRIMARY KEY,
    job_kind TEXT NOT NULL CHECK (job_kind IN
        ('agent','heartbeat','standing_intent','sop_maintenance','night_dreaming')),
    owner_agent TEXT NOT NULL,
    owner_principal TEXT NOT NULL,
    schedule TEXT NOT NULL,
    timezone TEXT NOT NULL DEFAULT 'UTC',
    payload_json TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    max_concurrent INTEGER NOT NULL DEFAULT 1 CHECK (max_concurrent >= 1),
    catch_up INTEGER NOT NULL DEFAULT 0,
    jitter_seconds INTEGER NOT NULL DEFAULT 0 CHECK (jitter_seconds >= 0),
    one_shot INTEGER NOT NULL DEFAULT 0,
    auto_delete INTEGER NOT NULL DEFAULT 0,
    allow_self_schedule INTEGER NOT NULL DEFAULT 0,
    next_run_at REAL NOT NULL,
    last_run_at REAL,
    last_state TEXT,
    last_error_code TEXT,
    run_count INTEGER NOT NULL DEFAULT 0,
    skipped_count INTEGER NOT NULL DEFAULT 0,
    cooldown_until REAL,
    -- Nur für job_kind='heartbeat' belegt, sonst NULL (im Code erzwungen):
    target_route TEXT,
    quiet_hours_json TEXT,
    last_finding_hash TEXT,
    last_finding_at REAL,
    revision INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_cron_jobs_due
    ON cron_jobs (enabled, next_run_at);

CREATE TABLE IF NOT EXISTS cron_claims (
    claim_id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL REFERENCES cron_jobs(job_id),
    claimant_boot_id TEXT NOT NULL,
    claimed_at REAL NOT NULL,
    lease_expires_at REAL NOT NULL,
    heartbeat_at REAL NOT NULL,
    run_started_at REAL
);
CREATE INDEX IF NOT EXISTS idx_cron_claims_job ON cron_claims (job_id);
CREATE INDEX IF NOT EXISTS idx_cron_claims_lease ON cron_claims (lease_expires_at);

CREATE TABLE IF NOT EXISTS cron_runs (
    run_id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL REFERENCES cron_jobs(job_id),
    claim_id TEXT NOT NULL UNIQUE REFERENCES cron_claims(claim_id),
    scheduled_for REAL NOT NULL,
    started_at REAL,
    finished_at REAL,
    state TEXT NOT NULL,
    outcome TEXT,
    error_code TEXT,
    delivery_state TEXT,          -- Heartbeat: 'not_required'|'pending'|'delivered'|'failed'|'suppressed'
    finding_hash TEXT,            -- Heartbeat-Befund-Dedup
    revision INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_cron_runs_job ON cron_runs (job_id, scheduled_for);
CREATE INDEX IF NOT EXISTS idx_cron_runs_open ON cron_runs (state) WHERE state NOT IN
    ('succeeded','failed','skipped','cancelled','lost');
```

### 7.3 Erste Migration `sop/runs.db` Version 1 (Owner: `jobs/sop.py`)

```sql
-- Version 1: SOP-Definitionen, Trigger-Bindings, Runs, Checkpoints
CREATE TABLE IF NOT EXISTS sop_definitions (
    sop_name TEXT PRIMARY KEY,
    revision INTEGER NOT NULL,
    manifest_hash TEXT NOT NULL,
    definition_json TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS sop_trigger_bindings (
    binding_id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    sop_name TEXT NOT NULL REFERENCES sop_definitions(sop_name),
    allowed_events_json TEXT NOT NULL,
    schema_hash TEXT NOT NULL,
    size_limit_bytes INTEGER NOT NULL,
    rate_limit_per_minute INTEGER NOT NULL,
    target_route TEXT NOT NULL,
    secret_ref TEXT,
    enabled INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL,
    UNIQUE (source, sop_name)
);

CREATE TABLE IF NOT EXISTS sop_runs (
    run_id TEXT PRIMARY KEY,
    sop_name TEXT NOT NULL REFERENCES sop_definitions(sop_name),
    sop_revision INTEGER NOT NULL,
    trigger_type TEXT NOT NULL CHECK (trigger_type IN
        ('webhook','file','queue','cron','tool')),
    trigger_event_id TEXT,
    state TEXT NOT NULL,
    current_step TEXT,
    revision INTEGER NOT NULL DEFAULT 0,
    claim_holder TEXT,
    claim_expires_at REAL,
    boot_id TEXT,
    approval_deadline_at REAL,
    approval_state TEXT CHECK (approval_state IS NULL OR approval_state IN
        ('pending','granted','denied','expired')),
    requested_by_principal TEXT NOT NULL,
    owner_agent TEXT NOT NULL,
    route_channel TEXT NOT NULL,
    route_target TEXT NOT NULL,
    error_code TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    terminal_at REAL,
    UNIQUE (trigger_type, trigger_event_id)
);
CREATE INDEX IF NOT EXISTS idx_sop_runs_open ON sop_runs (state)
    WHERE terminal_at IS NULL;
CREATE INDEX IF NOT EXISTS idx_sop_runs_deadline ON sop_runs (approval_deadline_at)
    WHERE approval_state = 'pending';

CREATE TABLE IF NOT EXISTS sop_checkpoints (
    run_id TEXT NOT NULL REFERENCES sop_runs(run_id),
    step_id TEXT NOT NULL,
    seq INTEGER NOT NULL,
    payload_hash TEXT NOT NULL,
    created_at REAL NOT NULL,
    PRIMARY KEY (run_id, step_id, seq)
);
```

`UNIQUE (trigger_type, trigger_event_id)`: SQLite behandelt NULLs in UNIQUE-Indizes als distinkt; die Doppelannahme desselben Ereignisses wird dennoch atomar durch den Code-Pfad `accept_trigger` verhindert (INSERT mit explizit benannter Ereigniskennung und Konfliktprüfung in derselben Transaktion). Der Negativtest in AP-9.2 weist beides nach (NULL-Mehrfachanlage für nicht-ereignisbasierte Trigger erlaubt; doppeltes Ereignis liefert denselben Annahmestatus ohne zweiten Run).

### 7.4 Upgrade-, Interrupt- und Rollbackpfad

- **Upgrade:** `Storage.open()` führt für gateway.sqlite `apply_migrations(MIGRATIONS)` bis v12 aus; anschließendes `StorageRouter.open()` führt für cron/sop jeweils `apply_migrations` aus. Gateway v12 baut auf v11 (Phase 8) auf. Vor der Integration wird die Migration an einer **Kopie** des Bestands samt WAL geprobt, danach Neustart der Kopie, Zeilenzahlen und Stichproben verglichen (README §6).
- **Interrupt:** DDL und `schema_version`-Update werden durch die BEGIN-IMMEDIATE/COMMIT-Hülle aus Phase 2 gemeinsam committed oder gemeinsam zurückgerollt. Ein Abbruch mitten in v12 hinterlässt entweder v11 komplett oder v12 komplett; der nächste Start setzt an der erkannten Version fort, ohne doppelte Buchungszeilen.
- **Rollback:** Keine automatische Rückmigration. Rückweg = Schreibzugriffe stoppen, Bestand samt WAL sichern, letzte kompatible Version (Stand vor Phase 9) mit verifizierter Sicherung isoliert starten (BUILD_PLAN.md „Rückweg“). Da v12 nur neue Tabellen anlegt (kein Umbau bestehender Tabellen), ist ein Rückstart auf v11 ohne Datenverlust möglich; die neuen Tabellen bleiben unangetastet liegen und werden bei einem späteren Vorwärtsstart wiederverwendet. `cron/jobs.db` und `sop/runs.db` werden beim Rückweg zusammen mit der Datenwurzel gesichert; ihre Dateien werden nicht gelöscht.

## 8. Arbeitspakete

### AP-9.1 — `storage/router.py`, `storage/migrations.py`, `VersionedDatabase`, Boot-Identität

- **Voraussetzungen/Dateien:** `src/bloodclaw/storage/worker.py` (MODIFY), `src/bloodclaw/storage/migrations.py` (MODIFY: Register aus Phase 2 erweitern), `src/bloodclaw/storage/router.py` (ADD), `src/bloodclaw/gateway/bootstrap.py` (MODIFY, nur Router-Öffnung + Boot-Identität), `tests/component/test_storage_router.py` (ADD), `tests/support/fake_clock.py` (ADD).
- **Implementierungsschritte:**
  1. In `storage/worker.py` `VersionedDatabase` für cron/sop ergänzen. Öffnen, PRAGMAs, Migrieren und Schließen laufen ausschließlich in Jobs des vorhandenen Storage-Workers; `apply_migrations` und `schema_version` kommen aus Phase 2, keine zweite Migrationslogik.
  2. `storage/migrations.py` nur um `MIGRATIONS[11]` (v12), `MIGRATIONS_CRON[0]` und `MIGRATIONS_SOP[0]` erweitern; die Funktion `apply_migrations(conn, scripts)` aus Phase 2 unverändert aufrufen.
  3. `StorageRouter(storage, data_root)` gemäß Abschnitt 6.3 implementieren: `run_serial` delegiert an `storage.run_serial`; `open()` öffnet die beiden Auxiliary-DBs im selben Worker-Job; kein eigener Writer-Thread und keine eigene Queue.
  4. `BootIdentity` in `jobs/lifecycle.py` anlegen; `WallClock` aus `storage/revocations.py` für `started_at`/Leases importieren, monotone `Clock` nur für Timeouts. `GatewayBootstrap.start()` erzeugt die Boot-Identität nach der Lockfile-Besitznahme und übergibt sie an Router/Recovery/Scheduler.
  5. Bootstrap öffnet zuerst den Phase-2-`Storage`, danach `StorageRouter(storage, data_root)`; `BootstrapResult` erhält `router` und `boot`; jeder Fehler führt zu `Readiness.FAILED` mit stabilem Code.
- **Produktive Verdrahtung:** Echter Eingang = `GatewayBootstrap.start()` (CLI `bloodclaw gateway init/status` aus Phase 2). Senke = drei migrierte SQLite-Dateien unter der Datenwurzel; `Storage.open()` migriert gateway.sqlite, `StorageRouter.open()` ausschließlich cron/sop. Jeder spätere Store (AP-9.3 bis AP-9.8) erhält genau diese Router-Instanz; es existiert kein zweiter Verbindungspfad.
- **Fehlerbehandlung/Sicherheitsgrenzen:** `router_not_open`, `router_already_open`, `migration_failed:<v>`; Speicherfehler fail closed (README §7): Start bricht ab, kein stiller Default. Niemals Locks über Modell-/Netzwerkaufrufe; `run_serial` führt nur kurze Transaktionen aus.
- **Tests:** `tests/component/test_storage_router.py` gegen echte SQLite-Dateien in `tmp_path`: (a) alle drei DBs geöffnet und migriert, (b) parallele `run_serial`-Aufrufe serialisieren und protokollieren für gateway/cron/sop dieselbe `threading.get_ident()`-ID, (c) Connection-Zugriff aus einem fremden Thread → `connection_thread_affine`, (d) zweiter `open()` → `router_already_open`, (e) korrupte DB → `migration_failed`, (f) injizierter Interrupt und Neustart → genau eine committed Version, keine halben oder doppelten Zeilen.
- **Akzeptanzkriterien:** `uv run --locked pytest -q tests/component/test_storage_router.py` grün; Bestandstests `tests/component/test_storage.py` unverändert grün (keine Regression); zwei Gateway-Generationen auf derselben Datenwurzel: zweite wird weiterhin mit `already_running` abgelehnt.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] Commit-SHA eintragen |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_storage_router.py tests/component/test_storage.py` |
| Beobachtetes Ergebnis | [ ] Anzahl grüner Tests, Ausgabe einfügen |
| User-Boundary-Nachweis | [ ] `bloodclaw gateway status` nach Start zeigt drei migrierte DBs (Schema-Versionen 12/1/1) in der Diagnoseausgabe; Revision, Umgebung, Erwartung und beobachtetes Ergebnis protokollieren |

### AP-9.2 — Migration 12 sowie cron/sop-Erstmigrationen mit Upgrade-/Interrupt-Proben

- **Voraussetzungen/Dateien:** AP-9.1; `src/bloodclaw/storage/migrations.py` (MODIFY: v12, cron v1, sop v1 eintragen), `tests/component/test_migration_12.py` (ADD).
- **Implementierungsschritte:**
  1. DDL aus Abschnitt 7.1–7.3 exakt in `MIGRATIONS[11]` (v12 = 12. Eintrag), `MIGRATIONS_CRON[0]`, `MIGRATIONS_SOP[0]` übernehmen.
  2. Migrationstest-Harness: Kopie einer v11-Datenbank (mit synthetischen Fülldaten) samt WAL anlegen, `StorageRouter.open()` auf der Kopie, Vergleich der Zeilenzahlen aller Bestandstabellen vorher/nachher und Stichproben aus `sessions`/`messages`.
  3. Interrupt-Probe: SQLite-Progress-Handler bricht nach einer festen Statement-Anzahl ab; Rollback zeigt den vollständigen Ausgangsstand, Neustart erreicht genau die nächste Version mit vollständigen Tabellen und ohne Doppelzeilen.
  4. Negativprobe: v12-Script mit absichtlich ungültigem Statement → `migration_failed:12`, Bestand unverändert.
- **Produktive Verdrahtung:** Eingang = Storage-Start gefolgt von Router-Start; Senke = neue Tabellen in allen drei DBs; die Stores aus AP-9.3/9.4/9.6 arbeiten ausschließlich auf diesen Tabellen.
- **Fehlerbehandlung/Sicherheitsgrenzen:** Vor destruktiven Umbauten Bestand samt WAL sichern (hier entfallen Umbauten, v12 ist rein additiv — trotzdem Sicherungskopie in der Probe); keine automatische Rückmigration.
- **Tests:** `tests/component/test_migration_12.py`: Upgrade an Kopie, Interrupt+Wiederanlauf, Negativscript, Zeilenzahl-/Stichprobenvergleich, UNIQUE-Verhalten von `sop_runs(trigger_type, trigger_event_id)` inkl. NULL-Fall und Doppelereignis (siehe Abschnitt 7.3).
- **Akzeptanzkriterien:** Migration an Kopie mit anschließendem Neustart geprobt und protokolliert; alle Negativfälle brechen fail closed ab; `uv run --locked pytest -q tests/component/test_migration_12.py` grün.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_migration_12.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] `bloodclaw gateway diagnose` (Phase 2) meldet nach Upgrade Schema 12/1/1 ohne Datenverlust; Protokoll mit Revision/Umgebung/Soll/Ist |

### AP-9.3 — `jobs/lifecycle.py`-Primitive, `jobs/control_plane.py`, Settle-Intent und Artefakt-Digest

- **Voraussetzungen/Dateien:** AP-9.2; `src/bloodclaw/jobs/lifecycle.py` (MODIFY: um `Lease`, `cas_transition`, `owner_proven_gone` ergänzen), `src/bloodclaw/jobs/control_plane.py` (ADD), `tests/component/test_control_plane.py` (ADD).
- **Implementierungsschritte:** Klassen und Funktionen exakt gemäß Abschnitten 6.1 (`TaskState`), 6.2, 6.5 implementieren. `ControlPlaneStore` führt jedes SQL innerhalb `router.run_serial` aus. `settle()` setzt voraus, dass zuvor `store_settle_intent()` erfolgreich war, und führt Vergleich+Setzen in **einer** Transaktion aus. `write_artifact()` schreibt Bytes atomar und hasht SHA-256.
- **Produktive Verdrahtung:** Eingang = `ControlPlaneStore.create_task` aus den Managern in AP-9.7/9.8; Senke = Zeile in `control_plane_tasks` + Artefaktdatei im Workspace-Artefaktverzeichnis mit Digest-Verweis in der Zeile. Der erste echte produktive Aufruf erfolgt in AP-9.7 (Hintergrundelegation); bis dahin ist der Store über `tests/component/test_control_plane.py` und einen Lesepfad in `gateway diagnose` erreichbar.
- **Fehlerbehandlung/Sicherheitsgrenzen:** `cas_conflict`, `terminal_already_set`, `lease_expired`, `settle_intent_conflict`, `artifact_digest_mismatch`, `artifact_missing`; terminale Zeilen werden niemals überschrieben; Lese-/Abbruchzugriff nur für Ersteller und überlieferte Aufruferkette (Prüfung gegen `owner_principal`; fremde und nicht vorhandene Objekte liefern dasselbe Ergebnis).
- **Tests:** `tests/component/test_control_plane.py` (echte SQLite via Router): CAS-Doppelübergang → genau ein Gewinner; Settle bei konkurrierender Cancellation → Cancellation bleibt Gewinner; Artefakt-Digest manipuliert → `artifact_digest_mismatch`; Lease abgelaufen + fremder Boot → Übernahme nur mit `owner_proven_gone=True`; Negativ: `owner_proven_gone=False` (PID lebt / Zugriff verweigert injiziert) → Zeile unangetastet.
- **Akzeptanzkriterien:** Alle terminalen Übergänge sind nachweislich CAS; kein Test erzeugt zwei terminale Gewinner; `uv run --locked pytest -q tests/component/test_control_plane.py` grün.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_control_plane.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] `/tasks` (ab AP-9.9) zeigt eine angelegte Taskzeile mit Status; bis dahin Diagnoseausgabe `gateway diagnose` mit Taskzeile; Protokoll |

### AP-9.4 — `jobs/cron.py`-Scheduler und `gateway/preemption.py`

- **Voraussetzungen/Dateien:** AP-9.3; `src/bloodclaw/jobs/cron.py` (ADD), `src/bloodclaw/gateway/preemption.py` (ADD), `tests/component/test_cron.py` (ADD), `tests/component/test_preemption.py` (ADD).
- **Implementierungsschritte:** `CronRunState`, `CronJob`, `CronStore`, `CronScheduler` gemäß Abschnitt 6.6; `PreemptionSignal` gemäß 6.4. Scheduler pollt über injizierbare Uhr; Claims einschließlich Run-Anlage atomar bis `max_concurrent`, danach `start_run`; Jitter aus injizierter Zufallsquelle; Catch-up/One-Shot/Reschedule gemäß `reschedule()`; Shutdown-Grace.
- **Produktive Verdrahtung:** Eingang = konfigurierte Cron-Jobs (Config-Sektion `scheduler`, AP-9.9) und zur Laufzeit angelegte Jobs (`/cron`, `/loop` ab AP-9.9); Senke = `cron_runs`-Zeilen + ausgeführter Agentenlauf unter dem Risk-Profil des Besitzers mit `unattended=True` im Dispatcher (Phase 3). Der Scheduler startet in `GatewayBootstrap.start()` erst nach erfolgreicher Recovery; die feste Reihenfolge wird in AP-9.9 verdrahtet: Router → Recovery → Scheduler → READY.
- **Fehlerbehandlung/Sicherheitsgrenzen:** `claim_conflict`, `capacity_reached`, `invalid_schedule`, `invalid_timezone`, `self_schedule_forbidden`, `unattended_approval_required`; unbeaufsichtigte Läufe erteilen sich nie selbst Freigaben (Dispatcher-`unattended` aus Phase 3); laufende Jobs werden bei Scheduler-Shutdown nicht neu gestartet; die Grace-Time entscheidet über Abwarten oder Abbruch.
- **Tests:** `tests/component/test_cron.py`: zwei Scheduler-Instanzen → genau ein Claim-Gewinner; `claim()` erzeugt atomar `cron_claims` + `cron_runs` und liefert `CronClaim(claim_id, run_id)`; `start_run()` CAS `claimed→running`, zwei Starter → genau einer; `complete_run(run_id, ...)` CAS terminal, zweiter Abschluss wirkungslos; `max_concurrent`, Catch-up, Jitter, One-Shot und Selbstplanungs-Verbot; approval-pflichtiges Werkzeug im unbeaufsichtigten Lauf → Deny. `tests/component/test_preemption.py`: `notify_user_activity` erhöht epoch; alter Token und neue BootIdentity liefern jeweils `is_current=False`; `generation_changed`/`preemption_epoch_changed` werden nicht als Exceptions oder Fehlercodes erwartet.
- **Akzeptanzkriterien:** Doppelausführung ausgeschlossen (Claim-Test); `uv run --locked pytest -q tests/component/test_cron.py tests/component/test_preemption.py` grün.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_cron.py tests/component/test_preemption.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] Ein per Config angelegter Cron-Job läuft zur injizierten Zeit genau einmal durch den echten Scheduler; Status in `gateway diagnose`; Protokoll |

### AP-9.5 — `jobs/heartbeat.py` (Heartbeat als Cron-Jobart)

- **Voraussetzungen/Dateien:** AP-9.4; `src/bloodclaw/jobs/heartbeat.py` (ADD), `tests/component/test_heartbeat.py` (ADD).
- **Implementierungsschritte:** `HeartbeatFinding`, `HeartbeatRunner` gemäß 6.7. Heartbeat-Jobs werden als `cron_jobs`-Zeilen mit `job_kind='heartbeat'` angelegt; die heartbeat-spezifischen Spalten (`target_route`, `quiet_hours_json`, `last_finding_hash`, `last_finding_at`) werden nur für diese Jobart gelesen/geschrieben (im Code erzwungen, Negativtest). `HEARTBEAT.md` liefert optionale Prüfinhalte und erzeugt weder Jobs noch Rechte. Typisierte Prüfungen (`kind='typed'`) laufen vollständig ohne LLM.
- **Produktive Verdrahtung:** Eingang = `/heartbeat create` (ab AP-9.9) bzw. Config; Senke = Befund in `cron_runs.finding_hash` + getrennte Zustellbuchung `delivery_state` über die Outbox aus Phase 6/7 (erwarteter Nachweis; bis dahin strukturiertes Diagnoseereignis). Ohne Aufgabe kein Modellaufruf; leere/unveränderte Ergebnisse bleiben still; Entwarnung bei Wiederherstellung; vor Versand erneut auf Aktualität prüfen.
- **Fehlerbehandlung/Sicherheitsgrenzen:** `no_work_no_model_call`, `quiet_hours_active`, `delivery_failed`, `stale_finding`; geänderte Befunde je Ziel dedupliziert; Zustellfehler startet fachliche Arbeit nicht neu; `HEARTBEAT.md` erteilt keine Autorisierung.
- **Tests:** `tests/component/test_heartbeat.py`: identischer Befund zweimal → zweite Meldung unterdrückt; Ruhezeit → zurückgestellt; Entwarnung nach Störung → genau eine Meldung; Zustellfehler → `delivery_state='failed'`, kein neuer fachlicher Lauf; Negativ: Zugriff auf Heartbeat-Spalten bei `job_kind='agent'` wird im Code abgelehnt (Schichttest).
- **Akzeptanzkriterien:** DESIGN.md §14 „Heartbeat und Webhook“-Fälle (identische Prüfungen, Ruhezeit, Entwarnung, doppelte Ereignisse) als Tests abgebildet; `uv run --locked pytest -q tests/component/test_heartbeat.py` grün.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_heartbeat.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] `/heartbeat` zeigt Jobverlauf mit übersprungen/unverändert/gemeldet/Zustellung fehlgeschlagen (ab AP-9.9); Protokoll |

### AP-9.6 — `jobs/sop.py` (Trigger, Checkpoints, Approval-Deadlines)

- **Voraussetzungen/Dateien:** AP-9.4; `src/bloodclaw/jobs/sop.py` (ADD), `src/bloodclaw/tools/registry.py` (ADD, zunächst mit den vier SOP-Werkzeugen), `tests/component/test_sop.py` (ADD).
- **Implementierungsschritte:** `SopRunState`, `SopTriggerBinding`, `SopStore` und die vier SOP-Werkzeuge gemäß 6.8 implementieren. Definitionsladen aus `<sops_dir>/<name>/SOP.toml` + optional `SOP.md` mit Manifest-Hash; Runtime standardmäßig deaktiviert, bis `sops_dir` konfiguriert ist (`sop_runtime_disabled`). Offline-Werkzeuge (validieren/zeigen/visualisieren) laufen ohne Run-Store.
- **Produktive Verdrahtung:** Eingang = authentifiziertes Ereignis an einer Trigger-Binding-Quelle, periodischer SOP-Wartungstakt (Cron-Jobart `sop_maintenance`) oder Werkzeug `sop_execute`; Senke = `sop_runs`/`sop_checkpoints`-Zeilen in `sop/runs.db` und Schrittwerkzeuge über den Dispatcher. Vor Annahme eines Laufs muss der Store bereit sein; bei Ausfall keine weitere Ausführung (`sop_store_unavailable`).
- **Fehlerbehandlung/Sicherheitsgrenzen:** `trigger_disabled`, `invalid_signature`, `replay_detected`, `schema_mismatch`, `size_exceeded`, `rate_exceeded`, `approval_deadline_expired`, `headless_approval_required`, `revision_conflict`; Wartezustand und ursprüngliche Frist bleiben über Neustarts erhalten; Fristablauf → Ablehnung; keine automatische Genehmigung/Fristverlängerung; keine freie Ausführung aus Payloads; interne Beobachter erhalten nur redigierte, versionierte Ereignisse in isolierten Workern und blockieren nie den Gateway-Loop.
- **Tests:** `tests/component/test_sop.py` (echte `sop/runs.db`): doppeltes Ereignis → genau ein Run (gleicher Annahmestatus); ungültige Signatur → abgelehnt vor Anlage; Fristablauf mit injizierter Uhr → `expired`/`denied`, kein Schritt danach; Headless-Lauf mit freigabepflichtigem Schritt → sofort `headless_approval_required`; Store-Ausfall vor Dispatch → keine Ausführung; Checkpoint mit veralteter Revision → `revision_conflict`; Neustart während `waiting_approval` → Frist unverändert.
- **Akzeptanzkriterien:** DESIGN.md §14 „SOP und Subagenten“ (Store-Ausfall vor Dispatch, Neustart während Freigabe, Fristablauf mit kontrollierter Uhr) als Tests nachgewiesen; `uv run --locked pytest -q tests/component/test_sop.py` grün.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_sop.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] `sop_status` über den echten Dispatcher zeigt Run mit Checkpoint und Approval-Frist; Protokoll mit Revision/Umgebung/Soll/Ist |

### AP-9.7 — `jobs/delegation.py` (Subagenten Tiefe 1, Delegation forbidden/bounded/independent)

- **Voraussetzungen/Dateien:** AP-9.3, AP-9.4; `src/bloodclaw/jobs/delegation.py` (ADD), `src/bloodclaw/tools/registry.py` (MODIFY: `spawn_subagent`, `delegate`), `src/bloodclaw/core/turn.py` (MODIFY: `RunContext` gemäß PE-9-6), `tests/component/test_delegation.py` (ADD).
- **Implementierungsschritte:** `DelegationMode`, `DelegationTarget`, `SubagentManager`, `DelegationManager` gemäß 6.9 implementieren. `RunContext` (optional `owner_agent`, `principal`, `route`, `parent_task_id`, `depth`, `preemption_token`) als vertrauenswürdiger Ausführungskontext einführen; er wird ausschließlich vom Gateway befüllt, niemals aus Modellargumenten. Planung PE-9-6: Dieses frische Tool-Set und der Ausschluss autoritätsnaher MCP-Server werden in `ARCHITECTURE.md` §10.4 und `DESIGN.md` §10.3 synchronisiert.
- **Produktive Verdrahtung:** Eingang = Modell-Werkzeugaufruf `spawn_subagent`/`delegate` durch den Dispatcher (Phase 3) im echten Turn; Senke = Kind-Turn mit frischem, aus der Parent-Registry verengtem Tool-Set und verengtem Kontext bzw. Task-Zeile + Artefakt bei Hintergrundelegation; nur die finale Kind-Antwort kehrt in die Parent-History zurück, Zwischenschritte erscheinen unter dem Kind-Span in Logs. Kind-Sessions sind isoliert (`subagent-<id>` bzw. `cron-<id>`); Memory-Schreibzugriffe des Kindes laufen unter der Parent-Identität; Cron-Kinder deaktivieren `memory.auto_save` (opt-in Schreibzugriffe bleiben möglich); Provider-Fallbacks des Kindes bleiben innerhalb der Provider-Allowlist des Parents.
- **Fehlerbehandlung/Sicherheitsgrenzen:** `delegation_forbidden` (Default), `unknown_target`, `depth_exceeded` (Tiefe ≥ 1 beim Spawn), `approval_route_unreachable`, `widening_attempt` (jeder Vererbungsversuch, der Rechte/Memory/Provider/Budget erweitern würde, wird strukturell abgelehnt); autoritätsnahe MCP-Server werden an Delegationsgrenzen nicht vererbt (Abnahme erst Phase 13); Kindinhalte aus fremden Quellen bleiben `untrusted`; ein Kind kann keine Freigaben für den Parent erteilen.
- **Tests:** `tests/component/test_delegation.py`: Subagent auf Tiefe 1 spawnen lassen → `depth_exceeded`, null Kind-Prozesse; `delegate` ohne Config → `delegation_forbidden`; `bounded` erbt Tool-Obergrenze (Kind-Werkzeug über Limit → abgelehnt); `independent` mit nicht erreichbarer Approval-Route → `approval_route_unreachable`; Vererbungsversuch mit erweiterter Memory-Allowlist → `widening_attempt`; Hintergrundelegation erzeugt Task-Zeile vor Start und Artefakt mit Digest nach Abschluss; kindinitiierter Freigabeversuch für den Parent → abgelehnt.
- **Akzeptanzkriterien:** BUILD_PLAN.md-Etappe-9-Abnahme „Subagenten standardmäßig sperren, bei Freigabe auf Tiefe eins begrenzen. Rechte, Memory-Scope und Budget dürfen nur enger werden“ als Tests nachgewiesen; `uv run --locked pytest -q tests/component/test_delegation.py` grün.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_delegation.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] `/subagents list` zeigt den Kindlauf mit Tiefe und Erbe; ein Spawn-Versuch auf Tiefe 1 wird in der Oberfläche sichtbar abgelehnt; Protokoll |

### AP-9.8 — `jobs/goals.py` und Ledger-Attribution in `usage/budget.py`

- **Voraussetzungen/Dateien:** AP-9.3; `src/bloodclaw/jobs/goals.py` (ADD), `src/bloodclaw/usage/budget.py` (MODIFY), `tests/component/test_goals.py` (ADD), `tests/component/test_budget_router.py` (MODIFY: neue Attributionsfälle).
- **Implementierungsschritte:** `GoalState`, `GoalAdmission`, `GoalController` gemäß 6.10 implementieren. `BudgetReservation` und `UsageEntry` um optionale Felder `agent_alias`, `task_id`, `goal_id` erweitern (beim Lesen fehlende Felder = `None`, abwärtskompatibel). `check_and_reserve(max_cost_usd, *, role, provider, model, max_tokens=None, reference=None, agent_alias=None, task_id=None, goal_id=None)` persistiert diese Felder in `usage_reservations`; `reconcile` und `reconcile_failed` lesen sie ausschließlich aus der Reservierung und reichen sie an `CostLedger.append()` durch. So bleibt die Attribution auch beim Crash erhalten. `CostLedger.spent_for_goal(goal_id) -> float` summiert `cost_usd` über `read_all()` gefiltert nach `goal_id`.
- **Produktive Verdrahtung:** Eingang = `/goal <Ziel>` (ab AP-9.9) und Modellvorschlag über dasselbe Admission-Gate; Senke = Task-Zeile (`task_kind='goal'`) + `goal_extensions`-Zeile in `gateway.sqlite`; jeder Modellaufruf des Goals läuft mit `goal_id`-Attribution bereits in `check_and_reserve` und anschließend in `costs.jsonl`; `remaining_budget_usd` ist eine reine Lese-Sicht. Hintergrundpfade (Cron/Subagent/Delegation) nehmen nur teil, wenn sie Abschlussstatus und Usage an das besitzende Goal zurückmelden.
- **Fehlerbehandlung/Sicherheitsgrenzen:** `goal_admission_denied`, `goals_disabled`, `max_active_goals`, `goal_completion_required`, `budget_limit_exceeded`; kein separater versteckter Zähler; Goal-Budget ist ein Limit über Usage-Datensätzen, der Rest wird immer abgeleitet.
- **Tests:** `tests/component/test_goals.py`: Admission mit vom Modell deklarierter Identität → `goal_admission_denied`; Goal überlebt Neustart (Zustand aus DB); Status zeigt abgeleiteten Rest; Abschluss nur durch `complete()` → vorheriger Abschlussversuch „durch Stille“ wird nicht als `completed` verbucht; Budgetüberschreitung blockiert vor dem Aufruf; `goal_id` ist bereits in der aktiven Reservierung und nach einem Crash in `booked_failed` sowie in genau einer Ledger-Zeile erhalten. `tests/component/test_budget_router.py` um Attributions- und `spent_for_goal`-Fälle erweitert, Bestandsfälle unverändert grün.
- **Akzeptanzkriterien:** DESIGN.md §10.4 und §14 (Goals im Control Plane, explizite Abschlussentscheidung, Budget aus Ledger) als Tests nachgewiesen; `uv run --locked pytest -q tests/component/test_goals.py tests/component/test_budget_router.py` grün.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_goals.py tests/component/test_budget_router.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] `/goal <Ziel>` in der TUI legt ein sichtbares Goal an, `/goal status` zeigt Budget als Ledger-Sicht, `/goal cancel` bricht ab; Protokoll |

### AP-9.9 — `jobs/recovery.py`, Bootstrap-Verdrahtung, Config, Befehle, End-to-End

**Zusätzliche Abnahme** — Unterbrechung und Wiederanlauf in der phasenübergreifenden Lernabnahme nachweisen. [Vertrag L](coverage.md#l--geschlossener-lernzyklus).

- **Voraussetzungen/Dateien:** AP-9.1–9.8; `src/bloodclaw/jobs/recovery.py` (ADD), `src/bloodclaw/gateway/bootstrap.py` (MODIFY), `src/bloodclaw/config/loader.py`/`schema.py`/`validation.py` (MODIFY gemäß PE-9-7; ADD-Owner war Phase 5), `src/bloodclaw/commands/registry.py` (MODIFY), `src/bloodclaw/i18n/locales/de.ftl` (MODIFY), `tests/component/test_recovery.py`, `tests/component/test_commands_jobs.py`, `tests/integration/test_background_stores.py`, `tests/system/test_background_jobs_e2e.py` (ADD).
- **Implementierungsschritte:**
  1. `RecoveryService` gemäß 6.11 implementieren; Startreihenfolge in `GatewayBootstrap.start()` fixieren: Config → Datenwurzel → Lockfile → Router+Migrationen → Boot-Identität → `run_startup_recovery()` → Cron-Scheduler starten → SOP-Store-Bereitschaft prüfen → `READY`. Bereitschaft erst nach Recovery melden (ARCHITECTURE.md §14.1).
  2. Config-Sektionen gemäß DESIGN.md §13: `scheduler`/`cron` (`max_concurrent`, Catch-up, Jitter, Auto-Delete, Selbstplanungs-Erlaubnis Default aus, Shutdown-Grace), `sop` (`sops_dir` Standard ungesetzt = Runtime aus, Approval-Timeout-Policy fail closed), `delegation` (Default `forbidden`, `delegates`-Einträge `bounded`/`independent`, Tiefenlimit 1), `goals` (`enabled`, erlaubte Rollen, Standardbudget, maximale aktive Goals). Unbekannte Schlüssel/Werte blockieren den Start.
  3. Befehlsregistrierung gemäß COMMANDS.md mit Flächen/Rechten: `/goal` (WRITE), `/cron`, `/loop`, `/proactive` (WRITE), `/tasks`, `/agents`, `/subagents`, `/bg`, `/review` (WRITE: einen Review-Task anfordern, bei `delegation=forbidden` sichtbar ablehnen), `/suggestions` (READ), `/suggest`, `/blueprint`, `/bp` (WRITE: Automation-Vorschlag anlegen; Zeit, Budget und Zielroute vor einer separaten Aktivierung bestätigen), `/heartbeat`/`/hb` (WRITE für create/test/pause/resume). Handler verdrahten die Manager aus AP-9.4–9.8; unbekannte Slash-Befehle bleiben lokal ablehnbar und lösen keinen Modellaufruf aus.
  4. i18n-Schlüssel für alle neuen Nutzertexte in `de.ftl`.
  5. Systemtest-Verdrahtung über alle internen Grenzen.
- **Produktive Verdrahtung:** Echter Eingang = CLI/TUI-Befehl und Kanalnachricht; Senke = die drei Stores plus isolierte Worker-Ausführung. Der komplette Pfad „Nutzerbefehl → Admission → persistenter Datensatz → Ausführung unter Besitzerprofil → CAS-Abschluss → Statusanzeige“ ist ohne Mock an internen Grenzen durchlaufbar (nur externe Provider gemockt).
- **Fehlerbehandlung/Sicherheitsgrenzen:** Recovery dupliziert keine Seiteneffekte; unklare Besitzverhältnisse bleiben unangetastet und werden im `RecoveryReport.left_untouched` sichtbar; ein dauerhaft fehlerhafter Start erzeugt keine schnelle Neustartschleife; Shutdown schließt Eingänge, sichert Checkpoints und beendet Worker innerhalb der Grace-Frist.
- **Tests:** `tests/component/test_recovery.py`: toter Boot + abgelaufene Lease → `lost`; lebender Prozess (PID-alive injiziert) → unangetastet; Zugriff verweigert (injiziert) → unangetastet + in `left_untouched`; Settle-Intent mit korruptem Artefakt → konservativ `failed`; Settle-Intents werden vor Lost-Reconciliation abgearbeitet. `tests/component/test_commands_jobs.py`: Dispatch je Befehl/Alias einschließlich `/review`, `/suggestions`, `/suggest`, `/blueprint` und `/bp`, `/review` ohne Delegationsfreigabe → `delegation_forbidden`, Rechteverletzung → lokale Ablehnung ohne Modellaufruf. `tests/integration/test_background_stores.py`: Router + CronStore + SopStore + ControlPlaneStore real zusammen. `tests/system/test_background_jobs_e2e.py`: (a) Cron-Lauf von Config bis Status, (b) Prozess vor und nach Dispatch beenden → nur nachweislich verlorene Arbeit wird übernommen, (c) Nutzerarbeit unterbricht Hintergrundjob vor dessen nächstem Commit (Preemption), (d) bei ungewissem externem Ergebnis keine doppelte Wirkung, (e) unbeaufsichtigter Job kann sich weder selbst freigeben noch unzulässig neu planen.
- **Akzeptanzkriterien:** Vollständige BUILD_PLAN.md-Etappe-9-Abnahme als Systemtests nachgewiesen; `uv run --locked pytest -q tests/component/test_recovery.py tests/component/test_commands_jobs.py tests/integration/test_background_stores.py tests/system/test_background_jobs_e2e.py` grün.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_recovery.py tests/component/test_commands_jobs.py tests/integration/test_background_stores.py tests/system/test_background_jobs_e2e.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] Alle Matrixzeilen aus Abschnitt 11 mit Revision, Umgebung, Aktion, Soll/Ist protokolliert |

## 9. End-to-End-Abläufe

1. **Hauptpfad Cron:** Config lädt `scheduler`-Sektion → `GatewayBootstrap.start()` öffnet Storage (Gateway-Migration) und danach den Router (cron/sop-Migrationen), erzeugt Boot-Identität, Recovery läuft, Scheduler startet → zur fälligen Zeit legt `CronStore.claim()` atomar `cron_claims` + `cron_runs` an und liefert `CronClaim` → `start_run()` CAS `claimed→running` → Agentenlauf unter Besitzerprofil mit `unattended=True` → Erfolg → `complete_run` setzt per CAS `succeeded`, One-Shot wird bei `auto_delete` gelöscht, sonst deaktiviert; wiederkehrender Job wird auf den nächsten Termin vorgeschoben → Status in `/cron` und `gateway diagnose`.
2. **Hauptpfad Hintergrundelegation:** `delegate(background=True)` → Admission prüft Policy (`forbidden` Default) → `ControlPlaneStore.create_task` (Zeile `pending`) → Worker startet, Lease+Heartbeat → Ergebnis-Bytes atomar geschrieben (SHA-256) → `store_settle_intent` → `settle()` in einer Transaktion: nicht-terminale, besitzerpassende Zeile + Intent-Vergleich → `succeeded` mit Artefaktverweis → idempotente Auslieferung des Artefakts anhand Digest.
3. **Fehlerpfad SOP:** Trigger-Ereignis mit ungültiger Signatur → `invalid_signature` vor jeder Nebenwirkung, kein Run. Zweiter Fall: Run in `waiting_approval`, Frist mit injizierter Uhr abgelaufen → `decide_approval` setzt `expired`/`denied` per CAS, kein Schritt danach; kein timeout-Gewinner überschreibt einen anderen terminalen Zustand.
4. **Abbruch durch Nutzerarbeit:** Nutzer sendet Nachricht → `PreemptionSignal.notify_user_activity()` (epoch+1) → laufender Hintergrundjob prüft vor seinem nächsten Commit `is_current(token)` → falsch → verwirft Staging, schreibt nichts, Cursor bleibt stehen; der Job geht kontrolliert in `cancelled` (Cron/SOP) bzw. bleibt mit Checkpoint fortsetzbar.
5. **Neustart/Recovery:** Gateway startet neu → neue `boot_id` → `run_startup_recovery()`: (a) Zeilen mit Settle-Intent: Artefakt-Bytes gegen Digest validieren; intakt → Settle abschließen; korrupt/fehlend → konservativ `failed`; (b) erst danach Lost-Reconciliation: Zeile mit alter `boot_id`, abgelaufener Lease und nachweislich toter PID → `lost`; (c) PID lebt oder Zugriff unklar → unangetastet, in `RecoveryReport.left_untouched`; (d) Cron-Claims des toten Boots aufgeräumt; (e) erst danach Scheduler-Start und `READY`.
6. **Goal-Lebenszyklus:** `/goal <Ziel>` → Admission (Principal aus Kontext) → Task-Zeile `active` + `goal_extensions` → Arbeit mit `goal_id`-Attribution im Ledger → Nutzer pausiert (`paused`) → Neustart → Zustand aus DB wiederhergestellt → explizite Abschlussentscheidung (`GoalController.complete`) setzt per CAS `completed`; eine final wirkende Antwort ohne Entscheidung lässt das Goal `active`.

## 10. High-Throughput-Teststrategie

- **Gebündelte Änderungen:** AP-9.1 bündelt die Router-Delegation und `VersionedDatabase` in einem reproduzierbaren Durchgang mit Diff-Kontrolle; die Migrationsextraktion erfolgte bereits in Phase 2; mechanische Änderungen an mehr als fünf Dateien werden nicht mit Funktionsänderungen gemischt (AGENTS.md Regel 7, High-Throughput 1).
- **Während der Umsetzung:** Nur betroffene Pfade mit Ruff/Typprüfer prüfen, z. B. `uv run --locked ruff check src/bloodclaw/storage/router.py src/bloodclaw/jobs/cron.py`. Keine projektweiten Builds zwischen Einzeländerungen.
- **Am Paketende:** Je AP genau die in der Checkliste genannte kleinste aussagekräftige Auswahl; Negativtests und User-Boundary-Proof bleiben Pflicht.
- **Ein Abschlusslauf pro PR:** Vollständige Typprüfung, Offline-Suite (`uv run --locked pytest -m "not live" --ignore=tests/live`) und `uv run --locked bloodclaw eval run` einmal am PR-Ende bzw. der CI überlassen; keine identischen lokalen Vorab-/Nachläufe.
- **Echte SQLite-Nutzung:** Alle Store-, Migrations-, CAS- und Recovery-Tests laufen gegen echte SQLite-Dateien in `tmp_path` (Router aus AP-9.1), nie gegen Mocks. Zeit, Zufall (Jitter), PID-Lebendigkeit und Provider-Antworten werden injiziert (`tests/support/fake_clock.py`, `pid_alive`-Callable).
- **Asynchronität:** Cancel, Timeout (Approval-Fristen, Shutdown-Grace) und verspätete Antworten (Settle nach Abbruch) werden mit injizierter Uhr deterministisch getestet.

## 11. User-Boundary-Matrix

| Nutzeraktion | Äußerste Grenze | Umgebung/Viewport | Erwartung | Erforderlicher Beweis |
|---|---|---|---|---|
| `/cron` bzw. `/loop 5m "Bericht"` in TUI | Command-Registry → CronStore → Scheduler | Textual 80×24 und 120×40 | Job sichtbar mit nächstem Termin; unbeaufsichtigt, keine Selbstfreigabe | Systemtest + Protokoll mit Revision/Soll/Ist; Screenshot oder semantische Renderer-Evidenz |
| `/goal <Ziel>` in TUI | Command → GoalController → `gateway.sqlite` | Textual 80×24 | Goal `active` mit Ledger-Budgetsicht | Systemtest `test_background_jobs_e2e.py` + Protokoll |
| `/goal status`, `/goal pause`, `/goal resume`, `/goal cancel` | GoalController CAS | TUI | Zustandswechsel genau einmal, nach Neustart erhalten | Component- + Systemtest, Neustart-Probe |
| `/tasks`, `/subagents list` | ControlPlaneStore-Lesezugriff (nur Ersteller+Kette) | TUI | Eigene Tasks sichtbar, fremde unsichtbar (fremd und nicht vorhanden liefern dasselbe Ergebnis) | Negativtest mit zweitem Principal |
| `/heartbeat create` mit Prüfliste | Command → CronStore (`job_kind='heartbeat'`) | TUI; Telegram-Kurzmenü bleibt unverändert | Job angelegt; Probelauf ohne Zustellung | Component-Test + Boundary-Protokoll |
| SOP-Freigabe über `sop_approve` im Chat | Dispatcher → SopStore | autorisierter interaktiver Chat | Genau eine Entscheidung, revisionsgebunden; Timeout = Ablehnung | Systemtest mit injizierter Uhr |
| Prozess vor/nach Dispatch beenden (Betreiber) | Gateway-Prozess, Lockfile, Recovery | nativ (Kiri erst Phase 16) | Nur nachweislich verlorene Arbeit wird übernommen; keine doppelte Wirkung | Systemtest (b) aus AP-9.9 mit Protokoll |
| Unbekannter Slash-Befehl `/cronx` | Command-Registry | jede Fläche | Lokale Ablehnung, kein Modellaufruf, kein Tool | Component-Test `test_commands_jobs.py` |

## 12. Definition of Done und sitzungsübergreifende Checkliste

**Definition of Done (Phase 9):** Alle Arbeitspakete AP-9.1 bis AP-9.9 sind implementiert, produktiv verdrahtet und über echte Eingänge erreichbar; Migration 12 sowie cron/sop v1 sind an Kopien mit Neustart geprobt; jede Arbeitsart besitzt ihren kanonischen Owner und ihre eigene State-Machine; sämtliche Negativtests aus den APs sind grün; die User-Boundary-Matrix ist vollständig protokolliert; die BUILD_PLAN.md-Etappe-9-Abnahme ist durch Systemtests belegt; der Dokumentationsabgleich (Abschnitt 13) ist erfolgt; der Abschlussbericht nach AGENTS.md Regel 20 liegt vor.

**Sitzungsübergreifende Checkliste:**

- [ ] AP-9.1 Router/Migrationsregister/Boot-Identität (Revision, Befehl, Ergebnis, Boundary-Nachweis eingetragen)
- [ ] AP-9.2 Migration 12 + cron/sop v1 mit Upgrade-/Interrupt-Proben
- [ ] AP-9.3 Control Plane mit CAS/Settle-Intent/Artefakt-Digest
- [ ] AP-9.4 Cron-Scheduler + Preemption
- [ ] AP-9.5 Heartbeat als Cron-Jobart
- [ ] AP-9.6 SOP-Engine mit Triggern/Checkpoints/Deadlines
- [ ] AP-9.7 Delegation/Subagenten (Tiefe 1, forbidden/bounded/independent)
- [ ] AP-9.8 Goals + Ledger-Attribution
- [ ] AP-9.9 Recovery, Bootstrap, Config, Befehle, End-to-End
- [ ] Migrationsregister `first_build/README.md` §6 unverändert (v12 wie reserviert verwendet, keine Umnummerierung)
- [ ] Unversionierte Entwürfe unter `src/bloodclaw/jobs/` nicht still übernommen (Review-Vermerk im PR)
- [ ] Alle Negativtests aus AGENTS.md Regel 5 an den echten Grenzen (Denial, Timeout, Eskalation, ungeklärte Nebenwirkungen)
- [ ] Doku-Abgleich gemäß Abschnitt 13 abgeschlossen
- [ ] Abschlussbericht (geänderte Dateien, tatsächlich ausgeführte Befehle und Ergebnisse, Verhalten, Risiken, Nebenwirkungen, Rollback-Pfad, offene Punkte/Blocker)
- [ ] Offene Fremdnachweise: Kiri-Laufzeitnachweis (Phase 16), Live-Provider (nie Standard), TUI-Renderer-Evidenz bei Darstellungsänderungen

## 13. Rollback, Dokumentationsabgleich und Handoff

**Rollback:** Da Migration 12 sowie cron/sop v1 rein additiv sind (kein Umbau bestehender Tabellen), ist der Rückweg: (1) Schreibzugriffe stoppen und Gateway kontrolliert beenden (Shutdown-Grace), (2) komplette Datenwurzel samt WAL und allen drei DB-Dateien sichern, (3) letzte Version vor Phase 9 mit der verifizierten Sicherung isoliert starten — die neuen Tabellen/Dateien bleiben unangetastet liegen und werden bei einem späteren Vorwärtsstart wiederverwendet, (4) neuere Änderungen und Löschungen vor Umschaltung abgleichen, (5) keine automatische Rückmigration und keine erneute Ausführung unklarer Aufträge (BUILD_PLAN.md „Rückweg“). Code-Rollback ohne Schemaänderung = Revert des PR.

**Dokumentationsabgleich (verpflichtend im ersten Implementierungspaket der Phase):**

| Dokument | Abzugleichender Abschnitt | Inhalt |
|---|---|---|
| `ARCHITECTURE.md` | §10.1, §14 (Persistenzliste) | Präzisierung: `storage/router.py` als einziger serialisierter Schreibpfad für drei physische DBs wird in Phase 9 (AP-9.1) eingeführt; Boot-Identität = `BootIdentity` mit `boot_id`/`pid`/`started_at`; PE-9-1 (keine phasenübergreifenden Foreign Keys in v12). |
| `ARCHITECTURE.md` | §10.2 | Heartbeat-spezifische Cron-Spalten (`target_route`, `quiet_hours_json`, `last_finding_hash`, `last_finding_at`) sind nur für `job_kind='heartbeat'` belegt (PE-9-2). |
| `DESIGN.md` | §13 Konfigurationsbereiche | Konkrete Defaultwerte der Sektionen `scheduler`/`cron`, `sop`, `delegation`, `goals` aus AP-9.9 bestätigen oder korrigieren. |
| `DESIGN.md` | §10.1–10.4 | Staatliche Übergänge je Arbeitsart (Abschnitt 6.1 dieser Datei) als verbindliche Präzisierung spiegeln. |
| `COMMANDS.md` | Befehlsreferenz „Aufgaben“ | Registrierte Befehle/Aliase/Rechte aus AP-9.9 mit dem Katalog abgleichen; Abweichungen auflösen (COMMANDS.md konkretisiert DESIGN.md §12). |
| Phasenpläne 6–8 | jeweilige Dateiabschnitte | Deren Stores müssen ebenfalls über `storage/router.py` laufen (PE-9-3); kein konkurrierender Schreibpfad. |

**Planungsentscheidungen dieser Phase (mit Doku-Abgleichpflicht):**

- **PE-9-1:** Keine Foreign Keys auf Tabellen anderer Phasen in Migration 12; referenzielle Integrität im Code über den Router. (Abgleich ARCHITECTURE.md §10.5/§14.)
- **PE-9-2:** Heartbeat-Fachdaten als spare Spalten in `cron_jobs`, nur für `job_kind='heartbeat'` belegt und im Code erzwungen; keine zweite Heartbeat-Tabelle (README §7 „Keine zweite Planung neben Cron“). (Abgleich ARCHITECTURE.md §10.2, DESIGN.md §10.1.)
- **PE-9-3:** `storage/router.py` wird in Phase 9 (AP-9.1) eingeführt. Der in Phase 2 eingerichtete `Storage`-Worker bleibt der einzige Writer für `gateway.sqlite`; der Router erweitert denselben Worker um `cron/jobs.db` und `sop/runs.db` und besitzt keinen eigenen Writer-Thread. `storage/migrations.py` stammt aus Phase 2 (dort PE-2-1) und wird hier nur erweitert. Phasen 6–8 verwenden weiterhin `Storage`; ab Phase 9 laufen alle Stores über denselben Router beziehungsweise dessen `gateway`-Storage. Phase 13 referenziert diesen Router aus Phase 9. Eine Parallelstruktur ist verboten.
- **PE-9-4:** `UsageEntry`-Attribution (`agent_alias`/`task_id`/`goal_id`) und die Goal-Sicht `CostLedger.spent_for_goal` werden in Phase 9 in `usage/budget.py` bzw. `usage/ledger.py` (beide aus Phase 4) ergänzt; Phase 4 liefert `role` sowie Requested/Serving-Attribution, nicht die Goal-Attribution. Konfliktregel: vorhandene Felder/Methoden erweitern, niemals ein zweites Ledger.
- **PE-9-5:** Goal-Lifecycle-Zustände liegen in `control_plane_tasks.state`; `goal_extensions.completed_by` attributiert nur die Entscheidung (keine Terminal-Duplikate).
- **PE-9-6:** `RunContext`-Erweiterung in `core/turn.py` (Besitzer/Route/Parent/Tiefe/Preemption-Token) als vertrauenswürdiger Ausführungskontext für alle Hintergrundläufe; Befüllung ausschließlich durch das Gateway. Subagenten erhalten ein frisches, aus der Parent-Registry verengtes Tool-Set statt einer geteilten veränderlichen Registry; autoritätsnahe MCP-Server werden nicht vererbt. Diese Präzisierung wird in `ARCHITECTURE.md` §10.4 und `DESIGN.md` §10.3 synchronisiert.
- **PE-9-7:** Neue Config-Sektionen werden in den aus Phase 5 vorhandenen Dateien `config/schema.py` (Typen) und `config/validation.py` (Validatoren) als `MODIFY` ergänzt und in `config/loader.py` eingelesen; keine Parallelstruktur, Namen und Semantik bleiben wie hier spezifiziert.

**Schwesterphasen-Abgleich (verbindlich):** `phase-02` legt `storage/migrations.py` und den serialisierten `Storage`-Worker an; diese Phase erweitert beide nur. `phase-04` legt `usage/ledger.py` (`CostLedger`) und die Tabelle `usage_reservations` an — Attribution und Goal-Sicht bauen darauf auf (PE-9-4). `phase-13` referenziert `storage/router.py` aus Phase 9. Die Abnahmematrix in `phase-16` verknüpft die tatsächlichen Component-/System-Pfade aus Abschnitt 5/8 dieser Phase; eine pauschale Deferral auf eigene Ersatzpfade ist nicht zulässig.

**Handoff (verpflichtender Abschlussbericht gemäß AGENTS.md Regel 20):** Geänderte Dateien (aus Abschnitt 5), tatsächlich ausgeführte Validierungen mit Befehlen und Ergebnissen (aus den AP-Checklisten), Verhalten (End-to-End-Abläufe Abschnitt 9), Risiken (offene Fremdnachweise: Kiri, Live-Provider, echte OS-Isolation der Kindläufe), Nebenwirkungen (neue DB-Dateien `cron/jobs.db`, `sop/runs.db` unter der Datenwurzel; neue Tabellen in `gateway.sqlite`), Rollback-Pfad (oben), offene Punkte und Blocker. Keine Behauptung „fertig“ oder „getestet“ ohne Evidenz.
