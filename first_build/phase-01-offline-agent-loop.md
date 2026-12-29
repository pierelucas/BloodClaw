# Phase 1 · Offline-Agent-Loop (Bestandskorrekturen)

## 1. Metadaten

| Feld | Wert |
|---|---|
| Phase | 1 · Offline-Agent-Loop |
| Ist-Status | Bestand vorhanden und komponentgetestet (PR #15): `core/turn.py`, `eval/replay.py`, `cli.py`, `tools/runtime_info.py`, 3 Fixtures, 31 Komponententests. Sechs belegte Lücken werden in dieser Phase geschlossen; kein Neubau. |
| Voraussetzungen | Commit `bd8eaed` (Planungsbasis). Erwarteter Nachweis: `uv run --locked pytest -q -m "not live" tests/component/test_turn.py tests/component/test_eval_replay.py tests/component/test_cli_eval.py` grün; `uv run --locked bloodclaw eval run` aus dem Repo-Root Exit 0 mit `3/3 fixtures passed`. |
| Reservierte Migration | **Keine.** Phase 1 verändert kein SQLite-Schema (Begründung in Abschnitt 7). |
| Äußerste Produktionsgrenze | Installiertes Wheel außerhalb des Checkouts: Prozessaufruf `bloodclaw eval run` ohne `--suite` aus einem fremden Arbeitsverzeichnis; Exit-Code und Ausgabe des echten CLI-Prozesses. |

## 2. Ziel und Nicht-Ziele

**Messbarer Endzustand:**

1. Ein Deadline-Ablauf in `run_turn` wird niemals als unbehandelte Exception nach außen gereicht; er endet kontrolliert in einem `TurnResult` mit stabilem Fehlercode.
2. Nach Ablauf der Turn-Deadline wird kein Tool mehr dispatcht (Nachweis: Handler-Aufrufzähler 0).
3. `TurnInput.session_id` ist produktiv: validiert, im `TurnResult` attribuiert und im Replay ausgewertet.
4. `bloodclaw eval run` funktioniert aus einem installierten Wheel heraus ohne `--suite` und außerhalb des Checkouts; die Default-Suite ist nicht mehr relativ zum CWD.
5. CI beweist die Wheel-Installation außerhalb des Checkouts (eigener Schritt in `testing.yml`).
6. Die Test-Taxonomieverzeichnisse `tests/unit`, `tests/integration`, `tests/system`, `tests/live`, `tests/manual` existieren und enthalten echte, ausführbare Tests bzw. Skripte.

**Nicht-Ziele:**

- Kein neuer Agent-Loop, kein zweites Turn-Modell, keine Parallelisierung von Tool-Aufrufen.
- Keine Anbindung von `ToolDispatcher`, `Storage` oder Providern (Phasen 2–4).
- Keine Änderung am Fixture-Schema oder an Erwartungsfamilien außer den in AP-1.3/AP-1.4 genannten Erweiterungen.
- Keine Live-Tests, keine Netzwerkaufrufe, keine neuen Laufzeitabhängigkeiten.

## 3. Verbindliche Quellen

- `AGENTS.md` · Muss-Anforderung „Erweiterbarkeit" (Eval-Harness als CI-Gate), Arbeitsregeln 11–16 (Testtaxonomie, SQLite real, Fixtures, Live opt-in, High-Throughput, User-Boundary-Proof), Regel 18 (i18n/Fehlercodes).
- `ARCHITECTURE.md` §12.3 (Eval-Harness: Modi, Suites, Fixture-Format, Fail-closed-Validierung, Exit-Code), §12.4 (Fünf-Ebenen-Taxonomie, User-Boundary-Proof), §13 „Nachricht → Antwort" (nur Kontext; Verdrahtung erst ab Phase 2/3).
- `DESIGN.md` §10.6 (Eval-Harness), §13 Konfigurationsbereich `eval` (`suite_dir`, `mode`), §14 Akzeptanzkriterium zu `bloodclaw eval run`.
- `COMMANDS.md` · nicht direkt betroffen; der CLI-Aufruf `bloodclaw eval run` bleibt in der Syntax unverändert.
- `BUILD_PLAN.md` · Etappe 1 (Abnahme: Determinismustest, vollständiges Replay im PR-Abschluss, Fehlercode bei beschädigter Fixture), Abschnitt „Prüfungen und Rückweg je PR" (Zeile „Paketierung oder Installation": Die Testing-Action prüft die Installation außerhalb des Checkouts nicht), „Neue Erkenntnisse aus Etappe 1".
- `first_build/README.md` §2 (Phasenstatus 1), §4 (Zielstruktur `tests/`), §8 (Vorlagenaufbau), §9 (Verbotsregeln).

## 4. Bestand und Lücken

**Vorhandene Dateien/Symbole (durch vollständiges Lesen verifiziert):**

- `src/bloodclaw/core/turn.py`: `ToolCall`, `ToolResult`, `ModelResponse`, `TurnInput(user_input, session_id)`, `TurnResult(responses, tool_calls, tool_results, aborted, error, steps_used)`, Protokolle `ModelAdapter`, `ToolHandler`, `ToolRegistry`, `Clock`, `SystemClock`, `TurnAbortedError`, `_TurnState`, `_dispatch()`, `run_turn(turn_input, model, registry, clock, *, max_steps=8, timeout_seconds=30.0, abort_event=None)`.
- `src/bloodclaw/eval/replay.py`: `FixtureError`, `ScriptedStep`, `ScriptedTurn`, `Expectations`, `Fixture`, `ReplayOutcome`, `load_fixture()`, `load_suite()`, `ScriptedModel`, `_FixedClock`, `_check_expectations()`, `replay_fixture()`, `run_suite()`.
- `src/bloodclaw/cli.py`: `DEFAULT_SUITE = Path("tests/fixtures/traces")`, `DEFAULT_CONFIG`, `_Registry`, `_default_registry()`, `_cmd_eval_run()`, Gateway-Unterbefehle, `main()`.
- `src/bloodclaw/tools/runtime_info.py`: `RuntimeInfo`, `RuntimeInfoHandler` (einziger produktiver Handler).
- `tests/fixtures/traces/01_runtime_info.json`, `02_locked_tool.json`, `03_two_tool_calls.json`.
- Tests: `tests/component/test_turn.py` (7 Tests), `test_eval_replay.py`, `test_cli_eval.py` (7 Tests, davon Subprozess-Grenztests).
- CI: `.github/workflows/testing.yml` (Lockfile, Typprüfung, Offline-Tests, Replay — kein Wheel-Schritt).

**Belegte Lücken (jeweils mit Code-Stelle):**

| # | Lücke | Belegstelle | Auswirkung |
|---|---|---|---|
| L1 | Finaler Deadline-Fehler außerhalb der Abbruchbehandlung | `core/turn.py`, `run_turn`: nach dem `except TurnAbortedError`-Block steht ein finaler `_check_deadline()`-Aufruf außerhalb des `try`. Bricht die Schleife regulär ab (`finished` oder keine Tool-Calls), nachdem die Deadline verstrichen ist, propagiert `TurnAbortedError` ungefangen zum Aufrufer statt eines `TurnResult`. | Prozessabsturz statt kontrolliertem Ergebnis; CLI/Replay können mit Traceback enden. |
| L2 | Tool-Dispatch nach Timeout | `core/turn.py`, innere `for call in response.tool_calls:`-Schleife: nur `_check_abort()`, kein `_check_deadline()` vor `_dispatch()`. Der vorhandene Test `test_timeout_enforced` dispatcht nachweislich `c1`, obwohl die Uhr bereits bei 100 s bei Deadline 1 s steht. | Seiteneffekt (Tool-Ausführung) nach Ablauf der Zeitgrenze. |
| L3 | Ungenutzte `session_id` | `TurnInput.session_id` wird in `run_turn` nie gelesen; `TurnResult` trägt keine Session-Attribution. `replay_fixture` übergibt `session_id=fixture.name` ohne Wirkung. | Keine Attribution; Phase 2 kann den Session-Bezug nicht an den Loop binden. |
| L4 | Relative Default-Suite außerhalb des Checkouts | `cli.py`: `DEFAULT_SUITE = Path("tests/fixtures/traces")` relativ zum CWD. Installiertes Wheel aus fremdem Verzeichnis: Suite nicht gefunden oder ein zufälliges CWD-Verzeichnis wird gelesen. | `bloodclaw eval run` ohne `--suite` ist außerhalb des Repos unbrauchbar; still falscher Erfolg bei zufälligem CWD-Inhalt möglich. |
| L5 | Fehlender Wheel-Nachweis in CI | `.github/workflows/testing.yml`: kein `uv build`, keine Installation in frischer Umgebung außerhalb des Workspace. `BUILD_PLAN.md` bestätigt die Lücke ausdrücklich. | Paketgrenze (Wheel-Inhalt, Einstiegspunkt ohne Checkout-Importe) ist unbewacht. |
| L6 | Fehlende Test-Taxonomieverzeichnisse | `tests/` enthält nur `component/`, `fixtures/`, `support/`. Zielstruktur (`first_build/README.md` §4) verlangt zusätzlich `unit/`, `integration/`, `system/`, `live/`, `manual/`. | Taxonomie nach `AGENTS.md` Regel 11 und `ARCHITECTURE.md` §12.4 nicht abbildbar; Ebenenwahl nicht erzwingbar. |

