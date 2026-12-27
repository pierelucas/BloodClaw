# Phase 6 · Telegram, Signal und optionale Web-UI

## 1. Metadaten

| Feld | Wert |
|---|---|
| Phase | 6 — Telegram, Signal und optionale Web-UI |
| Ist-Status | Offen. Versioniert vorhanden sind aus Phase 5: Gateway-Dienst (`gateway/server.py`, `rpc.py`, `identity.py`), Command-Parser/Dispatcher mit Handlern, Session-Overrides (Migration 8), Provider-Adapter inkl. STT/TTS, `policy/leaks.py::LeakDetector` (`scan`/`redact`). Kanal-Subsystem, Outbox, Pairing, Dokumentextraktor und Web-UI fehlen vollständig. |
| Voraussetzungen | Phase 5 abgeschlossen gemäß `phase-05-local-chat-models.md` (Definition of Done dort). Zusätzlich erwartete Nachweise aus Phase 3: kanonischer Approval-Store aus Migration 6 mit Tabelle `approval_requests(request_id, …, status, policy_revision)` sowie `Storage.decide_approval(request_id, decision, expected_revision)` (CAS) und `Storage.list_pending_approvals()`; aus Phase 2: `gateway/queue.py` (`SessionScheduler`). |
| Reservierte Migration | Gateway-Version **9** — Channel Accounts/Cursors, Outbox, Pairing, Media, Approvals sowie Umbau des bisherigen globalen `message_id`-Primärschlüssels zu `(channel, account, message_id)` inklusive FTS-Rebuild. Nummer nicht änderbar (first_build/README.md §6). |
| Äußerste Produktionsgrenze | Telegram Bot API (HTTPS, Long Polling) und Signal (signal-cli JSON-RPC über Unix-Socket) als echte Transportgrenzen mit simulierten Gegenstellen; optionaler Web-HTTP-Listener (standardmäßig aus); TUI bleibt Bestand. Nachweis am jeweiligen Adapter/Transport, am Gateway-Socket und am Web-Listener. |

## 2. Ziel und Nicht-Ziele

**Messbarer Endzustand:** Zwei Telegram-Konten und zwei Signal-Konten laufen produktiv gegen das Gateway. Eingehende Nachrichten werden atomar im Store dedupliziert (zusammen mit dem Cursor in einer Transaktion), die Identität wird ausschließlich über den Gateway-Identitätsdienst aufgelöst (kein `is_owner` im Adapter), und Freigaben auf Kanal-Flächen sind revisionsgebunden und werden genau einmal verbraucht. Der bisherige globale `message_id`-Primärschlüssel ist zu `(channel, account, message_id)` migriert, der FTS-Index ist neu aufgebaut und zeilengeprüft. Anhänge laufen über den gemeinsamen Dokumentenextraktor in `worker/documents.py` (Text, Markdown, Audio, Bilder). Die Web-UI ist standardmäßig aus; im ausgeschalteten Zustand existiert nachweisbar kein Web-Listener; im eingeschalteten Zustand gelten Auth, Rollen und CSRF-Schutz. Die Phase-6-Befehle aus der Ownership-Matrix (`/channels`, `/topic`, `/activation`, `/pair`, `/image` u. a.) sind registriert und haben Handler im selben Paket.

**Ausdrücklich ausgeschlossen (Nicht-Ziele):**
- WhatsApp, Slack, Discord, XMPP, Matrix, Threema, E-Mail — Phase 7 (Migration 10); deren Adapterdateien werden in Phase 6 nicht angelegt.
- PDF/DOCX/XLSX/OCR-Extraktion — Phase 12 erweitert denselben Registry-Pfad in `worker/documents.py`; Phase 6 liefert Text/Markdown/Audio/Bilder sowie den Vertrag.
- Vollständige Web-UI mit allen DESIGN.md-§2-Ansichten — Phase 6 liefert Server, Auth, Rollen, CSRF und die Kern-Endpunkte (Status, Sessions, Turn, Befehl, Approval); weitere Ansichten folgen mit ihren Phasen.
- Echte Telegram-/Signal-Live-Konten in Tests — nur simulierte Gegenstellen; Live-Tests bleiben opt-in (`pytest -m live`).
- Geräte-Pairing und SSH — Phase 12; `/pair` deckt in Phase 6 nur Kanal-Pairing ab.

## 3. Verbindliche Quellen

| Quelle | Abschnitte | Bedeutung für diese Phase |
|---|---|---|
| `AGENTS.md` | Muss-Anforderungen „Channels“, „Workspace und Befehle“, „UI“, „Autonomie und Freigaben“, „Zusätzliche Schutzgates“ (Leak-Detector); Arbeitsregeln 2, 3, 5, 9, 11–12, 16, 18, 20 | Kanalgrenzen, Freigaberouting, Redaktion vor Zustellung, Nachweisregeln |
| `ARCHITECTURE.md` | §3.2 Schicht 1 (Kanal-Zugriff/Pairing), §3.4 Freigabe-Routing, §3.7 Leak-Detector, §4 „Kanaladapter und Zuständigkeiten“ inkl. Adapter-Tabelle und „Eingang und Versand“, §4 „Befehlsverarbeitung und Telegram“, §14 Workspace-Scoping (Gruppen/Topics) | Verbindlicher Adaptervertrag, Dedup-/Cursor-Regeln, Telegram-Verhalten |
| `DESIGN.md` | §2 Web-UI (optional, standardmäßig deaktiviert, Loopback, Auth), §3 Channels (Telegram inkl. Menü/Buttons/Streaming/Topics, Signal inkl. Token-Antworten, Gemeinsame Kanalverwaltung), §6.2 Freigaben in der Bedienung, §14 Akzeptanzkriterien (Telegram, Befehle, Vertrauensgrenze) | UX-Soll für beide Adapter und die Web-UI |
| `COMMANDS.md` | Kanäle-und-Freigaben-Gruppe, Geräte/Pairing (`/pair`), „Bedienregeln und Kanalgrenzen“ (Telegram-Unterstrich-Normalisierung, Kurzmenü), TUI-Anhänge (`/image`) | Phase-6-Befehlsumfang und Eingangsnormalisierung |
| `BUILD_PLAN.md` | Abschnitt „6 · Telegram, Signal und optionale Web-UI“ inkl. Abnahme; Abhängigkeitszeile „Kanalbetrieb: 6 nach 5, dann 7“ | Restumfang und Abnahme dieser Phase |
| `first_build/README.md` | §1 Nicht-Baseline-Regel, §4 Zielstruktur (`channels/`, `web/`, `worker/documents.py`), §5 Datenbesitz, §6 Migrationsregister (Version 9), §7 Querschnittsentscheidungen (Anhänge: gemeinsamer Vertrag und Basisextraktor in Phase 6; Phase 12 erweitert denselben Pfad; Geräte/Secrets-Mutationen nur lokale TUI), §8 Template, §9 Verbotsregeln | Verbindlicher Rahmen dieser Datei |
| `phase-05-local-chat-models.md` | Abschnitt 4a Ownership-Matrix (Phase-6-Befehle), Abschnitt 6.3 Parser (Bot-Suffix), Abschnitt 6.6 STT/TTS | Vorgeschaltete Schnittstellen und Befehls-Ownership |

## 4. Bestand und Lücken

**Versionierter Bestand (verbindlich, aus Phasen 1–5):**

| Datei | Vorhandene Symbole | Bedeutung für Phase 6 |
|---|---|---|
| `src/bloodclaw/storage/worker.py` | `messages(message_id TEXT PRIMARY KEY, account, channel, conversation, topic, sender, content, created_at)` (Migration 3), `messages_fts` external content + Trigger (Migration 4), `accept_message(IncomingMessage)` mit `INSERT OR IGNORE` auf globalem `message_id`, `get_message(message_id)`, `search_messages(query)`, `SessionKey(account, channel, conversation, topic)`, `session_overrides` (Migration 8) | **Umbau-Gegenstand:** globaler PK wird zu `(channel, account, message_id)`; `accept_message` wird durch atomare Store-Dedup mit Cursor ersetzt; `get_message`-Signatur ändert sich — alle Aufrufstellen (Phase 5: Session-Lifecycle, Export, ContextBuilder) werden gemeinsam migriert |
| `src/bloodclaw/gateway/server.py`, `rpc.py`, `identity.py` (Phase 5) | `GatewayServer.serve/handle`, `RpcMethod`, `PrincipalResolver.resolve_local` | Empfangs- und Versand-RPC für Kanal-Adapter; `PrincipalResolver` wird um Kanal-Bindings erweitert |
| `src/bloodclaw/commands/parser.py`, `dispatcher.py`, `registry.py` (Phase 5) | `parse_command(..., bot_username)`, `CommandDispatcher`, Phase-5-Handler | Kanal-Eingänge nutzen denselben Parser/Dispatcher; Phase-6-Befehle werden registriert |
| `src/bloodclaw/providers/stt.py`, `tts.py` (Phase 5) | `Transcriber`, `Synthesizer` mit lokalen und API-Wegen | Sprachnachrichten (STT) und Sprachantworten (TTS) in Telegram/Signal |
| `src/bloodclaw/policy/leaks.py` (Phase 3) | `LeakDetector` mit `scan()`/`redact()` | Leak-Detector vor jeder ausgehenden Kanalzustellung |
| `src/bloodclaw/tools/dispatcher.py` (Phase 3) | `ToolDispatcher`, `ApprovalRequest(…, revision)`, `ApprovalResponse(outcome, revision)` | Kanalseitige Freigaben binden an denselben revisionsgebundenen Approval-Kontext |

**Belegte Lücken (jeweils zu schließen in dieser Phase):**

1. **Nachrichten-PK global:** `message_id` ist derzeit weltweit eindeutig (Migration 3). Zwei Konten/Kanäle mit gleicher Plattform-Nachrichtenkennung kollidieren; die geforderte Komposition `(channel, account, message_id)` fehlt. FTS ist auf die alte Tabelle gebunden und muss neu aufgebaut werden.
2. **Kein Channel-Vertrag:** `channels/contract.py` existiert nur als unversionierter Entwurf (keine Baseline, siehe unten); es gibt kein versioniertes Protokoll für Identität, Nachrichten-ID, Thread, Medien, Zustellung und Freigabeantwort.
3. **Keine atomare Store-Dedup mit Cursor:** `accept_message` dedupliziert, aber die Cursor-Fortschreibung (z. B. Telegram `update_id`) ist nicht transaktional mit der Nachricht verbunden; In-Memory-Dedup-Listen wären eine zweite Wahrheit.
4. **Keine Gateway-Identität für Kanäle:** `PrincipalResolver` kennt nur lokale OS-UIDs; Sender→Principal-Bindings, Pairing und Allowlists fehlen.
5. **Keine Outbox:** ausgehende Antworten haben keine persistente Versandwarteschlange mit Idempotenzschlüssel und Statusmaschine.
6. **Keine revisionsgebundenen Kanal-Approvals:** es gibt keine kanalseitige Bindung von Freigabeanfragen an Empfänger, Nachricht, Route, Revision und Ablauf mit Exactly-once-Verbrauch.
7. **Keine Adapter:** `channels/telegram.py`, `channels/signal.py` fehlen versioniert.
8. **Kein Dokumentextraktor:** `worker/documents.py` fehlt; Anhänge haben keinen gemeinsamen, isolierten Extraktionspfad.
9. **Keine Web-UI:** `web/server.py`, `web/auth.py` fehlen; es gibt keine Default-aus-Schaltung, die einen Listener nachweisbar unterbindet.
10. **Phase-6-Befehle unregistriert:** `/channels`, `/topic`, `/activation`, `/send`, `/mute`, `/sethome`, `/handoff`, `/pair`, `/image` und die Kanal-Flächen der Approvals fehlen in Registry und Handlern.

**Nicht-Baseline (ausdrücklich):** Unter `src/bloodclaw/channels/` und `src/bloodclaw/web/` liegen unversionierte Entwürfe (`git status: ??`), darunter `channels/contract.py` und `channels/__init__.py`. Gemäß first_build/README.md §1 sind sie keine freigegebene Ausgangsbasis und werden nicht als Nachweis gezählt. Das Zielpfad-Gate gemäß README §1 ist verbindlich: Existiert am Zielpfad unversionierter Bestand, bricht das Paket mit `unversioned_target_conflict` ab und überschreibt nichts. Der Eigentümer muss den Bestand selbst sichern/entfernen oder ausdrücklich eine Übernahme freigeben; erst ein dokumentierter Review mit Diff, vollständiger Verdrahtung und Tests verwandelt das Paket in `MODIFY`. Entwürfe mit In-Memory-Dedup, adapterseitigem `is_owner` oder booleschen Freigaben werden nicht übernommen (Abschnitte 6.1–6.3 definieren die verbindlichen Zielmechanismen).

## 5. Datei- und Änderungstabelle

