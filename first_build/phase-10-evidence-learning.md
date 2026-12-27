# Phase 10 · Evidenz und Skill-Lernen

## 1. Metadaten

| Feld | Wert |
|---|---|
| Phase | 10 · Evidenz und Skill-Lernen |
| Ist-Status | Offen. Versionierter Bestand (Commit `bd8eaed`) enthält nur Phasen 1–5. Unter `src/bloodclaw/learning/` liegen unversionierte In-Memory-Entwürfe (`__init__.py`, `pipeline.py`), die gemäß `first_build/README.md` §1 **keine verbindliche Baseline** sind. |
| Voraussetzungen (erwartete Nachweise) | Phasen 1–9 integriert in der Reihenfolge 1→…→16. Konkret: `storage/router.py` (ADD Phase 9, AP-9.1) mit `run_serial` auf demselben Storage-Worker und denselben Thread wie Phase 2 (kein zweiter Writer-Thread), Gateway-Schema-Version 12 (Phase 9), Migration 11 aus Phase 8 mit den tatsächlichen Phase-8-Symbolen gemäß `phase-08-memory-history-skills.md`: `MemoryEngine.memory_add`/`memory_patch`/`memory_remove` und `MemoryStore` (Core-Budgets 2200/1375, Preimage über `Storage.memory_preimage_insert`), `SkillEngine`, `SkillVersionService` (Revisionen/Diffs/Undo/Pin/Lock), `SkillDraftService` (Draft-Limit 50, Staged Writes), `CuratorService` (`record_usage`/`append_ledger`/`create_snapshot`/`restore_from_snapshot`), `ForgetService.forget` sowie die Phase-8-Command-Handler `LearnHandler`, `JourneyLearningHandler` (`/learning`) und `MemoryCommandHandler` in `commands/dispatcher.py`; Migration 7 aus Phase 4 (kanonische Reservierungstabelle `usage_reservations`), Migration 6 aus Phase 3 (Approval-Tabellen), Dispatcher mit `unattended`-Modus (Phase 3), `PreemptionSignal` aus `gateway/preemption.py` (Phase 9), `BootIdentity`/`owner_proven_gone`/`cas_transition` aus `jobs/lifecycle.py` (Phase 9), `Clock`/`SystemClock` aus `core/turn.py` (Phase 1), `UsageEntry`-Attribution `agent_alias`/`task_id`/`goal_id` (Phase 9), kanonischer `RevocationService` aus `src/bloodclaw/storage/revocations.py` (ADD Phase 3, **unverändert per Import** — keyword-only Vertrag `record`/`is_revoked`/`assert_active` mit `kind="memory_source"` für vergessene Quellen) über die geschützte `protection/revocations.sqlite` als einziger Lösch-/Widerrufsfakt inkl. Schutzregister-Grenze (`revocation_store_missing`). |
| Reservierte Migration | Gateway-Version **13** (`first_build/README.md` §6): Evidence, Learning Jobs, Job-Cursor und Budget-Reservierungsreferenzen. |
| Äußerste Produktionsgrenze | Gateway-Prozess: Evidenz-Emission am Turn-Ende, Lernjob-Runner, typisierte Mutationsadapter mit Commit-Gate. Die eigentlichen Memory-/Skill-Schreibzugriffe laufen über die Phase-8-Schnittstellen unter deren Approval-/Sandbox-Regeln; diese Phase öffnet keine neue Ausführungsfläche und keine neue Policy. |

## 2. Ziel und Nicht-Ziele

**Messbarer Endzustand:** Abgeschlossene autorisierte Aufgaben (einschließlich Cron-/Subagenten-Läufe, ausgenommen Inkognito) erzeugen redigierte, deduplizierte Evidenz, deren `outcome` **ausschließlich aus tatsächlicher Tool-Evidenz** abgeleitet wird — niemals aus Modelltext. Redaktion erfolgt vor Persistenz und vor jeder Inferenz. Dedup erfolgt über Scope/Execution-ID + Evidenz-Hash; learner-generierte Ausführungen erzeugen keine persistierte Evidenz. Die Turn-Ende-Orchestrierung `LearningPipeline.on_turn_end(turn, ctx)` schreibt Evidenz, Cursor und Lernjob in **einem** `router.run_serial`-Aufruf und **einer** Gateway-DB-Transaktion fort. Lernjobs laufen als persistente State-Machine mit genau sechs Zuständen (`pending`, `running`, `deferred`, `succeeded`, `failed`, `cancelled`), Lease und konservativer Recovery (nur bei nachweislich wegem Besitzer). Budget wird vor jedem Modellaufruf atomar reserviert (Referenz auf die kanonische Usage-Reservierung) und nach der Antwort abgeglichen; abgebrochene/unbekannte Aufrufe werden konservativ belastet. Mutationen laufen ausschließlich über typisierte Adapter mit Allowlist, striktem Schema, Zielrevision und erneuter Autorisierungs-/Abbruchprüfung am Commit; `NOOP` ist Erfolg; es gibt kein rekursives Lernen. Phase 10 führt `skills.review_mode` (`auto`/`propose`/`off`) als Config-Feld **ein und verdrahtet es**; `/learn`, `/learn drafts`, `/learn undo` und `/learning` werden **nicht neu registriert**, sondern die Phase-8-Handler (`LearnHandler`, `JourneyLearningHandler` in `commands/dispatcher.py`) werden per MODIFY erweitert; `/correct` ist der einzige neue Befehl. Duplikate liefern einheitlich `None` plus JSONL-Ereignis `duplicate_evidence`. Die Lösch-/Widerrufsprüfung läuft ausschließlich über den kanonischen `RevocationService` (`protection/revocations.sqlite`) bei Evidenz-Anlage, Job-Anlage und vor jedem Commit; eine vergessene Quelle erzeugt keine Evidenz und keinen Job. `forget` invalidiert Evidenz und offene Lernjobs zu den betroffenen Quellen.

**Nicht-Ziele:**
- Kein Idle-/Night-Dreaming (Phase 11, Migration 14): Der Session-Review-Cursor und die Idle-Auslöser gehören nicht hierher; Evidenz steuert Lernjobs, nicht die Session-Review (README §7).
- Keine Plugin-Entwicklung und kein `record_need` (Phase 15); `job_kind` wird deshalb ohne CHECK-Constraint angelegt (PE-10-1).
- Keine Curator-Läufe (Phase 11); die Phase liefert nur die Evidenz-/Job-Infrastruktur, auf der Curator und Dreaming später aufsetzen.
- Keine Übernahme des unversionierten Entwurfs `src/bloodclaw/learning/pipeline.py` (In-Memory-`EvidenceStore`, `LearningJob` mit String-State ohne Lease/Persistenz).
- Keine Verifikation aus Modellbehauptungen, keine Tool-Receipts als persistenter Beweis (Receipts aus Phase 3 sind flüchtig und werden nicht als Evidenzgrundlage persistiert).
- Keine Änderung an `BUILD_PLAN.md`: Die Roadmap bleibt bei allen zukünftigen Implementierungs-PRs unverändert; Fortschritt wird ausschließlich in den first_build-Checklisten (Abschnitt 12) und den PR-Nachweisen geführt. `BUILD_PLAN.md` dient hier nur als Quellreferenz für Abnahmekriterien.

## 3. Verbindliche Quellen

| Quelle | Abschnitte |
|---|---|
| `AGENTS.md` | Muss-Anforderung „Evidenz- und Lernjob-Pipeline“ (Outcome aus Tool-Evidenz, Redaktion vor Persistenz/Inferenz, Dedup, learner_generated ausgeschlossen, atomares Fortschreiben, sechs Jobzustände mit Lease, atomare Budget-Reserve/Reconcile, typisierte Adapter mit erneuter Autorisierungs-/Abbruchprüfung am Commit, NOOP ist Erfolg, kein rekursives Lernen), „Skills“ (`/learn`, Modi `auto`/`propose`/`off`), Arbeitsregeln 2 (Redaktion), 5 (Herkunft/Verifikation nie aus Modelltext; `forget` invalidiert abgeleitete Evidenz und offene Lernjobs), 11, 12, 16. |
| `ARCHITECTURE.md` | §4 Komponente „Evidence-/Learning-Pipeline“, §7.3 (Herkunft; `forget` invalidiert Evidenz/Lernjobs), §8.3 (Lernauslöser, `/learn`, `skill_manage`-Aktionen — in Phase 8 über `SkillEngine`/`SkillVersionService`/`SkillDraftService` realisiert), §8.4 (Review-Modi, Drafts, Undo), §9.6 (Evidenz und Lernjobs im Detail), §11.1 (Budget-Reserve/Reconcile, konservative Belastung), §13 Datenfluss „Evidenz und Lernjob“. |
| `DESIGN.md` | §8.2 (Wann gelernt wird), §8.3 (Idle-Session-Review — nur Abgrenzung), §8.4 (Review-Modi `auto`/`propose`/`off`, Drafts, Undo, Approval-Gate), §9.6 (Evidenz und Lernjobs, TUI-Sichtbarkeit), §12 (`/learn`, `/learn drafts`, `/learn undo`, `/memory pending/approve/reject/forget`, `/skills pending/...`), §13 (`learning`, `skills`), §14 (Evidenz-/Lernjob-Abnahmekriterien). |
| `COMMANDS.md` | „Skills, Lernen und Gedächtnis“: `/learn [Quelle]`, `/learn drafts`, `/learn undo <id>` (in Phase 8 registriert, hier nur Handler-Erweiterung), `/refine`, `/journey`, `/learning`; `/correct` ist neu und wird im Implementierungs-PR abgeglichen; `/curator` gehört zu Phase 11; `/skills pending/approve/reject`, `/memory pending/approve/reject/forget`. |
| `BUILD_PLAN.md` | Etappe 10 „Evidenz und Skill-Lernen“ inkl. Abnahme (dieselbe Aufgabe zweimal → nur ein Kandidat; Modellbehauptungen ohne Ausführungsbeleg → kein verifizierter Erfolg; gesperrter Skill/entzogene Rechte/`forget` verhindern Commit; Lernjobs erzeugen keine weitere Lernevidenz). Nur Quellreferenz: `BUILD_PLAN.md` bleibt bei Implementierungs-PRs unverändert. |
| `first_build/README.md` | §5 Datenbesitz (Evidenz und Lernjobs → `gateway.sqlite`, Owner `learning/`; aktive Budgetreservierungen → kurzlebige Zeilen in `gateway.sqlite`), §6 Migrationsregister (v13), §7 Querschnittsentscheidungen (Evidence: autorisierte nicht-inkognito Aufgaben inkl. Cron/Subagent; learner_generated ausgeschlossen; Correction nur durch explizite autorisierte Nutzerkorrektur; Review-Cursor `messages.seq` + `model_calls_since_review`; Idle-Auslöser deterministisch, Evidenz steuert Lernjobs nicht die Session-Review), §8 Template, §9 Verbotsregeln. |

## 4. Bestand und Lücken

**Versionierter Bestand (verbindlich, Commit `bd8eaed` plus Phasen 6–9 gemäß Voraussetzungen):**

| Vorhandene Datei/Symbol | Was vorhanden ist | Zu schließende Lücke |
|---|---|---|
| `src/bloodclaw/core/turn.py` (`TurnResult` mit `tool_calls`, `tool_results`, `error`, `aborted`) | Vollständiger Turn-Verlauf inkl. Tool-Aufruf/-Ergebnis-Paaren — die Grundlage für Tool-Evidenz. | Keine Evidenz-Emission am Turn-Ende; kein Ausführungskontext mit `execution_id`/Scope für die Evidenzzuordnung (wird über `RunContext` aus Phase 9, PE-9-6, bereitgestellt). |
| `src/bloodclaw/tools/dispatcher.py` (`DispatchRecord` mit `receipt`, `ToolResult.success`) | Protokollierte Dispatch-Ergebnisse; Receipts nur bei Erfolg, flüchtiger Key. | Receipts sind nicht persistent und keine Evidenzgrundlage; es fehlt die Ableitung `outcome` aus den Tool-Ergebnissen. |
| `src/bloodclaw/usage/budget.py` (`BudgetEnforcer`) | Atomare Reserve/Reconcile, konservative Buchung unbekannter Verbräuche, Attribution aus Phase 9; der versionierte Bestand hält Reservierungen nur im Prozessspeicher, die kanonische Tabelle `usage_reservations` kommt aus Phase 4 (Migration 7). | Lernjobs benötigen eine persistierte Referenz (`budget_reservation_id`) auf die Phase-4-Reservierungszeile und jobgebundene Reserve/Reconcile. |
| `src/bloodclaw/storage/router.py` (ADD Phase 9), `src/bloodclaw/storage/migrations.py` (`MIGRATIONS: list[str]`, von `storage/worker.py` importiert) | `StorageRouter.run_serial` delegiert an denselben Storage-Worker und denselben Thread wie Phase 2 (kein zweiter Writer-Thread); Migrationsregister mit v12, angewendet über `apply_migrations` aus Phase 2 (je Version BEGIN IMMEDIATE + DDL + schema_version-Update in einem executescript, COMMIT, bei Fehler Rollback). | Migration 13 (Evidence/Lernjobs/Cursor) fehlt. |
| `src/bloodclaw/jobs/lifecycle.py` (Phase 9: `BootIdentity`, `Lease`, `cas_transition`, `owner_proven_gone`); `Clock`/`SystemClock` aus `core/turn.py` (Phase 1) | Wiederverwendbare Lifecycle-Primitive und injizierbare Uhr. | Keine Lernjob-State-Machine mit den sechs vorgeschriebenen Zuständen. |
| `src/bloodclaw/commands/registry.py` + `src/bloodclaw/commands/dispatcher.py` (Phase 8) | Phase-8-Registrierung `learn` (mit `drafts`, `undo <id>`), `learning` u. a. sowie die Handler `LearnHandler`, `JourneyLearningHandler` (`/journey`, `/learning`, `/memory-graph`) und `MemoryCommandHandler` (pending/approve/reject/forget). | `/correct` fehlt als einziger neuer Befehl; die Phase-8-Handler werden per MODIFY um Lernjob-/Modus-Verdrahtung erweitert (keine Doppelregistrierung). |
| `src/bloodclaw/policy/leaks.py` (ADD Phase 3: `LeakDetector` mit `redact`) | Deterministische Credential-Muster plus optionale Hoch-Entropie-Heuristik, Redaktion vor Zustellung. | Redaktion vor Persistenz/Inferenz für Evidenz-Zusammenfassungen fehlt: `redact_summary` wird im selben Modul ergänzt (PE-10-3) — keine zweite Muster-Implementierung. |
| Phase-8-Symbole (verbindlich aus `phase-08-memory-history-skills.md`) | `MemoryEngine.memory_add`/`memory_patch`/`memory_remove`, `MemoryStore` (Budgets 2200/1375, Preimage), `SkillEngine`, `SkillVersionService`, `SkillDraftService`, `CuratorService` (vier Basisfunktionen), `ForgetService.forget`, Handler `LearnHandler`/`JourneyLearningHandler`/`MemoryCommandHandler`. | Commit-Gate-Verknüpfung (erneute Autorisierungs-/Abbruchprüfung unmittelbar vor der Phase-8-Schreibfunktion) und `forget`-Invalidierung von Evidenz/Lernjobs sind zu verdrahten; die Lösch-/Widerrufsprüfung läuft über den `RevocationService` (PE-10-9). |

