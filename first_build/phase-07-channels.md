# Phase 7 · Weitere Kanäle

## 1. Metadaten

| Feld | Wert |
|---|---|
| Phase | 7 — Weitere Kanäle (WhatsApp, Slack, Discord, XMPP, Matrix, Threema, E-Mail) |
| Ist-Status | Offen. Aus Phase 6 versioniert vorhanden: Kanalvertrag (`channels/contract.py` mit `ChannelAdapter`/`ChannelHost`/`InboundEvent`), Gateway-Identität (`channels/identity.py`), Outbox (`channels/outbox.py`), revisionsgebundene Kanal-Approvals (`channel_approvals`), Dokumentenextraktor (`worker/documents.py`), Telegram- und Signal-Adapter, Migration 9 mit komponiertem Nachrichten-PK `(channel, account, message_id)`. Die sieben Adapter dieser Phase fehlen vollständig. |
| Voraussetzungen | Phase 6 abgeschlossen gemäß `phase-06-telegram-signal-web.md` (Definition of Done dort, Vertragssuite für Telegram und Signal grün). Erwartete Nachweise: `ChannelType`-Enum erweiterbar, `ChannelHost`-Vertrag stabil, `channel_accounts`/`channel_cursors`/`channel_outbox`/`channel_approvals` produktiv. |
| Reservierte Migration | Gateway-Version **10** — E-Mail-UID/Zuordnung/Quarantäne/Entwürfe und kanal-spezifische Zustellregeln. Nummer nicht änderbar (first_build/README.md §6). |
| Äußerste Produktionsgrenze | Je Adapter die echte Transportgrenze mit simulierter Gegenstelle: WhatsApp-Cloud-API-Webhook (HTTPS-Signatur), Slack Socket Mode/Events API, Discord Gateway/Interactions, XMPP-TLS/SASL, Matrix `/sync`, Threema-HTTPS-Callback (HMAC), IMAP/SMTP über TLS. Nachweis am jeweiligen Adapter plus gemeinsamer Vertragssuite. |

## 2. Ziel und Nicht-Ziele

**Messbarer Endzustand:** Alle neun Kanäle aus ARCHITECTURE.md §4 besitzen einen versionierten Adapter am gemeinsamen Vertrag aus Phase 6 und bestehen dieselbe Vertragssuite. Migration 10 ist angewendet: E-Mail besitzt persistenten UID-Zustand mit UIDVALIDITY-Behandlung, Nachrichtenzuordnung, Quarantäne und revisionsgebundene Versandentwürfe; kanal-spezifische Zustellregeln (z. B. WhatsApp-Vorlagen) liegen in `channel_delivery_rules`. E-Mail wertet strikt keine Befehle und keine Freigabeantworten aus; IMAP läuft read-only; SMTP ist ein separater Adapter mit revisionsgebundener Versandfreigabe. Für jeden Adapter liegen die Fälle aus DESIGN.md §14 mit simulierten Gegenstellen als Nachweise vor (ungültige Signaturen, fremde Installation, Wiederholung nach Verbindungsabbruch, geänderte UIDVALIDITY, unklare Zustellung ohne blinde Wiederholung).

**Ausdrücklich ausgeschlossen (Nicht-Ziele):**
- Änderungen am Kanalvertrag aus Phase 6 — er bleibt stabil; Phase 7 erweitert ihn nur um adapter-spezifische Fähigkeitswerte und Eingangsnormalisierung.
- E-Mail-Befehle oder E-Mail-Freigaben — ausdrücklich verboten (Abschnitt 6.10).
- OCR/PDF/DOCX-Extraktion für Kanal-Anhänge — Phase 12 am bestehenden `worker/documents.py`-Pfad.
- Echte Produktivkonten in Tests — nur simulierte Gegenstellen; Live-Tests bleiben opt-in.
- Webhooks mit Verwaltungszugriff — inbound Webhooks erhalten ausschließlich die jeweils benötigte Callback-Route ohne Verwaltungszugriff (ARCHITECTURE.md §4).

## 3. Verbindliche Quellen

| Quelle | Abschnitte | Bedeutung für diese Phase |
|---|---|---|
| `AGENTS.md` | Muss-Anforderung „Channels“ (neun Kanäle, jedes Konto einzeln aktivieren, Absender/Gruppen/Threads getrennt autorisieren, E-Mail per IMAP standardmäßig nur lesen, Versand separat per SMTP, E-Mail-Inhalte erteilen keine Befehle oder Freigaben); Arbeitsregeln 2, 3, 5, 11–12, 14–16, 20 | Kanalgrenzen, E-Mail-Grenze, Test- und Live-Regeln |
| `ARCHITECTURE.md` | §4 „Kanaladapter und Zuständigkeiten“ inkl. Adapter-Tabelle (WhatsApp, Slack, Discord, XMPP, Matrix, Threema, E-Mail) und „Eingang und Versand“ sowie „E-Mail-Grenze“; §3.2 Schicht 1; §3.4 Freigabe-Routing | Verbindliche Transport-, Identitäts- und Cursor-Anforderungen je Adapter |
| `DESIGN.md` | §3 Channels (WhatsApp, Slack, Discord, XMPP, Matrix, Threema, E-Mail über IMAP, Gemeinsame Kanalverwaltung); §6.2 Freigaben; §14 Akzeptanzkriterien (Adapter-Fälle, IMAP-Fälle) | UX-Soll und Abnahmefälle je Adapter |
| `COMMANDS.md` | „Bedienregeln und Kanalgrenzen“ (`/bloodclaw <Befehl>` für Slack/Discord, `!bc <Befehl>` für XMPP/Matrix, Textbefehle für WhatsApp/Threema, keinerlei Befehle in E-Mails) | Befehlsfläche je Adapter |
| `BUILD_PLAN.md` | Abschnitt „7 · Weitere Kanäle“ inkl. Abnahme; Abhängigkeitszeile „Kanalbetrieb: 6 nach 5, dann 7“; „Je Adapter einen PR mit gemeinsamer Vertragssuite“ | Restumfang, PR-Struktur und Abnahme |
| `first_build/README.md` | §4 Zielstruktur (`channels/*.py`), §6 Migrationsregister (Version 10), §7 Querschnittsentscheidungen, §8 Template, §9 Verbotsregeln | Verbindlicher Rahmen dieser Datei |
| `phase-06-telegram-signal-web.md` | Abschnitt 6.1 Kanalvertrag, 6.3 Kanal-Approvals, 6.4 Outbox, 6.8 Dokumentenextraktor, Abschnitt 7 Migration 9 | Stabiler Vorgänger-Vertrag, auf dem alle Adapter dieser Phase aufsetzen |

## 4. Bestand und Lücken

**Versionierter Bestand (verbindlich, aus Phase 6):**

| Datei | Vorhandene Symbole | Bedeutung für Phase 7 |
|---|---|---|
| `src/bloodclaw/channels/contract.py` | `ChannelType` (TELEGRAM, SIGNAL), `ChannelAdapter`, `ChannelHost`, `InboundEvent`, `MediaRef`, `IdentityResolution`, `AcceptResult`, `DeliveryResult`, `OutboxItem`, `CallbackResult`, `ChannelCapabilities` | Wird um die sieben neuen `ChannelType`-Werte und adapter-spezifische Fähigkeiten erweitert; Vertrag selbst bleibt unverändert |
| `src/bloodclaw/channels/identity.py` | `ChannelIdentityService.resolve/request_pairing/confirm_pairing/revoke_pairing` | Wiederverwendung unverändert; adapter-spezifische Identitätsmerkmale (z. B. Slack team_id, Matrix room_id) werden als `conversation`/`sender_handle`-Kontext abgebildet |
| `src/bloodclaw/channels/outbox.py` | `OutboxService.enqueue/drain/mark_sent/mark_failed/mark_unclear` | Versand aller neuen Adapter läuft über dieselbe Outbox mit Pre-Send-Re-Checks |
| `src/bloodclaw/storage/worker.py` | Migration 9: `channel_accounts`, `channel_cursors`, `channel_outbox`, `channel_pairing`, `channel_media`, `channel_approvals`, `messages` mit PK `(channel, account, message_id)`, `accept_inbound` | Migrationsbasis für Version 10; `accept_inbound` bleibt der einzige Eingangspfad |
| `src/bloodclaw/worker/documents.py` | `DocumentRegistry` mit Text/Markdown/Audio/Bild-Extraktoren | Anhangsverarbeitung aller neuen Adapter über denselben Registry-Pfad |
| `src/bloodclaw/commands/registry.py` | `Surface` (CLI/TUI/TELEGRAM/WEB/ALL), Phase-5/6-Befehle | `Surface` wird um SLACK/DISCORD/WHATSAPP/XMPP/MATRIX/THREEMA erweitert; **kein** E-Mail-Surface (E-Mail hat keine Befehle) |

**Belegte Lücken (jeweils zu schließen in dieser Phase):**

1. **Sieben Adapter fehlen:** `channels/whatsapp.py`, `slack.py`, `discord.py`, `xmpp.py`, `matrix.py`, `threema.py`, `email.py` existieren nicht versioniert.
2. **Migration 10 fehlt:** kein persistenter E-Mail-UID-Zustand, keine UIDVALIDITY-Behandlung, keine Quarantäne, keine Versandentwürfe, keine kanal-spezifischen Zustellregeln.
3. **Vertragssuite deckt nur zwei Adapter ab:** die gemeinsamen Fälle müssen für alle neun Adapter laufen.
4. **Surface-Enum zu klein:** Slack/Discord/XMPP/Matrix/WhatsApp/Threema haben keine Fläche; deren Befehlseingänge (`/bloodclaw`, `!bc`, Textbefehle) sind nicht normalisiert.
5. **E-Mail-Grenze unimplementiert:** es gibt keinen read-only-IMAP-Pfad, keine UIDVALIDITY-Behandlung, keinen separaten SMTP-Adapter und keine revisionsgebundene Versandfreigabe.
6. **Kanal-spezifische Zustellregeln fehlen:** WhatsApp-Vorlagenpflicht/Fenster, Threema-Guthaben, Discord-Mentions-Regeln haben keinen persistenten Ort.

**Nicht-Baseline:** Unversionierte Entwürfe unter `src/bloodclaw/channels/` (Status `??`) sind gemäß first_build/README.md §1 keine Basis. Das Zielpfad-Gate gemäß README §1 ist verbindlich: Existiert am Zielpfad unversionierter Bestand, bricht das Paket mit `unversioned_target_conflict` ab und überschreibt nichts. Der Eigentümer muss den Bestand selbst sichern/entfernen oder ausdrücklich eine Übernahme freigeben; erst ein dokumentierter Review mit Diff, vollständiger Verdrahtung und Tests verwandelt das Paket in `MODIFY`.

## 5. Datei- und Änderungstabelle

