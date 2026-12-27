# Phase 8 · Memory, History und Skills

## 1. Metadaten

| Feld | Wert |
|---|---|
| Phase | 8 — Memory, History und Skills |
| Ist-Status | Offen. Versioniert vorhanden aus Phasen 1–7: Agent-Core (`core/agent.py`, `context.py`, `thinking.py`), Session-Store mit komponiertem Nachrichten-PK und FTS (Migration 9), Session-Overrides (Migration 8), Kanal-Adapter mit Dokumentenextraktor, Command-Dispatcher mit Handlern, TUI. Memory-Subsystem, History-Management über den Basis-Kontextbuilder hinaus, Skill-Subsystem und Curator fehlen vollständig. |
| Voraussetzungen | Phase 7 abgeschlossen gemäß `phase-07-channels.md` (alle neun Adapter vertragskonform). Erwartete Nachweise: `ContextBuilder` aus Phase 5 (bricht bei Überlauf mit `context_overflow` ab — wird in dieser Phase durch Whole-Turn-Trimming ersetzt), `AgentCore.run` mit injizierbarem Provider, `ToolDispatcher` mit Approval-Fluss, `worker/isolation.py` für Skill-Skripte, `providers/embedding.py` mit `VectorSpaceFingerprint` für die optionale semantische Suche. |
| Reservierte Migration | Gateway-Version **11** — Memory-Metadaten/Recall/Staged Writes/Preimages, Skills/Versionen/Drafts/Curator, Knowledge Graph. Der Lösch-/Widerrufsfakt ist **nicht** Teil dieser Migration: er liegt ausschließlich in der geschützten `protection/revocations.sqlite` über `src/bloodclaw/storage/revocations.py` (ADD Phase 3, später MODIFY). Nummer nicht änderbar (first_build/README.md §6). |
| Äußerste Produktionsgrenze | TUI (Memory-Ansicht, Skill-Bibliothek, Inkognito-Dialog) und autorisierte Kanal-Chats (Telegram `/skills`-Dialog) gegen das echte Gateway mit echter SQLite und echten Workspace-Dateien; Inkognito-Nachweis durch Marker-Suche in allen dauerhaften Senken inklusive WAL. |

## 2. Ziel und Nicht-Ziele

**Messbarer Endzustand:** Memory existiert in vier Tiers (Instructions, Curated Core, Episodic, Prospective) mit Herkunftsmarkierung; der Core wird zu Sessionbeginn als Frozen Snapshot innerhalb der Budgets 2.200 Zeichen (`MEMORY.md`) und 1.375 Zeichen (`USER.md`) geladen; nur explizite Memory-Schreiboperationen erzeugen dauerhaftes Memory. Die Session-Historie hält ganze Turns zusammen (Tool-Call und Tool-Result nie getrennt), trimmt sichtbar mit Breadcrumb und `HistoryTrimmed`-Ereignis, kollabiert ältere Tool-Ausgaben nur request-seitig (`keep_tool_context_turns=2`), führt vor jeder Compaction einen Memory-Flush aus und fällt bei fehlgeschlagener Summary auf sichtbares Whole-Turn-Trimmen zurück. Session Search liefert echte Nachrichten per FTS5 (Discovery/Scroll/Browse). Inkognito persistiert nachweisbar nichts. `forget` protokolliert den Löschfakt ausschließlich über den kanonischen `RevocationService` aus Phase 3 (`src/bloodclaw/storage/revocations.py` auf der geschützten `protection/revocations.sqlite`) und löscht danach die indexierten Quellen und abgeleiteten Artefakte; eine Reconciliation nach Crash/Neustart ist geplant (Abschnitt 6.5). Es gibt kein `memory_tombstones` in `gateway.sqlite` und keinen zweiten Schreibpfad für Löschfakten. Skills folgen AgentSkills mit progressiver Offenlegung, manuellem Editor, Revisionen/Diffs/Undo/Pin/Lock/Archiv; Skill-Skripte laufen ausschließlich über den Dispatcher. Die Curator-Grundlagen (Telemetrie, Ledger, Snapshots) sind produktiv verdrahtet, aber es gibt keine autonomen Curator-Läufe (Phase 11). Migration 11 ist mit vollständiger DDL angewendet.

**Ausdrücklich ausgeschlossen (Nicht-Ziele):**
- Idle-/Night-Dreaming, Session-Review-Units, Deep-Promotion, Skill Diet, autonome Curator-Läufe (Konsolidierung, Cleanup, Stale-/Archiv-Automatik) — Phase 11; die dafür nötigen Telemetrie-/Ledger-/Snapshot-Funktionen werden in Phase 8 verdrahtet, ihre *planende Auswertung* nicht.
- Evidenz-/Lernjob-Pipeline — Phase 10 (Migration 13). `forget` protokolliert in Phase 8 den Löschfakt über den kanonischen `RevocationService` aus Phase 3 und löscht alle in Phase 8 existierenden indexierten Quellen und abgeleiteten Artefakte; die Invalidierung von Evidenz und offenen Lernjobs erfolgt über denselben `forget`-Ablauf, sobald die Phase-10-Stores existieren — `phase-10-evidence-learning.md` verdrahtet dafür `LearningPipeline.invalidate_for_source` in `ForgetService` (kein separater Übergabe-Mechanismus, keine Tombstones).
- PDF/DOCX/XLSX/OCR — Phase 12 am bestehenden Dokumentenpfad.
- Prospective Tier als eigene Tabelle — Standing Intents sind Cron-Jobs der Art `standing_intent` (Phase 9, first_build/README.md §7); Phase 8 definiert nur die Tier-Schnittstelle und lädt Prospective-Inhalte aus dem Cron-Store, sobald Phase 9 ihn bereitstellt (bis dahin leer und als solche angezeigt).
- Automatische Memory-Extraktion aus Gesprächen durch Modellaufrufe im Turn — Phase 8 liefert das Memory-Werkzeug und den Flush-Pfad; die Idle-Session-Review als Extraktionsquelle kommt in Phase 11.

## 3. Verbindliche Quellen

| Quelle | Abschnitte | Bedeutung für diese Phase |
|---|---|---|
| `AGENTS.md` | Muss-Anforderungen „Memory“, „Herkunft“, „Memory-Lebenszyklus“, „Payload-Grenzen“, „Session-Historie“, „Skills“, „Skill-Verwaltung“; Arbeitsregeln 1, 2, 3, 5, 9, 11–12, 16, 18, 20 | Vier Tiers, Provenance, Explicit-Write-only, Whole Turns, Skill-Lifecycle, Inkognito |
| `ARCHITECTURE.md` | §7 Memory-Architektur inkl. §7.1 Tiers, §7.2 Speicherung/Budgets (2.200/1.375), §7.3 Herkunft, §7.4 Abruf (Lane 1/Lane 2, Trigger, Ranking), §7.5 Schreibpfad/Compaction, §7.6 Session Search inkl. Inkognito und Vergessen, §7.7 Payload-Grenzen/Relationship Memory, §7.8 Session-Historie/Compaction; §8 Skill-Architektur inkl. §8.1 Format, §8.2 Progressive Disclosure, §8.3 Lernschleife/Schreibregeln, §8.4 Review/Approval/Undo, §8.5 Curator; §14 Workspace-Tabelle | Verbindliche Zielarchitektur für Memory, History, Skills, Curator-Grundlagen |
| `DESIGN.md` | §2 Oberflächen (Memory-Ansicht, Skill-Bibliothek, Inkognito), §7 Automatisches Memory-Management inkl. §7.1–7.7, §8 Skills inkl. §8.1–8.6, §12 Steuerbefehle (`/learn`, `/memory …`, `/skills …`, `/dreaming` erst Phase 11), §13 Konfigurationsbereiche (`memory`, `history`/`sessions`, `skills`, `curator`), §14 Akzeptanzkriterien (Inkognito, Skills, Workspace) | UX-Soll und Abnahmekriterien |
| `COMMANDS.md` | Skills/Lernen/Gedächtnis-Gruppe, Unterhaltungen (`/compact`, `/context`), Betrieb (`/incognito`), Bedienregeln | Phase-8-Befehlsumfang |
| `BUILD_PLAN.md` | Abschnitt „8 · Memory, History und Skills“ mit den drei nummerierten Punkten und Abnahme; Abhängigkeitszeile „Lernender Agent: 8 und 9 nach 5, dann 10 → 11“ | Restumfang und Abnahme dieser Phase |
| `first_build/README.md` | §4 Zielstruktur (`memory/`, `skills/`), §5 Datenbesitz (Memory-Inhalte in Markdown, Skill-Metadaten in `gateway.sqlite`), §6 Migrationsregister (Version 11), §7 Querschnittsentscheidungen (Skill-Lifecycle: `pinned`/`locked` sind SQLite-Spalten in `skill_meta`; Recall-State: Entry-/Scope-/Query-Hash statt Rohquery, Retention 90 Tage, Inkognito ausgeschlossen; Inkognito: kein Summary-Compaction und kein Flush; Prospective Memory: Standing Intents sind Cron-Jobs; Deep-Defaults `bootstrap_budget_chars=2200`), §8 Template, §9 Verbotsregeln | Verbindlicher Rahmen dieser Datei |

## 4. Bestand und Lücken

**Versionierter Bestand (verbindlich, aus Phasen 1–7):**

| Datei | Vorhandene Symbole | Bedeutung für Phase 8 |
|---|---|---|
| `src/bloodclaw/core/context.py` (Phase 5) | `ContextBuilder.build(session, system_prompt)` — lädt ganze Turns, bricht bei Überlauf mit `context_overflow` ab, kürzt nicht | Wird in dieser Phase um Whole-Turn-Trimming, Breadcrumb, `HistoryTrimmed`, request-seitige Tool-Kollabierung und Summary-Compaction erweitert (Abschnitt 6.4) |
| `src/bloodclaw/core/agent.py` (Phase 5) | `AgentCore.run(...)` mit Overrides, Route, Budget, `run_turn` | Receive-seitige Einbindung von Memory-Recall (Lane 1), Skill-Index, History-Management und Memory-Flush |
| `src/bloodclaw/storage/worker.py` | Migrationen bis 10; `messages` mit PK `(channel, account, message_id)` plus `messages_fts`; `sessions`; `session_overrides` | Migrationsbasis für Version 11; Session Search baut auf `messages_fts` auf |
| `src/bloodclaw/providers/embedding.py` (Phase 5) | `Embedder`, `VectorSpaceFingerprint`, `OnnxEmbedder`, `ApiEmbedder` | Optionale semantische Ergänzung der Memory-Suche; Vektorräume werden nie gemischt |
| `src/bloodclaw/tools/dispatcher.py` (Phase 3) | `ToolDispatcher` mit Policy/Approval/Sandbox | Einziger Ausführungspfad für Memory-/Skill-Werkzeuge und Skill-Skripte |
| `src/bloodclaw/tui/*` (Phase 5) | `BloodClawApp`, `ChatView`, `StatusBar`, `SettingsScreens`, Widgets | Aufnahme der Memory-Ansicht, Skill-Bibliothek und des Inkognito-Dialogs |
| `src/bloodclaw/commands/*` (Phase 5–7) | Parser/Dispatcher/Registry mit Ownership-Matrix | Phase-8-Befehle aus der Matrix werden registriert (Abschnitt 4a von Phase 5) |

**Belegte Lücken (jeweils zu schließen in dieser Phase):**

1. **Kein Memory-Subsystem:** `memory/` existiert nur als unversionierter Entwurf (`tiers.py`, keine Baseline); es gibt keine vier Tiers, kein Frozen-Core-Laden, keine Budgetdurchsetzung, keine Provenance, kein Memory-Werkzeug.
2. **Migration 11 fehlt:** keine Tabellen für Memory-Metadaten/FTS/Recall-Events/Staged Writes/Preimages, Skills/Versionen/History/Drafts/Staged Writes/Curator-Ledger/Snapshots, Knowledge Nodes/Edges. (Lösch-/Widerrufsfakten gehören nicht hierher — sie liegen in `protection/revocations.sqlite`, Owner `src/bloodclaw/storage/revocations.py` aus Phase 3.)
3. **History-Management unvollständig:** `ContextBuilder` bricht bei Überlauf nur ab; Whole-Turn-Trimming, Breadcrumb, `HistoryTrimmed`, `keep_tool_context_turns`, Summary-Compaction mit Fallback und Memory-Flush fehlen.
4. **Keine Session Search:** `search_messages` existiert als einfache FTS-Abfrage, aber Discovery/Scroll/Browse mit Scope-Grenzen, Tool-Ausgaben-Filter und Parent-Verknüpfung fehlen.
5. **Kein Inkognito:** kein flüchtiger Sitzungstyp, keine Persistenz-Sperre, kein NOOP-Flush.
6. **Kein `forget`:** kein Anschluss an den kanonischen `RevocationService` (Phase 3), keine abgeleitete Invalidierung, kein Schutz vor erneutem Einlesen, keine Reconciliation nach Crash/Neustart.
7. **Kein Skill-Subsystem:** `skills/` existiert nicht versioniert; kein AgentSkills-Format, keine progressive Offenlegung, kein Editor, keine Versionierung/Drafts/Pin/Lock/Archiv.
8. **Skill-Skripte ohne Ausführungspfad:** es gibt keinen Dispatcher-gebundenen Runner.
9. **Keine Curator-Grundlagen:** keine Telemetrie-Spalten, kein Ledger, keine Snapshots.
10. **Phase-8-Befehle unregistriert:** `/skill`, `/skills …`, `/learn …`, `/memory …`, `/incognito`, `/compact`, `/init`, `/personality`, `/reload skills` u. a. fehlen in Registry und Handlern.

**Nicht-Baseline:** Unversionierte Entwürfe unter `src/bloodclaw/memory/` (u. a. `tiers.py`) sind gemäß first_build/README.md §1 keine freigegebene Ausgangsbasis. Das Zielpfad-Gate gemäß README §1 ist verbindlich: Existiert am Zielpfad unversionierter Bestand, bricht das Paket mit `unversioned_target_conflict` ab und überschreibt nichts. Der Eigentümer muss den Bestand selbst sichern/entfernen oder ausdrücklich eine Übernahme freigeben; erst ein dokumentierter Review mit Diff, vollständiger Verdrahtung und Tests verwandelt das Paket in `MODIFY`.

## 5. Datei- und Änderungstabelle