**Unversionierte Entwürfe (keine Baseline, README §1):**

| Datei | Befund | Verbindliche Konsequenz |
|---|---|---|
| `src/bloodclaw/learning/pipeline.py` | In-Memory-`EvidenceStore` (Dictionary, Dedup nur über `content_hash`), `LearningJob` mit String-`state` und `can_commit` ohne Lease/Persistenz/Transaktion, `Outcome`- und `LearningMode`-Enums. | Nicht übernehmen. Konzeptuell bestätigt die Enum-Werte, verletzt aber Persistenz-, Lease-, Atomaritäts- und Adapter-Anforderungen vollständig. Der versionierte Zielpfad `src/bloodclaw/learning/pipeline.py` wird neu angelegt (Orchestrierung gemäß Abschnitt 6.8); ein Wiederverwendungs-Review gemäß README §1 ist Voraussetzung. |
| `src/bloodclaw/learning/__init__.py` | Nur Docstring. | Wird im Zuge der versionierten Neuanlage ersetzt. |

## 5. Datei- und Änderungstabelle

| Pfad | Änderung | Verantwortung |
|---|---|---|
| `src/bloodclaw/learning/evidence.py` | ADD (versioniert neu) | `Outcome`, `Evidence`, `compute_evidence_hash`, `EvidenceEmitter` (Outcome-Ableitung aus Tool-Evidenz, Redaktion, `RevocationService`-Prüfung bei Anlage, Dedup mit Rückgabe `None` + JSONL `duplicate_evidence`, `emit` mit explizitem Conn-/Transaktionsparameter), `EvidenceStore`. |
| `src/bloodclaw/learning/jobs.py` | ADD | `LearningJobState` (sechs Zustände), `LearningJobStore` (Lease, Heartbeat, CAS, konservative Recovery mit Crash-Reconciliation gegen den `RevocationService`, Cursor; `create` mit explizitem Conn-Parameter und Revocation-Prüfung). |
| `src/bloodclaw/learning/budget.py` | ADD | `LearningBudget`: jobgebundene Fassade um `Router.for_turn`/`BoundRouterAdapter` (Phase 4) — liefert for_turn-Parameter (`reference=job_id`, nicht eindeutig), persistiert die reservation_id aus `adapter.result()` als budget_reservation_id, konservative Buchung nur für Aufrufe ohne Attempt-Zeile; keine eigene Doppelreservierung um den Modellaufruf. |
| `src/bloodclaw/learning/adapters.py` | ADD | `MutationOperation`-Allowlist, `MutationIntent`, `CommitContext`, `MutationAdapter`-Protokoll mit produktiven Adaptern für Memory/Skills, `MutationError`-Codes, Commit-Gate. |
| `src/bloodclaw/learning/pipeline.py` | ADD (versioniert neu) | `LearningPipeline`: `on_turn_end(turn, ctx)` als orchestrierender Turn-Ende-Eingang (emit + creation_rules + jobs.create in einem `router.run_serial` und einer Gateway-DB-Transaktion), deterministische Job-Erzeugungsregeln, Job-Runner (Lease-Heartbeat, Cursor, NOOP), `forget`-Invalidierung, Ausschluss rekursiven Lernens. |
| `src/bloodclaw/policy/leaks.py` | MODIFY | Phase 3 legt dort `LeakDetector` an (`redact(text) -> tuple[str, list[LeakFinding]]`, Ersetzung durch `[REDACTED:<pattern_id>]`, optionale Hoch-Entropie mit `sensitivity`). Phase 10 erweitert dasselbe Modul um `redact_summary(text, max_chars=500) -> str` für die Evidenz-Zusammenfassung (ruft `redact` auf, kürzt sichtbar) — keine zweite Muster-Implementierung. |
| `src/bloodclaw/storage/migrations.py` | MODIFY | v13 als 13. Eintrag (Index 12) von `MIGRATIONS: list[str]` (von `storage/worker.py` importiert); Anwendung ausschließlich über `apply_migrations` aus Phase 2 (je Version BEGIN IMMEDIATE + DDL + schema_version-Update in einem executescript, COMMIT, bei Fehler Rollback); keine `_MIGRATIONS`-Alternativen, keine `MIGRATION_x_SQL`-Register. |
| `src/bloodclaw/memory/forget.py` | MODIFY (ADD-Owner Phase 8: `ForgetService`) | `ForgetService.forget` protokolliert den Löschfakt ausschließlich über den unverändert importierten `RevocationService` aus Phase 3 (`record(*, kind="memory_source", subject_kind=source_kind, subject_ref=source_ref, owner_scope=scope.owner_scope, reason_code="forget", created_at=now, expires_at=None)`) auf der geschützten `protection/revocations.sqlite` und invalidiert im selben serialisierten Vorgang Evidence-Zeilen und offene Lernjobs zu den betroffenen Quellen (`LearningPipeline.invalidate_for_source`, Konfliktregel siehe PE-10-8). |
| `src/bloodclaw/core/turn.py` | MODIFY | Turn-Ende-Hook: nach erfolgreichem Turn übergibt der Agent-Core `TurnResult` plus `RunContext` an `LearningPipeline.on_turn_end(turn, ctx)` (Verdrahtung in AP-10.7); `Clock`/`SystemClock` (Phase 1) und `RunContext` (Phase 9, PE-9-6) leben in diesem Modul. |
| `src/bloodclaw/commands/registry.py` | MODIFY | Ausschließlich `/correct <execution_id> <Text>` (PE-10-5) neu registrieren mit Flächen/Rechten/i18n-Keys; `/learn`, `/learn drafts`, `/learn undo`, `/learning` sind bereits in Phase 8 registriert und werden nicht doppelt registriert. |
| `src/bloodclaw/commands/dispatcher.py` | MODIFY (ADD-Owner der Handler Phase 8) | Phase-8-Handler `LearnHandler` um Lernjob-Erzeugung über `LearningPipeline`, Review-Modi aus `skills.review_mode` und die Draft-/Undo-Sichten von `SkillDraftService`/`SkillVersionService` erweitern; `JourneyLearningHandler` (`/learning`) um die Evidenz-/Job-Statusansicht aus `EvidenceStore`/`LearningJobStore` erweitern; neuer `CorrectHandler` für `/correct`. |
| `src/bloodclaw/config/loader.py`, `src/bloodclaw/config/schema.py`, `src/bloodclaw/config/validation.py` | MODIFY (ADD-Owner: `loader.py` Phase 2, `schema.py`/`validation.py` Phase 5) | Sektionen `learning` (`enabled`, Evidenz-/Lernjob-Budgets, Lease-/Heartbeat-Dauer, Job-Parallelität, Freigabeschwellen, `forget`-Invalidierung) und `skills.review_mode` (in Phase 10 neu eingeführt und verdrahtet, PE-10-6) gemäß DESIGN.md §13; Fail-closed-Validierung. |
| `src/bloodclaw/i18n/locales/de.ftl` | MODIFY | Katalogschlüssel `cmd.correct` (neu) sowie Erweiterungen der Phase-8-Schlüssel `cmd.learn*`/`cmd.learning` um Modus-Feedback aus `skills.review_mode`. |
| `tests/component/test_migration_13.py` | ADD | Migration 13: Upgrade/Interrupt/Wiederanlauf an Kopien, CHECK-Constraints, UNIQUE-Dedup. |
| `tests/component/test_learning_jobs.py` | ADD | Sechs Zustände, Lease, CAS, konservative Recovery, Cursor. |
| `tests/component/test_injection_leaks.py` | MODIFY | Von Phase 3 angelegt; Phase 10 ergänzt die Persistenz-/Inferenz-Fälle (Summary-Redaktion vor DB-Schreibzugriff, Marker-Suche inkl. WAL, Fail-closed bei unsicherer Redaktion). |
| `tests/component/test_evidence.py` | ADD | Outcome-Ableitung, Dedup, learner_generated-Ablehnung, atomares Schreiben, Redaktion vor Persistenz. |
| `tests/component/test_learning_budget.py` | ADD | Reserve/Reconcile, konservative Buchung, Referenzintegrität. |
| `tests/component/test_learning_adapters.py` | ADD | Allowlist, striktes Schema, Zielrevision, Commit-Gate-Negativfälle. |
| `tests/component/test_learning_pipeline.py` | ADD | Job-Erzeugungsregeln, Runner, NOOP, kein rekursives Lernen, `forget`-Invalidierung. |
| `tests/component/test_learn_command.py` | ADD | `/learn`-Dispatch, Modi `auto`/`propose`/`off`, `/correct`, Rechte. |
| `tests/integration/test_learning_e2e.py` | ADD | Turn-Ende → Evidenz → Job → Adapter → Skill/Memory real verdrahtet (externe Provider gemockt). |
| `tests/system/test_learning_e2e.py` | ADD | Request→Response über alle internen Grenzen inkl. Abbruch, Neustart, `forget`. |

Keine Datei wird gelöscht.

## 6. Datenmodelle und Schnittstellen

**Uhrenverband:** Persistente Lease-, Cursor- und Timestamp-Felder verwenden `WallClock`/`SystemWallClock` aus Phase 3 (Unix UTC); die monotonic `Clock` aus Phase 1 bleibt ausschließlich für Turn- und Aufruf-Deadlines. Die injizierte Uhr wird an jeder dieser Grenzen ausdrücklich benannt.

Alle Signaturen sind Zielverträge ohne Stub-Rümpfe; jede produktive Funktion wird im selben oder einem ausdrücklich abhängigen Paket implementiert und über einen echten Eingang erreicht.

### 6.1 Evidenz (`learning/evidence.py`)

```python
class Outcome(StrEnum):
    VERIFIED_SUCCESS = "verified_success"
    UNVERIFIED = "unverified"
    FAILURE = "failure"
    CORRECTION = "correction"

@dataclass(frozen=True)
class Evidence:
    evidence_id: str
    schema_version: int          # aktuell 1
    scope: str                   # owner_agent + Principal-Scope, aus RunContext
    execution_id: str            # Turn-/Task-Ausführungskennung aus RunContext
    session_id: str | None
    outcome: Outcome
    tool_refs: tuple[str, ...]   # Tool-Namen mit Ergebnisstatus, keine Rohargumente
    skill_refs: tuple[str, ...]
    memory_refs: tuple[str, ...]
    summary_redacted: str        # vor Persistenz redigiert, max. 500 Zeichen
    evidence_hash: str
    source_session_seq: int | None
    created_at: float

def compute_evidence_hash(scope: str, execution_id: str, outcome: Outcome,
                          summary_redacted: str, tool_refs: tuple[str, ...]) -> str:
    """SHA-256 über scope:execution_id:outcome:summary:sortierte tool_refs."""

class EvidenceError(RuntimeError):
    """Codes: learner_generated_excluded, redaction_failed,
    invalid_outcome, inkognito_excluded, summary_too_long.
    `duplicate_evidence` und `source_forgotten` werden NICHT geworfen,
    sondern als JSONL-Ereignis protokolliert (Rückgabe None, PE-10-9)."""

class EvidenceEmitter:
    def __init__(self, router: StorageRouter, detector: LeakDetector,
                 revocations: RevocationService,
                 clock: Clock) -> None: ...   # Clock aus core/turn.py (Phase 1)
    def derive_outcome(self, turn: TurnResult, *,
                       correction_ref: str | None) -> Outcome:
        """Ausschließlich aus Tool-Evidenz:
        - correction_ref gesetzt (nur über /correct, PE-10-5) → CORRECTION
        - turn.error oder abgebrochen oder mind. ein Pflicht-Tool fehlgeschlagen
          → FAILURE
        - mind. ein Tool-Ergebnis mit success=true und kein Fehlschlag →
          VERIFIED_SUCCESS
        - sonst (reine Textantwort, unklare Evidenz) → UNVERIFIED
        Modelltext wird an keiner Stelle ausgewertet."""
    def emit(self, turn: TurnResult, ctx: RunContext, *,
             conn: sqlite3.Connection,
             correction_ref: str | None = None) -> Evidence | None:
        """Explizite Conn-/Transaktionsparameter: `conn` ist die Gateway-Verbindung
        INNERHALB des einen `router.run_serial`-Aufrufs von
        `LearningPipeline.on_turn_end` (6.8); `emit` eröffnet keine eigene
        Transaktion und keinen eigenen Writer-Thread.
        Verbindliche Reihenfolge: (1) Prüfung JEDER Quelle des Turns über den
        unverändert importierten `RevocationService` (Phase 3, keyword-only):
        `revocations.is_revoked(*, kind="memory_source",
        subject_kind=source_kind, subject_ref=source_ref,
        owner_scope=scope.owner_scope, now=now)` — vergessene/widerrufene
        Quelle → None, keine Evidenz, kein Job, JSONL-Ereignis
        `source_forgotten` (PE-10-9). `owner_scope` wird ausschließlich über
        `PrincipalRegistry.make_owner_scope(owner, agent)` aus
        `gateway/identity.py` (Phase 2) erzeugt — niemals eine
        f"{owner}:{agent}"-Verkettung (`invalid_owner_scope`);
        (2) Abbruch bei Inkognito (inkognito_excluded) und bei
        learner_generated-Ausführungen (learner_generated_excluded, Diagnose
        nur als JSONL-Ereignis); (3) Summary VOR Persistenz redigieren
        (redact_summary aus 6.7); (4) INSERT in der übergebenen Transaktion.
        Dedup über UNIQUE(scope, execution_id, evidence_hash): Duplikat →
        einheitlich None plus JSONL-Ereignis `duplicate_evidence`
        (kein Fehler, kein zweiter Kandidat)."""

class EvidenceStore:
    """Lesender/diagnostischer Zugriff; INSERT validiert learner_generated==0
    zusätzlich zum DB-CHECK (Doppelte Sperre, PE-10-4)."""
    def __init__(self, router: StorageRouter) -> None: ...
    def by_scope(self, scope: str, limit: int) -> list[Evidence]: ...
    def invalidate_for_source(self, source_refs: tuple[str, ...]) -> int:
        """Löscht/marks Evidence zu vergessenen Quellen; gibt Anzahl zurück."""
```