| Pfad | Aktion | Verantwortung in dieser Phase |
|---|---|---|
| `src/bloodclaw/storage/migrations.py` | MODIFY | Zentrales Register `MIGRATIONS` aus Phase 2 um den zehnten Eintrag (Version 10, Index 9) mit kompletter DDL aus Abschnitt 7 erweitern (E-Mail-Zustand/Zuordnung/Quarantäne/Entwürfe, `channel_delivery_rules`) |
| `src/bloodclaw/storage/worker.py` | MODIFY | `SCHEMA_VERSION = 10`; E-Mail-Methoden (`email_state_get/set`, `email_map_insert`, `email_quarantine_insert/list`, `email_draft_*` mit CAS) und `delivery_rule_get/set` (CAS) |
| `src/bloodclaw/channels/contract.py` | MODIFY | `ChannelType` um WHATSAPP/SLACK/DISCORD/XMPP/MATRIX/THREEMA/EMAIL erweitern; `ChannelCapabilities` um `NATIVE_SLASH`, `TEXT_PREFIX`, `READ_ONLY` erweitern; keine Änderung an `ChannelAdapter`/`ChannelHost` |
| `src/bloodclaw/channels/whatsapp.py` | ADD (nur bei freiem Zielpfad, sonst `unversioned_target_conflict`) | `WhatsAppAdapter`: Cloud-API-Webhook mit Signaturprüfung, Messages API, Vorlagenregeln, Token-Approvals (Abschnitt 6.1) |
| `src/bloodclaw/channels/slack.py` | ADD (nur bei freiem Zielpfad, sonst `unversioned_target_conflict`) | `SlackAdapter`: Socket Mode (Default) oder signierte Events API, Web API, Thread-Bindung, interaktive Buttons (Abschnitt 6.2) |
| `src/bloodclaw/channels/discord.py` | ADD (nur bei freiem Zielpfad, sonst `unversioned_target_conflict`) | `DiscordAdapter`: Gateway mit minimalen Intents, Interactions mit Ed25519-Prüfung, REST-Antworten, Resume (Abschnitt 6.3) |
| `src/bloodclaw/channels/xmpp.py` | ADD (nur bei freiem Zielpfad, sonst `unversioned_target_conflict`) | `XMPPAdapter`: TLS/SASL, XEP-0198 Stream Management, Bare-JID-Identität, MUC opt-in, `!bc`-Präfix (Abschnitt 6.4) |
| `src/bloodclaw/channels/matrix.py` | ADD (nur bei freiem Zielpfad, sonst `unversioned_target_conflict`) | `MatrixAdapter`: `/sync` mit `next_batch` erst nach dauerhafter Verarbeitung, Threads, E2EE-Gerätevertrauen (Abschnitt 6.5) |
| `src/bloodclaw/channels/threema.py` | ADD (nur bei freiem Zielpfad, sonst `unversioned_target_conflict`) | `ThreemaAdapter`: Gateway E2E-Modus, HMAC-Callback-Prüfung, Schlüsselswechsel-Sperre, Guthaben-Sicht (Abschnitt 6.6) |
| `src/bloodclaw/channels/email.py` | ADD (nur bei freiem Zielpfad, sonst `unversioned_target_conflict`) | `EmailAdapter` (IMAP read-only mit UIDVALIDITY, Quarantäne, MIME-Limits) und `SmtpAdapter` (separater Versand mit revisionsgebundener Entwurfsfreigabe); strikt ohne Befehle/Freigaben aus E-Mail-Inhalten (Abschnitt 6.7) |
| `src/bloodclaw/commands/registry.py` | MODIFY | `Surface` um SLACK/DISCORD/WHATSAPP/XMPP/MATRIX/THREEMA erweitern (kein EMAIL); keine neuen Befehlsnamen in Phase 7 — die Plattform-Einstiege normalisieren auf bestehende Befehle |
| `src/bloodclaw/commands/parser.py` | MODIFY | Eingangs-Normalisierung je Surface: `/bloodclaw <Befehl> [Argumente]` (Slack/Discord), `!bc <Befehl> [Argumente]` (XMPP/Matrix), reine Textbefehle (WhatsApp/Threema); E-Mail-Eingänge werden gar nicht an den Parser gegeben |
| `src/bloodclaw/commands/dispatcher.py` | MODIFY | `ChannelStatusHandler` um die sieben neuen Adapter erweitern (Status/Pause/Fortsetzen je Konto); keine neuen Handler-Klassen nötig |
| `src/bloodclaw/gateway/bootstrap.py` | MODIFY | Adapter-Start für aktivierte Konten aller neun Typen; inbound Webhooks (WhatsApp/Slack/Threema) als eigene, explizit freigegebene HTTPS-Routen ohne Verwaltungszugriff |
| `src/bloodclaw/config/loader.py`, `schema.py`, `validation.py` | MODIFY | Sektionen `channels.whatsapp|slack|discord|xmpp|matrix|threema|email.accounts.<profil>` mit Validierung; Konten standardmäßig deaktiviert; SecretRefs; E-Mail: `read_only=true` fest verdrahtet, SMTP separat aktivierbar |
| `pyproject.toml` + `uv.lock` | MODIFY | Optionale Dependency-Gruppen je Adapter nur wo nötig: `xmpp` (`aioxmpp` oder `slixmpp` — konkrete Entscheidung PE-7-1: `slixmpp`), `matrix` (`matrix-nio`), `imap` (Standardbibliothek `imaplib`/`smtplib` — keine Dependence). WhatsApp/Slack/Discord/Threema über HTTPS mit vorhandenem `UrllibTransport` plus `websockets` für Slack Socket Mode/Discord Gateway (Gruppe `realtime`) |
| `tests/component/test_channel_contract.py` | MODIFY | Vertragssuite auf alle neun Adapter ausweiten (AP-7.2) |
| `tests/component/test_whatsapp_adapter.py`, `test_slack_adapter.py`, `test_discord_adapter.py`, `test_xmpp_adapter.py`, `test_matrix_adapter.py`, `test_threema_adapter.py`, `test_email_adapter.py` | ADD | Adapter-Fälle je Abschnitt 6.x inkl. Negativfälle |
| `tests/component/test_storage.py` | MODIFY | Migration-10-Tests inkl. UIDVALIDITY-Wechsel, Quarantäne, Entwurfs-CAS |
| `tests/system/test_channel_boundary.py` | MODIFY | Systemfälle für die sieben neuen Adapter (DESIGN.md §14) |
| `tests/support/fake_whatsapp.py`, `fake_slack.py`, `fake_discord.py`, `fake_xmpp.py`, `fake_matrix.py`, `fake_threema.py`, `fake_imap.py`, `fake_smtp.py` | ADD | Simulierte Gegenstellen je Transport |
| `tests/manual/channels-boundary.md` | ADD | Manuelles Abnahmeprotokoll über alle neun Kanäle (Revision/Aktion/Umgebung/Soll/Ist) |

## 6. Datenmodelle und Schnittstellen

Alle Adapter implementieren das `ChannelAdapter`-Protokoll aus Phase 6 unverändert (Abschnitt 6.1 von `phase-06-telegram-signal-web.md`): Empfang über `run(host, cancel)`, Versand über `send(item, cancel)`, Identität ausschließlich über `host.resolve_identity`, Dedup ausschließlich über `host.accept_inbound` (atomar mit Cursor), Freigaben ausschließlich über `host.submit_callback` mit revisionsgebundenem Exactly-once-Verbrauch. Die folgenden Unterabschnitte spezifizieren je Adapter Transport, Identität, Cursor/Dedup, Versand, Approvals, Befehlsfläche, DDL-Bedarf, Fehlerfälle und Tests. `channel` und `account` jedes `InboundEvent` tragen den `ChannelType`-Wert und das Kontoprofil; die Session-Zuordnung erfolgt über `SessionKey(account, channel, conversation, topic)`.

### 6.1 WhatsApp (`channels/whatsapp.py`)

- **Transport:** WhatsApp Business Platform Cloud API. Eingang über HTTPS-Webhook (POST von Meta) mit Signaturprüfung `X-Hub-Signature-256` = HMAC-SHA256 über den Rohbody mit dem App-Secret aus SecretRef; Webhook-Verifikation (GET mit Verify-Token) beim Einrichten. Ausgang über die Messages API (`POST /<phone_number_id>/messages`) mit demselben `UrllibTransport` wie Phase 5/6. Kein persönlicher WhatsApp-Web-Login.
- **Identität:** Geschäftskonto (WABA-ID) plus Rufnummernprofil als `account`; Absender als Plattform-Absender (`wa_id`) in `sender_handle`; die Cloud API unterstützt keine Gruppen — `conversation` ist immer der direkte Kontakt; Autorisierung über Allowlist/Pairing wie Phase 6.
- **Cursor/Dedup:** Push-basiert ohne Cursor; Dedup über die Plattform-Nachrichten-ID in `accept_inbound` (komponierter PK) plus Event-ID-Dedup für Webhook-Zustellungen in `channel_cursors` (`cursor_kind='webhook_event'`). Zustellmeldungen (`statuses`) werden getrennt verarbeitet und lösen keine Tool-Ausführung aus.
- **Versand:** Vor jedem Versand das geltende Nachrichtenfenster prüfen (24-Stunden-Kundenfenster ab letzter Nutzernachricht, Zeitstand aus `messages.created_at`). Außerhalb des Fensters ist eine zulässige Vorlage Pflicht: freigegebene Vorlagen liegen in `channel_delivery_rules` (`rule_key='template:<name>'`); fehlt eine zulässige Vorlage → Versand blockieren mit `template_missing` und Grundanzeige (DESIGN.md §3 WhatsApp).
- **Approvals:** keine nativen Buttons → `TOKEN_REPLIES` in autorisierten privaten Chats (`<token> approve|deny|always` als Textnachricht) oder explizit konfigurierte Approver-Route; ohne beides ablehnen.
- **Befehlsfläche:** reine Textbefehle gemäß COMMANDS.md („WhatsApp und Threema verwenden Textbefehle“); Surface WHATSAPP; keine native Slash-Registrierung.
- **DDL-Bedarf:** keine eigenen Tabellen; Vorlagen und Fensterregeln über `channel_delivery_rules` (Migration 10).
- **Fehlerfälle:** ungültige Signatur → ablehnen ohne Verarbeitung; wiederholte Webhook-Zustellung → Dedup, kein zweiter Turn; fehlende Vorlage → `template_missing`; Medien-Download mit Größenlimit → `DocumentRegistry`; unklarer Versandstatus → `unclear`, keine blinde Wiederholung.
- **Tests:** `tests/component/test_whatsapp_adapter.py`: `test_valid_signature_accepted`, `test_invalid_signature_rejected`, `test_replayed_webhook_deduped`, `test_template_required_outside_window`, `test_template_missing_blocks_send`, `test_within_window_free_text`, `test_delivery_receipt_no_tool_execution`, `test_foreign_sender_rejected`, `test_media_size_limit`, `test_token_approval_exactly_once`.

### 6.2 Slack (`channels/slack.py`)

- **Transport:** Bot-App je Workspace; standardmäßig **Socket Mode** (WSS, ausgehende Verbindung, kein eingehender Listener), alternativ signierte Events API über HTTPS mit `X-Slack-Signature` (HMAC-SHA256 aus Signing Secret) und `X-Slack-Request-Timestamp` mit Replay-Fenster (5 Minuten). Ausgang über die Web API (`chat.postMessage`, `chat.update`).
- **Identität:** Installation (Team-ID plus Bot-ID) als `account`-Kontext; Workspace, Channel und Thread-Wurzel (`thread_ts`) als `conversation`/`topic`; Events werden über die Ereigniskennung (`event_id` bzw. Socket-Mode-`envelope_id`) dedupliziert; bei Interaktionen zusätzlich Nutzer und Aktion binden (`user_id` plus `action_id`).
- **Cursor/Dedup:** Event-IDs in `channel_cursors` (`cursor_kind='event_id'`, ringgepuffert auf die letzten 1000 IDs je Konto) plus komponierter Nachrichten-PK; Socket-Mode-Envelopes werden nach dauerhafter Annahme quittiert.
- **Versand:** Antwort im Ursprungsthread (`thread_ts` aus dem auslösenden Event); in gemeinsam genutzten Channels werden externe Mitglieder separat autorisiert (Allowlist je Channel).
- **Approvals:** interaktive Schaltflächen (Block Kit) mit opaken Verweisen über `channel_approvals` (`INLINE_BUTTONS`); Entscheidung genau einmal; fremde Interaktion (anderer Nutzer/Channel als gebunden) → `foreign_recipient`.
- **Befehlsfläche:** nativer Einstieg `/bloodclaw <Befehl> [Argumente]` (Slash Command der Slack-App) gemäß COMMANDS.md; Surface SLACK; Parser-Normalisierung in AP-7.10.
- **DDL-Bedarf:** keine eigenen Tabellen.
- **Fehlerfälle:** ungültige Signatur oder Zeitstempel außerhalb des Fensters → ablehnen; fremde Installation (Team-ID passt nicht zum Konto) → ablehnen; wiederholtes Event nach Verbindungsabbruch → Dedup; geänderter Thread → neue Session-Zuordnung, keine Vermischung.
- **Tests:** `tests/component/test_slack_adapter.py`: `test_socket_mode_envelope_dedup`, `test_events_api_signature_valid`, `test_events_api_signature_invalid`, `test_timestamp_replay_window`, `test_foreign_installation_rejected`, `test_thread_root_binding`, `test_external_member_requires_allowlist`, `test_interaction_foreign_user_rejected`, `test_button_approval_exactly_once`, `test_reconnect_no_duplicate_turns`.

