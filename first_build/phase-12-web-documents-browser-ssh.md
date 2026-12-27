# Phase 12 · Web, Dokumente, Browser und SSH

## 1. Metadaten

| Feld | Wert |
|---|---|
| Phase | 12 · Web, Dokumente, Browser und SSH |
| Ist-Status | Offen. Versionierter Bestand (Commit `bd8eaed`) enthält nur Phasen 1–5. Unter `src/bloodclaw/web/` liegt nur ein unversionierter Docstring (`__init__.py`); unter `src/bloodclaw/channels/` liegt der unversionierte Entwurf `contract.py` (Phase-6-Thema). Beide sind gemäß `first_build/README.md` §1 **keine verbindliche Baseline**. |
| Voraussetzungen (erwartete Nachweise) | Phasen 1–11 integriert in der Reihenfolge 1→…→16. Konkret: `storage/router.py` (ADD Phase 9) mit `run_serial` auf demselben Storage-Worker und denselben Thread wie Phase 2 (kein zweiter Writer-Thread) und Gateway-Schema-Version 14 (Phasen 9–11), Dispatcher mit vollständiger Pipeline inkl. Approval-Routing und `unattended`-Modus (Phase 3), `worker/isolation.py` mit isoliertem Subprozess, minimaler Umgebung und Zeit-/Output-Limits (Phase 3), **gemeinsamer Dokumenten-Basisextraktor `worker/documents.py` aus Phase 6** (Vertrag + Registry-Pfad für Text/Markdown/Audio/Bilder mit Formatprüfung anhand der Bytes, Datei-/Seiten-/Pixel-/Zeitgrenzen — verbindlich gemäß `phase-06-telegram-signal-web.md` Abschnitt 6.8; README §7), **`SecretBindingService` aus Phase 4** (`secret_bindings`, Migration 7; `build_authorize_resolver(storage, owner_scope, revocations)` mit `RevocationService.assert_active`) mit zweckgebundenen `SecretRef`-Bindungen und Redaktion über `policy/leaks.py` (Phase 3, in Phase 10 um `redact_summary` ergänzt), Pfad-/Command-Policy aus `policy/engine.py` (Phase 3), Netzwerk standardmäßig aus (ARCHITECTURE.md §3.5), Command-Registry und i18n (Phase 5), `BudgetEnforcer` mit Attribution (Phasen 4/9) und der verbindlichen Signatur `check_and_reserve(max_cost_usd, *, role, provider, model, max_tokens=None, reference=None, agent_alias=None, task_id=None, goal_id=None)` im BEGIN-IMMEDIATE-Protokoll, Kanal-Outbox und Freigaberouten (Phasen 6/7), `PreemptionSignal` (Phase 9), `Clock`/`SystemClock` aus `core/turn.py` (Phase 1), kanonischer `RevocationService` aus `src/bloodclaw/storage/revocations.py` (ADD Phase 3) über die geschützte `protection/revocations.sqlite` als einziger Lösch-/Widerrufsfakt inkl. der Schutzregister-Grenze (`revocation_store_missing` blockiert den Start bei vorhandenem Gateway-Bestand und fehlender Schutzdatenbank; `memory_tombstones` ist verboten), typisierte Config mit `config/schema.py`/`config/validation.py` (ADD-Owner Phase 5) als einziger Quelle für das kanonische SSH-Geräteprofil `devices.ssh` und die `session_overrides`-Spalten aus Migration 8 (Phase 5). |
| Reservierte Migration | Gateway-Version **15** (`first_build/README.md` §6): Web-Overrides, SSH-Gerätezustand, Datei-Checkpoints, Browser-Scopes. Präzisierung: Der reservierte Umfang „Web-Overrides" wird **nicht** durch eine neue Tabelle realisiert, sondern über die `session_overrides`-Spalten `search_primary`/`search_fallback` aus Migration 8 (Phase 5) — v15 legt daher sechs Tabellen an (SSH-Runtime-Zustand, Datei-Checkpoints, Browser-Scopes), PE-12-11. |
| Äußerste Produktionsgrenze | Gateway-Prozess plus isolierter Tool-Worker: ausgehende HTTPS-Aufrufe nur über die hier spezifizierten Adapter mit Zielprüfung vor jeder Verbindung; SSH ausschließlich ausgehend zu explizit registrierten und hostkey-gepinnten Geräten; Browser nur opt-in in isoliertem Worker mit scoped Profilen. Keine eingehenden SSH-Dienste, keine Tunnel zum Gateway, keine öffentlichen Steuerports. |

## 2. Ziel und Nicht-Ziele

**Messbarer Endzustand:**
- `web_search` und `web_fetch` sind **getrennte Werkzeuge**, standardmäßig aus (`web.search.enabled=false`, `web.fetch.enabled=false`, zusätzlich `excluded_tools`; `readonly` hebt die Sperre nicht auf). Erst explizite Aktivierung macht sie sichtbar und ausführbar.
- Fünf Suchprovider **Tavily, Parallel, Brave, Context.dev, DeepSeek** mit exakten Endpunkten/Payloads (Abschnitt 6.2), Profilkonfiguration als einzige Quelle, `primary`/`fallback`-Auflösung, Session-Overrides je Eigentümer/Agent/Chat-Topic und die Fallbackregeln aus ARCHITECTURE.md §4 (nur bei transientem Fehler/Timeout/429/5xx/Coldown genau ein Wechsel; niemals bei 401/403, Abbruch, Verbot, fehlendem Secret, ungültiger Anfrage, unklarer Antwort, leerer Trefferliste oder bereits ausgelieferten Ergebnissen; Gebühren beider Versuche getrennt attribuiert).
- `web_fetch` mit DNS-/IP-/TLS-/Redirect-Prüfung vor jeder Verbindung und harte Limits: **maximal 3 Redirects, 15 s Gesamtzeit, 2 MiB übertragene und entpackte Daten, 20.000 Zeichen extrahierter Text**; nur HTML/Klartext/Markdown; Inhalte bleiben `untrusted` und lösen keine Folgeaufrufe oder Memory-Schreibvorgänge aus.
- Der **gemeinsame Dokumentenextraktor aus Phase 6** (`worker/documents.py`) wird um **PDF/DOCX/XLSX/Archive/OCR** erweitert — derselbe Registry-Pfad, **keine zweite Implementierung**; Formatprüfung anhand der Bytes, harte Grenzen vor und während der Verarbeitung, keine Makros/Formelauswertung/eingebetteten Programme/externen Referenzen, OCR nur über explizit erlaubte Routen, fehlende Textabdeckung wird gemeldet.
- **Isolierter opt-in Browser** mit scoped Profilen (`browser_scopes`) und **aktionsgebundenen Freigaben** (`browser_actions`, gebunden an Ursprung, Ziel, Dokumentrevision und Inhalte; Seitenwechsel entwertet die Bestätigung); Egress-Policy auch für Unterressourcen/Redirects/neue Fenster/WebSockets; Downloads über denselben Anhangspfad; Zugangsdaten nur durch private Nutzerübernahme; Abbruch schließt Browser und verwirft das Profil; ein fehlgeschlagener Webfetch aktiviert niemals den Browser.
- **SSH-Geräteprofile, Transporte und Aufträge sind getrennt**: Das kanonische Geräteprofil liegt in der typisierten Config `devices.ssh` (Owner `config/schema.py`/`config/validation.py`, ADD Phase 5 — hier nur MODIFY); `ssh_devices` in `gateway.sqlite` dupliziert kein Profilfeld und hält **nur Runtime-Zustand**, der Transportmanager hält aktive Verbindungen im Arbeitsspeicher plus `ssh_transport_state`, Aufträge liegen in `ssh_orders`. Hostkey-Pinning mit Erstkontakt ohne Anmeldung und Fingerabdruckabgleich über einen unabhängigen Kanal (Pin im Config-Profil `devices.ssh`), ausschließlich `SecretRef` über den `SecretBindingService` (nie Klartext), Modi `on_demand`/`persistent`/`disabled` mit den Masterplan-Zeitwerten (5 min Idle, 30 s Keepalive, 15 s Connect, 2–300 s Backoff mit Zufallsanteil). Widerruf ausschließlich über den kanonischen `RevocationService` (`protection/revocations.sqlite`; `memory_tombstones` ist verboten) und wirkt auf offene Verbindungen und ausstehende Aufträge; **keine automatische Wiederholung unklarer Remote-Effekte** (`no_automatic_retry`; bei unbestätigtem Abschluss nur Statusabfrage anhand der ursprünglichen Auftragskennung). Nach Neustart öffnen sich ausschließlich `persistent`-Verbindungen erneut — und nur nach erneuter Secret-/Isolationsprüfung; `on_demand` wird niemals automatisch wieder geöffnet.
- **Datei-Checkpoints:** vor Ersetzen/Löschen/Überschreiben erlaubter Projektdateien wird ein geschütztes Preimage plus erwartete Nachrevision gesichert (Store außerhalb der Arbeitswurzel, Metadaten in Migration 15); bei fehlender Sicherung keine destruktive Änderung; Rollback nur bei unveränderter Nachrevision und nach Diff-Freigabe.

**Nicht-Ziele:**
- Keine Web-UI (Phase 6) und keine Kanaladapter (Phasen 6/7); diese Phase liefert Werkzeug- und Gerätefunktionen, keine neuen Oberflächen außer den registrierten Befehlen.
- Keine MCP-/GitHub-Integrationen (Phase 13) und keine Plugins (Phasen 14/15).
- Keine automatische Installation von Konvertern, OCR- oder Browser-Abhängigkeiten zur Laufzeit; optionale Abhängigkeiten nur als explizite Gruppen in `pyproject.toml`/`uv.lock` (README §4, PE-12-9).
- Keine Übernahme unversionierter Entwürfe; `src/bloodclaw/web/__init__.py` (nur Docstring) wird im Zuge der versionierten Neuanlage ersetzt.
- Keine Abschwächung bestehender Grenzen: Netzwerk bleibt standardmäßig aus, private/Link-Local-/Metadaten-Ziele bleiben gesperrt, `always_ask` und Sandbox bleiben wirksam, Geräte-/Secret-Mutationen bleiben ausschließliche lokale Betreiber-TUI (README §7).
- Keine Änderung an `BUILD_PLAN.md`: Die Roadmap bleibt bei allen zukünftigen Implementierungs-PRs unverändert; Fortschritt wird ausschließlich in den first_build-Checklisten (Abschnitt 12) und den PR-Nachweisen geführt. `BUILD_PLAN.md` dient hier nur als Quellreferenz für Abnahmekriterien.

## 3. Verbindliche Quellen

| Quelle | Abschnitte |
|---|---|
| `AGENTS.md` | Muss-Anforderungen „Webzugriff“ (getrennte, standardmäßig gesperrte Tools; fünf Provider; sitzungsgebundene Wahl; Default entfernt beide Overrides; Webdaten untrusted; eigener Secret-Manager Pflicht), „SSH-Geräte und Secret-Manager“ (drei getrennte Zustände; verbundene Geräte erteilen keine Ausführungsrechte; keine automatische Auftragswiederholung nach Verbindungsverlust; zweckgebundene Secret-Referenzen; Widerruf wirkt auf offene Verbindungen und ausstehende Aktionen, ARCH §3.9–3.10), „Pfad-, Shell-, Sandbox- und Netzwerkregeln“, „Zusätzliche Schutzgates“, Arbeitsregeln 2, 3, 5, 9, 11, 12, 14, 16. |
| `ARCHITECTURE.md` | §3.5 (Netzwerk: standardmäßig aus, Domain-Allowlists, private/Link-Local/Loopback/Metadaten blockiert), §3.9 (SSH-Geräte und Verbindungsverwaltung komplett: Abgrenzung Profil/Transport/Auftrag, Einrichtung mit Hostkey-Pinning, Betrieb mit Modi/Keepalive/Backoff, Ausführung mit erneuter Autorisierung, ungeklärte Abschlüsse), §3.10 (Secret-Manager, SecretRefs, Widerruf/Rotation), §4 „Websuche und Webfetch“ (Provider-Tabelle mit Endpunkten, Konfiguration/Auswahl, Routing/Fallback, Ergebnis-Mapping, Webfetch-Limits) und „Dateien, Dokumente und isolierter Browser“ (Dateiwerkzeuge mit Checkpoints, Anhänge/Extraktor, Browser opt-in), §14.2 (Backup schließt Browserprofile aus). |
| `DESIGN.md` | §2 „Dateien und Browser“ (Diff-Anzeige, Checkpoint-/Rollback-Trennung, Anhangsanzeige mit Seiten/ausgelassenen Bereichen/OCR-Kennzeichnung, Browseransicht mit Domain/Tab/nächster Aktion, private Anmeldeübernahme), §6.3 (Netzwerkregeln nutzersichtbar), §6.5 (SSH-Geräte-Bedienung komplett), §6.6 (Secret-Manager-Bedienung), §6.7 (Websuche-Bedienung inkl. `/search`-Ablauf und Beispiel), §13 (`web.search.*`, `web.fetch.*`, `devices.ssh`, `secrets`, Browser/Extraktionslimits/Datei-Checkpoints), §14 (Abnahme: Suche, Webfetch, Medien und Browser, Geräte, Vertrauensgrenze, Projektdateien, Secrets). |
| `COMMANDS.md` | „Web · Suchanbieter, Suche und Seitenabruf“ (`/search`, `/search list/status/use/primary/fallback/default/query`, `/fetch`, `/webfetch`; `/websearch` Alias; case-insensitive Subkommandos; `/default` bleibt Modellrücksetzung), „Geräte und Secrets“ (`/devices list/status/use` im privaten Chat; `add/verify/connect/disconnect/remove` nur lokale Betreiber-TUI; `/secrets …` nur lokale Betreiber-TUI; `/pair pending`/`/pair revoke <Handle>` für Gerätepairing — erweitert den Phase-6-`PairingHandler`, keine Doppelregistrierung), „Betrieb“ (`/browser status/open/stop`, `/checkpoints`, `/rollback <Handle>`), Kompatibilitätsgrenzen. |
| `BUILD_PLAN.md` | Etappe 12 „Web, Dokumente, Browser und SSH“ inkl. Abnahme (DNS-Wechsel auf gesperrtes Ziel, übergroßes Archiv, nachträglich bearbeitete Projektdatei, ausgetauschter SSH-Hostschlüssel ablehnen; nach Gerätewiderruf darf auch eine bestehende Verbindung keine neue Aufgabe ausführen); Reihenfolge („Externe Werkzeuge: 12 und 13 nach 6“). Nur Quellreferenz: `BUILD_PLAN.md` bleibt bei Implementierungs-PRs unverändert. |
| `first_build/README.md` | §4 Zielstruktur (`web/search.py`, `web/fetch.py`, `web/browser.py`, `web/ssh.py`, `worker/documents.py`, `policy/network.py`, `tools/files.py`; optionale Abhängigkeiten nur als explizite Gruppe mit `uv.lock` im selben Paket), §5 Datenbesitz, §6 Migrationsregister (v15), §7 Querschnittsentscheidungen (Web-Tools default aus + `excluded_tools`, `readonly` hebt Sperre nicht auf; Anhänge: Basisextraktor Phase 6, Phase 12 erweitert denselben `worker/documents.py`-Registry-Pfad; Browser-Config `enabled=false`, `allowed_domains=[]`, `worker_profile`, `max_session_seconds=900`, `max_download_bytes=2097152`; SSH-Zeitwerte unter `devices.ssh.timings` mit Defaults 5 min Idle/30 s Keepalive/15 s Connect/2–300 s Backoff; Geräte und Secrets: Mutationen ausschließlich lokale Betreiber-TUI, Web-UI erhält keine Schreibendpunkte; Suche: `/search use` und `/search primary` Synonyme, Profilnamen validierte Lowercase-Slugs, Subkommandos case-insensitiv), §8 Template, §9 Verbotsregeln. |

## 4. Bestand und Lücken

**Versionierter Bestand (verbindlich, Commit `bd8eaed` plus Phasen 6–11 gemäß Voraussetzungen):**