| Pfad | Aktion | Verantwortung in dieser Phase |
|---|---|---|
| `src/bloodclaw/storage/migrations.py` | MODIFY | Zentrales Register `MIGRATIONS` aus Phase 2 um den neunten Eintrag (Version 9, Index 8) mit kompletter DDL aus Abschnitt 7 erweitern (Accounts, Cursors, Outbox, Pairing, Media, Channel-Approvals; messages-PK-Umbau plus FTS-Rebuild). Kanal-spezifische Zustellregeln sind nicht enthalten — sie sind Version 10 (Phase 7) reserviert |
| `src/bloodclaw/storage/worker.py` | MODIFY | `SCHEMA_VERSION = 9`; `accept_inbound` (atomare Dedup plus Queue und Cursor) ersetzt `accept_message` für Kanäle; `get_message(channel, account, message_id)`; Outbox-/Cursor-/Pairing-/Media-/Channel-Approval-Methoden (Abschnitt 6.7); alle Phase-5-Aufrufstellen von `get_message`/`accept_message` gemeinsam migrieren |
| `src/bloodclaw/channels/contract.py` | ADD (nur bei freiem Zielpfad, sonst `unversioned_target_conflict`) | Verbindlicher Kanalvertrag: `ChannelAdapter`-Protokoll, `InboundEvent` als normalisierte Nachricht, `ChannelCapabilities`, `DeliveryResult`, `ChannelHost`-Protokoll (Abschnitt 6.1) |
| `src/bloodclaw/channels/identity.py` | ADD | `ChannelIdentityService`: Sender→Principal-Auflösung über Pairing/Allowlist im Gateway-Store; Provenance-Bestimmung; fail closed bei Unklarheit (Abschnitt 6.2) |
| `src/bloodclaw/channels/outbox.py` | ADD | `OutboxService`: persistente Versandwarteschlange, Idempotenzschlüssel, Statusmaschine, Pre-Send-Re-Checks, Leak-Detector-Hook (Abschnitt 6.4) |
| `src/bloodclaw/channels/telegram.py` | ADD | `TelegramAdapter`: Long Polling mit `update_id`-Cursor, `setMyCommands` aus der Registry, Inline-Buttons als opake Verweise, Streaming-Preview-Edits, Topics, Medien über `worker/documents.py`, STT/TTS (Abschnitt 6.5) |
| `src/bloodclaw/channels/signal.py` | ADD | `SignalAdapter`: signal-cli JSON-RPC über Unix-Socket, Token-Antworten für Approvals, Gruppen/Kontakte, Medien, STT/TTS (Abschnitt 6.6) |
| `src/bloodclaw/channels/__init__.py` | ADD (nur bei freiem Zielpfad, sonst `unversioned_target_conflict`) | Paketinitialisierung; exportiert den Vertrag, keine Adapter-Logik |
| `src/bloodclaw/worker/documents.py` | ADD | `DocumentExtractor`-Protokoll, `DocumentRegistry`, produktive Basisextraktoren für Text/Markdown/Audio/Bilder; Format-Sniffing an Bytes; Limits; isolierte Ausführung; Phase 12 erweitert denselben Registry-Pfad (Abschnitt 6.8) |
| `src/bloodclaw/providers/adapter.py` | MODIFY | `VisionRoute`-Protokoll aus Phase 5 um die explizit freigegebene Bildanalyse-Erweiterung für `DocumentRegistry` ergänzen; ohne konfigurierte Route bleibt Bildbeschreibung gesperrt |
| `src/bloodclaw/web/server.py` | ADD | `WebServer`: optionaler HTTP-Listener, standardmäßig aus (kein Socket bei `enabled=false`), Loopback-Bindung, Kern-Endpunkte als Gateway-RPC-Proxy (Abschnitt 6.9) |
| `src/bloodclaw/web/auth.py` | ADD | `WebAuth`: Token-Ausgabe in owner-only Datei, Bearer-Prüfung, Rollen-Mapping, CSRF-Validierung (Abschnitt 6.9) |
| `src/bloodclaw/web/__init__.py` | ADD (nur bei freiem Zielpfad, sonst `unversioned_target_conflict`) | Paketinitialisierung ohne Listener-Nebenwirkung beim Import |
| `src/bloodclaw/gateway/bootstrap.py` | MODIFY | Startreihenfolge um Kanal-Adapter (aktivierte Konten) und Web-UI-Gate erweitern: bei `ui.web.enabled=false` wird kein Listener erzeugt; Adapter starten erst nach Bereitschaft des Gateway-Kerns |
| `src/bloodclaw/gateway/server.py` | MODIFY | RPC-Methoden für Kanal-Eingang (intern), Approval-Entscheidungen von Kanal-Flächen, Outbox-Status; Principal-Bindung für Kanal-Verbindungen |
| `src/bloodclaw/gateway/rpc.py` | MODIFY | Neue `RpcMethod`-Werte: `channel.status`, `channel.pause`, `channel.resume`, `outbox.list`, `pairing.list`, `pairing.confirm`, `pairing.revoke` |
| `src/bloodclaw/gateway/identity.py` | MODIFY | `PrincipalResolver` um `resolve_channel(sender_handle, channel, account, conversation, topic)` erweitern (delegiert an `ChannelIdentityService`) |
| `src/bloodclaw/commands/registry.py` | MODIFY | Phase-6-Befehle aus der Ownership-Matrix registrieren: `channels` (Aliase `platforms`, `platform`), `activation`, `send`, `mute`, `topic`, `sethome` (Aliase `set-home`, `set_home`), `handoff`, `pair`, `image`; die TELEGRAM-Fläche wird bei den Befehlen freigeschaltet, die Abschnitt 4a von `phase-05-local-chat-models.md` als Kanal-Befehle führt; `/gateway` bleibt Gateway-Verwaltung (PE-5-2) |
| `src/bloodclaw/commands/dispatcher.py` | MODIFY | Phase-6-Handler: `ChannelStatusHandler`, `ChannelGroupHandler` (`activation`/`send`/`mute`), `TopicHandler`, `HandoffHandler`, `PairingHandler`, `ImageAttachmentHandler`; `ApprovalCommandHandler` um Kanal-Flächen (Telegram-Buttons, Signal-Token) erweitern — derselbe Handler, neue Eingangsnormalisierung |
| `src/bloodclaw/commands/parser.py` | MODIFY | Telegram-Normalisierung: registrierter Name mit Bindestrich akzeptiert Unterstrich-Schreibweise (`/reload_skills` für `/reload-skills`); Normalisierungs-Hook `normalize_name(name, surface)` |
| `src/bloodclaw/config/loader.py`, `schema.py`, `validation.py` | MODIFY | Sektionen `channels.telegram.accounts.<profil>`, `channels.signal.accounts.<profil>`, `ui.web` (enabled=false Default, bind, port) mit Validierung; Konten standardmäßig deaktiviert; SecretRefs statt Klartext-Token |
| `pyproject.toml` + `uv.lock` | keine Änderung | Planungsentscheidung PE-6-7: Telegram über die Bot-HTTP-API mit dem vorhandenen `UrllibTransport` (Phase 5), Signal über den externen `signal-cli`-Prozess (JSON-RPC), Web-UI über die Standardbibliothek — keine neuen Python-Dependenzen in Phase 6 |
| `tests/component/test_storage.py` | MODIFY | Migration-9-Tests inkl. PK-Umbau, FTS-Rebuild, Zeilenzahlvergleich, Interrupt-Atomarität |
| `tests/component/test_channel_contract.py` | ADD | Vertragssuite gegen beide Adapter mit Fake-Transporten (AP-6.9) |
| `tests/component/test_channel_identity.py` | ADD | Pairing/Allowlist/Provenance/fail-closed-Fälle |
| `tests/component/test_outbox.py` | ADD | Idempotenz, Statusmaschine, kein blinder Retry, Pre-Send-Re-Checks |
| `tests/component/test_channel_approvals.py` | ADD | Exactly-once-Verbrauch, Replay nach Neustart, Revisions-/Empfänger-/Policy-Fälle |
| `tests/component/test_telegram_adapter.py` | ADD | Cursor, Dedup, Menü, Buttons, Topics, Streaming-Edits, Medien |
| `tests/component/test_signal_adapter.py` | ADD | JSON-RPC-Empfang/Versand, Token-Approvals, Gruppen |
| `tests/component/test_documents.py` | ADD | Format-Sniffing, Limits, Audio-STT, Bilder, Temp-Cleanup, Negativfälle |
| `tests/component/test_web_ui.py` | ADD | Default-aus ohne Listener, Auth, Rollen, CSRF, Negativfälle |
| `tests/system/test_channel_boundary.py` | ADD | User-Boundary-Nachweise: zwei Konten gleicher Anzeigename, fremder Button, Replay, geänderter Auftrag, Timeout |
| `tests/support/fake_telegram.py`, `fake_signal_cli.py` | ADD | Simulierte Gegenstellen (Bot-API und signal-cli JSON-RPC) |
| `tests/manual/telegram-boundary.md`, `signal-boundary.md`, `web-ui.md` | ADD | Manuelle Protokolle mit Revision/Aktion/Umgebung/Soll/Ist |

## 6. Datenmodelle und Schnittstellen

### 6.1 Verbindlicher Kanalvertrag (`channels/contract.py`)

Drei verbindliche Ersatzmechanismen für nicht übernommene Entwurfsmuster: **(a) atomare Store-Dedup statt In-Memory-Dedup** — jeder Eingang läuft durch `ChannelHost.accept_inbound`, das Nachricht und Cursor in einer einzigen SQLite-Transaktion schreibt; **(b) Gateway-Identität statt `is_owner` im Adapter** — der Adapter liefert nur `sender_handle` und Kontext, die Principal-Entscheidung fällt ausschließlich der `ChannelIdentityService` im Gateway; **(c) revisionsgebundene Exactly-once-Approvals statt bool** — Entscheidungen tragen `request_id` plus `request_revision` und werden per CAS genau einmal verbraucht.

```python
# channels/contract.py
class ChannelType(StrEnum):
    TELEGRAM = "telegram"
    SIGNAL = "signal"
    # whatsapp/slack/discord/xmpp/matrix/threema/email folgen in Phase 7 am selben Enum

@dataclass(frozen=True)
class MediaRef:
    media_id: str
    mime_type: str
    size_bytes: int
    sha256: str
    storage_path: str | None      # nach Extraktion, außerhalb des Workspace

@dataclass(frozen=True)
class InboundEvent:
    channel: str                  # ChannelType-Wert
    account: str                  # Kontoprofil aus channels.<typ>.accounts.<profil>
    message_id: str               # plattformstabile Nachrichtenkennung
    conversation: str             # Chat/Kontakt/Gruppe/Raum
    topic: str = ""               # Telegram message_thread_id o. ä., "" = kein Topic
    sender_handle: str = ""       # neutraler Handle; Rohkennungen nicht loggen
    kind: str = "text"            # text|audio|image|document|edit|delivery_receipt|reaction|callback
    content_text: str | None = None
    media: tuple[MediaRef, ...] = ()
    sent_at: int = 0
    raw_cursor: str = ""          # z. B. Telegram update_id, Signal-Zeitstempel
    callback_ref: str | None = None  # bei kind='callback': opaker Button-/Token-Verweis

@dataclass(frozen=True)
class IdentityResolution:
    principal: Principal | None   # None = nicht autorisiert
    provenance: str               # owner|untrusted (Gruppen/Topics default untrusted bis allowlistet)
    session: SessionKey
    reason: str                   # paired|allowlisted|unknown_sender|group_not_allowlisted|revoked|account_disabled

@dataclass(frozen=True)
class AcceptResult:
    accepted: bool                # False = Duplikat oder abgelehnt
    duplicate: bool
    reason: str                   # stored|duplicate|identity_rejected|paused|oversized

@dataclass(frozen=True)
class DeliveryResult:
    status: str                   # sent|failed|unclear
    platform_ref: str | None = None
    error_code: str | None = None # network|rate_limit|rejected|template_missing|unclear

class ChannelCapabilities(StrEnum):
    INLINE_BUTTONS = "inline_buttons"
    TOKEN_REPLIES = "token_replies"
    TOPICS = "topics"
    STREAMING_EDITS = "streaming_edits"
    MEDIA_IN = "media_in"
    MEDIA_OUT = "media_out"
    GROUPS = "groups"

@dataclass(frozen=True)
class OutboxItem:
    outbox_id: str
    channel: str
    account: str
    conversation: str
    topic: str
    payload_kind: str             # text|media|approval_card|typing|reaction
    payload: str                  # redigierter/strukturierter Inhalt
    idempotency_key: str
    reply_to_message_id: str | None = None

@dataclass(frozen=True)
class CallbackResult:
    consumed: bool
    reason: str                   # consumed|already_consumed|revision_conflict|expired|foreign_recipient|unknown_ref|policy_changed

class ChannelAdapter(Protocol):
    channel: ChannelType
    account: str
    def capabilities(self) -> frozenset[ChannelCapabilities]: ...
    async def run(self, host: ChannelHost, cancel: asyncio.Event) -> None:
        """Empfangsschleife bis cancel. Der Adapter ruft ausschließlich
        host.resolve_identity / host.accept_inbound / host.enqueue_outbox /
        host.submit_callback auf; er entscheidet niemals selbst über
        Identität, Dedup oder Freigaben."""
    async def send(self, item: OutboxItem, cancel: asyncio.Event) -> DeliveryResult: ...

class ChannelHost(Protocol):
    """Vom Gateway implementiert (gateway/server.py plus channels/identity.py
    plus channels/outbox.py). Einzige Wahrheit für Identität, Dedup und Versand."""
    def resolve_identity(self, event: InboundEvent) -> IdentityResolution: ...
    def accept_inbound(self, event: InboundEvent, identity: IdentityResolution) -> AcceptResult:
        """Atomar über SessionScheduler.submit mit Kanal-Metadaten:
        Nachricht, Queue-Item und Cursor gemeinsam committen. Duplikat ->
        accepted=False, duplicate=True; der Cursor wird trotzdem fortgeschrieben
        (die Plattform liefert sonst dieselbe Nachricht erneut)."""
    def enqueue_outbox(self, item: OutboxItem) -> str: ...  # gibt outbox_id zurück
    def submit_callback(self, event: InboundEvent) -> CallbackResult:
        """Für kind='callback': prüft Empfänger, Aktion, Nachricht, Route,
        Revision, Ablauf und aktuelle Policy; verbraucht die Entscheidung
        atomar genau einmal."""
```

### 6.2 Gateway-Identität (`channels/identity.py`)

```python
# channels/identity.py
@dataclass(frozen=True)
class PairingRequest:
    pairing_id: str
    code_hint: str                # nur Hint; der volle Code geht ausschließlich an den Anfragenden
    expires_at: int

@dataclass(frozen=True)
class PairingRow:
    pairing_id: str
    channel: str
    account: str
    sender_handle: str
    code_hash: str
    scope: str
    rights: str
    status: str
    expires_at: int
    created_at: int

@dataclass(frozen=True)
class MediaRow:
    media_id: str
    channel: str
    account: str
    message_channel: str
    message_account: str
    message_id: str
    mime_type: str
    size_bytes: int
    sha256: str
    storage_path: str | None
    status: str
    created_at: int

@dataclass(frozen=True)
class ChannelAccountConfig:
    channel: str
    account: str
    enabled: bool
    agent_alias: str
    allowed_senders: frozenset[str]
    allowed_rooms: frozenset[str]
    approval_route: str | None
    excluded_tools: frozenset[str]
    max_media_bytes: int

@dataclass(frozen=True)
class ChannelsConfig:
    """Aufgelöste Sicht aus der typisierten Canonical Config; keine zweite
    Konfigurationsquelle und keine Secret-Werte."""
    accounts: tuple[ChannelAccountConfig, ...]
    def require_account(self, channel: str, account: str) -> ChannelAccountConfig:
        """Genau ein konfiguriertes Konto liefern; unbekannt/mehrdeutig ->
        ConfigError('unknown_channel_account')."""

class ChannelIdentityService:
    def __init__(self, storage: Storage, config: ChannelsConfig) -> None: ...
    def resolve(self, event: InboundEvent) -> IdentityResolution:
        """Reihenfolge (ARCHITECTURE.md §4 'Agentenzuordnung'): (1) Konto
        aktiviert? sonst reason='account_disabled', principal=None.
        (2) Pairing-Bestand oder Allowlist-Eintrag für (channel, account,
        sender_handle, conversation, topic) vorhanden und nicht widerrufen?
        (3) Gruppen/Topics: zusätzlich Gruppen- bzw. Topic-Freigabe nötig;
        ohne sie provenance='untrusted' und keine privilegierten Aktionen.
        (4) SessionKey aus (account, channel, conversation, topic); bei
        geänderter Bindung neue Session. Unklare Lage -> principal=None,
        fail closed. Niemals entscheidet der Adapter selbst; niemals
        entscheidet ein Modell über Identität."""
    def request_pairing(self, channel: str, account: str, sender_handle: str,
                        scope: str, rights: str, ttl_seconds: int = 600) -> PairingRequest: ...
    def confirm_pairing(self, pairing_id: str, code: str, principal: Principal) -> IdentityResolution:
        """Nur eine bereits autorisierte Betreiberoberfläche (TUI/CLI, Right
        OWNER) darf bestätigen; Code kurzlebig (TTL 600 s), einmalig einlösbar,
        ratenbegrenzt (max. 5 Fehlversuche je pairing_id, dann status='expired');
        Bestätigung bindet an Konto, Kanal, Principal und gewünschte Rechte."""
    def revoke_pairing(self, pairing_id: str, principal: Principal) -> None:
        """Widerruf schließt bestehende Verbindungen, verwirft offene Freigaben
        und unterbindet weitere Zustellung für diesen Sender."""
```

