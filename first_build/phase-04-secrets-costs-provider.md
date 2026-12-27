# Phase 4 · Secrets, Kosten und Provider (Migration 7)

## 1. Metadaten

| Feld | Wert |
|---|---|
| Phase | 4 · Secrets, Kosten und Provider |
| Ist-Status | Bestand vorhanden und komponentgetestet (PR #18): `usage/budget.py` (atomare Reservierung im Prozess, JSONL-Ledger), `providers/router.py` (Routing gegen Capabilities/Datenschutz/Kosten, Fallback-Kette), dazu der versionierte Bestandsbaustein `integrations/secret_manager.py` mit `tests/component/test_secret_manager.py`; 19 Komponententests. Die in Abschnitt 4 belegten Lücken werden geschlossen. |
| Voraussetzungen | Phase 3 abgeschlossen: Schema 6 mit Principals, Boot-IDs (`gateway_boots`) und serialisiertem Storage-Zugriff; produktive Dispatcher-Kette. Erwarteter Nachweis: `uv run --locked pytest -q -m "not live" tests/component/test_budget_router.py tests/component/test_secret_manager.py` grün. |
| Reservierte Migration | **Gateway-Migration 7** (verbindlich gemäß `first_build/README.md` §6): Secret-Metadaten, Usage-Reservierungen, Provider-Versuchsattribution. Vollständige DDL in Abschnitt 7. |
| Äußerste Produktionsgrenze | Echter Turn mit produktivem HTTP-ModelAdapter gegen einen lokalen simulierten Provider (Testserver, keine externen APIs); Secret-Auflösung ausschließlich im gebundenen Adapter; Kostenbuchung in `costs.jsonl`; Crash während einer aktiven Reservierung mit konservativer Nachbuchung nach Neustart. |

## 2. Ziel und Nicht-Ziele

**Messbarer Endzustand:**

1. `gateway.sqlite` steht auf Schema-Version 7 mit `secret_bindings` (nur Metadaten), `usage_reservations` (aktive Reservierungen) und `provider_attempts` (Versuchsattribution).
2. Der bestehende `SecretManager` ist an eine Gateway-Factory gebunden; es gibt keinen generischen Klartextpfad und keinen automatischen Backendwechsel; Secret-Werte erscheinen nie in Prozessargumenten, Worker-Umgebungen, UI, Logs, History oder Telemetrie.
3. Es existiert genau ein kanonischer streaming- und tool-fähiger `ModelAdapter`-Vertrag (die bisherige Protocol-Dublette ist aufgelöst) sowie eine produktive HTTP-Implementierung mit SSE-Streaming, Tool-Calls, Fehlerklassifikation und Replay-Sperre.
4. `costs.jsonl` bleibt kanonisch und append-only für Kostenfakten; aktive Reservierungen liegen in SQLite und werden nach Reconcile entfernt; nach einem Crash werden Reservierungen nachweislich toter Boots konservativ zum Maximum gebucht.
5. Observability schreibt JSONL nach Schema v2 mit Redaktion, Kürzung, Rotation/Retention; der optionale OTLP-Export ist queue-basiert und additiv.
6. Angeforderter und tatsächlich bedienender Provider/Modell werden je Versuch getrennt attribuiert (`provider_attempts` plus Kostenzeile).

**Nicht-Ziele:**

- Keine weiteren Provider-Adapter außer der einen produktiven HTTP-Implementierung (OpenAI-kompatibles Chat-Completions-Profil); lokale Laufzeiten, STT/TTS/Embedding folgen in Phase 5.
- Kein Bitwarden-Neubau: der Bestands-Leseadapter bleibt unverändert und wird nur an die Factory gebunden.
- Keine TUI-/Web-Oberflächen für Secrets (lokale Betreiber-TUI folgt in Phase 5/16); keine automatischen Rotationen.
- Keine Live-Tests gegen echte Provider in CI; Live bleibt opt-in (`tests/live`, `BLOODCLAW_TEST_*`).
- Kein automatischer Wechsel zwischen Secret-Backends, kein Klartext-Fallback bei Backend-Ausfall.

## 3. Verbindliche Quellen

- `AGENTS.md` · Muss-Anforderungen „SSH-Geräte und Secret-Manager" (Zugangsdaten ausschließlich über zweckgebundene Secret-Referenzen), „Provider-Routing" (Fehlerklassifikation, abgebrochene Aufrufe nie wiederholen, nach sichtbarer Ausgabe/Tool-Calls kein Replay, requested vs. serving getrennt attribuiert), „Kosten und Budgets" (append-only, `pricing_available`/`unpriced_tokens`, Tages-/Monatslimits vor dem Aufruf, block Default, Warnschwelle 80 %), „Beobachtbarkeit" (JSONL-Schema, Rotation/Retention, standardmäßig redigiert/gekürzt, LLM-Payloads off, optionales OTLP), Arbeitsregeln 1–5 (Single Source of Truth, keine Secrets in Code/Logs/Fixtures, fail closed), 9, 11–16.
- `ARCHITECTURE.md` §3.10 und §3.10.1 (Secret-Manager: Referenzen/Handles, Bindungen mit Handle/Typ/Eigentümer/Verbraucher/Zweck/Ziel/Version, kein Klartext-Ersatz, kein automatischer Backendwechsel, Nachweis nur mit Metadaten; Implementierungsstand: Gateway-Factory liefert Autorisierungsresolver und Session-Speicher), §5.1 (Provider-Routing: Capabilities, Fehlerklassifikation, Attribution), §5.3 (Auflösung und Failover: Retry nur vor erster beobachtbarer Nebenwirkung), §11.1 (Kosten-/Budgetarchitektur: append-only `CostRecord`, Preise, Budgetprüfung vor dem Aufruf, Reservierung/Reconcile, konservative Buchung), §11.2 (Beobachtbarkeit: JSONL Schema 2, Persistenzmodi, Tool-I/O redacted/40960 Bytes, LLM-Payloads off, OTLP optional queue-basiert), §11.3 (Konfigurationslebenszyklus).
- `DESIGN.md` §6.6 (Secret-Manager-Bedienung), §11.1/§11.2 (Kosten/Beobachtbarkeit nutzersichtbar), §13 Konfigurationsbereiche `cost`, `observability`, `providers`/`models`, `secrets`, §14 Akzeptanzkriterien (u. a. „Bei Restbudget für einen Aufruf darf von zwei konkurrierenden Anfragen exakt eine starten", „Nach erstem sichtbarem Token, Toolaufruf oder Abbruch erfolgt kein Replay", „Synthetischer Secret-Marker fehlt in Prozessargumenten, UI, Logs und History", Routing-/Secrets-Kriterien).
- `COMMANDS.md` · `/cost`, `/usage`, `/secrets …` (nur lokale Betreiber-TUI; keine Werte als Argumente) als spätere Oberflächen auf denselben Services.
- `BUILD_PLAN.md` · Etappe 4 (SecretManager vor dem ersten externen Modellaufruf an die Gateway-Factory anschließen; Bindungen je Dienst und Zweck prüfen; fehlender CLI/gesperrter Tresor löst keine stillen Wechsel aus; Tages-/Monatsbudget atomar reservieren, nach jeder Antwort abgleichen, unbekannten Verbrauch konservativ buchen; JSONL mit Attribution, Rotation, redigierten Fehlern, optional OTLP; zuerst einen konfigurierten Textadapter mit Streaming und Toolaufrufen; Abnahme: exakt eine von zwei konkurrierenden Anfragen, Fehler vor Ausgabe darf zum zulässigen Ersatz führen, kein Replay nach erstem Token/Toolaufruf/Abbruch, synthetischer Secret-Marker fehlt überall), „Ausgangslage und Zuständigkeiten" (SecretManager als vorhandener Baustein).
- `first_build/README.md` §4 (Zielstruktur `usage/*`, `providers/*`, `gateway/*`), §5 (Datenbesitz: Secret-Werte ausschließlich gebundener Secret-Store, nur Metadaten in `gateway.sqlite`; Kostenfakten append-only `costs.jsonl`; aktive Budgetreservierungen kurzlebige Zeilen in `gateway.sqlite`, nach Reconcile entfernt, keine zweite Kostensumme; Diagnoseereignisse JSONL Schema 2, optional OTLP), §6 (Migration 7), §7 („Speicherfehler: fail closed; keine stille Default-, Backend-, Provider-…-Alternative"), §8 (Vorlagenaufbau).

## 4. Bestand und Lücken

**Vorhandene Dateien/Symbole (durch vollständiges Lesen verifiziert):**

- `src/bloodclaw/usage/budget.py`: `BudgetError`, `BudgetLimits(daily_usd, monthly_usd, on_limit="block", warn_threshold=0.8)`, `TokenUsage(input_tokens, output_tokens, cost_usd, pricing_available)` mit `unpriced_tokens`, `BudgetReservation(reservation_id, max_cost_usd, created_at)`, `UsageEntry`, `BudgetEnforcer` mit `check_and_reserve` (Limits gegen Ledger-Summen plus **in-memory** `self._reservations`), `reconcile` (append `costs.jsonl`), `reconcile_failed` (konservativ zum Maximum mit provider/model/role `"unknown"`), `remaining_today`, `status`.
- `src/bloodclaw/providers/router.py`: `ProviderError`, `RouteDecision`, `ProviderCapabilities(streaming, tool_calls, local)`, `ProviderProfile`, `RouteContext`, `RouteResult`, `check_route`, `ModelCallResult` (requested/serving Attribution, `replayed`-Flag — derzeit ungenutzt), **`ModelAdapter`-Protocol (Dublette zu `core/turn.py`)**, `Router` mit `resolve`/`resolve_with_fallback` (Fallback nur bei DENY_CAPABILITY/DENY_COST; Datenschutz/local_only ohne Fallback).
- `src/bloodclaw/core/turn.py`: eigenes `ModelAdapter`-Protocol (`complete(messages, tools) -> ModelResponse`).
- `integrations/secret_manager.py` (versioniert): `SecretError`, `Binding(backend, key, consumer, purpose, target, revision)`, `BitwardenCLI` (isolierter Leseweg, `BW_SESSION` nur im CLI-Prozess), `SecretManager(native_root, authorize, bitwarden)` mit `resolve(handle, *, consumer, purpose, target)` (Autorisierungsvergleich vor und nach dem Lesen, `access_denied`/`access_revoked`/`backend_disabled`, kein Klartext-Fallback).
- Tests: `tests/component/test_budget_router.py` (Budget + Router), `test_secret_manager.py` (importiert aus `integrations.secret_manager`), `tests/support/fake_bw.py`.

**Belegte Lücken:**

| # | Lücke | Belegstelle | Auswirkung |
|---|---|---|---|
| L1 | Kein Secret-Metadaten-Schema, keine Gateway-Factory | `secret_bindings` fehlt; `SecretManager.authorize` ist eine injizierte Callback ohne Store-Anbindung; `integrations/` liegt außerhalb des Pakets (nicht im Wheel). | Bindungen nicht persistent/prüfbar; installierte Provider können den Manager nicht erreichen; ARCHITECTURE §3.10.1-Forderung „Gateway-Factory" unerfüllt. |
| L2 | Reservierungen nur in-memory | `BudgetEnforcer._reservations: dict` im Prozess. | Nicht crash-fest, nicht prozessübergreifend atomar; nach Crash gehen aktive Reservierungen verloren (unterschätztes Budget). |
| L3 | Protocol-Dublette `ModelAdapter` | `core/turn.py` und `providers/router.py` definieren dasselbe Protocol getrennt. | Verstoß gegen „keine parallelen Dubletten"; Streaming-Vertrag fehlt ohnehin. |
| L4 | Kein produktiver ModelAdapter | Keine `providers/adapter.py`/`http.py`; `ModelCallResult` ungenutzt; Router ohne echte Aufrufe. | Kein streaming-/tool-fähiger Adapter, keine Fehlerklassifikation am echten HTTP-Pfad, keine Replay-Sperre gegen echte Versuche. |
| L5 | Keine Versuchsattribution persistent | `provider_attempts` fehlt. | Requested vs. serving und Fehlerklassen je Versuch nicht nachvollziehbar. |
| L6 | Keine Observability | Keine `usage/observability.py`/`otlp.py`; keine JSONL-Schema-v2-Ereignisse aus Dispatcher/Budget/Router. | ARCHITECTURE §11.2 nicht eingelöst. |

## 5. Datei- und Änderungstabelle

| Pfad | Aktion | Verantwortung |
|---|---|---|
| `src/bloodclaw/storage/migrations.py` | MODIFY | Migration 7 (DDL Abschnitt 7); Version 7. |
| `src/bloodclaw/storage/worker.py` | MODIFY | `SCHEMA_VERSION = 7`; Zugriffsmethoden für `secret_bindings`, `usage_reservations`, `provider_attempts` (Principal-/Scope-Pflicht aus Phase 2). |
| `src/bloodclaw/gateway/secrets.py` | ADD | Paket-internes Zuhause des SecretManager: Implementierung aus `integrations/secret_manager.py` per `git mv` übernehmen (unveränderte Logik) sowie `SecretBindingRecord` und `build_authorize_resolver(storage, owner_scope, revocations, *, wall_clock=None)`. Planungsentscheidung PE-4-1. |
| `integrations/secret_manager.py` | DELETE | Entfällt durch `git mv` nach `src/bloodclaw/gateway/secrets.py`; keine Doppelimplementierung. Nur der Verweis in `ARCHITECTURE.md` §3.10.1 wird in AP-4.9 synchronisiert; `BUILD_PLAN.md` bleibt unverändert. |
| `.github/workflows/secret-manager.yml` | MODIFY | Testaufruf nach dem `git mv` mit `PYTHONPATH=src` ausführen, damit `bloodclaw.gateway.secrets` ohne Installation importiert wird; keine produktive Laufzeitabhängigkeit. |
| `src/bloodclaw/gateway/bootstrap.py` | MODIFY | Factory `secret_manager()` bindet `SecretManager` an den SQLite-Autorisierungsresolver (Owner-Scope, aktive Bindungen) und den lokalen Session-Speicher; Pflichtreferenzen vor Bereitschaft prüfen. |
| `src/bloodclaw/usage/budget.py` | MODIFY | `BudgetEnforcer` auf SQLite-Reservierungen umstellen (`usage_reservations`); `costs.jsonl` bleibt kanonisch append-only; Crash-Reconcile konservativ; bestehendes API bleibt als Fassade erhalten. |
| `src/bloodclaw/usage/ledger.py` | ADD | `CostLedger`: append-only Schreib-/Lesezugriff auf `costs.jsonl` (aus `budget.py` herausgelöst, keine zweite Kostensumme). |
| `src/bloodclaw/usage/observability.py` | ADD | `ObservabilityLogger`: JSONL Schema v2, Redaktion/Kürzung, Persistenzmodi `none`/`rolling`/`rotating`/`full`, Rotation/Retention. |
| `src/bloodclaw/usage/otlp.py` | ADD | `OtlpExporter`: optionaler, queue-basierter OTLP/HTTP-Export, additiv; Header/Credentials als Secrets, niemals in exportierten Datensätzen. |
| `src/bloodclaw/providers/adapter.py` | ADD | Kanonischer `ModelAdapter`-Vertrag mit Streaming (`stream()` als Async-Iterator über `ModelStreamEvent`) plus `complete()`-Komfort; löst die Dublette auf. |
| `src/bloodclaw/providers/http.py` | ADD | `HttpModelAdapter`: produktive OpenAI-kompatible Chat-Completions-Implementierung (SSE-Streaming, Tool-Calls, Fehlerklassifikation, injizierbarer Transport). |
| `src/bloodclaw/providers/router.py` | MODIFY | Dublette entfernen (importiert den kanonischen Vertrag); Replay-Sperre gegen erste beobachtbare Wirkung; Versuchsattribution in `provider_attempts`; `ModelCallResult` produktiv nutzen. |
| `src/bloodclaw/tools/dispatcher.py` | MODIFY | Observability-Emit an den vorhandenen Entscheidungspunkten; volle PrincipalRef-/Dispatcher-Signatur aus Phase 3 bleibt kanonisch. |
| `src/bloodclaw/eval/replay.py` | MODIFY | ScriptedModel und Replay-Aufrufstellen auf den einzigen ModelAdapter-Vertrag aus AP-4.4 migrieren. |
| `src/bloodclaw/core/turn.py` | MODIFY | Importiert `ModelAdapter` aus `providers/adapter.py` (gemeinsame Migration aller Aufrufstellen); `ModelResponse` bleibt in `core/turn.py` als Bestandstyp. |
| `tests/component/test_budget_router.py` | MODIFY | SQLite-Reservierungen, Crash-Reconcile, Replay-Sperre, Versuchsattribution. |
| `tests/component/test_turn.py`, `tests/component/test_eval_replay.py` | MODIFY | Test-Doubles und Assertions auf Stream-/Complete-Vertrag sowie call_id/model_output_context aus Phase 3 migrieren; fachliche Bestandsassertions bleiben. |
| `ARCHITECTURE.md`, `DESIGN.md` | MODIFY | Nur die in den jeweiligen APs benannten Verhaltens-, Konfig- und Nachweispräzisierungen; BUILD_PLAN.md bleibt unverändert. |
| `tests/component/test_secret_manager.py` | MODIFY | Import aus `bloodclaw.gateway.secrets`; Factory-/Resolver-Tests. |
| `tests/component/test_http_adapter.py`, `test_observability.py`, `test_otlp.py`, `test_secret_factory.py` | ADD | Paket-Tests je neuem Modul. |
| `tests/integration/test_provider_end_to_end.py` | ADD | Turn mit echtem `HttpModelAdapter` gegen lokalen Testserver; Secret nur im Adapter; Kostenbuchung; Events. |
| `tests/integration/test_budget_crash_recovery.py` | ADD | Crash während aktiver Reservierung → konservative Nachbuchung nach Neustart (echte SQLite plus echte JSONL). |

## 6. Datenmodelle und Schnittstellen

```python
# providers/adapter.py (ADD) — kanonischer Vertrag (löst Dublette L3)

class ModelStreamEvent(StrEnum):
    TEXT_DELTA = "text_delta"
    TOOL_CALL = "tool_call"
    FINISHED = "finished"
    USAGE = "usage"

@dataclass(frozen=True)
class StreamChunk:
    kind: ModelStreamEvent
    text_delta: str = ""
    tool_call: ToolCall | None = None
    usage: TokenUsage | None = None
    finish_reason: str | None = None

class ProviderErrorCode(StrEnum):
    AUTH = "auth"                       # 401/403
    RATE_LIMIT = "rate_limit"           # 429
    TIMEOUT = "timeout"
    NETWORK = "network"
    CONTEXT_OVERFLOW = "context_overflow"
    PROVIDER_ERROR = "provider_error"   # 5xx
    CONTENT_POLICY = "content_policy"
    INVALID_REQUEST = "invalid_request"

@runtime_checkable
class ModelAdapter(Protocol):
    """Kanonischer Vertrag; core/turn.py und providers/router.py importieren
    ihn von hier. Produktive Implementierung im selben Paket: HttpModelAdapter."""
    @property
    def capabilities(self) -> ProviderCapabilities: ...
    async def stream(self, messages: list[dict[str, object]],
                     tools: list[dict[str, object]],
                     *, abort_event: asyncio.Event | None = None
                     ) -> AsyncIterator[StreamChunk]: ...
    async def complete(self, messages: list[dict[str, object]],
                       tools: list[dict[str, object]],
                       *, abort_event: asyncio.Event | None = None
                       ) -> ModelResponse: ...
        # Komfortable Aggregation über stream(); bricht bei abort_event ab.

# providers/http.py (ADD)

class HttpModelAdapter:
    """OpenAI-kompatible Chat Completions mit SSE-Streaming.
    Transport injizierbar (Tests: lokaler HttpServer; produktiv: stdlib
    http.client via asyncio.to_thread — Planungsentscheidung PE-4-2: keine neue
    Laufzeitabhängigkeit in dieser Phase)."""
    def __init__(self, *, base_url: str, model: str,
                 secret_resolver: Callable[[], str] | None,
                 transport: HttpTransport | None = None,
                 timeout_seconds: float = 60.0,
                 profile: ProviderProfile) -> None: ...
    @property
    def capabilities(self) -> ProviderCapabilities: ...
    async def stream(self, messages, tools, *, abort_event=None) -> AsyncIterator[StreamChunk]: ...
    async def complete(self, messages, tools, *, abort_event=None) -> ModelResponse: ...
    def classify_error(self, status: int, body: dict) -> ProviderErrorCode: ...
    # Replay-Sperre: sobald ein TEXT_DELTA/TOOL_CALL emittiert oder abort_event
    # gesetzt wurde, wirft jeder weitere Versuch ProviderError("replay_blocked").

class HttpTransport(Protocol):
    async def post_sse(self, url: str, headers: dict[str, str],
                       payload: dict, *, timeout_seconds: float,
                       abort_event: asyncio.Event | None
                       ) -> AsyncIterator[bytes]: ...

# providers/router.py (MODIFY) — ausführbarer Attributionsvertrag

@dataclass(frozen=True)
class ProviderAttemptRecord:
    attempt_id: str
    reservation_id: str
    trace_id: str
    boot_id: str
    requested_provider: str
    requested_model: str
    serving_provider: str | None
    serving_model: str | None
    outcome: str              # success|error|aborted
    error_class: str | None
    replay_blocked: bool

class ProviderError(RuntimeError):
    def __init__(self, code: str, *, attempts: tuple[ProviderAttemptRecord, ...] = ()) -> None:
        self.code = code
        self.attempts = attempts

@dataclass
class ModelCallResult:
    response: ModelResponse
    requested_provider: str
    requested_model: str
    serving_provider: str
    serving_model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float | None = None
    pricing_available: bool = True
    reservation_ids: tuple[str, ...] = ()
    attempt_ids: tuple[str, ...] = ()
    replay_blocked: bool = False
    # Das ungenutzte Bestandsfeld replayed entfällt; alle Aufrufstellen migrieren.

class Router:
    def __init__(self, profiles: dict[str, ProviderProfile],
                 adapters: dict[str, ModelAdapter], budget: BudgetEnforcer,
                 storage: Storage) -> None: ...
    def for_turn(self, *, profile_name: str, ctx: RouteContext, role: str,
                 owner_scope: str, trace_id: str, boot_id: str,
                 max_tokens: int | None = None,
                 reference: str | None = None) -> ModelAdapter:
        """Liefert einen neuen BoundRouterAdapter mit immutablem Turn-Kontext.
        run_turn erhält ausschließlich diesen View als model; ein zusätzlicher
        äußerer execute_with_attribution-Aufruf um run_turn ist verboten."""
    async def stream_with_attribution(self, profile_name: str, ctx: RouteContext,
                 messages: list[dict[str, object]], tools: list[dict[str, object]], *,
                 role: str, owner_scope: str, trace_id: str, boot_id: str,
                 max_tokens: int | None = None, reference: str | None = None,
                 abort_event: asyncio.Event | None = None,
                 on_result: Callable[[ModelCallResult], None],
                 ) -> AsyncIterator[StreamChunk]:
        """Kanonischer Ausführungsweg pro Modellschritt. pro Versuch: check_route
        -> check_and_reserve -> adapter.stream -> Attempt-Zeile mit
        attempt_id/reservation_id/trace_id/boot_id -> reconcile oder
        reconcile_failed -> erst danach Fallback-Entscheid. StreamChunks werden
        weitergereicht; on_result wird genau einmal vor erfolgreichem Generatorende
        mit dem aggregierten ModelCallResult aufgerufen. Fehler werfen ProviderError
        nach persistierter Attribution. Erster TEXT_DELTA/TOOL_CALL oder Abbruch
        setzt replay_blocked und sperrt jeden weiteren Request."""
    async def execute_with_attribution(self, profile_name: str, ctx: RouteContext,
                 messages: list[dict[str, object]], tools: list[dict[str, object]], *,
                 role: str, owner_scope: str, trace_id: str, boot_id: str,
                 max_tokens: int | None = None, reference: str | None = None,
                 abort_event: asyncio.Event | None = None,
                 ) -> ModelCallResult:
        """Komfort-Aggregation über stream_with_attribution; kein zweiter
        Modellaufruf. Liefert denselben on_result-Datensatz direkt zurück."""

class BoundRouterAdapter:
    """Produktive ModelAdapter-Implementierung für genau einen Turn-Kontext."""
    def __init__(self, router: Router, *, profile_name: str, ctx: RouteContext,
                 role: str, owner_scope: str, trace_id: str, boot_id: str,
                 max_tokens: int | None = None, reference: str | None = None) -> None: ...
    async def stream(self, messages, tools, *, abort_event=None) -> AsyncIterator[StreamChunk]:
        """Delegiert an router.stream_with_attribution und speichert on_result."""
    async def complete(self, messages, tools, *, abort_event=None) -> ModelResponse:
        """Delegiert an router.execute_with_attribution und liefert .response."""
    def result(self) -> ModelCallResult:
        """Vor erfolgreichlichem Abschluss -> ProviderError('result_not_available')."""

# usage/budget.py + usage/ledger.py — Bestandsdatentypen erweitert, keine Dublette

@dataclass(frozen=True)
class BudgetLimits:
    daily_usd: float | None = None
    monthly_usd: float | None = None
    on_limit: str = "block"
    warn_threshold: float = 0.8
    daily_tokens: int | None = None       # NEU, optional; None = kein Tokenlimit
    monthly_tokens: int | None = None

@dataclass
class BudgetReservation:
    reservation_id: str
    max_cost_usd: float
    created_at: float
    role: str = "unknown"
    owner_scope: str = ""
    boot_id: str = ""
    requested_provider: str = "unknown"
    requested_model: str = "unknown"
    max_tokens: int | None = None
    reference: str | None = None

@dataclass
class UsageEntry:
    # Bestehende Felder bleiben in dieser Reihenfolge erhalten.
    timestamp: str
    provider: str
    model: str
    role: str
    input_tokens: int
    output_tokens: int
    cost_usd: float | None
    pricing_available: bool
    unpriced_tokens: int
    reservation_id: str | None = None     # beim Lesen historischer Zeilen optional
    requested_provider: str | None = None
    requested_model: str | None = None
    reference: str | None = None

class CostLedger:
    """Kanonischer append-only Zugang zu costs.jsonl (einzige Kostensumme)."""
    def __init__(self, path: Path) -> None: ...
    def append(self, entry: UsageEntry) -> None:
        """Nur innerhalb der BudgetEnforcer-Schreibtransaktion; neue Einträge
        ohne reservation_id -> ValueError('reservation_id_required'). Eine
        vollständige JSON-Zeile + fsync; historische Zeilen nie umschreiben."""
    def read_all(self) -> list[UsageEntry]:
        """Fehlende reservation_id historischer Zeilen -> None. Fehlerhafte
        JSON-Zeilen -> LedgerError('invalid_ledger_line'), nie still als 0 lesen."""
    def spent_since(self, prefix: str) -> float: ...
    def tokens_since(self, prefix: str) -> tuple[int, int]:
        """(input+output, davon unpriced) für UTC-Tag/Monat."""

class BudgetEnforcer:
    def __init__(self, limits: BudgetLimits, ledger: CostLedger, storage: Storage, *,
                 boot_id: str, owner_scope: str,
                 clock: Callable[[], float] | None = None) -> None: ...
    def check_and_reserve(self, max_cost_usd: float, *, role: str,
                          provider: str, model: str, max_tokens: int | None = None,
                          reference: str | None = None) -> BudgetReservation:
        """Ablauf in storage.run_serial: BEGIN IMMEDIATE zuerst, danach Ledger-
        und active_reservations-Lesung, Limitprüfung und INSERT, COMMIT.
        USD: Ledger Tag/Monat + aktive max_cost_usd + max_cost_usd.
        Tokens: Ledger Tag/Monat + aktive max_tokens + max_tokens gegen die
        optional konfigurierten daily_tokens/monthly_tokens. max_tokens > 0,
        wenn gesetzt; reference ist ein nicht eindeutiges Korrelationsmerkmal,
        kein Idempotenzschlüssel und keine Retry-Freigabe. Jeder Versuch erhält
        eine neue reservation_id; wiederholte reference wird nie automatisch
        wiederholt und jede ausdrücklich autorisierte Reservierung wird separat gezählt.
        Die DB-Schreiblock gilt auch für zwei Enforcer mit separaten Connections;
        beim gemeinsamen Storage-Worker serialisiert zusätzlich run_serial."""
    def reconcile(self, reservation: BudgetReservation, usage: TokenUsage, *,
                  provider: str, model: str, role: str,
                  requested_provider: str, requested_model: str) -> None:
        """storage.run_serial + BEGIN IMMEDIATE: aktive Zeile und Ledger nach
        reservation_id prüfen; fehlt der Ledger-Fakt, UsageEntry mit reservation_id
        append+fsync; danach Status reconciled; COMMIT. Actual Tokens über dem
        reservierten max_tokens werden voll gebucht und als token_reservation_exceeded
        sichtbar gemeldet, nie abgeschnitten. Crash nach Append vor Statusupdate:
        Recovery findet reservation_id und zieht nur den Status nach."""
    def reconcile_failed(self, reservation: BudgetReservation) -> None: ...
        # Gleiches Transaktionsprotokoll; konservativ max_cost_usd/max_tokens,
        # requested_provider/requested_model/role aus der Reservierung.
    def recover_dead_boot_reservations(self, dead_boot_ids: set[str]) -> int: ...
        # Pro Reservierung dasselbe BEGIN-IMMEDIATE-/reservation_id-Protokoll;
        # nur nachweislich tote Boots, unklare Besitzer bleiben unangetastet.

# usage/observability.py (ADD)

@dataclass(frozen=True)
class EventV2:
    schema_version: int = 2
    ts_utc: str
    severity: str               # debug|info|warn|error
    category: str
    action: str
    outcome: str
    service_version: str
    attribution: dict[str, str] # agent/owner/session/task/goal/route
    trace_id: str | None
    span_id: str | None
    attributes: dict[str, object]

class ObservabilityLogger:
    def __init__(self, path: Path, *, mode: str = "rolling",
                 rolling_limit: int = 200,
                 rotate_max_bytes: int = 1_048_576,
                 retention_files: int = 7,
                 tool_io: str = "redacted",          # off|redacted|full
                 tool_io_truncate_bytes: int = 40960,
                 llm_payloads: bool = False,
                 redactor: LeakDetector | None = None) -> None: ...
    def emit(self, event: EventV2) -> None: ...
        # Redaktion vor Persistenz; Kürzung mit _truncated/_original_bytes;
        # llm_payloads=False verwirft Request-/Response-Payloads vollständig;
        # rotating: Segmentierung nach Größe/UTC-Tag, Retention nach Anzahl/Alter;
        # Schreibfehler werden gezählt (drop_counter) und sichtbar, nie still.
    def status(self) -> dict[str, object]: ...

# usage/otlp.py (ADD)

class OtlpExporter:
    """Optional, additiv, queue-basiert (kein Netzwerk-I/O im Aufruferpfad).
    Collector-Ausfall beeinträchtigt JSONL/lokale Sichten nicht."""
    def __init__(self, endpoint: str, *, service_name: str,
                 headers: dict[str, str] | None = None,
                 queue_size: int = 1024) -> None: ...
    def enqueue(self, event: EventV2) -> None: ...   # nicht blockierend; bei voll: drop_counter
    async def run(self, abort_event: asyncio.Event) -> None: ...  # Batch-Export OTLP/HTTP
    # Header/Credentials werden ausschließlich als Secret-Referenz aufgelöst
    # und erscheinen nie in exportierten Datensätzen.

# gateway/secrets.py (ADD, aus integrations/secret_manager.py per git mv)

from bloodclaw.storage.revocations import WallClock, SystemWallClock

@dataclass(frozen=True)
class SecretBindingRecord:
    handle: str
    backend: str                 # native|bitwarden
    key_ref: str                 # backend-spezifischer Schlüssel/UUID, kein Secret
    consumer: str
    purpose: str
    target: str
    owner_scope: str
    revision: int
    state: str                   # active|locked|revoked

class SecretBindingService:
    """Einziger Mutationspfad für secret_bindings."""
    def __init__(self, storage: Storage, revocations: RevocationService) -> None: ...
    def set_state(self, *, handle: str, owner_scope: str, state: str,
                  revision: int, now: int) -> None:
        """Vor state='revoked' zuerst den kanonischen Widerruf schreiben:
        revocations.record(*, kind="secret_binding", subject_kind="handle",
        subject_ref=handle, owner_scope=owner_scope,
        reason_code="secret_revoked", created_at=now, expires_at=None);
        danach CAS auf die erwartete revision. Locked/revoked never still
        reaktiviert."""

def build_authorize_resolver(storage: Storage, owner_scope: str,
                             revocations: RevocationService, *,
                             wall_clock: WallClock | None = None,
                             ) -> Callable[[str], Binding | None]:
    """Liefert den aktuellen, eigentümergebundenen Autorisierungsresolver:
    liest secret_bindings im Owner-Scope; nur state=active; ruft vor jeder
    Auflösung revocations.assert_active(*, kind="secret_binding",
    subject_kind="handle", subject_ref=handle, owner_scope=owner_scope,
    now=int(wall_clock.now())) auf und bildet erst danach auf das Bestands-Binding
    ab. Die Implementierung setzt `wall_clock = wall_clock or SystemWallClock()` vor dem
    Closure; `wall_clock` ist injiziert und die Gateway-Factory reicht ihre
    optionale WallClock durch. Kein Caching über Neustarts hinweg
    (Live-Auflösung)."""

# gateway/bootstrap.py (MODIFY)

class GatewayBootstrap:
    def secret_manager(self, *, wall_clock: WallClock | None = None) -> SecretManager: ...
        # Factory: baut SecretManager(native_root aus Konfiguration,
        # authorize=build_authorize_resolver(storage, owner_scope, revocations,
        #                                     wall_clock=wall_clock),
        # bitwarden aus optionaler Konfiguration); prüft aktive Pflicht-
        # referenzen vor Bereitschaft; Fehler blockieren fail closed;
        # kein automatischer Backendwechsel.
```

**Fehlercodes (stabil, englisch):** bestehend `daily_limit_exceeded`, `monthly_limit_exceeded`, `access_denied`, `access_revoked`, `backend_disabled`, `secret_unavailable`, `vault_locked`, `deny_*`; neu `replay_blocked`, `reservation_conflict`, `secret_binding_missing`, `secret_binding_locked`, `observability_drop` (Zähler-Ereignis), `otlp_unavailable` (additiv, blockiert nicht), `reservation_id_required`, `invalid_ledger_line`, `token_reservation_exceeded`, `daily_tokens_exceeded`, `monthly_tokens_exceeded`, `result_not_available`.

**Validierungsregeln:** `secret_bindings.state ∈ {active, locked, revoked}`; `backend ∈ {native, bitwarden}`; `usage_reservations.max_cost_usd > 0`; `max_tokens > 0` wenn nicht NULL; `reference` ist bei gesetztem Tokenlimit Pflicht, aber nicht eindeutig; `provider_attempts.outcome ∈ {success, error, aborted}`; `error_class ∈ ProviderErrorCode`; Observability `mode ∈ {none, rolling, rotating, full}`, `tool_io ∈ {off, redacted, full}`, `tool_io_truncate_bytes` Default 40960, `rolling_limit` Default 200.

## 7. SQLite-Schema und Migration

**Migration 7 (verbindlich, reserviert).** Eintrag im Register (`storage/migrations.py`), `SCHEMA_VERSION = 7`. Transaktionalität, Interrupt- und Probe-Verhalten wie Phase 2/3; keine automatische Rückmigration.

```sql
-- Migration 7: Secret-Metadaten, Usage-Reservierungen,
-- Provider-Versuchsattribution. NIEMALS Secret-Werte in dieser Datenbank.

-- (a) Secret-Metadaten (nur Referenzen/Handles, keine Werte)
CREATE TABLE IF NOT EXISTS secret_bindings (
    handle      TEXT PRIMARY KEY,
    backend     TEXT NOT NULL,          -- native|bitwarden
    key_ref     TEXT NOT NULL,          -- backend-spezifischer Schlüssel/UUID
    consumer    TEXT NOT NULL,
    purpose     TEXT NOT NULL,
    target      TEXT NOT NULL,
    owner_scope TEXT NOT NULL,
    revision    INTEGER NOT NULL DEFAULT 1,
    state       TEXT NOT NULL DEFAULT 'active',  -- active|locked|revoked
    created_at  INTEGER NOT NULL,
    updated_at  INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_secret_bindings_scope
    ON secret_bindings (owner_scope, state);

-- (b) Aktive Usage-Reservierungen (kurzlebig; nach Reconcile entfernt aus
--     der aktiven Sicht; costs.jsonl bleibt die einzige Kostensumme)
CREATE TABLE IF NOT EXISTS usage_reservations (
    reservation_id TEXT PRIMARY KEY,
    owner_scope    TEXT NOT NULL,
    role           TEXT NOT NULL,
    max_cost_usd   REAL NOT NULL,
    max_tokens     INTEGER,
    reference      TEXT,
    requested_provider TEXT NOT NULL,
    requested_model    TEXT NOT NULL,
    state          TEXT NOT NULL DEFAULT 'active',
                   -- active|reconciled|booked_failed
    boot_id        TEXT NOT NULL,
    created_at     INTEGER NOT NULL,
    reconciled_at  INTEGER
);
CREATE INDEX IF NOT EXISTS idx_usage_reservations_active
    ON usage_reservations (state, owner_scope);
CREATE INDEX IF NOT EXISTS idx_usage_reservations_reference
    ON usage_reservations (owner_scope, reference);

-- (c) Provider-Versuchsattribution (je tatsächlichem Versuch eine Zeile)
CREATE TABLE IF NOT EXISTS provider_attempts (
    attempt_id         TEXT PRIMARY KEY,
    reservation_id     TEXT NOT NULL,
    trace_id           TEXT NOT NULL,
    requested_provider TEXT NOT NULL,
    requested_model    TEXT NOT NULL,
    serving_provider   TEXT,
    serving_model      TEXT,
    role               TEXT NOT NULL,
    owner_scope        TEXT NOT NULL,
    outcome            TEXT NOT NULL,   -- success|error|aborted
    error_class        TEXT,            -- auth|rate_limit|timeout|network|
                                        -- context_overflow|provider_error|
                                        -- content_policy|invalid_request
    replay_blocked     INTEGER NOT NULL DEFAULT 0,
    input_tokens       INTEGER NOT NULL DEFAULT 0,
    output_tokens      INTEGER NOT NULL DEFAULT 0,
    cost_usd           REAL,
    pricing_available  INTEGER NOT NULL DEFAULT 1,
    created_at         INTEGER NOT NULL,
    boot_id            TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_provider_attempts_trace
    ON provider_attempts (trace_id, created_at);
CREATE INDEX IF NOT EXISTS idx_provider_attempts_reservation
    ON provider_attempts (reservation_id);
CREATE INDEX IF NOT EXISTS idx_provider_attempts_scope
    ON provider_attempts (owner_scope, created_at);
```

**Upgrade-Pfad:** additiv (nur neue Tabellen/Indizes); v6-Bestandsdaten unverändert. Bestehende `costs.jsonl`-Dateien bleiben kanonisch und werden nicht migriert oder umgeschrieben; `BudgetEnforcer` liest sie über `CostLedger` weiter.

**Interrupt-Pfad:** registerweit `BEGIN IMMEDIATE` + DDL + Versionsupdate + `COMMIT` gemäß Phase 2, bei Fehler Rollback; Neustart setzt an `schema_version` fort; keine Backfills nötig (neue Tabellen starten leer; aktive In-memory-Reservierungen eines Vorgängerprozesses sind mit dessen Boot tot und werden beim ersten Start nach Migration über `recover_dead_boot_reservations` nicht angefasst, da keine Zeilen existieren — konservative Buchung gilt erst ab Migration 7 produktiv).

**Rollback-Pfad:** kein automatischer Rückbau. Rückweg = Schreibzugriffe stoppen, Bestand samt WAL und `costs.jsonl` sichern, alte Version isoliert starten. Aktive `usage_reservations`-Zeilen aus einem v7-Lauf werden von einem älteren Code-Stand nicht gelesen; sie verfallen fachlich, ohne Kosten doppelt zu buchen (kostenseitig kanonisch bleibt `costs.jsonl`). Secret-Metadaten bleiben erhalten und werden bei einem Rollforward revalidiert (Widerrufe werden nie reaktiviert).

**Probe:** Migration an einer Kopie proben, Neustart, read-only Diagnose (`schema_version: 7`), dann produktiv schalten.

## 8. Arbeitspakete

### AP-4.1 · Migration 7 und Storage-Zugriffsschicht

- **Voraussetzungen/Dateien:** Phase 3 DoD. Dateien: `src/bloodclaw/storage/migrations.py`, `src/bloodclaw/storage/worker.py`, `tests/component/test_storage.py`.
- **Klassen/Methoden:** `SCHEMA_VERSION = 7`; neue Storage-Methoden `upsert_secret_binding`, `get_secret_binding(handle, owner_scope)`, `list_secret_bindings(owner_scope)`, `set_secret_binding_state`, `insert_usage_reservation`, `active_reservations(owner_scope)`, `mark_reservation(reconciled|booked_failed)`, `insert_provider_attempt`, `list_provider_attempts(trace_id)`; alle mit Principal-/Scope-Pflicht aus Phase 2.
- **Doku im selben Paket:** Migration 7 einschließlich Tokenreservierung und Attempt-Referenzen in `ARCHITECTURE.md` §11.1/§14.
- **Implementierungsreihenfolge:**
  1. Migration 7 exakt nach Abschnitt 7 ins Register.
  2. Storage-Methoden implementieren; Reservierungsstatus-Übergänge als CAS in einer Transaktion.
  3. Version auf 7 erhöhen.
- **Produktive Verdrahtung (Eingang→Senke):** `build_authorize_resolver`/`BudgetEnforcer`/`Router` (AP-4.2/4.3/4.6) → Storage-Methoden → `gateway.sqlite`.
- **Fehlercodes/Sicherheitsgrenzen:** `secret_binding_missing`, `secret_binding_locked`, `reservation_conflict`; niemals Secret-Werte in diesen Tabellen (Spaltenvertrag aus Abschnitt 7; Review-Pflicht).
- **Tests (exakte Pfade, echte SQLite):** `tests/component/test_storage.py` NEU `test_migration_7_additive`, `test_secret_binding_scope_isolation` (fremder Scope sieht die Bindung nicht), `test_reservation_cas_exactly_once` (zwei Reconciles derselben Reservierung → genau einer erfolgreich), `test_provider_attempt_roundtrip`.
- **Negativtests:** Lesen einer gelockten Bindung → `secret_binding_locked`; Reservierung mit `max_cost_usd <= 0` → Validierungsfehler vor dem Insert.
- **Akzeptanzkriterien (messbar):** (a) Tests grün gegen echte SQLite. (b) `grep -iE "secret|token|password"` auf den DDL-Spalten von `secret_bindings` zeigt nur Metadatenfelder (kein Wertfeld).
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_storage.py -k "migration_7 or secret_binding or reservation or provider_attempt"` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] `bloodclaw gateway diagnose` gegen migrierte Kopie zeigt `schema_version: 7` (Prozessprotokoll) |

### AP-4.2 · SecretManager an die Gateway-Factory binden (L1)

**Zusätzliche Abnahme** — Native Bindungen mit OS-Schlüsselbund und geschütztem Headless-Dateispeicher sowie optionalem Bitwarden getrennt prüfen. Kosten- und Logregeln gelten zusätzlich in AP-4.3/7. [Vertrag S](coverage.md#s--sicherheits--und-integrationsgrenzen).

- **Voraussetzungen/Dateien:** AP-4.1. Dateien: `src/bloodclaw/gateway/secrets.py` (neu, per `git mv` aus `integrations/secret_manager.py`), `integrations/secret_manager.py` (DELETE durch Move), `.github/workflows/secret-manager.yml`, `src/bloodclaw/gateway/bootstrap.py`, `src/bloodclaw/storage/revocations.py` (unveränderte Nutzung aus Phase 3), `tests/component/test_secret_manager.py`, `tests/component/test_secret_factory.py` (neu).
- **Klassen/Methoden:** `SecretBindingRecord`, `build_authorize_resolver`, `GatewayBootstrap.secret_manager()` (Abschnitt 6); Bestands-`SecretManager`/`BitwardenCLI`/`Binding` unverändert in die Paketdatei übernommen.
- **Doku im selben Paket:** PE-4-1 Secret-Pfad, Factory, SecretBindingService und Widerruf in `ARCHITECTURE.md` §3.10.1 und `DESIGN.md` §6.6.
- **Implementierungsreihenfolge:**
  1. `git mv integrations/secret_manager.py src/bloodclaw/gateway/secrets.py`; Imports in `tests/component/test_secret_manager.py` auf `bloodclaw.gateway.secrets` umstellen; `.github/workflows/secret-manager.yml` wird im selben Paket auf `PYTHONPATH=src python3 -m unittest discover -s tests/component -p test_secret_manager.py -v` umgestellt, weil der Workflow ohne Installation und ohne bisheriges `PYTHONPATH` läuft; `integrations/__init__.py`-Verweise prüfen und bereinigen (keine Doppelimplementierung).
  2. `SecretBindingRecord`, `SecretBindingService` und `build_authorize_resolver(storage, owner_scope, revocations, *, wall_clock=None)` implementieren: Live-Lesung aus `secret_bindings` im Owner-Scope, nur `state='active'`, vorher `revocations.assert_active(*, kind="secret_binding", subject_kind="handle", subject_ref=handle, owner_scope=owner_scope, now=int(wall_clock.now()))`; Abbildung auf das Bestands-`Binding`. `SecretBindingService.set_state` ist der einzige Mutationspfad und schreibt vor `state='revoked'` zuerst `revocations.record(*, kind="secret_binding", subject_kind="handle", subject_ref=handle, owner_scope=owner_scope, reason_code="secret_revoked", created_at=now, expires_at=None)` in die Schutzdatenbank; gelockte/widerrufene/fehlende Bindungen liefern `None` → Bestands-`resolve` lehnt mit `access_denied` ab.
  3. `GatewayBootstrap.secret_manager(*, wall_clock=None)` implementieren: baut den Manager mit `native_root` aus der Konfiguration, dem Resolver (mit injizierter `WallClock`, Default `SystemWallClock`) und optionalem `BitwardenCLI` aus der Konfiguration; prüft aktive Pflichtreferenzen vor Readiness; Fehlende/gesperrte Pflichtbindungen blockieren den Start fail closed (`secret_binding_missing`/`secret_binding_locked`); kein automatischer Backendwechsel (Bestands-`backend_disabled` bleibt).
- **Produktive Verdrahtung (Eingang→Senke):** Konfiguration/Store (`secret_bindings`) → `build_authorize_resolver` → `SecretManager.resolve(handle, consumer, purpose, target)` → ausschließlich der gebundene vertrauenswürdige Adapter (z. B. `HttpModelAdapter` aus AP-4.5) erhält kurzzeitig den Wert; Senke ist der Adapter, niemals Worker-Env, Prozessargumente, Logs oder History.
- **Fehlercodes/Sicherheitsgrenzen:** `access_denied`, `access_revoked`, `backend_disabled`, `secret_binding_missing`, `secret_binding_locked`, `vault_locked`; kein Klartextpfad (keine generische Ausgabefunktion); kein stiller Wechsel native↔bitwarden; Widerruf wirkt auf offene Nutzungen über den Bestands-Doppelcheck in `resolve`.
- **Tests (exakte Pfade):** `tests/component/test_secret_manager.py` BESTAND grün nach Import-Umstellung; `tests/component/test_secret_factory.py` NEU `test_resolver_reads_active_binding_from_sqlite` (echte SQLite), `test_locked_binding_denied`, `test_foreign_scope_binding_invisible`, `test_revoked_binding_denied_even_after_prior_success`, `test_expired_revocation_uses_injected_clock`, `test_factory_blocks_start_on_missing_required_binding`, `test_no_automatic_backend_switch` (native schlägt fehl, bitwarden konfiguriert → trotzdem Fehler, kein Wechsel), `test_synthetic_marker_not_in_argv_env_logs` (synthetischer Marker wird aufgelöst und an einen Fake-Adapter gereicht; Inspektion von argv/Env/Log-Puffer: kein Treffer).
- **Negativtests:** Gesperrter Tresor/fehlende CLI → Fehler ohne Fallback; Bindung mit falschem Consumer/Purpose/Target → `access_denied`; Marker in Fehlertexten → Negativ-Suche.
- **Akzeptanzkriterien (messbar):** (a) Alle Secret-Tests grün. (b) BUILD_PLAN-Abnahme „Synthetischer Secret-Marker fehlt in Prozessargumenten, Logs und History" als Inspektions-Test grün; eine UI-Behauptung wird in Phase 4 nicht aufgestellt, die lokale Betreiber-TUI wird erst in Phase 5/16 an derselben Secret-Grenze geprüft. (c) `integrations/secret_manager.py` ist nicht mehr versioniert vorhanden (`git ls-files` ohne Treffer), die Paketdatei enthält die Bestandslogik und der modifizierte Workflow läuft mit `PYTHONPATH=src`.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_secret_manager.py tests/component/test_secret_factory.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] Echter Gateway-Start mit fehlender Pflichtbindung blockiert sichtbar; aufgelöster synthetischer Marker erscheint an keiner Ausgabegrenze (Prozessprotokoll) |

### AP-4.3 · Usage-Reservierungen in SQLite, crash-konservativ (L2)

- **Voraussetzungen/Dateien:** AP-4.1. Dateien: `src/bloodclaw/usage/ledger.py` (neu), `src/bloodclaw/usage/budget.py`, `tests/component/test_budget_router.py`, `tests/integration/test_budget_crash_recovery.py` (neu).
- **Klassen/Methoden:** `CostLedger`, `BudgetEnforcer` mit SQLite-Reservierungen (Abschnitt 6).
- **Doku im selben Paket:** PE-4-3 `reservation_id`, BEGIN-IMMEDIATE-Protokoll, Tokenlimits und Crash-Abgleich in `ARCHITECTURE.md` §11.1 und `DESIGN.md` §13 `cost`.
- **Implementierungsreihenfolge:**
  1. `CostLedger` aus den Bestands-Ledger-Funktionen von `budget.py` herauslösen (append mit fsync, read_all, spent_since); `budget.py` nutzt ihn — `costs.jsonl` bleibt kanonisch und append-only, keine zweite Kostensumme.
  2. `check_and_reserve(max_cost_usd, *, role, provider, model, max_tokens=None, reference=None)` exakt nach Abschnitt 6 implementieren: `storage.run_serial` → `BEGIN IMMEDIATE` → Ledger- und Reservierungslesung → USD-/Tokenlimits → INSERT → `COMMIT`. Zwei Enforcer-Instanzen mit gemeinsamer Connection werden durch den Worker serialisiert; zwei Instanzen mit separaten Connections auf derselben DB durch `BEGIN IMMEDIATE`. `reference` ist weder eindeutig noch eine Retry-Freigabe; jeder Versuch erhält eine eigene `reservation_id`.
  3. `reconcile`/`reconcile_failed`: `storage.run_serial` → `BEGIN IMMEDIATE` → vorhandene `reservation_id` in Reservierung und Ledger prüfen → fehlenden Kostenfakt mit `CostLedger.append` + fsync schreiben → Status CAS → `COMMIT`. Crash zwischen Append und Statusupdate führt beim Neustart nur zum Status-Nachzug, niemals zur Doppelbuchung.
  4. `recover_dead_boot_reservations(dead_boot_ids)` beim Gateway-Start (Verdrahtung mit Phase-2-Recovery): aktive Reservierungen nachweislich toter Boots konservativ zum Maximum in `costs.jsonl` nachbuchen und auf `booked_failed` setzen; unklare Boots bleiben unangetastet.
- **Produktive Verdrahtung (Eingang→Senke):** Vor jedem Modellaufruf (Turn/Router, AP-4.6) → `check_and_reserve` → `usage_reservations` (aktiv) → Modellaufruf → `reconcile` → `costs.jsonl` (Senke, kanonisch) plus Reservierungsstatus; Crash-Pfad: Prozess stirbt mit aktiver Reservierung → Neustart → `recover_dead_boot_reservations` → konservative Buchung in `costs.jsonl`.
- **Fehlercodes/Sicherheitsgrenzen:** `daily_limit_exceeded`, `monthly_limit_exceeded`, `reservation_conflict`; niemals zwei aktive Kostensummen (SQLite nur aktive Reservierungen, `costs.jsonl` nur gebuchte Fakten); `warn`-Modus protokolliert und lässt zu (Bestand); unbepreiste Tokens bleiben sichtbar.
- **Tests (exakte Pfade):** `tests/component/test_budget_router.py` BESTAND-Tests auf die neue Konstruktor-/Methodensignatur migrieren; NEU `test_exactly_one_of_two_competing_requests_sqlite` (zwei Enforcer mit gemeinsamem Storage) und `test_exactly_one_of_two_competing_connections_sqlite` (zwei eigene Storage-Connections auf dieselbe Datei, Restbudget für einen → genau eine Reservierung), `test_token_limit_reserved_and_reconciled`, `test_repeated_reference_is_not_retry_permission`, `test_reconcile_removes_active_reservation`, `test_reservation_id_required_for_new_ledger_entries`, `test_historical_entry_without_reservation_id_remains_readable`, `test_unpriced_tokens_visible`; `tests/integration/test_budget_crash_recovery.py` NEU `test_crash_books_conservatively_after_restart`, `test_crash_after_jsonl_before_status_deduplicates_by_reservation_id`, `test_unclear_boot_remains_untouched`.
- **Negativtests:** Doppelte Reconcile derselben Reservierung → `reservation_conflict` und keine zweite Kostenzeile; Reservierung über dem Limit → `BudgetError` ohne INSERT; Crash zwischen JSONL-Append und SQLite-Status → beim Neustart keine Doppelbuchung (JSONL-Fakt vorhanden, Reservierung wird als reconciled nachgezogen statt erneut zu buchen — Abgleich über `reservation_id` in der Kostenzeile, Planungsentscheidung PE-4-3).
- **Akzeptanzkriterien (messbar):** (a) Alle Budget-Tests grün. (b) BUILD_PLAN-Abnahme „Bei Restbudget für einen Aufruf darf von zwei konkurrierenden Anfragen exakt eine starten" gegen echte SQLite nachgewiesen. (c) Crash-Test belegt genau eine konservative Buchung.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_budget_router.py tests/integration/test_budget_crash_recovery.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] Echter Prozess: zwei parallele Turn-Anfragen mit Restbudget für eine → genau ein Modellaufruf startet; Crash-Neustart bucht konservativ (Prozessprotokoll) |

### AP-4.4 · Kanonischen ModelAdapter-Vertrag mit Streaming auflösen (L3)

- **Voraussetzungen/Dateien:** AP-4.1. Dateien: `src/bloodclaw/providers/adapter.py` (neu), `src/bloodclaw/providers/router.py`, `src/bloodclaw/core/turn.py`, `src/bloodclaw/eval/replay.py` (Import-Anpassung), `tests/component/test_budget_router.py`.
- **Klassen/Methoden:** `ModelStreamEvent`, `StreamChunk`, `ProviderErrorCode`, `ModelAdapter` (Protocol mit `stream`/`complete`, Abschnitt 6).
- **Doku im selben Paket:** PE-4-4 kanonischer Adaptervertrag in `ARCHITECTURE.md` §5.1.
- **Implementierungsreihenfolge:**
  1. `providers/adapter.py` mit dem kanonischen Vertrag anlegen; `ModelResponse`/`ToolCall` aus `core/turn.py` importieren (Bestandstypen bleiben dort).
  2. `core/turn.py`: das eigene `ModelAdapter`-Protocol entfernen und aus `providers/adapter.py` importieren; `providers/router.py`: dasselbe; alle Aufrufstellen gemeinsam migrieren (keine Dublette).
  3. `ScriptedModel` in `eval/replay.py` und die Test-Doubles auf den gemeinsamen Vertrag umstellen (mit `stream`-Default-Implementation über `complete` für abwärtskompatible Scripted Models — Planungsentscheidung PE-4-4: Die Bridge gehört zum Vertrag und wird einmal zentral in `adapter.py` als `CompleteToStreamAdapter`-Hilfsklasse geführt, damit keine Test-Dubletten entstehen).
- **Produktive Verdrahtung (Eingang→Senke):** `run_turn` akzeptiert fortan jeden Adapter, der den kanonischen Vertrag mit `stream` und `complete` implementiert; `run_turn` nutzt `complete`, streaming Oberflächen denselben Adapter über `stream`. Der produktive `HttpModelAdapter` (AP-4.5) implementiert beide Wege über dieselbe Streaming-Quelle; produktive Turns verwenden den `BoundRouterAdapter` aus `router.for_turn(...)`.
- **Fehlercodes/Sicherheitsgrenzen:** Vertragsbruch (Adapter ohne beide Methoden) wird zur Compile-Zeit durch das Protocol und zur Laufzeit fail closed erkannt; keine stille Adapter-Alternative.
- **Tests (exakte Pfade):** `tests/component/test_turn.py` und `test_eval_replay.py` werden auf den gemeinsamen Vertrag migriert und bleiben fachlich grün; `tests/component/test_budget_router.py` Router-Tests grün; NEU in `tests/component/test_http_adapter.py` (aus AP-4.5 vorgezogen) `test_contract_single_source` (Import-Identität: `core.turn.ModelAdapter is providers.adapter.ModelAdapter`).
- **Negativtests:** Ein Adapter, der nur `stream` oder nur `complete` anbietet, wird vom Vertrag nicht still akzeptiert, sondern über die Hilfsklasse genau einmal adaptiert; zwei voneinander abweichende Protocol-Definitionen existieren nicht mehr (`grep`-Nachweis im PR).
- **Akzeptanzkriterien (messbar):** (a) `grep -rn "class ModelAdapter" src/bloodclaw` liefert genau einen Treffer (`providers/adapter.py`). (b) Alle Bestands-Tests grün ohne Verhaltensänderung.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_turn.py tests/component/test_eval_replay.py tests/component/test_budget_router.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] „Nicht anwendbar" für die reine Typzusammenführung begründet; Verhaltensnachweise bleiben die bestehenden Loop-/Replay-Tests und AP-4.5 |

### AP-4.5 · Produktiver HTTP-ModelAdapter mit Fehlerklassifikation (L4)

- **Voraussetzungen/Dateien:** AP-4.2 (Secret-Resolver), AP-4.4 (Vertrag). Dateien: `src/bloodclaw/providers/http.py` (neu), `tests/component/test_http_adapter.py` (neu).
- **Klassen/Methoden:** `HttpModelAdapter`, `HttpTransport` (Protocol), `ProviderErrorCode` (Abschnitt 6).
- **Doku im selben Paket:** PE-4-2 stdlib-HTTP und Abhängigkeitsgrenze in `ARCHITECTURE.md` §5.2/§11.3.
- **Implementierungsreihenfolge:**
  1. `HttpTransport` als injizierbare Schnittstelle definieren; produktive Standardimplementierung `StdlibHttpTransport` auf Basis von `http.client` (HTTPS) in `asyncio.to_thread`, SSE-zeilenweise lesend, mit Timeout und Abbruch über `abort_event` — Planungsentscheidung PE-4-2: keine neue Laufzeitabhängigkeit in dieser Phase; `uv.lock` bleibt unverändert.
  2. `HttpModelAdapter.stream` baut den Chat-Completions-Request (messages/tools aus dem Turn), löst das Secret ausschließlich über den injizierten `secret_resolver` auf (aus AP-4.2; der Wert landet nur im Authorization-Header des einen Requests), sendet den Request und parst SSE-Ereignisse in `StreamChunk` (`text_delta`, `tool_call`, `finished`, `usage`).
  3. `classify_error` bildet HTTP-Status und Provider-Fehlerkörper auf `ProviderErrorCode` ab: 401/403 → AUTH, 429 → RATE_LIMIT, Timeout/Netz → TIMEOUT/NETWORK, 400 mit Kontext-Kennung → CONTEXT_OVERFLOW, 400 mit Inhaltsfilter-Kennung → CONTENT_POLICY, sonst 400 → INVALID_REQUEST, 5xx → PROVIDER_ERROR; unbekannte Körper → INVALID_REQUEST (fail closed, keine Rate-Erfindung).
  4. Replay-Sperre im Adapter: Nach dem ersten emittierten `TEXT_DELTA`/`TOOL_CALL` oder gesetztem `abort_event` wird jeder erneute Request-Versand mit `ProviderError("replay_blocked")` verweigert; der Zustand ist je Aufruf instanzlokal und testbar.
  5. `complete` aggregiert `stream` zu `ModelResponse` (Bestandsform) und bricht bei `abort_event` kontrolliert ab.
- **Produktive Verdrahtung (Eingang→Senke):** Turn → `ModelAdapter.complete/stream` → `HttpModelAdapter` → Secret-Resolver (einziger Klartextkontakt) → HTTPS an den konfigurierten Endpunkt → SSE-Parser → `StreamChunk`s → Turn; Fehler → `ProviderErrorCode` → Router (AP-4.6).
- **Fehlercodes/Sicherheitsgrenzen:** `replay_blocked`, `auth`, `rate_limit`, `timeout`, `network`, `context_overflow`, `provider_error`, `content_policy`, `invalid_request`; Secret niemals in URL, Argumenten, Logs oder Fehlertexten (Header-only, Redaktion in Fehlerpfaden); keine frei interpolierten Header/URLs aus Modelltext.
- **Tests (exakte Pfade, lokaler simulierter Server, keine externen APIs):** `tests/component/test_http_adapter.py` NEU `test_streams_text_deltas_from_local_sse_server`, `test_tool_call_streaming_roundtrip`, `test_usage_chunk_recorded`, `test_classify_error_mapping` (alle Klassen gegen simulierte Status/Codes), `test_replay_blocked_after_first_token` (zweiter Versandversuch nach erstem Delta → `replay_blocked`, Server-Zähler bleibt 1), `test_replay_blocked_after_abort`, `test_secret_only_in_authorization_header` (Server protokolliert Headers/URL/Body: synthetischer Marker nur im Authorization-Header, nicht in URL/body/logs), `test_abort_event_stops_stream`, `test_malformed_sse_fails_closed` (kaputte Events → `invalid_request`, kein stilles Überspringen).
- **Negativtests:** 401 mit sonst fallback-fähigem Profil → AUTH klassifiziert und an den Router gemeldet (Sperrung der Bindung, AP-4.6); Server antwortet nach erstem Token mit 500 → kein Replay, Fehler klassifiziert; Marker in FehlerBody → redigierter Fehlertext.
- **Akzeptanzkriterien (messbar):** (a) Alle Adapter-Tests gegen den lokalen Server grün. (b) Server-seitiger Zähler belegt: nach erstem Token/Tool-Call/Abbruch genau ein Request. (c) Header-Inspektion belegt den Secret-Marker ausschließlich im Authorization-Header.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_http_adapter.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] Provider-Grenze: echter HTTP-Lauf gegen lokalen Testserver aus dem Turn; Anfragezähler und Header-Protokoll im PR |

### AP-4.6 · Router-Verdrahtung mit Replay-Sperre und Versuchsattribution (L4/L5)

- **Voraussetzungen/Dateien:** AP-4.3, AP-4.4, AP-4.5. Dateien: `src/bloodclaw/providers/router.py`, `src/bloodclaw/storage/worker.py` (aus AP-4.1), `tests/component/test_budget_router.py`, `tests/integration/test_provider_end_to_end.py` (neu, gemeinsam mit AP-4.9).
- **Klassen/Methoden:** `Router` erweitert um `execute_with_attribution(...)`; `ModelCallResult` produktiv nutzen; `provider_attempts`-Schreibzugriff.
- **Doku im selben Paket:** `execute_with_attribution`, Attempt-/Reservierungsverknüpfung und Replay-Sperre in `ARCHITECTURE.md` §5.1–§5.3 und `DESIGN.md` §11.1.
- **Implementierungsreihenfolge:**
  1. `Router.for_turn`, `BoundRouterAdapter`, `stream_with_attribution` und die aggregierende Komfortmethode `execute_with_attribution` exakt nach Abschnitt 6 implementieren: injizierte Profile/Adapter/Budget/Storage; je Versuch Route → Reservierung mit requested provider/model sowie optional max_tokens/reference → Adapter-Stream → `provider_attempts` mit `attempt_id`/`reservation_id`/`trace_id`/`boot_id` → `reconcile` oder `reconcile_failed` → erst danach Fallback-Entscheid. Erfolg liefert `ModelCallResult` mit `reservation_ids`/`attempt_ids`; Fehler werfen `ProviderError(code, attempts)` nach persistierter Attribution. `run_turn` erhält ausschließlich `router.for_turn(...)` als `model`; ein äußerer Zusatzaufruf von `execute_with_attribution` um den Loop ist ein Negativtest (`test_no_duplicate_model_call_around_turn`).
  2. Fallback-Regeln verschärft und verdrahtet: Fallback nur bei transienten Klassen (TIMEOUT, NETWORK, RATE_LIMIT, PROVIDER_ERROR) und nur **vor der ersten beobachtbaren Wirkung** (kein emittiertes Token, kein ausgeführter Tool-Call, kein Abbruch); AUTH/CONTENT_POLICY/INVALID_REQUEST/CONTEXT_OVERFLOW sowie Datenschutz-/local_only-Verletzungen führen nicht zum Fallback (Bestand) — AUTH sperrt zusätzlich die betroffene Bindung sichtbar. Nach erster Wirkung oder Abbruch: kein Replay (`replay_blocked=1` in der Attempt-Zeile), Fehler wird sichtbar gemeldet.
  3. Attribution: `ModelCallResult` wird je Aufruf befüllt (requested vs. serving provider/model, Tokens, cost, `replayed`) und an Turn/Observability (AP-4.7) übergeben; Kostenzeile in `costs.jsonl` trägt dieselbe Attribution.
- **Produktive Verdrahtung (Eingang→Senke):** Turn-Modellbedarf → `run_turn` → `router.for_turn(...)`/`BoundRouterAdapter.complete` → `execute_with_attribution` (Aggregation) → `stream_with_attribution` → Route/Budget/Adapter → `provider_attempts` plus `costs.jsonl` → `ModelCallResult` im BoundRouterAdapter; Fehlerpfad: klassifizierter Fehler → erlaubter Fallback genau einmal vor erster Wirkung oder kontrolliertes Scheitern ohne Replay.
- **Fehlercodes/Sicherheitsgrenzen:** `replay_blocked`, `auth` (Bindungssperre), `deny_*` (Bestand); abgebrochene Aufrufe werden nie wiederholt; kein Fallback bei Datenschutzverletzung; jeder konkrete Kandidat höchstens einmal pro Anfrage (Bestand aus `resolve_with_fallback`, jetzt gegen echte Versuche).
- **Tests (exakte Pfade):** `tests/component/test_budget_router.py` NEU `test_fallback_only_before_first_observable_effect` (Adapter emittiert erstes Delta, dann TIMEOUT → kein zweiter Versuch, `replay_blocked=1` in `provider_attempts`), `test_auth_blocks_and_locks_binding` (401 → AUTH, kein Fallback, Bindungsstatus sichtbar gesperrt), `test_rate_limit_allows_single_fallback_before_output` (429 vor erstem Token → genau ein Fallback-Versuch, zwei Attempt-Zeilen mit getrennter Attribution), `test_aborted_call_never_retried`, `test_requested_vs_serving_attributed` (Fallback bedient → requested=A, serving=B in Attempt und `ModelCallResult`); BESTAND-Router-Tests grün.
- **Negativtests:** Fallback nach Tool-Call-Ausführung → verweigert; zweiter Fallback-Kandidat nach erstem Fehlschlag mit sichtbarer Ausgabe → verweigert; Attempt-Zeilen ohne `trace_id` werden nicht still akzeptiert (Pflichtfeldprüfung).
- **Akzeptanzkriterien (messbar):** (a) Alle Router-Tests grün. (b) BUILD_PLAN-Abnahme „Fehler vor Ausgabe darf zum zulässigen Ersatz führen. Nach erstem sichtbarem Token, Toolaufruf oder Abbruch erfolgt kein Replay" gegen den lokalen Server nachgewiesen (Anfragezähler). (c) `provider_attempts` enthält je Versuch genau eine Zeile mit requested/serving.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_budget_router.py -k "router or fallback or attempt or replay"` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] Provider-Grenze: simulierter 429 vor erstem Token erzeugt genau einen Ersatzversuch; Timeout nach erstem Token erzeugt keinen (Server-Protokolle im PR) |

### AP-4.7 · Observability JSONL Schema v2 mit Redaktion/Kürzung/Rotation (L6)

- **Voraussetzungen/Dateien:** AP-3.5 (LeakDetector als Redactor). Dateien: `src/bloodclaw/usage/observability.py` (neu), `tests/component/test_observability.py` (neu); Verdrahtungsaufrufe in `tools/dispatcher.py`, `usage/budget.py`, `providers/router.py` (je ein `emit` an den bestehenden Entscheidungspunkten).
- **Klassen/Methoden:** `EventV2`, `ObservabilityLogger` (Abschnitt 6).
- **Doku im selben Paket:** PE-4-5 Observability/Inkognito in `ARCHITECTURE.md` §11.2 und `DESIGN.md` §11.2.
- **Implementierungsreihenfolge:**
  1. `ObservabilityLogger.emit` implementieren: Validierung des Events (Pflichtfelder, `schema_version=2`), Redaktion über `LeakDetector` (deterministische Muster immer bei `tool_io != off`), Kürzung auf `tool_io_truncate_bytes` mit `_truncated`/`_original_bytes`, `llm_payloads=False` verwirft LLM-Request-/Response-Payloads vollständig, bei unsicherer Redaktion Inhalt verwerfen.
  2. Persistenzmodi: `none` (nur Zähler), `rolling` (Default; begrenzte Anzahl 200 mit Trim-Marge), `rotating` (Segmente nach Größe `rotate_max_bytes` und UTC-Tag, Retention `retention_files`), `full`; Schreibfehler erhöhen `drop_counter` und werden im `status()` sichtbar (nie still).
  3. Verdrahtung: Dispatcher emittiert Tool-Start/Ende, Policy-Block, Approval-Anfrage/Erteilung/Ablehnung/Timeout, Injection-Block, Leak-Redaktion; Budget emittiert Reservierung/Reconcile/Limitentscheidung; Router emittiert Provider-Versuch und Fallback (angefragt vs. tatsächlich) — jeweils mit `trace_id` aus dem Turn und `span_id` je Unterschritt.
- **Produktive Verdrahtung (Eingang→Senke):** Entscheidungspunkte in Dispatcher/Budget/Router → `ObservabilityLogger.emit` → JSONL-Datei (Senke) → `status()`/Diagnose; Logs sind Diagnose, kein Memory und keine transaktionale Audit-Garantie (Drop-Zähler sichtbar).
- **Fehlercodes/Sicherheitsgrenzen:** `observability_drop` (Zählerereignis); keine Secret-Werte in Attributen (Redaktion Pflicht); Inkognito sperrt jede Inhaltserfassung (Konfigurationsflag wird in Phase 8 verdrahtet, das Feld ist reserviert und blockiert Inhaltserfassung bereits jetzt, wenn gesetzt — Planungsentscheidung PE-4-5).
- **Tests (exakte Pfade):** `tests/component/test_observability.py` NEU `test_schema_v2_fields_present`, `test_redaction_before_persistence` (synthetischer Marker nie in der Datei), `test_truncation_marks_truncated_and_original_bytes`, `test_llm_payloads_off_drops_payload`, `test_rolling_limit_trims`, `test_rotating_segments_and_retention`, `test_write_failure_counts_drops` (injizierter Schreibfehler → `drop_counter` erhöht, keine Exception propagiert), `test_dispatcher_emits_policy_block_event` (Verdrahtung), `test_router_emits_fallback_requested_vs_serving`.
- **Negativtests:** Event mit Secret-Marker in Attributen → redigiert oder verworfen, niemals unredigiert persisted; Volllauf mit `mode=none` schreibt keine Datei; kaputte Event-Struktur → fail closed ohne Datei-Eintrag.
- **Akzeptanzkriterien (messbar):** (a) Alle Observability-Tests grün. (b) Suchlauf über die erzeugten JSONL-Dateien findet den synthetischen Marker nicht. (c) Drop-Zähler bei injiziertem Fehler sichtbar in `status()`.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_observability.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] Logs-/Diagnose-Grenze: echter Dispatcher-/Router-Lauf erzeugt Schema-v2-Zeilen; Marker-Suchlauf und Drop-Zähler-Protokoll im PR |

### AP-4.8 · Optionaler OTLP-Exporter (L6)

- **Voraussetzungen/Dateien:** AP-4.7. Dateien: `src/bloodclaw/usage/otlp.py` (neu), `tests/component/test_otlp.py` (neu).
- **Klassen/Methoden:** `OtlpExporter` (Abschnitt 6).
- **Doku im selben Paket:** OTLP-Opt-in, Queue und Fehlerverhalten in `ARCHITECTURE.md` §11.2 und `DESIGN.md` §13.
- **Implementierungsreihenfolge:**
  1. `enqueue` nicht blockierend mit begrenzter Queue (`queue_size`); bei Vollstand `drop_counter` erhöhen (additiv, blockiert nie den Aufruferpfad).
  2. `run(abort_event)` exportiert gebatcht per OTLP/HTTP (JSON-Profil) an den konfigurierten Endpunkt; Header/Credentials werden ausschließlich über Secret-Referenzen aus AP-4.2 aufgelöst und erscheinen nie in exportierten Datensätzen; Collector-Ausfall wird gezählt und beeinträchtigt JSONL/lokale Sichten nicht.
  3. Verdrahtung: `ObservabilityLogger` erhält optional einen `OtlpExporter` und reicht Events zusätzlich durch (additiv); ohne Konfiguration ist der Exporter aus und es existiert kein Netzwerkpfad.
- **Produktive Verdrahtung (Eingang→Senke):** `emit` → optionale Queue → `run`-Task → OTLP/HTTP-Endpunkt (Senke, nur bei Opt-in); lokale JSONL-Senke bleibt davon unberührt.
- **Fehlercodes/Sicherheitsgrenzen:** `otlp_unavailable` (Zählerereignis, blockiert nicht); keine Credentials in exportierten Datensätzen; kein Netzwerk-I/O im Aufruferpfad (AGENTS.md Regel 9).
- **Tests (exakte Pfade):** `tests/component/test_otlp.py` NEU `test_enqueue_non_blocking_when_full` (Queue voll → drop_counter, Aufrufer nicht blockiert), `test_export_batch_to_simulated_collector` (lokaler HTTP-Empfänger prüft OTLP-JSON-Form), `test_collector_failure_does_not_affect_jsonl` (Collector down → JSONL weiter vollständig, `otlp_unavailable` gezählt), `test_headers_never_in_exported_records` (Secret-Header-Marker nicht im Export-Body), `test_disabled_by_default_no_network` (ohne Konfiguration kein Export-Task, kein Socket).
- **Negativtests:** Collector antwortet 500 → Zähler, kein Retry-Sturm (begrenzter Backoff, kein unkontrolliertes Wiederholen); Export mit Marker in Attributen → redigiert vor Export (gleicher Redactor wie AP-4.7).
- **Akzeptanzkriterien (messbar):** (a) Alle OTLP-Tests grün. (b) Ohne Opt-in existiert nachweislich kein Netzwerkpfad (Socket-Inspektion im Test). (c) Collector-Ausfall lässt JSONL unverändert vollständig.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_otlp.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] Diagnose-Grenze: simulierter Collector empfängt gebatchte Events; Header-Inspektion und Fehlerfall-Protokoll im PR |