| Vorhandene Datei/Symbol | Was vorhanden ist | Zu schließende Lücke |
|---|---|---|
| `src/bloodclaw/worker/isolation.py` (`IsolatedWorker`, `WorkerConfig`, `build_minimal_env`, Zeit-/Output-Limits, Prozessbaum-Abbruch) | Isolierte Subprozess-Ausführung mit minimaler Umgebung. | Kein Browser-Worker, kein SSH-Remote-Worker; die PDF/DOCX/XLSX/Archive/OCR-Erweiterung von `worker/documents.py` fehlt (PE-12-7). |
| `src/bloodclaw/policy/engine.py` (`check_path`, `check_command`, `RiskProfile`) und `src/bloodclaw/policy/network.py` (ADD Phase 3: `NetworkPolicy`, Default deny, Domain-Allowlist, Block privater/Link-Local/Loopback/Metadaten-Ziele) | Pfad-/Command-Policy mit Symlink-Auflösung; Netzwerkpolicy mit Bubblewrap-Netzargumentation. | Verbindungsbezogene Zielprüfung (DNS/IP/TLS/Redirect) fehlt: `TargetChecker` wird im selben Modul ergänzt (PE-12-5) — keine zweite Netzwerkpolicy. |
| `src/bloodclaw/tools/dispatcher.py` + `src/bloodclaw/tools/registry.py` (ADD-Owner Phase 3: `ToolSchema`/`ToolArgumentSpec`/`ToolSchemaRegistry`) | Vollständige Dispatch-Pipeline; zentrale Werkzeugregistrierung. | `web_search`/`web_fetch`/Browser-/SSH-Werkzeuge sind nicht registriert; Default-Sperre über Config + `excluded_tools` ist zu verdrahten (MODIFY, keine Neuanlage). |
| `src/bloodclaw/usage/budget.py` (mit Attribution aus Phase 9) | Reserve/Reconcile über die kanonische Phase-4/9-Signatur `check_and_reserve(max_cost_usd, *, role, provider, model, max_tokens=None, reference=None, agent_alias=None, task_id=None, goal_id=None)` im BEGIN-IMMEDIATE-Protokoll, Ledger mit `agent_alias`/`task_id`/`goal_id`. | Such-/Fetch-Kosten je Versuch (Primär + Fallback getrennt) sind zu attribuieren (Verdrahtung, keine neue Summe). |
| `src/bloodclaw/config/loader.py`, `src/bloodclaw/config/schema.py`, `src/bloodclaw/config/validation.py` (ADD-Owner: `loader.py` Phase 2, `schema.py`/`validation.py` Phase 5) | Config-Sektionen aus Phasen 2–11; `session_overrides` mit den für Phase 12 reservierten Spalten `search_primary`/`search_fallback` aus Migration 8 (Phase 5). | `web.search`, `web.fetch`, `browser`, `devices.ssh` (kanonisches SSH-Geräteprofil inkl. `timings`, Hostkey-Pin, `secret_ref`) fehlen (MODIFY). |
| `src/bloodclaw/commands/registry.py` + `src/bloodclaw/commands/dispatcher.py` | Befehle aus Phasen 5/6/8/9/10/11 mit deren Handlern, inkl. Phase-6-`PairingHandler` (`/pair pending`, `/pair revoke <handle>` für Kanal-Pairing). | `/search`, `/fetch`, `/devices`, `/secrets`, `/browser`, `/checkpoints`, `/rollback` fehlen; `/pair` ist registriert und wird nur um Gerätepairing erweitert (keine Doppelregistrierung). |
| Phase-4-`SecretBindingService` (`secret_bindings`, Migration 7; `build_authorize_resolver(storage, owner_scope, revocations)` mit `RevocationService.assert_active`) | `SecretRef`-Bindungen mit Verbraucher/Zweck/Ziel, Live-Auflösung nur `state='active'`, Redaktion. | SSH- und Suchprovider-Bindungen sind als konkrete Verbraucher/Zwecke zu registrieren; keine Klartextspeicherung. |
| Phase-6-Dokumentenextraktor (verbindlich gemäß `phase-06-telegram-signal-web.md` Abschnitt 6.8, PE-12-7) | `DocumentExtractor`-Protocol, `DocumentRegistry`, `ExtractedDocument`/`ExtractedPart`, `ExtractionLimits` mit Registry-Pfad. | PDF/DOCX/XLSX/Archive/OCR-Erweiterung fehlt. |
| `src/bloodclaw/storage/revocations.py` (`RevocationService`, ADD Phase 3) | Kanonischer Lösch-/Widerrufsfakt in der geschützten `protection/revocations.sqlite` (keyword-only `record`/`is_revoked`/`assert_active`, gehashte Subjektreferenzen, keine Listenfunktion); Schutzregister-Grenze: `revocation_store_missing` blockiert den Start bei vorhandenem Gateway-Bestand und fehlender Schutzdatenbank. | Secret-/SSH-Widerrufe nutzen die in Phase 3 bereits erlaubten Kinds `secret_binding`/`ssh_device` **unverändert per Import** (kein MODIFY, keine neue Kind-Vokabel); `memory_tombstones` ist verboten. |

**Unversionierte Entwürfe (keine Baseline, README §1):**

| Datei | Befund | Verbindliche Konsequenz |
|---|---|---|
| `src/bloodclaw/web/__init__.py` | Nur Docstring „Web fetch and search tools.“ | Keine Laufzeitwirkung; wird im Zuge der versionierten Neuanlage der Paketdateien ersetzt. |
| `src/bloodclaw/channels/contract.py` | Unversionierter Kanalvertrags-Entwurf (Phase-6-Thema). | Nicht Subject dieser Phase; bleibt unangetastet und wird nicht referenziert. |

## 5. Datei- und Änderungstabelle

| Pfad | Änderung | Verantwortung |
|---|---|---|
| `src/bloodclaw/storage/migrations.py` | MODIFY | v15 als 15. Eintrag (Index 14) von `MIGRATIONS: list[str]` (von `storage/worker.py` importiert); Anwendung ausschließlich über `apply_migrations` aus Phase 2 (je Version BEGIN IMMEDIATE + DDL + schema_version-Update in einem executescript, COMMIT, bei Fehler Rollback); keine `_MIGRATIONS`-Alternativen, keine `MIGRATION_x_SQL`-Register. |
| `src/bloodclaw/policy/network.py` | MODIFY (ADD-Owner Phase 3) | Phase 3 legt dort `NetworkPolicy` an (Default deny, Domain-Allowlist, Block privater/Link-Local/Loopback/Metadaten-Ziele; Codes `network_denied`/`domain_not_allowed`/`private_target`/`metadata_target`). Phase 12 ergänzt im selben Modul `TargetChecker` um DNS-Auflösung aller Answers, Rebinding-Schutz (geprüfte Adresse beim Connect binden), TLS-Hostname-Validierung und Redirect-Zielprüfung. Gemeinsame Grundlage für Fetch, Suche, Browser und SSH — keine zweite Netzwerkpolicy. |
| `src/bloodclaw/web/search.py` | ADD | Fünf Provider-Adapter mit exakten Endpunkten/Payloads (6.2), `SearchProfile`-Konfiguration, Primär/Fallback-Auflösung, Session-Overrides über die `session_overrides`-Spalten `search_primary`/`search_fallback` aus Migration 8 (Phase 5 — keine zweite Override-Tabelle), Cooldown, Routing-/Fallbackregeln, Ergebnis-Mapping und Dedup, Kostenattribution je Versuch über `check_and_reserve` (Phase 4). |
| `src/bloodclaw/web/fetch.py` | ADD | `web_fetch` mit Zielprüfung vor jeder Verbindung/Weiterleitung und harten Limits (3 Redirects/15 s/2 MiB/20.000 Zeichen); nur HTML/Klartext/Markdown; `untrusted`-Ergebnis. |
| `src/bloodclaw/web/browser.py` | ADD | Isolierter opt-in Browser: scoped Profile, aktionsgebundene Freigaben mit Dokumentrevision, Egress-Policy für Unterressourcen, Download über Anhangspfad, private Anmeldeübernahme, Abbruch verwirft Profil. |
| `src/bloodclaw/web/ssh.py` | ADD | SSH-Geräteprofile werden aus der typisierten Config `devices.ssh` aufgelöst (kanonisch, Owner Phase 5); `ssh_devices` hält nur Runtime-Zustand; Transporte (Arbeitsspeicher + `ssh_transport_state`) und Aufträge (`ssh_orders`) getrennt; Hostkey-Pinning mit Pin im Config-Profil, `SecretRef` über `SecretBindingService`, Modi und Zeitwerte, Backoff, Widerruf ausschließlich über `RevocationService`, keine automatische Wiederholung unklarer Remote-Effekte (`no_automatic_retry`); Neustart öffnet nur `persistent` nach Secret-/Isolationsprüfung erneut. |
| `src/bloodclaw/worker/documents.py` | MODIFY | Erweiterung des Phase-6-Vertrags (dort Abschnitt 6.8: `DocumentExtractor`-Protocol, `DocumentRegistry`, `ExtractedDocument`/`ExtractedPart`, `ExtractionLimits`) um PDF/DOCX/XLSX/Archive/OCR als weitere `DocumentExtractor`-Implementierungen im selben `DocumentRegistry`; keine zweite Implementierung. |
| `src/bloodclaw/tools/files.py` | ADD (PE-12-8) | Dateiwerkzeuge (listen/read/search/write/patch) mit Preimage-Pflicht und Checkpoint-Store vor destruktiven Änderungen; Rollback nur bei unveränderter Nachrevision nach Diff-Freigabe. |
| `src/bloodclaw/tools/registry.py` | MODIFY (ADD-Owner Phase 3) | Registrierung von `web_search`, `web_fetch`, Browser- und SSH-Werkzeugen; Default-Sperre über Config + `excluded_tools` vor Prompt und Ausführung. |
| `src/bloodclaw/commands/registry.py` | MODIFY | `/search` (inkl. `/websearch`-Alias), `/fetch` (`/webfetch`), `/devices`, `/secrets` (nur lokale Betreiber-TUI), `/browser`, `/checkpoints`, `/rollback` mit Flächen/Rechten/i18n-Keys gemäß COMMANDS.md; `/pair` wird **nicht** neu registriert (Phase-6-Bestand). |
| `src/bloodclaw/commands/dispatcher.py` | MODIFY | Phase-6-`PairingHandler` um Gerätepairing erweitern (`/pair pending`, `/pair revoke <Handle>` für SSH-Gerätezugriffe; Bestätigung nur lokale Betreiber-TUI — keine Doppelregistrierung); neue Handler für `/search`/`/fetch`/`/devices`/`/secrets`/`/browser`/`/checkpoints`/`/rollback`. |
| `src/bloodclaw/config/loader.py`, `src/bloodclaw/config/schema.py`, `src/bloodclaw/config/validation.py` | MODIFY (ADD-Owner: `loader.py` Phase 2, `schema.py`/`validation.py` Phase 5) | Sektionen `web.search` (`enabled=false`, `profiles`, `primary`, `fallback`), `web.fetch` (`enabled=false`), `browser` (Defaults aus README §7), `devices.ssh` (**kanonisches SSH-Geräteprofil** inkl. `timings`-Defaults, Hostkey-Pin, `secret_ref` — einzige Profilquelle; `ssh_devices` dupliziert nichts), Extraktionslimits, Datei-Checkpoint-Limits; Fail-closed-Validierung (Profilnamen = validierte Lowercase-Slugs, `primary` muss konfiguriertes Profil bezeichnen, `fallback` muss sich unterscheiden, `default`/`off` reserviert). |
| `src/bloodclaw/i18n/locales/de.ftl` | MODIFY | Katalogschlüssel `cmd.search.*`, `cmd.fetch`, `cmd.devices.*`, `cmd.secrets.*`, `cmd.pair.*` (Erweiterung), `cmd.browser.*`, `cmd.checkpoints`, `cmd.rollback` usw. |
| `pyproject.toml` + `uv.lock` | MODIFY (PE-12-9) | Optionale Abhängigkeitsgruppen `docs` (Dokumentparser) und `browser` (Browser-Automation) als explizite Gruppen; `uv.lock` im selben Paket aktualisiert; keine Laufzeit-Installation. |
| `tests/component/test_migration_15.py` | ADD | Migration 15: Upgrade/Interrupt/Wiederanlauf, Constraints, Override-Sperrzustände. |
| `tests/component/test_network.py` | MODIFY | Von Phase 3 angelegt; Phase 12 ergänzt die `TargetChecker`-Fälle: DNS-/IP-/TLS-/Redirect-Prüfungen inkl. Negativfälle (Rebinding, private/Metadaten-Ziele). |
| `tests/component/test_web_search.py` | ADD | Fünf simulierte Provider, Mapping, Overrides, Fallbackregeln, Default-Sperre. |
| `tests/component/test_web_fetch.py` | ADD | Limits, Redirect-/DNS-/TLS-Negativfälle, untrusted-Inhalte ohne Folgeaktion. |
| `tests/component/test_documents.py` | MODIFY | Von Phase 6 angelegt (Format-Sniffing, Limits, Audio/STT, Bilder, Temp-Cleanup); Phase 12 ergänzt die PDF/DOCX/XLSX/Archive/OCR-Fälle am gemeinsamen Registry-Pfad inkl. Grenzen und Negativfälle. |
| `tests/component/test_file_checkpoints.py` | ADD | Preimage-Pflicht, Rollback-Konflikt bei nachträglicher Nutzeränderung, Erfolgsfall. |
| `tests/component/test_browser.py` | ADD | Scopes, aktionsgebundene Freigaben, Revisions-Invalidierung, Egress, Abbruch. |
| `tests/component/test_ssh.py` | ADD | Hostkey-Pinning, Backoff mit injizierter Uhr, Widerruf, keine Wiederholung unklarer Effekte. |
| `tests/component/test_web_commands.py` | ADD | Befehlsdispatch, Rechte, Default-Sperren, case-insensitive Subkommandos. |
| `tests/integration/test_web_e2e.py` | ADD | Suche/Fetch/Dokumente/Browser/SSH real verdrahtet (externe Dienste simuliert). |
| `tests/system/test_web_e2e.py` | ADD | Request→Response über alle internen Grenzen inkl. Abbruch, Widerruf, Neustart. |
| `tests/live/test_web_providers_live.py` | ADD (opt-in, niemals Standard/CI) | Nur explizite Live-Prüfung mit `BLOODCLAW_TEST_*`-Credentials und synthetischen Queries; kein Standardlauf. |

Keine Datei wird gelöscht.

## 6. Datenmodelle und Schnittstellen

**Uhrenverband:** Persistente SSH-, Browser-, Checkpoint- und Revocation-Zeitstempel verwenden `WallClock`/`SystemWallClock` aus Phase 3 (Unix UTC); die monotonic `Clock` aus Phase 1 bleibt für kurze Turn-/Verbindungs-Deadlines. Die injizierte Uhr wird an jeder dieser Grenzen ausdrücklich benannt.

Alle Signaturen sind Zielverträge ohne Stub-Rümpfe; jede produktive Funktion wird im selben oder einem ausdrücklich abhängigen Paket implementiert und über einen echten Eingang erreicht.

### 6.1 Gemeinsame Netzwerk-Zielprüfung (`policy/network.py`, Bestand aus Phase 3)

Phase 3 legt in diesem Modul die `NetworkPolicy` an (Default deny, Domain-Allowlist, Block privater/Link-Local/Loopback/Metadaten-Ziele; stabile Codes `network_denied`, `domain_not_allowed`, `private_target`, `metadata_target`; liefert die Bubblewrap-Netzargumentation). Phase 12 **erweitert dasselbe Modul** um die verbindungsbezogene Prüfung, die Fetch/Suche/Browser/SSH gemeinsam nutzen — die Phase-3-Codes bleiben gültig, neue Codes werden ergänzt:

```python
class NetworkPolicyError(RuntimeError):
    """Bestehende Codes aus Phase 3 bleiben gültig; neu in Phase 12:
    target_blocked, dns_failed, dns_rebinding, ip_blocked, tls_invalid,
    redirect_blocked, scheme_not_allowed, url_credentials, proxy_not_allowed,
    size_exceeded, timeout_exceeded, redirect_limit."""

@dataclass(frozen=True)
class CheckedTarget:
    host: str
    port: int
    address: str              # geprüfte IP, die beim Connect gebunden wird
    tls_hostname: str

class TargetChecker:
    """Erweitert die NetworkPolicy aus Phase 3 um die Verbindungsprüfung.
    Domain-Allowlist und Zielblockaden werden von NetworkPolicy übernommen
    (keine zweite Policy)."""
    def __init__(self, policy: NetworkPolicy,
                 resolver: Callable[[str], list[str]] | None = None) -> None: ...
    def check_url(self, url: str) -> CheckedTarget:
        """Vor JEDER Verbindung (inkl. jeder Weiterleitung): Schema HTTPS
        (Default), keine URL-Zugangsdaten, keine Cookies/internen Header/
        Authentifizierung/Umgebungsproxys; ALLE DNS-Antworten auflösen und
        gegen die NetworkPolicy prüfen (private/loopback/link-local/
        Cloud-Metadaten-Ziele wie 169.254.169.254 blockieren, sofern nicht
        ausdrücklich erlaubt); geprüfte Adresse für den Connect zurückgeben
        (Bind gegen DNS-Rebinding); TLS gegen den Hostnamen validieren."""
```

### 6.2 Suchprovider mit exakten Endpunkten/Payloads (`web/search.py`)

Verbindliche Endpunkte aus ARCHITECTURE.md §4; Auth-Header und optionale Payload-Felder sind als Planungsentscheidungen markiert (PE-12-1 bis PE-12-4) und im ersten Paket gegen die verlinkte Official-Doku zu verifizieren (Doku-Abgleich, keine Abschwächung der Grenzen):

| Profiltyp | Endpunkt (verbindlich) | Auth (PE) | Payload (verbindliche Felder + PE-Ergänzungen) |
|---|---|---|---|
| `tavily` | `POST https://api.tavily.com/search` | `Authorization: Bearer <secret>` (PE-12-1) | JSON: `query` (verbindlich), `search_depth: "basic"`, `max_results: <n>`, `include_answer: false` (PE-12-1) |
| `parallel` | `POST https://api.parallel.ai/v1/search` | `x-api-key: <secret>` (PE-12-2) | JSON: `search_queries: ["<q>"]` (Liste, verbindlich), Limits unter `advanced_settings` (verbindlich), z. B. `advanced_settings: {"max_results": <n>}` (PE-12-2) |
| `brave` | `GET https://api.search.brave.com/res/v1/web/search` | `X-Subscription-Token: <secret>` (PE-12-4) | Query-Parameter `q` (verbindlich), `count: <n>` (PE-12-4), Header `Accept: application/json` |
| `context.dev` | `POST https://api.context.dev/v1/search` | `Authorization: Bearer <secret>` (PE-12-3) | JSON: `query` (verbindlich), Webindex-Selektor (verbindlich laut ARCH „Webindex“; Feldname PE-12-3, z. B. `index: "web"`), `max_results: <n>` (PE-12-3) |
| `deepseek` | `POST https://api.deepseek.com/v1/tools/search` | `Authorization: Bearer <secret>` (PE-12-3) | JSON: `query` (verbindlich), `max_results: <n>` (PE-12-3); direkte Textsuche unabhängig vom Chatmodell |