| Pfad | Aktion | Verantwortung in dieser Phase |
|---|---|---|
| `src/bloodclaw/storage/migrations.py` | MODIFY | Zentrales Register `MIGRATIONS` aus Phase 2 um den elften Eintrag (Version 11, Index 10) mit kompletter DDL aus Abschnitt 7 einschließlich `memory_preimages`, FTS, Triggern und Indizes erweitern |
| `src/bloodclaw/storage/worker.py` | MODIFY | `SCHEMA_VERSION = 11`; Memory-/Skill-/Recall-/Staged-Write-/Curator-/Knowledge-Methoden (Abschnitt 6.7) — **keine** Tombstone-Methoden; Lösch-/Widerrufsfakten laufen ausschließlich über `src/bloodclaw/storage/revocations.py` (Phase 3) |
| `src/bloodclaw/memory/tiers.py` | ADD (nur bei freiem Zielpfad, sonst `unversioned_target_conflict`) | `MemoryTier`-Enum (instructions/curated_core/episodic/prospective), Tier-Lader mit Scope-Prüfung und Budget-Sicht (Abschnitt 6.1) |
| `src/bloodclaw/memory/store.py` | ADD | `MemoryStore`: Lesen/Schreiben der Markdown-Dateien (`USER.md`, `MEMORY.md`, `memory/YYYY-MM-DD.md`) mit Budgetdurchsetzung 2.200/1.375, Preimage bei Änderung, Metadaten-Pflege in `memory_meta` (Abschnitt 6.2) |
| `src/bloodclaw/memory/engine.py` | ADD | `MemoryEngine`: Frozen-Core-Snapshot zu Sessionbeginn, Provenance-Erfassung, Memory-Werkzeug (`memory_add`/`memory_patch`/`memory_remove`) als Dispatcher-Tools, Explicit-Write-only, Staged Writes bei `memory.write_approval` (Abschnitt 6.2) |
| `src/bloodclaw/memory/recall.py` | ADD | `RecallService`: Lane 1 (FTS5 plus optionale Embedding-Route mit Fingerprint-Prüfung), Ranking (Relevanz, 30-Tage-Halbwertszeit, Importance 1–10), Trigger-Begriffe (max. 3 pro Turn, nur Core), Projekt-Tags, Lane 2 (Modi auto/always/off, Default off — PE-8-5), `recall_events` mit Hashes (Abschnitt 6.3) |
| `src/bloodclaw/memory/session_search.py` | ADD | `SessionSearch`: Discovery/Scroll/Browse über `messages_fts` im autorisierten Scope, echte Nachrichten ohne LLM-Zusammenfassung, Tool-Ausgaben standardmäßig ausgefiltert, Parent-Verknüpfung compacteter Sessions, Inkognito ausgeschlossen (Abschnitt 6.3) |
| `src/bloodclaw/memory/history.py` | ADD | `HistoryManager`: Whole-Turn-Retention, Token-Budget je Route, Breadcrumb plus `HistoryTrimmed`-Ereignis, `keep_tool_context_turns=2` request-seitige Kollabierung (Abschnitt 6.4) |
| `src/bloodclaw/memory/compaction.py` | ADD | `CompactionService`: Summary-Compaction (token-begrenzt, abbrechbar, metered) mit sichtbarem Fallback auf Whole-Turn-Trimmen, Memory-Flush vor jeder Compaction (Fehlschlag blockiert nicht, wird protokolliert), Inkognito-Flush als schreibfreier NOOP (Abschnitt 6.4) |
| `src/bloodclaw/memory/forget.py` | ADD | `ForgetService`: protokolliert den Löschfakt ausschließlich über den kanonischen `RevocationService` aus Phase 3 (`src/bloodclaw/storage/revocations.py`, geschützte `protection/revocations.sqlite`); löscht danach indexierte Quellen (`memory_index`/`memory_fts`/`memory_meta`), abgeleitete Artefakte (Summaries, Caches, Exporte unter Gateway-Kontrolle, Knowledge-Kanten) und sperrt das erneute Einlesen vergessener Sessions über die Revocation-Prüfung in `TierLoader`/`SessionSearch`; Reconciliation nach Crash/Neustart geplant; Evidenz/offene Lernjobs werden über denselben Ablauf invalidiert, sobald die Phase-10-Stores existieren (`LearningPipeline.invalidate_for_source`, verdrahtet in Phase 10) (Abschnitt 6.5) |
| `src/bloodclaw/memory/knowledge.py` | ADD | `KnowledgeService`: opt-in Knowledge Graph (capture/relate/remove/query) nur über explizites Werkzeug am Dispatcher; agent-scoped, herkunftsmarkiert; bei `knowledge.enabled=false` nicht registriert (Abschnitt 6.5) |
| `src/bloodclaw/memory/__init__.py` | ADD (nur bei freiem Zielpfad, sonst `unversioned_target_conflict`) | Paketinitialisierung ohne Seiteneffekte |
| `src/bloodclaw/skills/frontmatter.py` | ADD | YAML-Frontmatter-Parser/Validator für `SKILL.md` (Name-Slug 1–63 Zeichen, Description max. 1.024 Bytes) (Abschnitt 6.6) |
| `src/bloodclaw/skills/validation.py` | ADD | `SkillValidator`: Pfad-/Größen-/Sicherheitsregeln (keine absoluten Pfade, kein Traversal, keine Symlinks, Support-Dateien nur in erlaubten Unterverzeichnissen, Secret-Scan blockiert, advisory Linter) (Abschnitt 6.6) |
| `src/bloodclaw/skills/engine.py` | ADD | `SkillEngine`: Quellen mit Präzedenz (Workspace→persönlich→gelernt→gebündelt→Extra), progressive Offenlegung (Index→`SKILL.md`→Referenzdatei) mit Index-Budget, `skills_list`/`skills_search`/`skills_read`-Werkzeuge am Dispatcher (Abschnitt 6.6) |
| `src/bloodclaw/skills/versions.py` | ADD | `SkillVersionService`: Revisionen, Diffs, Publish mit Preimage und Revisionsprüfung, Undo (letzte 10 Versionen je Skill, 500 Historieneinträge je Agent), Rollback als neue Revision, Pin/Lock/Archiv/Restore/Adopt (Abschnitt 6.6) |
| `src/bloodclaw/skills/drafts.py` | ADD | `SkillDraftService`: Entwürfe (Limit 50 je Agent), Diff-Ansicht, Publish-Aufforderung, Staged Writes bei `skills.write_approval` (Abschnitt 6.6) |
| `src/bloodclaw/skills/scripts.py` | ADD | `SkillScriptRunner`: Skill-Skripte ausschließlich als reviewbare Dateien über den `ToolDispatcher` (Risk-Profil/Sandbox des Agenten, keine Secrets, Inline-Interpreter blockiert) (Abschnitt 6.6) |
| `src/bloodclaw/skills/curator.py` | ADD | Curator-Grundlagen, alle in Phase 8 verdrahtet: `record_usage` (bei Nutzung/Ansicht/Patch), `append_ledger` (bei jeder Mutation), `create_snapshot` (vor In-place-Änderungen), `restore_from_snapshot` (beim Rollback); **keine** planende Auswertung (Phase 11) (Abschnitt 6.6) |
| `src/bloodclaw/skills/__init__.py` | ADD | Paketinitialisierung ohne Seiteneffekte |
| `src/bloodclaw/tools/dispatcher.py` | MODIFY | ADD war Phase 3; Phase 8 ergänzt den verbindlichen `ToolContext`-Dataclass (Abschnitt 6.0) als Kontext jeder Werkzeugausführung — keine zweite Dispatcher-Struktur |
| `src/bloodclaw/tools/registry.py` | MODIFY | ADD war Phase 3; Phase 8 registriert die Memory-/Skill-/Knowledge-Werkzeuge (`memory_add`/`memory_patch`/`memory_remove`, `skills_list`/`skills_search`/`skills_read`, `session_search`, `knowledge` nur bei Opt-in) im selben Register — einziger Eingang für den `ToolDispatcher` |
| `src/bloodclaw/core/context.py` | MODIFY | `ContextBuilder` delegiert Trimming/Kollabierung an `HistoryManager`; Überlauf bricht weiterhin vor Dispatch ab, wenn Trimmen nicht ausreicht |
| `src/bloodclaw/core/agent.py` | MODIFY | `AgentCore.run` bindet ein: Frozen-Core-Snapshot und Skill-Index in den Systemprompt, Recall Lane 1 (plus Lane 2 je Modus), Memory-Flush vor Compaction, Inkognito-Gate (keine Persistenz, kein Flush, keine Hintergrundarbeit) |
| `src/bloodclaw/commands/registry.py` | MODIFY | Phase-8-Befehle aus der Ownership-Matrix: `skill`, `skills`, `bundles`, `learn`, `refine`, `memory`, `journey`, `learning`, `memory-graph`, `init`, `personality`, `incognito`, `compact`, `compress`; dynamischer Skill-Name-Einstieg `/<skill-name>`; außerdem `/reload` (Phase-5-Bestand) um den **Unterbefehl `skills`** erweitern — **kein** neuer Top-Level-Befehl `reload-skills` (Abschnitt 6.8) |
| `src/bloodclaw/commands/parser.py` | MODIFY | Reload-Normalisierung gemäß Abschnitt 6.8: `/reload skills`, `/reload-skills` und `/reload_skills` werden alle auf `ParsedCommand(name="reload", args=("skills", …))` abgebildet; unbekannte Unterbefehle werden fail closed lokal abgelehnt (kein Modellaufruf) |
| `src/bloodclaw/commands/dispatcher.py` | MODIFY | Phase-8-Handler: `SkillCommandHandler`, `LearnHandler`, `MemoryCommandHandler` (pending/approve/reject/forget), `IncognitoHandler`, `CompactHandler`, `InitPersonalityHandler`, `ReloadSkillsHandler`, `JourneyLearningHandler` |
| `src/bloodclaw/tui/app.py`, `chat.py`, `settings.py`, `widgets.py` | MODIFY | Memory-Ansicht (Core, Tagesnotizen, Herkunft, ausstehende Schreibzugriffe, Forget), Skill-Bibliothek (Index, Inhalte, Referenzen, Drafts, Pending-Approvals, Historie, Diff, Restore, Pin/Lock), Inkognito-Dialog mit dauerhaft sichtbarem Hinweis, Compaction-Status mit Trim-Breadcrumb |
| `src/bloodclaw/config/loader.py`, `schema.py`, `validation.py` | MODIFY | Sektionen `memory` (Core-Budgets 2200/1375, `write_approval`, `knowledge.enabled=false`), `history` (`max_history_turns=50`, `max_context_tokens`, `context_compact_ratio`, `keep_tool_context_turns=2`, Summary-Compaction opt-in), `skills` (`write_approval`, Limits, Allowlists, Draft-Limit 50); `skills.review_mode` wird **nicht in Phase 8** angelegt: Phase 10 führt und verdrahtet es (Review-Modi `auto`/`propose`/`off` am `/learn`-Ablauf und Commit-Gate gemäß `phase-10-evidence-learning.md`), Phase 11 nutzt es lediglich — in Phase 8 kein unverdrahtetes Feld |
| `pyproject.toml` + `uv.lock` | MODIFY | Optionale Gruppe `skills-yaml` entfällt: Frontmatter-Parser wird in `skills/frontmatter.py` mit der Standardbibliothek für das benötigte YAML-Subset implementiert (PE-8-4: kein externer YAML-Parser in Phase 8; das erlaubte Frontmatter-Subset ist in Abschnitt 6.6 definiert) |
| `tests/component/test_storage.py` | MODIFY | Migration-11-Tests (alle Tabellen, FTS, CAS, Retention) |
| `tests/component/test_memory_tiers.py`, `test_memory_store.py`, `test_memory_engine.py` | ADD | Tiers, Frozen Core, Budgets 2200/1375, Provenance, Explicit-Write-only, Staged Writes |
| `tests/component/test_recall.py`, `test_session_search.py` | ADD | Ranking, Trigger, Hashes statt Rohquery, 90-Tage-Retention, Discovery/Scroll/Browse, Scope-Grenzen |
| `tests/component/test_history.py`, `test_compaction.py` | ADD | Whole-Turn, Breadcrumb/HistoryTrimmed, keep_tool_context_turns, Summary-Fallback, Memory-Flush |
| `tests/component/test_forget.py`, `test_knowledge.py`, `test_incognito.py` | ADD | Revocation-Protokollierung über den Phase-3-`RevocationService`, abgeleitete Invalidierung, Reimport-Sperre, Reconciliation nach Neustart, Knowledge opt-in, Inkognito-Marker-Suche in allen Senken inkl. WAL |
| `tests/component/test_skills_engine.py`, `test_skills_versions.py`, `test_skills_drafts.py`, `test_skills_scripts.py`, `test_skills_curator.py` | ADD | Format/Disclosure, Revisionen/Diffs/Undo/Pin/Lock/Archiv, Drafts/Staged Writes, Skripte nur via Dispatcher, Ledger/Snapshot-Verdrahtung |
| `tests/system/test_memory_skill_boundary.py` | ADD | User-Boundary-Nachweise (Abschnitt 11): privater Marker in Gruppe/Fork/Export/Delegation, Skill über TUI und Telegram anlegen/ändern/zurückrollen, konkurrierende Revision ablehnen |
| `tests/support/fake_workspace.py` | ADD | Synthetischer Workspace mit `USER.md`/`MEMORY.md`/`memory/`/`skills/` für Tests |
| `tests/manual/memory-skills-boundary.md` | ADD | Manuelles Abnahmeprotokoll (Revision/Aktion/Umgebung/Soll/Ist) |

## 6. Datenmodelle und Schnittstellen

### 6.0 Verbindliche Kontext-Typen (überall referenziert, nirgends dubliert)

Die folgenden fünf Typen werden in Abschnitt 6 und in allen Arbeitspaketen verwendet. Sie sind hier verbindlich definiert; jede Datei importiert sie von genau einem Ort (keine Dubletten, first_build/README.md §7 „Bestehender Code“):

```python
# memory/tiers.py (ADD) — ScopeContext: autorisierter Sichtbereich JEDER
# Memory-/Recall-/Search-/Skill-Leseoperation. Speichert den Phase-2-
# PrincipalRef (gateway/identity.py), NICHT nur die Policy-Projektion;
# owner_scope kommt aus principal_ref.owner_scope.
@dataclass(frozen=True)
class ScopeContext:
    principal_ref: PrincipalRef  # Phase 2, gateway/identity.py (principal_id, subject, role, channel, owner_scope)
    session: SessionKey         # storage/worker.SessionKey (account, channel, conversation, topic)
    surface: Surface            # commands/registry.Surface
    scope_kind: str             # private|group|topic|dm_foreign|delegated|fork|export
    agent_scope: str            # technischer Agent-Scope für skill_meta/knowledge_nodes/recall_events
    incognito: bool = False     # true genau für den flüchtigen Sitzungstyp (IncognitoSession)

    @property
    def principal(self) -> Principal:
        """Phase-2-Projektion auf policy/engine.Principal — reine Projektion,
        keine zweite Identität (gateway/identity.py)."""
        return PrincipalRegistry.to_policy_principal(self.principal_ref)

    @property
    def owner_scope(self) -> str:
        """Aus principal_ref.owner_scope (Phase 2) — kein eigenes Feld.
        owner_scope-Werte werden ausschließlich über
        PrincipalRegistry.make_owner_scope(owner, agent) erzeugt
        ('v1:' + kompaktes JSON-Array [owner, agent], ensure_ascii=False,
        separators=(',', ':')) und vor jedem INSERT mit
        PrincipalRegistry.validate_owner_scope geprüft; Doppelpunkt-
        Verkettungen sind unzulässig (IdentityError('invalid_owner_scope'))."""
        return self.principal_ref.owner_scope

# tools/dispatcher.py (MODIFY — ADD war Phase 3) — ToolContext: verbindlicher
# Kontext JEDES Werkzeugaufrufs; Memory-/Skill-/Knowledge-Werkzeuge erhalten
# ihn vom ToolDispatcher, niemals vom Modelltext
@dataclass(frozen=True)
class ToolContext:
    scope: ScopeContext
    turn_id: str                # aus dem laufenden Turn (Storage.begin_turn, Phase 2)
    tool_name: str              # registrierter Werkzeugname aus tools/registry.py
    call_id: str                # Phase 3: ToolCall.call_id des auslösenden Aufrufs
    model_output_context: str   # Phase 3: kanonischer JSON-Kontext der Modellausgabe
                                # (Injection-Gate/Dispatcher; flüchtig, nicht geloggt)
    cancel: asyncio.Event       # Abbruch des laufenden Turns
    clock: Clock                # core/turn.py (einzige Uhrquelle)

# core/agent.py (MODIFY) — IncognitoSession: flüchtiger Sitzungstyp, existiert
# nur im Prozess; wird niemals in SQLite, FTS, Vektoren, Logs oder Backups
# geschrieben (IncognitoGate.check_before_persist erzwingt das je Senke)
@dataclass(frozen=True)
class IncognitoSession:
    session_key: SessionKey     # flüchtige Kennung, nie persistiert
    scope: ScopeContext         # mit incognito=True
    started_at: float           # aus clock.now() — Clock.now() liefert float (core/turn.py)

# skills/drafts.py (ADD) — SkillDraft: bildet genau die Tabelle skill_drafts
# (Migration 11) ab; Entwürfe sind privat und nicht aufrufbar
@dataclass(frozen=True)
class SkillDraft:
    draft_id: str
    agent_scope: str
    slug: str
    base_version: int
    content_hash: str
    payload_path: str           # Entwurf als Datei außerhalb des aktiven Skill-Pfads
    reason: str
    status: str                 # open|published|discarded|superseded
    created_by: str
    created_at: int

# memory/knowledge.py (ADD) — KnowledgeNode: bildet genau die Tabelle
# knowledge_nodes (Migration 11) ab; opt-in (knowledge.enabled=true)
@dataclass(frozen=True)
class KnowledgeNode:
    node_id: str
    agent_scope: str
    kind: str
    label: str
    provenance: str             # owner|agent|untrusted|system
    content_hash: str
    created_at: int
```

Verwendungsverbindlichkeit: `TierLoader`, `MemoryStore.read_core`, `MemoryEngine.freeze_core`, `RecallService.search`, `SessionSearch.discover/browse`, `CompactionService.compact`, `ForgetService.forget`, `SkillEngine.build_index/read_skill/read_reference`, `SkillVersionService` und `SkillDraftService.list_drafts` nehmen `ScopeContext` bzw. `ToolContext` genau in den in den Abschnitten 6.1–6.6 genannten Signaturen entgegen; `IncognitoGate.enter` liefert `IncognitoSession`, `KnowledgeService.query` liefert `list[KnowledgeNode]`, `SkillDraftService.list_drafts` liefert `list[SkillDraft]`.

### 6.1 Tiers (`memory/tiers.py`)

```python
# memory/tiers.py
class MemoryTier(StrEnum):
    INSTRUCTIONS = "instructions"      # AGENTS.md u. a., workspace, betreibergepflegt
    CURATED_CORE = "curated_core"      # USER.md, MEMORY.md, Frozen Snapshot zu Sessionbeginn
    EPISODIC = "episodic"              # memory/YYYY-MM-DD.md, Session-Transkripte
    PROSPECTIVE = "prospective"        # Standing Intents/Cron (Owner: jobs/cron.py ab Phase 9)

@dataclass(frozen=True)
class TierContent:
    tier: MemoryTier
    source_path: str                   # relativer Workspace-Pfad
    text: str
    truncated: bool
    provenance: str                    # owner|agent|untrusted|system
    char_count: int

class TierLoader:
    def __init__(self, workspace_root: Path, scope: ScopeContext) -> None: ...
    def load(self, tier: MemoryTier) -> list[TierContent]:
        """Scope-Regel (ARCHITECTURE.md §14): Vor dem Laden Scope bestimmen.
        Im privaten Hauptchat des Eigentümers: Betreiberregeln, Identität,
        Persona und privater Core innerhalb der Prompt-Budgets. In Gruppen,
        fremden DMs, Topics und delegierten Läufen nur ausdrücklich für
        diesen Scope freigegebene Inhalte — dies gilt auch für Suche,
        Exporte, Forks, Caches und Skill-Referenzen. Bei unklarer Zuordnung
        werden keine privaten Daten geladen (fail closed). Prospective ist
        in Phase 8 leer (Cron-Store kommt in Phase 9) und wird als solche
        angezeigt, nicht still weggelassen."""
```

### 6.2 Store und Engine (`memory/store.py`, `memory/engine.py`)

```python
# memory/store.py
CORE_BUDGETS = {"MEMORY.md": 2200, "USER.md": 1375}   # Zeichen, konfigurierbar (DESIGN.md §7.2)

@dataclass(frozen=True)
class MemoryWriteResult:
    ok: bool
    error_code: str | None = None   # budget_exceeded|provenance_blocked|staged|conflict|not_found
    staged_id: str | None = None
    new_char_count: int = 0

@dataclass(frozen=True)
class MemoryPreimageRow:
    preimage_id: str
    night_id: str | None
    target_path: str
    content: str
    content_sha256: str
    revision_before: int
    trigger: str
    created_at: float

class MemoryStore:
    def __init__(self, workspace_root: Path, storage: Storage) -> None: ...
    def read_core(self, scope: ScopeContext) -> tuple[str, str]:
        """Liest USER.md und MEMORY.md innerhalb der Budgets; Überschreitung
        wird sichtbar gekürzt (Marker), nie still."""
    def write(self, target: str, operation: str, payload: str, *,
              provenance: str, agent_scope: str, expected_revision: int) -> MemoryWriteResult:
        """operation aus add|patch|remove; target aus {'USER.md','MEMORY.md','memory/YYYY-MM-DD.md'}.
        Regeln: (1) Budgetprüfung VOR dem Schreiben: Überschreitet das Ergebnis
        das Core-Budget, Rückgabe budget_exceeded — der Agent muss selbst
        konsolidieren oder entfernen; es werden nie still Einträge verworfen.
        (2) Provenance-Gate: untrusted und system werden strukturell vom
        Curated Core ferngehalten (Schreiben dorthin mit diesen Herkünften ->
        provenance_blocked); Textinhalt kann die Herkunft nicht ändern.
        (3) Preimage der vorherigen Datei vor jeder Änderung transaktional in
        `memory_preimages` sichern (`trigger='manual'`, `night_id=NULL`,
        vollständiger Inhalt und SHA-256); erst nach erfolgreicher Sicherung
        wird die neue Revision veröffentlicht.
        (4) Metadaten in memory_meta fortschreiben (content_hash, char_count,
        provenance, importance). (5) Bei memory.write_approval=true wird statt
        des Schreibens ein Staged Write in memory_staged_writes angelegt
        (Rückgabe staged mit staged_id); gestagte Änderungen überleben Neustarts."""

# memory/engine.py
@dataclass(frozen=True)
class FrozenCore:
    user_md: str
    memory_md: str
    snapshot_revision: int
    loaded_at: int

class MemoryEngine:
    def __init__(self, store: MemoryStore, storage: Storage, recall: RecallService) -> None: ...
    def freeze_core(self, scope: ScopeContext) -> FrozenCore:
        """Zu Sessionbeginn (und nach Compaction/neuem /new): Core innerhalb der
        Budgets als Frozen Snapshot für den Systemprompt einfrieren
        (Prefix-Caching). Änderungen werden sofort gespeichert, erscheinen im
        Prompt aber erst bei neuer Session oder Compaction."""
    def memory_add(self, ctx: ToolContext, target: str, text: str, importance: int = 5) -> MemoryWriteResult: ...
    def memory_patch(self, ctx: ToolContext, target: str, old: str, new: str) -> MemoryWriteResult: ...
    def memory_remove(self, ctx: ToolContext, target: str, text: str) -> MemoryWriteResult: ...
    """Die drei Methoden sind die EINZIGEN pfade, die dauerhaftes Memory erzeugen
    (Explicit-Write-only, ARCHITECTURE.md §7.7): Tool-Ergebnisse, Dateiinhalte,
    Medien, Logs, Kostenzeilen und History-Zeilen sind keine Memory-Einträge.
    Alle drei laufen als Werkzeuge über den ToolDispatcher (Policy, Approval,
    Sandbox) und erfassen die Herkunft des auslösenden Kontexts: owner nur bei
    vertrauenswürdiger Eigentümereingabe, agent bei Ableitung aus Agent-Inhalten,
    untrusted sobald ein Werkzeug Netzwerk-/Fremdinhalt geliefert hat (der Rest
    des laufenden Turns gilt dann als untrusted; die nächste Nutzernachricht
    startet frisch), system für Laufzeitanweisungen."""
```