### 6.2 Lernjobs (`learning/jobs.py`)

```python
class LearningJobState(StrEnum):
    PENDING = "pending"; RUNNING = "running"; DEFERRED = "deferred"
    SUCCEEDED = "succeeded"; FAILED = "failed"; CANCELLED = "cancelled"
# Genau sechs Zustände; terminale Zustände: succeeded, failed, cancelled.

class LearningMode(StrEnum):
    AUTO = "auto"; PROPOSE = "propose"; OFF = "off"

@dataclass(frozen=True)
class LearningJob:
    job_id: str
    job_kind: str            # 'skill_learn' | 'memory_learn' (Validierung im Code, PE-10-1)
    scope: str
    state: LearningJobState
    lease: Lease | None
    boot_id: str | None
    cursor: str              # Evidenz-Cursor (evidence_id)
    target_revision: int
    mode: LearningMode
    mutations_applied: int   # 0 bei NOOP
    budget_reservation_id: str | None
    error_code: str | None
    revision: int

class LearningJobError(RuntimeError):
    """Codes: cas_conflict, lease_expired, owner_not_proven_gone,
    invalid_state_transition, unknown_job, cursor_not_advanced."""

class LearningJobStore:
    def __init__(self, router: StorageRouter, revocations: RevocationService,
                 clock: Clock) -> None: ...   # Clock aus core/turn.py (Phase 1)
    def create(self, job: LearningJob, *, conn: sqlite3.Connection) -> None:
        """Legt den Job in der übergebenen Gateway-Transaktion an — aufgerufen
        ausschließlich aus `LearningPipeline.on_turn_end` innerhalb desselben
        `router.run_serial`-Aufrufs wie `EvidenceEmitter.emit` (6.8); kein
        eigener Writer-Thread. Vor dem INSERT: `revocations.is_revoked(*,
        kind="memory_source", subject_kind=source_kind, subject_ref=source_ref,
        owner_scope=scope.owner_scope, now=now)` für jede Quelle — vergessene
        Quelle → kein Job, JSONL-Ereignis `source_forgotten` (PE-10-9)."""
    def acquire_lease(self, job_id: str, boot: BootIdentity,
                      lease_seconds: float) -> Lease: ...
    def heartbeat(self, job_id: str, boot: BootIdentity) -> bool: ...
    def transition(self, job_id: str, boot: BootIdentity, new_state: LearningJobState,
                   expected_revision: int, *, error_code: str | None = None,
                   mutations_applied: int | None = None) -> bool:
        """CAS; terminale Zustände überschreiben einander nicht."""
    def advance_cursor(self, scope: str, evidence_id: str, session_seq: int,
                       expected_job_revision: int) -> bool:
        """Cursor-Fortschreibung nur zusammen mit erfolgreichem Job-Abschluss
        in derselben Transaktion (niemals bei verworfener Mutation)."""
    def recover(self, boot: BootIdentity, pid_alive: Callable[[int], bool]) -> list[str]:
        """Konservativ: abgelaufene Leases werden nur übernommen, wenn der
        Besitzer nachweislich weg ist (owner_proven_gone aus Phase 9);
        unklare Lage bleibt unangetastet. Gibt übernommene job_ids zurück."""
```

Verbindliche Zustandsübergänge und Fehlerbild-Tabelle:

| Ereignis | Neuer Zustand | error_code | Cursor |
|---|---|---|---|
| Job angelegt | `pending` | — | unverändert |
| Lease erworben | `running` | — | unverändert |
| Nichts zu ändern (NOOP) | `succeeded` | — | fortgeschrieben, `mutations_applied=0` |
| Mutation committed | `succeeded` | — | fortgeschrieben |
| Budget erschöpft / Provider nicht verfügbar / Rate-Limit | `deferred` | `budget_exhausted` / `provider_unavailable` / `rate_limited` | **nicht** fortgeschrieben |
| Revisionskonflikt am Commit | `failed` | `revision_conflict` | **nicht** fortgeschrieben |
| Autorisierung entzogen / Skill gesperrt / Quelle vergessen | `failed` | `authorization_revoked` / `target_locked` / `source_forgotten` | **nicht** fortgeschrieben |
| Preemption/Abbruch während des Laufs | `cancelled` | `preempted` / `cancelled_by_user` | **nicht** fortgeschrieben |
| Provider-Fehler nach Retry-Ausschöpfung | `failed` | `provider_retry_exhausted` | **nicht** fortgeschrieben |
| `deferred` nach Cooldown/Budget wieder ausführbar | `pending` | — | unverändert |

### 6.3 Budget (`learning/budget.py`)

```python
class LearningBudgetError(RuntimeError):
    """Codes: budget_limit_exceeded, reservation_unknown, reconcile_mismatch."""

class LearningBudget:
    """Jobgebundene Fassade um die verbindlichen Phase-4-Verträge
    (`BudgetEnforcer` und `Router.for_turn`/`BoundRouterAdapter`, beide Phase 4).
    Die Reservierungen werden als kurzlebige Zeilen in der kanonischen Tabelle
    usage_reservations (Phase 4, Migration 7) geführt; learning_jobs
    referenziert die maßgebliche reservation_id über budget_reservation_id
    (logische Referenz, PE-10-2). Die Reserve/Reconcile/Attempt-Attribution
    läuft INNERHALB des BoundRouterAdapter (Phase 4/9): pro Versuch
    `check_and_reserve(max_cost_usd, *, role, provider, model, max_tokens=None,
    reference=None, agent_alias=None, task_id=None, goal_id=None)` im BEGIN-IMMEDIATE-Protokoll (storage.run_serial →
    BEGIN IMMEDIATE → Lesen/Prüfen/INSERT → COMMIT, eigene reservation_id je
    Versuch) → adapter.stream → Attempt-Zeile → `reconcile`/`reconcile_failed`.
    `LearningBudget` reserviert NICHT zusätzlich selbst um den Modellaufruf
    herum — das wäre eine Doppelreservierung bei doppeltem Modellaufruf
    (verboten, Negativtest AP-10.3). Niemals eine zweite Reservierungstabelle."""
    def __init__(self, enforcer: BudgetEnforcer, router: StorageRouter,
                 clock: Clock) -> None: ...
    def for_turn_params(self, job_id: str, max_cost_usd: float, *,
                        role: str, max_tokens: int | None = None,
                        agent_alias: str, goal_id: str | None = None) -> dict:
        """Liefert die Parameter für `Router.for_turn(..., role=role,
        owner_scope=..., trace_id=..., boot_id=..., max_tokens=max_tokens,
        reference=job_id)` (Phase 4). `reference=job_id` ist ein NICHT
        eindeutiges Korrelationsmerkmal (kein Idempotenzschlüssel, keine
        Retry-Freigabe); jeder Versuch erhält eine eigene reservation_id.
        max_cost_usd fließt über den RouteContext in die interne
        check_and_reserve-Prüfung ein. Bei Limitverletzung wirft der Adapter
        ProviderError mit budget_limit_exceeded → kein Modellaufruf."""
    def persist_reservation(self, job_id: str, result: ModelCallResult) -> None:
        """Persistiert die reservation_id des maßgeblichen Versuchs aus
        `BoundRouterAdapter.result()` (ModelCallResult.reservation_ids; bei
        Fallback die letzte) als budget_reservation_id am Job. Sämtliche
        Versuch-Reservierungen liegen kanonisch in usage_reservations/
        provider_attempts (Phase 4) — keine Duplikation."""
    def reconcile_conservative(self, job_id: str,
                               reservation: BudgetReservation) -> None:
        """Nur für Aufrufe ohne persistierte Attempt-Zeile (z. B. Crash vor
        der Attempt-Persistenz): konservative Buchung zum reservierten Maximum
        über `BudgetEnforcer.reconcile_failed(reservation)` (gleiches
        BEGIN-IMMEDIATE-/reservation_id-Protokoll). Reguläre Abbrüche bucht
        der Adapter bereits intern über reconcile_failed — kein doppeltes
        Buchen."""
```

### 6.4 Typisierte Mutationsadapter (`learning/adapters.py`)

```python
class MutationOperation(StrEnum):
    """Allowlist — jede andere Operation wird mit operation_not_allowed abgelehnt."""
    MEMORY_ADD_DAILY_NOTE = "memory.add_daily_note"
    MEMORY_PATCH_CORE = "memory.patch_core"
    SKILL_PATCH = "skill.patch"
    SKILL_CREATE_DRAFT = "skill.create_draft"

@dataclass(frozen=True)
class MutationIntent:
    operation: MutationOperation
    target: str                 # Skill-Slug oder Memory-Pfad (validiert, keine absoluten Pfade)
    target_revision: int        # Optimistic Concurrency
    payload: dict[str, object]  # streng validiert je Operation (6.5)
    evidence_id: str
    reason: str                 # redigiert, max. 240 Zeichen

@dataclass(frozen=True)
class CommitContext:
    principal: Principal
    preemption_token: PreemptionToken
    preemption: PreemptionSignal
    policy_revision: int
    clock: Clock

@dataclass(frozen=True)
class MutationResult:
    applied: bool               # False = NOOP
    new_revision: int | None
    draft_id: str | None

class MutationError(RuntimeError):
    """Codes: operation_not_allowed, schema_invalid, revision_conflict,
    authorization_revoked, preempted, target_locked, source_forgotten,
    budget_exceeded, path_invalid, content_too_large."""

class MutationAdapter(Protocol):
    operation: MutationOperation
    def validate(self, intent: MutationIntent) -> None:
        """Striktes Schema je Operation; wirft MutationError bei Verstoß."""
    def apply(self, intent: MutationIntent, ctx: CommitContext) -> MutationResult:
        """Führt das Commit-Gate aus (6.6) und ruft danach die Phase-8-
        Schreibfunktion auf. NOOP (nichts zu ändern) → applied=False, kein Fehler."""

class MemoryNoteAdapter: ...        # operation = MEMORY_ADD_DAILY_NOTE; produktiv im selben Paket, ruft `MemoryStore` (Phase 8)
class MemoryCorePatchAdapter: ...   # operation = MEMORY_PATCH_CORE; ruft `MemoryStore`, Core-Budget-Prüfung 2200/1375 Zeichen
class SkillPatchAdapter: ...        # operation = SKILL_PATCH; ruft `SkillVersionService`; locked → target_locked, Slug-/Pfadvalidierung
class SkillDraftAdapter: ...        # operation = SKILL_CREATE_DRAFT (Modus propose); ruft `SkillDraftService`; Draft-Limit 50 pro Agent
```

### 6.5 Strikte Schemata je Operation (Validierungsregeln)

| Operation | Pflichtfelder | Typen/Grenzen | Zusätzliche Regeln |
|---|---|---|---|
| `memory.add_daily_note` | `date` (YYYY-MM-DD), `text` | `text` 1–2000 Zeichen, redigiert | Zielpfad `memory/<date>.md` im Workspace; Herkunft `agent` bzw. `owner` nur bei klarer Eigentümeraussage in der Evidenz |
| `memory.patch_core` | `file` (`MEMORY.md`|`USER.md`), `old_text`, `new_text` | je 1–2000 Zeichen; `new_text` kumuliert gegen Core-Budget (2200/1375 Zeichen) | Budgetüberschreitung → `content_too_large`; kein stiller Eintrag-Verlust |
| `skill.patch` | `slug`, `old_text`, `new_text` | Slug-Validierung (1–63 Zeichen, lowercase/digits/bindestrich); Diff ≤ 12000 Zeichen | `locked`-Skill → `target_locked`; gepinnte Skills patchbar, aber nie stilllegbar; kein Path Traversal, keine Symlinks, keine absoluten Pfade |
| `skill.create_draft` | `slug`, `frontmatter`, `body` | `body` ≤ 40000 Bytes; Frontmatter gegen AgentSkills-Schema | Draft-Limit 50 pro Agent; Drafts werden nicht geladen und nicht angekündigt |

### 6.6 Commit-Gate (Reihenfolge verbindlich)

1. `operation` in Allowlist (sonst `operation_not_allowed`).
2. `validate()` gegen das strikte Schema (sonst `schema_invalid`/`path_invalid`/`content_too_large`).
3. Live-Autorisierung: Policy gegen aktuelle Config und Principal erneut prüfen (sonst `authorization_revoked`); `always_ask`/Approval-Pflicht im unbeaufsichtigten Lernjob → Ablehnung vor der Mutation.
4. Preemption: `ctx.preemption.is_current(ctx.preemption_token)` (sonst `preempted`).
5. Zielrevision: `intent.target_revision` gegen aktuelle Revision des Ziels (sonst `revision_conflict`).
6. Sperren/Herkunft: `locked`-Skill → `target_locked`; `revocations.assert_active(*, kind="memory_source", subject_kind=source_kind, subject_ref=source_ref, owner_scope=scope.owner_scope, now=now)` für die Quelle (wirft `RevocationError("revoked")` → `source_forgotten`; einziger Lösch-/Widerrufsfakt ist die `protection/revocations.sqlite`, `memory_tombstones` ist **verboten**); `untrusted`/`system`-Evidenz als Promotionsquelle → Ablehnung.
7. Erst danach Aufruf der konkreten Phase-8-Schreibfunktion (`MemoryStore` für Tagesnotiz/Core-Patch mit Preimage über `Storage.memory_preimage_insert`, `SkillVersionService` für Skill-Patches, `SkillDraftService` für Drafts) unter kurzer Schreibsperre mit erneuter Basisprüfung (Preimage/Versionierung gemäß Phase 8).

