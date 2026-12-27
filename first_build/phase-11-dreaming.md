# Phase 11 · Idle und Night Dreaming

## 1. Metadaten

| Feld | Wert |
|---|---|
| Phase | 11 · Idle und Night Dreaming |
| Ist-Status | Offen. Versionierter Bestand (Commit `bd8eaed`) enthält nur Phasen 1–5. Unter `src/bloodclaw/dreaming/` liegt der unversionierte In-Memory-Entwurf `engine.py`, der gemäß `first_build/README.md` §1 **keine verbindliche Baseline** ist. |
| Voraussetzungen (erwartete Nachweise) | Phasen 1–10 integriert in der Reihenfolge 1→…→16. Konkret: `storage/router.py` (ADD Phase 9) mit `run_serial` auf demselben Storage-Worker und denselben Thread wie Phase 2 (kein zweiter Writer-Thread) und Gateway-Schema-Version 13 (Phasen 9/10), `cron/jobs.db` mit Jobart `night_dreaming` und Cron-Scheduler (Phase 9, AP-9.4), `PreemptionSignal` mit `(generation_id, epoch)` aus `gateway/preemption.py` sowie `BootIdentity`/`owner_proven_gone`/`cas_transition` aus `jobs/lifecycle.py` (Phase 9), `Clock`/`SystemClock` aus `core/turn.py` (Phase 1), Migration 11 aus Phase 8 mit den tatsächlichen Symbolen gemäß `phase-08-memory-history-skills.md`: `recall_events` (Entry-/Scope-/Query-Hash statt Rohquery, Retention 90 Tage), `skill_meta`-Telemetrie (`use_count`/`last_used_at`/`pinned`/`locked`), Staged Writes, `memory_preimages` über `Storage.memory_preimage_insert`/`memory_preimage_get`, `Storage.memory_index_replace` mit `memory_fts` (Rebuild-Pfad AP-8.3), `MemoryStore`/`MemoryEngine` (Tagesnotizen, `MEMORY.md`/`USER.md` mit Core-Budgets 2200/1375 Zeichen, Preimage-/Versionsmechanismus), `SkillVersionService`/`SkillDraftService` sowie `CuratorService` mit den vier Basisfunktionen `record_usage`/`append_ledger`/`create_snapshot`/`restore_from_snapshot` (AP-8.9); Evidenz-/Lernjob-Pipeline aus Phase 10 inkl. `skills.review_mode` (Phase 10 führt es ein und verdrahtet es — Phase 11 nutzt es nur lesend; Evidenz steuert Lernjobs, nicht die Session-Review), Modellrolle `Utility` mit Thinking `Off` aus Phasen 4/5, `BudgetEnforcer` mit Attribution. |
| Reservierte Migration | Gateway-Version **14** (`first_build/README.md` §6): Idle-/Night-State, Units, Kandidaten und Nachtplanung; verwendet `memory_preimages` aus Migration 11 (Phase 8). |
| Äußerste Produktionsgrenze | Gateway-Prozess: Idle-Worker und Night-Engine laufen als niedrigpriore Hintergrundarbeit im Gateway (eigene Lane, keine Provider-Slots für Nutzer-Turns). Schreibende Senken sind ausschließlich die Phase-8-Pfade (Tagesnotizen, `MEMORY.md`, Skill-Dateien) mit Preimage und Commit-Gate; `DREAMS.md` ist nur Diary. Keine neue Tool-Ausführungsfläche. |

## 2. Ziel und Nicht-Ziele

**Messbarer Endzustand:**
- **Preemption:** Jede Nutzeraktivität erhöht `epoch`, jeder Neustart ändert `generation_id`; Idle- und Night-Arbeit prüft das Signal vor jeder Unit, vor jedem Modell-/Werkzeugaufruf und vor dem Commit; späte alte Ergebnisse werden verworfen.
- **Idle Dreaming:** läuft nur bei echtem Leerlauf und führt **exakt eine** Mikroarbeit pro Lauf aus (Session-Review, Memory-Mikropflege oder Skill-Mikropflege). Ein deterministischer, modellfreier Work-Check entscheidet vor jeder Unit, ob Arbeit existiert — ohne Arbeit oder Budget erfolgt **kein Modellaufruf**. Harte Limits aus dem Masterplan: maximal 2 `Utility`-Aufrufe, 4.000 Eingabe- und 800 Ausgabe-Tokens je Unit, 30 s weich/60 s hart, 10 Units/h, 60 Units und 50.000 Tokens/Tag, Review-Schwelle 10 Modellaufrufe + 30 s Leerlauf, Mikropflege 60 s Leerlauf + 5 min Cooldown, Rate-Limit-Pause 15 min (gestaffelt bis 1 h). Modell ist `Utility` mit Thinking `Off`; kein `Uncensored`, kein Primary-Fallback (Unit wird übersprungen, wenn `Utility` fehlt). Jede Unit arbeitet im Staging und committed nur bei unveränderter Epoch (Commit-Gate); Checkpoints überleben Neustarts; idempotente Unit-IDs verhindern Doppelanwendung.
- **Night Dreaming:** läuft im lokalen Nachtfenster (Default 03:00–05:00, IANA-Zeitzone) durch **Light → REM → Deep**; nur Deep schreibt dauerhaft in `MEMORY.md`. Gewichtungen und Defaults aus dem Masterplan: Relevanz 0,30 / Frequenz 0,24 / Query-Diversität 0,15 / Aktualität 0,15 / Konsolidierung 0,10 / Konzeptreichtum 0,06; Deep-Gates `min_score=0.60`, `min_recall_count=3`, `min_unique_queries=2`, `max_entry_loss_ratio=0.25`, `bootstrap_budget_chars=2200`. Herkunftsgate (`untrusted`/`system` strukturell ausgeschlossen), Rehydrierung aus Live-Tagesdateien, Quellenangaben (`Source: pfad#Lx-Ly`) je promotetem Kandidaten, 25-%-Verlustgrenze, Preimage in SQLite vor jeder Änderung, append-only-Fallback bei Modell-/Validierungsfehler. `DREAMS.md` ist Diary und wird nicht indexiert; Phasen-Reports unter `memory/dreaming/<phase>/` ebenfalls nicht. Fällige Curator-Läufe (Konsolidierung, Skill Diet, Cleanup) und Session-Backfill laufen im selben Nachtfenster.
- **Planung:** IANA-Zeitzone mit injizierbarer Uhr; `night_id` = lokales Datum des Fensterbeginns als `YYYY-MM-DD`; nicht existierende Frühjahrs-Startzeiten werden übersprungen; beide Herbst-Folds teilen `night_id` und Budget; CAS erlaubt höchstens einen aktiven Sweep je Scope und `night_id`; verpasste Fenster werden nicht außerhalb des Fensters nachgeholt. Vollständige Grenztests mit injizierter Uhr.

**Nicht-Ziele:**
- Keine Evidenz-/Lernjob-Logik (Phase 10); Idle Session-Review nutzt die Phase-8-Lernwerkzeuge und die Phase-10-Adapter nur über deren bestehende Schnittstellen, ohne die Pipeline zu duplizieren.
- Keine Plugin-Entwicklung (Phase 15); Idle erfasst höchstens einen deduplizierten Kandidaten innerhalb seiner Mikroarbeit, Night gibt nur freigegebene Vorhaben weiter — die Entwicklung selbst ist nicht Scope.
- Keine Übernahme des unversionierten `src/bloodclaw/dreaming/engine.py` (In-Memory-Zustand, stundenbasierte Nachtprüfung ohne IANA/DST, hartcodierte DST-Stunde 2, `night_id` als "shared-night"-String statt Datum, keine Verlustgrenze/Quellenangaben).
- Keine Deep-Promotion, Konsolidierung, Skill Diet oder Archivierung im Idle Dreaming; keine Curator-Läufe außerhalb des Nachtfensters.
- Keine Rechteerweiterung durch Dreaming; `untrusted`/`system` gelangen nie automatisch in den Curated Core.
- Keine Änderung an `BUILD_PLAN.md`: Die Roadmap bleibt bei allen zukünftigen Implementierungs-PRs unverändert; Fortschritt wird ausschließlich in den first_build-Checklisten (Abschnitt 12) und den PR-Nachweisen geführt. `BUILD_PLAN.md` dient hier nur als Quellreferenz für Abnahmekriterien.

## 3. Verbindliche Quellen

| Quelle | Abschnitte |
|---|---|
| `AGENTS.md` | Muss-Anforderungen „Idle Dreaming“, „Night Dreaming (großes Dreaming)“, „Betriebsmodell“ (Nutzeranfragen haben jederzeit Vorrang), „Herkunft“, „Skills“ (Curator-Lifecycle), Arbeitsregeln 3, 5, 9 (keine blockierende Arbeit im Event-Loop, Checkpoints, späte Ergebnisse verwerfen), 11, 12, 16. |
| `ARCHITECTURE.md` | §2 (Idle Dreaming Worker, Curator, Night Dreaming Engine), §4 Komponenten (idle/night/curator), §7.2 (`DREAMS.md` nicht als Such-/Promotionsquelle), §8.4–8.5 (Session-Review als Idle-Unit; Curator-Telemetrie/Lifecycle/Skill Diet), §9 komplett (§9.1 Idle inkl. Leerlauf-Erkennung, Units, Token-/Zeitsparsamkeit, Unterbrechbarkeit; §9.2 Night-Phasen; §9.3 Ranking-Signale und Deep-Gates; §9.4 Diary; §9.5 Planung/Steuerung inkl. IANA/night_id/DST), §10.6 (Preemption Gate), §13 Datenflüsse „Idle Dreaming“/„Night Dreaming“, §14 (Workspace-Tabelle `DREAMS.md` aus Bootstrap und Evidenzsuche ausgeschlossen). |
| `DESIGN.md` | §2 Oberflächen (Dreaming-Ansicht, Curator-Ansicht), §8.3–8.5 (Review, Modi, Curator-Startwerte), §9 komplett (§9.1 Idle inkl. Limits; §9.2 Night; §9.3 Bewertung/Gates; §9.4 Diary; §9.5 Planung/Transparenz), §12 (`/dreaming status`, `/dreaming on\|off`, `/dreaming idle on\|off`), §13 (`dreaming.idle`, `dreaming.night`, `curator`), §14 (Idle-/Night-Abnahmekriterien). |
| `COMMANDS.md` | `/dreaming` (`/journey`, `/learning`), „Betrieb“-Befehle; Bedienregeln (nur Eigentümer/Admin für `on\|off`). |
| `BUILD_PLAN.md` | Etappe 11 „Idle und Night Dreaming“ inkl. Abnahme (injizierte Uhr: fehlende Frühjahrsstunde, doppelte Herbststunde, Neustart mitten in Deep; höchstens ein Nachtbudget; ohne neue Arbeit null Idle-Modellaufrufe; Tagebuch sowie fremde/systemgenerierte Inhalte gelangen nie automatisch in den Core). Nur Quellreferenz: `BUILD_PLAN.md` bleibt bei Implementierungs-PRs unverändert. |
| `first_build/README.md` | §5 Datenbesitz (Idle-/Night-Checkpoints → `gateway.sqlite`, Owner `dreaming/`; `DREAMS.md` ist nur Diary), §6 Migrationsregister (v14), §7 Querschnittsentscheidungen (Nachtfenster `03:00`–`05:00` IANA, Standardmodell `Utility`; Nacht-ID lokales Datum `YYYY-MM-DD`, beide Herbst-Folds teilen ID und Budget, CAS höchstens ein Sweep; DST: nicht existierende Startzeit überspringen, verpasste Fenster nicht außerhalb nachholen; Deep-Defaults `min_score=0.60`, `min_recall_count=3`, `min_unique_queries=2`, `max_entry_loss_ratio=0.25`, `bootstrap_budget_chars=2200`; Idle-Limits hart max. 2 Utility-Aufrufe, 4.000/800 Tokens je Unit, 30 s weich/60 s hart; Review-Cursor `messages.seq` + `model_calls_since_review`; Idle-Auslöser deterministisch; Preemption `(generation_id, epoch)`; Skill Diet täglich im Nachtfenster, übrige Curator-Läufe 7-Tage-Intervall, zweiter Prüfaufruf mit `Utility`; Recall-State Retention 90 Tage, Inkognito ausgeschlossen), §8 Template, §9 Verbotsregeln. |

## 4. Bestand und Lücken

**Versionierter Bestand (verbindlich, Commit `bd8eaed` plus Phasen 6–10 gemäß Voraussetzungen):**