### 6.3 Recall und Session Search (`memory/recall.py`, `memory/session_search.py`)

```python
# memory/recall.py
@dataclass(frozen=True)
class RecallHit:
    memory_id: str
    tier: MemoryTier
    handle: str                     # z. B. "MEMORY.md#L12-L15"
    text: str
    score: float
    provenance: str

class RecallService:
    def __init__(self, storage: Storage, embedder: Embedder | None, config: RecallConfig) -> None: ...
    def search(self, query: str, scope: ScopeContext, *, lane: int = 1) -> list[RecallHit]:
        """Lane 1 (ohne generativen Modellaufruf): FTS5 über memory_fts im
        autorisierten Scope; bei verfügbarer, erlaubter Embedding-Route
        ergänzend semantische Suche — die Vektorisierung der Anfrage ist ein
        eigener, budgetierter Inferenzaufruf über die Embedding-Rolle; der
        Vektorraum wird über VectorSpaceFingerprint geprüft, inkompatible
        Räume werden nie gemischt (sonst nur FTS5). Ranking: Relevanz plus
        Alter (Halbwertszeit 30 Tage) plus Wichtigkeit (importance 1–10);
        Projekt-Tags (abgeleitet vom Git-Remote) bevorzugen Erinnerungen des
        aktuellen Projekts; USER.md und Intents gelten projektübergreifend.
        Trigger-Begriffe an Core-Einträgen blenden passende Einträge als
        versteckten Kontext ein, maximal drei pro Turn; nur Core-Einträge
        sind triggerfähig, keine Tagesnotizen oder Transkripte.
        Lane 2 (Active Memory, Modi auto|always|off, Default off — PE-8-5):
        läuft vor der Antwort, wenn die Nachricht auf Vergangenes verweist und
        Lane 1 keinen starken Treffer liefert; gleiche Scope- und
        Herkunftsregeln. Jede Suche schreibt ein recall_events-Ereignis mit
        Entry-Hash, Scope und Query-Hash (SHA-256 der normalisierten Query),
        NIEMALS mit Rohquery; Retention 90 Tage; Inkognito schreibt keine
        Ereignisse."""

# memory/session_search.py
@dataclass(frozen=True)
class SessionSearchHit:
    session: SessionKey
    message_ref: tuple[str, str, str]   # (channel, account, message_id)
    role: str                            # user|assistant
    content: str                         # echte Nachricht, ungekürzt
    parent_session: SessionKey | None    # Verknüpfung bei compacteten Sessions

class SessionSearch:
    def __init__(self, storage: Storage) -> None: ...
    def discover(self, query: str, scope: ScopeContext, limit: int = 20) -> list[SessionSearchHit]: ...
    def scroll(self, hit: SessionSearchHit, *, before: int = 5, after: int = 5) -> list[SessionSearchHit]: ...
    def browse(self, scope: ScopeContext, limit: int = 20) -> list[SessionSearchHit]: ...
    """Alle drei Formen laufen über messages_fts ausschließlich im
    autorisierten Scope (Scope-Filter in der SQL-Abfrage selbst, nicht erst
    nachträglich); Ergebnisse liefern echte Nachrichten aus der Datenbank,
    ohne LLM-Zusammenfassung und ohne Kürzung; Tool-Ausgaben sind
    standardmäßig ausgefiltert (role-Filter user/assistant, Tool-Rollen nur
    auf ausdrücklichen Wunsch); Inkognito-Sessions sind konstruktionsbedingt
    nicht in messages enthalten und damit ausgeschlossen; bei Compaction
    aufgeteilte Sessions bleiben über parent_session verknüpft."""
```

### 6.4 History und Compaction (`memory/history.py`, `memory/compaction.py`)

```python
# memory/history.py
@dataclass(frozen=True)
class TrimResult:
    messages: list[dict[str, object]]
    trimmed_count: int
    remaining_turns: int
    reason: str | None          # budget|turn_limit|None
    breadcrumb_inserted: bool

class HistoryManager:
    def __init__(self, config: HistoryConfig) -> None: ...
    def apply(self, messages: list[dict[str, object]], *, budget_tokens: int,
              max_turns: int) -> TrimResult:
        """Whole-Turn-Retention: Ein Turn beginnt bei einer echten
        Nutzernachricht und umfasst Assistentenantwort sowie alle Tool-Aufrufe
        und Tool-Ergebnisse bis zur nächsten Nutzernachricht. Tool-Aufruf und
        Tool-Ergebnis werden NIE getrennt; der neueste vollständige Turn
        bleibt auch bei Limit 0 erhalten; führende Systemnachrichten bleiben
        bewahrt. Budget je Route (max_context_tokens, context_compact_ratio,
        gedeckelt durch Modellkapazität); es wird vor dem ersten
        Provideraufruf eines Turns und zwischen Tool-Schleifen getrimmt; ein
        Request, der die Kapazität trotz Trimmen überschreitet, scheitert vor
        dem Dispatch (context_overflow). Nach einem Kontextüberlauf ist ein
        reaktives Trimmen auf ~2/3 der geschätzten Größe erlaubt — ebenfalls
        nur ganze Turns. Sichtbare Kürzung: Breadcrumb vor dem ersten
        verbleibenden Turn plus HistoryTrimmed-Ereignis mit Anzahl
        verworfener Nachrichten, verbleibender Turns und Grund über
        Client-Transport und Observer. keep_tool_context_turns (Standard 2):
        ältere Tool-Ausgaben werden NUR im Provider-Request durch kompakte
        Platzhalter kollabiert; das gespeicherte Transkript bleibt vollständig
        und durchsuchbar; die Kollabierung ist sichtbar und verliert keine
        Tool-Aufruf-/Ergebnis-Zuordnung."""

# memory/compaction.py
@dataclass(frozen=True)
class CompactionResult:
    status: str                 # summarized|trimmed_fallback|noop_incognito|flush_failed_trimmed
    summary_tokens: int = 0
    cost_usd: float | None = None

class CompactionService:
    def __init__(self, history: HistoryManager, memory: MemoryEngine,
                 utility_route: ModelRouteService, budget: BudgetEnforcer,
                 config: CompactionConfig) -> None: ...
    async def compact(self, session: SessionKey, scope: ScopeContext,
                      cancel: asyncio.Event) -> CompactionResult:
        """Ablauf: (1) Inkognito? -> schreibfreier NOOP (noop_incognito), kein
        Flush, kein Summary-Compaction (first_build/README.md §7).
        (2) Memory-Flush VOR jeder Summary-Compaction: ein stiller Turn
        schreibt wichtige Inhalte in Tagesnotizen (memory/YYYY-MM-DD.md); ein
        Fehlschlag blockiert die Compaction NICHT, wird aber protokolliert
        (flush_failed_trimmed). (3) Summary-Compaction nur wenn konfiguriert
        (opt-in): token-begrenzt, abbrechbar (cancel), metered über die
        Utility-Route mit Budgetreservierung und Kostenattribution; zählt als
        Trim; das Ergebnis tritt an die Stelle des Breadcrumbs. (4) Schlägt
        die Zusammenfassung fehl oder ist sie nicht konfiguriert, fällt der
        Pfad auf sichtbares Whole-Turn-Trimmen zurück (trimmed_fallback) —
        niemals still."""
```

### 6.5 Forget, Knowledge, Inkognito (`memory/forget.py`, `memory/knowledge.py`, Inkognito-Gate)

```python
# memory/forget.py
@dataclass(frozen=True)
class ForgetResult:
    revocation_id: str            # Eintrag in protection/revocations.sqlite (einziger Löschfakt)
    invalidated: tuple[str, ...]   # z. B. ("memory_fts", "memory_meta", "knowledge_edges", "session_reimport_block")

# Alle now-Werte für record/is_revoked/assert_active in diesem Abschnitt
# stammen aus wall_clock (Unix UTC); die monotonic ToolContext.clock wird
# nicht für persistente Widerrufszeiten verwendet.
from bloodclaw.storage.revocations import RevocationService, WallClock

class ForgetService:
    def __init__(self, storage: Storage, store: MemoryStore,
                 revocations: RevocationService,
                 knowledge: KnowledgeService | None,
                 wall_clock: WallClock) -> None: ...   # Unix-UTC aus Phase 3
    def forget(self, source_ref: str, source_kind: str, scope: ScopeContext,
               principal: Principal) -> ForgetResult:
        """Reihenfolge (verbindlich): (1) Berechtigung prüfen (nur Eigentümer
        im privaten Scope). (2) Den Löschfakt AUSSCHLIESSLICH über den
        kanonischen RevocationService aus Phase 3 protokollieren — exakt die
        keyword-only Signatur des Phase-3-Vertrags:
        revocations.record(*, kind="memory_source",
        subject_kind=source_kind, subject_ref=source_ref,
        owner_scope=scope.owner_scope, reason_code="forget",
        created_at=now, expires_at=None) -> revocation_id
        (now = int(wall_clock.now()); kind ist fest "memory_source",
        subject_kind ist der lokale Typ wie "session" oder "file" —
        keine neue Kind-Vokabel) auf der geschützten
        protection/revocations.sqlite außerhalb der Restore-Wurzel.
        Die Schutz-DB speichert nur subject_hash (SHA-256 über
        kind/subject_kind/owner_scope/subject_ref mit 8-Byte-Längenprefix),
        keine Rohreferenzen; der Aufruf ist inhaltsfrei, idempotent,
        transaktional, neustartfest. Es gibt
        kein memory_tombstones in gateway.sqlite und keinen zweiten
        Schreibpfad für Löschfakten. (3) Indexierte Quellen löschen:
        memory_index-/memory_fts-/memory_meta-Zeilen zur Quelle.
        (4) Zugehörige Knowledge-Kanten entfernen (ON DELETE CASCADE plus
        explizite Prüfung). (5) Abgeleitete Artefakte invalidieren:
        Zusammenfassungen, Indizes, Caches und verknüpfte Exporte unter
        Gateway-Kontrolle anhand der Herkunft. (6) Reimport-Sperre:
        TierLoader und SessionSearch prüfen VOR JEDEM Lesen mit exakt
        revocations.is_revoked(*, kind="memory_source",
        subject_kind=source_kind, subject_ref=source_ref,
        owner_scope=scope.owner_scope, now=now) -> bool — vergessene
        Sessions und Quellen werden nie erneut eingelesen; fehlende oder
        unlesbare Schutz-DB wirft RevocationError statt False (fail closed).
        (7) Evidenz und offene Lernjobs existieren erst ab Migration 13
        (Phase 10); der ForgetService stellt den kanonischen
        Invalidierungspunkt IM SELBEN serialisierten Ablauf bereit —
        phase-10-evidence-learning.md verdrahtet dort
        LearningPipeline.invalidate_for_source(source_kind, source_ref)
        genau an dieser Stelle (Commit-Gate source_forgotten); kein
        separater Mechanismus — keine separate Tombstone-Tabelle; die
        RevocationService-Prüfung bleibt Pflicht.
        (8) Reconciliation nach Crash/Neustart (geplant): Die Schutz-DB
        besitzt KEINE Listenfunktion und keine Rohreferenzen — beim
        Gateway-Start iteriert die Reconciliation die LOKALEN Kandidaten
        aus memory_index/memory_meta/knowledge_edges und den Sessions und
        ruft für JEDEN Kandidaten is_revoked(*, kind="memory_source",
        subject_kind=<lokaler Typ>, subject_ref=<Kandidaten-Referenz>,
        owner_scope=<owner_scope des Kandidaten>, now=now) auf; abgeleitete
        Reste zu revokierten Quellen werden erneut entfernt und als
        Diagnoseereignis protokolliert (fail closed, nie still). Niemals
        versuchen, Rohquellen aus der Schutz-DB zu listen. Ältere
        Offline-Sicherungen können Inhalte enthalten; vor einer
        Wiederherstellung iteriert das Restore-Gate (Phase 16) die
        Restore-Kandidaten lokal und prüft jeden mit is_revoked gegen
        dessen owner_scope; es gibt keine Zusage für bereits extern
        zugestellte Kopien."""

# RevocationService: KEINE eigene Definition in Phase 8. Die konkrete Klasse
# wird aus src/bloodclaw/storage/revocations.py importiert (ADD Phase 3,
# Owner dieser Datei; spätere Phasen MODIFY nur bei fachlicher Erweiterung).
# memory/forget.py importiert und konsumiert sie unverändert — es gibt kein
# MODIFY an storage/revocations.py nur für diese Nutzung und keine zweite
# Protocol-/Klassendefinition (first_build/README.md §7 „Bestehender Code",
# §9 „Keine doppelte Wahrheit"). Verbindlicher Phase-3-Vertrag (keyword-only,
# exakt so aufrufen — verified gegen phase-03 Abschnitt 6):
#   record(*, kind, subject_kind, subject_ref, owner_scope, reason_code,
#          created_at, expires_at=None) -> revocation_id
#   is_revoked(*, kind, subject_kind, subject_ref, owner_scope, now) -> bool
#   assert_active(*, kind, subject_kind, subject_ref, owner_scope, now) -> None
# Für Memory-Löschfakten gilt kind="memory_source" (feste Vokabel aus Phase 3:
# approval|secret_binding|memory_source|ssh_device|pairing|grant — keine neue
# Kind-Vokabel); subject_kind ist der lokale Typ wie "session" oder "file".
# owner_scope kommt ausschließlich aus PrincipalRegistry.make_owner_scope
# (Phase 2). Die Schutz-DB enthält nur subject_hash (SHA-256 mit
# 8-Byte-Längenprefix), keine Rohreferenzen und keine Listenfunktion:
# Reconciliation/Restore iterieren lokale Kandidaten und rufen is_revoked
# je Kandidat mit dessen owner_scope auf — niemals Rohquellen aus der
# Schutz-DB listen.

# memory/knowledge.py
class KnowledgeService:
    """Opt-in Relationship Memory (knowledge.enabled=false Default). Die
    Tabellen knowledge_nodes/knowledge_edges existieren ab Migration 11,
    aber das Werkzeug knowledge wird NUR registriert, wenn enabled=true
    (sonst excluded_tools — keine Scheinfunktionalität). Erfassung
    ausschließlich explizit über die Werkzeugaktionen capture|relate|remove|
    query am ToolDispatcher; Aktivierung importiert NIEMALS automatisch
    Gespräche, Dateien oder Kanaldaten. Knoten/Kanten sind agent-scoped und
    tragen provenance; forget entfernt zugehörige Kanten (Abschnitt 6.5
    ForgetService Schritt 4)."""
    def capture(self, ctx: ToolContext, kind: str, label: str, provenance: str) -> str: ...
    def relate(self, ctx: ToolContext, from_node: str, to_node: str, relation: str, provenance: str) -> str: ...
    def remove(self, ctx: ToolContext, node_id: str) -> None: ...
    def query(self, ctx: ToolContext, label_prefix: str) -> list[KnowledgeNode]: ...

# Inkognito-Gate (in core/agent.py und gateway/server.py verdrahtet)
class IncognitoGate:
    """Inkognito ist ein eigener flüchtiger Sitzungstyp. Entscheidung VOR
    jeder Inhaltsprotokollierung. Nur in privater lokaler TUI oder
    authentifizierter privater Web-UI mit abgeschalteter Inhaltsablage
    verfügbar; auf Kanal-Flächen wird der Modus abgelehnt. Regeln:
    kein persistenter Eingangs- oder Antwortpuffer, kein Transkript, kein
    FTS-Eintrag, kein Vektor, kein Prompt-Cache auf BloodClaw-Seite, kein
    Payload-Log, kein Speicherexport, kein Lernjob, kein Backup; keine
    privaten Core-Dateien oder früheren Chats werden automatisch eingelesen
    (nur die notwendigen Betreiberregeln gelten); kein Flush vor Compaction
    (schreibfreier NOOP); keine Hintergrundarbeit, Dateiänderungen,
    externen Tools, Memory-Schreibzugriffe oder Übergaben; temporäre Daten
    werden bei Ende verworfen. Kosten, Limitverbrauch und minimale
    Sicherheitsereignisse werden weiterhin OHNE Inhaltsdaten gebucht. Ein
    externer Modellaufruf erfordert vorab eine ausdrückliche
    Zielbestätigung; es gibt keine Zusage über fremde Speicherung; bei
    fehlender Unterstützung wird der Modus abgelehnt; nach Prozessverlust
    gibt es keinen Wiederanlauf der Unterhaltung. Der Inkognito-Marker wird
    im Abnahmetest durch Compaction und Prozessabbruch geführt und darf in
    SQLite einschließlich WAL, FTS, Memory, Caches, Lernjobs, Logs oder
    Backup nicht auffindbar sein (DESIGN.md §14)."""
    def enter(self, scope: ScopeContext, principal: Principal) -> IncognitoSession: ...
    def check_before_persist(self, session: IncognitoSession, sink: str) -> bool:
        """true genau dann, wenn der Sink inkognito-schreibfrei ist;
        jeder dauerhafte Sink liefert false und der Schreibzugriff wird
        verworfen (fail closed)."""
```

### 6.6 Skills (`skills/`)

