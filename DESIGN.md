# DESIGN.md — BloodClaw

> **Planungsstand** — Dieses Dokument beschreibt das Sollverhalten. Eine ausführbare Version liegt noch nicht vor.

## 1. Produktidee

BloodClaw ist ein Always-On-Agent, der dauerhaft erreichbar ist, aus autorisierten Aufgaben lernen kann und sein Wissen sowie seine Fähigkeiten selbstständig pflegt. Die Programmiersprache ist **Python**. Als Inspiration dienen **OpenClaw** (Always-On, Dreaming, Harness-Modus), **Hermes Agent** (selbstlernende und selbstverwaltende Skills) und **0x1337Claw** (nur Konzeptquelle für Sicherheits-/Autonomiemodell, Freigaben, Hintergrund-Lifecycles, Kosten-/Budgetkontrolle, Beobachtbarkeit, Evidenz-/Lernjobs und Eval-Harness; keine Rust-/Upstream-Abhängigkeit). Dreaming ist zweistufig: **Idle Dreaming** lernt und pflegt in kleinen Dosen im Leerlauf, **Night Dreaming** konsolidiert nachts.

Leitprinzipien:

- **Immer verfügbar:** Der Agent läuft dauerhaft und übersteht Neustarts.
- **Lernt automatisch:** Memory und Skills werden ohne manuelle Pflege besser.
- **Nachvollziehbar:** Entscheidungen, Modellrollen, Herkunft von Erinnerungen, Skill-Versionen, Dreaming-Änderungen, Tool-Aktionsnachweise und Kosten sind sichtbar.
- **Sicher by Design:** Vertrauenswürdige Control Plane, isolierte Ausführung, Policy im Code, untrusted Input bleibt untrusted; jede Schutzschicht lehnt im Zweifel ab (fail closed).
- **Kontrollierbar:** Autonomiestufe und Freigaben sind explizit; optionale Funktionen wie Web-UI, Uncensored, MCP, Plugins und Relationship Memory sind ausdrücklich opt-in; autonome Änderungen sind prüf- und rückrollbar.
- **Ruhig im Hintergrund:** Idle Dreaming, Night Dreaming und Curator arbeiten im Leerlauf bzw. nachts, sind strikt budgetiert und blockieren keine Dialoge; Idle Dreaming ist jederzeit unterbrechbar.
- **Kostenbewusst:** Jeder Modellaufruf wird token- und kostenattribuiert; Budgets greifen vor dem Aufruf, unbepreiste Nutzung bleibt sichtbar.

**Betriebsarten:** Nativ als Dienst oder in Kiri mit getrennten Containern für Gateway und Worker. Beide verwenden dieselben Freigaben, Budgets und Datenformate (ARCHITECTURE.md, Abschnitt 14).

## 2. Oberflächen

### Terminal-UI (Pflicht)
- Lokale Steuerung und Beobachtung des Always-On-Agenten über dasselbe Gateway.
- Chat und Sessions inklusive Session Search (Discovery, Scroll, Browse), History-Ansicht mit sichtbarem Trim-Breadcrumb und Compaction-Status.
- Status: aktive Modellrollen, angefragter vs. tatsächlich bedienender Provider/Modell, gespeicherter und effektiver Thinking Mode, Fallbacks, Uncensored-Status, Autonomiestufe, aktive Budgetlage.
- Memory-Ansicht: Core (`MEMORY.md`, `USER.md`), Tagesnotizen, Herkunft, ausstehende Schreibzugriffe, Löschen/`forget`, optionaler Relationship-Memory-Graph.
- Skill-Bibliothek: Index, Inhalte, Referenzdateien, Drafts, Pending-Approvals, Historie, Diff, Restore, Pin/Lock.
- Sicherheit & Freigaben: Autonomieprofil, ausstehende/abgelehnte/abgelaufene Freigaben, Freigabe-Historie, OTP-Anforderung, Policy-/Sandbox-Blockierungen mit Grund.
- Hintergrundarbeit: Cron-Jobs, SOP-Läufe, Delegationen/Subagenten und Goals mit Status, Besitzer, letztem Lauf, nächstem Termin, Fehlern und Abbruchmöglichkeit.
- Kosten & Budgets: Tages-/Monatsverbrauch, verbleibendes Budget, `unpriced_tokens`, Aufschlüsselung nach Agent/Job/Task/Rolle, Vorwarnungen.
- Dreaming-Ansicht: Status von Idle Dreaming (aktiv/inaktiv, letzte Unit, Budget, nächster Cooldown) und Night Dreaming (Zeitplan, Phasen, Kandidaten, Dream Diary `DREAMS.md`, Erklärungen zu Promotion/Ablehnung).
- Curator-Ansicht: Nutzungsmetriken, `stale`/`archived`, Ledger, Snapshots, Dry-Run.
- Logs und Audit-Ereignisse (gefiltert nach `trace_id`, Kategorie, Agent/Task, Severity); Denkmodus und Modellrollen können, soweit erlaubt, umgestellt werden.

### Web-UI (optional)
- Standardmäßig **deaktiviert** und nur per Konfiguration einschaltbar.
- Bietet Chat, Sessions, Status, Memory-Übersicht, Skills/Workshop, Dreaming-Journal, Sicherheit/Freigaben, Hintergrundarbeit, Kosten, MCP-Manager, GitHub und Einstellungen.
- Aktivierung erfordert Authentifizierung und sichere Zugriffsbeschränkung; keine ungeschützte öffentliche Erreichbarkeit; Bindung standardmäßig Loopback.
- Ohne Aktivierung entstehen keine Web-UI-Endpunkte. Separat aktivierte Kanal-Webhooks stellen ausschließlich die jeweils benötigten Callback-Routen bereit.
- Änderungen an Modell, Thinking Mode, Autonomie, Secrets oder laufenden Aufgaben sind nur mit passender Rolle (Principal/Grants) erlaubt.

### Ersteinrichtung und Betrieb

`bloodclaw onboard` führt lokal durch Speicherort, Isolation, Eigentümer, Agentenprofil, Modell, Budget und optional einen Kanal. Vor dem Speichern die geplanten Änderungen und fehlende Voraussetzungen anzeigen. Ein erneuter Aufruf zeigt bestehende Werte redigiert und überschreibt keine Nutzerdateien. Ein erster lokaler Funktionstest verwendet synthetische Eingaben ohne kostenpflichtigen Provider.

Unter **Betrieb** zeigen TUI und aktivierte Web-UI Dienststatus, Bereitschaft, ausstehende Aufträge, älteste Wartezeit, Integrationsfehler und letzte geprüfte Sicherung. Die Detailansicht nennt je Problem Auswirkung, Fehlercode und nächsten sicheren Schritt. Eine globale Pause bleibt bis zur ausdrücklichen Wiederaufnahme sichtbar. Status und Abbruch bleiben bei voller Warteschlange bedienbar.

| Lokale CLI | Verhalten |
|---|---|
| `bloodclaw install --target native`, `bloodclaw install --target kiri` | Geprüftes Bundle nativ installieren oder Kiri-Übergabe vorbereiten. `--dry-run` zeigt den Plan. Gleicher Stand erhält vorhandene Daten. |
| `bloodclaw service status/start/stop/restart` | Jeweils eine Dienstaktion. Nativ den Dienstmanager ansprechen. Unter Kiri Status und Anleitung für den Betreiber anzeigen, niemals einen Runtime-Socket in das Gateway einbinden. |
| `bloodclaw health --json` | Lokale Zustandsabfrage. Exit 0 bei Bereitschaft, 1 bei eingeschränktem Betrieb, 2 bei blockiertem Start oder unerreichbarem Gateway. |
| `bloodclaw doctor [--deep] [--json]`, `bloodclaw doctor --fix [--dry-run]` | Nur prüfen oder Reparaturplan mit Folgen, Sicherung und Bestätigung anbieten. Keine automatische Änderung an Berechtigungen oder Konten. |
| `bloodclaw backup create`, `verify <Archiv>`, `restore <Archiv> --dry-run` | Sicherung erzeugen, prüfen bzw. Wiederherstellung isoliert proben. Alle Unterbefehle beginnen mit `bloodclaw backup`. Ohne Dry-Run ist die lokale Bestätigung vor Umschaltung erforderlich. |
| `bloodclaw update check` | Version und Kompatibilität prüfen. Installation erfordert einen separaten Betreiberauftrag. |
| `bloodclaw update status`, `bloodclaw update --dry-run --version <Version>`, `bloodclaw update apply --version <Version>` | Lokalen Stand anzeigen, Wechsel prüfen oder die angegebene Version nach Bestätigung anwenden. |

Der [Tooling-Plan](first_build/tooling.md) beschreibt den Einstieg ohne vorhandene CLI. Eine ungesetzte `ops.update.source` verhindert externe Versionsabfragen. Diagnose und Vorschau verändern keine Betriebsdaten.

### Profile und private Sitzungen

Unter **Agenten** Profile getrennt einrichten, Kanalbindung vorab mit synthetischen Eingaben prüfen und das gewählte Ziel erklären. Vor Übergabe zwischen Profilen Quell- und Zielscope sowie freigegebene Zusammenfassung anzeigen. Bei widersprüchlicher Zuordnung keine Nachricht an einen Standardagenten weiterleiten.

**Inkognito** startet einen eigenen leeren Dialog. Die normale Session bleibt unverändert. Ein dauerhaft sichtbarer Hinweis erklärt fehlende Wiederaufnahme, ausgeschaltetes Lernen, verbleibende Kostenbuchung und die Speichergrenze externer Anbieter. Inkognito ist nur auf privaten lokalen oder entsprechend abgesicherten Web-Oberflächen verfügbar. Beenden verwirft den temporären Kontext. Bereits gespeicherte Gespräche werden dadurch nicht gelöscht.

### Dateien und Browser

Bei Projektänderungen zeigt die Oberfläche die betroffenen Pfade und einen Diff. Vor dem Rollback pro Datei anzeigen, was wiederherstellbar ist und welche späteren Änderungen einen Konflikt verursachen. Chat-Undo, Skill-Rollback, Datei-Checkpoint und vollständiges Restore sind getrennte Aktionen.

Bei Anhängen Dateityp, Umfang, verarbeitete Seiten und ausgelassene Bereiche anzeigen. Fehlende OCR bei bildbasierten Seiten sichtbar kennzeichnen. Die optionale Browseransicht zeigt die freigegebene Domain, den aktiven Tab und die nächste Aktion. Nutzer können stoppen oder die Anmeldung privat übernehmen. Während der Übernahme sind automatische Eingaben, Bildschirmaufzeichnung und Modellzugriff gesperrt.

## 3. Channels

### Telegram

**Einstieg und Navigation.** Beim Start das native Menü je Bot und Sprache mit `setMyCommands` registrieren. Reihenfolge nach optionalen, bereits registrierten lokalen Einträgen ist `/new`, `/stop`, `/status`, `/model`, `/skill`, `/commands`, `/help`. Bei Registrierungsfehler Diagnose und begrenzter Retry, Texteingabe bleibt nutzbar. `/start` bietet Unbekannten nur Pairing. Berechtigte sehen den aktiven Agenten, Sessiontitel und Schnellzugriffe. Öffentlich sichtbare Menüs enthalten keine privaten Skill-Namen.

- `/commands` zeigt durchsuchbare Kategorien mit Zurück, Weiter und Schließen. `/model` führt über Provider zu paginierten Modellen, markiert die Auswahl und bestätigt den Modellauswahl für die laufende Session. `/skill` bietet Suche und Auswahl, `/skills` zusätzlich Verwaltung. Ohne Buttons nummerierte Textlisten und äquivalente Befehle anbieten.
- In Gruppen standardmäßig nur bei Erwähnung, adressiertem Befehl oder Antwort an den Bot reagieren. Gruppen-, Themen- und Absenderfreigabe getrennt prüfen. Antworten bleiben im Ursprungsthema, auch nach Neustart. Keine Ausweichzustellung in den Hauptchat. Private Bearbeitung über einen neuen autorisierten DM-Dialog ohne Weiterleitung vertraulicher Inhalte.
- Während der Arbeit Tippindikator und eine editierbare Vorschau mit Stopp-Schaltfläche. Modi `off`, `partial` (Standard), `block` und `progress`. Bei `off` nur Schlussantwort, `/stop` bleibt verfügbar. Stoppen entfernt die Schaltfläche und bestätigt den Abbruch. Bei Edit-Fehler einmalig auf finale Nachricht wechseln. Markdown als sicheres Telegram-HTML rendern, lange Inhalte an Absatzgrenzen teilen, Codeblöcke schließen und wieder öffnen. Bei Formatfehler als Klartext zustellen.
- Freigabekarte mit Tool, Risiko, gekürzter Vorschau, Ablauf und Entscheidungen. Nach Entscheidung oder Timeout Karte aktualisieren und Buttons entfernen. Bei fehlenden Buttons nur gebundene Freigabebefehle auf autorisierter interaktiver Route zulassen.

- Nachrichten empfangen und beantworten; Session-Zuordnung pro Chat/Thread.
- Sprach- und Audionachrichten über `STT` verstehen, Antworten optional über `TTS` ausgeben.
- Unbekannte Absender werden per Pairing oder Allowlist freigegeben; Gruppennachrichten und Themen gelten als untrusted, bis Absender bzw. Gruppe/Thread explizit allowlistet sind.
- Tool-Freigaben werden im auslösenden Chat mit Inline-Buttons eingeholt (Approve/Deny/Always, soweit erlaubt); Preview-Argumente sind auf `approval_preview_chars` gekürzt.

### Signal
- Nachrichten empfangen und beantworten; Session-Zuordnung pro Kontakt/Gruppe.
- Sprach- und Audionachrichten über `STT` verstehen, Antworten optional über `TTS` ausgeben.
- Unbekannte Kontakte werden per Pairing oder Allowlist freigegeben; Gruppennachrichten gelten als untrusted, bis Absender bzw. Gruppe explizit allowlistet sind.
- Tool-Freigaben werden im auslösenden Chat per Token-Antwort eingeholt (`<token> approve|deny|always`); ein nicht beantworteter oder nicht zustellbarer Prompt gilt als Ablehnung.

### WhatsApp

Über die offizielle Business Platform einrichten. Direktnachrichten und freigegebene Medien im bestehenden Gespräch beantworten. Vor Versand geltende Nachrichtenfenster und Vorlagenpflicht prüfen. Wenn eine zulässige Vorlage fehlt, Versand blockieren und Grund anzeigen. Kein persönlicher WhatsApp-Web-Login.

### Slack

Je Workspace eine App-Installation verbinden. Direktnachrichten und Erwähnungen in freigegebenen Channels unterstützen. Im Ursprungsthread antworten. Für Aktionen interaktive Schaltflächen verwenden. In gemeinsam genutzten Channels externe Mitglieder separat autorisieren.

### Discord

Bot je Server und Kanal freigeben. Direktnachrichten, Erwähnungen, Threads und native Slash-Befehle unterstützen. Ohne Zugriff auf freie Nachrichtentexte nur verfügbare Interaktionen anbieten. Antworten mit verzögerter Verarbeitung quittieren und anschließend im gleichen Kontext abschließen. Keine ungewollten Rollen- oder Massenmentions.