| Vorhandene Datei/Symbol | Was vorhanden ist | Zu schließende Lücke |
|---|---|---|
| `src/bloodclaw/gateway/preemption.py` (Phase 9: `PreemptionSignal`, `PreemptionToken`) | `(generation_id, epoch)`, `notify_user_activity`, `is_current`. | Die Prüfung durch Idle-/Night-Arbeit an allen vorgeschriebenen Prüfpunkten (vor Unit, vor Modell-/Tool-Aufruf, vor Commit) ist zu verdrahten. |
| `src/bloodclaw/jobs/cron.py` (Phase 9) | Cron-Scheduler mit Jobart `night_dreaming` in der CHECK-Liste von `cron_jobs.job_kind`. | Die Nachtplanung (Fenster, `night_id`, DST) fehlt; der Scheduler triggert nur, die Fachlogik liegt in `dreaming/schedule.py` + `dreaming/night.py` (PE-11-2). |
| `src/bloodclaw/jobs/lifecycle.py` (Phase 9) | `BootIdentity`, `Lease`, `cas_transition`, `owner_proven_gone`; `Clock`/`SystemClock` kommen aus `core/turn.py` (Phase 1). | Wiederverwendung für Night-Sweep-CAS und Recovery; keine dreaming-spezifischen Primitive vorhanden. |
| Phase-8-Bestand (verbindlich aus `phase-08-memory-history-skills.md`) | Memory-Tiers über `MemoryStore`/`MemoryEngine`, `recall_events` (Entry-/Scope-/Query-Hash, Retention 90 Tage), `skill_meta`-Telemetrie (`use_count`/`last_used_at`/`pinned`/`locked`), Staged Writes, `SkillVersionService`/`SkillDraftService`, Core-Budgets 2200/1375, `memory_preimages` über `Storage.memory_preimage_insert`, `Storage.memory_index_replace` mit `memory_fts` (Rebuild-Pfad AP-8.3), `CuratorService` (AP-8.9). | Idle-Review-Cursor (`last_reviewed_seq`, `model_calls_since_review`), Cooldowns und Budgetzähler in SQLite fehlen (Migration 14); Index-Ausschluss für `DREAMS.md`/`memory/dreaming/` ist über `Storage.memory_index_replace`/`memory_fts` und den AP-8.3-Rebuild-Pfad zu verdrahten (PE-11-6). |
| Phase-10-Bestand | Evidenz-/Lernjob-Pipeline inkl. `skills.review_mode` (in Phase 10 eingeführt und verdrahtet) und Phase-10-Mutationsadapter. | Abgrenzung: Evidenz steuert Lernjobs, nicht die Session-Review; der Review-Cursor wird in `idle_state` geführt, nicht in `learning_cursors` (PE-10-7); `skills.review_mode` wird nur lesend genutzt. |
| `src/bloodclaw/commands/registry.py` + `src/bloodclaw/commands/dispatcher.py` | Kernbefehle aus Phase 5 plus Phasen 6/8/9/10 mit deren Handlern. | `/dreaming status/on/off/idle on/off` und `/curator` fehlen (neue Handler `DreamingCommandHandler`/`CuratorCommandHandler`, PE-11-8). |
| `src/bloodclaw/config/loader.py`, `src/bloodclaw/config/schema.py`, `src/bloodclaw/config/validation.py` (ADD-Owner: `loader.py` Phase 2, `schema.py`/`validation.py` Phase 5) | Config-Sektionen aus Phasen 2–10. | `dreaming.idle`, `dreaming.night`, `curator` fehlen (MODIFY). |

**Unversionierte Entwürfe (keine Baseline, README §1):**

| Datei | Befund | Verbindliche Konsequenz |
|---|---|---|
| `src/bloodclaw/dreaming/engine.py` | In-Memory-`IdleDreamingState`/`NightDreamingState` (Plain-Int-Budgets ohne SQLite), `is_night_time(hour)` nur stundenbasiert ohne IANA-Zeitzone, `handle_dst_spring_forward` hartcodiert auf Stunde 2, `handle_dst_fall_back` liefert den String `"shared-night"` statt einer datumsbasierten `night_id`, `can_write_to_core` prüft nur Phase+Flag ohne Verlustgrenze/Quellenangaben/Rehydrierung. | Nicht übernehmen und nicht importieren. Die Zielstruktur (README §4) kennt kein `dreaming/engine.py`; die versionierten Module `idle.py`, `night.py`, `schedule.py`, `ranking.py`, `diary.py` werden neu angelegt. Die unversionierte Datei bleibt unangetastet (PE-11-1); ein Wiederverwendungs-Review gemäß README §1 wäre Voraussetzung für jede Übernahme einzelner Ideen. |
| `src/bloodclaw/dreaming/__init__.py` | Nur Docstring. | Wird im Zuge der versionierten Neuanlage ersetzt. |

## 5. Datei- und Änderungstabelle

| Pfad | Änderung | Verantwortung |
|---|---|---|
| `src/bloodclaw/storage/migrations.py` | MODIFY | Migration 14 als 14. Eintrag (Index 13) von `MIGRATIONS: list[str]` ergänzen (von `storage/worker.py` importiert); Anwendung ausschließlich über `apply_migrations` aus Phase 2 (je Version BEGIN IMMEDIATE + DDL + schema_version-Update in einem executescript, COMMIT, bei Fehler Rollback); keine `_MIGRATIONS`-Alternativen, keine `MIGRATION_x_SQL`-Register; `memory_preimages` nicht erneut anlegen. |
| `src/bloodclaw/storage/worker.py` | MODIFY | `SCHEMA_VERSION = 14` und Storage-Methoden für die vier neuen Dreaming-Tabellen sowie Lese-/Schreibzugriffe auf das vorhandene `memory_preimages` (`Storage.memory_preimage_insert`/`memory_preimage_get`, Phase 8); außerdem MODIFY gemäß PE-11-6: die explizite Ausschlussliste für `DREAMS.md` und `memory/dreaming/<phase>/` in `Storage.memory_index_replace` (pflegt `memory_fts` über Trigger). |
| `src/bloodclaw/dreaming/schedule.py` | ADD | IANA-Zeitzone, injizierbare Uhr, Nachtfenster-Berechnung, `night_id`, DST-Regeln (Frühjahrs-Lücke überspringen, Herbst-Folds teilen ID/Budget, kein Nachholen außerhalb des Fensters), CAS-gekoppelter Sweep-Start. |
| `src/bloodclaw/dreaming/idle.py` | ADD | Leerlauf-Erkennung, deterministischer modellfreier Work-Check, genau eine Unit pro Lauf, harte Limits, Staging + Commit-Gate, Checkpoints, idempotente Unit-IDs. |
| `src/bloodclaw/dreaming/ranking.py` | ADD | Ranking-Signale mit Masterplan-Gewichten, Deep-Gates, Herkunftsgate, Rehydrierung, Verlustgrenzen-Prüfung, Quellenangaben. |
| `src/bloodclaw/dreaming/night.py` | ADD | Light→REM→Deep-Orchestrierung, Chunking/Checkpoints, Preimage, Deep-Commit nach `MEMORY.md`, append-only-Fallback, Fensterende-Durchsetzung, Curator-/Backfill-Einbindung. |
| `src/bloodclaw/dreaming/diary.py` | ADD | `DREAMS.md`-Einträge je Sweep, Fallback-Eintrag bei fehlender Modellausgabe, Sicherstellung der Nicht-Indexierung. |
| `src/bloodclaw/skills/curator.py` | MODIFY (ADD-Owner Phase 8: `CuratorService`, AP-8.9) | Der Phase-8-`CuratorService` mit den vier kanonischen Basisfunktionen `record_usage`, `append_ledger`, `create_snapshot`, `restore_from_snapshot` bleibt unverändert kanonisch; Phase 11 erweitert dieselbe Datei um den planenden `CuratorRunner`, der den `CuratorService` kapselt und seine Basisfunktionen aufruft (PE-11-4): Curator-Läufe im Nachtfenster, 7-Tage-Intervall mit erstem Lauf nach vollem Intervall, `stale` nach 14 Tagen/`archived` nach 30 Tagen, Pin-/Cron-Referenz-Schutz, Skill Diet mit täglicher Berechtigungsprüfung und zweitem `Utility`-Prüfaufruf, opt-in-Konsolidierung, append-only Ledger, kein Hartlöschen und Session-Backfill. |
| `src/bloodclaw/memory/recall.py` (AP-8.3-Rebuild-Pfad) | MODIFY (PE-11-6) | Dieselbe explizite Ausschlussliste für `DREAMS.md` und `memory/dreaming/<phase>/` im initialen FTS-Rebuild aus dem Workspace (AP-8.3, `memory_fts`) und in der Evidenzsuche anwenden — keine zweite Indexquelle; die Liste wird mit der in `Storage.memory_index_replace` geteilten Definition geführt. |
| `src/bloodclaw/commands/registry.py` | MODIFY | `/dreaming status`, `/dreaming on\|off`, `/dreaming idle on\|off` (OWNER/ADMIN) und `/curator` (PE-11-8) mit i18n-Keys. |
| `src/bloodclaw/commands/dispatcher.py` | MODIFY | Neue Handler `DreamingCommandHandler` (`/dreaming status/on/off/idle on\|off`) und `CuratorCommandHandler` (`/curator`, lesend/Dry-Run plus autorisierte Aktionen) mit Rechteprüfung OWNER/ADMIN — kein zweiter Dispatch-Pfad. |
| `src/bloodclaw/config/loader.py`, `src/bloodclaw/config/schema.py`, `src/bloodclaw/config/validation.py` | MODIFY (ADD-Owner: `loader.py` Phase 2, `schema.py`/`validation.py` Phase 5) | Sektionen `dreaming.idle`, `dreaming.night`, `curator` gemäß DESIGN.md §13 mit Masterplan-Defaults; Fail-closed-Validierung. `skills.review_mode` wird hier nicht angelegt — es kommt aus Phase 10 und wird nur lesend genutzt. |
| `src/bloodclaw/i18n/locales/de.ftl` | MODIFY | Katalogschlüssel `cmd.dreaming`, `cmd.curator`, `dreaming.idle.*`, `dreaming.night.*` usw. |
| `src/bloodclaw/gateway/bootstrap.py` | MODIFY | Idle-Worker und Night-Scheduler in die Startsequenz nach Recovery einbinden (niedrigpriore Lane); Shutdown bricht Dreaming-Arbeit kontrolliert ab. |
| `tests/component/test_migration_14.py` | ADD | Migration 14: Upgrade/Interrupt/Wiederanlauf, zusammengesetzter Primärschlüssel (ein aktiver Sweep je Scope und `night_id`). |
| `tests/component/test_dreaming_schedule.py` | ADD | IANA/DST-Grenztests mit injizierter Uhr (Frühjahrs-Lücke, Herbst-Folds, verpasstes Fenster, Fensterende, Neustart). |
| `tests/component/test_idle.py` | ADD | Leerlauf-Erkennung, Work-Check ohne Modellaufruf, Limits, Staging/Commit-Gate, Preemption, idempotente Units. |
| `tests/component/test_ranking.py` | ADD | Gewichte, Gates, Herkunftsgate, Rehydrierung, Verlustgrenze, Quellenangaben. |
| `tests/component/test_night.py` | ADD | Light→REM→Deep, Preimage, Deep-Commit, Fallback, Fensterende, Neustart mitten in Deep. |
| `tests/component/test_diary.py` | ADD | Diary-Einträge, Fallback, Nicht-Indexierung. |
| `tests/component/test_curator.py` | ADD | Intervalle, Lifecycle-Übergänge, Pin-/Lock-Schutz, Skill Diet, Ledger, Backfill. |
| `tests/component/test_dreaming_commands.py` | ADD | `/dreaming`-Dispatch, Rechte (nur Owner/Admin), Config-Validierung. |
| `tests/integration/test_dreaming_e2e.py` | ADD | Idle- und Night-Läufe real verdrahtet (Provider gemockt, Uhr injiziert). |
| `tests/system/test_dreaming_e2e.py` | ADD | Request→Response über alle internen Grenzen inkl. DST-Fälle, Abbruch, Neustart mitten in Deep. |

Keine Datei wird gelöscht; die unversionierte `src/bloodclaw/dreaming/engine.py` bleibt unangetastet und wird nicht referenziert.

## 6. Datenmodelle und Schnittstellen

**Uhrenverband:** Persistente Nacht-/Lease-/Cursor-Zeitstempel verwenden `WallClock`/`SystemWallClock` aus Phase 3 (Unix UTC); `DreamClock` behandelt IANA-Zeitzone und `fold`, die monotonic `Clock` aus Phase 1 bleibt für kurze Turn-/Unit-Deadlines. Die injizierte Uhr wird an jeder dieser Grenzen ausdrücklich benannt.

Alle Signaturen sind Zielverträge ohne Stub-Rümpfe; jede produktive Funktion wird im selben oder einem ausdrücklich abhängigen Paket implementiert und über einen echten Eingang erreicht.

### 6.1 Verbindliche Konstanten aus dem Masterplan

```python
# dreaming/idle.py — harte Idle-Limits (first_build/README.md §7)
IDLE_MAX_UTILITY_CALLS_PER_UNIT = 2
IDLE_MAX_INPUT_TOKENS_PER_UNIT = 4000
IDLE_MAX_OUTPUT_TOKENS_PER_UNIT = 800
IDLE_SOFT_SECONDS_PER_UNIT = 30
IDLE_HARD_SECONDS_PER_UNIT = 60
IDLE_UNITS_PER_HOUR = 10
IDLE_UNITS_PER_DAY = 60
IDLE_TOKENS_PER_DAY = 50_000
IDLE_REVIEW_MODEL_CALLS_THRESHOLD = 10     # model_calls_since_review
IDLE_REVIEW_IDLE_SECONDS = 30
IDLE_MICRO_CARE_IDLE_SECONDS = 60
IDLE_MICRO_CARE_COOLDOWN_SECONDS = 300     # 5 Minuten
IDLE_RATE_LIMIT_PAUSE_SECONDS = 900        # 15 Minuten
IDLE_RATE_LIMIT_MAX_PAUSE_SECONDS = 3600   # gestaffelt bis 1 Stunde

# dreaming/ranking.py — Gewichte und Deep-Defaults (first_build/README.md §7)
WEIGHT_RELEVANCE = 0.30
WEIGHT_FREQUENCY = 0.24
WEIGHT_QUERY_DIVERSITY = 0.15
WEIGHT_RECENCY = 0.15
WEIGHT_CONSOLIDATION = 0.10
WEIGHT_CONCEPT_RICHNESS = 0.06
DEEP_MIN_SCORE = 0.60
DEEP_MIN_RECALL_COUNT = 3
DEEP_MIN_UNIQUE_QUERIES = 2
DEEP_MAX_ENTRY_LOSS_RATIO = 0.25
DEEP_BOOTSTRAP_BUDGET_CHARS = 2200

# dreaming/schedule.py — Nachtfenster (first_build/README.md §7)
NIGHT_WINDOW_START_DEFAULT = "03:00"
NIGHT_WINDOW_END_DEFAULT = "05:00"
NIGHT_MODEL_DEFAULT = "utility"

# skills/curator.py — Curator-Startwerte (DESIGN.md §8.5)
CURATOR_INTERVAL_DAYS = 7
CURATOR_STALE_AFTER_DAYS = 14
CURATOR_ARCHIVE_AFTER_DAYS = 30
SKILL_DIET_SIZE_BYTES = 12 * 1024          # SKILL.md > 12 KB und 1 Tag unverändert
```