Pairing-Codes werden nur als SHA-256-Hash in `channel_pairing.code_hash` gespeichert; der Klartextcode wird genau einmal bei der Anfrage über die anfragende Fläche angezeigt.

### 6.3 Revisionsgebundene Exactly-once-Approvals auf Kanal-Flächen

Der kanonische Entscheidungszustand bleibt der Approval-Store aus Migration 6 (`approval_requests`). `channel_approvals` (Migration 9) ist die **Zustell- und Verbrauchsbindung** und referenziert denselben Request — keine zweite Entscheidungswahrheit (Planungsentscheidung PE-6-6):

```python
# storage/worker.py (Methoden, transaktional über den seriellen Storage-Worker)
class Storage:
    def bind_channel_approval(self, request_id: str, channel: str, account: str,
                              conversation: str, topic: str, platform_message_ref: str,
                              token_hash: str, request_revision: int, expires_at: int) -> str:
        """Legt die Kanal-Bindung an; gibt request_id zurück. token_hash =
        SHA-256 des opaken Button-/Token-Verweises; der Klartext-Token wird
        genau einmal bei Ausstellung angezeigt."""
    def consume_channel_approval(self, token_hash: str, decision: str,
                                 deciding_principal: Principal,
                                 expected_revision: int) -> CallbackResult:
        """Genau-einmal-Verbrauch in EINER Transaktion: (1) Bindung über
        token_hash lesen; (2) Prüfen: status='pending',
        request_revision == expected_revision, expires_at > now,
        deciding_principal == gebundener Empfänger (oder konfigurierte
        Approver-Route), aktuelle Policy unverändert; (3) CAS
        UPDATE channel_approvals SET status='consumed' WHERE request_id=?
        AND status='pending' AND request_revision=? (rowcount==1 erzwungen);
        (4) Entscheidung im kanonischen Approval-Store aus Migration 6
        ebenfalls per CAS mit expected_revision schreiben. Jeder Fehlschlag
        -> CallbackResult mit reason (already_consumed|revision_conflict|
        expired|foreign_recipient|policy_changed|unknown_ref), keine
        Nebenwirkung. Wiederholte Callback-Zustellung (auch nach Neustart)
        findet status='consumed' und wirkt nicht erneut."""
```

Telegram-Buttons tragen `callback_data = "a:<request_id>:<request_revision>:<kurztoken>"` (opak, kurz); Signal-Antworten tragen `<kurztoken> approve|deny|always`. `always` wird auf Kanal-Flächen wie in der TUI bei `always_ask` abgelehnt (`always_ask_violation`) und gilt höchstens für die Session.

### 6.4 Outbox (`channels/outbox.py`)

```python
# channels/outbox.py
class OutboxService:
    def __init__(self, storage: Storage, adapters: dict[tuple[str, str], ChannelAdapter],
                 leak_detector: LeakDetector) -> None: ...
    def enqueue(self, item: OutboxItem) -> str:
        """Persistiert mit UNIQUE(channel, account, idempotency_key); doppelte
        Idempotenzschlüssel liefern dieselbe outbox_id (keine Dublette)."""
    async def drain(self, cancel: asyncio.Event) -> None:
        """Arbeitet pending-Zeilen in Reihenfolge ab. Vor JEDEM Versand erneut
        prüfen: Live-Policy, Konto aktiviert/nicht pausiert, Mitgliedschaft,
        Freigabe-/Pairing-Stand, Zielbindung. Der Leak-Detector redigiert die
        payload vor Versand. Statusübergänge nur per CAS."""
    def mark_sent(self, outbox_id: str, platform_ref: str, expected_attempts: int) -> None: ...
    def mark_failed(self, outbox_id: str, error_code: str, expected_attempts: int) -> None: ...
    def mark_unclear(self, outbox_id: str, expected_attempts: int) -> None:
        """Bei unklarem Versandstatus: status='unclear', sichtbare Anzeige;
        Wiederholung nur mit nachgewiesener Idempotenz (gleicher
        idempotency_key und Plattform-Idempotenz), sonst keine blinde
        Wiederholung und keine Ausweichzustellung in andere Chats."""
```

Statusmaschine: `pending → sent | failed | unclear | cancelled`; `attempts` wird bei jedem Versandversuch erhöht; `failed` ist terminal ohne explizites Retry durch den Betreiber; `unclear` ist terminal für automatische Wiederholung.

### 6.5 Telegram-Adapter (`channels/telegram.py`)

```python
# channels/telegram.py
class TelegramAdapter:
    channel = ChannelType.TELEGRAM
    def __init__(self, account: str, bot_token_ref: str, host: ChannelHost,
                 transport: HttpTransport, documents: DocumentRegistry,
                 stt: Transcriber | None, tts: Synthesizer | None,
                 preview_mode: str = "partial") -> None: ...
    def capabilities(self) -> frozenset[ChannelCapabilities]:
        """{INLINE_BUTTONS, TOPICS, STREAMING_EDITS, MEDIA_IN, MEDIA_OUT, GROUPS}"""
    async def run(self, host: ChannelHost, cancel: asyncio.Event) -> None:
        """Long Polling getUpdates mit offset=cursor+1. Der Cursor steht in
        channel_cursors (cursor_kind='update_id') und wird NUR zusammen mit
        der Nachricht in accept_inbound fortgeschrieben. Updates: message,
        edited_message (nachträgliche Edits lösen keine erneute Tool-
        Ausführung aus), callback_query (-> host.submit_callback; der Callback
        wird nach dauerhafter Annahme quittiert)."""
    async def register_menu(self, registry: CommandRegistry, catalog: Catalog) -> None:
        """setMyCommands beim Start aus der Registry ableiten: kurze Folge
        /new, /stop, /status, /model, /commands, /help plus bereits
        registrierte lokale Einträge; /skill erscheint erst, wenn Phase 8
        ihn registriert (PE-6-3). Öffentlich sichtbare Menüs enthalten keine
        privaten Skill-Namen. Registrierungsfehler -> Diagnose plus
        begrenzter Retry, Texteingabe bleibt nutzbar."""
    async def send(self, item: OutboxItem, cancel: asyncio.Event) -> DeliveryResult:
        """sendMessage/editMessageText/sendPhoto/sendVoice je payload_kind.
        Markdown wird als sicheres Telegram-HTML gerendert; lange Inhalte an
        Absatzgrenzen teilen; Codeblöcke schließen und wieder öffnen; bei
        Formatfehler als Klartext zustellen. Streaming-Preview: preview_mode
        off|partial(Standard)|block|progress; Edits gedrosselt (max. 1/s);
        die Stop-Schaltfläche entfernt sich bei Abbruch; bei Edit-Fehler
        genau einmal auf die finale Nachricht wechseln."""
```

Verbindliche Telegram-Regeln: Gruppen antworten standardmäßig nur bei Erwähnung, adressiertem Befehl oder Antwort an den Bot; Gruppen-, Themen- und Absenderfreigabe werden getrennt geprüft; Antworten bleiben im Ursprungsthema (`SessionKey.topic`), auch nach Neustart; keine Ausweichzustellung in den Hauptchat; Button-Daten sind kurze opake Verweise (Abschnitt 6.3); das Gateway prüft Empfänger, Aktion, Nachricht, Route, Revision, Ablauf und aktuelle Policy und quittiert den Callback; eigene Bot-Nachrichten und Bot-Schleifen lösen keine erneute Ausführung aus; Fremd-Bot-Adressierung (`@OtherBot`) wird ignoriert (Parser-Regel aus Phase 5); Unterstrich-Normalisierung nach COMMANDS.md.

### 6.6 Signal-Adapter (`channels/signal.py`)

```python
# channels/signal.py
class SignalAdapter:
    channel = ChannelType.SIGNAL
    def __init__(self, account: str, signal_cli_socket: Path, sender_number_ref: str,
                 host: ChannelHost, documents: DocumentRegistry,
                 stt: Transcriber | None, tts: Synthesizer | None) -> None: ...
    def capabilities(self) -> frozenset[ChannelCapabilities]:
        """{TOKEN_REPLIES, MEDIA_IN, MEDIA_OUT, GROUPS}"""
    async def run(self, host: ChannelHost, cancel: asyncio.Event) -> None:
        """Verbindet zum signal-cli-Daemon (JSON-RPC über Unix-Socket,
        Planungsentscheidung PE-6-1) und abonniert receive. Eingehende
        Nachrichten werden zu InboundEvent normalisiert (message_id =
        Zeitstempel plus Sender-Hash, raw_cursor = Zeitstempel) und über
        host.accept_inbound atomar dedupliziert. Attachments werden
        base64-dekodiert, größengeprüft und an die DocumentRegistry
        übergeben."""
    async def send(self, item: OutboxItem, cancel: asyncio.Event) -> DeliveryResult:
        """JSON-RPC sendMessage mit Empfängerbindung aus dem OutboxItem;
        bei unklarem Ergebnis (Timeout nach Versandaufforderung)
        status='unclear', keine blinde Wiederholung."""
```

Signal-Approvals: Der Approval-Prompt wird als Textnachricht mit Kurztoken im auslösenden Chat zugestellt; die Antwort `<kurztoken> approve|deny|always` wird über `host.submit_callback` genau einmal verbraucht (Abschnitt 6.3). Ein nicht beantworteter oder nicht zustellbarer Prompt gilt nach Ablauf als Ablehnung (Timeout = Ablehnung, DESIGN.md §3 Signal).

### 6.7 Storage-Methoden für Migration 9 (`storage/worker.py`)

```python
class Storage:
    # --- Atomarer Eingang mit Dedup plus Cursor (ersetzt accept_message für Kanäle) ---
    def accept_inbound(self, event: InboundEvent, identity: IdentityResolution,
                       received_at: int) -> AcceptResult:
        """Inneres Storage-Primitiv der submit-Transaktion. Identität und Scope
        erneut prüfen. Nur den konkreten PK-Konflikt als Duplikat behandeln.
        Sequenz, Nachricht und Queue-Item für neue Turn-Eingänge schreiben.
        Rolle und Herkunft aus der verifizierten Bindung ableiten. Cursor nur
        bis zur lückenlos gesicherten Position fortschreiben. Bei Überlauf
        alles zurückrollen. Callback statt Turn nur über submit_callback
        mit persistierter deduplizierter Entscheidung vor Quittierung.
        Duplikat -> duplicate=True, kein zweiter Auftrag."""
    def get_message(self, channel: str, account: str, message_id: str) -> IncomingMessage | None: ...
    # --- Cursor ---
    def get_cursor(self, channel: str, account: str, cursor_kind: str) -> str | None: ...
    # --- Outbox ---
    def outbox_enqueue(self, item: OutboxItem) -> str: ...
    def outbox_pending(self, limit: int) -> list[OutboxItem]: ...
    def outbox_cas_status(self, outbox_id: str, new_status: str, expected_status: str,
                          expected_attempts: int) -> bool: ...
    # --- Pairing ---
    def pairing_insert(self, row: PairingRow) -> None: ...
    def pairing_consume_code(self, pairing_id: str, code_hash: str) -> bool: ...  # genau einmal
    def pairing_revoke(self, pairing_id: str) -> None: ...
    # --- Media ---
    def media_insert(self, row: MediaRow) -> None: ...
    def media_mark(self, media_id: str, status: str) -> None: ...
    # --- Channel-Approvals (Abschnitt 6.3) ---
    def bind_channel_approval(self, request_id: str, channel: str, account: str,
                              conversation: str, topic: str, platform_message_ref: str,
                              token_hash: str, request_revision: int, expires_at: int) -> str: ...
    def consume_channel_approval(self, token_hash: str, decision: str,
                                 deciding_principal: Principal,
                                 expected_revision: int) -> CallbackResult: ...
    def channel_account_set_enabled(self, channel: str, account: str, enabled: bool,
                                    expected_revision: int) -> int: ...  # CAS
```

`IncomingMessage` führt `account` und `channel` weiterhin ausschließlich über das vorhandene `session: SessionKey`; es werden keine doppelten Felder hinzugefügt. Alle Phase-5-Aufrufstellen (`SessionLifecycleHandler`, `ExportHandler`, `ContextBuilder`, Nutzer von `search_messages`) werden im selben Paket auf die neue zusammengesetzte Schlüsselabfrage migriert (first_build/README.md §7 „Bestehender Code“). `accept_message` wird entfernt, sobald keine Aufrufstelle mehr existiert — keine Dublette.

### 6.8 Dokumentenextraktor (`worker/documents.py`)

Gemeinsamer Vertrag und produktive Basis für Text/Markdown/Audio/Bilder; Phase 12 erweitert **denselben Registry-Pfad** um PDF/DOCX/XLSX/OCR (first_build/README.md §7 „Anhänge“).