### XMPP

Eigenes Konto und erlaubte Kontakte bzw. Konferenzräume konfigurieren. Direktchat und adressierte Raumbeiträge getrennt behandeln. Für Clients, die Slash-Eingaben selbst auswerten, den Textpräfix `!bc ` anbieten. Anonyme Raumteilnehmer dürfen keine Freigaben erteilen.

### Matrix

Homeserver und dediziertes Gerät einrichten. Direktnachrichten, Räume und Threads unterstützen. Beitritte nur nach expliziter Freigabe. In verschlüsselten Räumen ausschließlich bei funktionsfähiger Ende-zu-Ende-Verschlüsselung und geprüftem Gerätevertrauen antworten. Fehlende Schlüssel sichtbar melden, niemals unverschlüsselt ausweichen.

### Threema

Dedizierte Threema-Gateway-ID im Ende-zu-Ende-Modus einrichten. Direktnachrichten und unterstützte Medien zulassen. Bei geändertem Empfängerschlüssel bis zur erneuten Prüfung sperren. Fehlende Versandguthaben sichtbar melden. Keine automatische Zustellung über andere Kanäle.

### E-Mail über IMAP

Konto, TLS-Server, Authentifizierungsreferenz und Ordner auswählen. Standardmäßig nur neue E-Mails lesen und in einer getrennten Postfachansicht bereitstellen. Unbekannte Absender quarantänisieren. Nur ausdrücklich erlaubte Inhalte für Zusammenfassungen oder Antwortentwürfe an freigegebene Modelle senden. E-Mail ist keine interaktive Freigabefläche. IMAP allein genügt für den Lesebetrieb.

SMTP-Versand separat aktivieren und prüfen. Vor jeder Zustellung Entwurf mit Absender, An, CC, BCC, Betreff, Nachricht und Anhängen auf einer autorisierten interaktiven Oberfläche bestätigen. Abweichendes Reply-To hervorheben. Ohne SMTP bleibt der Entwurf lokal. Im Postfach nichts automatisch löschen, verschieben oder als gelesen markieren.

### Gemeinsame Kanalverwaltung

In TUI und aktivierter Web-UI unter **Einstellungen → Kanäle** Konten hinzufügen, prüfen, aktivieren, pausieren und entfernen. Status zeigt Verbindung, letzte Synchronisation, verfügbare Funktionen, Zustellfehler und nächsten Versuch. Empfang und Versand getrennt prüfen. Testnachrichten nur nach ausdrücklicher Bestätigung. Pausieren stoppt Empfang, Versand und Wiederverbindung. Offene Aufträge und ausstehende Nachrichten vor Entfernen anzeigen.

Für Telegram, Slack und Discord gebundene Buttons, für Signal, WhatsApp, XMPP, Matrix und Threema einmalige Token-Antworten in autorisierten privaten Chats anbieten. Fehlt eine sichere interaktive Antwortmöglichkeit, nur eine explizite Approver-Route zulassen, andernfalls ablehnen. Gruppenfreigabe ersetzt keine persönliche Berechtigung.

Alle Kanäle nutzen denselben Agentenkern. Ein Gespräch kann in der TUI begonnen und über einen Kanal fortgesetzt werden, sofern Sessions verknüpft sind. Ausgehende Kanalantworten durchlaufen den Leak-Detector, der Zugangsdaten vor Zustellung redigiert. Freigaben können über eine explizit konfigurierte Approver-Route an einen anderen Kanal/Empfänger geleitet werden (Details Abschnitt 6); ohne erreichbaren Approver wird abgelehnt. Hintergrund-Lernbenachrichtigungen in Kanälen sind standardmäßig aus und optional aktivierbar.

## 4. Modellrollen und Bedienung

| Rolle | UX-Aufgabe |
|---|---|
| **Primary** | Standardantworten und Aufgaben. |
| **Fallback** | Zeigt die geordnete Ersatzliste für Primary und den tatsächlich verwendeten Kandidaten. |
| **Utility** | Hilfsaufgaben wie Zusammenfassen, Umformatieren sowie Review-/Curator-Hilfsläufe. |
| **Embedding** | Semantische Suche in Memory und Skills. |
| **Decision** | Klassifikation und Routingempfehlung ohne Freigaberecht. |
| **Uncensored** | Nur nach `/uc` oder `/uncensored` in der Session aktiv. |
| **STT** | Sprache zu Text. |
| **TTS** | Text zu Sprache. |

**Uncensored-Verhalten:**
- Standardzustand: **aus**.
- `/uc` oder `/uncensored` schaltet die Rolle für die aktuelle Session ein oder aus.
- Der aktive Zustand wird in TUI und optionaler Web-UI klar angezeigt und im Audit-Log vermerkt.
- Neue Sessions starten wieder im Standardzustand (aus).
- Uncensored umgeht keine Tool-, Policy- oder Sicherheitsgrenzen.

**Provider-Routing und Transparenz:**
- Provider sind als Profile mit Modell, deklarierten Capabilities (Tools, Vision, Reasoning-Stufen, Streaming, Kontextfenster, Embeddings), Limits und Credentials-Referenz konfiguriert. Nicht deklarierte/inkompatible Fähigkeiten werden nicht angenommen.
- Jede Modellrolle nutzt eine geordnete Fallback-Kette. Ein Fallback wird im Status und in Logs sichtbar als solcher gekennzeichnet; angefragter und tatsächlich bedienender Provider/Modell erscheinen getrennt.
- Abgebrochene Aufrufe werden nie wiederholt; nach sichtbarer Ausgabe oder ausgeführten Tool Calls wird kein Request erneut gesendet. Fehler werden nach Klasse behandelt (Auth, Rate-Limit, Timeout, Kontextüberlauf, Provider-/Policy-Fehler).
- Kontextbudget und Trimmen richten sich nach dem tatsächlich gewählten Provider/Modell; passt ein Request trotz Trimmen nicht ins Kontextfenster, scheitert er vor dem Dispatch mit klarer Meldung.
- Benannte Zusatzrouten (z. B. `light`) sind explizit deklariert; ein Modellwechsel dorthin braucht die Freigabe des Agentenprofils. Subagenten können optional auf einer deklarierten Route laufen, bleiben aber in Identität, Policy und Memory-Allowlist des Elternlaufs.

### 4.1 Modellverwaltung

In TUI und aktivierter Web-UI unter **Einstellungen → Modelle**. Die CLI bietet `bloodclaw models list`, `status`, `scan` und `test` mit denselben Berechtigungen. Der Katalog aus ARCHITECTURE.md §5 ist die gemeinsame Quelle.

1. **Anbieter hinzufügen.** Vorlage oder eigenen Endpoint wählen, Region, Tarif, Protokoll und Authentifizierung festlegen. Eine bestehende Secret-Referenz auswählen oder lokal anlegen. Weitere Profile desselben Dienstes sind möglich. Eine verbundene GitHub-App oder eine vorhandene CLI-Anmeldung aktiviert kein Modell.
2. **Modelle finden.** Profile, Modell-IDs und Aliase durchsuchen. Nach Rolle, lokal/API, Kontext, Preis, Tools, Vision, Thinking, Streaming und Verfügbarkeit filtern. Konfigurierte, noch nicht geprüfte und gesperrte Modelle mit Ursache unterscheiden. Manuelle IDs erlauben. Letzte Aktualisierung und Kosten eines optionalen Testaufrufs anzeigen.
3. **Als Rolle verwenden.** Für jedes Modell alle kompatiblen Rollen und Hilfsaufgaben anzeigen. Erstes Modell und geordnete Ersatzliste festlegen. Vor dem Speichern Herkunft der Wahl, Datenziel, erwartete Kosten und inkompatible Funktionen anzeigen. Änderungen auf Session, Agent oder globalen Standard begrenzen. Separater Reset pro Ebene mit Vorschau der danach wirksamen Route.
4. **Lokale Modelle.** Modellordner importieren oder Download bestätigen. Größe, Lizenz, Prüfergebnis, Laufzeit, CPU/GPU, Speicherbedarf und Zustand anzeigen. Laden, testen, entladen und nach Prüfung abhängiger Rollen entfernen. Pro Rolle rein lokalen Betrieb ohne Netzwerk erzwingen können.
5. **Status.** Gewähltes und tatsächlich verwendetes Modell, Anbieterprofil, Laufzeit, Datenziel, Grund und Dauer des letzten Fallbacks, Kontingent soweit bekannt und Kosten anzeigen. Kontoidentitäten und Schlüssel bleiben verborgen. Bei Wechsel zum externen Dienst die betroffenen Datenarten benennen.

**Im Chat** führt die Auswahl von der Rolle über Anbieter zu paginierten Modellen. Telegram bietet Zurück, Weiter, Status und Default. Ohne Buttons funktioniert derselbe Ablauf per Text. Modellnamen und Aliase bleiben bei Katalogänderungen eindeutig. Eine alte Auswahlkarte darf keine geänderte Zuordnung aktivieren. Neue Sessions übernehmen den Agentenstandard. Ein Wechsel des Chatmodells lässt Spezialrollen und Websuche unverändert.

### 4.2 Unabhängige lokale und entfernte Modelle

Beispiel für einen Laptop mit externem Chatmodell und lokal verarbeiteten Hilfsaufgaben. Die Kombination ist frei wählbar und kein Installationsstandard.

| Aufgabe | Beispielwahl | Optionale Alternative |
|---|---|---|
| Primary | OpenCode Go mit einem freigegebenen Chatmodell | DeepSeek API als expliziter Fallback |
| Decision | Quantisierter ONNX-Klassifikator auf CPU | API-Modell mit festem Ausgabeschema |
| Embedding | Lokaler mehrsprachiger ONNX-Encoder | DeepInfra mit eigenem kompatiblen Index |
| STT | Lokales Whisper-Modell | Explizit erlaubte Transkriptions-API |
| TTS | Lokale deutsche Piper-Stimme | Freigegebene Stimme über ElevenLabs |

Die Eingabe einer Sprachnachricht kann lokal transkribiert werden, während der Text anschließend an ein externes Chatmodell geht. Die Oberfläche zeigt beide Datenwege getrennt. Für vollständig lokalen Betrieb müssen auch Chat, Hilfsaufgaben und Fallbacks lokal gebunden sein. Bei ausgeschalteter TTS bleibt die Textantwort erhalten.

## 5. Thinking Modes

| Modus | Erwartetes Verhalten |
|---|---|
| **Off** | Sofort antworten, kein zusätzlicher Denkaufwand, soweit Modell/Route dies zulassen. |
| **Low** | Kurze Überlegung, schnelle Antwort, geringes Budget. |
| **Moderate** | Ausgewogene Standardeinstellung für die meisten Aufgaben. |
| **High** | Gründlichere Planung und Prüfung bei komplexen Aufgaben. |
| **Max** | Maximale Sorgfalt, mehr Prüfschritte und höheres Zeit-/Kostenbudget. |
| **Ultra** | Harness-Modus wie bei OpenClaw: höchster unterstützter Aufwand plus Plan-/Ausführungs-/Verifikationsschleife und optionale Subagenten-Orchestrierung. |

**Verhalten und Auflösung:**
- Der Modus wird pro Nachricht (Inline-Direktive) oder pro Session gewählt und in der Oberfläche angezeigt.
- Auflösungsreihenfolge: Inline-Direktive → Session-Override → Agent-Default → Modell-Default → globaler Default → Provider-Fallback.
- Eine explizit angeforderte, nicht unterstützte Stufe wird mit einer klaren Meldung abgelehnt; eine geerbte/gespeicherte Stufe wird auf die nächste unterstützte Stufe begrenzt.
- Ein Modellwechsel behält die gespeicherte Präferenz; die effektive Stufe wird passend zum neuen Modell gewählt. Bei Abweichung zeigt `/status` beide Stufen.
- `Ultra` gewährt keine zusätzlichen Werkzeuge oder Rechte. Es macht Nicht-Reasoning-Modelle nicht zu Reasoning-Modellen.
- Höhere Modi dürfen bei einfachen Aufgaben nicht unnötig Ressourcen verbrauchen; der Agent darf innerhalb des gewählten Modus sparsam arbeiten.

## 6. Autonomie, Freigaben und Sicherheit

### 6.1 Autonomiestufen (Risk-Profile)

Jeder Agent nutzt ein benanntes Risk-Profil:

| Stufe | Was der Agent darf | Typische Nutzung |
|---|---|---|
| **`readonly`** | Nur beobachtende Tools ohne Seiteneffekt: Dateien lesen/listen, Memory-/Web-Suche, `http GET`, Zeit. Schreiben/Shell/mutierende Aktionen werden abgelehnt. | Öffentliche Q&A, Analyse, Prüfung einer neuen Tool-Konfiguration |
| **`supervised`** (Standard) | Low-Risk (Lesen, Suche, GET) läuft automatisch; Medium-Risk (`file_write` im Workspace, Shell mit erlaubten Befehlen, `http POST` auf erlaubte Domains) fragt den Bediener; High-Risk (unbekannte/verbotene Befehle, Schreiben außerhalb des Workspace, destruktive Muster) wird blockiert. | Normalbetrieb |
| **`full`** | Nicht durch `always_ask` gedeckte Tools laufen ohne Rückfrage. `always_ask`, `forbidden_paths`, `forbidden_commands` und die Sandbox bleiben in Kraft. | Vertrauenswürdige lokale Entwicklungs-/SOP-Läufe |

**Per-Tool-Overrides:**
- `auto_approve`: Tools, die ohne Rückfrage laufen (auch unbeaufsichtigt).
- `always_ask`: Tools, die immer freigabepflichtig sind; `always_ask` sticht `full`, `auto_approve` und Session-„Always“-Grants. `"*"` deckt alle Tools ab.
- `excluded_tools`: Tools, die dem Modell auf dieser Fläche gar nicht angeboten werden. Ein Per-Channel-`excluded_tools` gilt nur für diese Oberfläche, auch unter `full`, und wird an kanalgestartete Delegationen/Subagenten vererbt; Arbeit, die den Ausschluss nicht tragen kann, wird dort abgelehnt (außer explizit erlaubt).
- `allowed_tools`/`deny_all_tools` können die Tool-Fläche weiter verengen.

### 6.2 Freigaben in der Bedienung

- Standardmäßig erscheint eine Freigabeanfrage im auslösenden Chat (Telegram-Buttons, Signal-Token, TUI-Dialog, optionale Web-UI) mit gekürzter Argumentvorschau (`approval_preview_chars`, Standard 80, max. 500).
- Optional routet `approval_route` Freigaben an einen anderen Kanal/Empfänger (`approver_channel`, `approver_recipient`). Dann wird nur diese Route gefragt, nie der Ursprungskanal.
- **Timeout = Ablehnung** (Standard 120 s). Bei fehlendem oder unerreichbarem Approver bzw. nicht interaktiver Zielroute wird abgelehnt. Kein automatischer Rückfall auf den Ursprungskanal.
- **Unbeaufsichtigte Läufe** (Cron, Heartbeat, Headless-SOP, Subagenten/Delegation, Idle/Night Dreaming, Lernjobs) erteilen sich nie selbst Freigaben: Was nicht automatisch erlaubt ist, wird vor der Ausführung abgelehnt. Nur beaufsichtigte Delegation darf die Zielroute verwenden. Session-Grants werden nicht vererbt.
- Blockierungen, Ablehnungen und Timeouts werden dem Modell als Tool-Fehler mit verständlichem Grund zurückgegeben und in TUI/Log sichtbar gemacht; sie sind keine Tool-Receipts.