## 5. Datei- und Änderungstabelle

| Pfad | Aktion | Verantwortung |
|---|---|---|
| `src/bloodclaw/core/turn.py` | MODIFY | L1/L2/L3: Deadline-Behandlung vereinheitlichen, Deadline-Check vor jedem Dispatch, `session_id`-Validierung und -Attribution, Fehlercode `deadline_exceeded`. |
| `src/bloodclaw/eval/replay.py` | MODIFY | L3/L4: `session_id`-Attribution im `ReplayOutcome`; `resolve_default_suite()` aus Paketressourcen; Fehlercode `suite_not_found`. |
| `src/bloodclaw/eval/default_suite/01_runtime_info.json` | ADD | Paketgebündelte Default-Suite (Bytekopie der Repo-Fixtures). |
| `src/bloodclaw/eval/default_suite/02_locked_tool.json` | ADD | Paketgebündelte Default-Suite (Bytekopie der Repo-Fixtures). |
| `src/bloodclaw/eval/default_suite/03_two_tool_calls.json` | ADD | Paketgebündelte Default-Suite (Bytekopie der Repo-Fixtures). |
| `src/bloodclaw/cli.py` | MODIFY | L4: Default-Suite über `importlib.resources` auflösen; fail closed mit `suite_not_found`; keine relative CWD-Auflösung mehr; CI-Suite künftig explizit per `--suite`. |
| `tests/component/test_turn.py` | MODIFY | Regressionstests L1/L2/L3. |
| `tests/component/test_eval_replay.py` | MODIFY | Regressionstests L3 (Session-Attribution). |
| `tests/component/test_cli_eval.py` | MODIFY | Regressionstests L4 (Default-Suite aus Paket, fremder CWD, `suite_not_found`). |
| `tests/unit/test_session_id.py` | ADD | Unit-Ebene: reine Validierungsfunktion für `session_id`. |
| `tests/integration/test_eval_package_suite.py` | ADD | Integrations-Ebene: Paketressourcen-Suite durch echten Loop; Byt-Sync Repo↔Paket. |
| `tests/system/test_installed_cli.py` | ADD | System-Ebene: installiertes Wheel, fremder CWD, echter Prozess (über Env-Gate `BLOODCLAW_TEST_INSTALLED_CLI`, siehe AP-1.5). |
| `tests/live/.gitkeep` und `tests/live/README.md` | ADD | Verzeichnisnachweis und Opt-in-Vertrag; Live-Tests bleiben zunächst leer (erste Live-Fälle frühestens Phase 4). |
| `tests/manual/wheel_smoke.py` | ADD | Manuelles Skript: Wheel bauen, in frische venv installieren, außerhalb des Checkouts ausführen. |
| `.github/workflows/testing.yml` | MODIFY | L5: Schritt „Wheel outside checkout" (Build, frische venv in `$RUNNER_TEMP`, Installation, `bloodclaw eval run` ohne `--suite` aus `$RUNNER_TEMP`); Repo-Replay künftig mit explizitem `--suite tests/fixtures/traces`. |
| `pyproject.toml` | MODIFY | Paketdaten für `src/bloodclaw/eval/default_suite/*.json` sicherstellen (Hatchling `force-include`, Verifikation per Wheel-Inspektion in AP-1.4/AP-1.5). |

| `ARCHITECTURE.md`, `DESIGN.md` | MODIFY | Nur die in AP-1.1–AP-1.7 benannten Präzisierungen; `BUILD_PLAN.md` und `first_build/README.md` bleiben unverändert. |

## 6. Datenmodelle und Schnittstellen

Alle Signaturen sind Zielverträge ohne Stub-Rümpfe. Protokollmethoden mit `...` sind nur bei `Protocol`-Typen zulässig, die im selben Paket eine produktive Implementierung besitzen (hier: Bestandstypen `ModelAdapter`, `ToolRegistry`, `Clock` mit `SystemClock` bzw. `ScriptedModel`/`_FixedClock`/`_Registry`).

```python
# core/turn.py (MODIFY)

class TurnAbortedError(Exception):
    """Nutzerabbruch über abort_event."""

class DeadlineExceededError(TurnAbortedError):
    """Deadline überschritten; Unterklasse, damit bestehende except-Pfade greifen."""

@dataclass(frozen=True)
class TurnInput:
    user_input: str
    session_id: str

@dataclass(frozen=True)
class TurnResult:
    session_id: str                # NEU: Pflichtfeld ohne leeren Default
    responses: tuple[str, ...] = ()
    tool_calls: tuple[ToolCall, ...] = ()
    tool_results: tuple[ToolResult, ...] = ()
    aborted: bool = False
    error: str | None = None       # neu belegt: "deadline_exceeded" (L1/L2)
    steps_used: int = 0

def validate_session_id(session_id: str) -> str:
    """Reine Funktion, fail closed: nach Trim leer, mehr als 128 Zeichen oder
    Kontrollzeichen unter 0x20 -> ValueError("invalid_session_id").
    Rückgabe: getrimmte ID."""

async def run_turn(
    turn_input: TurnInput,
    model: ModelAdapter,
    registry: ToolRegistry,
    clock: Clock,
    *,
    max_steps: int = 8,
    timeout_seconds: float = 30.0,
    abort_event: asyncio.Event | None = None,
) -> TurnResult:
    """Verbindlicher Verhaltensvertrag:
    1. validate_session_id als erster Schritt, vor jedem Modellaufruf.
    2. Deadline-Checks: (a) vor jedem Modellaufruf, (b) vor JEDEM Tool-Dispatch
       in der inneren Schleife, (c) nach Schleifenende INNERHALB des try-Blocks.
    3. DeadlineExceededError -> TurnResult(aborted=True,
       error="deadline_exceeded", session_id=<input>).
    4. TurnAbortedError (Nutzer) -> TurnResult(aborted=True, error=None, ...).
    5. Niemals propagiert eine Deadline-Exception nach außen.
    6. Alle Rückgabepfade befüllen TurnResult.session_id.
    """
```

```python
# eval/replay.py (MODIFY)

@dataclass
class ReplayOutcome:
    fixture: str
    passed: bool
    failures: list[str] = field(default_factory=list)
    turn_result: TurnResult | None = None
    session_ids: tuple[str, ...] = ()   # NEU: übergebene session_id je Turn

def resolve_default_suite() -> Path:
    """Löst die Default-Suite aus Paketressourcen auf:
    importlib.resources.files("bloodclaw.eval").joinpath("default_suite").
    Fail closed: Ressource fehlt -> FixtureError(<suite>, "<suite>",
    "suite_not_found"). Niemals CWD-relativ. Bei gezippter Installation
    as_file()-Context; Lebensdauer bis Suite-Ende in _cmd_eval_run halten."""
```

