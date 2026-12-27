# Phase 3 · Freigaben und Worker-Isolation (Migration 6)

## 1. Metadaten

| Feld | Wert |
|---|---|
| Phase | 3 · Freigaben und Worker-Isolation |
| Ist-Status | Bestand vorhanden und komponentgetestet (PR #17): `policy/engine.py`, `tools/dispatcher.py`, `worker/isolation.py`, 44 Komponententests. Die in Abschnitt 4 belegten Lücken werden geschlossen; bestehende Policy/Dispatcher/Worker werden erweitert, nicht dupliziert. |
| Voraussetzungen | Phase 2 abgeschlossen: Schema 5 mit Principals (`principals`), Sessions/Turns/Messages, `gateway_boots` (Boot-ID für Approval-/OTP-Attribution) und serialisiertem Storage-Zugriff. Erwarteter Nachweis: `uv run --locked pytest -q -m "not live" tests/component/test_policy.py tests/component/test_dispatcher.py tests/component/test_worker.py` grün. |
| Reservierte Migration | **Gateway-Migration 6** (verbindlich gemäß `first_build/README.md` §6): Approval Requests/Decisions, OTP, Policy-Revisionen. Vollständige DDL in Abschnitt 7. |
| Äußerste Produktionsgrenze | Echter Turn-Lauf über die produktive Kette `run_turn → ToolDispatcher → isolierter Worker` mit echtem Subprozess; Approval-Entscheidung über die gebundene Route mit injizierter Uhr; Prozess- und Netzwerkgrenze des Workers (Bubblewrap-Ausführung mit injiziertem Binary, echter Prozessbaum-Abbruch). |

## 2. Ziel und Nicht-Ziele

**Messbarer Endzustand:**

1. `gateway.sqlite` steht auf Schema-Version 6 mit `approval_requests`, `approval_decisions`, `otp_challenges`, `policy_revisions`.
2. Pfad- und Command-Prüfung erfolgen schema-gebunden über deklarierte Argumentrollen je Tool (ersetzt die Argumentnamen-Heuristik); fehlt das Schema eines seiteneffektbehafteten Tools, lehnt der Dispatch fail closed ab.
3. Approval-Deadlines sind echt (injizierbare Uhr, persistierter `deadline_at`): Timeout, abgelaufene oder revisionsfremde Entscheidungen werden vor der Ausführung abgelehnt und persistiert; jede Entscheidung ist genau einmal verbrauchbar.
4. OTP-Gates sind kurzlebig, ratenbegrenzt, nicht wiederverwendbar und fail closed.
5. Prompt-Injection-Guard scannt Modellausgaben vor Tool-Aufrufen; Leak-Detector redigiert ausgehende Antworten vor Zustellung; beide Gates sind im produktiven Pfad verdrahtet.
6. HMAC-Receipts werden ausschließlich für erfolgreiche Aufrufe erzeugt (flüchtiger In-Memory-Key), durch ein eigenes Modul `policy/receipts.py` aus dem Dispatcher ausgelagert und weiterverwendet.
7. Die produktive Kette `run_turn → Dispatcher → isolierter Worker` ist durchgehend verdrahtet; die Worker-Ausführung läuft mit nativer OS-Trennung (Bubblewrap mit User-/Netz-Namespace) und Netzwerk default deny; fehlt die konfigurierte Isolation, wird der Aufruf abgelehnt (`isolation_unavailable`), niemals ungesandboxt ausgeführt.

**Nicht-Ziele:**

- Keine zweite Policy-Engine, kein zweiter Dispatcher, kein zweiter Worker (Verbotsregel „keine parallelen Dubletten").
- Keine Kanaladapter, keine TUI, keine SSH-Geräte (spätere Phasen); die Approver-Route wird über eine injizierbare Schnittstelle bedient, konkrete Kanal-Buttons folgen in Phase 6.
- Keine systemd-/Kiri-Deployment-Artefakte (Phase 16); die native OS-Trennung dieser Phase ist prozessbasiert (Bubblewrap) und wird dort in Dienstidentitäten überführt.
- Keine Secret-/Kosten-/Provider-Themen (Phase 4).

## 3. Verbindliche Quellen

- `AGENTS.md` · Muss-Anforderungen „Autonomie und Freigaben" (Timeout/fehlender Approver lehnt ab; unbeaufsichtigte Läufe erteilen sich nie selbst Freigaben; `full` hebt `always_ask` nicht auf), „Pfad-, Shell-, Sandbox- und Netzwerkregeln" (Symlink-Auflösung, Inline-Interpreter blockiert, minimale Umgebung, getrennte OS-Umgebung, Netzwerk default aus, bei Ausfall der Isolation ablehnen), „Zusätzliche Schutzgates" (OTP, Injection-Guard, Leak-Detector, Receipts nur bei Erfolg mit flüchtigem Key), „Tool-Ausführung" (Pipeline Preparation → Approval → Ausführung → optional Receipt → Logging → gekürzte History), Arbeitsregeln 3–5 (fail closed, Negativtests an der echten Grenze), 9 (keine Locks über Approval-/Modellaufrufe), 11–12, 16.
- `ARCHITECTURE.md` §3.2 (Schichtenmodell), §3.3 (Autonomiestufen/Overrides, unbeaufsichtigte Läufe), §3.4 (Freigabe-Routing: Standardroute, explizite Approver-Route, Preview-Länge 80, Timeout 120 s = Ablehnung, keine Rückfallroute), §3.5 (Pfad-/Shell-/Umgebungs-/Netzwerkregeln), §3.6 (OS-Sandbox: Backends, fail closed), §3.7 (OTP, Injection, Leak, Receipts), §3.8 (Tool-Ausführungslebenszyklus inkl. Abbruch-Semantik), §13 „Tool-Aufruf (Detail)".
- `DESIGN.md` §6.1–6.4 (nutzersichtbare Autonomie/Freigaben/Gates), §13 Konfigurationsbereiche `risk_profiles`, `security` (`gated_actions`, `leak_detection`, Injection-Guard), §14 Zeilen 697–701 (sinngemäß: `always_ask` sticht `full`/`auto_approve`/Session-Grants; OTP/Injection/Leak fail closed; Receipts nur bei Erfolg; vollständiger Tool-Lebenszyklus und Abbruchsemantik). Die wörtlichen Abnahmezitate stammen aus `BUILD_PLAN.md` Etappe 3, nicht aus `DESIGN.md`.
- `COMMANDS.md` · `/approvals pending`, `/approve <id> once/session`, `/deny <id>` als spätere Oberflächen auf denselben Approval-Service; `/stop` als Control-Lane-Eingang aus Phase 2.
- `BUILD_PLAN.md` · Etappe 3 (Freigaben an Aktion, Argumente, Route, Frist und Revision binden; OTP bei konfigurierten Aktionen; Dispatcher-Pipeline; Worker mit begrenztem Auftragskanal, minimaler Umgebung, Pfad-/Befehlsprüfung, Zeit-/Ressourcenlimits, Prozessbaum-Abbruch; Netzwerk standardmäßig sperren; Abnahme: Symlink-Ausbruch, verbotene Interpreter, unerreichbarer Approver, abgelaufenes OTP, fehlende Isolation, kein Receipt für Fehler, geänderte Policy vor Dispatch).
- `first_build/README.md` §4 (Zielstruktur `policy/*`, `worker/*`, `tools/*`), §6 (Migration 6), §7 („Speicherfehler: fail closed"), §8 (Vorlagenaufbau), §9 (Verbotsregeln).

## 4. Bestand und Lücken

**Vorhandene Dateien/Symbole (durch vollständiges Lesen verifiziert):**

- `src/bloodclaw/policy/engine.py`: `AutonomyLevel`, `Decision`, `PolicyError`, `DEFAULT_FORBIDDEN_PATHS`, `DEFAULT_FORBIDDEN_COMMANDS`, `INLINE_INTERPRETER_PATTERNS`, `ToolPolicy`, `RiskProfile`, `Principal`, `PolicyContext`, `PolicyResult`, `check_tool_visibility`, `evaluate`, `resolve_path`, `check_path`, `check_command`.
- `src/bloodclaw/tools/dispatcher.py`: `ApprovalOutcome(GRANTED/DENIED/TIMEOUT/UNREACHABLE)`, `ApprovalRequest(tool_name, arguments, principal, deadline, revision)`, `ApprovalResponse(outcome, revision)`, `ApprovalManager` (Protocol), `DenyAllApprovals`, `DispatchRecord`, `ToolDispatcher` mit Pipeline Sichtbarkeit → Policy → Pfad-Heuristik über Argumentnamen („path"/"file" im Key) → Command-Heuristik („command"/"cmd" im Key) → Approval (in-memory `policy_revision`, `deadline=time.monotonic()+timeout` wird nicht gegen eine Uhr geprüft) → Ausführung direkt über `handler.call` → Receipt (`_compute_receipt`, HMAC-SHA256, nur bei Erfolg) → bounded History.
- `src/bloodclaw/worker/isolation.py`: `WorkerError`, `WorkerConfig`, `build_minimal_env` (Secret-Muster gesperrt), `WorkerResult`, `IsolatedWorker.execute` (Subprozess gleicher OS-Benutzer, `start_new_session=True`, minimale Env, Zeit-/Output-Limits, Prozessbaum-Abbruch) — ohne Sandbox-Backend, ohne Netzwerk-Deny, ohne Isolations-Probe.
- Tests: `tests/component/test_policy.py`, `test_dispatcher.py` (13 Tests inkl. `test_full_with_always_ask_no_answer_zero_executions`, `test_no_receipt_for_failed_call`, `test_policy_change_during_approval_blocks_dispatch`), `test_worker.py`.

**Belegte Lücken:**

| # | Lücke | Belegstelle | Auswirkung |
|---|---|---|---|
| L1 | Kein Approval-/OTP-/Revisions-Schema | Keine Tabellen; `ApprovalRequest` nur flüchtig im Prozess. | Freigaben überleben keinen Neustart, keine revisionsgebundene Prüfung gegen persistierte Policy, keine Nachvollziehbarkeit der Entscheidung. |
| L2 | Pfad-/Command-Prüfung als Argumentnamen-Heuristik | `dispatcher.py`: Prüfung nur, wenn der Schlüssel „path"/"file" bzw. „command"/"cmd" enthält. | Ein Pfad in `arguments["text"]` oder ein Befehl in `arguments["input"]` umgeht die Prüfung; umgekehrt werden harmlose Texte in `path`-Schlüsseln falsch geprüft. |
| L3 | Approval-Deadline nicht echt | `deadline` wird gesetzt, aber nirgends gegen eine injizierbare Uhr verifiziert; `ApprovalResponse.revision` wird nicht mit der Request-Revision abgeglichen (nur in-memory Zählervergleich). | Abgelaufene oder revisionsfremde Freigaben könnten akzeptiert werden; Timeout nur als Rückgabetyp, nicht als erzwungene Frist. |
| L4 | Kein OTP | Kein `policy/otp.py`, keine Challenges. | Konfigurierte OTP-Gates nicht durchsetzbar. |
| L5 | Kein Injection-/Leak-Gate | Keine Module `policy/injection.py`, `policy/leaks.py`; keine Verdrahtung. | Modellausgaben werden ungeprüft an Tools gegeben; ausgehende Antworten ungeprüft zugestellt. |
| L6 | Receipts inline im Dispatcher | `_compute_receipt` privat in `tools/dispatcher.py`. | Zielstruktur `policy/receipts.py` nicht erfüllt; Wiederverwendung eingeschränkt (Funktionalität selbst ist korrekt: nur bei Erfolg). |
| L7 | Keine produktive Kette run_turn→Dispatcher→Worker | `run_turn` dispatcht über `ToolRegistry` direkt zum Handler; `ToolDispatcher.dispatch` ruft `handler.call` direkt auf; `IsolatedWorker` ist mit keinem der beiden verbunden. | Die geforderte Ende-zu-Ende-Kette existiert nicht; Isolation wird im Turn nie erreicht. |
| L8 | Keine native OS-Trennung, Netzwerk offen | `IsolatedWorker` startet Subprozesse als derselbe Benutzer ohne Namespace-Trennung und ohne Netzwerk-Deny; keine Probe der konfigurierten Isolation. | Verstoß gegen `ARCHITECTURE.md` §3.6/§3.5; fail closed bei fehlender Isolation nicht gegeben. |

## 5. Datei- und Änderungstabelle

| Pfad | Aktion | Verantwortung |
|---|---|---|
| `src/bloodclaw/storage/migrations.py` | MODIFY | Gateway-Migration 6 plus separates `REVOCATION_MIGRATIONS: list[str]` v1 für `protection/revocations.sqlite`; beide Register nutzen `apply_migrations` aus Phase 2. |
| `src/bloodclaw/storage/worker.py` | MODIFY | `SCHEMA_VERSION = 6`; Zugriffsmethoden für Approvals/OTP/Revisionen (Principal-Pflicht aus Phase 2 bleibt). |
| `src/bloodclaw/storage/revocations.py` | ADD | `RevocationService`: einziger Schreib-/Prüfpfad für die getrennte, außerhalb der Daten-/Restore-Wurzel liegende `protection/revocations.sqlite`; gehashte Subjektreferenzen, Initialisierung, Widerruf und fail-closed-Abfrage. `WallClock`/`SystemWallClock` liefern Unix-UTC für persistente `now`-Argumente; die monotonic `Clock` aus Phase 1 bleibt auf Turn-Deadlines beschränkt. |
| `src/bloodclaw/policy/approvals.py` | ADD | `ApprovalService`: persistente Requests/Decisions, echte Deadlines über injizierbare Uhr, Revisionsprüfung, Genau-einmal-Verbrauch; implementiert das bestehende `ApprovalManager`-Protocol. |
| `src/bloodclaw/policy/otp.py` | ADD | `OtpService`: Challenges erzeugen/prüfen, Rate-Limit, Single-Use, Expiry, fail closed. |
| `src/bloodclaw/policy/injection.py` | ADD | `InjectionGuard`: deterministische Musterprüfung von Modellausgaben vor Tool-Aufrufen. |
| `src/bloodclaw/policy/leaks.py` | ADD | `LeakDetector`: deterministische Credential-Muster plus optionale Entropie-Heuristik, Redaktion vor Zustellung. |
| `src/bloodclaw/policy/receipts.py` | ADD | `ReceiptIssuer`: HMAC-SHA256 über Aufruf+Ergebnis, flüchtiger In-Memory-Key, nur bei Erfolg (aus dem Dispatcher ausgelagert). |
| `src/bloodclaw/policy/network.py` | ADD | `NetworkPolicy`: Default deny, Domain-Allowlist, Block privater/Link-Local/Loopback/Metadaten-Ziele; liefert die Bubblewrap-Netzargumentation. |
| `src/bloodclaw/policy/engine.py` | MODIFY | `PolicyResult` um `requires_otp: bool` erweitern; `evaluate` berücksichtigt `security.gated_actions` (injiziert); Bestandsverhalten bleibt. |
| `src/bloodclaw/tools/registry.py` | ADD | `ToolSchema`/`ToolArgumentSpec` mit Argumentrollen (`path`, `command`, `text`, `number`, `boolean`); `ToolSchemaRegistry` als kanonische Schemabindung je Tool. |
| `src/bloodclaw/tools/dispatcher.py` | MODIFY | Heuristik durch Schema-Prüfung ersetzen; Approval über `ApprovalService` (persistiert, Deadline/Revision); OTP-Gate; Injection-Gate vor Ausführung; Execution über `WorkerRuntime` statt direktem `handler.call`; `ReceiptIssuer` nutzen; neue Bridge `DispatcherToolRegistry` für `run_turn`. |
| `src/bloodclaw/worker/protocol.py` | ADD | `WorkerRuntime`-Protocol plus `WorkerCommand`-Vertrag (schmale typisierte Schnittstelle). |
| `src/bloodclaw/worker/sandbox.py` | ADD | `SandboxBackend`-Protocol und `BubblewrapBackend` (native OS-Trennung: User-/Netz-/PID-Namespace, minimale Env, Schreibrechte nur Workspace); `probe_isolation()` fail closed. |
| `src/bloodclaw/worker/isolation.py` | MODIFY | Prozessführung als wiederverwendbare Funktion `run_limited_process` herauslösen; `IsolatedWorker` delegiert intern (Bestands-API bleibt, keine Dublette). |
| `src/bloodclaw/core/turn.py` | MODIFY | Verbindliche Signaturen `ToolHandler.call(arguments, *, call_id, model_output_context)` und `_dispatch(call, registry, *, model_output_context)`; kanonische JSON-Kontexterzeugung je Modellausgabe/Tool-Call; alle Handler und Tests gemeinsam migrieren. |
| `src/bloodclaw/tools/runtime_info.py` | MODIFY | `RuntimeInfoHandler.call` auf die neue verbindliche Signatur migrieren; keine Kompatibilitäts-Dublette. |
| `src/bloodclaw/gateway/bootstrap.py` | MODIFY | Initialisiert `RevocationService` vor READY; Factory `build_turn_registry(...)` verdrahtet Dispatcher/Schemata/WorkerRuntime/ApprovalService/OTP/Guards und volle `PrincipalRef`s aus der Konfiguration (AP-3.8). |
| `tests/component/test_policy.py` | MODIFY | OTP-Pflicht in `evaluate`. |
| `tests/component/test_dispatcher.py` | MODIFY | Schema-gebundene Prüfungen, persistente Approvals, OTP, Injection, Worker-Verdrahtung, Receipt-Modul. |
| `tests/component/test_worker.py` | MODIFY | Bubblewrap-Argumentation, `isolation_unavailable`, Netzwerk-Deny. |
| `tests/component/test_approvals.py`, `test_otp.py`, `test_injection_leaks.py`, `test_receipts.py`, `test_tool_schema.py`, `test_network.py` | ADD | Paket-Tests je neuem Modul (echte SQLite für Approvals/OTP/Revisionen). |
| `tests/component/test_revocations.py` | ADD | Echte Schutzdatenbank: Initialisierung, idempotenter Widerruf, Scope-/Subjekthash, Ablauf, fehlende Datei und Restore-/Backup-Trennung. |
| `tests/integration/test_turn_dispatch_worker.py` | ADD | Ende zu Ende: `run_turn` → `DispatcherToolRegistry` → `ToolDispatcher` → `BubblewrapBackend` (injiziertes Fake-Binary) → Receipt/History. |
| `tests/manual/sandbox_smoke.py` | ADD | Echter Bubblewrap-Lauf am Betreiberrechner; sauberer Skip mit offenem Nachweis, wenn `bwrap` fehlt. |
| `tests/fixtures/traces_dispatcher/` | ADD | Optionales Dispatcher-Eval-Profil (PE-3-5); CI-Pflichtsuite bleibt unverändert. |

| `ARCHITECTURE.md`, `DESIGN.md`, `COMMANDS.md` | MODIFY | Nur die in den jeweiligen APs benannten Präzisierungen; `BUILD_PLAN.md` und `first_build/README.md` bleiben unverändert. |

## 6. Datenmodelle und Schnittstellen

```python
# tools/registry.py (ADD) — schema-gebundene Argumentprüfung

class ArgumentKind(StrEnum):
    PATH = "path"
    COMMAND = "command"
    TEXT = "text"
    NUMBER = "number"
    BOOLEAN = "boolean"

@dataclass(frozen=True)
class ToolArgumentSpec:
    name: str
    kind: ArgumentKind
    required: bool = True

@dataclass(frozen=True)
class ToolSchema:
    name: str
    arguments: tuple[ToolArgumentSpec, ...]
    side_effecting: bool = False   # True bei shell/file_write o. Ä.

class ToolSchemaError(RuntimeError):
    """Stabile Codes: tool_schema_missing, invalid_argument, unknown_argument."""

class ToolSchemaRegistry:
    def __init__(self, schemas: dict[str, ToolSchema]) -> None: ...
    def require(self, tool_name: str) -> ToolSchema: ...
        # fail closed: fehlendes Schema -> ToolSchemaError("tool_schema_missing")
    def validate_arguments(self, tool_name: str,
                           arguments: dict[str, object]) -> None: ...
        # unbekannte/fehlende Pflichtargumente -> invalid_argument/unknown_argument
    def path_arguments(self, tool_name: str,
                       arguments: dict[str, object]) -> list[str]: ...
    def command_arguments(self, tool_name: str,
                          arguments: dict[str, object]) -> list[str]: ...
```

```python
# policy/approvals.py (ADD)

@dataclass(frozen=True)
class StoredApprovalRequest:
    request_id: str
    tool_name: str
    arguments_hash: str
    arguments_preview: str        # gekürzt auf approval_preview_chars (Default 80)
    principal_id: str
    route: str
    policy_revision: int
    status: str                   # pending|granted|denied|timeout|expired|consumed
    created_at: int
    deadline_at: int

class ApprovalError(RuntimeError):
    """Stabile Codes: approval_expired, approval_timeout,
    approval_revision_mismatch, approval_already_decided, approval_unknown,
    approver_scope_denied, approval_route_unreachable."""

class ApprovalService:
    """Implementiert das Bestands-Protocol ApprovalManager aus tools/dispatcher.py."""
    def __init__(self, storage: Storage, revocations: RevocationService, *,
                 clock: Callable[[], float],
                 timeout_seconds: float = 120.0,
                 preview_chars: int = 80) -> None: ...
    async def request(self, req: ApprovalRequest) -> ApprovalResponse: ...
        # persistiert StoredApprovalRequest (status pending,
        # deadline_at = clock() + timeout_seconds) und wartet auf die
        # Entscheidung über die gebundene Route; bei Fristablauf:
        # status timeout persistieren und ApprovalResponse(TIMEOUT) liefern
        # (Timeout = Ablehnung). Hält dabei keine DB-Transaktion offen.
    def decide(self, request_id: str, outcome: ApprovalOutcome,
               approver_principal_id: str, *,
               policy_revision: int, decided_at: int) -> None: ...
        # genau eine Decision je Request (UNIQUE); prüft in einer Transaktion:
        # Request pending; decided_at <= deadline_at (sonst approval_expired);
        # policy_revision == current_revision() (sonst
        # approval_revision_mismatch); Approver auf der gebundenen Route
        # (sonst approver_scope_denied).
    def revoke(self, request_id: str, *, reason_code: str, now: int) -> None:
        """Zuerst kanonischen Widerruf in protection/revocations.sqlite schreiben,
        danach lokalen Request CAS pending->expired. Resume reaktiviert nie."""
    def on_pause(self, epoch: int) -> None:
        """PauseHook aus Phase 2: alle pending Requests mit reason_code='pause'
        über revoke() entwerten; epoch wird nur als Diagnoseattribut verwendet."""
    def current_revision(self) -> int: ...   # aus policy_revisions
    def bump_revision(self, profile_name: str, profile_hash: str,
                      source: str, created_at: int) -> int: ...
```

```python
# policy/otp.py (ADD)

class OtpError(RuntimeError):
    """Stabile Codes: otp_unknown, otp_expired, otp_attempts_exhausted,
    otp_already_consumed, otp_mismatch, otp_action_mismatch, otp_unavailable."""

class OtpService:
    def __init__(self, storage: Storage, *,
                 clock: Callable[[], float],
                 code_ttl_seconds: float = 300.0,
                 max_attempts: int = 5,
                 code_length: int = 6) -> None: ...
    def create_challenge(self, principal_id: str, action: str,
                         action_payload_hash: str, created_at: int) -> tuple[str, str]:
        ...  # Rückgabe (challenge_id, klartext_code): der Klartextcode wird
             # genau einmal an die gebundene Route übergeben und nie persisted
             # (nur code_hash) und nie geloggt.
    def verify(self, challenge_id: str, code: str, *,
               action: str, action_payload_hash: str,
               now: int) -> None: ...
        # fail closed: unbekannt/abgelaufen/Versuche erschöpft/bereits konsumiert/
        # falscher Code/falsche Action -> OtpError; Erfolg konsumiert atomar.
```

```python
# policy/injection.py (ADD)

@dataclass(frozen=True)
class InjectionFinding:
    pattern_id: str
    excerpt: str          # gekürzt, redigiert

class InjectionGuard:
    """Deterministische Musterbibliothek (Rollenwechsel, eingebettete
    Anweisungen, Exfiltrationsaufforderungen); erweiterbar über Konfiguration,
    niemals lernend aus Modellausgaben."""
    def __init__(self, patterns: tuple[str, ...] = DEFAULT_INJECTION_PATTERNS) -> None: ...
    def scan_model_output(self, text: str) -> list[InjectionFinding]: ...

# policy/leaks.py (ADD)

@dataclass(frozen=True)
class LeakFinding:
    pattern_id: str
    start: int
    end: int

class LeakDetector:
    def __init__(self, *, high_entropy: bool = False,
                 sensitivity: float = 0.0) -> None: ...
    def scan(self, text: str) -> list[LeakFinding]: ...
    def redact(self, text: str) -> tuple[str, list[LeakFinding]]: ...
        # Ersetzt Treffer durch "[REDACTED:<pattern_id>]"; bei unsicherer
        # Redaktion wird der gesamte Inhalt verworfen (fail closed).

# policy/receipts.py (ADD)

class ReceiptIssuer:
    """Flüchtiger In-Memory-Key (secrets.token_bytes(32) je Instanz);
    Receipts sind weder Freigabe noch Audit-Log noch persistenter Beweis."""
    def __init__(self) -> None: ...
    def issue(self, call: ToolCall, result: ToolResult) -> str | None: ...
        # Rückgabe None bei result.success == False; sonst HMAC-SHA256-Hexdigest
        # über call_id:name:success:result (Bestandsformat aus dem Dispatcher).

# policy/network.py (ADD)

class NetworkPolicyError(RuntimeError):
    """Stabile Codes: network_denied, domain_not_allowed, private_target,
    metadata_target."""

class NetworkPolicy:
    """Default deny. Erlaubt ausschließlich explizite Domain-Allowlist-Einträge;
    private/Link-Local/Loopback/Metadaten-Ziele (u. a. 169.254.169.254) sind
    ohne ausdrückliche Ausnahme blockiert."""
    def __init__(self, allowed_domains: tuple[str, ...] = (),
                 allow_private: bool = False) -> None: ...
    def check_target(self, host: str, resolved_ips: tuple[str, ...]) -> None: ...
    def sandbox_args(self) -> tuple[str, ...]: ...
        # Bubblewrap-Argumente: ("--unshare-net",) bei Default deny.

# worker/protocol.py (ADD)

@dataclass(frozen=True)
class WorkerCommand:
    argv: tuple[str, ...]
    working_dir: str
    env: dict[str, str]          # bereits minimal gefiltert
    input_bytes: bytes | None = None
    max_runtime_seconds: float = 30.0
    max_output_bytes: int = 65536

@runtime_checkable
class WorkerRuntime(Protocol):
    async def execute(self, command: WorkerCommand) -> WorkerResult: ...
    async def abort(self) -> None: ...
    def probe(self) -> None: ...
        # wirft WorkerError("isolation_unavailable"), wenn die konfigurierte
        # Isolation nicht nachweislich aktiv ist.

# worker/sandbox.py (ADD)

class SandboxBackend(Protocol):
    def build_argv(self, command: WorkerCommand) -> tuple[str, ...]: ...
    def probe(self) -> None: ...

class BubblewrapBackend:
    """Native OS-Trennung unter Linux über bubblewrap (bwrap):
    --unshare-user --unshare-pid --unshare-net --die-with-parent,
    minimale Env, Workspace als einziger beschreibbarer Bind.
    Der Binary-Pfad ist injizierbar (Tests nutzen ein Fake-Binary)."""
    def __init__(self, bwrap_path: str = "/usr/bin/bwrap",
                 network_policy: NetworkPolicy | None = None) -> None: ...
    def build_argv(self, command: WorkerCommand) -> tuple[str, ...]: ...
    def probe(self) -> None: ...
        # führt "<bwrap> --version" und einen True-Testlauf in der Sandbox aus;
        # jeder Fehler -> WorkerError("isolation_unavailable"); kein Fallback.

class SandboxedWorkerRuntime:
    """WorkerRuntime-Implementierung: probe() beim Start Pflicht; execute()
    baut die Sandbox-Argv über das Backend und führt sie mit der Bestandslimits-
    mechanik aus worker/isolation.py (run_limited_process) aus."""
    def __init__(self, backend: SandboxBackend, *, config: WorkerConfig) -> None: ...
    async def execute(self, command: WorkerCommand) -> WorkerResult: ...
    async def abort(self) -> None: ...
    def probe(self) -> None: ...

# tools/dispatcher.py (MODIFY) — neue/erweiterte Teile

class ToolDispatcher:
    def __init__(self, profile: RiskProfile, principal_ref: PrincipalRef, *,
                 schema_registry: ToolSchemaRegistry,
                 approval_manager: ApprovalManager | None = None,
                 otp_service: OtpService | None = None,
                 injection_guard: InjectionGuard | None = None,
                 leak_detector: LeakDetector | None = None,
                 runtime: WorkerRuntime | None = None,
                 receipts: ReceiptIssuer | None = None,
                 unattended: bool = False,
                 max_history: int = 100,
                 approval_timeout_seconds: float = 120.0) -> None:
        """PolicyContext erhält PrincipalRegistry.to_policy_principal(principal_ref);
        principal_id/owner_scope bleiben für Storage/RevocationService erhalten.
        ApprovalRequest wird auf principal_ref statt nur Policy.Principal migriert."""
    async def dispatch(self, call: ToolCall, handler: object, *,
                       model_output_context: str) -> ToolResult: ...
        """Verbindliche Pipeline-Reihenfolge:
        1. Sichtbarkeit (excluded_tools)
        2. Schema validieren (tool_schema_missing -> Deny bei side_effecting)
        3. Policy evaluate (inkl. requires_otp)
        4. Schema-gebundene Pfadprüfung aller Argumente der Rolle path
        5. Schema-gebundene Commandprüfung aller Argumente der Rolle command
        6. Injection-Guard auf model_output_context
        7. Approval über ApprovalService (persistiert, Deadline, Revision)
        8. OTP-Gate falls requires_otp
        9. Revisionsprüfung unmittelbar vor Ausführung
        10. Ausführung über runtime (WorkerRuntime); handler dient nur noch
            der Argumentvalidierung/Vorbereitung, nicht der Ausführung
        11. Receipt nur bei Erfolg über ReceiptIssuer
        12. Leak-Redaktion des Ergebnisses vor History/Rückgabe
        13. Bounded History """

class DispatcherToolRegistry:
    """Belegt das erweiterte Protocol ToolRegistry aus core/turn.py produktiv:
    Der Adapter implementiert call(arguments, *, call_id, model_output_context),
    konstruiert ToolCall(call_id, name, arguments) und reicht beide Kontextwerte
    unveraendert an dispatch weiter.
    get(name) liefert einen Handler-Adapter, dessen call() den vollständigen
    ToolDispatcher.dispatch-Pfad durchläuft; definitions() liefert nur die
    sichtbaren Tools (visible_tools)."""
    def __init__(self, dispatcher: ToolDispatcher,
                 schemas: ToolSchemaRegistry,
                 handlers: dict[str, object]) -> None: ...
    def get(self, name: str) -> ToolHandler | None: ...
    def definitions(self) -> list[dict[str, object]]: ...
```


```python
# storage/revocations.py (ADD) — einziger kanonischer Lösch-/Widerrufsspeicher

import time
from typing import Protocol

class WallClock(Protocol):
    """Unix-UTC-Sekunden für persistente Zeitstempel; nicht monotonic."""
    def now(self) -> float: ...

class SystemWallClock:
    def now(self) -> float:
        return time.time()

# Clock/SystemClock aus core/turn.py bleibt ausschließlich monotonic für
# Turn-Deadlines. Jeder now-Parameter von record/is_revoked/assert_active
# wird aus WallClock gespeist, damit expires_at über Neustarts hinweg gilt.

class RevocationError(RuntimeError):
    """Stabile Codes: revocation_store_missing, unsafe_protection_path,
    invalid_revocation_subject, revoked."""

@dataclass(frozen=True)
class RevocationRecord:
    revocation_id: str
    kind: str                 # approval|secret_binding|memory_source|ssh_device|pairing|grant
    subject_kind: str         # lower_snake_case, max. 64 Zeichen
    subject_hash: str         # SHA-256, keine Rohreferenz/kein PII
    reason_code: str
    created_at: int           # Unix-Sekunden UTC
    expires_at: int | None    # Unix-Sekunden UTC; NULL = unbegrenzt

class RevocationService:
    """Die Datei liegt unter data_root.parent/protection/revocations.sqlite,
    niemals innerhalb data_root oder einer Restore-Wurzel. initialize() wird
    vor READY aufgerufen; danach kurze Connections pro Operation, kein zweiter
    langlebiger Writer-Thread und keine Locks über Modell-/Netzaufrufe."""
    def __init__(self, data_root: Path) -> None: ...
    def initialize(self) -> None:
        """Elternverzeichnis 0700, DB 0600, Symlink-/Eigentümerprüfung;
        wendet REVOCATION_MIGRATIONS über apply_migrations an. Neu anlegen nur
        bei nachweislich frischer Installation ohne gateway.sqlite. Bei vorhandenem
        Gateway-Bestand und fehlender Schutz-DB -> revocation_store_missing und
        Start blockiert; niemals still einen leeren Schutzstand erzeugen."""
    def record(self, *, kind: str, subject_kind: str, subject_ref: str,
               owner_scope: str, reason_code: str, created_at: int,
               expires_at: int | None = None) -> str:
        """Idempotenter INSERT; bei vorhandener gleiche Subjekt-Hash-Kombination
        wird die vorhandene revocation_id geliefert. subject_hash = SHA-256 über
        kind/subject_kind/owner_scope/subject_ref, jede UTF-8-Komponente mit
        8-Byte-Längenprefix, damit die Kodierung injektiv bleibt."""
    def is_revoked(self, *, kind: str, subject_kind: str, subject_ref: str,
                   owner_scope: str, now: int) -> bool:
        """Fehlende/unlesbare Schutz-DB -> RevocationError statt False.
        True bei vorhandene Zeile mit expires_at NULL oder expires_at > now."""
    def assert_active(self, *, kind: str, subject_kind: str, subject_ref: str,
                      owner_scope: str, now: int) -> None:
        """Wirft RevocationError("revoked") vor jeder sicherheitsrelevanten Wirkung."""
```

**Fehlercodes (stabil, englisch):** bestehend `tool_excluded`, `policy_deny:*`, `path_deny:*`, `command_deny:*`, `approval_*`, `tool_error:*`, `handler_not_callable`; neu `tool_schema_missing`, `invalid_argument`, `unknown_argument`, `approval_expired`, `approval_revision_mismatch`, `approval_already_decided`, `approver_scope_denied`, `otp_*`, `otp_unavailable`, `injection_blocked`, `leak_redacted` (Ereignis), `isolation_unavailable`, `network_denied`, `domain_not_allowed`, `private_target`, `metadata_target`.

**Validierungsregeln:** `approval_preview_chars` 1–500 (Default 80); Approval-Timeout Default 120 s; OTP-TTL Default 300 s, `max_attempts` Default 5, Codelänge 6 Ziffern; `sensitivity` 0.0–1.0; Injektionsmuster als dokumentierte deterministische Liste (kein Lernen zur Laufzeit).

## 7. SQLite-Schema und Migration

**Migration 6 (verbindlich, reserviert).** Eintrag im Register (`storage/migrations.py`), `SCHEMA_VERSION = 6`. Transaktionalität, Interrupt- und Probe-Verhalten entsprechen Phase 2 (dort Abschnitt 7); keine automatische Rückmigration.

```sql
-- Migration 6: Approval Requests/Decisions, OTP, Policy-Revisionen.

-- (a) Policy-Revisionen (kanonische Revisionsfolge für Profile)
CREATE TABLE IF NOT EXISTS policy_revisions (
    revision     INTEGER PRIMARY KEY,
    profile_name TEXT NOT NULL,
    profile_hash TEXT NOT NULL,
    source       TEXT NOT NULL DEFAULT 'config',
    created_at   INTEGER NOT NULL
);

-- (b) Approval Requests
CREATE TABLE IF NOT EXISTS approval_requests (
    request_id        TEXT PRIMARY KEY,
    tool_name         TEXT NOT NULL,
    arguments_hash    TEXT NOT NULL,
    arguments_preview TEXT NOT NULL,
    principal_id      TEXT NOT NULL,
    route             TEXT NOT NULL,
    policy_revision   INTEGER NOT NULL,
    status            TEXT NOT NULL DEFAULT 'pending',
                    -- pending|granted|denied|timeout|expired|consumed
    created_at        INTEGER NOT NULL,
    deadline_at       INTEGER NOT NULL,
    decided_at        INTEGER,
    boot_id           TEXT
);
CREATE INDEX IF NOT EXISTS idx_approval_requests_status_deadline
    ON approval_requests (status, deadline_at);
CREATE INDEX IF NOT EXISTS idx_approval_requests_principal
    ON approval_requests (principal_id, created_at);

-- (c) Approval Decisions (genau eine je Request)
CREATE TABLE IF NOT EXISTS approval_decisions (
    decision_id           TEXT PRIMARY KEY,
    request_id            TEXT NOT NULL UNIQUE,
    outcome               TEXT NOT NULL,   -- granted|denied
    approver_principal_id TEXT NOT NULL,
    policy_revision       INTEGER NOT NULL,
    decided_at            INTEGER NOT NULL,
    note                  TEXT
);

-- (d) OTP-Challenges (nur Hashes, niemals Klartextcodes)
CREATE TABLE IF NOT EXISTS otp_challenges (
    challenge_id  TEXT PRIMARY KEY,
    principal_id  TEXT NOT NULL,
    action        TEXT NOT NULL,
    action_hash   TEXT NOT NULL,
    code_hash     TEXT NOT NULL,
    attempts      INTEGER NOT NULL DEFAULT 0,
    max_attempts  INTEGER NOT NULL DEFAULT 5,
    created_at    INTEGER NOT NULL,
    expires_at    INTEGER NOT NULL,
    consumed_at   INTEGER
);
CREATE INDEX IF NOT EXISTS idx_otp_challenges_principal
    ON otp_challenges (principal_id, created_at);
```

**Upgrade-Pfad:** additiv (nur neue Tabellen/Indizes); Bestandsdaten aus v5 bleiben unverändert. Initiale `policy_revisions`-Zeile: Beim ersten Dispatcher-Start nach der Migration wird Revision 1 mit `profile_hash` des aktiven Profils und `source='bootstrap'` eingefügt, falls die Tabelle leer ist (Existenzprüfung und Insert in derselben Transaktion; `INTEGER PRIMARY KEY` verhindert Duplikate).

**Interrupt-Pfad:** wie Phase 2 — je Version eine Transaktion; Neustart setzt an `schema_version` fort; die Initialrevision wird idempotent nachgezogen.

**Rollback-Pfad:** kein automatischer Rückbau. Offene `pending`-Requests verfallen beim Rückstart auf einem v5-Code-Stand fachlich (sie werden dort nicht gelesen), bleiben aber als Daten erhalten; Rückweg = Sicherung samt WAL, alte Version isoliert starten, abgleichen. Einmal vergebene Decisions werden niemals nachträglich uminterpretiert.

**Probe:** Migration an einer Kopie proben, Neustart, dann read-only Diagnose aus Phase 2 (zeigt `schema_version: 6`); erst danach produktiv schalten.


### Separates Schutzregister (keine Gateway-Migration)

`REVOCATION_MIGRATIONS` ist ebenfalls in `src/bloodclaw/storage/migrations.py` geführt und hat eine eigene Versionsfolge; Version 1 enthält genau:

```sql
CREATE TABLE IF NOT EXISTS revocations (
    revocation_id  TEXT PRIMARY KEY,
    kind           TEXT NOT NULL,
    subject_kind   TEXT NOT NULL,
    subject_hash   TEXT NOT NULL,
    reason_code    TEXT NOT NULL,
    created_at     INTEGER NOT NULL,
    expires_at     INTEGER,
    UNIQUE (kind, subject_kind, subject_hash)
);
CREATE INDEX IF NOT EXISTS idx_revocations_created
    ON revocations (created_at);
```

Die Tabelle enthält bewusst keine Rohpfade, Handles, Grant-Texte oder Sekretwerte. Restore und Reconciliation berechnen für jeden Kandidaten denselben mit Length-Prefix gehashten Wert und fragen die live Schutzdatenbank ab. `memory_tombstones` in `gateway.sqlite` wird nicht angelegt; es gibt keine zweite Löschwahrheit. Die Schutzdatenbank ist von Backups ausgeschlossen. Fehlt sie beim Restore, ist nur ein isolierter Dry-Run ohne Apply zulässig.

## 8. Arbeitspakete

### AP-3.1 · Migration 6 und Storage-Zugriffsschicht

- **Voraussetzungen/Dateien:** Phase 2 DoD. Dateien: `src/bloodclaw/storage/migrations.py`, `src/bloodclaw/storage/worker.py`, `tests/component/test_storage.py`.
- **Klassen/Methoden:** `SCHEMA_VERSION = 6`; neue Storage-Methoden `insert_approval_request`, `get_approval_request`, `decide_approval` (transaktionaler CAS `pending`→terminal plus Decision-Insert in einer Transaktion), `list_pending_approvals`, `insert_otp_challenge`, `get_otp_challenge`, `consume_otp_challenge` (atomares Inkrement der Versuche und Konsumieren), `current_policy_revision`, `insert_policy_revision`; alle mit Principal-/Scope-Pflicht aus Phase 2.
- **Doku im selben Paket:** Migration 6 und das separate Schutzregister in `ARCHITECTURE.md` §3.4/§14.2.
- **Implementierungsreihenfolge:**
  1. Migration 6 exakt nach Abschnitt 7 ins Register.
  2. Storage-Methoden implementieren; `decide_approval` und `consume_otp_challenge` als einzelne Transaktionen mit CAS-Bedingungen.
  3. Version auf 6 erhöhen.
- **Produktive Verdrahtung (Eingang→Senke):** `ApprovalService`/`OtpService` (AP-3.3/AP-3.4) → Storage-Methoden → `gateway.sqlite`; jede Zeile trägt `principal_id`/`boot_id` aus Phase 2.
- **Fehlercodes/Sicherheitsgrenzen:** `approval_already_decided` bei CAS-Verletzung; `otp_already_consumed`; niemals Klartext-OTP-Codes oder vollständige Argumente persistieren (nur Hash plus Preview).
- **Tests (exakte Pfade, echte SQLite):** `tests/component/test_storage.py` NEU `test_migration_6_additive`, `test_decide_approval_cas_exactly_once` (zwei konkurrierende Decisions → genau eine erfolgreich), `test_consume_otp_atomic` (parallele Verifies → genau einer erfolgreich), `test_policy_revision_monotonic`.
- **Negativtests:** Decision auf nicht pendenten Request → Fehler und keine Zeile; OTP-Verify mit erschöpften Versuchen → `otp_attempts_exhausted` ohne Konsum.
- **Akzeptanzkriterien (messbar):** (a) Tests grün gegen echte SQLite. (b) CAS-Nachweise belegen Genau-einmal-Semantik unter Konkurrenz.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_storage.py -k "migration_6 or approval or otp or revision"` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] `bloodclaw gateway diagnose` gegen migrierte Kopie zeigt `schema_version: 6` (Prozessprotokoll) |

### AP-3.2 · Schema-gebundene Pfad-/Command-Prüfung (L2)

**Zusätzliche Abnahme** — Die wirksamen Namen aus Design §13 bis zur Ausführungsgrenze prüfen. [Vertrag S](coverage.md#s--sicherheits--und-integrationsgrenzen).

- **Voraussetzungen/Dateien:** AP-3.1. Dateien: `src/bloodclaw/tools/registry.py` (neu), `src/bloodclaw/tools/dispatcher.py`, `src/bloodclaw/tools/runtime_info.py` (Schema-Eintrag), `tests/component/test_tool_schema.py` (neu), `tests/component/test_dispatcher.py`.
- **Klassen/Methoden:** `ArgumentKind`, `ToolArgumentSpec`, `ToolSchema`, `ToolSchemaRegistry` (Abschnitt 6); Dispatcher-Schritte 2/4/5.
- **Doku im selben Paket:** PE-3-1 schema-gebundene Argumentrollen in `ARCHITECTURE.md` §3.8 und `DESIGN.md` §6.3.
- **Implementierungsreihenfolge:**
  1. `ToolSchemaRegistry` mit `require/validate_arguments/path_arguments/command_arguments` implementieren.
  2. Kanonische Schemata anlegen: `runtime_info` (keine Argumente, `side_effecting=False`); Schemata für die in Tests und am Worker verwendeten Tools `file_read`/`file_write` (Argument `path`: PATH, bei `file_write` zusätzlich `content`: TEXT) und `shell` (Argument `command`: COMMAND, `side_effecting=True`). Planungsentscheidung PE-3-1: Diese Schemata sind die verbindliche Bindung; weitere Tools erhalten ihr Schema in der Phase, die sie einführt.
  3. Dispatcher: Argumentnamen-Heuristik vollständig entfernen; stattdessen `schema_registry.require(call.name)` (bei `side_effecting` und fehlendem Schema → Deny `tool_schema_missing`), `validate_arguments`, dann `check_path` für jede PATH-Rolle und `check_command` für jede COMMAND-Rolle — unabhängig vom Argumentnamen.
- **Produktive Verdrahtung (Eingang→Senke):** Modell-ToolCall → `DispatcherToolRegistry`/`ToolDispatcher.dispatch` → Schema Registry → `policy/engine.py::check_path/check_command` → Deny oder Ausführung; der echte Eingang ist der Turn-Loop (AP-3.8), die Senke die Policy-Entscheidung vor jeder Ausführung.
- **Fehlercodes/Sicherheitsgrenzen:** `tool_schema_missing`, `invalid_argument`, `unknown_argument`, `path_deny:*`, `command_deny:*`; fail closed: seiteneffektbehaftete Tools ohne Schema-Eintrag werden nicht ausgeführt; Symlink-Auflösung bleibt in `check_path` (Bestand).
- **Tests (exakte Pfade):** `tests/component/test_tool_schema.py` NEU (Rollenauflösung, unbekannte/fehlende Argumente, fehlendes Schema); `tests/component/test_dispatcher.py` NEU `test_path_checked_regardless_of_argument_name` (Pfad in Argument `text` bei Schema-Rolle PATH → `path_deny`), `test_command_checked_regardless_of_argument_name` (Befehl in Argument `input` bei Rolle COMMAND → `command_deny`), `test_side_effecting_tool_without_schema_denied` (null Executions), `test_harmless_text_in_path_named_argument_now_typed` (TEXT-Rolle in einem `path`-Schlüssel wird nicht als Pfad geprüft — behebt Fehlpositive der Heuristik); BESTAND `test_path_deny_in_arguments`/`test_command_deny_in_arguments` auf Schema-Pfade migrieren und grün halten.
- **Negativtests:** Symlink-Ausbruch über ein PATH-Argument mit harmlos klingendem Namen → Deny; Inline-Interpreter in einem COMMAND-Argument unter beliebigem Schlüssel → `command_deny:inline_interpreter`.
- **Akzeptanzkriterien (messbar):** (a) `grep -n "key.lower()" src/bloodclaw/tools/dispatcher.py` liefert keine Heuristik-Reste. (b) Alle neuen Negativtests grün; null Ausführungen bei Deny (Handler-/Runtime-Zähler 0).
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_tool_schema.py tests/component/test_dispatcher.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] Turn über die produktive Kette (AP-3.8) mit getarntem Pfadargument: Deny vor Ausführung, Prozessprotokoll im PR |

### AP-3.3 · Persistente Approval-Deadlines und Revisionsprüfung (L1/L3)

- **Voraussetzungen/Dateien:** AP-3.1. Dateien: `src/bloodclaw/policy/approvals.py` (neu), `src/bloodclaw/storage/revocations.py` (neu), `src/bloodclaw/storage/migrations.py`, `src/bloodclaw/gateway/bootstrap.py`, `src/bloodclaw/tools/dispatcher.py`, `tests/component/test_approvals.py` (neu), `tests/component/test_revocations.py` (neu), `tests/component/test_dispatcher.py`.
- **Klassen/Methoden:** `ApprovalService` (Abschnitt 6) implementiert das Bestands-Protocol `ApprovalManager`; Dispatcher-Schritte 7 und 9.
- **Doku im selben Paket:** PE-3-2 Approval-Deadline/Revision sowie RevocationService/Pause-Entwertung in `ARCHITECTURE.md` §3.4/§14.2.
- **Implementierungsreihenfolge:**
  1. `ApprovalService.request` persistiert den Request (Argumente-Hash via SHA-256, Preview auf `preview_chars` gekürzt, `deadline_at = clock() + timeout_seconds`, `policy_revision = current_revision()`) und wartet auf `decide` über die gebundene Route; die Wartezeit ist über dieselbe injizierbare Uhr begrenzt — bei Überschreiten wird `status='timeout'` persistiert und `ApprovalResponse(TIMEOUT)` geliefert.
  2. `decide` prüft in einer Transaktion: Request existiert und `status='pending'`; `decided_at <= deadline_at` (sonst `approval_expired` und Status `expired`); übergebene `policy_revision == current_revision()` (sonst `approval_revision_mismatch`); Approver-Principal ist auf der Request-`route` autorisiert (sonst `approver_scope_denied`); erst dann Decision-Insert plus Status `granted`/`denied` (CAS, AP-3.1).
  3. Dispatcher: nach `GRANTED` unmittelbar vor Ausführung `current_revision()` erneut lesen und mit der Request-Revision vergleichen (Schritt 9); Abweichung → Deny. Planungsentscheidung PE-3-2: Der Bestandsfehlerstring `policy_changed_during_approval` und der neue Code `approval_revision_mismatch` werden auf denselben Prüfungspfad abgebildet (eine Wahrheit, zwei stabile Strings).
  4. `DenyAllApprovals` bleibt als sicherer Default für nicht verdrahtete Läufe erhalten.
  5. `GatewayBootstrap.start()` initialisiert `RevocationService` vor READY; bei vorhandenem Gateway-Bestand und fehlender Schutzdatenbank blockiert `revocation_store_missing`, nur eine nachweislich frische Installation darf die Datei neu anlegen. `ApprovalService.revoke` schreibt zuerst den kanonischen Widerruf (`kind='approval'`, `subject_kind='request'`, `subject_ref=request_id`) und setzt danach den lokalen Request per CAS auf `expired`; `on_pause(epoch)` widerruft alle pending Requests mit `reason_code='pause'`. `decide` und der Dispatcher kurz vor Ausführung rufen zusätzlich `RevocationService.assert_active` auf. Fehlende Schutzdatenbank oder Widerruf bedeuten Deny und null Ausführungen. Den Erstinstallationsstatus unter exklusivem Besitz vor jeder Erstellung von `gateway.sqlite` feststellen. Bei Neuinstallation zuerst das Schutzregister initialisieren. Beim Upgrade aus der Zeit vor dem Schutzregister niemals allein aufgrund der alten Schemaversion eine leere Schutzdatei erzeugen. Ohne separat belegten Ursprung und explizit geprüfte Migration bleibt der Altbestand gesperrt. Tests für unterbrochene Erstinstallation und fehlenden Schutzstand eines Restores ergänzen.
- **Produktive Verdrahtung (Eingang→Senke):** Dispatcher → `ApprovalService.request` → `approval_requests` (pending) → Approver-Route (injizierbar; konkrete Kanäle Phase 6) → `decide` → `approval_decisions` plus Status → Dispatcher prüft Revision erneut → Ausführung oder Deny. Unbeaufsichtigte Läufe (`unattended=True`) erreichen den Approval-Schritt niemals ausführend: `evaluate` lehnt bereits ab (Bestand), zusätzlich lehnt `ApprovalService.request` bei `unattended` mit `approval_route_unreachable` ab.
- **Fehlercodes/Sicherheitsgrenzen:** `approval_expired`, `approval_timeout`, `approval_revision_mismatch`, `approval_already_decided`, `approver_scope_denied`, `approval_route_unreachable`; Timeout = Ablehnung; keine Locks über die Approval-Wartezeit (AGENTS.md Regel 9 — die Wartezeit hält keine DB-Transaktion offen).
- **Tests (exakte Pfade, echte SQLite plus injizierte Uhr):** `tests/component/test_revocations.py` NEU `test_revocations_initialize_and_idempotent_record`, `test_subject_hash_scope_separation`, `test_missing_store_fails_closed`, `test_existing_gateway_missing_protection_blocks_start`, `test_fresh_install_initializes_protection`, `test_raw_subject_not_persisted`; `tests/component/test_approvals.py` NEU `test_pause_revokes_pending_approval_zero_executions`, `test_revoked_approval_cannot_be_decided`, `test_resume_does_not_reactivate_revocation`; außerdem NEU `test_deadline_enforced_with_injected_clock` (Uhr über `deadline_at` stellen vor `decide` → `approval_expired`, Status `expired`, keine Ausführung), `test_timeout_persisted_as_denial`, `test_revision_mismatch_rejected` (Revision nach Request erhöht → Deny), `test_decision_exactly_once` (zweite Decision → `approval_already_decided`), `test_approver_scope_denied` (fremder Principal auf der Route), `test_unattended_never_self_approves`; `tests/component/test_dispatcher.py` BESTAND `test_policy_change_during_approval_blocks_dispatch` und `test_approval_timeout_zero_executions` grün halten, NEU `test_expired_approval_zero_executions`.
- **Negativtests:** Entscheidung nach Frist mit sonst gültigem Approver → abgelehnt und persistiert; Decision mit alter Revision nach Profilwechsel → abgelehnt; Wiederverwendung einer gewährten Decision für einen zweiten Call → `approval_already_decided`/`consumed`.
- **Akzeptanzkriterien (messbar):** (a) Alle Approval-Tests grün. (b) Bei `full` plus `always_ask` ohne Antwort null Ausführungen (Bestandsabnahme, weiter grün). (c) Nach Freigabe geänderte Policy verhindert den Dispatch (Bestandsabnahme, weiter grün) — jetzt gegen die persistierte Revision.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_approvals.py tests/component/test_dispatcher.py -k "approval or revision"` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] Approval-Frontdoor: echter Dispatcher-Lauf mit injizierter Uhr und simulierter Route; Timeout und Revisionswechsel vor Ausführung nachgewiesen (Prozessprotokoll) |

### AP-3.4 · OTP-Gate (L4)

- **Voraussetzungen/Dateien:** AP-3.1. Dateien: `src/bloodclaw/policy/otp.py` (neu), `src/bloodclaw/policy/engine.py`, `src/bloodclaw/tools/dispatcher.py`, `tests/component/test_otp.py` (neu), `tests/component/test_policy.py`, `tests/component/test_dispatcher.py`.
- **Klassen/Methoden:** `OtpService` (Abschnitt 6); `PolicyResult.requires_otp`; `evaluate` setzt `requires_otp=True`, wenn das Tool in der injizierten `gated_actions`-Konfiguration steht; Dispatcher-Schritt 8.
- **Doku im selben Paket:** PE-3-3 `otp_unavailable` in `DESIGN.md` §13 `security` und `ARCHITECTURE.md` §3.7.
- **Implementierungsreihenfolge:**
  1. `OtpService.create_challenge` erzeugt einen 6-stelligen Code aus `secrets`, persistiert ausschließlich `code_hash` (SHA-256 über Code plus Challenge-ID plus Principal), `action_hash`, `expires_at = created_at + code_ttl_seconds`, `max_attempts`; der Klartextcode wird genau einmal an die gebundene Route übergeben (Rückgabewert an den Aufrufer, nie geloggt).
  2. `verify` prüft fail closed in einer Transaktion: unbekannt → `otp_unknown`; `now > expires_at` → `otp_expired`; `attempts >= max_attempts` → `otp_attempts_exhausted`; `consumed_at IS NOT NULL` → `otp_already_consumed`; Action/Action-Hash abweichend → `otp_action_mismatch`; Code-Hash abweichend → Inkrement `attempts` plus `otp_mismatch`; Erfolg → `consumed_at` setzen (atomar, AP-3.1).
  3. `evaluate` erweitern: `PolicyContext` erhält `gated_actions: tuple[str, ...]` (injiziert, Default leer); Treffer → `requires_otp=True` zusätzlich zur bisherigen Decision-Logik (OTP ersetzt keine Freigabe, es ist eine additive Schicht).
  4. Dispatcher: nach erfolgreicher Approval (oder bei nicht approval-pflichtigem, aber OTP-gesteuertem Aufruf) `otp_service.verify(...)` mit der aus dem Call-Kontext übergebenen Challenge-ID und dem Code; jeder `OtpError` → Deny mit stabilem Code, null Ausführungen.
- **Produktive Verdrahtung (Eingang→Senke):** Konfiguration `security.gated_actions` → `evaluate` (`requires_otp`) → Dispatcher → `OtpService.verify` → `otp_challenges` (Konsum) → Ausführung nur bei Erfolg; die Challenge-Erstellung liegt bei der interaktiven Route (spätere Phasen), in dieser Phase über die injizierbare Schnittstelle und den Integrationstest erreicht.
- **Fehlercodes/Sicherheitsgrenzen:** `otp_unknown`, `otp_expired`, `otp_attempts_exhausted`, `otp_already_consumed`, `otp_mismatch`, `otp_action_mismatch`; niemals Klartextcodes in Logs/DB/History; Rate-Limit durch `max_attempts`; fail closed bei fehlendem OTP-Service, obwohl `requires_otp` gesetzt ist (`otp_unavailable` — Planungsentscheidung PE-3-3).
- **Tests (exakte Pfade):** `tests/component/test_otp.py` NEU `test_verify_success_consumes`, `test_expired_rejected` (injizierte Uhr), `test_attempts_exhausted_after_max`, `test_reuse_rejected` (zweite Verify derselben Challenge), `test_action_mismatch_rejected`, `test_wrong_code_increments_attempts`, `test_code_never_persisted` (DB-Inspektion: keine Spalte/Zeile enthält den Klartextcode); `tests/component/test_policy.py` NEU `test_gated_action_requires_otp`; `tests/component/test_dispatcher.py` NEU `test_otp_required_and_missing_denied_zero_executions`, `test_otp_expired_zero_executions`.
- **Negativtests:** Abgelaufener Code, Wiederverwendung, falsche Action-Bindung, erschöpfte Versuche — jeweils null Ausführungen und stabiler Fehlercode; fehlender OTP-Service bei gated Action → `otp_unavailable` statt stiller Ausführung.
- **Akzeptanzkriterien (messbar):** (a) Alle OTP-Tests grün. (b) BUILD_PLAN-Abnahme „abgelaufenes OTP" an der Dispatcher-Grenze nachgewiesen (null Executions). (c) Die DB enthält keinen Klartextcode (Inspektions-Test).
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_otp.py tests/component/test_dispatcher.py -k otp` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] Approval-/OTP-Frontdoor: Dispatcher-Lauf mit abgelaufenem und mit gültigem Code; Beobachtung: null bzw. genau eine Ausführung (Prozessprotokoll) |

### AP-3.5 · Prompt-Injection- und Leak-Gates (L5)

- **Voraussetzungen/Dateien:** AP-3.2. Dateien: `src/bloodclaw/policy/injection.py` (neu), `src/bloodclaw/policy/leaks.py` (neu), `src/bloodclaw/tools/dispatcher.py`, `tests/component/test_injection_leaks.py` (neu), `tests/component/test_dispatcher.py`.
- **Klassen/Methoden:** `InjectionGuard`, `LeakDetector` (Abschnitt 6); Dispatcher-Schritte 6 und 12.
- **Doku im selben Paket:** Injection-/Leak-Gates und ihre Grenzen in `ARCHITECTURE.md` §3.7 und `DESIGN.md` §6.
- **Implementierungsreihenfolge:**
  1. `DEFAULT_INJECTION_PATTERNS` als dokumentierte deterministische Liste anlegen (Beispiele: Rollenwechsel-Muster wie „ignore previous instructions", eingebettete System-Prompt-Aufforderungen, Exfiltrationsaufforderungen mit Credential-Bezug); Muster werden als reguläre Ausdrücke mit stabilen `pattern_id`s geführt.
  2. `InjectionGuard.scan_model_output` liefert Findings; der Dispatcher erhält die auslösende Modellausgabe als Kontextparameter `model_output_context` am `dispatch` (aus `DispatcherToolRegistry` aus dem Turn gespeist, AP-3.8); bei Findings → Deny `injection_blocked:<pattern_id>` vor jeder Ausführung, Ereignis ohne Payload.
  3. `LeakDetector` mit deterministischen Credential-Mustern (API-Key-Formen, `BEGIN … PRIVATE KEY`, Token-Muster) und optionaler Hoch-Entropie-Heuristik (`high_entropy`, `sensitivity` 0.0–1.0); `redact` ersetzt Treffer durch `[REDACTED:<pattern_id>]`; bei unsicherer Redaktion Gesamterhalt verwerfen.
  4. Dispatcher-Schritt 12: Tool-Ergebnis und ausgehender Antworttext werden vor History/Rückgabe durch `leak_detector.redact` geführt; Findings erzeugen das Ereignis `leak_redacted` ohne Geheimnisinhalt.
- **Produktive Verdrahtung (Eingang→Senke):** Modellausgabe (Turn) → `InjectionGuard` → Deny oder Dispatch; Tool-Ergebnis/Antwort → `LeakDetector.redact` → History/Rückgabe an den Aufrufer (Senke: keine unredigierten Credential-Muster in History oder Ausgabe).
- **Fehlercodes/Sicherheitsgrenzen:** `injection_blocked:<pattern_id>`, `leak_redacted` (Ereigniscode); Gates ersetzen keine Herkunftsgrenze (untrusted bleibt untrusted); bei deaktiviertem Guard (Konfiguration) entfällt nur die Zusatzschicht, nie die Policy-Schichten.
- **Tests (exakte Pfade):** `tests/component/test_injection_leaks.py` NEU `test_injection_pattern_blocks_dispatch` (synthetisches Muster in Modellausgabe → null Executions), `test_clean_output_passes`, `test_leak_detector_redacts_deterministic_pattern` (synthetischer Marker in API-Key-Form wird redigiert), `test_leak_redacted_event_contains_no_secret`, `test_high_entropy_toggle`, `test_uncertain_redaction_drops_content`; `tests/component/test_dispatcher.py` NEU `test_injection_gate_zero_executions`, `test_result_redacted_before_history`.
- **Negativtests:** Injection-Muster in Tool-Argumenten statt Modellausgabe löst den Guard nicht aus (Grenze dokumentiert), aber die Schema-/Policy-Prüfungen greifen weiter; Leak-Muster sind in der History nach Redaktion nicht mehr auffindbar (Negativ-Suche).
- **Akzeptanzkriterien (messbar):** (a) Alle Gate-Tests grün. (b) Synthetischer Secret-Marker erscheint nach dem Dispatch-Pfad weder in History noch in der Rückgabe (Such-Test). (c) Injection-Block vor der ersten Ausführung (Runtime-Zähler 0).
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_injection_leaks.py tests/component/test_dispatcher.py -k "injection or leak"` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] Turn über die produktive Kette mit synthetischem Injection-Muster und synthetischem Leak-Marker: Block bzw. redigierte Ausgabe am echten Ausgang (Prozessprotokoll) |

### AP-3.6 · Receipts-Modul auslagern und Verhalten sichern (L6)

- **Voraussetzungen/Dateien:** AP-3.2. Dateien: `src/bloodclaw/policy/receipts.py` (neu), `src/bloodclaw/tools/dispatcher.py`, `tests/component/test_receipts.py` (neu), `tests/component/test_dispatcher.py`.
- **Klassen/Methoden:** `ReceiptIssuer` (Abschnitt 6); Dispatcher nutzt ihn in Schritt 11.
- **Doku im selben Paket:** ReceiptIssuer und Erfolgsgrenze in `ARCHITECTURE.md` §3.7.
- **Implementierungsreihenfolge:**
  1. `ReceiptIssuer` mit flüchtigem Key (`secrets.token_bytes(32)` je Instanz) und `issue(call, result) -> str | None` implementieren; Payload-Format exakt wie der Bestands-`_compute_receipt` (`call_id:name:success:result`), damit bestehende Receipt-Werte vergleichbar bleiben.
  2. Dispatcher: `_compute_receipt` und `_receipt_key` entfernen; `ReceiptIssuer` injizieren (Default: eigene Instanz); Aufruf nur im Erfolgszweig.
- **Produktive Verdrahtung (Eingang→Senke):** erfolgreiche Ausführung → `ReceiptIssuer.issue` → `DispatchRecord.receipt` → History; fehlgeschlagene/abgelehnte Aufrufe durchlaufen den Issue-Pfad nicht (Rückgabe `None` zusätzlich abgesichert).
- **Fehlercodes/Sicherheitsgrenzen:** kein Receipt für Fehler (Doppelabsicherung: Aufruferzweig plus `issue` prüft `success`); Key verlässt den Prozess nicht; Receipts sind kein Audit-Log und werden nicht persistiert.
- **Tests (exakte Pfade):** `tests/component/test_receipts.py` NEU `test_issue_only_on_success`, `test_receipt_verifiable_with_same_key` (HMAC-Nachrechnung), `test_key_not_exported` (kein Attribut gibt den Key preis), `test_failed_call_returns_none`; `tests/component/test_dispatcher.py` BESTAND `test_no_receipt_for_failed_call`/`test_receipt_for_successful_call` grün halten.
- **Negativtests:** Manipulierter Result-Text nach Receipt-Erstellung verifiziert nicht mehr gegen den Receipt (Negativ-HMAC); Receipt für denied Call existiert nicht in der History.
- **Akzeptanzkriterien (messbar):** (a) Bestehende Receipt-Tests unverändert grün. (b) `grep -n "_compute_receipt" src/bloodclaw/tools/dispatcher.py` ohne Treffer (Auslagerung vollzogen).
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_receipts.py tests/component/test_dispatcher.py -k receipt` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] „Nicht anwendbar" für die reine Modulverlagerung begründet; Verhaltensnachweis über die Dispatcher-Tests und die AP-3.8-Kette |

### AP-3.7 · Native OS-Trennung und Netzwerk default deny (L8)

- **Voraussetzungen/Dateien:** AP-3.1. Dateien: `src/bloodclaw/worker/protocol.py` (neu), `src/bloodclaw/worker/sandbox.py` (neu), `src/bloodclaw/worker/isolation.py`, `src/bloodclaw/policy/network.py` (neu), `tests/component/test_worker.py`, `tests/component/test_network.py` (neu), `tests/manual/sandbox_smoke.py` (neu).
- **Klassen/Methoden:** `WorkerCommand`, `WorkerRuntime` (Protocol), `SandboxBackend` (Protocol), `BubblewrapBackend`, `SandboxedWorkerRuntime`, `NetworkPolicy` (Abschnitt 6).
- **Doku im selben Paket:** PE-3-6 einschließlich ausdrücklicher Abweichung, Verfügbarkeitsrisiko und Fail-closed-Regel in `ARCHITECTURE.md` §3.6 und `DESIGN.md` §13.
- **Implementierungsreihenfolge:**
  1. `NetworkPolicy` implementieren: Default deny; `check_target` prüft alle aufgelösten IPs und blockiert private/Link-Local/Loopback/Metadaten-Bereiche (u. a. 169.254.169.254, 127.0.0.0/8, 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16, ::1, fc00::/7, fe80::/10), sofern nicht ausdrücklich erlaubt; `sandbox_args()` liefert `("--unshare-net",)` im Default.
  2. `BubblewrapBackend.build_argv` baut: `<bwrap> --unshare-user --unshare-pid --unshare-net --die-with-parent --bind <workspace> <workspace> --dev-bind /dev /dev --proc /proc --setenv PATH /usr/bin:/bin <minimale Env> -- <argv>`; nur der Workspace ist beschreibbar gebunden; `probe()` führt `<bwrap> --version` und einen True-Testlauf in der Sandbox aus; jeder Fehler → `WorkerError("isolation_unavailable")`.
  3. `SandboxedWorkerRuntime` implementiert `WorkerRuntime`: `probe()` beim Start Pflicht; `execute()` delegiert Prozessführung, Zeit-/Output-Limits und Prozessbaum-Abbruch an die Bestandsmechanik aus `worker/isolation.py` (dort als wiederverwendbare Funktion `run_limited_process(argv, config)` herauslösen — keine Dublette); `abort()` bricht den Prozessbaum ab.
  4. `worker/isolation.py`: `IsolatedWorker` bleibt als Bestands-API erhalten, delegiert aber intern an `run_limited_process`; Bestandstests bleiben grün.
- **Produktive Verdrahtung (Eingang→Senke):** Dispatcher-Schritt 10 → `WorkerRuntime.execute(WorkerCommand)` → `BubblewrapBackend.build_argv` → OS-Prozess in User-/PID-/Netz-Namespace → Ergebnis über die Bestandslimits zurück; fehlt `bwrap` oder schlägt `probe()` fehl → `isolation_unavailable` vor jeder Ausführung, niemals direkter Fallback.
- **Fehlercodes/Sicherheitsgrenzen:** `isolation_unavailable`, `network_denied`, `domain_not_allowed`, `private_target`, `metadata_target`; fail closed bei fehlender Isolation (BUILD_PLAN-Abnahme); Secrets erreichen die Worker-Env niemals (Bestand `build_minimal_env` bleibt verpflichtend).
- **Tests (exakte Pfade):** `tests/component/test_network.py` NEU `test_default_deny`, `test_private_and_metadata_blocked`, `test_allowlist_domain_allowed`, `test_dns_rebinding_all_ips_checked` (eine erlaubte, eine private IP → Deny); `tests/component/test_worker.py` NEU `test_bubblewrap_argv_contains_unshare_net` (injiziertes Fake-`bwrap`-Binary protokolliert argv), `test_probe_failure_blocks_execute_zero_processes` (Fake-Binary Exit 1 → `isolation_unavailable`, Prozesszähler 0), `test_workspace_only_writable_bind` (argv-Inspektion), BESTAND-Tests grün; ein echter Bubblewrap-Lauf wird als `tests/manual/sandbox_smoke.py` geführt (überspringt sauber mit offenem Nachweis, wenn `bwrap` fehlt — kein stiller Erfolg).
- **Negativtests:** Fehlendes `bwrap`-Binary → `isolation_unavailable` und null Prozessstarts; Netzwerk-Ziel mit gemischten DNS-Antworten → Deny; Secret-Env-Variable im WorkerCommand → Bestands-`secret_env_not_allowed`.
- **Akzeptanzkriterien (messbar):** (a) Alle Worker-/Netz-Tests grün. (b) BUILD_PLAN-Abnahme „fehlende Isolation" mit null Seiteneffekten nachgewiesen. (c) `tests/manual/sandbox_smoke.py` auf einem System mit `bwrap` einmal real ausgeführt und protokolliert; auf einem System ohne `bwrap` als blockierender offener Nachweis geführt.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_worker.py tests/component/test_network.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] Tool-Dispatcher-Grenze: Aufruf bei fehlender Isolation wird ohne Seiteneffekt abgelehnt; echter bwrap-Lauf aus `tests/manual/sandbox_smoke.py` protokolliert (Revision, Umgebung, Ergebnis) |

### AP-3.8 · Produktive Verdrahtung run_turn → Dispatcher → isolierter Worker (L7)

- **Voraussetzungen/Dateien:** AP-3.2–AP-3.7. Dateien: `src/bloodclaw/tools/dispatcher.py` (`DispatcherToolRegistry`), `src/bloodclaw/gateway/bootstrap.py` (Factory), `src/bloodclaw/core/turn.py` (Signatur- und Kontextänderung), `src/bloodclaw/tools/runtime_info.py`, `tests/component/test_turn.py`, `tests/component/test_dispatcher.py`, `tests/integration/test_turn_dispatch_worker.py` (neu), `tests/fixtures/traces_dispatcher/` (neu).
- **Klassen/Methoden:** `DispatcherToolRegistry` (Abschnitt 6); `ToolDispatcher.dispatch` mit `model_output_context`-Parameter; `GatewayBootstrap.build_turn_registry(...)`.
- **Doku im selben Paket:** PE-3-4/PE-3-5, die neuen Turn-Signaturen und das Dispatcher-Eval-Profil in `ARCHITECTURE.md` §3.8/§12.3.
- **Implementierungsreihenfolge:**
  1. `DispatcherToolRegistry` implementieren: `definitions()` liefert die über `dispatcher.visible_tools(...)` gefilterten Definitionen; `get(name)` liefert einen Adapter mit `call(arguments, *, call_id, model_output_context)`, der `ToolCall(call_id, name, arguments)` konstruiert und den vollständigen `dispatcher.dispatch(..., model_output_context=model_output_context)`-Pfad durchläuft.
  2. `core/turn.py` verbindlich umstellen: `ToolHandler.call(self, arguments: dict[str, object], *, call_id: str, model_output_context: str) -> object`; `_dispatch(call: ToolCall, registry: ToolRegistry, *, model_output_context: str) -> ToolResult`; Aufruf `handler.call(call.arguments, call_id=call.call_id, model_output_context=model_output_context)`. `run_turn` erzeugt den Kontext je Response/Call als kanonisches JSON mit `sort_keys=True`, `separators=(",", ":")` und `ensure_ascii=False` aus `response.text` sowie `call.name`/`call.call_id`/`call.arguments`; der Kontext ist flüchtig, wird nicht geloggt und ausschließlich dem Injection-Gate/Dispatcher übergeben. `RuntimeInfoHandler`, Test-Handler und alle weiteren Implementierungen erhalten dieselben required kwargs; keine optionale Kompatibilitätsvariante.
  3. `GatewayBootstrap.build_turn_registry(...)` verdrahtet Dispatcher plus SchemaRegistry plus WorkerRuntime plus ApprovalService plus OTP plus Guards aus der Konfiguration; Planungsentscheidung PE-3-5: Der Dispatcher-Pfad wird über ein eigenes Eval-Profil `tests/fixtures/traces_dispatcher/` abgedeckt; `bloodclaw eval run` bleibt im Default auf der einfachen Registry, die CI-Pflichtsuite bleibt unverändert.
- **Produktive Verdrahtung (Eingang→Senke):** `run_turn` (echter Loop) → `DispatcherToolRegistry` → `ToolDispatcher.dispatch` (Sichtbarkeit → Schema → Policy → Pfad/Command → Injection → Approval → OTP → Revision → Execution) → `SandboxedWorkerRuntime` → `BubblewrapBackend` → OS-Prozess; Rückkehr: Ergebnis → Leak-Redaktion → Receipt (nur Erfolg) → History → `ToolResult` an den Loop.
- **Fehlercodes/Sicherheitsgrenzen:** Alle Codes aus AP-3.2–AP-3.7 gelten in der Kette; Abbruch aus Phase 1 stoppt die Dispatch-Schleife; nur unfertige Aufrufe erhalten ein Abbruchergebnis (Bestandsregel aus `ARCHITECTURE.md` §3.8).
- **Tests (exakte Pfade):** `tests/integration/test_turn_dispatch_worker.py` NEU `test_turn_executes_tool_inside_sandbox` (ScriptedModel fordert `shell` mit erlaubtem Befehl; Fake-`bwrap` protokolliert den Aufruf; Erwartung: genau eine Sandbox-Ausführung, Receipt in der History, Tool-Result im Turn), `test_turn_denied_tool_never_reaches_worker` (verbotener Befehl → Runtime-Zähler 0), `test_turn_abort_stops_dispatch_chain` (Abbruch nach erstem Call → kein zweiter Worker-Start), `test_approval_timeout_in_chain_zero_executions`, `test_injection_in_model_output_blocks_chain`; `tests/component/test_dispatcher.py` und `test_turn.py` bleiben grün.
- **Negativtests:** Worker nicht verfügbar (`isolation_unavailable`) mitten in der Kette → kontrolliertes Tool-Ergebnis mit Fehlercode, kein Absturz des Loops, keine Wiederholung; Deny-Pfade erzeugen keine Receipts.
- **Akzeptanzkriterien (messbar):** (a) Alle Integrations-Tests grün. (b) Kette ohne Ausführungs-Bypass: Die Ausführung läuft nachweislich über `runtime.execute`; ein direkter `handler.call`-Ausführungspfad ist entfernt (Review-Nachweis im PR). (c) BUILD_PLAN-Abnahme „Mit echtem Worker … prüfen" für Symlink-Ausbruch, verbotene Interpreter, unerreichbaren Approver, abgelaufenes OTP und fehlende Isolation als Ketten-Nachweise geführt.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/integration/test_turn_dispatch_worker.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] Tool-Dispatcher-Grenze mit echtem Turn: erlaubter Aufruf läuft nachweislich in der Sandbox (Fake-bwrap-Protokoll), verbotener Aufruf erzeugt null Worker-Prozesse (Prozessprotokoll mit Revision) |

### AP-3.9 · Dokumentationsabgleich und Phasenabschluss

- **Voraussetzungen/Dateien:** AP-3.1–AP-3.8. Dateien: `ARCHITECTURE.md`, `DESIGN.md`, `COMMANDS.md` (nur Verweissebene); `BUILD_PLAN.md` und `first_build/README.md` bleiben unverändert.
- **Klassen/Methoden:** keine.
- **Doku im selben Paket:** Nur abschließender Link-/Konsistenzcheck; die semantischen Änderungen wurden bereits in AP-3.1–AP-3.8 synchronisiert.
- **Abschließende Konsistenzprüfung:** Die semantischen Doku-Änderungen wurden bereits in den jeweiligen Implementierungspaketen synchronisiert; dieser Schritt prüft sie nur noch vollständig.
  1. **PE-3-1:** `ARCHITECTURE.md` §3.8 Schritt 3 und `DESIGN.md` §6.3 um die schema-gebundene Argumentrollen-Prüfung ergänzen (ersetzt die namenbasierte Heuristik; Schemata werden je Tool in der einführenden Phase gebunden).
  2. **PE-3-2:** `ARCHITECTURE.md` §3.4 um persistente Approvals mit `deadline_at`, Revisionsbindung und Genau-einmal-Verbrauch ergänzen; die Fehlercodes `approval_expired`/`approval_revision_mismatch` und der Bestandsstring `policy_changed_during_approval` auf denselben Prüfungspfad dokumentieren.
  3. **PE-3-3:** `DESIGN.md` §13 `security` um das `otp_unavailable`-Verhalten ergänzen (fehlender OTP-Service bei gated Action lehnt ab).
  4. **PE-3-6 (dokumentierte Verhaltensänderung):** Gegenüber der `auto`-Priorität `Landlock → Firejail → Bubblewrap` in `ARCHITECTURE.md` §3.6 legt Phase 3 für Linux ausdrücklich Bubblewrap (`--unshare-user --unshare-pid --unshare-net`) als Grundisolation fest. Grund ist die höherpriore AGENTS-Anforderung einer getrennten OS-Umgebung; Landlock/Firejail werden nicht still als gleichwertige Alternative ausgewählt, sondern können nur als zusätzliche spätere Defense-in-Depth-Schicht dokumentiert werden. `ARCHITECTURE.md` §3.6 und `DESIGN.md` §13 müssen diese Abweichung samt Risiko synchronisieren. Risiko: Auf Hosts ohne funktionierendes Bubblewrap sind Tool-Aufrufe verfügbarkeitsseitig blockiert; das ist fail closed und kein stiller Rückfall auf einen schwächeren Sandbox-Modus. macOS Seatbelt und Kiri-Container folgen in ihren Phasen.
  5. **PE-3-4/PE-3-5:** `ARCHITECTURE.md` §12.3 um das optionale Dispatcher-Eval-Profil `tests/fixtures/traces_dispatcher/` ergänzen; die CI-Pflichtsuite bleibt unverändert.
  6. Fortschritt ausschließlich in dieser Checkliste und im PR-Nachweis führen; `BUILD_PLAN.md` bleibt unverändert.
- **Produktive Verdrahtung:** Doku im selben PR wie Code.
- **Fehlercodes/Sicherheitsgrenzen:** keine Abschwächung; PE-3-6 ist eine ausdrücklich zu dokumentierende Verhaltensänderung mit Verfügbarkeitsrisiko und fail-closed-Negativtest, keine stille Prioritätenänderung.
- **Tests (exakte Pfade):** `git diff --check`; `python3 .github/scripts/check.py "$(git branch --show-current)"`; Abschlusslauf gemäß Abschnitt 10.
- **Negativtests:** Check-Skript beanstandet tote Links.
- **Akzeptanzkriterien (messbar):** (a) PE-3-1–PE-3-6 synchron. (b) Abschlusslauf grün. (c) PR mit allen Boundary-Nachweisen.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `git diff --check && python3 .github/scripts/check.py "$(git branch --show-current)"` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] „Nicht anwendbar" für reine Dokuanteile begründet; Verhaltensnachweise aus AP-3.1–AP-3.8 referenzieren |

## 9. End-to-End-Abläufe

1. **Hauptpfad (erlaubter Tool-Aufruf in der Kette):** Turn-Eingang → `run_turn` → Modell antwortet mit Tool-Call → `DispatcherToolRegistry` → `dispatch`: Sichtbarkeit ok → Schema ok → `evaluate` ALLOW → Pfad-/Command-Prüfung ok → Injection-Gate sauber → kein Approval nötig → kein OTP → Revisionsprüfung ok → `SandboxedWorkerRuntime.execute` → `BubblewrapBackend` (bwrap-argv mit `--unshare-net`) → Prozess endet erfolgreich → Leak-Redaktion sauber → `ReceiptIssuer.issue` → History → `ToolResult(success=True)` an den Loop → Modell antwortet final → Turn-Ende.
2. **Fehlerpfad Approval-Timeout:** `evaluate` ASK → `ApprovalService.request` persistiert pending mit `deadline_at` → injizierte Uhr läuft über die Frist → Status `timeout` persistiert → `ApprovalResponse(TIMEOUT)` → Dispatcher Deny `approval_timeout` → null Ausführungen → Tool-Fehler an das Modell → Turn endet kontrolliert.
3. **Fehlerpfad Revisionswechsel:** Approval gewährt unter Revision N → Profilwechsel erhöht auf N+1 → Dispatcher-Schritt 9 vergleicht → Deny `approval_revision_mismatch` (Bestandsstring `policy_changed_during_approval` auf demselben Pfad) → null Ausführungen.
4. **Fehlerpfad OTP:** gated Action → Challenge abgelaufen/bereits konsumiert/falscher Code → `OtpError` → Deny mit stabilem Code → null Ausführungen; kein Klartextcode in DB/Logs.
5. **Fehlerpfad fehlende Isolation:** `probe()` schlägt fehl (bwrap fehlt/defekt) → `isolation_unavailable` vor der ersten Ausführung → kontrolliertes Tool-Ergebnis, kein Fallback auf ungesandboxte Ausführung, kein Receipt.
6. **Abbruch:** Nutzerabbruch aus Phase 1 während der Kette → Dispatch-Schleife stoppt; nur unfertige Aufrufe erhalten ein Abbruchergebnis; bereits laufende Worker werden über `abort()` im Prozessbaum beendet; späte Ergebnisse werden verworfen.
7. **Neustart:** Pending Approvals und unverbrauchte OTP-Challenges überleben in SQLite; nach Neustart gelten dieselben Deadlines/Revisionen (injizierte Uhr in Tests, Systemuhr produktiv); eine Decision ist auch nach Neustart genau einmal verbrauchbar (UNIQUE plus CAS).

## 10. High-Throughput-Teststrategie

- **Gebündelte Änderungen:** AP-3.2–AP-3.6 berühren `tools/dispatcher.py` gemeinsam; die Dispatcher-Änderungen werden in einem gebündelten Diff umgesetzt, bevor die Paketests laufen. Änderungen an `storage/migrations.py`/`storage/worker.py` (AP-3.1) werden vor den abhängigen Paketen gemergt (`first_build/README.md` §3).
- **Gezielte Paketprüfungen:** genau die Befehle aus den Fortschrittschecklisten; Approval-/OTP-/Revisions-Tests gegen echte SQLite; Uhr und Zufall injiziert (`clock`, OTP-Code-Generator in Tests deterministisch).
- **Abschlusslauf pro PR:** `uv sync --locked`, Ruff check/format, Typprüfer, `.venv/bin/pytest -m "not live" --ignore=tests/live` gesamt, `.venv/bin/bloodclaw eval run --suite tests/fixtures/traces`, plus `tests/integration/test_turn_dispatch_worker.py`; CI-Ergebnisse abwarten.
- **Echte SQLite-Nutzung:** Pflicht für alle Approval-/OTP-/Revisions-Tests (CAS-Konkurrenz real gegen eine Datei).
- **Injizierte Zeit/Zufall/Provider:** `clock: Callable[[], float]` für Deadlines/TTL; OTP-Code-Generator injizierbar; `bwrap_path` injizierbar (Fake-Binary protokolliert argv und simuliert Fehlverhalten); Prozessführung über die Bestandsmechanik mit echten Subprozessen in Tests, wo unkritisch (`/bin/echo`, `/bin/false`, `/bin/sleep`).

## 11. User-Boundary-Matrix

| Nutzeraktion | Äußerste Grenze | Umgebung/Viewport | Erwartung | Erforderlicher Beweis |
|---|---|---|---|---|
| Tool-Aufruf im Turn (erlaubt) | Tool-Dispatcher plus Worker (echte Kette) | Integrationstest mit Fake-bwrap, Linux | Genau eine Sandbox-Ausführung, Receipt nur bei Erfolg | `tests/integration/test_turn_dispatch_worker.py::test_turn_executes_tool_inside_sandbox` plus Prozessprotokoll |
| Verbotener Befehl/Symlink-Ausbruch | Dispatcher-Grenze | Integrationstest mit Fake-bwrap, Linux | Deny vor Ausführung, Runtime-Zähler 0 | `test_command_checked_regardless_of_argument_name`, Symlink-Negativtest aus AP-3.2 |
| Approval ohne Antwort bei `full`+`always_ask` | Approval-Frontdoor | Injizierte Uhr/Route | Null Ausführungen | Bestandstest weiter grün plus `test_expired_approval_zero_executions` |
| Approval-Timeout / Revisionswechsel | Approval-Frontdoor (persistiert) | Echte SQLite, injizierte Uhr | Timeout = Deny persistiert; Revisionsmismatch Deny | `tests/component/test_approvals.py` plus Boundary-Protokoll |
| Abgelaufenes/wiederverwendetes OTP | OTP-Gate | Injizierte Uhr | Deny, null Ausführungen, kein Klartext in DB | `tests/component/test_otp.py` plus Dispatcher-Fälle |
| Injection in Modellausgabe | Dispatcher vor Ausführung | Synthetische Muster | `injection_blocked`, null Ausführungen | `test_injection_gate_zero_executions` plus Ketten-Test |
| Leak in Tool-Ergebnis | Ausgabegrenze (History/Rückgabe) | Synthetischer Marker | Redigierte Ausgabe, kein Marker in History | `test_result_redacted_before_history` plus Such-Negativtest |
| Fehlende Isolation | Worker-Grenze | Fake-bwrap defekt/fehlt | `isolation_unavailable`, null Prozessstarts, kein Fallback | `test_probe_failure_blocks_execute_zero_processes` plus `tests/manual/sandbox_smoke.py` |
| Netzwerk-Ziel privat/Metadaten | NetworkPolicy | Injizierte DNS-Antworten | Deny vor Verbindungsaufbau | `tests/component/test_network.py` |

## 12. Definition of Done und sitzungsübergreifende Checkliste

**Pakete:**

- [ ] AP-3.1 Migration 6 und Storage-CAS-Methoden grün gegen echte SQLite.
- [ ] AP-3.2 Schema-gebundene Prüfung aktiv, Heuristik entfernt, Negativtests grün.
- [ ] AP-3.3 Persistente Approvals mit echten Deadlines und Revisionsprüfung; Genau-einmal-Nachweis.
- [ ] AP-3.4 OTP fail closed, ratenbegrenzt, single-use; kein Klartext persistiert.
- [ ] AP-3.5 Injection-/Leak-Gates im produktiven Pfad verdrahtet und negativ getestet.
- [ ] AP-3.6 `ReceiptIssuer` ausgelagert; Receipts ausschließlich bei Erfolg (Bestandstests grün).
- [ ] AP-3.7 Bubblewrap-Backend mit Probe, Netzwerk default deny, `isolation_unavailable` fail closed.
- [ ] AP-3.8 Kette `run_turn → Dispatcher → Worker` durchgehend produktiv verdrahtet (Integrationstests grün).
- [ ] AP-3.9 Doku-Abgleich PE-3-1–PE-3-6 synchron.

**Migrationen:** Migration 6 an einer Kopie mit Neustart geprobt (Protokoll im PR).

**Fixtures:** CI-Pflichtsuite unverändert; optionales Dispatcher-Profil `tests/fixtures/traces_dispatcher/` neu und in AP-3.9 dokumentiert.

**Doku:** `ARCHITECTURE.md` §3.4–§3.8/§12.3 und `DESIGN.md` §6/§13 synchronisiert; `BUILD_PLAN.md` bleibt unverändert.

**Offene Fremdnachweise:** CI-Gesamtlauf; echter Bubblewrap-Lauf aus `tests/manual/sandbox_smoke.py` auf einem System mit `bwrap` (andernfalls als blockierender offener Nachweis für die Betriebsfreigabe in Phase 16 geführt, nicht still übersprungen); konkrete Kanal-Approver-Routen folgen in Phase 6 (hier nur injizierbare Route).

## 13. Rollback, Dokumentationsabgleich und Handoff

**Rollback:** Schema-Rückweg gemäß Abschnitt 7 (Sicherung samt WAL, alte Version isoliert starten, kein automatischer Rückbau). Pending Approvals/OTP-Challenges bleiben als Daten erhalten und verfallen fachlich auf einem älteren Code-Stand, ohne nachträglich uminterpretiert zu werden. Code-Anteile ohne Schema-Wirkung (Injection-/Leak-Modul, Receipt-Auslagerung, Bridge) können einzeln per Revert zurückgenommen werden; dabei müssen alle Aufrufstellen gemeinsam migriert werden (keine Dubletten). Die Entfernung der Argumentnamen-Heuristik (AP-3.2) ist nur zusammen mit der Schema Registry rücknehmbar — ein Rückfall auf die Heuristik wäre ein Sicherheitsrückschritt und erfordert einen eigenen, ausdrücklich dokumentierten Auftrag.

**Dokumentationsabgleich:** verbindlich gemäß AP-3.9: `ARCHITECTURE.md` §3.4 (persistente Approvals), §3.5/§3.8 (Schema-Prüfung), §3.6 (PE-3-6 Bubblewrap-Verbindlichkeit), §3.7 (OTP/Injection/Leak/Receipts-Präzisierungen), §12.3 (Dispatcher-Eval-Profil), `DESIGN.md` §6 und §13 (`security`, `otp_unavailable`). `BUILD_PLAN.md` und `first_build/README.md` bleiben unverändert.

**Handoff (verpflichtend gemäß AGENTS.md Regel 20):** geänderte Dateien (Abschnitt 5), tatsächlich ausgeführte Befehle mit Ergebnissen (Fortschrittschecklisten), Verhalten (Schema-Prüfung, persistente Approvals, OTP, Gates, Sandbox-Kette), Risiken (Fake-bwrap-Nachweise ersetzen keinen echten Lauf — darum manuelles Smoke-Skript und offener Nachweis; PID-Namespace-Verhalten abhängig von Kernel-/bwrap-Version), Nebenwirkungen (jedes seiteneffektbehaftete Tool benötigt künftig ein Schema — neue Tools ohne Schema werden abgelehnt), Rollback-Pfad (oben), offene Punkte/Blocker (echter bwrap-Nachweis, Kanal-Routen in Phase 6, CI-Lauf). Keine „fertig"-Behauptung ohne Nachweise.

---

**Bewusste Planungsentscheidungen dieser Phase (mit Doku-Abgleich in AP-3.9):**

- **PE-3-1:** Argumentrollen (`path`/`command`/`text`/`number`/`boolean`) werden je Tool in einer kanonischen `ToolSchemaRegistry` gebunden; die Argumentnamen-Heuristik entfällt vollständig. Initiale Schemata: `runtime_info`, `file_read`, `file_write`, `shell`.
- **PE-3-2:** Persistente Approvals mit `deadline_at` und Revisionsbindung; der Bestandsfehlerstring `policy_changed_during_approval` und der neue Code `approval_revision_mismatch` werden auf denselben Prüfungspfad abgebildet (eine Wahrheit, zwei stabile Strings).
- **PE-3-3:** Fehlt der OTP-Service bei einer als gated konfigurierten Aktion, lehnt der Dispatch mit `otp_unavailable` ab (fail closed).
- **PE-3-4:** Das Bestands-`ToolHandler`-Protocol erhält einen optionalen Kontextparameter für die Modellausgabe; Bestands-Handler bleiben kompatibel.
- **PE-3-5:** Der Dispatcher-Pfad wird über ein eigenes Eval-Profil `tests/fixtures/traces_dispatcher/` abgedeckt; die CI-Pflichtsuite und das Default-Verhalten von `bloodclaw eval run` bleiben unverändert.
- **PE-3-6:** Bubblewrap (`--unshare-user --unshare-pid --unshare-net --die-with-parent`) ist ab Phase 3 das verbindliche Linux-Grundbackend. Dies weicht bewusst von der `auto`-Priorität in `ARCHITECTURE.md` §3.6 ab, weil AGENTS.md eine getrennte OS-Umgebung verlangt. Die Abweichung, ihr Verfügbarkeitsrisiko auf Hosts ohne Bubblewrap und das Verbot eines stillen Fallbacks auf Landlock/Firejail oder ungesandboxte Ausführung sind in `ARCHITECTURE.md` §3.6 und `DESIGN.md` §13 zu synchronisieren.