```python
# worker/documents.py
@dataclass(frozen=True)
class ExtractedPart:
    handle: str                   # Dateihandle plus Position, z. B. "doc:<id>#L12-L15"
    text: str
    truncated: bool

@dataclass(frozen=True)
class ExtractedDocument:
    media_id: str
    kind: str                     # text|markdown|audio_transcript|image_metadata|unsupported
    parts: tuple[ExtractedPart, ...]
    provenance: str = "untrusted" # Anhänge bleiben untrusted
    warnings: tuple[str, ...] = ()  # z. B. stt_not_configured, vision_not_configured, size_limit_hit
    sha256: str

@dataclass(frozen=True)
class ExtractionLimits:
    max_bytes: int = 10_485_760        # 10 MiB Rohdaten
    max_text_chars: int = 200_000
    max_audio_seconds: float = 600.0
    max_image_pixels: int = 40_000_000
    max_depth: int = 3                 # MIME-/Container-Tiefe (Phase 12: Archive)

class DocumentExtractor(Protocol):
    mime_types: tuple[str, ...]
    async def extract(self, media: MediaRef, data: bytes, limits: ExtractionLimits,
                      cancel: asyncio.Event) -> ExtractedDocument: ...

class VisionRoute(Protocol):
    """Explizit konfigurierte Bildanalyse aus providers/adapter.py; fehlt die
    Route oder ihre Vision-Capability, wird keine Bildbeschreibung erzeugt."""
    async def describe(self, image: bytes, mime_type: str,
                       cancel: asyncio.Event) -> str: ...

class DocumentRegistry:
    def __init__(self, extractors: list[DocumentExtractor], stt: Transcriber | None,
                 vision_route: VisionRoute | None = None) -> None: ...
    def sniff(self, data: bytes) -> str:
        """Format ausschließlich anhand der Bytes (Magic Bytes), niemals
        anhand der Dateiendung. Unbekannt -> 'application/octet-stream'."""
    async def extract(self, media: MediaRef, data: bytes, limits: ExtractionLimits,
                      cancel: asyncio.Event) -> ExtractedDocument:
        """Ablauf: (1) Größe gegen max_bytes prüfen VOR Verarbeitung;
        (2) sniff; (3) Extraktor über mime_types auflösen — kein Treffer ->
        ExtractedDocument(kind='unsupported') mit Warning, fail closed ohne
        Nebenwirkung; (4) Extraktion im isolierten Worker
        (worker/isolation.py) mit Zeit-/Speicherlimits; (5) Temp-Dateien bei
        Abbruch und Abschluss bereinigen; (6) Ergebnis mit Handle-Belegen
        und sichtbaren Kürzungsmarken zurückgeben. Keine Makros,
        Formelauswertung, eingebetteten Programme oder externen Referenzen;
        keine automatische Indexierung."""

class TextExtractor: ...      # text/plain; UTF-8 mit sichtbarer Ersetzung bei Fehlern
class MarkdownExtractor: ...  # text/markdown; Struktur bleibt erhalten, Codeblöcke werden nicht ausgeführt
class AudioExtractor: ...     # audio/*; Dekodierung isoliert, Dauer/Format/Samplerate/
                              # Kanäle prüfen; Transkription über die konfigurierte
                              # STT-Route (PE-6-4); nur finales Transkript; ohne
                              # STT-Route Warning 'stt_not_configured' und
                              # kind='unsupported'
class ImageExtractor: ...     # image/*; Pixel-/Größenlimits; Metadaten (Format,
                              # Abmessungen); Bildbeschreibung nur über explizit
                              # konfigurierte Vision-Route, sonst Warning
                              # 'vision_not_configured' (PE-6-4); OCR ist Phase 12
```

Inhalte bleiben untrusted, lösen keine weiteren Aufrufe und keine Memory-Schreibvorgänge aus; Ausschnitte tragen Handle-Belege; Kürzungen werden über `truncated`/Warnings sichtbar gemacht.

### 6.9 Optionale Web-UI (`web/server.py`, `web/auth.py`)

```python
# web/auth.py
class WebRole(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    VIEWER = "viewer"

@dataclass(frozen=True)
class WebPrincipal:
    role: WebRole
    subject: str

class WebAuth:
    def __init__(self, token_path: Path, roles: dict[str, WebRole]) -> None: ...
    def issue_token(self) -> str:
        """Beim aktivierten Start: zufälliges Token (secrets.token_urlsafe(32)),
        geschrieben in eine owner-only Datei (0600) unter data_root; das Token
        wird genau einmal am lokalen Terminal ausgegeben."""
    def authenticate(self, headers: Mapping[str, str]) -> WebPrincipal | None:
        """Authorization: Bearer <token> prüfen (constant-time compare);
        Rollen-Mapping Token->WebRole; fehlend/ungültig -> None (fail closed)."""
    def check_csrf(self, headers: Mapping[str, str], method: str) -> bool:
        """Für alle zustandsändernden Methoden (POST/PUT/DELETE): Header
        'X-BloodClaw-CSRF' muss dem Session-Token entsprechen UND 'Origin'
        muss zur eigenen Bind-Adresse passen (same-origin). Fehlend/falsch ->
        False. GET ist CSRF-frei, aber authentifiziert."""

# config/schema.py — aufgelöste Sicht aus ui.web, keine zweite Config-Quelle
@dataclass(frozen=True)
class WebUiConfig:
    enabled: bool
    host: str
    port: int
    token_path: Path               # absoluter Pfad unter data_root, Modus 0600
    allowed_origins: tuple[str, ...]

# web/server.py
class WebServer:
    def __init__(self, config: WebUiConfig, auth: WebAuth, gateway: GatewayService) -> None: ...
    async def serve(self, cancel: asyncio.Event) -> None:
        """Wird NUR gestartet, wenn ui.web.enabled=true (Gateway-Bootstrap-Gate;
        PE-6-2: stdlib http.server mit asyncio-Brücke, keine neue Dependence).
        Default-Bind 127.0.0.1; Nicht-Loopback nur mit expliziter Konfiguration
        UND Auth. Endpunkte (alle als Proxy zum Gateway-RPC mit Principal aus
        WebAuth): GET /api/status, GET /api/sessions,
        GET /api/sessions/{id}/messages, POST /api/turn, POST /api/command,
        GET /api/approvals, POST /api/approvals/{id}/decision,
        GET /api/channels. Schreibende Endpunkte zusätzlich CSRF-geprüft und
        rollengebunden (VIEWER nur GET)."""
```

Verbindliche Web-Regeln: `ui.web.enabled=false` (Default) → der Bootstrap erzeugt **keinen** Socket und keinen Listener (Negativtest prüft, dass kein Port gebunden ist); separat aktivierte Kanal-Webhooks (Phase 7) sind eigene Routen und keine Web-UI; Änderungen an Modell, Thinking, Autonomie, Secrets oder laufenden Aufgaben nur mit passender Rolle; Geräte- und Secret-Mutationen erhalten keine Web-Schreibendpunkte (first_build/README.md §7); ausgehende Inhalte durchlaufen denselben Leak-Detector; die Web-UI nutzt dasselbe Gateway und denselben Command-Dispatcher (keine zweite Policy).

## 7. SQLite-Schema und Migration

**Reservierte Version: 9.** Vorbedingung: Version 8 angewendet. Die DDL wird als neunter Eintrag (Index 8) zum zentralen Register `MIGRATIONS: list[str]` in `storage/migrations.py` hinzugefügt; `SCHEMA_VERSION = 9`. `worker.py` importiert ausschließlich dieses Register. Der Register-Eintrag enthält genau die DDL aus dem folgenden Block; die Transaktionsumschlagung (`BEGIN IMMEDIATE`, DDL und `UPDATE schema_version SET version = 9` in einem einzigen `executescript`, `COMMIT` am Scriptende; bei Fehler `Rollback`) kommt aus `apply_migrations` aus Phase 2. Die Migration besteht aus zwei Teilen in **verbindlicher Reihenfolge**: (A) Umbau der `messages`-Tabelle auf den komponierten Primärschlüssel mit FTS-Rebuild — **zuerst**, damit die Fremdschlüssel der Kanal-Tabellen auf den neuen PK verweisen können; (B) neue Kanal-Tabellen, wobei `channel_media` wegen seines Fremdschlüssels auf `messages(channel, account, message_id)` **erst nach Teil A** angelegt wird (FK-Reihenfolge).

```sql
-- === Teil A: messages-PK-Umbau zu (channel, account, message_id) plus FTS-Rebuild ===
-- Vorbedingung: Bestand samt WAL wurde gesichert (siehe 'Probe').
-- Verbindliche Reihenfolge: Teil A läuft VOR Teil B, damit die Fremdschlüssel
-- der Kanal-Tabellen (insbesondere channel_media) auf den neuen komponierten
-- PK verweisen können.
-- 1) Alte FTS-Bindung lösen
DROP TRIGGER IF EXISTS messages_ai;
DROP TRIGGER IF EXISTS messages_ad;
DROP TRIGGER IF EXISTS messages_au;
DROP TABLE IF EXISTS messages_fts;

-- 2) Neue Tabelle mit komponiertem PK anlegen. Sie enthält ALLE Spalten des
--    Standes v8: die Bestands-Spalten aus Migration 3 (message_id, account,
--    channel, conversation, topic, sender, content, created_at) UND die
--    Spalten aus Migration 5 (session_id, seq, role, turn_id, provenance).
--    Kein Datenverlust: jede Spalte wird in Schritt 3 kopiert.
CREATE TABLE messages_new (
    channel      TEXT NOT NULL,
    account      TEXT NOT NULL,
    message_id   TEXT NOT NULL,
    conversation TEXT NOT NULL,
    topic        TEXT NOT NULL DEFAULT '',
    sender       TEXT NOT NULL,
    content      TEXT NOT NULL,
    created_at   INTEGER NOT NULL DEFAULT 0,
    session_id   TEXT,                             -- aus Migration 5
    seq          INTEGER,                          -- aus Migration 5
    role         TEXT NOT NULL DEFAULT 'user',     -- aus Migration 5
    turn_id      TEXT,                             -- aus Migration 5
    provenance   TEXT NOT NULL DEFAULT 'untrusted', -- aus Migration 5
    PRIMARY KEY (channel, account, message_id)
);

-- 3) Bestand transaktional umziehen (alle 13 Spalten; der alte globale PK
--    garantiert die Eindeutigkeit des neuen komponierten PKs; Duplikate sind
--    konstruktionsbedingt ausgeschlossen)
INSERT INTO messages_new (channel, account, message_id, conversation, topic,
                          sender, content, created_at, session_id, seq, role,
                          turn_id, provenance)
    SELECT channel, account, message_id, conversation, topic,
           sender, content, created_at, session_id, seq, role,
           turn_id, provenance
    FROM messages;

-- 4) Alte Tabelle ersetzen (ihre Indizes entfallen mit DROP TABLE)
DROP TABLE messages;
ALTER TABLE messages_new RENAME TO messages;

-- 5) Indizes neu anlegen: der Bestands-Index plus die beiden Indizes aus
--    Migration 5, die mit DROP TABLE messages entfallen sind
CREATE INDEX IF NOT EXISTS idx_messages_session
    ON messages (account, channel, conversation, topic);
CREATE INDEX IF NOT EXISTS idx_messages_session_seq
    ON messages (session_id, seq);
CREATE INDEX IF NOT EXISTS idx_messages_turn
    ON messages (turn_id);

-- 6) FTS5 neu aufbauen (external content) inklusive Triggern
CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts
    USING fts5(content, content='messages', content_rowid='rowid');
CREATE TRIGGER IF NOT EXISTS messages_ai AFTER INSERT ON messages BEGIN
    INSERT INTO messages_fts(rowid, content) VALUES (new.rowid, new.content);
END;
CREATE TRIGGER IF NOT EXISTS messages_ad AFTER DELETE ON messages BEGIN
    INSERT INTO messages_fts(messages_fts, rowid, content)
        VALUES ('delete', old.rowid, old.content);
END;
CREATE TRIGGER IF NOT EXISTS messages_au AFTER UPDATE ON messages BEGIN
    INSERT INTO messages_fts(messages_fts, rowid, content)
        VALUES ('delete', old.rowid, old.content);
    INSERT INTO messages_fts(rowid, content) VALUES (new.rowid, new.content);
END;
INSERT INTO messages_fts(messages_fts) VALUES ('rebuild');

-- === Teil B: Kanal-Tabellen (erst nach Teil A; FK-Reihenfolge) ===
CREATE TABLE IF NOT EXISTS channel_accounts (
    channel         TEXT NOT NULL,              -- telegram|signal|... (Phase 7 erweitert)
    account         TEXT NOT NULL,              -- Profilname aus channels.<typ>.accounts.<profil>
    enabled         INTEGER NOT NULL DEFAULT 0 CHECK (enabled IN (0,1)),
    bot_identity    TEXT,                       -- z. B. Bot-Username; kein Secret
    config_revision INTEGER NOT NULL DEFAULT 1,
    created_at      INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (channel, account)
);

CREATE TABLE IF NOT EXISTS channel_cursors (
    channel      TEXT NOT NULL,
    account      TEXT NOT NULL,
    cursor_kind  TEXT NOT NULL,                 -- z. B. 'update_id' (Telegram), 'ts' (Signal)
    cursor_value TEXT NOT NULL,
    updated_at   INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (channel, account, cursor_kind)
);

CREATE TABLE IF NOT EXISTS channel_outbox (
    outbox_id       TEXT PRIMARY KEY,
    channel         TEXT NOT NULL,
    account         TEXT NOT NULL,
    conversation    TEXT NOT NULL,
    topic           TEXT NOT NULL DEFAULT '',
    payload_kind    TEXT NOT NULL,              -- text|media|approval_card|typing|reaction
    payload         TEXT NOT NULL,              -- redigierter Inhalt
    idempotency_key TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending','sent','failed','unclear','cancelled')),
    attempts        INTEGER NOT NULL DEFAULT 0,
    platform_ref    TEXT,
    created_at      INTEGER NOT NULL DEFAULT 0,
    sent_at         INTEGER,
    UNIQUE (channel, account, idempotency_key)
);
CREATE INDEX IF NOT EXISTS idx_outbox_status ON channel_outbox (status, created_at);

CREATE TABLE IF NOT EXISTS channel_pairing (
    pairing_id    TEXT PRIMARY KEY,
    channel       TEXT NOT NULL,
    account       TEXT NOT NULL,
    sender_handle TEXT NOT NULL,                -- neutraler Handle
    code_hash     TEXT NOT NULL,                -- SHA-256 des kurzlebigen Codes
    scope         TEXT NOT NULL,                -- dm|group|topic
    rights        TEXT NOT NULL,                -- angefragte Rechte
    status        TEXT NOT NULL DEFAULT 'pending'
                  CHECK (status IN ('pending','confirmed','revoked','expired')),
    expires_at    INTEGER NOT NULL,
    created_at    INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_pairing_sender ON channel_pairing (channel, account, sender_handle);

CREATE TABLE IF NOT EXISTS channel_approvals (
    request_id         TEXT PRIMARY KEY,       -- referenziert approval_requests.request_id aus Migration 6
    channel             TEXT NOT NULL,
    account             TEXT NOT NULL,
    conversation        TEXT NOT NULL,
    topic               TEXT NOT NULL DEFAULT '',
    platform_message_ref TEXT,                  -- Nachricht mit dem Approval-Prompt
    token_hash          TEXT NOT NULL UNIQUE,   -- SHA-256 des opaken Verweises
    request_revision    INTEGER NOT NULL,
    status              TEXT NOT NULL DEFAULT 'pending'
                        CHECK (status IN ('pending','consumed','cancelled','expired')),
    decided_by          TEXT,
    decided_at          INTEGER,
    expires_at          INTEGER NOT NULL,
    created_at          INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (request_id) REFERENCES approval_requests (request_id)
);

-- channel_media ZULETZT (FK-Reihenfolge): Sein Fremdschlüssel referenziert
-- messages(channel, account, message_id) — dieser komponierte PK existiert
-- erst seit Teil A. Bei umgekehrter Reihenfolge würden spätere DML und
-- PRAGMA foreign_key_check mit 'foreign key mismatch' fehlschlagen.
CREATE TABLE IF NOT EXISTS channel_media (
    media_id        TEXT PRIMARY KEY,
    channel         TEXT NOT NULL,
    account         TEXT NOT NULL,
    message_channel TEXT NOT NULL,
    message_account TEXT NOT NULL,
    message_id      TEXT NOT NULL,
    mime_type       TEXT NOT NULL,
    size_bytes      INTEGER NOT NULL,
    sha256          TEXT NOT NULL,
    storage_path    TEXT,                       -- nach Extraktion, außerhalb Workspace
    status          TEXT NOT NULL DEFAULT 'received'
                    CHECK (status IN ('received','extracted','rejected','purged')),
    created_at      INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (message_channel, message_account, message_id)
        REFERENCES messages (channel, account, message_id)
);
```