### 6.3 Pfad-, Shell-, Sandbox- und Netzwerkregeln (nutzersichtbar)

- Der Agent arbeitet standardmäßig nur im Workspace (`workspace_only = true`) plus explizit erlaubten `allowed_roots`. Bestimmte System- und Credential-Pfade (z. B. `~/.ssh`, `~/.gnupg`, `~/.aws`, `~/.config`) sind immer gesperrt; der spezifischste Pfad-Treffer gewinnt, Verbote gewinnen bei Gleichstand, Symlinks werden vor Prüfung aufgelöst.
- Shell-Befehle müssen zur Allowlist passen (strikt, wenn nicht leer), dürfen nicht auf der Verbotsliste stehen und den Validator passen. Inline-Interpreter-Ausführung (`python -c`, `node -e` u. Ä.) ist blockiert; Skripte müssen reviewbare Dateien sein.
- Der Tool-Prozess erhält eine minimale Umgebung; Geheimnis-Variablen werden nie automatisch durchgereicht.
- Tool-Ausführung läuft standardmäßig in getrennter OS-Umgebung (eigener Benutzer/Container, z. B. Bubblewrap/Systemd-Service); optionale Sandbox-Backends (Landlock, Firejail, Bubblewrap, Seatbelt) sind Defense-in-Depth. Ist die konfigurierte Isolation nicht verfügbar, wird der Aufruf abgelehnt statt ungesandboxt ausgeführt.
- Netzwerkzugriff ist standardmäßig aus; erlaubte Domains kommen aus Allowlists, private/Link-Local-/Metadaten-Ziele sind blockiert, sofern nicht ausdrücklich erlaubt.

### 6.4 Zusätzliche Schutzgates und Nachweise

- **OTP-Gating:** Für ausgewählte Aktionen kann ein kurzlebiger Einmalcode verlangt werden (ratenbegrenzt, nicht wiederverwendbar, fail closed).
- **Prompt-Injection-Guard:** Prüft Modellausgaben vor Tool-Aufrufen auf bekannte Injektionsmuster und blockiert/eskaliert verdächtige Aufrufe.
- **Leak-Detector:** Prüft ausgehende Kanalantworten auf Zugangsdaten (deterministische Muster, optional Hoch-Entropie-Heuristik mit `sensitivity`) und redigiert vor Zustellung.
- **Tool-Receipts:** Erfolgreiche Tool-Aufrufe können mit einem HMAC-SHA256-Receipt (flüchtiger In-Memory-Key) an das Ergebnis angehängt werden, damit fabrizierte Tool-Behauptungen auffallen. Receipts entstehen nur bei Erfolg, sind kein Audit-Log, keine Freigabe und kein persistenter Beweis; sie ersetzen keine Verifikation.
- **Device-/Pairing-Guard:** Kanal-Pairing und optionales Device-Pairing schützen vor gestohlenen Zugangsdaten.

### 6.5 Geräte per SSH

Unter **Einstellungen → Geräte → SSH-Gerät hinzufügen** wählt der Betreiber Alias, Ziel, Konto und vorhandene Schlüsselreferenz. Die Oberfläche führt durch Hostschlüsselvergleich und Verbindungstest. Sie zeigt getrennt, ob der Host verifiziert, die Anmeldung möglich und der isolierte Worker einsatzbereit ist. Ein normales SSH-Ziel ohne Worker bleibt für Tools gesperrt.

- **Bei Bedarf** speichert das Gerät über Neustarts hinweg. **Dauerhaft verbunden** hält zusätzlich den Transport aktiv und verbindet nach Netzausfällen erneut. **Trennen** deaktiviert auch den automatischen Wiederanlauf. **Entfernen** zeigt abhängige Jobs und fragt vor dem Löschen nach. Betroffene Jobs bleiben blockiert, bis sie ausdrücklich neu zugeordnet werden.
- Die Geräteansicht zeigt Alias, Modus, Verbindungszustand, letzte erfolgreiche Prüfung, nächsten Versuch und redigierten Sperrgrund. Geräteverwaltung und Hostschlüsselwechsel bleiben lokal.
- **Einmalige Auswahl:** Im privaten Chat öffnet `/devices` eine gefilterte Liste. In der TUI wird der Alias als bearbeitbarer Zielhinweis eingefügt. Telegram zeigt nach Auswahl eine Vorschau mit Ziel, Aufgabe, Senden und Abbrechen. Ohne Buttons funktioniert `/devices use <alias> <Aufgabe>`. Abbruch, Ablauf oder Sessionwechsel verwerfen die Auswahl. Eine geänderte Auswahl muss erneut validiert werden. Keine Übernahme in die nächste Nachricht.
- Beispiel mit dem Alias `labor` und der Aufgabe „Zeige den freien Speicherplatz“. Die Freigabekarte benennt Ziel, Operation, Arbeitsverzeichnis und Risiko. Das Ergebnis nennt das tatsächlich verwendete Gerät. Bei Nichterreichbarkeit gibt es eine Fehlermeldung. Der lokale Workspace und die Chat-Voreinstellungen bleiben unverändert.

### 6.6 Secret-Manager

**Einstellungen → Secrets** in der lokalen TUI zeigt ausschließlich berechtigte Handles, Typ, Speicher, Verbraucher, Gültigkeit, letzte Prüfung und Rotationsbedarf. Aktionen sind Anlegen, Referenz verbinden, Testen, Rotieren, Sperren und Entfernen. Eingabe ausschließlich im geschützten lokalen Dialog ohne Echo, History oder Klartextvorschau bzw. direkt beim externen Anbieter. Kein Anzeigen oder Kopieren gespeicherter Werte.

Vor Rotation oder Sperre betroffene Geräte, Kanäle und Provider anzeigen. Nach Sperre lokale Wirkung und Bestätigung des externen Widerrufs getrennt ausweisen. Bei gesperrtem Speicher gezielt zur Entsperrung am Betreibergerät führen. Chat, Telegram und Signal fordern niemals zur Eingabe von Zugangsdaten auf. Fehlgeleitete Eingaben vor Session-Speicherung und Modellaufruf abfangen und zur Rotation auffordern.

### 6.7 Websuche und Seitenabruf

Unter **Einstellungen → Websuche** Profile für Tavily, Parallel, Brave, Context.dev und DeepSeek anlegen, testen und Primäranbieter sowie optionalen Ersatz wählen. Kein Anbieter ist vorgegeben. Die Standardkombination wird nur durch berechtigte Konfigurationsänderung geändert. Unter **Secrets** pro Profil eine native Bindung oder optional einen Bitwarden-Login per stabiler Eintragskennung wählen. Gesperrte Bindungen zeigen eine lokale Handlungsanweisung, niemals ein Eingabefeld für Schlüssel im Chat.

In TUI, autorisierten interaktiven Chats und optionaler Web-UI öffnet `/search` die Anbieterliste mit Profiltyp, Verfügbarkeit, Standard, aktueller Rolle und Cooldown. Alle für den Absender konfigurierten Profile einschließlich momentan nicht verfügbarer anzeigen, keine geheimen Details. Auswahl über Buttons oder Text. Telegram verwendet eine eigene Auswahlkarte mit Primär, Fallback und Default. Die Kurzmenüfolge bleibt erhalten. Wahl und Reset kosten keinen Suchaufruf. Default entfernt beide Sitzungswerte und folgt auch künftigen Änderungen des Standards. Im gemeinsamen Chat dürfen nur zur Sessionverwaltung Berechtigte die Auswahl ändern.

Beispiel mit Brave als Standard und Tavily als Fallback. `/search use parallel` setzt für diesen Chat Parallel vor Tavily. `/search fallback deepseek` ersetzt das Fallback. `/search default` stellt Brave vor Tavily wieder her. `/search query Python asyncio` sucht nach Quellen. `/fetch https://example.com/` liest eine freigegebene Seite direkt. Ergebnis und Fehlermeldung unterscheiden Suche, Seitenabruf und Anbieterwechsel.

## 7. Automatisches Memory-Management

### 7.1 Tiers und Ablage

Bei der ersten privaten Einrichtung fragt der Assistent nach Name, Ton, Emoji und Nutzerpräferenzen. Vor dem Speichern zeigt er die Änderungen je Datei. Überspringen und späteres Fortsetzen sind möglich. Die Workspace-Ansicht zeigt für jede berechtigte Datei Zweck, Ladezustand, Kürzung und Revision gemäß ARCHITECTURE.md §14. Personaanpassungen gelten ab der nächsten Session. Private Core-Inhalte erscheinen ausschließlich im dafür freigegebenen privaten Hauptkontext.


| Tier | Datei/Quelle | Verhalten |
|---|---|---|
| **Instructions** | `AGENTS.md` u. a. | Immer gültige Regeln; vom Betreiber gepflegt |
| **Curated Core** | `USER.md`, `MEMORY.md` | Klein, kuratiert, zu Sessionbeginn als Frozen Snapshot geladen |
| **Episodic** | `memory/YYYY-MM-DD.md`, Session-Transkripte | Unbegrenzt durchsuchbar; Details und Rohkontext |
| **Prospective** | Standing Intents, Cron-Jobs | Werden bei Auslöser/Fälligkeit aktiv |

- `USER.md` enthält stabile Präferenzen als `Always`-/`Never`-/`Prefer`-Anweisungen; alte widersprüchliche Einträge werden ersetzt.
- `MEMORY.md` enthält langlebige Fakten und Entscheidungen, keine Transkripte.
- Tagesnotizen nehmen Details auf; nur Langlebiges wird in den Core verschoben.
- Memory-Dateien sind editierbare Markdown-Dateien; der Agent kann sie über das Memory-Werkzeug (`add`, `patch`, `remove`) pflegen.

### 7.2 Erfassen und Schreiben
- Nach Gesprächen und Aufgaben werden potenziell relevante Fakten, Präferenzen, Entscheidungen und Erfahrungen automatisch extrahiert.
- Vor einer Compaction läuft ein stiller Memory-Flush, der wichtige Inhalte in Tagesnotizen sichert; ein Fehlschlag blockiert die Compaction nicht.
- Der Core wird zu Sessionbeginn eingefroren, damit der Prompt-Cache stabil bleibt. Änderungen werden sofort gespeichert und sind über Werkzeuge sichtbar, im Systemprompt aber erst nach neuer Session oder Compaction.
- `/new` setzt eine natürliche Sessiongrenze: Der aktualisierte Core wird geladen, die Session wird kürzer und die Lernschleife aus Erinnern, Nachschlagen und Lernen greift.
- **Core-Budgets (Startwerte, konfigurierbar):** `MEMORY.md` 2.200 Zeichen, `USER.md` 1.375 Zeichen. Läuft ein Schreibzugriff über das Budget, meldet das Werkzeug einen Fehler; der Agent muss selbst verdichten oder entfernen. Es werden nie still Einträge verworfen.

### 7.3 Abruf
- **Abruf:** Sessionstart lädt den Core ohne Modellaufruf. Die Volltextsuche funktioniert ohne Modell. Bei aktiver semantischer Suche wird der Query-Vektor über die konfigurierte Embedding-Route erzeugt. Das Ranking nutzt Relevanz, Alter (Halbwertszeit 30 Tage) und Wichtigkeit (1–10).
- **Trigger:** Core-Einträge können Trigger-Begriffe tragen; passende Einträge werden als versteckter Kontext eingeblendet, maximal drei pro Turn.
- **Aktives Nachschlagen:** Verweist die Nachricht auf Vergangenes und liefert die Standardsuche keinen starken Treffer, läuft eine tiefere Suche vor der Antwort (konfigurierbar `auto`/`always`/`off`).
- **Projektbezug:** Erinnerungen werden mit dem aktuellen Git-Projekt getaggt und bei der Suche bevorzugt; projektübergreifend gelten `USER.md` und Standing Intents.

### 7.4 Session Search
- Nur persistente Sessions im autorisierten Scope werden per Volltextindex durchsucht. Inkognito bleibt ausgeschlossen.
- Der Agent kann gezielt suchen (Discovery), um eine Fundstelle scrollen (Scroll) oder recent Sessions durchblättern (Browse).
- Rückgaben enthalten echte Nachrichten statt LLM-Zusammenfassungen; standardmäßig werden Nutzer- und Assistentenrollen durchsucht, Tool-Ausgaben nur auf Wunsch.
- Die Suche ist schnell, ohne Modellkosten und füllt die Lücke zwischen begrenztem Core und unbegrenzter Historie.

### 7.5 Herkunft, Vertrauen und Genehmigung
- Jeder Eintrag trägt eine Herkunft: `owner`, `agent`, `untrusted` oder `system`.
- `untrusted` (Web, Fremdinhalte, Tool-/Netzwerkausgaben) und `system` (Cron, Heartbeat) werden nie automatisch in den Curated Core befördert; Textinhalt kann die Herkunft nicht ändern.
- Optionales `memory.write_approval` stagt Schreibzugriffe aus Vorder- und Hintergrundläufen zur Prüfung.
- Nutzer können in TUI und optionaler Web-UI einsehen, was der Agent erinnert, Einträge korrigieren, löschen oder per `forget` entfernen. `forget` verhindert außerdem, dass vergessene Sessions erneut eingelesen werden, und invalidiert abgeleitete Evidenz sowie offene Lernjobs zu diesen Quellen.
- Lernbenachrichtigungen (`off`/`on`/`verbose`) steuern, ob und wie ausführlich der Agent über automatische Memory-/Skill-Änderungen informiert.
- Memory ist kein Policy-Mechanismus: Harte Grenzen werden durch Rollen, Freigaben und Sandbox durchgesetzt.

### 7.6 Payload-Grenzen und Relationship Memory
- Nur eine explizite Memory-Schreiboperation erzeugt dauerhaftes Memory. Tool-Ergebnisse, Dateiinhalte, Medien, Logs, Kostenzeilen und History sind kein Memory; gespeicherte Nutzlasten sind begrenzt und Kürzungen sichtbar.
- **Relationship Memory (Knowledge Graph)** ist ein optionales, standardmäßig deaktiviertes Modul für strukturiertes Beziehungswissen (Knoten und gerichtete Kanten, z. B. Workflows, Rollen, Systeme, Fähigkeiten). Erfassung nur explizit über das `knowledge`-Werkzeug (`capture`, `relate`); Aktivierung importiert nie automatisch Gespräche, Dateien oder Kanaldaten. Einträge sind agent-scoped, herkunftsmarkiert und über `forget` löschbar.
- Sessions, History und Langzeit-Memory haben getrennte Eigentümer: Ein Session- oder Tool-Datensatz wird erst durch einen expliziten Memory-Schreibvorgang (oder autorisierten Dreaming-Pfad) zu Memory.