```python
# cli.py (MODIFY)

def _cmd_eval_run(args: argparse.Namespace) -> int:
    """Suite-Auflösungsreihenfolge verbindlich:
    (1) --suite, (2) Env BLOODCLAW_EVAL_SUITE (nur absolut, sonst
    suite_not_found), (3) resolve_default_suite().
    FixtureError -> stderr 'fixture_error: ...', Exit 1. Kein leerer Erfolgslauf."""
```

**Fehlercodes (stabil, englisch):** `invalid_session_id`, `deadline_exceeded`, `suite_not_found`, `session_mismatch` (Replay-Failure); bestehend `tool_not_available`, `max_steps_exceeded`, `fixture_error:*` bleiben unverändert.

**Validierungsregeln:** `session_id`: 1–128 Zeichen nach Trim, keine Kontrollzeichen. `BLOODCLAW_EVAL_SUITE`: absoluter Pfad; relative Angaben werden mit `suite_not_found` abgelehnt.

## 7. SQLite-Schema und Migration

**Keine Migration.** Begründung: Phase 1 verändert ausschließlich den Offline-Loop, das Eval-Replay, die CLI-Suite-Auflösung, CI und die Testverzeichnisstruktur. Es werden keine Tabellen, Indizes, Trigger oder `gateway_state`-Schlüssel angelegt, geändert oder gelesen; `src/bloodclaw/storage/worker.py` bleibt unverändert auf `SCHEMA_VERSION = 4`. Die reservierte Gateway-Migration 5 bleibt ausschließlich Phase 2 vorbehalten (`first_build/README.md` §6). Upgrade-/Interrupt-/Rollbackpfade für Schema sind daher nicht anwendbar; der Rollback dieser Phase ist ein reiner Code-Revert (Abschnitt 13).

## 8. Arbeitspakete

### AP-1.1 · Deadline-Behandlung vereinheitlichen (L1)

- **Voraussetzungen/Dateien:** Grüner Bestandsnachweis gemäß Metadaten. Dateien: `src/bloodclaw/core/turn.py`, `tests/component/test_turn.py`.
- **Klassen/Methoden:** neu `DeadlineExceededError(TurnAbortedError)`; `_check_deadline()` wirft fortan `DeadlineExceededError`; `run_turn` fängt beide Typen getrennt.
- **Doku im selben Paket:** PE-1-1 Deadline-Semantik in `ARCHITECTURE.md` §12.3 und `DESIGN.md` §10.6.
- **Implementierungsreihenfolge:**
  1. `DeadlineExceededError` als Unterklasse von `TurnAbortedError` einführen.
  2. `_check_deadline` auf `DeadlineExceededError` umstellen.
  3. Den finalen `_check_deadline()`-Aufruf in den `try`-Block ziehen (vor die `except`-Zweige).
  4. Zwei `except`-Zweige: `except DeadlineExceededError` liefert `TurnResult(aborted=True, error="deadline_exceeded", session_id=...)`; `except TurnAbortedError` liefert `TurnResult(aborted=True, error=None, session_id=...)` (Bestandsverhalten für Nutzerabbruch bleibt).
- **Produktive Verdrahtung (Eingang→Senke):** Aufrufer `eval/replay.py::replay_fixture` und `cli.py::_cmd_eval_run` → `run_turn` → kontrolliertes `TurnResult` statt Exception; Replay wertet `result.error` bereits als `loop_error` aus, CLI liefert Exit 1.
- **Fehlercodes/Sicherheitsgrenzen:** `deadline_exceeded`; keine Exception-Propagation aus `run_turn`; `max_steps_exceeded` unverändert.
- **Tests (exakte Pfade):** `tests/component/test_turn.py` NEU `test_final_deadline_returns_result_not_exception` (Uhr wird im letzten `complete` über die Deadline gestellt, Modell antwortet `finished=True`; Erwartung: kein Raise, `result.aborted is True`, `result.error == "deadline_exceeded"`); NEU `test_user_abort_keeps_error_none` (Bestandsschutz); BESTAND `test_timeout_enforced` muss grün bleiben.
- **Negativtests:** Modell, das nach Deadline weitere Tool-Calls liefert, erzeugt keinen ungefangenen Fehler, sondern den gesetzten Fehlercode; der neue Regressionstest muss auf dem Altstand rot sein (Rot-Nachweis im PR festhalten).
- **Akzeptanzkriterien (messbar):** (a) `uv run --locked pytest -q tests/component/test_turn.py` grün inklusive neuem Regressionstest. (b) `grep -n "_check_deadline" src/bloodclaw/core/turn.py` zeigt keinen Aufruf außerhalb des `try`. (c) Kein produktiver Pfad lässt `DeadlineExceededError` entweichen.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [x] `ae33fb9`; Rot-Nachweis gegen `6065825` |
| Befehl | [x] `uv run --locked pytest -q tests/component/test_turn.py` |
| Beobachtetes Ergebnis | [x] `11 passed` im Paketlauf; alter Stand: `3 failed` in den neuen Deadline-Regressionen; finaler PR-Lauf grün |
| User-Boundary-Nachweis | [x] `python3 tests/manual/deadline_smoke.py`: finaler Deadline-Lauf Exit 1 mit `deadline_exceeded`, kein Traceback; Tool-Lauf Exit 1 ohne Marker; Positivkontrolle Exit 0 mit Marker |

### AP-1.2 · Deadline-Check vor jedem Tool-Dispatch (L2)

- **Voraussetzungen/Dateien:** AP-1.1. Dateien: `src/bloodclaw/core/turn.py`, `tests/component/test_turn.py`.
- **Klassen/Methoden:** `run_turn` innere Schleife; `_dispatch` unverändert.
- **Doku im selben Paket:** Deadline-vor-Tool-Dispatch in `ARCHITECTURE.md` §12.3 mit dem Paketnachweis.
- **Implementierungsreihenfolge:**
  1. In der `for call in response.tool_calls:`-Schleife direkt vor `state.tool_calls.append(call)` zusätzlich `_check_deadline()` aufrufen.
  2. Verbindliche Check-Reihenfolge je Iteration: `_check_abort()` → `_check_deadline()` → Dispatch.
- **Produktive Verdrahtung:** Modellantwort mit Tool-Calls → Checks → `_dispatch` → `ToolResult`; nach Deadline null weitere Handler-Aufrufe; der Turn endet mit `deadline_exceeded`. Bereits dispatchte Call/Result-Paare bleiben zusammen (Whole-Turn-Regel).
- **Fehlercodes/Sicherheitsgrenzen:** `deadline_exceeded`; kein halbes Tool-Paar; kein Dispatch nach Deadline.
- **Tests (exakte Pfade):** `tests/component/test_turn.py` NEU `test_no_tool_dispatch_after_deadline` (Fake-Clock um 100 s im ersten `complete` weiterstellen; zählender Handler; Erwartung: Handler-Aufrufe == 0, `result.error == "deadline_exceeded"`, `result.tool_calls` leer); NEU `test_deadline_between_two_calls_in_one_response` (zwei Calls in einer Antwort, Uhr läuft erst nach dem ersten Dispatch über die Deadline; Erwartung: genau 1 Ausführung, dann kontrollierter Abbruch).
- **Negativtests:** `test_no_tool_dispatch_after_deadline` muss auf dem Altstand rot sein (dort wird nach Deadline dispatcht) — Rot-Nachweis im PR.
- **Akzeptanzkriterien (messbar):** (a) Handler-Zähler 0 nach Deadline in beiden neuen Tests. (b) Alle bestehenden Turn-Tests grün. (c) `tests/component/test_eval_replay.py` und `test_cli_eval.py` grün (dort keine Deadline-Überschreitung, `_FixedClock` steht still).
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [x] `ae33fb9` |
| Befehl | [x] `uv run --locked pytest -q tests/component/test_turn.py` (umfasst alle Deadline-Fälle) |
| Beobachtetes Ergebnis | [x] `11 passed` im Paketlauf; Handler-Zähler 0 nach Deadline und genau 1 zwischen zwei Calls; finaler PR-Lauf grün |
| User-Boundary-Nachweis | [x] Kanonischer Replay `3/3` Exit 0; `deadline_smoke.py` Tool-Fall Exit 1 ohne Tool-Marker und ohne Traceback; Positivkontrolle mit Marker |