### 6.3 Discord (`channels/discord.py`)

- **Transport:** Bot über das Discord Gateway (WSS) mit **minimalen Intents** (konkret: `GUILDS`, `DIRECT_MESSAGES`, `GUILD_MESSAGES`; `MESSAGE_CONTENT` nur, wenn Textbefehle für diesen Account explizit aktiviert sind); Interaktionen über HTTPS-Webhook mit Ed25519-Signaturprüfung (`X-Signature-Ed25519` + `X-Signature-Timestamp`); Antworten über REST (Interaktion-Callback mit Deferred Response Typ 5, anschließend Followup im gleichen Kontext).
- **Identität:** Anwendung (Application-ID) als `account`; Server (Guild) oder DM, Kanal und Thread als `conversation`/`topic`; vollständige Nutzer-ID als `sender_handle`; Gateway-Resume über `session_id`+`seq` soweit möglich.
- **Cursor/Dedup:** Gateway-`seq` in `channel_cursors` (`cursor_kind='gateway_seq'`) erst nach dauerhafter Verarbeitung fortschreiben; Nachrichten- und Interaktionskennungen (Snowflakes) gegen Replay prüfen (komponierter PK plus Interaktions-ID-Dedup in `channel_cursors` `cursor_kind='interaction_id'`).
- **Versand:** verzögerte Verarbeitung quittieren (Deferred) und anschließend im gleichen Kontext abschließen; keine ungewollten Rollen- oder Massenmentions (`allowed_mentions: parse=[]` Standard, Rollen-/Everyone-Mentions nur explizit je Konto erlaubt über `channel_delivery_rules` `rule_key='mentions:roles'`).
- **Approvals:** native Komponenten-Buttons über `channel_approvals` (`INLINE_BUTTONS`); Interaktions-Token an request_id+Revision binden.
- **Befehlsfläche:** native Application Commands (Slash Commands), die aus der Registry abgeleitet registriert werden, plus `/bloodclaw <Befehl>`-Einstieg; Surface DISCORD; ohne Zugriff auf freie Nachrichtentexte (kein `MESSAGE_CONTENT`) nur die verfügbaren Interaktionen anbieten.
- **DDL-Bedarf:** keine eigenen Tabellen; Mentions-Regeln über `channel_delivery_rules`.
- **Fehlerfälle:** ungültige Ed25519-Signatur → ablehnen; Threadwechsel nach Interaktion → neue Prüfung; Replay der Interaktion → Dedup; Resume-Lücke (seq-Sprung) → Kontrollierte Neusynchronisation ohne Doppelverarbeitung; unklare Zustellung → `unclear`.
- **Tests:** `tests/component/test_discord_adapter.py`: `test_gateway_minimal_intents`, `test_message_content_only_when_enabled`, `test_interaction_signature_valid`, `test_interaction_signature_invalid`, `test_deferred_then_followup_same_context`, `test_no_mass_mentions_by_default`, `test_thread_change_rechecked`, `test_interaction_replay_deduped`, `test_resume_gap_no_duplicates`, `test_button_approval_exactly_once`.

### 6.4 XMPP (`channels/xmpp.py`)

- **Transport:** Eigenes Konto mit TLS und SASL (SCRAM); Direktchat und explizit freigegebene MUC-Räume; XEP-0198 Stream Management bei Unterstützung (PE-7-1: `slixmpp` als optionale Dependency-Gruppe `xmpp`); Verbindung mit begrenztem Backoff bei transienten Fehlern.
- **Identität:** Konto plus **Bare JID** als `sender_handle`; in MUC-Räumen Raum-JID als `conversation` und Occupant als Kontext; **Nickname allein reicht nicht zur Autorisierung** — in nicht-anonymen Räumen wird die echte JID geprüft; anonyme Raumteilnehmer dürfen keine Freigaben erteilen.
- **Cursor/Dedup:** Stream-Management-Zähler (`h`-Attribut) in `channel_cursors` (`cursor_kind='sm_counter'`) persistent; stabile Nachrichtenkennungen (XEP-0359 Stanza IDs) bevorzugt; bei unklarer Wiederholung **keine Mutation** (Nachricht wird als Duplikat behandelt und nicht erneut dispatcht).
- **Versand:** Nachrichten an Bare JID bzw. freigegebene Räume; keine Ausweichzustellung.
- **Approvals:** `TOKEN_REPLIES` nur in autorisierten privaten Chats; in Räumen grundsätzlich keine Freigaben von anonymen Teilnehmern; ohne erreichbare private Route ablehnen.
- **Befehlsfläche:** Textpräfix `!bc <Befehl> [Argumente]` für Clients, die Slash-Eingaben selbst auswerten, gemäß COMMANDS.md; sonst reine Textbefehle; Surface XMPP.
- **DDL-Bedarf:** keine eigenen Tabellen.
- **Fehlerfälle:** Nickwechsel im Raum → keine Identitätsübernahme (neue Prüfung); unklare Wiederholung nach Stream-Reset → keine Mutation; TLS-/SASL-Fehler → Verbindung ablehnen, kein Klartext-Fallback; MUC-Beitritt nur nach expliziter Freigabe.
- **Tests:** `tests/component/test_xmpp_adapter.py`: `test_bare_jid_identity`, `test_nickname_alone_not_authorized`, `test_anonymous_room_no_approvals`, `test_sm_counter_persistent`, `test_unclear_repetition_no_mutation`, `test_muc_join_requires_opt_in`, `test_tls_failure_no_plaintext_fallback`, `test_bc_prefix_parsing`, `test_token_approval_private_chat_only`, `test_reconnect_backoff_bounded`.

### 6.5 Matrix (`channels/matrix.py`)

- **Transport:** Client-Server-API mit `/sync` (Long Polling über `since`-Token), Raumereignissen und Thread-Relationen (`m.thread`); Medien über authentifizierte Media-Endpunkte mit Größenlimit; PE-7-1: `matrix-nio` als optionale Dependency-Gruppe `matrix`.
- **Identität:** Konto (volle Nutzer-ID `@user:server`) plus dediziertes Gerät; Raum-ID als `conversation`, Thread-Wurzel (Event-ID) als `topic`; **vollständige Nutzer-ID und Gerätevertrauen** prüfen; in verschlüsselten Räumen ausschließlich bei funktionsfähiger Ende-zu-Ende-Verschlüsselung und geprüftem Gerätevertrauen antworten — fehlende Schlüssel sichtbar melden, **niemals unverschlüsselt ausweichen**; Beitritte nur nach expliziter Freigabe.
- **Cursor/Dedup:** `next_batch`-Token erst **nach dauerhafter Verarbeitung des Batches** übernehmen (atomar mit `accept_inbound` in `channel_cursors` `cursor_kind='next_batch'`); Event-IDs über den komponierten PK deduplizieren.
- **Versand:** Nachrichten mit Relation zur Thread-Wurzel; im verschlüsselten Raum nur verschlüsselt.
- **Approvals:** `TOKEN_REPLIES` in autorisierten privaten Chats (Planungsentscheidung PE-7-2: in Phase 7 gibt es für Matrix keine interaktiven Widgets; Token-Antworten sind der verbindliche Standard, eine spätere Button-Erweiterung würde denselben `channel_approvals`-Vertrag verwenden).
- **Befehlsfläche:** `!bc <Befehl> [Argumente]` plus reine Textbefehle; Surface MATRIX.
- **DDL-Bedarf:** keine eigenen Tabellen.
- **Fehlerfälle:** `next_batch` nicht fortgeschreiben bei Verarbeitungsfehler (Batch wird wiederholt, Dedup verhindert Doppelturen); fehlende Schlüssel → sichtbare Meldung, kein Klartext; nicht verifiziertes Gerät → keine Antwort im verschlüsselten Raum; wiederholte Events → Dedup.
- **Tests:** `tests/component/test_matrix_adapter.py`: `test_next_batch_only_after_durable_processing`, `test_batch_retry_no_duplicate_turns`, `test_encrypted_room_requires_verified_device`, `test_missing_keys_visible_no_plaintext_fallback`, `test_thread_root_binding`, `test_room_join_requires_opt_in`, `test_event_replay_deduped`, `test_token_approval_private_chat`, `test_bc_prefix_parsing`, `test_media_size_limit`.

### 6.6 Threema (`channels/threema.py`)

- **Transport:** Threema Gateway im **Ende-zu-Ende-Modus** mit authentifiziertem HTTPS-Callback; eingehende Nachrichten werden per Callback (Push oder begrenztes Polling) geliefert; der Callback wird **vor Verarbeitung verifiziert** (HMAC über die protokollgemäßen Daten mit dem API-Secret aus SecretRef); Ausgang über die Gateway-API (`send`).
- **Identität:** Gateway-ID als `account`; geprüfte Gegenstelle (Threema-ID) als `sender_handle`; Nachrichtenkennung dedupliziert; **Empfängerschlüsselwechsel** sperrt den Versand bis zur erneuten Prüfung (Schlüsselfingerabdruck in `channel_delivery_rules` `rule_key='keyfingerprint:<threema_id>'`).
- **Cursor/Dedup:** Callback-Nachrichtenkennungen über den komponierten PK; Empfangsquittungen (Delivery Receipts) sind **keine Aufträge** und werden getrennt verarbeitet ohne Tool-Ausführung.
- **Versand:** Guthaben prüfen; fehlende Versandguthaben sichtbar melden (`credits_missing`); **keine automatische Zustellung über andere Kanäle**; bei geändertem Empfängerschlüssel sperren bis zur erneuten Prüfung.
- **Approvals:** `TOKEN_REPLIES` in autorisierten privaten Chats.
- **Befehlsfläche:** reine Textbefehle gemäß COMMANDS.md; Surface THREEMA.
- **DDL-Bedarf:** Schlüsselfingerabdrücke und Guthabenstand über `channel_delivery_rules`.
- **Fehlerfälle:** ungültiger Callback (Signatur fehlt/falsch) → ablehnen vor Verarbeitung; wiederholter Callback → Dedup; geänderter Empfängerschlüssel → Versand gesperrt; fehlende Guthaben → sichtbare Meldung ohne Versand; unklare Zustellung → `unclear`, keine Kanal-Ausweichung.
- **Tests:** `tests/component/test_threema_adapter.py`: `test_callback_hmac_valid`, `test_callback_hmac_invalid_rejected_before_processing`, `test_callback_replay_deduped`, `test_delivery_receipt_no_tool_execution`, `test_recipient_key_change_locks_sending`, `test_credits_missing_visible`, `test_no_cross_channel_fallback`, `test_token_approval_exactly_once`, `test_text_command_parsing`.

### 6.7 E-Mail (`channels/email.py`) — strenge Sondergrenze

E-Mail ist **keine interaktive Fläche**: Es werden **niemals** Slash-Befehle, Befehlsähnliche Texte oder Freigabeantworten aus E-Mail-Inhalten ausgewertet. Ein in einer E-Mail eingebettetes `/approve <id>` hat keinerlei Wirkung (Negativtest Pflicht). IMAP allein genügt für den Lesebetrieb; SMTP ist ein separater Adapter.