```python
# skills/frontmatter.py
@dataclass(frozen=True)
class SkillFrontmatter:
    name: str                 # eindeutiger Slug: 1–63 Zeichen, [a-z0-9-]
    description: str          # Ziel ~160 Zeichen, max. 1.024 Bytes

def parse_frontmatter(text: str) -> SkillFrontmatter:
    """Parst das YAML-Frontmatter-Subset zwischen zwei '---'-Zeilen.
    Planungsentscheidung PE-8-4: In Phase 8 wird kein externer YAML-Parser
    verwendet; das erlaubte Subset ist strikt: genau die Schlüssel 'name'
    und 'description' mit einzeiligen, doppelt oder einfach gequoteten
    oder ungequoteten Skalarwerten, keine Verschachtelung, keine Anker,
    keine Mehrzeilen-Blöcke. Alles andere -> ValueError('frontmatter_invalid').
    Name gegen Slug-Regel prüfen; Description-Bytelänge <= 1024."""

# skills/validation.py
@dataclass(frozen=True)
class ValidationReport:
    ok: bool
    errors: tuple[str, ...]      # blockierend: path_traversal|symlink|absolute_path|size_exceeded|secret_found|frontmatter_invalid|disallowed_subdir
    warnings: tuple[str, ...]    # advisory: incident_log_shape|references_sprawl|oversized_body

SKILL_MD_MAX_BYTES = 40_000
SUPPORT_FILE_MAX_BYTES = 256 * 1024
ALLOWED_SUBDIRS = ("references", "templates", "scripts", "assets")

class SkillValidator:
    def validate_bundle(self, skill_dir: Path) -> ValidationReport:
        """Prüft: SKILL.md vorhanden und <= 40.000 Bytes; Support-Dateien
        <= 256 KiB und ausschließlich in references/ templates/ scripts/
        assets/; keine absoluten Pfade, kein Path Traversal (auch nicht über
        '..'), keine Symlinks (lstat-Prüfung je Eintrag); Frontmatter valide;
        Secret-Muster-Scan über alle Textdateien (kritisch -> blockiert);
        advisory Linter: incident-log-shape, references-sprawl (> 60
        Referenzdateien), oversized-body (~24k Zeichen) — warnend, nicht
        blockierend. Skripte werden beim Validieren NIEMALS ausgeführt."""

# skills/engine.py
@dataclass(frozen=True)
class SkillIndexEntry:
    slug: str
    description: str
    origin: str                   # workspace|personal|learned|bundled|extra
    state: str                    # draft|active|stale|archived

class SkillEngine:
    """Quellen mit Präzedenz (ARCHITECTURE.md §8.1): Workspace-/Projekt-Skills
    -> persönliche/verwaltete Skills -> gelernte Workshop-Skills ->
    gebündelte Skills -> Extra-Verzeichnisse. Projektlokale Skills werden
    nicht automatisch aus beliebigen Repositories geladen; das Projekt muss
    vertrauenswürdig sein. Third-Party-Skills gelten als untrusted und
    durchlaufen vor Aktivierung den SkillValidator plus Scanner.
    Progressive Disclosure: Stufe 0 = Index (Name, Kurzbeschreibung, Ort;
    NUR dieser Index steht im Systemprompt; Index-Zeichenbudget — bei
    Überschreitung werden zuerst Beschreibungen gekürzt, dann Skills
    ausgelassen); Stufe 1 = skills_read(name) lädt die vollständige
    SKILL.md; Stufe 2 = skills_read(name, path) lädt eine einzelne
    Referenzdatei aus references/. Werkzeuge skills_list/skills_search/
    skills_read laufen über den ToolDispatcher; die Nutzung wird über
    curator.record_usage gezählt (verdrahtet, Abschnitt 6.6 Curator)."""
    def build_index(self, scope: ScopeContext, char_budget: int) -> list[SkillIndexEntry]: ...
    def read_skill(self, slug: str, scope: ScopeContext) -> str: ...
    def read_reference(self, slug: str, path: str, scope: ScopeContext) -> str: ...

# skills/versions.py
class SkillVersionService:
    def __init__(self, storage: Storage, validator: SkillValidator, curator: CuratorService,
                 workspace_root: Path) -> None: ...
    def create(self, slug: str, frontmatter: SkillFrontmatter, body: str, *,
               actor: str, scope: ScopeContext, expected_base_version: int = 0) -> int:
        """Neuanlage: Ziel muss weiterhin frei sein; Bundle vor Freigabe
        vollständig prüfen (SkillValidator); snapshot vor In-place-Änderung;
        Version 1 in skill_versions; skill_meta mit state='active' (oder
        'draft' bei Entwurf); curator.append_ledger(actor, 'create', ...)."""
    def publish_draft(self, draft_id: str, *, actor: str, expected_base_version: int,
                      expected_content_hash: str) -> int:
        """Veröffentlichung an den konkreten Diff gebunden: Basisrevision und
        Inhalts-Hash werden verglichen; Konflikt -> Entwurf bleibt erhalten,
        aktuelle Differenz wird gezeigt, erneute Bestätigung erforderlich;
        unter kurzer Schreibsperre werden Berechtigung, Abbruch, Sperre
        (locked) und Basis erneut geprüft, Preimage gesichert (Snapshot) und
        die neue Revision atomar veröffentlicht; lock verbietet dem Agenten
        jede Änderung (auch im Hintergrund), Lesen/Ausführen bleibt erlaubt."""
    def diff(self, slug: str, from_version: int, to_version: int) -> str: ...
    def rollback(self, slug: str, target_version: int, *, actor: str,
                 expected_current_version: int) -> int:
        """Rollback zeigt einen Diff und veröffentlicht nach Prüfung eine NEUE
        Revision (niemals Überschreiben der Historie); sichert zuerst die
        aktuelle Kopie (Snapshot), sodass ein Undo selbst rückgängig gemacht
        werden kann; bei fehlender Sicherung fail closed; curator-Ledger-
        Eintrag mit Vorher/Nachher-Hashes."""
    def undo(self, history_id: str, *, actor: str) -> int:
        """Nimmt die durch history_id belegte Änderung zurück; pro Skill
        werden die letzten 10 Versionen, pro Agent 500 Historieneinträge
        gehalten (ältere werden beim Einfügen entfernt)."""
    def set_pin(self, slug: str, pinned: bool, *, actor: str) -> None: ...
    def set_lock(self, slug: str, locked: bool, *, actor: str) -> None:
        """pinned und locked sind SQLite-Spalten in skill_meta, KEINE zweiten
        Metadatendateien (first_build/README.md §7). pinned schützt vor
        automatischer Stilllegung (Auswertung erst Phase 11); locked
        verbietet dem Agenten jede Änderung; nur der Betreiber hebt auf."""
    def archive(self, slug: str, *, actor: str) -> None:
        """'delete' bedeutet Archivieren: vollständig nach skills/.archive/<slug>/
        verschieben, skill_meta.state='archived', archived_at setzen;
        wiederherstellbar über restore; kein automatisches Hartlöschen."""
    def restore(self, slug: str, *, actor: str) -> None: ...
    def adopt(self, slug: str, *, actor: str) -> None:
        """Fremde/gebündelte Skills erst nach ausdrücklicher Adoption in den
        curator-verwalteten Bestand übernehmen (origin='adopted')."""

# skills/drafts.py
class SkillDraftService:
    """Entwürfe sind privat und nicht aufrufbar; Limit 50 pro Agent
    (älteste offene Entwürfe werden bei Überschreitung nicht still gelöscht,
    sondern die Neuanlage mit draft_limit_exceeded abgelehnt). Drafts
    überleben Neustarts (skill_drafts plus payload_path außerhalb des
    aktiven Skill-Pfads). Bei skills.write_approval=true wird jeder
    skill_manage-Schreibzugriff (create, patch/edit, delete, write_file,
    remove_file) als Staged Write in skill_staged_writes abgelegt und per
    Diff genehmigt oder abgelehnt; Sammelaktionen gelten nur für die
    angezeigten Revisionen."""
    def create_draft(self, slug: str, base_version: int, payload_path: Path,
                     reason: str, *, actor: str) -> str: ...
    def list_drafts(self, scope: ScopeContext, slug: str | None = None) -> list[SkillDraft]: ...
    def discard_draft(self, draft_id: str, *, actor: str) -> None: ...

# skills/scripts.py
class SkillScriptRunner:
    """Skill-Skripte (scripts/...) sind reviewbare Dateien mit deklariertem
    Zweck und laufen AUSSCHLIESSLICH über den ToolDispatcher: Der Runner
    löst den Skriptpfad innerhalb des Skill-Verzeichnisses auf (Traversal-
    und Symlink-Prüfung), prüft die deklarierte Zweckangabe und reicht einen
    shell-Werkzeugaufruf mit der Skriptdatei als Argument durch
    ToolDispatcher.dispatch — dort greifen Risk-Profil, always_ask,
    Pfad-/Command-Policy, Approval und OS-Sandbox des aufrufenden Agenten.
    Die Ausführungsumgebung erhält keine Secrets (build_minimal_env); Inline-
    Interpreter-Code ist wie in der Shell-Policy blockiert. Es gibt keinen
    direkten subprocess-Aufruf in skills/ (strukturelle Grenze, Negativtest)."""
    def run(self, ctx: ToolContext, slug: str, script: str, args: list[str]) -> ToolResult: ...

# skills/curator.py — Grundlagen, in Phase 8 vollständig verdrahtet, ohne planende Auswertung
class CuratorService:
    """Enthält ausschließlich Funktionen, die in Phase 8 aufgerufen werden:
    record_usage (bei skills_read/skills_list-Nutzung, Patch, Publish),
    append_ledger (bei JEDER Skill-Mutation durch VersionsService/DraftService/
    manuelle Befehle — append-only mit Akteur, Aktion, Evidenz-Referenz und
    Vorher/Nachher-Hashes), create_snapshot (vor jeder In-place-Änderung,
    Manifest mit Dateiliste plus SHA-256 je Datei, Ablage außerhalb des
    Workspace), restore_from_snapshot (vom Rollback verwendet; Einzel-
    Rollback stellt exakt die betroffenen Dateien wieder her und schlägt bei
    fehlender Sicherung fehl — fail closed). Die planende Auswertung
    (stale nach 14 Tagen, archived nach 30 Tagen, Skill Diet, Konsolidierung,
    Cleanup, 7-Tage-Intervall im Nachtfenster) ist NICHT Teil dieser Phase
    und kommt in Phase 11; skill_meta hält dafür bereits alle
    Telemetrie-Spalten bereit (use_count, view_count, patch_count,
    last_used_at, last_viewed_at, last_patched_at, created_at, created_by,
    state, pinned, locked, archived_at)."""
    def record_usage(self, slug: str, kind: str) -> None: ...       # kind: use|view|patch
    def append_ledger(self, slug: str, actor: str, action: str, evidence_ref: str | None,
                      before_hash: str | None, after_hash: str | None) -> str: ...
    def create_snapshot(self, slug: str, trigger: str) -> str: ...
    def restore_from_snapshot(self, snapshot_id: str) -> None: ...
```

Manueller Editor (verbindlicher Ablauf, DESIGN.md §8.1): In TUI und optionaler Web-UI unter Skills → Neu/Bearbeiten, im privaten Telegram-Dialog über `/skills create <slug>` oder `/skills edit <slug>`; der Assistent fragt Beschreibung, Anweisungen und optionale Referenzen einzeln ab; vor Veröffentlichung zeigt er den vollständigen Diff einschließlich entfernter Dateien, Prüfhinweise und Basisversion; zur Auswahl stehen Entwurf speichern, veröffentlichen, abbrechen; Abbruch lässt die aktive Fassung unverändert; die Kennung bleibt beim Bearbeiten stabil (Umbenennung nur als Kopie mit neuer Kennung plus separates Archivieren der alten Fassung); gesperrte Skills bleiben für Agenten schreibgeschützt; Skripte werden beim Speichern nie ausgeführt; manuelle Pflege bleibt auch bei abgeschaltetem automatischem Lernen verfügbar.

### 6.7 Storage-Methoden für Migration 11 (`storage/worker.py`)

```python
class Storage:
    # Memory
    def memory_meta_upsert(self, row: MemoryMetaRow) -> None: ...
    def memory_meta_get(self, memory_id: str) -> MemoryMetaRow | None: ...
    def memory_index_replace(self, memory_id: str, snippet: str) -> None: ...  # pflegt memory_fts über Trigger
    def memory_index_delete(self, memory_id: str) -> None: ...
    def memory_preimage_insert(self, row: MemoryPreimageRow) -> None: ...
    def memory_preimage_get(self, preimage_id: str) -> MemoryPreimageRow | None: ...
    def recall_event_insert(self, row: RecallEventRow) -> None: ...
    def recall_events_purge_older_than(self, days: int = 90) -> int: ...
    # KEINE tombstone_*-Methoden: Lösch-/Widerrufsfakten laufen ausschließlich
    # über src/bloodclaw/storage/revocations.py (RevocationService, Phase 3)
    def staged_write_insert(self, table: str, row: dict) -> str: ...   # table: memory_staged_writes|skill_staged_writes
    def staged_write_decide(self, table: str, staged_id: str, decision: str,
                            expected_status: str = "pending") -> bool: ...  # CAS
    # Skills
    def skill_meta_upsert(self, row: SkillMetaRow) -> None: ...
    def skill_meta_get(self, slug: str) -> SkillMetaRow | None: ...
    def skill_version_insert(self, row: SkillVersionRow) -> None: ...
    def skill_versions_list(self, slug: str, limit: int = 10) -> list[SkillVersionRow]: ...
    def skill_history_insert(self, row: SkillHistoryRow) -> None: ...
    def skill_history_trim(self, agent_scope: str, keep: int = 500) -> None: ...
    def skill_draft_insert(self, row: SkillDraftRow) -> None: ...
    def skill_draft_count_open(self, agent_scope: str) -> int: ...
    # Curator
    def curator_ledger_append(self, row: CuratorLedgerRow) -> str: ...
    def curator_snapshot_insert(self, row: CuratorSnapshotRow) -> None: ...
    def curator_snapshot_get(self, snapshot_id: str) -> CuratorSnapshotRow | None: ...
    # Knowledge
    def knowledge_node_insert(self, row: KnowledgeNodeRow) -> None: ...
    def knowledge_edge_insert(self, row: KnowledgeEdgeRow) -> None: ...
    def knowledge_edges_delete_for_node(self, node_id: str) -> None: ...
```

Alle Methoden laufen über den serialisierten Storage-Worker (eine Connection, kurze Transaktionen); CAS wo Revisionen beteiligt sind; keine Locks über Modell- oder Netzwerkaufrufe. Ab Phase 9 delegiert `storage/router.py` an denselben Worker und denselben Thread — kein zweiter Writer-Thread (first_build/README.md §5).

### 6.8 Command-Parser: `/reload` mit Unterbefehl `skills` — alle Schreibformen normalisiert (`commands/parser.py`, MODIFY)

Verbindlich vereinheitlicht mit phase-13: **Kanonisch ist genau ein Top-Level-Befehl `/reload`** (Phase 5, Konfig-Reload) **mit Unterbefehlen** — `skills` (diese Phase) bzw. `mcp` (Phase 13). Es gibt **keinen** unabhängigen Top-Level-Befehl `reload-skills`. Alle Schreibformen werden auf dasselbe Tupel normalisiert:

- `/reload skills <args>` (Leerzeichenform)
- `/reload-skills <args>` (Bindestrichform)
- `/reload_skills <args>` (Telegram-Unterstrichform, Normalisierung aus Phase 6)

→ jeweils `ParsedCommand(name="reload", args=("skills", *<args>))`. Entsprechend normalisiert Phase 13 `/reload mcp`, `/reload-mcp` auf `("reload", "mcp")`.

```python
# commands/parser.py (MODIFY)
def parse_command(text: str, *, surface: Surface, registry: CommandRegistry,
                  bot_username: str | None = None) -> ParsedCommand:
    """Zusätzliche Regel (8) nach den sieben Phase-5-Regeln —
    Reload-Normalisierung (vereinheitlicht mit phase-13):
    (a) Erster Token 'reload' + zweites Token, das einen registrierten
        Reload-Unterbefehl nennt ('skills' ab Phase 8, 'mcp' ab Phase 13)
        -> ParsedCommand(name='reload', args=(unterbefehl, *rest)).
    (b) Erster Token in {'reload-skills', 'reload_skills'} (bzw. Phase 13
        {'reload-mcp', 'reload_mcp'}) -> auf ('reload', 'skills') bzw.
        ('reload', 'mcp') normalisieren; diese Namen werden NICHT als
        eigene Top-Level-Befehle registriert.
    (c) Unbekannter Unterbefehl nach 'reload' -> CommandParseError(
        'unknown_command') mit lokalem i18n-Hinweis; kein Modellaufruf
        (Negativtest Pflicht). Mehrdeutigkeit -> 'ambiguous_alias'."""
```

Verdrahtung: Der Phase-5-`ReloadHandler` bleibt der einzige Handler für den Top-Level-Namen `reload` und **delegiert** den Unterbefehl `skills` an den `ReloadSkillsHandler` (AP-8.10, Schritt 2; Unterbefehl `mcp` ab Phase 13 an den MCP-Reload-Handler gemäß phase-13). `/reload` ohne Unterbefehl bleibt der Konfig-Reload. Tests in AP-8.10: `test_reload_skills_forms_normalize_to_subcommand`, `test_no_top_level_reload_skills_command`, `test_reload_handler_delegates_skills_subcommand`, `test_reload_unknown_subcommand_rejected_without_model_call`.

## 7. SQLite-Schema und Migration

**Reservierte Version: 11.** Vorbedingung: Version 10 angewendet. Die DDL wird als elfter Eintrag (Index 10) zum zentralen Register `MIGRATIONS: list[str]` in `storage/migrations.py` hinzugefügt; `SCHEMA_VERSION = 11`. `worker.py` importiert ausschließlich dieses Register. Der Register-Eintrag enthält genau die DDL aus dem folgenden Block; die Transaktionsumschlagung (`BEGIN IMMEDIATE`, DDL und `UPDATE schema_version SET version = 11` in einem einzigen `executescript`, `COMMIT` am Scriptende; bei Fehler `Rollback`) kommt aus `apply_migrations` aus Phase 2. Memory-Inhalte bleiben in den Markdown-Dateien des Workspace (Datenbesitz gemäß first_build/README.md §5); SQLite hält Metadaten, Indizes, Recall-State, Preimages und Staged Writes. **Lösch-/Widerrufsfakten sind bewusst NICHT Teil dieser Migration:** sie liegen ausschließlich in der geschützten `protection/revocations.sqlite` über `src/bloodclaw/storage/revocations.py` (ADD Phase 3, später MODIFY); ein `memory_tombstones` in `gateway.sqlite` wird nicht als zweite Wahrheit geführt. Skill-Inhalte liegen in `skills/<slug>/` bzw. `skills/.archive/<slug>/`; SQLite hält Metadaten und Versionszeiger.