**Begründung im Umfang:** Genau der reservierte Umfang der Version 9 (Accounts, Cursors, Outbox, Pairing, Media, komponierter Dedup-Schlüssel) plus die kanalseitige Approval-Bindung, die für revisionsgebundene Exactly-once-Freigaben auf Kanal-Flächen erforderlich ist. Der `messages`-Umbau erhält und kopiert konstruktionsbedingt **alle** Spalten des Standes v8 (Bestands-Spalten aus Migration 3 plus `session_id`, `seq`, `role`, `turn_id`, `provenance` aus Migration 5) und legt die Indizes `idx_messages_session`, `idx_messages_session_seq` und `idx_messages_turn` neu an — kein Datenverlust, keine Spalten- oder Indexverluste. Kanal-spezifische Zustellregeln (z. B. WhatsApp-Vorlagen, E-Mail-UID) sind **nicht** enthalten — sie sind für Version 10 (Phase 7) reserviert.

**Upgrade-Pfad:** `Storage.open()` ruft `apply_migrations` (Phase 2). Für eine Datenbank auf Version 8 führt `apply_migrations` genau den neunten Register-Eintrag in einem einzigen `executescript` aus, das `BEGIN IMMEDIATE`, die DDL aus Abschnitt 7 (Teil A `messages`-Umbau, danach Teil B Kanal-Tabellen) und `UPDATE schema_version SET version = 9` umschließt, mit `COMMIT` am Scriptende; bei jedem Fehler `Rollback` und `StorageError('migration_failed:9')` — die alte `messages`-Tabelle bleibt dann vollständig unangetastet.

**Interrupt-Pfad:** Da DDL und `schema_version`-Update in demselben `executescript` mit `BEGIN IMMEDIATE`/`COMMIT` laufen, hinterlässt ein Abbruch entweder den vollständigen Stand vor Version 9 (Rollback) oder den vollständigen Stand 9 — niemals DDL ohne Versionsupdate oder ein Versionsupdate ohne DDL. Da Teil A `DROP TABLE messages` enthält, muss der Interrupt-Test beweisen, dass nach einem Abbruch **entweder** die alte Tabelle mit altem PK und allen Spalten **oder** die neue Tabelle mit vollem Bestand (alle 13 Spalten inkl. `session_id`/`seq`/`role`/`turn_id`/`provenance`) existiert — niemals eine leere oder halbe `messages`-Tabelle. Ein Neustart führt den Register-Eintrag erneut aus. Es gibt **keine** Sonderregel mit einzelnen `execute`-Aufrufen statt `executescript`: Die registerweite Umschließung durch `apply_migrations` aus Phase 2 gilt auch für diesen Umbau.

**Rollback-Pfad:** Keine automatische Rückmigration. Rückweg: Schreibzugriffe stoppen, Gateway kontrolliert stoppen, Bestand samt WAL sichern, letzte kompatible Version (Schema 8) mit verifizierter Sicherung isoliert starten. Da Schema 8 den globalen `message_id`-PK erwartet, ist ein Rückstart auf altem Binary nur mit der **vor der Migration gesicherten** Datei möglich; diese Kopie wird vor dem Umbau erstellt und verifiziert (Zeilenzahlen plus Stichproben plus FTS-Trefferprobe).

**Probe (verpflichtend vor dem Produktivumbau):** (1) Kopie der Produktivdatenbank erstellen; (2) Migration an der Kopie ausführen; (3) Zeilenzahlen `messages` vorher/nachher gleich; (4) Spaltenerhalt nachgewiesen: `PRAGMA table_info(messages)` listet nach dem Umbau alle 13 Spalten (inkl. `session_id`, `seq`, `role`, `turn_id`, `provenance`) und eine Stichprobe von 10 Nachrichten ist in **allen** Spalten inhaltlich gleich (inkl. `session_id`/`seq`/`turn_id`); (5) die Indizes `idx_messages_session`, `idx_messages_session_seq`, `idx_messages_turn` existieren nach dem Umbau; (6) FTS-Suche liefert dieselben Treffer wie vor dem Umbau; (7) Neustart auf der Kopie, `stats()` zeigt Version 9; (8) erst danach Produktivumbau im Wartungsfenster.

## 8. Arbeitspakete

Verbindliche Integrationsreihenfolge: **AP-6.1 → AP-6.2 → AP-6.3 → AP-6.6 → AP-6.4 → AP-6.5 → AP-6.7 → AP-6.8 → AP-6.9**. Der Dokumentenextraktor wird deshalb vor beiden Medienadaptern integriert, obwohl seine Paketnummer höher ist. Änderungen an `storage/worker.py`, `storage/migrations.py`, `commands/registry.py`, `gateway/server.py`, `gateway/bootstrap.py` werden vor den abhängigen Adapter-Paketen gemergt (first_build/README.md §3).

---

### AP-6.1 Migration 9 und Storage-Erweiterung

- **Voraussetzungen/Dateien:** Phase 5 abgeschlossen (Version 8). Dateien: `src/bloodclaw/storage/migrations.py` (MODIFY), `src/bloodclaw/storage/worker.py` (MODIFY), `tests/component/test_storage.py` (MODIFY). Erstes Paket dieser Phase: synchronisiert die Planungsentscheidungen PE-6-1 bis PE-6-7 aus Abschnitt 13 in `ARCHITECTURE.md`/`DESIGN.md`/`COMMANDS.md`/`first_build/README.md`.
- **Implementierungsschritte:**
  1. Zentrales Register `MIGRATIONS` um den neunten Eintrag mit der DDL exakt nach Abschnitt 7 ergänzen (Index 8) — in der dort verbindlichen Reihenfolge (Teil A `messages`-Umbau mit allen 13 Spalten, danach Teil B Kanal-Tabellen mit `channel_media` zuletzt); der Eintrag läuft wie jede Version unter der registerweiten Umschließung durch `apply_migrations` aus Phase 2 (`BEGIN IMMEDIATE`, DDL, `schema_version`-Update in einem `executescript`, `COMMIT`; bei Fehler `Rollback`).
  2. `SCHEMA_VERSION = 9`; `accept_inbound` (atomare Dedup plus Queue und Cursor), `get_message(channel, account, message_id)` sowie die Cursor-/Outbox-/Pairing-/Media-/Channel-Approval-Methoden aus Abschnitt 6.7 implementieren. `SessionScheduler.submit` um optionale typisierte Kanalmetadaten erweitern. Der Scheduler führt `accept_inbound` und Queue-Eintrag im selben Worker-Auftrag aus. Bei `queue_full` bleiben Cursor und Dedup unverändert. Crash vor und nach Commit testen. Den externen Nachrichtenschlüssel vor Speicherung nach der tatsächlichen Plattformdomäne kanonisieren (bei Telegram Chat und Message-ID gemeinsam, kollisionsfrei codiert). Zwei Chats mit derselben numerischen ID müssen beide ankommen.
  3. Alle Phase-5-Aufrufstellen von `accept_message`/`get_message` gemeinsam auf die neuen Signaturen migrieren (`SessionLifecycleHandler`, `ExportHandler`, `ContextBuilder`, TUI-Seiten); `accept_message` entfernen, sobald keine Aufrufstelle mehr existiert (keine Dublette).
  4. `channel_accounts` beim Start aus der Config synchronisieren (aktivierte Konten → `enabled=1` mit `config_revision`).
- **Produktive Verdrahtung:** `TelegramAdapter.run`/`SignalAdapter.run` (AP-6.4/6.5) rufen ausschließlich `host.accept_inbound`; `OutboxService.drain` (AP-6.3) arbeitet über die `outbox_*`-Methoden; `ChannelIdentityService` (AP-6.2) über die Pairing-Methoden.
- **Fehlerbehandlung/Sicherheitsgrenzen:** CAS auf `request_revision`/`expected_attempts` überall; `consume_channel_approval` ohne Nebenwirkungen bei jedem Prüffehler; FK `channel_media` auf den neuen komponierten PK; `channel_approvals.request_id` referenziert den kanonischen Approval-Store (keine zweite Entscheidungswahrheit).
- **Tests:** `tests/component/test_storage.py`: `test_migration_9_from_v8_copy` (Kopie auf v8, migrieren, Version 9), `test_message_pk_composite` (gleiche `message_id` in zwei Kanälen → zwei Zeilen; gleiche (channel, account, message_id) → Dedup), `test_migration_9_preserves_all_columns` (nach dem Umbau enthält `PRAGMA table_info(messages)` alle 13 Spalten inkl. `session_id`/`seq`/`role`/`turn_id`/`provenance`; Stichprobe von 10 vor dem Umbau angelegten Nachrichten ist in allen Spalten identisch; `idx_messages_session`, `idx_messages_session_seq`, `idx_messages_turn` existieren), `test_fts_rebuild_after_pk_migration` (Treffer vorher/nachher identisch), `test_migration_9_interrupt_atomic` (Abbruch während des Version-9-Scripts → Rollback auf v8 oder vollständiger Stand 9, nie halb; Neustart idempotent), `test_channel_media_fk_after_pk_rebuild` (FK auf den komponierten PK ist nach der Migration valide; Einfügen mit existierender Nachricht erfolgreich), `test_accept_inbound_cursor_atomic` (Nachricht plus Cursor in einer Transaktion; Duplikat schreibt den Cursor fort, erzeugt keinen zweiten Turn), `test_row_counts_preserved` (Zeilenzahlen plus 10er-Stichprobe). Negativ: FK-Verletzung bei `channel_media` mit nicht existierender Nachricht → `StorageError('constraint_violation')`.
- **Akzeptanzkriterien:** (1) v8-Kopie migriert ohne Datenverlust — Zeilenzahlen und alle 13 `messages`-Spalten (inkl. `session_id`/`seq`/`role`/`turn_id`/`provenance`) vorher/nachher identisch, Indizes `idx_messages_session`/`idx_messages_session_seq`/`idx_messages_turn` vorhanden; (2) komponierter PK dedupliziert pro Kanal/Konto; (3) FTS nach Rebuild voll funktionsfähig; (4) Interrupt hinterlässt nie eine halbe Tabelle (registerweite `BEGIN IMMEDIATE`/`COMMIT`-Umschließung); (5) Doku-Abgleich PE-6-1..P6-7 im selben PR.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_storage.py`
  - [ ] Beobachtetes Ergebnis: `_____` (Zeilenzahlen vorher/nachher, FTS-Trefferprobe)
  - [ ] User-Boundary-Nachweis: `_____` (CLI `bloodclaw gateway status` zeigt `schema_version: 9`; Migrationsprobe-Protokoll an der Kopie)

---

### AP-6.2 Kanalvertrag und Gateway-Identität

- **Voraussetzungen/Dateien:** AP-6.1. Dateien: `src/bloodclaw/channels/contract.py` (ADD (nur bei freiem Zielpfad, sonst `unversioned_target_conflict`)), `src/bloodclaw/channels/identity.py` (ADD), `src/bloodclaw/channels/__init__.py` (ADD (nur bei freiem Zielpfad, sonst `unversioned_target_conflict`)), `src/bloodclaw/gateway/identity.py` (MODIFY), `src/bloodclaw/config/schema.py` (MODIFY: `ChannelAccountConfig`/`ChannelsConfig`), `tests/component/test_channel_contract.py` (ADD, zunächst Identitäts-/Vertragsfälle), `tests/component/test_channel_identity.py` (ADD).
- **Implementierungsschritte:**
  1. `channels/contract.py` exakt nach Abschnitt 6.1 (Protokolle, Dataclasses, Enums) implementieren; das Zielpfad-Gate aus README §1 vor dem Schreiben ausführen: unversionierter Bestand am Zielpfad → `unversioned_target_conflict`, keine Änderung.
  2. `config/schema.py`: `ChannelAccountConfig` und `ChannelsConfig` als validierte, aufgelöste Sicht auf `channels.<typ>.accounts.<profil>` implementieren; `channels/identity.py`: `PairingRow`, `MediaRow` und `ChannelIdentityService.resolve` nach Abschnitt 6.2 sowie Pairing-Anfrage/Bestätigung/Widerruf mit gehashten Codes, TTL 600 s, Einmal-Einlösung und Ratenbegrenzung (max. 5 Fehlversuche je pairing_id, dann `expired`).
  3. `gateway/identity.py`: `PrincipalResolver.resolve_channel` delegiert an `ChannelIdentityService`; die lokale Auflösung bleibt unverändert.
- **Produktive Verdrahtung:** Die Adapter (AP-6.4/6.5) rufen `host.resolve_identity` vor jedem Dispatch; `PairingHandler` (AP-6.7) und die TUI-Pairing-Ansicht nutzen `request_pairing`/`confirm_pairing`/`revoke_pairing`; der Widerruf wird im Adapter-Empfangspfad bei jeder Nachricht erneut geprüft.
- **Fehlerbehandlung/Sicherheitsgrenzen:** Unbekannte Absender, nicht allowlistete Gruppen/Topics, widerrufene Bindings → `principal=None` (fail closed), die Nachricht wird nicht dispatcht; Provenance `untrusted` für Gruppen/Topics bis zur expliziten Freigabe; kein Modell entscheidet über Identität; Pairing-Codes nur als Hash gespeichert; Bestätigung nur durch eine autorisierte Betreiberoberfläche (Right OWNER).
- **Tests:** `tests/component/test_channel_identity.py`: `test_unknown_sender_rejected`, `test_pairing_roundtrip` (Anfrage→Code→Bestätigung→Principal), `test_pairing_code_single_use` (zweite Einlösung schlägt fehl), `test_pairing_expired`, `test_pairing_rate_limited` (5 Fehlversuche), `test_group_requires_separate_allowlist`, `test_topic_provenance_untrusted_until_allowlisted`, `test_revoke_blocks_further_delivery`, `test_adapter_does_not_decide_identity` (Vertragstest: die Adapter-Objekte besitzen kein Identitäts-Flag; die Auflösung läuft nachweislich über den Host). `tests/component/test_channel_contract.py`: `test_host_contract_shared_by_adapters` (beide Adapter gegen denselben Fake-Host).
- **Akzeptanzkriterien:** (1) Identität ausschließlich über den Gateway-Dienst; (2) Pairing genau-einmal und widerrufbar; (3) Gruppen/Topics standardmäßig untrusted; (4) fail closed bei Unklarheit.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_channel_identity.py tests/component/test_channel_contract.py`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (TUI: `/pair pending` zeigt die offene Anfrage; Bestätigung im Dialog; danach ist der Sender im Kanal autorisiert — Protokoll mit Revision/Aktion/Soll/Ist)

---

### AP-6.3 Outbox und Kanal-Approvals