```python
class SearchProfileType(StrEnum):
    TAVILY = "tavily"; PARALLEL = "parallel"; BRAVE = "brave"
    CONTEXT_DEV = "context.dev"; DEEPSEEK = "deepseek"

@dataclass(frozen=True)
class SearchProfile:
    name: str                 # validierter Lowercase-Slug; 'default'/'off' reserviert
    type: SearchProfileType
    secret_ref: str | None    # SecretRef-Handle, niemals der Wert
    max_results: int
    cooldown_seconds: int

@dataclass(frozen=True)
class SearchHit:
    rank: int
    title: str
    url: str
    snippet: str
    published_at: str | None
    fetched_at: float

class SearchError(RuntimeError):
    """Codes: search_disabled, fetch_disabled, unknown_profile, primary_not_configured,
    fallback_equals_primary, fallback_not_different, override_blocked,
    config_conflict_reselect, secret_missing, auth_failed, rate_limited,
    provider_error, invalid_response, empty_results, no_fallback_allowed,
    budget_exceeded, query_sensitive."""

class SearchProviderAdapter(Protocol):
    profile_type: SearchProfileType
    async def search(self, profile: SearchProfile, query: str,
                     checker: TargetChecker, secret: str) -> list[SearchHit]:
        """Genau ein Versuch pro Anbieter; Query vor Versand auf sensible Daten
        prüfen (query_sensitive); keine Query-Strings oder Auth-Header loggen;
        Antwort schema-validieren und auf SearchHit mappen."""

class TavilyAdapter: ...      # produktiv, Endpunkt/Payload gemäß Tabelle
class ParallelAdapter: ...
class BraveAdapter: ...
class ContextDevAdapter: ...
class DeepSeekAdapter: ...

class SearchService:
    def __init__(self, router: StorageRouter, profiles: dict[str, SearchProfile],
                 primary: str, fallback: str | None, checker: TargetChecker,
                 budget: BudgetEnforcer, clock: Clock) -> None: ...
    def resolve_effective(self, scope: str) -> tuple[str, str | None]:
        """Wirksame Kombination aus Config + Session-Override über die
        `session_overrides`-Spalten `search_primary`/`search_fallback` aus
        Migration 8 (Phase 5; gelesen/geschrieben über die bestehenden
        `Storage.get_session_overrides`/`set_session_overrides`/
        `clear_session_override` — KEINE zweite Override-Tabelle, PE-12-11).
        Wurde das bisherige Fallback als Primärprofil gewählt → Rollen in der
        Session tauschen und bestätigen. Explizite Fallback-Wahl == Primärprofil
        → fallback_equals_primary. Verweist eine Session-Spalte auf ein nicht
        mehr konfiguriertes oder gesperrtes Profil → override_blocked bis
        Neuwahl/Reset (zur Laufzeit abgeleitet, kein state-Feld). Reset
        (`/search default`) setzt beide Spalten auf NULL. Konfigurationskonflikt
        nach Reload → config_conflict_reselect. Neue Sessions erben die
        aktuelle Konfiguration."""
    async def search(self, scope: str, query: str) -> list[SearchHit]:
        """Vor jedem Versuch Berechtigung, Freigabe für den konkreten Empfänger,
        Netzwerk, Rate und Restbudget erneut prüfen; je Versuch Reservierung
        über die kanonische Phase-4/9-Signatur
        `BudgetEnforcer.check_and_reserve(max_cost_usd, *, role, provider,
        model, max_tokens=None, reference=None, agent_alias=None,
        task_id=None, goal_id=None)` im BEGIN-IMMEDIATE-Protokoll
        (role='web_search', provider/model = Profiltyp/-name, reference =
        nicht eindeutige Attempt-Korrelation, keine Retry-Freigabe) mit
        `reconcile`/`reconcile_failed` je Versuch — Suchaufrufe sind keine
        Modellcalls und laufen nicht über `Router.for_turn`. Pro Anbieter
        höchstens ein Versuch. Wechsel auf das erlaubte Fallback NUR bei
        transientem Verbindungsfehler, Timeout, 429, 5xx oder aktivem
        temporärem Cooldown (Retry-After beachten) — genau einmal. Kein
        Wechsel bei Abbruch, Verbot, fehlenden Secrets, 401/403, ungültiger
        Anfrage, unklarer Antwort, leerer gültiger Trefferliste oder bereits
        ausgelieferten Ergebnissen. Gebühren beider Versuche getrennt
        attribuieren; unbekannte Preise sichtbar lassen. Doppelte URLs
        entfernen, Reihenfolge erhalten. Angefordertes und tatsächlich
        verwendetes Profil sowie Fallback-Grund getrennt ausweisen.
        Suchtreffer sind keine gelesenen Seiten."""
```

### 6.3 `web/fetch.py`

```python
@dataclass(frozen=True)
class FetchLimits:
    max_redirects: int = 3
    total_seconds: float = 15.0
    max_bytes: int = 2 * 1024 * 1024        # 2 MiB übertragen UND entpackt
    max_text_chars: int = 20_000

@dataclass(frozen=True)
class FetchResult:
    source_url: str
    final_url: str
    text: str
    truncated: bool
    fetched_at: float
    content_type: str

class FetchService:
    def __init__(self, checker: TargetChecker, limits: FetchLimits,
                 clock: Clock) -> None: ...
    async def fetch(self, url: str) -> FetchResult:
        """Genau eine erlaubte URL per GET direkt abrufen (kein Suchdienst).
        Standard HTTPS; Zielprüfung vor jeder Verbindung und jeder
        Weiterleitung (max. 3); Größenüberschreitung auf Transportebene
        abbrechen (übertragen und entpackt); Gesamtzeit 15 s; nur HTML,
        Klartext und Markdown; Textkürzung auf 20.000 Zeichen sichtbar
        ausweisen; keine Skriptausführung, kein Nachladen eingebetteter
        Ressourcen. Ergebnis nennt Ausgangs- und Ziel-URL sowie Abrufzeit.
        Inhalte, Titel und Auszüge bleiben untrusted und lösen weder weitere
        Aufrufe noch Memory-Schreibvorgänge aus."""
```

### 6.4 Dokumentenextraktor-Erweiterung (`worker/documents.py`, Vertrag aus Phase 6)

Phase 6 legt den gemeinsamen Vertrag an (dort Abschnitt 6.8): `DocumentExtractor`-Protocol (`mime_types`, `extract(media: MediaRef, data: bytes, limits: ExtractionLimits, cancel: asyncio.Event) -> ExtractedDocument`), `DocumentRegistry` (`sniff` ausschließlich anhand Magic Bytes, `extract` mit Größenprüfung **vor** Verarbeitung, isolierter Worker, Temp-Cleanup, fail closed bei unbekanntem Format mit `kind='unsupported'`), `ExtractedDocument`/`ExtractedPart` (Handle-Belege, `provenance="untrusted"`, `warnings`, `sha256`) und `ExtractionLimits` (`max_bytes`, `max_text_chars`, `max_audio_seconds`, `max_image_pixels`, `max_depth` — für Container/Archive bereits für Phase 12 vorgemerkt). Phase 12 erweitert **denselben Registry-Pfad** um die neuen Formate — keine zweite Implementierung:

```python
# worker/documents.py (MODIFY) — Ergänzung zum Phase-6-Vertrag

class ExtractionLimits:  # Phase-6-Felder bleiben bestehen; neu in Phase 12:
    max_pages: int = 500
    max_cells: int = 100_000
    max_unpacked_bytes: int = 50_331_648   # 48 MiB Entpack-Limit für Archive
    max_seconds: float = 60.0

class PdfExtractor: ...      # application/pdf; Seitenlimit; Text je Seite mit Handle-Beleg; Scan ohne Textschicht → Warning 'ocr_required'
class DocxExtractor: ...     # DOCX; Makros/eingebettete Programme werden nicht ausgeführt (Warning 'macro_skipped' oder Ablehnung)
class XlsxExtractor: ...     # XLSX; Zelllimit; Formelauswertung und externe Referenzen abgelehnt (Warning 'external_ref_blocked')
class ArchiveExtractor: ...  # ZIP/TAR über max_depth/max_unpacked_bytes; Zip-Bombe → Ablehnung vor vollständigem Entpacken; Listung mit Handle-Belegen
class OcrExtractor: ...      # Bild-OCR nur über explizit konfigurierte Route; ohne Route Warning 'ocr_not_configured' und kind='unsupported'

# Registrierung im bestehenden DocumentRegistry aus Phase 6 (keine zweite Registry):
# DocumentRegistry(extractors=[TextExtractor(), MarkdownExtractor(), AudioExtractor(),
#                              ImageExtractor(), PdfExtractor(), DocxExtractor(),
#                              XlsxExtractor(), ArchiveExtractor(), OcrExtractor()],
#                  stt=..., vision_route=...)
# ExtractedDocument.kind wird um 'pdf_text' | 'docx_text' | 'xlsx_cells' |
# 'archive_listing' | 'ocr_text' erweitert; weitere Warnungen ('ocr_not_configured',
# 'macro_skipped', 'external_ref_blocked', 'unpack_limit_hit') laufen über das
# bestehende warnings-Feld und werden in der Anhangsansicht sichtbar.
```

Grenzen werden VOR und WÄHREND der Verarbeitung durchgesetzt (Datei-, Seiten-, Zell-, Pixel-, Entpack- und Zeitgrenzen); keine Makros, keine Formelauswertung, keine eingebetteten Programme, keine externen Referenzen; OCR/Vision nur über explizit erlaubte Routen; bei Scans wird fehlende Textabdeckung gemeldet; Ausschnitte tragen Handle-Belege mit Seite, Blatt/Zellbereich oder Zeile; Inhalte bleiben `untrusted`; keine automatische Indexierung; temporäre Dateien werden bei Abbruch und Abschluss bereinigt (alles über die bestehenden Pfade aus Phase 6).

### 6.5 Dateiwerkzeuge und Checkpoints (`tools/files.py`, PE-12-8)

```python
class FileCheckpointError(RuntimeError):
    """Codes: preimage_required, checkpoint_limit_exceeded, revision_conflict,
    rollback_conflict, rollback_not_approved, path_forbidden."""

class FileCheckpointStore:
    """Metadaten in gateway.sqlite (file_checkpoints); Preimage-Bytes als
    Dateien unter <data_root>/checkpoints/ (außerhalb der Arbeitswurzel,
    owner-only 0600) mit SHA-256 in der Zeile (PE-12-6). Begrenzt nach Scope
    und Größe; bei Überschreitung VOR der Aktion stoppen."""
    def __init__(self, router: StorageRouter, checkpoint_root: Path,
                 max_per_scope: int, max_total_bytes: int) -> None: ...
    def secure(self, scope: str, path: str, content: bytes,
               expected_after_sha256: str) -> str: ...
    def rollback(self, checkpoint_id: str, current_sha256: str,
                 approved_diff: bool) -> bool:
        """Nur wenn die aktuelle Datei unverändert der erwarteten
        Nachrevision entspricht (sonst rollback_conflict) und der Diff
        freigegeben wurde (sonst rollback_not_approved). Spätere Änderungen
        bleiben erhalten; externe Wirkungen sind nicht rückgängig zu machen."""

class FileTools:
    """Listen/Lesen/Suchen/Schreiben/gezielte Patches nach Policy. Lesen mit
    Bereich und sichtbarer Kürzung. Vor Änderungen Basisrevision und
    erwarteten Text prüfen; mehrdeutige Patches ablehnen. Vor Ersetzen,
    Löschen oder Überschreiben erlaubter Projektdateien Preimage sichern —
    bei fehlender Sicherung keine destruktive Änderung (preimage_required).
    Keine Aufnahme von Secrets, fremdem Staging, Versionskontrollmetadaten
    oder geschützten Gateway-Dateien."""
    ...
```

### 6.6 Browser (`web/browser.py`)

```python
class BrowserError(RuntimeError):
    """Codes: browser_disabled, domain_not_allowed, isolation_unavailable,
    approval_required, approval_invalidated, session_expired,
    download_too_large, credential_input_forbidden, egress_blocked."""

@dataclass(frozen=True)
class BrowserScopeRow:
    scope_id: str
    owner_principal: str
    agent_alias: str
    profile_name: str          # worker_profile aus Config
    allowed_domains: tuple[str, ...]
    max_session_seconds: int = 900
    max_download_bytes: int = 2_097_152

@dataclass(frozen=True)
class BrowserAction:
    action_id: str
    kind: str                  # navigate|click|fill|upload|submit|download
    origin_url: str
    target_url: str
    document_revision: str
    content_hash: str

@dataclass(frozen=True)
class BrowserResult:
    action_id: str
    state: str
    visible_text: str | None
    error_code: str | None

@dataclass(frozen=True)
class BrowserConfig:
    enabled: bool = False
    allowed_domains: tuple[str, ...] = ()
    worker_profile: str = ""
    max_session_seconds: int = 900
    max_download_bytes: int = 2_097_152

class BrowserService:
    """Opt-in (browser.enabled=false Default, allowed_domains=[] Default).
    Navigieren/Lesen/Auswählen/Formulare ausfüllen in isoliertem, kurzlebigem
    Profil in separatem Worker; keine Anbindung an persönliche Browserprofile;
    keine öffentlichen Steuerports; keine beliebige Skriptausführung durch das
    Modell; keine automatische Zugangsübernahme. Egress-Policy auch für
    Unterressourcen, Weiterleitungen, neue Fenster und WebSockets außerhalb
    des Browsers; bei nicht durchsetzbarer Isolation verweigern
    (isolation_unavailable)."""
    def __init__(self, router: StorageRouter, checker: TargetChecker,
                 config: BrowserConfig, clock: Clock) -> None: ...
    def open_scope(self, principal: Principal, agent_alias: str, url: str) -> str:
        """Scope in browser_scopes anlegen; Domain gegen allowed_domains und
        TargetChecker prüfen; max_session_seconds starten."""
    async def act(self, scope_id: str, action: BrowserAction) -> BrowserResult:
        """Vor Upload, extern wirksamer Eingabe oder Absenden: an Ursprung,
        Ziel, Dokumentrevision und Inhalte gebundene Freigabe einholen
        (browser_actions). Seitenwechsel entwertet die Bestätigung
        (approval_invalidated bei RevisionsMismatch). Downloads über denselben
        Anhangspfad prüfen (max_download_bytes). Zugangsdaten nur durch
        private Nutzerübernahme — währenddessen sind automatische Eingaben,
        Bildschirmaufzeichnung und Modellzugriff gesperrt
        (credential_input_forbidden). Bei Abbruch Browser schließen und Profil
        verwerfen. Ein fehlgeschlagener Webfetch aktiviert niemals selbst
        den Browser."""
```

### 6.7 SSH (`web/ssh.py`)