```sql
-- === Memory: Metadaten (Inhalte bleiben in Markdown) ===
CREATE TABLE IF NOT EXISTS memory_meta (
    memory_id    TEXT PRIMARY KEY,
    tier         TEXT NOT NULL CHECK (tier IN ('instructions','curated_core','episodic','prospective')),
    source_path  TEXT NOT NULL,               -- z. B. 'MEMORY.md#L12-L15' oder 'memory/2026-12-27.md#L3-L9'
    agent_scope  TEXT NOT NULL,
    provenance   TEXT NOT NULL CHECK (provenance IN ('owner','agent','untrusted','system')),
    importance   INTEGER NOT NULL DEFAULT 5 CHECK (importance BETWEEN 1 AND 10),
    content_hash TEXT NOT NULL,
    char_count   INTEGER NOT NULL,
    project_tag  TEXT,
    created_at   INTEGER NOT NULL DEFAULT 0,
    updated_at   INTEGER NOT NULL DEFAULT 0,
    UNIQUE (tier, source_path, agent_scope)
);

-- === Memory: FTS-Index über indizierte Textauszüge ===
CREATE TABLE IF NOT EXISTS memory_index (
    rowid     INTEGER PRIMARY KEY,
    memory_id TEXT NOT NULL REFERENCES memory_meta (memory_id) ON DELETE CASCADE,
    snippet   TEXT NOT NULL                   -- indizierter Textauszug (begrenzt)
);
CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts
    USING fts5(snippet, content='memory_index', content_rowid='rowid');
CREATE TRIGGER IF NOT EXISTS memory_index_ai AFTER INSERT ON memory_index BEGIN
    INSERT INTO memory_fts(rowid, snippet) VALUES (new.rowid, new.snippet);
END;
CREATE TRIGGER IF NOT EXISTS memory_index_ad AFTER DELETE ON memory_index BEGIN
    INSERT INTO memory_fts(memory_fts, rowid, snippet)
        VALUES ('delete', old.rowid, old.snippet);
END;
CREATE TRIGGER IF NOT EXISTS memory_index_au AFTER UPDATE ON memory_index BEGIN
    INSERT INTO memory_fts(memory_fts, rowid, snippet)
        VALUES ('delete', old.rowid, old.snippet);
    INSERT INTO memory_fts(rowid, snippet) VALUES (new.rowid, new.snippet);
END;

-- === Memory: Recall-Ereignisse (Hashes statt Rohquery, Retention 90 Tage) ===
CREATE TABLE IF NOT EXISTS recall_events (
    event_id    TEXT PRIMARY KEY,
    agent_scope TEXT NOT NULL,
    entry_scope TEXT NOT NULL,                -- core|episodic|session
    query_hash  TEXT NOT NULL,                -- SHA-256 der normalisierten Query, kein Rohtext
    entry_hash  TEXT NOT NULL,
    rank        REAL NOT NULL,
    created_at  INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_recall_events_created ON recall_events (created_at);

-- === Memory: Staged Writes (memory.write_approval) ===
CREATE TABLE IF NOT EXISTS memory_staged_writes (
    staged_id     TEXT PRIMARY KEY,
    agent_scope   TEXT NOT NULL,
    operation     TEXT NOT NULL CHECK (operation IN ('add','patch','remove')),
    target_path   TEXT NOT NULL,
    base_revision INTEGER NOT NULL,
    payload       TEXT NOT NULL,              -- geplanter Inhalt/Diff, größenbegrenzt
    provenance    TEXT NOT NULL,
    requester     TEXT NOT NULL,              -- turn|manual|flush
    status        TEXT NOT NULL DEFAULT 'pending'
                  CHECK (status IN ('pending','approved','rejected','applied','superseded')),
    created_at    INTEGER NOT NULL DEFAULT 0,
    decided_at    INTEGER
);

-- === Memory: Preimages vor jeder Kern-Änderung; Phase 11 nutzt dieselbe Tabelle ===
CREATE TABLE IF NOT EXISTS memory_preimages (
    preimage_id      TEXT PRIMARY KEY,
    night_id         TEXT,                    -- NULL für manual|idle|compaction
    target_path      TEXT NOT NULL,           -- z. B. USER.md oder MEMORY.md
    content          TEXT NOT NULL,           -- vollständiger vorheriger Inhalt
    content_sha256   TEXT NOT NULL,
    revision_before  INTEGER NOT NULL,
    trigger          TEXT NOT NULL CHECK (trigger IN
        ('manual','idle','compaction','night_deep')),
    created_at       REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_memory_preimages_target
    ON memory_preimages (target_path, created_at);
CREATE INDEX IF NOT EXISTS idx_memory_preimages_night
    ON memory_preimages (night_id, target_path);

-- === Skills: Metadaten (pinned/locked als Spalten, keine zweiten Metadateien) ===
CREATE TABLE IF NOT EXISTS skill_meta (
    slug           TEXT PRIMARY KEY CHECK (length(slug) BETWEEN 1 AND 63),
    agent_scope    TEXT NOT NULL,
    origin         TEXT NOT NULL,             -- manual|learned|adopted|bundled|third_party|project
    state          TEXT NOT NULL DEFAULT 'draft'
                   CHECK (state IN ('draft','active','stale','archived')),
    pinned         INTEGER NOT NULL DEFAULT 0 CHECK (pinned IN (0,1)),
    locked         INTEGER NOT NULL DEFAULT 0 CHECK (locked IN (0,1)),
    current_version INTEGER NOT NULL DEFAULT 0,
    content_hash   TEXT NOT NULL DEFAULT '',
    path           TEXT NOT NULL,             -- skills/<slug>/ oder skills/.archive/<slug>/
    created_by     TEXT NOT NULL,
    created_at     INTEGER NOT NULL DEFAULT 0,
    updated_at     INTEGER NOT NULL DEFAULT 0,
    archived_at    INTEGER,
    use_count      INTEGER NOT NULL DEFAULT 0,
    view_count     INTEGER NOT NULL DEFAULT 0,
    patch_count    INTEGER NOT NULL DEFAULT 0,
    last_used_at   INTEGER,
    last_viewed_at INTEGER,
    last_patched_at INTEGER
);

-- === Skills: Versionen (unveränderliche Snapshots außerhalb des Workspace) ===
CREATE TABLE IF NOT EXISTS skill_versions (
    slug          TEXT NOT NULL,
    version       INTEGER NOT NULL,
    content_hash  TEXT NOT NULL,
    snapshot_path TEXT NOT NULL,
    message       TEXT NOT NULL DEFAULT '',
    created_by    TEXT NOT NULL,
    created_at    INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (slug, version),
    FOREIGN KEY (slug) REFERENCES skill_meta (slug)
);

-- === Skills: Historie (500 Einträge je Agent, Trimming beim Einfügen) ===
CREATE TABLE IF NOT EXISTS skill_history (
    history_id  TEXT PRIMARY KEY,
    agent_scope TEXT NOT NULL,
    slug        TEXT NOT NULL,
    action      TEXT NOT NULL,                -- create|patch|publish|rollback|pin|lock|archive|restore|adopt|undo
    from_version INTEGER,
    to_version  INTEGER,
    actor       TEXT NOT NULL,
    evidence_ref TEXT,
    created_at  INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_skill_history_scope ON skill_history (agent_scope, created_at);

-- === Skills: Entwürfe (Limit 50 je Agent) ===
CREATE TABLE IF NOT EXISTS skill_drafts (
    draft_id     TEXT PRIMARY KEY,
    agent_scope  TEXT NOT NULL,
    slug         TEXT NOT NULL,
    base_version INTEGER NOT NULL,
    content_hash TEXT NOT NULL,
    payload_path TEXT NOT NULL,               -- Entwurf als Datei außerhalb des aktiven Pfads
    reason       TEXT NOT NULL DEFAULT '',
    status       TEXT NOT NULL DEFAULT 'open'
                 CHECK (status IN ('open','published','discarded','superseded')),
    created_by   TEXT NOT NULL,
    created_at   INTEGER NOT NULL DEFAULT 0
);

-- === Skills: Staged Writes (skills.write_approval) ===
CREATE TABLE IF NOT EXISTS skill_staged_writes (
    staged_id     TEXT PRIMARY KEY,
    agent_scope   TEXT NOT NULL,
    slug          TEXT NOT NULL,
    operation     TEXT NOT NULL CHECK (operation IN ('create','patch','edit','delete','write_file','remove_file')),
    base_version  INTEGER NOT NULL,
    payload       TEXT NOT NULL,
    requester     TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'pending'
                  CHECK (status IN ('pending','approved','rejected','applied','superseded')),
    created_at    INTEGER NOT NULL DEFAULT 0,
    decided_at    INTEGER
);

-- === Curator: append-only Ledger ===
CREATE TABLE IF NOT EXISTS curator_ledger (
    ledger_id    TEXT PRIMARY KEY,
    agent_scope  TEXT NOT NULL,
    slug         TEXT NOT NULL,
    actor        TEXT NOT NULL,               -- user|agent|manual
    action       TEXT NOT NULL,
    evidence_ref TEXT,
    before_hash  TEXT,
    after_hash   TEXT,
    created_at   INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_curator_ledger_slug ON curator_ledger (slug, created_at);

-- === Curator: Snapshots vor In-place-Änderungen ===
CREATE TABLE IF NOT EXISTS curator_snapshots (
    snapshot_id   TEXT PRIMARY KEY,
    agent_scope   TEXT NOT NULL,
    slug          TEXT NOT NULL,
    trigger       TEXT NOT NULL,              -- publish|rollback|manual_edit
    manifest_hash TEXT NOT NULL,              -- SHA-256 über Dateiliste plus Datei-Hashes
    storage_path  TEXT NOT NULL,              -- außerhalb des Workspace
    created_at    INTEGER NOT NULL DEFAULT 0
);

-- === Knowledge Graph (opt-in; Nutzung nur bei knowledge.enabled=true) ===
CREATE TABLE IF NOT EXISTS knowledge_nodes (
    node_id      TEXT PRIMARY KEY,
    agent_scope  TEXT NOT NULL,
    kind         TEXT NOT NULL,
    label        TEXT NOT NULL,
    provenance   TEXT NOT NULL CHECK (provenance IN ('owner','agent','untrusted','system')),
    content_hash TEXT NOT NULL,
    created_at   INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS knowledge_edges (
    edge_id     TEXT PRIMARY KEY,
    agent_scope TEXT NOT NULL,
    from_node   TEXT NOT NULL REFERENCES knowledge_nodes (node_id) ON DELETE CASCADE,
    to_node     TEXT NOT NULL REFERENCES knowledge_nodes (node_id) ON DELETE CASCADE,
    relation    TEXT NOT NULL,
    provenance  TEXT NOT NULL,
    created_at  INTEGER NOT NULL DEFAULT 0,
    UNIQUE (from_node, to_node, relation)
);
```

**Begründung im Umfang:** Genau der reservierte Umfang der Version 11 (Memory-Metadaten/Recall/Staged Writes/Preimages, Skills/Versionen/Drafts/Curator, Knowledge Graph) — **ohne** Tombstone-Tabellen: Der Lösch-/Widerrufsfakt liegt ausschließlich in `protection/revocations.sqlite` (Owner `src/bloodclaw/storage/revocations.py`, Phase 3). Die Knowledge-Tabellen existieren unabhängig vom Opt-in-Schalter, aber das zugehörige Werkzeug wird nur bei `knowledge.enabled=true` registriert (wie die reservierten Such-Spalten in Migration 8: Schema-Reservierung ohne Scheinfunktionalität, dokumentiert in Abschnitt 6.5).

**Upgrade-Pfad:** `Storage.open()` ruft `apply_migrations` (Phase 2). Für eine Datenbank auf Version 10 führt `apply_migrations` genau den elften Register-Eintrag in einem einzigen `executescript` aus, das `BEGIN IMMEDIATE`, die DDL aus Abschnitt 7 und `UPDATE schema_version SET version = 11` umschließt, mit `COMMIT` am Scriptende; bei jedem Fehler `Rollback` und `StorageError('migration_failed')`. Bestehende Tabellen bleiben unverändert; `memory_fts` wird initial leer angelegt und beim ersten Index-Lauf aus den Markdown-Dateien befüllt (Rebuild-Pfad in AP-8.3).

**Interrupt-Pfad:** Da DDL und `schema_version`-Update in demselben `executescript` mit `BEGIN IMMEDIATE`/`COMMIT` laufen, hinterlässt ein Abbruch entweder den vollständigen Stand vor Version 11 (Rollback) oder den vollständigen Stand 11 — niemals DDL ohne Versionsupdate oder umgekehrt. Ein Neustart führt den Register-Eintrag erneut aus; die DDL ist idempotent (`IF NOT EXISTS`).

**Rollback-Pfad:** Keine automatische Rückmigration. Rückweg: Schreibzugriffe stoppen, Gateway kontrolliert stoppen, Bestand samt WAL **und den Workspace** (Markdown-Dateien, skills/) sichern, letzte kompatible Version (Schema 10) mit verifizierter Sicherung isoliert starten; die neuen Tabellen bleiben in der gesicherten Datei erhalten und werden vom alten Binary ignoriert. Da Memory- und Skill-Inhalte in Dateien liegen, bleibt der fachliche Bestand bei einem Code-Rollback vollständig erhalten; nur die Metadaten-Sicht entfällt. Vor dem Umschalten Zeilenzahlen und Stichproben vergleichen; gestagte Writes (`pending`) vor dem Rückstart sichtbar exportieren. Die `protection/revocations.sqlite` wird bei einem Rollback **nicht** angetastet — Revocation-Einträge werden niemals aus einem alten Backup reaktiviert und bleiben über Code-Rollbacks hinweg wirksam.

**Probe:** Migration an einer Kopie proben (Upgrade von v10, Interrupt, Neustart), danach Funktionstests: Memory-FTS-Rebuild aus einem synthetischen Workspace, Skill-Anlage mit Version 1, `forget` mit Protokollierung im `RevocationService` und anschließender Suchprüfung (keine Treffer mehr, Reimport gesperrt).

## 8. Arbeitspakete

Reihenfolge verbindlich. Änderungen an `storage/worker.py`, `storage/migrations.py`, `commands/registry.py`, `core/agent.py`, `core/context.py` werden vor den abhängigen Paketen gemergt (first_build/README.md §3).

---

### AP-8.1 Migration 11 und Storage-Erweiterung

- **Voraussetzungen/Dateien:** Phase 7 abgeschlossen (Version 10). Dateien: `src/bloodclaw/storage/migrations.py` (MODIFY), `src/bloodclaw/storage/worker.py` (MODIFY), `tests/component/test_storage.py` (MODIFY). Erstes Paket dieser Phase: synchronisiert die Planungsentscheidungen PE-8-1 bis PE-8-6 aus Abschnitt 13 in `ARCHITECTURE.md`/`DESIGN.md`/`COMMANDS.md`/`first_build/README.md`.
- **Implementierungsschritte:** Zentrales Register `MIGRATIONS` um den elften Eintrag mit der DDL exakt nach Abschnitt 7 ergänzen (Index 10, alle dort aufgeführten Tabellen einschließlich `memory_preimages` und `memory_fts` mit Triggern); `SCHEMA_VERSION = 11`; alle Storage-Methoden aus Abschnitt 6.7 implementieren (CAS bei Revisionen, `ON DELETE CASCADE` bei Knowledge-Kanten, History-Trimming auf 500 Einträge je Agent beim Einfügen).
- **Produktive Verdrahtung:** Alle folgenden Pakete nutzen ausschließlich diese Methoden; kein direkter SQL-Zugriff außerhalb des Storage-Workers.
- **Fehlerbehandlung/Sicherheitsgrenzen:** CHECK-Constraints erzwingen Provenance-/Status-/Tier-Werte; `recall_events` enthält konstruktionsbedingt keine Rohquery-Spalte; es existiert konstruktionsbedingt **keine** Tombstone-Tabelle und keine `tombstone_*`-Storage-Methode (struktureller Nachweis über die Spaltenliste von Abschnitt 7 und Abschnitt 6.7) — Löschfakten laufen ausschließlich über den Phase-3-`RevocationService`.
- **Tests:** `tests/component/test_storage.py`: `test_migration_11_from_v10_copy`, `test_migration_11_interrupt_resume` (Prozessabbruch während des Version-11-Scripts → Rollback auf v10 oder vollständiger Stand 11, niemals halb; Neustart idempotent), `test_memory_fts_trigger_sync` (Insert/Update/Delete auf `memory_index` spiegelt sich in `memory_fts`), `test_recall_events_no_raw_query_column` (PRAGMA table_info enthält kein query-Textfeld), `test_no_tombstone_table_exists` (struktureller Negativtest: `sqlite_master` enthält kein `memory_tombstones`), `test_staged_write_cas`, `test_skill_history_trim_500`, `test_knowledge_cascade_delete`, `test_skill_meta_pinned_locked_columns`. Negativ: unzulässiger Provenance-Wert → `StorageError('constraint_violation')`.
- **Akzeptanzkriterien:** (1) v10-Kopie migriert ohne Datenverlust; (2) FTS-Trigger synchron; (3) CAS und Cascades nachgewiesen; (4) Doku-Abgleich PE-8-1..P8-6 im selben PR.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_storage.py`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (CLI `bloodclaw gateway status` zeigt `schema_version: 11`; Migrationsprobe-Protokoll)

---

### AP-8.2 Memory-Tiers, Store und Engine

**Zusätzliche Abnahme** — Die bestehende Workspace-Einrichtung verwenden. Die Editor- und Lernnachweise aus Abschnitt L gelten zusätzlich für AP-8.6–10. [Vertrag W](coverage.md#w--workspace-und-identität).

- **Voraussetzungen/Dateien:** AP-8.1. Dateien: `src/bloodclaw/memory/tiers.py`, `store.py`, `engine.py`, `__init__.py` (ADD; Zielpfad-Gate gemäß README §1 für jeden Pfad), `tests/component/test_memory_tiers.py`, `test_memory_store.py`, `test_memory_engine.py` (ADD), `tests/support/fake_workspace.py` (ADD).
- **Implementierungsschritte:** `TierLoader` mit Scope-Regel (Abschnitt 6.1); `MemoryStore` mit Budgetdurchsetzung 2.200/1.375 Zeichen, Preimage vor jeder Änderung, Metadaten-Pflege; `MemoryEngine` mit `freeze_core` (Frozen Snapshot zu Sessionbeginn) und den drei Werkzeug-Methoden `memory_add`/`memory_patch`/`memory_remove` als Dispatcher-Werkzeuge mit Provenance-Erfassung und Staged-Write-Pfad bei `memory.write_approval=true`.
- **Produktive Verdrahtung:** `AgentCore.run` (AP-8.10 Verdrahtung, Schnittstelle hier eingefroren) ruft `freeze_core` zu Sessionbeginn und reicht die drei Memory-Werkzeuge über `tools/registry.py` an den `ToolDispatcher`; der Frozen Core geht in den Systemprompt; Änderungen erscheinen im Prompt erst bei neuer Session oder Compaction (Test: schreiben, Prompt unverändert, `/new`, Prompt aktualisiert).
- **Fehlerbehandlung/Sicherheitsgrenzen:** Budgetüberschreitung → `budget_exceeded` mit sichtbarer Meldung, nie stilles Verwerfen; `untrusted`/`system` → `provenance_blocked` beim Schreiben in den Curated Core (strukturell, nicht per Score); Textinhalt ändert nie die Herkunft; sobald ein Werkzeug Netzwerk-/Fremdinhalt geliefert hat, gilt der Rest des Turns als `untrusted`; nur explizite Memory-Schreiboperationen erzeugen Memory (Negativtest: Tool-Ergebnis erzeugt keinen memory_meta-Eintrag).
- **Tests:** `test_memory_tiers.py`: `test_four_tiers_loadable`, `test_scope_blocks_private_core_in_group`, `test_prospective_empty_until_phase9_visible`, `test_unclear_scope_loads_nothing_private`. `test_memory_store.py`: `test_budget_2200_enforced`, `test_budget_1375_enforced`, `test_budget_exceeded_returns_error_no_silent_drop`, `test_preimage_before_change`, `test_truncation_visible`. `test_memory_engine.py`: `test_frozen_core_snapshot_at_session_start`, `test_change_visible_only_after_new_session`, `test_provenance_owner_agent_untrusted_system`, `test_untrusted_blocked_from_core`, `test_turn_tainted_after_network_tool`, `test_explicit_write_only_no_memory_from_tool_result`, `test_staged_write_when_approval_enabled`, `test_staged_write_survives_restart`.
- **Akzeptanzkriterien:** (1) Vier Tiers mit Scope-Grenzen; (2) Budgets 2.200/1.375 erzwungen mit Fehler statt stillem Verlust; (3) Frozen Core nachweisbar; (4) Provenance-Gate strukturell; (5) Explicit-Write-only nachgewiesen.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_memory_tiers.py tests/component/test_memory_store.py tests/component/test_memory_engine.py`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (TUI-Systemtest: Memory-Werkzeug schreibt in `MEMORY.md`; Budgetfehler sichtbar; Protokoll `tests/manual/memory-skills-boundary.md`)