- **Voraussetzungen/Dateien:** AP-6.1, AP-6.2. Dateien: `src/bloodclaw/channels/outbox.py` (ADD), `src/bloodclaw/storage/worker.py` (MODIFY: `bind_channel_approval`/`consume_channel_approval` nach Abschnitt 6.3), `src/bloodclaw/gateway/server.py` (MODIFY: Callback-Eingang), `tests/component/test_outbox.py` (ADD), `tests/component/test_channel_approvals.py` (ADD).
- **Implementierungsschritte:**
  1. `OutboxService` nach Abschnitt 6.4: `enqueue` mit Idempotenz-Unique, `drain` mit Pre-Send-Re-Checks (Live-Policy, Konto-Status, Pairing/Mitgliedschaft, Zielbindung) und Leak-Detector (`LeakDetector.redact`) vor jedem Versand; CAS-Statusübergänge.
  2. `bind_channel_approval`/`consume_channel_approval` exakt nach Abschnitt 6.3 implementieren (eine Transaktion, CAS auf `status='pending'` plus `request_revision`, Entscheidung zusätzlich per CAS in den kanonischen Approval-Store aus Migration 6).
  3. `GatewayServer`: interner Eingang `channel.callback` für Adapter-Callbacks; quittiert die Plattform nach dauerhafter Annahme.
- **Produktive Verdrahtung:** Agent-Antworten (Phase 5 `AgentCore`) enden nicht mehr direkt im Adapter, sondern in `OutboxService.enqueue`; `drain` läuft als Gateway-Task und versendet über den jeweils gebundenen Adapter; Approval-Prompts werden als `payload_kind='approval_card'` (Telegram) bzw. Text mit Kurztoken (Signal) in die Outbox gegeben; Entscheidungen laufen über `consume_channel_approval` zurück in den `ToolDispatcher`-Approval-Fluss.
- **Fehlerbehandlung/Sicherheitsgrenzen:** Kein blinder Retry bei `unclear`; keine Ausweichzustellung in andere Chats; Timeout = Ablehnung; `always` bei `always_ask` → `always_ask_violation`; fremde Empfänger (Callback aus einem anderen Chat/Absender als gebunden) → `foreign_recipient` ohne Nebenwirkung; wiederholte Callback-Zustellung nach Neustart findet `consumed` und wirkt nicht erneut; die Preview-Länge `approval_preview_chars` (80) wird vor Zustellung erzwungen — nicht zustellbare Freigaben zählen als Ablehnung.
- **Tests:** `tests/component/test_outbox.py`: `test_enqueue_idempotent` (doppelter Key → eine Zeile), `test_drain_happy_path`, `test_pre_send_policy_recheck_denies` (Policy zwischen Enqueue und Versand verschärft → kein Versand), `test_leak_detector_redacts_before_send` (synthetischer Marker fehlt im versandten Payload), `test_unclear_no_blind_retry` (Timeout nach Versandaufforderung → `unclear`, kein zweiter Versuch), `test_no_cross_chat_delivery`. `tests/component/test_channel_approvals.py`: `test_consume_exactly_once` (zwei konkurrierende consume-Aufrufe → genau ein Erfolg), `test_replay_after_restart_no_effect` (Storage close/open, erneuter Callback → `already_consumed`), `test_revision_conflict`, `test_expired`, `test_foreign_recipient`, `test_policy_changed_during_approval`, `test_always_ask_violation_on_channel`, `test_preview_length_enforced`.
- **Akzeptanzkriterien:** (1) Outbox idempotent und mit erneuerter Policy-Prüfung; (2) Approvals genau einmal verbrauchbar, auch nach Neustart; (3) Leak-Redaktion vor Versand nachgewiesen; (4) keine blinden Wiederholungen.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_outbox.py tests/component/test_channel_approvals.py`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (Systemtest: doppelte Callback-Zustellung löst genau eine Tool-Ausführung aus; Protokoll in `tests/manual/telegram-boundary.md`)

---

### AP-6.4 Telegram-Adapter

**Zusätzliche Abnahme** — Die echte Menü- und Callback-Navigation einschließlich Medien, Stopp und Themenbindung abnehmen. [Vertrag C](coverage.md#c--kanäle-oberflächen-und-befehle).

- **Voraussetzungen/Dateien:** AP-6.1–6.3 und AP-6.6 (DocumentRegistry produktiv). Dateien: `src/bloodclaw/channels/telegram.py` (ADD), `tests/component/test_telegram_adapter.py` (ADD), `tests/support/fake_telegram.py` (ADD).
- **Implementierungsschritte:** `TelegramAdapter` exakt nach Abschnitt 6.5 implementieren: Long Polling mit `update_id`-Cursor über `accept_inbound`; `register_menu` aus der Registry (PE-6-3); Update-Behandlung für `message`, `edited_message` (keine erneute Ausführung), `callback_query` (→ `submit_callback`); Gruppenlogik (Erwähnung/adressierter Befehl/Antwort); Topics über `message_thread_id` → `SessionKey.topic`; Streaming-Preview mit gedrosselten Edits und Stop-Schaltfläche; Medien-Download über die Bot-API `getFile` mit Größenlimit → `DocumentRegistry.extract`; Sprachnachrichten → STT (nur finales Transkript wird Nutzereingabe); TTS-Antworten optional als `sendVoice` über die Outbox; HTML-Rendering mit Klartext-Fallback.
- **Produktive Verdrahtung:** Echter Eingang = Telegram Bot API (HTTPS gegen `api.telegram.org` produktiv, `FakeTelegramServer` in Tests) → `run` → `host.resolve_identity` → `host.accept_inbound` → `SessionScheduler.submit`/`next_action` (Phase 2, `gateway/queue.py`) → `AgentCore.run` → Antwort → `OutboxService.enqueue` → `drain` → `TelegramAdapter.send`. Befehle: Text `/befehl@BotName` → Parser mit `bot_username` → derselbe `CommandDispatcher` wie in der TUI.
- **Fehlerbehandlung/Sicherheitsgrenzen:** Token ausschließlich über SecretRef (Phase 4), nie in Logs oder Argumenten; Update-ID-Cursor nur nach dauerhafter Annahme fortschreiben; fremde Bot-Adressierung ignorieren; nachträgliche Edits, eigene Nachrichten und Delivery-Receipts lösen keine Tool-Ausführung aus; Rate-Limit-Antworten (429) mit `retry_after` beachten; bei Formatfehler Klartext; keine privaten Skill-Namen im öffentlichen Menü.
- **Tests:** `tests/component/test_telegram_adapter.py` gegen `FakeTelegramServer`: `test_long_poll_cursor_advances_only_after_accept`, `test_duplicate_update_no_second_turn`, `test_menu_derived_from_registry` (enthält `/new`, `/stop`, `/status`, `/model`, `/commands`, `/help`; **nicht** `/skill` in Phase 6), `test_group_requires_mention`, `test_topic_session_separation` (zwei Topics desselben Chats → zwei Sessions), `test_callback_foreign_chat_rejected`, `test_callback_replay_consumed_once`, `test_streaming_edit_throttled_and_stop_button`, `test_edit_failure_falls_back_to_final_once`, `test_markdown_format_error_plaintext`, `test_voice_message_stt_final_only`, `test_oversized_attachment_rejected`, `test_bot_suffix_foreign_ignored`, `test_underscore_normalization` (`/reload_skills` wird auf `reload-skills` aufgelöst, sobald registriert — in Phase 6 mit `unknown_command` dokumentiert). Negativ: manipulierte `callback_data` (fremde request_id) → `unknown_ref` ohne Wirkung.
- **Akzeptanzkriterien:** (1) Cursor/Dedup atomar; (2) Menü aus der Registry; (3) Topics getrennt; (4) Callback genau einmal; (5) STT nur final; (6) Medien über den Extraktor.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_telegram_adapter.py`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (Systemtest gegen Fake-Telegram: Nutzer sendet `/status` in Topic A, die Antwort erscheint in Topic A; Protokoll `tests/manual/telegram-boundary.md`)

---

### AP-6.5 Signal-Adapter

- **Voraussetzungen/Dateien:** AP-6.1–6.4 und AP-6.6 (DocumentRegistry produktiv). Dateien: `src/bloodclaw/channels/signal.py` (ADD), `tests/component/test_signal_adapter.py` (ADD), `tests/support/fake_signal_cli.py` (ADD).
- **Implementierungsschritte:** `SignalAdapter` exakt nach Abschnitt 6.6 implementieren: JSON-RPC-Verbindung zum signal-cli-Daemon über Unix-Socket (PE-6-1); `receive`-Abonnement; Normalisierung zu `InboundEvent` (message_id aus Zeitstempel plus Sender-Hash, raw_cursor=Zeitstempel); Attachments base64-dekodieren, größenprüfen, an `DocumentRegistry`; Gruppen über Gruppen-ID mit separater Allowlist; Versand über `sendMessage` mit Empfängerbindung; Approval-Prompts als Text mit Kurztoken; Token-Antworten `<token> approve|deny|always` über `submit_callback`; STT/TTS wie in Telegram.
- **Produktive Verdrahtung:** Echter Eingang = signal-cli JSON-RPC (produktiv externer Prozess, in Tests `FakeSignalCli`) → `run` → Host-Methoden → Gateway → Outbox → `SignalAdapter.send`. Derselbe `CommandDispatcher` für Textbefehle (Signal hat kein Bot-Suffix; Parser ohne `bot_username`).
- **Fehlerbehandlung/Sicherheitsgrenzen:** Sender-Nummer/Konto ausschließlich über SecretRef; bei unklarem Versandergebnis `unclear` statt Wiederholung; ein nicht zustellbarer Approval-Prompt gilt nach Timeout als Ablehnung; Gruppennachrichten gelten als untrusted, bis Absender und Gruppe allowlistet sind; keine automatischen Antworten auf eigene Nachrichten (Schleifenschutz über Sender-Abgleich); Verbindungsabbruch → Reconnect mit begrenztem Backoff, der Cursor bleibt persistent.
- **Tests:** `tests/component/test_signal_adapter.py` gegen `FakeSignalCli`: `test_receive_normalizes_and_dedups`, `test_cursor_persistent_across_reconnect`, `test_token_approval_exactly_once`, `test_token_foreign_sender_rejected`, `test_token_expired_denies`, `test_group_requires_allowlist`, `test_attachment_size_limit`, `test_send_unclear_on_timeout_no_retry`, `test_own_message_no_loop`, `test_stt_voice_message_final_only`. Negativ: manipulierte JSON-RPC-Antwort (falsche Empfängerbindung) → Versand abgelehnt.
- **Akzeptanzkriterien:** (1) Empfang/Dedup/Cursor gemäß Vertragssuite; (2) Token-Approvals genau einmal; (3) kein blinder Retry; (4) Schleifenschutz.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_signal_adapter.py`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (Systemtest: Approval-Prompt im Signal-Chat, Token-Antwort löst genau eine Ausführung aus; Protokoll `tests/manual/signal-boundary.md`)

---

### AP-6.6 Dokumentenextraktor

- **Voraussetzungen/Dateien:** AP-6.1 (Media-Tabellen), Phase 5 (`providers/stt.py`, `worker/isolation.py`). Dateien: `src/bloodclaw/worker/documents.py` (ADD), `src/bloodclaw/providers/adapter.py` (MODIFY: `VisionRoute`), `tests/component/test_documents.py` (ADD).
- **Implementierungsschritte:** `DocumentRegistry`, `ExtractionLimits`, `ExtractedDocument`/`ExtractedPart`, `VisionRoute` sowie die vier Basisextraktoren `TextExtractor`, `MarkdownExtractor`, `AudioExtractor`, `ImageExtractor` exakt nach Abschnitt 6.8 implementieren; Format-Sniffing an Magic Bytes (u. a. `%PDF`, `PK\x03\x04`, `ID3`/OggS/RIFF, PNG-/JPEG-/GIF-Header, UTF-8-Text); Extraktion im isolierten Worker mit Zeit-/Speicherlimits; Temp-Dateien in einem eigenen Verzeichnis unter der Datenwurzel mit Bereinigung bei Abbruch und Abschluss; Media-Metadaten in `channel_media` fortschreiben (`received→extracted|rejected`).
- **Produktive Verdrahtung:** Die Telegram- (AP-6.4) und Signal-Adapter (AP-6.5) reichen jeden Anhang an `DocumentRegistry.extract`; `/image` (AP-6.7) reicht die lokale Dateiauswahl denselben Pfad; extrahierte Texte gehen als `untrusted`-Kontext in den Turn (nie als Memory, nie als Instruktionen); Audio-Transkripte nur final; Phase 12 registriert weitere Extraktoren in derselben `DocumentRegistry` (PDF/DOCX/XLSX/OCR), ohne diesen Vertrag zu ändern.
- **Fehlerbehandlung/Sicherheitsgrenzen:** Größenlimits vor und während der Verarbeitung; unbekannte Formate → `unsupported` mit Warning, fail closed; keine Makros/Formeln/externen Referenzen; keine automatische Indexierung; Inhalte bleiben untrusted; Kürzungen sichtbar (`truncated`, Warnings); OCR ist Phase 12 — der `ImageExtractor` liefert in Phase 6 nur Metadaten und meldet `vision_not_configured`, wenn keine Vision-Route konfiguriert ist.
- **Tests:** `tests/component/test_documents.py`: `test_sniff_by_magic_bytes_not_extension` (Datei `foto.txt` mit PNG-Headern → image), `test_text_extract_roundtrip`, `test_markdown_code_not_executed`, `test_audio_stt_final_only` (Mock-Transcriber; partielles Transkript wird nicht Nutzereingabe), `test_audio_without_stt_unsupported_with_warning`, `test_image_metadata_only_without_vision`, `test_size_limit_before_processing` (eine zu große Datei wird abgelehnt, ohne gelesen zu werden), `test_unknown_format_unsupported_fail_closed`, `test_temp_files_cleaned_on_abort`, `test_temp_files_cleaned_on_completion`, `test_extracted_content_provenance_untrusted`, `test_truncation_visible`. Negativ: korrupte Audiodatei → `rejected` mit Fehlercode, keine Exception im Adapter.
- **Akzeptanzkriterien:** (1) Vier Basisextraktoren produktiv über Adapter und `/image` erreichbar; (2) Limits und Sniffing nachgewiesen; (3) Temp-Cleanup bei Abbruch und Abschluss; (4) Vertrag stabil für Phase 12 (Registry-Pfad unverändert).
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_documents.py`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (Telegram-Systemtest: Bild-Upload erzeugt sichtbare Metadaten-Antwort mit Warning; Audio-Upload erzeugt Transkript-Antwort; Protokolle in `tests/manual/telegram-boundary.md`)

---

### AP-6.7 Phase-6-Befehle und Parser-Erweiterung