### AP-1.3 · `session_id` produktiv machen (L3)

- **Voraussetzungen/Dateien:** AP-1.1. Dateien: `src/bloodclaw/core/turn.py`, `src/bloodclaw/eval/replay.py`, `tests/component/test_turn.py`, `tests/component/test_eval_replay.py`, `tests/unit/test_session_id.py` (neu).
- **Klassen/Methoden:** neu `validate_session_id(session_id) -> str` (reine Funktion); `TurnResult.session_id: str` als Pflichtfeld ohne leeren Default; `run_turn` befüllt es auf allen Rückgabepfaden; `ReplayOutcome.session_ids`.
- **Doku im selben Paket:** `session_id`-Attribution in `ARCHITECTURE.md` §13 und `DESIGN.md` §13.
- **Implementierungsreihenfolge:**
  1. `validate_session_id` implementieren (Trim; Länge 1–128; Kontrollzeichen unter 0x20 ablehnen; sonst `ValueError("invalid_session_id")`).
  2. `run_turn` ruft sie als ersten Schritt auf; `TurnInput` bleibt als Bestandsschnittstelle unverändert.
  3. `TurnResult` erhält `session_id` als erstes Pflichtfeld; alle Konstruktionen und Test-Doubles werden gemeinsam migriert. Alle Rückgabepfade (Normal, Max-Steps, Nutzerabbruch, Deadline) befüllen es aus dem Rückgabewert von `validate_session_id`, nicht aus dem ungeprüften Roh-Input.
  4. `replay_fixture` sammelt je Turn die übergebene `session_id` in `ReplayOutcome.session_ids` und ergänzt eine Failure `session_mismatch`, wenn ein zurückgegebenes `TurnResult.session_id` nicht der übergebenen ID entspricht.
- **Produktive Verdrahtung (Eingang→Senke):** `TurnInput.session_id` (Eingang: CLI/Replay, später Gateway aus Phase 2) → Validierung → `TurnResult.session_id` (Senke: Attribution; in Phase 2 Join über `messages.turn_id`/Session) → Replay-Prüfung `session_mismatch`.
- **Fehlercodes/Sicherheitsgrenzen:** `invalid_session_id` (ValueError vor jedem Modellaufruf — fail closed); `session_mismatch` als Replay-Failure mit Exit 1.
- **Tests (exakte Pfade):** `tests/unit/test_session_id.py` NEU (leere IDs, Blanks, 129 Zeichen, Kontrollzeichen, gültige Fälle, Trim-Verhalten); `tests/component/test_turn.py` NEU `test_empty_session_id_rejected_before_model_call` (modellseitiger Aufrufzähler == 0), `test_result_carries_session_id` (alle Rückgabepfade); `tests/component/test_eval_replay.py` NEU `test_replay_records_session_ids`.
- **Negativtests:** `session_id="   "` → ValueError und null Modellaufrufe; 129 Zeichen → ValueError; manipuliertes `TurnResult` im Replay → Failure `session_mismatch`.
- **Akzeptanzkriterien (messbar):** (a) Unit-Tests der Validierung grün. (b) Kein `run_turn`-Rückgabepfad ohne befüllte `session_id` (Tests je Pfad). (c) Bestehende Fixtures unverändert grün (sie übergeben bereits `fixture.name`).
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [x] `ae33fb9` |
| Befehl | [x] `uv run --locked pytest -q tests/unit/test_session_id.py tests/component/test_turn.py tests/component/test_eval_replay.py` |
| Beobachtetes Ergebnis | [x] `38 passed, 10 subtests`; ungültige IDs vor Modellaufruf, Trim, alle Rückgabepfade und `session_mismatch` abgedeckt |
| User-Boundary-Nachweis | [x] Reine Funktion: nicht anwendbar; CLI-/Replay-Grenze in AP-1.4 und im finalen PR-Lauf nachgewiesen |

### AP-1.4 · Default-Suite aus Paketressourcen (L4)

- **Voraussetzungen/Dateien:** AP-1.3. Dateien: `src/bloodclaw/eval/replay.py`, `src/bloodclaw/cli.py`, `src/bloodclaw/eval/default_suite/*.json` (3 neu), `pyproject.toml`, `tests/component/test_cli_eval.py`, `tests/integration/test_eval_package_suite.py` (neu).
- **Klassen/Methoden:** neu `resolve_default_suite() -> Path` in `eval/replay.py`; `_cmd_eval_run` nutzt die verbindliche Auflösungskette `--suite` → `BLOODCLAW_EVAL_SUITE` → `resolve_default_suite()`.
- **Doku im selben Paket:** PE-1-2 Default-Suite in `ARCHITECTURE.md` §12.3 und `DESIGN.md` §13 `eval`.
- **Implementierungsreihenfolge:**
  1. Die drei Repo-Fixtures bytetreu nach `src/bloodclaw/eval/default_suite/` kopieren. In `pyproject.toml` unter `[tool.hatch.build.targets.wheel]` `force-include` für `src/bloodclaw/eval/default_suite` ergänzen; per `uv build` und Wheel-Inspektion (`unzip -l`) verifizieren, dass die JSON-Dateien im Wheel liegen.
  2. `resolve_default_suite()` mit `importlib.resources.files("bloodclaw.eval").joinpath("default_suite")` implementieren; fehlende Ressource → `FixtureError(..., "suite_not_found")`; bei gezippter Installation `as_file()`-Context, dessen Lebensdauer in `_cmd_eval_run` bis zum Suite-Ende gehalten wird.
  3. `DEFAULT_SUITE`-Konstante in `cli.py` entfernen; Hilfetext auf „Default: paketgebündelte Suite" umstellen.
  4. `BLOODCLAW_EVAL_SUITE` nur absolut akzeptieren; relative Angaben → `suite_not_found`.
- **Produktive Verdrahtung (Eingang→Senke):** Prozessaufruf `bloodclaw eval run` ohne `--suite` aus beliebigem CWD → `resolve_default_suite()` → Paketressourcen → `load_suite` → `run_suite` → Exit 0/1. Die Repo-Suite `tests/fixtures/traces` bleibt kanonische CI-Suite und wird in `testing.yml` künftig explizit mit `--suite tests/fixtures/traces` übergeben (AP-1.5), damit Repo- und Paket-Suite nicht still auseinanderlaufen; der Byt-Sync-Test überwacht die Kopien.
- **Fehlercodes/Sicherheitsgrenzen:** `suite_not_found` (Exit 1, stderr); kein stiller Leerlauf; kein CWD-relatives Lesen; keine Doppelpflege ohne Sync-Test.
- **Tests (exakte Pfade):** `tests/component/test_cli_eval.py` NEU `test_default_suite_works_from_foreign_cwd` (Subprozess mit `cwd=TemporaryDirectory()`, `PYTHONPATH=<repo>/src`), `test_env_suite_relative_rejected`, `test_env_suite_absolute_works`; `tests/integration/test_eval_package_suite.py` NEU `test_package_fixtures_match_repo_fixtures` (Bytvergleich aller `*.json` zwischen `tests/fixtures/traces` und `src/bloodclaw/eval/default_suite`) und `test_package_suite_passes_through_real_loop`.
- **Negativtests:** Paketressource fehlt (Patch auf `importlib.resources.files`) → Exit 1 mit `suite_not_found`; leere Paket-Suite → `empty_suite`; verändertes Paket-Fixture → Sync-Test rot.
- **Akzeptanzkriterien (messbar):** (a) `cd "$(mktemp -d)" && PYTHONPATH=<repo>/src python3 -m bloodclaw.cli eval run` → Exit 0, Ausgabe `3/3 fixtures passed`. (b) Sync-Test grün. (c) Alle bestehenden CLI-/Replay-Tests grün.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [x] `ae33fb9` |
| Befehl | [x] `uv run --locked pytest -q tests/component/test_cli_eval.py tests/integration/test_eval_package_suite.py` |
| Beobachtetes Ergebnis | [x] `15 passed, 3 subtests`; Byte-Sync, fehlende/leere Resource, Env-Ablehnung und Paket-Replay grün |
| User-Boundary-Nachweis | [x] Echter CLI-Prozess aus temporärem CWD mit absolutem Quell-PYTHONPATH: Exit 0, `3/3 fixtures passed`; installierter Wheel-Lauf in AP-1.5 ebenfalls Exit 0 |

