# BloodClaw · Befehle nach Aufgabe

Soll-Spezifikation vom 27.12.2026. Dieser Katalog ergänzt [DESIGN.md](DESIGN.md) §12. Er beschreibt die geplante Bedienung. Die Zuordnung zu den internen Diensten und die Prüfung am Gateway stehen in [ARCHITECTURE.md](ARCHITECTURE.md) §4.

## Schnellstart

| Ich möchte … | Eingabe |
|---|---|
| eine neue Unterhaltung starten | `/new` |
| einen Lauf anhalten | `/stop` |
| eine Nebenfrage stellen | `/btw Was bedeutet FTS5?` |
| den Denkaufwand ändern | `/think high` |
| die verfügbare Denkzusammenfassung anzeigen | `/reasoning show` |
| ein Modell auswählen | `/model` |
| Suchanbieter anzeigen | `/search list` |
| einen Skill erstellen | `/skills create word-count` |
| Pluginvorschläge prüfen | `/ideas` |

**Hilfe im Chat**

`/help` zeigt häufige Aktionen und die Themenauswahl. `/commands` führt durch die für dich verfügbaren Themen. Mit `/commands suche` findest du passende Aktionen über Namen, Alias und Beschreibung. Die Treffer zeigen je Aktion einen Hauptbefehl und ein kurzes Beispiel. Erst die Detailansicht zeigt Optionen und Aliase wie `/side` für `/btw` oder `/thinking` für `/think`.

## Pluginvorschläge

`/ideas` öffnet das Buch mit offenen und verschobenen Ideen. Wähle direkt am Eintrag **Bauen**, **Später** oder **Ablehnen**. Für installierte Pakete und den Entwicklungsmodus nutze `/plugins`.

| Eingabe | Wirkung |
|---|---|
| `/ideas build word-count` | Nutzen, Rechte und Tokenlimit prüfen und den Bau einmal freigeben. Aktivierung bleibt separat. |
| `/ideas later word-count` | Um sieben Tage verschieben. Mit `/ideas later word-count 30` sind es 30 Tage. |
| `/ideas reject word-count` | Endgültig entfernen und weitere Vorschläge derselben Kennung sperren. |
| `/ideas reset` | Gesamtzahl, gesperrte Kennungen und freigegebene oder laufende Arbeiten prüfen. Nur **Buch vollständig löschen** bestätigt den Reset. |

**Nach dem Reset** können auch früher abgelehnte Ideen wieder vorgeschlagen werden. Plugins, Skills und Einstellungen bleiben erhalten. `/reset` betrifft nur die Sitzung.

## Befehlsreferenz

Öffne das passende Thema. Angaben in `[ ]` sind optional. Ersetze Platzhalter in `< >` durch eigene Werte.

<details>
<summary><strong>Unterhaltungen · starten, fortsetzen und exportieren</strong></summary>

| Aufruf oder Alias | Wirkung |
|---|---|
| `/start`, `/help [Seite]`, `/h`, `/commands [Suche]` | Einstieg, Kurzhilfe bzw. gefilterter Katalog mit Syntax, Beispielen und Verfügbarkeit |
| `/status [plugins]`, `/whoami`, `/id`, `/version`, `/profile` | Laufzeit, eigene Rolle und Handle, Version oder aktives Agentenprofil, ohne interne IDs |
| `/new [Modell]`, `/new --title <Titel>`, `/clear` | Aktuelle Session archivieren und neue öffnen. `default` löst die Modellbindung. Unbekannten Modellnamen vor Wechsel ablehnen. Clear leert zusätzlich die Anzeige. |
| `/reset [soft]` | Sessionbindung erhalten und Kontext nach Bestätigung zurücksetzen. Soft behält Transkript und löst temporäre Overrides. Kein Memory-Forget. |
| `/name`, `/title [Text]`, `/history` | Titel lesen oder setzen, Verlauf blättern |
| `/resume [search Text]`, `/sessions`, `/switch`, `/session` | Eigene frühere Sessions finden und nach Auswahl fortsetzen. Bei mehreren Treffern rückfragen. |
| `/session idle`, `/session max-age`, `/session unbind` | Bindungsdauer setzen oder Thread lösen. Diese Unterbefehle haben Vorrang vor der Suche. |
| `/fork [Titel]`, `/branch` | Unabhängige Kopie im selben Scope ohne Grants oder aktive Jobs |
| `/context [list/detail/map/json]`, `/ctx`, `/compact [Fokus]`, `/compress` | Kontextbudget ansehen bzw. nach Memory-Flush verdichten |
| `/retry`, `/undo`, `/rewind [N]` | Letzte Eingabe als neuen Auftrag bestätigen, letzten Turn aus dem aktiven Kontext nehmen oder zu einer Turn-Grenze zurückgehen. Keine automatische Wiederholung von Nebenwirkungen. |
| `/save <json/md/html>`, `/export-session`, `/export`, `/export-trajectory`, `/trajectory` | Privater, redigierter Session- bzw. Ablaufexport. Überschreiben erfordert Bestätigung. Für vollständige Sicherung explizit `/backup export` verwenden. |