---

### AP-8.3 Recall und Session Search

- **Voraussetzungen/Dateien:** AP-8.2. Dateien: `src/bloodclaw/memory/recall.py`, `session_search.py` (ADD), `tests/component/test_recall.py`, `test_session_search.py` (ADD).
- **Implementierungsschritte:** `RecallService.search` nach Abschnitt 6.3 (FTS5 über `memory_fts` im Scope; optionale Embedding-Route mit `VectorSpaceFingerprint`-Prüfung und budgetierter Query-Vektorisierung; Ranking Relevanz plus 30-Tage-Halbwertszeit plus Importance 1–10; Projekt-Tags; Trigger max. 3 pro Turn nur aus Core; Lane 2 mit Modi auto/always/off und Default off — PE-8-5; `recall_events` mit Query-Hash statt Rohquery, 90-Tage-Retention über `recall_events_purge_older_than`, Inkognito schreibt keine Ereignisse); initialer FTS-Rebuild aus dem Workspace; `SessionSearch` mit Discovery/Scroll/Browse nach Abschnitt 6.3 (Scope-Filter in der SQL-Abfrage, echte Nachrichten, Tool-Ausgaben standardmäßig ausgefiltert, Parent-Verknüpfung, Inkognito konstruktionsbedingt ausgeschlossen).
- **Produktive Verdrahtung:** `AgentCore.run` ruft Lane 1 vor jedem Turn (und Lane 2 je Modus); `session_search` wird als Werkzeug über den Dispatcher angeboten; die TUI-Session-Suche (Phase 5 `/resume search`) wird auf `SessionSearch.discover` umgestellt.
- **Fehlerbehandlung/Sicherheitsgrenzen:** Suchergebnisse werden nie automatisch in den Curated Core kopiert; inkompatible Vektorräume werden nie gemischt (Fingerprint-Vergleich, sonst nur FTS5); Scope-Verletzung liefert dieselbe Ausgabe wie Nicht-Vorhandensein (fremde Objekte bleiben unsichtbar); Recall-Ereignisse enthalten keine Rohqueries (struktureller Test aus AP-8.1 plus Inhaltstest).
- **Tests:** `test_recall.py`: `test_fts_recall_without_model_call`, `test_ranking_relevance_age_importance`, `test_half_life_30_days`, `test_trigger_max_three_per_turn_core_only`, `test_project_tag_preferred`, `test_embedding_fingerprint_mismatch_falls_back_to_fts`, `test_recall_event_stores_hash_not_raw_query`, `test_recall_retention_90_days`, `test_incognito_writes_no_recall_event`, `test_lane2_modes_off_default` (PE-8-5), `test_search_results_never_auto_promoted_to_core`. `test_session_search.py`: `test_discover_returns_real_messages`, `test_scroll_around_hit`, `test_browse_recent`, `test_tool_outputs_filtered_by_default`, `test_scope_filter_in_sql`, `test_foreign_sessions_invisible`, `test_parent_link_after_compaction`, `test_incognito_not_in_index`.
- **Akzeptanzkriterien:** (1) Lane 1 ohne Modellaufruf nachweisbar; (2) Ranking und Trigger regelkonform; (3) Hashes statt Rohquery; (4) Session Search liefert echte Nachrichten im Scope; (5) Inkognito ausgeschlossen.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_recall.py tests/component/test_session_search.py`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (TUI: Session-Suche findet eine echte frühere Nachricht und scrollt dazu; Protokoll `tests/manual/memory-skills-boundary.md`)

---

### AP-8.4 History und Compaction

- **Voraussetzungen/Dateien:** AP-8.2, AP-8.3. Dateien: `src/bloodclaw/memory/history.py`, `compaction.py` (ADD), `src/bloodclaw/core/context.py` (MODIFY), `src/bloodclaw/core/agent.py` (MODIFY), `tests/component/test_history.py`, `test_compaction.py` (ADD).
- **Implementierungsschritte:** `HistoryManager.apply` exakt nach Abschnitt 6.4 (Whole-Turn-Erkennung, Budget je Route, Trim vor erstem Provideraufruf und zwischen Tool-Schleifen, reaktives 2/3-Trimmen nach Kontextüberlauf, Breadcrumb plus `HistoryTrimmed`-Ereignis mit counts und Grund, `keep_tool_context_turns=2` request-seitige Kollabierung mit sichtbarer Markierung und erhaltener Call/Result-Zuordnung); `CompactionService.compact` exakt nach Abschnitt 6.4 (Inkognito-NOOP, Memory-Flush vor Summary, Fehlschlag blockiert nicht aber protokolliert, Summary token-begrenzt/abbrechbar/metered über Utility-Route mit Budgetreservierung, Fallback auf sichtbares Trimmen); `ContextBuilder` delegiert an `HistoryManager`; `AgentCore.run` bindet Flush und Compaction ein.
- **Produktive Verdrahtung:** Jeder Turn durchläuft `HistoryManager.apply` vor dem Provideraufruf; `/compact` (AP-8.10) und automatischer Kontextüberlauf rufen `CompactionService.compact`; das `HistoryTrimmed`-Ereignis geht an Observer und TUI (Breadcrumb-Anzeige in `ChatView`).
- **Fehlerbehandlung/Sicherheitsgrenzen:** Tool-Call und Tool-Result werden nie getrennt (struktureller Test); neuester Turn bleibt bei Limit 0; führende Systemnachrichten bleiben; Request über Kapazität trotz Trimmen scheitert vor Dispatch (`context_overflow`); Kürzung ist nie still; Summary-Schlagfehl → sichtbarer Fallback; Inkognito → kein Flush, keine Summary.
- **Tests:** `test_history.py`: `test_whole_turns_never_split_tool_pair`, `test_newest_turn_kept_at_limit_zero`, `test_leading_system_preserved`, `test_budget_trim_before_first_call`, `test_trim_between_tool_loops`, `test_breadcrumb_and_history_trimmed_event`, `test_event_contains_counts_and_reason`, `test_keep_tool_context_turns_request_side_only` (gespeichertes Transkript unverändert vollständig), `test_collapse_keeps_call_result_association`, `test_overflow_before_dispatch_when_untrimable`, `test_reactive_two_thirds_trim_whole_turns`. `test_compaction.py`: `test_flush_runs_before_summary`, `test_flush_failure_does_not_block_but_logged`, `test_summary_metered_and_abortable`, `test_summary_failure_visible_fallback`, `test_summary_replaces_breadcrumb`, `test_incognito_compact_is_write_free_noop`, `test_no_summary_when_not_configured`.
- **Akzeptanzkriterien:** (1) Whole-Turn-Garantie strukturell getestet; (2) Breadcrumb plus Ereignis nachweisbar; (3) request-seitige Kollabierung ohne Transkriptverlust; (4) Flush-vor-Compaction und Fallback nachgewiesen; (5) Inkognito-NOOP.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_history.py tests/component/test_compaction.py`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (TUI-Systemtest: langer Verlauf erzeugt sichtbaren Breadcrumb in `ChatView` und `HistoryTrimmed` im JSONL; Protokoll `tests/manual/memory-skills-boundary.md`)

---

### AP-8.5 Forget, Knowledge und Inkognito

- **Voraussetzungen/Dateien:** AP-8.2, AP-8.3, Phase 3 (`src/bloodclaw/storage/revocations.py` mit der konkreten Klasse `RevocationService` und `WallClock`/`SystemWallClock` auf der geschützten `protection/revocations.sqlite` — ADD Phase 3; Phase 8 **importiert und konsumiert** die Klasse unverändert, kein MODIFY an `storage/revocations.py` für diese Nutzung, keine zweite Definition). Dateien: `src/bloodclaw/memory/forget.py`, `knowledge.py` (ADD), Inkognito-Gate in `src/bloodclaw/core/agent.py` und `src/bloodclaw/gateway/server.py` (MODIFY), `tests/component/test_forget.py`, `test_knowledge.py`, `test_incognito.py` (ADD).
- **Implementierungsschritte:** `ForgetService.forget` exakt nach Abschnitt 6.5 (Berechtigung; `now` ausschließlich aus injizierter `WallClock` (Unix UTC), nie aus der monotonic `Clock`; Löschfakt ausschließlich über `revocations.record(*, kind="memory_source", subject_kind=source_kind, subject_ref=source_ref, owner_scope=scope.owner_scope, reason_code="forget", created_at=now, expires_at=None)` auf `protection/revocations.sqlite`; Löschen der indexierten Quellen; Invalidierung abgeleiteter Artefakte inkl. Knowledge-Kanten; Reimport-Sperre über `revocations.is_revoked(*, kind="memory_source", subject_kind=…, subject_ref=…, owner_scope=…, now=now)` in `TierLoader`/`SessionSearch`; geplanter Reconciliation-Lauf beim Gateway-Start über lokale Kandidaten (keine Listenfunktion der Schutz-DB); kanonischer Invalidierungspunkt für Evidenz/offene Lernjobs, den Phase 10 mit `LearningPipeline.invalidate_for_source` verdrahtet); `KnowledgeService` mit capture/relate/remove/query nur bei `knowledge.enabled=true` (Werkzeugregistrierung sonst ausgeschlossen); `IncognitoGate` mit Eintrittsprüfung (nur private TUI/authentifizierte private Web-UI, auf Kanälen abgelehnt), Persistenz-Gate vor jedem Sink, schreibfreiem Flush-NOOP, Verwerfen temporärer Daten bei Ende, Kostenbuchung ohne Inhalt, externer Modellaufruf nur mit vorheriger ausdrücklicher Zielbestätigung.
- **Produktive Verdrahtung:** `/memory forget <id>` (AP-8.10) und die TUI-Memory-Ansicht rufen `ForgetService`; `TierLoader` und `SessionSearch` prüfen vor jedem Lesen `revocations.is_revoked(*, kind="memory_source", subject_kind=…, subject_ref=…, owner_scope=…, now=now)` (Reimport-Sperre); `/incognito on|status|off` schaltet den flüchtigen Sitzungstyp; das Knowledge-Werkzeug erscheint nur bei Opt-in im Werkzeugregister.
- **Fehlerbehandlung/Sicherheitsgrenzen:** Revocation-Einträge ohne Klartext; kein `memory_tombstones` und kein zweiter Schreibpfad für Löschfakten; vergessene Sessions werden nie erneut eingelesen; Knowledge ohne Opt-in nicht registriert und nie automatisch befüllt; Inkognito lehnt auf nicht privaten Flächen ab; nach Prozessverlust kein Wiederanlauf; keine Zusage über externe Speicherung; Missing-Support → Modus ablehnen.
- **Tests:** `test_forget.py`: `test_revocation_recorded_in_protection_db` (Eintrag in `protection/revocations.sqlite`, kein Klartext, kein Eintrag in `gateway.sqlite`), `test_revocation_uses_wall_clock_after_restart`, `test_index_entries_removed`, `test_session_reimport_blocked` (erneutes Lesen nach Neustart über `is_revoked` gesperrt), `test_derived_summaries_invalidated`, `test_knowledge_edges_removed`, `test_forget_requires_owner_private_scope`, `test_reconciliation_after_restart_removes_derived_leftovers` (abgeleiteter Rest zu revokierter Quelle wird beim Start erneut entfernt und protokolliert), `test_restore_gate_notes_separate_source` (Dokumentations-/Schnittstellentest für Phase 16). `test_knowledge.py`: `test_disabled_tool_not_registered`, `test_enabled_capture_explicit_only`, `test_no_automatic_import_from_conversations`, `test_agent_scoped_and_provenance`, `test_forget_removes_edges`. `test_incognito.py`: `test_marker_absent_in_sqlite_including_wal`, `test_marker_absent_in_fts_memory_caches_logs`, `test_no_transcript_no_vector_no_payload_log`, `test_flush_is_write_free_noop`, `test_no_background_work_no_memory_writes`, `test_cost_booked_without_content`, `test_external_call_requires_target_confirmation`, `test_channel_surface_rejected`, `test_no_restart_after_process_loss`, `test_temp_data_discarded_on_end` (Marker durch Compaction und Prozessabbruch führen — DESIGN.md §14).
- **Akzeptanzkriterien:** (1) Forget invalidiert nachweisbar inkl. Reimport-Sperre; (2) Knowledge strikt opt-in und explizit; (3) Inkognito-Marker in keiner dauerhaften Senke auffindbar (inkl. WAL); (4) Kostenbuchung ohne Inhalt bleibt.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_forget.py tests/component/test_knowledge.py tests/component/test_incognito.py`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (TUI-Systemtest: Inkognito-Dialog mit sichtbarem Hinweis, Marker-Suche im Dateisystem und in SQLite nach Sitzungsende; Protokoll `tests/manual/memory-skills-boundary.md`)

---

### AP-8.6 Skill-Format, Validierung und Engine

- **Voraussetzungen/Dateien:** AP-8.1. Dateien: `src/bloodclaw/skills/frontmatter.py`, `validation.py`, `engine.py`, `__init__.py` (ADD), `tests/component/test_skills_engine.py` (ADD).
- **Implementierungsschritte:** `parse_frontmatter` für das strikte Subset (PE-8-4); `SkillValidator.validate_bundle` mit allen blockierenden und advisory Regeln (Abschnitt 6.6); `SkillEngine` mit Präzedenzordnung, Index-Budget (erst Beschreibungen kürzen, dann auslassen), `skills_list`/`skills_search`/`skills_read` als Dispatcher-Werkzeuge, Nutzungszählung über `CuratorService.record_usage` (Verdrahtung mit AP-8.9, Schnittstelle hier eingefroren).
- **Produktive Verdrahtung:** `AgentCore.run` nimmt den Skill-Index (Stufe 0) in den Systemprompt auf; `skills_read` lädt Stufe 1/2 bei Bedarf über den Dispatcher; projektlokale Skills nur aus vertrauenswürdigen Projekten; Third-Party-Skills durchlaufen Validator plus Scanner vor Aktivierung.
- **Fehlerbehandlung/Sicherheitsgrenzen:** Slug-/Größen-/Pfadregeln blockierend; Symlinks und Traversal abgelehnt; Secret-Funde blockieren; Skripte werden beim Validieren nie ausgeführt; advisory Linter warnend (incident-log-shape, references-sprawl > 60, oversized-body ~24k); unbekannte Frontmatter-Schlüssel → `frontmatter_invalid`.
- **Tests:** `test_skills_engine.py`: `test_frontmatter_subset_valid`, `test_frontmatter_rejects_nested_yaml`, `test_slug_rules`, `test_description_byte_limit_1024`, `test_skill_md_size_limit_40000`, `test_support_file_limit_256k`, `test_path_traversal_rejected`, `test_symlink_rejected`, `test_absolute_path_rejected`, `test_disallowed_subdir_rejected`, `test_secret_scan_blocks`, `test_advisory_linter_warns_not_blocks`, `test_precedence_workspace_over_bundled`, `test_project_skill_requires_trusted_project`, `test_third_party_requires_scan`, `test_index_budget_truncates_descriptions_first`, `test_progressive_disclosure_level_0_1_2`, `test_scripts_never_executed_during_validation`, `test_usage_counted_via_curator`.
- **Akzeptanzkriterien:** (1) Format- und Sicherheitsregeln blockierend nachgewiesen; (2) Präzedenz und Disclosure funktionieren; (3) Index-Budget regelkonform; (4) Nutzungstelemetrie verdrahtet.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_skills_engine.py`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (TUI: Skill-Index erscheint im Prompt-Kontext; `skills_read` lädt SKILL.md auf Anfrage; Protokoll `tests/manual/memory-skills-boundary.md`)

---

### AP-8.7 Skill-Versionen, Drafts und manueller Editor