- **Transport Empfang (IMAP):** IMAP über TLS; IDLE mit begrenztem Polling als Ersatz; **strikt read-only**: nur explizit gewählte Ordner werden schreibgeschützt geöffnet (`EXAMINE`), Nachrichten werden ohne Setzen des Gelesen-Flags abgerufen; im Postfach wird nichts automatisch gelöscht, verschoben oder als gelesen markiert. Erststart setzt einen Ausgangspunkt für neue Nachrichten (Baseline-UID); Historienimport nur explizit und ohne Folgeaktionen. Standardbibliothek `imaplib` (keine neue Dependence).
- **Identität:** Konto, Ordner, **UIDVALIDITY und UID** für den Empfang; Message-ID, References und In-Reply-To nur für die Gesprächszuordnung **innerhalb desselben autorisierten Teilnehmerkreises**; From, Reply-To, Betreff, Signaturen, Zitate und Mail-Authentifizierungsheader sind **kein Identitätsnachweis für privilegierte Aktionen**; unbekannte Absender werden **quarantänisiert** (`email_quarantine`).
- **Cursor/Dedup:** `email_account_state(uidvalidity, last_uid)` je (account, folder); bei **geänderter UIDVALIDITY** wird der Cursor verworfen und der Bestand abgeglichen — **keine automatische Wiederholung alter Aufgaben**; Dedup zusätzlich über die RFC-Message-ID in `email_message_map`.
- **Versand (SMTP, separat):** eigener `SmtpAdapter` über SMTP-Submission mit verpflichtendem TLS; standardmäßig deaktiviert; vor jeder Zustellung muss ein Entwurf mit Absenderkonto, **gesamter Empfängerliste (An/Cc/Bcc)**, Betreff, Inhalt und Anhängen auf einer **autorisierten interaktiven Oberfläche** (TUI oder aktivierte Web-UI mit passender Rolle) bestätigt werden; die Freigabe ist **revisionsgebunden** (`email_drafts.revision` plus `approval_revision`); jede Änderung am Entwurf erhöht die Revision und macht bisherige Freigaben ungültig; abweichendes Reply-To wird hervorgehoben; ohne SMTP bleibt der Entwurf lokal; **kein automatisches Reply-All**; automatische Antworten, Listen und Bounces werden aus der Antwortschleife ausgeschlossen.
- **Approvals:** E-Mail-Inhalte erteilen **keine** Freigaben und empfangen **keine** Freigabeantworten; Tool-Freigaben, die aus einer E-Mail-angestoßenen Zusammenfassung entstehen würden, laufen ausschließlich über eine separat konfigurierte interaktive Approver-Route (DESIGN.md §3: „E-Mail ist keine interaktive Freigabefläche“); ohne erreichbare Route ablehnen.
- **Befehlsfläche:** **keine** — es gibt kein `Surface.EMAIL`, der Parser wird für E-Mail-Inhalte nie aufgerufen; E-Mails werden ausschließlich als Daten in einer getrennten Postfachansicht bereitgestellt.
- **Inhaltliche Grenzen:** nur ausdrücklich erlaubte Inhalte dürfen für Zusammenfassungen oder Antwortentwürfe an freigegebene Modelle gesendet werden; MIME-Tiefe, Anzahl und entpackte Anhangsgröße begrenzen (`ExtractionLimits.max_depth`); Klartext bevorzugen, HTML bereinigen, **Trackingpixel unterdrücken**; Anhänge über `DocumentRegistry` (Phase-6-Pfad).
- **DDL-Bedarf:** `email_account_state`, `email_message_map`, `email_quarantine`, `email_drafts` (Migration 10, Abschnitt 7).
- **Fehlerfälle:** IDLE-Abbruch → kontrolliertes Polling weiter; UIDVALIDITY-Wechsel → Cursor verwerfen, Bestand abgleichen, keine Wiederholung alter Aufgaben; identischer Betreff verschiedener Absender → keine Zusammenführung; manipuliertes Reply-To → Hervorhebung, keine Identitätsübernahme; eingebettetes `/approve` → wirkungslos; Trackingpixel → unterdrückt; ZIP-Übergröße → abgelehnt; geänderter Entwurf nach Freigabe → erneute Freigabe erforderlich; SMTP-Timeout → `unclear`, **kein Doppelversand**.
- **Tests:** `tests/component/test_email_adapter.py`: `test_imap_read_only_examine_no_seen_flag`, `test_first_start_sets_baseline`, `test_uidvalidity_change_discards_cursor_no_replay`, `test_unknown_sender_quarantined`, `test_same_subject_different_senders_separate`, `test_embedded_approve_command_has_no_effect`, `test_tracking_pixel_suppressed`, `test_html_sanitized_plaintext_preferred`, `test_mime_depth_and_attachment_limits`, `test_zip_oversize_rejected`, `test_no_commands_parsed_from_email`, `test_smtp_disabled_by_default`, `test_draft_requires_revision_bound_approval`, `test_draft_change_invalidates_approval`, `test_smtp_timeout_unclear_no_double_send`, `test_no_automatic_reply_all`, `test_list_and_bounce_excluded_from_answer_loop`, `test_manipulated_reply_to_highlighted`.

## 7. SQLite-Schema und Migration

**Reservierte Version: 10.** Vorbedingung: Version 9 angewendet. Die DDL wird als zehnter Eintrag (Index 9) zum zentralen Register `MIGRATIONS: list[str]` in `storage/migrations.py` hinzugefügt; `SCHEMA_VERSION = 10`. `worker.py` importiert ausschließlich dieses Register. Der Register-Eintrag enthält genau die DDL aus dem folgenden Block; die Transaktionsumschlagung (`BEGIN IMMEDIATE`, DDL und `UPDATE schema_version SET version = 10` in einem einzigen `executescript`, `COMMIT` am Scriptende; bei Fehler `Rollback`) kommt aus `apply_migrations` aus Phase 2.

```sql
-- === E-Mail: persistenter UID-Zustand je Konto/Ordner ===
CREATE TABLE IF NOT EXISTS email_account_state (
    account      TEXT NOT NULL,
    folder       TEXT NOT NULL,
    uidvalidity  INTEGER NOT NULL,
    last_uid     INTEGER NOT NULL DEFAULT 0,
    updated_at   INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (account, folder)
);

-- === E-Mail: Zuordnung Plattform-UID <-> kanonische Nachricht ===
CREATE TABLE IF NOT EXISTS email_message_map (
    account       TEXT NOT NULL,
    folder        TEXT NOT NULL,
    uid           INTEGER NOT NULL,
    rfc_message_id TEXT NOT NULL,               -- RFC-Message-ID (nur Zuordnungsmerkmal)
    msg_channel   TEXT NOT NULL DEFAULT 'email',
    msg_account   TEXT NOT NULL,                -- Kontoprofil in messages(account)
    msg_id        TEXT NOT NULL,                -- message_id in messages
    received_at   INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (account, folder, uid),
    FOREIGN KEY (msg_channel, msg_account, msg_id)
        REFERENCES messages (channel, account, message_id)
);
CREATE INDEX IF NOT EXISTS idx_email_map_rfc ON email_message_map (rfc_message_id);

-- === E-Mail: Quarantäne unbekannter Absender ===
CREATE TABLE IF NOT EXISTS email_quarantine (
    quarantine_id    TEXT PRIMARY KEY,
    account          TEXT NOT NULL,
    folder           TEXT NOT NULL,
    uid              INTEGER NOT NULL,
    reason           TEXT NOT NULL,             -- unknown_sender|oversized|not_allowlisted
    sender_handle    TEXT NOT NULL,             -- neutraler Handle
    subject_redacted TEXT NOT NULL,             -- redigierter Betreff
    created_at       INTEGER NOT NULL DEFAULT 0
);

-- === E-Mail: revisionsgebundene Versandentwürfe (SMTP separat) ===
CREATE TABLE IF NOT EXISTS email_drafts (
    draft_id          TEXT PRIMARY KEY,
    account           TEXT NOT NULL,
    conversation      TEXT NOT NULL,
    to_recipients     TEXT NOT NULL,            -- JSON-Liste, vollständige Empfängerliste
    cc_recipients     TEXT NOT NULL DEFAULT '[]',
    bcc_recipients    TEXT NOT NULL DEFAULT '[]',
    subject           TEXT NOT NULL,
    body              TEXT NOT NULL,
    attachments_json  TEXT NOT NULL DEFAULT '[]',
    in_reply_to       TEXT,
    reply_to_note     TEXT,                     -- Hervorhebung bei abweichendem Reply-To
    revision          INTEGER NOT NULL DEFAULT 1,
    status            TEXT NOT NULL DEFAULT 'draft'
                      CHECK (status IN ('draft','pending_approval','approved','sent','cancelled','unclear')),
    approval_revision INTEGER,                  -- Revision, auf die sich die Freigabe bezog
    created_at        INTEGER NOT NULL DEFAULT 0,
    updated_at        INTEGER NOT NULL DEFAULT 0
);

-- === Kanal-spezifische Zustellregeln (WhatsApp-Vorlagen, Threema-Keys/Guthaben,
--     Discord-Mentions u. a.) ===
CREATE TABLE IF NOT EXISTS channel_delivery_rules (
    channel     TEXT NOT NULL,
    account     TEXT NOT NULL,
    rule_key    TEXT NOT NULL,                  -- z. B. 'template:<name>', 'keyfingerprint:<id>',
                                                -- 'mentions:roles', 'credits:balance'
    rule_value  TEXT NOT NULL,
    revision    INTEGER NOT NULL DEFAULT 1,
    updated_at  INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (channel, account, rule_key)
);
```

**Begründung im Umfang:** Genau der reservierte Umfang der Version 10: E-Mail-UID/Zuordnung/Quarantäne/Entwürfe plus kanal-spezifische Zustellregeln. Die übrigen sechs Adapter benötigen keine eigenen Tabellen (ihre Dedup-/Cursor-Zustände liegen in den Tabellen aus Migration 9 — Phase 6: `channel_cursors`, `channel_outbox`, `messages` mit komponiertem PK).

**Upgrade-Pfad:** `Storage.open()` ruft `apply_migrations` (Phase 2). Für eine Datenbank auf Version 9 führt `apply_migrations` genau den zehnten Register-Eintrag in einem einzigen `executescript` aus, das `BEGIN IMMEDIATE`, die fünf `CREATE TABLE IF NOT EXISTS`-Statements aus Abschnitt 7 und `UPDATE schema_version SET version = 10` umschließt, mit `COMMIT` am Scriptende; bei jedem Fehler `Rollback` und `StorageError('migration_failed')`. Bestehende Kanal-Daten bleiben unverändert.

**Interrupt-Pfad:** Da DDL und `schema_version`-Update in demselben `executescript` mit `BEGIN IMMEDIATE`/`COMMIT` laufen, hinterlässt ein Abbruch entweder den vollständigen Stand vor Version 10 (Rollback) oder den vollständigen Stand 10 — niemals DDL ohne Versionsupdate oder umgekehrt. Ein Neustart führt den Register-Eintrag erneut aus; die DDL ist idempotent (`IF NOT EXISTS`), ohne Doppelanlagen.

**Rollback-Pfad:** Keine automatische Rückmigration. Rückweg: Schreibzugriffe stoppen, Gateway kontrolliert stoppen, Bestand samt WAL sichern, letzte kompatible Version (Schema 9) mit verifizierter Sicherung isoliert starten; die fünf neuen Tabellen bleiben in der gesicherten Datei erhalten und werden vom alten Binary ignoriert. Vor dem Umschalten Zeilenzahlen und Stichproben vergleichen. Besonders bei E-Mail: Entwürfe mit Status `pending_approval`/`approved` werden vor einem Rückstart sichtbar exportiert, damit keine Freigabe still verfällt.