</details>

<details>
<summary><strong>Laufsteuerung · stoppen, einreihen und nebenbei fragen</strong></summary>

| Aufruf oder Alias | Wirkung |
|---|---|
| `/stop`, `/pause [Grund/off]`, `/discard` | Aktuellen Lauf einschließlich seiner Kinder stoppen, als Eigentümer dauerhaft pausieren oder ausdrücklich wieder aufnehmen oder einen nach Absturz ungeklärten Auftrag ohne Wiederholung verwerfen |
| `/queue [list/edit/rm/move/clear]`, `/q`, `/followup <Text>` | Warteschlange anzeigen und ändern. Freitext reiht einen Turn ein. `/queue mode <Modus>` ändert ausdrücklich das Verhalten. |
| `/busy [queue/steer/interrupt/status]`, `/steer <Text>`, `/tell` | Verhalten bei laufendem Turn setzen oder Hinweis am nächsten sicheren Übergang einfügen |
| `/btw <Frage>`, `/side` | Isolierte Nebenfrage ohne History-Mutation oder Schreibtools, mit regulärer Kostenbuchung |

</details>

<details>
<summary><strong>Denkaufwand, Ausgabe, Kosten und Stimme</strong></summary>

| Aufruf oder Alias | Wirkung |
|---|---|
| `/think`, `/thinking`, `/t`, `/reasoning`, `/reason` | Stufen gemäß DESIGN §5. Bei Reasoning steuern show/hide/on/off/stream nur verfügbare freigegebene Zusammenfassungen. Für abgeschalteten Aufwand `/think off` verwenden. Keine internen Denkprotokolle. |
| `/fast [status/on/off/default]`, `/uc`, `/uncensored` | Unterstützte Prioritätsverarbeitung nach Kostenhinweis bzw. ausdrücklich sichtbarer Rollenwechsel |
| `/verbose`, `/v`, `/focus`, `/trace` | Umfang des redigierten Fortschritts oder der Plugin-Diagnose einstellen |
| `/usage [tokens/full/off/cost/reset]`, `/cost`, `/insights [Tage]` | Verbrauch, Fußzeile, Kosten und Trends. Reset betrifft nur die Anzeige, niemals Ledger oder Limits. |
| `/voice [on/off/tts/status]`, `/tts [status/provider/limit/audio]`, `/talkvoice` | Sprachmodus, Vorlesen und verfügbare Stimme auswählen |

</details>

<details>
<summary><strong>Modelle · Anbieter, Rollen und Fallbacks</strong></summary>

| Aufruf oder Alias | Wirkung |
|---|---|
| `/model`, `/mod`, `/model status` | Auswahl öffnen bzw. effektive Rolle, Herkunft, Datenziel, Laufzeit und Fallbacks prüfen |
| `/providers`, `/models`, `/model list` | Konfigurierte Anbieter und zugängliche Modelle mit Status und Filtern anzeigen |
| `/models <Profil> [Seite]`, `/models search <Text>`, `/models local` | Nach Anbieter, Namen oder lokalem Betrieb filtern |
| `/model <Profil/Modell-ID>`, `/model <Alias>` | Primary für die Session fest wählen. Optional mit `--runtime <Name>` die erlaubte Variante bestimmen. |
| `/model default`, `/default` | Primary-Override löschen. Die Modellwahl anderer Rollen und die Websuche bleiben erhalten. |
| `/model roles`, `/model role <Rolle> [Referenz]` | Alle Zuordnungen ansehen oder eine Rolle gezielt auswählen. Mit `default` deren Override entfernen. |
| `/model fallbacks <Rolle> [list/set/off/default]` | Ersatzliste ansehen, mit `set <Ref1> <Ref2> …` in Reihenfolge setzen, ausschalten oder wieder erben |
| `/model task <Aufgabe> [auto/main/Referenz/default]` | Hilfsaufgabe anzeigen oder zuordnen. Default entfernt die Zuordnung auf dieser Ebene. |
| `/decision [status/model/default]`, `/embedding [status/model/default]` | Rollenstatus, kompatible Modelle oder Rücksetzung. Ein Wechsel des dauerhaften Index erfordert Betreiberrechte und eine bestätigte Migration. |
| `/stt model <Referenz>`, `/tts model <Referenz>`, `/stt default`, `/tts default` | Spracherkennung und Synthese unabhängig wählen oder zurücksetzen |
| `/stt status`, `/stt language <Sprache>`, `/tts voices`, `/tts voice <Name>` | Sprachprofil prüfen, Erkennungssprache setzen und kompatible Stimmen wählen |