### AP-4.9 · Ende-zu-Ende-Verdrahtung, Dokumentationsabgleich und Phasenabschluss

- **Voraussetzungen/Dateien:** AP-4.1–AP-4.8. Dateien: `tests/integration/test_provider_end_to_end.py` (neu), `ARCHITECTURE.md`, `DESIGN.md`; `BUILD_PLAN.md` und `first_build/README.md` bleiben unverändert.
- **Klassen/Methoden:** keine neuen Produktivklassen; Integrationsverdrahtung über die bestehenden Factories (`GatewayBootstrap.secret_manager`, `build_turn_registry` aus Phase 3, `Router`, `BudgetEnforcer`, `ObservabilityLogger`).
- **Doku im selben Paket:** Nur abschließender Link-/Konsistenzcheck; die semantischen Änderungen wurden bereits in AP-4.1–AP-4.8 synchronisiert.
- **Abschließende Konsistenzprüfung:** Die semantischen Doku-Änderungen wurden bereits in den jeweiligen Implementierungspaketen synchronisiert; dieser Schritt prüft sie nur noch vollständig.
  1. Integrationstest `test_provider_end_to_end.py` aufbauen: echter Turn (`run_turn`) mit `model=router.for_turn(...)`/`BoundRouterAdapter` um den produktiven `HttpModelAdapter` gegen lokalen Testserver, Secret über `GatewayBootstrap.secret_manager` aus echter SQLite (`secret_bindings`), Budget über SQLite-Reservierung, Router mit Attempt-Attribution, Observability aktiv. Asserts: Turn erfolgreich; genau eine Kostenbuchung mit Reconciliation in `costs.jsonl` mit requested/serving; `provider_attempts`-Zeile vorhanden; Secret-Marker nur im Authorization-Header des Servers, nicht in `costs.jsonl`, JSONL-Logs, History oder Turn-Ergebnis; Events in Schema v2 vorhanden.
  2. **PE-4-1:** `ARCHITECTURE.md` §3.10.1 Implementierungsstand synchronisieren: SecretManager liegt nun unter `src/bloodclaw/gateway/secrets.py` (per `git mv` aus `integrations/`), die Gateway-Factory `GatewayBootstrap.secret_manager()` liefert Autorisierungsresolver aus `secret_bindings` und Session-Speicher. `BUILD_PLAN.md` bleibt als historische Roadmap unverändert.
  3. **PE-4-2:** `ARCHITECTURE.md` §5.2/§11.3 vermerken: HTTP-Adapter ohne neue Laufzeitabhängigkeit (stdlib `http.client` in `asyncio.to_thread`); ein späterer Wechsel auf eine HTTP-Bibliothek erfordert einen eigenen Auftrag mit `uv.lock`-Aktualisierung.
  4. **PE-4-3:** `ARCHITECTURE.md` §11.1 um den Crash-Abgleich über `reservation_id` zwischen `costs.jsonl` und `usage_reservations` ergänzen (verhindert Doppelbuchung beim Crash zwischen Append und Statusupdate).
  5. **PE-4-4/PE-4-5:** `ARCHITECTURE.md` §5.1 (kanonischer Adaptervertrag mit `stream`/`complete` und zentraler `CompleteToStreamAdapter`-Hilfsklasse) und §11.2 (Inkognito-Flag blockiert Inhaltserfassung bereits ab Phase 4) synchronisieren; `DESIGN.md` §11.2 entsprechend.
  6. `DESIGN.md` §13 Bereiche `cost`/`observability`/`secrets` mit den konkreten Defaults aus Abschnitt 6 abgleichen. Fortschritt ausschließlich in dieser Checkliste und im PR-Nachweis führen; `BUILD_PLAN.md` bleibt unverändert.