Bei jedem Fehlschlag: Mutation verworfen, Cursor **nicht** fortgeschrieben, Job-Zustand gemäß Tabelle in 6.2.

### 6.7 Redaktion (`policy/leaks.py`, Bestand aus Phase 3)

Phase 3 legt in diesem Modul den `LeakDetector` an mit `redact(text) -> tuple[str, list[LeakFinding]]` (deterministische Credential-Muster, Ersetzung durch `[REDACTED:<pattern_id>]`, optionale Hoch-Entropie-Heuristik mit `high_entropy`/`sensitivity` 0.0–1.0; bei unsicherer Redaktion wird der Gesamterhalt verworfen). Phase 10 **verwendet diesen Detektor unverändert** und ergänzt im selben Modul nur eine Komfortfunktion:

```python
class RedactionError(RuntimeError):
    """Code: redaction_failed (unsichere Redaktion → Payload verwerfen)."""

def redact_summary(detector: LeakDetector, text: str, max_chars: int = 500) -> str:
    """Ruft detector.redact(text) auf, kürzt das Ergebnis sichtbar auf max_chars
    und liefert den redigierten Summary-Text für Evidence.summary_redacted.
    Wird vor Persistenz und vor jedem Lern-Modellaufruf angewandt.
    Kein Secret in Fehlermeldungen; bei redaction_failed wird nicht persistiert."""
```

### 6.8 Orchestrierung (`learning/pipeline.py`)

```python
class LearningPipeline:
    def __init__(self, router: StorageRouter, emitter: EvidenceEmitter,
                 jobs: LearningJobStore, budget: LearningBudget,
                 adapters: dict[MutationOperation, MutationAdapter],
                 revocations: RevocationService,
                 clock: Clock) -> None: ...   # Clock aus core/turn.py (Phase 1)
    def on_turn_end(self, turn: TurnResult, ctx: RunContext) -> None:
        """Einziger Turn-Ende-Eingang (Verdrahtung AP-10.7): orchestriert
        emit + creation_rules + jobs.create in GENAU einem
        `router.run_serial`-Aufruf und EINER Gateway-DB-Transaktion
        (BEGIN IMMEDIATE … COMMIT auf der Gateway-Verbindung desselben
        Storage-Workers/Threads wie Phase 2; Rollback bei Fehler).
        Ablauf innerhalb der Transaktion: (1) `emitter.emit(turn, ctx,
        conn=conn)`; (2) bei Rückgabe None (Inkognito, learner_generated,
        Duplikat mit JSONL `duplicate_evidence`, vergessene Quelle mit JSONL
        `source_forgotten`) wird kein Job angelegt — die Transaktion wird
        dennoch sauber committed bzw. bei Fehler zurückgerollt; (3) sonst
        `creation_rules(turn, ctx)` und je Regel `jobs.create(job,
        conn=conn)` plus Cursor-Fortschreibung in derselben Transaktion.
        Fehler lassen den Nutzer-Turn nie scheitern (JSONL-Ereignis)."""
    def creation_rules(self, turn: TurnResult, ctx: RunContext) -> list[str]:
        """Deterministisch, modellfrei: 'skill_learn' bei ≥5 Tool-Aufrufen oder
        Sackgasse-mit-Ausweg-Muster (≥2 fehlgeschlagene, dann ≥1 erfolgreicher
        gleichartiger Aufruf) oder correction; 'memory_learn' bei
        verified_success mit memory_refs. Kein Modellaufruf für die Entscheidung."""
    def run_job(self, job_id: str, boot: BootIdentity) -> None:
        """Lease acquiring → Evidenz ab Cursor lesen (nur learner_generated=0) →
        Utility-Aufruf mit redigierter Evidenz als Eingabe über einen via
        `Router.for_turn(..., role='utility', owner_scope=..., trace_id=...,
        boot_id=..., max_tokens=..., reference=job_id)` erzeugten
        `BoundRouterAdapter` (Phase 4): Aufruf von `.complete()` (One-shot-
        Completion, kein Streaming) — die verbindliche Loop-Kette ist
        `BoundRouterAdapter.complete` → aggregierende
        `execute_with_attribution` → `stream_with_attribution` →
        `HttpModelAdapter.stream` (Phase 4/5); direkter
        `BoundRouterAdapter.stream`-Aufruf ist nur für eigene
        Streaming-Oberflächen außerhalb von `run_turn` vorgesehen und wird
        hier nicht verwendet. Reserve/Reconcile/Attempt-Attribution laufen
        INNERHALB dieser Kette (pro Versuch `check_and_reserve(
        max_cost_usd, *, role, provider, model, max_tokens=None,
        reference=None, agent_alias=None, task_id=None, goal_id=None)` im BEGIN-IMMEDIATE-Protokoll mit eigener
        reservation_id → `HttpModelAdapter.stream` → Attempt-Zeile →
        reconcile/reconcile_failed). Ein äußerer Router-Aufruf um den Lauf
        ist verboten (kein zweiter Loop, kein doppelter Modellaufruf,
        Negativtest AP-10.3); `reference=job_id` ist nicht eindeutig
        (Korrelation, keine Retry-Freigabe). `LearningBudget` stellt die
        for_turn-Parameter und persistiert die reservation_id aus
        `adapter.result()` als budget_reservation_id am Job →
        MutationIntents validieren → Commit-Gate je Intent → Abschluss mit
        Cursor-Fortschreibung in einer Transaktion. Lernjob-Ausführungen
        setzen learner_generated und erzeugen damit keine neue Evidenz
        (kein rekursives Lernen)."""
    def invalidate_for_source(self, source_refs: tuple[str, ...]) -> None:
        """Vom `ForgetService.forget`-Ablauf (Phase 8) aufgerufen, nachdem der
        Löschfakt über den `RevocationService` in `protection/revocations.sqlite`
        geführt wurde: Evidence + offene Lernjobs (pending/running/deferred) zu
        den Quellen invalidieren; laufende Jobs werden am Commit-Gate mit
        source_forgotten scheitern."""
```

### 6.9 Fehlercodes (stabil, Englisch)

`learner_generated_excluded`, `duplicate_evidence`, `redaction_failed`, `invalid_outcome`, `inkognito_excluded`, `summary_too_long`, `cas_conflict`, `lease_expired`, `owner_not_proven_gone`, `invalid_state_transition`, `cursor_not_advanced`, `budget_limit_exceeded`, `reservation_unknown`, `operation_not_allowed`, `schema_invalid`, `revision_conflict`, `authorization_revoked`, `preempted`, `target_locked`, `source_forgotten`, `path_invalid`, `content_too_large`, `provider_retry_exhausted`, `rate_limited`, `budget_exhausted`, `provider_unavailable`, `cancelled_by_user`, `revocation_store_missing`.

Davon sind `duplicate_evidence` und `source_forgotten` **JSONL-Ereignis-Codes** mit Rückgabe `None` (kein geworfener Fehler): Duplikat einheitlich `None` plus Ereignis `duplicate_evidence`; vergessene/widerrufene Quelle einheitlich `None` plus Ereignis `source_forgotten` — bei Evidenz-Anlage, Job-Anlage und vor jedem Commit ausschließlich über den `RevocationService` geprüft (PE-10-9).

## 7. SQLite-Schema und Migration

### 7.1 Gateway-Migration 13 (`gateway.sqlite`, Owner: `learning/`)

```sql
-- Version 13: Evidence, Learning Jobs, Job-Cursor, Budget-Reservierungsreferenzen
CREATE TABLE IF NOT EXISTS evidence (
    evidence_id TEXT PRIMARY KEY,
    schema_version INTEGER NOT NULL,
    scope TEXT NOT NULL,
    execution_id TEXT NOT NULL,
    session_id TEXT,
    outcome TEXT NOT NULL CHECK (outcome IN
        ('verified_success','unverified','failure','correction')),
    tool_refs_json TEXT NOT NULL,
    skill_refs_json TEXT NOT NULL,
    memory_refs_json TEXT NOT NULL,
    summary_redacted TEXT NOT NULL,
    evidence_hash TEXT NOT NULL,
    learner_generated INTEGER NOT NULL DEFAULT 0 CHECK (learner_generated = 0),
    source_session_seq INTEGER,
    created_at REAL NOT NULL,
    UNIQUE (scope, execution_id, evidence_hash)
);
CREATE INDEX IF NOT EXISTS idx_evidence_scope ON evidence (scope, created_at);
CREATE INDEX IF NOT EXISTS idx_evidence_execution ON evidence (execution_id);

CREATE TABLE IF NOT EXISTS learning_jobs (
    job_id TEXT PRIMARY KEY,
    job_kind TEXT NOT NULL,
    scope TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN
        ('pending','running','deferred','succeeded','failed','cancelled')),
    lease_holder TEXT,
    lease_expires_at REAL,
    heartbeat_at REAL,
    boot_id TEXT,
    cursor TEXT NOT NULL DEFAULT '',
    target_revision INTEGER NOT NULL,
    mode TEXT NOT NULL CHECK (mode IN ('auto','propose','off')),
    mutations_applied INTEGER NOT NULL DEFAULT 0,
    budget_reservation_id TEXT,
    error_code TEXT,
    revision INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    terminal_at REAL
);
CREATE INDEX IF NOT EXISTS idx_learning_jobs_open ON learning_jobs (state)
    WHERE terminal_at IS NULL;
CREATE INDEX IF NOT EXISTS idx_learning_jobs_lease ON learning_jobs (lease_expires_at)
    WHERE lease_holder IS NOT NULL;

CREATE TABLE IF NOT EXISTS learning_cursors (
    scope TEXT PRIMARY KEY,
    last_evidence_id TEXT NOT NULL,
    last_session_seq INTEGER NOT NULL DEFAULT 0,
    updated_at REAL NOT NULL
);
```

Designentscheidungen zur DDL:
- `CHECK (learner_generated = 0)` verhindert auf DB-Ebene die Persistenz learner-generierter Evidenz (PE-10-4); der Store prüft zusätzlich auf Code-Ebene (doppelte Sperre).
- `job_kind` besitzt bewusst **keinen** CHECK-Constraint; die Allowlist (`skill_learn`, `memory_learn`) wird im Code validiert, damit Phase 15 `plugin_need` ohne Tabellenumbau ergänzen kann (PE-10-1).
- `budget_reservation_id` ist eine **logische Referenz** auf die kanonische Reservierungstabelle `usage_reservations` (Phase 4, Migration 7) **ohne** Foreign-Key-Constraint — konsistent mit PE-9-1 (keine phasenübergreifenden FKs). Die Reservierung selbst wird niemals in `learning/` dupliziert (PE-10-2).
- `learning_cursors` ist der **Evidenz-Cursor** für Lernjobs. Der Session-Review-Cursor (`messages.seq` + `model_calls_since_review`) gehört zu Phase 11 (`idle_state`) und wird hier nicht angelegt — keine doppelte Wahrheit (PE-10-7).

### 7.2 Upgrade-, Interrupt- und Rollbackpfad

- **Upgrade:** Migration 13 baut auf v12 (Phase 9) auf; Probe an einer Kopie samt WAL mit anschließendem Neustart, Zeilenzahl- und Stichprobenvergleich (README §6). Rein additiv (drei neue Tabellen, keine Umbauten). Eingetragen als 13. Eintrag (Index 12) von `MIGRATIONS: list[str]` in `src/bloodclaw/storage/migrations.py` (von `storage/worker.py` importiert); die Anwendung erfolgt ausschließlich über `apply_migrations` aus Phase 2: je Version BEGIN IMMEDIATE, DDL und schema_version-Update in einem executescript, COMMIT; bei Fehler Rollback auf die Ausgangsversion. Keine `_MIGRATIONS`-Alternativen, keine `MIGRATION_x_SQL`-Register.
- **Interrupt:** Transaktionale Migration über `apply_migrations` (Phase 2), `schema_version` erst nach Erfolg erhöht; Wiederanlauf setzt an erkannter Version fort.
- **Rollback:** Keine automatische Rückmigration. Rückweg wie Phase 9: Schreibzugriffe stoppen, Bestand samt WAL sichern, letzte kompatible Version (v12) mit verifizierter Sicherung isoliert starten; die neuen Tabellen bleiben unangetastet liegen. Evidenz-Zeilen enthalten ausschließlich redigierte Inhalte; beim Rückweg werden sie zusammen mit der Datenwurzel gesichert und nicht gelöscht.

## 8. Arbeitspakete

### AP-10.1 — Migration 13 und `learning/jobs.py` (LearningJobStore)