Rollen sind `primary`, `utility`, `decision`, `embedding`, `stt`, `tts` und `uncensored`. `fallback` öffnet die Ersatzliste von Primary. Die Auswahl eines Uncensored-Modells aktiviert die Rolle nicht. Für die Aktivierung gilt ausschließlich `/uc` bzw. `/uncensored`.

Ohne Flag gilt `-s` bzw. `--session`. `-a` bzw. `--agent` und `-g` bzw. `--global` ändern mit Verwaltungsrecht und bestätigtem Diff ausschließlich die gewählte Ebene. Bestehende engere Overrides bleiben bestehen und werden angezeigt. Telegram-Buttons ändern nur die Session. Keine Sitzungsauswahl darf eine gemeinsame Neuindizierung starten. Ohne kompatiblen Index die Auswahl mit Hinweis auf den erforderlichen Aufbau ablehnen.

Beispiel mit bereits eingerichteten Aliasen. `/model role decision router-local` wählt den lokalen Klassifikator, `/stt model speech-local` die lokale Transkription und `/tts model voice-api` die freigegebene externe Synthese. `/model role decision default` setzt nur Decision zurück.

</details>

<details>
<summary><strong>Skills, Lernen und Gedächtnis</strong></summary>

| Aufruf | Wirkung |
|---|---|
| `/skill [Name] [Aufgabe]`, `/<skill-name>` | Ohne Namen Auswahl öffnen. Eindeutigen aktiven Skill aufrufen. Unbekannten Namen nach `/skill` suchen, niemals automatisch installieren. |
| `/skills [list/search/view]`, `/bundles` | Index durchsuchen, Detailansicht oder verfügbare Pakete öffnen |
| `/skills create <slug>`, `/skills edit <slug>` | Privaten Editor nach DESIGN §8 öffnen. Beispielablauf siehe unten. |
| `/skills draft <slug>`, `/skills diff <id>`, `/skills publish <id>` | Entwurf fortsetzen, Änderungen vergleichen oder geprüfte Fassung zur Veröffentlichung einreichen |
| `/skills history <slug>`, `/skills rollback <slug> <Version>` | Versionen anzeigen oder frühere Fassung als neue Revision vorlegen |
| `/skills pin/unpin/lock/unlock/archive/restore/adopt <slug>` | Jeweils eine Lifecycle-Aktion mit Rechteprüfung |
| `/skills install <Quelle>`, `/skills audit <slug>` | Optionales Registry-Bundle isoliert prüfen und als Entwurf importieren bzw. erneut prüfen |
| `/skills pending/approve/reject`, `/memory pending/approve/reject/forget` | Getrennte Freigabewarteschlangen und Vergessen nach DESIGN §12. Sammelaktion nur für die angezeigten Revisionen. |
| `/learn [Quelle]`, `/learn drafts`, `/learn undo <id>`, `/refine [Fokus]`, `/curator` | Lernen, Entwürfe, Undo, begrenztes Review einreihen oder Pflegevorschläge prüfen. Keine Deep-Promotion am Tag. |
| `/journey`, `/learning`, `/memory-graph`, `/dreaming` | Lernverlauf bzw. Dreaming-Steuerung. Graph nur bei Opt-in, keine automatische Befüllung. |
| `/init`, `/personality`, `/reload skills`, `/reload-skills` | Workspace-Regeln bzw. Persona als Diff vorlegen oder geprüften Skill-Index neu laden |

