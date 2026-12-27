# Abgleich von Spezifikation, Build-Plan und Code

**Prüfstand `45befcc`.** Diese Ergänzung ist Teil der jeweiligen Phasenabnahme. Die Paketnummern bleiben stabil. Die Tabelle benennt das verantwortliche Arbeitspaket und die noch erforderliche äußere Prüfung. Die Detailverträge darunter schließen Lücken im bisherigen Plan. Ein genannter Testpfad ist ein Arbeitsauftrag, solange kein Lauf mit Revision und Ergebnis vorliegt.

## 1. Was ist tatsächlich vorhanden?

| Phase und Quelle | Versionierter Bestand | Geplante Grenze und noch erforderlicher Nachweis |
|---|---|---|
| 1 · Architektur §12.3 | Turn, CLI, Replay, drei Traces | AP-1.1–7. Deadline, Abbruch, Session-Zuordnung und Fixture-Laden im installierten Wheel |
| 2 · Architektur §§4, 14 | Config, Bootstrap, SQLite v4 | AP-2.1–8 und W. Autorisierter Workspace, Eigentümer, Queue, Neustart und Diagnose ohne Seiteneffekt |
| 3 · Design §6 | Policy, Dispatcher und Isolationsbaustein | AP-3.1–9. Echter Prozess unter getrennter Identität, Approval, OTP, Leak-Schutz, Receipt und verweigerter Dispatch |
| 4 · Architektur §§3, 5, 11 | Separater SecretManager, Bitwarden-CLI, Budget und Router | AP-4.1–9 und S. Auflösung je Zweck, realer Adapter gegen Testserver, Stream-Abbruch, Budget nach Crash und redigierte Logs |
| 5 · Design §§2, 4, 5, 12 | Registry und Modellkatalog | AP-5.1–10 und M. Tatsächlicher Chat über Textual und Gateway, Rollen, Thinking, Sprach- und Modellwechsel |
| 6 · Design §§2–3 | Keine versionierten Kanaladapter | AP-6.1–9 und C. Telegram, Signal, opt-in Web-UI, Medien und gebundene Freigaben |
| 7 · Design §3 | Keine versionierten weiteren Adapter | AP-7.1–10 und C. Sieben zusätzliche Adapter, dieselbe Vertragssuite für alle neun |
| 8 · Architektur §§7–8 | Keine produktive Memory- oder Skill-Laufzeit | AP-8.1–10 und W/L. Vier Tiers, History, Recall, Forget, Editor, Verteilung und Herkunft |
| 9 · Architektur §10 | Keine produktiven Scheduler | AP-9.1–9. Cron, Heartbeat, Webhooks, SOP, Goals, Delegation, Priorität und Crash-Recovery |
| 10 · Design §§8, 9.6 | Keine verdrahtete Lernpipeline | AP-10.1–7 und L. Autorisierte Evidenz, Job, Budget, typisierte Mutation, Rücknahme und Ausschluss rekursiven Lernens |
| 11 · Design §9 | Kein laufendes Dreaming | AP-11.1–8 und L. Je eine Idle-Unit, Light/REM/Deep, Curator, Diary, DST, Abbruch und Wiederanlauf |
| 12 · Design §§2, 6 | Keine produktive Web-, SSH- oder Browserintegration | AP-12.1–9 und S. Suche, Fetch, Medien, Dateien, isolierter Browser und dauerhafte SSH-Verbindungen |
| 13 · Design §10.5 | Kein MCP-/GitHub-Manager | AP-13.1–10 und S. Identische Rechte und Mutationen über TUI/Web sowie MCP/native GitHub-API |
| 14 · Architektur §12.2 | Python-SDK, Strukturprüfung und Wortzähler | AP-14.1–8 und P. Hot-Reload mit unveränderlichen Generationen, isoliertem Worker, Adapterarten und Begleit-Skill |
| 15 · Design §10.5 | Eigenständige DevelopmentQueue und Autorenskill | AP-15.1–8 und P/L. Echte Bedarfserkennung, Entwurfsjob, vollständiger Reset und getrennte Aktivierung |
| 16 · Architektur §14 | Bestehende Gateway-CLI, kein Dienstinstaller | AP-16.1–10 und [T1–T5](tooling.md). Offline-Installation, Update, Doctor, Backup/Restore, tatsächliche Betriebsnachweise nativ und Kiri |