### 7.7 Session-Historie und Compaction
- **Whole-Turn-Retention:** Token-Budget und Turn-Limit kürzen nur ganze Nutzer-Turns; Tool-Aufruf und Tool-Ergebnis werden nie getrennt, der neueste vollständige Turn bleibt bei Limit 0 erhalten, führende Systemnachrichten bleiben bewahrt.
- **Sichtbare Kürzung:** Beim Trimmen erscheint ein Breadcrumb-Hinweis im Kontext („frühere Nachrichten wurden gekürzt“) und ein `HistoryTrimmed`-Ereignis mit Anzahl verworfener Nachrichten, verbleibender Turns und Grund (Budget oder Turn-Limit) in UI/Logs. Kürzung ist nie still.
- **Kontextbudget:** Das Budget richtet sich nach dem gewählten Provider/Modell (`max_context_tokens`/`context_compact_ratio`, gedeckelt durch die Modellkapazität). Passt ein Request trotz Trimmen nicht, scheitert er vor dem Dispatch mit klarer Meldung.
- **Summary-Compaction:** Optional ersetzt eine token-begrenzte, abbrechbare und kostenattribuierte Zusammenfassung ältere Turns; sie zählt als Trim und tritt an die Stelle des Breadcrumbs. Schlägt sie fehl, wird sichtbar whole-turn-getrimmt.
- **`keep_tool_context_turns` (Standard 2):** Ältere Tool-Ausgaben werden nur im Provider-Request durch kompakte Platzhalter kollabiert; das gespeicherte Transkript bleibt vollständig und durchsuchbar.
- Vor jeder Compaction läuft der Memory-Flush; `/new` lädt den aktualisierten Memory-Snapshot.

## 8. Skills: selbstlernend und selbstverwaltend

### 8.1 Format und Progressive Disclosure

**Manueller Editor.** In TUI und optionaler Web-UI unter Skills → Neu oder Bearbeiten. Im privaten Telegram-Dialog über `/skills create <slug>` oder `/skills edit <slug>`. Der Assistent fragt Beschreibung, Anweisungen und optionale Referenzen einzeln ab. Er zeigt vor Veröffentlichung den vollständigen Diff einschließlich entfernter Dateien, Prüfhinweise und Basisversion. Zur Auswahl stehen Entwurf speichern, veröffentlichen und abbrechen. Abbruch lässt die aktive Fassung unverändert. Entwürfe sind privat und nicht aufrufbar.

Eine Kennung bleibt beim Bearbeiten stabil. Für Umbenennungen Kopie mit neuer Kennung anlegen und alte Fassung separat archivieren. Fremde oder gebündelte Skills zuerst ausdrücklich adoptieren oder als eigenen Entwurf kopieren. Gesperrte Skills bleiben für Agenten schreibgeschützt. Skripte beim Speichern nie ausführen. Rollback zeigt einen Diff und veröffentlicht nach Prüfung eine neue Revision. Manuelle Pflege bleibt auch bei abgeschaltetem automatischem Lernen verfügbar.

- Skills sind Verzeichnisse mit `SKILL.md` (YAML-Frontmatter + Markdown) und optional `references/`, `templates/`, `scripts/`, `assets/`.
- `name` ist ein eindeutiger Slug (1–63 Zeichen, Kleinbuchstaben/Ziffern/Bindestriche), `description` kurz (Ziel ~160 Zeichen, max. 1.024 Bytes).
- **Stufe 0:** Index aus Name, Kurzbeschreibung und Ort; nur dieser Index steht im Prompt.
- **Stufe 1:** `SKILL.md` wird bei Bedarf geladen.
- **Stufe 2:** einzelne Referenzdatei wird bei Bedarf geladen.
- So bleiben viele Skills token-effizient nutzbar; Support-Dateien kosten nichts, bis sie gebraucht werden.

### 8.2 Wann gelernt wird
- Nach komplexen Aufgaben (Richtwert 5+ Tool-Aufrufe), nach Sackgassen mit gefundenem Ausweg, nach Nutzerkorrekturen und bei neuartigen Workflows.
- **`/learn [Quelle|Fokus]`:** erstellt oder aktualisiert einen Skill aus Gespräch, Pfad, URL oder Notizen. Große Quellen werden als Knowledge-Base-Skill mit schlanker `SKILL.md` und thematischen `references/`-Dateien aufgebaut; erneutes `/learn` erweitert bestehende Skills statt Duplikate anzulegen.
- **Idle-Dreaming-Session-Review:** prüft die Konversation im Leerlauf inkrementell nach und speichert, was im Turn nicht gelernt wurde.
- **Curator (Night Dreaming, opt-in):** kann überlappende agent-erstellte Skills zu Umbrella-Skills konsolidieren.

### 8.3 Idle-Dreaming-Session-Review
- Die Session-Review ist eine Unit des Idle Dreaming (Abschnitt 9.1) und prüft inkrementell nur das noch nicht reviewte Delta der aktuellen bzw. jüngsten Session seit dem letzten Cursor.
- Sie wird nach einer Schwelle von Modellaufrufen (Startwert 10) und kurzem Leerlauf (Startwert 30 s) fällig; Antworten warten nie darauf.
- Sie nutzt standardmäßig das `Utility`-Modell mit Thinking `Off`, hat eigenen Kontext und keine Chat-Antwort. Ist `Utility` nicht verfügbar, wird sie übersprungen (keine Eskalation auf `Primary`).
- Sie darf nur Lernwerkzeuge für Memory und Skills nutzen: keine Shell, keine Dateischreibzugriffe, keine Nachrichten, kein Netzwerk.
- Sie ändert höchstens eine Sache pro Unit; die meisten Läufe ändern nichts. Der Cursor wird erst nach erfolgreichem Commit fortgeschrieben.
- Cron-, Heartbeat-, Hook-, Subagenten-, Memory- und Inkognito-Sessions sowie fehlerhafte Provider-/Prompt-Turns werden nicht reviewt.
- Neue Nutzerarbeit unterbricht die Unit sofort; uncommittete Ergebnisse werden verworfen. Nach Rate-Limit-Fehlern pausiert das Idle Dreaming 15 Minuten, bei Wiederholung bis zu einer Stunde.

### 8.4 Review-Modi, Drafts und Undo
- **`auto`:** Die Idle-Session-Review wendet Änderungen an; Undo ist über die Änderungsanzeige, „undo“ oder `/learn undo <id>` möglich. Standardmäßig erscheint ein Hinweis in der UI, nicht im Kanal.
- **`propose`:** Die Idle-Session-Review speichert vollständige Drafts mit Begründung; sie werden nicht geladen und nicht angekündigt. Prüfung per `/learn drafts`, `/learn drafts <skill>` oder in der Skill-Workshop-Ansicht; pro Agent maximal 50 Drafts. Automatische Bereinigung ist in diesem Modus aus.
- **`off`:** Idle-Dreaming-Session-Review und automatische Bereinigung sind aus; manuelles `/learn` bleibt möglich.
- **Approval-Gate:** `skills.write_approval` stagt jeden `skill_manage`-Schreibzugriff (create, patch/edit, delete, write_file, remove_file); gestagte Änderungen überleben Neustarts und werden per Diff genehmigt oder abgelehnt.
- **Versionierung:** Pro Skill werden die letzten 10 Versionen, pro Agent 500 Historieneinträge gehalten. Restore speichert zuerst die aktuelle Kopie, sodass ein Undo selbst rückgängig gemacht werden kann. Neue Skills werden statt Restore archiviert.

### 8.5 Lifecycle und Curator

| Zustand/Flag | Bedeutung |
|---|---|
| **Kandidat/Entwurf** | Vorgeschlagene oder gestagte Änderung; nicht aktiv geladen |
| **Aktiv** | Nutzbar und im Index |
| **Veraltet** | Länger ungenutzt, weiterhin nutzbar; Kandidat für Stilllegung |
| **Stillgelegt/Archiviert** | Nicht mehr aktiv geladen, vollständig wiederherstellbar |
| **Gepinnt** | Nie automatisch stillgelegt oder gelöscht; Agent darf Inhalt weiter verbessern |
| **Gesperrt** | Agent darf den Skill weder ändern noch löschen; Lesen/Ausführen bleibt erlaubt; nur Betreiber hebt auf |

**Curator-Startwerte (konfigurierbar):**
- Intervall 7 Tage; Wartungsläufe sind Teil des Night Dreaming und laufen nur in dessen Nachtfenster. Kein Curator-Lauf im Idle Dreaming und keiner während eines aktiven Turns; bei Unterbrechung wird gecheckpointet und in der nächsten Nacht fortgesetzt.
- Erster Lauf erst nach einem vollen Intervall, damit der Betreiber die Bibliothek prüfen kann.
- `Aktiv → Veraltet` nach 14 Tagen ohne Nutzung; `Veraltet → Archiviert` nach 30 Tagen. Nie genutzte Skills erhalten eine Schonfrist bis Tag 14.
- Gepinnte Skills und per Cron referenzierte Skills werden nie automatisch stillgelegt.
- **Kein automatisches Hartlöschen:** Archiv ist wiederherstellbar; TTL-Purge ist explizit opt-in.
- Nur agent-erstellte oder adoptierte Skills sind curator-verwaltet; handgeschriebene, gebündelte, Hub-/Third-Party- und projektlokale Skills bleiben unangetastet.
- **Nutzungstelemetrie:** Aufrufe, Ansichten, Patches, letzte Nutzung, Herkunft, Status, Pin/Lock.
- **LLM-Konsolidierung** ist standardmäßig aus und nutzt das `Utility`-Modell. Vor in-place-Änderungen wird ein Snapshot der Bibliothek angelegt; ein Rollback ist selbst rückrollbar.
- **Audit-Ledger:** Jede Mutation wird mit Akteur, Aktion, Evidenz und Vorher/Nachher-Hashes protokolliert; Einzel-Rollback stellt exakt die betroffenen Dateien wieder her und schlägt bei fehlender Sicherung fehl. Dry-Run zeigt geplante Änderungen ohne Mutation.

### 8.6 Qualität und Sicherheit
- Skills enthalten Lektionen, keine Logs: keine Incident-Erzählungen, PR-/Issue-Nummern, Daten oder Chat-Zitate. Regeln, die immer gelten, stehen in `SKILL.md`; seltene Details in `references/`.
- Linter warnen bei Incident-Log-Form, übermäßigem Referenzwachstum (>60 Dateien) und überlangem Body (~24k Zeichen).
- **Unbenutzte Skills:** nicht genutzte gelernte Skills werden nach 30 Tagen archiviert (Curator) und können wiederhergestellt werden.
- **Skill Diet:** `SKILL.md` über 12 KB, die einen Tag unverändert ist, wird täglich in `SKILL.md` + `references/` aufgeteilt; ein zweiter Modellaufruf prüft, dass keine Regel verloren ging. Bei Fehlschlag bleibt der Skill unverändert.
- Dateien nur in erlaubten Unterverzeichnissen; keine absoluten Pfade, kein Path Traversal, keine Symlinks; kritische Sicherheitsbefunde wie Secrets blockieren.
- Skill-Skripte sind reviewbare Dateien mit deklariertem Zweck und laufen unter dem Risk-Profil und der Sandbox des Agenten; die Ausführungsumgebung erhält keine Secrets. Inline-Code in Aufrufen ist wie in der Shell-Policy blockiert.
- Third-Party-Skills sind untrusted und werden vor Aktivierung gescannt; Agent-Allowlists begrenzen, welche Skills ein Agent nutzen darf.

## 9. Dreaming

Dreaming ist die automatische Hintergrundpflege von Memory und Skills. Es ist zweistufig, inspiriert von OpenClaw (Night Dreaming; Referenz: letzte dokumentierte Spezifikation `v2026.12.15`):

- **Idle Dreaming** — kleine, jederzeit unterbrechbare Mikroläufe im echten Leerlauf.
- **Night Dreaming (großes Dreaming)** — der große Konsolidierungslauf nachts.

### 9.1 Idle Dreaming

**Wann es läuft:**
- Nur bei echtem Leerlauf: kein aktiver Nutzer-Turn, keine wartende Nachricht oder Aufgabe, keine offene Freigabe, kein laufender Job mit höherer Priorität und kein aktives Night-Dreaming-Fenster.
- Session-Review wird fällig nach 10 Modellaufrufen seit dem letzten Review und 30 s Leerlauf.
- Memory-/Skill-Mikropflege wird fällig nach 60 s Leerlauf und abgelaufenem Cooldown (Startwert 5 Minuten).
- Jede Nutzeraktivität (Nachricht, TUI-Eingabe, Sprache, Freigabe) unterbricht sofort; der Agent steht jederzeit für Aufgaben zur Verfügung.

**Was es tut — genau eine Mikroarbeit pro Lauf:**
1. **Session-Review:** prüft nur den noch nicht reviewten Abschnitt der aktuellen bzw. jüngsten Session auf Lernbares (Fakten, Präferenzen, Entscheidungen, Skill-Verbesserungen). Daraus entsteht höchstens eine kleine Änderung: ein Memory-Eintrag (Tagesnotiz, oder bei klarer Eigentümeraussage und Budget ein kleiner Core-Patch) oder ein kleiner Skill-Patch/Draft.
2. **Memory-Mikropflege:** ein kleiner Patch an einer Tagesnotiz oder einem Core-Eintrag — z. B. Dublette zusammenführen, Trigger-Begriffe ergänzen, kaputte Quelle reparieren, Formulierung verdichten.
3. **Skill-Mikropflege:** ein kleiner `skill_manage`-Patch an einem kürzlich genutzten/erstellten, nicht gesperrten Skill — z. B. Tippfehler, Klarheit, kaputter Verweis, kleine Referenzauslagerung.

Nicht im Idle Dreaming: Deep-Promotion, große Konsolidierung, Skill Diet, Archivierung, Löschen, Curator-Läufe, Backfill alter Sessions.

**Tokensparen und Limits (Startwerte, konfigurierbar):**
- Vor jeder Unit prüft ein modellfreier Check, ob Arbeit existiert. Gibt es nichts zu tun oder ist das Budget erschöpft, wird **kein Modellaufruf** gemacht.
- Modell ist `Utility` mit Thinking Mode `Off`; keine Eskalation auf `Primary`, kein `Uncensored`. Ist `Utility` nicht verfügbar, wird die Unit übersprungen.
- Pro Unit maximal 1–2 `Utility`-Aufrufe, ca. 4.000 Eingabe- und 800 Ausgabe-Tokens, 30 s weich / 60 s hart.
- Höchstens 10 Units pro Stunde und 60 Units bzw. 50.000 Tokens pro Tag.

**Unterbrechbarkeit:**
- Neue Nutzerarbeit bricht den Lauf sofort ab; laufende Modellaufrufe werden kooperativ gecancelt, späte Ergebnisse verworfen.
- Jede Unit arbeitet in einem Staging-Buffer und wird nur bei unverändertem Preemption-Stand atomar commitet. Bei Unterbrechung wird nichts halb geschrieben; der Review-Cursor bleibt stehen und wird erst nach erfolgreichem Commit fortgeschrieben.
- Hintergrundarbeit hält keine Sperren, die eine Nutzerantwort blockieren; es gibt keine langen Läufe und keine sichtbare Wartezeit für den Nutzer.