**Beispiel:** Mit `/skills create weekly-report` Beschreibung und Arbeitsschritte eintragen, als Entwurf sichern, Diff prüfen und veröffentlichen. Mit `/skill weekly-report Wochenübersicht` testen. Danach über `/skills edit weekly-report` die Gliederung ändern. Nach Veröffentlichung zeigt `/skills history weekly-report` beide Fassungen. `/skills rollback weekly-report 1` legt nach Bestätigung Version 3 an.

</details>

<details>
<summary><strong>Aufgaben · Ziele, Agenten und Zeitpläne</strong></summary>

| Aufruf oder Alias | Wirkung |
|---|---|
| `/goal`, `/subgoal`, `/plan` | Ziel starten oder steuern, Teilziel verwalten bzw. ausschließlich einen Plan erstellen |
| `/agents`, `/tasks`, `/subagents list/log/info`, `/bg`, `/review` | Eigene Aufgaben prüfen, Hintergrundauftrag oder unabhängiges Review mit höchstens geerbten Rechten anfordern |
| `/cron`, `/loop [Intervall] <Text>`, `/proactive` | Geplante Arbeit verwalten. Wiederholungen mit `/loop status` prüfen und `/loop stop <Name>` beenden. Unbeaufsichtigte Jobs dürfen sich keine Rechte erteilen. |
| `/suggestions`, `/suggest`, `/blueprint`, `/bp` | Automationsvorschläge prüfen oder Vorlagen ausfüllen. Vor Aktivierung Zeit, Budget und Zielroute bestätigen. |

</details>

<details>
<summary><strong>Kanäle und Freigaben</strong></summary>

| Aufruf oder Alias | Wirkung |
|---|---|
| `/activation mention/always`, `/send on/off/inherit`, `/mute [Dauer]` | Gruppenaktivierung, Versandregel und Stummschaltung. Allowlist bleibt bindend. |
| `/topic [off/help]`, `/sethome`, `/set-home`, `/set_home`, `/handoff` | Telegram-DM-Themen verwalten, Standardziel bestätigen oder Sessionübergabe an beidseitig autorisierte Route anfragen |
| `/channels`, `/platforms`, `/platform`, `/gateway` | Adapterstatus anzeigen, mit Betriebsrecht einzelne Adapter pausieren oder fortsetzen |
| `/approvals pending`, `/approve <id> once/session`, `/deny <id>` | Gebundene Entscheidung. Ohne ID nur bei genau einem passenden offenen Vorgang. Always gilt höchstens für die Session und nie bei always_ask. |

</details>

<details>
<summary><strong>Plugins · Modus, Installation und Aktivierung</strong></summary>

Geplante Gateway-Befehle. `/plugin` ist Alias für `/plugins`. Verwaltung erfordert eine berechtigte Betreiberoberfläche. Im privaten Chat dürfen berechtigte Nutzer die sichtbaren Plugins abfragen und Entwürfe anfordern.

| Befehl | Wirkung |
|---|---|
| `/plugins`, `/plugins list`, `/plugins inspect <Name>` | Manager bzw. gefilterte Paketdetails samt Nutzungsskill anzeigen |
| `/plugins mode`, `/plugins mode auto`, `/plugins mode approval`, `/plugins mode off` | Effektiven Modus anzeigen oder als Betreiber ändern |
| `/plugins create <Aufgabe>`, `/plugins drafts` | Modus beachten und Entwicklung anfragen bzw. schon erstellte Entwürfe prüfen |
| `/plugins install <Name>`, `/plugins update <Name>`, `/plugins reload <Name>` | Lokalen Ordner einlesen, Kandidaten vergleichen oder erneut prüfen. Keine implizite Aktivierung. |
| `/plugins audit <Name>`, `/plugins test <Name>` | Prüfbericht bzw. gesondert autorisierten Sandbox-Test anfordern |
| `/plugins enable <Name>`, `/plugins disable <Name>` | Freigabedialog für konkrete Revision öffnen oder Plugin einschließlich Skill sperren |
| `/plugins rollback <Name> <Revision>`, `/plugins remove <Name>` | Frühere Generation zur Prüfung vorlegen bzw. deaktivieren und archivieren |
| `/skill <Name> [Aufgabe]` | Zugehörige Anleitung über den normalen Skill-Pfad laden. Keine zusätzlichen Rechte. |