- **Voraussetzungen/Dateien:** Phase 9 abgeschlossen (Router, `jobs/lifecycle.py`-Primitive); `src/bloodclaw/storage/migrations.py` (MODIFY: v13 eintragen), `src/bloodclaw/learning/jobs.py` (ADD), `tests/component/test_migration_13.py`, `tests/component/test_learning_jobs.py` (ADD). Der `RevocationService` aus Phase 3 wird unverändert per Import genutzt (kein MODIFY).
- **Implementierungsschritte:** DDL aus Abschnitt 7.1 exakt als 13. Eintrag (Index 12) in `MIGRATIONS: list[str]` in `src/bloodclaw/storage/migrations.py` eintragen (von `storage/worker.py` importiert; keine `_MIGRATIONS`-Alternativen, keine `MIGRATION_x_SQL`-Register); die Anwendung erfolgt ausschließlich über `apply_migrations` aus Phase 2 (je Version BEGIN IMMEDIATE + DDL + schema_version-Update in einem executescript, COMMIT, bei Fehler Rollback). `LearningJobState`, `LearningJob`, `LearningJobStore` gemäß 6.2 implementieren — jedes SQL innerhalb `router.run_serial` auf demselben Storage-Worker/Thread wie Phase 2, terminale Übergänge ausschließlich über `cas_transition` aus Phase 9, `recover()` verwendet `owner_proven_gone`; `create(job, conn=...)` mit explizitem Conn-Parameter und `revocations.is_revoked(*, kind="memory_source", ...)`-Prüfung je Quelle vor dem INSERT.
- **Produktive Verdrahtung:** Eingang = `LearningPipeline` (AP-10.5) und `/learn` (AP-10.6); Senke = `learning_jobs`/`learning_cursors` in `gateway.sqlite`. Bis AP-10.5 ist der Store über die Komponententests und einen Lesepfad in `gateway diagnose` erreichbar.
- **Fehlerbehandlung/Sicherheitsgrenzen:** `cas_conflict`, `lease_expired`, `owner_not_proven_gone`, `invalid_state_transition`, `cursor_not_advanced`; Cursor-Fortschreibung nur zusammen mit erfolgreichem Abschluss in derselben Transaktion; unklare Besitzverhältnisse bleiben unangetastet.
- **Tests:** `tests/component/test_migration_13.py` (echte SQLite-Kopie): Upgrade v12→v13, Interrupt+Wiederanlauf, Negativscript, CHECK-Verletzung bei `learner_generated=1` wird von SQLite abgelehnt, UNIQUE-Dedup (gleicher Scope/Execution/Hash → Konflikt). `tests/component/test_learning_jobs.py`: alle sechs Zustände und erlaubte Übergänge; unerlaubter Übergang → `invalid_state_transition`; zwei konkurrierende terminale Übergänge → genau ein Gewinner; Lease-Ablauf + toter Boot → Recovery übernimmt; lebender Boot → unangetastet; Cursor wird bei `failed` nicht fortgeschrieben; Negativ: `create` bei vergessener Quelle (RevocationService-Eintrag in `protection/revocations.sqlite`) → kein Job, JSONL-Ereignis `source_forgotten`; **Crash-Reconciliation**: `recover()` nach simuliertem Neustart iteriert die **lokalen** Kandidaten (Quellen der offenen Jobs und Evidenz-Zeilen aus `gateway.sqlite`) und ruft für jeden Kandidaten `revocations.is_revoked(*, kind="memory_source", subject_kind=..., subject_ref=..., owner_scope=..., now=now)` mit dessen owner_scope auf — die Schutz-DB enthält keine Rohreferenzen und keine Listenfunktion und wird **niemals** gelistet; Job zu inzwischen vergessener Quelle wird `failed` mit `source_forgotten`, Cursor bleibt unverändert (Negativtest). **Negativ Schutzregister-Grenze:** Gateway-Start mit vorhandenem `gateway.sqlite` und fehlender `protection/revocations.sqlite` → `revocation_store_missing`, Start blockiert (kein still angelegter leerer Schutzstand, keine Reconciliation gegen leeren Stand); frische Installation ohne `gateway.sqlite` → `RevocationService.initialize` darf die Schutzdatenbank neu anlegen.
- **Akzeptanzkriterien:** `uv run --locked pytest -q tests/component/test_migration_13.py tests/component/test_learning_jobs.py` grün; Migration an Kopie mit Neustart protokolliert.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_migration_13.py tests/component/test_learning_jobs.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] `gateway diagnose` zeigt Schema-Version 13 und Lernjob-Status lesen; Protokoll mit Revision/Umgebung/Soll/Ist |

### AP-10.2 — `policy/leaks.py` und `learning/evidence.py` (Redaktion, Outcome-Ableitung, atomare Emission)

- **Voraussetzungen/Dateien:** AP-10.1; `src/bloodclaw/policy/leaks.py` (MODIFY: `redact_summary` ergänzen, `LeakDetector` aus Phase 3 unverändert nutzen), `src/bloodclaw/learning/evidence.py` (ADD), `tests/component/test_injection_leaks.py` (MODIFY), `tests/component/test_evidence.py` (ADD).
- **Implementierungsschritte:** `redact_summary` gemäß 6.7 im bestehenden `policy/leaks.py` ergänzen (der `LeakDetector` aus Phase 3 mit seinen deterministischen Mustern und der optionalen Hoch-Entropie-Heuristik bleibt die einzige Muster-Implementierung). `Outcome`, `Evidence`, `compute_evidence_hash`, `EvidenceEmitter` gemäß 6.1: `derive_outcome` wertet ausschließlich `TurnResult.tool_results`/`error`/`aborted` aus; `emit(turn, ctx, conn=...)` prüft zuerst den `RevocationService` (vergessene Quelle → None + JSONL `source_forgotten`), redigiert die Summary vor Persistenz, bricht bei Inkognito und learner_generated ab und schreibt in der übergebenen Transaktion (aufgerufen aus `LearningPipeline.on_turn_end`, 6.8).
- **Produktive Verdrahtung:** Eingang = `LearningPipeline.on_turn_end` (Turn-Ende-Hook, Verdrahtung in AP-10.7) und `/correct` (AP-10.6, setzt `correction_ref`); Senke = `evidence`-Tabelle + `learning_cursors` + neuer `learning_jobs`-Eintrag atomar in einer Gateway-DB-Transaktion. Der `LeakDetector` aus Phase 3 wird zusätzlich von der Observability (Phase 4) und den Kanal-Adaptern (Phase 6/7) verwendet — eine Implementierung, keine Dublette.
- **Fehlerbehandlung/Sicherheitsgrenzen:** `learner_generated_excluded`, `duplicate_evidence`, `redaction_failed`, `inkognito_excluded`, `summary_too_long`, `invalid_outcome`; kein Secret in Fehlermeldungen oder Logs; Dedup verhindert zweite Kandidaten.
- **Tests:** `tests/component/test_injection_leaks.py` (erweitert): synthetischer Secret-Marker (`sk-test-...`) wird durch `redact_summary` vor Persistenz entfernt; Negativ: unsichere Redaktion → `redaction_failed`, nichts persistiert. `tests/component/test_evidence.py`: Turn nur mit Modelltext („Hat funktioniert“) ohne Tool-Ergebnis → `unverified`, niemals `verified_success`; Turn mit erfolgreichem Tool → `verified_success`; fehlgeschlagenes Pflicht-Tool → `failure`; `correction_ref` nur über den `/correct`-Pfad setzbar (Direktaufruf von `emit` mit Modelltext-Korrektur → `unverified`); dieselbe Aufgabe zweimal → genau eine Evidence-Zeile, die zweite Emission liefert einheitlich `None` plus JSONL-Ereignis `duplicate_evidence`; learner_generated-Ausführung → keine Zeile + JSONL-Ereignis; Inkognito-Turn → keine Zeile; **Negativ RevocationService**: Turn mit vergessener/widerrufener Quelle (Eintrag in `protection/revocations.sqlite`) → `emit` liefert `None`, keine Evidence-Zeile, kein Job, JSONL-Ereignis `source_forgotten`; Summary mit Secret-Marker → Marker fehlt in der DB-Zeile (auch im WAL der Test-DB prüfen).
- **Akzeptanzkriterien:** BUILD_PLAN.md-Etappe-10-Abnahme „Modellbehauptungen ohne Ausführungsbeleg ergeben keinen verifizierten Erfolg“ und „Dieselbe Aufgabe zweimal einspielen. Nur ein Kandidat entsteht“ als Tests nachgewiesen; `uv run --locked pytest -q tests/component/test_injection_leaks.py tests/component/test_evidence.py` grün.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_injection_leaks.py tests/component/test_evidence.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] Nach einem echten Turn mit Tool-Erfolg erscheint genau eine redigierte Evidenz in der Diagnoseansicht; synthetischer Marker fehlt in DB und Logs; Protokoll |

### AP-10.3 — `learning/budget.py` (atomare Reserve/Reconcile mit Reservierungsreferenz)

- **Voraussetzungen/Dateien:** AP-10.1; `src/bloodclaw/learning/budget.py` (ADD), `tests/component/test_learning_budget.py` (ADD).
- **Implementierungsschritte:** `LearningBudget` gemäß 6.3: `for_turn_params()` liefert die Parameter für `Router.for_turn(..., role='utility', reference=job_id, ...)` (Phase 4/9; `reference` ist nicht eindeutig — Korrelation, keine Retry-Freigabe); der Utility-Modellcall in `run_job` läuft über den so erzeugten `BoundRouterAdapter` per `.complete()` (One-shot, kein Streaming) mit der verbindlichen Kette `complete` → aggregierende `execute_with_attribution` → `stream_with_attribution` → `HttpModelAdapter.stream` (direkter `.stream()`-Aufruf nur für Streaming-Oberflächen außerhalb von `run_turn`) — diese Kette führt pro Versuch intern `BudgetEnforcer.check_and_reserve(max_cost_usd, *, role, provider, model, max_tokens=None, reference=None, agent_alias=None, task_id=None, goal_id=None)` im BEGIN-IMMEDIATE-Protokoll aus (storage.run_serial → BEGIN IMMEDIATE → Ledger-/Reservierungslesung → Limitprüfung → INSERT in die kanonische Tabelle `usage_reservations` → COMMIT, eigene reservation_id je Versuch) → Attempt-Zeile → `reconcile`/`reconcile_failed` mit Attribution (`agent_alias`, `job_id` als `task_id`, `goal_id`) über `CostLedger.append` + fsync ins `costs.jsonl`; `persist_reservation()` speichert die reservation_id aus `adapter.result()` als `budget_reservation_id` am Job; `reconcile_conservative()` ruft `BudgetEnforcer.reconcile_failed(reservation)` nur für Aufrufe ohne persistierte Attempt-Zeile. **Verboten:** ein äußerer `execute_with_attribution`-Aufruf um den Lauf und eine zusätzliche eigene Reservierung durch `LearningBudget` (Doppelreservierung bei Doppelmodellauf).
- **Produktive Verdrahtung:** Eingang = `LearningPipeline.run_job` (AP-10.5); Senke = kanonische Reservierungszeilen + Attempt-Zeilen + Ledger-Einträge aus dem Adapter-internen Phase-4-Pfad. Es gibt keine zweite Budgetsumme: verbleibendes Budget bleibt eine Sicht auf Ledger + Limits.
- **Fehlerbehandlung/Sicherheitsgrenzen:** `budget_limit_exceeded` vor dem Aufruf (kein Modellaufruf bei Block); `reservation_unknown` bei Reconcile ohne bekannte Reservierung → fail closed, Job wird `failed` mit konservativer Buchung; unbekannte Preise bleiben als `unpriced_tokens` sichtbar.
- **Tests:** `tests/component/test_learning_budget.py`: Restbudget für genau einen Aufruf + zwei konkurrierende Jobs → exakt eine Reservierung erfolgreich (adapter-internes check_and_reserve); Abbruch nach Reservierung → konservative Buchung zum Maximum (adapter-internes reconcile_failed); Reconcile mit tatsächlicher Usage → Differenz korrekt; Negativ: Reconcile mit unbekannter `reservation_id` → `reservation_unknown`; Limit unterhalb unpriced Nutzung ist keine Kostengarantie (Sichtbarkeitstest); wiederholte `reference=job_id` erzeugt je Versuch eine eigene reservation_id und wird nie automatisch wiederholt (`test_repeated_reference_is_not_retry_permission` aus Phase 4 bleibt grün); **Negativtest Doppelmodellauf:** `test_no_duplicate_model_call_around_learning_job` — genau ein Modellaufruf und genau eine Reservierungskette je Utility-Aufruf; ein äußerer `execute_with_attribution`-Zusatzaufruf um den Lauf lässt den Test fehlschlagen (zusätzlich bleibt `test_no_duplicate_model_call_around_turn` aus Phase 4 grün).
- **Akzeptanzkriterien:** `uv run --locked pytest -q tests/component/test_learning_budget.py` grün; Bestands-Budgettests (`test_budget_router.py`) unverändert grün.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_learning_budget.py tests/component/test_budget_router.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] `/usage` zeigt Lernjob-Verbrauch mit Attribution; Protokoll |

### AP-10.4 — `learning/adapters.py` (typisierte Mutationsadapter mit Commit-Gate)

- **Voraussetzungen/Dateien:** AP-10.2; Phase-8-Schreibschnittstellen gemäß `phase-08-memory-history-skills.md` (`MemoryStore`, `SkillVersionService`, `SkillDraftService`); `src/bloodclaw/learning/adapters.py` (ADD), `tests/component/test_learning_adapters.py` (ADD).
- **Implementierungsschritte:** `MutationOperation`-Allowlist, `MutationIntent`, `CommitContext`, `MutationResult`, `MutationError` sowie die vier produktiven Adapter (`MemoryNoteAdapter`, `MemoryCorePatchAdapter`, `SkillPatchAdapter`, `SkillDraftAdapter`) gemäß 6.4–6.6 implementieren. Jeder Adapter implementiert `validate()` (striktes Schema aus 6.5) und `apply()` mit dem Commit-Gate in der festen Reihenfolge aus 6.6; erst nach bestandenem Gate wird die Phase-8-Schreibfunktion aufgerufen.
- **Produktive Verdrahtung:** Eingang = `LearningPipeline.run_job` (AP-10.5) und `/learn` über den erweiterten Phase-8-`LearnHandler` (AP-10.6); Senke = die konkreten Phase-8-Senken (`MemoryStore` für Tagesnotiz/`MEMORY.md`/`USER.md`, `SkillVersionService` für Skill-Dateien, `SkillDraftService` für den Draft-Speicher) unter deren Versions-/Preimage-/Approval-Regeln. Kein Adapter umgeht die Phase-8-Pfade; es gibt keine zweite Schreibimplementierung.
- **Fehlerbehandlung/Sicherheitsgrenzen:** vollständige Code-Liste aus 6.4; bei jedem Gate-Fehlschlag wird die Mutation verworfen und der Cursor nicht fortgeschrieben; `untrusted`/`system`-Evidenz wird strukturell von der Promotion ausgeschlossen; keine absoluten Pfade, kein Path Traversal, keine Symlinks.
- **Tests:** `tests/component/test_learning_adapters.py`: Operation außerhalb der Allowlist → `operation_not_allowed`; Schema-Verstoß (zu langer Text, ungültiger Slug, absoluter Pfad) → `schema_invalid`/`path_invalid`/`content_too_large`; veraltete `target_revision` → `revision_conflict`; entzogene Autorisierung zwischen Validierung und Commit → `authorization_revoked`; Preemption-Epoch geändert → `preempted`; `locked`-Skill → `target_locked`; vergessene Quelle (RevocationService-Eintrag in `protection/revocations.sqlite`) → `source_forgotten` am Commit-Gate; Core-Budget überschritten → `content_too_large` ohne stillen Verlust; NOOP (old_text == new_text bzw. nichts zu ändern) → `applied=False` ohne Fehler; positiver Commit erzeugt neue Revision über die Phase-8-Versionierung (`SkillVersionService`/`MemoryStore`).
- **Akzeptanzkriterien:** BUILD_PLAN.md-Etappe-10-Abnahme „Ein gesperrter Skill, entzogene Rechte oder ein zwischenzeitliches `forget` verhindern den Commit“ als Tests nachgewiesen; `uv run --locked pytest -q tests/component/test_learning_adapters.py` grün.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_learning_adapters.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] Ein Commit an einem gesperrten Skill wird in der Skill-Workshop-Ansicht sichtbar abgelehnt, die aktive Fassung bleibt unverändert; Protokoll |