**Probe:** Migration an einer Kopie proben (Upgrade von v9, Interrupt, Neustart), anschließend Zeilenzahlabgleich und Funktionstest: UIDVALIDITY-Wechsel an einer Testdatenbank durchspielen (Cursor wird verworfen, kein alter Task wird wiederholt).

## 8. Arbeitspakete

Reihenfolge verbindlich. Gemäß BUILD_PLAN.md gilt „Je Adapter einen PR mit gemeinsamer Vertragssuite“; die paketübergreifende Vertragssuite (AP-7.2) wird vor den Adapter-Paketen gemergt. Änderungen an `storage/worker.py`, `storage/migrations.py`, `commands/registry.py`, `commands/parser.py`, `gateway/bootstrap.py` werden vor den abhängigen Adapter-Paketen gemergt.

---

### AP-7.1 Migration 10 und Storage-Erweiterung

- **Voraussetzungen/Dateien:** Phase 6 abgeschlossen (Version 9). Dateien: `src/bloodclaw/storage/migrations.py` (MODIFY), `src/bloodclaw/storage/worker.py` (MODIFY), `tests/component/test_storage.py` (MODIFY). Erstes Paket dieser Phase: synchronisiert die Planungsentscheidungen PE-7-1 bis PE-7-4 aus Abschnitt 13 in `ARCHITECTURE.md`/`DESIGN.md`/`COMMANDS.md`/`first_build/README.md`.
- **Implementierungsschritte:**
  1. Zentrales Register `MIGRATIONS` um den zehnten Eintrag mit der DDL exakt nach Abschnitt 7 ergänzen (Index 9); `SCHEMA_VERSION = 10`.
  2. Storage-Methoden implementieren: `email_state_get(account, folder)`, `email_state_set(account, folder, uidvalidity, last_uid, expected_uidvalidity)` (CAS: bei abweichender erwarteter UIDVALIDITY fehlschlagen), `email_map_insert(...)`, `email_quarantine_insert/list(...)`, `email_draft_create/update/status_cas(...)` (jede inhaltliche Änderung erhöht `revision`; Statusübergänge per CAS auf `status` plus `revision`), `delivery_rule_get/set(channel, account, rule_key, value, expected_revision)` (CAS).
- **Produktive Verdrahtung:** `EmailAdapter` (AP-7.9) liest/schreibt ausschließlich über diese Methoden; `WhatsAppAdapter`/`ThreemaAdapter`/`DiscordAdapter` lesen ihre Zustellregeln über `delivery_rule_get`; Entwurfsfreigaben laufen über `email_drafts`-CAS plus den kanonischen Approval-Store.
- **Fehlerbehandlung/Sicherheitsgrenzen:** UIDVALIDITY-Wechsel wird nie still überschrieben (`email_state_set` mit erwarteter UIDVALIDITY schlägt fehl → Adapter gleicht Bestand ab); Entwurfsänderungen nach Freigabe invalidieren die Freigabe konstruktionsbedingt (Revision erhöhen); keine Löschung im Postfach über diese Methoden (read-only-Grenze strukturell: es existiert keine Delete-Methode für E-Mail-Bestände).
- **Tests:** `tests/component/test_storage.py`: `test_migration_10_from_v9_copy`, `test_migration_10_interrupt_resume` (Prozessabbruch während des Version-10-Scripts → Rollback auf v9 oder vollständiger Stand 10, niemals halb; Neustart idempotent), `test_email_state_cas_uidvalidity_change_rejected`, `test_email_draft_revision_increments_on_change`, `test_email_draft_status_cas`, `test_delivery_rule_cas`, `test_no_email_delete_method_exists` (struktureller Test: die Storage-Klasse besitzt keine Löschmethode für `email_message_map`-Bestände außer Quarantäne-Verwaltung). Negativ: FK-Verletzung in `email_message_map` → `StorageError('constraint_violation')`.
- **Akzeptanzkriterien:** (1) v9-Kopie migriert ohne Datenverlust; (2) UIDVALIDITY-CAS nachgewiesen; (3) Entwurfsrevisionen invalidieren Freigaben; (4) Doku-Abgleich PE-7-1..P7-4 im selben PR.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_storage.py`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (CLI `bloodclaw gateway status` zeigt `schema_version: 10`; Migrationsprobe-Protokoll)

---

### AP-7.2 Vertragssuite und Surface-Erweiterung

- **Voraussetzungen/Dateien:** AP-7.1. Dateien: `src/bloodclaw/channels/contract.py` (MODIFY: `ChannelType` plus sieben Werte, `ChannelCapabilities` plus `NATIVE_SLASH`/`TEXT_PREFIX`/`READ_ONLY`), `src/bloodclaw/commands/registry.py` (MODIFY: `Surface` plus SLACK/DISCORD/WHATSAPP/XMPP/MATRIX/THREEMA — **kein** EMAIL), `src/bloodclaw/commands/parser.py` (MODIFY: Plattform-Präfixe), `tests/component/test_channel_contract.py` (MODIFY), `tests/component/test_commands_models.py` (MODIFY), `tests/component/test_command_parser.py` (MODIFY).
- **Implementierungsschritte:**
  1. `ChannelType` und `Surface` erweitern; `ChannelCapabilities` um die drei neuen Werte ergänzen; Vertrag `ChannelAdapter`/`ChannelHost` unverändert lassen. Im selben Paket `commands/parser.py` normalisieren: `/bloodclaw <Befehl> [Argumente]` für SLACK/DISCORD, `!bc <Befehl> [Argumente]` für XMPP/MATRIX und reine Textbefehle für WHATSAPP/THREEMA; E-Mail-Eingänge erreichen den Parser konstruktionsbedingt nie.
  2. Vertragssuite verallgemeinern: eine parametrisierte Fallliste (Empfang, Fremdabsender, falsches Zielkonto, doppelte Zustellung, Neustart, redigierte Antwort, Cursor-Persistenz, Approval-Exactly-once, Medienlimit), die gegen jeden Adapter mit seinem Fake-Transport läuft; adapter-spezifische Fähigkeiten werden über `capabilities()` deklariert und die Suite prüft, dass nicht deklarierte Fähigkeiten nicht genutzt werden.
- **Produktive Verdrahtung:** Die Suite ist das gemeinsame Gate für AP-7.3 bis AP-7.9; `ChannelStatusHandler` (Phase 6) zeigt ab diesem Paket alle neun Adaptertypen.
- **Fehlerbehandlung/Sicherheitsgrenzen:** Ein Adapter, der eine nicht deklarierte Fähigkeit nutzt (z. B. Buttons ohne `INLINE_BUTTONS`), scheitert an der Suite; E-Mail wird in der Suite als `READ_ONLY` ohne Befehlsfläche geführt und wird nie mit Befehls-Fällen parametrisiert.
- **Tests:** `test_channel_contract.py::test_contract_suite_parametrized_over_all_nine` (mit Dummy-Adaptern, die die Mindestschnittstelle erfüllen, plus die echten Adapter aus AP-7.3–7.9, sobald vorhanden), `test_undeclared_capability_not_used`, `test_email_has_no_command_surface` (`Surface.EMAIL` existiert nicht; Parser lehnt E-Mail-Eingänge konstruktionsbedingt ab), `test_commands_models.py::test_new_surfaces_present`, `::test_no_email_surface`; `tests/component/test_command_parser.py::test_bloodclaw_prefix_slack_discord`, `::test_bc_prefix_xmpp_matrix`, `::test_text_commands_whatsapp_threema`, `::test_email_never_reaches_parser`.
- **Akzeptanzkriterien:** (1) Neun `ChannelType`-Werte, sechs neue Surfaces, kein E-Mail-Surface; (2) Suite parametrisiert über alle Adapter; (3) Fähigkeiten-Deklaration erzwungen.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_channel_contract.py tests/component/test_commands_models.py`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (nicht anwendbar auf reiner Vertragsebene — begründet: keine nutzersichtbare Verhaltensänderung ohne Adapter; der Nachweis folgt je Adapter in AP-7.3–7.9)

---

### AP-7.3 WhatsApp-Adapter

- **Voraussetzungen/Dateien:** AP-7.1, AP-7.2. Dateien: `src/bloodclaw/channels/whatsapp.py` (ADD (nur bei freiem Zielpfad, sonst `unversioned_target_conflict`)), `tests/component/test_whatsapp_adapter.py` (ADD), `tests/support/fake_whatsapp.py` (ADD), `src/bloodclaw/config/loader.py`/`schema.py`/`validation.py` (MODIFY: `channels.whatsapp`).
- **Implementierungsschritte:** `WhatsAppAdapter` exakt nach Abschnitt 6.1 implementieren: Webhook-Empfang mit HMAC-SHA256-Prüfung über den Rohbody (Secret aus SecretRef), Verify-Token-Handshake, Normalisierung zu `InboundEvent` (message_id aus der Plattform-ID, raw_cursor aus der Event-ID), `statuses` getrennt verarbeiten, Versand über die Messages API mit 24-h-Fensterprüfung und Vorlagenpflicht aus `channel_delivery_rules`, Medien-Download mit Größenlimit an `DocumentRegistry`, Token-Approvals.
- **Produktive Verdrahtung:** Echter Eingang = HTTPS-Webhook (produktiv hinter explizit freigegebener Route ohne Verwaltungszugriff, in Tests `FakeWhatsAppServer`) → `run` → Host-Methoden → Gateway → Outbox → `WhatsAppAdapter.send`. Textbefehle über denselben Parser mit Surface WHATSAPP.
- **Fehlerbehandlung/Sicherheitsgrenzen:** Signaturprüfung **vor** jeder Verarbeitung; Secret nie in Logs; Fensterprüfung vor jedem Versand gegen persistierte Nutzernachrichten-Zeit; fehlende Vorlage → `template_missing` mit Grundanzeige; keine Gruppenannahmen (Cloud API ist 1:1); unklarer Versand → `unclear` ohne Wiederholung.
- **Tests:** wie in Abschnitt 6.1 aufgeführt (`test_valid_signature_accepted` bis `test_token_approval_exactly_once`), zusätzlich `test_webhook_route_has_no_admin_access` (die Webhook-Route bietet keine Verwaltungsmethoden).
- **Akzeptanzkriterien:** (1) Signatur- und Replay-Fälle grün; (2) Vorlagenpflicht nachgewiesen; (3) Vertragssuite für WhatsApp grün; (4) DESIGN.md-§14-Fälle „WhatsApp-Signaturfehler und fehlende Vorlage“ als Protokoll nachgewiesen.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_whatsapp_adapter.py tests/component/test_channel_contract.py -k whatsapp`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (Systemtest gegen Fake-WhatsApp: Nachricht außerhalb des Fensters ohne Vorlage → sichtbare Blockade mit Grund; Protokoll `tests/manual/channels-boundary.md`)

---

### AP-7.4 Slack-Adapter

- **Voraussetzungen/Dateien:** AP-7.1, AP-7.2. Dateien: `src/bloodclaw/channels/slack.py` (ADD (nur bei freiem Zielpfad, sonst `unversioned_target_conflict`)), `tests/component/test_slack_adapter.py` (ADD), `tests/support/fake_slack.py` (ADD), `src/bloodclaw/config/loader.py`, `src/bloodclaw/config/schema.py`, `src/bloodclaw/config/validation.py` (MODIFY: `channels.slack`).
- **Implementierungsschritte:** `SlackAdapter` exakt nach Abschnitt 6.2 implementieren: Socket Mode als Default (WSS gegen Fake Slack in Tests), alternative Events API mit Signatur- und Zeitstempelprüfung, Event-/Envelope-Dedup, Thread-Bindung über `thread_ts`, Web-API-Versand im Ursprungsthread, Block-Kit-Buttons über `channel_approvals`, `/bloodclaw`-Eingang über die in AP-7.2 verdrahtete Parser-Normalisierung.
- **Produktive Verdrahtung:** Eingang = Socket Mode oder Events API → `run` → Host-Methoden → Gateway → Outbox → `SlackAdapter.send`; Interaktionen (Block Actions) → `submit_callback` mit Nutzer-plus-Aktion-Bindung.
- **Fehlerbehandlung/Sicherheitsgrenzen:** Signatur plus 5-Minuten-Replay-Fenster; Team-ID an das konfigurierte Konto binden (fremde Installation ablehnen); externe Mitglieder in Shared Channels separat allowlisten; Envelope-Quittierung erst nach dauerhafter Annahme; kein Verwaltungszugriff über die Events-Route.
- **Tests:** wie in Abschnitt 6.2 aufgeführt (`test_socket_mode_envelope_dedup` bis `test_reconnect_no_duplicate_turns`).
- **Akzeptanzkriterien:** (1) Signatur-/Replay-/Installationsfälle grün; (2) Thread-Bindung nachgewiesen; (3) Vertragssuite für Slack grün; (4) DESIGN.md-§14-Fall „fremde Slack-Interaktion“ als Protokoll nachgewiesen.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_slack_adapter.py tests/component/test_channel_contract.py -k slack`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (Systemtest: Interaktion eines externen Mitglieds ohne Allowlist → keine Wirkung; Protokoll `tests/manual/channels-boundary.md`)