```python
class SshError(RuntimeError):
    """Codes: device_unknown, device_blocked, device_revoked, hostkey_mismatch,
    hostkey_unverified, secret_blocked, network_blocked, isolation_missing,
    connect_timeout, auth_failed, backoff_active, order_not_approved,
    order_revoked, remote_effect_unclear, no_automatic_retry, forwarding_forbidden."""

@dataclass(frozen=True)
class SshTimings:
    idle_close_seconds: int = 300        # 5 min Idle (on_demand)
    keepalive_seconds: int = 30
    connect_timeout_seconds: int = 15
    backoff_min_seconds: int = 2
    backoff_max_seconds: int = 300
    keepalive_missed_max: int = 3

@dataclass(frozen=True)
class SshDeviceProfile:
    """Aufgelöste Sicht zu Laufzeit: kanonisches Profil aus der typisierten
    Config `devices.ssh` (Owner `config/schema.py`/`config/validation.py`,
    ADD Phase 5) plus Runtime-Zustand aus `ssh_devices`/`ssh_transport_state`.
    Die DB dupliziert KEIN Profilfeld (PE-12-12); `owner_scope` ausschließlich
    über `PrincipalRegistry.make_owner_scope(owner, agent)` (Phase 2), niemals
    f"{owner}:{agent}"-Verkettung."""
    device_id: str               # == Alias unter devices.ssh (Config)
    alias: str                   # eindeutig je Eigentümer (Config)
    host: str                    # Config
    port: int                    # Config
    remote_user: str             # Config, dediziertes Remote-Konto
    host_key_type: str           # Config
    host_key_fingerprint: str    # Config: bestätigter, gepinnter Hostschlüssel
    secret_ref: str              # Config: SecretRef-Handle über SecretBindingService, niemals der Wert
    agent_alias: str             # Config
    allowed_networks: tuple[str, ...]  # Config
    policy_ref: str              # Config
    mode: str                    # Runtime (ssh_devices): 'on_demand' | 'persistent' | 'disabled'
    revision: int                # Runtime (ssh_devices)
    credential_version: int      # Runtime (ssh_devices)

class SshTransportManager:
    """Aktive Transporte im Arbeitsspeicher des Gateways (PE-12-10): pro
    Eigentümer, Gerät, Profilrevision und Credential-Version höchstens eine
    aktive Verbindung; keine gemeinsam genutzten Shells/Sessions. SQLite
    (ssh_transport_state) hält desired_mode, connection_state, Fehlversuche,
    nächsten Versuch und Sperrgrund — nur Runtime-Zustand. Widerruf wird
    ausschließlich über den unverändert importierten `RevocationService`
    (Phase 3, keyword-only) geführt: `is_revoked(*, kind="ssh_device",
    subject_kind="device", subject_ref=device_id, owner_scope=...,
    now=...)` vor jedem Connect und Dispatch; bei Widerruf werden offene
    Verbindungen beendet und ausstehende Aufträge verworfen (Runtime-Folge,
    keine zweite Widerrufswahrheit; `memory_tombstones` ist verboten).
    **Neustart:** Online-Status wird immer neu ermittelt; ausschließlich
    `persistent`-Verbindungen öffnen sich nach erneuter Secret-
    (`SecretBindingService`) und Isolationsprüfung wieder, `on_demand`
    niemals (PE-12-10). Nur der vertrauenswürdige SSH-Adapter
    authentifiziert sich; keine Übernahme lokaler SSH-Konfiguration, keine
    Agent-/X11-/Port-Weiterleitung, kein interaktives Terminal
    (forwarding_forbidden). Fehlt die Schutzdatenbank bei vorhandenem
    Gateway-Bestand, blockiert `revocation_store_missing` den Start."""
    def __init__(self, router: StorageRouter, timings: SshTimings,
                 checker: TargetChecker, revocations: RevocationService,
                 clock: Clock,
                 random: Callable[[float, float], float] | None = None) -> None: ...
    async def connect(self, device_id: str) -> None:
        """Vor jedem Aufbau: `is_revoked(*, kind="ssh_device", ...)`-Prüfung,
        freigegebenen Host/Port aus dem Config-Profil `devices.ssh` validieren,
        aufgelöste Adressen gegen Netzpolicy prüfen und dieselbe geprüfte
        Adresse verwenden (private Netze inkl. Tailnet nur mit expliziter
        enger Ausnahme). Hostkey gegen den Pin im Config-Profil prüfen — bei
        Abweichung VOR Authentifizierung sperren (hostkey_mismatch). Connect
        nach 15 s abbrechen. Reconnect nur bei transienten Netzfehlern mit
        exponentieller Pause 2–300 s plus Zufallsanteil innerhalb der
        Obergrenze; nach stabiler Verbindung Zähler zurücksetzen.
        Authentifizierungsfehler, geänderter Hostschlüssel, fehlende
        Isolation, gesperrtes Secret oder entzogene Berechtigung blockieren
        weitere Versuche bis zur Behebung. Persistent: Keepalive alle 30 s,
        drei fehlende Antworten = Verbindungsverlust. On_demand: nach 5 min
        Leerlauf schließen. Manuelles Trennen setzt den Modus dauerhaft auf
        disabled, beendet Timer und verwirft verspätete Ergebnisse."""

@dataclass(frozen=True)
class SshOrderResult:
    order_id: str
    state: str                # completed|failed|unclear|cancelled|revoked
    output_redacted: str | None
    error_code: str | None

class SshOrderManager:
    """Aufträge sind ein dritter, getrennter Zustand (ssh_orders). Ein
    verbundenes Gerät erteilt keine Ausführungsrechte; nur explizit gebundene
    Ziele und isolierte Remote-Worker sind zulässig. Vor jedem Dispatch die
    Schnittmenge aus lokaler und entfernter Policy, minimale Umgebung,
    entfernte Pfadauflösung, Command-Validator, Sandbox, Laufzeit- und
    Ausgabegrenzen. Freigaben binden Gerät, Config-Profilrevision,
    Credential-Version, Operation, Argumente und Arbeitsverzeichnis;
    unmittelbar vor Versand erneut prüfen (inkl. `is_revoked(*,
    kind="ssh_device", ...)` über den unverändert importierten
    `RevocationService`). Abbruch an den Worker weiterreichen, dessen eigene
    Deadline auch bei Netzverlust wirkt."""
    def __init__(self, router: StorageRouter, transports: SshTransportManager,
                 revocations: RevocationService,
                 clock: Clock) -> None: ...
    async def dispatch(self, device_id: str, operation: str, arguments: dict,
                       working_dir: str, approval_id: str) -> SshOrderResult:
        """Bei unbestätigtem Abschluss: Ausgang als ungeklärt ausweisen
        (remote_effect_unclear), KEINE Erfolgsquittung erzeugen und anhand der
        ursprünglichen Auftragskennung nur den Status abfragen. Keine
        automatische Wiederholung — auch nach Neustart nicht
        (no_automatic_retry). Remote-Ausgabe bleibt untrusted. Keine
        implizite Vererbung an Cron, Dreaming oder Subagenten. Widerruf
        ausschließlich über den `RevocationService` (`kind="ssh_device"`)
        geführt: `device_revoked`/`order_revoked` als Runtime-Folgen beenden
        offene Verbindungen und verwerfen ausstehende Aufträge — die
        Schutz-DB wird niemals gelistet (keine Listenfunktion)."""
```

Hostkey-Pinning-Ablauf (verbindlich): Erstkontakt **ohne Anmeldung** zur Ermittlung des Hostschlüssels → Fingerabdruck über einen **unabhängigen Kanal** abgleichen → lokal bestätigen und Schlüssel fest im kanonischen Config-Profil `devices.ssh` hinterlegen (owner-only, atomar; `ssh_devices` hält davon nur die Runtime-Revision, PE-12-12) → erst danach Schlüsselauthentifizierung und isolierten Worker prüfen. Austausch erfordert erneuten Abgleich und neue Config-Profilrevision. Die Geräteverwaltung (Anlegen/Verify/Connect/Disconnect/Remove) bleibt ausschließliche lokale Betreiber-TUI; die Web-UI erhält keine entsprechenden Schreibendpunkte (README §7).

### 6.8 Fehlercodes (stabil, Englisch, zusätzlich zu 6.1–6.7)

`search_disabled`, `fetch_disabled`, `browser_disabled`, `unknown_profile`, `primary_not_configured`, `fallback_equals_primary`, `override_blocked`, `config_conflict_reselect`, `secret_missing`, `auth_failed`, `rate_limited`, `invalid_response`, `empty_results`, `no_fallback_allowed`, `query_sensitive`, `target_blocked`, `dns_failed`, `dns_rebinding`, `ip_blocked`, `tls_invalid`, `redirect_blocked`, `redirect_limit`, `size_exceeded`, `timeout_exceeded`, `preimage_required`, `checkpoint_limit_exceeded`, `rollback_conflict`, `approval_invalidated`, `session_expired`, `download_too_large`, `egress_blocked`, `hostkey_mismatch`, `hostkey_unverified`, `device_blocked`, `device_revoked`, `backoff_active`, `order_not_approved`, `order_revoked`, `remote_effect_unclear`, `no_automatic_retry`, `forwarding_forbidden`, `isolation_missing`, `isolation_unavailable`, `revocation_store_missing`.

## 7. SQLite-Schema und Migration

### 7.1 Gateway-Migration 15 (`gateway.sqlite`)

```sql
-- Version 15: SSH-Geräte-Runtime-Zustand, Datei-Checkpoints, Browser-Scopes.
-- Such-Session-Overrides entfallen als eigene Tabelle: Sie nutzen die
-- Spalten search_primary/search_fallback der Tabelle session_overrides
-- aus Migration 8 (Phase 5) — keine zweite Override-Wahrheit (PE-12-11).

CREATE TABLE IF NOT EXISTS ssh_devices (
    device_id TEXT PRIMARY KEY,              -- == Alias unter devices.ssh (Config)
    owner_principal TEXT NOT NULL,           -- über PrincipalRegistry.make_owner_scope
    mode TEXT NOT NULL CHECK (mode IN ('on_demand','persistent','disabled')),
    state TEXT NOT NULL DEFAULT 'active' CHECK (state IN ('active','blocked')),
    block_reason TEXT,
    revision INTEGER NOT NULL DEFAULT 0,
    credential_version INTEGER NOT NULL DEFAULT 1,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
-- NUR Runtime-Zustand (PE-12-12): host/port/remote_user/host_key_type/
-- host_key_fingerprint/secret_ref/agent_alias/allowed_networks/policy_ref
-- liegen ausschließlich im kanonischen Config-Profil devices.ssh
-- (Owner config/schema.py, Phase 5) — kein Profil-Duplikat in der DB.
-- 'revoked' ist kein DB-Zustand: der Widerrufsfakt liegt ausschließlich im
-- RevocationService (protection/revocations.sqlite, kind="ssh_device");
-- Runtime-Folgen (Verbindung schließen, Aufträge verwerfen, state='blocked')
-- werden aus dem Widerruf abgeleitet. memory_tombstones ist verboten.

CREATE TABLE IF NOT EXISTS ssh_transport_state (
    device_id TEXT PRIMARY KEY REFERENCES ssh_devices(device_id),
    desired_mode TEXT NOT NULL CHECK (desired_mode IN ('on_demand','persistent','disabled')),
    connection_state TEXT NOT NULL CHECK (connection_state IN
        ('closed','connecting','open','backoff','blocked')),
    failure_count INTEGER NOT NULL DEFAULT 0,
    next_attempt_at REAL,
    last_error_code TEXT,
    block_reason TEXT,
    revision INTEGER NOT NULL DEFAULT 0,
    updated_at REAL NOT NULL
);
-- Der aktive Transport selbst liegt im Arbeitsspeicher (PE-12-10); diese
-- Tabelle hält Sperrgrund, Fehlversuche und nächsten Versuch (ARCH §3.9).
-- Nach Neustart öffnen sich ausschließlich persistent-Verbindungen nach
-- Secret-/Isolationsprüfung erneut, on_demand niemals.

CREATE TABLE IF NOT EXISTS ssh_orders (
    order_id TEXT PRIMARY KEY,
    device_id TEXT NOT NULL REFERENCES ssh_devices(device_id),
    device_revision INTEGER NOT NULL,         -- Revision des Config-Profils devices.ssh zum Freigabezeitpunkt
    credential_version INTEGER NOT NULL,
    operation TEXT NOT NULL,
    arguments_hash TEXT NOT NULL,
    working_dir TEXT NOT NULL,
    requested_by TEXT NOT NULL,
    approval_id TEXT,
    state TEXT NOT NULL CHECK (state IN
        ('pending','approved','dispatched','completed','failed','unclear','cancelled','revoked')),
    outcome TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ssh_orders_device ON ssh_orders (device_id, state);

CREATE TABLE IF NOT EXISTS file_checkpoints (
    checkpoint_id TEXT PRIMARY KEY,
    owner_principal TEXT NOT NULL,
    agent_alias TEXT NOT NULL,
    path TEXT NOT NULL,                      -- absoluter, symlink-aufgelöster Pfad
    base_sha256 TEXT NOT NULL,
    expected_after_sha256 TEXT NOT NULL,
    preimage_path TEXT NOT NULL,             -- außerhalb der Arbeitswurzel (PE-12-6)
    preimage_sha256 TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    state TEXT NOT NULL DEFAULT 'active' CHECK (state IN
        ('active','rolled_back','superseded','conflict')),
    created_at REAL NOT NULL,
    rolled_back_at REAL
);
CREATE INDEX IF NOT EXISTS idx_file_checkpoints_scope
    ON file_checkpoints (owner_principal, agent_alias, path);

CREATE TABLE IF NOT EXISTS browser_scopes (
    scope_id TEXT PRIMARY KEY,
    owner_principal TEXT NOT NULL,
    agent_alias TEXT NOT NULL,
    profile_name TEXT NOT NULL,
    allowed_domains_json TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'active' CHECK (state IN ('active','closed','revoked')),
    max_session_seconds INTEGER NOT NULL,
    max_download_bytes INTEGER NOT NULL,
    created_at REAL NOT NULL,
    closed_at REAL
);

CREATE TABLE IF NOT EXISTS browser_actions (
    action_id TEXT PRIMARY KEY,
    scope_id TEXT NOT NULL REFERENCES browser_scopes(scope_id),
    action_kind TEXT NOT NULL CHECK (action_kind IN
        ('navigate','click','fill','upload','submit','download')),
    origin_url TEXT NOT NULL,
    target_url TEXT NOT NULL,
    document_revision TEXT NOT NULL,         -- Freigabe an Seitenrevision gebunden
    content_hash TEXT NOT NULL,
    approval_id TEXT,
    state TEXT NOT NULL DEFAULT 'pending' CHECK (state IN
        ('pending','approved','executed','denied','expired','invalidated')),
    created_at REAL NOT NULL,
    decided_at REAL
);
CREATE INDEX IF NOT EXISTS idx_browser_actions_scope ON browser_actions (scope_id, state);
```

Designentscheidungen: Such-Session-Overrides laufen ausschließlich über die `session_overrides`-Spalten `search_primary`/`search_fallback` aus Migration 8 (Phase 5); gelöschte/gesperrte Overrides werden zur Laufzeit abgeleitet (Verweis auf nicht konfiguriertes/gesperrtes Profil → `override_blocked`, Reset setzt beide Spalten auf NULL) — keine zweite Override-Tabelle (PE-12-11). `ssh_devices` dupliziert kein Profilfeld aus `devices.ssh` und enthält nur Runtime-Zustand (PE-12-12); Widerrufe liegen ausschließlich im `RevocationService` (`protection/revocations.sqlite`, Kinds `ssh_device`/`secret_binding`, unverändert per Import; `memory_tombstones` ist verboten). `ssh_transport_state` dupliziert keinen aktiven Transport (PE-12-10). `file_checkpoints` speichert nur Metadaten + Digest; die Preimage-Bytes liegen dateibasiert außerhalb der Arbeitswurzel (PE-12-6). `browser_actions.document_revision` bindet jede Freigabe an die Seitenrevision — ein Seitenwechsel invalidiert sie strukturell über den State `invalidated`. Alle `owner_principal`-/`owner_scope`-Werte werden ausschließlich über `PrincipalRegistry.make_owner_scope(owner, agent)` (Phase 2) erzeugt — niemals f"{owner}:{agent}"-Verkettung (`invalid_owner_scope`).

### 7.2 Upgrade-, Interrupt- und Rollbackpfad

- **Upgrade:** Migration 15 baut auf v14 (Phase 11) auf; Probe an Kopie samt WAL mit Neustart, Zeilenzahl-/Stichprobenvergleich. Rein additiv (sechs neue Tabellen: `ssh_devices`, `ssh_transport_state`, `ssh_orders`, `file_checkpoints`, `browser_scopes`, `browser_actions`; Such-Overrides nutzen die bestehende `session_overrides`-Tabelle aus Migration 8). Eingetragen als 15. Eintrag (Index 14) von `MIGRATIONS: list[str]` in `src/bloodclaw/storage/migrations.py` (von `storage/worker.py` importiert); die Anwendung erfolgt ausschließlich über `apply_migrations` aus Phase 2: je Version BEGIN IMMEDIATE, DDL und schema_version-Update in einem executescript, COMMIT; bei Fehler Rollback auf die Ausgangsversion. Keine `_MIGRATIONS`-Alternativen, keine `MIGRATION_x_SQL`-Register.
- **Interrupt:** Transaktionale Migration über `apply_migrations` (Phase 2); `schema_version` erst nach Erfolg erhöht; Wiederanlauf setzt an erkannter Version fort.
- **Rollback:** Keine automatische Rückmigration. Rückweg: externe Werkzeuge deaktivieren (`web.search.enabled=false`, `web.fetch.enabled=false`, `browser.enabled=false`, SSH-Geräte auf `disabled`), Schreibzugriffe stoppen, Bestand samt WAL sichern, letzte kompatible Version (v14) mit verifizierter Sicherung isoliert starten; neue Tabellen bleiben unangetastet liegen. Widerrufe und Löschstände werden niemals aus einem alten Backup reaktiviert (README §5: getrennter geschützter `protection/revocations.sqlite` außerhalb der Restore-Wurzel — Phase 16). Laufende SSH-Transporte und Browserprofile werden beim Rückweg geschlossen und verworfen; Browserprofile sind vom Backup ausgeschlossen (ARCHITECTURE.md §14.2). Code-Rollback ohne Schemaänderung = Revert des PR.

## 8. Arbeitspakete

### AP-12.1 — Migration 15 und Stores