</details>

<details>
<summary><strong>MCP · Server, Tools und Berechtigungen</strong></summary>

Die Manager öffnen sich in TUI und aktivierter Web-UI. In autorisierten privaten Kanalchats zeigt der nackte Befehl eine gefilterte Übersicht. Profile, Rechte und Bindungen nur in den Verwaltungsoberflächen ändern. Secret-Werte sind keine Argumente.

| Aufruf | Wirkung |
|---|---|
| `/mcp`, `/mcp list`, `/mcp status [Server]` | Manager, Serverliste oder Verbindungsstatus |
| `/mcp tools <Server>`, `/mcp bundles` | Effektive Werkzeuge bzw. Zuweisungen prüfen |
| `/mcp add`, `/mcp edit <Server>`, `/mcp test <Server>` | Profilassistent, Änderung oder begrenzte Diagnose |
| `/mcp enable <Server>`, `/mcp disable <Server>`, `/mcp remove <Server>` | Aktivierung oder Entfernung mit Folgenvorschau |
| `/mcp reload [Server]`, `/reload mcp`, `/reload-mcp` | Geprüfte Definitionen neu laden, Katalogänderungen zur Prüfung vorlegen |

</details>

<details>
<summary><strong>GitHub · Repositories, Issues und Pull Requests</strong></summary>

| Aufruf | Wirkung |
|---|---|
| `/github`, `/github status`, `/github repos` | Verbindung, effektive Rechte und erlaubte Projekte anzeigen |
| `/github use <owner/repo>`, `/github default` | Repository für diese Session wählen bzw. Auswahl löschen. Ohne eindeutiges Ziel vor dem Zugriff nachfragen. |
| `/github branches`, `/github file <Pfad>`, `/github commits`, `/github releases` | Repository erkunden |
| `/github issues [Suche]`, `/github issue <Nummer>`, `/github issue create` | Issues suchen, öffnen oder Entwurf erstellen |
| `/github prs`, `/github pr <Nummer>`, `/github pr create`, `/github pr review <Nummer>` | PR-Liste, Detailansicht, Erstellung oder Review-Dialog |
| `/github checks <PR>`, `/github actions`, `/github logs <Lauf>` | Checks, Workflow-Läufe und redigierte Logs anzeigen |

`/github` ist ein reservierter Kernbefehl. Gleichnamige Skills bleiben über `/skill github` erreichbar. Dialoge dürfen Änderungen nur nach der aktionsgebundenen Freigabe auslösen.

</details>

<details>
<summary><strong>Web · Suchanbieter, Suche und Seitenabruf</strong></summary>

| Aufruf | Wirkung |
|---|---|
| `/search`, `/search list`, `/search providers` | Alle für diesen Nutzer konfigurierten Suchprofile mit Status und Auswahl anzeigen |
| `/search status` | Konfigurierte und aktuell wirksame Reihenfolge sowie letzten Anbieterwechsel anzeigen |
| `/search use <Profil>`, `/search primary <Profil>` | Primärprofil für die aktuelle Session wählen |
| `/search fallback <Profil>`, `/search fallback off` | Ersatzprofil wählen oder für die Session deaktivieren |
| `/search default` | Beide Overrides entfernen und aktuelle Standardkombination bestätigen |
| `/search query <Text>` | Mit der wirksamen Reihenfolge suchen. Text nach query ist nie ein Steuerbefehl. |
| `/fetch <URL>`, `/webfetch <URL>` | Eine erlaubte Seite direkt abrufen und lesbaren Text extrahieren |

`/websearch` ist ein vollständiger Alias für `/search`. Unterbefehle einschließlich `Default` ignorieren Groß- und Kleinschreibung. Profilnamen sind eindeutig. Unbekannte Wahl ohne Änderung oder Versand ablehnen. `/default` bleibt ausschließlich die Modellrücksetzung. Suchprofile sind unabhängig von `/model` und `/models`.

</details>

<details>
<summary><strong>Geräte und Secrets</strong></summary>