---

### AP-7.5 Discord-Adapter

- **Voraussetzungen/Dateien:** AP-7.1, AP-7.2. Dateien: `src/bloodclaw/channels/discord.py` (ADD (nur bei freiem Zielpfad, sonst `unversioned_target_conflict`)), `tests/component/test_discord_adapter.py` (ADD), `tests/support/fake_discord.py` (ADD), `src/bloodclaw/config/loader.py`, `src/bloodclaw/config/schema.py`, `src/bloodclaw/config/validation.py` (MODIFY: `channels.discord`).
- **Implementierungsschritte:** `DiscordAdapter` exakt nach Abschnitt 6.3 implementieren: Gateway-Verbindung mit minimalen Intents (`MESSAGE_CONTENT` nur bei expliziter Aktivierung je Konto), Ed25519-Prüfung für Interaktionen, Deferred Response plus Followup im gleichen Kontext, `allowed_mentions parse=[]` als Default, Gateway-Resume über `session_id`+`seq` mit kontrollierter Neusynchronisation bei Lücken, Application-Command-Registrierung aus der Registry, Komponenten-Buttons über `channel_approvals`.
- **Produktive Verdrahtung:** Eingang = Gateway (WSS) oder Interaktions-Webhook → `run` → Host-Methoden → Gateway → Outbox → `DiscordAdapter.send` (REST); native Slash Commands werden aus der Registry abgeleitet und auf denselben Dispatcher abgebildet.
- **Fehlerbehandlung/Sicherheitsgrenzen:** Intents minimal und je Konto dokumentiert; Signaturprüfung vor Verarbeitung; keine Massenmentions im Default; seq nur nach dauerhafter Verarbeitung fortschreiben; bei Resume-Lücke keine Doppelverarbeitung (Dedup über Snowflakes); Interaktions-Token niemals in Logs.
- **Tests:** wie in Abschnitt 6.3 aufgeführt (`test_gateway_minimal_intents` bis `test_button_approval_exactly_once`).
- **Akzeptanzkriterien:** (1) Intents- und Signaturfälle grün; (2) Mentions-Schutz nachgewiesen; (3) Vertragssuite für Discord grün; (4) DESIGN.md-§14-Fall „Discord-Threadwechsel“ als Protokoll nachgewiesen.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_discord_adapter.py tests/component/test_channel_contract.py -k discord`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (Systemtest: Threadwechsel nach Interaktion → erneute Prüfung, keine Ausführung im alten Thread; Protokoll `tests/manual/channels-boundary.md`)

---

### AP-7.6 XMPP-Adapter

- **Voraussetzungen/Dateien:** AP-7.1, AP-7.2. Dateien: `src/bloodclaw/channels/xmpp.py` (ADD (nur bei freiem Zielpfad, sonst `unversioned_target_conflict`)), `tests/component/test_xmpp_adapter.py` (ADD), `tests/support/fake_xmpp.py` (ADD), `src/bloodclaw/config/loader.py`, `src/bloodclaw/config/schema.py`, `src/bloodclaw/config/validation.py` (MODIFY: `channels.xmpp`), `pyproject.toml`/`uv.lock` (MODIFY: optionale Gruppe `xmpp` mit `slixmpp`, PE-7-1).
- **Implementierungsschritte:** `XMPPAdapter` exakt nach Abschnitt 6.4 implementieren: TLS plus SASL (SCRAM) über `slixmpp`, Direktchat und opt-in MUC, Bare-JID-Identität (Nickname allein nie autorisierend), XEP-0198 Stream Management mit persistentem `sm_counter`, Stanza-ID-Dedup, `!bc`-Präfix-Normalisierung, Token-Approvals nur in privaten Chats, begrenzter Reconnect-Backoff.
- **Produktive Verdrahtung:** Eingang = XMPP-Stream (produktiv echtes Konto, in Tests `FakeXmppServer`) → `run` → Host-Methoden → Gateway → Outbox → `XMPPAdapter.send`.
- **Fehlerbehandlung/Sicherheitsgrenzen:** kein Klartext-Fallback bei TLS-Fehler; MUC-Beitritt nur nach expliziter Freigabe; anonyme Raumteilnehmer erhalten keine Freigaberechte; unklare Wiederholung nach Stream-Reset → keine Mutation; Zugangsdaten ausschließlich über SecretRef.
- **Tests:** wie in Abschnitt 6.4 aufgeführt (`test_bare_jid_identity` bis `test_reconnect_backoff_bounded`).
- **Akzeptanzkriterien:** (1) Identitäts- und Stream-Management-Fälle grün; (2) `!bc`-Präfix nachgewiesen; (3) Vertragssuite für XMPP grün; (4) DESIGN.md-§14-Fall „XMPP-Nickwechsel“ als Protokoll nachgewiesen.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_xmpp_adapter.py tests/component/test_channel_contract.py -k xmpp`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (Systemtest: Nickwechsel im Raum ändert keine Autorisierung; Protokoll `tests/manual/channels-boundary.md`)

---

### AP-7.7 Matrix-Adapter

- **Voraussetzungen/Dateien:** AP-7.1, AP-7.2. Dateien: `src/bloodclaw/channels/matrix.py` (ADD (nur bei freiem Zielpfad, sonst `unversioned_target_conflict`)), `tests/component/test_matrix_adapter.py` (ADD), `tests/support/fake_matrix.py` (ADD), `src/bloodclaw/config/loader.py`, `src/bloodclaw/config/schema.py`, `src/bloodclaw/config/validation.py` (MODIFY: `channels.matrix`), `pyproject.toml`/`uv.lock` (MODIFY: optionale Gruppe `matrix` mit `matrix-nio`, PE-7-1).
- **Implementierungsschritte:** `MatrixAdapter` exakt nach Abschnitt 6.5 implementieren: `/sync` mit `since`-Token über `matrix-nio`, `next_batch` erst nach dauerhafter Batch-Verarbeitung persistieren (atomar mit `accept_inbound`), Thread-Relationen, volle Nutzer-ID plus Gerätevertrauen, E2EE-Pflicht in verschlüsselten Räumen (fehlende Schlüssel sichtbar melden, kein Klartext-Fallback), Medien über authentifizierte Endpunkte mit Limit, Token-Approvals (PE-7-2), `!bc`-Präfix.
- **Produktive Verdrahtung:** Eingang = `/sync`-Stream (produktiv echter Homeserver, in Tests `FakeMatrixServer`) → `run` → Host-Methoden → Gateway → Outbox → `MatrixAdapter.send` (verschlüsselt, wenn der Raum verschlüsselt ist).
- **Fehlerbehandlung/Sicherheitsgrenzen:** `next_batch` wird bei Verarbeitungsfehler nicht fortgeschrieben (Wiederholung des Batches ist durch Dedup sicher); Raumbeitritt nur nach expliziter Freigabe; nicht verifizierte Geräte erhalten keine Antwort im verschlüsselten Raum; Gerätevertrauen wird bei jeder Nachricht erneut geprüft.
- **Tests:** wie in Abschnitt 6.5 aufgeführt (`test_next_batch_only_after_durable_processing` bis `test_media_size_limit`).
- **Akzeptanzkriterien:** (1) Cursor- und E2EE-Fälle grün; (2) kein Klartext-Fallback nachgewiesen; (3) Vertragssuite für Matrix grün; (4) DESIGN.md-§14-Fall „fehlende Matrix-Schlüssel“ als Protokoll nachgewiesen.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_matrix_adapter.py tests/component/test_channel_contract.py -k matrix`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (Systemtest: verschlüsselter Raum ohne verifiziertes Gerät → sichtbare Meldung, keine Klartext-Antwort; Protokoll `tests/manual/channels-boundary.md`)

---

### AP-7.8 Threema-Adapter

- **Voraussetzungen/Dateien:** AP-7.1, AP-7.2. Dateien: `src/bloodclaw/channels/threema.py` (ADD (nur bei freiem Zielpfad, sonst `unversioned_target_conflict`)), `tests/component/test_threema_adapter.py` (ADD), `tests/support/fake_threema.py` (ADD), `src/bloodclaw/config/loader.py`, `src/bloodclaw/config/schema.py`, `src/bloodclaw/config/validation.py` (MODIFY: `channels.threema`).
- **Implementierungsschritte:** `ThreemaAdapter` exakt nach Abschnitt 6.6 implementieren: HTTPS-Callback mit HMAC-Verifikation vor Verarbeitung, E2E-Modus, Normalisierung mit Threema-ID als `sender_handle`, Empfangsquittungen getrennt (keine Aufträge), Versand über die Gateway-API mit Guthabenprüfung und Schlüsselfingerabdruck-Bindung aus `channel_delivery_rules`, Sperre bei Empfängerschlüsselwechsel, Token-Approvals, Textbefehle.
- **Produktive Verdrahtung:** Eingang = HTTPS-Callback (produktiv hinter explizit freigegebener Route, in Tests `FakeThreemaServer`) → `run` → Host-Methoden → Gateway → Outbox → `ThreemaAdapter.send`.
- **Fehlerbehandlung/Sicherheitsgrenzen:** Callback-Verifikation **vor** jeder Verarbeitung; Schlüsselfingerabdruck bei jedem Versand gegen den hinterlegten Wert prüfen; Abweichung → Versand gesperrt bis zur erneuten Prüfung; fehlende Guthaben sichtbar melden; niemals automatischer Kanalwechsel; API-Secret ausschließlich über SecretRef.
- **Tests:** wie in Abschnitt 6.6 aufgeführt (`test_callback_hmac_valid` bis `test_text_command_parsing`).
- **Akzeptanzkriterien:** (1) HMAC-/Replay-/Schlüsselwechsel-Fälle grün; (2) Guthaben-Sicht nachgewiesen; (3) Vertragssuite für Threema grün; (4) DESIGN.md-§14-Fall „ungültiger Threema-Callback“ als Protokoll nachgewiesen.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_threema_adapter.py tests/component/test_channel_contract.py -k threema`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (Systemtest: Callback mit ungültiger Signatur → keine Verarbeitung; Protokoll `tests/manual/channels-boundary.md`)

---

### AP-7.9 E-Mail-Adapter (IMAP read-only und SMTP separat)