`ModelRoute` (verwendet in 6.3/6.5/6.7) bezeichnet den Auflösungsvertrag aus `providers/router.py` (Phase 4: `Router.resolve(role) -> RouteResult` mit geordneter Fallback-Kette); `None` bedeutet: die Rolle ist nicht konfiguriert oder nicht verfügbar — in diesem Fall wird die Unit bzw. der betroffene Schritt übersprungen, niemals auf `Primary` eskaliert. `Clock` (verwendet in 6.3/6.4/6.5/6.6/6.7) ist das Protokoll `Clock`/`SystemClock` aus `core/turn.py` (Phase 1); `DreamClock` (6.2) ergänzt zeitzonenbehaftete `datetime`-Werte inkl. `fold` für die DST-Grenztests. **Alle Utility-Modellcalls dieser Phase** laufen über einen via `Router.for_turn(..., role='utility', owner_scope=..., trace_id=..., boot_id=..., max_tokens=..., reference=<unit_id/night_id des Laufs>)` erzeugten `BoundRouterAdapter` (Phase 4) per `.complete()` (One-shot-Completion, kein Streaming) mit der verbindlichen Loop-Kette `BoundRouterAdapter.complete` → aggregierende `execute_with_attribution` → `stream_with_attribution` → `HttpModelAdapter.stream` (Phase 4/5); direkter `BoundRouterAdapter.stream`-Aufruf ist nur für eigene Streaming-Oberflächen außerhalb von `run_turn` vorgesehen und wird hier nicht verwendet. Reserve/Reconcile/Attempt-Attribution laufen INNERHALB dieser Kette (pro Versuch `BudgetEnforcer.check_and_reserve(max_cost_usd, *, role, provider, model, max_tokens=None, reference=None, agent_alias=None, task_id=None, goal_id=None)` im BEGIN-IMMEDIATE-Protokoll mit eigener `reservation_id` → `HttpModelAdapter.stream` → Attempt-Zeile → `reconcile`/`reconcile_failed`; `reference` bleibt nicht eindeutig, Korrelation ohne Retry-Freigabe). Ein äußerer Router-Aufruf um `run_turn`/AgentCore oder um Idle-/Night-Läufe ist verboten (kein zweiter Loop, kein doppelter Modellaufruf) und durch `test_no_duplicate_model_call_around_turn` (Phase 4) sowie die in AP-11.8 ausdrücklich beschriebenen Negativtests abzusichern (PE-11-5: keine zweite Kostensumme).

### 6.2 `dreaming/schedule.py`

```python
class DreamClock(Protocol):
    def now(self) -> datetime: ...   # zeitzonenbehaftet; Tests injizieren feste Zeiten inkl. fold

class DreamingScheduleError(RuntimeError):
    """Codes: invalid_timezone, invalid_window, dst_gap_start, window_missed,
    sweep_already_active, outside_window."""

@dataclass(frozen=True)
class NightWindow:
    night_id: str            # lokales Datum des Fensterbeginns, YYYY-MM-DD
    timezone: str            # IANA-Name
    start_local: datetime    # Fensterbeginn in lokaler Zeit (fold-bewusst)
    end_local: datetime
    fold: int                # 0 oder 1 bei Herbst-Doppelstunde

class NightScheduler:
    def __init__(self, clock: DreamClock, timezone: str, scope: str,
                 window_start: str = NIGHT_WINDOW_START_DEFAULT,
                 window_end: str = NIGHT_WINDOW_END_DEFAULT,
                 store: NightPlanStore | None = None) -> None: ...
    def night_id_for(self, local_date: date) -> str:
        """Lokales Datum des Fensterbeginns als YYYY-MM-DD; beide Herbst-Folds
        liefern dieselbe night_id."""
    def next_window(self, after: datetime) -> NightWindow | None:
        """Nächstes Fenster nach `after`. Nicht existierende Frühjahrs-Startzeit
        (DST-Lücke) → Fenster wird übersprungen (None für diesen Tag, weiter
        zum nächsten Tag). Verpasste Fenster werden nicht außerhalb des
        Fensters nachgeholt."""
    def is_inside(self, window: NightWindow, moment: datetime) -> bool: ...
    def try_start_sweep(self, window: NightWindow, boot: BootIdentity,
                        epoch: int) -> bool:
        """CAS auf night_plan: genau ein aktiver Sweep je Scope und night_id
        (zusammengesetzter Primärschlüssel); beide Folds teilen Budget. False bei
        sweep_already_active."""
```

DST-Regeln (verbindlich, mit Grenztests in AP-11.2):
1. Frühjahr (nonexistente lokale Startzeit): Der Grenztest konfiguriert den Scheduler explizit mit `window_start="02:30"` in `Europe/Berlin` (Umstellungstag, letzte März-Woche); die lokale Startzeit 02:30 existiert an diesem Tag nicht → der Fensterbeginn wird für diesen Tag übersprungen (Tag-Überspringen erwartet, `dst_gap_start`); es gibt kein Nachholen um 03:30 oder außerhalb des Fensters.
2. Herbst (doppelte lokale Stunde): Beide Occurrences (fold=0 und fold=1) mapped auf dieselbe `night_id` (Datum des Fensterbeginns) und dasselbe Budget; `try_start_sweep` erlaubt insgesamt höchstens einen aktiven Sweep je Scope und `night_id`.
3. Verpasstes Fenster (Gateway war aus): kein Catch-up außerhalb des Fensters; das nächste reguläre Fenster läuft planmäßig.
4. Neustart mitten im Sweep: `night_plan.checkpoint` wird fortgesetzt, solange dasselbe Planungsfenster noch läuft und die `night_id` aktiv ist — **einschließlich des zweiten Herbst-Folds** (beide Folds teilen `night_id` und Budget); nach Fensterende wird abgebrochen. Ein späteres Fenster erfordert die Folgenacht mit neuer `night_id` — niemals Fortsetzung derselben `night_id` außerhalb ihres Planungsfensters (PE-11-3).

### 6.3 `dreaming/idle.py`

```python
class IdleUnitKind(StrEnum):
    SESSION_REVIEW = "session_review"
    MEMORY_MICRO_CARE = "memory_micro_care"
    SKILL_MICRO_CARE = "skill_micro_care"

class IdleUnitState(StrEnum):
    STAGED = "staged"; COMMITTED = "committed"
    DISCARDED = "discarded"; ABORTED = "aborted"

class IdleDreamingError(RuntimeError):
    """Codes: not_idle, no_work, budget_exhausted, cooldown_active,
    utility_unavailable, preempted, commit_gate_failed, unit_already_applied,
    night_window_active, higher_priority_job_running."""

@dataclass(frozen=True)
class WorkCandidate:
    kind: IdleUnitKind
    unit_id: str              # idempotent: <scope>:<kind>:<cursor_oder_befund>:<datum>
    input_refs: tuple[str, ...]

@dataclass(frozen=True)
class IdleLimits:
    max_utility_calls: int = IDLE_MAX_UTILITY_CALLS_PER_UNIT
    max_input_tokens: int = IDLE_MAX_INPUT_TOKENS_PER_UNIT
    max_output_tokens: int = IDLE_MAX_OUTPUT_TOKENS_PER_UNIT
    soft_seconds: int = IDLE_SOFT_SECONDS_PER_UNIT
    hard_seconds: int = IDLE_HARD_SECONDS_PER_UNIT

class IdleWorker:
    def __init__(self, router: StorageRouter, preemption: PreemptionSignal,
                 clock: Clock, limits: IdleLimits, budget: BudgetEnforcer,
                 utility_route: ModelRoute | None) -> None: ...
    def is_idle(self, now: float) -> bool:
        """Alle Bedingungen: kein aktiver Nutzer-Turn, keine Nutzernachricht in
        der Queue, keine wartende Freigabe, kein laufender Job höherer
        Priorität (Cron, Heartbeat, Standing Intent, Night Dreaming, Curator),
        kein aktives Nachtfenster."""
    def detect_work(self, now: float) -> WorkCandidate | None:
        """Deterministisch und modellfrei: Session-Review fällig bei
        model_calls_since_review >= 10 UND unreviewten Messages seit
        last_reviewed_seq UND >= 30 s Leerlauf; Mikropflege fällig bei
        >= 60 s Leerlauf UND abgelaufenem Cooldown UND vorhandenem
        Lint-/Größenbefund oder Nutzungstelemetrie. Sonst None."""
    async def run_once(self, now: float) -> IdleUnitState:
        """Genau EINE Unit: is_idle → detect_work (None → kein Modellaufruf,
        Cooldown läuft weiter) → Budgetprüfung → Staging mit Utility/Thinking
        Off (max. Limits) → Preemption-Checks vor jedem Aufruf → Commit-Gate
        (Epoch unverändert, kein Nutzer-Turn, Policy/Approval-Regeln) →
        atomarer Commit mit Cursor-/Budget-Fortschreibung in SQLite.
        Utility nicht verfügbar → Unit übersprungen, kein Primary-Fallback."""
```

Unit-Regeln (verbindlich): Session-Review prüft nur das unreviewte Delta der aktuellen/jüngsten interaktiven Session seit `last_reviewed_seq` (gekürzt auf das Zeichenbudget) und ändert höchstens eine Sache (Tagesnotiz, kleiner Core-Patch bei klarer Eigentümeraussage, oder kleiner Skill-Patch/Draft); Memory-Mikropflege genau ein kleiner Patch an einer Tagesnotiz/einem Core-Eintrag mit Preimage; Skill-Mikropflege genau ein kleiner Patch über `SkillVersionService` (Phase 8) an einem nicht gesperrten, kürzlich genutzten/erstellten Skill. Ausgeschlossen: Cron-, Heartbeat-, Hook-, Subagenten-, Memory- und Inkognito-Sessions sowie fehlgeschlagene Provider-/Prompt-Turns; keine Shell, keine Dateischreibzugriffe außerhalb der Lernwerkzeuge, keine Nachrichten, kein Netzwerk; Cursor erst nach erfolgreichem Commit fortschreiben.

### 6.4 `dreaming/ranking.py`