| Aufruf | Wirkung und Grenze |
|---|---|
| `/devices`, `/devices list`, `/devices status [Alias]` | Im autorisierten privaten Chat freigegebene SSH-Ziele, Modi und Status ansehen. Keine Verbindungsdaten im Chat. |
| `/devices use <Alias> <Aufgabe>` | Ziel einmalig an diese Anfrage binden. Keine automatische Freigabe und kein Wechsel der Session. |
| `/devices add`, `/devices verify <Alias>`, `/devices connect <Alias> [persistent]`, `/devices disconnect <Alias>`, `/devices remove <Alias>` | Nur lokale Betreiber-TUI. Ohne Zusatz öffnet Connect eine Verbindung bei Bedarf. Disconnect deaktiviert auch Reconnect. |
| `/secrets`, `/secrets list`, `/secrets status <Handle>`, `/secrets audit` | Nur lokale Betreiber-TUI. Metadaten, fehlende Bindungen und offene Widerrufe prüfen. |
| `/secrets add`, `/secrets test <Handle>`, `/secrets rotate <Handle>`, `/secrets revoke <Handle>`, `/secrets remove <Handle>` | Geschützten lokalen Dialog öffnen. Keine Werte als Argumente, keine Ausgabe gespeicherter Werte. |

`/pair` bleibt für Kanal- und Gerätepairing am Gateway zuständig. `/devices` verwaltet ausgehende SSH-Ziele. Das kurze Telegram-Menü bleibt unverändert. `/commands` zeigt berechtigten Nutzern die Geräteauswahl.

</details>

<details>
<summary><strong>Betrieb, Diagnose und lokale Oberfläche</strong></summary>

| Aufruf | Wirkung und Grenze |
|---|---|
| `/health`, `/doctor` | Lokaler Betriebszustand bzw. schreibfreie Diagnose. Reparaturen, Installation und Update-Anwendung nur über die [lokale Betreiber-CLI](first_build/tooling.md). |
| `/profiles`, `/profile use <Alias>` | Berechtigte Agentenprofile anzeigen oder in eine getrennte Sitzung wechseln. Keine automatische Kontextübernahme. |
| `/pair pending`, `/pair revoke <Handle>` | Lokale Betreiberansicht für Anfragen und Widerruf von Gerätezugriffen |
| `/incognito on`, `/incognito status`, `/incognito off` | Flüchtigen privaten Dialog öffnen, Grenzen anzeigen oder verwerfen. Nur in zulässiger TUI oder Web-UI. |
| `/heartbeat`, `/hb` | Regelmäßige Prüfungen anzeigen. Mit `create`, `test`, `pause` oder `resume` einen Cron-Job verwalten. Test ohne Zustellung. |
| `/checkpoints`, `/rollback <Handle>` | Gesicherte Projektänderungen anzeigen oder Rücknahme mit Konfliktprüfung vorbereiten. Keine Rücknahme externer Aktionen. |
| `/browser status`, `/browser open <URL>`, `/browser stop` | Optionalen isolierten Browser prüfen, erlaubte Seite öffnen oder Profil schließen. Nur mit freigegebenem Adapter. |
| `/tools`, `/toolsets`, `/allowlist`, `/pair` | Effektive Werkzeuge bzw. Zugriffsliste und Gerätepaarung prüfen. Änderungen nur über autorisierte Verwaltung. |
| `/config`, `/reload` | Redigierte Konfiguration und Komponenten prüfen. Änderungen mit validiertem Diff. Kein Secret-Import aus Chattext. |
| `/login`, `/connectors`, `/restart`, `/update` | Lokale Betreiberoberfläche für Anmeldung, Konten, kontrollierten Neustart oder Updateprüfung |
| `/debug`, `/diagnostics`, `/egress`, `/dashboard` | Lokale Diagnose, Netzwerkstatus und Übersicht. Kein automatischer Upload. |
| `/backup`, `/snapshot`, `/snap`, `/import` | Lokale Sicherung oder geprüften Import vorbereiten. Vollständiges Restore nur per Betreiber-CLI. |
| `/diff`, `/worktree`, `/prompt`, `/compose`, `/copy`, `/paste`, `/image` | TUI für Projektänderungen, Worktrees, Eingabeeditor, Zwischenablage und lokale Anhänge |
| `/palette`, `/skin`, `/redraw`, `/timestamps`, `/footer`, `/statusbar`, `/sb`, `/battery`, `/indicator`, `/details`, `/detail`, `/density` | Lokale Darstellung, Statusleiste und Detaildichte |
| `/wake`, `/exit`, `/quit` | Opt-in für lokales Aktivierungswort bzw. TUI verlassen. Gateway läuft weiter. |