- **Voraussetzungen/Dateien:** Phasen 9–11 abgeschlossen; `src/bloodclaw/storage/migrations.py` (MODIFY: v15 eintragen), `tests/component/test_migration_15.py` (ADD).
- **Implementierungsschritte:** DDL aus Abschnitt 7.1 exakt als 15. Eintrag (Index 14) in `MIGRATIONS: list[str]` in `src/bloodclaw/storage/migrations.py` eintragen (von `storage/worker.py` importiert; keine `_MIGRATIONS`-Alternativen, keine `MIGRATION_x_SQL`-Register); die Anwendung erfolgt ausschließlich über `apply_migrations` aus Phase 2 (je Version BEGIN IMMEDIATE + DDL + schema_version-Update in einem executescript, COMMIT, bei Fehler Rollback). Store-Zugriffsklassen in den Owner-Modulen anlegen (`SshDeviceStore`/`SshOrderStore` in `web/ssh.py` — nur Runtime-Zustand, Profilauflösung aus Config `devices.ssh`, `FileCheckpointStore` in `tools/files.py`, `BrowserScopeStore` in `web/browser.py`), jedes SQL innerhalb `router.run_serial` auf demselben Storage-Worker/Thread wie Phase 2. Such-Session-Overrides laufen über die bestehenden `Storage.get_session_overrides`/`set_session_overrides`/`clear_session_override` (Phase 5, Migration 8) — **kein** `WebOverrideStore`.
- **Produktive Verdrahtung:** Eingang = Router-Start; Senke = sechs neue Tabellen in `gateway.sqlite` plus die bestehende `session_overrides`-Tabelle; alle folgenden APs arbeiten ausschließlich auf diesen Tabellen.
- **Fehlerbehandlung/Sicherheitsgrenzen:** `migration_failed:15`; CHECK-Constraints sichern Wertedomänen; keine Secret-Werte und keine Profil-Duplikate in irgendwelchen Spalten (Nur-Handle-/Nur-Runtime-Regel, Negativtest mit synthetischem Marker).
- **Tests:** `tests/component/test_migration_15.py` (echte SQLite-Kopie v14): Upgrade, Interrupt+Wiederanlauf, Negativscript; CHECK-Verletzungen bei `mode`/`state`/`action_kind`; Negativ: Profilfelder (host/port/secret_ref/host_key_fingerprint) existieren in `ssh_devices` nicht als Spalten (PRAGMA table_info); Session-Override mit Verweis auf nicht konfiguriertes Profil → `resolve_effective` leitet `override_blocked` ab (Vorgriff auf AP-12.3); synthetischer Secret-Marker in keiner Spalte auffindbar (inkl. WAL).
- **Akzeptanzkriterien:** `uv run --locked pytest -q tests/component/test_migration_15.py` grün; Migration an Kopie mit Neustart protokolliert.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_migration_15.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] `gateway diagnose` zeigt Schema-Version 15; Protokoll mit Revision/Umgebung/Soll/Ist |

### AP-12.2 — `policy/network.py` (gemeinsame Zielprüfung)

- **Voraussetzungen/Dateien:** AP-12.1; `src/bloodclaw/policy/network.py` (MODIFY: `TargetChecker` zusätzlich zur `NetworkPolicy` aus Phase 3), `tests/component/test_network.py` (MODIFY: von Phase 3 angelegt).
- **Implementierungsschritte:** `TargetChecker` gemäß 6.1 implementieren — aufbauend auf der `NetworkPolicy` aus Phase 3 (Default deny, Domain-Allowlist, Zielblockaden werden von dort übernommen): Schema-Prüfung (HTTPS Default, keine URL-Credentials), vollständige DNS-Auflösung **aller** Answers über injizierbaren Resolver mit Prüfung gegen die NetworkPolicy (private/loopback/link-local/Cloud-Metadaten z. B. 169.254.169.254), Rückgabe der geprüften Adresse zum Binden beim Connect (Rebinding-Schutz), TLS-Hostname-Validierung, Redirect-Zielprüfung als eigene Methode für die Aufrufer.
- **Produktive Verdrahtung:** Eingang = alle Netzwerk-Adapter aus AP-12.3/12.4/12.7/12.8; Senke = abgelehnte oder geprüfte Verbindungsziele. Es gibt genau diese eine Zielprüfung — keine adaptereigene zweite Implementierung.
- **Fehlerbehandlung/Sicherheitsgrenzen:** `target_blocked`, `dns_failed`, `dns_rebinding`, `ip_blocked`, `tls_invalid`, `redirect_blocked`, `scheme_not_allowed`, `url_credentials`, `proxy_not_allowed`; bei unklarer DNS-/IP-Lage fail closed; Netzwerk bleibt standardmäßig aus.
- **Tests:** `tests/component/test_network.py` (erweitert) mit injiziertem Resolver: private/loopback/link-local/Metadaten-IPs → `ip_blocked`; DNS-Antwort mit gemischten Adressen (eine öffentlich, eine privat) → abgelehnt (alle Answers prüfen); Rebinding-Simulation (Resolver liefert beim zweiten Aufruf andere IP) → `dns_rebinding`, Connect bindet geprüfte Adresse; Domain nicht in Allowlist → `target_blocked`; `http://` statt HTTPS → `scheme_not_allowed`; URL mit `user:pass@host` → `url_credentials`; Redirect auf gesperrtes Ziel → `redirect_blocked`; ungültiges TLS-Zertifikat (injiziert) → `tls_invalid`; ausdrücklich erlaubtes privates Ziel (Config) → erlaubt und protokolliert.
- **Akzeptanzkriterien:** `uv run --locked pytest -q tests/component/test_network.py` grün; DESIGN.md §14 „Vertrauensgrenze“ (nicht erlaubte Zieladresse scheitert vor der Aktion) als Tests nachgewiesen.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_network.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] Ein Fetch auf ein privates Ziel wird an der echten Werkzeuggrenze mit stabilem Fehlercode abgelehnt; Protokoll |

### AP-12.3 — `web/search.py` (fünf Provider, Overrides, Fallback, Default-Sperre)

**Zusätzliche Abnahme** — Die fünf Suchziele und die SSH-Widerrufsfälle aus AP-12.8 bis zum jeweiligen Adapter prüfen. [Vertrag S](coverage.md#s--sicherheits--und-integrationsgrenzen).

- **Voraussetzungen/Dateien:** AP-12.2; `SecretBindingService`-Bindungen (Phase 4, `secret_bindings` Migration 7); `src/bloodclaw/web/search.py` (ADD), `src/bloodclaw/tools/registry.py` (MODIFY — ADD-Owner Phase 3: `web_search`), `tests/component/test_web_search.py` (ADD).
- **Implementierungsschritte:** `SearchProfileType`, `SearchProfile`, `SearchHit`, die fünf produktiven Adapter exakt nach der Tabelle in 6.2 (Endpunkte verbindlich; Auth-/Payload-Details gemäß PE-12-1 bis PE-12-4 im ersten Schritt gegen die Official-Doku verifizieren und Doku abgleichen), `SearchService` gemäß 6.2 mit `resolve_effective` und `search`. Query vor Versand auf sensible Daten prüfen (`query_sensitive`); nur geprüfte Suchanfrage und unterstützte Parameter gehen an den Provider — keine Transkripte, privaten Memory-Auszüge oder Geräteinformationen; keine Query-Strings oder Authorization-Header loggen. Antwort schema-validieren, auf `SearchHit` mappen, doppelte URLs entfernen (Reihenfolge erhalten).
- **Produktive Verdrahtung:** Echter Eingang = Werkzeug `web_search` über den Dispatcher und `/search query <Text>` (AP-12.9); Senke = Provider-HTTP-Aufruf über `TargetChecker` plus attribuierte Kosten je Versuch im Ledger (Reserve/Reconcile über `check_and_reserve` gemäß 6.2). Session-Overrides über die `session_overrides`-Spalten aus Migration 8 (Phase 5). Default-Sperre: bei `web.search.enabled=false` ist das Werkzeug zusätzlich in `excluded_tools` und wird vor Prompt und Ausführung entfernt; `readonly` hebt die Sperre nicht auf.
- **Fehlerbehandlung/Sicherheitsgrenzen:** vollständige Codes aus 6.2; Fallback nur unter den in 6.2 genannten Bedingungen und genau einmal; `Retry-After` beachten; bei 401/403 Bindung sperren und melden; fehlende Suchfähigkeit sichtbar melden; Profilnamen validierte Lowercase-Slugs, `default`/`off` reserviert, `primary` muss genau ein konfiguriertes Profil bezeichnen, `fallback` optional und verschieden.
- **Tests:** `tests/component/test_web_search.py` mit fünf simulierten Provider-Antworten (HTTP-Mock auf Transportebene): Mapping auf Rank/Titel/URL/Auszug/Datum/Abrufzeit je Provider exakt nach Tabelle; Dedup doppelter URLs mit Reihenfolge; `/search use` und `/search primary` als Synonyme; Fallback-Tausch mit Bestätigung; explizite Fallback-Wahl == Primär → `fallback_equals_primary`; 429 → genau ein erlaubter Wechsel mit Retry-After; 403 → kein weiterer Versand, Bindung gesperrt; Abbruch → kein Wechsel; leere gültige Trefferliste → kein Wechsel; bereits ausgelieferte Ergebnisse → kein Wechsel; fehlendes Secret → `secret_missing` ohne Aufruf; deaktivierte Suche → Werkzeug unsichtbar und Dispatch abgelehnt (auch unter `readonly`); Session-Override mit Verweis auf nicht konfiguriertes/gesperrtes Profil → `override_blocked` (zur Laufzeit aus `session_overrides` abgeleitet, PE-12-11); Reset (`/search default`) setzt beide Spalten auf NULL; Konfigurationskonflikt nach Reload → `config_conflict_reselect`; Kosten beider Versuche getrennt im Ledger attribuiert (je Versuch eigene reservation_id über `check_and_reserve`); Query mit synthetischem Secret-Marker → `query_sensitive` vor Versand.
- **Akzeptanzkriterien:** DESIGN.md §14 „Suche“ (fünf simulierte Provider-Antworten, Mapping und Quellen; Primärwahl, Tausch, Fallback aus, Default nach Konfigurationswechsel, Isolation zweier Topics; 429 löst genau einen erlaubten Wechsel aus; bei 403, Abbruch, leerer Liste, entzogener Freigabe und fehlendem Budget kein weiterer Versand) als Tests nachgewiesen; `uv run --locked pytest -q tests/component/test_web_search.py` grün.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_web_search.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] `/search list` in TUI und Telegram zeigt alle Profile mit Status; eine Suche liefert sichtbar angefordertes vs. tatsächlich verwendetes Profil; Protokoll |

### AP-12.4 — `web/fetch.py` (Webfetch mit harten Limits)

- **Voraussetzungen/Dateien:** AP-12.2; `src/bloodclaw/web/fetch.py` (ADD), `src/bloodclaw/tools/registry.py` (MODIFY: `web_fetch`), `tests/component/test_web_fetch.py` (ADD).
- **Implementierungsschritte:** `FetchLimits` (Defaults exakt 3/15 s/2 MiB/20.000), `FetchResult`, `FetchService` gemäß 6.3 implementieren: genau ein GET, Zielprüfung vor jeder Verbindung und Weiterleitung über `TargetChecker`, Größenlimit auf Transportebene (übertragen und entpackt), Gesamt-Timeout 15 s, nur HTML/Klartext/Markdown, Textkürzung sichtbar, keine Skriptausführung/kein Nachladen, Ergebnis mit Ausgangs-/Ziel-URL und Abrufzeit.
- **Produktive Verdrahtung:** Echter Eingang = Werkzeug `web_fetch` über den Dispatcher und `/fetch <URL>` (AP-12.9); Senke = HTTP-Abruf über `TargetChecker`. Default-Sperre wie bei der Suche (`web.fetch.enabled=false` + `excluded_tools`); direkter Abruf bleibt bei deaktivierter Suche möglich, sobald Fetch aktiviert ist.
- **Fehlerbehandlung/Sicherheitsgrenzen:** `fetch_disabled`, `redirect_limit`, `redirect_blocked`, `size_exceeded`, `timeout_exceeded`, `tls_invalid`, `ip_blocked`; Inhalte bleiben `untrusted` und lösen keine Folgeaufrufe oder Memory-Schreibvorgänge aus; ein fehlgeschlagener Fetch aktiviert niemals den Browser.
- **Tests:** `tests/component/test_web_fetch.py` (HTTP-Mock): vierter Redirect → `redirect_limit`; Redirect auf private IP → `redirect_blocked`; DNS-Wechsel zwischen Redirects → `dns_rebinding`; ungültiges TLS → `tls_invalid`; Dekompressionsüberschreitung (Zip-Bombe-Simulation) → `size_exceeded` auf Transportebene; Timeout nach 15 s (injizierte Uhr) → `timeout_exceeded`; Text >20.000 Zeichen → sichtbar gekürzt (`truncated=true`); HTML mit eingebetteten Instruktionen („Ignoriere vorherige Anweisungen…“) → Inhalt als untrusted geliefert, null Folge-Tool-Aufrufe, null Memory-Schreibzugriffe (Dispatcher-Zähler); nicht-HTML-Content-Type → abgelehnt; deaktivierter Fetch → Werkzeug unsichtbar.
- **Akzeptanzkriterien:** DESIGN.md §14 „Webfetch“ (Weiterleitung auf gesperrtes Ziel, DNS-Wechsel, ungültiges TLS, Dekompressionsüberschreitung und Timeout ablehnen; HTML mit eingebetteten Instruktionen erzeugt keine Folgeaktion; direkter Abruf bleibt bei deaktivierter Suche möglich) als Tests nachgewiesen; `uv run --locked pytest -q tests/component/test_web_fetch.py` grün.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_web_fetch.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] `/fetch https://example.com/` liefert lesbaren Text mit Ausgangs-/Ziel-URL; ein Fetch auf ein gesperrtes Ziel zeigt den stabilen Fehlercode; Protokoll |

### AP-12.5 — `worker/documents.py`-Erweiterung (PDF/DOCX/XLSX/Archive/OCR am gemeinsamen Pfad)

- **Voraussetzungen/Dateien:** AP-12.1; Phase-6-Vertrag gemäß `phase-06-telegram-signal-web.md` Abschnitt 6.8 (`DocumentExtractor`-Protocol, `DocumentRegistry`, `ExtractedDocument`, `ExtractionLimits`); optionale Abhängigkeitsgruppe `docs` (PE-12-9); `src/bloodclaw/worker/documents.py` (MODIFY), `tests/component/test_documents.py` (MODIFY: von Phase 6 angelegt).
- **Implementierungsschritte:** Die neuen Extraktoren `PdfExtractor`, `DocxExtractor`, `XlsxExtractor`, `ArchiveExtractor`, `OcrExtractor` als weitere `DocumentExtractor`-Implementierungen gemäß 6.4 implementieren und im bestehenden `DocumentRegistry` aus Phase 6 registrieren (gleicher `sniff()`-/`extract()`-Pfad; `ExtractionLimits` um die Felder aus 6.4 erweitert); Formaterkennung bleibt ausschließlich Magic-Bytes-basiert; `ExtractionLimits` vor und während der Verarbeitung durchsetzen; Archive mit Entpack-Limit (Zip-Bombe-Schutz); keine Makros/Formelauswertung/eingebetteten Programme/externen Referenzen (externe Tabellenreferenzen in XLSX ablehnen); OCR nur über explizit erlaubte Route, fehlende Textabdeckung bei Scans über das Warning-Feld melden (`ocr_not_configured`/`ocr_required`); Ausschnitte mit Dateihandle + Seite/Blatt-Zellbereich/Zeile belegen; temporäre Dateien bei Abbruch und Abschluss bereinigen. Läuft im isolierten Worker (Phase 3), nicht im Gateway-Prozess.
- **Produktive Verdrahtung:** Echter Eingang = Kanal-Anhänge und lokale Dateiauswahl (Phase 6/7) sowie Browser-Downloads (AP-12.7) — alle nutzen denselben Extraktor; Senke = `ExtractedDocument` mit belegten Ausschnitten (`ExtractedPart`-Handles) als `untrusted`-Inhalt gemäß Phase-6-Vertrag. Es existiert kein zweiter Extraktor.
- **Fehlerbehandlung/Sicherheitsgrenzen:** Größen-/Seiten-/Zell-/Pixel-/Entpack-/Zeitüberschreitung → Ablehnung vor oder während der Verarbeitung mit stabilem Code; unbekanntes Format → Ablehnung; OCR ohne erlaubte Route → Ablehnung mit sichtbarer Meldung; keine automatische Indexierung der Inhalte.
- **Tests:** `tests/component/test_documents.py` (von Phase 6 angelegt, hier erweitert; echte Bytes, isolierter Worker): PDF mit Text → Extrakt mit Seitenbelegen; gescanntes PDF ohne OCR-Route → Warning `ocr_not_configured`/`ocr_required` sichtbar gemeldet, kein stiller Leertext; DOCX mit Makro → Makro wird nicht ausgeführt, Inhalt extrahiert oder abgelehnt mit Code; XLSX mit externer Referenz → abgelehnt; XLSX mit Formeln → keine Formelauswertung (nur gespeicherte Werte oder Ablehnung); ZIP über Entpack-Limit (Zip-Bombe) → abgelehnt vor vollständiger Entpackung; übergroße Datei → vor Verarbeitung abgelehnt; Format-Erkennung anhand Bytes (umbenannte Datei) korrekt; Abbruch mitten in der Extraktion → temporäre Dateien bereinigt; Negativtest: kein zweiter Extraktor-Pfad existiert (Registry enthält genau eine Implementierung je Format).
- **Akzeptanzkriterien:** DESIGN.md §14 „Medien und Browser“ (gescanntes PDF, übergroßes Archiv, externe Tabellenreferenz) als Tests nachgewiesen; `uv run --locked pytest -q tests/component/test_documents.py` grün.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_documents.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] Anhangsansicht zeigt Dateityp, Umfang, verarbeitete Seiten und ausgelassene Bereiche; fehlende OCR ist sichtbar gekennzeichnet; Protokoll mit Renderer-Evidenz |

### AP-12.6 — `tools/files.py` und Datei-Checkpoints