```python
@dataclass(frozen=True)
class RankingSignals:
    relevance: float          # durchschnittliche Abrufqualität
    frequency: float          # Anzahl gesammelter Kurzzeitsignale
    query_diversity: float    # verschiedene interaktive Recall-Anfragen
    recency: float            # zeitlich abklingende Frische
    consolidation: float      # Wiederkehr über mehrere Tage
    concept_richness: float   # Dichte der Konzept-Tags
    light_rem_bonus: float = 0.0

    def score(self) -> float:
        """Gewichtete Summe mit den Konstanten aus 6.1 plus abklingendem
        Light-/REM-Bonus."""

@dataclass(frozen=True)
class DeepGates:
    min_score: float = DEEP_MIN_SCORE
    min_recall_count: int = DEEP_MIN_RECALL_COUNT
    min_unique_queries: int = DEEP_MIN_UNIQUE_QUERIES
    max_entry_loss_ratio: float = DEEP_MAX_ENTRY_LOSS_RATIO
    bootstrap_budget_chars: int = DEEP_BOOTSTRAP_BUDGET_CHARS

class RankingError(RuntimeError):
    """Codes: origin_excluded, gate_not_met, rehydration_failed,
    loss_ratio_exceeded, budget_exceeded, missing_source_citation."""

class CandidateRanker:
    def __init__(self, gates: DeepGates, clock: Clock) -> None: ...
    def filter_origin(self, candidates: list[DreamCandidate]) -> list[DreamCandidate]:
        """Strukturelles Gate: origin 'untrusted' und 'system' werden VOR dem
        Konsolidierungs-Prompt entfernt (nicht nur Score-Abzug)."""
    def rehydrate(self, candidate: DreamCandidate) -> str | None:
        """Lädt den Kandidaten aus den Live-Tagesdateien neu; gelöschte/
        veraltete Snippets (Hash-Mismatch) → None (überspringen)."""
    def evaluate(self, candidate: DreamCandidate, current_core: str) -> bool:
        """Alle Gates müssen erfüllt sein: score, recall_count, unique_queries;
        Quellenangabe `Source: pfad#Lx-Ly` Pflicht; Verlustgrenze: die
        Promotion muss >= (1 - max_entry_loss_ratio) der bisherigen Einträge
        erhalten; Core-Budget (bootstrap_budget_chars) einhalten."""
```

### 6.5 `dreaming/night.py`

```python
class NightPhase(StrEnum):
    LIGHT = "light"; REM = "rem"; DEEP = "deep"

class NightSweepState(StrEnum):
    PLANNED = "planned"; RUNNING = "running"; COMPLETED = "completed"
    ABORTED = "aborted"; SKIPPED = "skipped"

class NightDreamingError(RuntimeError):
    """Codes: outside_window, sweep_already_active, preempted,
    preimage_failed, validation_failed, loss_ratio_exceeded,
    checkpoint_conflict, model_unavailable."""

class NightDreamingEngine:
    def __init__(self, router: StorageRouter, scheduler: NightScheduler,
                 preemption: PreemptionSignal, ranker: CandidateRanker,
                 diary: DreamDiary, curator: CuratorRunner,
                 clock: Clock, budget: BudgetEnforcer,
                 model_route: ModelRoute | None) -> None: ...
    async def run_sweep(self, window: NightWindow, boot: BootIdentity) -> NightSweepState:
        """Light (staget Kandidaten, schreibt nicht) → REM (reflektiert Themen,
        schreibt nicht) → Deep (rankt, gate, rehydriert, promotet nach
        MEMORY.md) → fällige Curator-Läufe → Session-Backfill → Diary.
        Gechunkt und checkpointed (night_plan.checkpoint); Preemption-Check
        vor jeder Chunk und vor jedem Commit; Fensterende → kontrollierter
        Abbruch mit Checkpoint (PE-11-3); Neustart setzt am Checkpoint fort."""
    def deep_commit(self, window: NightWindow, promotions: list[Promotion],
                    boot: BootIdentity, epoch: int) -> bool:
        """Vor jeder Änderung: Preimage des aktuellen MEMORY.md in
        memory_preimages (SQLite) sichern; Validierung über CandidateRanker
        (Verlustgrenze, Quellen, Budget); Commit nur bei unveränderter Epoch
        und innerhalb des Fensters. Bei Modell-/Validierungsfehler:
        append-only-Fallback mit sichtbarer Degradierung (diary + Ereignis)."""
```

Nur Deep schreibt dauerhaft in `MEMORY.md`; Light/REM schreiben optional `## Light Sleep`-/`## REM Sleep`-Blöcke ins Diary, niemals in den Core. Nur interaktive Sessions werden für Transkript-Ingestion berücksichtigt (Cron, Heartbeat, Subagenten, unbekannte Sessions bleiben draußen); bereits als Erinnerung markierter Kontext wird entfernt.

### 6.6 `dreaming/diary.py`

```python
class DreamDiary:
    def __init__(self, workspace_root: Path, clock: Clock) -> None: ...
    def append_night_entry(self, window: NightWindow, *,
                           light_summary: str | None, rem_summary: str | None,
                           deep_result: DeepResult | None) -> None:
        """Ein kurzer narrativer Eintrag je Sweep in DREAMS.md — auch wenn
        nichts promotet wurde. Fehlende Modellausgaben → lokaler
        Fallback-Eintrag mit sichtbarer Kennzeichnung. Fehlerhafte
        UTF-8-Dateien werden nicht verändert. DREAMS.md und Reports unter
        memory/dreaming/<phase>/YYYY-MM-DD.md werden nicht indexiert
        (Ausschlussliste PE-11-6)."""
```

### 6.7 `skills/curator.py`

```python
class CuratorRunner:
    """Planende Auswertung aus Phase 11. Kapselt den `CuratorService` aus
    Phase 8 (ADD-Owner `skills/curator.py`, AP-8.9): Die vier Basisfunktionen
    `record_usage`, `append_ledger`, `create_snapshot`, `restore_from_snapshot`
    bleiben kanonisch und werden von `CuratorRunner` aufgerufen, nicht neu
    implementiert (PE-11-4). `clock` ist das `Clock`-Protokoll aus
    `core/turn.py` (Phase 1)."""
    def __init__(self, router: StorageRouter, curator: CuratorService,
                 clock: Clock,
                 utility_route: ModelRoute | None,
                 interval_days: int = CURATOR_INTERVAL_DAYS) -> None: ...
    def due_runs(self, night_id: str, now: float) -> list[str]:
        """Fällige Läufe im Nachtfenster: Berechtigungsprüfung/Skill Diet
        täglich; übrige Curator-Läufe (Konsolidierung, Cleanup, Backfill) im
        7-Tage-Intervall; erster Lauf um ein volles Intervall verzögert."""
    async def run_due(self, night_id: str, boot: BootIdentity,
                      epoch: int) -> list[str]:
        """Nur agent-erstellte oder ausdrücklich adoptierte Skills; gepinnte
        Skills und per Cron referenzierte Skills werden nie automatisch
        stillgelegt; locked Skills werden nie geändert; kein automatisches
        Hartlöschen (Archiv nach .archive/, wiederherstellbar über
        `CuratorService.restore_from_snapshot`); jede Mutation ins append-only
        Ledger über `CuratorService.append_ledger` mit
        Akteur/Aktion/Evidenz/Vorher-Nachher-Hashes; Snapshots vor
        In-place-Änderungen über `CuratorService.create_snapshot`; Skill Diet:
        SKILL.md > 12 KB und 1 Tag unverändert → Aufteilung in
        SKILL.md + references/ mit zweitem Utility-Prüfaufruf auf Regelverlust
        (bei Fehlschlag bleibt der Skill unverändert); Konsolidierung nur
        opt-in mit Utility und vorherigem Bibliotheks-Snapshot."""
    def backfill_sessions(self, night_id: str, since_seq: int) -> int:
        """Verarbeitet interaktive Sessions, die Idle Dreaming nicht
        bearbeitet hat; gechunkt/checkpointed; gleiche Herkunftsregeln."""
```

### 6.8 Fehlercodes (stabil, Englisch)

`invalid_timezone`, `invalid_window`, `dst_gap_start`, `window_missed`, `sweep_already_active`, `outside_window`, `not_idle`, `no_work`, `budget_exhausted`, `cooldown_active`, `utility_unavailable`, `preempted`, `commit_gate_failed`, `unit_already_applied`, `night_window_active`, `higher_priority_job_running`, `origin_excluded`, `gate_not_met`, `rehydration_failed`, `loss_ratio_exceeded`, `missing_source_citation`, `preimage_failed`, `validation_failed`, `checkpoint_conflict`, `model_unavailable`, `curator_not_due`, `skill_locked`, `skill_pinned`.

## 7. SQLite-Schema und Migration

### 7.1 Gateway-Migration 14 (`gateway.sqlite`, Owner: `dreaming/`)

```sql
-- Version 14: Idle-/Night-State, Units, Kandidaten und Nachtplanung;
-- memory_preimages stammt aus Version 11 (Phase 8) und wird nur verwendet
CREATE TABLE IF NOT EXISTS idle_state (
    scope TEXT PRIMARY KEY,                  -- owner_agent
    last_reviewed_seq INTEGER NOT NULL DEFAULT 0,   -- messages.seq-Cursor
    model_calls_since_review INTEGER NOT NULL DEFAULT 0,
    cooldown_until REAL NOT NULL DEFAULT 0,
    paused_until REAL NOT NULL DEFAULT 0,
    window_started_at REAL NOT NULL DEFAULT 0,
    units_in_window INTEGER NOT NULL DEFAULT 0,
    tokens_today INTEGER NOT NULL DEFAULT 0,
    units_today INTEGER NOT NULL DEFAULT 0,
    day_utc TEXT NOT NULL DEFAULT '',
    last_unit_at REAL,
    last_unit_kind TEXT,
    revision INTEGER NOT NULL DEFAULT 0,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS idle_units (
    unit_id TEXT PRIMARY KEY,                -- idempotent (6.3)
    scope TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN
        ('session_review','memory_micro_care','skill_micro_care')),
    state TEXT NOT NULL CHECK (state IN
        ('staged','committed','discarded','aborted')),
    cursor_before TEXT NOT NULL,
    cursor_after TEXT,
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    generation_id TEXT NOT NULL,
    epoch INTEGER NOT NULL,
    error_code TEXT,
    created_at REAL NOT NULL,
    finished_at REAL
);
CREATE INDEX IF NOT EXISTS idx_idle_units_scope ON idle_units (scope, created_at);

CREATE TABLE IF NOT EXISTS night_plan (
    scope TEXT NOT NULL,
    night_id TEXT NOT NULL,                  -- lokales Datum des Fensterbeginns
    fold INTEGER NOT NULL DEFAULT 0 CHECK (fold IN (0,1)),
    timezone TEXT NOT NULL,
    window_start_local TEXT NOT NULL,        -- '03:00'
    window_end_local TEXT NOT NULL,          -- '05:00'
    state TEXT NOT NULL CHECK (state IN
        ('planned','running','completed','aborted','skipped')),
    phase TEXT CHECK (phase IS NULL OR phase IN
        ('light','rem','deep','curator','backfill','diary')),
    checkpoint TEXT,
    budget_tokens INTEGER NOT NULL DEFAULT 0,
    generation_id TEXT NOT NULL,
    epoch INTEGER NOT NULL,
    revision INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    PRIMARY KEY (scope, night_id)
);
-- fold ist Diagnosemetadatum. Auch abgeschlossene Nächte bleiben eindeutig.

CREATE TABLE IF NOT EXISTS dream_candidates (
    candidate_id TEXT PRIMARY KEY,
    night_id TEXT NOT NULL,
    scope TEXT NOT NULL,
    source_path TEXT NOT NULL,               -- z. B. memory/2026-12-27.md#L10-L14
    source_hash TEXT NOT NULL,
    origin TEXT NOT NULL CHECK (origin IN ('owner','agent','untrusted','system')),
    signals_json TEXT NOT NULL,
    score REAL NOT NULL,
    recall_count INTEGER NOT NULL,
    unique_queries INTEGER NOT NULL,
    state TEXT NOT NULL CHECK (state IN
        ('staged','promoted','merged','rejected','skipped')),
    rejection_reason TEXT,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_dream_candidates_night
    ON dream_candidates (scope, night_id, state);

-- memory_preimages einschließlich idx_memory_preimages_target und
-- idx_memory_preimages_night wurde bereits in Migration 11 (Phase 8) angelegt.
-- Deep schreibt dort mit trigger='night_deep' und der aktuellen night_id;
-- diese Migration legt die Tabelle nicht erneut an.
```

Designentscheidungen zur DDL: `idle_state.last_reviewed_seq` referenziert `messages.seq` als Review-Cursor; die Schwelle von 10 wird separat über `model_calls_since_review` gezählt (README §7) — keine Duplikation des Phase-10-Evidenz-Cursors (PE-10-7). Der Schlüssel `(scope, night_id)` gilt auch nach Abschluss. Jede Auswahl, Budgetbuchung und jeder Checkpoint verwendet beide Werte. Der Scheduler erhält seinen validierten Scope im Konstruktor. Start per INSERT mit gezieltem Konflikthandler. Nur ein unterbrochener Lauf darf innerhalb des Fensters per Revisionsvergleich mit demselben Budget fortsetzen. Bei Abschluss kein erneuter Start. `dream_candidates.origin` enthält die vier Herkünfte; das Herkunftsgate filtert `untrusted`/`system` vor der Konsolidierung im Code (zusätzlich zur CHECK-Liste, die nur die Wertedomäne sichert). Preimages liegen als voller Inhalt in der bereits in Phase 8 angelegten Tabelle `memory_preimages` (geschrieben über `Storage.memory_preimage_insert`/`memory_preimage_get` in `storage/worker.py`, Phase 8; fachlicher Aufrufer `MemoryStore`, README §5); Phase 11 ergänzt dort ausschließlich Deep-Sätze mit `trigger='night_deep'` und `night_id`. Alle `scope`-/`owner_scope`-Werte (z. B. `idle_state.scope`) werden ausschließlich über `PrincipalRegistry.make_owner_scope(owner, agent)` aus `gateway/identity.py` (Phase 2) erzeugt und mit `validate_owner_scope` geprüft — niemals eine f"{owner}:{agent}"-Verkettung (`invalid_owner_scope`).

### 7.2 Upgrade-, Interrupt- und Rollbackpfad

- **Upgrade:** Migration 14 baut auf v13 (Phase 10) auf; Probe an Kopie samt WAL mit Neustart, Zeilenzahl-/Stichprobenvergleich. Rein additiv (vier neue Tabellen und ein zusammengesetzter Primärschlüssel); `memory_preimages` und seine Indizes stammen bereits aus Phase 8. Eingetragen als 14. Eintrag (Index 13) von `MIGRATIONS: list[str]` in `src/bloodclaw/storage/migrations.py` (von `storage/worker.py` importiert); die Anwendung erfolgt ausschließlich über `apply_migrations` aus Phase 2: je Version BEGIN IMMEDIATE, DDL und schema_version-Update in einem executescript, COMMIT; bei Fehler Rollback auf die Ausgangsversion. Keine `_MIGRATIONS`-Alternativen, keine `MIGRATION_x_SQL`-Register.
- **Interrupt:** Transaktionale Migration über `apply_migrations` (Phase 2); `schema_version` erst nach Erfolg erhöht; Wiederanlauf setzt an erkannter Version fort. Ein Abbruch mitten im Anlegen des Primärschlüssels hinterlässt keine halb indizierte Tabelle (transaktional).
- **Rollback:** Keine automatische Rückmigration. Rückweg: Dreaming deaktivieren (`dreaming.idle.enabled=false`, `dreaming.night.enabled=false`), Schreibzugriffe stoppen, Bestand samt WAL sichern, letzte kompatible Version (v13) mit verifizierter Sicherung isoliert starten; neue Tabellen bleiben unangetastet liegen. Bereits promotete `MEMORY.md`-Änderungen werden nicht automatisch zurückgenommen — ihr Rückweg läuft über die gesicherten `memory_preimages` (manueller, diff-geprüfter Restore durch den Betreiber) und die Phase-8-Versionierung. Code-Rollback ohne Schemaänderung = Revert des PR.

## 8. Arbeitspakete

### AP-11.1 — Migration 14 und Dreaming-Stores

- **Voraussetzungen/Dateien:** Phasen 9/10 abgeschlossen; `src/bloodclaw/storage/migrations.py` (MODIFY: v14 eintragen), `tests/component/test_migration_14.py` (ADD).
- **Implementierungsschritte:** DDL aus Abschnitt 7.1 exakt als 14. Eintrag (Index 13) in `MIGRATIONS: list[str]` in `src/bloodclaw/storage/migrations.py` eintragen (von `storage/worker.py` importiert; keine `_MIGRATIONS`-Alternativen, keine `MIGRATION_x_SQL`-Register); die Anwendung erfolgt ausschließlich über `apply_migrations` aus Phase 2 (je Version BEGIN IMMEDIATE + DDL + schema_version-Update in einem executescript, COMMIT, bei Fehler Rollback). Store-Zugriffsklassen (`IdleStateStore`, `IdleUnitStore`, `NightPlanStore`, `CandidateStore`, `PreimageStore`) als kleine Klassen in den jeweiligen Owner-Modulen anlegen (Pfade aus Abschnitt 5), jedes SQL innerhalb `router.run_serial` auf demselben Storage-Worker/Thread wie Phase 2 (kein zweiter Writer-Thread).
- **Produktive Verdrahtung:** Eingang = Router-Start; Senke = die vier neuen Dreaming-Tabellen in `gateway.sqlite` sowie die vorhandene Tabelle `memory_preimages` aus Phase 8; alle folgenden APs arbeiten ausschließlich auf diesen Tabellen.
- **Fehlerbehandlung/Sicherheitsgrenzen:** `migration_failed:14` bei Fehlschlag; CHECK-Constraints sichern Wertedomänen; der zusammengesetzte Primärschlüssel erzwingt genau einen aktiven Sweep je Scope und `night_id` auf DB-Ebene.
- **Tests:** `tests/component/test_migration_14.py` (echte SQLite-Kopie v13): Upgrade, Interrupt+Wiederanlauf, Negativscript; Einfügen zweier aktiver `night_plan`-Zeilen mit gleicher `night_id` (fold 0 und 1) → die zweite wird vom Unique-Index abgelehnt; CHECK-Verletzungen bei `kind`/`state`/`origin` werden von SQLite abgelehnt; Preimage-Roundtrip (Inhalt + SHA-256). Zusätzlich nach Abschluss im ersten Fold den zweiten Fold ablehnen und für einen anderen Scope am selben Datum einen unabhängigen Lauf zulassen.
- **Akzeptanzkriterien:** `uv run --locked pytest -q tests/component/test_migration_14.py` grün; Migration an Kopie mit Neustart protokolliert.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_migration_14.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] `gateway diagnose` zeigt Schema-Version 14; Protokoll mit Revision/Umgebung/Soll/Ist |

### AP-11.2 — `dreaming/schedule.py` (IANA/DST/night_id mit injizierbarer Uhr)

- **Voraussetzungen/Dateien:** AP-11.1; `src/bloodclaw/dreaming/schedule.py` (ADD), `tests/component/test_dreaming_schedule.py` (ADD), `tests/support/fake_clock.py` (MODIFY: `DreamClock`-Implementierung mit setzbarem `datetime` inkl. `fold`).
- **Implementierungsschritte:** `DreamClock`, `NightWindow`, `NightScheduler` gemäß 6.2 implementieren; Zeitzonen über `zoneinfo.ZoneInfo` auflösen (ungültige IANA-Namen → `invalid_timezone` beim Start, fail closed); Fenstergrenzen als lokale Wanduhrzeiten mit `fold`-Auflösung; `try_start_sweep` als CAS-INSERT auf `night_plan` über den zusammengesetzten Primärschlüssel.
- **Produktive Verdrahtung:** Eingang = Cron-Jobart `night_dreaming` aus Phase 9 (Scheduler triggert, `NightScheduler` entscheidet Fenster/`night_id`/Start) und Gateway-Start; Senke = `night_plan`-Zeilen. Es gibt keine zweite Planung neben Cron (PE-11-2).
- **Fehlerbehandlung/Sicherheitsgrenzen:** `invalid_timezone`, `invalid_window`, `dst_gap_start`, `window_missed`, `sweep_already_active`, `outside_window`; bei unklarer Zeitzonenlage fail closed (kein Sweep).
- **Tests:** `tests/component/test_dreaming_schedule.py` mit injizierter Uhr — vollständige Grenztests: (a) normaler Tag: Fenster 03:00–05:00, `night_id` = Datum; (b) **DST-Gap-Test explizit**: Scheduler mit `window_start="02:30"` in `Europe/Berlin` konfiguriert (Umstellungstag, letzte März-Woche) — die nonexistente lokale Startzeit 02:30 → **Tag-Überspringen erwarten**: kein Sweep für diesen Tag (`dst_gap_start`), kein Nachholen um 03:30 oder außerhalb des Fensters, nächstes Fenster am Folgetag planmäßig; (c) Herbst-Umstellung (letzte Oktober-Woche): fold=0 und fold=1 liefern dieselbe `night_id`; `try_start_sweep` für fold=0 erfolgreich, fold=1 → `sweep_already_active`; Budget wird geteilt; (d) verpasstes Fenster (Gateway aus 03:00–05:00) → um 06:00 kein Sweep (`window_missed`), nächstes Fenster am Folgetag planmäßig; (e) `is_inside` an den Grenzen 03:00:00 (inside) und 05:00:00 (outside); (f) ungültige Zeitzone → `invalid_timezone`; (g) Neustart innerhalb **desselben Planungsfensters** (einschließlich zweitem Herbst-Fold) mit bestehendem Checkpoint → Fortsetzung am Checkpoint derselben `night_id` (Folds teilen ID und Budget); (h) **Negativtest PE-11-3**: Fortsetzung derselben `night_id` in einem **späteren Fenster** (z. B. Folgetag nach Fensterende) → abgelehnt; zulässig ist ausschließlich die Folgenacht mit neuer `night_id`.
- **Akzeptanzkriterien:** BUILD_PLAN.md-Etappe-11-Abnahme „Mit injizierter Uhr eine fehlende Frühjahrsstunde, doppelte Herbststunde … simulieren. Höchstens ein Nachtbudget verbrauchen“ als Tests nachgewiesen; `uv run --locked pytest -q tests/component/test_dreaming_schedule.py` grün.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_dreaming_schedule.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] `/dreaming status` zeigt nächste Nacht mit `night_id` und Fenster in lokaler Zeit; Protokoll mit injizierter Uhr |

### AP-11.3 — `dreaming/idle.py` (Leerlauf, Work-Check, eine Unit, Limits, Commit-Gate)

- **Voraussetzungen/Dateien:** AP-11.1, AP-11.2; Phase-8-Werkzeuge gemäß `phase-08-memory-history-skills.md` (`MemoryEngine.memory_add`/`memory_patch`, `MemoryStore`, `SkillVersionService`, `SkillDraftService`) und Phase-10-Adapter gemäß `phase-10-evidence-learning.md` Abschnitt 6.4; `src/bloodclaw/dreaming/idle.py` (ADD), `tests/component/test_idle.py` (ADD).
- **Implementierungsschritte:** `IdleUnitKind`, `IdleUnitState`, `WorkCandidate`, `IdleLimits`, `IdleWorker` gemäß 6.3 implementieren. `is_idle` prüft alle Bedingungen aus 6.3 gegen die echten Gateway-Zustände (Turn-aktiv, Queue, offene Freigaben aus Phase 3/6, laufende Jobs höherer Priorität aus Phase 9, Nachtfenster aus AP-11.2). `detect_work` ist rein lesend und modellfrei (zählt unreviewte Messages seit `last_reviewed_seq`, `model_calls_since_review`, Lint-/Größenbefunde, Telemetrie). `run_once` führt genau eine Unit aus: Staging-Buffer, Utility-Aufrufe mit Thinking `Off` und harten Limits, Preemption-Check vor jedem Aufruf und vor dem Commit, Commit-Gate (Epoch unverändert, kein Nutzer-Turn, Policy-/Approval-Regeln, `locked`-Skills respektiert), atomarer Commit mit Cursor-/Budget-Fortschreibung; idempotente `unit_id` verhindert Doppelanwendung (`unit_already_applied`).
- **Produktive Verdrahtung:** Eingang = Gateway-Idle-Lane (bootstrap, AP-11.8) und Nutzeraktivität über `PreemptionSignal`; Senke = Phase-8-Schreibpfade (Tagesnotiz/Core-Patch/Skill-Patch) über die Phase-10-Adapter mit deren Commit-Gate sowie `idle_state`/`idle_units`. Idle-Arbeit läuft in eigener niedrigpriorer Lane und beansprucht keine Provider-Slots für Nutzer-Turns.
- **Fehlerbehandlung/Sicherheitsgrenzen:** `not_idle`, `no_work`, `budget_exhausted`, `cooldown_active`, `utility_unavailable`, `preempted`, `commit_gate_failed`, `unit_already_applied`, `night_window_active`, `higher_priority_job_running`; ohne Arbeit oder Budget **kein Modellaufruf**; `Utility` fehlt → Unit übersprungen, kein Primary-Fallback, kein `Uncensored`; Rate-Limit/Providerfehler pausieren 15 min, gestaffelt bis 1 h; Tages-/Stundenlimits in SQLite geführt, bei Erschöpfung Pause bis zum nächsten Fenster; keine Locks über Modellaufrufe.
- **Tests:** `tests/component/test_idle.py`: ohne neue Arbeit → `run_once` macht null Modellaufrufe (Mock-Zähler) und setzt Cooldown; Review erst ab 10 Modellaufrufen + 30 s Leerlauf fällig; Mikropflege erst nach 60 s + Cooldown; genau eine Unit pro Lauf (zweiter Aufruf direkt danach → `cooldown_active`/`no_work`); Unit mit 3 Utility-Aufrufen wird am Limit gestoppt (max. 2); Token-Limit 4000/800 erzwungen; 30 s weich/60 s hart mit injizierter Uhr; Nutzeraktivität mitten im Utility-Aufruf → kooperativer Abbruch, Staging verworfen, Cursor unverändert, Unit `aborted`; nicht abbrechbarer Aufruf → Ergebnis am Commit-Gate verworfen; Epoch geändert vor Commit → `commit_gate_failed`, nichts geschrieben; `Utility` nicht konfiguriert → Unit übersprungen, null Aufrufe, kein Primary-Aufruf; doppelte `unit_id` → `unit_already_applied`; Tageslimit 60 Units/50.000 Tokens und 10 Units/h erzwungen; Neustart nach Absturz → nur uncommittete Unit verworfen, Checkpoints erhalten.
- **Akzeptanzkriterien:** BUILD_PLAN.md-Etappe-11-Abnahme „Ohne neue Arbeit null Idle-Modellaufrufe“ und DESIGN.md §14 (Idle läuft nur bei echtem Leerlauf, genau eine Mikroarbeit, strikt budgetiert, sofort unterbrechbar, uncommittete Ergebnisse verworfen) als Tests nachgewiesen; `uv run --locked pytest -q tests/component/test_idle.py` grün.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_idle.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] TUI-Dreaming-Ansicht zeigt letzte Unit, Budget und nächsten Cooldown; eine Nutzernachricht unterbricht sichtbaren Idle-Lauf; Protokoll mit Renderer-Evidenz |

### AP-11.4 — `dreaming/ranking.py` (Signale, Gates, Herkunft, Rehydrierung)

- **Voraussetzungen/Dateien:** AP-11.1; Phase-8-`recall_events` (Migration 11) und Tagesdateien über `MemoryStore` gemäß `phase-08-memory-history-skills.md`; `src/bloodclaw/dreaming/ranking.py` (ADD), `tests/component/test_ranking.py` (ADD).
- **Implementierungsschritte:** `RankingSignals` (mit `score()` nach den Gewichten aus 6.1), `DeepGates`, `CandidateRanker` gemäß 6.4 implementieren. Signale werden aus `recall_events` (Entry-/Scope-/Query-Hash, Retention 90 Tage, Inkognito ausgeschlossen) und Kurzzeitsignalen abgeleitet — niemals aus Rohqueries.
- **Produktive Verdrahtung:** Eingang = Light-/REM-Staging aus AP-11.5 und `recall_events`; Senke = bewertete `dream_candidates`-Zeilen und die Deep-Gate-Entscheidung in AP-11.5.
- **Fehlerbehandlung/Sicherheitsgrenzen:** `origin_excluded`, `gate_not_met`, `rehydration_failed`, `loss_ratio_exceeded`, `missing_source_citation`, `budget_exceeded`; `untrusted`/`system` strukturell vor dem Prompt entfernt; Rehydrierung aus Live-Dateien mit Hash-Vergleich; keine Promotion ohne Quellenangabe.
- **Tests:** `tests/component/test_ranking.py`: Score-Berechnung mit bekannten Signalen exakt nach Gewichten (0,30/0,24/0,15/0,15/0,10/0,06) plus Bonus; Kandidat mit score 0,59 → `gate_not_met`, mit 0,60 und recall_count 3 und unique_queries 2 → passiert; recall_count 2 → Gate verletzt; `untrusted`- und `system`-Kandidaten werden aus der Prompt-Eingabe entfernt (Structural-Test auf der Prompt-Zusammenstellung); Rehydrierung bei geänderter Tagesdatei (Hash-Mismatch) → übersprungen; Promotion, die >25 % der bisherigen Einträge verlieren würde → `loss_ratio_exceeded`; Promotion ohne `Source:`-Angabe → `missing_source_citation`; Core-Budget 2200 Zeichen überschritten → `budget_exceeded`.
- **Akzeptanzkriterien:** `uv run --locked pytest -q tests/component/test_ranking.py` grün; Masterplan-Defaults nachweislich als Konstanten verwendet (Test gegen die Konstanten aus 6.1).
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_ranking.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] Dreaming-Ansicht zeigt Kandidaten mit Score und Ablehnungsgrund; Protokoll |

### AP-11.5 — `dreaming/night.py` (Light→REM→Deep, Preimage, Deep-Commit)

- **Voraussetzungen/Dateien:** AP-11.2–11.4; `src/bloodclaw/dreaming/night.py` (ADD), `tests/component/test_night.py` (ADD).
- **Implementierungsschritte:** `NightPhase`, `NightSweepState`, `NightDreamingEngine` gemäß 6.5 implementieren. Light staget Kandidaten aus Recall-State/Tagesnotizen/Transkripten (dedupliziert, nur interaktive Sessions); REM reflektiert Themen und erzeugt Verstärkungssignale; Deep rankt über `CandidateRanker`, filtert Herkunft, rehydriert und lässt einen toolfreien Completion-Lauf (Utility, Thinking gemäß Config) Änderungen gegen das aktuelle `MEMORY.md` vorschlagen; `deep_commit` sichert vor jeder Änderung ein Preimage in `memory_preimages`, validiert Verlustgrenze/Quellen/Budget und committed nur bei unveränderter Epoch innerhalb des Fensters. Chunking mit `night_plan.checkpoint` nach jeder Phase und jedem Chunk.
- **Produktive Verdrahtung:** Eingang = `NightScheduler.try_start_sweep` (AP-11.2) getriggert durch die Cron-Jobart `night_dreaming`; Senke = `MEMORY.md` über den Phase-8-Schreibpfad (mit dessen Versionsmechanismus), `dream_candidates`, `memory_preimages`, `night_plan`, Diary (AP-11.6), Curator/Backfill (AP-11.7). Night verdrängt Idle (`night_window_active`).
- **Fehlerbehandlung/Sicherheitsgrenzen:** `outside_window`, `sweep_already_active`, `preempted`, `preimage_failed`, `validation_failed`, `loss_ratio_exceeded`, `checkpoint_conflict`, `model_unavailable`; bei Modell-/Validierungsfehler append-only-Fallback mit sichtbarer Degradierung (Diary-Eintrag + JSONL-Ereignis), kein stiller Verlust; Preimage-Pflicht vor jeder Änderung (bei fehlender Sicherung keine destruktive Änderung); Fensterende → kontrollierter Abbruch mit Checkpoint (PE-11-3); Nutzerarbeit bricht sofort ab (Preemption), späte Ergebnisse werden verworfen.
- **Tests:** `tests/component/test_night.py`: Light/REM schreiben nachweislich nicht in `MEMORY.md` (Datei-Hash unverändert); Deep promotet nur gate-erfüllte Kandidaten mit Quellenangabe; Preimage liegt vor der Änderung in `memory_preimages` und entspricht exakt dem vorherigen Inhalt (SHA-256); Verlustgrenzen-Verletzung → `loss_ratio_exceeded`, `MEMORY.md` unverändert; Modellfehler in Deep → append-only-Fallback mit Diary-Markierung, kein Datenverlust; Nutzeraktivität mitten in Deep → Abbruch, kein Commit, Checkpoint erhalten; Neustart mitten in Deep mit injizierter Uhr innerhalb des Fensters → Fortsetzung am Checkpoint, höchstens ein Nachtbudget (Budgetzähler nicht doppelt belastet); Sweep über Fensterende hinweg → Abbruch am Fensterende (`outside_window`), keine Fortsetzung außerhalb; zweiter Sweep-Start für dieselbe `night_id` → `sweep_already_active`.
- **Akzeptanzkriterien:** BUILD_PLAN.md-Etappe-11-Abnahme „Neustart mitten in Deep simulieren. Höchstens ein Nachtbudget verbrauchen“ sowie DESIGN.md §14 (Night läuft Light→REM→Deep, schreibt dauerhaft nur über Deep, sichert Preimages, respektiert Schwellen/Herkunfts-Gate/Verlustgrenze/Bootstrap-Budget/Quellenangaben) als Tests nachgewiesen; `uv run --locked pytest -q tests/component/test_night.py` grün.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_night.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] Dreaming-Ansicht zeigt Phasenverlauf, Promotion-Entscheidungen und Ablehnungsgründe einer simulierten Nacht; Protokoll |

### AP-11.6 — `dreaming/diary.py` und Index-Ausschluss

- **Voraussetzungen/Dateien:** AP-11.5; `src/bloodclaw/dreaming/diary.py` (ADD), `src/bloodclaw/storage/worker.py` (MODIFY gemäß PE-11-6: Ausschlussliste in `Storage.memory_index_replace`, pflegt `memory_fts` über Trigger) und `src/bloodclaw/memory/recall.py` (MODIFY gemäß PE-11-6: dieselbe Liste im AP-8.3-Rebuild-Pfad und in der Evidenzsuche), `tests/component/test_diary.py` (ADD).
- **Implementierungsschritte:** `DreamDiary` gemäß 6.6 implementieren; Einträge werden mit restriktiven Rechten (`0700` für fehlende Verzeichnisse) angelegt; die Ausschlussliste für `DREAMS.md` und `memory/dreaming/<phase>/` wird als eine explizite, testbare Liste geführt und in `Storage.memory_index_replace` (`memory_fts`) sowie im initialen FTS-Rebuild aus dem Workspace (AP-8.3, `memory/recall.py`) und in der Evidenzsuche angewendet — keine zweite Indexquelle.
- **Produktive Verdrahtung:** Eingang = `NightDreamingEngine.run_sweep` am Ende jedes Sweeps; Senke = `DREAMS.md` im Workspace sowie die Index-Ausschlussliste. Das Diary ist ausschließlich Schreibsicht für Menschen — es wird nie als Promotions- oder Suchquelle gelesen.
- **Fehlerbehandlung/Sicherheitsgrenzen:** fehlende Modellausgabe → lokaler Fallback-Eintrag mit sichtbarer Kennzeichnung; fehlerhafte UTF-8-Dateien werden nicht verändert; Schreibfehler werden als JSONL-Ereignis protokolliert und brechen den Sweep nicht.
- **Tests:** `tests/component/test_diary.py`: Eintrag erscheint auch bei leerem Deep-Ergebnis; Fallback-Eintrag bei fehlender Modellausgabe ist sichtbar gekennzeichnet; nach dem Index-Neuaufbau liefert die FTS-Suche über `DREAMS.md`-Inhalt und `memory/dreaming/`-Reports null Treffer (Negativtest gegen echte SQLite-FTS aus Phase 2/8); `DREAMS.md` taucht nicht in der Evidenzsuche/Bootstrap auf; utf-8-korrupte Bestandsdatei bleibt byte-identisch.
- **Akzeptanzkriterien:** BUILD_PLAN.md-Etappe-11-Abnahme „Tagebuch … gelangt nie automatisch in den Core“ und README §5 („DREAMS.md ist nur Diary“) als Tests nachgewiesen; `uv run --locked pytest -q tests/component/test_diary.py` grün.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_diary.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] `DREAMS.md` ist in der Workspace-Ansicht lesbar, aber in Suche/Session Search nicht auffindbar; Protokoll |

### AP-11.7 — `skills/curator.py` (Curator, Skill Diet, Backfill im Nachtfenster)

- **Voraussetzungen/Dateien:** AP-11.5; Phase 8 gemäß deren Definition of Done mit `CuratorService` (AP-8.9), `SkillEngine`, `SkillVersionService`, `SkillDraftService` und `skill_meta`-Telemetrie; `src/bloodclaw/skills/curator.py` (MODIFY: ADD-Owner Phase 8, vorhandene `CuratorService`-Grundlagen erweitern), `tests/component/test_curator.py` (ADD).
- **Implementierungsschritte:** `CuratorRunner` gemäß 6.7 implementieren — er **kapselt den Phase-8-`CuratorService`** und ruft dessen vier kanonische Basisfunktionen (`record_usage`, `append_ledger`, `create_snapshot`, `restore_from_snapshot`), statt sie zu duplizieren: `due_runs` bestimmt fällige Läufe (Skill-Diet-Berechtigungsprüfung täglich im Nachtfenster; Konsolidierung/Cleanup/Backfill im 7-Tage-Intervall; erster Lauf um volles Intervall verzögert); `run_due` führt nur agent-erstellte/adoptierte Skills, respektiert `pinned`/`locked` und Cron-Referenzen, archiviert statt zu löschen (`.archive/`, Wiederherstellung über `CuratorService.restore_from_snapshot`), schreibt jede Mutation über `CuratorService.append_ledger` ins append-only Ledger (Akteur/Aktion/Evidenz/Vorher-Nachher-Hashes), sichert Snapshots über `CuratorService.create_snapshot` und führt Skill Diet mit zweitem Utility-Prüfaufruf auf Regelverlust durch; `backfill_sessions` verarbeitet nicht reviewte interaktive Sessions gechunkt mit Checkpoint.
- **Produktive Verdrahtung:** Eingang = `NightDreamingEngine.run_sweep` nach Deep; Senke = Skill-Dateien/`.archive/` über `SkillVersionService`, Curator-Ledger über `CuratorService.append_ledger` (Phase 8), `night_plan.checkpoint`. Kein Curator-Lauf im Idle Dreaming und keiner während aktiver Nutzerarbeit; bei Unterbrechung Checkpoint und Fortsetzung in der nächsten Nacht.
- **Fehlerbehandlung/Sicherheitsgrenzen:** `curator_not_due`, `skill_locked`, `skill_pinned`; handgeschriebene, gebündelte, Hub-/Third-Party- und projektlokale Skills bleiben unangetastet; LLM-Konsolidierung nur opt-in (Default aus) mit vorherigem Bibliotheks-Snapshot und selbst rückrollbarem Rollback; Einzel-Rollback schlägt bei fehlender Sicherung fehl (fail closed); Skill-Diet-Fehlschlag lässt den Skill unverändert.
- **Tests:** `tests/component/test_curator.py`: erster Lauf erst nach vollem Intervall fällig; `active→stale` nach 14 Tagen ohne Nutzung, `stale→archived` nach 30 Tagen; nie genutzte Skills mit Schonfrist bis Tag 14; gepinnter Skill und per Cron referenzierter Skill werden nie stillgelegt; `locked`-Skill unverändert; handgeschriebener Skill unangetastet; Archivierung verschiebt vollständig nach `.archive/` und ist wiederherstellbar; kein Hartlöschen; Ledger-Eintrag je Mutation mit Hashes; Skill Diet bei >12 KB und 1 Tag unverändert mit zweitem Prüfaufruf — injizierter Regelverlust → Skill bleibt unverändert; Backfill verarbeitet nur interaktive Sessions und checkpointed bei Abbruch.
- **Akzeptanzkriterien:** DESIGN.md §8.5/§14 (Curator pflegt nur agent-erstellte/adoptierte Skills, archiviert wiederherstellbar, löscht nie automatisch, protokolliert im Ledger) als Tests nachgewiesen; `uv run --locked pytest -q tests/component/test_curator.py` grün.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_curator.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] Curator-Ansicht zeigt Nutzungsmetriken, `stale`/`archived`, Ledger und Dry-Run; Protokoll mit Renderer-Evidenz |

### AP-11.8 — Befehle, Config, Bootstrap-Verdrahtung und End-to-End

**Zusätzliche Abnahme** — Der übergreifende Abbruch- und Lernnachweis schließt aktive Sessions, Idle und Nachtfenster ein. [Vertrag L](coverage.md#l--geschlossener-lernzyklus).

- **Voraussetzungen/Dateien:** AP-11.1–11.7; `src/bloodclaw/commands/registry.py` (MODIFY), `src/bloodclaw/commands/dispatcher.py` (MODIFY: neue Handler `DreamingCommandHandler`, `CuratorCommandHandler`), `src/bloodclaw/config/loader.py`, `src/bloodclaw/config/schema.py`, `src/bloodclaw/config/validation.py` (MODIFY — ADD-Owner: `loader.py` Phase 2, `schema.py`/`validation.py` Phase 5), `src/bloodclaw/i18n/locales/de.ftl` (MODIFY), `src/bloodclaw/gateway/bootstrap.py` (MODIFY), `tests/component/test_dreaming_commands.py`, `tests/integration/test_dreaming_e2e.py`, `tests/system/test_dreaming_e2e.py` (ADD).
- **Implementierungsschritte:** Registriere `/dreaming status` (READ), `/dreaming on|off` und `/dreaming idle on|off` (OWNER/ADMIN gemäß DESIGN.md §12/COMMANDS.md) sowie **`/curator`** (gehört verbindlich zu dieser Phase, PE-11-8; lesende Status-/Dry-Run-Ansichten und autorisierte Curator-Aktionen über den `CuratorRunner`, OWNER/ADMIN) mit i18n-Keys und den Handlern `DreamingCommandHandler`/`CuratorCommandHandler` in `commands/dispatcher.py`; Config-Sektionen `dreaming.idle` (`enabled`, Leerlaufschwellen, Review-Schwelle 10 Aufrufe/30 s, Cooldown 5 min, Units/h 10, Tagesbudget 60 Units/50.000 Tokens, Zeitlimits 30 s weich/60 s hart, Modell `utility`, Thinking `off`), `dreaming.night` (`enabled`, IANA-Zeitzone, Fenster 03:00–05:00, Modell `utility` als Default gemäß README §7/PE-11-7, Schwellen aus 6.1, Verlustquote 0,25, Backfill, Diary/Reports, night_id/DST-Verhalten), `curator` (`enabled`, Intervall 7 Tage, `stale_after_days` 14, `archive_after_days` 30, `consolidate` Default aus) — alle mit Fail-closed-Validierung; `skills.review_mode` wird hier **nicht** angelegt, sondern aus Phase 10 nur lesend genutzt; Bootstrap bindet Idle-Worker (niedrigpriore Lane) und Night-Scheduler nach Recovery ein und prüft davor die Schutzregister-Grenze: bei vorhandenem `gateway.sqlite` und fehlender `protection/revocations.sqlite` blockiert `revocation_store_missing` den Start — niemals still einen leeren Schutzstand erzeugen (PE-11-9); Shutdown bricht Dreaming-Arbeit kontrolliert ab und verwirft uncommittete Units.
- **Produktive Verdrahtung:** Echter Eingang = Slash-Befehl und Cron-Trigger; Senke = die Dreaming-Stores und Phase-8-Schreibpfade. Der komplette Pfad „Nachtfenster → Sweep → Deep-Promotion mit Preimage → Diary → Statusanzeige“ sowie „Leerlauf → eine Unit → Commit → Statusanzeige“ ist ohne Mock an internen Grenzen durchlaufbar (Provider gemockt, Uhr injiziert).
- **Fehlerbehandlung/Sicherheitsgrenzen:** unbeaufsichtigte Dreaming-Läufe erteilen sich keine Freigaben; `memory.write_approval`/`skills.write_approval` gelten unverändert (je `skills.review_mode` aus Phase 10 — dort eingeführt und verdrahtet, Phase 11 nutzt es nur lesend — entstehen im Modus `propose` Drafts); fehlende Ausgabeverzeichnisse werden mit `0700` angelegt; Dreaming blockiert keine Dialoge; bei fehlender `protection/revocations.sqlite` (vorhandener Gateway-Bestand) blockiert `revocation_store_missing` den Start fail closed (PE-11-9).
- **Tests:** `tests/component/test_dreaming_commands.py`: Dispatch und Rechte (Nicht-Owner → lokale Ablehnung ohne Modellaufruf); `/dreaming status` zeigt beide Stufen; `/curator` Dispatch und Rechte (OWNER/ADMIN, Nicht-Owner → lokale Ablehnung); Config mit ungültiger Zeitzone oder ungültigen Schwellen blockiert den Start. `tests/integration/test_dreaming_e2e.py`: Idle-Lauf von Leerlauf bis committeter Mikroänderung; Night-Lauf von Fensterstart bis Diary-Eintrag. `tests/system/test_dreaming_e2e.py`: (a) vollständige Nacht mit injizierter Uhr inkl. Deep-Promotion und Preimage, (b) Frühjahrs-Lücke (explizit `window_start="02:30"` in `Europe/Berlin` → Tag-Überspringen) und Herbst-Fold aus AP-11.2 als Systemfälle (höchstens ein Sweep, ein Budget), (c) Neustart mitten in Deep → Fortsetzung am Checkpoint innerhalb desselben Planungsfensters inkl. zweitem Herbst-Fold; Fortsetzung derselben `night_id` in einem späteren Fenster abgelehnt, stattdessen Folgenacht mit neuer `night_id` (PE-11-3), (d) Nutzeraktivität während Night → sofortiger Abbruch, Dialog antwortet ohne Wartezeit, (e) fremde/`system`-Inhalte und `DREAMS.md` gelangen nie in den Core oder Index, (f) Neustart mit vorhandenem `gateway.sqlite` und fehlender `protection/revocations.sqlite` → Start blockiert mit `revocation_store_missing`, kein Dreaming-Lauf (PE-11-9), (g) **Negativtest Doppelmodellauf:** `test_no_duplicate_model_call_around_turn` (Phase 4) bleibt grün; für Idle-/Night-Läufe gilt ausdrücklich: genau ein Modellaufruf je Unit/Schritt über den `BoundRouterAdapter` aus `Router.for_turn(...)`, ein äußerer `execute_with_attribution`-Zusatzaufruf lässt den Test fehlschlagen.
- **Akzeptanzkriterien:** Vollständige BUILD_PLAN.md-Etappe-11-Abnahme als Systemtests nachgewiesen; `uv run --locked pytest -q tests/component/test_dreaming_commands.py tests/integration/test_dreaming_e2e.py tests/system/test_dreaming_e2e.py` grün.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_dreaming_commands.py tests/integration/test_dreaming_e2e.py tests/system/test_dreaming_e2e.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] Alle Matrixzeilen aus Abschnitt 11 mit Revision, Umgebung, Aktion, Soll/Ist protokolliert |

## 9. End-to-End-Abläufe

1. **Idle-Hauptpfad:** Gateway ist im Leerlauf (kein Turn, keine Queue, keine Freigabe, kein höherpriorer Job, kein Nachtfenster) → `IdleWorker.is_idle` true → `detect_work` findet ≥10 Modellaufrufe seit `last_reviewed_seq` plus unreviewte Messages und ≥30 s Leerlauf → genau eine Session-Review-Unit im Staging mit `Utility`/Thinking `Off` (max. 2 Aufrufe, 4000/800 Tokens, 30 s weich/60 s hart) → Preemption-Checks bestanden → Commit-Gate bestanden → eine kleine Änderung über die Phase-10-Adapter/Phase-8-Pfade → atomarer Commit: Cursor `last_reviewed_seq` fortgeschrieben, Budgetzähler erhöht, `idle_units`-Zeile `committed` → Anzeige in der Dreaming-Ansicht.
2. **Idle ohne Arbeit:** `detect_work` liefert `None` (oder Budget erschöpft/Cooldown aktiv) → **kein Modellaufruf**, Cooldown-Zähler laufen weiter, Unit wird nicht angelegt; Zählerstand in `idle_state` belegt den Nicht-Lauf.
3. **Idle-Abbruch:** Nutzer sendet eine Nachricht während des Utility-Aufrufs → `notify_user_activity` (epoch+1) → kooperativer Cancel des Aufrufs (sofern der Adapter Abbruch unterstützt) → Staging verworfen, Cursor unverändert, `idle_units`-Zeile `aborted`; der Nutzer-Turn antwortet ohne Wartezeit. Bei nicht abbrechbarem Aufruf wird das späte Ergebnis am Commit-Gate verworfen.
4. **Night-Hauptpfad:** Cron-Jobart `night_dreaming` triggert → `NightScheduler.next_window` liefert Fenster mit `night_id` → `try_start_sweep` per CAS (zusammengesetzter Primärschlüssel) → Light staget Kandidaten (schreibt nicht in `MEMORY.md`) → REM reflektiert (schreibt nicht) → Deep filtert Herkunft, prüft Gates, rehydriert aus Live-Dateien, toolfreier Completion-Lauf schlägt Promotions vor → `deep_commit`: Preimage in `memory_preimages`, Validierung (Verlustgrenze ≤25 %, Quellenangaben, Budget 2200 Zeichen), Commit bei unveränderter Epoch → fällige Curator-Läufe und Backfill → Diary-Eintrag in `DREAMS.md` (nicht indexiert) → `night_plan` `completed`.
5. **Night-Fehlerpfad:** Modell oder Validierung scheitert in Deep → append-only-Fallback: bestehender Core bleibt erhalten, Diary-Eintrag mit sichtbarer Degradierungs-Kennzeichnung, JSONL-Ereignis; kein stiller Verlust, kein halb geschriebener Core.
6. **DST-Grenzfälle:** Frühjahrs-Umstellung mit nonexistentem Fensterbeginn → Tag übersprungen, kein Sweep, kein Nachholen außerhalb des Fensters. Herbst-Umstellung → beide Folds mapped auf dieselbe `night_id`; erster Sweep-Start erfolgreich, zweiter → `sweep_already_active`; Budget wird genau einmal belastet. Verpasstes Fenster (Gateway aus) → kein Catch-up um 06:00.
7. **Neustart mitten in Deep:** Neue `generation_id` → alter Sweep gilt als unterbrochen; innerhalb **desselben Planungsfensters einschließlich des zweiten Herbst-Folds** setzt der neue Sweep am `night_plan.checkpoint` fort (Preimage und bisherige Kandidaten bleiben erhalten; beide Folds teilen `night_id` und Budget); das Nachtbudget wird nicht doppelt belastet. Nach Fensterende wird nicht fortgesetzt: Ein späteres Fenster erfordert die Folgenacht mit **neuer** `night_id` — niemals Fortsetzung derselben `night_id` außerhalb ihres Planungsfensters (PE-11-3). Fehlt bei vorhandenem Gateway-Bestand die `protection/revocations.sqlite`, blockiert `revocation_store_missing` den Start — keine Reconciliation gegen einen still leeren Schutzstand (PE-11-9).

## 10. High-Throughput-Teststrategie

- **Gebündelte Änderungen:** AP-11.1 bündelt DDL + Store-Klassen in einem Durchgang; die Command-/i18n-/Config-Registrierungen in AP-11.8 in einem reproduzierbaren Durchgang mit Diff-Kontrolle.
- **Während der Umsetzung:** Nur betroffene Pfade prüfen, z. B. `uv run --locked ruff check src/bloodclaw/dreaming/schedule.py src/bloodclaw/dreaming/idle.py`. Keine projektweiten Builds zwischen Einzeländerungen.
- **Am Paketende:** Je AP genau die in der Checkliste genannte kleinste aussagekräftige Auswahl; Negativtests (kein Modellaufruf ohne Arbeit, Herkunftsgate, Verlustgrenze, Preemption, DST-Grenzen) und User-Boundary-Proof bleiben Pflicht.
- **Ein Abschlusslauf pro PR:** Vollständige Typprüfung, Offline-Suite und `bloodclaw eval run` einmal am PR-Ende bzw. der CI überlassen.
- **Injizierte Zeit/Zufall/Provider:** Alle Zeit- und DST-Tests laufen über `DreamClock`/`fake_clock.py` mit setzbaren `datetime`-Werten inkl. `fold`; Provider-Antworten (Utility) werden gemockt; Zufall (z. B. Jitter aus Phase 9) ist injizierbar. Echte SQLite-Nutzung für alle Store-/Migrations-/CAS-Tests via `StorageRouter` in `tmp_path`; FTS-Nicht-Indexierungs-Tests gegen echte FTS5-Tabellen.
- **Keine Live-Tests:** Keine echten Provider- oder Netzaufrufe in dieser Phase; Live bleibt opt-in und außerhalb des Standardlaufs.

## 11. User-Boundary-Matrix

| Nutzeraktion | Äußerste Grenze | Umgebung/Viewport | Erwartung | Erforderlicher Beweis |
|---|---|---|---|---|
| `/dreaming status` in TUI | `DreamingCommandHandler` → Idle-/Night-Stores (lesend) | Textual 80×24 und 120×40 | Beide Stufen sichtbar: Idle (aktiv/inaktiv, letzte Unit, Budget, nächster Cooldown), Night (Zeitplan, `night_id`, Phasen, Kandidaten) | Component-Test + Renderer-Evidenz + Protokoll |
| `/dreaming on\|off`, `/dreaming idle on\|off` | `DreamingCommandHandler` → Config (OWNER/ADMIN) | TUI | Nur Eigentümer/Admin wirksam; Nicht-Owner → lokale Ablehnung ohne Modellaufruf; Zustand über Neustart erhalten | Negativtest mit zweitem Principal + Neustart-Probe |
| `/curator` (Status, Dry-Run, autorisierte Aktionen) | `CuratorCommandHandler` → `CuratorRunner` (kapselt Phase-8-`CuratorService`) | TUI, OWNER/ADMIN | Nur Eigentümer/Admin wirksam; Dry-Run ohne Mutation; Nicht-Owner → lokale Ablehnung ohne Modellaufruf | Component-Test `test_dreaming_commands.py` + Negativtest mit zweitem Principal + Protokoll |
| Dreaming-Ansicht: Night-Kandidaten, Promotion-Entscheidungen, Ablehnungsgründe, Dry-Run/Vorschau, `promote --apply`, Rollback | TUI → `CandidateRanker`/`NightDreamingEngine` (autorisierter Eingriff) | Textual 80×24 und 120×40 | Vorschau ohne Mutation; `promote --apply` nur mit erneuter Prüfung; Rollback aus `memory_preimages` nach Diff | Systemtest + Protokoll mit Aktion und beobachtetem Ergebnis |
| Nutzer schreibt während Idle-Unit | `PreemptionSignal` → `IdleWorker` | TUI/Telegram | Sofortige Unterbrechung, Dialog antwortet ohne Wartezeit, keine halb geschriebene Änderung | Systemtest (d) aus AP-11.8 + Protokoll |
| `DREAMS.md` öffnen und suchen | Workspace-Ansicht vs. FTS/Session Search | TUI | Datei lesbar; Suche über Diary-Inhalte liefert null Treffer | Negativtest `test_diary.py` + Protokoll |
| Curator-Ansicht (Metriken, `stale`/`archived`, Ledger, Dry-Run) | TUI → `CuratorRunner` (lesend/Dry-Run; kapselt den Phase-8-`CuratorService`, dessen vier Basisfunktionen kanonisch bleiben) | Textual 80×24 | Dry-Run ohne Mutation; gepinnte/gesperrte Skills geschützt sichtbar | Component-Test + Renderer-Evidenz |

## 12. Definition of Done und sitzungsübergreifende Checkliste

**Definition of Done (Phase 11):** Alle Arbeitspakete AP-11.1 bis AP-11.8 sind implementiert, produktiv verdrahtet und über echte Eingänge erreichbar; Migration 14 ist an Kopien mit Neustart geprobt und läuft ausschließlich über `apply_migrations` aus Phase 2 (BEGIN IMMEDIATE + DDL + schema_version-Update in einem executescript, COMMIT, Rollback bei Fehler); Preemption mit `(generation_id, epoch)` wirkt an allen Prüfpunkten; Idle führt nachweislich genau eine Mikroarbeit pro Lauf mit deterministischem modellfreiem Work-Check und den harten Masterplan-Limits aus (ohne Arbeit null Modellaufrufe, kein Primary-Fallback, Staging + Commit-Gate); Night läuft Light→REM→Deep mit den Masterplan-Gewichten/-Defaults, Herkunftsgate, Rehydrierung, Quellenangaben, 25-%-Verlustgrenze, Preimage und nicht indexiertem `DREAMS.md` (Ausschlussliste in `Storage.memory_index_replace`/`memory_fts` und im AP-8.3-Rebuild-Pfad); der `CuratorRunner` kapselt den Phase-8-`CuratorService`, dessen vier Basisfunktionen kanonisch bleiben, und Curator/Skill Diet/Backfill laufen nur im Nachtfenster; `/curator` ist registriert (OWNER/ADMIN); `skills.review_mode` kommt aus Phase 10 und wird nur lesend genutzt; IANA/DST/`night_id` sind mit injizierter Uhr und vollständigen Grenztests belegt (DST-Gap-Test explizit mit `window_start="02:30"` in `Europe/Berlin` → Tag-Überspringen, Herbst-Folds teilen ID/Budget, CAS höchstens ein Sweep, kein Nachholen außerhalb des Fensters, Fortsetzung derselben `night_id` nur innerhalb desselben Planungsfensters inkl. zweitem Herbst-Fold, späteres Fenster → Folgenacht mit neuer `night_id` gemäß PE-11-3); die Schutzregister-Grenze ist nachgewiesen (`revocation_store_missing` blockiert den Start bei fehlender `protection/revocations.sqlite`); alle Utility-Modellcalls laufen über `BoundRouterAdapter` aus `Router.for_turn(...)` (Phase 4, kein äußerer `execute_with_attribution`, Negativtests auf doppelten Modellaufruf grün); die BUILD_PLAN.md-Etappe-11-Abnahme ist durch Systemtests belegt (BUILD_PLAN.md selbst bleibt unverändert); Doku-Abgleich und Abschlussbericht liegen vor.

**Sitzungsübergreifende Checkliste:**

- [ ] AP-11.1 Migration 14 + Stores
- [ ] AP-11.2 `dreaming/schedule.py` mit vollständigen DST-Grenztests (DST-Gap-Test explizit `window_start="02:30"` in `Europe/Berlin` → Tag-Überspringen)
- [ ] AP-11.3 `dreaming/idle.py` (eine Unit, Limits, Commit-Gate)
- [ ] AP-11.4 `dreaming/ranking.py` (Gewichte, Gates, Herkunft, Rehydrierung)
- [ ] AP-11.5 `dreaming/night.py` (Light→REM→Deep, Preimage, Fallback)
- [ ] AP-11.6 `dreaming/diary.py` + Index-Ausschluss in `Storage.memory_index_replace`/`memory_fts` und im AP-8.3-Rebuild-Pfad
- [ ] AP-11.7 `skills/curator.py` (`CuratorRunner` kapselt den Phase-8-`CuratorService`, vier Basisfunktionen kanonisch; Skill Diet, Backfill)
- [ ] AP-11.8 Befehle (`/dreaming`, `/curator`), Config, Bootstrap, End-to-End
- [ ] Migrationsregister `first_build/README.md` §6 unverändert (v14 wie reserviert); Anwendung ausschließlich über `apply_migrations` aus Phase 2
- [ ] `BUILD_PLAN.md` bei diesem Implementierungs-PR unverändert; Fortschritt nur in dieser Checkliste und im PR-Nachweis
- [ ] PE-11-3 nachgewiesen: Fortsetzung derselben `night_id` nur innerhalb desselben Planungsfensters inkl. zweitem Herbst-Fold; späteres Fenster erfordert Folgenacht mit neuer `night_id` (Negativtest AP-11.2 h)
- [ ] Schutzregister-Grenze nachgewiesen: `revocation_store_missing` blockiert den Start bei fehlender `protection/revocations.sqlite` (Negativtest AP-11.8 f)
- [ ] Kein doppelter Modellaufruf: Utility-Calls ausschließlich über `BoundRouterAdapter` aus `Router.for_turn(...)`; `test_no_duplicate_model_call_around_turn` (Phase 4) und die in AP-11.8 genannten Negativtests grün
- [ ] Unversionierter Entwurf `src/bloodclaw/dreaming/engine.py` nicht übernommen und nicht importiert (Review-Vermerk im PR)
- [ ] Masterplan-Defaults als Konstanten nachweisbar verwendet (Test gegen 6.1)
- [ ] Alle Negativtests aus AGENTS.md Regel 5 an den echten Grenzen
- [ ] Doku-Abgleich gemäß Abschnitt 13 abgeschlossen
- [ ] Abschlussbericht nach AGENTS.md Regel 20
- [ ] Offene Fremdnachweise: Phase-8-Symbole gemäß Abschnitt 1/4 (`recall_events`, `skill_meta`-Telemetrie, `CuratorService` AP-8.9, `Storage.memory_index_replace`/`memory_fts`, AP-8.3-Rebuild-Pfad), `Router.for_turn`/`BoundRouterAdapter` aus Phase 4, Live-Provider (nie Standard), Kiri (Phase 16)

## 13. Rollback, Dokumentationsabgleich und Handoff

**Rollback:** Migration 14 ist rein additiv. Rückweg: (1) Dreaming deaktivieren (`dreaming.idle.enabled=false`, `dreaming.night.enabled=false`, `curator.enabled=false`) und Gateway kontrolliert beenden, (2) Datenwurzel samt WAL sichern, (3) letzte kompatible Version (v13, Stand nach Phase 10) mit verifizierter Sicherung isoliert starten — die neuen Tabellen bleiben unangetastet liegen, (4) keine automatische Rückmigration. Bereits promotete `MEMORY.md`-Änderungen werden nicht automatisch zurückgenommen; der Betreiber kann sie manuell aus den gesicherten `memory_preimages` (mit Diff-Prüfung) oder über die Phase-8-Versionierung zurücknehmen. Curator-Archivierungen sind über `.archive/` wiederherstellbar. Code-Rollback ohne Schemaänderung = Revert des PR.

**Dokumentationsabgleich (verpflichtend im ersten Implementierungspaket der Phase):**

| Dokument | Abzugleichender Abschnitt | Inhalt |
|---|---|---|
| `ARCHITECTURE.md` | §9.5 | Nachtplanung läuft über die Cron-Jobart `night_dreaming` aus Phase 9 plus `dreaming/schedule.py`; keine zweite Planung (PE-11-2); Fensterende-Abbruch mit Checkpoint ohne Fortsetzung außerhalb des Fensters (PE-11-3). |
| `ARCHITECTURE.md` | §9 (Tabelle) | Standardmodell für Night Dreaming ist `utility` (konfigurierbar über `dreaming.night.model`), präzisiert zu „konfiguriertes Dreaming-Modell“ (PE-11-7). |
| `ARCHITECTURE.md` | §14 (Workspace-Tabelle) | Index-Ausschluss für `DREAMS.md` und `memory/dreaming/<phase>/` als explizite Ausschlussliste in `Storage.memory_index_replace` (`memory_fts`) und im AP-8.3-Rebuild-Pfad (`memory/recall.py`) (PE-11-6). |
| `DESIGN.md` | §9.5, §13 | Defaults der Sektionen `dreaming.idle`, `dreaming.night`, `curator` aus AP-11.8 bestätigen oder korrigieren; `CuratorService` ist in Phase 8 angelegt (AP-8.9) und wird in Phase 11 vom kapselnden `CuratorRunner` erweitert (PE-11-4); `skills.review_mode` kommt aus Phase 10 und wird hier nur lesend genutzt (PE-11-8). |
| `DESIGN.md` | §2 Oberflächen | Dreaming-Ansicht (Status, Kandidaten, Dry-Run, `promote --apply`, Rollback) und Curator-Ansicht mit den tatsächlich implementierten Aktionen abgleichen. |
| `COMMANDS.md` | `/dreaming`- und `/curator`-Einträge | Registrierte Unterbefehle und Rechte aus AP-11.8 mit dem Katalog abgleichen (inkl. `/curator`, PE-11-8). |

**Planungsentscheidungen dieser Phase (mit Doku-Abgleichpflicht):**

- **PE-11-1:** Die unversionierte `src/bloodclaw/dreaming/engine.py` wird nicht in die Zielstruktur übernommen (README §4 kennt kein `dreaming/engine.py`); sie bleibt unangetastet und wird von keinem versionierten Modul importiert. Die versionierten Module `idle.py`/`night.py`/`schedule.py`/`ranking.py`/`diary.py` ersetzen sie funktional.
- **PE-11-2:** Die Nachtplanung verwendet die Cron-Jobart `night_dreaming` in `cron/jobs.db` (Phase 9) als einzigen Trigger; `dreaming/schedule.py` berechnet Fenster/`night_id`/DST und startet den Sweep per CAS. Keine zweite Zeitplanung.
- **PE-11-3:** Ein Sweep, der das Fensterende erreicht, bricht kontrolliert ab; der Checkpoint bleibt erhalten. Eine Fortsetzung **derselben `night_id`** ist nur **innerhalb desselben Planungsfensters einschließlich des zweiten Herbst-Folds** zulässig (beide Folds teilen `night_id` und Budget gemäß Masterplan; nach Neustart wird am `night_plan.checkpoint` fortgesetzt, der zusammengesetzte Primärschlüssel verhindert einen zweiten parallelen Sweep). Ein **späteres Fenster** erfordert die **Folgenacht mit neuer `night_id`** — niemals eine Fortsetzung derselben `night_id` außerhalb ihres Planungsfensters. Negativtest: AP-11.2 (h).
- **PE-11-4:** `src/bloodclaw/skills/curator.py` wird verbindlich in Phase 8 als `CuratorService` mit den vier verdrahteten Basisfunktionen `record_usage`, `append_ledger`, `create_snapshot`, `restore_from_snapshot` angelegt (AP-8.9). Phase 11 erweitert dieselbe Datei als `MODIFY` um den planenden `CuratorRunner`, der den `CuratorService` **kapselt** und seine vier Basisfunktionen aufruft — die Basisfunktionen bleiben kanonisch. Eine Neuanlage in Phase 11, eine Duplikation der Basisfunktionen oder eine Parallelstruktur ist verboten.
- **PE-11-5:** Idle-/Night-Budgetzähler (Units, Tokens) liegen in SQLite (`idle_state`/`night_plan`) und begrenzen Aufrufe; die Kostenabrechnung bleibt ausschließlich über den Phase-4-Pfad kanonisch (`Router.for_turn`/`BoundRouterAdapter` mit internem `check_and_reserve` im BEGIN-IMMEDIATE-Protokoll und `reconcile`/`reconcile_failed`, `costs.jsonl`) — keine zweite Kostensumme, kein äußerer `execute_with_attribution` um die Läufe (Negativtests auf doppelten Modellaufruf, AP-11.8 g).
- **PE-11-6:** Der Index-Ausschluss für `DREAMS.md` und `memory/dreaming/<phase>/` wird als eine explizite, testbare Liste in `Storage.memory_index_replace` (`storage/worker.py`, pflegt `memory_fts` über Trigger) und im initialen FTS-Rebuild aus dem Workspace (AP-8.3, `memory/recall.py`) ergänzt; dieselbe Liste sperrt die Evidenzsuche. Konfliktregel: Existiert dort bereits ein Ausschlussmechanismus, wird dieser genutzt und erweitert — keine zweite Indexquelle.
- **PE-11-7:** Default-Modell für Night Dreaming ist `utility` gemäß `first_build/README.md` §7 (Masterplan hat Vorrang vor der offeneren Formulierung in ARCHITECTURE.md §9); konfigurierbar über `dreaming.night.model`.
- **PE-11-8:** `/curator` gehört verbindlich zu Phase 11 (Registry + `CuratorCommandHandler` in `commands/dispatcher.py`, OWNER/ADMIN, COMMANDS.md-Abgleich im Implementierungs-PR). `skills.review_mode` wird in Phase 11 **nicht** angelegt, sondern aus Phase 10 nur lesend genutzt — `phase-08-memory-history-skills.md` weist es bereits Phase 10 zu (dort Abschnitt 5 und Koordinationspunkte), konsistent, kein Konflikt.
- **PE-11-9:** Schutzregister-Grenze aus Phase 3 (verbindlich): `RevocationService.initialize` legt `protection/revocations.sqlite` nur bei nachweislich frischer Installation ohne `gateway.sqlite` neu an; bei vorhandenem Gateway-Bestand und fehlender Schutzdatenbank blockiert `revocation_store_missing` den Gateway-Start — niemals still einen leeren Schutzstand erzeugen, keine Dreaming-Reconciliation gegen einen leeren Stand. Der `RevocationService` wird **unverändert per Import** genutzt (keyword-only Vertrag `record`/`is_revoked`/`assert_active` aus Phase 3, `kind="memory_source"` für Quellen; kein MODIFY, keine neue Kind-Vokabel); die Schutz-DB enthält keine Rohreferenzen und keine Listenfunktion — etwaige Prüfungen iterieren lokale Kandidaten und rufen `is_revoked` je Kandidat mit dessen owner_scope auf (owner_scope ausschließlich über `PrincipalRegistry.make_owner_scope(owner, agent)`, Phase 2). `memory_tombstones` in `gateway.sqlite` ist **verboten** (einzige Lösch-/Widerrufswahrheit: `protection/revocations.sqlite`; `phase-08` PE-8-6 ist bereits konsistent). Phase 16 (Backup/Restore und Betriebsstart) muss dieselbe Grenze honorieren — in `phase-16-operations-recovery.md` nachzuziehen.

**Schwesterphasen-Abgleich (Stand Planung):** `phase-08` liegt vor (`phase-08-memory-history-skills.md`) und ist konsistent: Diese Phase referenziert die dort verbindlich geplanten Symbole — `recall_events`, `skill_meta`-Telemetrie, `MemoryStore`/`MemoryEngine`, `SkillVersionService`/`SkillDraftService`, `CuratorService` (AP-8.9, vier Basisfunktionen), `Storage.memory_preimage_insert`/`memory_preimage_get`, `Storage.memory_index_replace` mit `memory_fts` sowie den AP-8.3-Rebuild-Pfad in `memory/recall.py`; `phase-08` weist `skills.review_mode` bereits Phase 10 zu und führt den Löschfakt bereits ausschließlich über den `RevocationService` (PE-8-6, kein `memory_tombstones`). `phase-09` liefert `PreemptionSignal`/`BootIdentity` und die Cron-Jobart `night_dreaming` (PE-11-2); `Clock` kommt aus `core/turn.py` (Phase 1, nicht `jobs/lifecycle.py`); `apply_migrations` mit BEGIN-IMMEDIATE-/executescript-Semantik stammt aus Phase 2 (Wording in `phase-02`/`phase-09` anzupassen). `phase-04` liefert die verbindlichen Router-Verträge `Router.for_turn`/`BoundRouterAdapter`/`stream_with_attribution`/`execute_with_attribution` inkl. `test_no_duplicate_model_call_around_turn` sowie `check_and_reserve(max_cost_usd, *, role, provider, model, max_tokens=None, reference=None, agent_alias=None, task_id=None, goal_id=None)` mit nicht eindeutigem `reference`. `phase-10` liefert die Adapter für die Idle-Commit-Pfade und `skills.review_mode`. `phase-03` enthält den kanonischen `RevocationService` bereits (ADD `src/bloodclaw/storage/revocations.py` inkl. Schutzregister-Grenze) — diese Phase importiert ihn unverändert (PE-11-9). Die Abnahmematrix in `phase-16` verweist für Idle-/Night-Nachweise auf eigene Integrations-Zielpfade (dort PE-16-8, z. B. `tests/integration/test_idle_dreaming.py`); die Nachweise dieser Phase liegen in den genannten Component-/System-Pfaden und sind bei Phase 16 zu verknüpfen; Phase 16 muss die Schutzregister-Grenze (`revocation_store_missing`) beim Betriebsstart und Restore honorieren (PE-11-9).

**Handoff (verpflichtender Abschlussbericht gemäß AGENTS.md Regel 20):** Geänderte Dateien (Abschnitt 5), tatsächlich ausgeführte Validierungen mit Befehlen und Ergebnissen (AP-Checklisten), Verhalten (Abschnitt 9), Risiken (Abhängigkeit von Phase-8-Nachweisen gemäß PE-11-4/PE-11-6; verbleibende Abgleichpunkte gemäß Schwesterphasen-Abgleich: Wording in `phase-02`/`phase-09` zu `apply_migrations`/`Clock` sowie die Phase-16-Nachzüge der Schutzregister-Grenze gemäß PE-11-9; DST-Tests von der `zoneinfo`-Datenbasis des Systems), Nebenwirkungen (vier neue Dreaming-Tabellen in `gateway.sqlite` sowie die Verwendung von `memory_preimages` aus Phase 8; `DREAMS.md` und `memory/dreaming/` im Workspace; nächtliche Modellkosten mit Attribution im Ledger über den Phase-4-Pfad), Rollback-Pfad (oben), offene Punkte und Blocker. Keine Behauptung „fertig“ oder „getestet“ ohne Evidenz.