**Sicherheit und Sichtbarkeit:**
- Es gelten Provenance-, Approval- und Undo-Regeln: `untrusted`/`system` gelangen nicht in den Curated Core; gesperrte Skills werden nie geändert; jede Änderung ist versioniert und rückrollbar.
- Cron-, Heartbeat-, Hook-, Subagenten-, Memory- und Inkognito-Sessions sowie fehlerhafte Turns werden nicht reviewt.
- In der TUI zeigt die Dreaming-Ansicht, ob Idle Dreaming aktiv ist, welche Unit zuletzt lief, wie viel Budget verbraucht wurde und wann die nächste Unit fällig ist.

### 9.2 Night Dreaming (großes Dreaming)

Night Dreaming ist die große, nachts geplante Konsolidierung. Es umfasst die drei Phasen **Light → REM → Deep**, führt fällige Curator-Läufe (Konsolidierung, Skill Diet, Cleanup) aus und verarbeitet Sessions, die im Alltag nicht reviewt wurden (Session-Backfill).

| Phase | Was passiert | Schreibt dauerhaft? |
|---|---|---|
| **Light** | Jüngste Kurzzeitsignale, Tagesnotizen und Transkripte sortieren, deduplizieren, Kandidaten stagen, Verstärkungssignale sammeln | Nein |
| **REM** | Themen und wiederkehrende Ideen reflektieren, Zusammenfassungen und REM-Signale erzeugen | Nein |
| **Deep** | Kandidaten gewichtet bewerten, Schwellen prüfen, mit `MEMORY.md` abgleichen, promoten | Ja, nur `MEMORY.md` |

Night Dreaming läuft gechunkt und gecheckpointet; die nächste Nacht setzt an der letzten Position fort. Bei Nutzerarbeit bricht es sofort ab.

### 9.3 Bewertung und Gates (Night Dreaming)

- Gewichtete Signale: Relevanz 0,30, Frequenz 0,24, Query-Diversität 0,15, Aktualität 0,15, Konsolidierung 0,10, Konzeptreichtum 0,06; Light-/REM-Treffer geben einen kleinen Frischebonus.
- Mindestscore, Mindestanzahl Recalls und Mindestanzahl unterschiedlicher Queries müssen alle erfüllt sein.
- `untrusted`- und `system`-Kandidaten werden vor der Deep-Konsolidierung ausgeschlossen.
- Nur interaktive Sessions werden für Transkript-Ingestion berücksichtigt; Cron, Heartbeat, Subagenten und unbekannte Sessions bleiben draußen.
- Vor dem Schreiben werden Quellen aus Live-Tagesdateien rehydriert; gelöschte oder veraltete Snippets werden übersprungen.
- Eine Promotion erhält Quellenangaben; bestehende Einträge werden innerhalb der Verlustgrenze (Standard max. 25 %) erhalten und das Core-Budget wird eingehalten.
- Das vorherige `MEMORY.md` wird vor jeder Änderung gesichert. Fällt das Modell aus oder scheitert die Validierung, greift ein append-only-Fallback mit sichtbarer Degradierung.

### 9.4 Dream Diary

- `DREAMS.md` fasst Light-, REM- und Deep-Ergebnisse jedes Night-Dreaming-Sweeps als kurzen narrativen Eintrag zusammen, auch wenn nichts promotet wurde.
- Das Diary dient der menschlichen Ansicht und ist keine Promotions- oder Suchquelle; Phasen-Reports werden nicht indexiert.
- Fehlende Modellausgaben erzeugen einen lokalen Fallback-Eintrag.

### 9.5 Planung und Transparenz

- Night Dreaming: Standard täglich 03:00 Uhr in konfigurierter IANA-Zeitzone; ein verwalteter, deduplizierter Sweep; im Hintergrund mit Parallelitätslimit. Night Dreaming verdrängt Idle Dreaming. Die Planung nutzt eine persistierte lokale Nacht-ID: nicht existierende Frühjahrszeiten werden übersprungen, doppelte Herbststunden teilen sich eine Nacht und ein Budget, verpasste Fenster werden nicht außerhalb des Fensters nachgeholt.
- Idle Dreaming: nicht starr geplant, sondern leerlauf- und ereignisgetrieben.
- Nutzer sehen in TUI und optionaler Web-UI den Status beider Stufen, Idle-Budget und letzte Unit, Night-Kandidaten, Promotion-Entscheidungen und Ablehnungsgründe; Dry-Run/Vorschau ist möglich.
- Dreaming blockiert keine Dialoge und verändert keine kritischen Daten ohne Sicherung und Journal.

### 9.6 Evidenz und Lernjobs

- Abgeschlossene, autorisierte Aufgaben erzeugen redigierte, deduplizierte Evidenz (Outcome `verified_success`/`unverified`/`failure`/`correction`, Tool-/Skill-/Memory-Referenzen, Summary, Hash). Der Outcome wird aus tatsächlicher Tool-Evidenz abgeleitet, nicht aus Modelltext; fehlt Evidenz, gilt `unverified`. Learner-generierte Evidenz wird für weiteres Lernen ausgeschlossen (kein rekursives Lernen).
- Evidenz treibt Skill-/Memory-Lernjobs, die als persistente SQLite-State-Machine (`pending`, `running`, `deferred`, `succeeded`, `failed`, `cancelled`) mit Lease, Cursor und Fehlercode laufen.
- Vor jedem Lernjob-Aufruf wird Budget atomar reserviert und danach anhand der tatsächlichen Usage abgeglichen; abgebrochene/unbekannte Aufrufe werden konservativ belastet.
- Mutationen laufen über typisierte Adapter mit striktem Schema, Revisionsprüfung und erneuter Autorisierungs-/Abbruchprüfung am Commit. Ohne Änderung endet ein Job als erfolgreicher `NOOP`. `forget` invalidiert Evidenz und offene Jobs.
- In der TUI sind Evidenz-/Job-Status, Fehlercodes und ausstehende Läufe sichtbar; technische Details bleiben in Logs, nicht im Nutzerchat.

## 10. Hintergrundarbeit, Goals und Erweiterbarkeit

Hintergrundarbeit läuft dauerhaft und neustartfest, hat aber je Arbeitsart einen kanonischen Lebenszyklus-Owner und persistenten Store. Jede Arbeit hat Besitzer, Status, Abbruchpfad und Timeout; Nutzerarbeit hat Vorrang, und unbeaufsichtigte Läufe sind fail closed (Abschnitt 6).

### 10.1 Cron und geplante Jobs
- Cron-Jobs werden deklarativ oder zur Laufzeit angelegt und in SQLite gespeichert; jeder Job gehört einem Agenten/Besitzer und läuft unter dessen Risk-Profil.
- Ausführung mit Parallelitätslimit (`max_concurrent`), Claims gegen Doppelausführung, optionalem Catch-up, Jitter, One-Shot-Auto-Delete und Rescheduling wiederkehrender Jobs.
- Überfällige One-Shots werden ohne Catch-up als übersprungen deaktiviert; wiederkehrende Jobs rücken auf den nächsten Termin.
- Geplante Agentenjobs sind unbeaufsichtigt: approval-pflichtige Tools werden abgelehnt; sie dürfen sich nicht selbst neu planen, sofern nicht ausdrücklich erlaubt.
- TUI/Status zeigen nächsten Lauf, letzten Status, Fehler und übersprungene Läufe; Abbruch verhindert neue Starts und wartet innerhalb einer Grace-Time.

#### Regelmäßige Prüfungen

In der Jobansicht einen Heartbeat mit Prüfliste, Zeitfenster, Zeitzone, Ziel und Ruhezeiten anlegen. Ein Probelauf zeigt den geplanten Versand ohne Zustellung. Beispiel: Ein lokaler Dienst wechselt von bereit zu gestört. Der erste Befund erzeugt eine Meldung, identische Folgeläufe bleiben still und die Wiederherstellung erzeugt eine Entwarnung. Der Jobverlauf unterscheidet übersprungen, unverändert, gemeldet und Zustellung fehlgeschlagen. Keine zweite Planung neben Cron.

Ereignisauslöser unter Automationen mit festem Workflow und erlaubten Ereignistypen konfigurieren. Die Vorschau zeigt nur redigierte Felder. Ein Testereignis prüft Zuordnung und Schema ohne Nebenwirkungen.

### 10.2 SOP-Läufe
- SOPs sind versionierte Abläufe aus Manifest und Markdown-Schritten mit Triggern (z. B. authentifiziertes Webhook-/Datei-/Queue-Ereignis, Cron-Takt oder Agentenwerkzeug `sop_execute`) und deklarativen Entscheidungen/Verzweigungen.
- Runtime-SOPs sind standardmäßig deaktiviert, bis ein `sops_dir` konfiguriert ist. CLI-Werkzeuge listen, validieren, zeigen und verwalten Definitionen offline.
- Ein Lauf wird über `sop_status`, `sop_approve` und `sop_advance` fortgeschrieben; jede Änderung ist autorisiert und revisionsgeprüft.
- Aktive SOPs benötigen SQLite. Vor dem ersten Schritt müssen Lauf, Revision und Claim dauerhaft gespeichert sein. Bei Store-Ausfall bleibt die Ausführung gesperrt.
- Approval-Timeouts sind fail closed; Headless-Schritte erteilen sich keine Freigaben.

### 10.3 Delegation und Subagenten
- **Subagent (`spawn_subagent`):** führt denselben Agenten synchron für eine fokussierte Teilaufgabe aus, mit frischem Tool-Set, Tiefenlimit 1 und geerbter, nur verengbarer Identität/Policy/Memory-Allowlist/Provider-Allowlist. Nur die finale Antwort kehrt in den Elternkontext zurück; Zwischenschritte bleiben in Logs/Debugansicht.
- **Delegation (`delegate`):** übergibt an einen anderen konfigurierten Agenten. Standard ist **verboten**; der Betreiber erlaubt sie explizit pro Risikoprofil und Ziel (gleiches Profil oder expliziter Eintrag `bounded`/`independent`). `independent` nutzt das Profil des Ziels und einen frischen Approval-Manager ohne geerbte Session-Grants; die Approval-Route des Zielprofils muss erreichbar sein (sonst deny).
- **Hintergrund-Delegation:** erhält eine Task-Zeile im Control Plane, die den Lebenszyklus besitzt; das Ergebnis wird als Artefakt mit Digest atomar veröffentlicht und idempotent ausgeliefert. Abbruch, Abschluss und Recovery konkurrieren über atomare Statusübergänge; nur nachweislich besitzerlose Arbeit wird als verloren markiert.
- Kindarbeit kann Rechte, Tools, Provider-Allowlist und Budgets nie erweitern; ihre Aktionen werden dem Elternbudget zugerechnet. Autoritätsnahe MCP-Server werden nicht vererbt.

### 10.4 Goal Mode
- **`/goal <Ziel>`** startet (mit passender Rolle) autonome Arbeit an einem längerfristigen Ziel; `/goal status`, `/goal pause`, `/goal resume`, `/goal cancel` steuern es. Modellvorschläge für ein Goal laufen durch dasselbe Admission-Gate; Modellargumente können Identität/Route/Principal nicht selbst bestimmen.
- Goals leben im persistenten Control Plane (aktiv, pausiert, wartend, abgeschlossen, abgebrochen) und überleben Neustarts. Ein Goal gilt nur nach **expliziter Abschlussentscheidung** als abgeschlossen – nicht bei Stille oder einer abschließend wirkenden Antwort.
- Das Goal-Budget ist ein Limit über dem Usage-Ledger; verbrauchte Kosten bleiben dort attribuiert, der Rest wird abgeleitet. Hintergrundarbeit, Delegationen und Subagenten melden Status und Usage an das besitzende Goal zurück.
- In der TUI sind Ziel, Status, Fortschritt, letzte Aktion, Budget und Abbruchmöglichkeit sichtbar.

### 10.5 MCP, Plugins und Erweiterbarkeit
- **MCP-Server** werden definiert und über explizite `mcp_bundles` pro Agent freigegeben; ohne Bundle verbindet der Agent keinen Server. Tools sind namensraumpräfixiert (`<server>__<tool>`), deny gewinnt, unbekannte Namen verengen. MCP-Aufrufe sind untrusted und unterliegen Pfad-/Netzwerkregeln.
- **Plugins** (Tools, Kanäle, Memory, Provider) sind standardmäßig nicht geladen; Aktivierung nur mit Manifest-/Freigabeprüfung (Signatur/Allowlist). Drittcode läuft nie im Gateway-Prozess, sondern als isolierter Worker mit minimalen Capabilities, Zeit-/Speicherlimits und ohne Umgebungs-Credentials. Fehler führen zu Ablehnung (fail closed).
- **Skill-Bundles** sind reine Datei-Bundles und laufen durch denselben Manifest-/Installationspfad; Third-Party-Inhalte gelten als untrusted.
- Alle Erweiterungen sind optional; ohne Konfiguration entsteht keine zusätzliche Angriffsfläche. Erweiterbarkeit darf Kern-Sicherheitsgrenzen nicht umgehen.

#### 10.5.1 MCP-Manager in TUI und Web-UI

Unter **Einstellungen → Integrationen → MCP-Server** bieten beide Oberflächen dieselben Aktionen. In der TUI führt zusätzlich `/mcp` direkt zum Manager. Die Web-UI bleibt standardmäßig deaktiviert. Alle Dialoge sind per Tastatur bedienbar, Status und Fehler auch ohne Farben verständlich.

1. **Übersicht:** Nach Name, Transport, Agent und Status filtern. Zeilen zeigen Aktivierung, Verbindungszustand, freigegebene gegenüber gefundenen Tools, letzte Prüfung und redigierten Fehler. In schmalen Terminals Details auf einer eigenen Seite anzeigen.
2. **Hinzufügen oder Bearbeiten:** Transport wählen, passende Felder aus ARCHITECTURE.md §12.1.1 einblenden, Limits und vorhandene Secret-Referenz auswählen. Neue Definitionen sind deaktiviert. Ohne Verbindung speichern oder ausdrücklich testen. Keine freie Eingabe von Zugangsdaten.
3. **Prüfen:** Prozessstart oder externes Ziel vorab anzeigen. Nach Test angebotene Tools mit Parametern, Risikoklasse, Ressourcen und Prompts getrennt auflisten. Neue, geänderte und entfernte Einträge hervorheben. Testen erteilt keine Nutzungserlaubnis.
4. **Freigeben:** Einzelne geprüfte Tools einem benannten Bundle zuordnen und dieses gezielt Agenten zuweisen. Vorschau zeigt je Agent die effektiv verfügbaren und blockierten Werkzeuge mit Grund. Erst nach Diff-Bestätigung speichern und aktivieren.
5. **Betreiben:** Katalog aktualisieren, neu verbinden, deaktivieren oder entfernen. Vor Entfernen abhängige Bundles und Agenten anzeigen. Referenzen nur zusammen mit der bestätigten Änderung entfernen. Bei konkurrierender Änderung lokalen Entwurf behalten und Vergleich anbieten.

#### 10.5.2 GitHub

Unter **Einstellungen → Integrationen → GitHub** Verbindung über GitHub App oder fein abgestuftes Token einrichten. Bereits angelegte Secret-Referenz wählen, Verbindung testen, erreichbare Repositories auswählen und Lesebereiche zuweisen. Fehlende Remote-Rechte und lokale Verbote getrennt zeigen. Schreiboperationen bleiben einzeln ausgeschaltet, bis der Betreiber sie aktiviert. Optionalen GitHub-MCP-Zugang separat im MCP-Manager freigeben.

