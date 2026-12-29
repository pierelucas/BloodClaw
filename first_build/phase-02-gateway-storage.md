# Phase 2 · Gateway und persistenter Zustand (Migration 5)

## 1. Metadaten

| Feld | Wert |
|---|---|
| Phase | 2 · Gateway und persistenter Zustand |
| Ist-Status | Bestand vorhanden und komponentgetestet (PR #16): `config/loader.py`, `storage/worker.py` (SQLite v4), `gateway/bootstrap.py`, CLI `gateway init/status/pause/resume/diagnose`, 38 Komponententests. Die in Abschnitt 4 belegten Lücken werden geschlossen. |
| Voraussetzungen | Phase 1 abgeschlossen (Definition of Done erfüllt): `TurnResult.session_id` existiert und ist validiert — Voraussetzung für die Turn-/Message-Attribution in AP-2.3. Erwarteter Nachweis: `uv run --locked pytest -q -m "not live" tests/component/test_storage.py tests/component/test_gateway_bootstrap.py tests/component/test_config.py` grün. |
| Reservierte Migration | **Gateway-Migration 5** (verbindlich gemäß `first_build/README.md` §6): Principals, Session-/Turn-/Message-Metadaten, Queue, Boot-/Recovery-Zustand, Legacy-Pause-Migration. Vollständige DDL in Abschnitt 7. |
| Äußerste Produktionsgrenze | Echter CLI-Prozess `bloodclaw gateway status/diagnose/pause/resume` gegen eine reale `gateway.sqlite` im Datenverzeichnis; Neustart des Gateway-Prozesses; zweite Gateway-Generation am selben Datenroot. |

## 2. Ziel und Nicht-Ziele

**Messbarer Endzustand:**

1. `gateway.sqlite` steht auf Schema-Version 5 mit Principals, Session-/Turn-/Message-Metadaten (`seq`, `role`, `turn_id`, `parent_session_id`, `provenance`, `session_type`), begrenzten FIFO-Queues und Boot-/Recovery-Zustand; Upgrade von einem v4-Bestand mit Daten ist transaktional und unterbrechungssicher.
2. Pause ist kanonisch in `gateway_state`; ein legacy top-level `paused` aus `config.toml` wird genau einmal transaktional migriert und danach nie wieder als Live-Quelle gelesen.
3. `bloodclaw gateway diagnose` (und `status`) laufen rein lesend: kein Lockfile-Effekt, keine Migration, kein Schreibzugriff auf die Datenbank (SQLite `mode=ro` auf gesicherter Diagnosekopie).
4. Exklusiver Betrieb durch eine vom Betriebssystem gehaltene Sperre. Nur sicher noch nicht disponierte Arbeit darf nach einem Absturz erneut starten.
5. Vor jedem Storage-Zugriff sind Owner und Scope gegen die Principals-Tabelle geprüft; unbekannte oder widerrufene Principals lehnen fail closed ab.
6. Eingehende Nachrichten landen in einer begrenzten FIFO-Queue je Session; Überlauf wird sichtbar abgelehnt; die Sessionplanung ist fair (Round-Robin über Sessions mit wartenden Items, ein aktiver Turn je Session, separate Control-Lane).

**Nicht-Ziele:**

- Kein Gateway-Server/RPC (Zielstruktur `gateway/server.py`, `rpc.py` erst in späteren Phasen), keine Kanaladapter.
- Keine Policy-/Approval-/Worker-Themen (Phase 3), keine Secrets/Kosten/Provider (Phase 4).
- Keine automatische Rückmigration; kein Löschen von Bestandsdaten.
- Die unversionierten Module unter `src/bloodclaw/channels/`, `memory/`, `jobs/` usw. sind keine Baseline und werden nicht übernommen.

## 3. Verbindliche Quellen

- `AGENTS.md` · Muss-Anforderungen „Betrieb und Datenschutz" (Owner/Scope/Bereitschaft vor dem ersten Dispatch; Pause wirkt über Neustarts), „Workspace und Befehle", Arbeitsregeln 1 (Single Source of Truth), 3 (fail closed), 9 (keine Locks über Modell-/Netzaufrufe), 11–12 (Testtaxonomie, SQLite real), 16 (User-Boundary-Proof).
- `ARCHITECTURE.md` §3.1 (Trust Boundary, Principal je RPC-Verbindung), §4 „Agentenzuordnung, Zugriff und Warteschlangen" (Eingang, Pairing, **Nebenläufigkeit**: ein aktiver Turn je Session, Deduplizierung, begrenzte FIFO pro Session, Überlauf sichtbar ablehnen, faire Planung zwischen Sessions, separate priorisierte Steuerung für Stop/Widerruf/Freigabe), §14 „Deployment und Datenbesitz" (genau eine schreibende Gateway-Generation), §14.1 Punkte 2–5 (Dienst, Zustand, Pause/Shutdown, Diagnose rein lesend), §11.3 (Konfigurationslebenszyklus).
- `DESIGN.md` §13 Konfigurationsbereiche (`gateway`, `history`/`sessions`), §14 Akzeptanzkriterien „Einrichtung und Diagnose", „Dienstwechsel", „Queue".
- `COMMANDS.md` · `/stop`, `/pause`, `/queue`, `/health`, `/doctor` als spätere Oberflächen auf denselben Handlern; CLI `gateway …` bleibt Alias-fähig.
- `BUILD_PLAN.md` · Etappe 2 (Startreihenfolge, exklusiver Besitz, serielle SQLite-Zugriffe, Eigentümer/Agent vor jedem Zugriff, Deduplizierung vor Dispatch, begrenzte Warteschlange pro Session, faire Bedienung, Abnahme: doppelte Nachricht erzeugt genau einen Turn, Pause nach Neustart aktiv, zweite Generation abweisen, Migration unterbrechen), „Neue Erkenntnisse aus Etappe 2" (TOML-Sektionsreihenfolge; `schema_version` außerhalb der Migrationsliste; FTS5-Trigger).
- `first_build/README.md` §5 (Datenbesitz: Pause kanonisch in `gateway_state`, Legacy-Config nur einmalige Migration; `storage/worker.py` serialisiert SQLite-Zugriffe ab Phase 2; `storage/router.py` erweitert diesen Worker erst in Phase 9), §6 (Migrationsregister v5), §7 (Querschnittsentscheidungen „Review-Cursor: `messages.seq`"), §8 (Vorlagenaufbau).

## 4. Bestand und Lücken

**Vorhandene Dateien/Symbole (durch vollständiges Lesen verifiziert):**

- `src/bloodclaw/config/loader.py`: `ConfigError`, `StorageConfig(data_root, database_name="gateway.sqlite")`, `GatewayConfig(storage, paused=False, extra)`, `load_config(path, env)` (liest top-level `paused` aus TOML; Env-Override `BLOODCLAW_DATA_ROOT` nur lesend), `save_config(path, config)` (schreibt `paused = …` **vor** `[storage]`; atomar temp+fsync+rename).
- `src/bloodclaw/storage/worker.py`: `SCHEMA_VERSION = 4`, `StorageError`, `PauseState`, `SessionKey(account, channel, conversation, topic="")`, `IncomingMessage(message_id, session, sender, content)`, `_MIGRATIONS` v1–v4 (`gateway_state` KV; `sessions(account,channel,conversation,topic,created_at)`; `messages(message_id PK, account, channel, conversation, topic, sender, content, created_at)` + Index; `messages_fts` external content + drei Sync-Trigger), `Storage` mit `open/close/_migrate/schema_version/is_paused/set_paused/ensure_session/list_sessions/accept_message/get_message/search_messages/stats`.
- `src/bloodclaw/gateway/bootstrap.py`: `BootstrapError`, `Readiness(STARTING/READY/PAUSED/FAILED)`, `BootstrapResult`, `GatewayBootstrap` mit `start(env)` (Config → data_root → Lockfile `gateway.lock` via `os.open(O_CREAT|O_EXCL|O_WRONLY, 0o600)` mit PID-Inhalt → `Storage.open()` inkl. Migrationen → Readiness aus `storage.is_paused()`), `stop/pause/resume/is_paused/diagnose`.
- `src/bloodclaw/cli.py`: `_cmd_gateway_init/status/pause/resume/diagnose`; **`status` und `diagnose` rufen `bootstrap.start()` auf** und nehmen damit Lock + Migrationen in Anspruch.
- Tests: `tests/component/test_storage.py` (14 Tests, echte SQLite), `test_gateway_bootstrap.py` (12 Tests), `test_config.py`.

**Belegte Lücken:**

| # | Lücke | Belegstelle | Auswirkung |
|---|---|---|---|
| L1 | Keine Principals, keine Owner-/Scope-Prüfung | `storage/worker.py`: sämtliche Methoden ohne Principal-Kontext; `policy/engine.py::Principal` existiert, ist aber nicht mit dem Store verbunden. | „Eigentümer und Agent vor jedem Zugriff bestimmen" (BUILD_PLAN Etappe 2) ist nicht eingelöst; fremde Scopes wären lesbar. |
| L2 | Session-/Turn-/Message-Metadaten fehlen | `sessions` ohne `session_id`, `session_type`, `parent_session_id`, `provenance`; `messages` ohne `seq`, `role`, `turn_id`, `provenance`; keine `turns`-Tabelle. | Review-Cursor (`messages.seq`, `first_build/README.md` §7), Whole-Turn-Zuordnung und Session-Hierarchie (`/btw`, `/fork`) nicht abbildbar; Anknüpfung an `TurnResult.session_id` aus Phase 1 fehlt. |
| L3 | Keine Queue, keine faire Planung | Keine Queue-Tabelle, kein Scheduler; `accept_message` dedupliziert nur. | Begrenzte FIFO, Überlauf-Sichtbarkeit, Fairness und Control-Lane aus `ARCHITECTURE.md` §4 fehlen. |
| L4 | Pause als doppelte Wahrheit | `config/loader.py` liest/schreibt top-level `paused`; `gateway/bootstrap.py` nutzt für Readiness ausschließlich `storage.is_paused()`. Der Config-Wert ist derzeit wirkungslos, wird aber weiter geschrieben und könnte zur zweiten Live-Quelle werden. | Verstoß gegen Single Source of Truth; Legacy-Bestände mit `paused = true` sind unmigriert. |
| L5 | Diagnose mit Lock-/Migrationseiteneffekt | `cli.py::_cmd_gateway_status` und `_cmd_gateway_diagnose` rufen `bootstrap.start()`: Lockfile wird exklusiv angelegt, Migrationen laufen, WAL wird geschrieben. | „Rein lesende Diagnose" (`ARCHITECTURE.md` §14.1 Punkt 5) verletzt; eine Diagnose kann eine zweite Generation blockieren oder Schema still verändern. |
| L6 | Stale Lock ohne Boot-ID/PID-Liveness | `bootstrap.py`: Lockfile bleibt nach Crash liegen; jeder Neustart scheitert dauerhaft mit `already_running`; kein Boot-Zustand, kein Recovery. | Always-On-Wiederanlauf (`ARCHITECTURE.md` §14.1) nicht möglich; keine Unterscheidung lebender/toter Besitzer. |
| L7 | Kein Boot-/Recovery-Zustand | Keine `gateway_boots`-Historie, kein `recovery_pending`, keine Behandlung von bei Crash „running" stehen gebliebenen Queue-Items. | Recovery-Entscheidungen nicht nachvollziehbar; unklare Besitzverhältnisse nicht behandelbar. |

## 5. Datei- und Änderungstabelle

| Pfad | Aktion | Verantwortung |
|---|---|---|
| `src/bloodclaw/storage/worker.py` | MODIFY | `SCHEMA_VERSION = 5`; importiert ausschließlich das zentrale Register `MIGRATIONS` aus `storage/migrations.py`; Principal-Kontext und Owner-/Scope-Prüfung in allen Zugriffsmethoden; `seq`/`turn_id`-Vergabe transaktional; Queue-Persistenzmethoden; Boot-/Recovery-Methoden; `open_readonly()` für Diagnose. |
| `src/bloodclaw/storage/migrations.py` | ADD | Migrationsregister ausgelagert (Versionen 1–5 als Daten, inkl. v5-DDL aus Abschnitt 7); `storage/worker.py` importiert daraus. Planungsentscheidung PE-2-1 (Datei gehört zur Zielstruktur). |
| `src/bloodclaw/gateway/identity.py` | ADD | `PrincipalRegistry`: Anlegen/Lesen/Widerrufen von Principals gegen die Principals-Tabelle; Owner-Scope-Auflösung; gehört zur Zielstruktur. |
| `src/bloodclaw/gateway/queue.py` | ADD (AP-2.7) | `SessionScheduler` (faire Sessionplanung, begrenzte FIFO, Control-Lane) und `GatewayTurnRunner` (einziger produktiver Turn-Persistenz-Owner); importiert Pause-Control aus `core/turn.py`; gehört zur Zielstruktur. |
| `src/bloodclaw/core/turn.py` | MODIFY (AP-2.4, AP-2.7) | `PauseHook`/`TurnControlRegistry` in AP-2.4; geordneter `TurnEvent`-Stream und Tests erst in AP-2.7 zusammen mit seinem GatewayTurnRunner-Konsumenten. |
| `src/bloodclaw/gateway/bootstrap.py` | MODIFY | Boot-ID-Erzeugung und `gateway_boots`-Pflege; Exklusivität über Betriebssystemsperre; einmalige transaktionale Legacy-Pause-Migration; Recovery-Schritt vor Readiness; `diagnose_readonly()` ohne Lock/Migration. |
| `src/bloodclaw/config/loader.py` | MODIFY | `paused` als deprecated lesen (nur für die einmalige Migration); `save_config` schreibt `paused` nicht mehr; neuer stabiler Fehler `legacy_pause_conflict`. |
| `src/bloodclaw/cli.py` | MODIFY | `gateway status`/`diagnose` auf rein lesenden Pfad umstellen; Ausgabe um Boot-/Recovery-/Queue-Sicht erweitert; `pause`/`resume` über den exklusiven Besitzer; `claim-legacy` in AP-2.6 und fixture-root-begrenztes `message --fixture` in AP-2.8. |
| `tests/component/test_storage.py` | MODIFY | Migration-5-Tests (Upgrade ab v4 mit Daten, Interrupt, Idempotenz), Principal-/Scope-Tests, seq/turn_id-Tests, Queue-Persistenz. |
| `tests/component/test_gateway_bootstrap.py` | MODIFY | Konkurrenz- und Crash-Tests, Boot-Historie, Recovery, Legacy-Pause-Migration, Read-only-Diagnose-Nachweise. |
| `tests/component/test_config.py` | MODIFY | `paused`-Deprecation, `save_config` ohne `paused`, `legacy_pause_conflict`. |
| `tests/component/test_gateway_identity.py` | ADD | Principal-Anlage, Duplikat, Widerruf, Scope-Mismatch und Mapping zum Policy-Principal. |
| `tests/component/test_gateway_queue.py` | ADD | Scheduler-Fairness, FIFO-Grenze, Überlauf, Control-Lane, ein aktiver Turn je Session, Pause-Abbruch (echte SQLite). |
| `tests/component/test_turn.py` | MODIFY (AP-2.4, AP-2.7) | Pause-Control mit synthetischem registriertem Turn in AP-2.4; TurnEvent-Reihenfolge erst mit dem Runner in AP-2.7. |
| `tests/component/test_cli_gateway.py` | ADD (AP-2.2), MODIFY (AP-2.6, AP-2.8) | Explizite Initialisierung; später Claim- und Fixture-Message-CLI-Grenzen. |
| `tests/integration/test_turn_persistence.py` | ADD (AP-2.3A), MODIFY (AP-2.3B/AP-2.8) | Zuerst Storage/Loop-Integration ohne Runner; später echter Turn über `GatewayTurnRunner` mit User/Assistant/Tool-Paaren, gemeinsamer `turn_id` und monotoner `seq`. |
| `tests/integration/test_gateway_diagnose_readonly.py` | ADD | Integrations-Nachweis: Diagnose verändert weder Lockfile noch DB/WAL/Schema-Version; Transition-Pending und alle Storage-Zähler eingeschlossen. |
| `tests/integration/test_gateway_message.py` | ADD (AP-2.8) | Echte Fixture-Message-Prozesse, Neustart/read-only-Zähler, Dedup ohne erneute Ausführung, Fixture-Root- und Scope-Negativfälle. |

| `ARCHITECTURE.md`, `DESIGN.md`, `COMMANDS.md` | MODIFY | Nur die in den jeweiligen APs benannten Präzisierungen; `BUILD_PLAN.md` und `first_build/README.md` bleiben unverändert. |

## 6. Datenmodelle und Schnittstellen

```python
# storage/worker.py (MODIFY) — neue/erweiterte Typen

class StorageError(RuntimeError):
    """Stabile Codes u. a.: not_open, already_open, unknown_principal,
    scope_denied, principal_revoked, queue_full, duplicate_message,
    invalid_session, recovery_required, read_only."""

@dataclass(frozen=True)
class PrincipalRef:
    principal_id: str
    subject: str
    role: str                 # owner|admin|agent|channel
    channel: str
    owner_scope: str

@dataclass(frozen=True)
class SessionKey:
    account: str
    channel: str
    conversation: str
    topic: str = ""

@dataclass(frozen=True)
class SessionRecord:
    session_id: str
    key: SessionKey
    session_type: str         # primary|side|fork
    parent_session_id: str | None
    provenance: str           # owner|agent|untrusted|system
    owner_principal: str
    created_at: int
    updated_at: int

@dataclass(frozen=True)
class IncomingMessage:
    message_id: str
    session: SessionKey
    sender: str
    content: str
    role: str = "user"        # user|assistant|tool|system
    provenance: str = "untrusted"
    turn_id: str | None = None

@dataclass(frozen=True)
class QueueItem:
    queue_id: str
    session_id: str
    message_id: str
    lane: str                 # normal|control
    state: str                # queued|running|done|failed|discarded
    enqueued_at: int

class Storage:
    """Bis Phase 9 eine serielle SQLite-Connection mit kurzen Immediate-
    Unit-of-Work-Transaktionen; kein Lock ueber Modell-, Netzwerk- oder
    Approval-Aufrufe. run_serial/connection sind erst Phase-9-Router-Ziele
    und werden in AP-2.3A nicht als vorhandene Methoden ausgegeben."""
    def open(self) -> None: ...            # startet Worker; Connection + Migration dort
    # Nur Phase-9-Zielvertrag; in AP-2.3A nicht implementieren oder aufrufen.
    def run_serial(self, fn: Callable[[], T]) -> T:
        """Reentrant auf dem Worker direkt, sonst Job an denselben Worker.
        Ergebnis oder Exception wird an den Aufrufer zurueckgegeben."""
    def close(self) -> None: ...           # Close-Job auf dem Worker, danach join
    def connection(self) -> sqlite3.Connection:
        """Nur im eigenen Worker-Thread; sonst StorageError('connection_thread_affine').
        Ab Phase 9 für StorageRouter/ControlPlaneStore, niemals threadübergreifend."""
    def open_readonly(self) -> None: ...   # NEU: sqlite3 URI mode=ro; kein _migrate;
                                           # schema_version < 5 -> StorageError("recovery_required")
                                           # bzw. Diagnose-Sicht "migration_pending"
    def require_principal(self, principal_id: str) -> PrincipalRef: ...
    def ensure_session(self, session: SessionKey, principal: PrincipalRef,
                       created_at: int = 0, session_type: str = "primary",
                       parent_session_id: str | None = None,
                       provenance: str = "owner") -> SessionRecord: ...
    def accept_message(self, message: IncomingMessage, principal: PrincipalRef,
                       created_at: int = 0) -> tuple[bool, int]: ...
        # Rückgabe: (neu_akzeptiert, seq); seq aus gateway_state-Zähler
        # 'next_message_seq' in DERSELBEN Transaktion wie der INSERT.
    def begin_turn(self, session_id: str, principal: PrincipalRef,
                   boot_id: str | None, started_at: int, *,
                   message_id: str) -> str: ...   # turn_id + exactly one bound user row
    def finish_turn(self, turn_id: str, principal: PrincipalRef, state: str,
                    ended_at: int, error_code: str | None = None) -> None: ...
    # Nur Persistenzprimitive fuer SessionScheduler; kein zweiter Dispatch-Eingang.
    def insert_queue_item(self, item_session_id: str, message_id: str, lane: str,
                          principal: PrincipalRef, enqueued_at: int,
                          max_depth: int) -> QueueItem: ...
    def next_queue_item(self, session_id: str, lane: str) -> QueueItem | None: ...
    def set_queue_item_state(self, queue_id: str, state: str,
                             boot_id: str | None = None,
                             error_code: str | None = None) -> None: ...
    def record_turn(self, turn_id: str, session_id: str,
                    messages: tuple[IncomingMessage, ...],
                    principal: PrincipalRef, *, state: str | None = None,
                    ended_at: int | None = None,
                    error_code: str | None = None,
                    queue_id: str | None = None,
                    created_at: int | None = None) -> None:
        """EIN transaktionaler Schreibpfad fuer Messages plus optionalen CAS-
        Abschluss; queue_id wird erst in AP-2.7 in derselben Transaktion genutzt.
        Nichtterminale Messages benötigen created_at; terminale nutzen standardmäßig
        ended_at als Message-Zeitstempel."""
    def register_boot(self, boot_id: str, pid: int, started_at: int) -> None: ...
    def finish_boot(self, boot_id: str, ended_at: int, clean: bool) -> None: ...
    def last_boot(self) -> dict | None: ...
    def recover_incomplete(self, dead_boot_ids: set[str]) -> int: ...
        # running -> queued nur bei totem Boot und dispatch_started=0
        # Rückgabe: Anzahl requeuter Items; unklare Besitzer bleiben unangetastet.
```

```python
# gateway/identity.py (ADD)

class IdentityError(RuntimeError):
    """Stabile Codes: unknown_principal, principal_revoked, scope_denied,
    duplicate_principal, invalid_principal, invalid_owner_scope,
    ambiguous_principal, uninitialized."""

class PrincipalRegistry:
    def __init__(self, storage: Storage) -> None: ...
    @staticmethod
    def make_owner_scope(owner: str, agent: str) -> str:
        """Kanonisch: 'v1:' + json.dumps([owner, agent], ensure_ascii=False,
        separators=(',', ':')). Beide Werte weder leer noch gepaddet, keine
        Unicode-Kategorien Cc/Cf/Cs/Co/Cn, je maximal 128 Zeichen. Niemals
        owner + ':' + agent verketten."""
    @staticmethod
    def validate_owner_scope(value: str) -> tuple[str, str]:
        """Prefix und JSON-Array aus genau zwei nicht leeren Strings prüfen;
        sonst IdentityError('invalid_owner_scope'). ensure_owner ruft dies vor
        jedem INSERT auf; alle späteren Komponenten verwenden make_owner_scope."""
    @staticmethod
    def to_policy_principal(ref: PrincipalRef) -> policy.engine.Principal:
        """Nur Projektion: Principal(subject=ref.subject, role=ref.role,
        channel=ref.channel). principal_id/owner_scope bleiben im vertrauens-
        wuerdigen Gateway-Kontext; nie Identitaet aus Policy.Principal rekonstruieren."""
    def ensure_owner(self, subject: str, channel: str,
                     owner_scope: str, created_at: int) -> PrincipalRef: ...
    def initialize_local_owner(self, uid: int, created_at: int, *,
                               agent: str = "local", channel: str = "cli") -> PrincipalRef: ...
        # Einziger Creation-Pfad, nur unter explizitem gateway init + Lock.
    def resolve_local_owner(self, uid: int, *, agent: str = "local",
                            channel: str = "cli") -> PrincipalRef: ...
        # Lookup-only; leere Owner-Registry -> uninitialized, niemals INSERT.
    def get(self, principal_id: str) -> PrincipalRef: ...   # fail closed
    def revoke(self, principal_id: str, revoked_at: int) -> None: ...
    def authorize_scope(self, principal: PrincipalRef,
                        session: SessionRecord) -> None: ...
        # wirft IdentityError("scope_denied"), wenn principal.owner_scope nicht
        # zur Session passt; Grundlage für JEDE Storage-Operation.
```

```python
# core/turn.py (MODIFY, AP-2.4)

class PauseHook(Protocol):
    def on_pause(self, epoch: int) -> None: ...

class TurnControlRegistry:
    def register(self, turn_id: str, abort_event: asyncio.Event) -> None: ...
    def unregister(self, turn_id: str) -> None: ...
    def abort_all(self) -> int: ...  # loop.call_soon_threadsafe(event.set) je aktivem Turn

# core/turn.py (MODIFY, AP-2.7: Produzent und TurnResult-Feld)

@dataclass(frozen=True)
class TurnEvent:
    role: str                       # user|assistant|tool
    content: str | None = None
    call: ToolCall | None = None    # assistant tool-call event
    result: ToolResult | None = None # tool result immediately after its call

# TurnResult.events: tuple[TurnEvent, ...] = ()
# Reihenfolge: initiale User-Message, dann Assistant-Text/Calls und Tool-Results
# in tatsächlicher Model-Reihenfolge. Bestehende TurnResult-Felder, ModelAdapter-
# Payload und Phase-1-Eval-Erwartungen bleiben unverändert.

# gateway/queue.py (ADD, AP-2.7)

from bloodclaw.core.turn import TurnControlRegistry

class QueueFullError(RuntimeError):
    """Stabiler Code queue_full; sichtbare Ablehnung ohne Verdrängung."""

class GatewayTurnRunner:
    """Einziger Owner fuer begin_turn -> run_turn -> record_turn -> finish_turn."""
    def __init__(self, storage: Storage, controls: TurnControlRegistry) -> None: ...
    async def run(self, turn_input: TurnInput, principal: PrincipalRef,
                  boot_id: str, model: ModelAdapter, registry: ToolRegistry,
                  clock: Clock) -> TurnResult: ...

class SessionScheduler:
    """Faire Planung: Round-Robin über Sessions mit wartenden Normal-Items;
    Control-Lane (stop/pause/approval) wird strikt bevorzugt;
    höchstens ein running Item je Session."""
    def __init__(self, storage: Storage, *, max_depth_per_session: int = 32) -> None: ...
    def submit(self, session_id: str, message: IncomingMessage, lane: str,
               principal: PrincipalRef, enqueued_at: int) -> QueueItem | None: ...  # None bei Duplikat
    # submit/next_action/complete sind die einzigen oeffentlichen Queue-Eingaenge.
    def next_action(self, active_session_ids: set[str]) -> QueueItem | None: ...
    def complete(self, queue_id: str, state: str, error_code: str | None = None) -> None: ...
    def pending_count(self, session_id: str) -> int: ...
```

```python
# gateway/bootstrap.py (MODIFY) — neue Methoden

class GatewayBootstrap:
    def start(self, env: dict[str, str] | None = None) -> BootstrapResult: ...
        # Identity nur auflösen; leere Owner-Registry -> uninitialized ohne INSERT.
    def initialize(self, env: dict[str, str] | None = None) -> BootstrapResult: ...
        # Einziger Pfad für die explizite lokale Ersteinrichtung des Owners.
        # neue Reihenfolge: Config -> data_root -> Betriebssystemsperre mit Boot-ID
        # -> Storage.open() (Migrationen) -> exakte Identity -> Legacy-Pause-Migration
        # (einmalig, transaktional) -> register_boot -> Recovery (recover_incomplete für
        # nachweislich tote Vorgänger-Boots) -> Readiness.
    def diagnose_readonly(self) -> dict[str, object]: ...
        # OHNE Lock, OHNE Migration: Storage.open_readonly(); liefert
        # schema_version, Transition-Status, paused, Messages/Turns/Seq-Zähler,
        # Boot-Historie, Queue-Tiefen, recovery_pending; fehlende DB:
        # "uninitialized", fehlender/pending Marker: "transition_pending".
    @property
    def boot_id(self) -> str | None: ...
```

**Fehlercodes (stabil, englisch):** bestehend `already_running`, `not_started`, `not_open`, `already_open`; neu `unknown_principal`, `scope_denied`, `principal_revoked`, `duplicate_principal`, `invalid_principal`, `invalid_owner_scope`, `ambiguous_principal`, `uninitialized`, `invalid_limit`, `duplicate_message`, `duplicate_session`, `duplicate_turn`, `invalid_message`, `invalid_session`, `invalid_turn`, `invalid_turn_state`, `turn_active`, `turn_state_conflict`, `sequence_conflict`, `transaction_failed`, `transition_conflict`, `invalid_query`, `invalid_fixture`, `gateway_paused`, `boot_lost`, `outcome_unknown`, `queue_full`, `recovery_required`, `read_only`, `legacy_pause_conflict`, `pause_state_conflict`, `stale_lock_recovered` (Diagnose-Ereignis, kein Fehler). Neue Codes werden erst mit ihrem implementierenden Paket verwendet und in `ARCHITECTURE.md`/`DESIGN.md` synchronisiert. `migration_pending`, `transition_pending` und `corrupt` sind Diagnose-Status, keine Exceptions; `boot_lost` und `outcome_unknown` sind stabile persistierte Recovery-Outcomes.

**Validierungsregeln:** `session_type ∈ {primary, side, fork}`; `provenance ∈ {owner, agent, untrusted, system}`; `role ∈ {user, assistant, tool, system}`; `lane ∈ {normal, control}`; `max_depth_per_session` 1–1024 (Default 32, Konfiguration `gateway.queue.max_depth` — Planungsentscheidung PE-2-2 mit Doku-Abgleich in `DESIGN.md` §13); `owner_scope` wird ausschließlich über `PrincipalRegistry.make_owner_scope(owner, agent)` erzeugt und vor dem INSERT mit `validate_owner_scope` geprüft; Doppelpunkt-Verkettungen sind unzulässig (`invalid_owner_scope`).

## 7. SQLite-Schema und Migration

**Migration 5 (verbindlich, reserviert).** Sie wird als fünfter Eintrag im Migrationsregister hinterlegt (`storage/migrations.py`, importiert von `storage/worker.py`); `SCHEMA_VERSION` steigt auf 5. Ab Phase 2 gilt registerweit dieselbe Mechanik: `apply_migrations(conn, scripts)` steht in `storage/migrations.py`; `worker.py` importiert sie. Pro Version führt ein einziges `executescript` nacheinander `BEGIN IMMEDIATE`, die DDL und `UPDATE schema_version SET version=<n>` sowie `COMMIT` aus. `executescript` wird nicht mehr in einen äußeren `with conn:`-Block eingeschlossen. Bei Exception folgt `rollback()` und `MigrationError("migration_failed:<n>")`; `worker.py` übersetzt dies in `StorageError` mit demselben stabilen Code. Register-Einträge enthalten keine eigenen top-level Transaktionskontrollen. Damit sind DDL und Versionsbuchung atomar; ein Interrupt hinterlässt genau die letzte committed Version. Dieselbe Funktion wird ab Phase 9 für `MIGRATIONS_CRON` und `MIGRATIONS_SOP` verwendet.

```sql
-- Migration 5: Principals, Session-/Turn-/Message-Metadaten, Queue,
-- Boot-/Recovery-Zustand, Legacy-Pause-Marker.

-- (a) Principals
CREATE TABLE IF NOT EXISTS principals (
    principal_id  TEXT PRIMARY KEY,
    subject       TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('owner','admin','agent','channel')),
    channel       TEXT NOT NULL DEFAULT 'cli',
    owner_scope   TEXT NOT NULL,
    created_at    INTEGER NOT NULL,
    revoked_at    INTEGER
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_principals_subject_scope
    ON principals (subject, owner_scope, channel);

-- (b) Session-Metadaten (additiv am Bestands-Tabellenkopf)
ALTER TABLE sessions ADD COLUMN session_id TEXT;
ALTER TABLE sessions ADD COLUMN session_type TEXT NOT NULL DEFAULT 'primary';
ALTER TABLE sessions ADD COLUMN parent_session_id TEXT;
ALTER TABLE sessions ADD COLUMN provenance TEXT NOT NULL DEFAULT 'untrusted';
ALTER TABLE sessions ADD COLUMN owner_principal TEXT;
ALTER TABLE sessions ADD COLUMN updated_at INTEGER NOT NULL DEFAULT 0;

-- Backfill: deterministische session_id für Bestandszeilen
UPDATE sessions
   SET session_id = 'legacy-' || hex(account) || '-' || hex(channel) || '-' ||
                       hex(conversation) || '-' || hex(topic)
 WHERE session_id IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS idx_sessions_session_id ON sessions (session_id);

-- (c) Message-Metadaten
ALTER TABLE messages ADD COLUMN session_id TEXT;
ALTER TABLE messages ADD COLUMN seq INTEGER;
ALTER TABLE messages ADD COLUMN role TEXT NOT NULL DEFAULT 'user';
ALTER TABLE messages ADD COLUMN turn_id TEXT;
ALTER TABLE messages ADD COLUMN provenance TEXT NOT NULL DEFAULT 'untrusted';

-- Backfill: session_id über den Bestands-Vierling, seq global monoton ab rowid
UPDATE messages
   SET session_id = (SELECT s.session_id FROM sessions s
                      WHERE s.account = messages.account
                        AND s.channel = messages.channel
                        AND s.conversation = messages.conversation
                        AND s.topic = messages.topic)
 WHERE session_id IS NULL;
UPDATE messages SET seq = rowid WHERE seq IS NULL;
CREATE INDEX IF NOT EXISTS idx_messages_session_seq ON messages (session_id, seq);
CREATE INDEX IF NOT EXISTS idx_messages_turn ON messages (turn_id);

-- Seq-Zähler initialisieren (gateway_state ist Bestand ab v1)
INSERT INTO gateway_state (key, value)
SELECT 'next_message_seq', CAST(COALESCE(MAX(seq), 0) + 1 AS TEXT) FROM messages WHERE true
ON CONFLICT(key) DO UPDATE SET value = CAST(max(CAST(gateway_state.value AS INTEGER), CAST(excluded.value AS INTEGER)) AS TEXT);

-- (d) Turns
CREATE TABLE IF NOT EXISTS turns (
    turn_id     TEXT PRIMARY KEY,
    session_id  TEXT NOT NULL,
    seq         INTEGER NOT NULL,
    state       TEXT NOT NULL DEFAULT 'open',   -- open|completed|aborted|failed
    started_at  INTEGER NOT NULL,
    ended_at    INTEGER,
    error_code  TEXT,
    boot_id     TEXT
);
CREATE INDEX IF NOT EXISTS idx_turns_session ON turns (session_id, seq);

-- (e) Begrenzte FIFO-Queues
CREATE TABLE IF NOT EXISTS queue_items (
    queue_id     TEXT PRIMARY KEY,
    dispatch_started INTEGER NOT NULL DEFAULT 0 CHECK(dispatch_started IN (0,1)),
    session_id   TEXT NOT NULL,
    message_id   TEXT NOT NULL,
    lane         TEXT NOT NULL DEFAULT 'normal',  -- normal|control
    state        TEXT NOT NULL DEFAULT 'queued',  -- queued|running|done|failed|discarded
    enqueued_at  INTEGER NOT NULL,
    started_at   INTEGER,
    finished_at  INTEGER,
    boot_id      TEXT,
    error_code   TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_queue_input ON queue_items (session_id, message_id);
CREATE INDEX IF NOT EXISTS idx_queue_session_state
    ON queue_items (session_id, state, enqueued_at);
CREATE INDEX IF NOT EXISTS idx_queue_lane
    ON queue_items (lane, state, enqueued_at);

-- (f) Boot-/Recovery-Zustand
CREATE TABLE IF NOT EXISTS gateway_boots (
    boot_id         TEXT PRIMARY KEY,
    pid             INTEGER NOT NULL,
    started_at      INTEGER NOT NULL,
    ended_at        INTEGER,
    clean_shutdown  INTEGER NOT NULL DEFAULT 0
);

-- (g) Legacy-Pause-Marker und Recovery-Flag (gateway_state, Bestand ab v1)
INSERT INTO gateway_state (key, value) VALUES
    ('legacy_pause_migrated', '0'), ('recovery_pending', '0'), ('pause_epoch', '0')
ON CONFLICT(key) DO NOTHING;
```

**Kanonische Pause:** Nur `gateway_state['paused']` gilt zur Laufzeit. AP-2.4 trennt den SQLite-Commit und den atomaren Dateiaustausch mit einem wiederaufnehmbaren Zwischenzustand. Env-Overrides werden niemals in die Datei geschrieben.

**Upgrade-Pfad:** v4-Bestand mit Daten → `Storage.open()` → Migration 5 läuft additiv (ALTER TABLE ADD COLUMN + Backfill); Zeilenzahlen von `sessions`/`messages` vor/nach Vergleich sowie Stichproben (10 zufällige Messages inkl. `session_id`/`seq`) werden im Migrationstest asserted. FTS5-Trigger und `messages_fts` bleiben unverändert (Spalte `content` unangetastet).

**Interrupt-Pfad:** Abbruch mitten in Migration 5 rollt DDL, Backfill und Versionsbuchung gemeinsam zurück; es existiert entweder v4 oder v5, niemals ein halb migrierter Stand. Neustart beginnt daher erneut bei Version 5. Der Backfill ist zusätzlich idempotent (`WHERE … IS NULL`); die hex-kodierte Legacy-ID ist injektiv, da Hex-Bytes und Trenner eindeutig dekodierbar sind.

**Rollback-Pfad:** keine automatische Rückmigration. Rückweg = Schreibzugriffe stoppen, Bestand samt WAL sichern (SQLite-Backup-Schnittstelle), letzte kompatible Version (Code vor Phase 2) mit der verifizierten Sicherung isoliert starten; neuere Änderungen vor Umschaltung abgleichen (`BUILD_PLAN.md` „Rückweg"). Ein reiner Code-Revert ohne DB-Rückbau ist nicht zulässig, einmal v5 geschrieben wurde.

**Probe:** Migration an einer Kopie der produktiven Datenbank proben, anschließender Neustart und Read-only-Diagnose (AP-2.5) gegen die Kopie; erst danach Produktivumschaltung.

## 8. Arbeitspakete

### AP-2.1 · Migration 5 und Migrationsregister

- **Voraussetzungen/Dateien:** Phase 1 DoD. Dateien: `src/bloodclaw/storage/migrations.py` (neu), `src/bloodclaw/storage/worker.py`, `tests/component/test_storage.py`.
- **Klassen/Methoden:** `MIGRATIONS: list[str]` und `apply_migrations(conn, scripts)` in `migrations.py` (Versionen 1–4 bytetreu aus dem Bestand übernehmen, Version 5 gemäß Abschnitt 7); `MigrationError` mit stabilem Code `migration_failed:<n>`; `Storage._migrate` importiert Register und Funktion und übersetzt Fehler in `StorageError`; `SCHEMA_VERSION = 5`.
- **Doku im selben Paket:** PE-2-1 Migrationsregister und atomare BEGIN/COMMIT-Mechanik in `ARCHITECTURE.md` §14 und `DESIGN.md` §13.
- **Implementierungsreihenfolge:**
  1. `storage/migrations.py` anlegen, Bestandsmigrationen 1–4 unverändert verschieben und `apply_migrations` mit der atomaren BEGIN/COMMIT-Hülle aus Abschnitt 7 implementieren; `worker.py` importiert beide.
  2. Migration 5 exakt nach Abschnitt 7 einfügen.
  3. `SCHEMA_VERSION` auf 5 erhöhen und beim Öffnen `SCHEMA_VERSION == len(MIGRATIONS)` prüfen.
- **Produktive Verdrahtung (Eingang→Senke):** `GatewayBootstrap.start()` → `Storage.open()` → `_migrate()` → Register → echte `gateway.sqlite` (Senke). Jeder spätere Zugriff liest die migrierten Spalten.
- **Fehlercodes/Sicherheitsgrenzen:** `StorageError` bei Schema-Konflikt; Bestandsdaten werden nie gelöscht; Backfill nur `WHERE … IS NULL`.
- **Tests (exakte Pfade, echte SQLite):** `tests/component/test_storage.py` NEU `test_migration_5_from_v4_with_data` (v4-DB mit 2 Sessions/3 Messages aufbauen, öffnen, Version 5, Zeilenzahlen gleich, Stichprobe: `session_id`/`seq` befüllt, FTS-Suche funktioniert weiterhin), `test_migration_5_idempotent`, `test_migration_5_interrupted_resumes` (SQLite-Progress-Handler bricht nach einer festgelegten Statement-Anzahl mit Exception ab; Rollback zeigt v4 und unveränderte Zeilenzahlen, Neustart erreicht v5 ohne Dopplung), `test_schema_version_is_5`.
- **Negativtests:** v4-DB mit verwaister Message (ohne passende Session) → Backfill lässt `session_id` NULL und der anschließende Zugriff auf diese Message lehnt mit `invalid_session` ab (fail closed, kein stiller Drop).
- **Akzeptanzkriterien (messbar):** (a) Alle Storage-Tests grün gegen echte SQLite. (b) Upgrade-Test belegt identische Zeilenzahlen und FTS-Funktion. (c) `Storage.schema_version() == 5` nach frisch angelegter DB.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [x] `af7f346` (`fix: harden migration state and orphan reads`, einschließlich `2b80a47`) |
| Befehl | [x] `uv run --locked pytest -q tests/component/test_storage.py`; [x] vollständiger Offline-Lauf mit Ruff, Format, Mypy, Security, Replay und Wheel-Smoke |
| Beobachtetes Ergebnis | [x] Storage **24 passed**. Vollständig lokal **217 collected, 216 passed, 1 skipped**; Ruff **59 files**, Mypy **28 Quelldateien**, Security und beide Replays **3/3** grün. CI `af7f346`: **14/14 Checks**, Quality-Lauf [52164749005](https://github.com/pierelucas/BloodClaw/actions/runs/52164749005) mit **216 passed, 1 skipped**, CPython 3.12.16, Wheel/Zip/Installation jeweils **3/3** und Systemtest **OK** |
| User-Boundary-Nachweis | [x] Echter Prozess auf dem Code-Stand `af7f346`: `.venv/bin/bloodclaw gateway --config <temp-config> status` aus fremdem CWD gegen eine synthetische v4-Kopie, Exit 0, JSON `readiness=ready`, `schema_version=5`, `messages=2`, `sessions=1`; Legacy-IDs, `seq=[1,2]`, `next_message_seq=3`, `integrity=ok`, Lock entfernt, Endmarker `migration_status_smoke_ok` |

**Paketgrenze:** Die Vergabe neuer `session_id`-/`seq`-Werte bleibt ausdrücklich AP-2.3 vorbehalten. `get_message` und `search_messages` lehnen backfillte Bestandszeilen mit gesetztem `seq`, aber ohne `session_id` als `invalid_session` ab; neue Zeilen vor AP-2.3 behalten `seq=NULL` und ihr bisheriges Verhalten. Principals, Scopes und Queue-Zugriffe wurden nicht vorzeitig verdrahtet.

**Review-Abschluss und Restrisiken:** Die unabhängige Read-only-Nachprüfung bestätigt die Korrekturen an stabiler Fehlerübersetzung, FTS-Orphan-Ablehnung, Einmal-Interrupt und Transaktionsschutz; keine neuen High-/Medium-Befunde. Ihr anfänglicher Doku-Befund wurde nach nachweislich abgeschnittenen Dateilektüren zurückgezogen. Zwei Low-Hinweise bleiben ausdrücklich dokumentiert: SQLite-Fehler beim Versionslesen werden fail-closed zusammen als `schema_version_conflict` gemeldet (Lock/I/O-Ursachen werden nicht differenziert), und die Orphan-Prüfung in der Suche erfolgt nach SQL-`LIMIT` (ein Orphan außerhalb des Ergebnisfensters wird nicht entdeckt, aber auch nicht zurückgegeben). Die Scope-Filterung in AP-2.2 ersetzt die vorläufige Legacy-Unterscheidung durch die kanonische Principal-Prüfung.

### AP-2.2 · Principals und Owner/Scope vor jedem Zugriff

- **Voraussetzungen/Dateien:** AP-2.1. Dateien: `src/bloodclaw/gateway/identity.py` (neu), `src/bloodclaw/gateway/bootstrap.py`, `src/bloodclaw/cli.py`, `src/bloodclaw/storage/worker.py`, `tests/component/test_storage.py`, `tests/component/test_gateway_identity.py` (neu), `tests/component/test_gateway_bootstrap.py`, `tests/component/test_cli_gateway.py` (neu).
- **Klassen/Methoden:** `PrincipalRef`, `PrincipalRegistry` (Abschnitt 6); `Storage.require_principal`, `Storage.authorize_scope`-Aufruf am Anfang jeder bestehenden und neuen Zugriffsmethode (`ensure_session`, `accept_message`, `get_message`, `search_messages`, `list_sessions`, Queue-Methoden, Turn-Methoden).
- **Doku im selben Paket:** PrincipalRef-/Policy-Mapping und Scope-Grenze in `ARCHITECTURE.md` §3.1/§4.
- **Implementierungsreihenfolge:**
  1. `PrincipalRegistry` mit `ensure_owner/get/revoke/authorize_scope` implementieren.
  2. `Storage.require_principal(principal_id)` implementieren: Zeile lesen, bei Fehlen `unknown_principal`, bei `revoked_at IS NOT NULL` `principal_revoked`.
  3. Alle Zugriffsmethoden um den Parameter `principal: PrincipalRef` erweitern und zuerst `require_principal` + Scope-Abgleich aufrufen; `list_sessions`/`search_messages` filtrieren in der SQL-Abfrage auf den erlaubten Scope (nicht erst nach dem Lesen).
  4. Bestehende Aufrufstellen migrieren: Nur `gateway init` ruft `GatewayBootstrap.initialize()` und darf den ersten Owner anlegen; normales `start()` löst nur auf und meldet eine leere Registry als `uninitialized`.
- **Produktive Verdrahtung:** Nur die lokal verifizierte Ersteinrichtung darf den Owner anlegen. Spätere lokale Bindungen prüfen die konfigurierte UID und den Widerruf. Kanaleingänge lösen ausschließlich bereits autorisierte Bindungen auf. Fehlende, mehrdeutige oder widerrufene Identitäten werden abgewiesen. Ein fremder Sender darf nie über `ensure_owner` zum Eigentümer werden. Negativtest mit unbekanntem Absender und identischem Anzeigenamen.
- **Fehlercodes/Sicherheitsgrenzen:** `unknown_principal`, `principal_revoked`, `scope_denied`; fail closed vor jeder Nebenwirkung; keine Scope-Prüfung nur im UI.
- **Tests (exakte Pfade):** `tests/component/test_gateway_identity.py` NEU (Anlegen, Duplikat → `duplicate_principal`, Widerruf → Zugriff `principal_revoked`, Scope-Mismatch → `scope_denied`, `test_owner_scope_canonical_json_and_collision_resistance` mit Doppelpunkt in Owner-/Agent-Werten, `test_invalid_owner_scope_rejected`); `tests/component/test_storage.py` NEU `test_foreign_scope_invisible` (Principal B sieht Sessions/Messages von A nicht, weder lesend noch in der Suche), `test_revoked_principal_rejected`.
- **Negativtests:** Gelöschter/nie angelegter Principal → `unknown_principal`; Scope-Versuch über direktes SQL-Argument ohne Principal → TypeError zur Compile-Zeit bzw. `scope_denied` zur Laufzeit.
- **Akzeptanzkriterien (messbar):** (a) Kein Storage-Zugriff ohne Principal-Parameter (Review + `grep`). (b) Fremde Scopes liefern leere Ergebnisse bzw. Deny, niemals fremde Zeilen. (c) Alle Bestandstests auf den neuen Signaturen grün migriert.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [x] Code `8171223a68306acf28f55cb10d36bf7b776beaee` (`feat: enforce gateway principals and owner scopes`). Die Evidence-Revision enthält nur diese Nachweise/Audit-Updates und den verschärften Unknown-Subject-Test; ihr exakter Hash und ihre CI stehen in PR #24. |
| Befehl | [x] `uv run --locked pytest -q tests/component/test_gateway_identity.py tests/component/test_storage.py tests/component/test_gateway_bootstrap.py tests/component/test_cli_gateway.py`; [x] vollständiger Offline-Lauf `uv run --locked pytest -q -m 'not live' --ignore=tests/live tests`; [x] Ruff, Format, Mypy, isolierter Security-Scan, beide Replays, Wheel-/Deadline-Smoke sowie Repository-/Diff-Checks |
| Beobachtetes Ergebnis | [x] Fokussiert **79 passed, 34 subtests passed**. Vollständig lokal auf dem Code-Stand **259 passed, 1 skipped, 71 subtests passed**; Ruff **62 files**, Mypy **29 Quelldateien**, Security und Repository-Checks grün, beide Replays **3/3**, Wheel/Zip/installed jeweils **3/3**, Systemtest **OK**, `wheel_smoke_ok` und `deadline_smoke_ok`. CI Code-Revision: **14/14 Checks**; Quality [52168316128](https://github.com/pierelucas/BloodClaw/actions/runs/52168316128) und [52168311631](https://github.com/pierelucas/BloodClaw/actions/runs/52168311631) bestätigten **259 passed, 1 skipped**, CPython **3.12.16**, Mypy **29**, Replay/Wheel/Zip/installed **3/3** und `wheel_smoke_ok`. |
| User-Boundary-Nachweis | [x] Echte `cli.main`-Prozesse aus fremdem CWD mit synthetischen UID-Injektionen nur im Testwrapper: frische `status`/`diagnose` → `uninitialized` mit **0 Principals**; explizites `init` erzeugte je Profil genau einen Owner; Profil A **1 Session/1 Message**, Profil B **0/0**; fremde UID → `scope_denied` ohne INSERT; falscher Env-Root wurde nie erstellt; zwei korrupte State-Starts meldeten ausschließlich `storage:OperationalError` ohne Lock. Endmarker `identity_cli_smoke_ok uninitialized=0 diagnose=0 env_root_pinned=1 profile_a=1/1 profile_b=0/0 foreign_uid=scope_denied state_error=type_only_lock_released principals_a=1 principals_b=1` |
| Review und Restrisiken | [x] Unabhängige statische Read-only-Nachprüfung: ursprünglich **keine High-/Medium-Befunde**, Follow-up bestätigt stale-lock- und Env-Root-Fixes ebenfalls ohne neue High-/Medium-Befunde. Der Reviewer führte keine Tests aus; alle Testnachweise stammen aus Hauptagenten-Kommandos. Verbleibende Low-Risiken und AP-Grenzen sind unten ausdrücklich terminiert. |

**AP-2.2-Präzisierungen aus der Implementierungs- und Designprüfung:**

- `PrincipalRef`, `SessionRecord` und die kanonischen Scope-Funktionen bleiben wegen des Importgraphen in `storage/worker.py`; `PrincipalRegistry` delegiert nur. `IdentityError` erbt von `StorageError` und wird aus `gateway/identity.py` re-exportiert, sodass beide öffentlichen Fehlerhierarchien denselben stabilen Code teilen.
- `ensure_owner` ist create-only und meldet `duplicate_principal`. Nur `initialize_local_owner` über das explizite `GatewayBootstrap.initialize()`/`gateway init` darf unter dem exklusiven Lock den ersten Owner `uid:<OS-uid>` mit Agent `local` anlegen; die Config wird erst nach Erfolg veröffentlicht. Config- und Datenroot werden absolut aufgelöst und der Load-Time-Root auf den publizierten Root gepinnt, damit Env-Overrides oder ein späteres CWD Initialisierung und Config nicht auseinanderlaufen. `resolve_local_owner` und normales `start()` sind lookup-only: leere Owner-Registry → `uninitialized` ohne INSERT. Gezählt werden Owner-Rollen einschließlich widerrufener Zeilen; genau eine passende aktive Owner-Bindung wird wiederverwendet. Nicht-Owner-Bindung oder fremde UID → `scope_denied`, Widerruf → `principal_revoked`, mehrere Owner → `ambiguous_principal`; kein Lookup- oder Fehlerpfad fügt einen Principal ein.
- `sessions.owner_principal` speichert die Principal-ID, autorisiert wird über deren `owner_scope` per SQL-Join. Ein übergebener `PrincipalRef` liefert nur die ID; Subject, Rolle, Channel und Scope werden stets aus der Datenbank gelesen. Listen, Suche und Statistiken filtern vor `LIMIT`.
- Fachlich getrennte Legacy-Fälle: Eine echte verwaiste Message ohne passende Session löst bei Direktzugriff und FTS-Suche `invalid_session` aus. Eine vorhandene, aber noch nicht zugeordnete Session (`owner_principal=NULL`) ist lesend unsichtbar und schreibend `scope_denied`. Es gibt keine automatische Legacy-Übernahme. Der noch zu spezifizierende explizite `claim_legacy_sessions`-Flow wird in AP-2.3 als offener Punkt geführt.
- Orphan-Adoption ist gesperrt: Vor jedem neuen Session-INSERT prüft `ensure_session` denselben Vierling in `messages` und lehnt einen vorhandenen Orphan mit `invalid_session` ab; die Session-Zahl bleibt unverändert. Auch eine bereits vorhandene Orphan-`message_id` kann nicht über eine gültige Zielsession eingefügt oder überschrieben werden.
- `authorize_scope` ist keine reine Record-Prüfung mehr: Session-Vierling, `session_id` und Owner werden gegen die SQLite-Zeile verifiziert. Vor AP-2.3 repräsentiert eine leere Record-`session_id` genau eine DB-Zeile mit `session_id=NULL`; jede abweichende oder gefälschte Angabe wird mit `scope_denied` abgelehnt.
- Review-Härtung: Owner-Zeilenfehler auf Schreibpfaden werden einheitlich als `scope_denied` gemeldet. `insert_principal` validiert Subject/Channel/Scope und genau die Schema-Rollen `owner/admin/agent/channel`, unterscheidet Duplikate von anderen Constraints (`invalid_principal`); direktes Revoke einer fehlenden ID meldet `unknown_principal`. Identity-Werte mit führendem/folgendem Whitespace sowie Unicode Cc/Cf/Cs/Co/Cn werden abgelehnt. `search_messages` erzwingt `1..100` (`invalid_limit`). SQLite-Fehler bei Identity, Pause-State und Diagnose melden nur stabile Codes mit Exception-Typ, niemals rohen Datenbanktext an die CLI. Startup-Fehler schließen Storage und Lock; alle CLI-Gateway-Kommandos räumen zusätzlich über `finally` auf.
- Ausdrücklich verbleibende Risiken/AP-2.3-Grenzen: Ein passender echter FTS-Orphan bricht fail-closed die gesamte Suche für alle Scopes ab (Verfügbarkeitsrisiko, in `ARCHITECTURE.md` dokumentiert; keine stille Unsichtbarmachung). Die globale `message_id`-Deduplikation liefert derzeit bei gleicher Scope/abweichender Session `False` und bei Scope-Wechsel `scope_denied`; die verfeinerte Deduplikation nur innerhalb derselben Session und ihre Existenzsignal-Prüfung gehören zu AP-2.3, ein Cross-Scope-No-Insert-Test ist vorhanden. Die Umstellung vom Vierling-Join auf atomar befüllte `session_id`-Joins ist ebenfalls AP-2.3 und darf nicht schrittweise ohne Übergangstransaktion erfolgen. Globales Pause bleibt bis zu einem eigenen Multi-Owner-Design auf die vom Bootstrap erlaubte eindeutige Owner-Registry beschränkt. Thread-/Subagent-Identität bleibt Phase 9 vorbehalten. Deterministische Principal-IDs sind innerhalb der bisherigen Prozessvertrauensgrenze akzeptabel und vor jeder externen RPC-/Channel-Exposition neu zu bewerten. Zwei präexistente Low-Befunde bleiben explizit terminiert: TOML-String-Escaping in `save_config` gehört zur Loader-Überarbeitung AP-2.4; die stabile Übersetzung fehlerhafter FTS-`MATCH`-Queries muss vor der produktiven Suche in AP-2.3 erfolgen. Beide Pfade fail-closed, sollen aber keine rohen Datenbankfehler als stabile API etablieren. Die stabile SQLite-Fehlerhülle für `pause`/`resume` wird mit der kanonischen Pause in AP-2.4 nachgezogen; broken-symlink Config-Fälle und No-Symlink-Öffnungen für Config/Lock bleiben ausdrücklich AP-2.6 vorbehalten. Bis dahin gibt `finally` den Lock auch auf diesen Fehlerpfaden frei.
- Trusted-interne Ausnahmen sind explizit: `open`/`close`, `schema_version`, `is_paused` und die Identity-Row-Primitiven sind Lifecycle-/Authentifizierungssubstrat, keine allgemeinen Daten-APIs. `stats` sowie alle fachlichen Datenzugriffe verlangen einen Principal; `set_paused` verlangt zusätzlich Rolle `owner` oder `admin`.
- Bis AP-2.3 bleiben `ensure_session -> None`, `accept_message -> bool`, die Join-Schlüssel aus dem Bestands-Vierling sowie `session_id=NULL`/`seq=NULL` bei neuen Zeilen unverändert. Keine vorzeitige UUID-/Seq-Vergabe, kein `SessionRecord`-Rückgabepfad und keine Queue-/Turn-Methoden.

### Verbindliche Neuansetzung der Abhängigkeiten (Owner-Entscheid)

The static AP-2.3 reviews proved a circular dependency chain and a missing CLI message boundary. The owner selected **Re-sequence dependencies**. The original order was **AP-2.1 → AP-2.2 → AP-2.3A → AP-2.4 → AP-2.6 → AP-2.6B → AP-2.5 → AP-2.7 → AP-2.3B/AP-2.8**. Owner addendum 3 (2026-12-29) supersedes only the AP-2.6B sequencing gate for waiver-limited development: **AP-2.1 → AP-2.2 → AP-2.3A → AP-2.4 → AP-2.6 → AP-2.5 → AP-2.7**. AP-2.6B remains unchecked and its production real-UID proof is **DEFERRED by explicit owner waiver, not accepted/done**; the r4 package must not execute. AP-2.5 and AP-2.7 require separate exact execution approvals and may receive only limited-scope development acceptance on disposable synthetic same-UID roots. Joint AP-2.3B/AP-2.8, production cutover, merge/release, and Phase 2 closure remain blocked pending separate owner decisions. AP-2.3A supplies only real Storage capabilities; productive AP-2.3 DoD remains open until joint vertical proof. No queue, boot, or CLI stubs may be built before their owners.

**Owner addendum — AP-2.6 before AP-2.5:** Synthetic SQLite probes proved that `mode=ro` alone can create original WAL/SHM files, live file copies can be torn, and an offline copy without coordinated exclusion has no guarantee against a concurrent start. The owner therefore moved the stable flock/boot/recovery package before read-only diagnosis. AP-2.5 will use a shared flock on the already-existing stable lock file for offline DB+WAL copies and the SQLite backup API for online snapshots; it will not create a lock or weaken the snapshot contract.

**Owner addendum 2 — crash exception and AP-2.6B:** The owner kept fail-closed handling for ambiguous empty/corrupt pre-metadata lock files. Automatic restart without operator action is required after valid metadata, including SIGKILL before/after dispatch; only an ambiguous empty/corrupt pre-metadata file requires explicit operator clarification. The owner also assigned Config/DB no-follow opening to a separate **AP-2.6B** hardening package before AP-2.5 and AP-2.7. AP-2.6 must not claim that residual Config/DB symlink gap is solved.

**Owner addendum 3 — DEFERRED production real-UID proof and waiver-limited development:** No fresh disposable Linux VM or equivalently isolated host is available, no VMs may be started on the VPS or laptops, and the owner prohibited execution of the AP-2.6B r4 real-UID evidence package. Production real-UID proof is **DEFERRED by explicit owner waiver, not accepted/done**. The current checkpoint is the accepted static package plus limited synthetic two-UID evidence. The owner subsequently approved this planning path only. AP-2.5 may include the Config/DB/Sidecar no-follow hardening required at its actual boundary, reusing the canonical Config helpers and adding real DB/sidecar negative coverage. Proc-fd pathname reopen and post-check-only claims must not be used to assert active same-UID swap-restore protection; that production guarantee remains deferred. AP-2.5 then AP-2.7 may be executed only after separate exact scope and test-route approvals. Their acceptance is limited to development behavior on disposable synthetic same-UID roots and does not satisfy production AP-2.6B, dedicated-worker Storage/IPC migration, or Phase 2 closure. Joint AP-2.3B/AP-2.8 remains blocked pending a separate owner decision. No new in-process fallback, production cutover, merge, release, VM, or real-UID evidence execution is authorized.

### AP-2.3A · Storage-Metadaten und atomare Transition

- **Dateien:** `src/bloodclaw/storage/worker.py`, `tests/component/test_storage.py`, `tests/component/test_gateway_identity.py` (migrierter `authorize_scope`-Bestandstest), `tests/integration/test_turn_persistence.py` (Storage/Loop-Integration mit manuell aus `TurnResult` assemblierten Messages, noch ohne Queue-Runner und ohne Core-Änderung).
- **Doku im selben Paket:** `ARCHITECTURE.md` §4/§14.1 und `DESIGN.md` §13 dokumentieren Transition-Marker, `session_id`-Cutover, Seq-/Dedup-Semantik einschließlich des verbleibenden Global-PK-Existenzsignals und `scope_denied` bei Cross-Scope, `invalid_query`, `turn_active` sowie die paketweise freigeschalteten Stats-Zähler. `transition_pending` wird mit AP-2.5 synchronisiert; bis zur Abnahme wird keine Verfügbarkeit dieser Felder behauptet.
- **Transition:** Beim `Storage.open()` läuft vor jeder neuen `session_id`-Join-Nutzung genau eine `BEGIN-IMMEDIATE`-Transition für AP-2.2-Bestände. Sie vergibt fehlende Session-IDs über den injizierten ID-Factory, übernimmt Message-`session_id` über den Bestands-Vierling, vergibt fehlende `seq` in `rowid`-Reihenfolge und setzt `next_message_seq` auf mindestens `max(seq)+1`. Echte Orphans bleiben NULL; Owner und Provenienz werden nicht verändert. Kein Schema-Version-Bump und keine vorweggenommene Migration 6. Der kanonische Marker `gateway_state['session_metadata_transition']` fehlt bei Altbeständen oder steht auf `pending`; erst nach erfolgreicher Transition wird er in derselben Transaktion auf `complete` gesetzt. Unbekannte Werte melden `transition_conflict`. Ein Fehler rollt Transition und Marker gemeinsam zurück und schließt die Verbindung; AP-2.5 meldet fehlende/`pending`-Marker read-only als `transition_pending` und verwendet die neuen Joins nicht.
- **Sessions:** `ensure_session` gibt `SessionRecord` zurück, vergibt `sess-<uuid4>` nur bei Neuanlage und validiert `session_type`, `parent_session_id` und `provenance`. Bestands-IDs bleiben stabil; NULL-Owner-Zeilen werden nie zurückgegeben oder automatisch beansprucht. Der Orphan-Adoptionsschutz bleibt Vierling-basiert. `authorize_scope` verliert die vorläufige Leer-ID-Sonderregel und prüft ID, Vierling und Owner gegen die Transition-Zeile.
- **Messages:** `IncomingMessage` erhält `role`, `provenance` und `turn_id`. `accept_message` gibt `(accepted, seq)` zurück und nutzt einen atomaren `UPDATE … RETURNING`-Zähler in derselben Immediate-Transaktion wie den Insert. Gleiche Session: `(False, existing_seq)` ohne Zählerverbrauch. Andere Session im gleichen Scope: `duplicate_message` ohne Seq-/Inhaltsrückgabe und ohne Insert. Bei abweichendem Scope bleibt das in AP-2.2 akzeptierte `scope_denied` unverändert; auch hier gibt es keine Seq-/Inhaltsrückgabe und keinen Insert. Das Existenzsignal eines globalen Primärschlüssels ist damit nicht beseitigt und bleibt ausdrücklich als Restrisiko dokumentiert. Echte/dangling Orphans bleiben `invalid_session`.
- **Join-Cutover:** Message-Reads, FTS-Orphan-Prüfung und Stats wechseln erst nach erfolgreicher Transition vollständig auf `session_id`. NULL-Owner bleibt unsichtbar/`scope_denied`; revoked Owner bleibt unsichtbar. Fehlerhafte FTS-`MATCH`-Queries werden als `invalid_query` statt als roher SQLite-Text gemeldet. `stats` ergänzt `turns`, `next_message_seq` und `max_message_seq` für die vorhandene Produktions-Statusgrenze.
- **Turns:** `begin_turn` erhält `principal` und eine verbindliche User-`message_id`, bindet genau diese vorhandene User-Message transaktional und vergibt `turns.seq` pro Session unter Immediate-Lock; ein zweiter offener Turn wird mit `turn_active` abgelehnt. `boot_id` bleibt bis AP-2.6 NULL. `finish_turn` erhält zusätzlich `principal`, autorisiert den Scope und verwendet CAS nur aus `open`; unbekannte IDs, terminale Konflikte und ungültige Zustände haben stabile Fehler. `record_turn` schreibt Assistant-/Tool-Zeilen und optionalen terminalen Abschluss in **einer** Transaktion; nichtterminale Messages benötigen ein injiziertes `created_at`, terminale Messages nutzen standardmäßig `ended_at`; AP-2.7 erweitert denselben Completion-Pfad um Queue-CAS, statt unabhängige Commits zu komponieren. Bis AP-2.3B/AP-2.7 gibt es keinen produktiven Turn-Aufruf; der benannte Konsument ist `GatewayTurnRunner` in `gateway/queue.py`, und die Integrationstests in AP-2.3A sind ausdrücklich noch kein Produktionsnachweis.
- **Claim-Primitive:** `Storage.claim_legacy_sessions` erfordert eine aktive Owner-Rolle, aktualisiert ausschließlich Zeilen mit `owner_principal IS NULL`; `owner_principal` und `updated_at` sind die einzigen geänderten Felder, während IDs/Provenienz/Orphans und bereits eigene oder revoked-eigene Zeilen unverändert bleiben. Die Primitive ist idempotent. Die lokale UID- und Lock-Prüfung sowie die CLI-Verdrahtung gehören erst zu AP-2.6; bis dahin gibt es keinen produktiven Claim-Aufruf.
- **Tests:** vorhandene AP-2.2-Fälle migrieren auf die neuen Rückgabetypen; neu sind AP-2.2-NULL-Bestands-Transition, No-Reclassification, stabile IDs/Metadaten, 100 monotone Seqs, Dedup ohne Zählerverbrauch, Cross-Session/Cross-Scope-Dedup, Counter-Rollback und Korruption, zwei echte Connections, dangling Orphans, FTS-Query-Fehler, Claim-NULL-only/Idempotenz/Rollen, Turn-CAS/Scope/User-Binding und atomarer Record-Rollback. Zufall und Zeit werden injiziert.
- **Fortschritt:** Diese Checkliste belegt nur AP-2.3A. Sie darf nicht als produktives AP-2.3-DoD interpretiert werden.

| Feld | Eintrag |
|---|---|
| Revision | [x] Code `ae99f5edc68d50d5319afb65622e267ec1374520` (`feat: add atomic gateway session metadata storage`). Die folgende Evidence-Revision enthält nur Nachweise/Audit-Updates; ihr exakter Hash und ihr CI stehen in PR #24. Unabhängige statische Erst- und Follow-up-Prüfung: keine High-/Medium-Befunde und keine verbleibenden Blocker; alle fünf Low-Hinweise wurden behoben oder als vertraglich beabsichtigt dokumentiert. |
| Befehl | [x] `uv run --locked pytest -q tests/component/test_storage.py tests/integration/test_turn_persistence.py`; [x] fokussierte Storage/Identity/Bootstrap/CLI/Integration-Suites; [x] Mypy, Ruff/Format, Security-, Repository- und Diff-Checks; [x] vollständiger Offline-, Replay- und Wheel-Lauf in CI |
| Beobachtetes Ergebnis | [x] Exakter Checklist-Befehl auf `ae99f5e`: **59 passed, 19 subtests passed**. Erweiterte fokussierte Auswahl nach den Review-Fixes: **98 passed, 42 subtests passed**; Mypy **29 Quelldateien** und Ruff/Format **63 Dateien** sauber. CI `ae99f5e`: **14/14 Checks**, Quality [52191379064](https://github.com/pierelucas/BloodClaw/actions/runs/52191379064) und [52191373604](https://github.com/pierelucas/BloodClaw/actions/runs/52191373604) mit **278 passed, 1 skipped**, CPython **3.12.16**, Mypy **29**, Replay/Wheel/Zip/installed jeweils **3/3**, Systemtest **OK** und `wheel_smoke_ok`. |
| Boundary | [x] Reale, getrennte `gateway status`-Prozesse aus fremdem CWD mit synthetischer UID und temporärem Datenroot vor/nach Neustart: `ap23a_status_smoke_ok before=0/0/0/1/0 after=(2, 1, 1, 3, 2) restart=(2, 1, 1, 3, 2)` (Messages/Sessions/Turns/next/max). Die finale Wiederholung nach den Review-Fixes lieferte denselben Marker und identische Zähler. Die wörtlichen CLI-Message- und Claim-Grenzen bleiben AP-2.8 bzw. AP-2.6 vorbehalten. |

**Review- und Restrisiken:** Das globale `message_id`-Existenzsignal bleibt bestehen. Die Complete-Validierung beim schreibenden Öffnen nimmt fail-closed auch den Write-Lock; der eigenständige Read-only-Pfad in AP-2.5 umgeht sie. SQLite-Ausnahmetypen bleiben an der etablierten Open-Grenze für reine Typausgaben erhalten, ohne Datenbanktext preiszugeben. Nichtterminale leere `record_turn`-Aufrufe sind bewusst NOOPs; nichtleere benötigen `created_at`. `updated_at` ist zusammen mit `owner_principal` die ausdrücklich erlaubte Claim-Änderung. Es gibt weiterhin keinen produktiven Turn- oder Claim-Aufruf.

### AP-2.3B/AP-2.8 · Gemeinsames Produktivpaket (Vertrag, Ausführung nach AP-2.7)

**Current gate:** Owner addendum 3 does not unblock this joint production vertical package. It remains blocked pending a separate owner decision even after waiver-limited AP-2.5/AP-2.7 development acceptance; production real-UID proof and Storage/IPC migration remain outstanding.

- **Voraussetzungen/Dateien:** Vertragsanteil von AP-2.8 nach AP-2.3A–AP-2.7; keine separate Ausführung und keine eigene Checkliste. Dateien: `src/bloodclaw/storage/worker.py`, `src/bloodclaw/gateway/queue.py` (Scheduler und GatewayTurnRunner), `src/bloodclaw/gateway/bootstrap.py`, `src/bloodclaw/cli.py`, `tests/component/test_storage.py`, `tests/component/test_gateway_queue.py`, `tests/integration/test_turn_persistence.py`.
- **Klassen/Methoden:** Nur das Delta zu AP-2.3A: `SessionScheduler.submit/next_action/complete`, `GatewayTurnRunner` und die `queue_id`-Erweiterung des einen `record_turn`-Completion-Pfads. Session-/Message-/Turn-Primitive aus AP-2.3A werden unverändert weiterverwendet und hier nicht erneut implementiert.
- **Doku im selben Paket:** PE-2-5 `messages.seq` und den eindeutigen `GatewayTurnRunner`/`record_turn`-Pfad in `ARCHITECTURE.md` §7.8/§13.
- **Implementierungsreihenfolge:**
  1. Auf AP-2.3A und dem bereits in AP-2.6 verdrahteten `claim_legacy_sessions` aufsetzen: keine automatische Zuordnung, keine Änderung der Bestands-IDs/Provenienz (beim expliziten Claim ändern sich nur `owner_principal`/`updated_at`) und keine Claims außerhalb lokaler Owner + gehaltenem flock + ausschließlich `owner_principal=NULL`. Vor dem expliziten Claim bleiben Bestandszeilen unsichtbar; Vorher/Nachher-Scope- und Fremdzugriffstests aus AP-2.6 bleiben verbindlich.
  2. `accept_message` innerhalb der Transaktion von `submit` aufrufen. Principal, Bindung und Scope prüfen. Duplikat vor Zählervergabe erkennen und nur bei gleicher Session als solches beantworten. Bei abweichendem Scope ohne Datenrückgabe ablehnen. Neue Nachrichten bekommen die nächste Sequenznummer. Fehler rollen auch den Zähler zurück. Kein internes Commit.
  3. `begin_turn` legt eine `turns`-Zeile an (`state='open'`, `boot_id`); `finish_turn` setzt terminalen Zustand per Compare-and-Set nur aus `open`.
  4. `GatewayTurnRunner` verwendet die in `begin_turn` bereits gebundene Nutzerzeile; `next_action` setzt vor dem ersten externen Versuch dauerhaft `dispatch_started=1` am beanspruchten Queue-Item. Nach `run_turn` ergänzt `record_turn` nur neue Assistant- und Toolzeilen und führt mit terminalem `state`/`ended_at` und `queue_id` den Turn- und Queue-CAS in **derselben Immediate-Transaktion** aus. Kein zweiter Nutzer-Insert und keine unabhängigen Completion-Commits. Bei fehlgeschlagenem CAS rollen Messages/Zähler/Turn-/Queue-Abschluss gemeinsam zurück; der offene Turn bleibt für AP-2.6-Recovery sichtbar und wird nie automatisch wiederholt.
- **Produktive Verdrahtung (Eingang→Senke):** `SessionScheduler.next_action` → `GatewayTurnRunner.run` → `begin_turn` → `run_turn` → `Storage.record_turn(..., state, ended_at, queue_id)` → `turns`/`messages`/`queue_items` in `gateway.sqlite` in einem Commit. Whole Turns bleiben zusammen: Tool-Call und Tool-Result teilen `turn_id` und fortlaufende `seq`; `finish_turn` bleibt nur der separate Primitive für Abbrüche ohne neue Messages.
- **Fehlercodes/Sicherheitsgrenzen:** `invalid_session` (unbekannte `session_id`), `scope_denied`; `seq` niemals außerhalb der Insert-Transaktion vergeben (keine Lücken durch parallele Vergabe); `finish_turn`-CAS verhindert Doppelabschlüsse.
- **Tests (exakte Pfade):** Die in AP-2.3A erstellten `test_seq_monotonic_per_insert`, `test_accept_message_returns_seq_and_dedup`, `test_begin_finish_turn_cas` und `test_tool_pair_shares_turn_id` bleiben dort owned und werden nicht doppelt angelegt. `tests/integration/test_turn_persistence.py` wird von der Storage/Loop-Integration um genau einen echten `GatewayTurnRunner.run` (ScriptedModel mit einem Tool-Call) über `begin_turn` → `run_turn` → atomares `record_turn` mit Queue-CAS erweitert; DB enthält genau eine User- sowie Assistant-/Tool-Zeilen mit gemeinsamer `turn_id` und monotoner `seq`, und `TurnResult.session_id` stimmt mit der Session überein. Queue-Fälle bleiben in `tests/component/test_gateway_queue.py` aus AP-2.7.
- **Negativtests:** `record_turn` mit unbekannter `session_id` → `invalid_session` und null geschriebener Zeilen; manipulierte `TurnResult.session_id` (fremde Session) → `scope_denied`.
- **Akzeptanzkriterien (messbar):** (a) Integrations-Test grün gegen echte SQLite. (b) `messages.seq` ist über alle Inserts monoton (Test mit 100 Inserts). (c) Kein Schreibpfad ohne `turn_id` für Turn-Nachrichten.
- **Fortschrittscheckliste:** ausschließlich die gemeinsame AP-2.3B/AP-2.8-Checkliste weiter unten; der Boundary-Nachweis nennt explizit `gateway message --fixture` und die read-only Neustart-Zähler.

### AP-2.4 · Kanonische Pause und einmalige Legacy-Migration

- **Voraussetzungen/Dateien:** AP-2.3A. Dateien: `src/bloodclaw/config/loader.py`, `src/bloodclaw/gateway/bootstrap.py`, `src/bloodclaw/core/turn.py` (PauseHook/TurnControlRegistry), `src/bloodclaw/storage/worker.py`, `tests/component/test_config.py`, `tests/component/test_gateway_bootstrap.py`.
- **Klassen/Methoden:** `load_config` (liest `paused` weiter, markiert es im `GatewayConfig` als `paused_legacy: bool | None` — Planungsentscheidung PE-2-3); `save_config` schreibt kein `paused` mehr; `GatewayBootstrap._migrate_legacy_pause(config)` (transaktional); `GatewayBootstrap.pause()` mit `pause_epoch` und `PauseHook.on_pause(epoch)`; `TurnControlRegistry.abort_all()`. `PauseHook` und `TurnControlRegistry` werden in AP-2.4 in der vorhandenen `src/bloodclaw/core/turn.py` ergänzt; `gateway/queue.py` aus AP-2.7 importiert diese Owner, nicht umgekehrt.
- **Doku im selben Paket:** PE-2-3 Pause-Legacy plus Abbruch/`pause_epoch`/Approval-Entwertung in `ARCHITECTURE.md` §14.1.4 und `DESIGN.md` §13.
- **Implementierungsreihenfolge:**
  1. `GatewayConfig.paused` → `paused_legacy: bool | None = None` umbenennen; `load_config` befüllt es nur, wenn der Schlüssel vorhanden ist; unbekannte Schlüssel bleiben blockierend.
  2. `save_config` schreibt ausschließlich `[storage]` (und künftige Sektionen); Bestandsdateien mit `paused` bleiben lesbar.
  3. Nach `Storage.open()` und erfolgreicher exakter lokaler Owner-Prüfung unter exklusivem Besitz bei Marker `0` eine bestehende Pause erhalten (DB oder Altdatei pausiert genügt). Bei vorhandenem Altschlüssel den Digest der ursprünglichen und der bereinigten Dateifassung mit Zwischenstatus `cleanup_pending` im selben DB-Commit sichern. Ohne Altschlüssel direkt auf `1` setzen.
  4. Bei `cleanup_pending` nur die unveränderte Originaldatei über temporäre Datei, fsync, Replace und Verzeichnis-fsync bereinigen. Ist die bereinigte Fassung bereits vorhanden, nur den Abschluss nachholen. Dann Marker auf `1` setzen und Digests löschen. Fremde Änderung oder erneuter Altschlüssel bei `1` → `legacy_pause_conflict`. Crash vor und nach Replace sowie DB-Pause plus Altwert false testen.
  5. `is_paused()`/`pause()`/`resume()` lesen/schreiben ausschließlich `gateway_state`. `pause()` erhöht in derselben Transaktion `gateway_state['pause_epoch']`, sperrt neue Dispatches/Zeitgeber, ruft danach die registrierten `PauseHook`s auf: `TurnControlRegistry.abort_all()` bricht jeden laufenden Aufruf über sein Abort-Event ab, entfernt geschlossene Loop-Registrierungen ausdrücklich und versucht vor anderen Fehlern alle übrigen Deliveries; Hook-Fehler werden als `pause_hook_failed:<ExceptionType>`-Warnungen nach allen Hooks gemeldet; ab Phase 3 expirelt `ApprovalService` alle pending Requests dieser Epoch und entwertet damit ausstehende Bestätigungen. `resume()` setzt nur `paused='0'`; es hebt weder Epoch noch abgebrochene Turns/Freigaben wieder auf.
- **Produktive Verdrahtung (Eingang→Senke):** Alt-Config mit `paused = true` → `load_config` → `bootstrap.start()` → `_migrate_legacy_pause` → `gateway_state['paused']='1'`, Marker `'1'`, Config ohne Schlüssel → Readiness `PAUSED`; nach Neustart bleibt die Pause allein aus `gateway_state` aktiv. `bloodclaw gateway pause` → Transaktion `paused` + neue `pause_epoch` → Pause-Hooks → aktive Turns abgebrochen und ausstehende Bestätigungen entwertet; `bloodclaw gateway resume` hebt nur die neue Arbeitssperre auf.
- **Fehlercodes/Sicherheitsgrenzen:** `legacy_pause_conflict` wird an der Bootstrap-Grenze einheitlich als `storage:legacy_pause_conflict` gemeldet; ungültige Pause-Werte/Epochen melden `pause_state_conflict`, Surrogates `config:string_encoding`. Hook-Fehler sind nach dem Commit typisierte Warnungen `pause_hook_failed:<ExceptionType>`, keine falschen Rollback-Meldungen. Alle Legacy-Methoden prüfen aktiv Owner/Admin; die Migration erfolgt genau einmal (Marker in derselben Transaktion wie die Übernahme); danach existiert keine zweite Live-Quelle.
- **Tests (exakte Pfade):** `tests/component/test_config.py` NEU `test_save_config_omits_paused`, `test_load_legacy_paused_flag`, `test_toml_escaping_and_directory_fsync`, `test_toml_surrogate_rejected`, `test_prepare_cleanup_escapes_legacy_del`; `tests/component/test_gateway_bootstrap.py` NEU `test_legacy_pause_migrated_once` (einschließlich true/false-Wiederholung mit exakt `storage:legacy_pause_conflict`), `test_pause_survives_restart`, `test_resume_after_migration` (zwei Restart-Beweise vor Resume), `test_pause_calls_registered_hooks` (zweite SQLite-Connection im Hook), `test_resume_does_not_revive_aborted_turn`, `test_legacy_pause_cleanup_resumes_before_replace`, `test_legacy_pause_cleanup_resumes_after_replace`, `test_legacy_pause_cleanup_foreign_change_conflict`, `test_legacy_pause_cleanup_ignores_env_root`, `test_legacy_pause_foreign_uid_does_not_migrate`, `test_legacy_pause_transaction_rollback_before_marker`, `test_legacy_pause_config_conflict_has_stable_code`, `test_pause_hook_failure_is_warning_and_others_run`; `tests/component/test_turn.py` NEU `test_control_registry_aborts_only_registered_events` und `test_control_registry_cross_thread_prunes_closed_loop` mit synthetischen Events und ohne Queue-/Runner-Voraussetzung. `test_pause_epoch_invalidates_pending_work` und der echte Running-Turn-Abbruch sind erst in AP-2.7 zugeordnet. Phase 3 ergänzt denselben Nachweis mit echten pending Approvals.
- **Negativtests:** Marker `'1'` plus Config-Schlüssel → Start blockiert; transaktionaler Abbruch zwischen Übernahme und Marker (injizierter Fehler) → beim nächsten Start wird erneut migriert, keine Halbübernahme.
- **Akzeptanzkriterien (messbar):** (a) Nach Migration enthält die Config-Datei kein `paused` mehr (`grep`). (b) Pause überlebt zwei Neustarts allein über `gateway_state`. (c) Konfliktfall blockiert mit stabilem Code.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [x] Code `9ba4da249957995ee98cd73ebefa2ecf3ad39d7f` (`feat: make gateway pause canonical`). This evidence revision changes only acceptance and audit documentation; its exact hash and CI are recorded in PR #24. Independent static review and follow-up found no high/medium blockers, and all six low findings were addressed. |
| Befehl | [x] Exact plan command: `uv run --locked pytest -q tests/component/test_config.py tests/component/test_gateway_bootstrap.py -k pause`; broader focused selection; full offline suite; Mypy, Ruff check/format, isolated S scan, both eval replays, wheel/zip/installed and deadline smoke. Independent Laptop-2 verification used a `git archive` of `9ba4da2` and ran locked offline pytest, Mypy, Ruff check/format, and both eval replays. Both CI quality logs were inspected. |
| Beobachtetes Ergebnis | [x] Exact plan command: **15 passed, 33 deselected, 2 subtests passed**. Broader focused selection: **131 passed, 21 subtests passed**. Local full offline: **300 passed, 1 skipped, 81 subtests passed in 15.93s**; Mypy **29 source files** clean; Ruff/format **63 files** clean; security, both replays **3/3**, wheel/zip/installed eval **3/3**, system test OK, `wheel_smoke_ok`, and `deadline_smoke_ok`. The final direct `complete_legacy_pause_migration` agent-denial assertion passed **1 test**, with Ruff, format, and `git diff --check` clean. Laptop-2 under CPython **3.12.3**: **300 passed, 1 skipped, 81 subtests passed in 10.33s**, Mypy **29** clean, Ruff clean, **63 files** formatted, both replays **3/3**, marker `laptop2_ap24_verify_ok`; local and remote temporary-directory counts after cleanup were both **0**. Code CI: **14/14 checks**; quality runs [52243515759](https://github.com/pierelucas/BloodClaw/actions/runs/52243515759) (push) and [52243522044](https://github.com/pierelucas/BloodClaw/actions/runs/52243522044) (pull request) both logged CPython **3.12.16**, **300 passed, 1 skipped**, Mypy **29** clean, replay/wheel/zip/installed eval **3/3**, system test OK, and `wheel_smoke_ok`. |
| User-Boundary-Nachweis | [x] Real separate CLI processes from a foreign CWD with synthetic UID 1000 and temporary roots proved two pause restarts, resume readiness, legacy paused migration, and the stable conflict path on the AP-2.4 production tree committed as `9ba4da2`: `ap24_pause_cli_smoke_ok restarts=2 resume=ready legacy=paused conflict=storage:legacy_pause_conflict`. No production data or live service was used. |

- **Review and residual risk:** The independent reviewer performed static read-only review, not test execution; all execution evidence above comes from main-agent local, Laptop-2, real-CLI, or CI commands. Optional low-risk residuals are OSError reporting asymmetry and deliberate hook-cause collapse to exception types. The previously missing direct agent-denial assertion for `complete_legacy_pause_migration` was added and passed without changing production code after the full local run.

### AP-2.5 · Rein lesende Diagnose ohne Lock-/Migrationseiteneffekt

- **Prerequisites/files:** AP-2.3A including the transition marker and Storage counters, AP-2.6 stable flock and boot history, and the no-follow Config/DB/Sidecar hardening explicitly included in this package under owner addendum 3. Production real-UID proof is DEFERRED and is not a prerequisite for limited-scope development acceptance. Files: `src/bloodclaw/storage/worker.py`, `src/bloodclaw/gateway/bootstrap.py`, `src/bloodclaw/cli.py`, `tests/integration/test_gateway_diagnose_readonly.py` (new), `tests/integration/test_no_follow_opens.py`, `tests/component/test_gateway_bootstrap.py`, `tests/component/test_storage.py`, `tests/component/test_cli_gateway.py`, and `tests/component/test_config.py`. Reuse `src/bloodclaw/config/loader.py` and `tests/support/gateway_process.py` unchanged; any required helper change stops for separate owner review.
- **Waiver-limited development boundary:** Use only disposable synthetic same-UID roots after separate exact execution and test-route approval. Preserve every read-only snapshot and negative criterion below. Config no-follow behavior must remain intact; DB/Sidecar symlink, ownership, mode, single-link, and opened-inode stability negatives must be proven at the actual boundary. Proc-fd pathname reopen and post-check-only claims are forbidden. Active same-UID swap-restore resistance, distinct-UID isolation, typed Storage/IPC, production cutover, and production acceptance remain DEFERRED/open. Stop for owner review if those development negatives cannot be proven without weakening the boundary.
- **Klassen/Methoden:** `Storage.open_readonly()` (sqlite3-Verbindung zur konsistenten Diagnosekopie mit URI `file:<pfad>?mode=ro`, `uri=True`; kein `_migrate`, kein WAL-Schreibzugriff; `PRAGMA query_only=ON`); `GatewayBootstrap.diagnose_readonly()`; `cli.py::_cmd_gateway_status`/`_cmd_gateway_diagnose` umstellen.
- **Doku im selben Paket:** Read-only-Diagnose in `ARCHITECTURE.md` §14.1.5 und `DESIGN.md` §14.
- **Implementierungsreihenfolge:**
  1. Acquire the snapshot without original writes: offline, take a shared flock on the already-existing stable lock file, copy the DB and any existing WAL but never SHM into a shielded `0700` temporary directory, and open only that copy with `mode=ro`, `uri=True`, and `PRAGMA query_only=ON`. Online, the same authorized local owner uses the SQLite backup API into a private temporary DB; require the live WAL and SHM to exist before any source connection, keep original DB/WAL bytes unchanged, and document unavoidable SHM read-mark updates. Missing lock, SHM, or consistency guarantees report an incomplete data check and fail closed. Missing DB alone returns `uninitialized` before any lock or copy attempt.
  2. Implement `open_readonly`: missing DB file → status `uninitialized` without file creation; `schema_version < 5` → `migration_pending` without migration. A missing or `pending` `gateway_state['session_metadata_transition']` marker means `transition_pending`; only `complete` permits the new `session_id` joins, and unknown marker values mean `corrupt`. Writing open reports `transition_conflict`, while read-only diagnosis reports `corrupt`. The read-only path never writes markers or metadata.
  3. `diagnose_readonly()` aggregates over the same RO connection: `schema_version`, transition status, `paused`, `messages`, `turns`, `next_message_seq`, `max_message_seq`, session count, recent boots from `gateway_boots`, `recovery_pending`, queue depths per session/lane, and lockfile finding (existence plus PID liveness, read-only). Fields appear only with their own package and are not presented as existing capability early.
  4. `status` and `diagnose` use the approved snapshot path under the [snapshot contract](tooling.md#diagnose). The authenticated living-owner pause/resume channel is a separate later contract; AP-2.5 does not claim to provide that channel.
- **Produktive Verdrahtung (Eingang→Senke):** `bloodclaw gateway diagnose` (Prozess) → `diagnose_readonly()` → Besitzerabfrage oder Diagnosekopie → JSON-Ausgabe; nachgewiesen: kein `gateway.lock` entstanden, `schema_version` unverändert, WAL-Datei unverändert (Bytvergleich/Mtime vor/nach).
- **Fehlercodes/Sicherheitsgrenzen:** `read_only` bei Schreibversuch über die Read-only-Verbindung; `uninitialized`/`migration_pending` als Diagnose-Status, keine stillen Reparaturen; Diagnose gibt keine geheimen Inhalte aus (nur Zähler/Status).
- **Tests (exakte Pfade):** `tests/integration/test_gateway_diagnose_readonly.py` NEU `test_diagnose_creates_no_lock` (Lockfile existiert vor/nach nicht), `test_diagnose_does_not_migrate` (v4-Kopie bleibt v4), `test_diagnose_does_not_write_wal` (WAL-Byts/Mtime unverändert), `test_diagnose_uninitialized_without_creating_db` (Datei existiert danach nicht), `test_diagnose_transition_pending_without_writes` (fehlender/`pending`-Marker, keine neuen Joins und keine Marker-/WAL-Änderung), `test_diagnose_counters_match_storage` (Messages/Turns/Seq/Queue), `test_diagnose_while_other_generation_running` (Diagnose funktioniert trotz gehaltenem Lock der laufenden Generation und blockiert diese nicht); `tests/component/test_gateway_bootstrap.py` NEU `test_diagnose_readonly_before_start`.
- **Negativtests:** Schreibversuch über `open_readonly`-Verbindung → `read_only`/sqlite-Fehler; Diagnose bei korrupter DB → Status `"corrupt"` statt Exception-Traceback im CLI.
- **Acceptance criteria (measurable):** (a) All seven named integration proofs and the added DB/Sidecar no-follow negatives pass against real files and the actual CLI/Storage boundary. (b) `bloodclaw gateway diagnose` beside a second live generation exits 0 and leaves that generation ready without an `already_running` effect. (c) Before/after evidence proves no original lock, DB, or WAL creation or mutation, with only the documented online SHM read-mark effects. (d) Independent review accepts only the waiver-limited development scope; AP-2.6B remains unchecked and no production isolation or Storage/IPC claim is made.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [x] Test-fixture repairs received limited static repair ACCEPT in turn 7. The corrected authorized validation passed, and independent turn 8 returned ACCEPT for limited AP-2.5 development evidence only after recomputing all 12/12 supplied hashes. |
| Befehl | [x] Initial authorized sole-`local.md` rootless run completed once: `uv run --locked pytest -q -p no:cacheprovider tests/integration/test_gateway_diagnose_readonly.py tests/integration/test_no_follow_opens.py tests/component/test_gateway_bootstrap.py tests/component/test_storage.py tests/component/test_cli_gateway.py tests/component/test_config.py`; changed-file Ruff/format and strict production-file Mypy. A second separately authorized attempt executed no checks because `uv` tried to create read-only `/work/.venv`. A third, separately approved corrected attempt used `UV_PROJECT_ENVIRONMENT=/tmp/bloodclaw-venv` and invoked each listed check exactly once under the same isolation. |
| Beobachtetes Ergebnis | [x] **Initial run failed:** pytest exited 1 with **4 failed, 168 passed, 46 subtests passed in 23.94s**. **Intervening route attempt:** all four commands exited 2 before project code because the wrapper used `UV_PROJECTENVIRONMENT` instead of `UV_PROJECT_ENVIRONMENT`; no retry occurred. **Corrected final run passed:** Ruff check exit 0; Ruff format **9 files already formatted**; strict Mypy **3 source files clean**; pytest **168 passed, 50 subtests passed in 23.96s**; sequence/Docker exits 0. Independent turn 8 accepted only the limited development evidence. |
| User-Boundary-Nachweis | [x] **Waiver-limited development only:** the corrected real-CLI/live-gateway and Config/DB/Sidecar no-follow selection passed, including the four repaired non-vacuous subtests. Turn 8 verified the actual boundary and all 12 hashes. Task Docker resources were cleaned and only unrelated `hello-world:latest` remains. Production real-UID isolation, active same-UID swap-restore resistance, Storage/IPC migration, full CI, and production acceptance remain open. |

### AP-2.6 · Exklusiver Besitz und sichere Wiederaufnahme

- **Voraussetzungen/Dateien:** AP-2.3A (Claim-Primitive und Turn-Zeilen) und AP-2.4. Die stabile Sperre aus diesem Paket ist anschließend Voraussetzung für AP-2.5. Dateien: `src/bloodclaw/gateway/bootstrap.py`, `src/bloodclaw/storage/worker.py`, `src/bloodclaw/cli.py` (`claim-legacy`), `tests/component/test_gateway_bootstrap.py`, `tests/component/test_cli_gateway.py`, `tests/component/test_storage.py`, `tests/support/gateway_process.py` (neu).
- **Klassen/Methoden:** `GatewayBootstrap._try_acquire_lock()`, `Storage.register_boot/finish_boot/last_boot/recover_incomplete`. Ein stabiler Sperrpfad pro Installation liegt außerhalb austauschbarer Generationen.
- **Doku im selben Paket:** PE-2-4 Lockformat, Boot-ID und Sperrregel in `ARCHITECTURE.md` §14.1.
- **Implementierungsreihenfolge:**
  1. Generate `boot-<uuid4>` at the start. Before user-data writes, open the stable lock with `O_NOFOLLOW`, require a regular single-link file owned by the current effective UID with mode `0600` and an unchanged inode, use a non-inheritable FD, and hold a nonblocking exclusive Linux `flock` through every writer. Never unlink or replace the file. Contention reports `already_running`; unclear rights or lock semantics block startup.
  2. Immediately after flock and before migration, write JSON `{boot_id,pid,started_at}` with truncate, complete writes, and fsync. A legacy numeric PID lock blocks while that PID is alive; a provably dead PID may be replaced and reports `stale_lock_recovered`. Empty, oversized, or corrupt existing metadata reports `lock:metadata_conflict`. Metadata can describe an attempted boot before DB registration; persistent `gateway_boots` rows remain canonical.
  3. Run `Storage.open()` and exact local-owner verification before boot/recovery writes. Register the current boot with `clean_shutdown=0`; on controlled stop or startup failure finish it before closing storage and releasing the flock. Crash rows remain `ended_at=NULL, clean_shutdown=0` as evidence.
  4. Run recovery in one immediate transaction with lock re-checks. Requeue only unstarted queue rows from proven dead boots. Started dispatches become `failed/outcome_unknown`; open turns of those boots become `failed/boot_lost`. Queue terminal states are `done`/`failed`/`discarded`. Never automatically replay uncertain effects. Leave unclear owners untouched, set `recovery_pending=1`, and block readiness until clarification. Repeated recovery is idempotent.
  5. Persist a validated `boot-…` ID in `begin_turn`; `None` remains only for pre-AP-2.6 primitive compatibility, and the AP-2.7 productive runner must supply a real boot. `GatewayBootstrap.claim_legacy_sessions()` and `bloodclaw gateway claim-legacy` re-verify current OS UID, exact local owner, role/channel, and held lock before and inside the storage claim transaction. Foreign/revoked/non-owner bindings and missing exclusivity report `scope_denied`/`already_running` without UPDATE. Print only the newly claimed count; repeat returns 0.
- **Produktive Verdrahtung:** Sperre → Migration → Boot registrieren → Recovery → Bereitschaft. Alte Metadaten allein beweisen weder Tod noch Besitz.
- **Fehlercodes/Sicherheitsgrenzen:** Bei unklarer Gateway-Exklusivität keine Bereitschaft. Datenbankverbindungen vor dem Freigeben der Sperre schließen.
- **Tests:** In `tests/component/test_gateway_bootstrap.py` zwei echte Prozesse gleichzeitig starten. Genau einer erhält die Sperre. Beschädigte PID-Metadaten dürfen ihn nicht verdrängen. Nach SIGKILL vor und nach Dispatch genau einen sicheren Wiederanlauf bzw. null automatische Wiederholungen nachweisen. Zusätzlich Boot-Historie und sauberen Stop prüfen. Claim-Tests: NULL-only und Idempotenz, fremde UID/revoked/non-owner denied, zweiter Generation ohne Lock keinen Claim, Orphans und bereits zugeordnete Zeilen unverändert, Vorher/Nachher-Sichtbarkeit und reale `claim-legacy`-CLI-Prozesse.
- **Akzeptanzkriterien (messbar):** (a) Crash-Neustart nach gültigen Metadaten ohne manuelles Löschen erfolgreich, vor und nach Dispatch. Mehrdeutige leere/korrupte Pre-Metadata-Dateien bleiben fail closed und erfordern ausdrückliche Operator-Klärung (Owner-Ausnahme). (b) Lebender Besitzer wird zu keinem Zeitpunkt verdrängt. (c) `gateway_boots` reflektiert jeden Start/Stop.
- **Sequencing exposure:** Until AP-2.5, `status`/`diagnose`/`pause`/`resume` still call the full bootstrap and therefore register boots and run recovery; beside a live lock holder they fail `already_running`. This is temporary package-gated behavior, not a read-only diagnosis claim. An ambiguous empty/corrupt lock metadata file requires explicit operator clarification rather than automatic deletion.
- **Residual low risks:** File ownership uses effective UID and principal binding uses real UID; the accepted deployment is non-setuid, and any setuid deployment requires a new identity review. Stop notes can be invisible when the primary error was already printed, although the primary code and exit remain intact. Crash boots are intentionally re-scanned, so `recovered_boots` can count historical evidence again. Queue row shapes are hand-crafted until AP-2.7; its next-action CAS must set `running`, `dispatch_started=1`, `started_at`, and `boot_id` together. Config/DB no-follow remains AP-2.6B, not an AP-2.6 claim. PID reuse remains possible. The owner-accepted create→fsync window can leave an ambiguous pre-metadata file that blocks automatic restart pending operator clarification.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [x] Code `00b5b3eff9add9f2a1aa116a0a454dd69eeeb7d6` (`feat: add gateway boot locking and recovery`). This evidence revision changes only acceptance and audit documentation; its exact hash and CI are recorded in PR #24. Final independent static review found no unaccepted critical/high/medium blocker; the reviewer executed no tests. |
| Befehl | [x] Exact plan command: `uv run --locked pytest -q tests/component/test_gateway_bootstrap.py -k "lock or boot or recovery"`; broader storage/bootstrap/CLI/turn-persistence selection; local Mypy, Ruff check/format, isolated S scan, repository/diff checks, and real manual process smoke. Laptop-2 verified a `git archive` of exact code `00b5b3e` with locked full offline pytest, Mypy, Ruff check/format, isolated S scan, both eval replays, and the same manual smoke. Both code-CI quality logs were inspected. |
| Beobachtetes Ergebnis | [x] Exact plan command: **44 passed in 9.36s**. Broader focused selection: **120 passed, 19 subtests passed in 19.80s**. Local Mypy **29 source files** clean; Ruff check/format **65 files** clean; isolated S scan and repository/diff checks passed. Laptop-2 under CPython **3.12.3**: **322 passed, 1 skipped, 81 subtests passed in 14.52s**, Mypy **29** clean, Ruff/format **65 files** clean, isolated S scan clean, both replays **3/3**, and marker `laptop2_ap26_verify_ok`. Code CI: **14/14 checks**; quality runs [52260154476](https://github.com/pierelucas/BloodClaw/actions/runs/52260154476) (push) and [52260164476](https://github.com/pierelucas/BloodClaw/actions/runs/52260164476) (pull request) logged CPython **3.12.16**, **322 passed, 1 skipped**, Mypy **29** clean, repository replay **3/3**, wheel/zip/installed eval **3/3**, installed system test **OK**, and `wheel_smoke_ok`. |
| User-Boundary-Nachweis | [x] Real separate CLI/support processes from a foreign CWD with synthetic UID 1000 and temporary roots proved fresh-process SIGKILL recovery before and after dispatch, NULL-only/idempotent claim, and no automatic replay of an uncertain dispatch. Local and Laptop-2 marker: `ap26_recovery_cli_smoke_ok uid=1000 claim=1/0 unstarted=requeued dispatch=outcome_unknown+boot_lost restarts=2`. Ambiguous pre-metadata files remained fail closed. Local/remote disposable-directory counts and helper-process counts after cleanup were all **0**. No production data or live service was used. |

### AP-2.6B · No-follow Config- und Datenbank-Öffnungen

**Implementation and test scope:** `src/bloodclaw/storage/boundary.py`, `src/bloodclaw/storage/listener.py`, `src/bloodclaw/storage/launcher.py`, `src/bloodclaw/storage/worker.py`, `src/bloodclaw/config/loader.py`, `src/bloodclaw/gateway/bootstrap.py`, `src/bloodclaw/cli.py`, `pyproject.toml`, `tests/component/test_storage_boundary.py`, `tests/component/test_storage_listener.py`, `tests/component/test_storage_launcher.py`, `tests/support/storage_launch_probe.py`, `tests/integration/test_no_follow_opens.py`, `tests/component/test_gateway_bootstrap.py`, `tests/component/test_cli_gateway.py`. See `ARCHITECTURE.md` §14.1 and `DESIGN.md` §14. The storage ADR owns the additional production gates.

**Current environment:** The prior test host has been retired. See [owner decisions](ap-02-06b-storage-boundary.md#owner-decisions) for disposal status. Historical execution records do not authorize a new target. Follow the [test location rules](../CONTRIBUTING.md#test-location).

- **Status (2026-12-28): limited synthetic two-UID boundary/handshake and Slice 1 component scope accepted; the later r2 evidence run failed closed and its separate recovery is closed; production AP-2.6B is not accepted.** Approved r2 provisioning passed once, the evidence run failed at first worker start, and the old approved cleanup stopped before deletion. Turns 18–21 established the defects and accepted a separate recovery artifact; after explicit owner approval, one recovery and independent absence/retention checks completed exit 0, and turn 22 accepted recovery closure only. The listener process-scan fix, cleanup production fix, and new real evidence package remain separate authorization gates. AP-2.5 and AP-2.7 must not build on the current SQLite open path. Owner decision 14 later superseded this restriction only for separately approved waiver-limited development on disposable synthetic same-UID roots; production use remains unaccepted. Older cleanup revisions remain blocked for reuse.
- **Canonical evidence:** [the storage-boundary ADR](ap-02-06b-storage-boundary.md) owns the decision, r2 failure/recovery status, and acceptance status; [the execution-evidence document](ap-02-06b-execution-evidence.md) owns only the earlier turn-8 curated payloads and remains byte-identical; the ADR-named hashed r2 recovery dossier owns the later recovery payload references.
- **Blocking evidence:** main-agent strace on SQLite 3.45.1 observed proc-fd `readlink` followed by pathname `openat` for the main DB. A real `Storage` swap-restore probe returned success after one `_migrate()` and four verification calls while outside WAL/SHM files grew from zero to 189552/32768 bytes. Post-checks therefore cannot satisfy the literal guarantee against active same-UID swap-restore.
- **Owner-selected boundary:** a distinct storage UID exclusively owns the mode-`0700` data root. The gateway uses typed Unix-socket IPC with exact `SO_PEERCRED` peer-UID checks in both directions and never opens the mutable DB or sidecars directly. The worker validates its identity/root and migrates before accepting commands. Missing or ambiguous isolation reports `storage:isolation_unavailable` with no in-process fallback.
- **Authorized evidence:** the versioned, bounded handshake spike, a separately approved digest-pinned synthetic two-UID deployment on Laptop-2, and the owner-approved Slice 1 with standard budget. Slice 1 publishes a listener only in disposable component tests; no existing `Storage` methods moved behind IPC and no production bootstrap/CLI wiring is claimed.
- **Real synthetic result:** provisioning ended with `provision_ok`; the run ended with all six attack-denial markers, `attack_gateway_ok`, `boundary_attacks_ok`, `two_uid_boundary_ok`, and exit 0. Snapshot comparisons passed; all three units returned `success`/0; journal handshake and unrelated-denial markers were independently confirmed; sentinel hashes and artifact absence checks passed. Review turn 8 accepted this limited evidence, not production migration.
- **Cleanup defect and recovery:** cleanup revision `9f3d61801dada1ad78b4871295fd422a189b009e69ec49c988e4950bf698a53f` hit the special Bash `GROUPS` array and stopped before deletion; it remains blocked for reuse. Corrected revision `2ebe33b7bb64958ae5c21531bb6464b649cb1a1b0ef042139f6b495f5980d0e7` added a non-special array name, per-iteration validation, digest regeneration, and hostile-`GROUPS` regression. After separate owner approval it completed provisioning, the boundary run, and full cleanup on Laptop-2 with independent absence checks; review turn 10 accepted that exact real root-boundary cleanup proof only, not production AP-2.6B.
- **Rejected alternatives:** more post-checks, path confinement alone on a shared filesystem, and in-memory full-image publication that does not preserve multi-connection and crash-atomicity contracts. The native fd-pinned VFS remains unselected because of ABI, packaging, and test scope.
- **Experimental config work:** the private dirfd config I/O and guarded `renameat2` publication are checkpointed candidate work on this branch, not an accepted AP-2.6B package. Slice 1 reuses their generic no-follow walk and no-replace rename without changing existing private-config behavior. Pre-AP-2.6B `0755` config parents/data roots require explicit owner-verified `0700` migration; no automatic chmod occurs.
- **Slice 1 local implementation:** `storage/listener.py` and explicit `bloodclaw-storage-v2` handshake implement identity/process/root/.tmp checks, `SQLITE_TMPDIR` and `TMPDIR`, `PRAGMA temp_store=FILE`, exact-schema migration before publication, temporary-socket `RENAME_NOREPLACE`, stale-destination preservation, and exact-inode clean unlink. The rejected proc-fd/post-check opener and its DB-specific tests were removed; all nine Config negative tests remain. Bootstrap/CLI, typed commands, and recovery/claim remain unwired. The requested checkpoint push does not authorize merge, production cutover, or further remote actions.
- **Slice 1 local evidence:** boundary/listener **44 passed, 14 subtests**; Config **26 passed, 4 subtests**; Storage **65 passed, 19 subtests**; bootstrap/CLI **53 passed**. Final combined post-format/post-review selection: **188 passed, 37 subtests passed in 19.84s**. Strict Mypy **31 source files**, Ruff check/format **7 changed Python files**, and `git diff --check` are clean. These are component results under the current unprivileged UID with injected peer identities, not real two-UID, production user-boundary, root, live, or CI evidence. Independent review turn 14 returned **ACCEPT with no Slice-1 blockers** after read-only end-to-end review; the reviewer executed no tests.
- **Slice-1 evidence draft static review:** independent review turn 15 returned CONDITIONAL for three orchestration blockers and final-scan provenance. Corrections changed evidence tooling only; the 34 turn-14-accepted source files remain byte-identical. Review turn 16 returned **ACCEPT for the corrected local draft only**, with 54 total files, 42 package files, 40 manifest entries, 8 review entries, 14 passing harness tests, and clean Ruff/strict Mypy for 8 Python files. Frozen manifest SHA-256 is `49e160f3e3ac64b26938e9e2fb346a754b2c562ad427b7429145e56aa477b54f`, approval SHA-256 is `af8be74ea3e40fc1f2980925f59d4272af27bd741022aa82f6020c4150d42fb6`, and final-digests SHA-256 is `9e1d2467ef88b397b321290025f2f739a880676ee94d5d52dfc5c8f1d4b1d35a`. Read-only preflight for this turn-16 package later stopped at the non-synthetic GID 985 conflict before transfer or system changes; no provisioning, evidence execution, cleanup execution, or live test occurred. Its execution approval was superseded by the owner-selected r2 replan below. Residual LOW observations are nonblocking and fail closed.
- **Replanned r2 identity-block static review:** after read-only Laptop-2 preflight found a non-synthetic group at GID 985 and stopped before transfer or changes, the owner selected a fresh ID block. Read-only selection found 980–984 free with no associated processes. The r2 roles are gateway 980, storage 981, IPC 982, unrelated 983, and wrong peer 984. A reviewed single-pass simultaneous codemod changed 126 occurrences in seven evidence-tooling files; the 34 source files and the turn-16 bundle remain byte-identical and preserved. Independent review turn 17 returned **ACCEPT for the r2 static draft only**, with 16 passing harness tests, `identity_block_audit_ok:980-984`, and clean Ruff/strict Mypy for 8 Python files. Frozen r2 manifest SHA-256 is `8c994a490828116dcb49ad62888d72bf759e18e566ccf3f23e58d81495e0c435`, approval SHA-256 is `518da84475f06bcba4b01673ebd25e34e86dadf88e55aa21ee6c81ed1db327f8`, and final-digests SHA-256 is `77c20fa9ecfc69f6a27ada631db0e62151c1a8d6f4304019aeabf932f799ac20`. At that gate the foreign GID 985 was unmodified and no transfer, provisioning, evidence execution, cleanup execution, live test, commit, push, or merge had occurred. Later approved events below do not change these frozen digests.
- **R2 real execution and failure:** the separately approved provisioning completed exit 0 once. The evidence run completed exit 1 once at first worker start with `socket_timeout:present` and no success marker; the approved old cleanup completed exit 1 once at `cleanup_conflict:sentinel-mount-check` before deletion. Neither was retried. Turn 18 confirmed the same-UID `ps` child self-denial before temp/SQLite/publication and the cleanup mount-rc inversion/latent error-to-allow mapping. It also ruled the run's stale-destination scenarios vacuous as destination proof. The failed run is not evidence acceptance.
- **Recovery review and closure:** turn 19 rejected verifier ordering, file-set collation, and SSH-stdin execution; turn 20 confirmed those shell findings closed but required the full failure matrix; turn 21 accepted the exact revised set and reproduced all 19 non-destructive markers. After explicit owner approval naming the operational digests, preflight, transfer verification, install, one recovery, and separate absence/retention checks completed exit 0 exactly once. Independent absence proved synthetic resources absent and foreign GID 985/evidence/staging/approval/owner/root/staged recovery copies retained; all 16 evidence files compare byte-identical. Turn 22 returned **ACCEPT for recovery closure only**. The ADR section `Failed r2 execution and recovery closure` owns the exact operational digest set and hashed dossier references.
- **R3 execution checkpoint:** Phase A and B1 completed exit 0 once each. B2 completed exit 1 once at `private_snapshot_conflict:main-during:vtmp`, with no success marker, retry, B3, C, D1, D3, or cleanup. Independent turn 28 and local SQLite 3.45.1 probes established that the unit allowed SQLite to cache `/var/tmp` before the listener's in-process temp-environment assignment; the sort probe therefore created and unlinked temp files outside the intended root. Failed resources and evidence remain retained. The owner chose to stop and continue later. Any r4 correction, recovery, or retry requires new exact digests, independent review, fresh read-only verification, and explicit owner approval. The ADR owns the failure-record and capture-manifest hashes.
- **R4 launcher development checkpoint (2026-12-29):** the uncommitted diff based on `7a7ab39` adds an unwired `bloodclaw-storage` development entry point and moves runtime/temp preparation before the first SQLite import. It rejects preloaded `sqlite3` and `_sqlite3`, pins runtime validation before `.tmp` creation and environment assignment, preserves nonzero cleanup failures without a second cleanup attempt, and returns idle only from the exact `accept()` call. The real `launcher.main()` probe observed unlinked file-backed sort descriptors under `/proc/self/fd` with full inode/metadata snapshots. Final focused result on CPython 3.12.12/SQLite 3.40.1 in the authorized rootless container: **148 passed, 47 subtests passed**; Ruff/format on five changed Python files and strict Mypy on two source files passed. Independent reviews 1 and 2 returned limited-scope BLOCKING findings; after nested cleanup and accept-only timeout corrections, independent review 3 returned **ACCEPT for the limited r4 development scope only**. A later owner-authorized static post-accept process revalidation and its focused component test remain unexecuted; independent real-UID review subsequently returned **ACCEPT for limited static review scope** for the exact digests recorded in the ADR. The earlier ACCEPT and 148-test result apply only to the previous listener bytes, and no execution or production approval is inferred. Three broader CLI subprocess checks remain pending because the container UID has no home and their helpers omit `HOME`; no failed check was bypassed. This is same-UID synthetic component evidence, not production acceptance. See the [ADR r4 checkpoint](ap-02-06b-storage-boundary.md#r4-launcher-development-checkpoint-2026-12-29).
- **Current production gate:** recovery closure proves neither a real worker start nor OS-level wrong-peer `SO_PEERCRED` denial, active attacks, SQLite temp containment, typed commands, receipts, dual-lock/recovery/claim, or production wiring. A new package must reuse and re-prove the existing direct-`/proc` real/effective-UID scan without weakening rogue same-UID/child detection, cover exit/permission/malformed-input and per-accept negatives, and use output-based exact-mount cleanup checks with real file-bind-mount and rc/output tests. New digests, independent review, and explicit owner execution approval would be required before any retry; owner decision 13 currently prohibits that retry, and decision 14 grants no real-UID execution approval.
- **Akzeptanzkriterien:** the literal boundary must be implemented and proven at the real production boundary, including listener ownership, OS-level `peer_denied`, active worker-side outside-write negatives, and the corrected cleanup; existing migration, multi-connection, crash-recovery, CLI, packaging, independent-review, and CI evidence must remain green. Only then may production AP-2.5/AP-2.7 acceptance or Phase 2 closure be claimed. Owner decision 14 permits separately approved limited development earlier without satisfying this production criterion.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] No accepted production revision. Slice 1 is a checkpointed coherent branch package accepted only for its limited scope in review turn 14. The separate recovery artifact was accepted in turn 21 and recovery closure in turn 22; neither is a production revision. Earlier synthetic package manifest `901e26cdfe1f563d5aebbcbabc828bc3b0b90f76ee156fb63ef71af72be8c7c5`; earlier curated evidence document `549b41886676f0d28cb73020ce4bd7f8251f701c5113ac5e1121868b7da6d0e8` |
| Befehl | [x] Earlier synthetic provisioning/run, independent post-run checks, and validated manual recovery recorded in the evidence document. [x] Slice 1 local focused pytest, strict Mypy, Ruff check/format, and diff checks recorded in the ADR. [x] Owner-approved exact recovery preflight, transfer verification, install, one run, and separate absence/retention check, each exit 0 once; turn 22 independently verified hashes, marker order/counts, and 16/16 evidence equality. [ ] New direct-`/proc` worker/mount-check package, real listener/CLI/packaging boundary, and authorized retry |
| Beobachtetes Ergebnis | [x] Earlier limited synthetic boundary/handshake accepted in turn 8. [x] Slice 1 local component results recorded above. [x] R2 provisioning passed once; evidence run and old cleanup failed closed once each; approved recovery and independent absence/retention then passed once, with turn-22 recovery-closure ACCEPT. [ ] Production Storage/IPC migration and deferred production negatives remain open |
| User-Boundary-Nachweis | [x] Earlier real synthetic two-UID OS boundary on Laptop-2. [x] Slice 1 real AF_UNIX component sockets only, with no production user-visible claim. [x] Separate real root-boundary recovery with independent absence/retention proof and byte-identical retained evidence; this closes cleanup only. [ ] Production listener/CLI proof, OS-level `peer_denied`, and active worker-side outside-write proof |

### AP-2.7 · Begrenzte FIFO-Queues und faire Sessionplanung

- **Prerequisites/files:** AP-2.3A, AP-2.4, AP-2.6, and limited-scope AP-2.5 development acceptance under owner addendum 3. Approved production edits: `src/bloodclaw/gateway/queue.py` (new), `src/bloodclaw/core/turn.py`, `src/bloodclaw/storage/worker.py`, and `src/bloodclaw/config/loader.py`. Approved test edits: `tests/component/test_gateway_queue.py` (new), `test_turn.py`, `test_storage.py`, `test_config.py`, `test_gateway_bootstrap.py`, `test_cli_gateway.py`, and `tests/integration/test_gateway_diagnose_readonly.py`. `gateway/bootstrap.py`, `cli.py`, `tests/support/gateway_process.py`, `tests/integration/test_no_follow_opens.py`, and `tests/integration/test_turn_persistence.py` remain unchanged; any additional required file stops for separate approval.
- **Waiver-limited development boundary:** Production AP-2.6B real-UID proof remains DEFERRED and is not satisfied by this package. The expanded component scope and exactly one later rootless route are approved; independent static ACCEPT is required before that run, and independent evidence review is required before limited acceptance. Use the existing same-UID Storage path only in disposable synthetic roots; preserve every principal, scope, recovery, pause, transaction, fairness, CAS, and negative criterion below. This package receives no production isolation claim and authorizes no typed Storage/IPC cutover, new in-process fallback, live dispatcher, joint AP-2.3B/AP-2.8, merge/release, or Phase 2 closure.
- **Klassen/Methoden:** `SessionScheduler`, `QueueItem` und `GatewayTurnRunner` gemeinsam in `gateway/queue.py` (neu); `TurnEvent` in `core/turn.py` mit Produzent `run_turn` und Konsument `GatewayTurnRunner` im selben Paket einschließlich Reihenfolge-Tests. Storage-Persistenzprimitive `insert_queue_item/next_queue_item/set_queue_item_state/pending_count`; öffentliche Dispatch-Eingänge ausschließlich `SessionScheduler.submit/next_action/complete`. `submit` und die Turn-/Queue-Completion werden als genau eine Storage-Immediate-Transaktion über typisierte Storage-Unit-of-Work-Methoden ausgeführt, nicht als lose komponierte Einzelcommits.
- **Doku im selben Paket:** PE-2-2 `gateway.queue.max_depth` und Control-Lane in `ARCHITECTURE.md` §4 und `DESIGN.md` §13.
- **Current component boundary:** `QueueItem` is owned by `storage/worker.py` and re-exported by `gateway/queue.py`. Typed `submit_queue_item` and `claim_next_queue_item` units of work prevent private-connection access or loose multi-commit composition. `TurnInput` carries optional message/queue metadata, and `GatewayTurnRunner` uses `record_turn(..., queue_id=...)` for atomic completion. Scoped `queue_depths` flows through the existing stats dictionary without bootstrap or CLI edits. Typed `[gateway.queue] max_depth` is proven at the component caller boundary only. Live dispatch and principal-scope control-lane rate enforcement remain explicit residuals; no production runtime effect is claimed.
- **Implementierungsreihenfolge:**
  1. `SessionScheduler.submit` beauftragt genau eine Storage-Transaktion. Principal und Session prüfen, `accept_message` ausführen, bei Duplikat ohne neues Queue-Item enden. Bei gefüllter Lane `queue_full` mit vollständigem Rollback, sonst `insert_queue_item`. Die zulässige Lane bestimmt der Dispatcher, niemals der Sender.
  2. `SessionScheduler.next_action(active_session_ids)`: zuerst ältestes `queued`-Item der Control-Lane (global, `enqueued_at` aufsteigend); sonst Round-Robin über die Sessions mit `queued`-Normal-Items (Rotationszeiger im Scheduler-Speicher, Neustart beginnt bei der ältesten Session), wobei Sessions in `active_session_ids` übersprungen werden (ein aktiver Turn je Session); Item in demselben CAS aus `queued` auf `running`, `dispatch_started=1`, nicht-leeres `started_at` und eine gültige `boot_id` setzen; kein Schreibzugriff über Modellaufrufe hinweg.
  3. `complete(queue_id, state, error_code)`: terminaler CAS aus `running`; `done`/`failed`/`discarded`.
  4. Crash nach Message-Insert, vor Queue-Insert injizieren. Nach Neustart ist die Nachricht erneut annehmbar. Crash nach Commit liefert genau ein Queue-Item. Gleichen Nachweis bei Überlauf und erneuter Zustellung führen.
- **Produktive Verdrahtung:** Gateway → `submit` → atomare Annahme → `next_action` → Runner → `complete`. Empfang erst nach Commit quittieren.
- **Fehlercodes/Sicherheitsgrenzen:** `queue_full` (sichtbar, ohne Verdrängung); `scope_denied`; CAS auf `queued`→`running` verhindert Doppelverarbeitung nach Neustart; keine Locks über Modellaufrufe (Scheduler hält nur kurze DB-Transaktionen, AGENTS.md Regel 9).
- **Tests (exakte Pfade):** `tests/component/test_gateway_queue.py` NEU `test_fifo_order_per_session`, `test_queue_full_visible_rejection` (Tiefe bis `max_depth`, nächster Submit → `queue_full`, Bestand unverändert), `test_round_robin_fairness` (zwei Sessions mit je 3 Items → abwechselnde Abarbeitung, keine Session verhungert), `test_control_lane_preempts` (Control-Item wird vor älteren Normal-Items gezogen), `test_one_active_turn_per_session` (Session mit `running`-Item liefert kein zweites), `test_duplicate_message_exactly_one_queue_item` (Dedup vor Enqueue), `test_cas_prevents_double_claim` (zwei Scheduler greifen auf dasselbe Item → genau einer erfolgreich), `test_pause_epoch_invalidates_pending_work`, `test_pause_aborts_running_turn`.
- **Negativtests:** Überlauf verdrängt keine bestätigte Nachricht (Bestand vorher/nachher identisch); `next_action` auf leerer Queue liefert `None` ohne Fehler; verwaistes `running`-Item aus totem Boot wird erst nach AP-2.6-Recovery wieder `queued`.
- **Akzeptanzkriterien (messbar):** (a) Alle Queue-Tests grün gegen echte SQLite. (b) Fairness-Test belegt abwechselnde Bedienung über ≥ 6 Items. (c) Doppelte Nachricht erzeugt genau einen Turn (BUILD_PLAN-Abnahme) — durch `test_duplicate_message_exactly_one_queue_item` und den End-to-End-Lauf in Abschnitt 9.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] **Independent turn 11 BLOCKING:** recovered unclean boots pass the active-boot check, and pause is not fenced across claim/runner registration/completion. Repair strategy approval is required; no dynamic validation has run. |
| Befehl | [ ] After static ACCEPT only: one rootless Ruff/format sequence on changed Python files; strict Mypy on `queue.py`, `turn.py`, `worker.py`, and `config/loader.py`; pytest on `test_gateway_queue.py`, `test_turn.py`, `test_storage.py`, `test_config.py`, `test_gateway_bootstrap.py`, `test_cli_gateway.py`, `test_gateway_diagnose_readonly.py`, `test_no_follow_opens.py`, and `test_turn_persistence.py`. |
| Beobachtetes Ergebnis | [ ] No dynamic AP-2.7 result yet. The single approved run has not started; any failure stops without retry. |
| User-Boundary-Nachweis | [ ] Pending: real-SQLite two-session/full-queue/duplicate evidence, fair rotation, control preemption, pause abort, scoped depth, and read-only before/after files. Live dispatcher and principal-scope control-rate enforcement remain excluded/open. |

### AP-2.8 · CLI-Verdrahtung, Dokumentationsabgleich und gemeinsamer AP-2.3B-Abschluss

**Zusätzliche Abnahme** — Vor dem Abschluss den Workspace über die gemeinsame Einrichtungsroutine initialisieren und den nach Neustart fortgesetzten Dialog prüfen. [Vertrag W](coverage.md#w--workspace-und-identität).

- **Voraussetzungen/Dateien:** AP-2.3A–AP-2.7; AP-2.3B ist Vertragsbestandteil dieses gemeinsamen Pakets, keine separate Voraussetzung. Dateien: `src/bloodclaw/cli.py`, `tests/integration/test_gateway_message.py` (neu), `ARCHITECTURE.md`, `DESIGN.md`, `COMMANDS.md`; `BUILD_PLAN.md` und `first_build/README.md` bleiben unverändert.
- **Klassen/Methoden:** `_cmd_gateway_status`/`_cmd_gateway_diagnose` geben die erweiterte Read-only-Sicht aus (Boot-Historie, Recovery, Queue-Tiefen); `pause`/`resume` unverändert über vollen Bootstrap. Neu ist `_cmd_gateway_message` für `bloodclaw gateway --config <path> message --fixture <absolute-path> --fixture-root <absolute-path>`: genau ein explizit autorisierter Root pro Aufruf; symlink-aufgelöste reguläre `*.json`-Datei innerhalb dieses Roots, maximal 1 MiB, anschließend vorhandene `load_fixture`-Validierung. Treibender Principal ist ausschließlich der gebootete lokale Owner. SessionKey ist `("offline", "cli", fixture.name, "")` für alle Turns; Message-ID ist `msg-` + der vollständige kleingeschriebene Hex-SHA-256 über die UTF-8-Bytes von `fixture.name + "\0" + str(zero_based_turn_index)`. Turns laufen sequenziell mit je eigenem vorhandenem `ScriptedModel` über `SessionScheduler.submit` → `next_action` → `GatewayTurnRunner` → atomare Turn-/Queue-Completion. Erster Fehler oder erstes Duplikat stoppt den Lauf ohne automatische Nachholung; PAUSED vor Submit/Model → `gateway_paused`, Queue-Überlauf → sichtbarer `queue_full` mit vollständigem Rollback. Kein Netzwerk, Provider-Wechsel oder neuer Dummy-Model-Adapter.
- **Doku im selben Paket:** Nur abschließender Link-/Konsistenzcheck; die semantischen Änderungen wurden bereits in AP-2.1–AP-2.7 synchronisiert.
- **Abschließende Konsistenzprüfung:** Die semantischen Doku-Änderungen wurden bereits in den jeweiligen Implementierungspaketen synchronisiert; dieser Schritt prüft sie nur noch vollständig.
  1. CLI-Ausgabe erweitern und im PR mit Prozessprotokoll belegen.
  2. **PE-2-1:** `ARCHITECTURE.md` §14 „Deployment und Datenbesitz" um den Verweis auf `storage/migrations.py` als Migrationsregister ergänzen (Datei gehört zur Zielstruktur `first_build/README.md` §4).
  3. **PE-2-2:** `DESIGN.md` §13 um `gateway.queue.max_depth` (Default 32, Bereich 1–1024) und die Control-Lane Semantik ergänzen; `ARCHITECTURE.md` §4 Nebenläufigkeit bleibt maßgeblich und wird nicht abgeschwächt.
  4. **PE-2-3:** `ARCHITECTURE.md` §11.3 und `DESIGN.md` §13 dokumentieren: top-level `paused` ist deprecated, wird einmalig transaktional nach `gateway_state` migriert und danach mit `legacy_pause_conflict` abgelehnt; kanonisch ist ausschließlich `gateway_state`.
  5. **PE-2-4:** Lockfile-Format (JSON mit `boot_id`/`pid`/`started_at`) und Sperrregel in `ARCHITECTURE.md` §14.1 Punkt 2/4 synchronisieren.
  6. **PE-2-5:** `messages.seq` als global monotoner Cursor aus `gateway_state['next_message_seq']` (transaktional mit dem Insert, Backfill aus `rowid`) in `ARCHITECTURE.md` (Review-Cursor/§7.8-Kontext) synchronisieren.
  7. Fortschritt ausschließlich in dieser Checkliste und im PR-Nachweis führen; `BUILD_PLAN.md` bleibt unverändert.
- **Produktive Verdrahtung:** Doku im selben PR wie Code (AGENTS.md Regeln 8/17).
- **Fehlercodes/Sicherheitsgrenzen:** keine Abschwächung bestehender Sicherheitsanforderungen.
- **Tests (exakte Pfade):** `git diff --check`; `python3 .github/scripts/check.py "$(git branch --show-current)"`; vollständiger Abschlusslauf gemäß Abschnitt 10; neu `tests/integration/test_gateway_message.py` mit echten CLI-Prozessen: Fixture-Message persistiert User/Assistant/Tool und Queue-Abschluss, Neustart + read-only `diagnose` zeigt identische Zähler, erneutes Fixture erzeugt weder Model-Aufruf noch Message/Turn/Queue-Zuwachs, relative/fehlende/ungültige Fixture-Pfade, Root-Escape und Symlinks, PAUSED, Queue-Überlauf, Multi-Turn-Stopp und fremder Scope fail closed.
- **Negativtests:** Check-Skript beanstandet tote Links.
- **Akzeptanzkriterien (messbar):** (a) PE-2-1–PE-2-5 synchron. (b) Abschlusslauf grün inkl. aller neuen Suiten. (c) PR enthält alle Boundary-Nachweise.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `git diff --check && python3 .github/scripts/check.py "$(git branch --show-current)"` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] Echter `bloodclaw gateway --config <temp> message --fixture <abs> --fixture-root <root>`-Prozess persistiert eine synthetische CLI-Nachricht über die reale Queue/Runner-Kette; neuer Prozess + read-only `diagnose` nach Neustart bestätigt Turn-/Message-/Queue-Zähler; Duplikat beweist keine erneute Ausführung. Reine Dokuanteile referenzieren zusätzlich die Nachweise aus AP-2.1–AP-2.7 |

## 9. End-to-End-Abläufe

1. **Eingang** — Verifizierte Identität → `submit` (Dedup, Message, Queue im selben Commit) → `next_action` → Runner → gemeinsamer Turn-Abschluss.
2. **Überlauf** — `queue_full` hinterlässt weder eine neue Message noch einen verbrauchten Dedup-Schlüssel. Erneute Zustellung nach Entlastung ist möglich.
3. **Fehlerpfad fremder Scope:** Principal B liest Session von A → `scope_denied` bzw. leere Ergebnismenge bereits in SQL; keine Existenzpreisgabe.
4. **Abbruch/Pause:** `bloodclaw gateway pause` → Transaktion `paused='1'` plus erhöhte `pause_epoch` → neue Dispatches/Zeitgeber gesperrt → Pause-Hooks brechen laufende Aufrufe ab und entwerten ausstehende Bestätigungen; autorisierte Wiederaufnahme bleibt über die Control-Lane möglich; Neustart hebt die Pause nicht auf und Resume belebt alte Aufrufe nicht wieder.
5. **Neustart nach Crash** — Wiedererlangte Betriebssystemsperre und Recovery nach AP-2.6. Eine unklare externe Wirkung bleibt gesperrt.
6. **Legacy-Pause-Migration:** Alt-Config mit `paused = true` → erster Start migriert transaktional nach `gateway_state`, setzt Marker, schreibt Config ohne Schlüssel → Readiness `PAUSED`; jedes weitere Vorhandensein des Schlüssels blockiert mit `legacy_pause_conflict`.

## 10. High-Throughput-Teststrategie

- **Gebündelte Änderungen:** AP-2.1–AP-2.3A berühren `storage/worker.py` gemeinsam; Änderungen bündeln und in einem Durchgang umsetzen, erst danach die Paketests. Migrationsregister-Änderungen (`storage/migrations.py`, `storage/worker.py`) werden vor den abhängigen Paketen (Queue, Bootstrap) gemergt (`first_build/README.md` §3).
- **Gezielte Paketprüfungen:** genau die Befehle aus den Fortschrittschecklisten; SQLite-Tests immer gegen echte Dateien in `tempfile.TemporaryDirectory`, niemals Mocks (AGENTS.md Regel 12).
- **Abschlusslauf pro PR:** `uv sync --locked`, Ruff check/format auf `. .github/scripts`, Typprüfer, `.venv/bin/pytest -m "not live" --ignore=tests/live` (gesamt), `.venv/bin/bloodclaw eval run --suite tests/fixtures/traces`, plus die Integrations-Suite `tests/integration/test_gateway_diagnose_readonly.py` und `test_turn_persistence.py`; CI-Ergebnisse abwarten, keine Doppel-Läufe.
- **Echte SQLite-Nutzung:** Pflicht für alle Schema-/SQL-/FTS5-/Migrations-/Transaktionstests; Upgrade-Tests bauen v4-Bestände mit echten Inserts auf.
- **Injizierte Zeit/Zufall/Provider:** `created_at`/`enqueued_at`/Boot-Zeiten werden als Parameter injiziert; Sperrergebnis in Unit-Tests injizieren; ein echter SIGKILL-Nachweis bleibt als Prozess-Test in AP-2.6 erhalten. Round-Robin-Rotationszeiger ist injizierbar/reset-fähig für Determinismus.

## 11. User-Boundary-Matrix

| Nutzeraktion | Äußerste Grenze | Umgebung/Viewport | Erwartung | Erforderlicher Beweis |
|---|---|---|---|---|
| `bloodclaw gateway init` + zweimal `status` | CLI-Prozess gegen echte DB | Temp-Datenroot, Linux | Bestehende Dateien bleiben erhalten; `schema_version: 5` | Prozessprotokolle + `test_migration_5_*` |
| `bloodclaw gateway diagnose` neben laufendem Gateway | CLI-Prozess (read-only) | Gleiches Datenroot, zweite Generation läuft | Exit 0, kein Lock-Effekt, keine Migration, WAL unverändert | `tests/integration/test_gateway_diagnose_readonly.py` + Vorher/Nachher-Protokoll |
| `bloodclaw gateway pause`, Prozess neustarten | CLI-Prozess + Neustart | Temp-Datenroot | Pause bleibt aktiv (allein aus `gateway_state`) | AP-2.4 Boundary-Nachweis + Bestandstest |
| Alt-Config mit `paused = true` starten | CLI-Prozess | Temp-Datenroot mit Legacy-Config | Einmalige Migration, Config ohne Schlüssel, Readiness `paused` | `test_legacy_pause_migrated_once` + Prozessprotokoll |
| Gateway nach `kill -9` neu starten | Prozess-Lebenszyklus | Temp-Datenroot | Exklusive Sperre neu erworben, Recovery sichtbar, keine Doppelverarbeitung | AP-2.6 Boundary-Nachweis (echter Kill) |
| Zweite Generation bei lebendem Besitzer | CLI-Prozess | Gleiches Datenroot | `already_running`, Exit 1 | Bestandstest `test_second_generation_rejected` + `test_lock_held_by_other_process` |
| Zwei Sessions, volle Queue, Doppelevent | Gateway-Pfad (Queue) | Injizierte Zeiten, echte SQLite | FIFO je Session, faire Abwechslung, genau ein Turn je Nachricht, sichtbare Überlast | `tests/component/test_gateway_queue.py` + DESIGN-§14-«Queue»-Protokoll |
| Fremder Principal liest fremde Session | Storage-Zugriff über CLI/Gateway | Zwei Scopes | `scope_denied`/leere Sicht, keine Existenzpreisgabe | `test_foreign_scope_invisible` + AP-2.2 Boundary-Nachweis |

## 12. Definition of Done und sitzungsübergreifende Checkliste

**Pakete:**

- [x] AP-2.1 Migration 5 gegen echte SQLite inkl. Upgrade/Interrupt/Idempotenz grün; Code `af7f346`, Evidence `d489067` und 14/14 CI in der AP-2.1-Checkliste.
- [x] AP-2.2 Principals und Owner/Scope vor jedem Zugriff erzwungen und negativ getestet; Code `8171223`, lokale/CLI-/Review-Nachweise und 14/14 CI oben in dieser Checkliste.
- [x] AP-2.3A Storage-Metadaten, atomare AP-2.2-Transition, Seq/Dedup und Turn-Primitive gegen echte SQLite grün; Code `ae99f5e`, Review-, Boundary- und 14/14-CI-Nachweise in der AP-2.3A-Checkliste. Produktives AP-2.3 bleibt offen.
- [x] **AP-2.4:** canonical pause in `gateway_state`, exactly-once transactional legacy migration, and fail-closed conflicts accepted at code `9ba4da2`; local, Laptop-2, real-CLI, independent-review, and 14/14 CI evidence are recorded in its checklist. The evidence-revision hash and CI are recorded in PR #24.
- [x] **AP-2.6:** stable exclusive locking, boot history, atomic crash recovery, uncertain-outcome handling, and explicitly verified legacy claim accepted at code `00b5b3e`; exact local, Laptop-2, real-process, final independent-review, and 14/14 CI evidence are recorded in its checklist. The evidence-revision hash and CI are recorded in PR #24.
- [ ] AP-2.6B production dedicated-worker Storage/IPC boundary, listener ownership, deferred production negatives, and corrected cleanup. Earlier synthetic evidence and Slice 1 component results are accepted only for their stated scopes. The turn-16 bundle remains preserved and unexecuted. The r2 draft received static ACCEPT in turn 17, then its approved evidence run failed closed and its old cleanup stopped before deletion. A separate recovery artifact received turn-21 ACCEPT; after explicit owner approval, one recovery and independent absence/retention checks passed, and turn 22 accepted recovery closure only. The listener process-scan fix, cleanup production fix, new real evidence package, and production acceptance remain open. Owner decisions 13–14 record production real-UID proof as **DEFERRED by explicit owner waiver, not accepted/done** and prohibit r4 execution. The accepted static package plus limited synthetic two-UID evidence is the current checkpoint. Waiver-limited AP-2.5 → AP-2.7 planning is approved only for separately gated development; it does not check this box or unblock joint AP-2.3B/AP-2.8, production cutover, or Phase 2 closure.
- [x] AP-2.5 Read-only diagnosis without lock, migration, or WAL effects, proven with stable flock and backup snapshots. **Limited-scope development acceptance only** under owner addendum 3: the separately approved corrected rootless run passed Ruff/format, strict Mypy, and **168 passed, 50 subtests passed in 23.96s**; independent turn 8 recomputed 12/12 hashes and returned ACCEPT for that limited evidence scope. This is not production acceptance and does not check AP-2.6B or close any production isolation/Storage-IPC gate.
- [ ] AP-2.7 Bounded FIFO queues, fair scheduling, control lane, deduplication before enqueue, and GatewayTurnRunner. Independent turn 11 returned **BLOCKING** for recovered-dead-boot acceptance and missing pause fencing across claim/runner/completion. Repair approval is required; the approved validation run has not started. Live dispatch, principal-scope control-rate enforcement, and production isolation remain open.
- [ ] AP-2.3B/AP-2.8 Joint production package: productive turn/queue wiring, offline fixture-message boundary, restart/dedup proof, and PE-2-1–PE-2-5 documentation synchronization. Remains blocked under owner addendum 3 pending a separate owner decision, even after limited AP-2.5/AP-2.7 development acceptance.

**Migrationen:** Migration 5 an einer Kopie mit anschließendem Neustart geprobt (Protokoll im PR); kein produktiver Umschlag ohne Probe.

**Fixtures:** unverändert aus Phase 1; keine neuen Trace-Fixtures Gegenstand dieser Phase.

**Doku:** `ARCHITECTURE.md` §4/§11.3/§14/§14.1 und `DESIGN.md` §13/§14 synchronisiert; `BUILD_PLAN.md` bleibt unverändert.

**Offene Fremdnachweise:** CI-Gesamtlauf des PR; echter SIGKILL-Wiederanlauf am Betreiberrechner (Prozessprotokoll); Migrationsprobe an einer Kopie eines realen Bestands (sobald ein produktiver Bestand existiert — bis dahin an einer synthetisch befüllten v4-Kopie).

## 13. Rollback, Dokumentationsabgleich und Handoff

**Rollback:** Es gilt der Schema-Rückweg aus Abschnitt 7 (keine automatische Rückmigration): Schreibzugriffe stoppen, Bestand samt WAL über die SQLite-Backup-Schnittstelle sichern, letzte kompatible Code-Version (vor Phase 2) mit verifizierter Sicherung isoliert starten, neuere Änderungen/Löschungen vor Umschaltung abgleichen. Vor jeder Schemaänderung ist die Sicherung und der Wiederanlauf an einer Kopie nachzuweisen (`BUILD_PLAN.md` „Rückweg"). Code-only-Anteile ohne Schema-Wirkung (z. B. CLI-Ausgabe aus AP-2.8) können einzeln per Revert zurückgenommen werden, solange `SCHEMA_VERSION = 5` und die migrierten Daten bleiben. Die Legacy-Pause-Migration ist nicht umkehrbar im Sinne einer Rückübersetzung in die Config — der kanonische Stand bleibt `gateway_state`; ein Return zur Config-Pause wäre eine neue doppelte Wahrheit und ist untersagt.

**Dokumentationsabgleich:** verbindlich gemäß AP-2.8: `ARCHITECTURE.md` §4 (Nebenläufigkeit/Queue), §11.3 (Pause-Legacy), §14 und §14.1 (Lockformat, Boot/Recovery, read-only Diagnose), `DESIGN.md` §13 (`gateway.queue.max_depth`, Pause-Deprecation) und §14 (Queue-/Diagnose-Nachweise). `BUILD_PLAN.md` und `first_build/README.md` bleiben unverändert; die neue Datei `storage/migrations.py` ist als Planungsentscheidung PE-2-1 dokumentiert und von der Zielstruktur gedeckt.

**Handoff (verpflichtend gemäß AGENTS.md Regel 20):** geänderte Dateien (Abschnitt 5), tatsächlich ausgeführte Befehle mit Ergebnissen (Fortschrittschecklisten), Verhalten (Migration 5, Pause-Kanonizität, read-only Diagnose, Stale-Lock/Recovery, Queue/Fairness), Risiken (Backfill bei sehr großen Beständen; PID-Wiederverwendung; Rotationszeiger-Verlust über Neustart ist durch älteste-Session-Start abgesichert), Nebenwirkungen (Schreibzugriffe erhalten künftig Principal-Pflicht — alle Aufrufstellen migriert), Rollback-Pfad (oben), offene Punkte/Blocker (CI-Nachweis, Migrationsprobe am realen Bestand). Keine „fertig"-Behauptung ohne Nachweise.

---

**Bewusste Planungsentscheidungen dieser Phase (mit Doku-Abgleich in AP-2.8):**

- **PE-2-1:** Das Migrationsregister wird in `src/bloodclaw/storage/migrations.py` ausgelagert (Zielstruktur-conform); `storage/worker.py` importiert es. Versionen 1–4 bleiben bytetreu identisch.
- **PE-2-2:** `gateway.queue.max_depth` mit Default 32 (Bereich 1–1024) als konfigurierbare Queue-Grenze je Session und Lane `normal`; Control-Lane ist nicht tiefenbegrenzt, aber ratenbegrenzt über denselben Principal-Scope.
- **PE-2-3:** `GatewayConfig.paused` wird in `paused_legacy: bool | None` umbenannt (gemeinsame Migration aller Aufrufstellen); `save_config` schreibt den Schlüssel nicht mehr.
- **PE-2-4:** Dauerhaft gleicher Sperrpfad mit Betriebssystemsperre. PID und Boot-ID dienen nur der Diagnose.
- **PE-2-5:** `messages.seq` ist ein global monotoner Cursor aus dem `gateway_state`-Zähler `next_message_seq`, transaktional mit dem Insert vergeben; Backfill aus `rowid`. Dies präzisiert die Querschnittsentscheidung „Review-Cursor" aus `first_build/README.md` §7 und ist in `ARCHITECTURE.md` zu synchronisieren.