### AP-10.5 — `learning/pipeline.py` (Orchestrierung, Runner, `forget`-Invalidierung)

- **Voraussetzungen/Dateien:** AP-10.1–10.4; `src/bloodclaw/learning/pipeline.py` (ADD, versioniert neu), `src/bloodclaw/memory/forget.py` (MODIFY gemäß PE-10-8, ADD-Owner Phase 8: `ForgetService`), `tests/component/test_learning_pipeline.py` (ADD).
- **Implementierungsschritte:** `LearningPipeline` gemäß 6.8: `on_turn_end(turn, ctx)` als einziger Turn-Ende-Eingang (emit + creation_rules + jobs.create in einem `router.run_serial` und einer Gateway-DB-Transaktion), deterministische `creation_rules` (modellfrei), `run_job` mit Lease → Evidenz ab Cursor (nur `learner_generated=0`) → Budget-Reserve → Utility-Aufruf mit redigierter Evidenz → Intent-Validierung → Commit-Gate → Reconcile → atomarer Abschluss mit Cursor-Fortschreibung; `invalidate_for_source` für den `forget`-Ablauf. Lernjob-Ausführungen laufen mit `learner_generated`-Kontext und erzeugen damit strukturell keine neue Evidenz.
- **Produktive Verdrahtung:** Eingang = `on_turn_end` (AP-10.2/10.7) und `/learn` über den erweiterten Phase-8-`LearnHandler` (AP-10.6); Senke = Adapter (AP-10.4) und Job-/Cursor-Zeilen. `ForgetService.forget` aus Phase 8 führt den Löschfakt über den `RevocationService` (`protection/revocations.sqlite`) und ruft `invalidate_for_source` im selben serialisierten Vorgang auf.
- **Fehlerbehandlung/Sicherheitsgrenzen:** Zustands-/Fehlerbild gemäß Tabelle 6.2; kein rekursives Lernen (Negativtest); `deferred`-Jobs mit Cooldown und maximaler Retry-Zahl bevor `provider_retry_exhausted`.
- **Tests:** `tests/component/test_learning_pipeline.py`: Erstellungsregeln (5+ Tool-Aufrufe → `skill_learn`; Sackgasse-mit-Ausweg → `skill_learn`; reine Textantwort → kein Job); `on_turn_end` schreibt Evidenz + Cursor + Job in genau einer Gateway-DB-Transaktion (injizierter Fehler nach dem Evidence-INSERT → Rollback, keine halb geschriebenen Zeilen, Turn antwortet normal); Duplikat-Emission → `None` plus JSONL `duplicate_evidence`, kein zweiter Job; vergessene Quelle → weder Evidenz noch Job; NOOP-Job endet `succeeded` mit `mutations_applied=0` und fortgeschriebenem Cursor; Lernjob-Lauf erzeugt keine neue Evidence-Zeile (kein rekursives Lernen); `forget` zwischen Emission und Commit → Job `failed` mit `source_forgotten`, Evidence invalidiert; **Negativ Schutzregister:** `ForgetService.forget` bei fehlender `protection/revocations.sqlite` (vorhandener Gateway-Bestand) → `revocation_store_missing`, fail closed — kein forget, keine Invalidierung gegen einen still leeren Stand; `deferred` bei Budgeterschöpfung und späterer erfolgreicher Fortsetzung; Preemption während des Laufs → `cancelled`, Cursor unverändert.
- **Akzeptanzkriterien:** BUILD_PLAN.md-Etappe-10-Abnahme „Lernjobs erzeugen keine weitere Lernevidenz“ als Test nachgewiesen; `uv run --locked pytest -q tests/component/test_learning_pipeline.py` grün.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_learning_pipeline.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] `/learning` zeigt Jobverlauf inkl. NOOP und Fehlercodes; technische Details bleiben in Logs, nicht im Nutzerchat; Protokoll |

### AP-10.6 — `/correct` (neu), Phase-8-Handler-Erweiterung, `skills.review_mode` und Config

- **Voraussetzungen/Dateien:** AP-10.5; `src/bloodclaw/commands/registry.py` (MODIFY: ausschließlich `/correct` neu), `src/bloodclaw/commands/dispatcher.py` (MODIFY: Phase-8-Handler `LearnHandler`/`JourneyLearningHandler` erweitern, neuer `CorrectHandler`), `src/bloodclaw/config/loader.py`, `src/bloodclaw/config/schema.py`, `src/bloodclaw/config/validation.py` (MODIFY — ADD-Owner: `loader.py` Phase 2, `schema.py`/`validation.py` Phase 5), `src/bloodclaw/i18n/locales/de.ftl` (MODIFY), `tests/component/test_learn_command.py` (ADD).
- **Implementierungsschritte:** (1) `/correct <execution_id> <Text>` als **einziger neuer Befehl** in der Registry registrieren (WRITE, nur autorisierter Owner-Scope, PE-10-5) mit eigenem `CorrectHandler` und i18n-Keys; `/correct` ist der einzige Eingang, der `correction_ref` setzt. Der COMMANDS.md-Abgleich für `/correct` erfolgt im zukünftigen Implementierungs-PR (Abschnitt 13) und wird im PR-Nachweis dokumentiert. (2) `/learn`, `/learn drafts`, `/learn undo` und `/learning` werden **nicht neu registriert** (sie sind in Phase 8 registriert): Der Phase-8-`LearnHandler` wird per MODIFY erweitert — `/learn [Quelle|Fokus]` erzeugt zusätzlich einen Lernjob über `LearningPipeline`, `/learn drafts`/`/learn undo <id>` nutzen die Phase-8-Sichten von `SkillDraftService`/`SkillVersionService` (Undo über die Versionierung, nicht über eine zweite Historie); der Phase-8-`JourneyLearningHandler` (`/learning`) wird um die Evidenz-/Job-Statusansicht aus `EvidenceStore`/`LearningJobStore` erweitert. (3) Phase 10 **führt `skills.review_mode` ein und verdrahtet es** (`auto`/`propose`/`off`): `auto` wendet Mutationen am Commit-Gate an, `propose` staged ausschließlich Drafts (`skill.create_draft` über `SkillDraftService`/Staged Writes über `MemoryEngine` bei `memory.write_approval` bzw. `skills.write_approval`) ohne automatische Anwendung, `off` deaktiviert die automatischen evidenzgetriebenen Trigger; manuelles `/learn` bleibt in allen Modi möglich und nutzt dieselben Adapter mit Commit-Gate (PE-10-6). Phase 11 nutzt `skills.review_mode` nur lesend. (4) Config-Sektion `learning` gemäß DESIGN.md §13 mit Fail-closed-Validierung.
- **Produktive Verdrahtung:** Echter Eingang = Slash-Befehl in TUI/authorisiertem Chat über die Command-Registry und die Phase-8-Handler; Senke = Lernjob + Adapter + die konkreten Phase-8-Senken (`MemoryStore`, `SkillVersionService`, `SkillDraftService`).
- **Fehlerbehandlung/Sicherheitsgrenzen:** unbekannte Befehle/Argumente → lokale Ablehnung ohne Modellaufruf; `/correct` mit fremder `execution_id` oder außerhalb des Owner-Scopes → Ablehnung ohne Wirkung; Rechteverletzung → lokale Ablehnung; Moduswechsel wirken nur auf neue Jobs, laufende Jobs behalten ihren Modus.
- **Tests:** `tests/component/test_learn_command.py`: Dispatch `/correct` je Fläche mit Rechten (Nicht-Owner → lokale Ablehnung ohne Modellaufruf; fremde Execution-ID → keine Wirkung); `/correct` setzt `outcome=correction` nur für die referenzierte Execution im eigenen Scope; `/learn` über den erweiterten Phase-8-`LearnHandler` im Modus `auto` (Job mit sofortiger Anwendung), `propose` (genau ein Draft ohne Anwendung), `off` (kein automatischer Job, manueller `/learn`-Lauf möglich); statischer Negativtest: genau ein Registry-Eintrag je Befehl (`/learn`, `/learning` nicht doppelt registriert); unbekannter Befehl → kein Modellaufruf; Config mit ungültigem `learning`-Wert oder ungültigem `skills.review_mode` blockiert den Start.
- **Akzeptanzkriterien:** `uv run --locked pytest -q tests/component/test_learn_command.py` grün; COMMANDS.md-Abgleich für `/correct` im zukünftigen Implementierungs-PR durchgeführt und im PR-Nachweis dokumentiert (Abschnitt 13).
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_learn_command.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] `/learn` in TUI und Telegram: sichtbare Rückmeldung je Modus; `/correct` nur im Owner-Scope wirksam; Protokoll mit Revision/Umgebung/Soll/Ist |

### AP-10.7 — End-to-End-Verdrahtung am Turn-Ende, Systemtests, Doku-Abgleich

**Zusätzliche Abnahme** — Die Auslöser, Quellen und Revisionskonflikte im vollständigen Lernzyklus abnehmen. [Vertrag L](coverage.md#l--geschlossener-lernzyklus).

- **Voraussetzungen/Dateien:** AP-10.1–10.6; `src/bloodclaw/core/turn.py` (MODIFY: Turn-Ende-Hook), `tests/integration/test_learning_e2e.py`, `tests/system/test_learning_e2e.py` (ADD).
- **Implementierungsschritte:** Der Agent-Core übergibt nach jedem abgeschlossenen autorisierten Turn (nicht Inkognito) `TurnResult` + `RunContext` an `LearningPipeline.on_turn_end(turn, ctx)`; die Orchestrierung (emit + creation_rules + jobs.create in einem `router.run_serial` und einer Gateway-DB-Transaktion) läuft asynchron außerhalb des Antwortpfads und blockiert keine Nutzerantwort. Der Turn selbst lief bereits über den via `Router.for_turn(...)` erzeugten `BoundRouterAdapter` als einziges `model` von `run_turn` (Phase 4): `run_turn` selbst ruft `BoundRouterAdapter.complete` auf, die Kette ist `complete` → aggregierende `execute_with_attribution` → `stream_with_attribution` → `HttpModelAdapter.stream` — kein äußerer Router-Aufruf um `run_turn`/AgentCore und kein zweiter Loop (`test_no_duplicate_model_call_around_turn`, Phase 4); `on_turn_end` macht selbst keinen Modellaufruf. Verdrahtung des Job-Runners in den Gateway-Start (nach Recovery aus Phase 9). Systemtests über alle internen Grenzen.
- **Produktive Verdrahtung:** Kompletter Pfad „Nutzer-Turn → Tool-Evidenz → redigierte Evidence + Cursor + Job (atomar) → Lernjob mit Lease und Budget → Utility-Aufruf → Adapter-Commit → Skill/Memory-Änderung → Statusansicht“ ohne Mock an internen Grenzen (nur externe Provider gemockt).
- **Fehlerbehandlung/Sicherheitsgrenzen:** Evidenz-Emission darf den Turn nie scheitern lassen (Fehler werden als JSONL-Ereignis protokolliert, der Turn antwortet normal); Lernjobs laufen in eigener niedrigpriorer Lane und halten keine Locks über Modellaufrufe.
- **Tests:** `tests/integration/test_learning_e2e.py`: Turn mit Tool-Erfolg erzeugt Evidence + Job; Job läuft bis zur Skill-Änderung durch die echte Pipeline. `tests/system/test_learning_e2e.py`: (a) Hauptpfad bis zur sichtbar versionierten Skill-Änderung, (b) Abbruch durch Nutzeraktivität während des Lernjobs → `cancelled`, keine halb geschriebene Mutation, (c) Neustart während `running` → Recovery nur bei nachweislich wegem Besitzer; **Crash-Reconciliation**: offener Job zu inzwischen vergessener Quelle (RevocationService-Eintrag während der Downtime) wird `failed` mit `source_forgotten`, Cursor unverändert, (d) `forget` vor Commit verhindert die Mutation, (e) doppelte Task-Einspielung → genau ein Kandidat, zweite Emission `None` plus JSONL `duplicate_evidence`, (f) Turn mit vergessener Quelle erzeugt weder Evidenz noch Job, (g) Neustart mit vorhandenem `gateway.sqlite` und fehlender `protection/revocations.sqlite` → Start blockiert mit `revocation_store_missing`, kein Lernjob-Lauf und keine Reconciliation gegen einen still leeren Schutzstand.
- **Akzeptanzkriterien:** Vollständige BUILD_PLAN.md-Etappe-10-Abnahme als Systemtests nachgewiesen; `uv run --locked pytest -q tests/integration/test_learning_e2e.py tests/system/test_learning_e2e.py` grün; Doku-Abgleich gemäß Abschnitt 13 abgeschlossen.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/integration/test_learning_e2e.py tests/system/test_learning_e2e.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] Alle Matrixzeilen aus Abschnitt 11 mit Revision, Umgebung, Aktion, Soll/Ist protokolliert |