**Quellen und Beweisgrenzen.** Die verbindlichen Anforderungen stehen in [AGENTS.md](../AGENTS.md), [Architektur](../ARCHITECTURE.md), [Design](../DESIGN.md) und [Befehlskatalog](../COMMANDS.md). Die älteren Fortschrittsmarkierungen im [Build-Plan](../BUILD_PLAN.md) sind keine Betriebsfreigabe. Geprüft wurde der versionierte Bestand. Lokale Entwürfe außerhalb von Git bleiben unangetastet. Eine vollständige Verhaltensprüfung ist erst an der jeweiligen implementierten Grenze möglich.

## W · Workspace und Identität

**W1, AP-2.8.** ADD `src/bloodclaw/gateway/workspace.py` und `src/bloodclaw/workspace_templates/`. MODIFY `gateway/bootstrap.py`, `storage/worker.py`, `cli.py` und die Wheel-Inhaltsprüfung. `WorkspaceService.plan(owner_scope, root) -> WorkspacePlan` ermittelt den privaten, kanonischen Stamm. Pro Eigentümer und Agent genau eine nicht überlappende Wurzel. Erster Standard ist `~/.bloodclaw/workspace/`. Bestehende Projekt-Checkouts niemals zur Quelle von Betreiberinstruktionen machen. Symlink, fremder Besitzer, überlappende Root oder unsicheres Elternverzeichnis blockieren die Initialisierung.

| Datei oder Verzeichnis | Anlage und Nutzung |
|---|---|
| `AGENTS.md` | Betreiberregeln und Abschnitt `## Tools`. Eine ältere `TOOLS.md` per Vorschau und expliziter Zustimmung einmalig übernehmen. Keine parallele aktive Quelle |
| `SOUL.md`, `IDENTITY.md` | Persona und Identität. Vorhandene Dateien unverändert lassen. Änderungen nur nach bestätigtem Diff |
| `USER.md`, `MEMORY.md` | Privater begrenzter Snapshot. Kein automatischer Zugriff in Gruppen, Threads, fremden DMs oder delegierten Läufen |
| `memory/YYYY-MM-DD.md` | Verzeichnis bei Einrichtung, Tagesdatei erst beim ersten zulässigen Eintrag nach lokaler Agentenzeit. Heute und gestern priorisieren |
| `BOOTSTRAP.md` | Einmaliger Einrichtungsdialog. Entfernen nur nach bestätigtem Abschluss und bei unveränderter eigener Vorlage |
| `BOOT.md`, `HEARTBEAT.md` | Optionale Checklisten, nur über aktivierten Start-Hook bzw. Cron. Keine eigenen Rechte oder zusätzliche Zeitplanung |
| `skills/<slug>/SKILL.md` | Manuelle und gelernte Workspace-Skills. Plugin-Skills werden direkt aus der aktiven Generation projiziert |
| `DREAMS.md` | Erst bei aktiviertem Diary erzeugen. Aus Prompt-Bootstrap, Recall und Lernevidenz ausschließen |

**W2, AP-2.8 und AP-16.2.** `apply(plan, principal) -> BootstrapProgress` schreibt fehlende Vorlagen exklusiv. In `gateway_state` je validiertem Scope einen versionierten Schlüssel für `pending → awaiting_confirmation → completed` und verarbeitete Vorlagendigests reservieren. Keine neue Tabelle. Vor jedem nächsten Schritt erneut Pfad und Dateizustand prüfen. Crash nach Dateianlage vor Marker darf Nutzerdaten nie überschreiben. Fehlende Datei bei abgeschlossenem Setup startet den Dialog nicht erneut. Bei noch offenem Setup den vorhandenen Fortschritt anbieten. Dieselbe Methode bei `gateway init` und `onboard` verwenden. Alte Workspace-Daten, die keiner bestätigten Identität zugeordnet sind, bis zur Klärung isolieren.