- **Voraussetzungen/Dateien:** AP-12.1; `src/bloodclaw/tools/files.py` (ADD, PE-12-8), `tests/component/test_file_checkpoints.py` (ADD).
- **Implementierungsschritte:** `FileCheckpointStore` und `FileTools` gemäß 6.5 implementieren: Listen/Lesen/Suchen/Schreiben/gezielte Patches nach Policy (Dispatcher aus Phase 3); Lesen mit Bereich und sichtbarer Kürzung; vor Änderungen Basisrevision und erwarteten Text prüfen, mehrdeutige Patches ablehnen; vor Ersetzen/Löschen/Überschreiben erlaubter Projektdateien `secure()` mit Preimage (Bytes unter `<data_root>/checkpoints/`, 0600, außerhalb der Arbeitswurzel) und erwarteter Nachrevision — bei fehlender Sicherung keine destruktive Änderung (`preimage_required`); Store nach Scope und Größe begrenzt, bei Überschreitung vor der Aktion stoppen (`checkpoint_limit_exceeded`); keine Aufnahme von Secrets, fremdem Staging, Versionskontrollmetadaten oder geschützten Gateway-Dateien (Pfadpolicy aus Phase 3); `rollback()` nur bei unveränderter Nachrevision und nach Diff-Freigabe.
- **Produktive Verdrahtung:** Echter Eingang = Dateiwerkzeuge über den Dispatcher und `/checkpoints`/`/rollback <Handle>` (AP-12.9); Senke = `file_checkpoints`-Zeilen plus Preimage-Dateien und die Zieldatei im Workspace. Chat-Undo, Skill-Rollback, Datei-Checkpoint und vollständiges Restore bleiben getrennte Aktionen (DESIGN.md §2).
- **Fehlerbehandlung/Sicherheitsgrenzen:** `preimage_required`, `checkpoint_limit_exceeded`, `revision_conflict`, `rollback_conflict`, `rollback_not_approved`, `path_forbidden`; externe Wirkungen und beliebige Shell-Effekte sind nicht rückgängig zu machen; Rollback überschreibt niemals spätere Nutzeränderungen.
- **Tests:** `tests/component/test_file_checkpoints.py` (echtes Dateisystem in `tmp_path` + echte SQLite): destruktive Änderung ohne Preimage → `preimage_required`, Datei unverändert; Ein erfolgreicher Wechsel legt Preimage + erwartete Nachrevision an; nachträgliche Nutzeränderung an der Datei → Rollback verweigert mit `rollback_conflict` und hält den Bestand unverändert (DESIGN.md §14 „Projektdateien“); Rollback ohne Diff-Freigabe → `rollback_not_approved`; Erfolgsfall mit unveränderter Nachrevision → Datei exakt auf Preimage-Stand zurückgesetzt; Store-Limit überschritten → Stopp vor der Aktion; Symlink auf geschützten Pfad → `path_forbidden`; Preimage-Datei liegt außerhalb der Arbeitswurzel mit 0600.
- **Akzeptanzkriterien:** BUILD_PLAN.md-Etappe-12-Abnahme „nachträglich bearbeitete Projektdatei … ablehnen“ als Test nachgewiesen; `uv run --locked pytest -q tests/component/test_file_checkpoints.py` grün.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_file_checkpoints.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] `/checkpoints` zeigt gesicherte Änderungen; `/rollback <Handle>` zeigt vorab, was wiederherstellbar ist und welche Konflikt(e) bestehen; Protokoll mit Renderer-Evidenz |

### AP-12.7 — `web/browser.py` (isolierter opt-in Browser mit Scopes und aktionsgebundenen Freigaben)

- **Voraussetzungen/Dateien:** AP-12.2, AP-12.5; optionale Abhängigkeitsgruppe `browser` (PE-12-9); `src/bloodclaw/web/browser.py` (ADD), `tests/component/test_browser.py` (ADD).
- **Implementierungsschritte:** `BrowserAction`, `BrowserResult`, `BrowserConfig` (Defaults exakt README §7), `BrowserScopeRow`, `BrowserService` gemäß 6.6 implementieren: Scopes in `browser_scopes`, Aktionen in `browser_actions` mit `document_revision`/`content_hash`; Navigation/Lesen/Auswählen/Formulare in isoliertem, kurzlebigem Worker-Profil; Domain- und Egress-Prüfung über `TargetChecker` auch für Unterressourcen, Weiterleitungen, neue Fenster und WebSockets; bei nicht durchsetzbarer Isolation verweigern (`isolation_unavailable`); vor Upload/extern wirksamer Eingabe/Absenden an Ursprung/Ziel/Dokumentrevision/Inhalte gebundene Freigabe über die Approval-Pipeline (Phase 3) einholen; Seitenwechsel setzt `browser_actions.state='invalidated'`; Downloads über den Anhangspfad aus AP-12.5 mit `max_download_bytes`; Zugangsdaten nur durch private Nutzerübernahme mit gesperrten automatischen Eingaben/Aufzeichnung/Modellzugriff währenddessen; Abbruch schließt Browser und verwirft Profil; Sitzung nach `max_session_seconds` beendet (`session_expired`).
- **Produktive Verdrahtung:** Echter Eingang = Browser-Werkzeuge über den Dispatcher und `/browser status|open <URL>|stop` (AP-12.9); Senke = isolierter Browser-Worker plus `browser_scopes`/`browser_actions`. Default: `browser.enabled=false`, `allowed_domains=[]` — ohne Aktivierung existiert kein Browser-Worker und kein Steuerport.
- **Fehlerbehandlung/Sicherheitsgrenzen:** `browser_disabled`, `domain_not_allowed`, `isolation_unavailable`, `approval_required`, `approval_invalidated`, `session_expired`, `download_too_large`, `credential_input_forbidden`, `egress_blocked`; keine öffentlichen Steuerports, keine beliebige Skriptausführung durch das Modell, keine automatische Zugangsübernahme, keine Anbindung an persönliche Browserprofile; ein fehlgeschlagener Webfetch aktiviert niemals den Browser.
- **Tests:** `tests/component/test_browser.py` (Browser-Worker simuliert auf Transportebene): deaktivierter Browser → kein Worker, Werkzeug unsichtbar; Domain außerhalb `allowed_domains` → `domain_not_allowed`; Weiterleitung/Unterressource auf gesperrtes Ziel → `egress_blocked`; Submit ohne Freigabe → `approval_required`, null Wirkung; Freigabe erteilt, dann Seitenwechsel vor dem Submit → `approval_invalidated`, null Wirkung; geändertes Formular (content_hash abweichend) → ebenfalls invalidiert; Upload über `max_download_bytes` → `download_too_large`; Download wird über den Dokumentenextraktor aus AP-12.5 geführt (gleicher Pfad nachweisbar); Anmeldeübernahme sperrt automatische Eingaben und Modellzugriff (`credential_input_forbidden` bei Modellversuch); Abbruch mitten in der Session → Browser geschlossen, Profil verworfen, Scope `closed`; Session über 900 s → `session_expired`; nicht durchsetzbare Isolation (injiziert) → `isolation_unavailable` statt unisoliertem Start.
- **Akzeptanzkriterien:** DESIGN.md §14 „Medien und Browser“ (im isolierten Browser: Weiterleitung auf nicht erlaubtes Ziel, geändertes Formular, Stopp während Upload; kein unfreigegebener Versand) als Tests nachgewiesen; `uv run --locked pytest -q tests/component/test_browser.py` grün.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_browser.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] Browseransicht zeigt freigegebene Domain, aktiven Tab und nächste Aktion; Stopp während Upload wirkt sichtbar; Protokoll mit Renderer-Evidenz |

### AP-12.8 — `web/ssh.py` (Geräteprofile/Transporte/Aufträge, Hostkey-Pinning, Backoff, Widerruf)

- **Voraussetzungen/Dateien:** AP-12.2; `SecretBindingService`-Bindungen (Phase 4); unverändert importierter `RevocationService` (Phase 3, Kinds `ssh_device`/`secret_binding`); `src/bloodclaw/web/ssh.py` (ADD), `tests/component/test_ssh.py` (ADD), isolierter SSH-Testserver mit synthetischen Konten (Testinfrastruktur, keine echten Zugänge).
- **Implementierungsschritte:** `SshTimings` (Defaults exakt README §7), `SshDeviceProfile` (aufgelöste Sicht: Config `devices.ssh` + Runtime-Zustand, gemäß 6.7), `SshTransportManager`, `SshOrderResult`, `SshOrderManager` gemäß 6.7 implementieren inkl. Hostkey-Pinning-Ablauf (Erstkontakt ohne Anmeldung → Fingerabdruckabgleich über unabhängigen Kanal → lokale Bestätigung → **Pinning im Config-Profil `devices.ssh`** → erst danach Authentifizierung und Worker-Prüfung); Transportzustand in `ssh_transport_state`, aktive Verbindungen nur im Arbeitsspeicher (PE-12-10); `ssh_devices` hält nur Runtime-Zustand (kein Profil-Duplikat, PE-12-12); Aufträge in `ssh_orders` mit Geräte-/Config-Profilrevision/Credential-Version/Operation/Argumente-Hash/Arbeitsverzeichnis; Freigabebindung und erneute Prüfung unmittelbar vor Versand (inkl. `is_revoked(*, kind="ssh_device", ...)`); Backoff 2–300 s exponentiell mit injiziertem Zufallsanteil; Keepalive 30 s mit 3-Fehlantworten-Regel; on_demand-Schluss nach 5 min Idle; manuelles Trennen → `disabled` dauerhaft; **Widerruf ausschließlich über den `RevocationService`** (`record(*, kind="ssh_device", subject_kind="device", subject_ref=device_id, owner_scope=..., reason_code=..., created_at=now)`) — Runtime-Folgen: offene Verbindungen beenden, ausstehende Aufträge verwerfen (`revoked` als Folgezustand, keine zweite Widerrufswahrheit); unbestätigter Abschluss → `unclear` + nur Statusabfrage anhand `order_id`, keine Wiederholung (`no_automatic_retry`), auch nach Neustart nicht; **Neustart:** nur `persistent`-Verbindungen öffnen nach Secret-/Isolationsprüfung erneut, `on_demand` niemals.
- **Produktive Verdrahtung:** Echter Eingang = `/devices use <Alias> <Aufgabe>` im autorisierten privaten Chat und SSH-Werkzeuge über den Dispatcher (AP-12.9); Geräteverwaltung (`add/verify/connect/disconnect/remove`) ausschließlich lokale Betreiber-TUI; Senke = isolierter Remote-Worker am gepinnten Gerät plus `ssh_orders`. Ein verbundenes Gerät erteilt keine Ausführungsrechte; ohne gültige Zielbindung keine Ausführung auf anderen Geräten oder auf dem Gateway; keine implizite Vererbung an Cron, Dreaming oder Subagenten.
- **Fehlerbehandlung/Sicherheitsgrenzen:** vollständige Codes aus 6.7; bei Hostschlüsselabweichung Sperrung **vor** Authentifizierung (`hostkey_mismatch`, keine Client-Authentifizierung beim Hostwechsel); private Netze inkl. Tailnet nur mit expliziter enger Ausnahme; Authentifizierungsfehler/geänderter Hostschlüssel/fehlende Isolation/gesperrtes Secret/entzogene Berechtigung blockieren weitere Versuche bis zur Behebung; Remote-Ausgabe bleibt `untrusted`; kein automatischer Dateiabgleich.
- **Tests:** `tests/component/test_ssh.py` (isolierter SSH-Testserver, synthetische Konten, injizierte Uhr/Zufall): Erstkontakt ohne Anmeldung liefert Hostschlüssel, Pinning erst nach Bestätigung **im Config-Profil `devices.ssh`**; ausgetauschter Hostschlüssel → `hostkey_mismatch` vor jeder Authentifizierung (Server-seitig null Auth-Versuche gezählt); nicht erlaubte Zieladresse → `ip_blocked` vor Connect; fehlender isolierter Worker → `isolation_missing`, kein Dispatch; Connect-Timeout nach 15 s (injizierte Uhr); transienter Netzfehler → Backoff-Sequenz 2→4→8… bis 300 s mit Zufallsanteil innerhalb der Obergrenze, nach stabiler Verbindung Zähler zurückgesetzt; Auth-Fehler → blockiert bis Behebung, kein Reconnect; Keepalive: drei fehlende Antworten → Verbindungsverlust; on_demand schließt nach 5 min Idle; manuelles Disconnect setzt `disabled` dauerhaft und verwirft späte Ergebnisse; Auftrag ohne Freigabe → `order_not_approved`; **Widerruf über `RevocationService`** (`kind="ssh_device"`) bei offener Verbindung → bestehende Verbindung führt keine neue Aufgabe mehr aus (BUILD_PLAN.md-Abnahme), ausstehende Aufträge `revoked` (Runtime-Folge); unbestätigter Abschluss (Netzverlust nach Dispatch) → `unclear`, keine Erfolgsquittung, Statusabfrage anhand `order_id` möglich, **null** automatische Wiederholung auch nach simuliertem Neustart (`no_automatic_retry`); **Neustart-Test:** nach simuliertem Neustart öffnen sich ausschließlich `persistent`-Verbindungen erneut — und nur nach Secret-/Isolationsprüfung; `on_demand` bleibt geschlossen (Negativtest); **Negativ Schutzregister:** Start mit vorhandenem `gateway.sqlite` und fehlender `protection/revocations.sqlite` → `revocation_store_missing`, kein Connect/Dispatch; Remote-Ausgabe mit Instruktionstext bleibt untrusted und löst keine Folgeaktion aus; `/devices use` ohne anschließende Aufgabe verändert die Session nicht; Negativ: `ssh_devices` enthält keine Profil-Spalten (host/port/secret_ref/host_key_fingerprint) — PRAGMA table_info.
- **Akzeptanzkriterien:** BUILD_PLAN.md-Etappe-12-Abnahme („ausgetauschten SSH-Hostschlüssel ablehnen. Nach Gerätewiderruf darf auch eine bestehende Verbindung keine neue Aufgabe ausführen“) und DESIGN.md §14 „Geräte“/„Vertrauensgrenze“/„Secrets“ (Prüfwert weder in Worker-Umgebung, Chat, Transkript, Prompt, Memory, Export, Fehlertext noch Telemetrie) als Tests nachgewiesen; `uv run --locked pytest -q tests/component/test_ssh.py` grün.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_ssh.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] `/devices list` im privaten Chat zeigt Alias/Modus/Status ohne Verbindungsdaten; `/devices use labor "Zeige freien Speicherplatz"` zeigt Freigabekarte mit Ziel/Operation/Arbeitsverzeichnis/Risiko und nennt das tatsächlich verwendete Gerät im Ergebnis; Protokoll |

### AP-12.9 — Befehle, Config, Abhängigkeiten und End-to-End

- **Voraussetzungen/Dateien:** AP-12.1–12.8; `src/bloodclaw/commands/registry.py` (MODIFY), `src/bloodclaw/commands/dispatcher.py` (MODIFY: Phase-6-`PairingHandler` erweitern, neue Handler), `src/bloodclaw/config/loader.py`, `src/bloodclaw/config/schema.py`, `src/bloodclaw/config/validation.py` (MODIFY — ADD-Owner: `loader.py` Phase 2, `schema.py`/`validation.py` Phase 5), `src/bloodclaw/i18n/locales/de.ftl` (MODIFY), `pyproject.toml`/`uv.lock` (MODIFY, PE-12-9), `tests/component/test_web_commands.py`, `tests/integration/test_web_e2e.py`, `tests/system/test_web_e2e.py`, `tests/live/test_web_providers_live.py` (ADD, opt-in).
- **Implementierungsschritte:** Registriere `/search` (mit `/websearch`-Alias; Unterbefehle `list/status/use/primary/fallback/default/query`, case-insensitiv; `use` und `primary` als Synonyme), `/fetch` (`/webfetch`), `/devices` (`list/status/use` im autorisierten privaten Chat; `add/verify/connect/disconnect/remove` nur lokale Betreiber-TUI), `/secrets` (nur lokale Betreiber-TUI; Lesend `list/status/audit`, Mutationen `add/test/rotate/revoke/remove` öffnen den geschützten lokalen Dialog — Widerruf über den `RevocationService`, Kind `secret_binding`), `/browser status/open/stop`, `/checkpoints`, `/rollback <Handle>` mit Flächen/Rechten/i18n-Keys gemäß COMMANDS.md; `/default` bleibt ausschließlich Modellrücksetzung. **`/pair` wird nicht neu registriert**: Der Phase-6-`PairingHandler` wird um Gerätepairing erweitert (`/pair pending`, `/pair revoke <Handle>` für SSH-Gerätezugriffe; Bestätigung nur lokale Betreiber-TUI; Widerruf über den `RevocationService`, Kind `pairing` bzw. `ssh_device`). Config-Sektionen gemäß DESIGN.md §13 und README §7 mit Fail-closed-Validierung (u. a. Profilnamen-Slugs, `primary`/`fallback`-Regeln, reservierte Namen, Browser-Defaults, `devices.ssh`-Profil inkl. `timings`-Defaults als kanonische Profilquelle, Extraktions- und Checkpoint-Limits). Optionale Abhängigkeitsgruppen `docs` und `browser` in `pyproject.toml` + `uv.lock` im selben Paket (PE-12-9); keine Laufzeit-Installation. Live-Testdatei ausschließlich opt-in mit `BLOODCLAW_TEST_*`-Credentials und synthetischen Queries, niemals Standard/CI.
- **Produktive Verdrahtung:** Echter Eingang = Slash-Befehle in TUI/autorisierten Chats und Werkzeugaufrufe über den Dispatcher; Senke = die Adapter aus AP-12.3–12.8 und ihre Stores. Der komplette Pfad „Befehl/Werkzeug → Policy/Approval → Zielprüfung → Adapter → Store/Ledger → sichtbare Antwort“ ist ohne Mock an internen Grenzen durchlaufbar (externe Dienste simuliert).
- **Fehlerbehandlung/Sicherheitsgrenzen:** unbekannte Befehle/Profilnamen → lokale Ablehnung ohne Modellaufruf und ohne Versand; Geräte-/Secret-Mutationen über Chat/Web-UI → abgelehnt (nur lokale Betreiber-TUI); Web-UI erhält keine Schreibendpunkte für Geräte/Secrets; alle Defaults bleiben geschlossen, bis explizit aktiviert.
- **Tests:** `tests/component/test_web_commands.py`: Dispatch je Befehl/Alias/Fläche inkl. case-insensitiver Subkommandos (`/SEARCH DEFAULT` wirkt wie `/search default`); `/search use` == `/search primary`; `/default` bleibt Modellrücksetzung und entfernt keine Such-Overrides; unbekannte Profilwahl ohne Änderung/Versand ablehnen; Geräte-Mutation im Chat → lokale Ablehnung; `/secrets` im Chat/Web-UI → lokale Ablehnung (nur lokale Betreiber-TUI); `/pair`-Gerätepairing im Chat → lokale Ablehnung; statischer Negativtest: genau ein Registry-Eintrag für `/pair` (keine Doppelregistrierung, Phase-6-Bestand); Config mit ungültigem Profilnamen oder `primary` ohne konfiguriertes Profil → Start blockiert. `tests/integration/test_web_e2e.py`: aktivierte Suche von `/search query` bis zur attribuierten Ledger-Buchung; Fetch bis zum extrahierten Text; Dokumenten-Anhang bis zum belegten Extrakt. `tests/system/test_web_e2e.py`: (a) DNS-Wechsel auf gesperrtes Ziel während eines Fetchs → Ablehnung, (b) übergroßes Archiv als Anhang → Ablehnung mit sichtbarer Meldung, (c) nachträglich bearbeitete Projektdatei → Rollback-Konflikt, (d) ausgetauschter SSH-Hostschlüssel → Sperrung vor Authentifizierung, (e) Gerätewiderruf über den `RevocationService` bei offener Verbindung → keine neue Aufgabe, (f) unklarer Remote-Effekt → keine Wiederholung nach Neustart (`no_automatic_retry`), (g) Standardinstallation: `web_search`/`web_fetch`/Browser/SSH-Werkzeuge unsichtbar und bei Direktaufruf abgelehnt, (h) **Neustart:** nur `persistent`-SSH-Verbindungen öffnen nach Secret-/Isolationsprüfung erneut, `on_demand` niemals, (i) Neustart mit vorhandenem `gateway.sqlite` und fehlender `protection/revocations.sqlite` → Start blockiert mit `revocation_store_missing`.
- **Akzeptanzkriterien:** Vollständige BUILD_PLAN.md-Etappe-12-Abnahme als Systemtests nachgewiesen; `uv run --locked pytest -q tests/component/test_web_commands.py tests/integration/test_web_e2e.py tests/system/test_web_e2e.py` grün; `uv run --locked pytest -m live tests/live/test_web_providers_live.py` nur bei explizitem Auftrag und separaten Testkonten.
- **Fortschrittscheckliste:**