## 9. End-to-End-Abläufe

1. **Hauptpfad:** Nutzer-Turn mit erfolgreichem Tool-Aufruf endet → Agent-Core übergibt `TurnResult` + `RunContext` an `LearningPipeline.on_turn_end(turn, ctx)` → innerhalb eines `router.run_serial` und einer Gateway-DB-Transaktion: `RevocationService`-Prüfung der Quellen, `derive_outcome` liefert `verified_success` aus den Tool-Ergebnissen → Summary wird redigiert → Evidence-Zeile (Dedup über UNIQUE), `learning_cursors`-Fortschreibung und neuer `learning_jobs`-Eintrag gemäß `creation_rules` → Job-Runner erwirbt Lease → Utility-Aufruf mit redigierter Evidenz über den via `Router.for_turn(..., role='utility', reference=job_id)` erzeugten `BoundRouterAdapter` (Reserve/Reconcile/Attempt-Attribution laufen intern, Phase 4; `LearningBudget` persistiert die reservation_id als budget_reservation_id am Job — kein äußerer Zusatzaufruf, kein doppelter Modellaufruf) → `MutationIntent` validiert → Commit-Gate bestanden (inkl. erneuter `RevocationService`-Prüfung) → Phase-8-Schreibfunktion (`MemoryStore`/`SkillVersionService`/`SkillDraftService`) versioniert die Skill-/Memory-Änderung → Job `succeeded` mit Cursor-Fortschreibung in einer Transaktion → Status in `/learning` (über den erweiterten Phase-8-`JourneyLearningHandler`).
2. **Fehlerpfad (ohne Ausführungsbeleg):** Turn endet mit reiner Textantwort, das Modell behauptet Erfolg → `derive_outcome` liefert `unverified` (Modelltext wird nicht ausgewertet) → Evidenz wird gespeichert, aber `creation_rules` erzeugen für reine Textantworten keinen `skill_learn`-Job → kein Kandidat, kein Commit.
3. **Fehlerpfad (Dedup):** Dieselbe Aufgabe wird zweimal eingespeist (gleiche `execution_id`, gleicher Hash) → die zweite Emission liefert einheitlich `None` plus JSONL-Ereignis `duplicate_evidence` (kein geworfener Fehler), genau ein Kandidat existiert.
4. **Abbruch:** Nutzeraktivität während des Lernjobs erhöht die Preemption-Epoch → Commit-Gate scheitert mit `preempted` → Mutation verworfen, Cursor unverändert, Job `cancelled`; die Budget-Reservierung wird adapter-intern konservativ zum Maximum gebucht (`reconcile_failed`; `LearningBudget.reconcile_conservative` nur für Aufrufe ohne persistierte Attempt-Zeile).
5. **Neustart:** Gateway startet neu (neue `boot_id`) → `LearningJobStore.recover()` prüft abgelaufene Leases: nur bei nachweislich wegem Besitzer (`owner_proven_gone`) wird übernommen, unklare Lage bleibt unangetastet; `deferred`-Jobs mit abgelaufenem Cooldown gehen zurück nach `pending`; **Crash-Reconciliation**: `recover()` iteriert die lokalen Kandidaten (Quellen der offenen Jobs aus `gateway.sqlite`) und ruft für jeden `revocations.is_revoked(*, kind="memory_source", subject_kind=..., subject_ref=..., owner_scope=..., now=now)` mit dessen owner_scope auf — die Schutz-DB wird niemals gelistet (keine Listenfunktion); Jobs zu während der Downtime vergessenen Quellen werden `failed` mit `source_forgotten`, der Cursor bleibt unverändert; ein abstürzender Job hinterlässt keine halb geschriebene Mutation (Commit-Gate + transaktionaler Abschluss).
6. **`forget`:** Nutzer vergisst eine Session/Quelle → `ForgetService.forget` (Phase 8) protokolliert den Löschfakt ausschließlich über `revocations.record(*, kind="memory_source", subject_kind=source_kind, subject_ref=source_ref, owner_scope=scope.owner_scope, reason_code="forget", created_at=now, expires_at=None)` auf der geschützten `protection/revocations.sqlite` und ruft `LearningPipeline.invalidate_for_source()` im selben serialisierten Vorgang auf → zugehörige Evidence-Zeilen werden invalidiert, offene Jobs (`pending`/`running`/`deferred`) werden invalidiert; ein laufender Job scheitert spätestens am Commit-Gate mit `source_forgotten` (erneute `assert_active`-Prüfung mit denselben Argumenten); vergessene Sessions werden nicht erneut eingelesen. Fehlt die Schutzdatenbank bei vorhandenem Gateway-Bestand, bricht `forget` mit `revocation_store_missing` fail closed ab — niemals still einen leeren Schutzstand erzeugen (Schutzregister-Grenze Phase 3, PE-10-9).

## 10. High-Throughput-Teststrategie

- **Gebündelte Änderungen:** AP-10.2 bündelt `redact_summary` + Emitter in einem Durchgang; mechanische Registrierungsänderungen (Command-Registry, i18n) in AP-10.6 in einem reproduzierbaren Durchgang mit Diff-Kontrolle.
- **Während der Umsetzung:** Nur betroffene Pfade prüfen, z. B. `uv run --locked ruff check src/bloodclaw/learning/evidence.py src/bloodclaw/learning/adapters.py`. Keine projektweiten Builds zwischen Einzeländerungen.
- **Am Paketende:** Je AP genau die in der Checkliste genannte kleinste aussagekräftige Auswahl; Negativtests (Denial, Timeout, Revision Conflict, Preemption, `forget`) und User-Boundary-Proof bleiben Pflicht.
- **Ein Abschlusslauf pro PR:** Vollständige Typprüfung, Offline-Suite und `bloodclaw eval run` einmal am PR-Ende bzw. der CI überlassen.
- **Echte SQLite-Nutzung:** Alle Evidenz-/Job-/Cursor-/Migrations-Tests gegen echte SQLite-Dateien via `StorageRouter` in `tmp_path`; Dedup- und CHECK-Constraint-Tests prüfen die DB selbst (inkl. WAL bei Secret-Marker-Suche). Zeit, Lease/Heartbeat, Budget und Provider-Antworten injizieren (`tests/support/fake_clock.py` aus Phase 9); Cancel, Timeout und verspätete Antworten deterministisch testen.
- **Keine Live-Tests:** Provider-Aufrufe werden gemockt; Live-Tests bleiben opt-in (`pytest -m live`) und sind nicht Teil dieser Phase.

## 11. User-Boundary-Matrix

| Nutzeraktion | Äußerste Grenze | Umgebung/Viewport | Erwartung | Erforderlicher Beweis |
|---|---|---|---|---|
| `/learn <Quelle>` in TUI | Phase-8-`LearnHandler` (MODIFY) → LearningPipeline → Adapter → Phase-8-Senke (`MemoryStore`/`SkillVersionService`/`SkillDraftService`) | Textual 80×24 und 120×40 | Je Modus sichtbare Rückmeldung (`auto`: angewandt mit Undo-Hinweis; `propose`: Draft gespeichert; `off`: manueller Lauf) | Systemtest + Protokoll; Renderer-Evidenz |
| `/learn` in Telegram (autorisierter privater Chat) | Kanaladapter → Command-Registry → erweiterter `LearnHandler` → Pipeline | Telegram-Client, Kurzmenü unverändert | Gleiche Wirkung wie TUI über denselben Dispatcher | Component-Test mit simulierter Bot-API + Protokoll |
| `/learn drafts` / `/learn undo <id>` | Phase-8-`LearnHandler` → `SkillDraftService`/`SkillVersionService` | TUI | Drafts sichtbar (max. 50/Agent); Undo stellt vorherige Revision wieder her | Component-Test + Boundary-Protokoll |
| `/correct <execution_id> <Text>` im Owner-Scope | Neuer `CorrectHandler` → `LearningPipeline.on_turn_end` mit `correction_ref` | TUI/authorisierter Chat | Genau die referenzierte Execution erhält `outcome=correction`; fremde ID wirkungslos | Negativtest mit zweitem Principal + Protokoll |
| Evidenz-/Job-Status ansehen (`/learning`) | Phase-8-`JourneyLearningHandler` (MODIFY) → LearningJobStore/EvidenceStore (lesend) | TUI | Status, Fehlercodes, ausstehende Läufe sichtbar; technische Details nur in Logs | Component-Test + Renderer-Evidenz |
| Gesperrten Skill lernen wollen | Adapter-Commit-Gate → Phase-8-Sperre (`SkillVersionService`) | Skill-Workshop-Ansicht | Commit wird sichtbar abgelehnt, aktive Fassung unverändert | Negativtest `test_learning_adapters.py` + Protokoll |
| `/memory forget <id>` mit offenem Lernjob | `ForgetService.forget` (Löschfakt über `RevocationService`) → `invalidate_for_source` | TUI | Evidenz und offene Jobs zur Quelle invalidiert; kein späterer Commit | Systemtest (d) aus AP-10.7 + Protokoll |

## 12. Definition of Done und sitzungsübergreifende Checkliste

**Definition of Done (Phase 10):** Alle Arbeitspakete AP-10.1 bis AP-10.7 sind implementiert, produktiv verdrahtet und über echte Eingänge erreichbar; Migration 13 ist an Kopien mit Neustart geprobt und läuft ausschließlich über `apply_migrations` aus Phase 2 (BEGIN IMMEDIATE + DDL + schema_version-Update in einem executescript, COMMIT, Rollback bei Fehler); der Outcome wird nachweislich ausschließlich aus Tool-Evidenz abgeleitet; Redaktion erfolgt vor Persistenz und Inferenz; Dedup und learner_generated-Ausschluss sind durch DB-Constraints und Tests belegt (Duplikat einheitlich `None` plus JSONL `duplicate_evidence`); `LearningPipeline.on_turn_end(turn, ctx)` schreibt Evidenz+Cursor+Job in einem `router.run_serial` und einer Gateway-DB-Transaktion; die sechs Jobzustände mit Lease und konservativer Recovery sind getestet; Budget-Reserve/Reconcile mit konservativer Buchung ist verdrahtet; die typisierten Adapter mit Allowlist, striktem Schema, Zielrevision und Commit-Gate verhindern nachweislich unautorisierte Commits; NOOP ist Erfolg; die Lösch-/Widerrufsprüfung läuft nachweislich ausschließlich über den `RevocationService` (`protection/revocations.sqlite`) bei Anlage und vor Commit — vergessene Quellen erzeugen keine Evidenz und keinen Job, Crash-Reconciliation und Negativtests sind benannt und ausgeführt; `skills.review_mode` ist in Phase 10 eingeführt und verdrahtet; `/learn`/`/learning` laufen über die erweiterten Phase-8-Handler (keine Doppelregistrierung), `/correct` ist neu registriert; `forget` invalidiert Evidenz und offene Jobs; die BUILD_PLAN.md-Etappe-10-Abnahme ist durch Systemtests belegt (BUILD_PLAN.md selbst bleibt unverändert); Doku-Abgleich und Abschlussbericht liegen vor.

**Sitzungsübergreifende Checkliste:**

- [ ] AP-10.1 Migration 13 + LearningJobStore
- [ ] AP-10.2 Redaktion + EvidenceEmitter (Outcome aus Tool-Evidenz, Dedup, atomar)
- [ ] AP-10.3 LearningBudget (Reserve/Reconcile, konservativ)
- [ ] AP-10.4 Mutationsadapter mit Commit-Gate
- [ ] AP-10.5 LearningPipeline (`on_turn_end`, Regeln, Runner, NOOP, `forget`-Invalidierung, kein rekursives Lernen)
- [ ] AP-10.6 `/correct` (neu), Phase-8-Handler-Erweiterung, `skills.review_mode`, Config
- [ ] AP-10.7 Turn-Ende-Verdrahtung über `on_turn_end`, Systemtests, Doku-Abgleich
- [ ] Migrationsregister `first_build/README.md` §6 unverändert (v13 wie reserviert); Anwendung ausschließlich über `apply_migrations` aus Phase 2
- [ ] `BUILD_PLAN.md` bei diesem Implementierungs-PR unverändert; Fortschritt nur in dieser Checkliste und im PR-Nachweis
- [ ] Duplikat einheitlich `None` + JSONL `duplicate_evidence`; RevocationService-Prüfung bei Anlage und vor Commit mit Negativtests und Crash-Reconciliation nachgewiesen
- [ ] Schutzregister-Grenze nachgewiesen: `revocation_store_missing` blockiert Start, `forget` und Reconciliation bei fehlender `protection/revocations.sqlite` (Negativtests); nur frische Installation ohne `gateway.sqlite` darf initialisieren
- [ ] Unversionierter Entwurf `src/bloodclaw/learning/pipeline.py` nicht still übernommen (Review-Vermerk im PR)
- [ ] Secret-Marker-Suche in DB inkl. WAL, Logs und Fixtures ohne Treffer (synthetische Marker)
- [ ] Alle Negativtests aus AGENTS.md Regel 5 an den echten Grenzen
- [ ] Doku-Abgleich gemäß Abschnitt 13 abgeschlossen
- [ ] Abschlussbericht nach AGENTS.md Regel 20
- [ ] Offene Fremdnachweise: Phase-8-Symbole gemäß Abschnitt 4 (`MemoryEngine`/`MemoryStore`, `SkillVersionService`, `SkillDraftService`, `ForgetService`, `LearnHandler`/`JourneyLearningHandler`), Phase-4-Tabelle `usage_reservations` und Router-Verträge (`Router.for_turn`/`BoundRouterAdapter`), `RevocationService`-Vertrag aus Phase 3 (vorhanden in `phase-03-policy-worker.md`, unverändert per Import), Live-Provider (nie Standard)

## 13. Rollback, Dokumentationsabgleich und Handoff