- **Voraussetzungen/Dateien:** AP-8.6, AP-8.9 (Curator-Schnittstelle steht). Dateien: `src/bloodclaw/skills/versions.py`, `drafts.py` (ADD), `tests/component/test_skills_versions.py`, `test_skills_drafts.py` (ADD), TUI/Telegram-Editor-Ansichten in `src/bloodclaw/tui/settings.py` und `src/bloodclaw/channels/telegram.py` (MODIFY).
- **Implementierungsschritte:** `SkillVersionService` exakt nach Abschnitt 6.6 (create mit Freiheitsprüfung, publish_draft mit Revisions- und Hash-Bindung plus Konfliktbehandlung, diff, rollback als neue Revision mit Preimage, undo mit 10 Versionen/500 Historieneinträgen, pin/lock als SQLite-Spalten, archive nach `.archive/`, restore, adopt); `SkillDraftService` mit Limit 50 (Neuanlage bei Überschreitung ablehnen statt still löschen), privaten, nicht aufrufbaren Entwürfen, Staged Writes bei `skills.write_approval`; manueller Editor-Ablauf exakt nach Abschnitt 6.6 (einzelne Abfragen, voller Diff vor Veröffentlichung, Optionen Entwurf/veröffentlichen/abbrechen, stabile Kennung, Umbenennung nur als Kopie, locked schreibgeschützt, Skripte nie beim Speichern ausführen).
- **Produktive Verdrahtung:** `/skills create|edit|draft|diff|publish|history|rollback|pin|unpin|lock|unlock|archive|restore|adopt|pending|approve|reject` (AP-8.10) und die TUI-Skill-Bibliothek rufen diese Services; jede Mutation schreibt `skill_history` plus `curator_ledger` und sichert vor In-place-Änderungen einen Snapshot; Telegram-Dialog nutzt denselben Service wie die TUI (ein Schreibpfad).
- **Fehlerbehandlung/Sicherheitsgrenzen:** Publikation an Diff plus Basisrevision plus Inhalts-Hash gebunden; Konflikt → Entwurf bleibt, Differenz zeigen, erneute Bestätigung; locked verbietet Agenten-Änderungen auch im Hintergrund; kein automatisches Hartlöschen (Archiv statt Delete); Restore sichert zuerst die aktuelle Kopie (Undo selbst undo-fähig); neue Skills werden statt Restore archiviert; Sammelaktionen nur für angezeigte Revisionen.
- **Tests:** `test_skills_versions.py`: `test_create_requires_free_target`, `test_publish_binds_revision_and_hash`, `test_concurrent_edit_conflict_keeps_draft`, `test_locked_blocks_agent_writes`, `test_lock_allows_read_execute`, `test_rollback_creates_new_revision`, `test_rollback_requires_snapshot`, `test_undo_restores_previous`, `test_undo_itself_undoable`, `test_version_limit_10_per_skill`, `test_history_limit_500_per_agent`, `test_pin_lock_are_sqlite_columns_no_second_metadata_file`, `test_archive_moves_to_dot_archive_recoverable`, `test_no_hard_delete`, `test_adopt_marks_origin`, `test_every_mutation_writes_ledger`. `test_skills_drafts.py`: `test_draft_private_not_callable`, `test_draft_limit_50_rejects_new`, `test_draft_survives_restart`, `test_staged_write_when_approval_enabled`, `test_staged_approve_reject_per_diff`, `test_bulk_action_only_displayed_revisions`, `test_manual_editor_abort_leaves_active_version`, `test_rename_only_as_copy`.
- **Akzeptanzkriterien:** (1) Revisionen/Diffs/Undo/Pin/Lock/Archiv vollständig und getestet; (2) konkurrierende Revision wird abgelehnt (DESIGN.md §14); (3) Ledger bei jeder Mutation; (4) Editor-Ablauf in TUI und Telegram am selben Service nachgewiesen.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_skills_versions.py tests/component/test_skills_drafts.py`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (Systemtest: Skill über TUI anlegen, über Telegram bearbeiten, konkurrierende Revision ablehnen, vorherige Fassung wiederherstellen — BUILD_PLAN-Abnahme Phase 8; Protokoll `tests/manual/memory-skills-boundary.md`)

---

### AP-8.8 Skill-Skripte nur über den Dispatcher

- **Voraussetzungen/Dateien:** AP-8.6, Phase 3 (`tools/dispatcher.py`, `worker/isolation.py`). Dateien: `src/bloodclaw/skills/scripts.py` (ADD), `tests/component/test_skills_scripts.py` (ADD).
- **Implementierungsschritte:** `SkillScriptRunner.run` exakt nach Abschnitt 6.6: Pfadauflösung innerhalb des Skill-Verzeichnisses mit Traversal-/Symlink-Prüfung, deklarierte Zweckprüfung, Übergang in einen `shell`-Werkzeugaufruf über `ToolDispatcher.dispatch` (Risk-Profil, `always_ask`, Pfad-/Command-Policy, Approval, OS-Sandbox des aufrufenden Agenten greifen); minimale Umgebung ohne Secrets; Inline-Interpreter blockiert.
- **Produktive Verdrahtung:** Der Skill-Inhalt deklariert Skript-Aufrufe; der Agent ruft das Skill-Skript-Werkzeug über den Dispatcher; es existiert kein weiterer Ausführungspfad (struktureller Negativtest: `skills/` enthält keinen `subprocess`-Import).
- **Fehlerbehandlung/Sicherheitsgrenzen:** Skript außerhalb `scripts/` → Ablehnung; Symlink → Ablehnung; fehlende Sandbox → Ablehnung statt ungesandboxter Ausführung; Secrets erreichen die Ausführungsumgebung nie; Approval-Pflicht bleibt bestehen (auch unter `full` bei `always_ask`).
- **Tests:** `test_skills_scripts.py`: `test_script_runs_through_dispatcher` (Dispatch-Kette nachweisbar), `test_traversal_rejected`, `test_symlink_rejected`, `test_script_outside_scripts_dir_rejected`, `test_no_secret_env_passthrough`, `test_inline_interpreter_blocked`, `test_always_ask_still_applies`, `test_missing_sandbox_refuses`, `test_no_subprocess_import_in_skills_package` (statischer Test über den Paketquelltext).
- **Akzeptanzkriterien:** (1) Einziger Ausführungspfad ist der Dispatcher; (2) alle Negativfälle grün; (3) Sandbox-Pflicht nachgewiesen.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_skills_scripts.py`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (Systemtest: Skill-Skript-Aufruf erzeugt Approval-Anfrage und läuft nach Freigabe in der Sandbox; Protokoll `tests/manual/memory-skills-boundary.md`)

---

### AP-8.9 Curator-Grundlagen (verdrahtet, ohne planende Auswertung)

- **Voraussetzungen/Dateien:** AP-8.1. Dateien: `src/bloodclaw/skills/curator.py` (ADD), `tests/component/test_skills_curator.py` (ADD).
- **Implementierungsschritte:** `CuratorService` exakt nach Abschnitt 6.6 implementieren — nur die vier verdrahteten Funktionen: `record_usage` (wird von `SkillEngine` bei use/view/patch aufgerufen, AP-8.6), `append_ledger` (wird von `SkillVersionService`/`SkillDraftService` bei jeder Mutation aufgerufen, AP-8.7), `create_snapshot` (vor jeder In-place-Änderung, AP-8.7), `restore_from_snapshot` (vom Rollback verwendet, AP-8.7; schlägt bei fehlender Sicherung fehl — fail closed). **Explizit nicht implementiert in Phase 8:** Stale-/Archiv-Automatik (14/30 Tage), Skill Diet, Konsolidierung, Cleanup, 7-Tage-Intervall, Nachtfenster-Einplanung — diese Auswertung kommt in Phase 11 und liest dann die hier gefüllten Telemetrie-Spalten.
- **Produktive Verdrahtung:** Siehe Implementierungsschritte — jede Funktion hat mindestens einen produktiven Aufrufer in Phase 8 (Nachweis über die Tests unten); eine Funktion ohne Aufrufer wäre ein Verstoß gegen first_build/README.md §9 und ist nicht zulässig.
- **Fehlerbehandlung/Sicherheitsgrenzen:** Ledger append-only (kein UPDATE/DELETE auf `curator_ledger`); Snapshots außerhalb des Workspace mit Manifest-Hash; Einzel-Rollback stellt exakt die betroffenen Dateien wieder her und scheitert bei fehlender Sicherung; gepinnte Skills werden von keiner Phase-8-Funktion automatisch verändert.
- **Tests:** `test_skills_curator.py`: `test_record_usage_increments_counters`, `test_ledger_append_only_no_update_delete`, `test_ledger_contains_actor_action_hashes`, `test_snapshot_before_inplace_change`, `test_restore_from_snapshot_exact_files`, `test_restore_fails_closed_without_snapshot`, `test_every_curator_function_has_productive_caller` (statischer Verdrahtungstest: jede öffentliche Methode wird im Paketquelltext von AP-8.6/8.7 aufgerufen), `test_no_scheduling_code_in_phase8` (statischer Test: kein Scheduler-/Cron-Aufruf in `curator.py`).
- **Akzeptanzkriterien:** (1) Alle vier Funktionen produktiv aufgerufen; (2) Ledger append-only; (3) Snapshot/Restore fail closed; (4) keine planende Auswertung in Phase 8 (statisch nachgewiesen).
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_skills_curator.py`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (TUI: Skill-Bearbeitung erzeugt sichtbaren Ledger-Eintrag und Snapshot-Hinweis in der Skill-Historie; Protokoll `tests/manual/memory-skills-boundary.md`)

---

### AP-8.10 Phase-8-Befehle, TUI-Ansichten, Agent-Core-Verdrahtung und Abnahme

- **Voraussetzungen/Dateien:** AP-8.2–8.9. Dateien: `src/bloodclaw/commands/registry.py` (MODIFY), `src/bloodclaw/commands/parser.py` (MODIFY: Reload-Normalisierung gemäß Abschnitt 6.8), `src/bloodclaw/commands/dispatcher.py` (MODIFY), `src/bloodclaw/core/agent.py` (MODIFY), `src/bloodclaw/tui/app.py`/`chat.py`/`settings.py`/`widgets.py` (MODIFY), `src/bloodclaw/config/loader.py`/`schema.py`/`validation.py` (MODIFY), `tests/component/test_commands_models.py`/`test_command_dispatcher.py`/`test_command_parser.py` (MODIFY), `tests/system/test_memory_skill_boundary.py` (ADD), `tests/manual/memory-skills-boundary.md` (ADD/ausfüllen).
- **Implementierungsschritte:**
  1. Registry um die Phase-8-Befehle aus der Ownership-Matrix erweitern: `skill`, `skills` (mit allen Unterbefehlen), `bundles`, `learn` (mit `drafts`, `undo <id>`), `refine`, `memory` (pending/approve/reject/forget), `journey`, `learning`, `memory-graph`, `init`, `personality`, `incognito`, `compact`, `compress`; dynamischer Einstieg `/<skill-name>` nach Skill-Präzedenz mit Kollisionsschutz gegen Kernbefehle (Kernnamen inklusive gesperrter Aliase reserviert; bei Kollision nach Telegram-Normalisierung nur der eindeutige Langaufruf). Außerdem `/reload` (Phase-5-Bestand) um den Unterbefehl `skills` erweitern — **kein** Top-Level-Befehl `reload-skills`; Parser um die Reload-Normalisierung aus Abschnitt 6.8 erweitern, sodass `/reload skills`, `/reload-skills` und `/reload_skills` alle auf (`reload`, `skills`) auflösen.
  2. Handler implementieren: `SkillCommandHandler` (Aufruf/Verwaltung über `SkillEngine`/`SkillVersionService`/`SkillDraftService`), `LearnHandler` (`/learn [Quelle]` erzeugt oder erweitert einen Skill aus Gespräch, Pfad, URL oder Notizen — große Quellen als Knowledge-Base-Skill mit schlanker SKILL.md und thematischen references/; wiederholtes `/learn` erweitert statt Duplikate; `/learn drafts`, `/learn undo <id>`), `MemoryCommandHandler` (pending/approve/reject über Staged Writes; forget über `ForgetService` mit `RevocationService` aus Phase 3), `IncognitoHandler`, `CompactHandler` (`/compact [Fokus]` nach Memory-Flush verdichten), `InitPersonalityHandler` (`/init`, `/personality` als Diff-Vorlage für Workspace-Regeln/Persona), `ReloadSkillsHandler` (geprüften Skill-Index neu laden; empfängt den Unterbefehl `skills` per Delegation vom Phase-5-`ReloadHandler` — alle Formen `/reload skills`, `/reload-skills`, `/reload_skills` kommen normalisiert als (`reload`, `skills`) an), `JourneyLearningHandler` (`/journey`, `/learning`, `/memory-graph` — Graph nur bei Opt-in).
  3. `AgentCore.run` final verdrahten: Frozen Core plus Skill-Index in den Systemprompt, Recall Lane 1 (plus Lane 2 je Modus), HistoryManager vor Provideraufrufen, Memory-Flush vor Compaction, Inkognito-Gate vor jeder Persistenz.
  4. TUI-Ansichten: Memory-Ansicht (Core, Tagesnotizen, Herkunft, ausstehende Schreibzugriffe, Forget), Skill-Bibliothek (Index, Inhalte, Referenzen, Drafts, Pending-Approvals, Historie, Diff, Restore, Pin/Lock), Inkognito-Dialog mit dauerhaft sichtbarem Hinweis (fehlende Wiederaufnahme, ausgeschaltetes Lernen, verbleibende Kostenbuchung, Speichergrenze externer Anbieter), Compaction-Status mit Trim-Breadcrumb in `ChatView`.
  5. Config-Sektionen `memory`, `history`, `skills` nach Abschnitt 5; `skills.review_mode` wird nicht angelegt — Phase 10 führt und verdrahtet es (Review-Modi `auto`/`propose`/`off`), Phase 11 nutzt es lediglich.
- **Produktive Verdrahtung:** Alle Befehle laufen über Parser→Dispatcher→Handler→Services; TUI und Telegram nutzen denselben Handler; der Agent-Core-Pfad ist der einzige Turn-Eingang.
- **Fehlerbehandlung/Sicherheitsgrenzen:** Unbekannte Skill-Namen nach `/skill` suchen, niemals automatisch installieren; `/memory forget` nur Eigentümer im privaten Scope; `/incognito` auf Kanal-Flächen ablehnen; `/learn` ohne Quelle aus dem aktuellen Gespräch nur im privaten Scope; keine Deep-Promotion am Tag (`/learn` erzeugt Entwürfe/Core-Patches innerhalb der Budgets, keine Night-Deep-Promotion); dynamischer Skill-Name kollidiert nie mit Kernbefehlen.
- **Tests (verbindliche Abnahmefälle):** `test_commands_models.py::test_phase8_commands_registered_with_handlers`, `::test_no_top_level_reload_skills_command` (`reload-skills` ist nicht als eigener Top-Level-Befehl registriert), `test_command_parser.py::test_reload_skills_forms_normalize_to_subcommand` (`/reload skills`, `/reload-skills`, `/reload_skills` liefern alle `ParsedCommand(name="reload", args=("skills", …))`), `::test_reload_handler_delegates_skills_subcommand` (Phase-5-`ReloadHandler` reicht den Unterbefehl an `ReloadSkillsHandler` durch), `::test_reload_alone_stays_config_reload`, `::test_reload_unknown_subcommand_rejected_without_model_call`, `test_command_dispatcher.py::test_skill_unknown_name_searches_never_installs`, `::test_memory_forget_requires_owner`, `::test_memory_forget_records_revocation_only_in_protection_db`, `::test_incognito_rejected_on_channel_surface`, `::test_compact_runs_flush_first`, `::test_dynamic_skill_name_collision_rejected`, `::test_learn_extends_existing_skill`; `tests/system/test_memory_skill_boundary.py`: `test_private_marker_excluded_from_group_fork_export` (privater Marker im Gruppenchat, Fork, Export und delegiertem Kontext ausschließen — BUILD_PLAN-Abnahme), `test_forget_rebuild_index_and_search_again` (nach Vergessen Index neu aufbauen und erneut suchen — kein Treffer, Reimport über `is_revoked` gesperrt), `test_skill_create_edit_rollback_via_tui_and_telegram`, `test_concurrent_revision_rejected`, `test_incognito_marker_hunt_after_compaction_and_crash`, `test_whole_turn_history_visible_trim_in_tui`.
- **Akzeptanzkriterien:** (1) Alle Phase-8-Befehle registriert mit Handlern (`assert_complete` grün); (2) BUILD_PLAN-Abnahme Phase 8 vollständig nachgewiesen (Marker-Ausschluss, Forget-Rebuild, Skill über TUI/Telegram mit konkurrierender Revision und Restore); (3) DESIGN.md-§14-Fälle Inkognito und Skills als Protokolle; (4) Definition of Done abhakbar.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_commands_models.py tests/component/test_command_dispatcher.py tests/system/test_memory_skill_boundary.py`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (ausgefülltes `tests/manual/memory-skills-boundary.md`)

---

## 9. End-to-End-Abläufe

### 9.1 Hauptpfad: Turn mit Frozen Core, Recall und Skill-Index

1. Nutzer startet eine Session (TUI `/new` oder Kanal-Nachricht); `MemoryEngine.freeze_core` lädt `USER.md`/`MEMORY.md` innerhalb der Budgets 1.375/2.200 als Frozen Snapshot; `SkillEngine.build_index` erstellt den Stufe-0-Index innerhalb seines Zeichenbudgets.
2. `AgentCore.run` baut den Systemprompt aus Betreiberregeln (Scope-geprüft), Frozen Core und Skill-Index; `RecallService.search` (Lane 1) läuft FTS5-basiert ohne Modellaufruf und blendet bis zu drei Trigger-Treffer als versteckten Kontext ein; jede Suche schreibt ein `recall_events`-Ereignis mit Hashes.
3. Der Turn läuft über Route/Budget/Provider; `HistoryManager.apply` trimmt vor dem ersten Provideraufruf auf das Routenbudget (ganze Turns); ältere Tool-Ausgaben werden request-seitig kollabiert (`keep_tool_context_turns=2`), das Transkript bleibt vollständig.
4. Der Agent nutzt bei Bedarf `skills_read` (Stufe 1/2) und die Memory-Werkzeuge über den Dispatcher; jede Skill-Nutzung zählt `record_usage`; jede Memory-Schreibung prüft Budget und Provenance.
5. Antwort wird über die Outbox zugestellt; Kosten werden attribuiert.

### 9.2 Fehlerpfad: Budget überschritten und Summary-Schlagfehl

1. Ein `memory_add` auf `MEMORY.md` würde die 2.200-Zeichen-Grenze überschreiten → `budget_exceeded` mit sichtbarer Werkzeugantwort; der Agent muss selbst konsolidieren oder entfernen; es wird nichts still verworfen.
2. Bei `/compact` läuft zuerst der Memory-Flush in Tagesnotizen; schätzt der Flush fehl (z. B. Schreibfehler), wird die Compaction fortgesetzt und der Fehlschlag protokolliert.
3. Die Summary-Compaction bricht ab (Provider-Fehler oder Cancel) → sichtbarer Fallback auf Whole-Turn-Trimmen mit Breadcrumb und `HistoryTrimmed`-Ereignis; der Verlauf bleibt whole-turn-konsistent.

### 9.3 Abbruch und Neustart mit gestagten Writes

1. `memory.write_approval=true`: Ein Memory-Schreibzugriff wird als `memory_staged_writes`-Zeile mit Status `pending` abgelegt statt ausgeführt; dasselbe gilt für Skill-Schreibzugriffe in `skill_staged_writes`.
2. Gateway-Neustart: Die gestagten Zeilen überleben (persistent); `/memory pending` bzw. `/skills pending` zeigt sie mit Diff; Approve/Reject entscheidet pro Revision (CAS auf `status='pending'`); Sammelaktionen gelten nur für angezeigte Revisionen.
3. Ein vergessener Eintrag (`/memory forget`) wird ausschließlich über den `RevocationService` aus Phase 3 in `protection/revocations.sqlite` protokolliert (`record(*, kind="memory_source", subject_kind=…, subject_ref=…, owner_scope=scope.owner_scope, reason_code="forget", created_at=now, expires_at=None)`); nach Neustart prüft `TierLoader`/`SessionSearch` vor jedem Lesen `is_revoked(*, kind="memory_source", subject_kind=…, subject_ref=…, owner_scope=…, now=now)` und liest die Quelle nicht erneut ein; die FTS-Suche findet nichts mehr; der geplante Reconciliation-Lauf beim Start iteriert die lokalen Kandidaten (memory_index/memory_meta/knowledge_edges/Sessions) und entfernt etwaige abgeleitete Reste zu revokierten Quellen erneut — niemals werden Rohquellen aus der Schutz-DB gelistet.

### 9.4 Inkognito-Sitzung

1. Nutzer startet `/incognito on` in der privaten TUI; der Dialog zeigt den dauerhaft sichtbaren Hinweis (keine Wiederaufnahme, Lernen aus, Kostenbuchung bleibt, Speichergrenze externer Anbieter); die normale Session bleibt unverändert.
2. Jeder Turn läuft flüchtig: `IncognitoGate.check_before_persist` verwirft jeden dauerhaften Sink (Transkript, FTS, Vektor, Payload-Log, Export, Lernjob, Backup); der Flush vor Compaction ist ein schreibfreier NOOP; es gibt keine Hintergrundarbeit und keine Memory-Schreibzugriffe; Kosten werden ohne Inhalt gebucht.
3. Ein externer Modellaufruf erfordert vorab eine ausdrückliche Zielbestätigung; ohne Bestätigung wird abgelehnt.
4. `/incognito off` verwirft den temporären Kontext; der Abnahmetest führt einen synthetischen Marker durch Compaction und Prozessabbruch und findet ihn in keiner Senke (inkl. WAL).