Die Projektansicht bietet Repository-Auswahl, Branches, Dateien, Issues, Pull Requests, Checks und Actions. PR-Details zeigen Basis, Head, Diff, Review- und Prüfstatus. Vor einer Aktion erscheint die Vorschau aus ARCHITECTURE.md §12.1.2. Nach Erfolg den von GitHub bestätigten Link oder Status ausgeben. Bei unklarem Ausgang einen Abgleich anbieten. Ein Repository-Wechsel verändert weder lokalen Worktree noch andere Chats.

#### 10.5.3 Plugin-Manager und Begleit-Skills

In TUI und aktivierter Web-UI unter **Einstellungen → Integrationen → Plugins** werden lokale Ordner, Agentenentwürfe und aktive Revisionen unterschieden. Pro Paket sind Herkunft, Agentenzuordnung, Version, Werkzeuge, Begleit-Skill, benötigte Rechte, Teststatus und letzte Änderung sichtbar. Aktiv und zur Prüfung vorgelegt können gleichzeitig unterschiedliche Revisionen sein.

- **Erstellen:** Der Betreiber beschreibt die fehlende Fähigkeit. Der Agent prüft zuerst, ob eine bessere Anleitung für ein vorhandenes Werkzeug reicht. Erst mit Entwicklungsberechtigung erstellt er im Entwurfsbereich Code, Manifest, Tests und Nutzungsskill. Fehlende SDK-Fähigkeiten meldet er ausdrücklich.
- **Prüfen:** Die Ansicht zeigt die Änderungen an Code und Anleitung nebeneinander, Beispielaufruf und erwartete Antwort, zusätzliche Datenziele und Rechte sowie echte Testresultate. Fehlende Ergebnisse sind als ungeprüft gekennzeichnet. Änderungen anfordern, ablehnen oder für ausgewählte Agenten freigeben.
- **Benutzen:** Beispiel `/skill word-count eins zwei drei`. Der Skill erklärt die Zählregel und den Aufruf von `word-count__count_words`. Der Agent meldet erst nach erfolgreichem Tool-Aufruf die Zahl. Ein deaktiviertes Plugin taucht weder im Skill-Picker noch im Tool-Angebot auf.
- **Aktualisieren:** Dateiänderungen erzeugen eine neue prüfbare Revision. Die bisherige zulässige Version bleibt bis zum bestätigten Wechsel aktiv. Hot-Reload und Rollback wechseln Plugin und Anleitung gemeinsam. Entfernen zeigt abhängige Jobs und archiviert über die Verwaltung, ohne Nutzerdaten automatisch zu löschen.

**Stand:** Entwurfsgenerator, statische Prüfung und ein ausführbares SDK-Beispiel sind vorhanden. Diese Managerabläufe einschließlich Dreaming, Sandbox-Worker, Freigaben und Hot-Reload beschreiben die geplante Laufzeit.

#### 10.5.4 Entwicklungsmodus

Unter **Einstellungen → Integrationen → Plugins → Entwicklung** wählt der Betreiber zwischen **Auto**, **Approval** (Standard) und **Off**. Die Ansicht zeigt die konfigurierte und die effektiv erlaubte Einstellung. Eine deaktivierte Plugin-Laufzeit hat Vorrang. Der vorhandene Skill-Review-Modus bleibt unabhängig.

- **Auto:** Der Agent erstellt zulässige Entwürfe innerhalb der verfügbaren Budgets selbstständig. Aktivierung separat bestätigen.
- **Approval:** Unter **Vorschläge** und in `PLUGIN_PROPOSALS.md` erscheinen Kennung, Revision, kurzer Nutzen, benötigte Rechte und Tokenobergrenze. Der redigierte Kurztext enthält den Nutzen und die Rechte. Erst **Entwicklung starten** oder das passende Go gibt den Aufwand frei. Ohne Antwort bleibt der Vorschlag dauerhaft im Buch. Die Ansicht zeigt zuerst offene, danach verschobene Einträge. **Später** erlaubt eine Anzahl Tage, vorbelegt mit sieben. Auch währenddessen kann der Betreiber die Entwicklung freigeben. **Endgültig ablehnen** entfernt den Eintrag und unterbindet weitere Hinweise für diese Kennung. Ein erneuter Hinweis enthält einen konkreten neuen Anlass und dieselben drei Aktionen. Kein wiederkehrendes Nachfragen allein wegen Zeitablaufs.
- **Buch vollständig löschen** – Nur der Eigentümer kann über `/ideas reset` oder die Buchverwaltung alle Einträge einschließlich Zurückstellungen, Erinnerungen, Ablehnungssperren und abgeschlossener Vorgänge löschen. Vorschau mit Gesamtzahl, Sperren und aktiven Freigaben anzeigen. Standardaktion **Abbrechen**. Separate Bestätigung innerhalb von 120 Sekunden widerruft auch laufende Entwicklungsfreigaben. Kein Sofortschalter. Plugins, Skills, Modus und Kostenhistorie bleiben unverändert.
- **Off:** Nur eigenständige Skills lernen oder vorschlagen. Keine neuen Pluginideen, Benachrichtigungen oder Entwicklungsjobs. Vor dem Wechsel anzeigen, welche laufenden Vorhaben gestoppt werden. Vorhandene Installationen, der manuelle SDK-Generator und normale Skill-Einstellungen bleiben unverändert.

### 10.6 Eval-Harness
- **`bloodclaw eval run [--suite <dir>] [--mode replay|live] [--format json]`** führt JSON-Trace-Fixtures durch den echten Agent-Loop und echte Tools mit Mock-Provider aus und prüft deklarative Erwartungen.
- `replay` ist deterministisch, kostenlos und das CI-Gate (`tests/fixtures/traces`, Exit-Code `0` nur bei 100 % Erfolg, sonst `1`). `live` läuft nur opt-in mit `BLOODCLAW_TEST_*`-Credentials und nie in CI.
- Fixtures enthalten `model_name`, `turns[]` (`user_input`, gescriptete `steps[]`) und `expects` (u. a. `response_contains`, `response_not_contains`, `response_matches`, `tools_used`, `tools_not_used`, `max_tool_calls`, `all_tools_succeeded`, Dispatch-Erwartungen wie `tool_arguments_contain`, `tool_results_contain`, `exact_tool_calls`). Ungültige, leere oder vakuöse Fixtures werden fail closed abgelehnt; Fixtures nutzen nur Platzhalter-Identitäten.

## 11. Kosten, Budgets und Beobachtbarkeit

### 11.1 Kosten und Budgets
- **Jeder** token-tragende Modellaufruf wird append-only protokolliert: Provider, Modell, Rolle, Agent/Besitzer, Job/Task/Goal-Referenz, Token-Dimensionen, `cost_usd`, `pricing_available`, `unpriced_tokens`. Das Ledger wird nie rückwirkend umgeschrieben.
- Preise werden pro Provider-Typ und Upstream-Modell-ID konfiguriert; optionale Live-Preise ergänzen nur fehlende Dimensionen, Konfiguration gewinnt. Preisänderungen gelten nur für künftige Aufrufe. Ungültige Raten gelten als nicht verfügbar.
- Tages- (UTC) und Monatsbudgets werden **vor** jedem Modellaufruf geprüft. Standard ist `block`; `warn` protokolliert nur; `warn_at_percent` (Startwert 80 %) warnt vorab. Ein Override ist nur explizit und sichtbar.
- Teilweise/unvollständig bepreiste Aufrufe werden mit bekanntem Anteil bepreist und mit `unpriced_tokens` ausgewiesen. Ein Limit unterhalb unpriced Nutzung ist keine Kostengarantie.
- Hintergrund-, Cron-, Subagenten-, Goal- und Lernjobarbeit teilt das Budget des Eigentümers; optionale per-Agent-Aufschlüsselung zeigt Verbrauch.
- TUI/Status zeigen Tages-/Monatsverbrauch, verbleibendes Budget, Vorwarnungen, `unpriced_tokens` und Kosten pro Agent/Job. Verbleibendes Budget ist stets eine abgeleitete Sicht aus Ledger und Limit, kein separater Zähler.

### 11.2 Beobachtbarkeit und Logs
- Alle Ereignisse nutzen ein einheitliches JSONL-Schema (Version 2): UTC-Zeit, Severity, Kategorie/Aktion/Outcome, Service-Version, Attribution (Agent/Besitzer/Session/Task/Goal/Route), Attribute sowie `trace_id` pro Turn und `span_id` pro Unterschritt. Tool-I/O wird standardmäßig redigiert und gekürzt; vollständige LLM-Payloads sind standardmäßig aus.
- Persistenzmodi: `none`, `rolling` (Standard, begrenzte Anzahl), `rotating` (Archivrotation nach Größe/Tag/Segmenten, Retention nach Anzahl/Alter) und `full`. Broadcast/Streaming und optionale OTLP-Exporte bleiben nutzbar, auch wenn Persistenz aus ist.
- Tool-I/O-Detailgrad ist konfigurierbar (`off`, `redacted` mit Truncation, `full` ohne Kürzung, aber weiter redigiert) inklusive Tool-Denylist; LLM-Payloads sind opt-in. Bei unsicherer Redaktion den Inhalt vollständig verwerfen.
- **OTLP-Export** ist optional und additiv; Credentials/Header erscheinen nie in exportierten Datensätzen. Export läuft gepuffert, ohne den Aufrufer zu blockieren.
- Logs sind Diagnose, **kein Memory** und **keine transaktionale Audit-Garantie**: bei Schreibfehlern/Prozessabbruch können Ereignisse fehlen; das wird sichtbar gezählt/protokolliert.
- TUI/Logs-Ansicht filtert nach `trace_id`, Kategorie, Agent/Task, Zeit und Severity und zeigt Policy-/Approval-/Budget-/Fallback-/HistoryTrimmed-/Dreaming-Ereignisse.

## 12. Steuerbefehle

Der [vollständige Befehlskatalog](COMMANDS.md) ergänzt die folgenden BloodClaw-Kernoperationen. Bei mehreren Vorbildern gelten die dort angegebenen Auflösungsregeln.


| Befehl | Wirkung |
|---|---|
| `/uc`, `/uncensored` | Uncensored-Rolle für die aktuelle Session ein-/ausschalten |
| `/think <off\|low\|moderate\|high\|max\|ultra>` | Thinking Mode für die Session setzen; `/think default` hebt den Override auf |
| `/status` | Modellrollen, angefragter/tatsächlicher Provider, Thinking Mode (gespeichert/effektiv), Autonomie, Budgetlage und Uncensored-Status anzeigen |
| `/new` | Sessiongrenze: neue Session mit aktualisiertem Memory-Snapshot |
| `/learn [Quelle\|Fokus]` | Skill aus Gespräch, Pfad, URL oder Notizen lernen |
| `/learn drafts [skill]` | Vorgeschlagene Skill-Drafts prüfen |
| `/learn undo <id>` | Von der Idle-Session-Review vorgenommene Änderungen zurücknehmen |
| `/memory pending`, `/memory approve <id\|all>`, `/memory reject <id\|all>` | Gestagte Memory-Schreibzugriffe prüfen |
| `/memory forget <id>` | Erinnerung bzw. Session-Herkunft löschen, Wiederaufnahme verhindern und abgeleitete Evidenz/Lernjobs invalidieren |
| `/skills pending`, `/skills diff <id>`, `/skills approve <id\|all>`, `/skills reject <id\|all>` | Gestagte Skill-Schreibzugriffe prüfen |
| `/dreaming status` | Status von Idle- und Night-Dreaming abfragen (läuft, letzte Unit, Budget, nächster Lauf) |
| `/dreaming on\|off` | Night Dreaming für Eigentümer/Admin ein-/ausschalten |
| `/dreaming idle on\|off` | Idle Dreaming für Eigentümer/Admin ein-/ausschalten |
| `/goal <Ziel>` | Autonomes Goal starten (berechtigte Rolle); `/goal status\|pause\|resume\|cancel` steuert es |
| `/cost [agent\|job]` | Kosten-/Budgetübersicht inkl. `unpriced_tokens` und Aufschlüsselung anzeigen |
| `/approvals pending` | Offene Tool-Freigaben anzeigen (sofern die Fläche interaktiv ist); Freigabe nur auf der gebundenen Route über Prompt oder validierten Freigabebefehl |

## 13. Konfigurationsbereiche

Die Konfiguration ist typisiert, wird beim Laden validiert und ist die einzige Quelle der Wahrheit. Sie umfasst mindestens:

- Agentenbindungen, Queue-Grenzen, optionaler Browser, Extraktionslimits und Datei-Checkpoints gemäß ARCHITECTURE.md §4. Profile dürfen Tool-, Netz- und Budgetregeln nur verengen.
- Heartbeats als bestehende Cron-Definitionen, Ereignisquellen als bestehende SOP-Trigger. Keine zweite Zeitplanung. Externe Trigger und Browser standardmäßig aus.

- `gateway`: Bindung (Standard Loopback), Authentifizierung, Rollen/Grants, erlaubte Methoden
- `providers` / `models`: Profile, Katalog, Aliase, Rollen, Hilfsaufgaben und lokale Laufzeiten nach ARCHITECTURE.md §5.2–5.4 mit geordneter Fallback-Kette; Rollen `primary`, `fallback`, `utility`, `embedding`, `decision`, `uncensored`, `stt`, `tts`; optionale deklarierte `model_routes` (z. B. `light`)
- `thinking`: Standardmodus, erlaubte Modi (`off`, `low`, `moderate`, `high`, `max`, `ultra`), Defaults pro Agent/Modell
- `channels`: `telegram`, `signal`, `whatsapp`, `slack`, `discord`, `xmpp`, `matrix`, `threema`, `email` mit Konten gemäß ARCHITECTURE.md §4, Pairing/Allowlist, Zugriffsrechten, Approval-Timeout und optionalem Per-Channel-`excluded_tools`
- `risk_profiles`: Autonomiestufe (`readonly`/`supervised`/`full`), `auto_approve`, `always_ask`, `excluded_tools`, `allowed_tools`, `deny_all_tools`, `approval_preview_chars` (80), `approval_route` (`approver_channel`, `approver_recipient`, `timeout_secs` 120), `workspace_only` (true), `allowed_roots`, `forbidden_paths`, Shell-Policy (`allowed_commands`, `forbidden_commands`, Validator), `env_passthrough`, Sandbox (`sandbox_enabled`, `sandbox_backend = "auto"`), Netzwerk-Allowlist, OTP-Gating; Agenten verweisen per `risk_profile` darauf
- `web.search.enabled`, `web.search.profiles`, `web.search.primary`, `web.search.fallback` und `web.fetch.enabled`. Beide Tools standardmäßig aus, bestehende Netzwerkregeln gelten zusätzlich. Konkrete Grenzen in ARCHITECTURE.md §4.

- `devices.ssh` und `secrets` gemäß ARCHITECTURE.md §§3.9–3.10. Standardmäßig keine Remote-Ziele oder Secret-Freigaben. Die Felder beschreiben die geplante Laufzeit.