### AP-1.5 · Wheel-Nachweis in CI und manuelles Smoke-Skript (L5)

- **Voraussetzungen/Dateien:** AP-1.4. Dateien: `.github/workflows/testing.yml`, `tests/manual/wheel_smoke.py` (neu), `tests/system/test_installed_cli.py` (neu).
- **Klassen/Methoden:** `tests/manual/wheel_smoke.py` mit `main() -> int`; `tests/system/test_installed_cli.py` mit Env-Gate `BLOODCLAW_TEST_INSTALLED_CLI` (Pfad zum installierten `bloodclaw`-Einstiegspunkt); ohne Gate `unittest.skipUnless`.
- **Doku im selben Paket:** Wheel-/CI-Nachweis in `ARCHITECTURE.md` §12.4 und `DESIGN.md` §14.
- **Implementierungsreihenfolge:**
  1. `tests/manual/wheel_smoke.py` implementieren: (a) `uv build` im Repo, (b) frische venv unter einem Temp-Verzeichnis außerhalb des Repos, (c) Wheel dort installieren, (d) aus einem zweiten frischen Verzeichnis den installierten Einstiegspunkt `bloodclaw eval run` ohne `--suite` aufrufen, (e) Exit 0 und `3/3 fixtures passed` erwarten, (f) zusätzlich `python -c "import bloodclaw.cli"` aus dem fremden Verzeichnis als Import-Nachweis ohne Checkout.
  2. `tests/system/test_installed_cli.py` implementieren: liest `BLOODCLAW_TEST_INSTALLED_CLI`, führt den echten installierten Prozess aus fremdem CWD aus, prüft Exit 0 und Fixture-Anzahl; ohne Env-Gate skip.
  3. `testing.yml` erweitern: nach dem bestehenden Block ein Schritt „Wheel outside checkout" mit `uv build`; `python3 -m venv "$RUNNER_TEMP/bc-wheel"`; Installation von `dist/*.whl` in diese venv; `cd "$RUNNER_TEMP"`; Setzen von `BLOODCLAW_TEST_INSTALLED_CLI` auf das installierte Binary und Ausführen von `tests/system/test_installed_cli.py` mit der venv-Python; zusätzlich direkter Aufruf des installierten `bloodclaw eval run` mit Erwartung Exit 0. Den bestehenden Replay-Schritt auf `bloodclaw eval run --suite tests/fixtures/traces` umstellen (explizite Repo-Suite).
- **Produktive Verdrahtung (Eingang→Senke):** CI-Push/PR → Wheel-Artefakt → frische venv außerhalb des Workspace → installierter Einstiegspunkt → paketgebündelte Suite → Exit-Code als CI-Gate. Lokal: `python3 tests/manual/wheel_smoke.py` für denselben Nachweis am Betreiberrechner.
- **Fehlercodes/Sicherheitsgrenzen:** Fehlendes Wheel, Installationsfehler oder Exit ungleich 0 lassen den CI-Schritt rot werden; kein `continue-on-error`; keine Checkout-Importe (Nachweis durch fremdes CWD und fehlendes `PYTHONPATH`).
- **Tests (exakte Pfade):** `tests/system/test_installed_cli.py` (Env-gesteuert, läuft im neuen CI-Schritt); `tests/manual/wheel_smoke.py` (manueller Nachweis, kein pytest). Bestehende Suiten unverändert.
- **Negativtests:** Wheel ohne Paket-Fixtures (Manipulation an `pyproject.toml` in einer Kopie) → CI-Schritt rot mit `suite_not_found`; Installation mit Checkout-`PYTHONPATH` ist unzulässig und wird im Skript ausdrücklich nicht gesetzt.
- **Akzeptanzkriterien (messbar):** (a) Neuer CI-Schritt grün auf einem PR. (b) `python3 tests/manual/wheel_smoke.py` lokal Exit 0 mit protokollierter Ausgabe. (c) `unzip -l dist/*.whl` listet `bloodclaw/eval/default_suite/*.json`.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [x] `2b9fa9e` (Review-Fixes `c852520`) lokal und in CI |
| Befehl | [x] `.venv/bin/python tests/manual/wheel_smoke.py`; [x] PR-#24-CI-Lauf |
| Beobachtetes Ergebnis | [x] Lokal Exit 0 unter CPython 3.12.3; CI Exit 0 unter CPython 3.12.16. Wheel-Fixtures `3/3`, Zip-Import `3/3`, frische Offline-`uv`-venv, Import ohne Checkout, installierter Eval `3/3`, Systemtest `1 OK`; alle 14 PR-Checks grün |
| User-Boundary-Nachweis | [x] Installierter Prozess aus Temp-Verzeichnis ohne Checkout-`PYTHONPATH`: lokal und in CI Exit 0 mit `3/3 fixtures passed`; CI-Log `[52162643428](https://github.com/pierelucas/BloodClaw/actions/runs/52162643428)` belegt zusätzlich `zipped_resource_check=3/3` und `wheel_smoke_ok` |

### AP-1.6 · Test-Taxonomieverzeichnisse anlegen und befüllen (L6)

- **Voraussetzungen/Dateien:** AP-1.1–AP-1.5 (die neuen Tests aus diesen Paketen ziehen in die Verzeichnisse ein). Dateien: `tests/unit/`, `tests/integration/`, `tests/system/`, `tests/live/`, `tests/manual/` (neu), `pyproject.toml`.
- **Klassen/Methoden:** keine neuen Produktivklassen; Struktur- und Konfigurationsarbeit.
- **Doku im selben Paket:** PE-1-3 Testtaxonomie in `ARCHITECTURE.md` §12.4.
- **Implementierungsreihenfolge:**
  1. Verzeichnisse anlegen: `tests/unit/`, `tests/integration/`, `tests/system/`, `tests/live/`, `tests/manual/`.
  2. Die in AP-1.3–AP-1.5 spezifizierten Tests dort ablegen: `tests/unit/test_session_id.py`, `tests/integration/test_eval_package_suite.py`, `tests/system/test_installed_cli.py`, `tests/manual/wheel_smoke.py`, `tests/live/.gitkeep`.
  3. `pyproject.toml` prüfen: `testpaths = ["tests"]` deckt die neuen Verzeichnisse bereits ab; Marker `live` ist vorhanden; `addopts = "-m 'not live'"` sicherstellen, damit `tests/live` nie im Standardlauf läuft.
  4. In `tests/live/` eine `README.md` ablegen, die den Opt-in-Vertrag festhält (`pytest -m live`, nur `BLOODCLAW_TEST_*`-Credentials, nie CI) — Dokumentationspflicht nach `AGENTS.md` Regel 14.