- **Voraussetzungen/Dateien:** AP-6.2–6.6. Dateien: `src/bloodclaw/commands/registry.py` (MODIFY), `src/bloodclaw/commands/dispatcher.py` (MODIFY), `src/bloodclaw/commands/parser.py` (MODIFY), `tests/component/test_commands_models.py` (MODIFY), `tests/component/test_command_dispatcher.py` (MODIFY), `tests/component/test_command_parser.py` (MODIFY).
- **Implementierungsschritte:**
  1. Registry um die Phase-6-Befehle aus der Ownership-Matrix erweitern: `channels` (Aliase `platforms`, `platform`; Right READ für Status, pausieren/fortsetzen mit ADMIN), `activation`, `send`, `mute` (Gruppenregeln, WRITE), `topic`, `sethome` (Aliase `set-home`, `set_home`), `handoff`, `pair` (OWNER für Bestätigung/Widerruf), `image` (WRITE, TUI/Telegram); die TELEGRAM-Fläche bei den dafür vorgesehenen Befehlen freischalten.
  2. Handler implementieren: `ChannelStatusHandler` (Adapterstatus über RPC `channel.status`: Verbindung, letzte Synchronisation, verfügbare Fähigkeiten, Zustellfehler, nächster Versuch; pausieren/fortsetzen mit ADMIN per CAS auf `channel_accounts`), `ChannelGroupHandler` (`activation mention|always`, `send on|off|inherit`, `mute [Dauer]` — wirken nur innerhalb bestehender Allowlist, die Allowlist bleibt bindend), `TopicHandler` (`/topic off|help`, `/sethome` bestätigt das Standardziel), `HandoffHandler` (Sessionübergabe nur an beidseitig autorisierte Route, begrenzte redigierte Übergabe ohne Grant-Übernahme), `PairingHandler` (`/pair pending`, `/pair revoke <handle>`; Bestätigung nur lokale Betreiberoberfläche), `ImageAttachmentHandler` (lokale Dateiauswahl → `DocumentRegistry`).
  3. `ApprovalCommandHandler` um Kanal-Eingänge erweitern: Telegram-Button-Callbacks und Signal-Token-Antworten werden auf denselben Handler abgebildet (nach `consume_channel_approval`); `/approve <id> once|session`, `/deny <id>` bleiben auf autorisierten interaktiven Routen.
  4. Parser: `normalize_name(name, surface)` für die Telegram-Unterstrich-Normalisierung (Bindestrich im registrierten Namen → Unterstrich-Schreibweise akzeptieren; die Textform bleibt gültig).
- **Produktive Verdrahtung:** Kanal-Eingänge (Telegram/Signal) und TUI nutzen denselben Parser/Dispatcher; `/channels` ist in der TUI und in autorisierten privaten Kanal-Chats erreichbar; Verwaltungsaktionen nur mit passender Rolle; Hilfe/Vervollständigung leiten sich aus der Registry ab.
- **Fehlerbehandlung/Sicherheitsgrenzen:** Gruppenfreigabe ersetzt keine persönliche Berechtigung; `/send` und `/mute` hebeln die Allowlist nicht aus; `/handoff` ohne beidseitige Autorisierung → Ablehnung; `/pair`-Bestätigung nur OWNER und lokal; unbekannte Kanal-Befehle auf nicht registrierten Flächen → `surface_not_allowed`.
- **Tests:** `test_commands_models.py::test_phase6_commands_registered_with_handlers`, `::test_channel_alias_platforms`, `::test_gateway_not_channel_alias` (sichert PE-5-2: `gateway` löst zur Gateway-Verwaltung auf, `channels` zur Kanalübersicht); `test_command_dispatcher.py::test_channels_status_read`, `::test_channel_pause_requires_admin`, `::test_activation_does_not_override_allowlist`, `::test_handoff_requires_bilateral_authorization`, `::test_pair_confirm_owner_only`, `::test_image_requires_document_registry`; `test_command_parser.py::test_telegram_underscore_normalization`, `::test_surface_telegram_allowed_for_registered`.
- **Akzeptanzkriterien:** (1) Alle Phase-6-Befehle registriert **mit** Handlern im selben Paket (`assert_complete` grün); (2) Rechte- und Allowlist-Grenzen in Negativtests; (3) Parser-Normalisierung nachgewiesen.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_commands_models.py tests/component/test_command_dispatcher.py tests/component/test_command_parser.py`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (Telegram-Systemtest: `/channels` im privaten Chat zeigt den Adapterstatus; `/topic off` im Topic wirkt nur dort)

---

### AP-6.8 Optionale Web-UI

- **Voraussetzungen/Dateien:** AP-6.1–6.3 (Gateway-RPC steht), Phase 5 (Config-Sektionen). Dateien: `src/bloodclaw/web/server.py` (ADD), `src/bloodclaw/web/auth.py` (ADD), `src/bloodclaw/web/__init__.py` (ADD (nur bei freiem Zielpfad, sonst `unversioned_target_conflict`)), `src/bloodclaw/gateway/bootstrap.py` (MODIFY: Web-Gate), `src/bloodclaw/config/loader.py`/`schema.py`/`validation.py` (MODIFY: `ui.web`), `tests/component/test_web_ui.py` (ADD).
- **Implementierungsschritte:**
  1. `web/auth.py` nach Abschnitt 6.9: Token-Ausgabe (0600-Datei unter data_root, einmalige Terminalausgabe), Bearer-Prüfung constant-time, Rollen-Mapping (OWNER/ADMIN/VIEWER), CSRF-Doppelprüfung (Header plus Origin) für alle schreibenden Methoden.
  2. `web/server.py` nach Abschnitt 6.9 (PE-6-2: stdlib `http.server` mit asyncio-Brücke): Endpunkte `GET /api/status`, `GET /api/sessions`, `GET /api/sessions/{id}/messages`, `POST /api/turn`, `POST /api/command`, `GET /api/approvals`, `POST /api/approvals/{id}/decision`, `GET /api/channels`; jeder Endpunkt authentifiziert, schreibende zusätzlich CSRF-geprüft und rollengebunden (VIEWER nur GET); alle Endpunkte als Proxy zum Gateway-RPC mit Principal aus `WebAuth`.
  3. `gateway/bootstrap.py`: Web-Gate — bei `ui.web.enabled=false` wird `WebServer` nicht instanziiert und **kein Socket geöffnet**; bei `enabled=true` Default-Bind `127.0.0.1`, Nicht-Loopback nur mit expliziter Config und Auth; Start erst nach Gateway-Bereitschaft.
  4. Config: `WebUiConfig` aus Abschnitt 6.9 als validierte Sicht auf `ui.web` implementieren (`enabled=false` Default, absoluter `token_path` unter `data_root`, `host`, `port`, `allowed_origins`, Rollen-Zuordnung); die Validierung blockiert den Start bei sicherheitswidrigen Kombinationen (z. B. Nicht-Loopback ohne Auth oder relative Token-Pfade).
- **Produktive Verdrahtung:** Browser → `WebServer` → `WebAuth` → Gateway-RPC → dieselben Handler/Storage wie TUI und Kanäle; keine zweite Policy, keine zweiten Sessions; ausgehende Inhalte durchlaufen denselben Leak-Detector.
- **Fehlerbehandlung/Sicherheitsgrenzen:** Kein Listener im Default; CSRF-Fehlschlag → 403 ohne Nebenwirkung; fehlende/ungültige Auth → 401; Rollenverletzung → 403; Geräte-/Secret-Mutationen haben keine Web-Endpunkte (404); Security-Header (kein offenes CORS, `X-Content-Type-Options: nosniff`); das Token erscheint nie in URLs oder Logs.
- **Tests:** `tests/component/test_web_ui.py`: `test_disabled_means_no_listener` (Bootstrap mit `enabled=false` → Verbindungsversuch auf den konfigurierten Port schlägt fehl, kein Socket existiert), `test_enabled_loopback_requires_auth` (ohne Token → 401), `test_viewer_cannot_post` (VIEWER plus POST → 403), `test_csrf_missing_header_rejected` (POST ohne CSRF-Header → 403), `test_csrf_foreign_origin_rejected`, `test_owner_can_post_command` (OWNER plus Token plus CSRF → der Befehl läuft über denselben Dispatcher), `test_no_device_or_secret_write_endpoints` (POST /api/devices, /api/secrets → 404), `test_token_not_in_logs`. Negativ: manipulierter Origin-Header, abgelaufenes Token, Injection-Versuch in Pfadparametern (404/400 ohne Wirkung).
- **Akzeptanzkriterien:** (1) Default-aus ohne Listener nachweisbar; (2) Auth/Rollen/CSRF grün inkl. Negativfälle; (3) der Befehlspfad nutzt denselben Dispatcher; (4) keine Geräte-/Secret-Schreibendpunkte.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_web_ui.py`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (manuelles Protokoll `tests/manual/web-ui.md`: aktivierte Instanz am Loopback, Login mit Token, Status-Ansicht, CSRF-Negativfall)

---

### AP-6.9 Vertragssuite, Systemtests und Abnahme

- **Voraussetzungen/Dateien:** AP-6.1–6.8. Dateien: `tests/component/test_channel_contract.py` (ergänzen), `tests/system/test_channel_boundary.py` (ADD), `tests/manual/telegram-boundary.md`, `signal-boundary.md`, `web-ui.md` (ausfüllen), `ARCHITECTURE.md`/`DESIGN.md`/`COMMANDS.md` (MODIFY: Restpunkte aus Abschnitt 13).
- **Implementierungsschritte:**
  1. Gemeinsame Adapter-Vertragssuite finalisieren: dieselben Fälle laufen gegen `TelegramAdapter` und `SignalAdapter` mit ihren Fake-Transporten — Empfang, Fremdabsender, falsches Zielkonto, doppelte Zustellung, Neustart, redigierte Antwort, Cursor-Persistenz, Approval-Exactly-once.
  2. Systemtests `tests/system/test_channel_boundary.py`: Request→Response über Adapter→Gateway→AgentCore→Outbox→Adapter, nur externe APIs gemockt.
  3. Abnahmefälle aus BUILD_PLAN.md Phase 6 und DESIGN.md §14 als manuelle Protokolle ausführen und ausfüllen.