- `security`: optionale OTP-Regeln (`gated_actions`), `leak_detection` (`enabled`, `sensitivity` 0.0–1.0, `high_entropy_tokens`), Prompt-Injection-Guard; Secrets nur als Referenz/Handle
- `ui`: Terminal-UI aktiv; Web-UI mit `enabled: false` als Standard
- `memory`: Core-Budgets, Herkunftsregeln, Suche, `write_approval`, `memory_flush` vor Compaction, Session Search, Benachrichtigungen, optionales `knowledge` (Relationship Memory, `enabled: false`)
- `history` / `sessions`: `max_history_turns` (Standard 50; neuester Turn bleibt immer), `max_context_tokens`, `context_compact_ratio`, `keep_tool_context_turns` (Standard 2), Summary-Compaction (opt-in), Retention
- `skills`: `write_approval`, Review-Modus (`auto`/`propose`/`off`), Schwellen, Limits, Allowlists, Draft-Limit, Skill-Skript-Sandbox (erbt Risk-Profil)
- `curator`: `enabled`, Intervall, `stale_after_days`, `archive_after_days`, `consolidate` (Standard aus), `prune_builtins` (Standard aus), Backup-Anzahl, Ledger-Limit; läuft im Night Dreaming
- `dreaming.idle`: `enabled`, Leerlaufschwelle, Session-Review-Schwelle (Standard 10 Aufrufe / 30 s), Cooldown, Units/Stunde, Tagesbudget (Tokens/Units), Zeitlimit, Modell (`Utility`), Thinking (`off`)
- `dreaming.night`: `enabled`, IANA-Zeitzone, Zeitplan, Modell, Schwellen, maximale Verlustquote, Session-Backfill, Diary/Reports, persistierte lokale Nacht-ID/DST-Verhalten
- `learning`: Evidenz-/Lernjob-Budgets, Lease-/Heartbeat-Dauer, Job-Parallelität, Freigabeschwellen, `forget`-Invalidierung
- `scheduler` / `cron`: `max_concurrent`, Catch-up, Jitter, Auto-Delete für One-Shots, Selbstplanungs-Erlaubnis (Standard aus), Shutdown-Grace
- `sop`: `sops_dir` (Standard ungesetzt = Runtime aus), `run_state_dir`, Trigger-Fan-in und Approval-Timeout-Policy (fail closed)
- `delegation`: Standard `forbidden`; explizite `delegates`-Einträge (`bounded`/`independent`), Tiefenlimit 1, Hintergrund-/Subagenten-Limits, Provider-Allowlist-Vererbung
- `goals`: `enabled`, erlaubte Rollen/Principals, Standardbudget, maximale aktive Goals, Admission-Regeln
- `cost`: `enabled`, `rates` pro Provider-Typ/Upstream-Modell-ID (Eingabe/Ausgabe/gecachte Eingabe), `daily_limit_usd` (UTC), `monthly_limit_usd`, `enforcement.mode` (`block` Standard oder `warn`), `warn_at_percent` (80), `track_per_agent`, `live_pricing`
- `observability`: `log_persistence` (`none`/`rolling` Standard/`rotating`/`full`), Retention (Einträge/Bytes/Tage), `log_tool_io` (`redacted` Standard, `off`, `full`), `log_tool_io_truncate_bytes` (40 960), Tool-Denylist, `log_llm_request_payload` (Standard `off`), optionales OTLP (Endpoint, Service-Name, Header als Secrets)
- `mcp`: `enabled`, `servers`, `mcp_bundles` gemäß ARCHITECTURE.md §12.1.1. Standardmäßig aus, keine Zuweisungen.
- `github.connections`: Profile gemäß ARCHITECTURE.md §12.1.2. Standardmäßig leer.
- `plugins`: `enabled` (Standard aus), `development.mode` (`auto`, `approval` als Standard, `off`), Vertrauens-/Signatur- und Allowlist-Regeln, Worker-Limits
- `eval`: `suite_dir` (`tests/fixtures/traces`), `mode` (`replay` Standard, `live` nur opt-in)

**Startwerte für neue Installationen:** Autonomie `supervised`, `workspace_only = true`, OS-Sandbox erforderlich (fail closed), Netzwerk aus, OTP aus, `approval_preview_chars` 80, Approval-Timeout 120 s; History 50 Turns, `keep_tool_context_turns` 2; Idle Dreaming: Session-Review nach 10 Modellaufrufen und 30 s Leerlauf, Mikropflege-Cooldown 5 Minuten, 10 Units/h, 60 Units und 50.000 Tokens/Tag, 30 s weich/60 s hart, `Utility` mit Thinking `Off`; Night Dreaming täglich 03:00; Curator-Intervall 7 Tage, `stale` nach 14 Tagen, `archived` nach 30 Tagen; `MEMORY.md` 2.200 Zeichen; `USER.md` 1.375 Zeichen; Kostenwarnung 80 %, Enforcement `block`; Logging `rolling` mit 200 Ereignissen, Tool-I/O `redacted`/40 960 Bytes, LLM-Payloads `off`; Delegation verboten; SOP-Runtime aus; MCP/Plugins/Relationship Memory/Web-UI aus. Alle Werte sind konfigurierbar.

Die Konfiguration wird atomar und owner-only geschrieben; Environment-Overrides gelten nur beim Laden und werden nie zurückgeschrieben. Sicherheitsfehler blockieren den Start. Schema-sichtbare Felder ohne Laufzeitwirkung sind ausdrücklich als reserviert dokumentiert. Secrets werden nicht in der Konfigurationsdatei im Repository abgelegt, sondern aus Umgebung oder sicherem Speicher als Referenz/Handle geladen.

## 14. Akzeptanzkriterien

Die [ergänzenden Abnahmeszenarien](first_build/coverage.md) konkretisieren die folgenden Prüfungen. Nach dem Restore eines vor dem Vorschlagsbuch-Reset erzeugten Archivs dürfen weder frühere Ideen noch Entwicklungsrechte wieder erscheinen.

### Betriebs- und Wiederherstellungsprüfungen

| Nachweis | Aktion und erwartetes Ergebnis |
|---|---|
| Installation und Update | Zweitinstallation erhält Bestand. Defektes Bundle stoppt keinen Dienst. Nach einem unterbrochenen Wechsel bleibt höchstens eine Generation schreibend. |
| Doctor | Veralteten FTS-Index trotz gleicher Zeilenzahl erkennen. Bei fehlender Bestätigung oder gescheiterter Sicherung keine Reparatur. |
| Einrichtung und Diagnose | CLI zweimal auf demselben Bestand ausführen. Bestehende Dateien erhalten. Fehlende Sandbox blockiert Bereitschaft, gestörter optionaler Kanal nur seine Route. Doctor ohne Fix verändert keine Daten. |
| Dienstwechsel | Nativ und in Kiri Neustart während Tool-Aufruf simulieren. Kein zweiter Besitzer, keine automatische Wiederholung einer ungeklärten Wirkung. Pause überlebt Neustart. |
| Rechte und Routing | Zwei Konten mit gleichem Anzeigenamen und überlappenden Threads testen. Mehrdeutige Bindung ablehnen. Nach Widerruf offene Verbindung, Suche, Export und ausstehende Freigabe prüfen. Fremde Objekte bleiben unsichtbar. |
| Queue | Zwei parallele Sessions, volle Warteschlange und doppeltes Event einspeisen. Reihenfolge je Session, einmalige Verarbeitung, sichtbare Überlast und sofortige Stop-Verarbeitung nachweisen. |
| Inkognito | Eindeutigen synthetischen Marker durch Compaction und Prozessabbruch führen. Kein Treffer in SQLite einschließlich WAL, FTS, Memory, Caches, Lernjobs, Logs oder Backup. Kostenbuchung ohne Inhalt bleibt erhalten. |
| SOP und Subagenten | Store-Ausfall vor Dispatch, Neustart während Freigabe und Fristablauf mit kontrollierter Uhr. Ohne persistente Registrierung keine Ausführung, nach Timeout keine Genehmigung oder Ausweichroute. |
| Heartbeat und Webhook | Identische Prüfungen, Ruhezeit, Entwarnung, doppelte Ereignisse und ungültige Signatur simulieren. Nur autorisierte eindeutige Arbeit starten. Fehlgeschlagene Zustellung wiederholt keine Aufgabe. |
| Projektdateien | Nach Agentenänderung eine Nutzeränderung ergänzen. Rollback verweigert Überschreiben und hält Staging unverändert. Erfolgsfall mit unveränderter Nachrevision prüfen. |
| Medien und Browser | Gescanntes PDF, übergroßes Archiv und externe Tabellenreferenz testen. In isoliertem Browser Weiterleitung auf nicht erlaubtes Ziel, geändertes Formular und Stopp während Upload prüfen. Kein unfreigegebener Versand. |
| Datensicherung | Mit realer SQLite-WAL sichern, danach Quelle vergessen und Grant widerrufen. Restore darf beides nicht reaktivieren. Manipuliertes Archiv, fehlender Löschstand und fehlgeschlagene Migration lassen den bisherigen Bestand unverändert. |

### Plugin-Abnahme

- CLI in leerem Verzeichnis starten, neues Paket prüfen und erneute Anlage ohne Überschreiben ablehnen. Veralteter Tool-Verweis, fehlende Anleitung, Link, unzulässige Rechte und unbekannter Handler scheitern, ohne Plugin-Code zu importieren.
- Mit realer Worker-Isolation und SQLite prüfen, dass ein fehlerhaftes Update die aktive Version erhält. Bei gültigem Update parallel laufenden Aufruf und neuen Turn beobachten. Kein gemischter Stand von Tool und Anleitung, kein Gateway-Neustart. Rollback und Widerruf während eines Aufrufs prüfen.
- In TUI und Web-UI Entwurf vergleichen, Änderungen ablehnen und erneute Freigabe nach geänderter Anleitung verlangen. Nach Entfernung sind alte Auswahlkarten wirkungslos.
- Alte Datenbank übernehmen, Vorschlag ein Jahr unbeantwortet lassen und nach Neustart zurückstellen. Vor Fristablauf kein Hinweis, danach nur mit neuer Evidenz. Dieselbe Evidenz zweimal einspielen, höchstens eine Wiedervorlage erwarten. Alte Revision, fremde Entscheidung und vorzeitigen autorisierten Start getrennt prüfen. Nach Ablehnung weder Buchinhalt noch Wiedervorlage für die Kennung.
- Dieselbe Ausgangsaufgabe in allen Modi prüfen. Auto ist direkt planbar. Approval erzeugt vor Go null zusätzliche Modellaufrufe und nur einen Dateieintrag. Off erzeugt weder Pluginvorschlag noch Entwicklungsaufruf und lässt Skill-Review unverändert. Manipulierte Datei, veraltetes Go, Doppelzustellung, Neustart, Moduswechsel im Lauf und erschöpftes Limit testen.
- Lerntrace mit wiederholtem Bedarf erzeugt höchstens einen Kandidaten. Ein abgelehnter Tool-Aufruf erzeugt keinen. Nutzerunterbrechung und Forget verhindern Veröffentlichung. Kein Lernjob darf eigene Tests als Betreiberfreigabe verwenden.

### Weitere Akzeptanzkriterien

- **Modellauswahl:** TUI, Web-UI und Telegram mit zwei Profilen desselben Anbieters prüfen. Alias, Modell-ID mit weiteren Schrägstrichen, Runtime-Wechsel, Rollenfilter, veraltete Auswahlkarte, fehlende Rechte für globalen Wechsel und Reset nach geänderter Vorgabe abdecken. Herkunft der wirksamen Wahl kontrollieren.
- **Routing:** Mit simulierten APIs Auth-Profilwechsel, 429 mit Cooldown, strikte Einzelwahl, Kosten je Versuch und geordnete Fallbacks prüfen. Bei Cancel, Teilausgabe oder ausgeführtem Tool keine zweite Anfrage. Fehlende Vision- oder Tool-Fähigkeit muss vor Versand auffallen.
- **Lokale Modelle:** Für Decision, Embedding, STT und TTS je einen CPU-Lauf mit kleinem lokalem Testartefakt und einen simulierten API-Lauf prüfen. Bei gesperrtem Netzwerk einschließlich DNS keine externe Anfrage im lokalen Modus. Ungültige Prüfsumme, fehlende Laufzeit, Speichergrenze, Timeout, Abbruch und deaktivierte externe Weitergabe abdecken. Decision darf keine verweigerte Aktion freigeben.
- **Index und Audio:** Mit echter SQLite-Datenbank zwei gleich große inkompatible Vektorräume, unterbrochene Neuindizierung und Forget während des Aufbaus prüfen. Bei Telegram und Signal Transkription, Textantwort, hörbare Ausgabe, Abbruch und Bereinigung temporärer Medien nachweisen. Nur finales STT darf einen Turn auslösen.

- **MCP-Manager:** In Textual bei 80×24 und 120×40 sowie im aktivierten Browser bei 390 und 1280 Pixel Breite Profil anlegen, testen, gezielt zuweisen, ändern und entfernen. In der zweiten Oberfläche dieselbe Revision nachweisen. Konkurrenzkonflikt, CSRF, fehlende Rolle, deaktivierte Web-UI, fehlende Sandbox, ungültige URL, Schemawechsel, Timeout und Widerruf bei laufendem Aufruf prüfen.
- **GitHub:** Mit simulierten API- und MCP-Gegenstellen denselben erlaubten Lesezugriff und dieselben Verbote für fremdes Repository, fremden Fork, direkte Änderung von main und fehlende Freigabe prüfen. Geänderte Head-SHA invalidiert die Bestätigung. Nach verlorener Antwort auf PR-Erstellung darf kein zweiter PR entstehen. Kein automatischer Merge bei grünen Checks. Bei deaktiviertem MCP bleibt der native Adapter nutzbar.

- **Suche:** Mit fünf simulierten Provider-Antworten Mapping und Quellen prüfen. Alle Profile über TUI und Telegram anzeigen. Primärwahl, Tausch, Fallback aus, Default nach Konfigurationswechsel und Isolation zweier Topics nachweisen. 429 löst genau einen erlaubten Wechsel aus. Bei 403, Abbruch, leerer Liste, entzogener Freigabe und fehlendem Budget kein weiterer Versand.
- **Webfetch:** Weiterleitung auf gesperrtes Ziel, DNS-Wechsel, ungültiges TLS, Dekompressionsüberschreitung und Timeout ablehnen. HTML mit eingebetteten Instruktionen erzeugt keine Folgeaktion. Direkter Abruf bleibt bei deaktivierter Suche möglich.
- **Bitwarden:** Ohne CLI funktioniert der native Leseweg. Optionalen Adapter mit simuliertem Prozess auf exakte Eintragskennung, isolierte Umgebung, gesperrte Session, Fehler, Timeout, Abbruch und Widerruf prüfen. Live-Test nur explizit mit separatem Testtresor.