- **Produktive Verdrahtung:** Die Taxonomie wird ab diesem Paket von CI und lokalen Läufen tatsächlich verwendet; die Ebenenwahl je Behauptung ist in den folgenden Phasen verbindlich (`ARCHITECTURE.md` §12.4).
- **Fehlercodes/Sicherheitsgrenzen:** `tests/live` ohne Marker oder mit Produktiv-Credentials blockiert den Review; `.gitkeep`/`README.md` ohne ausführbaren Code sind reine Strukturplatzhalter und werden nicht als Testnachweis gezählt.
- **Tests (exakte Pfade):** `uv run --locked pytest -q -m "not live" tests/unit tests/integration tests/component` grün; `uv run --locked pytest -q -m live tests/live` sammelt 0 Tests und endet ohne Fehler (Leerlauf ist hier ausdrücklich erlaubt, da keine Live-Fälle Gegenstand dieser Phase sind).
- **Negativtests:** Ein Test in `tests/live` ohne `@pytest.mark.live` bzw. ohne Opt-in-Gate wird im Review beanstandet; Nachweis durch `pytest --collect-only -m "not live" tests/live` (muss 0 Items liefern).
- **Akzeptanzkriterien (messbar):** (a) Alle sechs Taxonomieverzeichnisse existieren versioniert. (b) `pytest --collect-only -q tests` listet Tests aus `unit`, `component`, `integration` (`system` nur mit Gate). (c) Der Standardlauf schließt `live` aus.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [x] `2b9fa9e` |
| Befehl | [x] `uv run --locked pytest --collect-only -q tests`; [x] `uv run --locked pytest --collect-only -q -m 'not live' tests/live`; [x] `uv run --locked pytest -q -m live tests/live` |
| Beobachtetes Ergebnis | [x] `207 tests collected`, Exit 0; Unit/Integration/System vorhanden, System ohne Gate `1 skipped`. Beide Live-Verzeichnis-Abfragen liefern null Tests und pytest Exit 5; der Owner akzeptiert Exit 5 ausdrücklich als Nicht-ausgeführt-Ergebnis, nicht als Live-Erfolg |
| User-Boundary-Nachweis | [x] Reine Strukturänderung: nicht anwendbar; Verhaltensnachweise liegen in AP-1.1–AP-1.5; Live-Opt-in- und Exit-5-Vertrag in `tests/live/README.md` |

### AP-1.7 · Dokumentationsabgleich und Phasenabschluss

- **Voraussetzungen/Dateien:** AP-1.1–AP-1.6. Dateien: `ARCHITECTURE.md`, `DESIGN.md`; `BUILD_PLAN.md` und `first_build/README.md` bleiben unverändert.
- **Klassen/Methoden:** keine.
- **Doku im selben Paket:** Nur abschließender Link-/Konsistenzcheck; die semantischen Änderungen wurden bereits in AP-1.1–AP-1.6 synchronisiert.
- **Abschließende Konsistenzprüfung:** Die semantischen Doku-Änderungen wurden bereits in den jeweiligen Implementierungspaketen synchronisiert; dieser Schritt prüft sie nur noch vollständig.
  1. **PE-1-1 (Deadline-Semantik):** `ARCHITECTURE.md` §12.3 und `DESIGN.md` §10.6 um den Satz ergänzen, dass Deadline-Ablauf als `TurnResult(aborted=True, error="deadline_exceeded")` endet und niemals als Exception propagiert; Nutzerabbruch bleibt `error=None`.
  2. **PE-1-2 (Default-Suite):** `ARCHITECTURE.md` §12.3 Suite-Absatz präzisieren: Default-Suite wird aus Paketressourcen `bloodclaw/eval/default_suite` aufgelöst; `tests/fixtures/traces` bleibt kanonische CI-Suite und wird explizit per `--suite` übergeben; Byt-Sync-Test verhindert doppelte Wahrheit. `DESIGN.md` §13 Bereich `eval` um die `suite_dir`-Auflösungsreihenfolge ergänzen.
  3. **PE-1-3 (Taxonomie):** `ARCHITECTURE.md` §12.4 auf den nun existierenden Verzeichnisstand verweisen.
  4. Fortschritt ausschließlich in dieser Checkliste und im PR-Nachweis führen; `BUILD_PLAN.md` bleibt als unveränderte Roadmap erhalten.
- **Produktive Verdrahtung:** Doku-Änderungen werden im selben PR wie die Code-Änderungen gemergt (AGENTS.md Regeln 8 und 17).
- **Fehlercodes/Sicherheitsgrenzen:** Keine Sicherheitsanforderungen abschwächen; die Präzisierungen dokumentieren nur das neue, strengere Verhalten.
- **Tests (exakte Pfade):** `git diff --check`; `python3 .github/scripts/check.py "$(git branch --show-current)"`.
- **Negativtests:** Links auf nicht existierende Abschnitte werden vom Check-Skript beanstandet.
- **Akzeptanzkriterien (messbar):** (a) PE-1-1–PE-1-3 sind in `ARCHITECTURE.md`/`DESIGN.md` synchron; `BUILD_PLAN.md` ist nachweislich unverändert. (b) Check-Skript grün. (c) Die PR-Beschreibung nennt Revision, Befehle, Ergebnisse und Boundary-Nachweise aller APs.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [x] `2b9fa9e` plus finale Dokumentationsrevision |
| Befehl | [x] `git diff --check && python3 .github/scripts/check.py "$(git branch --show-current)"` |
| Beobachtetes Ergebnis | [x] Beide Checks Exit 0 für den finalen Dokumentationsdiff; `BUILD_PLAN.md` unverändert; PE-1-1–PE-1-3 in `ARCHITECTURE.md` und `DESIGN.md` synchronisiert |
| User-Boundary-Nachweis | [x] Reine Doku-Änderung: nicht anwendbar; Verhaltensnachweise liegen in AP-1.1–AP-1.5 |

### Implementierungsnachweise und Abweichungen (historisch `ae33fb9`; final siehe §14)

- Hatchling enthält die drei JSON-Dateien über die vorhandene `packages = ["src/bloodclaw"]`-Konfiguration bereits. Ein zusätzlicher `force-include`-Eintrag erzeugte nachweislich doppelte Wheel-Pfade und wurde entfernt. Der anschließende Wheel-Bau und die Archivprüfung belegen `3/3` Paket-Fixtures; die fachliche Anforderung ist damit ohne doppelte Registrierung erfüllt.
- `uv venv --no-python-downloads` ersetzt `python3 -m venv`, weil auf dem Nachweis-Host `ensurepip` fehlt. Derselbe portable Mechanismus steht im CI-Schritt. Die Installation erfolgt offline aus dem gebauten Wheel.
- Der historische lokale Lauf `ae33fb9` umfasste `200 passed, 1 skipped`; der aktualisierte lokale und CI-Nachweis mit `207 collected`, `206 passed, 1 skipped` und grünem Wheel-Schritt steht in §14.
- Der leere Live-Lauf liefert bei pytest 9.2.0 Exit 5 (`no tests ran`). Die wörtliche Planerwartung Exit 0 wurde nicht durch einen Platzhalter-Test oder eine abgeschwächte Assertion „repariert“; der Owner hat Exit 5 ausdrücklich als Nicht-ausgeführt-Ergebnis akzeptiert (§14).

## 9. End-to-End-Abläufe

1. **Hauptpfad (Eval aus installiertem Wheel):** Betreiber öffnet ein beliebiges leeres Verzeichnis → `bloodclaw eval run` (installiertes Wheel, kein `--suite`) → `cli.main` → `_cmd_eval_run` → `resolve_default_suite()` liefert Paketressourcen → `load_suite` validiert 3 Fixtures fail closed → `run_suite` → je Fixture `replay_fixture` → `run_turn` mit `ScriptedModel`/`_FixedClock` → `RuntimeInfoHandler` über `_Registry` → `TurnResult` mit `session_id` → `_check_expectations` → Exit 0 mit `3/3 fixtures passed`.
2. **Fehlerpfad Deadline (L1/L2):** Modell antwortet nach Deadline-Überschreitung mit `finished=True` → finaler Check innerhalb des `try` wirft `DeadlineExceededError` → gefangen → `TurnResult(aborted=True, error="deadline_exceeded", session_id=...)` → Replay vermerkt `loop_error: deadline_exceeded` → CLI Exit 1, kein Traceback. Variante Tool-Dispatch: Deadline läuft vor einem Call ab → Check in der inneren Schleife verhindert `_dispatch` → Handler-Zähler bleibt 0.
3. **Fehlerpfad Suite (L4):** Paketressource fehlt oder `BLOODCLAW_EVAL_SUITE` ist relativ → `FixtureError("suite_not_found")` → stderr `fixture_error: ... suite_not_found` → Exit 1; kein Leerlauf-Erfolg.
4. **Abbruch (Nutzer):** `abort_event` gesetzt zwischen zwei Calls → `_check_abort()` → `TurnAbortedError` → `TurnResult(aborted=True, error=None)`; bereits fertige Call/Result-Paare bleiben erhalten, unfertige Calls erhalten kein Ergebnis.
5. **Neustart/Wiederholung:** Determinismus-Nachweis: dieselbe Fixture zweimal durch den Loop liefert identische fachliche Ergebnisse (`test_determinism_same_fixture_twice`, Bestand); der Wheel-Smoke aus AP-1.5 wiederholt den Hauptpfad in frischer Umgebung ohne Checkout.