**W3, AP-5.7 und AP-8.2–5.** `load_context(scope, budget) -> WorkspaceSnapshot` liest erst nach Berechtigungsprüfung Regeln, Identität, Persona, erlaubten Core und Tagesnotizen. Herkunft bleibt im Store. Vor Phase 8 keine improvisierte Memory-Persistenz. Alle Dateitools und Worker-Zuordnungen blockieren generische Änderungen an diesen Steuerdateien. `tests/system/test_workspace_bootstrap.py` installiert aus dem Wheel, unterbricht zwischen Anlage und Marker, ändert eine Datei und startet zweimal neu. `tests/system/test_workspace_scope.py` prüft einen privaten Marker in fremder Sitzung, Fork, Suche, Export, Prompt, Cache und nach Restore. Erwartung jeweils null Treffer.

## M · Modelle, Anbieter und Sprache

**M1, AP-5.7.** Die sechs Gruppen und alle Angebote aus [Architektur §5.2](../ARCHITECTURE.md#anbieterziele-und-protokolle) sind die Zielmenge. Fünf Transportfamilien allein belegen keine Anbieterunterstützung. ADD `src/bloodclaw/providers/presets.py` mit `ProviderPreset(id, family, auth_kind, deployment, region, capabilities, evidence_ref)`. Ein Preset ist eine Einrichtungsvorlage. Laufzeitquelle bleiben `providers.<profil>`, `models.catalog`, `models.aliases`, `models.roles` und `models.tasks`. Nur explizit konfigurierte Ziele kontaktieren. Keine Discovery im LAN. Modell-IDs nur am ersten Schrägstrich zerlegen.

| Reihenfolge | Umsetzung und Nachweis |
|---|---|
| 1 | OpenAI Chat/Responses, Anthropic Messages, Gemini und Ollama über AP-5.7 mit Streaming-, Fehler- und Toolvertrag belegen |
| 2 | Direkte, regionale, Coding- und Inferenzangebote einzeln zuordnen. Insbesondere OpenCode Go und Zen, DeepSeek, DeepInfra, Mistral, Qwen, GLM, Kimi und MiniMax mit getrennten Tarif- und Auth-Profilen führen |
| 3 | Router und eigene Endpoints einschließlich OpenRouter, vLLM, LM Studio und llama.cpp mit konfigurierter Basis-URL prüfen. Bedrock, Azure und Vertex nur mit belegtem Auth- und Anfragevertrag zulassen |
| 4 | Für sämtliche übrigen Einträge aus §5.2 eine geprüfte Zuordnung oder einen konkreten offenen Blocker dokumentieren. OAuth-, Coding- und Abo-Zugänge ausschließlich bei offiziell unterstützter Schnittstelle anbieten. Keine Annahme aus bloßer Protokollähnlichkeit |

ADD `tests/component/test_provider_coverage.py` prüft die Menge der separat zugeordneten Zielnamen gegen die sechs Tabellenzeilen aus §5.2. Gruppierte Namen und Varianten explizit auflösen. Pro Angebot offiziellen Nachweis mit Prüfdatum und eine synthetische Request-/Response-Fixture hinterlegen. Fehlende Zuordnung, simulierte Erfolgsmeldung ohne Adapter und unbekannte Capabilities dürfen nicht als unterstützt erscheinen. Gesperrte Angebote bleiben offene Abnahmepunkte. Keine Geheimnisse, Nutzdaten oder Abonnementberechtigungen im Preset.

**M2, AP-5.6/7.** Primary, geordneter Fallback, Utility, Decision, Embedding, STT, TTS und Uncensored separat auflösen. Für Decision, Embedding, STT und TTS alle zwölf Kombinationen aus Rolle und `local_worker|self_hosted|api` in `tests/integration/test_model_execution_modes.py` parametrisieren. ONNX-Decision darf keine Rechte erteilen. Embedding-Wechsel mit gleicher Dimension, aber anderem Fingerprint erzwingt getrennten Index. STT-Ausfall bietet Texteingabe, TTS-Ausfall erhält die Antwort. `local_only` mit fehlender Laufzeit ergibt null externe Aufrufe. Je Rolle eine kleine reale lokale Inferenz als eigener Nachweis. Ohne Modellartefakt bleibt dieser Nachweis offen.

**M3, AP-5.5/6.** Über TUI und Telegram die sechs Denkstufen, explizit unzulässige Stufe, vererbte Begrenzung, sichtbares `/uc`, `/reasoning` für verfügbare Zusammenfassungen und `/btw` bzw. `/side` ohne Mutation der Hauptsession prüfen. Bei abgebrochenem Stream und sichtbarer Teilausgabe kein zweiter Anbieteraufruf. Angefragte und tatsächliche Route inklusive Kosten getrennt anzeigen.

## C · Kanäle, Oberflächen und Befehle

**C1, AP-6.4 und AP-6.9.** `tests/system/test_telegram_navigation.py` mit simuliertem Bot-API-Transport ergänzen. Menüfolge nach lokalen Einträgen exakt `/new`, `/stop`, `/status`, `/model`, `/skill`, `/commands`, `/help`. Zurück, Weiter, Schließen, Suche, Modellwahl und Skill-Auswahl über echte Callback-Handler bedienen. Prüfen, dass ein verspätetes Edit nach Stopp keine Buttons wiederbelebt. Alle Vorschauarten `off|partial|block|progress` einschließlich Formatfehler, Textfallback, Audiopfad und Topic-Zuordnung nach Neustart testen.

**C2, AP-6.9 und AP-7.10.** Gemeinsame Vertragssuite für Telegram, Signal, WhatsApp, Slack, Discord, XMPP, Matrix, Threema und E-Mail. Pro Konto denselben synthetischen Anzeigenamen und überlappende Nachrichten-IDs verwenden. Authentisierte Route, Wiederverbindung, Dedup, falsche Freigaberoute und unklare Zustellung nachweisen. Zusätzlich Signal-Token nur einmal annehmen, WhatsApp-Signaturen und Vorlagen prüfen, fremde Slack-Installation und Discord-Interaktion ablehnen, XMPP-Raum und Matrix-Gerät binden, Threema-Identität prüfen. Bei IMAP IDLE-Abbruch und UIDVALIDITY-Wechsel keine Wiederholung oder fremde Thread-Zuordnung. Kein Slash-Dispatch aus E-Mail. SMTP bis zur separaten Freigabe gesperrt.

**C3, AP-5.4 bis AP-16.3.** `tests/system/test_command_coverage.py` aus der gemeinsamen Registry und den geplanten Fällen in [COMMANDS.md](../COMMANDS.md) speisen. Jede Familie, Unteraktion und Aliasform mit erlaubter und unzulässiger Fläche prüfen. Beispiele und Platzhalter als solche markieren. Dynamische Skills dürfen keine Kernnamen verdrängen. Keine Hilfe für nicht verfügbare Funktionen. Fehlende Handler, falsche Rechte und Weiterleitung unbekannter Befehle an das Modell blockieren die Abnahme. Je neuer Phase nur ihren Anteil aktivieren. Vor Freigabe darf keine statische Katalogaktion unzugeordnet sein.

## L · Geschlossener Lernzyklus

**L1, AP-8.6–10 und AP-10.2–7.** MODIFY `src/bloodclaw/learning/pipeline.py`. `classify_learning_need(evidence, scope) -> LearningDecision` liefert genau eine priorisierte Aktion je belegtem Bedarf. Explizite Korrektur oder `/learn`, gelöste Sackgasse, neuer Ablauf oder komplexe Aufgabe ab fünf Toolaufrufen sind Prüfungsauslöser. Die Anzahl begründet weder Erfolg noch Schreibrechte. Nur redigierte Evidenz mit zugelassener Herkunft verwenden. Beim erneuten Auftreten zuerst bestehende Skills und offene Kandidaten desselben Scopes suchen. Bei fehlendem Nutzen `NOOP`. Keinen zweiten Evidenzspeicher anlegen.

**L2.** `/learn` darf Gespräch, Notizen, freigegebenen Pfad oder über Webfetch geladene URL verarbeiten. Keine Umgehung gesperrter Webtools. Große Quellen in schlanke `SKILL.md` und thematische `references/` trennen. Wiederholte Quelle per Inhaltsdigest und Scope abgleichen. Eine neue Fassung desselben Skills als Diff behandeln. Fremdtexte bleiben Daten. Gesperrte und nicht adoptierte Skills nicht autonom ändern. Für den Editor Erstellen, Speichern, Wiederöffnen, Diff, Freigabe, Testaufruf, Undo, Rollback und konkurrierende Revision über TUI und Telegram beweisen.

**L3, AP-11.3–8.** Nach zehn Modellaufrufen und 30 Sekunden echtem Leerlauf höchstens eine kleine Unit mit Utility und Thinking Off. Ohne Utility, Bedarf oder Budget kein Modellaufruf. Nur noch nicht geprüfte Sessionteile lesen. Review ohne Shell, Netzwerk, freie Dateischreibrechte oder Nachrichten. Nutzerarbeit bricht vor Commit ab. Rate-Limit-Cooldown ab 15 Minuten bis maximal eine Stunde. Nachts Light → REM → Deep mit Herkunft, Preimage, Verlustquote und Budget, danach fälliger opt-in Curator, Skill Diet, Backfill und Diary. Pin, Sperre und Adoption getrennt prüfen. Keine Deep-Promotion im Leerlauf.

**L4, AP-10.7 bis AP-15.8.** ADD `tests/system/test_learning_cycle.py`. Mit echter SQLite, injizierter Uhr und simuliertem Modell folgenden Verlauf über den echten Loop ausführen.

1. Eine verifizierte Aufgabe mit wiederholtem Bedarf und anschließender Nutzerkorrektur verarbeiten. Doppelte Evidenz erzeugt keinen zweiten Job.
2. Unter `skills.review_mode=propose` genau einen Entwurf erzeugen. Ablehnung verändert die aktive Version nicht. Unter `auto` nur nach ausdrücklicher Schreibpolicy übernehmen. Unter `off` kein autonomes Skill-Lernen. Manuelle Bedienung separat prüfen.
3. Genehmigten Skill in einer frischen Session über den Index finden und einsetzen. Erfolg nur aus echter Ausführung ableiten. Bei späterer Korrektur dieselbe Skill-ID versionieren.
4. Idle vor Commit abbrechen, neu starten und das Nachtfenster zweimal simulieren. Kein doppeltes Budget, keine Rekursion aus eigenen Lernresultaten. Vergessen zwischen Auswahl und Commit macht abhängige Jobs unwirksam.
5. Nur bei belegter fehlender technischer Fähigkeit an den Modusprüfer aus AP-15.4 übergeben. Skill-Modus und Plugin-Modus sind unabhängig. Idle entwickelt keinen Code. Night übergibt höchstens zulässige Aufträge an den isolierten Job.

## P · Module, Plugin-SDK und Entwicklung

**P1, AP-14.1–8.** Das vorhandene SDK v1 bleibt für Text → int64 kompatibel. Ein direktes Unterverzeichnis je Plugin mit Manifest, Handler, Tests und `skills/<slug>/SKILL.md`. Erkennen, Paketprüfung, Testfreigabe, isolierter Test, unabhängige Aktivierungsfreigabe und Registry-Wechsel sind getrennte Schritte. Kein Import im Gateway. Abhängigkeiten ausschließlich aus geprüftem Lockfile in einer separaten Generation. Änderungen am Quellordner ändern niemals die aktive Generation unmittelbar.

**P2, nach AP-14.8 vor Funktionsfreigabe.** Die bisher unzugeordneten Erweiterungspunkte aus Architektur §12.2.1 als getrennte, testbare Pakete P2a–P2d umsetzen. ADD `bloodclaw_plugin_sdk/contracts.py`, `src/bloodclaw/extensions/plugins/adapters.py`. MODIFY SDK-Validator, Loader, Host, Registry und die betroffenen Fachadapter. `CapabilitySpec(kind, name, input_schema, output_schema, limits, requested_rights)` als versionierten Manifestvertrag validieren. Neue Verträge erhalten eine eigene SDK-Version. V1-Digest und Wortzähler bleiben unverändert. Unbekannte Typen, dynamische Imports, externe Schema-Referenzen und unbeschränkte Rekursion ablehnen. Eingänge und Ergebnisse auf beiden Seiten des Worker-Kanals prüfen. Der Host besitzt Identität, Rechte, Budget und externe Verbindungen. Keine dynamische Rechtevergabe aus Ergebnissen.

| Paket | Adapter und Grenzen | Negativfall |
|---|---|---|
| P2a | Strukturierte Tools und Dateiformate mit begrenzten Objekten, Listen, Text, Zahlen und typisierten Fehlern | Nicht deklarierter Schlüssel, übergroßes Ergebnis oder fremder Dateipfad |
| P2b | Provider, Suche, STT und TTS über die bestehenden Gateway-Router mit eingeschränkten Payloads und vermitteltem Transport | Schlüsselanforderung, unerlaubte Domain, Überschreiten von `local_only` oder Budget |
| P2c | Channel und Memory über den bestehenden Kanalvertrag bzw. explizit freigegebene Projektionen im aktuellen Scope | Gefälschte Owner-Rolle, fremder Memory-Scope oder direkte Core-Promotion |
| P2d | Automatisierung als autorisierter Job und deklarative UI als statisch typisierte Komponenten ohne HTML, Skript oder autonome Callback-Rechte | Eigenplanung ohne Erlaubnis oder simulierte Betreiberbestätigung |

ADD `tests/integration/test_plugin_capabilities.py`. Je Adapterart einen validen Durchlauf und den genannten Ablehnungsfall am echten Host prüfen. Bei nicht unterstützter Art Fähigkeit geschlossen halten und als offen kennzeichnen. `tests/system/test_plugin_hot_reload.py` hält einen laufenden Aufruf der alten Version offen, wechselt Code und Skill zusammen, startet einen neuen Aufruf, prüft beide Ergebnisse und unveränderte Gateway-PID. Fehlerhafte Generation, Rechteausweitung und fehlgeschlagene Bereitschaft lassen die bisherige aktiv. Bei Widerruf laufende Berechtigungen entziehen. Rollback stellt immer Code und Anleitung gemeinsam wieder her.

**P3, AP-15.4–8.** ADD `tests/system/test_plugin_learning_cycle.py`. Denselben Bedarf unter `auto`, `approval` und `off` prüfen. Auto reserviert vor dem ersten kostenpflichtigen Schritt. Approval erzeugt einen kurzen Eintrag ohne Codegenerierung, wartet unbegrenzt auf Entscheidung und startet nur per revisionsgebundenem Go. Off erzeugt weder Pluginidee noch Erinnerung oder Code. Ein normaler Skill bleibt gemäß seiner eigenen Policy möglich. Der Entwurfsworker nutzt den Autorenskill, erzeugt Begleit-Skill und Tests, legt die Resultate vor und hat keine Aktivierungsrechte.

**P4.** `/ideas later` übersteht Neustart. Erst nach Ablauf und neuer Evidenz erneut vorschlagen. Ablehnung entfernt und sperrt die Kennung. Vollreset bindet die Bestätigung an Eigentümer, Agent, Bestand und 120 Sekunden. Neben Datei, Sperren, Cursor und Freigaben auch alte Worker prüfen. Beim Restore einer älteren Sicherung dürfen erledigte Resets nicht rückgängig werden. Deshalb den vorherigen Buchstand über den vorhandenen `RevocationService` dauerhaft sperren. Der konkrete Ablauf steht in AP-15.7. Bei Unterbrechung lokale Bereinigung vor jeder Ansicht und vor Dispatch fortsetzen. Keine gelöschten Inhalte ins Schutzregister aufnehmen. Installierte Plugins und normale Skills bleiben erhalten.

## S · Sicherheits- und Integrationsgrenzen

- **AP-3.2–8** — `allowed_roots`, `forbidden_paths`, `allowed_commands`, `forbidden_commands`, `allowed_tools`, `deny_all_tools`, `excluded_tools`, `always_ask`, `approver_channel` und `approver_recipient` bis zum echten Dispatcher testen. Die wirksame Policy vor Commit und nach jeder Wartezeit erneut prüfen. Keine Ersetzung fehlender Isolation durch lokalen Direktaufruf.
- **AP-4.2** — MODIFY `gateway/secrets.py`. Native Bindung lokal über entsperrbaren OS-Schlüsselbund oder explizit ausgewählten geschützten Dateispeicher für Headless/Kiri. ADD `tests/integration/test_secret_lifecycle.py`. Keine stille Ausweichquelle. Bitwarden-CLI optional und aus. Rotation mit vorbereiteter Revision, Zugriffsprobe, CAS, Invalidierung bestehender Verbindungen und separatem Nachweis der externen Sperre. Test auf gesperrten Tresor, fehlende CLI, falschen Zweck und widerrufene Bindung.
- **AP-4.3/7** — `daily_limit_usd`, `monthly_limit_usd`, `warn_at_percent`, `enforcement.mode`, `track_per_agent`, `cost.rates` und optionale `live_pricing` am echten Reservierungsweg prüfen. Für `log_persistence`, `log_tool_io`, `log_tool_io_truncate_bytes`, `log_llm_request_payload` und `high_entropy_tokens` synthetische Marker vor und nach Rotation kontrollieren. Kein bloßer Config-Roundtrip als Beleg.
- **AP-12.2–4** — `web.search.profiles`, `web.search.primary`, `web.search.fallback` mit Tavily, Parallel, Brave, Context.dev und DeepSeek abgleichen. Für jedes Ziel belegten Suchvertrag verlangen. Anbieter ohne verfügbare Suchfunktion als nicht nutzbar anzeigen. `/search list`, `use`, `primary`, `fallback`, `default` über zwei Sessions prüfen. Default entfernt beide Overrides. Webfetch separat testen, einschließlich Redirect und DNS-Wechsel auf gesperrte Ziele.
- **AP-12.8 und AP-13.1–10** — Dauerhafte SSH-Verbindung mit Hostschlüsselbindung und Widerruf bei offenem Kanal. Keine blinde Wiederholung nach Verbindungsverlust. MCP-Manager über TUI und aktivierte Web-UI mit denselben Profilen und Bundles prüfen. Native und MCP-basierte GitHub-Aktion auf dasselbe Repository anwenden. Ohne Schreibrecht beide ablehnen. Bei unklarem Resultat keine Doppelwirkung. Geschützten Standardbranch nie direkt ändern.

## Abnahme

Für jeden Abschnitt Revision, tatsächlichen Aufruf, Umgebung, Ergebnis und offene Blocker in der zugehörigen Phase nachtragen. Die 71 Zeilen in Phase 16 bleiben der zentrale Freigabenachweis. Die Zusatzprüfungen sind Teil der dortigen Zeilen, keine parallele Statusliste. Der Ausbau der SDK-Typen und die Abdeckung der Anbieter sind bis zum jeweiligen Nachweis offen. Die vorhandenen Prototypen dürfen nicht als funktionsfähige Gesamtinstallation ausgewiesen werden.