- **Produktive Verdrahtung:** Die Suite belegt, dass beide Adapter denselben Vertrag erfüllen; die Systemtests belegen den End-to-End-Pfad über die echten internen Grenzen.
- **Fehlerbehandlung/Sicherheitsgrenzen:** Wie in den Einzelpaketen; zusätzlich: zwei Konten mit gleichem Anzeigenamen und getrennten Themen dürfen keine Sessions vermischen; fremder Button, wiederholte Antwort, geänderter Auftrag und Timeout starten kein Tool; im erlaubten Ursprungsdialog genau eine Ausführung.
- **Tests (verbindliche Abnahmefälle):** `test_two_accounts_same_display_name_separate_topics`, `test_foreign_button_starts_no_tool`, `test_replayed_callback_starts_no_tool`, `test_changed_payload_invalidates_approval`, `test_timeout_denies`, `test_exactly_one_execution_in_origin_dialog`, `test_web_disabled_no_listener` (Wiederholung aus AP-6.8 auf Systemebene), `test_restart_mid_flow_resumes_cursor_without_duplicates`, `test_leak_detector_redacts_outbound_channel_answer`.
- **Akzeptanzkriterien:** (1) Vertragssuite für beide Adapter grün; (2) alle Abnahmefälle mit Protokoll nachgewiesen; (3) Definition of Done (Abschnitt 12) abhakbar; (4) Doku-Abgleich vollständig.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_channel_contract.py tests/system/test_channel_boundary.py`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (die Systemtests plus die ausgefüllten manuellen Protokolle je Kanal)

---

## 9. End-to-End-Abläufe

### 9.1 Hauptpfad: Telegram-Nachricht → Antwort

1. Nutzer sendet eine Textnachricht im privaten Telegram-Chat; `TelegramAdapter.run` empfängt das Update über Long Polling.
2. Der Adapter baut `InboundEvent` (message_id, conversation, topic, sender_handle, raw_cursor=update_id) und ruft `host.resolve_identity` → `ChannelIdentityService` prüft Pairing/Allowlist → `Principal` plus Herkunft aus verifizierter Bindung (sonst `untrusted`) plus `SessionKey`.
3. `host.accept_inbound` ruft für Turn-Eingänge einmal `SessionScheduler.submit` auf. Nachricht, Queue-Eintrag und Cursor werden gemeinsam bestätigt. Kein zusätzliches Enqueue.
4. `next_action` beansprucht den Auftrag. `AgentCore.run` verarbeitet ihn (Budget, Route, Thinking aus den Session-Overrides); die ausgehende Antwort wird redigiert (`LeakDetector.redact`) und über `OutboxService.enqueue` mit Idempotenzschlüssel persistiert.
5. `OutboxService.drain` prüft vor Versand erneut Policy/Konto/Ziel und versendet über `TelegramAdapter.send` im Ursprungschat/-topic; Status `sent` mit `platform_ref`.

### 9.2 Fehlerpfad: Approval auf einer Kanal-Fläche

1. Ein Tool-Aufruf erfordert eine Freigabe; der `ToolDispatcher` erzeugt den Approval-Request (Migration 6); das Gateway bindet ihn über `bind_channel_approval` an den Ursprungs-Chat und stellt die Freigabekarte (Telegram-Button) bzw. den Token-Prompt (Signal) über die Outbox zu.
2. Der Nutzer tippt den Button / antwortet `<token> approve`; der Adapter reicht den Callback ein; `consume_channel_approval` prüft Empfänger, Revision, Ablauf und Policy und verbraucht die Bindung per CAS genau einmal; die Entscheidung wird per CAS in den kanonischen Approval-Store geschrieben.
3. Der `ToolDispatcher` setzt die Ausführung fort (Policy-Revision unverändert) oder lehnt ab (`policy_changed_during_approval`).
4. Fehlerfälle: fremder Chat → `foreign_recipient`; wiederholter Callback → `already_consumed`; abgelaufen → `expired`; Timeout ohne Antwort → Ablehnung; geänderter Auftrag (andere Argumente) → `revision_conflict`. In allen Fällen: kein Tool-Start.

### 9.3 Abbruch und Neustart mitten im Fluss

1. Gateway-Neustart während offener Outbox-Zeilen und eines ausstehenden Approval-Prompts.
2. Nach dem Start: Migration 9 ist angewendet; die Cursor stehen in `channel_cursors`; `TelegramAdapter.run` setzt das Long Polling mit `offset=cursor+1` fort — bereits verarbeitete Updates werden nicht erneut dispatcht (Dedup zusätzlich über den komponierten PK).
3. `OutboxService.drain` nimmt `pending`-Zeilen wieder auf; `unclear`-Zeilen werden **nicht** automatisch wiederholt, sondern sichtbar zur Betreiberklärung gehalten.
4. `channel_approvals` mit `status='pending'` bleiben bis `expires_at` gültig; ein nach dem Neustart eintreffender Callback wird genau einmal verbraucht; bereits `consumed`-Bindungen wirken nicht erneut.

### 9.4 Web-UI ein- und ausschalten

1. Default: `ui.web.enabled=false`; das Gateway startet ohne Web-Listener (Negativnachweis: kein gebundener Port).
2. Der Betreiber setzt `enabled=true` (atomarer Config-Write, owner-only) und startet neu; `WebAuth.issue_token` schreibt das Token in eine 0600-Datei und gibt es einmal am Terminal aus; `WebServer` bindet `127.0.0.1:<port>`.
3. Der Browser-Client authentifiziert sich mit dem Bearer-Token; lesende Aufrufe sind mit Rolle VIEWER möglich; schreibende Aufrufe brauchen CSRF-Header plus Origin und eine höhere Rolle; alles läuft über denselben Gateway-RPC/Dispatcher.
4. Der Betreiber setzt `enabled=false` und startet neu; der Listener wird nicht mehr erzeugt; bestehende Verbindungen werden beim Shutdown geschlossen.

## 10. High-Throughput-Teststrategie

- **Gebündelte Änderungen:** Jedes AP ändert seine Dateien in einem Durchgang; die Migration der `get_message`/`accept_message`-Aufrufstellen (AP-6.1) ist eine mechanische Änderung an mehr als fünf Dateien und wird in einem reproduzierbaren Durchgang mit Diff-Kontrolle erledigt.
- **Während der Umsetzung:** Nur betroffene Pfade prüfen, z. B. `uv run --locked ruff check src/bloodclaw/channels/telegram.py`; keine projektweiten Scans zwischen Paketen.
- **Paketende:** Einmal die kleinste aussagekräftige Auswahl je AP (Checklisten); Negativtests und User-Boundary-Nachweise bleiben Pflicht.
- **Abschlusslauf pro PR:** `uv sync --locked && uv run --locked ruff check . && .venv/bin/pyright && .venv/bin/pytest -m "not live" --ignore=tests/live && .venv/bin/bloodclaw eval run` einmal je PR; CI-Ergebnisse nicht duplizieren.
- **Echte SQLite-Nutzung:** Migrations-, Dedup-, CAS-, Outbox- und Approval-Tests gegen echte SQLite-Dateien (Bestandsmuster), niemals Mocks; der PK-Umbau wird an Kopien mit Zeilenzahl- und FTS-Vergleich geprüft.
- **Injizierte Zeit/Zufall/Provider:** Uhr über das `Clock`-Protokoll aus `core/turn.py` injizierbar (Approval-Expiry, Pairing-TTL, Outbox-Zeiten); Zufall (Tokens, Idempotenzschlüssel) über injizierbare Generatoren; Telegram-/Signal-Gegenstellen über `tests/support/fake_telegram.py` und `fake_signal_cli.py`; STT/TTS über Mock-Implementierungen.
- **Async-Fälle:** Reconnect, Timeout, verspätete Callback-Zustellung und Abbruch während des Versands werden mit `asyncio.Event` und kontrollierter Uhr getestet.
- **Keine Live-Konten:** Echte Telegram-/Signal-Konten ausschließlich in expliziten Live-Tests (`pytest -m live`, `BLOODCLAW_TEST_*`-Umgebungsvariablen, synthetische Daten); nie in CI oder Standardläufen.

## 11. User-Boundary-Matrix

| Nutzeraktion | Äußerste Grenze | Umgebung/Viewport | Erwartung | Erforderlicher Beweis |
|---|---|---|---|---|
| Telegram-Nachricht im privaten Chat senden | Bot-API ↔ `TelegramAdapter` ↔ Gateway | Fake-Telegram-Systemtest | Genau ein Turn, Antwort im Ursprungschat | `test_long_poll_cursor_advances_only_after_accept` plus Systemtest |
| Zwei Konten mit gleichem Anzeigenamen, getrennte Topics | Adapter plus Session-Zuordnung | Systemtest | Sessions bleiben getrennt, keine Vermischung | `test_two_accounts_same_display_name_separate_topics` |
| Fremder Button (Callback aus einem anderen Chat) | `consume_channel_approval` | Systemtest | Kein Tool-Start, `foreign_recipient` | `test_foreign_button_starts_no_tool` |
| Wiederholte Callback-Zustellung (Replay, auch nach Neustart) | Storage-CAS | Systemtest mit Neustart | Genau eine Wirkung, danach `already_consumed` | `test_replayed_callback_starts_no_tool`, `test_replay_after_restart_no_effect` |
| Geänderter Auftrag nach der Freigabeanfrage | Revisionsbindung | Systemtest | `revision_conflict`, kein Tool-Start | `test_changed_payload_invalidates_approval` |
| Approval-Timeout ohne Antwort | Expiry-Prüfung | Kontrollierte Uhr | Ablehnung, kein Tool-Start | `test_timeout_denies` |
| Erlaubter Ursprungsdialog mit Freigabe | Gesamtkette | Systemtest | Genau eine Tool-Ausführung | `test_exactly_one_execution_in_origin_dialog` |
| Signal-Token-Antwort `<token> approve` | signal-cli-JSON-RPC ↔ Adapter | Fake-Signal-Systemtest | Genau eine Ausführung; fremder Absender abgelehnt | `test_token_approval_exactly_once`, `test_token_foreign_sender_rejected` |
| Sprachnachricht senden (Telegram/Signal) | Medienpfad → STT | Systemtest mit Mock-STT | Nur finales Transkript wird Nutzereingabe | `test_voice_message_stt_final_only` (beide Adapter) |
| Bild-Anhang senden | Medienpfad → `DocumentRegistry` | Systemtest | Metadaten-Antwort mit sichtbarer Warning, Inhalt untrusted | `test_image_metadata_only_without_vision` plus Telegram-Systemtest |
| Web-UI bei `enabled=false` aufrufen | Gateway-Bootstrap | Komponententest | Kein Listener, Verbindung schlägt fehl | `test_disabled_means_no_listener` |
| Web-UI schreiben ohne CSRF-Token | `WebAuth.check_csrf` | Komponententest | 403 ohne Nebenwirkung | `test_csrf_missing_header_rejected` |
| `/channels` im Telegram-Privat chat | Parser→Dispatcher→RPC | Systemtest | Adapterstatus sichtbar; Pause nur mit ADMIN | `test_channels_status_read`, `test_channel_pause_requires_admin` |
| `/pair` mit Bestätigung in der TUI | Pairing-Service | TUI-Systemtest | Sender danach autorisiert; Widerruf sperrt sofort | `test_pairing_roundtrip`, `test_revoke_blocks_further_delivery` |

## 12. Definition of Done und sitzungsübergreifende Checkliste

**Pakete:**
- [ ] AP-6.1 Migration 9 inkl. PK-Umbau und FTS-Rebuild (mit Doku-Abgleich PE-6-1..P6-7)
- [ ] AP-6.2 Kanalvertrag und Gateway-Identität
- [ ] AP-6.3 Outbox und revisionsgebundene Kanal-Approvals
- [ ] AP-6.4 Telegram-Adapter vollständig
- [ ] AP-6.5 Signal-Adapter vollständig
- [ ] AP-6.6 Dokumentenextraktor (Text/Markdown/Audio/Bilder)
- [ ] AP-6.7 Phase-6-Befehle registriert mit Handlern
- [ ] AP-6.8 Optionale Web-UI (Default aus, Auth/Rollen/CSRF)
- [ ] AP-6.9 Vertragssuite, Systemtests, Abnahmeprotokolle

**Migrationen:**
- [ ] Version 9 an einer Kopie von v8 geprobt (Upgrade, Interrupt-Atomarität unter der registerweiten `BEGIN IMMEDIATE`/`COMMIT`-Umschließung, Neustart)
- [ ] PK-Umbau mit Zeilenzahlvergleich, 10er-Stichprobe **in allen 13 Spalten** (inkl. `session_id`/`seq`/`role`/`turn_id`/`provenance`), Index-Nachweis (`idx_messages_session`, `idx_messages_session_seq`, `idx_messages_turn`) und FTS-Trefferprobe nachgewiesen
- [ ] `SCHEMA_VERSION = 9`; Rollback-Pfad an einer Sicherungskopie geübt

**Fixtures/Tests:**
- [ ] Vertragssuite für Telegram **und** Signal grün
- [ ] Alle in Abschnitt 8 genannten Testdateien grün inkl. Negativfälle
- [ ] Systemtests `tests/system/test_channel_boundary.py` grün
- [ ] Manuelle Protokolle `telegram-boundary.md`, `signal-boundary.md`, `web-ui.md` ausgefüllt

**Doku:**
- [ ] Planungsentscheidungen PE-6-1..P6-7 synchronisiert (AP-6.1)
- [ ] Abschlussbericht nach AGENTS.md Regel 20

**Offene Fremdnachweise (blockieren die Abnahme, wenn nicht geliefert):**
- [ ] Phase-3-Nachweis: kanonischer Approval-Store `approval_requests(request_id, …)` mit `Storage.decide_approval(...)` aus Migration 6 (Referenzziel von `channel_approvals`)
- [ ] Phase-2-Nachweis: `gateway/queue.py` mit `SessionScheduler` (`submit`/`next_action`/`complete`) produktiv
- [ ] Phase-5-Nachweis: `UrllibTransport`, STT/TTS-Routen, `LeakDetector.redact()` produktiv

## 13. Rollback, Dokumentationsabgleich und Handoff

**Rollback (konkret):**
1. Ohne Schemaänderung (AP-6.2–6.9 außer 6.1): den betroffenen PR per Revert zurücknehmen; Kanal-Adapter werden deaktiviert (`channel_accounts.enabled=0` bzw. Config), ausgehende Outbox-Zeilen bleiben persistent und gehen nicht verloren.
2. Mit Migration 9 (AP-6.1): Schreibzugriffe stoppen, Gateway kontrolliert stoppen, Bestand samt WAL sichern. Da Schema 8 den globalen `message_id`-PK erwartet, ist ein Rückstart auf altem Binary nur mit der **vor dem Umbau erstellten und verifizierten Sicherungskopie** möglich; die produktive Datei nach dem Umbau wird für eine spätere erneute Migration aufbewahrt. Keine automatische Rückmigration; keine erneute Ausführung unklarer Versandaufträge (`unclear`-Outbox-Zeilen bleiben ungeklärt und werden nicht wiederholt).
3. Web-UI: `ui.web.enabled=false` plus Neustart entfernt den Listener vollständig; die Token-Datei wird beim Deaktivieren gelöscht.

**Dokumentationsabgleich (verpflichtend, erstes Paket AP-6.1):** Folgende Planungsentscheidungen präzisieren Spezifikationstext und müssen in `ARCHITECTURE.md`, `DESIGN.md`, `COMMANDS.md` sowie ggf. `first_build/README.md` synchronisiert werden (keine Sicherheitsabschwächung):

- **PE-6-1 Signal-Transport:** Signal wird über einen externen `signal-cli`-Daemon im JSON-RPC-Modus über einen Unix-Socket angebunden (statt über eine Python-Bibliothek). Betrifft: `ARCHITECTURE.md` §4 Adapter-Tabelle (Signal-Zeile um den Transport präzisieren), `DESIGN.md` §3 Signal, `DESIGN.md` §13 (`channels.signal`).
- **PE-6-2 Web-UI-Technik:** Die optionale Web-UI nutzt die Python-Standardbibliothek (`http.server` mit asyncio-Brücke) statt eines Web-Frameworks; Auth über ein bei Aktivierung ausgegebenes Bearer-Token in einer 0600-Datei; CSRF über die Doppelprüfung von `X-BloodClaw-CSRF`-Header und Origin. Betrifft: `DESIGN.md` §2 Web-UI und §13 (`ui.web`), `ARCHITECTURE.md` §3.1 (Authentifizierung bei Nicht-Loopback).
- **PE-6-3 Telegram-Menü aus der Registry:** Das Kurzmenü enthält nur tatsächlich registrierte Befehle; `/skill` erscheint erst mit Phase 8. Betrifft: `DESIGN.md` §3 Telegram (Menüfolge), `COMMANDS.md` Bedienregeln.
- **PE-6-4 Audio/Bilder im Extraktor:** Audio-„Extraktion“ ist die Transkription über die konfigurierte STT-Route; ohne STT-Route wird `unsupported` mit Warning geliefert. Bilder liefern ohne explizit konfigurierte Vision-Route nur Metadaten mit Warning `vision_not_configured`; OCR und Bildbeschreibung sind Phase 12. Betrifft: `ARCHITECTURE.md` §4 „Anhänge“, `DESIGN.md` §2 Dateien und Browser.
- **PE-6-5 Registerweite Migrationsumschließung:** Migration 9 läuft wie jede Version unter der Umschließung durch `apply_migrations` aus Phase 2 (`BEGIN IMMEDIATE`, DDL und `schema_version`-Update in einem `executescript`, `COMMIT`; bei Fehler `Rollback`) — auch der `messages`-PK-Umbau mit `DROP TABLE`; es gibt keine phasenspezifische Sonderregel mit einzelnen `execute`-Aufrufen. Der Umbau erhält alle Spalten aus Migration 3 und 5 und legt `idx_messages_session`, `idx_messages_session_seq`, `idx_messages_turn` neu an; `channel_media` wird wegen seines FK erst nach dem PK-Umbau angelegt. Betrifft: `first_build/README.md` §6 (Migrationsdurchführung präzisieren), `ARCHITECTURE.md` §14.1.
- **PE-6-6 Kanal-Approvals als Bindungen:** `channel_approvals` referenziert den kanonischen Approval-Store aus Migration 6 und hält nur die Zustell-/Verbrauchsbindung (Token-Hash, Revision, Status); die Entscheidung selbst bleibt im Approval-Store — keine zweite Entscheidungswahrheit. Betrifft: `ARCHITECTURE.md` §3.4 und §4 „Befehlsverarbeitung und Telegram“, `DESIGN.md` §6.2.
- **PE-6-7 Keine neuen Dependenzen:** Telegram über die Bot-HTTP-API mit dem vorhandenen `UrllibTransport`, Signal über den externen `signal-cli`-Prozess, Web-UI über die Standardbibliothek — `pyproject.toml`/`uv.lock` bleiben in Phase 6 unverändert. Betrifft: `first_build/README.md` §4 (Abhängigkeiten-Absatz präzisieren), `DESIGN.md` §13.

**Handoff (verpflichtender Abschlussbericht gemäß AGENTS.md Regel 20):** Geänderte Dateien (Abschnitt 5), tatsächlich ausgeführte Validierungen mit Befehlen und Ergebnissen (Checklisten), Verhalten (E2E-Abläufe 9.1–9.4 mit beobachtetem Ergebnis), Risiken (Adapter gegen simulierte Gegenstellen nachgewiesen, nicht gegen Live-Telegram/-Signal; Live-Nachweise bleiben opt-in und der Phase-16-Abnahme vorbehalten; Web-UI gegen Loopback getestet), Nebenwirkungen (neue kanalseitige Tabellenfamilien, PK-Umbau an `messages` mit verpflichtender Vorab-Sicherung, keine neuen Python-Dependenzen), Rollback-Pfad (oben), offene Punkte und Blocker (Fremdnachweise aus Abschnitt 12). Keine Behauptung „fertig“ oder „getestet“ ohne Evidenz.