## 10. High-Throughput-Teststrategie

- **Gebündelte Änderungen:** AP-1.1 und AP-1.2 betreffen dieselbe Datei `core/turn.py` und werden in einem Diff-Durchgang umgesetzt; vor dem ersten Testlauf stehen alle Änderungen des Pakets.
- **Gezielte Paketprüfungen:** pro Paket genau ein Befehl gemäß Fortschrittscheckliste (z. B. `uv run --locked pytest -q tests/component/test_turn.py -k deadline`); keine projektweiten Läufe zwischen Einzeländerungen; Ruff/Typprüfer nur bei konkretem Bedarf auf den betroffenen Pfaden.
- **Abschlusslauf pro PR:** ein finales `uv sync --locked` sowie `uv run --locked ruff check . .github/scripts`, `uv run --locked ruff format --check . .github/scripts`, Typprüfer (`pyright` falls vorhanden, sonst `mypy .`), `.venv/bin/pytest -m "not live" --ignore=tests/live`, `.venv/bin/bloodclaw eval run --suite tests/fixtures/traces` sowie der neue CI-Wheel-Schritt; keine identischen lokalen Vorab-Läufe, CI-Ergebnisse abwarten.
- **Echte SQLite-Nutzung:** in Phase 1 nicht anwendbar (keine Migration, Abschnitt 7); ab Phase 2 verbindlich gegen echte SQLite-Dateien.
- **Injizierte Zeit/Zufall/Provider:** Deadline-Tests nutzen `_FakeClock` mit explizitem `advance`; Modell über `ScriptedModel`; kein Netz, keine Zufallsquellen im Loop. Rot-Nachweise (neue Regressionstests auf Altstand rot) werden im PR festgehalten.

## 11. User-Boundary-Matrix

| Nutzeraktion | Äußerste Grenze | Umgebung/Viewport | Erwartung | Erforderlicher Beweis |
|---|---|---|---|---|
| `bloodclaw eval run` im Repo | CLI-Prozess (Subprocess) | Repo-Root, Linux, Python 3.12 | Exit 0, `3/3 fixtures passed` | `tests/component/test_cli_eval.py::test_eval_run_default_suite_from_repo_root` (Bestand) plus PR-Protokolle |
| `bloodclaw eval run` aus fremdem Verzeichnis (Quell-PYTHONPATH) | CLI-Prozess | `mktemp -d` als CWD | Exit 0 über Paket-Suite | `test_default_suite_works_from_foreign_cwd` (neu) |
| `bloodclaw eval run` aus installiertem Wheel | Installer/Paket plus CLI-Prozess | frische venv außerhalb des Checkouts, CWD `$RUNNER_TEMP` | Exit 0 ohne Checkout-Importe | CI-Schritt „Wheel outside checkout" plus `tests/system/test_installed_cli.py` plus `tests/manual/wheel_smoke.py` |
| Turn mit abgelaufener Deadline | Agent-Loop über CLI/Replay | injizierte Uhr, kein Netz | kontrolliertes Ergebnis `deadline_exceeded`, Exit 1, kein Traceback, null Tool-Ausführungen nach Deadline | neue Fälle in `tests/component/test_turn.py` plus Slow-Fixture aus `tests/manual` |
| `BLOODCLAW_EVAL_SUITE` relativ setzen | CLI-Prozess | beliebiger CWD | Exit 1 mit `suite_not_found` | `test_env_suite_relative_rejected` (neu) |
| Taxonomie-Verzeichnisse | Repository-Struktur | — | Verzeichnisse versioniert, Standardlauf schließt `live` aus | `pytest --collect-only`-Protokolle aus AP-1.6; Verhaltens-Boundary „nicht anwendbar" begründet |

## 12. Definition of Done und sitzungsübergreifende Checkliste

**Pakete:**

- [x] AP-1.1 Deadline-Behandlung vereinheitlicht, Regressionstests grün, Rot-Nachweis dokumentiert (`ae33fb9`; Altstand `6065825`: 3 erwartete Failures).
- [x] AP-1.2 Kein Tool-Dispatch nach Deadline, Handler-Zähler-Tests grün; manueller CLI-Smoke mit Positivkontrolle grün.
- [x] AP-1.3 `session_id` validiert und attribuiert, Unit- und Komponententests grün (`38 passed, 10 subtests`).
- [x] AP-1.4 Default-Suite aus Paketressourcen, Sync-Test grün, fremder CWD nachgewiesen (`15 passed, 3 subtests`; CLI `3/3`).
- [x] AP-1.5 Lokaler Wheel-/Zip-/System-Smoke und CI-Wheel-Schritt grün (`2b9fa9e`; lokal CPython 3.12.3, CI CPython 3.12.16).
- [x] AP-1.6 Taxonomieverzeichnisse versioniert und Collection `207 tests` nachgewiesen; der leere Live-Lauf endet mit pytest Exit 5, das der Owner ausdrücklich als Nicht-ausgeführt-Ergebnis akzeptiert hat.
- [x] AP-1.7 Doku-Abgleich PE-1-1–PE-1-3 synchron, `git diff --check` und Repository-Check grün; finale Ergebnisse und Revisionsgrenze stehen in §14.

**Migrationen:** keine (Abschnitt 7).

**Fixtures:** Repo-Suite `tests/fixtures/traces` unverändert grün; Paket-Kopien bytetreu (Sync-Test); jede Pflichtfixture scheitert weiterhin an einem leeren Lauf (Bestandstest `test_empty_run_fails_each_shipped_fixture`).

**Doku:** `ARCHITECTURE.md` §12.3/§12.4 und `DESIGN.md` §10.6/§13 synchronisiert; `BUILD_PLAN.md` bleibt unverändert.

**Externe Nachweise:** Für die Code-Revision `2b9fa9e` sind alle 14 PR-#24-Checks grün; der Quality-Lauf `52162643428` enthält Offline-Tests, Repo-Replay sowie Wheel-, Zip- und installierten-Systemtest. Die abschließende reine Dokumentationsrevision wird ebenfalls in PR #24 geprüft; ihr finales CI-Ergebnis wird in der PR-Beschreibung geführt. Spätere native/Kiri/Live-/Viewport-Gates bleiben ausdrücklich in `first_build/phase-00-audit.md` offen.

## 13. Rollback, Dokumentationsabgleich und Handoff

**Rollback:** Da keine Schema- oder Datenänderung vorliegt (Abschnitt 7), ist der Rückweg ein Revert des Phasen-PRs. Einzelpaket-Rollback in umgekehrter Reihenfolge: AP-1.7 (Doku), AP-1.6 (Verzeichnisse samt neuer Tests entfernen), AP-1.5 (CI-Schritt und Smoke-Skript), AP-1.4 (Paket-Fixtures und `resolve_default_suite` zurücknehmen), AP-1.3 (`session_id`-Attribution zurücknehmen; das `TurnResult`-Feld zu entfernen erfordert die gemeinsame Migration aller Aufrufstellen), AP-1.2/AP-1.1 (Deadline-Änderungen zurücknehmen). Vor einem Revert von AP-1.4 sicherstellen, dass `testing.yml` nicht mehr auf die Paket-Suite verweist. Ein Datenverlust ist ausgeschlossen, da keine Persistenz betroffen ist.

**Dokumentationsabgleich:** verbindlich gemäß AP-1.7: `ARCHITECTURE.md` §12.3/§12.4 und `DESIGN.md` §10.6/§13 (`eval`). `BUILD_PLAN.md` einschließlich Etappe 1 und Abschnitt „Prüfungen und Rückweg je PR" bleibt unverändert; der Umsetzungsstand wird nur hier und im PR geführt. `first_build/README.md` §4 enthält `src/bloodclaw/eval/default_suite/` bereits in der verbindlichen Zielstruktur; PE-1-2 präzisiert Paketierung und Byt-Sync und ist in `ARCHITECTURE.md` §12.3 zu synchronisieren.