## 10. High-Throughput-Teststrategie

- **Gebündelte Änderungen:** Jedes AP ändert seine Dateien in einem Durchgang; die Config-Sektionen (`memory`, `history`, `skills`) werden in einem reproduzierbaren Durchgang mit Diff-Kontrolle angelegt.
- **Während der Umsetzung:** Nur betroffene Pfade prüfen (z. B. `uv run --locked ruff check src/bloodclaw/memory/recall.py`); keine projektweiten Scans zwischen Paketen.
- **Paketende:** Einmal die kleinste aussagekräftige Auswahl je AP (Checklisten); Negativtests und Boundary-Nachweise bleiben Pflicht.
- **Abschlusslauf pro PR:** `uv sync --locked && uv run --locked ruff check . && .venv/bin/pyright && .venv/bin/pytest -m "not live" --ignore=tests/live && .venv/bin/bloodclaw eval run` einmal je PR.
- **Echte SQLite-Nutzung:** Alle Migrations-, FTS-, CAS- und Retention-Tests gegen echte SQLite-Dateien inklusive WAL-Prüfung beim Inkognito-Marker; Revocation-Tests gegen eine echte `protection/revocations.sqlite` im Test-Tempdir; Workspace-Tests gegen echte temporäre Verzeichnisbäume (`tests/support/fake_workspace.py`), nie gegen Mocks des Dateisystems.
- **Injizierte Zeit/Zufall/Provider:** Uhr über das `Clock`-Protokoll aus `core/turn.py` injizierbar (30-Tage-Halbwertszeit, 90-Tage-Retention, Revocation-Zeitpunkte, Alter für Stale — letzteres erst Phase 11); Embedding-/Utility-Routen über Mocks mit Fingerprint-Kontrolle; Zufall über injizierbare Generatoren.
- **Strukturelle Tests:** Mehrere Grenzen werden statisch über den Paketquelltext nachgewiesen (kein `subprocess` in `skills/`, keine Scheduler-Aufrufe in `curator.py` in Phase 8, kein Parser-Pfad aus E-Mail in Phase 7) — diese Tests sind ergänzend zu den Laufzeittests, nicht ersetzend.

## 11. User-Boundary-Matrix

| Nutzeraktion | Äußerste Grenze | Umgebung/Viewport | Erwartung | Erforderlicher Beweis |
|---|---|---|---|---|
| Memory-Eintrag über Werkzeug schreiben | Dispatcher → `MemoryStore` → echte Datei | TUI-Systemtest mit echtem Workspace | Eintrag in `MEMORY.md`, Budget geprüft, Herkunft gespeichert | `test_budget_2200_enforced`, TUI-Protokoll |
| Budget überschreiten | `MemoryStore.write` | Komponententest | `budget_exceeded` sichtbar, kein stiller Verlust | `test_budget_exceeded_returns_error_no_silent_drop` |
| Privater Marker im Gruppenchat | Scope-Gate in `TierLoader`/`RecallService` | Systemtest | Marker erscheint nicht in Gruppe, Fork, Export, delegiertem Kontext | `test_private_marker_excluded_from_group_fork_export` |
| Session suchen und scrollen | `SessionSearch` über `messages_fts` | TUI-Systemtest | Echte Nachricht gefunden, Scroll zeigt Umgebung | `test_discover_returns_real_messages`, `test_scroll_around_hit` |
| Langer Verlauf trimmen | `HistoryManager` + TUI | TUI-Systemtest | Sichtbarer Breadcrumb, `HistoryTrimmed` im JSONL, Tool-Paare intakt | `test_whole_turn_history_visible_trim_in_tui` |
| `/compact` mit Summary-Fehler | `CompactionService` | Systemtest mit fehlschlagendem Utility-Mock | Flush lief zuerst, sichtbarer Fallback auf Trimmen | `test_summary_failure_visible_fallback` |
| `/memory forget <id>` | `ForgetService` + `RevocationService` (Phase 3) | Systemtest mit Neustart | Revocation in `protection/revocations.sqlite` protokolliert (`record(*, kind="memory_source", …)`), Index leer, Reimport über `is_revoked(*, kind="memory_source", …, owner_scope=…, now=now)` gesperrt, Suche ohne Treffer | `test_forget_rebuild_index_and_search_again` |
| `/incognito on` in der TUI | `IncognitoGate` + alle Senken | TUI-Systemtest mit Marker-Jagd | Hinweis dauerhaft sichtbar; Marker in keiner Senke inkl. WAL | `test_incognito_marker_hunt_after_compaction_and_crash` |
| `/incognito on` im Telegram-Chat | Flächen-Gate | Systemtest | Ablehnung mit i18n-Hinweis | `test_incognito_rejected_on_channel_surface` |
| Skill über TUI anlegen, über Telegram bearbeiten | `SkillVersionService` (ein Schreibpfad) | Systemtest über beide Oberflächen | Beide Oberflächen arbeiten an derselben Revision | `test_skill_create_edit_rollback_via_tui_and_telegram` |
| Konkurrierende Skill-Revision | Publish-Gate | Systemtest mit zweitem Editor | Ablehnung, Entwurf bleibt, Differenz sichtbar | `test_concurrent_revision_rejected` |
| Vorherige Skill-Fassung wiederherstellen | `rollback` | Systemtest | Neue Revision mit Diff, Snapshot gesichert | `test_rollback_creates_new_revision` |
| Skill-Skript ausführen | `SkillScriptRunner` → Dispatcher | Systemtest | Approval-Anfrage, Ausführung in Sandbox, keine Secrets | `test_script_runs_through_dispatcher` |
| Gesperrten Skill ändern | Lock-Gate | Komponententest | Agenten-Schreibzugriff abgelehnt, Lesen erlaubt | `test_locked_blocks_agent_writes` |
| Knowledge Graph ohne Opt-in | Werkzeugregistrierung | Komponententest | Werkzeug nicht registriert, keine automatische Befüllung | `test_disabled_tool_not_registered` |

## 12. Definition of Done und sitzungsübergreifende Checkliste

**Pakete:**
- [ ] AP-8.1 Migration 11 und Storage (mit Doku-Abgleich PE-8-1..P8-6)
- [ ] AP-8.2 Memory-Tiers, Store, Engine (Budgets, Frozen Core, Provenance)
- [ ] AP-8.3 Recall und Session Search
- [ ] AP-8.4 History und Compaction (Whole Turn, Flush, Fallback)
- [ ] AP-8.5 Forget, Knowledge, Inkognito
- [ ] AP-8.6 Skill-Format, Validierung, Engine
- [ ] AP-8.7 Skill-Versionen, Drafts, manueller Editor
- [ ] AP-8.8 Skill-Skripte nur über den Dispatcher
- [ ] AP-8.9 Curator-Grundlagen (verdrahtet, ohne Auswertung)
- [ ] AP-8.10 Phase-8-Befehle, TUI-Ansichten, Agent-Core-Verdrahtung, Abnahme

**Migrationen:**
- [ ] Version 11 an einer Kopie von v10 geprobt (Upgrade, Interrupt-Atomarität unter der registerweiten `BEGIN IMMEDIATE`/`COMMIT`-Umschließung durch `apply_migrations`, Neustart)
- [ ] Memory-FTS-Rebuild aus synthetischem Workspace nachgewiesen
- [ ] `SCHEMA_VERSION = 11`; Rollback-Pfad inkl. Workspace-Sicherung geübt; `protection/revocations.sqlite` bleibt beim Rollback unangetastet

**Fixtures/Tests:**
- [ ] Alle Testdateien aus Abschnitt 5 grün inkl. Negativ- und Strukturtests
- [ ] BUILD_PLAN-Abnahme Phase 8 vollständig: Marker-Ausschluss (Gruppe/Fork/Export/Delegation), Forget mit Index-Neuaufbau und erneuter Suche, Skill über TUI anlegen/über Telegram bearbeiten/konkurrierende Revision ablehnen/vorherige Fassung wiederherstellen
- [ ] Inkognito-Marker-Jagd inkl. WAL ohne Befund
- [ ] `tests/manual/memory-skills-boundary.md` ausgefüllt

**Doku:**
- [ ] Planungsentscheidungen PE-8-1..P8-6 synchronisiert (AP-8.1)
- [ ] Abschlussbericht nach AGENTS.md Regel 20

**Offene Fremdnachweise und Koordinationspunkte:**
- [ ] Phase-5-Nachweis: `ContextBuilder`/`AgentCore.run` produktiv (wird in AP-8.4/8.10 erweitert)
- [ ] Phase-3-Nachweis: `ToolDispatcher` mit Sandbox-Pflicht produktiv (Voraussetzung für AP-8.8)
- [ ] Phase-3-Nachweis: `src/bloodclaw/storage/revocations.py` mit der konkreten Klasse `RevocationService` (`record`/`is_revoked`/`assert_active`, keyword-only gemäß Phase-3-Vertrag; für Memory kind="memory_source") auf der geschützten `protection/revocations.sqlite` produktiv (ADD Phase 3; Voraussetzung für AP-8.5 — Phase 8 importiert die Klasse unverändert, kein MODIFY nur für die Nutzung, kein eigener Schreibpfad)
- [ ] **Koordinationspunkt Phase 10 (kein Blocker, bereits im Phase-10-Plan verdrahtet):** `phase-10-evidence-learning.md` verdrahtet `LearningPipeline.invalidate_for_source(source_kind, source_ref)` in den `ForgetService`-Ablauf (Commit-Gate `source_forgotten`) und führt/verdrahtet `skills.review_mode` (`auto`/`propose`/`off`). Phase 8 liefert dafür den kanonischen Invalidierungspunkt in `ForgetService.forget` (Abschnitt 6.5 Schritt 7) und legt `skills.review_mode` nicht an. Es gibt keine separate Tombstone-Tabelle; die RevocationService-Prüfung bleibt Pflicht. Kein separater Übergabe-Mechanismus.
- [ ] **Koordinationspunkt Phase 11:** Der Phase-11-Plan nutzt die in `skill_meta` gefüllten Telemetrie-Spalten, `curator_ledger` und `curator_snapshots` für Stale-/Archiv-Automatik, Skill Diet und Konsolidierung sowie das von Phase 10 verdrahtete `skills.review_mode`. Phase 8 legt `src/bloodclaw/skills/curator.py` mit den vier verdrahteten Grundlagenfunktionen `record_usage`, `append_ledger`, `create_snapshot`, `restore_from_snapshot` an (AP-8.9); Phase 11 erweitert dieselbe Datei ausschließlich als `MODIFY` um die planende Auswertung (PE-11-4). Eine doppelte Neuanlage oder Parallelstruktur ist nicht zulässig (first_build/README.md §7 „Bestehender Code“, §9 „Keine doppelte Wahrheit“).
- [ ] **Koordinationspunkt Phase 16:** Das Restore-Gate iteriert die Restore-Kandidaten lokal und prüft jeden mit `is_revoked(*, kind=…, subject_kind=…, subject_ref=…, owner_scope=<owner_scope des Kandidaten>, now=now)` gegen die geschützte `protection/revocations.sqlite` ab — die Schutz-DB hat keine Listenfunktion und keine Rohreferenzen, es wird niemals versucht, Rohquellen aus ihr zu listen. Revocation-Einträge dürfen nie aus altem Backup reaktiviert werden; fehlt die Datei, bleibt der Restore isoliert (nur Dry-Run).

## 13. Rollback, Dokumentationsabgleich und Handoff

**Rollback (konkret):**
1. Ohne Schemaänderung (AP-8.2–8.10 außer 8.1): den betroffenen PR per Revert zurücknehmen; Memory- und Skill-Inhalte liegen in Dateien und bleiben erhalten; gestagte Writes bleiben in den Tabellen erhalten und werden nach einem Revert nicht automatisch angewendet (Status bleibt `pending`, sichtbare Prüfung nötig).
2. Mit Migration 11 (AP-8.1): Schreibzugriffe stoppen, Gateway kontrolliert stoppen, Bestand samt WAL **und Workspace** (Markdown, `skills/` inkl. `.archive/`) sichern, letzte kompatible Version (Schema 10) mit verifizierter Sicherung isoliert starten; die neuen Tabellen bleiben in der gesicherten Datei erhalten und werden vom alten Binary ignoriert; der fachliche Bestand (Dateien) bleibt bei einem Code-Rollback vollständig erhalten. Offene Staged Writes vor dem Rückstart sichtbar exportieren. Keine automatische Rückmigration. Die geschützte `protection/revocations.sqlite` wird dabei nicht verändert: Revocation-Einträge werden niemals aus einem alten Backup reaktiviert und bleiben über Code-Rollbacks hinweg wirksam.
3. Knowledge Graph: Bei `knowledge.enabled=true` vor einem Rollback die Nodes/Edges exportieren; nach Rückstart auf Schema 10 ist das Werkzeug nicht mehr registriert (Opt-in-Gate), die Tabellen bleiben unangetastet.

**Dokumentationsabgleich (verpflichtend, erstes Paket AP-8.1):** Folgende Planungsentscheidungen präzisieren Spezifikationstext und müssen in `ARCHITECTURE.md`, `DESIGN.md`, `COMMANDS.md` sowie ggf. `first_build/README.md` synchronisiert werden (keine Sicherheitsabschwächung):

- **PE-8-1 Prospective Tier in Phase 8 leer:** Das Prospective-Tier wird in Phase 8 über die Tier-Schnittstelle definiert, ist aber leer, weil Standing Intents erst mit dem Cron-Store in Phase 9 entstehen (first_build/README.md §7: Standing Intents sind Cron-Jobs der Art `standing_intent`, keine Duplikattabelle). Die Leere wird in Ansichten sichtbar angezeigt. Betrifft: `ARCHITECTURE.md` §7.1 (Tier-Tabelle um Verfügbarkeitsvermerk ergänzen), `DESIGN.md` §7.1.
- **PE-8-2 Memory-Preimages in SQLite:** Vor jeder Memory-Kern-Änderung sichert `MemoryStore` den vollständigen vorherigen Inhalt mit SHA-256 und Ausgangsrevision transaktional in `memory_preimages`. Manuelle, Idle- und Compaction-Schreibvorgänge verwenden `night_id=NULL` und den passenden `trigger`; die Nacht-Deep-Promotion in Phase 11 verwendet dieselbe Tabelle mit `trigger='night_deep'` und ihrer `night_id`. Betrifft: `ARCHITECTURE.md` §7.5 und §9.3 (Preimage-Mechanismus präzisieren), `DESIGN.md` §7.2.
- **PE-8-3 Session Search auf `messages_fts`:** Die Session Search nutzt den bestehenden Nachrichten-FTS aus Migration 9 (mit Scope-Filter in der Abfrage) statt einer zweiten Indexstruktur; `memory_fts` indexiert ausschließlich Memory-Auszüge. Betrifft: `ARCHITECTURE.md` §7.6 (Index-Zuordnung präzisieren — keine doppelte Wahrheit), `DESIGN.md` §7.4.
- **PE-8-4 Frontmatter-Subset ohne externe YAML-Dependenz:** Der Frontmatter-Parser akzeptiert ein strikt definiertes Subset (nur `name` und `description`, einzeilige Skalare, keine Verschachtelung/Anker/Blöcke); alles andere wird mit `frontmatter_invalid` abgelehnt. Betrifft: `ARCHITECTURE.md` §8.1 (Frontmatter-Spezifikation präzisieren), `DESIGN.md` §8.1, `first_build/README.md` §4 (Abhängigkeiten-Absatz).
- **PE-8-5 Lane 2 Default `off`:** Active Memory (Lane 2) wird mit den Modi `auto`/`always`/`off` implementiert, Default in Phase 8 ist `off` (kein zusätzlicher Modellaufruf im Default); die Aktivierung ist eine explizite Betreiberkonfiguration. Betrifft: `ARCHITECTURE.md` §7.4 (Lane-2-Default präzisieren), `DESIGN.md` §7.3 und §13 (`memory`).
- **PE-8-6 Forget über den kanonischen RevocationService (Phase 3):** `forget` protokolliert den Löschfakt ausschließlich über den `RevocationService` aus `src/bloodclaw/storage/revocations.py` (ADD Phase 3, später MODIFY nur bei fachlicher Erweiterung) auf der geschützten `protection/revocations.sqlite` außerhalb der Restore-Wurzel — exakt keyword-only: `record(*, kind="memory_source", subject_kind=source_kind, subject_ref=source_ref, owner_scope=scope.owner_scope, reason_code="forget", created_at=now, expires_at=None)` — und löscht danach die indexierten Quellen und alle in Phase 8 existierenden abgeleiteten Artefakte; `TierLoader`/`SessionSearch` prüfen vor jedem Lesen `is_revoked(*, kind="memory_source", subject_kind=…, subject_ref=…, owner_scope=…, now=now)` (Reimport-Sperre), und eine Reconciliation nach Crash/Neustart ist geplant, die lokale Kandidaten (memory_index/memory_meta/knowledge_edges/Sessions) je Kandidat mit dessen owner_scope prüft — die Schutz-DB hat keine Listenfunktion und keine Rohreferenzen (Abschnitt 6.5 Schritt 8). Es gibt kein `memory_tombstones` in `gateway.sqlite` und keinen zweiten Schreibpfad. Die Invalidierung von Evidenz und offenen Lernjobs erfolgt über denselben `forget`-Ablauf, sobald die Phase-10-Stores existieren — `phase-10-evidence-learning.md` verdrahtet dafür `LearningPipeline.invalidate_for_source` im `ForgetService` (Commit-Gate `source_forgotten`); `skills.review_mode` führt und verdrahtet ebenfalls Phase 10, Phase 11 nutzt es. Betrifft: `ARCHITECTURE.md` §7.3 und §7.6 (Invalidierungsreihenfolge und Revocation-Quelle präzisieren), `DESIGN.md` §7.5, `first_build/README.md` §5/§6 (Datenbesitz Lösch-/Widerrufsstand; Migrationsumfang Version 11 ohne Tombstones).

**Handoff (verpflichtender Abschlussbericht gemäß AGENTS.md Regel 20):** Geänderte Dateien (Abschnitt 5), tatsächlich ausgeführte Validierungen mit Befehlen und Ergebnissen (Checklisten), Verhalten (E2E-Abläufe 9.1–9.4 mit beobachtetem Ergebnis), Risiken (Memory-/Skill-Pfade gegen echte Dateien und echte SQLite, aber synthetische Workspaces nachgewiesen; Inkognito-Marker-Jagd automatisiert, manuelle Protokolle ergänzt; Curator-Auswertung bewusst nicht in Phase 8 — Restrisiko: Telemetrie wird erst in Phase 11 ausgewertet), Nebenwirkungen (die in Abschnitt 7 aufgeführten neuen Tabellen in Migration 11, neue Config-Sektionen `memory`/`history`/`skills`, keine neuen Pflichtdependenzen dank PE-8-4), Rollback-Pfad (oben), offene Punkte und Blocker (Koordinationspunkte an Phasen 10/11/16 aus Abschnitt 12). Keine Behauptung „fertig“ oder „getestet“ ohne Evidenz.