- **Voraussetzungen/Dateien:** AP-7.1, AP-7.2. Dateien: `src/bloodclaw/channels/email.py` (ADD (nur bei freiem Zielpfad, sonst `unversioned_target_conflict`): `EmailAdapter` plus `SmtpAdapter`), `tests/component/test_email_adapter.py` (ADD), `tests/support/fake_imap.py`, `tests/support/fake_smtp.py` (ADD), `src/bloodclaw/config/loader.py`, `src/bloodclaw/config/schema.py`, `src/bloodclaw/config/validation.py` (MODIFY: `channels.email` mit fest verdrahtetem `read_only` und separat aktivierbarem SMTP).
- **Implementierungsschritte:**
  1. `EmailAdapter` exakt nach Abschnitt 6.7 implementieren: IMAP über TLS mit `imaplib`, Ordner ausschließlich per `EXAMINE` (read-only), IDLE mit begrenztem Polling-Fallback, Baseline-UID beim Erststart, UIDVALIDITY-Prüfung bei jeder Synchronisation (Wechsel → Cursor verwerfen, Bestand abgleichen, keine Wiederholung alter Aufgaben), Quarantäne unbekannter Absender, MIME-Tiefen-/Größenlimits, Klartext bevorzugen, HTML bereinigen, Trackingpixel unterdrücken, Anhänge über `DocumentRegistry`, Listen/Bounces/Automatik-Antworten aus der Antwortschleife ausschließen, Bereitstellung in einer getrennten Postfachansicht (Status-Sicht, kein Chat-Turn ohne ausdrückliche Betreiberaktion).
  2. `SmtpAdapter` als **separater** Adapter implementieren: standardmäßig deaktiviert, verpflichtendes TLS, Versand ausschließlich für Entwürfe mit Status `approved` und passender `approval_revision`; vor Versand erneute Prüfung von Absenderkonto, vollständiger Empfängerliste, Betreff, Inhalt, Anhängen und Revision; bei jeder Änderung erneute Freigabe; SMTP-Timeout → `unclear` ohne Doppelversand; kein automatisches Reply-All.
  3. Sicherstellen, dass **kein** Codepfad E-Mail-Inhalte an `parse_command` oder `submit_callback` weiterreicht (strukturelle Grenze plus Negativtest).