**Handoff (verpflichtender Abschlussbericht gemäß AGENTS.md Regel 20):** geänderte Dateien (aus Abschnitt 5), tatsächlich ausgeführte Befehle mit Ergebnissen (aus den Fortschrittschecklisten), Verhalten (Deadline-Semantik, Suite-Auflösung), Risiken (Paket-Fixture-Drift ohne Sync-Test; gezippte Installationen über `as_file`), Nebenwirkungen (CI-Laufzeit erhöht sich um Wheel-Bau und Installation), Rollback-Pfad (oben), offene Punkte und Blocker (z. B. ausstehender CI-Nachweis). Keine Behauptung „fertig" ohne die genannten Nachweise.

---

**Bewusste Planungsentscheidungen dieser Phase (mit Doku-Abgleich in AP-1.7):**

- **PE-1-1:** Deadline-Ablauf und Nutzerabbruch werden fachlich getrennt (`error="deadline_exceeded"` vs. `error=None`), beide mit `aborted=True`; die Exception-Hierarchie (`DeadlineExceededError` erbt von `TurnAbortedError`) hält Bestands-`except`-Pfade kompatibel.
- **PE-1-2:** Die Default-Suite wird als Bytekopie unter `src/bloodclaw/eval/default_suite/` paketgebündelt; `tests/fixtures/traces` bleibt kanonische CI-Suite; ein Byt-Sync-Test verhindert doppelte Wahrheit. Der Verzeichnisname `default_suite` vermeidet eine Importkollision mit dem in der Zielstruktur vorgesehenen Modul `eval/fixtures.py`. Diese Paket-Zusatzdatei ist in der Zielstruktur aus `first_build/README.md` §4 aufgeführt und ist in `ARCHITECTURE.md` §12.3 zu synchronisieren.
- **PE-1-3:** `BLOODCLAW_EVAL_SUITE` akzeptiert nur absolute Pfade (fail closed gegen CWD-abhängiges Verhalten).
- **PE-1-4:** Der Wheel-Nachweis wird als eigener CI-Schritt plus Env-gesteuertem Systemtest plus manuellem Skript geführt; `tests/live` bleibt in Phase 1 bewusst leer (Opt-in-Vertrag in `tests/live/README.md`).

## 14. Review-Nachtrag und Phasenabschluss (`c852520`/`2b9fa9e`)

### Tatsächlich ausgeführte Nachweise

- Die Review-Korrekturen sind in `c852520` (`fix: harden eval fixture boundaries`) enthalten. Der CI-Wheel-Schritt ruft dasselbe `tests/manual/wheel_smoke.py` wie der lokale Nachweis auf; dadurch entfallen abweichende CI-/Manual-Logik und der Zip-Import-Pfad wird mitgeprüft. Ungültige Fixture-Dateinamen und ungültige `response_matches`-Regexe werden als `FixtureError` mit `invalid_session_id` beziehungsweise `invalid_regex` abgelehnt; die CLI endet mit Exit 1 ohne Traceback. Die normalisierte Fixture-Session-ID wird einmal berechnet und für alle Turns sowie das kombinierte Ergebnis verwendet.
- `2b9fa9e` (`fix: run wheel smoke with locked Python`) ändert ausschließlich den CI-Aufruf auf `.venv/bin/python tests/manual/wheel_smoke.py`. Das CI-Log von `c852520` hatte gezeigt, dass das vorherige `python3` dort /usr/bin/python3 3.14.4 statt der gesperrten Python-3.12-Umgebung benutzte. Produktionscode wurde durch `2b9fa9e` nicht geändert.
- Gezielter Lauf über `test_eval_replay.py`, `test_cli_eval.py`, `test_turn.py` und `test_eval_package_suite.py` am unveränderten Produktionscode-Stand: **53 passed, 6 subtests passed**, Exit 0.
- `ruff check . .github/scripts`: Exit 0; `ruff format --check . .github/scripts`: **58 files already formatted**. `mypy .`: **Success: no issues found in 27 source files**. Der isolierte Ruff-S-Security-Lauf mit den dokumentierten engen Test-Ausnahmen: Exit 0.
- Lokaler Offline-Lauf `c852520` nach `uv sync --locked`: **207 collected, 206 passed, 1 skipped**. Der Skip ist der ohne explizites Env-Gate deaktivierte installierte-CLI-Systemtest; derselbe Test läuft im Wheel-Smoke und wird dort mit `Ran 1 test … OK` ausgeführt. Der finale CI-Lauf `2b9fa9e` bestätigt unabhängig **206 passed, 1 skipped** und Repo-Replay **3/3**.
- Lokal `bloodclaw eval run` mit paketgebündelter Default-Suite und `bloodclaw eval run --suite tests/fixtures/traces`: jeweils **3/3 fixtures passed**, Exit 0.
- `pytest --collect-only -q tests`: **207 tests collected**, Exit 0. `pytest --collect-only -q -m 'not live' tests/live`: null Tests, Exit 5. `pytest -q -m live tests/live`: `no tests ran`, Exit 5. Der Owner hat Exit 5 für die absichtlich leere Live-Suite ausdrücklich akzeptiert. Das ist ein dokumentierter **nicht ausgeführter** Live-Nachweis, kein bestandener Live-Test; ein Platzhalter-Test wurde nicht hinzugefügt. Die Semantik steht auch in `tests/live/README.md`.
- `python3 tests/manual/deadline_smoke.py`: Exit 0 (`deadline_smoke_ok`). Der Wheel-Smoke endet lokal mit `python3` und nach der CI-Korrektur mit `.venv/bin/python` jeweils Exit 0 unter CPython 3.12.3 (`wheel_smoke_ok`) mit `wheel_fixture_check=3/3`, `zipped_resource_check=3/3`, installiertem Eval `3/3` und Systemtest `Ran 1 test … OK`.
- **Finale Code-CI `2b9fa9e`:** alle **14/14 PR-#24-Checks erfolgreich**. Der Quality-Lauf [52162643428](https://github.com/pierelucas/BloodClaw/actions/runs/52162643428) belegt CPython **3.12.16**, **206 passed, 1 skipped**, Repo-Replay **3/3**, `wheel_fixture_check=3/3`, `zipped_resource_check=3/3`, installierten Eval **3/3**, Systemtest **OK** und `wheel_smoke_ok`.
- Die abschließende Revision nach diesem Eintrag ändert nur Nachweise/Dokumentation. Ihr eigener CI-Lauf wird wie jede Revision in PR #24 geführt; das finale Ergebnis wird in der PR-Beschreibung ergänzt, ohne dass diese Datei einen selbstreferenziellen Commit-Hash enthalten muss.

### Bewusst an spätere Phasen übergebenene Review-Befunde

- Die Deadline-Prüfungen sind kooperative Checkpoints. Ein ewig blockierender awaited `model.complete`- oder `handler.call`-Aufruf hat noch keinen harten Watchdog. Außerdem kann das breite `except Exception` in `_dispatch` `TurnAbortedError`/`DeadlineExceededError` in `tool_error` umwandeln. Das wurde in dieser kleinen Phase-1-Korrektur nicht umgebaut; die Provider-/Worker-Phasen müssen das zusammen mit der Whole-Call/Result-Behandlung ausdrücklich entwerfen und testen.
- `validate_session_id` erfüllt weiterhin genau den Phase-1-Vertrag (Trim, 1–128 Zeichen, Ablehnung von Kontrollzeichen unter `0x20`). `/`, `\`, `..`, DEL und C1-Controlzeichen sind nicht zusätzlich verboten. Vor einer Verschärfung für die Phase-2-Persistenz müssen Spezifikation und Tests synchron geändert werden; stillschweigende Verschärfung ist nicht erfolgt.
- `max_steps` zählt weiterhin Modellaufrufe, nicht einzelne Tool-Aufrufe.
- Zusätzliche Replay-Schema-Härtung bleibt für die später betroffene Eval-/Provider-Arbeit offen: `exact_tool_calls`, Unterschied zwischen fehlendem Schlüssel und `null`, Fehlerhaltung über mehrere Turns sowie aborted Ergebnisse mit `error=None`.