- **Geräte:** In TUI und Telegram mit isoliertem SSH-Testserver und synthetischen Konten Auswahl, Abbruch, Zielanzeige und Folgeanfrage ohne Ziel prüfen. Bei Neustart nur persistente Verbindungen öffnen. Mit injizierter Uhr Backoff, manuelles Trennen und Verbindungsverlust nach Dispatch prüfen. Keine doppelte Mutation und kein lokaler Ersatzlauf.
- **Vertrauensgrenze:** Abweichender Hostschlüssel, nicht erlaubte Zieladresse, fehlender Worker, Pfadausbruch, falscher Absender und veraltete Freigabe müssen vor der betroffenen Aktion scheitern. Bei Hostwechsel keine Client-Authentifizierung.
- **Secrets:** Nativ und in Kiri mit synthetischem Prüfwert fehlende Pflichtreferenz, falschen Verbraucher, defekten Mount, gesperrten Speicher, fehlgeschlagene Rotation sowie Widerruf während Reconnect testen. Nach Wiederherstellung keine erneute Freigabe. Prüfwert darf weder in Worker-Umgebung, Chat, Transkript, Prompt, Memory, Export, Fehlertext noch Telemetrie vorkommen.

- **Workspace:** Frische und bestehende Installation, unterbrochene Einrichtung und Neustart prüfen. Ein privates Testmerkmal darf nach Wechsel in Gruppe, Topic oder Unteragent weder im Prompt noch in Suche, Export oder Antwort auftauchen.
- **Skills:** Über TUI und Telegram anlegen, Entwurf wieder öffnen, veröffentlichen, aufrufen, ändern und zurückrollen. Zweiter Editor mit alter Revision, Symlink, ungültiges Frontmatter, gesperrter Skill und abgelaufene Freigabe dürfen die aktive Version nicht verändern.
- **Telegram:** Mit gemockter Bot-API Menüfolge, Modellwahl, paginierte Skills, Textfallback, Formatfehler, Stopp vor letztem Edit und zwei getrennte Topics prüfen. Falscher Absender, Replay und abgelaufene Buttons bleiben ohne Wirkung.
- **Befehle:** Pro registriertem Namen und Alias Dispatch, Argumente und unzulässige Fläche prüfen. Bei Konflikten aus COMMANDS.md Zielhandler nachweisen. Unbekannte Befehle und Rechteausweitungen dürfen weder Modell noch Tool starten.
- **Vorschlagsbuch** – Kurzbefehle ohne Revision und veraltete Buttons prüfen. Abbruch, falsche Route, fremder Benutzer, geänderter Bestand, Timeout und Wiederholung dürfen nichts löschen. Nach bestätigtem Reset und Neustart bleiben Buch und Sperren leer. Alte Freigaben bleiben auch bei gleicher Kennung ungültig.

- **Deployment:** In beiden Betriebsarten eine Session und einen Job anlegen, neu starten (bei Kiri Container ersetzen) und genau eine Fortsetzung prüfen. Worker-Zugriff auf Secrets, Gateway-Daten und Runtime-Socket muss scheitern. Bei fehlender Isolation muss ein Tool-Aufruf ohne Seiteneffekt abgelehnt werden. Wechsel und Rückkehr mit synthetischem Backup prüfen.

- BloodClaw startet als Always-On-Prozess und bleibt über Neustarts hinweg funktionsfähig.
- Das Gateway ist die einzige Control Plane; Kanäle, TUI und optionale Web-UI nutzen es; Web-UI ist standardmäßig aus und nur nach Aktivierung erreichbar.
- Für alle neun Adapter mit simuliertem Gegenüber Empfang, Fremdabsender, falsches Zielkonto, doppelte Zustellung, Neustart und redigierte Antwort prüfen. Bei E-Mail Versand nur mit aktiviertem SMTP. Ohne Freigaberoute darf kein geschützter Aufruf starten.
- WhatsApp-Signaturfehler und fehlende Vorlage, fremde Slack-Interaktion, Discord-Threadwechsel, XMPP-Nickwechsel, fehlende Matrix-Schlüssel und ungültigen Threema-Callback an der jeweiligen Adaptergrenze ablehnen. Echte Konten ausschließlich in expliziten Live-Tests.
- IMAP mit IDLE-Abbruch, UIDVALIDITY-Wechsel und identischem Betreff verschiedener Absender prüfen. Manipuliertes Reply-To, eingebettetes `/approve`, Trackingpixel, ZIP-Übergröße, geänderter Entwurf und SMTP-Timeout dürfen weder automatische Freigabe noch Doppelversand auslösen.
- Tool-Ausführung ist von Gateway-Credentials getrennt; Policy-Entscheidungen werden im Code durchgesetzt und protokolliert; ein Isolationsfehler führt zur Ablehnung, nicht zur ungesandboxten Ausführung.
- Die drei Autonomiestufen `readonly`/`supervised`/`full` wirken; `always_ask` sticht `full`, `auto_approve` und Session-Grants; `excluded_tools` blendet Tools vor Prompt und Ausführung aus (auch per Channel und vererbt).
- Freigaben werden über den Ursprungskanal oder eine konfigurierte `approval_route` eingeholt; Timeout, fehlender/unerreichbarer Approver und nicht-interaktive Flächen lehnen ab; unbeaufsichtigte Läufe (Cron, Heartbeat, SOP, Subagent, Dreaming, Lernjob) erteilen sich nie selbst Freigaben.
- Pfadregeln (`workspace_only`, `allowed_roots`, `forbidden_paths` inkl. Standard-Credential-Schutz) erzwingen spezifischsten Prefix, Deny bei Gleichstand und Symlink-Auflösung; Shell-Policy blockiert unbekannte/verbotene Befehle und Inline-Interpreter; die Umgebung wird minimal mit explizitem Passthrough übergeben.
- Optionale OTP-Gates, Prompt-Injection-Guard und Leak-Detector funktionieren fail closed; Tool-Receipts werden nur für erfolgreiche Aufrufe mit flüchtigem Key erzeugt und sind kein Audit-/Freigabebeweis.
- Der Tool-Lebenszyklus (Assembly → Preparation/Policy → Approval → Dispatch → optional Receipt → Logging → History) ist vollständig; parallele Ausführung nur ohne Approval-Pflicht und ohne konkurrierende Dateimutationen; Abbruch liefert nur unfertigen Aufrufen ein Abbruchergebnis.
- Alle acht Modellrollen sind konfigurierbar; Provider-Profile deklarieren Capabilities und Limits; Fallbacks sind sichtbar und getrennt attribuiert (angefragt vs. tatsächlich); abgebrochene Aufrufe und Aufrufe nach sichtbarer Ausgabe/Tool-Calls werden nie wiederholt; Kontextüberlauf wird vor Dispatch erkannt.
- `/uc` und `/uncensored` schalten Uncensored sichtbar und protokolliert um; Standard ist aus; neue Sessions starten aus.
- Alle sechs Thinking Modes sind wählbar; Auflösungsreihenfolge und Capability-Begrenzung funktionieren; `Ultra` führt den Harness-Modus aus und gewährt keine zusätzlichen Rechte.
- Memory existiert in vier Tiers; Core-Budgets werden erzwungen; `untrusted`/`system` gelangen nie automatisch in den Curated Core; Herkunft ist sichtbar; nur explizite Memory-Schreibvorgänge erzeugen Memory.
- Relationship Memory ist opt-in, nur explizit befüllbar und `forget` entfernt zugehörige Knoten/Kanten.
- Session-Historie hält ganze Turns zusammen (Tool-Call und Tool-Result nie getrennt), trimmt nach Tokenbudget/Turn-Limit, zeigt Breadcrumb und `HistoryTrimmed`, kollabiert ältere Tool-Ausgaben nur im Request (`keep_tool_context_turns`), führt vor Compaction den Memory-Flush aus und fällt bei fehlgeschlagener Summary auf sichtbares Whole-Turn-Trimmen zurück.
- Optionale Write-Approval-Gates und `forget` (inkl. Invalidierung von Evidenz und Lernjobs) funktionieren; Session Search liefert echte Nachrichten per Volltextsuche.
- Skills folgen AgentSkills/`SKILL.md` und werden progressiv geladen; `/learn`, Idle-Session-Review und `auto`/`propose`/`off` funktionieren; Skill-Skripte laufen nur als reviewbare Dateien unter Risk-Profil/Sandbox.
- Gelernte Skills sind versioniert, draftbar, per Undo/Restore rückrollbar und vor unautorisierten Änderungen durch Approval/Pin/Lock geschützt.
- Der Curator pflegt nur agent-erstellte/adoptierte Skills, archiviert wiederherstellbar, löscht nie automatisch und protokolliert Mutationen im Ledger.
- Idle Dreaming läuft nur bei echtem Leerlauf, führt genau eine Mikroarbeit pro Lauf aus (Session-Review, Memory- oder Skill-Mikropflege), ist strikt budgetiert (`Utility`, Thinking `Off`, 1–2 Aufrufe, kein Modellaufruf ohne Arbeit) und wird durch jede Nutzeraktivität sofort unterbrochen; uncommittete Ergebnisse werden verworfen.
- Die Idle-Session-Review prüft inkrementell nur das nicht reviewte Delta und schreibt den Cursor erst nach erfolgreichem Commit fort; Deep-Promotion, Konsolidierung, Skill Diet und Archivierung finden dort nicht statt.
- Night Dreaming läuft nachts in den Phasen Light → REM → Deep, führt zusätzlich fällige Curator-Läufe (Konsolidierung, Skill Diet, Cleanup) und Session-Backfill aus, schreibt dauerhaft nur über die Deep-Promotion in `MEMORY.md`, sichert Preimages und führt `DREAMS.md` als nicht-indexiertes Diary; die Planung nutzt IANA-Zeitzone und lokale Nacht-ID (DST-sicher, keine Nachholung außerhalb des Fensters).
- Night Dreaming ist gechunkt und gecheckpointet, blockiert keine Dialoge und respektiert Schwellen, Herkunfts-Gate, Verlustgrenze, Bootstrap-Budget und Quellenangaben.
- Evidenz wird redigiert/dedupliziert aus abgeschlossener Tool-Evidenz abgeleitet (nicht aus Modelltext), schließt learner-generierte Evidenz aus, und Lernjobs laufen als persistente State-Machine mit Lease, Cursor, atomarer Budget-Reserve/Reconcile, typisierten Adaptern, Revisionsprüfung und Commit-Autorisierung; `NOOP` ist Erfolg, kein rekursives Lernen.
- Cron-Jobs und SOP-Läufe haben persistente Stores/Owner, Claims gegen Doppelausführung, Catch-up-/Jitter-/Shutdown-Verhalten und fail-closed-Approvals; SOP-Runtime ist ohne `sops_dir` aus.
- Subagenten sind auf Tiefe 1 begrenzt, erben Identität/Policy/Memory-Allowlist/Provider-Allowlist und können nichts erweitern; Delegation ist standardmäßig verboten, `bounded`/`independent` wirken; Hintergrund-Delegationen besitzen eine Control-Plane-Task-Zeile, atomare Ergebnisveröffentlichung mit Digest, Abbruch und besitzergebundene Recovery.
- Goals sind im Control Plane verankert, überleben Neustarts, pausieren/wiederaufnehmen/abbrechen kontrolliert, verlangen eine explizite Abschlussentscheidung und leiten ihr Budget aus dem Usage-Ledger ab.
- MCP-Server sind nur über explizite `mcp_bundles` freigegeben; Plugins/MCP/Drittcode laufen nie im Gateway-Prozess, sondern als isolierte Worker mit minimalen Capabilities/Limits und ohne Umgebungs-Credentials; unbekannte/denied Namen verengen.
- Jeder token-tragende Modellaufruf landet append-only im Kosten-Ledger inkl. `unpriced_tokens`; Preise werden nicht rückwirkend geändert; Tages-/Monatsbudgets greifen vor dem Aufruf mit `block` (Standard) oder `warn`, Warnschwelle 80 %, Overrides nur explizit; Hintergrund-/Cron-/Subagenten-/Goal-Arbeit teilt das Budget des Eigentümers.
- Observability schreibt JSONL mit Schema-Version, `trace_id`/`span_id`, Attribution und Kategorien; Rotation/Retention funktionieren; Tool-I/O ist standardmäßig redigiert/gekürzt, LLM-Payloads sind aus, OTLP optional additiv; Logs sind kein Memory und keine transaktionale Audit-Garantie.
- `bloodclaw eval run` führt Replay-Fixtures deterministisch durch den echten Agent-Loop mit echten Tools/Mock-Provider, validiert Fixtures fail closed, prüft Dispatch-Grenzen und liefert Exit-Code 0/1 als CI-Gate; Live-Modus ist opt-in.
- Die typisierte Konfiguration ist die einzige Quelle der Wahrheit; atomare owner-only Writes, Env-Overrides nur beim Laden, Start blockiert bei Sicherheitsfehlern, keine stillen Defaults; Schema-Felder ohne Laufzeitwirkung sind als reserviert markiert.
- Tests nutzen die Fünf-Ebenen-Taxonomie, testen SQLite/FTS5/Migrationen/Transaktionen gegen echte SQLite-Datenbanken, injizieren Zeit/Zufall/Provider und decken Cancel/Timeout/verspätete Antworten ab; nutzersichtbare Behauptungen werden an der äußersten betroffenen Produktionsgrenze belegt (User-Boundary-Proof).

## 15. Quellen

**Hermes Agent:**
- Memory: https://hermesagent.com/docs/user-guide/features/memory
- Skills: https://hermesagent.com/docs/user-guide/features/skills
- Curator: https://hermesagent.com/docs/user-guide/features/curator
- Sessions: https://hermesagent.com/docs/user-guide/sessions

**OpenClaw:**
- Memory Architecture: https://docs.openclaw.ai/concepts/memory-architecture
- Memory Overview: https://docs.openclaw.ai/concepts/memory
- Thinking Levels: https://docs.openclaw.ai/tools/thinking
- Skills: https://docs.openclaw.ai/tools/skills
- Skill Workshop: https://docs.openclaw.ai/tools/skill-workshop
- Self-learning: https://docs.openclaw.ai/tools/self-learning
- Why OpenClaw: https://docs.openclaw.ai/start/why-openclaw
- Trust Boundary: https://docs.openclaw.ai/start/why-openclaw/the-trust-boundary
- Dreaming (Archiv v2026.12.15): https://github.com/openclaw/openclaw/blob/v2026.12.15/docs/concepts/dreaming.md

**0x1337Claw (Konzeptquelle, Commit `a17e8c804`):**
- Repository: https://github.com/pierelucas/0x1337Claw
- `AGENTS.md`
- `docs/book/src/security/{model,autonomy,sandboxing,tool-receipts,authentication}.md`
- `docs/book/src/architecture/{background-work-lifecycle,tool-execution-lifecycle,memory-payload-lifecycle,provider-routing-lifecycle,provider-capabilities,config-lifecycle}.md`
- `docs/book/src/architecture/decisions/ADR-008-goal-mode-control-plane-and-usage-accounting.md`
- `docs/book/src/ops/{cost-tracking,observability,eval-harness}.md`
- `docs/book/src/contributing/{testing,user-boundary-proof,privacy,agent-guidelines}.md`
- `docs/book/src/agents/{delegation,history-management,filesystem,scheduled-jobs}.md`
- `docs/book/src/sop/{how-it-works,syntax,decision-models}.md`
- `docs/book/src/tools/{mcp,relationship-memory,python-skills}.md`
- `BUILD_PLAN_SKILL_LEARNING_DREAMING.md`, `BUILD_PLAN_DREAMING_COMPLETION.md`