**Rollback:** Migration 13 ist rein additiv (drei neue Tabellen). Rückweg: (1) Lernjob-Runner und Evidenz-Emission stoppen (Config `learning.enabled=false` bzw. kontrolliertes Herunterfahren), (2) Datenwurzel samt WAL sichern, (3) letzte kompatible Version (v12, Stand nach Phase 9) mit verifizierter Sicherung isoliert starten — die neuen Tabellen bleiben unangetastet liegen und werden bei einem späteren Vorwärtsstart wiederverwendet, (4) keine automatische Rückmigration, keine erneute Ausführung unklarer Lernjob-Aufträge. Bereits angewandte Skill-/Memory-Mutationen werden nicht automatisch zurückgenommen; ihr Rollback läuft über die Phase-8-Versionierung/Undo-Pfade. Code-Rollback ohne Schemaänderung = Revert des PR.

**Dokumentationsabgleich (verpflichtend im ersten Implementierungspaket der Phase):**

| Dokument | Abzugleichender Abschnitt | Inhalt |
|---|---|---|
| `ARCHITECTURE.md` | §9.6 | Präzisierungen: learner-generierte Evidenz wird nicht persistiert (DB-CHECK + Store-Sperre, PE-10-4); `budget_reservation_id` als logische Referenz auf `usage_reservations` ohne FK (PE-10-2); Evidenz-Cursor vs. Session-Review-Cursor getrennt (PE-10-7). |
| `ARCHITECTURE.md` | §3.7, §11.2 | `policy/leaks.py` als gemeinsame Redaktionsimplementierung für Kanalantworten, Persistenz und Inferenz (PE-10-3). |
| `DESIGN.md` | §8.4 | Modus `off`: manuelles `/learn` bleibt möglich und wendet über dieselben Adapter mit Commit-Gate an (PE-10-6); `skills.review_mode` wird in Phase 10 eingeführt und verdrahtet (Phase 11 nutzt es nur lesend). |
| `DESIGN.md` | §9.6, §12 | `/correct <execution_id> <Text>` als einziger Eingang für `outcome=correction` (PE-10-5); TUI-Sichtbarkeit von Evidenz-/Job-Status bestätigen. |
| `DESIGN.md` | §13 | Defaults der Sektion `learning` und `skills.review_mode` aus AP-10.6 bestätigen oder korrigieren. |
| `COMMANDS.md` | „Skills, Lernen und Gedächtnis“ | `/correct` neu registrieren — Abgleich im zukünftigen Implementierungs-PR und im PR-Nachweis dokumentiert; `/learn`-Verhalten je Modus mit dem Katalog abgleichen; `/learn`, `/learn drafts`, `/learn undo`, `/learning` nicht doppelt registrieren (Phase-8-Bestand, nur Handler-Erweiterung). |

**Planungsentscheidungen dieser Phase (mit Doku-Abgleichpflicht):**

- **PE-10-1:** `learning_jobs.job_kind` ohne CHECK-Constraint; die Allowlist (`skill_learn`, `memory_learn`) wird im Code validiert, damit spätere Jobarten ohne Tabellenumbau ergänzbar bleiben. **Schwesterphasen-Abgleich:** `phase-15-plugin-development.md` erweitert `learning/pipeline.py` um den `record_need`-Aufruf aus autorisierter, redigierter Evidenz mit streng steigendem Cursor — die Evidenz-Cursor-Schnittstelle aus dieser Phase (6.2/6.8) ist dafür die vorgesehene Anbindungsstelle.
- **PE-10-2:** Die kanonische Reservierungstabelle `usage_reservations` ist durch `phase-04-secrets-costs-provider.md` (Migration 7) bestätigt; `budget_reservation_id` ist logische Referenz ohne FK (Konsistenz mit PE-9-1). Die Reserve/Reconcile-Signaturen folgen verbindlich Phase 4, in Phase 9 um `agent_alias`/`task_id`/`goal_id` erweitert: `check_and_reserve(max_cost_usd, *, role, provider, model, max_tokens=None, reference=None, agent_alias=None, task_id=None, goal_id=None)` im BEGIN-IMMEDIATE-Protokoll mit `reservation_id` (storage.run_serial → BEGIN IMMEDIATE → Lesen/Prüfen/INSERT → COMMIT), `reconcile(reservation, usage, *, provider, model, role, requested_provider, requested_model)`, `reconcile_failed(reservation)`, `recover_dead_boot_reservations(dead_boot_ids)`; Modellcalls laufen über einen via `Router.for_turn(...)` erzeugten `BoundRouterAdapter` (Phase 4) mit der verbindlichen Loop-Kette `run_turn` → `BoundRouterAdapter.complete` → aggregierende `execute_with_attribution` → `stream_with_attribution` → `HttpModelAdapter.stream` (direkter `BoundRouterAdapter.stream`-Aufruf nur für eigene Streaming-Oberflächen außerhalb von `run_turn`) — ein äußerer Router-Aufruf um run_turn/AgentCore oder den Lernjob ist verboten (kein zweiter Loop, kein doppelter Modellaufruf) und durch `test_no_duplicate_model_call_around_turn` (Phase 4) bzw. `test_no_duplicate_model_call_around_learning_job` (AP-10.3) abzusichern; `reference=job_id` bleibt nicht eindeutig (Korrelationsmerkmal, kein Idempotenzschlüssel, keine Retry-Freigabe). Niemals eine zweite Reservierungstabelle.
- **PE-10-3:** `src/bloodclaw/policy/leaks.py` wird von Phase 3 angelegt (`LeakDetector`) und von Phase 10 nur um `redact_summary` ergänzt; Kanalantworten, Persistenz, Logging und Inferenz teilen sich diese eine Implementierung.
- **PE-10-4:** Learner-generierte Ausführungen erzeugen keine Evidence-Zeile (Emission bricht vor Persistenz ab); DB-CHECK `learner_generated = 0` plus Store-Prüfung als doppelte Sperre; Diagnose ausschließlich über JSONL-Ereignis.
- **PE-10-5:** Neuer Befehl `/correct <execution_id> <Text>` (WRITE, nur autorisierter Owner-Scope) als einziger Eingang für `outcome=correction`; eigener Handler `CorrectHandler` in `commands/dispatcher.py`, Registrierung in `commands/registry.py`, Rechte und Negativtests gemäß AP-10.6; COMMANDS.md-Abgleich im zukünftigen Implementierungs-PR; Modelltext kann weder `correction` noch `verified_success` setzen.
- **PE-10-6:** Phase 10 führt `skills.review_mode` (`auto`/`propose`/`off`) als Config-Feld ein und verdrahtet es (Config-Owner `config/schema.py`/`config/validation.py`, ADD Phase 5 — hier nur MODIFY); Modus `off` deaktiviert nur automatische Trigger; manuelles `/learn` wendet in allen Modi über dieselben Adapter mit Commit-Gate an. Phase 11 nutzt `skills.review_mode` nur lesend. `phase-08-memory-history-skills.md` weist `skills.review_mode` bereits Phase 10 zu (dort Abschnitt 5 und Koordinationspunkt Phase 10) — konsistent, kein Konflikt.
- **PE-10-7:** `learning_cursors` (Evidenz-Cursor für Lernjobs) und der Session-Review-Cursor aus Phase 11 (`idle_state.last_reviewed_seq` + `model_calls_since_review`) sind getrennte Fakten; Evidenz steuert Lernjobs, nicht die Session-Review.
- **PE-10-8:** Die `forget`-Invalidierung wird als Aufruf von `LearningPipeline.invalidate_for_source()` im Phase-8-Ablauf `ForgetService.forget` verdrahtet (dort Abschnitt 6.5, Schritt 6 „Übergabepunkt PE-8-6“ in `phase-08-memory-history-skills.md`) — kein zweiter `forget`-Pfad. Der Löschfakt selbst wird ausschließlich über den `RevocationService` in `protection/revocations.sqlite` geführt (PE-10-9).
- **PE-10-9:** Lösch-/Widerrufsprüfung ausschließlich über den kanonischen `RevocationService` aus `src/bloodclaw/storage/revocations.py` (ADD Phase 3) — die konkrete Klasse wird **unverändert per Import** genutzt (kein MODIFY, keine neue Kind-Vokabel; `kind="memory_source"` ist in Phase 3 bereits erlaubt). Verbindliche keyword-only Aufrufkonvention: `record(*, kind="memory_source", subject_kind=source_kind, subject_ref=source_ref, owner_scope=scope.owner_scope, reason_code="forget", created_at=now, expires_at=None) -> revocation_id` (im `ForgetService.forget`), `is_revoked(*, kind="memory_source", subject_kind=source_kind, subject_ref=source_ref, owner_scope=scope.owner_scope, now=now) -> bool` (bei Evidenz-Anlage `emit`, Job-Anlage `LearningJobStore.create` und Crash-Reconciliation) sowie `assert_active` mit denselben Argumenten (vor jedem Commit, Commit-Gate Schritt 6; wirft `RevocationError("revoked")` → `source_forgotten`). `subject_kind` ist der lokale Typ (z. B. `session`/`file`); `owner_scope` ausschließlich über `PrincipalRegistry.make_owner_scope(owner, agent)` aus `gateway/identity.py` (Phase 2), niemals eine f"{owner}:{agent}"-Verkettung (`invalid_owner_scope`). Eine vergessene/widerrufene Quelle erzeugt keine Evidenz und keinen Job (Rückgabe `None` plus JSONL-Ereignis `source_forgotten`). Die Schutz-DB enthält nur gehashte Subjektreferenzen und **keine Listenfunktion**: Die Crash-Reconciliation (`recover()`) iteriert die lokalen Kandidaten (Quellen der offenen Jobs/Evidenz aus `gateway.sqlite`) und ruft `is_revoked` für jeden Kandidaten mit dessen owner_scope auf — niemals Rohquellen aus der Schutz-DB listen. `memory_tombstones` in `gateway.sqlite` ist **verboten** (einzige Lösch-/Widerrufswahrheit ist `protection/revocations.sqlite`; `phase-08` PE-8-6 ist bereits konsistent). **Schutzregister-Grenze (Phase 3, verbindlich):** `RevocationService.initialize` legt `protection/revocations.sqlite` nur bei nachweislich frischer Installation ohne `gateway.sqlite` neu an; bei vorhandenem Gateway-Bestand und fehlender Schutzdatenbank blockiert `revocation_store_missing` den Gateway-Start (fail closed, niemals still einen leeren Schutzstand erzeugen; `is_revoked` wirft bei fehlender/unlesbarer Schutz-DB `RevocationError` statt False). Daraus folgt: `ForgetService.forget` und die Crash-Reconciliation brechen mit `revocation_store_missing` ab, solange die Schutzdatenbank fehlt — kein forget, keine Invalidierung, kein Job-Abschluss gegen einen still leeren Stand. Phase 16 (Backup/Restore und Betriebsstart) muss dieselbe Grenze honorieren (`revocation_store_missing` beim Start; Restore-Gate bei fehlender Schutzdatenbank) — in `phase-16-operations-recovery.md` nachzuziehen.

**Schwesterphasen-Abgleich (Stand Planung):** `phase-03` legt `policy/leaks.py` (`LeakDetector`), `tests/component/test_injection_leaks.py` und den kanonischen `RevocationService` (`src/bloodclaw/storage/revocations.py`, ADD) an — diese Phase erweitert die ersten beiden (PE-10-3) und importiert den `RevocationService` unverändert (PE-10-9). `phase-04` bestätigt `usage_reservations`, die Reserve/Reconcile-Signaturen, `usage/ledger.py` (`CostLedger`) sowie die Router-Verträge `Router.for_turn`/`BoundRouterAdapter` (PE-10-2). `phase-15` erweitert `learning/pipeline.py` um `record_need` (PE-10-1). `phase-08` liegt vor (`phase-08-memory-history-skills.md`) und ist konsistent: Diese Phase referenziert die dort verbindlich geplanten Symbole — `MemoryEngine.memory_add`/`memory_patch`/`memory_remove`, `MemoryStore`, `SkillEngine`, `SkillVersionService`, `SkillDraftService`, `CuratorService` (vier Basisfunktionen), `ForgetService.forget` (Abschnitt 6.5 dort, Invalidierungspunkt für `LearningPipeline.invalidate_for_source`), die Command-Handler `LearnHandler`/`JourneyLearningHandler`/`MemoryCommandHandler` sowie `Storage.memory_preimage_insert`; `phase-08` weist `skills.review_mode` bereits Phase 10 zu und führt den Löschfakt bereits ausschließlich über den `RevocationService` (PE-8-6, kein `memory_tombstones`). Verbleibende Abgleichpunkte aus den Querschnittsentscheidungen: `apply_migrations` mit BEGIN IMMEDIATE/executescript/COMMIT-Semantik stammt aus Phase 2 (Wording in `phase-02`/`phase-09` anzupassen) und `Clock` kommt aus `core/turn.py` (Phase 1, nicht `jobs/lifecycle.py` in `phase-09`). Die Abnahmematrix in `phase-16` verweist auf eigene Integrations-Zielpfade (dort PE-16-8); die Nachweise dieser Phase sind bei Phase 16 zu verknüpfen; Phase 16 muss die Schutzregister-Grenze (`revocation_store_missing`) beim Betriebsstart und Restore honorieren (PE-10-9).

**Handoff (verpflichtender Abschlussbericht gemäß AGENTS.md Regel 20):** Geänderte Dateien (Abschnitt 5), tatsächlich ausgeführte Validierungen mit Befehlen und Ergebnissen (AP-Checklisten), Verhalten (Abschnitt 9), Risiken (Abhängigkeit von Phase-4-/Phase-8-Nachweisen gemäß PE-10-2/PE-10-8; verbleibende Abgleichpunkte gemäß Schwesterphasen-Abgleich: Wording in `phase-02`/`phase-09` zu `apply_migrations`/`Clock` sowie der Phase-16-Nachzug der Schutzregister-Grenze gemäß PE-10-9; offene Fremdnachweise), Nebenwirkungen (drei neue Tabellen in `gateway.sqlite`; redigierte Evidenz-Inhalte; Lernjob-Modellkosten mit Attribution im Ledger), Rollback-Pfad (oben), offene Punkte und Blocker. Keine Behauptung „fertig“ oder „getestet“ ohne Evidenz.