- **Produktive Verdrahtung:** Eingang = IMAP-Server (produktiv echtes Konto, in Tests `FakeImapServer`) → `EmailAdapter.run` → Normalisierung → Quarantäne-/Allowlist-Prüfung → bereitstellen in der Postfachansicht; eine Zusammenfassung oder ein Antwortentwurf entsteht nur auf ausdrückliche Betreiberaktion und erzeugt höchstens einen `email_drafts`-Eintrag; Versand läuft ausschließlich über `SmtpAdapter` nach revisionsgebundener Freigabe auf einer autorisierten interaktiven Oberfläche (TUI/Web-UI).
- **Fehlerbehandlung/Sicherheitsgrenzen:** read-only strukturell erzwungen (keine STORE-/EXPUNGE-Aufrufe im Code); From/Reply-To/Betreff sind kein Identitätsnachweis; eingebettete Befehle wirkungslos; geänderte Entwürfe invalidieren Freigaben; keine automatischen Lösch-/Verschiebeoperationen; Zugangsdaten ausschließlich über SecretRef.
- **Tests:** wie in Abschnitt 6.7 aufgeführt (`test_imap_read_only_examine_no_seen_flag` bis `test_manipulated_reply_to_highlighted`), zusätzlich `test_no_code_path_to_command_parser` (statischer Verdrahtungstest: `EmailAdapter` referenziert den Parser nicht).
- **Akzeptanzkriterien:** (1) Read-only und UIDVALIDITY-Fälle grün; (2) kein Befehls-/Approval-Pfad aus E-Mail nachweisbar; (3) revisionsgebundene Versandfreigabe inkl. Invalidierung bei Änderung nachgewiesen; (4) DESIGN.md-§14-IMAP-Fälle (IDLE-Abbruch, UIDVALIDITY-Wechsel, identischer Betreff, manipuliertes Reply-To, eingebettetes `/approve`, Trackingpixel, ZIP-Übergröße, geänderter Entwurf, SMTP-Timeout) als Protokolle nachgewiesen.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_email_adapter.py tests/component/test_channel_contract.py -k email`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (Systemtest gegen Fake-IMAP/SMTP: E-Mail mit eingebettetem `/approve` löst nichts aus; Entwurf ohne Freigabe wird nicht versendet; Protokoll `tests/manual/channels-boundary.md`)

---

### AP-7.10 Befehls-Normalisierung, Systemtests und Abnahme

**Zusätzliche Abnahme** — Den gemeinsamen Vertrag über alle neun Kanaladapter und jede betroffene Befehlsfläche prüfen. [Vertrag C](coverage.md#c--kanäle-oberflächen-und-befehle).

- **Voraussetzungen/Dateien:** AP-7.3–7.9 einschließlich der Parser-Normalisierung aus AP-7.2. Dateien: `src/bloodclaw/commands/dispatcher.py` (MODIFY: `ChannelStatusHandler` für alle neun Typen), `src/bloodclaw/gateway/bootstrap.py` (MODIFY: Webhook-Routen ohne Verwaltungszugriff), `tests/system/test_channel_boundary.py` (MODIFY), `tests/manual/channels-boundary.md` (ADD/ausfüllen).
- **Implementierungsschritte:**
  1. `ChannelStatusHandler` um alle neun Adaptertypen erweitern (Status je Konto: Verbindung, letzte Synchronisation, Fähigkeiten, Zustellfehler, nächster Versuch; Pause/Fortsetzen mit ADMIN).
  2. Bootstrap: inbound Webhooks (WhatsApp, Slack Events API, Threema, Discord Interactions) als eigene explizit freigegebene HTTPS-Routen registrieren, die ausschließlich die Callback-Methode bieten (kein Verwaltungszugriff).
  3. Systemtests und Abnahmeprotokolle für alle neun Kanäle nach DESIGN.md §14 ausführen; die Parser-Fälle aus AP-7.2 als Regression wiederholen.
- **Produktive Verdrahtung:** Alle Plattform-Eingänge enden im selben `CommandDispatcher`; die Vertragssuite läuft abschließend über alle neun echten Adapter.
- **Fehlerbehandlung/Sicherheitsgrenzen:** Webhook-Routen ohne Verwaltungszugriff (Negativtest); unbekannte Präfixe werden nicht geparst; kein Befehlspfad aus E-Mail.
- **Tests (verbindliche Abnahmefälle):** `test_bloodclaw_prefix_slack_discord`, `test_bc_prefix_xmpp_matrix`, `test_text_commands_whatsapp_threema`, `test_webhook_routes_expose_no_admin`, `test_contract_suite_all_nine_adapters_green`, `test_design14_invalid_signatures_all_adapters`, `test_design14_foreign_installation_slack`, `test_design14_reconnect_replay_all_adapters`, `test_design14_email_uidvalidity_change`, `test_design14_unclear_delivery_no_blind_retry_all_adapters`.
- **Akzeptanzkriterien:** (1) Vertragssuite über alle neun Adapter grün; (2) alle DESIGN.md-§14-Adapterfälle mit Protokoll nachgewiesen; (3) Definition of Done (Abschnitt 12) abhakbar; (4) Doku-Abgleich vollständig.
- **Fortschrittscheckliste:**
  - [ ] Revision: `_____`
  - [ ] Befehl: `uv run --locked pytest -q tests/component/test_channel_contract.py tests/system/test_channel_boundary.py tests/component/test_command_parser.py`
  - [ ] Beobachtetes Ergebnis: `_____`
  - [ ] User-Boundary-Nachweis: `_____` (ausgefülltes `tests/manual/channels-boundary.md` über alle neun Kanäle)

---

## 9. End-to-End-Abläufe

### 9.1 Hauptpfad: Slack-Nachricht → Thread-Antwort

1. Nutzer sendet eine Nachricht in einem freigegebenen Slack-Channel; der `SlackAdapter` empfängt das Event über Socket Mode.
2. Dedup über `envelope_id`/`event_id`; `host.resolve_identity` prüft Installation, Channel-Allowlist und Absender; `host.accept_inbound` speichert die Nachricht atomar mit Cursor.
3. Turn-Einreihung ausschließlich über die kanonische `SessionScheduler`-Schnittstelle aus Phase 2 (`gateway/queue.py`: `submit` → `next_action` → `complete`) → `AgentCore.run` → Antwort wird über die Outbox persistiert; `drain` prüft vor Versand erneut Policy und Ziel und sendet über `chat.postMessage` mit `thread_ts` des auslösenden Events in denselben Thread.
4. Bei Tool-Freigabe: Block-Kit-Button über `channel_approvals`; Entscheidung genau einmal; Ausführung nach Policy-Revisions-Prüfung.

### 9.2 Fehlerpfad: E-Mail mit eingebettetem Befehl und UIDVALIDITY-Wechsel

1. Eine E-Mail eines unbekannten Absenders trifft ein; der `EmailAdapter` quarantänisiert sie (`email_quarantine`), setzt kein Gelesen-Flag und dispatcht nichts.
2. Die E-Mail enthält den Text `/approve 123`; es existiert konstruktionsbedingt kein Pfad zum Parser — die E-Mail wird ausschließlich als Daten in der Postfachansicht bereitgestellt (Negativtest `test_embedded_approve_command_has_no_effect`).
3. Beim nächsten Sync meldet der Server eine neue UIDVALIDITY; `email_state_set` mit der alten erwarteten UIDVALIDITY schlägt fehl; der Adapter verwirft den Cursor, gleicht den Bestand ab und wiederholt **keine** alten Aufgaben.
4. Ein vom Betreiber ausdrücklich angeforderter Antwortentwurf wird als `email_drafts`-Zeile mit Revision 1 angelegt; die Freigabe auf der TUI bindet an Revision 1; eine nachträgliche Änderung erhöht auf Revision 2 und macht die Freigabe ungültig; erst die neue Freigabe erlaubt den SMTP-Versand; ein SMTP-Timeout führt zu `unclear` ohne Doppelversand.

### 9.3 Abbruch und Neustart bei webhook-basierten Adaptern

1. Gateway-Neustart während offener Outbox-Zeilen bei WhatsApp und Threema.
2. Nach dem Start: Webhook-Routen werden neu registriert; bereits verarbeitete Event-IDs stehen in `channel_cursors`; wiederholte Zustellungen derselben Events werden dedupliziert (kein zweiter Turn).
3. `pending`-Outbox-Zeilen werden wieder aufgenommen; `unclear`-Zeilen bleiben sichtbar ungeklärt und werden nicht automatisch wiederholt; bei WhatsApp wird das 24-h-Fenster vor jedem Versand neu gegen die persistierten Nachrichtenzeiten geprüft.

### 9.4 Matrix-Batch-Wiederholung nach Verarbeitungsfehler

1. `/sync` liefert einen Batch; die Verarbeitung einer Nachricht scheitert (z. B. Storage-Fehler).
2. `next_batch` wird **nicht** fortgeschrieben; der nächste `/sync`-Aufruf liefert denselben Batch erneut.
3. Bereits durable verarbeitete Nachrichten desselben Batches werden über den komponierten PK dedupliziert; nur die fehlgeschlagene Nachricht wird erneut verarbeitet; danach wird `next_batch` atomar mit der letzten Nachricht fortgeschrieben.

## 10. High-Throughput-Teststrategie

- **PR-Struktur:** gemäß BUILD_PLAN.md je Adapter ein PR mit der gemeinsamen Vertragssuite; AP-7.1/7.2/7.10 sind eigene PRs (Schema bzw. Querschnitt).
- **Gebündelte Änderungen:** Jedes Adapter-Paket ändert seine Dateien in einem Durchgang; die Config-Sektionen aller sieben Adapter werden in einem reproduzierbaren Durchgang mit Diff-Kontrolle angelegt.
- **Während der Umsetzung:** Nur betroffene Pfade prüfen (z. B. `uv run --locked ruff check src/bloodclaw/channels/email.py`); keine projektweiten Scans zwischen Paketen.
- **Paketende:** Einmal die kleinste aussagekräftige Auswahl je AP (Checklisten); die Vertragssuite wird je Adapter-Paket einmal mit `-k <adapter>` ausgeführt; Negativtests und Boundary-Nachweise bleiben Pflicht.
- **Abschlusslauf pro PR:** `uv sync --locked && uv run --locked ruff check . && .venv/bin/pyright && .venv/bin/pytest -m "not live" --ignore=tests/live && .venv/bin/bloodclaw eval run` einmal je PR.
- **Echte SQLite-Nutzung:** Migrations-, UIDVALIDITY-, Entwurfs-CAS- und Dedup-Tests gegen echte SQLite-Dateien; UIDVALIDITY-Wechsel und Batch-Wiederholung an echten Datenbanken durchgespielt.
- **Injizierte Zeit/Zufall/Transporte:** Uhr über das `Clock`-Protokoll aus `core/turn.py` injizierbar (24-h-Fenster, Replay-Fenster, Approval-Expiry); alle sieben Gegenstellen über `tests/support/fake_*.py`; keine echten Konten in Standardläufen.
- **Live-Tests:** ausschließlich opt-in (`pytest -m live`) mit `BLOODCLAW_TEST_*`-Credentials und dedizierten Testkonten; nie in CI.

## 11. User-Boundary-Matrix

| Nutzeraktion | Äußerste Grenze | Umgebung/Viewport | Erwartung | Erforderlicher Beweis |
|---|---|---|---|---|
| WhatsApp-Nachricht mit gültiger Signatur | HTTPS-Webhook ↔ `WhatsAppAdapter` | Fake-WhatsApp-Systemtest | Genau ein Turn; Antwort im Fenster ohne Vorlage, außerhalb nur mit Vorlage | `test_valid_signature_accepted`, `test_template_required_outside_window` |
| WhatsApp-Webhook mit ungültiger Signatur | Signaturprüfung vor Verarbeitung | Komponententest | Ablehnung ohne jede Verarbeitung | `test_invalid_signature_rejected` |
| Slack-Interaktion eines externen Mitglieds | `SlackAdapter` plus Allowlist | Fake-Slack-Systemtest | Keine Wirkung ohne separate Autorisierung | `test_external_member_requires_allowlist`, `test_interaction_foreign_user_rejected` |
| Discord-Threadwechsel nach Interaktion | `DiscordAdapter` | Fake-Discord-Systemtest | Erneute Prüfung, keine Ausführung im alten Kontext | `test_thread_change_rechecked` |
| XMPP-Nickwechsel im Raum | `XMPPAdapter`-Identität | Fake-XMPP-Systemtest | Keine Autorisierungsübernahme durch den neuen Nick | `test_nickname_alone_not_authorized` |
| Matrix-Raum ohne verifiziertes Gerät | `MatrixAdapter`-E2EE-Gate | Fake-Matrix-Systemtest | Sichtbare Meldung, keine Klartext-Antwort | `test_missing_keys_visible_no_plaintext_fallback` |
| Threema-Callback mit ungültigem HMAC | Callback-Verifikation | Fake-Threema-Systemtest | Ablehnung vor Verarbeitung | `test_callback_hmac_invalid_rejected_before_processing` |
| Threema-Empfängerschlüssel geändert | `channel_delivery_rules`-Fingerabdruck | Komponententest | Versand gesperrt bis zur erneuten Prüfung | `test_recipient_key_change_locks_sending` |
| E-Mail mit eingebettetem `/approve` | `EmailAdapter` (kein Parser-Pfad) | Fake-IMAP-Systemtest | Null Wirkung, keine Freigabe, kein Turn | `test_embedded_approve_command_has_no_effect`, `test_no_code_path_to_command_parser` |
| IMAP-UIDVALIDITY-Wechsel | `email_account_state`-CAS | Fake-IMAP-Systemtest | Cursor verworfen, Bestand abgeglichen, keine Wiederholung alter Aufgaben | `test_uidvalidity_change_discards_cursor_no_replay` |
| E-Mail-Entwurf ohne Freigabe versenden | `SmtpAdapter` | Fake-SMTP-Systemtest | Kein Versand; erst revisionsgebundene Freigabe erlaubt Versand | `test_draft_requires_revision_bound_approval` |
| Entwurf nach Freigabe ändern | `email_drafts.revision` | Komponententest | Freigabe ungültig, erneute Freigabe nötig | `test_draft_change_invalidates_approval` |
| SMTP-Timeout nach Versandaufforderung | `SmtpAdapter` | Fake-SMTP-Systemtest | `unclear`, kein Doppelversand | `test_smtp_timeout_unclear_no_double_send` |
| `/channels` zeigt alle neun Adapter | `ChannelStatusHandler` | TUI-Systemtest | Status je Konto mit Fähigkeiten und Fehlern | `test_channels_status_all_nine` (AP-7.10) |
| Wiederholung nach Verbindungsabbruch (alle Adapter) | Dedup plus Cursor | Systemtest je Adapter | Kein zweiter Turn | `test_design14_reconnect_replay_all_adapters` |

## 12. Definition of Done und sitzungsübergreifende Checkliste

**Pakete:**
- [ ] AP-7.1 Migration 10 und Storage (mit Doku-Abgleich PE-7-1..P7-4)
- [ ] AP-7.2 Vertragssuite und Surface-Erweiterung
- [ ] AP-7.3 WhatsApp-Adapter
- [ ] AP-7.4 Slack-Adapter
- [ ] AP-7.5 Discord-Adapter
- [ ] AP-7.6 XMPP-Adapter
- [ ] AP-7.7 Matrix-Adapter
- [ ] AP-7.8 Threema-Adapter
- [ ] AP-7.9 E-Mail-Adapter (IMAP read-only, SMTP separat)
- [ ] AP-7.10 Befehls-Normalisierung, Systemtests, Abnahme

**Migrationen:**
- [ ] Version 10 an einer Kopie von v9 geprobt (Upgrade, Interrupt, Neustart)
- [ ] UIDVALIDITY-Wechsel an echter Testdatenbank durchgespielt
- [ ] `SCHEMA_VERSION = 10`; Rollback-Pfad inkl. Entwurfs-Export geübt

**Fixtures/Tests:**
- [ ] Vertragssuite über **alle neun** Adapter grün
- [ ] Alle Adapter-Testdateien aus Abschnitt 5 grün inkl. Negativfälle
- [ ] E-Mail-Sonderfälle vollständig nachgewiesen (Abschnitt 6.7 Testliste)
- [ ] `tests/manual/channels-boundary.md` über alle neun Kanäle ausgefüllt

**Doku:**
- [ ] Planungsentscheidungen PE-7-1..P7-4 synchronisiert (AP-7.1)
- [ ] Abschlussbericht je Adapter-PR nach AGENTS.md Regel 20

**Offene Fremdnachweise (blockieren die Abnahme, wenn nicht geliefert):**
- [ ] Phase-6-Nachweis: Vertragssuite für Telegram/Signal grün, `channel_approvals` produktiv
- [ ] Phase-5/6-Nachweis: `UrllibTransport`, `DocumentRegistry`, SecretRef-Auflösung produktiv

## 13. Rollback, Dokumentationsabgleich und Handoff

**Rollback (konkret):**
1. Ohne Schemaänderung (AP-7.2–7.10 außer 7.1): den betroffenen Adapter-PR per Revert zurücknehmen; das betroffene Konto wird deaktiviert (`channel_accounts.enabled=0`), offene Outbox-Zeilen bleiben persistent und werden nicht wiederholt; die übrigen acht Adapter bleiben unberührt (Fehler eines Adapters blockieren keine unabhängigen Profile).
2. Mit Migration 10 (AP-7.1): Schreibzugriffe stoppen, Gateway kontrolliert stoppen, Bestand samt WAL sichern, letzte kompatible Version (Schema 9) mit verifizierter Sicherung isoliert starten; die fünf neuen Tabellen bleiben in der gesicherten Datei erhalten und werden vom alten Binary ignoriert. Offene E-Mail-Entwürfe (`pending_approval`/`approved`) vor dem Rückstart sichtbar exportieren, damit keine Freigabe still verfällt; keine automatische Rückmigration; keine erneute Ausführung unklarer Versandaufträge.
3. Dependency-Gruppen (`xmpp`, `matrix`, `realtime`): ein Revert entfernt Code und Dependency-Gruppe gemeinsam in `pyproject.toml` und `uv.lock`.

**Dokumentationsabgleich (verpflichtend, erstes Paket AP-7.1):** Folgende Planungsentscheidungen präzisieren Spezifikationstext und müssen in `ARCHITECTURE.md`, `DESIGN.md`, `COMMANDS.md` sowie ggf. `first_build/README.md` synchronisiert werden (keine Sicherheitsabschwächung):

- **PE-7-1 XMPP-/Matrix-Bibliotheken:** XMPP wird mit `slixmpp` (optionale Gruppe `xmpp`), Matrix mit `matrix-nio` (optionale Gruppe `matrix`) angebunden; Slack Socket Mode und Discord Gateway nutzen `websockets` (Gruppe `realtime`); IMAP/SMTP nutzen die Standardbibliothek. Betrifft: `first_build/README.md` §4 (Abhängigkeiten-Absatz), `DESIGN.md` §13 (`channels`), `ARCHITECTURE.md` §4 Adapter-Tabelle (Transport-Spalte präzisieren).
- **PE-7-2 Matrix-Approvals als Token-Antworten:** Matrix nutzt in Phase 7 ausschließlich Token-Antworten in autorisierten privaten Chats; interaktive Widgets sind nicht Teil von Phase 7 und würden denselben `channel_approvals`-Vertrag verwenden. Betrifft: `DESIGN.md` §3 „Gemeinsame Kanalverwaltung“ (dort sind für Matrix Token-Antworten bereits vorgesehen — Präzisierung, dass Widgets nicht in Phase 7 liegen), `ARCHITECTURE.md` §4.
- **PE-7-3 Discord-Intents konkret:** Die minimalen Gateway-Intents sind `GUILDS`, `DIRECT_MESSAGES`, `GUILD_MESSAGES`; `MESSAGE_CONTENT` wird nur je Konto bei expliziter Aktivierung von Textbefehlen gesetzt; ohne sie werden nur Interaktionen angeboten. Betrifft: `ARCHITECTURE.md` §4 Discord-Zeile, `DESIGN.md` §3 Discord.
- **PE-7-4 E-Mail-Bereitstellung statt Chat-Turn:** Eingehende E-Mails erzeugen nicht automatisch einen Chat-Turn; sie werden in einer getrennten Postfachansicht bereitgestellt, und Zusammenfassungen/Antwortentwürfe entstehen nur auf ausdrückliche Betreiberaktion. Betrifft: `DESIGN.md` §3 E-Mail („in einer getrennten Postfachansicht bereitstellen“ — präzisiert als kein automatischer Turn), `ARCHITECTURE.md` §4 „E-Mail-Grenze“.

**Handoff (verpflichtender Abschlussbericht je Adapter-PR gemäß AGENTS.md Regel 20):** Geänderte Dateien (Abschnitt 5), tatsächlich ausgeführte Validierungen mit Befehlen und Ergebnissen (Checklisten), Verhalten (E2E-Abläufe 9.1–9.4 mit beobachtetem Ergebnis), Risiken (Adapter gegen simulierte Gegenstellen nachgewiesen, nicht gegen produktive WhatsApp-/Slack-/Discord-/XMPP-/Matrix-/Threema-/E-Mail-Konten; Live-Nachweise bleiben opt-in und der Phase-16-Abnahme vorbehalten), Nebenwirkungen (fünf neue Tabellen in Migration 10, optionale Dependency-Gruppen `xmpp`/`matrix`/`realtime`, neue Webhook-Routen ohne Verwaltungszugriff), Rollback-Pfad (oben), offene Punkte und Blocker (Fremdnachweise aus Abschnitt 12). Keine Behauptung „fertig“ oder „getestet“ ohne Evidenz.