</details>

<details>
<summary><strong>Bedienregeln und Kanalgrenzen</strong></summary>

Standard sind TUI und autorisierte interaktive Chats. Alle interaktiven Adapter verwenden dieselbe Registrierung mit ihren jeweils verfügbaren Funktionen. Slack und Discord können über den nativen Einstieg `/bloodclaw <Befehl> [Argumente]` auf die autorisierten Befehle zugreifen. In XMPP und Matrix ist zusätzlich `!bc <Befehl> [Argumente]` vorgesehen. WhatsApp und Threema verwenden Textbefehle. In E-Mails werden keinerlei Befehle oder Freigabeantworten ausgewertet. Persönliche Daten und Schreibdialoge sind auf private, berechtigte Sitzungen begrenzt. Betriebsänderungen benötigen den Eigentümer oder eine explizit delegierte Administrationsrolle. Freigaben bleiben an die ursprüngliche Route gebunden. Ohne passende Fähigkeit ist der Befehl in der Hilfe ausgeblendet und liefert bei direkter Eingabe einen lokalisierten Hinweis. Niemals an ein Sprachmodell weiterleiten.

Bei Telegram wird aus einem Bindestrich im registrierten Namen ein Unterstrich. Die Textform bleibt gültig. Beispiel ist `/reload_skills` für `/reload-skills`. Das Kurzmenü ist eine Auswahl. Die vollständige Liste für den aktuellen Nutzer liefert `/commands`. Argumente in eckigen Klammern sind optional. Freitext nach dem Befehl ist Nutzereingabe, keine rekursive Befehlsfolge.

</details>

<details>
<summary><strong>Kompatibilität · ältere Vorschlagsbefehle</strong></summary>

Die alten Formen bleiben für bestehende Verweise gültig und erscheinen nur in den Details. Eine veraltete Revision wird immer abgelehnt.

| Frühere Eingabe | Heute |
|---|---|
| `/plugins proposals` | `/ideas` |
| `/plugins go <Kennung> <Revision>` | `/ideas build <Kennung>` |
| `/plugins later <Kennung> <Revision> [Tage]` | `/ideas later <Kennung> [Tage]` |
| `/plugins reject <Kennung> <Revision>` | `/ideas reject <Kennung>` |

</details>

## Kompatibilitätsgrenzen

- `/bash` ist ausschließlich eine Oberfläche für das reguläre Sandbox-Shelltool. `/exec`, `/elevated`, `/elev` und `/yolo` dürfen den effektiven Status erklären, jede Lockerung wird abgelehnt. Kein Hostzugriff und keine Abschaltung von Freigaben.
- Beispiele wie `/youtube-content` und `/pdf` sind dynamische Skill-Namen. Auch lokale Kurzbefehle wie `/deploy` und `/inbox` existieren nur bei expliziter Registrierung. Plattformspezifische Befehle bleiben auf dem jeweiligen Adapter.
- Optionale Integrationen reservieren `/acp`, `/codex`, `/codex-runtime`, `/moa`, `/kanban`, `/pet`, `/hatch` und `/generate-pet`. Ohne explizit freigegebenen Adapter keine Ausführung.
- Produktspezifische Assistenten und Kontoaktionen `/openclaw`, `/hermes`, `/billing`, `/subscription`, `/topup` und `/upgrade` sind nicht Teil des Kerns. `/autoprune` ist wegen der Aufbewahrungsregeln deaktiviert. Alle melden die fehlende Unterstützung ausdrücklich.

## Vergleichsgrundlage

- [OpenClaw – Befehle und Aliase](https://docs.openclaw.ai/tools/slash-commands)
- [Hermes – CLI, Messaging und Aliase](https://hermesagent.com/docs/reference/slash-commands)
- [OpenClaw – Workspace](https://docs.openclaw.ai/concepts/agent-workspace)
- [OpenClaw – Telegram](https://docs.openclaw.ai/channels/telegram/messaging)

Verglichen wurden die dokumentierten Befehlstabellen. Dynamisch geladene Skill- und Plugin-Namen sind installationsabhängig. Bei Konflikten gilt für Reset und Export die OpenClaw-Variante, für die Warteschlange mit Freitext die Hermes-Variante. Produktgebundene Optionen, Rohdatenexport und Rechteerweiterungen werden nicht pauschal übernommen.