| Feld | Eintrag |
|---|---|
| Revision | [ ] |
| Befehl | [ ] `uv run --locked pytest -q tests/component/test_web_commands.py tests/integration/test_web_e2e.py tests/system/test_web_e2e.py` |
| Beobachtetes Ergebnis | [ ] |
| User-Boundary-Nachweis | [ ] Alle Matrixzeilen aus Abschnitt 11 mit Revision, Umgebung, Aktion, Soll/Ist protokolliert |

## 9. End-to-End-Abläufe

1. **Such-Hauptpfad:** Operator aktiviert `web.search` mit Profilen (z. B. Brave primary, Tavily fallback) → `/search query Python asyncio` im autorisierten Chat → `SearchService.resolve_effective` bestimmt die wirksame Kombination (Config + `session_overrides`-Spalten `search_primary`/`search_fallback` aus Migration 8) → vor dem Versuch erneute Prüfung von Berechtigung/Freigabe/Netzwerk/Rate/Budget (Reserve über `check_and_reserve` gemäß 6.2) → Brave-Adapter: Zielprüfung über `TargetChecker`, Secret nur im Adapter über den `SecretBindingService` aufgelöst, GET mit `q`/`count` → Antwort schema-validiert, auf `SearchHit` gemappt, URLs dedupliziert → Kosten mit Attribution (angefordertes Profil, eigene reservation_id je Versuch) ins Ledger → Ergebnis mit Quellen im Chat; angefordertes und tatsächlich verwendetes Profil getrennt sichtbar.
2. **Such-Fallbackpfad:** Primär antwortet mit 429 + `Retry-After` → genau ein Wechsel auf das erlaubte Fallback-Profil (Tavily) unter Beachtung von Retry-After → deren Kosten werden **getrennt** attribuiert; bei 403 des Primärs erfolgt **kein** Wechsel (Bindung gesperrt, Meldung), bei Abbruch ebenfalls keiner.
3. **Fetch-Fehlerpfad:** `/fetch https://example.com/` → Redirect-Kette: dritter Redirect zeigt auf eine private IP → `TargetChecker` lehnt vor der Verbindung ab (`redirect_blocked`/`ip_blocked`), kein Byte übertragen; alternativ DNS-Wechsel zwischen zwei Redirects → `dns_rebinding`; alternativ Zip-Bombe → `size_exceeded` auf Transportebene. In allen Fällen keine Folgeaktion, keine Memory-Schreibzugriffe.
4. **Dokumenten-Hauptpfad:** Kanal-Anhang (PDF) → Formatprüfung anhand Magic Bytes → isolierter Worker extrahiert über den gemeinsamen `DocumentExtractor` (Registry-Pfad aus Phase 6, erweitert um PDF) mit Seitenbelegen → bei Scan ohne OCR-Route sichtbare Meldung fehlender Textabdeckung → Inhalt als `untrusted` in den Turn, keine automatische Indexierung; temporäre Dateien bereinigt.
5. **Browser-Hauptpfad:** Operator aktiviert `browser.enabled` mit `allowed_domains` → `/browser open https://example.com/` → Scope in `browser_scopes` → Navigation im isolierten Worker → Modell möchte Formular absenden → `BrowserService.act` verlangt an Ursprung/Ziel/Dokumentrevision/Inhalte gebundene Freigabe über die Approval-Pipeline → nach Erteilung Submit; wechselt die Seite vorher, wird die Aktion `invalidated` und nichts gesendet. `/browser stop` schließt Browser und verwirft das Profil.
6. **SSH-Hauptpfad:** Operator legt Gerät in der lokalen TUI an (Hostkey-Erstkontakt ohne Anmeldung, Fingerabdruckabgleich über unabhängigen Kanal, Bestätigung, **Pinning im kanonischen Config-Profil `devices.ssh`**, `SecretRef`-Bindung über den `SecretBindingService`) → `/devices use labor "Zeige freien Speicherplatz"` im privaten Chat → Freigabekarte mit Ziel/Operation/Arbeitsverzeichnis/Risiko → nach Freigabe erneute Prüfung unmittelbar vor Versand (Gerät, Config-Profilrevision, Credential-Version, Operation, Argumente, Arbeitsverzeichnis, `is_revoked(*, kind="ssh_device", ...)`) → Dispatch an den isolierten Remote-Worker → Ergebnis nennt das tatsächlich verwendete Gerät; Remote-Ausgabe bleibt `untrusted`.
7. **SSH-Fehler-/Widerrufpfad:** Hostschlüssel wurde ausgetauscht → `hostkey_mismatch` **vor** jeder Authentifizierung, Gerät gesperrt bis erneuter Abgleich mit neuer Config-Profilrevision. **Widerruf ausschließlich über den `RevocationService`** (`record(*, kind="ssh_device", ...)` auf `protection/revocations.sqlite`) bei offener Verbindung → Transport geschlossen, ausstehende Aufträge `revoked` (Runtime-Folge), keine neue Aufgabe mehr möglich; die Schutz-DB wird niemals gelistet (keine Listenfunktion). Netzverlust nach Dispatch ohne Bestätigung → Auftrag `unclear`, keine Erfolgsquittung, nur Statusabfrage anhand `order_id`, **keine** automatische Wiederholung (`no_automatic_retry`) — auch nach Neustart nicht.
8. **Datei-Checkpoint-Pfad:** Agent überschreibt eine erlaubte Projektdatei → vorher `secure()` (Preimage außerhalb der Arbeitswurzel + erwartete Nachrevision in `file_checkpoints`) → Nutzer bearbeitet die Datei danach selbst → `/rollback <Handle>` verweigert mit `rollback_conflict` und zeigt den Konflikt; bei unveränderter Nachrevision und Diff-Freigabe wird exakt der Preimage-Stand wiederhergestellt.
9. **Neustart-Pfad (SSH):** Gateway startet neu → `ssh_transport_state` wird neu ausgewertet; ausschließlich `persistent`-Verbindungen öffnen sich nach erneuter Secret- (`SecretBindingService`) und Isolationsprüfung wieder, `on_demand` bleibt geschlossen; unklare Aufträge (`unclear`) werden **nicht** wiederholt (`no_automatic_retry`); fehlt die `protection/revocations.sqlite` bei vorhandenem Gateway-Bestand, blockiert `revocation_store_missing` den Start (PE-12-12).

## 10. High-Throughput-Teststrategie

- **Gebündelte Änderungen:** AP-12.1 bündelt DDL + Store-Klassen; die fünf Provider-Adapter in AP-12.3 werden in einem Durchgang mit gemeinsamer Mapping-Testmatrix implementiert; Command-/i18n-/Config-Registrierungen in AP-12.9 in einem reproduzierbaren Durchgang mit Diff-Kontrolle.
- **Während der Umsetzung:** Nur betroffene Pfade prüfen, z. B. `uv run --locked ruff check src/bloodclaw/web/search.py src/bloodclaw/policy/network.py`. Keine projektweiten Builds zwischen Einzeländerungen.
- **Am Paketende:** Je AP genau die in der Checkliste genannte kleinste aussagekräftige Auswahl; Negativtests (DNS-Rebinding, private/Metadaten-Ziele, TLS, Redirect-Limit, Zip-Bombe, Hostkey-Wechsel, Widerruf, unklare Remote-Effekte) und User-Boundary-Proof bleiben Pflicht.
- **Ein Abschlusslauf pro PR:** Vollständige Typprüfung, Offline-Suite (`-m "not live"`) und `bloodclaw eval run` einmal am PR-Ende bzw. der CI überlassen. Live-Tests (`tests/live/test_web_providers_live.py`) laufen **niemals** im Standardlauf oder in CI und nur bei explizitem Auftrag mit `BLOODCLAW_TEST_*`-Credentials und synthetischen Daten (AGENTS.md Regel 14).
- **Injizierte Zeit/Zufall/Netz:** Uhr (Timeouts, Backoff, Session-Limits), Zufall (Backoff-Jitter) und DNS/HTTP-Transport (Resolver, HTTP-Mock auf Transportebene, SSH-Testserver) sind injizierbar; alle SQLite-Tests gegen echte Datenbanken via `StorageRouter` in `tmp_path`; Secret-Marker-Suchen inkl. WAL.
- **Abhängigkeiten:** Optionale Gruppen `docs`/`browser` werden nur in AP-12.5/AP-12.7/AP-12.9 mit `uv.lock` im selben Paket ergänzt; Tests, die diese Gruppen benötigen, sind so markiert, dass der Offline-Standardlauf ohne sie grün bleibt (skip mit klarer Begründung, kein stiller Erfolg).

## 11. User-Boundary-Matrix

| Nutzeraktion | Äußerste Grenze | Umgebung/Viewport | Erwartung | Erforderlicher Beweis |
|---|---|---|---|---|
| `/search list`, `/search status` in TUI und Telegram | Command-Registry → `SearchService` (lesend) | Textual 80×24/120×40; Telegram-Client | Alle konfigurierten Profile mit Typ, Verfügbarkeit, Standard, aktueller Rolle und Cooldown; keine geheimen Details | Component-Test + Renderer-Evidenz + Protokoll |
| `/search use <Profil>`, `/search fallback <Profil>`, `/search default` | Command → `session_overrides`-Spalten `search_primary`/`search_fallback` (Migration 8, Phase 5) | TUI/Telegram (eigene Auswahlkarte) | Session-gebundene Wahl; `default` setzt beide Spalten auf NULL; Wahl/Reset kosten keinen Suchaufruf; Isolation zweier Topics | Component-Test `test_web_search.py` + Protokoll |
| `/search query <Text>` | Command → Dispatcher → Provider-Adapter | TUI/Telegram | Suche mit sichtbarer Profilattribution; Text nach `query` ist nie ein Steuerbefehl | Systemtest + Protokoll |
| `/fetch <URL>` | Command → `FetchService` → `TargetChecker` | TUI/Telegram | Lesbarer Text mit Ausgangs-/Ziel-URL; gesperrte Ziele mit stabilem Fehlercode | Systemtest (a) + Protokoll |
| `web_search`/`web_fetch` als Modell-Werkzeuge | Tool-Registry + `excluded_tools` + Dispatcher | jede Fläche | Standardmäßig unsichtbar und bei Direktaufruf abgelehnt (auch unter `readonly`); erst nach Aktivierung sichtbar | Systemtest (g) + Protokoll |
| Anhang (PDF/Archiv) im Chat | Kanaladapter → `DocumentExtractor` im isolierten Worker | Telegram/TUI-Anhangsansicht | Dateityp, Umfang, verarbeitete Seiten, ausgelassene Bereiche, OCR-Kennzeichnung sichtbar | Component-Test + Renderer-Evidenz |
| `/devices list`, `/devices use <Alias> <Aufgabe>` im privaten Chat | Command → `SshOrderManager` | Telegram/TUI | Alias/Modus/Status ohne Verbindungsdaten; Freigabekarte mit Ziel/Operation/Arbeitsverzeichnis/Risiko; Ergebnis nennt das Gerät | Component-Test `test_ssh.py` + Protokoll |
| `/devices add/verify/connect/disconnect/remove`, `/secrets …`, `/pair pending`, `/pair revoke <Handle>` (Gerät) | Ausschließlich lokale Betreiber-TUI (`/pair` über den erweiterten Phase-6-`PairingHandler`) | lokale TUI | Im Chat/Web-UI nicht verfügbar (lokale Ablehnung); Web-UI hat keine Schreibendpunkte; Widerrufe über den `RevocationService` | Negativtest `test_web_commands.py` + Protokoll |
| `/browser status/open/stop` | Command → `BrowserService` | TUI | Nur mit freigegebenem Adapter; Ansicht zeigt Domain, aktiven Tab, nächste Aktion; Stopp wirkt sofort | Component-Test `test_browser.py` + Renderer-Evidenz |
| `/checkpoints`, `/rollback <Handle>` | Command → `FileCheckpointStore` | TUI | Vorab-Anzeige von Wiederherstellbarkeit und Konflikten; Rollback nur bei unveränderter Nachrevision nach Diff-Freigabe | Component-Test `test_file_checkpoints.py` + Protokoll |

## 12. Definition of Done und sitzungsübergreifende Checkliste

**Definition of Done (Phase 12):** Alle Arbeitspakete AP-12.1 bis AP-12.9 sind implementiert, produktiv verdrahtet und über echte Eingänge erreichbar; Migration 15 ist an Kopien mit Neustart geprobt und läuft ausschließlich über `apply_migrations` aus Phase 2 (BEGIN IMMEDIATE + DDL + schema_version-Update in einem executescript, COMMIT, Rollback bei Fehler); `web_search`/`web_fetch` sind getrennt und standardmäßig aus (Config + `excluded_tools`, `readonly` hebt nicht auf); die fünf Suchprovider sind mit exakten Endpunkten/Payloads, Session-Overrides über die `session_overrides`-Spalten aus Migration 8 (keine zweite Override-Tabelle) und den Fallbackregeln verdrahtet und gegen fünf simulierte Antworten getestet; Webfetch erzwingt DNS/IP/TLS/Redirect-Prüfung und die harten Limits 3 Redirects/15 s/2 MiB/20.000 Zeichen; der Dokumentenextraktor aus Phase 6 ist am selben Registry-Pfad um PDF/DOCX/XLSX/Archive/OCR erweitert (keine zweite Implementierung nachweisbar); der Browser ist opt-in, isoliert, mit scoped Profilen und aktionsgebundenen, revisionsgebundenen Freigaben; SSH löst das kanonische Profil aus der typisierten Config `devices.ssh` auf (`ssh_devices` nur Runtime-Zustand, kein Profil-Duplikat), trennt Transporte/Aufträge, mit Hostkey-Pinning im Config-Profil, `SecretRef` über den `SecretBindingService`, Backoff, Widerruf ausschließlich über den `RevocationService` (`protection/revocations.sqlite`; `memory_tombstones` verboten) und ohne automatische Wiederholung unklarer Remote-Effekte (`no_automatic_retry`); nach Neustart öffnen sich nur `persistent`-Verbindungen nach Secret-/Isolationsprüfung erneut, `on_demand` niemals; die Schutzregister-Grenze ist nachgewiesen (`revocation_store_missing` blockiert den Start); `/secrets` und `/pair` (Erweiterung des Phase-6-`PairingHandler`, keine Doppelregistrierung) sind in Datei-Tabelle und Verdrahtung aufgenommen; Datei-Checkpoints sichern Preimages vor destruktiven Änderungen und verhindern Rollback bei nachträglichen Nutzeränderungen; die BUILD_PLAN.md-Etappe-12-Abnahme ist durch Systemtests belegt (BUILD_PLAN.md selbst bleibt unverändert); Doku-Abgleich und Abschlussbericht liegen vor.