- **Produktive Verdrahtung:** Der Integrationstest ist der echte Eingang (Turn) bis zur Senke (HTTP-Server, `costs.jsonl`, JSONL-Logs, SQLite); Doku im selben PR.
- **Fehlercodes/Sicherheitsgrenzen:** keine Abschwächung; alle Negativnachweise aus AP-4.2–AP-4.8 bleiben Pflicht.
- **Tests (exakte Pfade):** `uv run --locked pytest -q tests/integration/test_provider_end_to_end.py`; `git diff --check`; `python3 .github/scripts/check.py "$(git branch --show-current)"`; Abschlusslauf gemäß Abschnitt 10.
- **Negativtests:** Der Integrationstest wird zusätzlich mit gesperrter Bindung und mit erschöpftem Budget gefahren (beide Male: kein HTTP-Request am Server, kontrollierter Fehler).
- **Akzeptanzkriterien (messbar):** (a) Integrationstest grün inklusive Negativvarianten. (b) PE-4-1–PE-4-5 synchron. (c) Abschlusslauf grün; PR mit allen Boundary-Nachweisen.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/integration/test_provider_end_to_end.py && git diff --check` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] Provider-Grenze plus Kosten-/Log-Senken: kompletter Turn gegen lokalen Server mit Marker-Suchlauf über alle Ausgabegrenzen (Prozessprotokoll mit Revision) |

## 9. End-to-End-Abläufe

1. **Hauptpfad (budgetierter Modellturn mit Secret):** Turn-Eingang → `run_turn` → `router.for_turn(...)`/`BoundRouterAdapter` → Router prüft Route → `BudgetEnforcer.check_and_reserve` (SQLite-Transaktion, `usage_reservations` aktiv) → `HttpModelAdapter.stream` löst das Secret über die Gateway-Factory auf (einziger Klartextkontakt, nur Authorization-Header) → HTTPS/SSE an den konfigurierten Endpunkt → `StreamChunk`s an den Turn → Tool-Call durch die Phase-3-Kette → finale Antwort → `reconcile` schreibt `costs.jsonl` (kanonisch) und setzt die Reservierung auf `reconciled` → `provider_attempts`-Zeile mit requested/serving → Observability-Ereignisse in JSONL Schema v2.
2. **Fehlerpfad vor erster Wirkung:** 429 vor dem ersten Token → klassifiziert `rate_limit` → genau ein erlaubter Fallback-Versuch (zweite `provider_attempts`-Zeile, serving anders) → Erfolg oder kontrolliertes Scheitern; Budget wird je Versuch getrennt attribuiert.
3. **Fehlerpfad nach erster Wirkung:** Erstes Token emittiert, dann Timeout → `replay_blocked`, kein zweiter Request (Server-Zähler 1), Attempt-Zeile mit `replay_blocked=1`, Fehler an den Turn; Abbruch ebenso ohne Replay.
4. **Fehlerpfad Secret:** Bindung gesperrt/fehlend → `access_denied`/`secret_binding_locked` vor jedem HTTP-Request (Server-Zähler 0); kein Backendwechsel, kein Klartext-Fallback; bei Pflichtbindung blockiert bereits der Gateway-Start.
5. **Fehlerpfad Budget:** Limit erreicht → `BudgetError` vor dem Modellaufruf (Server-Zähler 0); `warn`-Modus protokolliert und lässt zu (Bestand).
6. **Crash/Neustart:** Prozess stirbt mit aktiver Reservierung → Neustart registriert neuen Boot → `recover_dead_boot_reservations` bucht die Reservierung des nachweislich toten Boots konservativ zum Maximum in `costs.jsonl` (`booked_failed`); unklare Boots bleiben unangetastet; Crash zwischen JSONL-Append und Statusupdate wird über die `reservation_id` abgeglichen (keine Doppelbuchung, PE-4-3).
7. **Observability-Ausfall:** Schreibfehler oder voller Queue → `drop_counter`/`observability_drop` sichtbar; OTLP-Collector down → `otlp_unavailable` gezählt, JSONL bleibt vollständig; niemals still.

## 10. High-Throughput-Teststrategie

- **Gebündelte Änderungen:** AP-4.4–AP-4.6 berühren `providers/router.py` und `core/turn.py` gemeinsam; Vertragsumstellung und Router-Verdrahtung in einem gebündelten Diff, erst danach Paketests. Migrationsregister (`storage/migrations.py`, `storage/worker.py`, AP-4.1) wird vor den abhängigen Paketen gemergt (`first_build/README.md` §3).
- **Gezielte Paketprüfungen:** genau die Befehle aus den Fortschrittschecklisten; SQLite-Tests gegen echte Dateien; HTTP-Tests ausschließlich gegen lokale simulierte Server (nie externe APIs); Uhr/Zufall injiziert.
- **Abschlusslauf pro PR:** `uv sync --locked`, Ruff check/format, Typprüfer, `.venv/bin/pytest -m "not live" --ignore=tests/live` gesamt, `.venv/bin/bloodclaw eval run --suite tests/fixtures/traces`, plus `tests/integration/test_provider_end_to_end.py` und `test_budget_crash_recovery.py`; CI-Ergebnisse abwarten, keine Doppel-Läufe.
- **Echte SQLite-Nutzung:** Pflicht für Reservierungs-/Bindings-/Attempts-Tests inklusive CAS-Konkurrenz; `costs.jsonl` wird in Tests als echte Datei geführt (keine Mocks).
- **Injizierte Zeit/Zufall/Provider:** `clock` für Budget-/Reservationszeiten; `HttpTransport` injiziert (lokaler Server); Secret-Resolver mit synthetischen Markern; Boot-IDs für Crash-Simulation injiziert; kein Live-Test in CI (Live frühestens opt-in über `tests/live` mit `BLOODCLAW_TEST_*`).

## 11. User-Boundary-Matrix

| Nutzeraktion | Äußerste Grenze | Umgebung/Viewport | Erwartung | Erforderlicher Beweis |
|---|---|---|---|---|
| Budgetierter Modellturn | Provider-Grenze (echter HTTP-Lauf) + Kosten-Senke | Lokaler Testserver, echte SQLite/JSONL | Genau ein Request, Kostenzeile mit Attribution, Reservierung reconciled | `tests/integration/test_provider_end_to_end.py` + Server-Protokoll |
| Zwei konkurrierende Anfragen bei Restbudget für eine | Budget-Grenze (serialisierte SQLite-Transaktion) | Zwei Enforcer-Instanzen, echte DB | Exakt eine Reservierung, genau ein Modellaufruf | `test_exactly_one_of_two_competing_requests_sqlite` + Prozessprotokoll |
| 429 vor erstem Token | Router/Provider-Grenze | Simulierter Server | Genau ein Fallback-Versuch, zwei Attempt-Zeilen | `test_rate_limit_allows_single_fallback_before_output` |
| Timeout nach erstem Token / Abbruch | Router/Provider-Grenze | Simulierter Server | Kein Replay, Server-Zähler 1, `replay_blocked=1` | `test_fallback_only_before_first_observable_effect`, `test_aborted_call_never_retried` |
| Secret-Auflösung | Secret-Grenze (Factory/Adapter) | Echte SQLite, synthetischer Marker | Marker nur im Authorization-Header; nirgends sonst | `test_secret_only_in_authorization_header`, `test_synthetic_marker_not_in_argv_env_logs` + Suchläufe |
| Gesperrte/fehlende Pflichtbindung | Gateway-Start + Secret-Grenze | Echte SQLite | Start blockiert bzw. Deny vor HTTP (Server-Zähler 0) | `test_factory_blocks_start_on_missing_required_binding`, Negativvariante des E2E-Tests |
| Crash mit aktiver Reservierung | Neustart/Recovery | Echter Prozessabbruch in Test | Konservative Nachbuchung genau einmal | `tests/integration/test_budget_crash_recovery.py` |
| Observability im Betrieb | Logs-/Diagnose-Grenze | Echter Dispatcher-/Router-Lauf | Schema-v2-Zeilen, redigiert/gekürt, Drop-Zähler sichtbar | `tests/component/test_observability.py` + Marker-Suchlauf |
| OTLP opt-in | Export-Grenze | Simulierter Collector | Gebatchter Export; Collector-Ausfall berührt JSONL nicht; kein Pfad ohne Opt-in | `tests/component/test_otlp.py` |

## 12. Definition of Done und sitzungsübergreifende Checkliste

**Pakete:**

- [ ] AP-4.1 Migration 7 und Storage-Zugriff grün gegen echte SQLite.
- [ ] AP-4.2 SecretManager an Gateway-Factory gebunden; kein Klartextpfad, kein Backendwechsel; Marker-Negativnachweise grün.
- [ ] AP-4.3 Reservierungen in SQLite; `costs.jsonl` kanonisch; Crash-konservativ nachgewiesen.
- [ ] AP-4.4 Genau ein kanonischer `ModelAdapter`-Vertrag mit Streaming; Dublette aufgelöst.
- [ ] AP-4.5 Produktiver `HttpModelAdapter` mit SSE, Tool-Calls, Fehlerklassifikation, Replay-Sperre (lokaler Server).
- [ ] AP-4.6 Router mit Replay-Sperre und `provider_attempts`-Attribution verdrahtet.
- [ ] AP-4.7 Observability JSONL Schema v2 mit Redaktion/Kürzung/Rotation und Drop-Zähler.
- [ ] AP-4.8 Optionaler OTLP-Exporter queue-basiert und additiv.
- [ ] AP-4.9 Ende-zu-Ende-Integrationstest grün; Doku-Abgleich PE-4-1–PE-4-5 synchron.

**Migrationen:** Migration 7 an einer Kopie mit Neustart geprobt (Protokoll im PR).

**Fixtures:** CI-Pflichtsuite unverändert; keine neuen Trace-Fixtures Gegenstand dieser Phase (Provider-Integration wird über den Integrationstest mit lokalem Server nachgewiesen; Live-Fixtures frühestens opt-in in Phase 5).

**Doku:** `ARCHITECTURE.md` §3.10.1/§5.1–§5.3/§11.1–§11.3 und `DESIGN.md` §11/§13 synchronisiert; `BUILD_PLAN.md` bleibt unverändert.

**Offene Fremdnachweise:** CI-Gesamtlauf; echter Lauf gegen einen realen Provider bleibt ausdrücklich Live-opt-in und ist nicht Gegenstand dieser Phase (kein Kosten-/Konto-Risiko in CI); Betriebsfreigabe mit echten Providern erst in Phase 16.

## 13. Rollback, Dokumentationsabgleich und Handoff

**Rollback:** Schema-Rückweg gemäß Abschnitt 7 (Sicherung samt WAL und `costs.jsonl`, alte Version isoliert starten, kein automatischer Rückbau). Aktiv-`usage_reservations`-Zeilen aus einem v7-Lauf verfallen auf älterem Code-Stand fachlich, ohne doppelte Kosten zu buchen (kanonisch bleibt `costs.jsonl`); Secret-Metadaten bleiben erhalten und werden beim Rollforward revalidiert — Widerrufe werden niemals reaktiviert. Der `git mv` des SecretManager (AP-4.2) ist nur zusammen mit allen Import-Anpassungen rücknehmbar (keine Dublette zurück lassen). Die Protocol-Zusammenführung (AP-4.4) ist nur mit gemeinsamer Migration aller Aufrufstellen rücknehmbar. `costs.jsonl` wird bei keinem Rollback umgeschrieben (append-only Garantie).

**Dokumentationsabgleich:** verbindlich gemäß AP-4.9: `ARCHITECTURE.md` §3.10.1 (neuer Ablagepfad und Factory), §5.1–§5.3 (Adaptervertrag, Fehlerklassifikation, Replay-Sperre), §11.1 (SQLite-Reservierungen, Crash-Abgleich PE-4-3), §11.2 (Observability/OTLP/Inkognito-Flag PE-4-5), §11.3 (PE-4-2 Abhängigkeitsentscheid), `DESIGN.md` §11 und §13 (Defaults). `BUILD_PLAN.md` einschließlich Etappe 4 und „Ausgangslage und Zuständigkeiten" sowie `first_build/README.md` bleiben unverändert; die neue Datei `gateway/secrets.py` ist als Planungsentscheidung PE-4-1 dokumentiert und ergänzt die Zielstruktur innerhalb des bestehenden `gateway/`-Pakets (kein neues Top-Level-Paket).

**Handoff (verpflichtend gemäß AGENTS.md Regel 20):** geänderte Dateien (Abschnitt 5), tatsächlich ausgeführte Befehle mit Ergebnissen (Fortschrittschecklisten), Verhalten (Secret-Factory, SQLite-Reservierungen, Streaming-Adapter, Replay-Sperre, Observability), Risiken (localhost-Server-Nachweise ersetzen keine echten Provider — Live bleibt opt-in und ist für die Betriebsfreigabe in Phase 16 offen; stdlib-HTTP ist funktional, aber weniger komfortabel als eine dedizierte Bibliothek, PE-4-2), Nebenwirkungen (`integrations/secret_manager.py` entfällt als Pfad — externe Verweise müssen migriert sein; jeder Modellaufruf benötigt künftig eine SQLite-Reservierung), Rollback-Pfad (oben), offene Punkte/Blocker (CI-Lauf, Live-Nachweise in Phase 16). Keine „fertig"-Behauptung ohne Nachweise.

---

**Bewusste Planungsentscheidungen dieser Phase (mit Doku-Abgleich in AP-4.9):**

- **PE-4-1:** Der SecretManager wird per `git mv` von `integrations/secret_manager.py` nach `src/bloodclaw/gateway/secrets.py` verlagert (unveränderte Logik), damit er im installierten Wheel verfügbar ist; die Gateway-Factory `GatewayBootstrap.secret_manager()` bindet ihn an den SQLite-Autorisierungsresolver aus `secret_bindings`. Dies ergänzt die Zielstruktur innerhalb des bestehenden `gateway/`-Pakets und wird nur in `ARCHITECTURE.md` §3.10.1 synchronisiert; `BUILD_PLAN.md` bleibt unverändert.
- **PE-4-2:** Der produktive HTTP-Adapter nutzt die Standardbibliothek (`http.client` in `asyncio.to_thread`) statt einer neuen Abhängigkeit; `uv.lock` bleibt in dieser Phase unverändert. Ein späterer Bibliothekswechsel ist ein eigener Auftrag.
- **PE-4-3:** Der Crash-Abgleich zwischen `costs.jsonl` und `usage_reservations` erfolgt über die `reservation_id` in der Kostenzeile; so wird nach einem Crash zwischen Append und Statusupdate nicht doppelt gebucht.
- **PE-4-4:** Die Streaming-/Complete-Brücke wird genau einmal zentral als `CompleteToStreamAdapter` in `providers/adapter.py` geführt; Test-Doubles erben davon statt eigene Dubletten zu bauen.
- **PE-4-5:** Das Inkognito-Flag ist in `ObservabilityLogger` bereits ab Phase 4 verdrahtet und blockiert jede Inhaltserfassung, wenn gesetzt; die vollständige Inkognito-Semantik folgt in Phase 8.
