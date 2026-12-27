# BloodClaw implementieren

**Aktueller Umsetzungsstand** — Der [Abgleich aller 16 Phasen](first_build/coverage.md) trennt vorhandene Bausteine von fehlenden Produktionsnachweisen. Die früheren Abschlussmarkierungen in dieser Roadmap sind historisch. Für die Implementierung gelten die [Detailpläne](first_build/README.md) einschließlich [Tooling](first_build/tooling.md).

Planungsbasis ist [main bei ab816c7](https://github.com/pierelucas/BloodClaw/commit/ab816c7fef92db594a88f5e0dc4610cf66b42273). Etappen 1–5 sind abgeschlossen, Etappen 6–16 sind offen. Der erste Liefergegenstand ist ein offline reproduzierbarer Agentenlauf. Der erste nutzbare lokale Chat folgt in Etappe 5. Für den Dauerbetrieb müssen zusätzlich Wiederanlauf, Isolation und Wiederherstellung in beiden Betriebsarten nachgewiesen sein.

## Umsetzungsstand

| Etappe | Titel | Status | Nachweis |
|---|---|---|---|
| 1 | Offline-Agent-Loop | **Abgeschlossen** | PR #15, Branch `build/offline-agent-loop`: `pyproject.toml` + `uv.lock`, `src/bloodclaw/core/turn.py`, `src/bloodclaw/eval/replay.py`, `src/bloodclaw/cli.py`, `src/bloodclaw/tools/runtime_info.py`, 3 Fixtures in `tests/fixtures/traces`, 31 Komponententests, Wheel-Installation außerhalb des Repos verifiziert |
| 2 | Gateway und persistenter Zustand | **Abgeschlossen** | PR #16, Branch `feat/gateway-storage`: `src/bloodclaw/config/loader.py` (typisierte Config, Env-Overrides nur lesend, atomare Schreibzugriffe), `src/bloodclaw/storage/worker.py` (serialler SQLite-Worker, FTS5 mit Triggern, 4 versionierte Migrationen, Session-Trennung, Deduplizierung, persistierte Pause), `src/bloodclaw/gateway/bootstrap.py` (Startreihenfolge, exklusive Besitznahme via Lockfile, Bereitschaft), CLI-Befehle `gateway init/status/pause/resume/diagnose`, 38 Komponententests |
| 3 | Freigaben und Worker-Isolation | **Abgeschlossen** | PR #17, Branch `feat/policy-worker-isolation`: `src/bloodclaw/policy/engine.py` (Autonomiestufen, Tool-Overrides, Pfad-/Command-Policy, Symlink-Auflösung), `src/bloodclaw/tools/dispatcher.py` (Pipeline: Sichtbarkeit → Policy → Pfad → Command → Approval → Ausführung → Receipt → History), `src/bloodclaw/worker/isolation.py` (isolierter Subprozess, minimale Umgebung, Zeit-/Output-Limits, Prozessbaum-Abbruch), 44 Komponententests |
| 4 | Secrets, Kosten und erster Modelladapter | **Abgeschlossen** | PR #18, Branch `feat/secrets-costs-provider`: `src/bloodclaw/usage/budget.py` (atomare Budget-Reservierung, Tages-/Monatslimits, konservative Buchung unbekannter Verbräuche, JSONL-Ledger, unbepreiste Tokens sichtbar), `src/bloodclaw/providers/router.py` (Routing gegen Capabilities/Datenschutz/Kosten, Fallback-Kette, kein Replay nach erstem Token/Tool-Aufruf/Abbruch), 19 Komponententests |
| 5 | Lokaler Chat, Modelle und Bedienung | **Abgeschlossen** | PR #19, Branch `feat/local-chat-models`: `src/bloodclaw/commands/registry.py` (zentrale Command-Registry mit Namen, Aliasen, Flächen, Rechten, i18n-Keys; unbekannte Slash-Befehle lokal ablehnbar), `src/bloodclaw/models/catalog.py` (8 Modellrollen, 6 Thinking-Stufen, Auflösungskette inline→session→agent→model→global, Clamping geerbter Stufen, Ablehnung nicht unterstützter expliziter Stufen), 19 Komponententests |
| 6 | Telegram, Signal und optionale Web-UI | Offen | — |
| 7 | Weitere Kanäle | Offen | — |
| 8 | Memory, History und Skills | Offen | — |
| 9 | Dauerbetrieb und Hintergrundjobs | Offen | — |
| 10 | Evidenz und Skill-Lernen | Offen | — |
| 11 | Idle und Night Dreaming | Offen | — |
| 12 | Web, Dokumente, Browser und SSH | Offen | — |
| 13 | MCP und GitHub | Offen | — |
| 14 | Plugin-Laufzeit und Hot-Reload | Offen | — |
| 15 | Agentische Plugin-Entwicklung | Offen | — |
| 16 | Betrieb, Wiederherstellung und Freigabe | Offen | — |

### Neue Erkenntnisse aus Etappe 1

- Die Bestandsdateien in `integrations/` und `tests/component/test_plugin_development.py` verletzen die strengeren Ruff-Regeln (E501, I001, UP035). Sie sind über `per-file-ignores` in `pyproject.toml` ausgenommen, um keine unverwandte Bereinigung mit Funktionsänderungen zu mischen (AGENTS.md Regel 7).
- Der Security-Workflow wurde um `test_cli_eval.py:S603` ergänzt, da der CLI-Grenztest den Einstiegspunkt bewusst als Subprozess aufruft (User-Boundary-Proof).
- mypy prüft im Strict-Modus nur `src/bloodclaw`; Bestandscode und Tests sind über `exclude` ausgenommen.

### Neue Erkenntnisse aus Etappe 2

- TOML-Sektionen: Top-Level-Schlüssel müssen vor der ersten `[sektion]` stehen, sonst werden sie als Teil der Sektion interpretiert. `save_config` schreibt `paused` daher vor `[storage]`.
- Die `schema_version`-Tabelle wird außerhalb der Migrationsliste verwaltet, damit eine unterbrochene Migration keine doppelten Buchungszeilen erzeugt.
- FTS5 mit `content='messages'` (external content) benötigt AFTER INSERT/DELETE/UPDATE-Trigger zur Synchronisation; ohne Trigger bleibt der Index leer.

## Auftrag für den ausführenden Agenten

Der [High-Throughput Mode](AGENTS.md#high-throughput-mode) ist verbindlich. Die Abnahmekriterien einer Etappe beschreiben die am Ende erforderlichen Nachweise. Führe die gesamte Liste weder nach jeder Datei noch nach jedem Teil-PR aus.

1. Lies [AGENTS.md](AGENTS.md), die betroffenen Abschnitte von [ARCHITECTURE.md](ARCHITECTURE.md) und [DESIGN.md](DESIGN.md) sowie die angrenzenden Tests. Bei Widersprüchen gilt diese Reihenfolge. [COMMANDS.md](COMMANDS.md) bestimmt die geplante Bedienung. Die folgenden Modulpfade sind Vorschläge.
2. Vergleiche den aktuellen Branch mit der Planungsbasis. Prüfe für jede bereits begonnene Etappe den genannten Nachweis. Übernimm vorhandene Implementierungen und schließe nur belegte Lücken.
3. Beginne mit der ersten offenen Etappe, deren Voraussetzungen erfüllt sind. Halte dich an [CONTRIBUTING.md](CONTRIBUTING.md). Verwende pro Aufgabe einen Branch und bei paralleler Arbeit getrennte Worktrees. Keine direkten Pushes nach `main`. Merge und Veröffentlichung erfordern einen eigenen Auftrag.
4. Bearbeite je PR einen prüfbaren Ablauf einschließlich Fehlerpfad, Tests, Verdrahtung und Dokumentation. Große Etappen in der angegebenen Reihenfolge aufteilen. Im PR Etappennummer, Commit, getestete Grenze, Ergebnis, Restrisiko und Rückweg festhalten. Bei fehlendem Nachweis bleibt die Etappe offen.

## Ausgangslage und Zuständigkeiten

Es fehlen Paket, Lockfile, CLI, produktiver Agentenloop, Gateway und Dienstinstallation. Sieben Workflows existieren bereits. Eine grüne Prüfung des aktuellen Repositories belegt noch keinen Agentenbetrieb.

| Vorhandener Baustein | Weiterverwendung | Was noch zu beweisen ist |
|---|---|---|
| [SecretManager](integrations/secret_manager.py) | Geschützte Dateien und optionaler Bitwarden-CLI-Leseweg | Bindung an Aufrufer und Zweck, Schlüsselbund, Rotation, Redaktion an echten Ausgängen |
| [Plugin-SDK](bloodclaw_plugin_sdk/README.md) und [Wortzähler](examples/plugins/word-count/plugin.toml) | Paketformat und Beispiel für Vertragstests | Isolierter Prozess, freigegebene Generation, Wechsel im Betrieb |
| [DevelopmentQueue](integrations/plugin_development.py) | Vorhandene SQLite-Migration und private Markdown-Sicht | Gateway-Identität, Bestätigungen, Abbruch des Entwicklungsworkers, UI |
| [Autorenskill](skills/plugin-author/SKILL.md) | Anleitung für den Entwicklungsjob | Durchsetzung der Modi und Budgets im Dienst |
| [Komponententests](tests/component) | Unverändert als Ausgangsregression ausführen | Zusätzlich Installation außerhalb des Checkouts und Verhalten über echte Eingänge |

Das Gateway besitzt die typisierte Konfiguration, Identitäten, Freigaben, SQLite und Secret-Zugriffe. Der Agentenloop beantragt Aktionen über den Dispatcher. Worker sehen nur die jeweils genehmigten Daten. Workspace-Dateien sind für ihre Inhalte maßgeblich. Das Gateway verwaltet Herkunft und Versionen separat. Suchindizes, Menüs und das Vorschlagsbuch in Markdown sind abgeleitete Ansichten. Keine zweite Vorschlagsdatenbank und keine zweite Policy in einem Adapter anlegen.

## Reihenfolge und Abhängigkeiten

| Ziel | Benötigte Etappen | Abnahme |
|---|---|---|
| Offline ausführbarer Kern | 1 → 2 → 3 | Installiertes Paket verarbeitet einen Turn und lehnt unzulässige Aktionen ab |
| Lokaler Chat | 4 → 5 nach 3 | Ein Betreiber führt einen budgetierten Dialog und setzt ihn nach Neustart fort |
| Kanalbetrieb | 6 nach 5, dann 7 | Neun Adapter bestehen dieselben Identitäts- und Zustelltests |
| Lernender Agent | 8 und 9 nach 5, dann 10 → 11 | Unterbrechbares Lernen aus belegten Aufgaben |
| Externe Werkzeuge | 12 und 13 nach 6 | Suche, Geräte und Integrationen bleiben auf ihren Scope begrenzt |
| Erweiterungen | 14 nach 6 und 8, dann 15 nach 11 und 14 | Geprüftes Plugin samt Skill ohne Gateway-Neustart austauschbar |
| Betriebsfreigabe | 16 nach allen Etappen | Nativ und in Kiri aus einer Sicherung wiederanlaufen |

Etappen 7, 8 und 9 lassen sich nach ihren jeweiligen Voraussetzungen getrennt bearbeiten. Änderungen an gemeinsamem Schema, Command Registry und Gateway-Start zuerst zusammenführen. Installations- und Isolationstests ab Etappe 3 mitführen.

## 1 · Erster PR auf `build/offline-agent-loop` — **ABGESCHLOSSEN**

> Status: Erledigt. Nachweis siehe [Umsetzungsstand](#umsetzungsstand). Die folgenden Schritte dokumentieren den ursprünglich geplanten Umfang.

Die [Testing-Action](.github/workflows/testing.yml) aktiviert beim ersten `pyproject.toml` alle Python-Prüfungen gleichzeitig. Folgende Schritte gehören deshalb in denselben ersten grünen PR.

1. Python ab 3.12, Build-Backend, Paket `src/bloodclaw`, Einstiegspunkt `bloodclaw`, pytest, einen Typprüfer und `uv.lock` einrichten. Bestehende Importpfade und eigenständige SDK- und Secret-Workflows erhalten. Explizit festlegen, welche Pakete im Wheel landen. Keine lokale Modelllaufzeit als Pflichtabhängigkeit.
2. In `core/turn.py` einen asynchronen Turn mit typisierter Eingabe, Modellantwort, Tool-Anforderung, Ergebnis und Abbruchsignal implementieren. Modell, Uhr und Toolregister injizieren. Begrenzte Schritte und Zeitlimit erzwingen. Der erste echte Handler liest ausschließlich lokale Laufzeitinformationen ohne Datei-, Netzwerk- oder Shellzugriff. Alle anderen Fähigkeiten bleiben gesperrt.
3. In `eval/replay.py` den echten Loop mit einem deterministischen Modelladapter aufrufen. Fixtures in `tests/fixtures/traces` nach Architektur §12.3 validieren. Pro Turn die exakten Dispatches, Argumente, Ergebnisse und ausbleibende Aufrufe prüfen. Fehlende Erwartungen, leere Suite, unbekannte Felder und nicht verbrauchte Schritte führen zum Fehler.
4. In `cli.py` den Prozessaufruf `bloodclaw eval run` anbinden. Positivfall mit Tool und Folgeantwort, gesperrtes Tool mit null Ausführungen und Abbruch vor dem zweiten Aufruf anlegen. Jeden Pflichtfall zusätzlich gegen einen leeren Lauf prüfen. Einen erwarteten Wert in einer temporären Kopie verändern und einen Fehlerstatus nachweisen.
5. Wheel in frischer Umgebung installieren. Außerhalb des Repos mit expliziter Testsuite prüfen, dass der Einstiegspunkt ohne Checkout-Importe funktioniert. In CI die vorhandenen Bedingungen beibehalten. Kein leerer Erfolgsmodus bei fehlenden Fixtures.

**Abnahme** — Im gezielten Determinismustest dieselbe kleine Fixture zweimal ohne Netz und Betreiberprofil durch den Loop schicken. Das vollständige Replay läuft im PR-Abschluss. Erwartet werden dieselben fachlichen Ergebnisse, keine externen Aufrufe und ein Fehlercode bei beschädigter Fixture.

## 2 · Gateway und persistenter Zustand — **ABGESCHLOSSEN**

> Status: Erledigt. Nachweis siehe [Umsetzungsstand](#umsetzungsstand). Die folgenden Schritte dokumentieren den ursprünglich geplanten Umfang.

- In `gateway/bootstrap.py` und `config/` eine Startreihenfolge für Konfiguration, Datenwurzel, exklusiven Besitz, Migrationen, Recovery und Bereitschaft implementieren. Env-Overrides nie zurückschreiben. Unbekannte Sicherheitswerte blockieren den Start.
- In `storage/` einen seriellen SQLite-Worker mit FTS5, versionierten Migrationen und kurzen Transaktionen einführen. Eigentümer und Agent vor jedem Zugriff bestimmen. Sessions nach Konto, Kanal, Gespräch und Thema trennen. Deduplizierung vor Dispatch, begrenzte Warteschlange pro Session und faire Bedienung zwischen Sessions.
- Einrichtung, Status, Pause und lesende Diagnose lokal anbieten. Bootstrap nach Architektur §14 nur um fehlende Dateien ergänzen. Geschützte Steuerdateien vom generischen Dateizugriff trennen.

**Abnahme** — Echte Datenbank zweimal öffnen, Migration unterbrechen, Einrichtung wiederholen, zweite Gateway-Generation abweisen. Doppelte Nachricht erzeugt genau einen Turn. Nach Neustart bleibt eine globale Pause aktiv.

## 3 · Freigaben und Worker-Isolation — **ABGESCHLOSSEN**

> Status: Erledigt. Nachweis siehe [Umsetzungsstand](#umsetzungsstand). Die folgenden Schritte dokumentieren den ursprünglich geplanten Umfang.

1. In `policy/` Identität, Pairing, Rolle, Autonomie, Tool-Overrides und Scope zu einer Entscheidung verbinden. Ausgeschlossene Tools vor dem Prompt filtern und beim Dispatch erneut prüfen. Freigaben an Aktion, Argumente, Route, Frist und Revision binden. OTP bei konfigurierten Aktionen vor Ausführung prüfen.
2. In `tools/dispatcher.py` Vorbereitung, Freigabe, isolierte Ausführung, optionales Erfolgsreceipt, Redaktion und begrenzte History verbinden. Konfligierende Schreibzugriffe serialisieren. Ergebnisse in Aufrufreihenfolge liefern.
3. In `worker/` einen begrenzten Auftragskanal, minimale Umgebung, Pfad- und Befehlsprüfung, Zeit- und Ressourcenlimits sowie Abbruch des Prozessbaums implementieren. Nativ getrennte Dienstidentitäten, in Kiri getrennte unprivilegierte Container testen. Netzwerk standardmäßig sperren. Keine Gateway-Volumes oder Runtime-Sockets für Worker.

**Abnahme** — Mit echtem Worker Symlink-Ausbruch, verbotenen Interpreter, unerreichbaren Approver, abgelaufenes OTP und fehlende Isolation prüfen. Selbst bei `full` mit `always_ask` ohne Antwort null Ausführungen. Kein Erfolgsreceipt für Fehler. Nach Freigabe geänderte Policy vor Dispatch beachten.

## 4 · Secrets, Kosten und erster Modelladapter — **ABGESCHLOSSEN**

> Status: Erledigt. Nachweis siehe [Umsetzungsstand](#umsetzungsstand). Die folgenden Schritte dokumentieren den ursprünglich geplanten Umfang.

- Vor dem ersten externen Modellaufruf den bestehenden SecretManager an die Gateway-Factory anschließen. Bindungen je Dienst und Zweck prüfen. Nativen Schlüsselbund, geschützte Headless-Datei und optional Bitwarden getrennt testen. Fehlende CLI oder gesperrter Tresor dürfen keine stillen Wechsel auslösen.
- In `usage/` Tages- und Monatsbudget atomar reservieren, nach jeder Antwort abgleichen und unbekannten Verbrauch konservativ buchen. Unbepreiste Tokens sichtbar halten. JSONL mit Attribution, Rotation und redigierten Fehlern, optional OTLP. Kein LLM-Payload im Standardbetrieb.
- In `providers/` zuerst einen konfigurierten Textadapter mit Streaming und Toolaufrufen anschließen. Routing vor jedem Versuch gegen Fähigkeiten, Datenfreigabe und Kosten prüfen. Erst danach Fallbacks ergänzen.

**Abnahme** — Bei Restbudget für einen Aufruf darf von zwei konkurrierenden Anfragen exakt eine starten. Fehler vor Ausgabe darf zum zulässigen Ersatz führen. Nach erstem sichtbarem Token, Toolaufruf oder Abbruch erfolgt kein Replay. Synthetischer Secret-Marker fehlt in Prozessargumenten, UI, Logs und History.

## 5 · Lokaler Chat, Modelle und Bedienung — **ABGESCHLOSSEN**

> Status: Erledigt (Kern: Command-Registry und Modellkatalog). Nachweis siehe [Umsetzungsstand](#umsetzungsstand). Textual-TUI und Provider-Integration folgen in eigenen Arbeitspaketen. Die folgenden Schritte dokumentieren den ursprünglich geplanten Umfang.

- Textual über das Gateway verbinden. Befehlsnamen, Aliase, Flächen, Rechte, Argumente und i18n-Schlüssel in einer Registrierung führen. Hilfe nach Aufgaben filtern. Unbekannte Slash-Befehle lokal ablehnen. Pro späterem Feature dessen Befehle und Tests zusammen liefern.
- Zuerst privaten Chat mit Status, Modellwahl, Abbruch, Fortsetzen und Kostenauskunft liefern. Anschließend die Anbieter aus Architektur §5 nach Protokollfamilie integrieren. Pro Profil explizite Modellwahl, Discovery, Fähigkeiten, Limits und geordnete Ersatzrouten prüfen. Angeforderte und tatsächlich bedienende Route getrennt zeigen.
- Alle acht Rollen und sechs Thinking-Stufen verdrahten. Ultra orchestriert über dieselbe Policy. Uncensored bleibt explizit und sichtbar. Für Decision einschließlich ONNX, Embedding, STT und TTS jeweils lokalen Worker und API-Weg anbieten. Modellartefakte vor dem Laden prüfen und nur bei Bedarf laden.

**Abnahme** — Textual bei 80×24 und 120×40 bedienen. Modell wechseln, abbrechen und nach Neustart fortsetzen. `/btw` und `/side` verändern die Hauptsession nicht. `/thinking` steuert Aufwand, `/reasoning` nur zulässige Zusammenfassungen. Bei `local_only` und ausgefallenem Worker findet kein API-Aufruf statt.

## 6 · Telegram, Signal und optionale Web-UI

Zuerst einen gemeinsamen Adaptervertrag für Identität, Nachrichten-ID, Thread, Medien, Zustellung und Freigabeantwort implementieren. Telegram-Kurzmenü, Inline-Buttons, Streaming-Updates und Signal-Tokenantworten anschließen. Danach die standardmäßig deaktivierte Web-UI als weiteren Gateway-Client mit derselben Rechteprüfung umsetzen.

**Abnahme** — Zwei Konten mit gleichem Anzeigenamen und getrennten Themen simulieren. Fremder Button, wiederholte Antwort, geänderter Auftrag und Timeout starten kein Tool. Im erlaubten Ursprungsdialog genau eine Ausführung nachweisen. Web-UI ausgeschaltet bedeutet keinen Web-Listener.

## 7 · Weitere Kanäle

Je Adapter einen PR mit gemeinsamer Vertragssuite liefern. WhatsApp, Slack und Discord zuerst mit verifizierten Eingängen und kontogebundenen Interaktionen anbinden. Danach XMPP, Matrix und Threema mit Wiederverbindung und Raumzuordnung. E-Mail über IMAP mit persistentem UID-Zustand und Wiederanlauf implementieren. Keine Slash-Befehle oder Freigaben aus E-Mails auswerten.

**Abnahme** — Für alle neun Kanäle die Fälle aus Design §14 mit simulierten Gegenstellen durchlaufen. Ungültige Signaturen, fremde Installation, Wiederholung nach Verbindungsabbruch und geänderte UIDVALIDITY prüfen. Bei unklarer Zustellung keine blinde Wiederholung.

## 8 · Memory, History und Skills

1. In `memory/` Instructions, privaten Frozen Core, Episodic und Prospective getrennt laden. Herkunft bei der Aufnahme erfassen. FTS5 aus freigegebenen Quellen wiederaufbauen. Embedding-Index nach Modell und Version trennen. Relationship Memory nur nach Opt-in und expliziter Operation.
2. Vor Compaction Memory-Flush ausführen. Nur ganze Turns samt Toolpaaren kürzen. Abbruch und sichtbaren Rückfall auf Trimmen testen. Inkognito-Marker nach Neustart in allen dauerhaften Senken suchen. Bei `forget` Quelle, Index, Evidenz und offene Jobs invalidieren und erneuten Import verhindern.
3. In `skills/` Index, Frontmatter, progressive Offenlegung und sichere Referenzauflösung umsetzen. Anlegen, Bearbeiten, Diff, Freigabe, Versionen, Undo, Pin, Sperre und Archiv zuerst manuell anbieten. Skripte ausschließlich über den Dispatcher starten.

**Abnahme** — Privaten Marker im Gruppenchat, Fork, Export und delegierten Kontext ausschließen. Nach Vergessen Index neu aufbauen und erneut suchen. Skill über TUI anlegen, über Telegram bearbeiten, konkurrierende Revision ablehnen und vorherige Fassung wiederherstellen.

## 9 · Dauerbetrieb und Hintergrundjobs

In `jobs/` je Jobart einen kanonischen Besitzer definieren. Erst Lease, Heartbeat, Cursor, Abbruch und atomaren Endzustand implementieren. Dann Cron, Heartbeat, Webhooks, SOP, Goals und Delegation einzeln anbinden. Subagenten standardmäßig sperren, bei Freigabe auf Tiefe eins begrenzen. Rechte, Memory-Scope und Budget dürfen nur enger werden.

**Abnahme** — Prozess vor und nach Dispatch beenden. Nur nachweislich verlorene Arbeit übernehmen. Bei ungewissem externem Ergebnis keine doppelte Wirkung erzeugen. Nutzerarbeit unterbricht einen Hintergrundjob vor dessen nächstem Commit. Unbeaufsichtigte Jobs können sich weder selbst freigeben noch unzulässig neu planen.

## 10 · Evidenz und Skill-Lernen

Aus autorisierten abgeschlossenen Aufgaben redigierte Evidenz mit Herkunft und tatsächlichem Ergebnis erzeugen. Evidenz, Cursor und Lernjob atomar speichern. In `learning/` streng validierte Änderungsvorschläge gegen die aktuelle Zielrevision anwenden. Lernen im Turn und über `/learn` mit den Modi `auto`, `propose` und `off` verbinden.

**Abnahme** — Dieselbe Aufgabe zweimal einspielen. Nur ein Kandidat entsteht. Modellbehauptungen ohne Ausführungsbeleg ergeben keinen verifizierten Erfolg. Ein gesperrter Skill, entzogene Rechte oder ein zwischenzeitliches `forget` verhindern den Commit. Lernjobs erzeugen keine weitere Lernevidenz.

## 11 · Idle und Night Dreaming

- Idle prüft Leerlauf, neue Evidenz, Cooldown und Budget vor jedem Modellaufruf. Pro Lauf genau eine begrenzte Mikroarbeit mit Utility. Bei Nutzerarbeit oder wartender Freigabe abbrechen, Cursor sichern und verspätete Ergebnisse verwerfen.
- Night läuft im lokalen Nachtfenster durch Light, REM und Deep. Nur Deep darf im Dreaming in den kuratierten Core schreiben. Vorher Preimage, Herkunft, Verlustquote und Bootstrap-Budget prüfen. Anschließend fälligen Curator, Backfill und Tagebuch ausführen. Fremde Skills ohne Adoption und gepinnte Skills vor automatischer Stilllegung schützen.

**Abnahme** — Mit injizierter Uhr eine fehlende Frühjahrsstunde, doppelte Herbststunde und Neustart mitten in Deep simulieren. Höchstens ein Nachtbudget verbrauchen. Ohne neue Arbeit null Idle-Modellaufrufe. Tagebuch sowie fremde und systemgenerierte Inhalte gelangen nie automatisch in den Core.

## 12 · Web, Dokumente, Browser und SSH

- Webfetch mit Zielprüfung vor jeder Verbindung und Weiterleitung, Größenlimit und untrusted Herkunft implementieren. Tavily, Parallel, Brave, Context.dev und DeepSeek jeweils gegen den vorgesehenen Suchvertrag prüfen. Fehlende Suchfähigkeit sichtbar melden. Primärprofil, Fallback, Liste, Auswahl und `/search default` pro Session testen.
- Dokumente, Archive, OCR und Browser im isolierten Worker verarbeiten. Dateiänderungen über Diff und Revisionsvergleich absichern. Browserzustand nach Scope trennen.
- Dauerhafte SSH-Gerätebindung mit expliziter Registrierung, Hostschlüsselprüfung, Secret-Handle, kontrollierter Wiederverbindung und Widerruf umsetzen. Jede Aufgabe erneut autorisieren.

**Abnahme** — DNS-Wechsel auf gesperrtes Ziel, übergroßes Archiv, nachträglich bearbeitete Projektdatei und ausgetauschten SSH-Hostschlüssel ablehnen. Nach Gerätewiderruf darf auch eine bestehende Verbindung keine neue Aufgabe ausführen.

## 13 · MCP und GitHub

Manager in Textual und Web-UI auf denselben Gateway-Dienst aufsetzen. Konfiguration prüfen, Tools inspizieren, Bundles zuweisen, Verbindung testen, aktivieren und widerrufen. Stdio isolieren und Remote-Transport an die Netzwerkregeln binden. GitHub-Profile für Repository, Branches, Dateien, Issues, PRs und Checks anschließen. Native API und MCP dürfen keine unterschiedlichen Schreibrechte erzeugen.

**Abnahme** — In beiden Oberflächen einen Server ändern und deaktivieren. Unbekannte Tools bleiben gesperrt. Autoritätsnahe Server fehlen im Subagenten. Gleiche GitHub-Aktion über beide Zugänge mit identischer Policy testen. Bei unklarem Schreibresultat keine automatische Wiederholung.

## 14 · Plugin-Laufzeit und Hot-Reload

Ein Unterverzeichnis entspricht einem Paket. SDK-Manifest und zugehörigen Skill prüfen, unveränderlichen Kandidaten bilden und Tests im isolierten Worker ausführen. Freigabe an Paketinhalt und Rechte binden. Erst bei erfolgreicher Bereitschaft Toolregister und Nutzungsskill gemeinsam wechseln. Alte Aufrufe kontrolliert beenden. Drittcode nie im Gateway importieren.

**Abnahme** — Wortzähler installieren und während eines laufenden Aufrufs ändern. Defektes Paket und erweiterte Rechte ohne Freigabe lassen die bisherige Generation aktiv. Gültiges Update und Rollback wechseln Tool und Skill gemeinsam bei unverändertem Gateway-Prozess.

## 15 · Agentische Plugin-Entwicklung

Wiederholten Bedarf gegen vorhandene Tools und Skills prüfen. Ist ein Skill ausreichend, keinen Pluginbau starten. Sonst die bestehende Queue mit dem Lernjob und der Budgetreservierung verbinden. Agent erzeugt Paket, Tests und erklärenden Nutzungsskill als isolierten Entwurf. Aktivierung bleibt separat.

| Modus | Erwartung im selben Bedarfstest |
|---|---|
| Auto | Budget vor Generierung reservieren und Entwicklung ohne Bau-Rückfrage starten |
| Approval | Vorschlag dauerhaft führen, vor Go keine Codegenerierung, nach Go genau einen Lauf zulassen |
| Off | Keine Pluginvorschläge, Erinnerungen oder Entwicklungsaufrufe. Skill-Lernen folgt seinen eigenen Regeln |

**Abnahme** — Über `/ideas` verschieben, nach neuem Bedarf erneut anbieten, ablehnen und mit frischer Eigentümerbestätigung zurücksetzen. Nach Neustart fehlen Vorschläge und Sperren. Alte Buttons und Worker bleiben auch bei gleicher Kennung ungültig. Bereits installierte Plugins bleiben bestehen. Alle Fälle aus Design §14 zur Plugin-Abnahme wiederholen.

## 16 · Betrieb, Wiederherstellung und Freigabe

Die [Arbeitspakete T1–T5](first_build/tooling.md) konkretisieren Erstinstallation, Doctor, abgesicherte Reparaturen und Updates. Sie gehören zur Abnahme dieser Etappe.

1. Natives Dienstpaket und Kiri-Definition mit getrenntem Gateway und Worker aus derselben gesperrten Abhängigkeitsbasis erstellen. Identische Datenstruktur und Diagnose verwenden. Dockerfile- und Compose-Prüfungen bleiben Dateiprüfungen im Repository.
2. Je Betriebsart saubere Installation, Upgrade einer Kopie, Pause, Crash während Toolaufruf und Dreaming, Neustart und kontrolliertes Herunterfahren prüfen. Bereitschaft erst nach Recovery melden.
3. Konsistente Sicherung mit aktiver SQLite-WAL erstellen. In isolierter Datenwurzel wiederherstellen, Integrität, Rechte, FTS5 und Secret-Bindungen kontrollieren. Nach Sicherung vergessene Quellen dürfen nicht wieder erscheinen. Erst nach Prüfung Arbeit freigeben.
4. Für jedes Kriterium in Design §14 Testpfad oder manuelles Protokoll mit Revision, Umgebung, Aktion, Soll und Ist hinterlegen. Fehlende Live- oder Kiri-Nachweise als offen markieren. Keine Betriebsfreigabe bei ungeklärtem Datenverlust, ungetesteter Isolation oder fehlender Wiederherstellung.

## Prüfungen und Rückweg je PR

Wähle die passende Zeile. Die Beispiele sind Alternativen. Verwende die tatsächlichen Pfade des Arbeitspakets.

| Zeitpunkt | Lokale Prüfung | Umfang |
|---|---|---|
| Nur Dokumentation | `git diff --check` und `python3 .github/scripts/check.py "$(git branch --show-current)"` | Bei gestagten Dateien zusätzlich `git diff --cached --check`. Links in nicht erfassten Dateien wie diesem Plan separat prüfen. |
| Bestehender Adapter vor Etappe 1 | `python3 -B -m unittest discover -s tests/component -p 'test_plugin_development.py'` | Beispiel für das Vorschlagsbuch. Nur die betroffene Testdatei auswählen. |
| Implementierung ab Etappe 1 | `uv run --locked ruff check src/bloodclaw/core/turn.py` | Nur bei Bedarf. Für Typfragen stattdessen den konfigurierten Typprüfer mit dem betroffenen Pfad verwenden. Ruff in Etappe 1 als Entwicklungsabhängigkeit sperren. |
| Fertiges Arbeitspaket | `uv run --locked pytest -q -m "not live" tests/component/test_plugin_development.py` | Passende Tests und erforderliche Grenznachweise auswählen. Bei Fehlern maximal zwei erfolglose Reparaturversuche pro Ursache gemäß Regel 15. |
| Paketierung oder Installation | `uv build` und Installation des Wheels in einer frischen Umgebung | In Etappe 1 und bei betroffenen Paketgrenzen. Die Testing-Action prüft die Installation außerhalb des Checkouts nicht. |

**PR-Abschluss** — Vorhandene Ergebnisse für den fertigen Stand auswerten. [Lint](.github/workflows/lint.yml) übernimmt projektweite Ruff-Prüfungen. [Testing](.github/workflows/testing.yml) führt ab Etappe 1 mit Lockfile die Typprüfung, Offline-Tests und das vollständige Replay aus. Vorher belegt ein grüner Testing-Job nur die Repository-Prüfungen. Die gesonderten SDK- und Secret-Workflows bleiben aktiv. Übersprungene Prüfungen ausdrücklich kennzeichnen.

**Lokaler Ersatz ab Etappe 1** — Nur wenn die entsprechende CI-Prüfung für den Auftrag fehlt, die fehlenden Teile einmal am Ende ausführen. Bei fehlgeschlagener CI zuerst den konkreten Fehler untersuchen. Ein lokaler Erfolg hebt keinen fehlgeschlagenen Pflichtcheck auf.

```bash
uv sync --locked
uv run --locked ruff check . .github/scripts
uv run --locked ruff format --check . .github/scripts
if test -x .venv/bin/pyright; then .venv/bin/pyright; else .venv/bin/mypy .; fi
.venv/bin/pytest -m "not live" --ignore=tests/live
.venv/bin/bloodclaw eval run
```

Externe Dienste simulieren. Live-Tests nur nach explizitem Auftrag mit separaten Testkonten. Bei UI-Änderungen die Aktion und das sichtbare Ergebnis dokumentieren.

**Rückweg** — Vor Schemaänderungen Sicherung und Wiederanlauf an einer Kopie nachweisen. Ohne Datenänderung den betroffenen PR per Revert zurücknehmen. Bei inkompatiblem Schema Schreibzugriffe stoppen, aktuellen Bestand samt WAL sichern und die letzte kompatible Version mit verifizierter Sicherung isoliert starten. Neuere Änderungen und Löschungen vor Umschaltung abgleichen. Keine automatische Rückmigration oder erneute Ausführung unklarer Aufträge.