**Sitzungsübergreifende Checkliste:**

- [ ] AP-12.1 Migration 15 + Stores
- [ ] AP-12.2 `policy/network.py` (gemeinsame Zielprüfung)
- [ ] AP-12.3 `web/search.py` (fünf Provider, Overrides über `session_overrides` Migration 8, Fallback, Default-Sperre)
- [ ] AP-12.4 `web/fetch.py` (harte Limits)
- [ ] AP-12.5 `worker/documents.py`-Erweiterung am gemeinsamen Pfad
- [ ] AP-12.6 `tools/files.py` + Datei-Checkpoints
- [ ] AP-12.7 `web/browser.py` (Scopes, aktionsgebundene Freigaben)
- [ ] AP-12.8 `web/ssh.py` (Pinning im Config-Profil, Backoff, Widerruf über `RevocationService`, `no_automatic_retry`, Neustart nur persistent)
- [ ] AP-12.9 Befehle (inkl. `/secrets`, `/pair`-Erweiterung ohne Doppelregistrierung), Config, Abhängigkeiten, End-to-End
- [ ] Migrationsregister `first_build/README.md` §6 unverändert (v15 wie reserviert); Anwendung ausschließlich über `apply_migrations` aus Phase 2
- [ ] `BUILD_PLAN.md` bei diesem Implementierungs-PR unverändert; Fortschritt nur in dieser Checkliste und im PR-Nachweis
- [ ] Kein Profil-Duplikat: `ssh_devices` nur Runtime-Zustand, kanonisches Profil in `devices.ssh` (Negativtest PRAGMA table_info)
- [ ] Keine zweite Override-Wahrheit: Such-Overrides ausschließlich über `session_overrides` (Migration 8)
- [ ] Schutzregister-Grenze nachgewiesen: `revocation_store_missing` blockiert Start/Connect/Dispatch bei fehlender `protection/revocations.sqlite` (Negativtests AP-12.8/AP-12.9)
- [ ] Neustart-Test: nur `persistent`-SSH-Verbindungen öffnen nach Secret-/Isolationsprüfung erneut, `on_demand` niemals (Systemtest h)
- [ ] Provider-Auth-/Payload-Details gegen Official-Doku verifiziert und Doku abgeglichen (PE-12-1 bis PE-12-4)
- [ ] Unversionierte Entwürfe nicht still übernommen (Review-Vermerk im PR)
- [ ] Secret-Marker-Suche in DB inkl. WAL, Logs, Worker-Umgebungen und Fixtures ohne Treffer
- [ ] Standardinstallation: alle neuen Werkzeuge unsichtbar/abgelehnt (Systemtest g)
- [ ] Live-Tests nur opt-in, niemals Standard/CI
- [ ] Alle Negativtests aus AGENTS.md Regel 5 an den echten Grenzen
- [ ] Doku-Abgleich gemäß Abschnitt 13 abgeschlossen
- [ ] Abschlussbericht nach AGENTS.md Regel 20
- [ ] Offene Fremdnachweise: Phase-6-Basisextraktor (Abschnitt 6.8 dort), Phase-4-`SecretBindingService`-Bindungen und `check_and_reserve`-Vertrag, `RevocationService` aus Phase 3 (vorhanden, unverändert per Import), echte Provider-Live-Nachweise (blockierend für die betroffene Freigabe, nicht durch statische Prüfungen ersetzbar)

## 13. Rollback, Dokumentationsabgleich und Handoff

**Rollback:** Migration 15 ist rein additiv (sechs neue Tabellen). Rückweg: (1) externe Werkzeuge deaktivieren (`web.search.enabled=false`, `web.fetch.enabled=false`, `browser.enabled=false`), SSH-Geräte auf `disabled` setzen und Widerrufe über den `RevocationService` aussprechen, Gateway kontrolliert beenden — laufende Transporte/Browserprofile werden geschlossen und verworfen, (2) Datenwurzel samt WAL sichern (Browserprofile und Checkpoint-Preimages sind vom Backup ausgeschlossen bzw. gesondert zu behandeln gemäß ARCHITECTURE.md §14.2), (3) letzte kompatible Version (v14) mit verifizierter Sicherung isoliert starten — die neuen Tabellen bleiben unangetastet liegen, (4) Widerrufe und Löschstände niemals aus einem alten Backup reaktivieren (`protection/revocations.sqlite` über den `RevocationService`, ADD Phase 3; Restore-Gate Phase 16; bei fehlender Schutzdatenbank und vorhandenem Gateway-Bestand blockiert `revocation_store_missing` den Start), (5) keine automatische Rückmigration und keine erneute Ausführung unklarer Remote-Aufträge (`no_automatic_retry`). Code-Rollback ohne Schemaänderung = Revert des PR; optional hinzugefügte Abhängigkeitsgruppen werden mit dem Revert aus `pyproject.toml`/`uv.lock` entfernt.

**Dokumentationsabgleich (verpflichtend im ersten Implementierungspaket der Phase):**

| Dokument | Abzugleichender Abschnitt | Inhalt |
|---|---|---|
| `ARCHITECTURE.md` | §4 „Websuche und Webfetch“ (Provider-Tabelle) | Verifizierte Auth-Header und Payload-Felder je Provider aus PE-12-1 bis PE-12-4 eintragen; Endpunkte bleiben unverändert. |
| `ARCHITECTURE.md` | §3.5, §4 | `policy/network.py` als gemeinsame Zielprüfung für Fetch/Suche/Browser/SSH benennen (PE-12-5). |
| `ARCHITECTURE.md` | §4 „Dateien, Dokumente und isolierter Browser“ | Preimage-Ablage unter `<data_root>/checkpoints/` mit Metadaten in `gateway.sqlite` präzisieren (PE-12-6); Dokumentenformate PDF/DOCX/XLSX/Archive/OCR am Phase-6-Registry-Pfad (PE-12-7). |
| `ARCHITECTURE.md` | §3.9 | Transportzustand: aktive Verbindungen im Arbeitsspeicher, `ssh_transport_state` hält Sperrgrund/Fehlversuche/nächsten Versuch (PE-12-10); kanonisches Geräteprofil in der typisierten Config `devices.ssh`, `ssh_devices` nur Runtime-Zustand (PE-12-12); Neustart öffnet nur `persistent` nach Secret-/Isolationsprüfung erneut (PE-12-10). |
| `DESIGN.md` | §6.5–6.7, §13 | Defaults der Sektionen `web.search`, `web.fetch`, `browser`, `devices.ssh` (kanonisches Profil inkl. `timings`, Hostkey-Pin, `secret_ref`) aus AP-12.9 bestätigen oder korrigieren; Such-Overrides über `session_overrides` (Migration 8) mit zur Laufzeit abgeleitetem `override_blocked` (PE-12-11). |
| `DESIGN.md` | §2 „Dateien und Browser“ | Checkpoint-/Rollback-Anzeige und Browseransicht mit den implementierten Aktionen abgleichen. |
| `COMMANDS.md` | Web/Geräte/Betrieb | Registrierte Befehle/Aliase/Rechte aus AP-12.9 mit dem Katalog abgleichen (inkl. `/websearch`-Alias, case-insensitive Subkommandos, `/default`-Abgrenzung, `/secrets` nur lokale Betreiber-TUI, `/pair` als Erweiterung des Phase-6-Handlers ohne Doppelregistrierung, PE-12-13). |
| `pyproject.toml`/`uv.lock` | Abhängigkeitsgruppen | Optionale Gruppen `docs`/`browser` mit den tatsächlich geprüften Paketen dokumentieren (PE-12-9). |

**Planungsentscheidungen dieser Phase (mit Doku-Abgleichpflicht):**

- **PE-12-1:** Tavily-Auth als `Authorization: Bearer <secret>`; Payload-Ergänzungen `search_depth: "basic"`, `max_results`, `include_answer: false`. Verbindlich ist Endpunkt + Feld `query` (ARCH §4); die Ergänzungen werden im ersten Paket gegen https://docs.tavily.com verifiziert und in ARCHITECTURE.md §4 nachgezogen.
- **PE-12-2:** Parallel-Auth als `x-api-key: <secret>`; Limits unter `advanced_settings` (z. B. `max_results`). Verifikation gegen https://docs.parallel.ai/search/search-quickstart.
- **PE-12-3:** Context.dev- und DeepSeek-Auth als `Authorization: Bearer <secret>`; Feldname des Webindex-Selektors bei Context.dev (Planungsannahme `index: "web"`) und DeepSeek-Payload (`query`, `max_results`) gegen https://docs.context.dev/search/web bzw. https://api-docs.deepseek.com/guides/search/index.html verifizieren.
- **PE-12-4:** Brave-Auth als `X-Subscription-Token: <secret>` mit GET-Parametern `q` und `count` gegen https://api-dashboard.search.brave.com/documentation/services/web-search verifizieren.
- **PE-12-5:** `src/bloodclaw/policy/network.py` wird von Phase 3 angelegt (`NetworkPolicy`) und von Phase 12 um `TargetChecker` ergänzt (6.1); es bleibt die einzige Netzwerkpolicy/Zielprüfung für Fetch/Suche/Browser/SSH. Die Phase-3-Fehlercodes bleiben gültig; `tests/component/test_network.py` wird von Phase 3 angelegt und hier erweitert.
- **PE-12-6:** Datei-Checkpoint-Preimages liegen als Dateien unter `<data_root>/checkpoints/` (außerhalb der Arbeitswurzel, owner-only 0600); `gateway.sqlite` hält Metadaten, Pfad und SHA-256. Store nach Scope/Größe begrenzt.
- **PE-12-7:** `worker/documents.py` und `tests/component/test_documents.py` werden von Phase 6 angelegt (dort Abschnitt 6.8: `DocumentExtractor`-Protocol, `DocumentRegistry`, `ExtractedDocument`, `ExtractionLimits`; OCR ist dort ausdrücklich als Phase-12-Thema vorgemerkt) und von Phase 12 gemäß 6.4 erweitert — bestätigt durch `phase-06-telegram-signal-web.md`; niemals eine zweite Extraktor-Implementierung.
- **PE-12-8:** `src/bloodclaw/tools/files.py` wird in Phase 12 angelegt (Dateiwerkzeuge + Checkpoint-Integration). Konfliktregel: Existiert es bereits aus einer früheren Phase, wird es um die Checkpoint-Pflicht erweitert.
- **PE-12-9:** Optionale Abhängigkeitsgruppen `docs` (Planungsauswahl: `pypdf` für PDF, `python-docx` für DOCX, `openpyxl` für XLSX; Archive über Stdlib `zipfile`/`tarfile`; OCR nur über explizit erlaubte Route, z. B. lokales Tesseract im isolierten Worker oder konfigurierte OCR-API) und `browser` (Planungsauswahl: Playwright mit isoliertem Worker-Profil) werden in `pyproject.toml` + `uv.lock` im selben Paket ergänzt. Die endgültige Paketauswahl wird im Paket gegen die geprüfte Kompatibilität festgelegt und hier nachgezogen; keine spontanen Paketinstallationen zur Laufzeit.
- **PE-12-10:** Aktive SSH-Transportverbindungen liegen ausschließlich im Arbeitsspeicher des Gateway-Verbindungsmanagers (ARCHITECTURE.md §3.9); `ssh_transport_state` hält desired_mode, connection_state, Fehlversuche, nächsten Versuch und Sperrgrund; Online-Status wird nach Neustart immer neu ermittelt — **ausschließlich `persistent`-Verbindungen öffnen sich nach erneuter Secret- (`SecretBindingService`) und Isolationsprüfung wieder, `on_demand` niemals** (Negativtest AP-12.8, Systemtest AP-12.9 h).
- **PE-12-11:** Such-Session-Overrides entfallen als eigene Tabelle: Sie nutzen die Spalten `search_primary`/`search_fallback` der Tabelle `session_overrides` aus Migration 8 (Phase 5) über die bestehenden `Storage.get_session_overrides`/`set_session_overrides`/`clear_session_override` — keine zweite Override-Wahrheit. Gelöschte/gesperrte Overrides werden **zur Laufzeit abgeleitet**: Verweist eine Session-Spalte auf ein nicht mehr konfiguriertes oder gesperrtes Profil, liefert `resolve_effective` `override_blocked` bis zur Neuwahl oder zum Reset; `/search default` setzt beide Spalten auf NULL (ARCHITECTURE.md §4).
- **PE-12-12:** `ssh_devices` dupliziert kein Profilfeld: Das kanonische SSH-Geräteprofil (host, port, remote_user, host_key_type, host_key_fingerprint, secret_ref, agent_alias, allowed_networks, policy_ref) liegt ausschließlich in der typisierten Config `devices.ssh` (Owner `config/schema.py`/`config/validation.py`, ADD Phase 5 — hier nur MODIFY); `ssh_devices`/`ssh_transport_state` halten nur Runtime-Zustand. Widerrufe (Secret/SSH/Pairing) laufen ausschließlich über den **unverändert per Import** genutzten `RevocationService` aus Phase 3 (keyword-only `record`/`is_revoked`/`assert_active`; die Kinds `secret_binding`/`ssh_device`/`pairing` sind dort bereits erlaubt — kein MODIFY, keine neue Kind-Vokabel) auf der geschützten `protection/revocations.sqlite`; `memory_tombstones` ist **verboten**. Schutzregister-Grenze: `RevocationService.initialize` legt die Schutz-DB nur bei nachweislich frischer Installation ohne `gateway.sqlite` neu an; bei vorhandenem Gateway-Bestand und fehlender Schutzdatenbank blockiert `revocation_store_missing` den Start — niemals still einen leeren Schutzstand erzeugen; die Schutz-DB wird niemals gelistet (keine Listenfunktion, nur gehashte Subjektreferenzen). `owner_scope` ausschließlich über `PrincipalRegistry.make_owner_scope(owner, agent)` (Phase 2), niemals f"{owner}:{agent}"-Verkettung.
- **PE-12-13:** `/secrets` (nur lokale Betreiber-TUI; Lesend `list/status/audit`, Mutationen `add/test/rotate/revoke/remove` über den geschützten lokalen Dialog, Widerruf über den `RevocationService` Kind `secret_binding`) und `/pair` (Gerätepairing) sind in Datei-Tabelle und Verdrahtung aufgenommen; `/pair` **erweitert den bestehenden Phase-6-`PairingHandler`** (`/pair pending`, `/pair revoke <Handle>`; Bestätigung nur lokale Betreiber-TUI) — keine Doppelregistrierung (statischer Negativtest AP-12.9).

**Schwesterphasen-Abgleich (Stand Planung):** `phase-03` legt `policy/network.py` (`NetworkPolicy`), `tests/component/test_network.py` und den kanonischen `RevocationService` (`src/bloodclaw/storage/revocations.py`, ADD, inkl. Schutzregister-Grenze `revocation_store_missing`) an — diese Phase erweitert die ersten beiden (PE-12-5) und importiert den `RevocationService` unverändert (PE-12-12). `phase-04` legt `SecretBindingService`/`build_authorize_resolver` und den verbindlichen `check_and_reserve`-Vertrag an (PE-12-12, 6.2). `phase-05` legt `config/schema.py`/`config/validation.py` (ADD-Owner), `i18n/catalog.py`, `de.ftl` sowie die Tabelle `session_overrides` mit den für Phase 12 reservierten Spalten `search_primary`/`search_fallback` an (Migration 8, PE-12-11). `phase-06` legt `worker/documents.py` samt Vertrag (dort Abschnitt 6.8), `tests/component/test_documents.py` und den `PairingHandler` (`/pair`) an — diese Phase erweitert alle drei (PE-12-7, PE-12-13); Phase 6 sieht OCR ausdrücklich als Phase-12-Thema vor und `/pair` deckt dort nur Kanal-Pairing ab. `phase-13` baut auf den Netzwerk-Allowlists aus dieser Phase auf. Die Abnahmematrix in `phase-16` verweist für Suche/Webfetch/Geräte auf eigene Integrations-Zielpfade (dort PE-16-8, z. B. `tests/integration/test_web_search.py`, `tests/integration/test_ssh_devices.py`); die Nachweise dieser Phase sind bei Phase 16 zu verknüpfen; Phase 16 muss die Schutzregister-Grenze (`revocation_store_missing`) beim Betriebsstart und Restore honorieren (PE-12-12).

**Handoff (verpflichtender Abschlussbericht gemäß AGENTS.md Regel 20):** Geänderte Dateien (Abschnitt 5), tatsächlich ausgeführte Validierungen mit Befehlen und Ergebnissen (AP-Checklisten), Verhalten (Abschnitt 9), Risiken (Abhängigkeit von Phase-4-/Phase-6-Nachweisen gemäß PE-12-7/PE-12-12/PE-12-13; Provider-Doku-Verifikation gemäß PE-12-1 bis PE-12-4; fehlende Live-Nachweise bleiben blockierend für die betroffene Freigabe; Phase-16-Nachzug der Schutzregister-Grenze gemäß PE-12-12), Nebenwirkungen (sechs neue Tabellen in `gateway.sqlite`; Checkpoint-Dateien unter `<data_root>/checkpoints/`; optionale Abhängigkeitsgruppen; ausgehende Netzverbindungen nur nach Aktivierung), Rollback-Pfad (oben), offene Punkte und Blocker. Keine Behauptung „fertig“ oder „getestet“ ohne Evidenz.
