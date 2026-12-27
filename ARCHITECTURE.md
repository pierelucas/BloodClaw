# ARCHITECTURE.md — BloodClaw

> **Planungsstand** — Dieses Dokument beschreibt das Sollverhalten. Eine ausführbare Version liegt noch nicht vor.

## 1. Überblick

BloodClaw ist ein Always-On-Agent in **Python** (ab 3.12). Laufzeitmodell ist `asyncio` mit expliziten Timeouts und kooperativem Abbruch; Typprüfung (`pyright`/`mypy`), `uv`-Lockfile und Tests sichern die Stabilität des Dauerbetriebs. Die Architektur trennt ein vertrauenswürdiges Gateway als Control Plane von isolierter Werkzeugausführung und kapselt Modellzugriff, Gedächtnis, Skills, Hintergrundlernen und Dreaming in klar abgegrenzte Komponenten. Dreaming ist zweistufig: **Idle Dreaming** führt im Leerlauf kleine, token-begrenzte und jederzeit unterbrechbare Mikroarbeiten aus; **Night Dreaming** erledigt nachts die großen, checkpointed Sweeps.

**Inspiration (Stand: 2026-12-27):** OpenClaw für Gateway-/Trust-Architektur, Memory-Tiers, Herkunftsnachweise, Dreaming und Harness-Modus; Hermes Agent für den geschlossenen Lernzyklus, begrenztes kuratiertes Memory, FTS-Session-Suche, progressive Skill-Offenlegung, Background Review und Curator; 0x1337Claw (nur Konzeptquelle, Commit `a17e8c804`) für das mehrschichtige Sicherheits-/Autonomiemodell, Freigabe-Routing, Tool-Lebenszyklus und Tool-Receipts, Hintergrund-Lifecycles (Cron, SOP, Delegation/Subagenten), Kosten-/Budgetkontrolle, strukturierte Beobachtbarkeit, Evidenz-/Lernjob-Pipeline, Eval-Harness sowie Validierungs- und User-Boundary-Disziplin. Die Konzepte werden auf Python und BloodClaw übertragen; es werden keine Rust-, Cargo-, WASM- oder Upstream-Details übernommen.

### Architekturziele

- Dauerbetrieb mit neustartfesten Zuständen, Queues, Leases und Aufgaben.
- Automatisches Memory-Management mit nachvollziehbarer Herkunft und begrenztem Kern.
- Sichere, nachvollziehbare, versionierte und rückrollbare Skill-Evolution.
- Richtlinien im Code durchsetzen; Prompt-Inhalte sind keine Sicherheitsgrenze. Jede Sicherheits- und Policy-Schicht lehnt bei Fehler oder Unklarheit sicher ab (fail closed).
- Austauschbare Modelle, Provider, Kanäle, Memory- und Skill-Bausteine. Provider-Routing, Limits und Fallbacks sind explizit konfiguriert und attribuiert.
- Kanäle und Oberflächen nutzen dasselbe Gateway und denselben Agentenkern.
- Optionale Web-UI ohne Auswirkung auf den Standardbetrieb.
- Hintergrundarbeit ist token-sparsam, chunked, checkpointed und jederzeit durch Nutzerarbeit unterbrechbar; sie blockiert weder Antworten noch Sperren.
- Jeder Modellaufruf ist kostenattribuiert und budgetiert; jede Außenwirkung hinterlässt strukturierte, redigierte Diagnoseereignisse.
- Eine typisierte kanonische Konfiguration ist die einzige Quelle der Wahrheit; abgeleitete Zustände werden nicht doppelt gehalten.

## 2. Systemaufbau

```text
Kanaladapter ──────┐
TUI ───────────────┼─> Trusted Gateway ─> Agent Core ─> Model Router ─> LLM-Provider
Web-UI* ───────────┘   (Control Plane)    │  │              └─> STT / TTS / Embedding
                        │                  │  └─> Thinking Controller (Off..Ultra)
                        │                  ├─> Memory Engine ──────> Workspace-Dateien + Suchindex
                        │                  ├─> Session Search (FTS)
                        │                  ├─> Session History Manager (Whole-Turn-Trim, Compaction)
                        │                  ├─> Skill Engine ───────> SKILL.md-Bibliothek + Versionen
                        │                  ├─> Learning/Evidence Pipeline ─> Lernjobs (SQLite)
                        │                  ├─> Idle Dreaming Worker (niedrige Prio, preemptiv)
                        │                  ├─> Curator (im Night Dreaming)
                        │                  ├─> Night Dreaming Engine ─> Scheduler + DREAMS.md
                        │                  └─> Tool Dispatcher ──> Autonomy/Path/Shell/Network-Policy
                        │                                          ├─> Approval Manager (fail closed)
                        │                                          └─> Tool Runtime ─> OS-Sandbox/Worker
                        ├─> Background Task Control Plane ─> Cron / SOP / Delegation / Subagents / Goals
                        ├─> Cost Tracker + Budget Enforcement ─> Token-/Kosten-Ledger
                        ├─> Observability / JSONL-Event-Log + optional OTLP
                        ├─> MCP/Plugin Host (isolierte Worker)
                        └─> Sessions, Queue, Policy, Secrets, Preemption-Signal, Config (Single Source)

* Web-UI optional, standardmäßig deaktiviert
```

**Kernprinzip:** Das Gateway ist die einzige Control Plane und der einzige Ort, an dem Identität, Route, Policy, Secrets und kanonische Zustände aufgelöst werden. Jeder delegierte oder unbeaufsichtigte Pfad (Cron, SOP, Subagent, Dreaming) erbt Identität, Policy und Budget des Besitzers und kann sie nur verengen, nie erweitern.

## 3. Sicherheits-, Autonomie- und Tool-Architektur

### 3.1 Trust Boundary und Policy as Code

- **Vertrauenswürdige Control Plane:** Das Gateway besitzt Kanalverbindungen, Konfiguration, Secrets, Sessions, Policy, versionierten Zustand sowie Memory-Artefakte und Index. Es bindet standardmäßig an Loopback und verlangt Authentifizierung, sobald es nicht-loopback erreichbar ist. Jede RPC-/Gateway-Verbindung bindet eine Identität (Principal) und wird gegen explizite Grants geprüft; privilegierte Methoden (Konfiguration, Secrets, Updates, Löschen) haben eigene Rollen und standardmäßig keine Rechte für normale Agenten oder Kanäle.
- **Nicht vertrauenswürdige Ausführung:** Der Tool Runtime führt Werkzeuge in einer isolierten Umgebung (Sandbox, Worker oder separater OS-Benutzer) mit minimalen Rechten, Mounts und Netzwerkzugriff aus. Ausführung erhält keine dauerhaften Gateway- oder Provider-Credentials. Da Python keine native Isolation bietet, läuft der Tool-Runtime-Prozess unter einem getrennten OS-Benutzer oder Container (z. B. eigener Systemd-Service, Bubblewrap/Container) und wird über eine schmale, typisierte Schnittstelle angesprochen.
- **Policy wird im Code durchgesetzt:** Tool-Verfügbarkeit, Autonomiestufe, Exec-Freigaben, Pfad-/Shell-Regeln, Rollenrechte und Netzwerkregeln sind strukturelle Prüfungen. Validierungsfehler führen zum sicheren Ablehnen; ein Prompt, Denkmodus oder Session-Grant kann sie nicht umgehen.
- **Untrusted Input:** Nachrichten aus Kanälen, Web-/Tool-Ergebnisse und Third-Party-Skills sind untrusted. Inhalte werden mit ihrer Herkunft gespeichert; ein Text, der sich als Nutzeranweisung ausgibt, ändert die Herkunft nicht.
- **Secrets:** Werden als Referenzen/Handles verwaltet und nicht in Prompts, Skill-Dateien, Memory, Logs oder Workspace-Dateien geschrieben. Die Ausführungsumgebung erhält nur explizit durchgereichte, nicht-geheime Variablen.
- **Audit und Diagnose:** Policy-Entscheidungen, Tool-Aufrufe, Modellwechsel, Genehmigungen, Skill- und Memory-Änderungen werden als strukturierte Ereignisse protokolliert (Abschnitt 11). Telemetrie ist Diagnose, keine transaktionale Audit-Garantie.

> OpenClaw trennt Gateway und Ausführung konzeptionell, hat Sandboxing aber standardmäßig aus. BloodClaw übernimmt die Trennung als Architekturprinzip und betreibt Tool-Ausführung standardmäßig in einer getrennten OS-Umgebung; fällt die konfigurierte Isolation aus, wird der Aufruf abgelehnt statt ungesandboxt ausgeführt.

### 3.2 Sicherheitsschichten und Schutzgates

Jede Schicht ist eine eigenständige, im Code strukturell verankerte Prüfung; ein Fehler oder eine unklare Lage führt zur Ablehnung (fail closed). Schichten sind additiv: eine Freigabe in einer Schicht hebt keine andere auf.

| Ebene | Schicht | Durchsetzung |
|---|---|---|
| 1 | **Kanal-Zugriff und Pairing** | Pairing/Allowlist und Rollen im Kanaladapter, bevor ein Event das Gateway erreicht; unbekannte Absender und Gruppen ohne explizite Allowlist gelten als nicht freigegeben. Optionales Device-Pairing verhindert, dass gestohlene Zugangsdaten auf einem neuen Gerät funktionieren. |
| 2 | **Autonomiestufe und Tool-Overrides** | Risk-/Autonomieprofil des Agenten (`readonly`, `supervised`, `full`) plus `auto_approve`, `always_ask`, `excluded_tools` (Abschnitt 3.3–3.4). |
| 3 | **Workspace- und Pfadregeln** | `workspace_only`, `allowed_roots`, `forbidden_paths` mit Standard-Schutz für System- und Credential-Pfade; spezifischster Prefix gewinnt, bei Gleichstand gewinnt Deny; Symlink-Auflösung vor Prüfung (Abschnitt 3.5). |
| 4 | **Shell-Command-Policy** | `allowed_commands` (strikt, wenn nicht leer), `forbidden_commands` und Command-Validator für gefährliche Argument-/Pipeline-Muster; inline Interpreter-Ausführung blockiert (Abschnitt 3.5). |
| 5 | **OS-Sandbox** | Getrennte OS-Umgebung als Pflicht; optionale Backends als Defense-in-Depth; Netzwerk standardmäßig aus (Abschnitt 3.6). |
| 6 | **Tool-Receipts** | HMAC-SHA256-Nachweis über Aufruf und Ergebnis erfolgreicher Tool-Aufrufe mit flüchtigem In-Memory-Key (Abschnitt 3.7). |

Zusätzliche Gates (jeweils opt-in bzw. konfigurierbar, fail closed): **OTP-Gating** für ausgewählte Aktionen, **Prompt-Injection-Guard** vor Tool-Aufrufen, **Leak-Detector** für ausgehende Kanalantworten, **Device-/Pairing-Guard** sowie **Per-Channel-Tool-Ausschluss**.

### 3.3 Autonomiestufen und Per-Tool-Overrides

Autonomie ist ein benanntes **Risk-Profil**; jeder Agent verweist auf ein Profil. Drei Stufen:

| Stufe | Verhalten |
|---|---|
| **`readonly`** | Agent beobachtet nur: lesende Tools ohne Seiteneffekte (Datei lesen/listen, Memory-/Web-Suche, `http GET`, Zeit). Schreib-, Shell- und mutierende Aktionen werden abgelehnt. |
| **`supervised`** (Standard) | Low-Risk-Tools laufen automatisch; Medium-Risk-Tools (z. B. `file_write` im Workspace, Shell mit erlaubten Befehlen, `http POST` auf erlaubte Domains) benötigen eine Bedienerfreigabe; High-Risk-Tools (unbekannte/verbotene Shell-Befehle, Schreiben außerhalb des Workspace, destruktive Muster) werden blockiert. |
| **`full`** | Nicht durch `always_ask` gedeckte Tools laufen ohne Rückfrage. `full` hebt `always_ask`, `forbidden_paths`, `forbidden_commands` und die Sandbox **nicht** auf. |

**Per-Tool-Overrides** (flache Listen auf dem Risk-Profil):
- `auto_approve`: Tools, die ohne Rückfrage laufen dürfen (auch unbeaufsichtigt).
- `always_ask`: Tools, die immer eine Freigabe benötigen. `always_ask` sticht `full`, `auto_approve` und einen Session-„Always“-Grant; `"*"` deckt alle Tools ab.
- `excluded_tools`: Tools, die dem Modell vor Prompt und Ausführung vorenthalten werden. Ein Per-Channel-`excluded_tools` blendet Tools nur für diese Oberfläche aus und gilt auch unter `full`; kanalinitiierte Delegationen/Subagenten erben den Ausschluss. Arbeit, die den Ausschluss nicht mittragen kann (Cron, SOP, spätere Läufe über Skill-/SOP-Mutation), wird auf einem eingeschränkten Kanal abgelehnt, sofern der Betreiber das nicht ausdrücklich erlaubt.
- `allowed_tools`/`deny_all_tools` im Profil können die Tool-Fläche zusätzlich verengen; eine leere Allowlist bedeutet nicht automatisch „alles erlaubt“, wenn eine andere Schicht einschränkt.

**Unbeaufsichtigte Läufe:** Cron-Agent-Jobs, Heartbeat-Phasen, Headless-SOP-Schritte, Idle/Night Dreaming und Subagenten/Delegationen haben keinen Bediener. Sie setzen das Risk-Profil des Besitzers identisch durch: Was das Profil automatisch erlaubt, läuft; alles, was eine Entscheidung bräuchte (jeder `always_ask`-Eintrag, unter `supervised` jedes nicht in `auto_approve` gelistete Tool), wird **vor** der Ausführung abgelehnt. Unbeaufsichtigte Läufe erteilen sich niemals selbst oder gegenseitig Freigaben. Auch bei Headless-SOP-Schritten genehmigt eine Tool-Freigabe nicht den mitgeführten Shell-Befehl/Planungsaufruf; solche Aufrufe werden als unbestätigt geprüft.

### 3.4 Freigabe-Routing und Fail-Closed-Verhalten

- **Standardroute:** Die Freigabe erfolgt auf der auslösenden interaktiven Oberfläche gemäß DESIGN.md §3 und §6.2. E-Mail erfordert eine separat konfigurierte interaktive Freigaberoute.
- **Explizite Approver-Route:** Ist `approval_route` gesetzt, ausschließlich den konfigurierten Empfänger auf dem vorgesehenen Kanal fragen. Fehlende, nicht erreichbare oder nicht interaktive Route und Timeout (Standard 120 s) bedeuten Ablehnung. Kein automatischer Wechsel zum Ursprungskanal.
- **Preview-Länge:** `approval_preview_chars` (Standard 80, Bereich 1–500) begrenzt jede Argumentanzeige in Kanal-Freigaben; CLI und Approval-Audit behalten die 80-Zeichen-Zusammenfassung. Eine Freigabe, die die Kanalgröße überschreitet und nicht zustellbar ist, zählt als Ablehnung.
- **Timeouts und Fehler:** Timeouts gelten als Ablehnung; nicht-interaktive Flächen ohne erreichbaren Approver lehnen ab. Ein unabhängiger Delegate erhält einen frischen Approval-Manager und erbt keine Session-Grants oder den Ursprungskanal.
- **Sichtbarkeit:** Anfrage, Erteilung, Ablehnung, Timeout und Blockierung sind strukturierte Ereignisse. Blockierte, abgelehnte oder zeitüberschrittene Aufrufe sind **keine** Tool-Receipts.

### 3.5 Pfad-, Shell-, Umgebungs- und Netzwerkregeln

- **Workspace und Pfade:** `workspace_only` beschränkt Datei-, Shell- und MCP-Pfadzugriffe auf den Workspace plus konfigurierte `allowed_roots`. Absolute Workspace-, Allowlist- und `forbidden_paths`-Einträge sind Komponenten-Prefixe: Bei mehreren Treffern gewinnt der spezifischste Prefix, bei gleicher Tiefe gewinnt ein verbotener Eintrag. `forbidden_paths` gilt unabhängig von `workspace_only` und enthält Standard-Schutz für Systemwurzeln und Credential-Pfade (z. B. `~/.ssh`, `~/.gnupg`, `~/.aws`, `~/.config`, Shell-Historien, Cloud-/Paket-Credentials). Vor jeder Prüfung werden Dateisystem-Aliase/Symlinks aufgelöst, sodass ein Symlink einen Deny nicht umgehen kann. Relative Pfadargumente von MCP-Servern werden gegen deren konfiguriertes `working_dir` aufgelöst.
- **Shell-Policy:** `allowed_commands` ist strikt, wenn nicht leer (nicht gelistete Befehle werden blockiert); `forbidden_commands` verbietet explizite Befehle/Muster; ein Validator prüft vor der Ausführung gefährliche Flags, Pipelines und Argumentformen. Inline-Interpreter-Ausführung (`python -c`, `node -e`, `python -m pip install` u. Ä.) ist blockiert; ausführbare Skripte müssen als reviewbare Datei im Workspace vorliegen und laufen unter demselben Risk-Profil und derselben Sandbox.
- **Umgebung:** Der Shell-/Tool-Prozess startet mit minimaler Umgebung. Einzelne Variablen werden explizit per Env-Passthrough freigegeben; Secret-Muster (`API_KEY`, `_TOKEN`, `_SECRET`, `_PASSWORD` u. Ä.) werden **nie** automatisch durchgereicht.
- **Netzwerk:** Standardmäßig aus. Netzwerkfähige Tools nutzen Domain-Allowlists; private, Link-Local-, Loopback- und Cloud-Metadaten-Ziele sind blockiert, sofern der Betreiber sie nicht ausdrücklich erlaubt.

### 3.6 OS-Sandbox

Die Tool-Ausführung läuft standardmäßig in getrennter OS-Umgebung (eigener Systemd-Service/Benutzer oder Container, z. B. Bubblewrap). Zusätzliche Backends sind Defense-in-Depth und werden pro Risk-Profil konfiguriert:

| Plattform | Backends (Auswahl/Priorität bei `auto`) |
|---|---|
| Linux | Landlock → Firejail → Bubblewrap |
| macOS | Seatbelt (`sandbox-exec`) |
| Kiri | Getrennte Container für Gateway und Worker, keine Weitergabe des Runtime-Sockets |

- `sandbox_backend = "auto"` löst ein verfügbares Backend auf. Ist die konfigurierte Isolation nicht verfügbar oder startet sie nicht, wird der Tool-Aufruf **abgelehnt** (fail closed), nicht ungesandboxt ausgeführt.
- Die Sandbox beschränkt Dateisystemzugriff auf den Workspace/erlaubte Mounts, entfernt Zugriff auf Parent-Secrets und setzt Netzwerkregeln durch; sie ersetzt keine der Policy-Schichten, sondern begrenzt, was ein bereits erlaubter Prozess überhaupt erreichen kann.
- Externe CLI-Provider/Agenten außerhalb des nativen Tool-Pfads (z. B. ein Provider, der eine fremde CLI aufruft) liegen außerhalb der BloodClaw-Tool-Approval-Kette und müssen selbst strikt sandboxed und mit leerem Tool-Set/„ask“-Modus konfiguriert sein; BloodClaw setzt für solche Provider standardmäßig strikte Flags und lehnt Permission-Bypässe ab, sofern nicht ausdrücklich konfiguriert.

### 3.7 Zusätzliche Gates und Tool-Receipts

- **OTP-Gating:** Ausgewählte Aktionen (z. B. `shell`, `browser`, `file_write`) können einen kurzlebigen Einmalcode verlangen. Codes sind zeitlich begrenzt, ratenbegrenzt, nicht wiederverwendbar; Fehler, Ablauf oder fehlender Kanal lehnen ab.
- **Prompt-Injection-Guard:** Scannt Modellausgaben vor Tool-Aufrufen auf bekannte Injektionsmuster (z. B. eingebettete Anweisungen, Rollenwechsel, Exfiltrationsaufforderungen) und blockiert/eskaliert verdächtige Aufrufe. Er ersetzt keine Herkunftsgrenze, sondern ist eine zusätzliche Erkennungsschicht.
- **Leak-Detector:** Prüft ausgehende Kanalantworten vor Zustellung auf Zugangsdaten; deterministische Muster laufen immer, wenn aktiviert, eine optional zuschaltbare Hoch-Entropie-Heuristik ergänzt sie (`sensitivity` 0.0–1.0). Treffer werden vor Zustellung redigiert; das Ereignis wird ohne Geheimnisinhalt protokolliert.
- **Tool-Receipts:** Für jeden **erfolgreich** ausgeführten Tool-Aufruf kann ein HMAC-SHA256 über Aufruf und Ergebnis erzeugt und dem Tool-Ergebnis in der Konversation beigefügt werden. Der Schlüssel ist flüchtig und nur im Prozessspeicher; Receipts sind weder Freigabe noch Audit-Log noch persistenter Beweis und werden weder für abgelehnte/blockierte/fehlgeschlagene Aufrufe noch für reine Approval-Vorgänge erzeugt. Sie erschweren fabrizierte Tool-Behauptungen, ersetzen aber keine Verifikation.

### 3.8 Tool-Ausführungslebenszyklus

1. **Tool-Definition und Assembly:** Nur die für den Lauf zugelassenen Tools werden zusammengestellt; `excluded_tools`, Per-Channel-Ausschlüsse und Risikoregeln entfernen Tools vor dem Prompt.
2. **Provider-Request:** Das Modell sieht ausschließlich diese Tool-Definitionen.
3. **Call-Parsing und Preparation:** Argumente werden validiert; Hooks/Defaults (z. B. Lieferziele), Duplicate-Guards und die Policy-Prüfung (Autonomie, Pfad, Shell, Netzwerk, OTP/Injection) laufen vor der Ausführung.
4. **Approval:** Erfordert der Aufruf eine Freigabe, wird das Gate durchlaufen (Abschnitt 3.4); Ablehnung/Timeout beendet den Aufruf ohne Ausführung.
5. **Dispatch:** Ausführung in der OS-Sandbox über die typisierte Runtime-Schnittstelle. Parallele Ausführung ist nur erlaubt, wenn kein Approval nötig ist und keine konkurrierenden Dateimutationen möglich sind; Ergebnisse bleiben in der Reihenfolge der Modellaufrufe. Eine Abbruchanforderung stoppt die Dispatch-Schleife; nur noch unfertige Aufrufe erhalten ein Abbruchergebnis.
6. **Result-Recording:** Observer/Logs (redigiert, gekürzt), optional Receipt nur bei Erfolg, Größenbegrenzung des Ergebnisblocks und History-Anhängung als ganzer Turn-Bestandteil (Abschnitt 7.8). Blockierte/abgelehnte Aufrufe werden als Tool-Fehler an das Modell zurückgegeben, damit es reagieren kann, und erscheinen nicht als Receipt.

### 3.9 SSH-Geräte und Verbindungsverwaltung

**Abgrenzung.** Vorbild ist die [Geräteauswahl in OpenClaw 2026.12.21](https://docs.openclaw.ai/releases/2026.12.21). Dauerhaft registrierte Ziele, Transportverbindungen und einzelne Ausführungsaufträge sind drei getrennte Zustände. BloodClaw ergänzt einen optionalen dauerhaften Transport. Es öffnet weder einen eingehenden SSH-Dienst noch einen Tunnel zum Gateway.

| Tatsache | Kanonischer Besitzer |
|---|---|
| Geräteprofil | Typisierte Gateway-Konfiguration unter `devices.ssh`. Stabile Gerätekennung, eindeutiger Alias je Eigentümer, Zielhost, Port, dediziertes Remote-Konto, bestätigter Hostschlüssel, `SecretRef`, Agentenzuordnung, erlaubte Zielnetze, Root- und Policy-Referenzen, Modus und Revision. |
| Aktiver Transport | Gateway-Verbindungsmanager im Arbeitsspeicher. Pro Eigentümer, Gerät, Profilrevision und Credential-Version höchstens eine aktive Verbindung. Keine gemeinsam genutzten Shells oder Sitzungen. |
| Wiederanlauf | SQLite hält Sperrgrund, Fehlversuche und nächsten Versuch. Online-Status nach Neustart immer neu ermitteln. Bestehende Task- und Tool-Lifecycles besitzen die Aufträge. |

**Einrichtung.** Nur die lokale Betreiberoberfläche darf ein Ziel anlegen. Vor jedem Verbindungsaufbau den freigegebenen Host und Port validieren, aufgelöste Adressen gegen die Netzpolicy prüfen und dieselbe geprüfte Adresse verwenden. Private Netze einschließlich Tailnet erfordern eine explizite enge Ausnahme. Erstkontakt ohne Anmeldung zur Ermittlung des Hostschlüssels. Fingerabdruck über einen unabhängigen Kanal abgleichen, lokal bestätigen und Schlüssel fest hinterlegen. Erst danach Schlüsselauthentifizierung und isolierten Worker prüfen. Bei Abweichung vor Authentifizierung sperren. Austausch erfordert erneuten Abgleich und neue Revision.

**Betrieb.** Standardmäßig keine Geräte. Modus `on_demand` öffnet bei Bedarf und schließt nach 5 Minuten Leerlauf. `persistent` startet nach Gateway-Start und erfolgreicher Secret-Prüfung, sendet alle 30 Sekunden einen Keepalive und behandelt drei fehlende Antworten als Verbindungsverlust. Verbindungsaufbau nach 15 Sekunden abbrechen. Nur bei transienten Netzfehlern mit exponentieller Pause von 2 bis 300 Sekunden und Zufallsanteil innerhalb der Obergrenze erneut verbinden. Nach stabiler Verbindung Zähler zurücksetzen. Authentifizierungsfehler, geänderter Hostschlüssel, fehlende Isolation, gesperrtes Secret oder entzogene Berechtigung blockieren weitere Versuche bis zur Behebung. Manuelles Trennen setzt den Modus dauerhaft auf `disabled`, beendet Timer und verwirft verspätete Ergebnisse. Beim Herunterfahren Transporte schließen, den gewünschten Modus beibehalten.

**Ausführung.** Nur der vertrauenswürdige SSH-Adapter authentifiziert sich. Keine Übernahme lokaler SSH-Konfiguration, keine Agent-, X11- oder Portweiterleitung, kein interaktives Terminal. Ein fester Remote-Einstiegspunkt akzeptiert ausschließlich typisierte Aufträge für einen isolierten Worker. Ein erreichbarer SSH-Server allein genügt nicht. Vor jedem Dispatch gelten die Schnittmenge aus lokaler und entfernter Policy, minimale Umgebung, entfernte Pfadauflösung, Command-Validator, Sandbox, Laufzeit- und Ausgabegrenzen. Kein automatischer Dateiabgleich. Ohne gültige Zielbindung keine Ausführung auf anderen Geräten oder auf dem Gateway. Die Remote-Maschine bleibt eine eigene Vertrauensgrenze. Ein bestätigter Hostschlüssel belegt keine Integrität des entfernten Betriebssystems.

Freigaben binden Gerät, Profilrevision, Credential-Version, Operation, Argumente und Arbeitsverzeichnis. Unmittelbar vor Versand erneut prüfen. Abbruch an den Worker weiterreichen, dessen eigene Deadline auch bei Netzverlust wirkt. Bei unbestätigtem Abschluss den Ausgang als ungeklärt ausweisen, keine Erfolgsquittung erzeugen und anhand der ursprünglichen Auftragskennung nur den Status abfragen. Keine automatische Wiederholung, auch nach Neustart. Remote-Ausgabe bleibt untrusted. Keine implizite Vererbung an Cron, Dreaming oder Subagenten.

### 3.10 Secret-Manager

[OpenClaw SecretRefs](https://docs.openclaw.ai/gateway/secrets) dienen als Konzeptquelle. BloodClaw akzeptiert für Zugangsdaten ausschließlich Referenzen. Der integrierte Manager gehört zum Gateway. Er verwaltet Bindungen, prüft Nutzung und koordiniert Rotation. Der jeweilige sichere Speicher besitzt den Wert.

- **Speicher:** Nativ einen entsperrbaren Betriebssystem-Schlüsselbund verwenden. Für Headless und Kiri einen externen Secret-Dienst oder schreibgeschützt eingehängte, nur dem Gateway zugängliche Credential-Dateien außerhalb des Workspace unterstützen. Bei Dateien Besitzer, Dateityp, Mount und Rechte prüfen, Symlinks ablehnen. Keine Klartext-Ersatzspeicherung bei Ausfall. Startidentität über Dienstidentität oder geschützte Bereitstellung beziehen, nie aus dem zu entsperrenden Speicher selbst.
- **Referenzen:** `secrets` definiert zugelassene Backends und Bindungen mit Handle, Typ, Eigentümer, Verbraucher, Zweck, Ziel und aktiver Version. Beispiele sind SSH-Signatur für genau ein Gerät, Kanal-Token für einen Bot und API-Schlüssel für ein Provider-Profil. Der Verbraucher verweist nur auf das Handle. Keine frei wählbaren Dateipfade oder Backend-Abfragen aus Modellargumenten. Keine generische Funktion zur Klartextausgabe.
- **Verwendung:** Bei jedem Zugriff Identität, aktuelle Berechtigung, Version, Ablauf und Ziel prüfen. Nur der gebundene vertrauenswürdige Adapter erhält kurzzeitig den benötigten Wert oder eine Signaturoperation. SSH-Schlüssel nach Möglichkeit im Schlüsselbund verwenden. Keine Weitergabe an Worker, Plugins, Modelle, Prozessargumente oder Tool-Umgebungen. Ausgaben und Fehlermeldungen vor Anzeige, Telemetrie, Persistenz und Lernpipeline redigieren.
- **Start und Reload:** Aktive Pflichtreferenzen vor Start oder Übernahme prüfen. Fehler blockieren die Aktivierung. Inaktive Integrationen lösen nichts auf. Bei Laufzeitausfall betroffene Nutzung sperren und Transport schließen. Keine Rückkehr zu alten Zugangsdaten. Sicherheitswiderrufe haben Vorrang vor der Reload-Regel in §11.3.
- **Rotation:** Neue Version im Backend bereitstellen, Bindung und Zugriff testen, aktive Referenz per Revisionsvergleich atomar wechseln. Alte Grants und Verbindungen invalidieren, neu authentifizieren und alte Version am Ziel außer Betrieb nehmen. Bei Fehler vor Umschaltung bleibt die bisherige gültige Version aktiv, außer bei Kompromittierung. Fehlende Bestätigung der externen Sperre sichtbar als offen führen. Bei schreibgeschützten Quellen erfolgt die Bereitstellung extern.
- **Widerruf:** Zuerst lokal dauerhaft sperren, neue Zugriffe verhindern und offene Clients, Freigaben sowie Reconnects invalidieren. Danach externen Widerruf prüfen. Ein entfernter SSH-Schlüssel muss auch auf dem Ziel entzogen werden. Entfernen eines Profils löscht keine gemeinsam verwendeten Backend-Objekte. Eine Wiederherstellung aus Backup erfordert aktuelle Prüfung beim Backend und darf widerrufene Bindungen nicht reaktivieren.
- **Nachweis:** Im geschützten Gateway-Store nur Metadaten zu Nutzung, Änderung und Ablehnung mit Zeitpunkt, pseudonymem Akteur, Zweck, Handle, Revision und Ergebnis erfassen. Kein Secret, keine Schlüsselbestandteile oder Rohantworten. Normale Logs bleiben Diagnose. Workspace-Export und Agenten-Backups enthalten keine Secret-Werte.

#### 3.10.1 Eigener Speicher und optionale Bitwarden CLI

Der eigene Manager entscheidet bei jedem Zugriff über die aktuell erlaubte Bindung. Der native Datei-Adapter liest vorab geschützte Dateien unter einem dedizierten, nur dem Dienst zugänglichen Verzeichnis außerhalb des Workspace. Dateien enthalten den Wert unverschlüsselt und benötigen geschützten Speicher. Kein automatischer Wechsel zwischen Backends. Schlüsselbund, Rotation und Verwaltung bleiben Teil des Sollumfangs.

Bitwarden ist ein optionaler Leseadapter für die [Passwort-Manager-CLI](https://bitwarden.com/help/cli/) (`bw`). Ohne konfigurierte Bindung sind weder Installation noch Tresorzugriff erforderlich. Ein eigener vertrauenswürdiger Dienstkontext benötigt ein bereits angemeldetes, isoliertes CLI-Profil und einen lokal entsperrten Tresor. Eine zweckbegrenzte Dienstidentität verwenden, weil ein CLI-Sitzungsschlüssel Zugriff auf weitere für das Konto sichtbare Einträge ermöglichen kann. Masterpasswort und Sitzungswert werden nicht von Chat, Modell oder Tools bereitgestellt.

Der Gateway-Adapter erhält einen geprüften absoluten Programmpfad, ein privates Profilverzeichnis und eine flüchtige Session-Quelle. Nur der dedizierte CLI-Prozess erhält `BW_SESSION` in seiner minimalen Umgebung. Kein Shell-Aufruf, kein Sitzungswert in Argumenten, kein `bw serve`. Nach erfolgreichem `bw sync` den Eintrag mit `bw get item <UUID>` nichtinteraktiv abrufen. Nur das Passwortfeld eines exakt passenden, aktiven Login-Eintrags ohne erneute Masterpasswortabfrage akzeptieren. Keine Namenssuche, kein Zugriff auf beliebige Felder. Bei Sperre, Sync-Fehler, Widerruf, Timeout oder falscher ID ablehnen. Externe Rotation und Sperre erfolgen in Bitwarden. Vor erneutem Gebrauch muss die Bindung gültig sein.

**Implementierungsstand:** [SecretManager und BitwardenCLI](integrations/secret_manager.py) implementieren den isolierten Leseweg für Linux mit erneuter Autorisierungsprüfung. Die zukünftige Gateway-Factory liefert den aktuellen, eigentümergebundenen Autorisierungsresolver und den lokalen Session-Speicher. Sie muss Zugriffe pro CLI-Profil serialisieren, beim Sperren die Session verwerfen und Aufträge abbrechen. Noch keine Gateway-, TUI- oder Provider-Verdrahtung. Die [Komponententests](tests/component/test_secret_manager.py) ersetzen nur das CLI-Programm durch einen Testprozess.

## 4. Komponenten

### Agentenzuordnung, Zugriff und Warteschlangen

**Zuständigkeiten.** Die Konfiguration besitzt Agentenprofile und Bindungen. Der Gateway-Identitätsdienst besitzt bestätigte Zuordnungen externer Absender zu Principals und widerrufbare Gerätegrants. Der Session-Store besitzt laufende Dialoge und Warteschlangen. Ein Profil verweist auf Workspace, Modellrollen, Richtlinien, Skills und Kosteninhaber. Gemeinsame Ressourcen erfordern eine explizite Lesefreigabe. Profilkopien übernehmen keine Zugänge, Sessions oder Grants.

**Eingang.** Nach Authentifizierung zuerst Eigentümer und Konto festlegen, dann innerhalb dieser Grenze die spezifischste freigegebene Bindung auswählen. Reihenfolge ist exakter Thread, direkter Kontakt bzw. Raum, Kontostandard. Ein Standard gilt nur für bereits autorisierte Absender. Bei Gleichstand mit verschiedenen Zielen, unbekanntem Ziel oder Verbot ablehnen. Kein Modell entscheidet über die Identität. Vor dem Laden von History und Memory immer erneut autorisieren. Bei geänderter Bindung neue Session anlegen. Ein Handoff verlangt beidseitige Freigabe und eine begrenzte, redigierte Übergabe ohne Grant-Übernahme.

**Pairing.** Kurzlebige, einmalig einlösbare und ratenbegrenzte Anfrage an Konto, Gerät, Principal und gewünschte Rechte binden. Nur eine bereits autorisierte Betreiberoberfläche darf bestätigen. Beim Widerruf bestehende Verbindungen schließen, offene Freigaben verwerfen und weitere Zustellung unterbinden. Listen, Einzelzugriff, Suche und Mutationen schon in der Speicherabfrage auf den erlaubten Scope begrenzen. Fremde und nicht vorhandene Objekte liefern dasselbe Ergebnis.

**Nebenläufigkeit.** Je Session höchstens ein aktiver Turn. Eingänge mit stabiler Ereigniskennung vor Ausführung deduplizieren. Normale Nachrichten landen in einer begrenzten FIFO pro Session. Überlauf sichtbar ablehnen, keine bestätigte Nachricht verdrängen. Pro Principal und Konto Rate und Parallelität begrenzen, zwischen Sessions fair planen. Stop, Widerruf und Freigabeentscheidungen nutzen eine separate priorisierte Steuerung. Steer wird am nächsten sicheren Übergang einmalig übernommen. Ist der Lauf beendet, als Folgeauftrag kennzeichnen. Beim Neustart nur nachweislich ungestartete Arbeit automatisch ausführen. Ungeklärte Nebenwirkungen müssen vor einer Wiederholung abgeglichen werden.

### Kanaladapter und Zuständigkeiten

Pro aktiviertem Konto verwaltet das Gateway genau einen Adapter mit eigenem Verbindungszustand, Zeitlimits und abbrechbarer Wiederverbindung. `channels.<typ>.accounts.<profil>` besitzt Konfiguration, Agentenzuordnung, erlaubte Endpunkte, SecretRefs, Absender- und Raumregeln, Freigaberoute, Medienlimits und Tool-Ausschlüsse. Konten sind standardmäßig deaktiviert. Einrichtung schaltet weder Web-UI noch generellen Tool-Netzzugriff ein. Inbound-Webhooks erhalten eigene explizit freigegebene HTTPS-Routen ohne Verwaltungszugriff. Nativ und in Kiri gelten dieselben Grenzen.

| Adapter | Empfang und Versand | Identität und Fortsetzung |
|---|---|---|
| Telegram, Signal | Adapter gemäß DESIGN.md §3 | Bot bzw. Konto, Kontakt oder Gruppe, ggf. Thema und Absender getrennt prüfen |
| [WhatsApp](https://developers.facebook.com/documentation/business-messaging/whatsapp/overview) | WhatsApp Business Platform Cloud API mit geprüftem Webhook und Messages API | Geschäftskonto, Rufnummernprofil und Plattformabsender. Nachrichten-ID deduplizieren. Zustellmeldungen getrennt verarbeiten. |
| [Slack](https://docs.slack.dev/apis/events-api/using-socket-mode/) | Bot-App, standardmäßig Socket Mode, alternativ signierte Events API über HTTPS. Antworten über Web API. | Installation, Workspace, Channel und Thread-Wurzel. Events über Ereigniskennung deduplizieren. Bei Interaktionen zusätzlich Nutzer und Aktion binden. |
| [Discord](https://docs.discord.com/developers/platform/bots) | Bot mit minimalen Gateway-Intents, Application Commands und REST-Antworten | Anwendung, Server oder DM, Kanal und Thread. Gateway-Resume soweit möglich, Nachrichten- und Interaktionskennungen gegen Replay prüfen. |
| [XMPP](https://xmpp.org/extensions/xep-0198.html) | TLS und SASL, Direktchat und explizit freigegebene MUC-Räume. Stream Management bei Unterstützung. | Konto und Bare JID bzw. Raum. Nickname allein reicht nicht zur Autorisierung. Stabile Nachrichtenkennungen bevorzugen. Bei unklarer Wiederholung keine Mutation. |
| [Matrix](https://spec.matrix.org/latest/client-server-api/) | Client-Server-API mit `/sync`, Raumereignissen und Thread-Relationen | Konto, Raum-ID, Thread-Wurzel, vollständige Nutzer-ID und Gerätevertrauen. `next_batch` erst nach dauerhafter Verarbeitung des Batches übernehmen. |
| [Threema](https://gateway.threema.ch/en/developer/api) | Threema Gateway im Ende-zu-Ende-Modus mit authentifiziertem HTTPS-Callback | Gateway-ID, geprüfte Gegenstelle und Nachrichtenkennung. Callback vor Verarbeitung verifizieren. Empfangsquittungen sind keine Aufträge. |
| [E-Mail](https://www.rfc-editor.org/rfc/rfc9051.html) | IMAP über TLS, IDLE mit begrenztem Polling als Ersatz. Separater [SMTP-Submission](https://www.rfc-editor.org/rfc/rfc6409.html)-Adapter mit verpflichtendem TLS. | Konto, Ordner, UIDVALIDITY und UID für den Empfang. Message-ID, References und In-Reply-To nur für die Gesprächszuordnung innerhalb desselben autorisierten Teilnehmerkreises. |

**Eingang und Versand.** Adapter prüfen vor Weitergabe die jeweilige Transportauthentizität, Zielkonto, Absender, Ereignistyp, Größe und Route. Bei HTTP-Callbacks Signatur bzw. MAC über die protokollgemäßen Daten sowie verfügbare Zeit- und Replay-Merkmale prüfen. Danach normalisierte, redigierte Nachricht, Deduplizierung und ggf. Cursor im Gateway-Store atomar sichern. Technische Quittierung nach dauerhafter Annahme innerhalb der Plattformfrist, Modellarbeit asynchron. Keine Rohkennungen in Logs oder Workspace. Eigene Meldungen, Bot-Schleifen, nachträgliche Edits und Historienimporte lösen keine erneute Tool-Ausführung aus. Nur autorisierte Nutzerarbeit unterbricht Hintergrundjobs.

Antworten über eine persistente Versandwarteschlange mit fester Zielbindung ausliefern. Vor Versand Live-Policy, Mitgliedschaft, Freigabe und Ziel erneut prüfen. Bei unklarem Versandstatus nur mit nachgewiesener Idempotenz wiederholen, sonst als ungeklärt anzeigen. Keine Ausweichzustellung in andere Chats. Nachrichten und Anhänge bleiben untrusted. Dateityp und Volumen vor isolierter Verarbeitung prüfen, keine externen Inhalte automatisch laden. Accountwechsel oder identische Anzeigenamen verbinden keine Sessions.

**E-Mail-Grenze.** Nur explizit gewählte Ordner schreibgeschützt öffnen und Nachrichten ohne Setzen des Gelesen-Flags abrufen. Erststart setzt einen Ausgangspunkt für neue Nachrichten. Historienimport nur explizit ohne Folgeaktionen. Bei geänderter UIDVALIDITY Cursor verwerfen und Bestand abgleichen, keine automatische Wiederholung alter Aufgaben. MIME-Tiefe, Anzahl und entpackte Anhanggröße begrenzen. Klartext bevorzugen, HTML bereinigen, Trackingpixel unterdrücken. From, Reply-To, Betreff, Signaturen, Zitate und Mail-Authentifizierungsheader sind kein Identitätsnachweis für privilegierte Aktionen. Keine Slash-Auswertung und keine direkte Tool-Autorisierung. Automatische Antworten, Listen und Bounces aus der Antwortschleife ausschließen. Versandfreigabe an Absenderkonto, gesamte Empfängerliste, Betreff, Inhalt und Anhänge binden. Bei Änderungen erneut freigeben. Kein automatisches Reply-All.

### Befehlsverarbeitung und Telegram

Das Gateway besitzt die typisierte Befehlsregistrierung. Pro Eintrag gibt es kanonischen Namen, Aliase, Argumentschema, i18n-Schlüssel, Flächen, erforderliche Rolle und Capability, Mutationsklasse und Handler. [COMMANDS.md](COMMANDS.md) definiert das Soll. Sobald implementiert, Katalog, Hilfe, TUI-Vervollständigung und Telegram-Menü aus der Registrierung ableiten. Keine zusätzliche Dispatch-Tabelle im Adapter.

Die Hilfe gruppiert die autorisierten Einträge nach Aufgabe. Aliase sind Suchbegriffe und erscheinen erst im Detail. `/ideas` ist ein reservierter Kernbefehl. Für build, later und reject lädt der Dialog den aktuellen Eintrag und bindet die Bestätigung an dessen Revision. Nur diese Revision darf an `decide` oder `defer` gehen. Bei Konflikten den Eintrag erneut anzeigen.

Nur direkte autorisierte Nutzertexte oder validierte UI-Aktionen annehmen. Bot-Suffix und Entitäten vor Argumenten prüfen. Fremde Bot-Adressierung ignorieren. Unbekannte Slash-Eingaben, mehrdeutige Aliase und ungültige Argumente bewirken keinen Modellaufruf. Kein Parsen in Zitaten, Code, Weiterleitungen, Tool-Ausgaben oder importierten Dateien. Namen der Kernbefehle einschließlich gesperrter Aliase reservieren. Dynamische Skills nach der Präzedenz aus §8 auflösen. Bei Kollision nach Telegram-Normalisierung nur den eindeutigen Langaufruf erlauben.

Telegram bindet Route und Session an Bot, Chat und gegebenenfalls Thema, Berechtigungen zusätzlich an den Absender. Updates anhand der Update-ID deduplizieren. Button-Daten sind kurze opake Verweise. Das Gateway prüft Empfänger, Aktion, Nachricht, Route, Revision, Ablauf und aktuelle Policy, quittiert den Callback und verbraucht eine Entscheidung atomar genau einmal. Auch nach Neustart keine Wiederholung. Redigierte Vorschauen und finale Ausgabe teilen sich einen Ausgabekanal pro Lauf. Alte Edit-Ereignisse nach Abschluss oder Abbruch verwerfen.


| Komponente | Verantwortung |
|---|---|
| **Gateway & Session Manager** | Kontrollzentrale: nimmt Nachrichten aus den aktivierten Kanaladaptern, der TUI und optionalen Web-UI an; authentifiziert Principals/Grants, ordnet Sessions zu, verwaltet Queue, Reihenfolge, Wiederaufnahme nach Neustart und Hot-Reload der Konfiguration. |
| **Agent Core** | Zentrale Schleife: Kontext aus Session, Memory und Skills zusammenbauen, Thinking Mode anwenden, Modelle und Werkzeuge aufrufen, Antwort erzeugen, Lernereignisse/Evidenz auslösen. |
| **Model Router** | Wählt Provider/Modell nach Rolle und Provider-Profil (Capabilities, Limits, Fallback-Kette, Retry-/Cooldown-Regeln); klassifiziert Fehler, wiederholt abgebrochene Aufrufe nie und attribuiert angeforderten vs. tatsächlich bedienenden Provider/Modell. |
| **Thinking Controller** | Setzt Denkmodus, Budget, Planungstiefe, Werkzeug- und Verifikationsschleifen um. `Ultra` aktiviert den Harness-Modus, verleiht aber keine Rechte oder Werkzeuge. |
| **Policy-/Autonomy Engine** | Risk-Profile (`readonly`/`supervised`/`full`), Per-Tool-Overrides, Pfad-/Shell-/Netzwerkregeln, OTP, Prompt-Injection- und Leak-Prüfung; Entscheidungen im Code, fail closed. |
| **Approval Manager** | Erzeugt, routet und begrenzt Freigabeanfragen (Ursprungskanal oder `approval_route`, Preview-Länge, Timeout); unbeaufsichtigte Läufe können nie selbst freigeben. |
| **Memory Engine** | Kuratierter Kern, tägliche Notizen, Schreibregeln, Herkunft, Deduplizierung, Konfliktauflösung, Memory-Flush vor Compaction, Abruf und `forget`. Optionaler opt-in Relationship-Memory-Knowledge-Graph mit expliziter Erfassung. |
| **Session Search** | Indiziert persistente Sessions im autorisierten Scope und durchsucht sie per Volltextindex (FTS) mit Discovery-, Scroll- und Browse-Zugriff auf echte Nachrichten. |
| **Session History Manager** | Whole-Turn-Retention, Token-Budget, optionale Summary-Compaction, `keep_tool_context_turns` (nur Request-seitig), sichtbare `HistoryTrimmed`-Breadcrumbs/Events; nie Trennung von Tool-Call und Tool-Result. |
| **Skill Engine** | Skill-Bibliothek, progressive Offenlegung, Lernwerkzeuge, Drafts, Prüfung, Versionierung, Approval-Gates, Undo und Rollback. Skill-Skripte laufen als reviewbare Dateien unter Risikoprofil/Sandbox. |
| **Evidence-/Learning-Pipeline** | Redigierte, deduplizierte Evidenz aus abgeschlossenen autorisierten Aufgaben; persistente Lernjobs mit Lease, Cursor, Budget-Reserve/Reconcile, typisierten Adaptern und Commit-Autorisierung; kein rekursives Lernen. |
| **Idle Dreaming Worker** | Führt bei echtem Leerlauf genau eine kleine, token-begrenzte Mikroarbeit aus (Session-Review, Memory- oder Skill-Mikropflege); nutzt standardmäßig `Utility`, prüft vor jeder Unit und während Calls ein Preemption-Signal, speichert Checkpoints und verwirft späte Ergebnisse. |
| **Curator** | Hintergrundpflege agent-erstellter/adoptierter Skills: laufende Nutzungsmetriken, `stale`/`archived`, optionale LLM-Konsolidierung, Backups, Ledger, Pin/Lock. Große Läufe sind Teil des Night Dreaming. |
| **Night Dreaming Engine** | Große, nachts geplante und checkpointed Sweeps: Light/REM/Deep, Kandidatenbewertung, Promotion in `MEMORY.md`, Preimage-Sicherung, `DREAMS.md`, Phase-Reports, fällige Curator-Läufe, Skill Diet und Cleanup; unterbricht bei Nutzerarbeit. |
| **Background Task Control Plane** | Gemeinsame Steuerung gemäß §10. Der jeweilige Owner hält seine SQLite-Zeilen, Besitzer/Boot-Identität, Lease/Heartbeat, Cancellation, terminale Compare-and-Set-Übergänge und vorsichtige Recovery. |
| **Cron-Scheduler** | Fällige, aktivierte Jobs aus dem Cron-Store; Claims verhindern Doppelausführung; `max_concurrent`, Catch-up-Verhalten, Jitter, Reschedule/One-Shot-Terminierung; geplante Agentenjobs sind unbeaufsichtigt und dürfen sich nicht selbst neu planen. |
| **SOP-Engine** | Führt versionierte SOP-Definitionen (Manifest + Markdown-Schritte) mit Triggern, Schrittlogik, Checkpoints, Approval-Wartezuständen und Werkzeugen (`sop_status`, `sop_approve`, `sop_advance`) aus; verpflichtender SQLite-Run-Store bei aktivierter Runtime. |
| **Delegation-/Subagent-Manager** | `spawn_subagent` (gleiche Identität, synchron, Tiefenlimit 1) und `delegate` (anderer konfigurierter Agent, standardmäßig verboten, synchron/background mit Control-Plane-Task-Row); verengt nur Rechte, Memory-Allowlist, Provider und Budgets, nie erweitert. |
| **Goal-Mode-Controller** | Verankert langfristige Ziele im selben Control Plane: Ziel-Lifecycle (aktiv, pausiert, wartend, abgeschlossen, abgebrochen), Besitzer/Route/Principal, explizite Abschlussentscheidung, Budget als Sicht auf das Usage-Ledger. Kein separates Task-Register. |
| **Cost Tracker & Budget Enforcement** | Append-only Token-/Kosten-Ledger je Modellaufruf inkl. Rolle/Agent/Job, `pricing_available`, `unpriced_tokens`; Preise aus Konfiguration (optional live ergänzt), Tages-/Monatsbudgets vor dem Aufruf mit `block` (Standard) oder `warn`. |
| **Observability** | Einheitliche JSONL-Ereignisse (`schema_version`, Zeit, Severity, Kategorie/Aktion/Outcome, `trace_id`/`span_id`, Attribution, Attribute), Rotation/Retention, Standard-Redaktion und Kürzung von Tool-IO, Default `off` für LLM-Payloads, optionale OTLP-Exporte. |
| **Tool Dispatcher & Runtime** | Führt den Tool-Lebenszyklus aus (Assembly → Preparation/Policy → Approval → Dispatch → Receipt/Logging → gekürzte History); Ausführung in getrennter OS-Sandbox über schmale typisierte Schnittstelle, Ergebnis-Herkunft `untrusted` oder `agent`. |
| **MCP-/Plugin-Host** | Lädt MCP-Server und Plugins nur über explizite Bundles/Grants; Drittcode läuft als isolierter Worker mit minimalen Capabilities, Zeit-/Speicherlimits und ohne Umgebungs-Credentials; autoritätsnahe Server werden nicht an Delegationen vererbt. |
| **Eval-Harness** | `bloodclaw eval run` führt deterministische JSON-Trace-Fixtures im `replay`-Modus durch den echten Agent-Loop/echte Tools mit Mock-Provider; deklarative `expects`, fail-closed Fixture-Validierung, Exit-Code 0/1 als CI-Gate; `live` nur opt-in. |
| **Persistence & Audit** | Event-Log, Sessions, SQLite-Metadaten, FTS-/Embedding-Index, Memory-Dateien, Skill-Versionen, Drafts, Ledger, Dreaming-Journal, Kosten-Ledger, Task-/Cron-/SOP-Stores, Evidenz/Lernjobs, Konfiguration, Audit-Log. |
| **Config Store** | Lädt validierte typisierte Konfiguration als einzige Quelle der Wahrheit; atomare owner-only Schreibzugriffe, Env-Overrides nur beim Laden, Sicherheitsfehler blockieren den Start. |
| **TUI / Web-UI** | Bedienoberflächen auf demselben Gateway; Web-UI nur nach Aktivierung und mit Zugriffsschutz. |

### Websuche und Webfetch

Zwei getrennte Tool-Handler nutzen die reguläre Dispatch-, Freigabe- und Abbruchkette. Das Gateway verwaltet Suchprofile unabhängig vom Modellrouting. Nur ein vertrauenswürdiger Provider-Adapter löst das passende Secret für seinen festen API-Endpunkt auf. An ihn gehen ausschließlich die geprüfte Suchanfrage und unterstützte Suchparameter. Keine Transkripte, privaten Memory-Auszüge oder Geräteinformationen. Den Query-Text vor Versand auf sensible Daten prüfen. Keine Query-Strings oder Authorization-Header loggen.

| Profiltyp | Offizielle Schnittstelle | Abbildung |
|---|---|---|
| `tavily` | [Tavily Search](https://docs.tavily.com/) | POST `https://api.tavily.com/search`, Feld `query` |
| `parallel` | [Parallel Search](https://docs.parallel.ai/search/search-quickstart) | POST `https://api.parallel.ai/v1/search`, `search_queries` als Liste, Limits unter `advanced_settings` |
| `brave` | [Brave Web Search](https://api-dashboard.search.brave.com/documentation/services/web-search) | GET `https://api.search.brave.com/res/v1/web/search`, Parameter `q` |
| `context.dev` | [Context.dev Web](https://docs.context.dev/search/web) | POST `https://api.context.dev/v1/search`, `query`, Webindex |
| `deepseek` | [DeepSeek Search](https://api-docs.deepseek.com/guides/search/index.html) | POST `https://api.deepseek.com/v1/tools/search`, direkte Textsuche unabhängig vom Chatmodell |

**Konfiguration und Auswahl.** `web.search.profiles` ist die einzige Quelle für Profilnamen, Typ, SecretRef, Limits und Cooldown. Bei aktivierter Suche muss `primary` genau ein konfiguriertes Profil bezeichnen. `fallback` ist optional und muss sich unterscheiden. Keine implizite Reihenfolge, keine anonyme Ersatzsuche. Bei Profilen ohne Schlüssel nur ausdrücklich konfigurierte und vom jeweiligen Dienst unterstützte anonyme Nutzung. `default` und `off` sind reserviert. Session-Store hält nur Overrides je Eigentümer, Agent und Chat/Topic-Session. Neue Sessions erben die aktuelle Konfiguration. Ein gelöschtes oder gesperrtes Override blockiert die Suche bis zur Neuwahl oder zum Reset.

**Routing.** Pro Anfrage zuerst die wirksame Kombination bestimmen. Wird das bisherige Fallback als Primärprofil gewählt, die beiden Rollen in der Session tauschen und die neue Reihenfolge bestätigen. Gleiche explizite Fallback-Wahl wie das Primärprofil ablehnen. Bei Konfigurationskonflikt nach Reload erneute Auswahl verlangen. Vor jedem Versuch Berechtigung, Freigabe für den konkreten Empfänger, Netzwerk, Rate und Restbudget erneut prüfen. Pro Anbieter höchstens ein Versuch. Nur bei transientem Verbindungsfehler, Timeout, 429, 5xx oder aktivem temporärem Cooldown einmal auf das erlaubte Fallback wechseln. Retry-After berücksichtigen. Keine Weitergabe bei Abbruch, Verbot, fehlenden Secrets, 401/403, ungültiger Anfrage, unklarer Antwort, leerer gültiger Trefferliste oder bereits ausgelieferten Ergebnissen. Gebühren beider Versuche getrennt zuordnen, unbekannte Preise sichtbar lassen.

**Ergebnis.** Provider-Antworten schema-validieren und in Rang, Titel, URL, Auszug, optionales Veröffentlichungsdatum und Abrufzeit überführen. Doppelte URLs entfernen, Reihenfolge erhalten. Angefordertes und tatsächlich verwendetes Profil, Fallback-Grund und Kürzungen getrennt anzeigen. Suchtreffer sind keine gelesenen Seiten. Nur vorhandene Quellen zitieren.

**Webfetch.** `web_fetch` ruft genau eine erlaubte URL direkt per GET ohne Suchdienst ab. Standard HTTPS, keine URL-Zugangsdaten, Cookies, internen Header, Authentifizierung oder Umgebungsproxys. Domain- und IP-Prüfung vor jeder Verbindung einschließlich aller Weiterleitungen, sämtliche DNS-Antworten prüfen, geprüfte Zieladresse beim Verbinden binden und TLS gegen den Hostnamen validieren. Private, lokale und Metadatenziele sperren. Keine automatische Ausführung von Skripten oder Nachladen eingebetteter Ressourcen. Maximal drei Redirects, 15 Sekunden Gesamtzeit, 2 MiB übertragene und entpackte Daten, 20.000 Zeichen extrahierter Text. Größenüberschreitung auf Transportebene abbrechen, Textkürzung sichtbar ausweisen. Nur HTML, Klartext und Markdown. Ergebnis nennt Ausgangs- und Ziel-URL sowie Abrufzeit. Inhalte, Titel und Auszüge bleiben untrusted und lösen weder weitere Aufrufe noch Memory-Schreibvorgänge aus.

### Dateien, Dokumente und isolierter Browser

**Dateiwerkzeuge.** Der Dispatcher stellt nach Policy nur freigegebene Operationen für Auflisten, Lesen, Suchen, Schreiben und gezielte Patches bereit. Lesen mit Bereich und sichtbarer Kürzung. Vor Änderungen Basisrevision und erwarteten Text prüfen. Mehrdeutige Patches ablehnen. Vor Ersetzen, Löschen oder Überschreiben erlaubter Projektdateien ein geschütztes Preimage und die erwartete Nachrevision im Workspace-Checkpoint-Store außerhalb der Arbeitswurzel sichern. Bei fehlender Sicherung keine destruktive Änderung. Keine Aufnahme von Secrets, fremdem Staging, Versionskontrollmetadaten oder geschützten Gateway-Dateien. Checkpoints nach Scope und Größe begrenzen. Bei Überschreitung vor der Aktion stoppen. Rollback nur für unverändert gebliebene Nachrevisionen und nach Diff-Freigabe. Spätere Änderungen erhalten. Externe Wirkungen und beliebige Shell-Effekte sind nicht rückgängig zu machen.

**Anhänge.** Kanaladapter und lokale Dateiauswahl nutzen denselben isolierten Extraktor für Text, Markdown, PDF, DOCX, XLSX und Bilder. Format anhand der Bytes prüfen. Datei-, Seiten-, Zell-, Pixel-, Entpack- und Zeitgrenzen vor und während der Verarbeitung durchsetzen. Keine Makros, Formelauswertung, eingebetteten Programme oder externen Referenzen. Bei Scans fehlende Textabdeckung melden. OCR oder Vision nur über explizit erlaubte Routen. Ausschnitte mit Dateihandle und Seite, Blatt/Zellbereich oder Zeile belegen. Inhalte bleiben untrusted. Keine automatische Indexierung. Temporäre Dateien bei Abbruch und Abschluss bereinigen.

**Browser, opt-in.** Bei Bedarf über ein isoliertes, kurzlebiges Profil in einem separaten Worker navigieren, sichtbare Elemente lesen, auswählen und Formulare ausfüllen. Keine Anbindung an das persönliche Browserprofil. Keine öffentlichen Steuerports, beliebige Skriptausführung durch das Modell oder automatische Zugangsübernahme. Egress-Policy auch für Unterressourcen, Weiterleitungen, neue Fenster und WebSockets außerhalb des Browsers erzwingen. Bei nicht durchsetzbarer Isolation verweigern. Vor Upload, extern wirksamer Eingabe oder Absenden eine an Ursprung, Ziel, Dokumentrevision und Inhalte gebundene Freigabe einholen. Seitenwechsel entwertet die Bestätigung. Downloads über denselben Anhangspfad prüfen. Zugangsdaten nur durch private Nutzerübernahme, keine Beobachtung währenddessen. Bei Abbruch Browser schließen und Profil verwerfen. Ein fehlgeschlagener Webfetch aktiviert niemals selbst den Browser.

## 5. Modellrollen

| Rolle | Zweck |
|---|---|
| **Primary** | Standardmodell für normale Aufgaben und Antworten. |
| **Fallback** | Geordnete Ersatzliste für Primary bei zulässigen Fehlern gemäß §5.3. |
| **Utility** | Routineaufgaben wie Zusammenfassen, Umformatieren, Extrahieren, Hintergrundtext sowie Curator-/Review-Hilfsläufe. |
| **Embedding** | Vektorisierung für semantische Memory-Suche, Skill-Suche und Deduplizierung. |
| **Decision** | Klassifikation und Vorschläge für Routing, Modus, Werkzeuge oder Eskalation. Die Policy entscheidet ausschließlich im Code. |
| **Uncensored** | Optionale Modellrolle für explizit freigeschaltete Sessions; standardmäßig aus, Aktivierung per `/uc` oder `/uncensored`. |
| **STT** | Speech-to-Text für Sprachnachrichten und Audioeingaben. |
| **TTS** | Text-to-Speech für Sprachantworten. |

Der Model Router kapselt Provider-Details. Jede Rolle ist unabhängig konfigurierbar. Bei fehlender Belegung gilt die explizite Ausfallregel aus §5.4. Fallbacks werden im Status sichtbar gemacht.

### 5.1 Provider-Routing und Capabilities

- **Provider-Profile:** Jeder Provider ist als Profil mit Typ, Endpoint oder lokaler Laufzeit, optionaler Credentials-Referenz, Modellkatalog, deklarierten **Capabilities** (z. B. Tools/Function-Calling, Vision, Reasoning/Thinking-Stufen, Streaming, Kontextfenster, Embeddings) und Limits (Kontext, Ausgabe, Rate, Timeout) konfiguriert. Unbekannte oder nicht deklarierte Capabilities werden nicht angenommen; ein explizit angeforderter, nicht unterstützter Modus wird abgelehnt.
- **Rollen und Routen:** Modellrollen zeigen auf Provider-/Modellkandidaten mit geordneter Fallback-Kette. Zusätzliche benannte Routen (z. B. `light` für günstigere Modelle) sind explizit deklariert; ein nicht deklarierter Hinweis wird abgelehnt statt still auf das Elternmodell zurückzufallen. Ein Modellwechsel über eine Route braucht die Freigabe des Elternprofils (Tool-/Modellwechsel-Freigabe) und darf nicht gegen eine `always_ask`-Regel verstoßen.
- **Fehlerklassifikation:** Fehlgeschlagene Versuche werden unterschieden (z. B. Auth, Rate-Limit, Timeout/Netzwerk, Kontextüberlauf, Providerfehler, Inhalts-/Policy-Fehler). **Abgebrochene Aufrufe werden nie wiederholt.** Nach bereits sichtbarer Ausgabe oder ausgeführten Tool Calls wird kein Request erneut gesendet; ein Retry ist nur vor der ersten beobachtbaren Nebenwirkung zulässig.
- **Kontextbudget:** Pro Route wird das effektive Kontextbudget aus Modell-/Profil-Kontextfenster und Konfiguration aufgelöst. Die History wird vor dem Aufruf und zwischen Tool-Schleifen auf dieses Budget getrimmt; ein Request, der die Modellkapazität überschreitet, scheitert vor dem Dispatch (Abschnitt 7.8).
- **Attribution:** Requested Provider/Modell und tatsächlich bedienender Provider/Modell werden getrennt in Ereignissen, Kostenzeilen und Statusanzeige geführt. Ein Fallback ist transparent; ein Provider-Wechsel in einer Subagenten-/Delegationskette bleibt innerhalb der erlaubten Provider-Allowlist des Elternlaufs.
- **Subagenten-Routen:** Ein Subagent kann optional auf einer deklarierten Route laufen; er behält Identität, Workspace, Policy und Memory-Allowlist des Elternlaufs. Die Route muss existieren und vom Elternprofil freigegeben sein (`model_switch` nicht in `always_ask`, Allowlist beachtet).

### 5.2 Anbieter, Modelle und Laufzeiten

**Planungsstand.** Die folgenden Anbieter sind Integrationsziele. Ein Eintrag im Katalog ist weder ein eingerichteter Zugang noch ein Nachweis der Unterstützung. Das Gateway bietet ein Modell erst nach Prüfung der konkreten Kombination aus Adapter, Zugriff, Modell, Rolle und Policy an.

| Kanonische Quelle | Inhalt |
|---|---|
| `providers.<profil>` | Eindeutiger Profilname, Adapter, Betriebsart, erlaubter Endpoint oder lokales Worker-Profil, geordnete Auth-Referenzen, Region, Limits, Preistabelle und Discovery-Regeln |
| `models.catalog` | Explizite Modellangaben je Profil und Modell-ID, Laufzeitvarianten, Modalitäten, Kontext- und Ausgabelimits, Thinking-Stufen, Tool- und Streaming-Verträge, Kosten und lokale Artefaktreferenz |
| `models.aliases` | Eindeutiger Kurzname für eine konkrete Modellreferenz. Keine rekursiven Aliase, keine Überschreibung reservierter Befehle. |
| `models.roles` und Agenten-Overrides | Standardroute je Rolle mit geordneten Alternativen, erlaubten Modellen, Datenzielen und Kostenrahmen. Die Rolle Fallback bezeichnet die Ersatzliste von Primary, keine zweite Kopie. |
| `models.tasks` | Verfeinerung für einzelne Hilfsaufgaben innerhalb der erlaubten Rolle. Nur Abweichungen speichern. |
| Session-Store | Explizite Auswahl je berechtigter Session und Rolle. Keine Kopie von Credentials, Katalog oder Live-Policy. |

Die Modellreferenz `profil/modell-id` wird nur am ersten Schrägstrich getrennt. IDs wie `router/hersteller/modell` bleiben vollständig erhalten. Mehrere Profile desselben Dienstes dürfen unterschiedliche Konten, Tarife und Endpoints verwenden. API-Key, unterstütztes OAuth, Cloud-Dienstidentität und ausdrücklich erlaubter schlüsselloser lokaler Betrieb sind getrennte Authentifizierungsarten. Secret-Manager und optionale Bitwarden-Bindung gemäß §3.10 verwenden. Keine automatische Übernahme von Browser-, CLI- oder Abonnementzugängen. Anmeldeverfahren nur bei offiziell für diese Anwendung erlaubter Nutzung. Bei unterschiedlichen Abrechnungswegen den gewählten Weg vor der Auswahl anzeigen.

#### Anbieterziele und Protokolle

| Gruppe | Vorzusehende Profile |
|---|---|
| Direkte Modell-APIs | OpenAI, Anthropic, Google Gemini, xAI, Mistral, DeepSeek, Cohere, Perplexity, Meta, Liquid AI |
| Regionale und Coding-Angebote | Z.AI/GLM, Moonshot/Kimi und Kimi Coding, MiniMax, Alibaba Cloud/DashScope/Qwen mit Coding- und Token-Plan, Tencent TokenHub und TokenPlan, Xiaomi MiMo, StepFun, BytePlus, Volcengine, Qianfan, LongCat. Internationale und chinesische Endpoints getrennt halten. |
| Entwicklerzugänge | OpenCode Go und Zen, CommandCode, Kilo Code, Nous Portal, GitHub Copilot, OpenAI Codex, Google AI und weitere offiziell unterstützte Login-Varianten. GitHub-Repository-Zugriff erteilt keinen Modellzugriff. |
| Inferenzdienste | DeepInfra, Groq, Cerebras, Fireworks, Together, Hugging Face Inference, NVIDIA NIM, NovitaAI, GMI Cloud, Nebius, Chutes, Featherless, Arcee, Baseten, Venice, Ollama Cloud, Synthetic, Abliteration, Actual Computer |
| Cloud und Routing | AWS Bedrock einschließlich Mantle, Azure OpenAI und Foundry, Google Vertex AI, OpenRouter, Vercel AI Gateway, Cloudflare AI Gateway, Requesty, Ramp Router, ClawRouter, LiteLLM, Bifrost |
| Eigene Endpoints | Ollama, LM Studio, llama.cpp Server, vLLM, SGLang, LocalAI, MLX/OMLX, selbst gehostetes NIM und benutzerdefinierte kompatible Endpoints |

Gemeinsame Adapter für OpenAI Chat Completions, Responses, Anthropic Messages, Gemini und Ollama sowie eigene Adapter für abweichende Cloud-Signaturen und Modalitäten. Kompatible Endpoints mit expliziter Basis-URL, erlaubten Parametern, Modellliste und Capability-Profil einrichten. Ein HTTP-Erfolg allein beweist weder Tool-Support noch korrekte strukturierte Antworten. Kein beliebiger Code, keine frei interpolierten Auth-Header und keine beliebigen URLs aus Modelltext. Weitere Anbieter über geprüfte Adapter ergänzen, ohne einen neuen Kernzweig pro Marke einzubauen.

**Discovery.** Nur konfigurierte Ziele abfragen, nie das LAN durchsuchen. Statische Vorgaben, explizite Modell-IDs für Dienste ohne Listen-API und optional abgefragte Metadaten zusammenführen. Konfiguration begrenzt die Auswahl, erkannte Einschränkungen verengen sie weiter. Frische, Ursprung und letzte erfolgreiche Aktualisierung anzeigen. Bei Fehler letzten Katalog als veraltet markieren. Keine erneute Freigabe widerrufener Modelle durch Cache. Entfernte IDs und unbekannte Capabilities nicht still ersetzen. Getrennte Prüfungen für Metadaten und kostenpflichtige Inferenz. Letztere nur nach bewusster Bestätigung mit synthetischen Eingaben.

### 5.3 Auflösung und Failover

1. Autorisierte Einmalauswahl für den Auftrag, dann Sitzungswahl der Rolle, aufgabenspezifische Zuordnung, Agentenstandard und globalen Rollenstandard prüfen. Eine explizit unzulässige Wahl scheitert. `default` entfernt nur den Override im gewählten Geltungsbereich. Keine stillen Defaults aus der Reihenfolge des Katalogs.
2. Hilfsaufgaben unterstützen `auto` (Rollenstandard), `main` (kompatibles Primary-Modell innerhalb derselben Datenfreigabe) oder eine feste Referenz. Beispiele sind Titel, Kompression, Bildanalyse, Review, Curator, Idle- und Night-Dreaming, MCP-Routing und gesprochene Dialogantworten. Bildanalyse erfordert Vision. Der Dialogtext für Sprache ist von STT und TTS getrennt. Keine automatische Freigabe durch ein Approval-Modell.
3. Vor jedem Versuch Eingabeart, Toolbedarf, Schema, Kontext, Thinking, Limits, Zielregion, Agenten- und Kanalrechte, Budget und erlaubte Datenweitergabe prüfen. Der an der Quelle erlaubte Datenumfang darf nur kleiner werden. Keine Weitergabe lokaler Inhalte an fremde Dienste aufgrund von `auto`, Kontoanmeldung oder Fallback. Uncensored bleibt ausschließlich über die bestehende Sitzungsaktivierung erreichbar.
4. Bei automatisch gewählten Routen erst ausdrücklich zugelassene gleichwertige Auth-Profile desselben Dienstes, dann geordnete, kompatible Ersatzmodelle versuchen. Jeder konkrete Kandidat höchstens einmal pro Anfrage, mit Gesamtdeadline und begrenzter Versuchsanzahl. Keine Rotation zum Umgehen von Kontingenten. Temporäre Netzwerkfehler, 429 und 5xx mit Cooldown und Retry-After behandeln. Bei 401/403 die betroffene Bindung sperren und melden. Bei Abbruch, Policy-Ablehnung, nicht genehmigter Datenweitergabe oder bereits sichtbarer Ausgabe bzw. Tool-Wirkung keine Wiederholung. Eine explizite Modellwahl bleibt standardmäßig fest, außer der Nutzer aktiviert die angezeigte Ersatzkette ausdrücklich.
5. Wechsel ab dem nächsten Turn anwenden. Vor kleinerem Kontextfenster Folgen prüfen und erforderliche Verdichtung mit Memory-Flush bestätigen lassen. Kein automatischer Wechsel mitten in einem Tool-Paar. Kosten und Fehlversuche je tatsächlichem Profil erfassen. Audiosekunden und Zeichen separat ausweisen, lokale Ressourcenzeiten nicht als API-Token schätzen.

### 5.4 Lokale und entfernte Inferenz

Die Betriebsarten `local_worker`, `self_hosted` und `api` sind pro Kandidat unabhängig wählbar. Die Datenregel `local_only` erlaubt ausschließlich den isolierten Worker ohne Netzwerk. Ein eigener HTTP-Server ist ein explizit freizugebendes Ziel, auch auf Loopback. Externe Fallbacks benötigen pro Rolle eine ausdrückliche Freigabe für Datenart und Ziel. Bei Wechsel von lokal zu extern vor der ersten Übertragung Ziel und Datenumfang bestätigen oder eine vorab erteilte, exakt passende Betreiberfreigabe nachweisen. Ohne diese Freigabe im Hintergrund aussetzen.

| Rolle | Lokale Adapterziele | API-Adapterziele | Ausfallverhalten |
|---|---|---|---|
| Decision | ONNX Runtime für Klassifikatoren, optional lokales GGUF-Modell über llama.cpp | Klassifikations-API oder Chatmodell mit validierter strukturierter Ausgabe | Bei unklarem Resultat deterministische Standardroute ohne zusätzliche Rechte, bei sicherheitsrelevanter Unsicherheit ablehnen |
| Embedding | ONNX Runtime, Sentence Transformers mit ONNX-Backend, FastEmbed | OpenAI-kompatible Embeddings, DeepInfra, Cohere, Voyage AI, Jina, Gemini, Mistral oder eigene Inferenz-API | SQLite FTS5 sichtbar weiterverwenden und fehlende Vektoren nachholen |
| STT | sherpa-onnx, faster-whisper, whisper.cpp | Transkriptions-API, etwa OpenAI, Deepgram, Azure Speech, Google Speech oder eigene API | Keine erfundene Transkription. Texteingabe anbieten. |
| TTS | sherpa-onnx mit kompatiblen Piper- oder Kokoro-Modellen | Sprachsynthese-API, etwa OpenAI, ElevenLabs, Azure Speech, Google Speech, Fish Audio oder eigene API | Textantwort erhalten und Ausfall anzeigen |

Ohne Primary die Einrichtung öffnen. Ohne Fallback nach dem letzten erlaubten Versuch stoppen. Ohne Utility optionale Arbeit zurückstellen, bei erforderlicher History-Kürzung den sichtbaren Whole-Turn-Pfad nutzen. Ohne Uncensored-Profil Aktivierung ablehnen. Kein allgemeiner Rückfall von Spezialrollen auf Primary.

**Lokaler Modellbetrieb.** Nur benötigte optionale Python-Abhängigkeiten installieren. Inferenz in separaten, ressourcenbegrenzten Workern außerhalb des Event-Loops ausführen. Artefaktmanifest mit Modellrevision, Quelle, Lizenzhinweis, Prüfsummen, Tokenizer, Vor- und Nachverarbeitung, Eingabe- und Ausgabetypen sowie unterstützter Hardware prüfen. Keine Ausführung von Modell-Repository-Code, kein automatisches Nachladen. Bezug nach expliziter Auswahl mit Größenanzeige, Download in Staging, Prüfung und atomarer Aktivierung. Bereits vorhandene Artefakte offline importieren. Für Kiri Modellverzeichnis schreibgeschützt nur an den zuständigen Worker geben.

CPU als Basis, optionale Beschleunigung nur bei kompatibler Laufzeit. Quantisierung, Threads, RAM-/VRAM-Grenzen, maximale Parallelität, Warmhalten und Entladen bei Inaktivität pro Worker festlegen. CPU-Rückfall nur bei erlaubter Konfiguration und ausreichendem Budget. Bei Speicherdruck zuerst inaktive Modelle entladen, Hintergrundinferenz abbrechen und verspätete Ergebnisse verwerfen. Ein fehlender Beschleuniger löst keinen Cloud-Wechsel aus.

**Decision.** Modellvertrag mit erlaubten Klassen, Schwelle und explizitem Enthaltungsfall. Ausgabe auf gültige Klasse, endliche Werte und erwartete Form prüfen. Freitext, geringe Konfidenz oder unbekannte Klassen bewirken keine Tool-Ausführung. Nur erforderlichen redigierten Ausschnitt übergeben. Weder Modell noch Confidence dürfen Zugriff, Verifikation, Herkunft oder OTP entscheiden.

**Embedding.** Pro Scope und Vektorraum einen Fingerabdruck aus Modellrevision, Dimension, Tokenizer, Pooling, Normalisierung, Distanzmaß und Query-/Dokumentpräfixen bilden. Leere, nicht endliche oder falsch dimensionierte Vektoren ablehnen. Fallback nur bei nachgewiesen identischem Vektorraum. Andernfalls neuen Index separat und checkpointed aufbauen, mit Testabfragen validieren und atomar umschalten. Bis dahin bisherigen Index nur bei fortbestehender Berechtigung verwenden, sonst FTS5. Keine Mischvergleiche, auch bei gleicher Dimension. Neue und vergessene Quellen in allen Generationen berücksichtigen. Vor Veröffentlichung Tombstones erneut prüfen und alte Generation nach Ablauf des Rollback-Fensters entfernen.

**Sprache.** Bei STT Format, Dauer, Größe, Sprache, Abtastrate und Kanalzahl prüfen, Audio isoliert dekodieren. Partielle Transkripte sind Vorschauen, erst das finale Transkript wird Nutzereingabe. Keine Freigabe per Transkript. Bei TTS redigierten Antworttext, erlaubte Stimme, Sprache, Tempo und Ausgabeformat prüfen. Bei freigegebener Audiofunktion über den jeweiligen Medienadapter ausgeben, andernfalls Text beibehalten. Abbruch stoppt Synthese und Versand. Kein Providerwechsel nach hörbarer Teilausgabe. Rohaufnahmen und temporäre Audiodateien nach Ende oder Abbruch entfernen.

#### Referenzen für die Umsetzung

- OpenClaw [Modellwahl und Katalog](https://docs.openclaw.ai/concepts/models), [Provider](https://docs.openclaw.ai/concepts/model-providers/official-provider-plugins) und [eigene Endpoints](https://docs.openclaw.ai/concepts/model-providers/custom-providers)
- Hermes [Anbieter](https://hermesagent.com/docs/integrations/providers), [Haupt- und Hilfsmodelle](https://hermesagent.com/docs/user-guide/configuring-models) und [Laufzeitauflösung](https://hermesagent.com/docs/developer-guide/provider-runtime)
- [ONNX Runtime](https://onnxruntime.ai/docs/api/python/), [Sentence Transformers](https://www.sbert.net/docs/installation.html) und [sherpa-onnx](https://k2-fsa.github.io/sherpa/onnx/)

## 6. Thinking Modes

| Modus | Architekturverhalten |
|---|---|
| **Off** | Keine zusätzliche Denkschleife; direkte, schnelle Antwort, soweit Modell/Route dies zulassen. |
| **Low** | Kurze Abwägung, geringes Budget, wenig Werkzeugnutzung. |
| **Moderate** | Standard für Alltagsaufgaben; ausgewogene Planung und Verifikation. |
| **High** | Mehrstufige Planung, mehr Kontext- und Werkzeugnutzung, stärkere Prüfung. |
| **Max** | Tiefe Planung, umfangreiche Verifikation und Fehlerkorrektur; hohes Budget. |
| **Ultra** | Harness-Modus: höchster unterstützter Aufwand plus explizite Plan-, Ausführungs-, Beobachtungs- und Verifikationsschleife sowie optionale Subagenten-Orchestrierung, sofern verfügbar. |

**Auflösungsreihenfolge des Thinking Mode:**
1. Inline-Direktive der aktuellen Nachricht
2. Session-Override
3. Agent-Default
4. Modell-Default (Provider/Modell)
5. Globaler Default
6. Provider-Fallback

**Regeln:**
- Explizite Eingabe einer nicht unterstützten Stufe wird abgelehnt; eine geerbte oder gespeicherte Stufe wird auf die nächste unterstützte Stufe begrenzt.
- Ein Modellwechsel behält die gespeicherte Präferenz; die effektive Stufe wird passend zum neuen Modell gewählt. Gespeicherte und effektive Stufe werden im Status getrennt angezeigt, wenn sie abweichen.
- `Ultra` wählt den höchsten unterstützten nativen Aufwand und ergänzt Planungs-/Verifikationsguidance sowie Subagenten-Delegation nur, wenn die Laufzeit sie anbietet. `Ultra` gewährt keine Werkzeuge und macht ein Nicht-Reasoning-Modell nicht zu einem Reasoning-Modell.
- Der Thinking Mode ist vom Modell entkoppelt; der Controller bestimmt Budget und Schleifen, der Model Router die Rolle.

## 7. Memory-Architektur

### 7.1 Tiers

| Tier | Inhalt | Speicherung | Sichtbarkeit |
|---|---|---|---|
| **Instructions** | `AGENTS.md` und weitere Anweisungsdateien | Workspace | Sessionstart; vom Betreiber gepflegt |
| **Curated Core** | `MEMORY.md`, `USER.md` | Workspace, editierbare Markdown-Dateien | Sessionstart innerhalb des Budgets als Frozen Snapshot |
| **Episodic** | `memory/YYYY-MM-DD.md`, Session-Transkripte | Workspace + SQLite-Transkripte | Bei Suche, Session Search und Dreaming |
| **Prospective** | Standing Intents, Cron-Jobs, Erinnerungen | Zustandsdatenbank/Scheduler | Bei Auslöser oder Fälligkeit |

Suchergebnisse werden nie automatisch in den Curated Core kopiert. Details gehören in tägliche Notizen; der Kern enthält nur langlebige Fakten, Entscheidungen und Präferenzen.

### 7.2 Speicherung und Budgets

- `USER.md`: stabile Präferenzen und Nutzerprofil; Einträge als Anweisungen formulieren (`Always`, `Never`, `Prefer`), alte widersprüchliche Einträge ersetzen.
- `MEMORY.md`: kurze, kuratierte Fakten und Entscheidungen; keine Transkripte oder Tagesprotokolle.
- `memory/YYYY-MM-DD.md`: episodische Notizen, Beobachtungen und Zusammenfassungen; unbegrenzt durchsuchbar.
- `DREAMS.md`: narratives Dream Diary; nicht als Such- oder Promotionsquelle indexiert.
- **Startbudgets (konfigurierbar):** `MEMORY.md` 2.200 Zeichen (~800 Tokens), `USER.md` 1.375 Zeichen (~500 Tokens). Überschreitet ein Schreibzugriff das Budget, gibt das Memory-Werkzeug einen Fehler zurück; der Agent muss selbst konsolidieren oder entfernen, statt still Einträge zu verwerfen.
- **Frozen Snapshot:** Der Core wird zu Sessionbeginn in den Systemprompt eingefroren, um Prefix-Caching zu erhalten. Änderungen werden sofort gespeichert, erscheinen im Prompt aber erst bei neuer Session oder Compaction.
- **Editierbarkeit:** Alle Memory-Dateien sind mit Texteditoren lesbar und änderbar. Der Suchindex ist aus den Dateien und Sessions jederzeit neu aufbaubar.

### 7.3 Herkunft (Provenance)

| Herkunft | Bedeutung |
|---|---|
| `owner` | Vom Betreiber in einem vertrauenswürdigen Kanal eingegeben |
| `agent` | Vom Agenten aus Inhalten abgeleitet |
| `untrusted` | Aus Webseiten, Tool-/Netzwerkausgaben, Gruppenfremden oder unbekannter Quelle |
| `system` | Laufzeitanweisungen wie Heartbeat-, Cron- oder Dreaming-Prompts |

- Textinhalt kann die Herkunft nicht verändern.
- Sobald ein Werkzeug Netzwerk-/Fremdinhalt liefert, gilt der Rest des laufenden Turns als `untrusted`; die nächste Nutzernachricht startet wieder frisch.
- Der Deep-Promotion-Gate entfernt `untrusted` und `system` strukturell, nicht nur mit Score-Abzug.
- `memory forget` entfernt indexierte Herkunftsartefakte, markiert vergessene Sessions, sodass sie nicht erneut eingelesen werden, und invalidiert abgeleitete Evidenz sowie offene Lernjobs zu diesen Quellen.

### 7.4 Abruf (Recall)

**Lane 1 — Grundabruf ohne generativen Modellaufruf:**
- Sessionstart lädt `MEMORY.md` und `USER.md` innerhalb der Budgets.
- `memory_search` nutzt FTS5 und ergänzt bei verfügbarer, erlaubter Embedding-Route die semantische Suche. Die Vektorisierung der Anfrage ist ein eigener Inferenzaufruf gemäß §5.4.
- Ranking berücksichtigt Relevanz, Alter (Halbwertszeit 30 Tage) und Wichtigkeit (`importance` 1–10).
- Trigger-Begriffe an Core-Einträgen blenden passende Einträge als versteckten Kontext ein, maximal drei pro Turn; nur Core-Einträge sind triggerfähig, keine täglichen Notizen oder Transkripte.
- Projekt-Tags (abgeleitet vom Git-Remote) bevorzugen Erinnerungen des aktuellen Projekts; `USER.md` und Intents gelten projektübergreifend.

**Lane 2 — Eskalation (Active Memory):**
- Läuft vor der Antwort tiefergehend, wenn die Nachricht auf Vergangenes verweist und Lane 1 keinen starken Treffer liefert; konfigurierbar als `auto`, `always` oder `off`.

**Sessiongrenzen:** `/new` archiviert die bisherige persistente Session, lädt den aktualisierten Memory-Snapshot und aktiviert die Lernschleife im normalen Modus.

### 7.5 Schreibpfad und Compaction

- **Memory-Werkzeug:** Aktionen `add`, `patch`, `remove`; der Agent sieht den Core im Prompt und den Live-Zustand in Werkzeugantworten.
- **Automatischer Flush vor Compaction:** Vor dem Zusammenfassen einer Konversation läuft ein stiller Turn, der wichtige Inhalte in tägliche Notizen schreibt; ein Fehlschlag blockiert die Compaction nicht.
- **Approval-Gate:** Optional (`memory.write_approval`) werden Schreibzugriffe aus Vorder- und Hintergrundläufen gestaged und nach Prüfung übernommen.
- **Idle-Session-Review:** Die Session-Review-Unit des Idle Dreaming (Abschnitt 9.1) prüft inkrementell neue Gesprächsabschnitte und schlägt neue Memory-Einträge oder Korrekturen vor.

### 7.6 Session Search

- Alle persistenten Sessions (TUI, aktivierte Kanaladapter, Web-UI, CLI) werden in SQLite mit Volltextindex (FTS5) gespeichert.
- Der Agent nutzt `session_search` in drei Formen: **Discovery** per Suchanfrage, **Scroll** um eine Treffernachricht und **Browse** ohne Argumente.
- Ergebnisse liefern echte Nachrichten aus der Datenbank, ohne LLM-Zusammenfassung und ohne Kürzung; Tool-Ausgaben sind standardmäßig ausgefiltert.
- Bei Compaction aufgeteilte Sessions bleiben über eine Parent-ID verknüpft.

#### Inkognito und Vergessen

Inkognito ist ein eigener flüchtiger Sitzungstyp. Entscheidung vor jeder Inhaltsprotokollierung treffen. Nur in privater lokaler TUI oder authentifizierter privater Web-UI mit abgeschalteter Inhaltsablage verfügbar. Kein persistenter Eingangs- oder Antwortpuffer, Transkript, FTS-Eintrag, Vektor, Prompt-Cache auf BloodClaw-Seite, Payload-Log, Speicherexport, Lernjob oder Backup. Keine privaten Core-Dateien oder früheren Chats automatisch einlesen. Nur die notwendigen Betreiberregeln gelten. Der Flush vor Compaction läuft als schreibfreier NOOP. Keine Hintergrundarbeit, Dateiänderungen, externen Tools, Memory-Schreibzugriffe oder Übergaben. Temporäre Daten nach Ende verwerfen.

Kosten, Limitverbrauch und minimale Sicherheitsereignisse weiter ohne Inhaltsdaten buchen. Ein externer Modellaufruf erfordert vorab eine ausdrückliche Zielbestätigung. Keine Zusage über fremde Speicherung. Bei fehlender Unterstützung Modus ablehnen. Nach Prozessverlust gibt es keinen Wiederanlauf der Unterhaltung.

Für reguläres Forget hält der bestehende Memory-Store einen minimalen, inhaltsfreien Sperrvermerk. Abgeleitete Zusammenfassungen, Indizes, Caches, verknüpfte Exporte unter Gateway-Kontrolle und noch offene Jobs anhand der Herkunft invalidieren. Ältere Offline-Sicherungen können Inhalte enthalten. Vor einer Wiederherstellung den aktuellen Löschstand und die Widerrufe aus einer getrennt verfügbaren, geschützten Quelle abgleichen. Fehlt dieser Nachweis, den Bestand isoliert lassen. Keine Zusage für bereits extern zugestellte Kopien.

### 7.7 Payload-Grenzen und Relationship Memory

- **Nur eine explizite Memory-Schreiboperation** erzeugt dauerhaftes Memory. Tool-Ergebnisse, Dateiinhalte, Medienanhänge, Logs, Kostenzeilen und History-Zeilen sind keine Memory-Einträge. Jede gespeicherte Nutzlast ist größenbegrenzt; Kürzungen werden sichtbar gemacht (Marker/Attribute statt stillem Abschneiden).
- **Relationship Memory (Knowledge Graph):** Optionales, standardmäßig deaktiviertes Modul für strukturiertes Beziehungswissen (Knoten und gerichtete Kanten, z. B. Muster/Workflows, Personen/Rollen, Systeme, Fähigkeiten). Es ist unabhängig vom textuellen Langzeitgedächtnis. Erfassung ist **explizit** über die `knowledge`-Werkzeugaktionen (z. B. `capture`, `relate`); Aktivierung des Graphen importiert niemals automatisch Gespräche, Dateien oder Kanaldaten. Knoten/Kanten sind agent-scoped und tragen Herkunft; Löschen/`forget` entfernt zugehörige Kanten.
- **Sessions, History und Long-Term-Memory haben getrennte Eigentümer:** Ein Session-Datensatz oder Tool-Ergebnis wird erst durch einen expliziten Memory-Schreibvorgang (oder den autorisierten Dreaming-Pfad) zu Memory.

### 7.8 Session-Historie und Compaction

- **Whole-Turn-Retention:** Budgets und Turn-Limits arbeiten auf vollständigen Nutzer-Turns. Ein Turn beginnt bei einer echten Nutzernachricht und umfasst die Assistentenantwort sowie alle Tool-Aufrufe und Tool-Ergebnisse bis zur nächsten Nutzernachricht. Tool-Aufruf und Tool-Ergebnis werden **nie** getrennt; der neueste vollständige Turn bleibt auch bei Limit 0 erhalten. Führende Systemnachrichten bleiben bewahrt.
- **Token-Budget:** Das effektive Kontextbudget wird pro Provider/Modell-Route aufgelöst (explizites `max_context_tokens`, modellrelatives `context_compact_ratio`, ggf. gekappt durch Modellkapazität). Vor dem ersten Provideraufruf eines Turns und zwischen Tool-Schleifen wird auf das Budget getrimmt; ein Request, der die Modellkapazität trotz Trimmen überschreitet, scheitert vor dem Dispatch. Nach einem Kontextüberlauf kann reaktiv auf ~2/3 der geschätzten Größe getrimmt und neu versucht werden; auch das hält ganze Turns.
- **Sichtbare Kürzung:** Wird ein Turn wegen Tokenbudget oder Turn-Limit verworfen, wird ein **Breadcrumb** vor dem ersten verbleibenden Turn eingefügt (das Modell weiß, dass früherer Kontext fehlt) und ein `HistoryTrimmed`-Ereignis mit Anzahl verworfener Nachrichten, verbleibender Turns und Grund (Budget oder Turn-Limit) über Client-Transport und Observer emittiert. Kürzung ist nicht still.
- **Summary-Compaction:** Optional kann älterer Verlauf statt reinem Verwerfen zusammengefasst werden. Die Zusammenfassung ist token-begrenzt, abbrechbar und metered (Kosten/Usage werden attribuiert) und zählt als Trim; das Ergebnis tritt an die Stelle des Breadcrumbs. Schlägt die Zusammenfassung fehl, fällt der Pfad auf sichtbares Whole-Turn-Trimmen zurück.
- **`keep_tool_context_turns` (Standard 2):** Ältere Tool-Ausgaben werden **nur im Provider-Request** durch kompakte Platzhalter/Zusammenfassungen kollabiert; das gespeicherte Transkript bleibt vollständig erhalten und durchsuchbar. Die Kollabierung ist sichtbar und verliert keine Tool-Aufruf-/Ergebnis-Zuordnung.
- **Memory-Flush vor Compaction:** Vor jeder Summary-Compaction läuft der Memory-Flush (Abschnitt 7.5); sein Fehlschlag blockiert die Compaction nicht, wird aber protokolliert.
- **Frozen Core:** Der kuratierte Memory-Kern bleibt als Frozen Snapshot im Systemprompt; eine Compaction/neue Session lädt den aktualisierten Kern.

## 8. Skill-Architektur

### 8.1 Format und Quellen

- Skills folgen der **AgentSkills**-Spezifikation: Verzeichnis mit `SKILL.md` (YAML-Frontmatter + Markdown-Body) sowie optional `references/`, `templates/`, `scripts/`, `assets/`.
- Frontmatter: `name` (eindeutiger Slug, 1–63 Zeichen, Kleinbuchstaben/Ziffern/Bindestriche), `description` (kurz, Ziel ~160 Zeichen, max. 1.024 Bytes). `SKILL.md`-Größe standardmäßig max. 40.000 Bytes, Support-Datei max. 256 KiB.
- Erlaubte Herkunftsorte mit Präzedenz: Workspace-/Projekt-Skills → persönliche/verwaltete Skills → gelernte Workshop-Skills → gebündelte Skills → Extra-Verzeichnisse. Ein Agent kann per Allowlist eingeschränkt werden.
- Projektlokale Skills werden nicht automatisch aus beliebigen Repositories geladen; das Projekt muss vertrauenswürdig sein.
- Third-Party-Skills gelten als untrusted; Installation und Änderung laufen durch einen Sicherheits-Scanner.

### 8.2 Progressive Disclosure

| Stufe | Aufruf | Inhalt |
|---|---|---|
| 0 | `skills_list` / `skills_search` | Name, Kurzbeschreibung, Ort; nur Index im Prompt |
| 1 | `skills_read(name)` | vollständige `SKILL.md` |
| 2 | `skills_read(name, path)` | einzelne Referenzdatei (`references/...`) |

Nur der Index ist dauerhaft im Systemprompt; volle Inhalte werden bei Bedarf geladen. Der Index unterliegt einem Zeichenbudget; bei Überschreitung werden zuerst Beschreibungen gekürzt, dann Skills ausgelassen.

### 8.3 Lernschleife und Schreibregeln

Manuelle Formulare, Chat-Dialoge und Lernjobs nutzen denselben `skill_manage`-Adapter. Entwurf mit Eigentümer, Ziel, Basisrevision und Inhalts-Hash speichern. Bei Neuanlage muss das Ziel weiterhin frei sein. Komplettes Bundle vor Freigabe prüfen. Freigabe an den konkreten Diff binden. Unter kurzer Schreibsperre Berechtigung, Abbruch, Sperre und Basis erneut prüfen, Preimage sichern und neue Revision atomar veröffentlichen. Bei Konflikt Entwurf erhalten, aktuelle Differenz zeigen und erneute Bestätigung verlangen. Nach Absturz anhand der veröffentlichten Revision Index neu bilden. Laufende Aufrufe behalten die geladene Version, neue Aufrufe sehen die neue Version. `delete` bedeutet Archivieren.


- **Lernauslöser:** komplexe Aufgabe (Richtwert 5+ Tool-Aufrufe), Sackgasse mit gefundenem Ausweg, Nutzerkorrektur, neuartiger Workflow.
- **`/learn`:** erzeugt oder aktualisiert einen Skill aus Gespräch, Pfad, URL oder Notizen. Große Quellen werden zu einem Knowledge-Base-Skill mit schlanker `SKILL.md` und thematischen Dateien unter `references/`. Wiederholtes `/learn` erweitert bestehende Skills statt Duplikate anzulegen.
- **`skill_manage`-Aktionen:** `create`, `patch` (bevorzugt), `edit`, `delete`/`archive`, `write_file`, `remove_file`, `draft`, `restore`, `view`.
- **Schreibregeln:** Namen und Pfade validieren; keine absoluten Pfade, kein Path Traversal, keine Symlinks; kritische Sicherheitsbefunde (z. B. Secrets) blockieren; Support-Dateien nur in erlaubten Unterverzeichnissen.
- **Skript-Ausführung:** Skill-Skripte (`scripts/...`) sind reviewbare Dateien mit deklariertem Zweck und laufen unter dem Risk-Profil und der Sandbox des aufrufenden Agenten; die Ausführungsumgebung erhält keine Secrets. Inline-Interpreter-Code ist wie in der Shell-Policy blockiert.
- **Inhaltsregeln:** Lektionen statt Logs; keine Incident-Erzählungen, PR-/Issue-Nummern, Daten oder Chat-Zitate; Regeln, die immer gelten, gehören in `SKILL.md`, selten benötigte Details in `references/`. Inhalte aus bereits geladenen `AGENTS.md` oder Tool-Schemata nicht wiederholen.
- **Linter (advisory):** warnt bei `incident-log-shape`, `references-sprawl` (>60 Referenzdateien) und `oversized-body` (~24k Zeichen); blockiert nicht.
- **Limits:** `SKILL.md` überschreitet bei >12 KB und einen Tag ohne Änderung einen „Skill Diet“: Details werden nach `references/` verschoben und von einem zweiten Modellaufruf auf Regelverlust geprüft.

### 8.4 Idle-Dreaming-Session-Review und Approval

- Die frühere Background-Review-Funktion ist die **Session-Review-Unit des Idle Dreaming** (Details in Abschnitt 9.1). Sie prüft inkrementell nur den noch nicht reviewten Abschnitt der aktuellen bzw. jüngsten Session; der Cursor wird erst nach erfolgreicher Prüfung fortgeschrieben.
- Sie läuft nur bei echtem Leerlauf, nie innerhalb eines Nutzer-Turns oder parallel zu wartender Nutzerarbeit; Antworten warten nie darauf.
- Ausgeschlossen sind fehlgeschlagene Provider-/Prompt-Turns sowie Cron-, Heartbeat-, Hook-, Subagenten-, Memory- und Inkognito-Sessions.
- Standardmodell ist `Utility`; ist es nicht verfügbar, wird die Unit ohne Eskalation auf `Primary` übersprungen. Der Review hat nur Zugriff auf Skill- und Memory-Lernwerkzeuge (keine Shell, keine Dateischreibzugriffe, keine Nachrichten), ändert höchstens eine Sache pro Unit und erscheint nicht im Transkript.
- **Modi:** `auto` (Änderungen sofort, Undo möglich), `propose` (speichert Drafts; keine automatische Bereinigung), `off` (aus). Draft-Limit: 50 pro Agent.
- **Approval:** `skills.write_approval` und `memory.write_approval` stagen Schreibzugriffe aus Vorder- und Hintergrundläufen; gestagte Änderungen überleben Neustarts.
- **Undo:** Änderung per Undo-Befehl zurücknehmen; pro Skill werden die letzten 10 Versionen, pro Agent 500 Historieneinträge gehalten. Bei Rate-Limits pausiert das Idle Dreaming 15 Minuten, bei Wiederholung bis zu einer Stunde.
- Channel-Benachrichtigungen über gelernte Änderungen sind standardmäßig aus.

### 8.5 Curator

Der Curator ist ein Hintergrund-Wartungslauf für **agent-erstellte oder ausdrücklich adoptierte Skills**. Handgeschriebene, gebündelte, Hub-/Third-Party- und projektlokale Skills werden nicht autonom verändert.

**Auslösung:** Nutzungstelemetrie wird laufend und leichtgewichtig fortgeschrieben. Die eigentlichen Wartungsläufe (Zustandsübergänge, optionale LLM-Konsolidierung, Skill Diet, Cleanup, Session-Backfill) sind Teil des **Night Dreaming** und laufen nur in dessen Nachtfenster, wenn sie fällig sind (Intervall standardmäßig 7 Tage). Der erste Lauf wird um ein volles Intervall verzögert. Kein Curator-Lauf im Idle Dreaming und keiner während aktiver Nutzerarbeit; bei Unterbrechung wird gecheckpointet und in der nächsten Nacht fortgesetzt.

**Telemetrie pro Skill:** `use_count`, `view_count`, `patch_count`, `last_used_at`, `last_viewed_at`, `last_patched_at`, `created_at`, `created_by`, `state`, `pinned`, `locked`, `archived_at`.

**Lifecycle (Standardwerte):**
- `Aktiv → Veraltet` nach 14 Tagen ohne Nutzung
- `Veraltet → Archiviert/Stillgelegt` nach 30 Tagen ohne Nutzung
- Nie genutzte Skills erhalten eine Schonfrist bis zum Alter von 14 Tagen.
- Gepinnte Skills und Skills, auf die ein Cron-Job verweist, werden nie automatisch stillgelegt.
- **Kein automatisches Hartlöschen:** Archivierung verschiebt vollständig in `.archive/` und ist wiederherstellbar; TTL-Purge ist explizit opt-in.
- **Ordner-Metadaten:** `pinned` schützt vor automatischer Stilllegung/Löschung; `locked` verbietet dem Agenten jede Änderung (auch im Hintergrund), lässt Lesen/Ausführen aber zu. Der Betreiber kann beides aufheben.

**LLM-Konsolidierung (opt-in, Standard aus):**
- Läuft mit `Utility`-Modell, liest Kandidaten nur lesend und darf patchen, zu Umbrella-Skills zusammenführen oder archivieren.
- Support-Dateien werden als Paket behandelt: entweder eigenständig erhalten, mit migrieren oder das ganze Paket unverändert archivieren.
- Vor jeder in-place-Änderung wird ein vollständiger Snapshot der Skill-Bibliothek angelegt; Rollback ist selbst wieder rückrollbar.
- Jede Mutation wird in einem append-only Ledger mit Akteur, Aktion, Evidenz und Vorher/Nachher-Hashes protokolliert; Einzel-Rollback stellt exakt die betroffenen Dateien wieder her und schlägt bei fehlender Sicherung fehl (fail closed).

## 9. Dreaming-Architektur

**Referenz:** Night Dreaming folgt der letzten dokumentierten OpenClaw-Spezifikation (`v2026.12.15`). In neueren OpenClaw-Builds wurde Dreaming aus Memory Core zurückgebaut; BloodClaw führt das Konzept eigenständig weiter und ergänzt ein token-sparendes **Idle Dreaming** im Leerlauf.

Dreaming ist zweistufig:

| Stufe | Wann | Umfang | Modell | Dauerhafte Wirkung |
|---|---|---|---|---|
| **Idle Dreaming** | Echter Leerlauf (keine Nutzerarbeit, keine wartende Queue, keine Freigabe) | Genau **eine** kleine Mikroarbeit pro Lauf | `Utility`, Thinking `Off` | Kleine, versionierte, undo-fähige Mikroänderungen; kein Deep-Sweep |
| **Night Dreaming (großes Dreaming)** | Nachts (Standard 03:00 Uhr) | Großer, gechunkter und gecheckpointeter Sweep | Konfiguriertes Dreaming-Modell | Light/REM/Deep, Deep-Promotion in `MEMORY.md`, fällige Curator-Läufe, Skill Diet, Session-Backfill, `DREAMS.md` |

### 9.1 Idle Dreaming

**Zweck:** Lernen und Pflege in kleinen Dosen, ohne auf die Nacht zu warten und ohne Nutzerinteraktion zu verzögern.

**Leerlauf-Erkennung (alle Bedingungen müssen erfüllt sein):**
- Kein aktiver Nutzer-Turn, keine Nutzernachricht in der Queue, keine wartende Freigabe und kein laufender Job mit höherer Priorität (Cron, Heartbeat, Standing Intent, Night Dreaming, Curator).
- **Session-Review-Unit:** mindestens 10 Modellaufrufe seit dem letzten Review-Cursor und mindestens 30 s Leerlauf.
- **Mikropflege-Unit (Memory/Skill):** mindestens 60 s Leerlauf und abgelaufener Cooldown seit der letzten Idle-Unit (Standard 5 Minuten).
- Kein aktives Night-Dreaming-Fenster.

**Mikroarbeiten (Units) — genau eine pro Lauf:**

| Unit | Eingabe | Erlaubte Aktion | Ausschluss |
|---|---|---|---|
| **Session-Review** | Nur das noch nicht reviewte Delta der aktuellen bzw. jüngsten interaktiven Session seit `last_reviewed_seq`, gekürzt auf das Zeichenbudget | Lernbares erkennen; höchstens ein kleiner Memory-Schreibvorgang (Tagesnotiz, oder bei klarer Eigentümeraussage und Budget ein kleiner Core-Patch) oder ein kleiner Skill-Patch/Draft über die Lernwerkzeuge | Keine Shell, keine Dateischreibzugriffe, keine Nachrichten, kein Netzwerk; Cursor erst nach erfolgreichem Commit fortschreiben |
| **Memory-Mikropflege** | Eine Tagesnotiz oder ein Core-Eintrag, günstig per Regel/Lint ausgewählt | Höchstens ein kleiner Patch: Dublette zusammenführen, Trigger-Begriffe ergänzen, kaputte Quelle/Link reparieren, Formulierung verdichten; Preimage und Budgetprüfung | Kein vollständiges Neuschreiben, kein Löschen ohne Evidenz, keine Konsolidierung über mehrere Dateien |
| **Skill-Mikropflege** | Ein kürzlich genutzter/erstellter, nicht gesperrter Skill | Höchstens ein kleiner `skill_manage`-Patch (Tippfehler, Klarheit, kaputter Verweis, kleine Referenzauslagerung innerhalb der Grenzen) | Keine Konsolidierung, kein Skill Diet, keine Archivierung, kein Delete, keine Änderung an `locked`-Skills, kein Eingriff in handgeschriebene/gebündelte/Third-Party-/projektlokale Skills |

**Token- und Zeitsparsamkeit:**
- Vor jeder Unit entscheidet ein deterministischer, modellfreier Check (offene Review-Deltas, Lint-/Größenbefunde, Nutzungstelemetrie), ob Arbeit existiert. Ohne Arbeit oder bei erschöpftem Budget erfolgt **kein Modellaufruf**; Cooldown-Zähler laufen weiter.
- Standardbudget pro Unit: maximal 1–2 `Utility`-Aufrufe, ca. 4.000 Eingabe- und 800 Ausgabe-Tokens, 30 s weiches / 60 s hartes Zeitlimit. Ist `Utility` nicht konfiguriert oder verfügbar, wird die Unit übersprungen; keine Eskalation auf `Primary`.
- Thinking Mode ist für Idle Units `Off`; `Uncensored` wird nie verwendet.
- Tagesbudget (Startwerte: 50.000 Tokens und 60 Units/Tag) und Stundenlimit (Startwert: 10 Units/h) werden in SQLite geführt; bei Erschöpfung pausiert Idle Dreaming bis zum nächsten Fenster.
- Rate-Limits/Providerfehler pausieren Idle Dreaming 15 Minuten, bei Wiederholung gestaffelt bis zu einer Stunde.

**Unterbrechbarkeit und Preemption:**
- Das Gateway setzt bei jeder Nutzeraktivität (eingehende Nachricht, TUI-Eingabe, Sprachbefehl, Freigabe, neuer Queue-Eintrag) ein monotones **Preemption-Signal** (Epoch). Der Idle Worker prüft es vor jeder Unit, vor jedem Modell- oder Werkzeugaufruf und vor dem Commit.
- Laufende Modellaufrufe werden über Cooperative-Cancel abgebrochen, sofern der Provider-Adapter Abbruch unterstützt. Ist ein Aufruf nicht abbrechbar, wird sein Ergebnis am Commit-Gate verworfen.
- **Atomarer Commit:** Jede Unit arbeitet in einem Staging-Buffer. Änderungen werden nur commitet, wenn die Epoch unverändert ist und kein Nutzer-Turn läuft; andernfalls wird alles verworfen (oder als kleiner Draft gespeichert) und der Cursor bleibt unverändert.
- **Keine langen Sperren:** Lesesperren werden nie über Modellaufrufe gehalten; Schreibzugriffe erfolgen kurz und optimistisch am Commit. Sperrt ein anderer Schreiber, wird die Unit ausgelassen.
- **Checkpoints:** Cursor, Cooldown, Budgetzähler und Unit-Status liegen in SQLite und überleben Neustarts. Ein Absturz verwirft nur die uncommittete Unit; idempotente Unit-IDs verhindern Doppelanwendung.
- Idle Dreaming nutzt eine eigene, niederpriore Ausführungslane und konkurriert nicht um Provider-Slots, die ein Nutzer-Turn benötigt.

**Sicherheit und Herkunft:**
- Es gelten dieselben Provenance-Regeln: `untrusted` und `system` werden nie in den Curated Core befördert. Inhalte aus Turns, die Fremd-/Netzwerkdaten verarbeitet haben, sind `untrusted`.
- Approvals (`memory.write_approval`, `skills.write_approval`) gelten unverändert; im Modus `propose` entstehen Drafts.
- Jede Mikroänderung besitzt Version, Evidenz und Undo-Pfad; `locked`-Skills und Dateirechte werden respektiert.
- Ausgeschlossene Sessions: Cron, Heartbeat, Hook, Subagent, Memory-Session, Inkognito und fehlgeschlagene Provider-/Prompt-Turns.

### 9.2 Night Dreaming (großes Dreaming)

Night Dreaming ist der große, nachts geplante Sweep. Er läuft gechunkt und gecheckpointet, im Hintergrund mit Parallelitätslimit, und bricht bei Nutzerarbeit ebenfalls sofort ab (gleiches Preemption-Signal). Die nächste Nacht setzt an der letzten Checkpoint-Position fort. Neben den Phasen führt Night Dreaming fällige Curator-Läufe (Konsolidierung, Skill Diet, Cleanup) aus und verarbeitet Sessions, die Idle Dreaming nicht bearbeitet hat (**Session-Backfill**).

**Phasen pro Sweep:**

| Phase | Zweck | Dauerhafte Änderung |
|---|---|---|
| **Light** | Jüngstes Kurzzeitmaterial aus Recall-State, täglichen Notizen und Transkripten sortieren, deduplizieren und als Kandidaten stagen; Verstärkungssignale erfassen | Nein; optional `## Light Sleep`-Block |
| **REM** | Themen und wiederkehrende Ideen reflektieren, Themenzusammenfassungen und REM-Verstärkungssignale erzeugen | Nein; optional `## REM Sleep`-Block |
| **Deep** | Kandidaten gewichtet ranken, Schwellen prüfen, gegen aktuelles `MEMORY.md` abgleichen und promoten | Ja, nur `MEMORY.md` |

### 9.3 Ranking-Signale und Gates

| Signal | Gewicht | Bedeutung |
|---|---:|---|
| Relevanz | 0,30 | durchschnittliche Abrufqualität |
| Frequenz | 0,24 | Anzahl gesammelter Kurzzeitsignale |
| Query-Diversität | 0,15 | verschiedene interaktive Recall-Anfragen |
| Aktualität | 0,15 | zeitlich abklingende Frische |
| Konsolidierung | 0,10 | Wiederkehr über mehrere Tage |
| Konzeptreichtum | 0,06 | Dichte der Konzept-Tags |

Light-/REM-Treffer ergänzen einen kleinen, zeitlich abklingenden Bonus.

**Deep-Gates:**
- `minScore`, `minRecallCount` und `minUniqueQueries` müssen alle erfüllt sein.
- Kandidaten mit Herkunft `untrusted` oder `system` werden vor dem Konsolidierungs-Prompt entfernt.
- Kandidaten werden vor dem Schreiben aus Live-Tagesdateien rehydriert; gelöschte/veraltete Snippets werden übersprungen.
- Nur interaktive Sessions werden für Transkript-Ingestion berücksichtigt; Cron, Heartbeat, Subagenten und unbekannte Sessions bleiben draußen. Bereits als Erinnerung markierter Kontext wird entfernt, damit er nicht erneut gelernt wird.
- Ein toolfreier Completion-Lauf entscheidet über Hinzufügen, Zusammenführen oder Ersetzen gegen das aktuelle `MEMORY.md`.
- Jede Änderung muss bestehende Einträge innerhalb der Verlustgrenze erhalten (Standard: max. 25 % der vorherigen Einträge), Quellenangaben (`Source: pfad#Lx-Ly`) für jeden promoteten Kandidaten enthalten, im Bootstrap-Budget bleiben und ein strukturiertes Ergebnis liefern.
- Das vorherige `MEMORY.md` wird vor der Änderung in SQLite gesichert (Preimage). Schlägt Modell oder Validierung fehl, greift ein append-only-Fallback; der Fehler wird als degradiert protokolliert.

### 9.4 Dream Diary und Journal

- `DREAMS.md` enthält pro Night-Dreaming-Sweep einen kurzen narrativen Eintrag aus Light-, REM- und erfolgreichen Deep-Ergebnissen, auch wenn nichts promotet wurde.
- Das Diary dient der menschlichen Einsicht in die Dreams-Ansicht und ist **keine Promotionsquelle**. Reports unter `memory/dreaming/<phase>/YYYY-MM-DD.md` werden nicht in den Suchindex aufgenommen.
- Fehlende Modellausgaben erzeugen einen lokalen Fallback-Eintrag mit sichtbarer Kennzeichnung; fehlerhafte UTF-8-Dateien werden nicht verändert.

### 9.5 Planung und Steuerung

- **Night Dreaming:** Standardfrequenz täglich 03:00 Uhr in konfigurierter IANA-Zeitzone (`0 3 * * *`), ein deduplizierter verwalteter Job pro Installation; läuft mit Hintergrundpriorität, Parallelitätslimit, Chunking und Checkpoints und blockiert keine Dialoge. Die Planung persistiert eine **lokale Nacht-ID** und geht mit Sommer-/Winterzeit korrekt um: nicht existierende Frühjahrszeiten werden übersprungen, doppelte Herbststunden teilen sich eine Nacht und ein Budget, verpasste Fenster werden nicht außerhalb des Fensters nachgeholt.
- **Idle Dreaming:** ereignis- und leerlaufgetrieben statt starr geplant; der Idle Worker wird nur aktiviert, wenn alle Leerlaufbedingungen erfüllt sind. Night Dreaming verdrängt Idle Dreaming.
- Steuerung: `/dreaming status` zeigt beide Stufen; `/dreaming on|off` schaltet Night Dreaming, `/dreaming idle on|off` schaltet Idle Dreaming (nur Eigentümer/Admin). CLI/TUI bieten Vorschau, `promote --apply`, Erklärungen, Idle-Status (letzte Unit, Budget, nächster Cooldown) und Rollback.
- Alle Schreibvorgänge respektieren Dateirechte; fehlende Ausgabeverzeichnisse werden mit restriktiven Rechten (`0700`) angelegt.

### 9.6 Evidenz- und Lernjob-Pipeline

Dreaming und Skill-Lernen arbeiten nicht auf Modellbehauptungen, sondern auf einer persistenten, redigierten Evidenz- und Job-Pipeline:

**Evidenz (Evidence):**
- Abgeschlossene, autorisierte Aufgaben emittieren begrenzte typisierte Evidenz (als Ereignis/Tabelle, nicht als Memory): `schema_version`, `scope`, `execution_id`, `session_id`, `outcome` (`verified_success`, `unverified`, `failure`, `correction`), `tool_refs`, `skill_refs`, `memory_refs`, redigierte `summary`, `evidence_hash`, `learner_generated`.
- **Verifikation aus tatsächlicher Evidenz:** Der Outcome wird aus Tool-/Ergebnis-Evidenz abgeleitet (z. B. erfolgreiche Verifikationsschritte), nicht aus Modelltext. Fehlt belastbare Evidenz, gilt `unverified`.
- **Redaktion vor Persistenz und Inferenz:** Secrets/PII werden vor dem Speichern und vor jedem Lernaufruf entfernt. **Deduplizierung** über Scope/Execution-ID und Evidenz-Hash. **Learner-generierte Evidenz** wird als Input für weitere Lernläufe ausgeschlossen (kein rekurrentes Lernen).
- Evidenz, Session-Cursor und zugehörige Jobs werden atomar fortgeschrieben; ein `forget` invalidiert Evidenz und offene Jobs zu den betroffenen Quellen.

**Lernjobs (Learning Jobs):**
- Persistente State-Machine in SQLite: `pending`, `running`, `deferred`, `succeeded`, `failed`, `cancelled`; jede Zeile trägt Besitzer/Scope, Lease mit Ablauf, Cursor, Fehlercode und Zeitstempel. Leases werden herzschlagbasiert erneuert; abgelaufene Leases werden nur übernommen, wenn der Besitzer nachweislich weg ist (Abschnitt 10).
- **Budget:** Vor jedem Modellaufruf eines Lernjobs wird Budget **atomar reserviert** und nach der Antwort anhand der tatsächlichen Usage abgeglichen (Reserve → Reconcile). Abgebrochene oder unbekannte Aufrufe werden konservativ belastet; das Budget ist eine Sicht auf das kanonische Usage-Ledger.
- **Mutationen:** Änderungen an Memory/Skills laufen ausschließlich über typisierte Adapter mit allowlisteten Operationen, striktem Schema, erwarteter Revision (Optimistic Concurrency) und **erneuter Autorisierungs- und Abbruchprüfung am Commit**. Ein Konflikt-/Policy-/Preemption-Fehler verwirft die Mutation, ohne Cursor fortzuschreiben.
- **NOOP ist Erfolg:** Hat ein Job nichts zu ändern, endet er erfolgreich ohne Mutation. Es gibt kein rekursives Lernen (Lernjobs erzeugen keine neue lernbare Evidenz).
- Die Pipeline ist deterministisch testbar: Zeit, Lease/Heartbeat, Budget und Provider-Antworten sind injizierbar; Crash-/Recovery-Fälle werden gegen echte SQLite-Datenbanken getestet.

## 10. Hintergrundarbeit und Lebenszyklus

Cron-Jobs, SOP-Läufe, Delegationen, Subagenten und Goals teilen Ausführungsmechanik, aber **jede Arbeitsart hat genau einen kanonischen Lebenszyklus-Owner und einen persistenten Store**. Ein Ergebnisartefakt oder eine Task-Zeile ist nicht dasselbe wie fortsetzbare Ausführung: Persistente Metadaten machen unterbrochene Arbeit sichtbar und erlauben kontrollierte Recovery, ersetzen aber keinen verlorenen Prozesszustand.

| Arbeitsart | Kanonischer Owner | Persistenter Store | Lebenszyklus |
|---|---|---|---|
| **Cron-Job** | Cron-Scheduler + Store | SQLite (`cron/jobs.db`) | fällig → geclaimt → laufend → Ergebnis/Reschedule/Terminal |
| **SOP-Lauf** | SOP-Engine + Run-Store | SQLite (`sop/runs.db`), verpflichtend bei aktiver SOP-Runtime | initialisiert → laufend/ wartend/approval → Checkpoint → terminal |
| **Delegation (Hintergrund)** | Background Task Control Plane | SQLite-Task-Row + Ergebnisartefakt im Workspace | pending → running → terminal/lost/timed_out/cancelled |
| **Subagent** | Background Task Control Plane | Persistente SQLite-Task-Row vor Start | synchron oder als Kindtask; Tiefe begrenzt |
| **Goal** | Goal-Mode-Controller im Control Plane | Task-Row + Ziel-Extension-State | aktiv/pausiert/wartend → abgeschlossen/abgebrochen |

### 10.1 Allgemeine Lifecycle-Regeln

- **Besitz und Identität:** Jede Arbeit trägt Besitzer-Agent/Benutzer, Principal, Route/Kanal, Parent-Bezug, Tiefe und Erstellungszeit. Sie läuft unter dem effektiven Risikoprofil des Besitzers, nie unter einer „ambienten“ Daemon-Identität.
- **Persistente Übergänge:** Statusübergänge sind atomar und für terminale Zustände **Compare-and-Set**: Abschluss, Fehler, Abbruch und Recovery können einander nicht überschreiben; der erste terminale Gewinner bleibt.
- **Cancellation:** Jede Arbeit hat einen Abbruchpfad (Control-Plane-Token/Task-ID). Abbruch verhindert neue Arbeit, signalisiert laufende Aufgaben und wartet innerhalb einer Shutdown-Grace; ein bereits ausgelöster externer Seiteneffekt kann nicht zugesichert rückgängig gemacht werden.
- **Recovery:** Beim Start werden unfertige Aufgaben geprüft. Eine laufende Zeile wird nur dann als `lost`/`timed_out` behandelt, wenn der recorded Besitzer nachweislich nicht mehr existiert (PID/Boot-Identität) oder ein Heartbeat nachweislich ausgeblieben ist; unklare Besitzverhältnisse (z. B. Zugriff verweigert) bleiben unangetastet (fail closed). Recovery dupliziert keine Seiteneffekte und liefert Ergebnisse idempotent aus.
- **Heartbeats:** Fortschritt/Heartbeat zeigen nur, dass der Besitzerprozess lebt und schreibt, nicht dass ein Tool-Aufruf nicht hängt; Letzteres begrenzen Tool-/Agent-Timeouts.
- **Sicherheit:** Unbeaufsichtigte Arbeit ist fail closed (Abschnitt 3.3); Kindarbeit kann Rechte, Memory-Allowlist, Provider-Allowlist und Budgets nur verengen. Kindaktionen werden dem Parent-Budget zugerechnet.

### 10.2 Cron und geplante Jobs

- Deklarative Config-Jobs und zur Laufzeit erzeugte Jobs liegen in einem SQLite-Store; jeder Job trägt `agent_alias`/Besitzer. Der Scheduler pollt fällige, aktivierte, ungeclaimte Zeilen, begrenzt Parallelität über `max_concurrent`, claimt nur bis zur freien Kapazität und verhindert so Doppelausführung.
- **Catch-up:** Ist Catch-up aktiviert, werden überfällige Jobs nachgeholt; sonst wird ein überfälliger One-Shot als übersprungen deaktiviert, ein wiederkehrender Job auf den nächsten zukünftigen Termin vorgeschoben. **Jitter** verteilt Lastspitzen. Ein erfolgreicher One-Shot wird je nach Auto-Delete gelöscht oder deaktiviert.
- **Stale Claims:** Stirbt der Prozess vor Freigabe eines Claims, räumt der nächste Start den Lock. Laufende Jobs werden bei Scheduler-Shutdown nicht neu gestartet; die Grace-Time entscheidet über Abwarten oder Abbruch.
- **Selbstplanung:** Geplante Agentenjobs dürfen sich nicht selbst neu planen (kein `schedule`/`cron_*`-Selbstaufruf), sofern der Betreiber das nicht ausdrücklich erlaubt. Cron-Läufe sind unbeaufsichtigt und lehnen approval-pflichtige Tools ab.
- Status, letzter Lauf, nächster Termin, Fehler und übersprungene Läufe sind in TUI/Status sichtbar und strukturiert protokolliert.

#### Regelmäßige Prüfungen und Ereignisse

Ein Nutzer-Heartbeat ist ein wiederkehrender Cron-Job, getrennt vom Lease-Heartbeat eines Workers. Der Cron-Store besitzt Zeitplan, IANA-Zeitzone, aktive Zeitfenster, Zielroute, Cooldown, Prüfstand und letzten gemeldeten Befund. `HEARTBEAT.md` liefert optionale Prüfinhalte und erzeugt weder Jobs noch Rechte. Ohne Aufgabe kein Modellaufruf. Typisierte Prüfungen dürfen vollständig ohne LLM laufen. Leere und unveränderte Ergebnisse bleiben still. Fehler im Verlauf sichtbar halten. Geänderte Befunde und Entwarnungen je Ziel deduplizieren, innerhalb von Ruhezeiten zurückstellen und vor Versand erneut auf Aktualität prüfen. Ergebnisse und Zustellung getrennt verbuchen. Ein Zustellfehler startet die fachliche Arbeit nicht neu.

Externe SOP-Trigger sind pro Quelle deaktiviert, bis Authentifizierung, erlaubte Ereignisse, Schema, Größenlimit, Rate und Ziel-SOP definiert sind. Signatur nach Anbieterprotokoll, Aktualität und Replay-Schutz vor Annahme prüfen. Nur die konfigurierte Bindung bestimmt Agent, Workflow und Antwortziel. Ereigniskennung und Auftrag atomar speichern. Wiederholte Zustellung liefert denselben Annahmestatus. Keine freie Ausführung aus Payloads. Interne Beobachter erhalten redigierte, versionierte Ereignisse in isolierten Workern. Keine Rekursion, Policy-Änderung oder Blockade des Gateway-Loops durch Beobachter.

### 10.3 SOP-Engine

- **Definitionen:** SOPs liegen unter einem konfigurierten `sops`-Verzeichnis als `<name>/SOP.toml` plus optional `SOP.md`. Runtime-SOP-Ausführung ist standardmäßig deaktiviert, bis der Betreiber ein Verzeichnis konfiguriert. Offline-Werkzeuge validieren, zeigen, visualisieren und verwalten Definitionen, ohne sie auszuführen.
- **Trigger:** Ein Lauf startet durch authentifizierte Ereignis-Fan-ins (Webhook, Dateisystem, Queue/Nachricht), durch den periodischen SOP-Wartungstakt (Cron-Trigger) oder durch das Agentenwerkzeug `sop_execute`. Trigger-Typen ohne verdrahtete Quelle werden validiert, aber nicht ausgeführt.
- **Schrittausführung:** Schritte/Entscheidungen sind deklarativ (Bedingungen, Verzweigung, Fan-in/Fan-out). Fortschritt läuft über explizite Werkzeuge (`sop_status`, `sop_approve`, `sop_advance`); jede Änderung ist revisionsgeprüft und autorisiert.
- **Persistenz:** Vor Annahme eines SOP-Laufs muss der SQLite-Run-Store bereit sein. Status, Kontrollpunkte, Entscheidungen und Claims werden transaktional fortgeschrieben. Bei Ausfall keine weitere Ausführung.
- **Approvals und Checkpoints:** Wartezustand und ursprüngliche Frist bleiben über Neustarts erhalten. Fristablauf führt zur Ablehnung. Keine automatische Genehmigung oder Fristverlängerung. Headless-Läufe lehnen freigabepflichtige Schritte sofort ab.
- SOP-Ereignisse verbleiben im Run-Store. Diagnosen erzeugen keine Memory-Einträge.

### 10.4 Delegation und Subagenten

- **`spawn_subagent`:** Führt denselben Agenten unter eigener Identität für eine fokussierte Teilaufgabe aus; synchron, das Eltern-Tool blockiert bis zum Ergebnis. Das Kind läuft mit einem frischen Tool-Registry, **Tiefenlimit 1** (ein Subagent darf keinen Subagenten spawnen) und erbt effektive Identität, Policy, Memory-Allowlist, Provider-Allowlist und Tool-Registry des Parents. Overrides dürfen nur verengen. Nur die finale Assistentenantwort kehrt als Tool-Ergebnis zum Parent zurück; Zwischenschritte/Tool-Calls erscheinen in Logs unter dem Kind-Span, nicht in der Parent-History.
- **`delegate`:** Übergibt an einen anderen konfigurierten Agenten (Alias). Standard ist **verboten** (`delegation_policy = forbidden`); erlaubt nur bei expliziter Policy und erreichbarem Ziel (gleiches Profil oder expliziter Eintrag). Explizite Ziele wählen `bounded` (Tool-Obergrenze des Aufrufers gilt weiter) oder `independent` (eigenes Profil, eigener Approval-Manager ohne geerbte Session-Grants). Auch bei `independent` bleiben die Grenzen des Aufrufers bindend. Die Freigaberoute des Zielprofils ist nur für beaufsichtigte Aktionen nutzbar.
- **Hintergrund-Delegation:** Startet nur, wenn das Control Plane geöffnet, der Besitzer-Alias aufgelöst und eine Task-Zeile registriert wurde. Die Task-Zeile ist die einzige Lebenszyklus-Autorität; das Ergebnisartefakt wird atomar (Bytes + SHA-256) geschrieben und die Zeile verweist darauf, statt den Inhalt zu duplizieren. Vor der Veröffentlichung wird eine terminale Settle-Intent gespeichert; eine einzelne SQLite-Transaktion vergleicht die noch nicht terminale, besitzerpassende Zeile und setzt Status/Payload. Konkurrierende Cancellation/andere terminale Gewinner bleiben erhalten.
- **Supervision und Recovery:** Ein Supervisor beobachtet den konkreten Worker; stirbt er, wird nur diese Task und nur bei nachweislich fehlendem Besitzer recoveriert. Ein lebender Worker wird nie zurückgeholt. Startup-/periodische Recovery prüft Settle-Intents vor gewöhnlicher Lost-Reconciliation, validiert Artefakt-Bytes gegen den Digest und löst fehlende/korrupte Artefakte konservativ als `failed` auf. Lesen/Abbruch sind auf den Ersteller und die überlieferte Aufruferkette beschränkt.
- **Memory/Provider:** Kind-Sessions sind isoliert (`subagent-<id>` bzw. `cron-<id>`). Memory-Schreibzugriffe des Kindes laufen unter der Identität des Parents; Cron-Kinder deaktivieren `memory.auto_save` (opt-in Schreibzugriffe bleiben möglich). Provider-Fallbacks und Model-Routing des Kindes bleiben innerhalb der Provider-Allowlist des Parents. Autoritätsnahe MCP-Server werden an Delegationsgrenzen nicht vererbt.
- **Taint:** Kindinhalte aus fremden Quellen bleiben `untrusted`; ein Kind kann durch Delegation keine Rechte, Tools oder Budgets erweitern und keine Freigaben für den Parent erteilen.

### 10.5 Goal Mode

- Ein Goal verwandelt eine Interaktion in autonome Arbeit gegen ein Nutzerziel, die die auslösende Nachricht überleben, auf Eingaben/Abhängigkeiten warten und nach Neustart wiederaufgenommen werden kann.
- **Verankerung im Control Plane:** Lifecycle, Besitzer, Route, Principal, Parent-Bezug und Recovery-Eligibility liegen in derselben persistenten Task-Zeile wie andere Hintergrundarbeit; zielspezifischer Zustand erweitert die Zeile, dupliziert aber keine Lifecycle-/Identitäts-/Terminal-Fakten. Pause, Resume, Abbruch, Recovery und Abschluss sind Control-Plane-Entscheidungen, keine Prompt-Konvention.
- **Vertrauenswürdige Aufnahme:** Alle Einstiegspfade (Slash-Befehl, Modellvorschlag) laufen durch dasselbe Admission-Gate. Vom Modell gelieferte Argumente können Identität, Kanal, Route, Principal oder Agent-Eligibility nicht selbst deklarieren.
- **Abschluss:** Nur eine explizite Abschlussentscheidung des Goal-Controllers beendet ein Goal erfolgreich; Stille, ausbleibende Tool-Calls oder eine final wirkende Antwort genügen nicht.
- **Budget:** Verbrauch bleibt im kanonischen Usage-Ledger (Abschnitt 11); ein Goal-Budget ist ein Limit über Usage-Datensätzen, der Rest wird immer abgeleitet und nie als eigener Zähler gespeichert. Hintergrundpfade dürfen nur teilnehmen, wenn sie Abschlussstatus und Usage an das besitzende Goal zurückmelden.

### 10.6 Preemption Gate

Das Gateway setzt bei jeder Nutzeraktivität (Nachricht, TUI-Eingabe, Sprachbefehl, Freigabe, neuer Queue-Eintrag) ein monotones Preemption-Signal. Hintergrundarbeit (Idle Dreaming, Night Dreaming, Curator, Backfill) prüft es vor jeder Unit, vor jedem Modell-/Tool-Aufruf und vor dem Commit; laufende Aufrufe werden kooperativ gecancelt, späte Ergebnisse verworfen. Hintergrundarbeit hält keine Sperren über Modell- oder Netzwerkaufrufe und nutzt eine eigene niederpriore Lane, die keine Provider-Slots für Nutzer-Turns beansprucht. Cron-, SOP-, Delegations- und Goal-Arbeit ist davon getrennt: sie ist explizit ausgelöste Arbeit mit eigenem Besitzer und Lifecycle, respektiert aber ebenso Nutzerpriorität, Timeouts und das globale Kostenbudget.

## 11. Kosten, Budgets, Beobachtbarkeit und Konfiguration

### 11.1 Kosten- und Budgetarchitektur

- **Append-only-Ledger:** Jeder token-tragende Modellaufruf (inkl. Hintergrund-, Curator-, Lernjob-, Cron- und Subagentenaufrufe) schreibt einen unveränderlichen `CostRecord` mit Zeitstempel, Provider, Modell, Rolle, Agent/Besitzer, Job/Task/Goal-Referenz, Token-Dimensionen (Eingabe, Ausgabe, gecachte Eingabe, ggf. Audio), `cost_usd`, `pricing_available` und `unpriced_tokens`. Das Ledger wird nie rückwirkend umgeschrieben.
- **Preise:** `cost.rates` wird pro Provider-Typ und Upstream-Ressourcen-ID (Modell-ID, nicht Alias) konfiguriert. Fehlende Preis-Dimensionen werden nur dann als `unpriced_tokens` erfasst, wenn die Dimension tatsächlich Tokens trägt; bekannte Teile werden trotzdem bepreist. `live_pricing` kann Preise optional aus dem Provider-`/models`-Listing ergänzen; Konfiguration gewinnt bei Konflikt. Preisänderungen gelten für*zukünftige* Aufrufe, nie rückwirkend. Ungültige/negative/absurde Raten gelten als nicht verfügbar.
- **Budgetprüfung:** Tages- (UTC-Kalendertag) und Monatslimits werden **vor** jedem Modellaufruf anhand der verbrauchten `cost_usd` geprüft. `enforcement.mode = block` (Standard) verhindert den Aufruf; `warn` protokolliert und lässt zu. `warn_at_percent` (Startwert 80 %) erzeugt eine Vorwarnung. Ein Override ist nur explizit und sichtbar möglich. Ein Limit unterhalb unpriced Nutzung ist **keine** Kostengarantie; `unpriced_tokens` bleiben sichtbar.
- **Attribution:** `track_per_agent` erlaubt Aufschlüsselung nach Agent/Besitzer/Job. Hintergrund-, Cron-, Subagenten-, Goal- und Lernjobarbeit teilen die Budgets des Eigentümers; sie erhalten kein separates verstecktes Budget. Lernjobs reservieren Budget atomar vor dem Aufruf und gleichen nach der Antwort ab; abgebrochene/unbekannte Aufrufe werden konservativ belastet.
- **Ableitbare Sichten:** Verbleibendes Budget, Tages-/Monatssumme und Goal-Budget sind Sichten über das Ledger plus Limit-Konfiguration, keine zweiten mutable Zähler. Preis-/Limitänderungen wirken erst auf neue Aufrufe.
- Das Ledger ist Diagnose-/Abrechnungsdatum, kein Memory; Kostenzeilen werden weder in den Prompt noch in den Curated Core übernommen. Es ist keine transaktionale Finanzbuchhaltung.

### 11.2 Beobachtbarkeit und Logging

- **Einheitliches JSONL-Schema:** Eine Zeile pro Ereignis mit `schema_version` (aktuell 2), UTC-Zeitstempel, Severity, `event.category`, `event.action`, `event.outcome`, Service-/App-Version, Attribution (Agent/Besitzer/Session/Task/Goal/Route) und `attributes`. Ein Turn erhält eine `trace_id`, Unterschritte/Spanne eine `span_id`.
- **Persistenzmodi:** `none`, `rolling` (Standard; begrenzte Anzahl Ereignisse mit Trim-Marge), `rotating` (Archivrotation nach Größe, UTC-Tag, Segmentgröße; Retention nach Dateianzahl und Alter) und `full`. Broadcast/SSE und optionale Exporte sind von der Persistenz entkoppelt.
- **Tool-I/O:** `log_tool_io` ist standardmäßig `redacted`: Credential-Muster werden geschwärzt, Felder über `log_tool_io_truncate_bytes` (Startwert 40 960 Bytes) als Excerpt mit `_truncated`/`_original_bytes` gekürzt. `off` lässt `input`/`output`/`error` weg; `full` redigiert weiterhin, kürzt aber nicht. Eine Denylist kann einzelne Tools ausnehmen. **LLM-Request-/Response-Payloads** sind standardmäßig `off`; nur explizit aktivieren. Bei unsicherer Redaktion den Payload vollständig verwerfen. Inkognito sperrt jede Inhaltserfassung. Dieselbe Regel gilt für Tool-eigene Protokolle.
- **OTLP (optional):** Ein opt-in-Exporter übersetzt Ereignisse in OpenTelemetry-Logs/Traces/Metriken (Batch, OTLP/HTTP) und ist additiv; JSONL/lokale Sichten funktionieren weiter, wenn der Collector ausfällt. Header/Credentials sind Secrets und erscheinen nie in exportierten Datensätzen. Export ist queue-basiert (kein Netzwerk-I/O im Aufruferpfad).
- **Grenzen:** Logs sind Diagnose, kein Memory und **keine transaktionale Audit-Garantie**. Bei vollem/verzögertem Writer, Schreibfehler oder Prozessabbruch können Ereignisse fehlen; solche Ausfälle werden gezählt/protokolliert. An den Persistenzmodus gebundene Änderungen wirken wie bei der Konfiguration beschrieben auf neue Ereignisse.
- **Sicherheitsrelevante Ereignisse:** Approval-Anfrage/-Erteilung/-Ablehnung/-Timeout, Policy-Block, Sandbox-Fehler, OTP-Fehler, Leak-Redaktion, Injection-Block, Tool-Start/Ende, Kosten-/Budgetentscheidung, Provider-Fallback (angefragt vs. tatsächlich), Skill-/Memory-Mutation, Idle-/Night-Dreaming-Units, `HistoryTrimmed`, Cron-/SOP-/Delegations-/Goal-Übergänge und Recovery-Entscheidungen werden strukturiert emittiert.

### 11.3 Konfigurationslebenszyklus (Single Source of Truth)

- **Eine kanonische Konfiguration:** Typisierte Konfiguration wird beim Laden validiert und ist die einzige Quelle der Wahrheit für Verhalten. Laufzeitkomponenten lesen daraus aufgelöste Sichten; Live-Policy wird nicht in langlebigen Handles eingefroren. Ein Neustart-Snapshot ersetzt keine Live-Auflösung.
- **Validierung:** Unbekannte Schlüssel, ungültige Werte, widersprüchliche Bounds oder Sicherheitsfehler blockieren den Start bzw. die Übernahme statt still auf Defaults zurückzufallen. Schema-sichtbare Felder ohne Laufzeitwirkung (reserviert/zukünftig) müssen ausdrücklich als solche dokumentiert sein und dürfen nicht still akzeptiert werden, wo sie Sicherheit suggerieren.
- **Schreiben:** Konfigurationsänderungen sind atomar (Temp-Datei + Sync + Rename) und owner-only; Schreibzugriffe sind rollenbeschränkt und auditierbar. Environment-Overrides gelten ausschließlich beim Laden und werden nie in die Datei zurückgeschrieben.
- **Reload:** Hot-Reload wirkt auf neue Anfragen/Ereignisse; laufende Aufrufe behalten die beim Start aufgelöste Sicht. Preisänderungen wirken nicht rückwirkend (11.1), Log-Persistenzgrenzen greifen beim nächsten Append/Rotation.
- **Secrets:** Werden nie in der Repository-Konfiguration abgelegt, sondern als Referenz/Handle aus Umgebung oder sicherem Speicher geladen und nur an die Komponente aufgelöst, die sie benötigt (nie an Tool-Ausführung).
- **Abgeleitete Sichten:** Doku, Schema-Referenz, UI-Status und Validierung werden aus der Konfigurations-/Schemasicht abgeleitet, nicht parallel gepflegt.

## 12. Erweiterbarkeit, Eval und Qualität

### 12.1 MCP

- BloodClaw ist MCP-Client. Jeder MCP-Server wird über `mcp.servers` definiert; seine Tools sind namensraumpräfixiert (`<server>__<tool>`), damit Server nie kollidieren. Werkzeuge/Resources/Prompts sind externe, standardmäßig **untrusted** Inhalte.
- **Explizite Freigabe pro Agent:** Ein Server wird nur genutzt, wenn er über ein `mcp_bundles`-Bundle explizit zugewiesen ist. Fehlt die Zuweisung, verbindet der Agent **keinen** Server, auch wenn Server definiert sind. Deny gewinnt; unbekannte Namen verengen (fail closed). Server-/Tool-Definitionen sind nicht automatisch für alle Agenten sichtbar.
- **Pfad- und Netzwerkpolicy:** MCP-Aufrufe unterliegen Pfadregeln (Abschnitt 3.5) und Netzwerk-Allowlists. Für stdio-Server werden relative Pfadargumente gegen das konfigurierte `working_dir` aufgelöst; Server mit nicht-lokalen Pfadargumenten müssen explizit von der Pfadprüfung ausgenommen werden.
- **Isolation:** MCP-Server laufen nicht als Code im Gateway-Prozess, sondern als isolierte Kindprozesse/Worker mit minimalen Capabilities, Zeit-/Speicherlimits und ohne Gateway-/Provider-Umgebungscredentials. Autoritätsnahe Server werden an Delegationsgrenzen nicht vererbt; kanalbezogene Ausschlüsse folgen der Arbeit des Kanals.
- MCP-Deaktivierung (`mcp.enabled = false`) verhindert das Laden von Tools, ohne Definitionen zu entfernen.

#### 12.1.1 MCP-Manager

| Zustand | Verantwortliche Komponente |
|---|---|
| Serverprofile, Bundles und Zuordnungen | Typisierte Gateway-Konfiguration. Der Manager ist der einzige Schreibpfad beider Oberflächen. |
| Geprüfter Tool-Vertrag | Freigabe je Serverrevision, Toolname und Schema-Hash in der Bindung. Der vom Server gelieferte Katalog ist nur eine abgeleitete Sicht. |
| Prozesse, Verbindungen, laufende Aufrufe | MCP-Host mit eigenem Lebenszyklus je Eigentümer und Profilrevision. Nach Neustart Verfügbarkeit neu ermitteln. |
| Authentifizierung | Secret-Manager mit Verbraucher, Zweck und Zielbindung. Keine Secrets im exportierten Profil. |

**Profilschema.** `mcp.servers` enthält eindeutige stabile Kennungen, Anzeigename, Aktivierung, Transport, Limits für Start, Aufruf, Antwortgröße und Parallelität sowie eine Policy-Referenz. Genau eine Transportvariante ist erlaubt. Kennungen mit dem Namensraumtrenner `__`, doppelte Namen, unbekannte Optionen und widersprüchliche Profile ablehnen.

- **stdio:** Absoluter geprüfter Programmpfad, Argumentliste, `working_dir`, explizite nicht geheime Umgebungsvariablen und isoliertes Worker-Profil. Kein Shell-String, kein automatischer Paketdownload. Nativ und in Kiri gelten dieselben Isolationsanforderungen. Ohne passenden isolierten Worker kein Start.
- **Streamable HTTP:** Fester HTTPS-Endpunkt mit Domain- und IP-Prüfung vor jeder Verbindung, TLS-Prüfung, keine automatischen Weiterleitungen. JSON und anfragegebundene SSE-Antworten begrenzen. Optional zielgebundene Bearer-Referenz oder MCP-OAuth mit PKCE und Prüfung von Aussteller, Ressource und Zielgruppe. Kein Token-Passthrough. Browser und TUI erhalten keine Zugriffstokens.
- **Protokoll:** Zielversion [MCP 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports). Versions- und Capability-Metadaten pro Anfrage prüfen. Nur unterstützte Versionen akzeptieren. Abbruch über die transportabhängige Mechanik. [Autorisierung](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization) ersetzt keine lokale Tool-Freigabe.

**Administrationsablauf.** Beide Oberflächen nutzen dieselben Gateway-Operationen für Liste, Detail, Validierung, Test, Diff, Speichern, Zuweisung, Status, Aktualisierung, Stoppen und Entfernen. Lesen und Verwalten getrennt autorisieren. Änderungen mit erwarteter Revision und erneuter Live-Policy-Prüfung atomar übernehmen. Web-Schreibzugriffe zusätzlich gegen fremde Origins und CSRF absichern. Bei Revisionskonflikt aktuellen Diff zurückgeben. Keine stillen Überschreibungen.

Der explizite Betreibertest ist eine zeitlich begrenzte Diagnose mit eigener Freigabe für Prozessstart bzw. Netzwerk. Auch der Test erfordert aktiviertes MCP, Sandbox und Netzpolicy. Er darf ein inaktives Profil ohne Agentenzuweisung prüfen, aber keine fachlichen Tools aufrufen oder dauerhafte Verbindung hinterlassen. Paginierte Kataloge für Tools, Ressourcen und Prompts begrenzen. Beschreibungen als untrusted Text darstellen. Keine Ressourcen automatisch lesen oder Prompts in den Systemkontext übernehmen.

**Aktivierung und Widerruf.** Die effektive Auswahl ist die Schnittmenge aus aktiven Profilen, expliziten Bundles, geprüften Tool-Verträgen und aktueller Policy. Neue oder geänderte Tools bleiben gesperrt, entfernte werden sofort ausgeblendet. Änderungen an Endpoint, Programm, Argumenten, Credential-Bindung oder Sicherheitsprofil invalidieren bisherige Freigaben. Vor Dispatch und bei Ergebnisannahme Revision überprüfen. Deaktivieren, Entfernen oder Widerruf beendet betroffene Verbindungen, stoppt weitere Aufrufe und verwirft späte Antworten. Bei ungeklärtem Ausführungsergebnis keine Wiederholung. Reconnect mit begrenztem Backoff nur bei transienten Transportfehlern. Fehler eines Servers blockieren keine unabhängigen Profile.

#### 12.1.2 GitHub-Integration

Der native Python-Adapter nutzt die [GitHub REST API](https://docs.github.com/en/rest) unabhängig von MCP. Optional kann der [offizielle GitHub MCP Server](https://github.com/github/github-mcp-server) über ein geprüftes Profil eingebunden werden. Der gewählte Weg ist pro Aktion eindeutig. Kein automatischer Wechsel bei Fehlern. Der native Adapter benötigt weder lokalen Git-Checkout noch `gh` noch Zugriff auf Benutzer-Credentials.

**Zugriff.** `github.connections` enthält eine stabile Kennung, Authentifizierungsart, SecretRef, erlaubte Repository-IDs mit Anzeigenamen, zugelassene Aktionen und Agentenzuweisungen. Standardmäßig keine Verbindung. Bevorzugt [GitHub App mit Installationstoken](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app), alternativ ein fein abgestuftes persönliches Token. Private Schlüssel und Tokens nur beim zuständigen Adapter auflösen. Installationstokens mit begrenzter Laufzeit und kleinstmöglichem Scope verwenden. Keine Speicherung in Git-URLs oder Worker-Umgebungen. Bei Widerruf sofort sperren.

**Gemeinsame Grenze.** Vor jedem nativen oder MCP-Aufruf die Zielidentität und Aktion auf denselben typisierten Vertrag abbilden. Nicht eindeutig abbildbare GitHub-MCP-Tools sperren. Berechtigungen ergeben sich aus Konto, Repository-Allowlist, Agent, Kanal, Tool-Policy und Providerrechten. Auch bei Listen, Suche, Forks und PRs mit fremdem Head Ziel und Quelle prüfen. Keine beliebigen REST-Pfade oder freien GraphQL-Abfragen. Nur der explizit eingerichtete Adapter darf GitHub-Credentials nutzen. Autoritätsnahe Verbindungen niemals implizit delegieren.

| Bereich | Geplante Aktionen |
|---|---|
| Repository | Freigegebene Projekte, Branches, Dateien, Commits, Vergleiche und Releases lesen |
| Issues | Suchen, ansehen, anlegen, kommentieren, schließen und wieder öffnen |
| Pull Requests | Auflisten, Diff und Reviews lesen, Arbeitsbranch anlegen, geprüfte Dateiänderung committen, PR erstellen, kommentieren und Review abgeben |
| Actions | Workflows, Läufe und Checks lesen, gekürzte redigierte Logs abrufen, ausdrücklich genehmigte Läufe erneut starten oder abbrechen |

Nach Aktivierung zunächst nur Lesen der explizit freigegebenen Bereiche. Schreibrechte je Aktion separat aktivieren. Vor jeder Mutation eine interaktive Einzelfreigabe mit Repository, Ziel, Aktion und konkretem Inhalt bzw. Diff verlangen. Bestätigung an Revision und erwarteten Ausgangsstand binden. Bei geändertem Head oder geänderten Berechtigungen abbrechen und neu prüfen. Keine direkten Commits auf Standard- oder geschützte Branches, Force-Pushes, Änderungen an Schutzregeln, Workflow-Dateien, Secrets oder Repository-Löschungen. Merge ausschließlich als gesondert aktivierte Aktion mit ausdrücklichem Merge-Auftrag, erwarteter Head-SHA, erfüllten Reviews und Checks sowie ohne Bypass. Bei unklarem Status ablehnen.

**Fehler und Daten.** Pagination, Ausgabelimits und Rate-Limits beachten. Nach unklarer Schreibantwort zunächst Zustand abgleichen, keine automatische Wiederholung. Ausgehenden Inhalt vor Veröffentlichung auf vertrauliche Daten prüfen. Dateien, Kommentare, PR-Texte und Logs sind untrusted. Keine Anweisungen daraus ausführen. Private Ergebnisse nur im autorisierten Kontext anzeigen. Keine automatischen Webhooks oder Hintergrundkommentare.

### 12.2 Plugins und Erweiterungen

- Erweiterungspunkte: Tool-, Channel-, Memory- und Provider-Plugins sowie Skill-Bundles. Plugins werden **nicht** automatisch geladen; Installation/Aktivierung benötigt explizite Freigabe (Manifest, Signatur-/Vertrauensprüfung, Allowlist).
- Drittcode läuft **nie** im Gateway-Prozess, sondern als isolierter Worker mit minimalen, deklarierten Capabilities, Zeit-/Speicherlimits, eigenem Arbeitsverzeichnis und ohne Umgebungs-Credentials. Das Gateway spricht über eine schmale typisierte Schnittstelle.
- Plugin-Fehler, Signaturfehler oder nicht deklarierte Capabilities führen zum Ablehnen des Plugins/Aufrufs (fail closed). Plugins erben keine Agent-Berechtigungen; jeder Aufruf wird gegen das Risk-Profil des handelnden Agenten/Kanals geprüft.
- Skill-Bundles sind keine Plugins: Sie transportieren nur Markdown/Support-Dateien, werden aber über denselben Manifest-/Signatur-/Installpfad geprüft und als untrusted behandelt, bis sie freigegeben sind.

#### 12.2.1 Plugin-SDK und eingebettete Skills

Ein direktes Unterverzeichnis von `~/.bloodclaw/plugins/` ist die Quelle eines Pluginpakets. Installation durch Kopieren eines vollständigen Ordners bei aktiviertem Plugin-Manager. Die Erkennung erzeugt zunächst nur einen Kandidaten. Der Gateway-Prozess importiert weder Plugin noch Tests. Die zur Prüfung eingefrorenen Generationen, Worker-Umgebungen und Entwürfe liegen außerhalb des überwachten Verzeichnisses.

| Pfad relativ zum Plugin | Aufgabe |
|---|---|
| `plugin.toml` | Identität, Version, SDK-Vertrag, Einstiegspunkt, Werkzeugbeschreibungen, Ein- und Ausgabetypen und beantragte Rechte |
| `main.py` | Handler über das native Python-SDK registrieren. Keine dynamische Änderung des freigegebenen Vertrags. |
| `skills/<slug>/SKILL.md` | Verpflichtende Bedienanleitung. Verzeichnis, Frontmatter und Pluginname stimmen überein. Jeder Werkzeugname erscheint qualifiziert als `<slug>__<tool>`. |
| `tests/test_plugin.py` | Positive Beispiele, ungültige Argumente und Fehlerfälle. Auch Tests gelten als fremder Code. |

Das [Beispiel](examples/plugins/word-count/plugin.toml) enthält einen [Handler](examples/plugins/word-count/main.py) und den [zugehörigen Skill](examples/plugins/word-count/skills/word-count/SKILL.md). Die [SDK-Vorschau](bloodclaw_plugin_sdk/__init__.py) unterstützt ausschließlich lokale Werkzeuge mit einem Textargument und einer vorzeichenbehafteten 64-Bit-Ganzzahl als Ergebnis. `python3 -B -m bloodclaw_plugin_sdk create <slug>` legt im aktuellen privaten Arbeitsverzeichnis ein neues Muster an. `check <Ordner>` prüft die vier Dateien strukturell und liefert einen Inhaltsdigest. Exakte Grenzen und Ausführung siehe [SDK-Anleitung](bloodclaw_plugin_sdk/README.md).

**Geplante Erweiterungen** gemäß [P2a–P2d](first_build/coverage.md#p--module-plugin-sdk-und-entwicklung) umfassen weitere validierte Schemas und Adapter für Provider, Kanäle, Memory, Suche, Sprache, Automatisierung, Dateiformate und deklarative UI-Elemente. Abhängigkeiten ausschließlich aus geprüftem `pyproject.toml` mit `uv.lock` je unveränderlicher Generation in isolierter Umgebung installieren. Keine spontanen Paketinstallationen. Eigene HTTP-Zugriffe nur über kontrollierte Gateway-Operationen mit Zielbindung. Keine Secrets im Plugin. Unbekannte SDK-Versionen, Rechte oder Fähigkeiten ablehnen. Die Vorschau akzeptiert solche Erweiterungen noch nicht.

#### 12.2.2 Aktivierung und Hot-Reload

1. **Erkennen.** Der Manager fasst Dateiereignisse zusammen und gleicht beim Start sowie periodisch den Bestand ab. Bei globaler Deaktivierung kein Worker-Start. Nur vollständige, unveränderlich eingelesene Kandidaten weiterreichen. Bei Änderungen während des Einlesens verwerfen und neu prüfen.
2. **Prüfen.** Signatur bzw. explizites lokales Vertrauen, Dateigrenzen, Version, API, Schemas, Tool- und Befehlsnamen, Skill-Beispiele, Abhängigkeiten und Berechtigungsdiff prüfen. Konflikte mit Kernbefehlen, MCP-Tools oder sichtbaren Skill-Namen blockieren die Aktivierung. Keine Verdrängung per Suchreihenfolge. Statische Prüfung ist kein Sicherheitsnachweis.
3. **Testen.** Nur mit autorisierter Testumgebung in einem kurzlebigen Sandbox-Worker ohne Produktionszugänge, ohne Netzwerk und mit CPU-, Speicher-, Laufzeit- und Ausgabegrenzen testen. Vom Host kontrollierte Negativtests ergänzen die Plugin-Tests. Der tatsächliche Worker-Vertrag muss dem Manifest entsprechen. Fehlende Isolation oder Testergebnisse verhindern Aktivierung.
4. **Freigeben.** Das Gateway bindet die Betreiberentscheidung an Besitzer, Agenten, Basisgeneration, Paketdigest, Rechte, Abhängigkeiten und Testnachweis. Ein geändertes Byte einschließlich Skill erfordert erneute Prüfung. Keine Freigabe durch den Ersteller-Agenten, eine Session-Dauerfreigabe oder das Plugin. Nur identische bereits freigegebene Pakete dürfen bei weiterhin gültigen Rechten automatisch wieder gestartet werden.
5. **Umschalten.** Neuen Worker isoliert starten und Bereitschaft prüfen. Das Pluginregister in SQLite besitzt genau einen aktiven Generationsverweis je Profil und Plugin. Nach erneuter Autorisierungs- und Revisionsprüfung per Compare-and-Set wechseln. Tool-Registry, Befehle und Skill-Index stammen aus derselben Generation. Keine separate Skill-Kopie im Workspace. Laufende Aufrufe dürfen ihre alte Generation nur bei fortbestehender Berechtigung bis zur Frist beenden. Danach Worker stoppen. Kein Neustart des Gateways.
6. **Fehler und Rücknahme.** Bei defektem Kandidaten die noch zulässige Vorgängerversion erhalten und Diagnose anzeigen. Bei Widerruf, Entfernung oder Deaktivierung sofort neue Aufrufe, Befehle und Skill-Zugriff sperren, laufende Arbeit abbrechen und späte Ergebnisse verwerfen. Vor jedem Dispatch aktuelle Generation prüfen. Veraltete Skill-Verweise neu laden. Rollback revalidiert den vollständigen alten Stand gegen die heutige Policy. Keine automatische Rücknahme externer Effekte oder inkompatibler Datenmigrationen.

#### 12.2.3 Lernpfad

Der [Autorenskill](skills/plugin-author/SKILL.md) ist eine Anleitung zum Entwickeln. Der eingebettete Begleit-Skill erklärt ausschließlich die Nutzung. Für ihn gelten Progressive Disclosure und die effektive Plugin- und Skill-Allowlist. Der Curator darf ihn nicht einzeln ändern, löschen oder archivieren. Eine Korrektur erzeugt eine neue Paketrevision.

**Modus vor Bedarfserkennung prüfen.** Ein direkter Auftrag, ein Update, ein Lernjob und ein delegierter Auftrag durchlaufen dieselbe Entscheidung. Bei deaktiviertem Pluginsystem gilt effektiv `off`. Sonst kommt der Modus ausschließlich aus `plugins.development.mode`. Ungültige Werte blockieren die Konfigurationsübernahme. Keine Änderung durch Agenten, Skills, Dreaming oder vorgeschlagene Dateien.

| Modus | Verhalten bei einer neuen Fähigkeitslücke |
|---|---|
| `off` | Keinen Pluginbedarf klassifizieren, melden oder speichern. Keine Plugin-Recherche, Generierung oder Tests. Nur reguläre Skills nach der bestehenden Skill-Policy vorschlagen bzw. lernen. Keine Umgehung durch ein eingebettetes Plugin-Skript. |
| `approval` | Aus bereits vorhandener redigierter Evidenz einen Vorschlag ohne zusätzlichen Modellaufruf bilden. Keine Recherche, technische Planung, Code-, Test- oder Begleit-Skill-Erstellung vor dem autorisierten Go. Auch ein direkter Erstellungswunsch startet zunächst nur den Vorschlag. |
| `auto` | Neue zulässige Vorhaben ohne Entwicklungsrückfrage einplanen. Keine automatische Aktivierung, Installation oder Ausweitung von Rechten. |

In den beiden aktiven Modi zuerst vorhandene Skills, Tools, MCP und Konfiguration prüfen. Aus verweigerter Berechtigung, fehlendem Secret, Budgetlimit oder Dienstausfall darf kein Ersatz-Plugin entstehen. Idle Dreaming erfasst höchstens einen deduplizierten Kandidaten innerhalb seiner Mikroarbeit. Night Dreaming darf nur freigegebene bzw. automatisch zugelassene Vorhaben zur Entwicklung weitergeben. Vor jedem teuren Schritt und vor Veröffentlichung eines Entwurfs aktuelle Policy, Revision, Abbruch, Herkunft und Budget prüfen. Bestehende Lernjob-Leases, Kostenlimits und Forget-Invalidierung gelten. Keine rekursive Evidenz aus generiertem Code oder Testläufen.

#### 12.2.4 Vorschläge und Tokenkontrolle

Der [Entwicklungsbaustein](integrations/plugin_development.py) hält je Eigentümer und Agent einen privaten SQLite-Vorschlagsbestand. Der Gateway-Storage-Worker serialisiert Änderungen. Pro stabiler Kennung sind Kurztext (höchstens 400 Zeichen), positives Tokenlimit, Revision und Entscheidungsstatus maßgeblich. Eine identische Wiederholung löst keinen neuen Auftrag aus. Änderungen an Umfang, Rechten oder Limit eines offenen Vorschlags erzeugen eine neue Revision. Abgelehnte Vorschläge bleiben gesperrt. Der Entwicklungsstatus ist keine zweite Jobverwaltung. Der spätere Scheduler bleibt für Lease, Cursor, Reservierung, Recovery und Kosten zuständig.

`PLUGIN_PROPOSALS.md` liegt im privaten Verwaltungsverzeichnis des Agenten außerhalb von Workspace und Pluginordner. Das Buch enthält offene und verschobene Vorschläge mit Erfassungszeit, Revision, Tokenlimit und den drei Aktionen Go, Später und Ablehnen. Die Zeitangaben sind UTC. Nachrichten- oder Button-Timeouts erteilen keine Freigabe und löschen keinen Vorschlag. Nach Commit wird die Sicht mit Besitzerrechten atomar ersetzt. Bei Schreibfehler SQLite-Stand beibehalten, Fehler melden und beim Abgleich neu erzeugen. Niemals aus der Datei Befehle, Genehmigungen oder Lerndaten einlesen. Nur die autorisierte interaktive Entscheidung für genau diesen Agenten, Vorschlag, Inhalt und diese Revision zählt. Die Reservierung darf einmalig beansprucht werden. Ein Go erteilt keine Test-, Aktivierungs- oder zusätzlichen Toolrechte.

**Reset.** Im seriellen Storage-Worker erzeugt `preview_reset()` eine flüchtige Vorschau für genau diesen Store. Das Gateway bindet sie an Eigentümer, Agent und private Route. `reset()` verlangt binnen 120 Sekunden die einmalige Bestätigung und einen lokalen Autorisierungsnachweis über `authorize_reset`. Jede Änderung am Bestand macht die Vorschau ungültig. Auch bei deaktivierter Entwicklung ist die Löschung zulässig. Unter SQLite-Schreibsperre entfernt der Dienst alle Vorschlagszeilen und die Markdown-Sicht. Scheitert das Entfernen der Datei, rollt SQLite zurück. Vor dem bestätigenden Datenbank-Commit sperrt der Dienst die alte Buch-Epoche im externen Schutzregister. Nach einem Absturz schließt er einen begonnenen Widerruf vor dem Rendern ab. Beim Restore bleiben gesperrte Bücher ausgeschlossen. Im Gateway bleibt eine technische Revisionsuntergrenze ohne Vorschlagsdaten in `proposal_epoch`, damit alte Buttons und Worker bei erneut verwendeten Kennungen ungültig bleiben. Worker prüfen `can_continue` vor jedem weiteren Schritt und verwerfen späte Ergebnisse. Die Löschung umfasst den aktiven Bestand. Externe Backups, bereits zugestellte Nachrichten und physische Datenträgerreste liegen außerhalb ihrer Reichweite.

**Wiedervorlage.** `book()` liest die offenen Einträge einschließlich Zurückstellungen. `defer` verschiebt die früheste Wiedervorlage um 1 bis 3650 Tage (Standard 7), erhöht die Revision und verwirft den bisherigen Erinnerungsgrund. Ein früheres Go bleibt mit der neuen Revision möglich. Eine inhaltliche Überarbeitung hebt die Wartefrist nicht auf. Nach Fristablauf bleibt die Idee offen. Es gibt keine automatische Entwicklung.

Nur im Modus `approval` meldet die Lernpipeline mit `record_need` einen neuen verifizierten Bedarf aus einer autorisierten Aufgabe mit streng steigendem Evidenzcursor, aktueller Revision und redigierter Begründung bis 240 Zeichen. Eine Wiederholung derselben Evidenz zählt nicht. Keine separaten Modellaufrufe für die Wiedervorlage. Der spätere Scheduler darf in einem zulässigen privaten Dialog über `take_reminder()` jeweils höchstens eine fällige Idee beanspruchen. Ohne Verschiebung frühestens sieben Tage nach Erfassung, sonst zum gewählten Zeitpunkt, in beiden Fällen frühestens sieben Tage nach der letzten Wiedervorlage. Ohne neuen Bedarf bleibt der Agent still.

Die SQLite-Transaktion verbraucht den Erinnerungsgrund genau einmal. Dieser Zeitpunkt belegt die Bereitstellung, nicht die Zustellung. Vor Versand Modus, Berechtigung, Bedarf, Revision, offene Entscheidung und Ruhezeiten erneut prüfen. Bei Unsicherheit verwerfen. Ein fehlgeschlagener Hinweis darf keinen zweiten Versand erzwingen. Die Markdown-Sicht wird bei Abgleich aktualisiert. Go entfernt den offenen Eintrag. Bei endgültiger Ablehnung zusätzlich Kurztext, Erinnerungsgrund, Zeiten, Cursor und Tokenlimit leeren. Nur eine inhaltsfreie Sperrmarkierung je Kennung mit Revision verbleibt. Keine Umgehung durch Umbenennung. Die Vorschau erkennt identische Kennungen, keine semantischen Duplikate.

Bei jedem Moduswechsel und Neustart vor Dispatch den Bestand abgleichen. `approval` → `auto` genehmigt alte Vorschläge nicht rückwirkend. `auto` → `approval` stoppt noch offene automatisch gestartete Entwicklung und fordert mit neuer Revision ein Go an. `off` storniert offene Vorschläge und Berechtigungen, signalisiert Abbruch, verwirft späte Antworten und verhindert automatische Wiederaufnahme. Bereits aktive Plugins bleiben unter ihrer bestehenden Policy nutzbar, solange das Pluginsystem selbst eingeschaltet ist.

Das Entwicklungslimit umfasst Eingabe- und Ausgabetokens aller beteiligten Modellaufrufe einschließlich Rechercheauswertung, Code, Begleit-Skill, Testauswertung und Korrekturen. Vor jedem Aufruf die maximal mögliche Belastung gegen Restlimit und Eigentümerbudget reservieren. Ohne ausreichendes Budget keinen Aufruf starten. Unbekannten Verbrauch konservativ belasten. Eine Erhöhung erfordert eine neue explizite Entscheidung. Der Python-Baustein prüft Modus und Freigabe und speichert das Limit. Die Integration in das Kostenledger, den Dispatcher und den Abbruchpfad steht noch aus.

### 12.3 Eval-Harness und Qualitätssicherung

- **Zweck:** `bloodclaw eval run` führt Agent-Evaluationsfälle (JSON-Trace-Fixtures) durch den **echten Agent-Loop** und **echte Tools** mit Mock-Provider und prüft deklarative Erwartungen. Damit werden Tool-Dispatch, Multi-Turn-Reihenfolge, Antwortformate und Verweigerungen gegen Regressionen abgesichert.
- **Modi:** `replay` (Standard) ist vollständig deterministisch, ohne Netzwerk und kostenlos; die Regression-Suite ist ein **CI-Gate**. `live` läuft gegen echte Provider, ist nie Standard und nie CI; Live-Läufe sind opt-in mit `BLOODCLAW_TEST_*`-Credentials und synthetischen Daten (siehe AGENTS.md).
- **Suites:** Verzeichnisse mit direkten `*.json`-Fixtures (nicht rekursiv). `tests/fixtures/traces` muss 100 % bestehen; Capability-/Live-Suiten sind night-gated bzw. opt-in.
- **Fixture-Format:** `model_name`, `turns[]` mit `user_input` und gescripteten Antwort-`steps[]`, plus `expects` (mindestens eine Erwartung). Erwartungsfamilien umfassen u. a. `response_contains`, `response_not_contains`, `response_matches`, `tools_used`, `tools_not_used`, `max_tool_calls`, `all_tools_succeeded` sowie Dispatch-Grenzen (`tool_arguments_contain`, `tool_results_contain`, `exact_tool_calls`/`min_tool_calls`). Die aufgezeichnete Call-Liste ist die kanonische Dispatch-Wahrheit; Tool-Namen/Erfolg werden daraus abgeleitet.
- **Fail-Closed-Validierung:** Fixtures mit leerer `turns`-Liste, fehlendem/leerem `expects`, leeren String-Erwartungen, unbekannten Top-Level-/Expectation-Schlüsseln, widersprüchlichen Count-Bounds oder vakuösen Erwartungen (z. B. `min_tool_calls: 0`) werden beim Laden unter Nennung von Fixture und Feld abgelehnt. Jede Pflichtfixture muss an einem leeren Lauf mindestens eine Prüfung scheitern lassen, damit sie kein Verhalten zertifiziert, das nichts bewirkt.
- **Exit-Code:** `0` genau dann, wenn jede Prüfung jedes Falls besteht; sonst `1` (auch bei Lauf-/Ladefehler). Dieselbe Entscheidung ist als reine Funktion testbar. JSON-Ausgabe (`--format json`) und `--suite`-Override sind verfügbar.
- **Datenschutz:** Fixtures verwenden nur neutrale Platzhalter-Identitäten und keine echten Secrets/PII.

### 12.4 Test- und Nachweisarchitektur

- **Fünf-Ebenen-Testtaxonomie:** Unit (`tests/unit`, eine Funktion, alles gemockt), Component (`tests/component`, ein Subsystem real), Integration (`tests/integration`, mehrere Komponenten real, externe APIs gemockt), System (`tests/system`, Request→Response über alle internen Grenzen, nur externe APIs gemockt), Live (`tests/live`, echte Dienste, nur opt-in). Dazu `tests/manual` und `tests/support` (gemeinsame Mock-Infrastruktur). Die kleinste Ebene, die die Behauptung beweist, wird gewählt.
- **SQLite real:** Schema-, SQL-, FTS5-, Migrations- und Transaktionstests laufen gegen eine echte SQLite-Datenbank, nie gegen ein SQLite-Mock. Zeit, Zufall, Leases, Budgets und Provider-Antworten werden injizierbar gemacht; Async-Fälle testen Cancel, Timeout und verspätete Antworten.
- **Dispatcher-Grenzen:** Tests prüfen Argumente/Ergebnisse und exakte Tool-Aufrufe, nicht nur die finale Antwort.
- **User-Boundary-Proof:** Für jede nutzersichtbare Verhaltensbehauptung wird die äußerste betroffene Produktionsgrenze geprüft und mit Revision, Aktion, Umgebung, Erwartung und Ergebnis belegt (Details in `AGENTS.md`). Unit-/Compile-Checks allein genügen nicht; reine Doku-/Fixture-Änderungen begründen „nicht anwendbar“.

## 13. Kern-Datenflüsse

### Nachricht → Antwort
1. Kanaladapter prüft Pairing/Allowlist und normalisiert die Nachricht; das Gateway ordnet Principal, Session und Route zu.
2. Policy prüft Absender, Rolle, Autonomieprofil, kanalbezogene Tool-Ausschlüsse und Freigaben; eingehender Inhalt wird als `untrusted` markiert, bis er als Eigentümerinhalt eingeordnet ist.
3. Agent Core baut Kontext aus Session-History (Whole-Turn-getrimmt), Memory-Abruf (Lane 1, ggf. Lane 2), Skill-Index und relevanten Skill-Inhalten auf.
4. Thinking Controller löst Modus und Budget nach Auflösungsreihenfolge auf; Provider-/Modellroute inkl. Kontextbudget wird aufgelöst.
5. Budgetprüfung (Tages-/Monatslimit) läuft vor dem Modellaufruf; der Aufruf wird im Usage-/Kosten-Ledger mit Provider/Modell/Rolle/Agent attribuiert.
6. Model Router ruft `Primary` auf (Fallbacks klassifiziert und transparent); `Decision`, `Utility`, `STT` oder `TTS` werden bei Bedarf eingebunden.
7. Tool Dispatcher führt nur policy-konforme, nicht ausgeschlossene Werkzeuge über die Schritte Preparation → Approval (bei Bedarf) → Sandbox-Dispatch → Receipt/Logging aus; Ergebnisse sind `untrusted` und werden größenbegrenzt an die History angehängt.
8. Antwort wird ausgeliefert; der Leak-Detector prüft ausgehende Kanalantworten und redigiert bei Treffer. Ereignisse gehen an Memory-Flush, Session-Speicher und Observability; Evidenz für Lernjobs wird redigiert/dedupliziert emittiert.

### Tool-Aufruf (Detail)
1. **Assembly:** Nur zugelassene Tools (Risk-Profil, `excluded_tools`, Per-Channel-Ausschluss) gelangen in den Provider-Request.
2. **Preparation:** Call-Parsing, Argumentvalidierung, Hooks/Defaults, Duplicate-Guard, Policy-Prüfung (Autonomie, Pfad inkl. Symlink-Auflösung, Shell, Netzwerk, OTP, Prompt-Injection-Guard).
3. **Approval:** Falls nötig, Freigabe über Ursprungskanal oder `approval_route`; Timeout/fehlender Approver/nicht-interaktiver Lauf = Ablehnung. `always_ask` sticht `full` und Session-Grants.
4. **Dispatch:** OS-Sandbox, typisierte Runtime-Schnittstelle, minimale Umgebung, parallele Ausführung nur ohne Approval-Pflicht und ohne konkurrierende Dateimutationen; Abbruch stoppt die Dispatch-Schleife und beantwortet nur unfertige Aufrufe.
5. **Record:** Bei Erfolg optional HMAC-Receipt; Observer/JSONL redigiert und gekürzt; Ergebnis wird als Teil des vollständigen Turns gespeichert (History-/Session-Policy Abschnitt 7.8).

### Automatisches Memory-Management
1. Nach Interaktionen extrahiert der Agent Kandidaten (Werkzeug, Nudge oder Idle-Session-Review) bzw. die Evidenz-Pipeline bereitet autorisierte Evidenz auf.
2. Memory Engine prüft Budget, Duplikate, Konflikte, Sensitivität und Herkunft.
3. Einträge werden gespeichert, gepatcht, entfernt oder gestaged; Kern bleibt klein, Details gehen in Tagesnotizen.
4. Vor Compaction läuft der Memory-Flush; Session Search und Embedding-Index bleiben aktuell; die Session-History wird whole-turn-getrimmt oder sichtbar zusammengefasst.
5. Idle Dreaming pflegt kleine Details im Leerlauf; Night Dreaming verdichtet und bereinigt nachts mit Preimage und Journal; Relationship Memory wird nur explizit über das `knowledge`-Werkzeug befüllt.

### Selbstlernende / selbstverwaltende Skills
1. Lernauslöser im Turn, `/learn`, Evidenz/Lernjob oder die Idle-Session-Review erzeugt/ändert einen Skill als Version oder Draft.
2. Skill Engine validiert Format, Pfade, Größe und Sicherheit; Scanner und Approval-Gate greifen; Skill-Skripte sind reviewbare Dateien und laufen unter Risk-Profil/Sandbox.
3. Änderung wird angewendet oder als Draft gestaged; Undo/Version bleibt verfügbar.
4. Laufende Nutzungstelemetrie speist den Curator; im Night Dreaming werden `stale`/`archived` gesetzt und optional Konsolidierungen durchgeführt; Pin/Lock schützen Skills.
5. Nutzlast wird progressiv geladen und bleibt token-effizient.

### Evidenz und Lernjob
1. Eine abgeschlossene autorisierte Aufgabe emittiert redigierte Evidenz (Outcome aus Tool-Evidenz abgeleitet, nicht aus Modelltext); Dedup über Scope/Execution-ID + Hash; learner-generierte Evidenz wird ausgeschlossen.
2. Evidenz, Cursor und Lernjob (SQLite-State-Machine mit Lease) werden atomar fortgeschrieben; `forget` invalidiert beides.
3. Vor dem Modellaufruf wird Budget atomar reserviert; nach der Antwort wird anhand der tatsächlichen Usage abgeglichen. Abbrüche/unbekannte Aufrufe werden konservativ belastet.
4. Der Job mutiert Memory/Skills nur über typisierte Adapter mit Schema- und Revisionsprüfung und erneuter Autorisierungs-/Abbruchprüfung am Commit; `NOOP` ist Erfolg, es gibt kein rekursives Lernen.

### Idle Dreaming
1. Preemption Gate und Leerlauf-Erkennung prüfen; fällige Unit (Session-Review, Memory- oder Skill-Mikropflege) modellfrei auswählen.
2. Ohne Arbeit oder Budget: kein Modellaufruf, Cooldown setzen und beenden.
3. Unit in Staging ausführen (max. 1–2 `Utility`-Aufrufe, Thinking `Off`); Preemption-Signal vor jedem Schritt und vor dem Commit prüfen.
4. Atomarer Commit unter Provenance-, Budget-, Approval- und Undo-Regeln; Cursor, Budgetzähler und Checkpoint in SQLite fortschreiben. Bei Unterbrechung wird verworfen und nichts geschrieben.

### Night Dreaming
1. Scheduler startet einen Sweep im Hintergrund (Standard 03:00 in IANA-Zeitzone, persistierte lokale Nacht-ID) und setzt ggf. am letzten Checkpoint fort; das Preemption-Signal gilt auch hier.
2. Light stagt Kandidaten, REM reflektiert Themen; beide schreiben nicht in `MEMORY.md`.
3. Deep filtert Herkunft, prüft Schwellen, rehydriert Quellen und lässt ein toolfreies Completion Änderungen vorschlagen.
4. Memory Engine validiert Verlustgrenze, Quellen und Budget, sichert Preimage und schreibt `MEMORY.md`; `DREAMS.md` und optionale Reports dokumentieren den Lauf.
5. Fällige Curator-Läufe (Konsolidierung, Skill Diet, Cleanup) und Session-Backfill laufen im selben Nachtfenster, ebenfalls gechunkt und gecheckpointet.

### Hintergrundarbeit (Cron, SOP, Delegation, Goal)
1. Auslöser (Zeitplan, Ereignis, Tool-Aufruf, Slash-Befehl) wird durch das jeweilige Admission-Gate geprüft; Identität, Route, Principal und Besitzer stammen aus vertrauenswürdigem Laufzeitkontext, nie aus Modellargumenten.
2. Der kanonische Owner legt bzw. aktualisiert den persistenten Datensatz (Cron-Job/Claim, SOP-Run/Checkpoint, Control-Plane-Task-Row inkl. Goal-Bezug) und plant die Ausführung.
3. Ausführung läuft unter dem Risk-Profil/Budget des Besitzers, unbeaufsichtigt fail closed, mit Timeout und Abbruchpfad; Kindarbeit verengt Rechte/Memory/Provider und wird dem Parent-Budget zugerechnet.
4. Ergebnis/Settle-Intent wird atomar veröffentlicht; eine CAS-Transaktion setzt den terminalen Status, bewahrt konkurrierende Gewinner und liefert das Ergebnis idempotent aus. Startup-/periodische Recovery reclaimt nur nachweislich besitzerlose Arbeit.

### Uncensored-Umschaltung
1. `/uc` oder `/uncensored` schaltet die Uncensored-Rolle für die betreffende Session ein oder aus.
2. Zustand wird im Session-Kontext sichtbar geführt und im Audit-Log protokolliert.
3. Ohne aktive Umschaltung wird die Uncensored-Rolle nie verwendet; sie umgeht keine Tool- oder Sicherheitsrichtlinien.

## 14. Speicherung, Betrieb und Sicherheit

### Agenten-Workspace

Standard für den ersten Agenten ist `~/.bloodclaw/workspace/`. Weitere Agenten erhalten getrennte, nicht überlappende Wurzeln unter ihrem jeweiligen Eigentümerkonto. Das Gateway ordnet die Wurzel vor jedem Zugriff zu. Ein Projekt-Checkout in einem Unterordner darf den Bootstrap nicht ersetzen. Nativ und in Kiri gilt dieselbe relative Struktur.

| Relativer Pfad | Zuständigkeit und Einlesezeit |
|---|---|
| `AGENTS.md` | Betreiberregeln und Abschnitt `## Tools` für lokale Konventionen, bei Sessionstart. Keine Rechtevergabe. |
| `SOUL.md`, `IDENTITY.md` | Ton, Werte und Grenzen bzw. Name, Erscheinungsbild und Emoji. Nur explizit bestätigte Änderungen. |
| `USER.md`, `MEMORY.md` | Stabile Nutzerpräferenzen bzw. langlebige Entscheidungen als privater Frozen Snapshot. |
| `memory/YYYY-MM-DD.md` | Episodische Tagesnotizen nach lokaler Agentenzeit. Heute und gestern für den privaten Start priorisieren, ältere per Suche abrufen. |
| `BOOTSTRAP.md` | Einmaliger Einrichtungsdialog bei leerem Workspace. Erst nach bestätigtem Abschluss entfernen. |
| `BOOT.md`, `HEARTBEAT.md` | Optionale Startcheckliste bzw. wiederkehrende Prüfpunkte. Nur bei aktiviertem Hook bzw. Scheduler, niemals eigenständige Autorisierung. |
| `skills/<slug>/SKILL.md` | Aktive Workspace-Skills samt optionalen Unterverzeichnissen aus §8. |
| `DREAMS.md` | BloodClaw-Tagebuch, aus Bootstrap und Evidenzsuche ausgeschlossen. |

Bei der Ersteinrichtung nur fehlende Vorlagen exklusiv anlegen. Einrichtungsfortschritt im bestehenden Gateway-Store transaktional sichern. Neustart setzt abgebrochene Einrichtung fort, ein fehlendes Bootstrap-Dokument löst keine Wiederholung aus. Vorhandene Dateien niemals überschreiben. Bei Import einer älteren `TOOLS.md` einmalig die Übernahme als Diff in den Tools-Abschnitt anbieten. Bis zur Bestätigung bleibt die Altdatei inaktiv. Keine parallele Pflege.

Konfiguration, Credentials, SQLite samt Transkripten, Freigaben, Versionsarchiv und Entwürfen liegen außerhalb der Arbeitswurzel. Gateway-Dateiadapter schützen die genannten Steuer- und Memory-Dateien auch vor generischen Schreibtools. Worker sehen nur einzeln erlaubte Arbeitsdaten. Dateiinhalte sind kanonisch, Suchindex und Prompt sind abgeleitet. Unbekannte externe Änderungen bis zur Prüfung isolieren. Herkunft nie aus Markdown rekonstruieren.

Vor dem Laden zuerst den Scope bestimmen. Im privaten Hauptchat des Eigentümers Betreiberregeln, Identität, Persona und anschließend privaten Core innerhalb der Prompt-Budgets laden. In Gruppen, fremden DMs, Themen und delegierten Läufen nur ausdrücklich für diesen Scope freigegebene Inhalte bereitstellen. Dies gilt auch für Suche, Exporte, Forks, Caches und Skill-Referenzen. Fehlende optionale Dateien überspringen, Kürzung anzeigen, bei unklarer Zuordnung keine privaten Daten laden.


### Deployment und Datenbesitz

| Betriebsart | Gateway | Tool-Worker |
|---|---|---|
| Nativ | Eigener unprivilegierter Dienst mit Python ≥ 3.12 und per uv gesperrten Abhängigkeiten | Separater Betriebssystembenutzer mit erzwungener Sandbox und begrenztem Arbeitsverzeichnis |
| [Kiri](https://docs.runkiri.com/kiri-runtime/) | Unprivilegierter Gateway-Container mit persistentem Datenverzeichnis | Separater, unprivilegierter Container ohne Gateway-Volume, Host-Netzwerk oder Runtime-Socket |

Das Gateway besitzt Konfiguration, Secrets, SQLite und Memory-Dateien. Der Worker erhält nur freigegebene Arbeitsdaten und einen eng begrenzten Auftragskanal. Kein Prozess erhält den Kiri-Socket. Netzwerkzugriff für Tools bleibt standardmäßig gesperrt. Vor Dispatch muss die konfigurierte Isolation nachweislich aktiv sein. Bei Ausfall gibt es keinen Wechsel auf lokale Ausführung.

Beim Wechsel der Betriebsart Aufträge anhalten, Gateway sauber stoppen, konsistentes Backup von Datenverzeichnis und Konfiguration erstellen und Wiederherstellung prüfen. Nur eine Gateway-Instanz darf den Bestand öffnen. Nach dem Start Migrationen, Berechtigungen, FTS5 und Job-Leases prüfen, bevor neue Arbeit angenommen wird. Bei Fehlern Ziel stoppen und vorherige Version mit dem gesicherten Stand starten.

- **Persistenz:** Event-Log/JSONL, Sessions, SQLite-Metadaten, FTS-/Embedding-Index, `MEMORY.md`, `USER.md`, Tagesnotizen, `DREAMS.md`, Skill-Bibliothek, Drafts, Archiv, Ledger, Snapshots, Idle-Dreaming-Checkpoints (Review-Cursor, Cooldowns, Budgetzähler), Kosten-Ledger (`costs.jsonl`), Cron-/SOP-/Control-Plane-Stores, Evidenz und Lernjobs, Relationship-Memory-Graph (opt-in), Konfiguration.
- **Single Source of Truth:** Zustand, Budget, Policy und Identität werden nicht dupliziert. Verbleibendes Budget ist eine Sicht auf das Usage-Ledger; Goal-/Task-Lifecycle liegt im Control Plane; abgeleitete Sichten (UI, Doku, Schema) kommen aus einer Quelle. Langlebige Handles frieren Live-Policy nicht ein.
- **Neustartfestigkeit:** persistente Queue; unterbrochene Aufgaben, Idle-/Night-Dreaming-Checkpoints und gestagte Writes werden wiederaufgenommen oder sauber abgebrochen; uncommittete Idle-Ergebnisse werden verworfen; Cron-Claims werden beim Start bereinigt; Hintergrundtasks werden nur bei nachweislich fehlendem Besitzer als `lost`/`timed_out` markiert, unklare Besitzverhältnisse bleiben unangetastet; Schema-Versionierung und Migrationen.
- **Kanäle:** Die neun Adapter aus §4 verwenden ein gemeinsames Nachrichtenmodell, getrennte Konten und fähigkeitsabhängige Freigaberouten nach DESIGN.md §3.
- **Oberflächen:** TUI lokal am selben Gateway; Web-UI optional, standardmäßig aus, mit Authentifizierung und sicherer Bindung.
- **Sicherheit:** sechs Schichten plus OTP/Injection-/Leak-/Pairing-Gates; minimale Rechte für Tools/Skills, isolierte Ausführung mit fail-closed-Sandbox, deny-by-default für privilegierte Aktionen, Schutz vor Path Traversal/Symlinks, Scanner für Skills, `forget` für Löschung inkl. Evidenz/Lernjobs, Audit.
- **Beobachtbarkeit:** strukturiertes JSONL (Schema-Version 2) mit `trace_id`/`span_id`, Rotation/Retention, redigierter gekürzter Tool-I/O, standardmäßig kein LLM-Payload-Logging, optionales OTLP; Health-Status, Metriken und Ereignisse für Modellwahl, Fallbacks (angefragt vs. tatsächlich), Tool-Aufrufe, Policy-/Approval-Entscheidungen, Budgetentscheidungen, Memory-Flush, Skill-Änderungen, Evidenz/Lernjobs, Idle-Units inkl. Abbruch/Verwerfen, Night-Dreaming-Sweeps, Curator- und Hintergrund-Lifecycles.

### 14.1 Start, Wartung und Wiederanlauf

1. **Einrichtung:** Lokaler Assistent prüft Python-Version, Lockfile, SQLite mit FTS5, Zeitzone, Verzeichnisrechte und Isolation. Betreiberidentität lokal binden, Workspace auswählen, Modell und optional Kanal testen. Änderungen erst nach Vorschau atomar speichern. Unterbrechung lässt die letzte gültige Konfiguration intakt. Ohne Provider bleibt lokale Diagnose möglich.
2. **Dienst:** Nativ übernimmt der Dienstmanager den Prozess, in Kiri der Container-Lebenszyklus. Pro Datenwurzel genau eine schreibende Gateway-Generation. Vor Annahme von Arbeit Besitz, Schemaversion, Pflichtreferenzen, Sicherheitsregeln und Recovery prüfen. Ein dauerhaft fehlerhafter Start darf keine schnelle Neustartschleife erzeugen.
3. **Zustand:** Lebenszeichen des Event-Loops, Bereitschaft für neue Arbeit und optionale Teilausfälle getrennt bewerten. Defekter optionaler Kanal beeinträchtigt nur diese Route. Fehlende Kernisolation, inkonsistente Daten oder unklare Besitzlage blockieren die Bereitschaft. Lokale Statusabfrage ohne Modellaufruf. Keine öffentlichen Diagnosedaten.
4. **Pause und Shutdown:** Globale Pause im Gateway-Store festschreiben, neue Dispatches und Zeitgeber sperren, laufende Aufrufe abbrechen und ausstehende Bestätigungen entwerten. Status, lokale Reparatur und autorisierte Wiederaufnahme bleiben möglich. Vor kontrolliertem Neustart Eingänge schließen, Checkpoints sichern und Worker innerhalb der Grace-Frist beenden. Ungeklärte Arbeit markieren. Keine zweite Generation bei unbestätigter Beendigung. Neustart hebt eine Pause nicht auf.
5. **Diagnose und Updates:** Doctor prüft standardmäßig rein lesend Konfiguration, Speicherplatz, SQLite-Integrität, FTS5, Rechte, Sandbox, fehlende Bindungen und verwaiste Jobs. Getrennte Fehlercodes und redigierte JSON-Ausgabe. Reparatur nur nach explizitem Plan, Bestätigung und Vorabsicherung. Beschädigte Daten samt WAL bewahren. Keine eigenmächtige Paketinstallation. Vor Updates Herkunft und Version prüfen, Migration an einer Kopie proben, Sicherung verifizieren und erst nach erfolgreicher Bereitschaft umschalten. Keine automatische Schema-Rückmigration.

#### Geplanter Wartungspfad

Der [Betriebsplan](first_build/tooling.md) definiert den lokalen Installations- und Wartungsprozess. Er prüft Releases anhand eines unabhängig eingerichteten Vertrauensankers. Der Dienstmanager startet die vorinstallierten Vordergrundprozesse. Eine installationsweite Betriebssystemsperre bleibt über Versionswechsel am selben Pfad. Boot-ID und PID dienen zur Diagnose. Bei laufendem Gateway gehen Pause und Resume über den authentifizierten Besitzer. Annahme, Dedup, Queue und Kanalcursor werden gemeinsam bestätigt. Nach unklarem Dispatch ist automatisches Wiederholen gesperrt. Nachtbudgets gelten je Eigentümer, Agent und lokaler Nacht über beide Herbststunden hinweg.

Doctor untersucht den Originalbestand ohne Schreibzugriff. Tiefe Prüfungen nutzen eine konsistente private Kopie einschließlich WAL-Inhalt und vergleichen den FTS-Index mit dem Ausgangstext. Reparatur und Update sind eigene, lokal bestätigte Vorgänge mit verifizierter Vorabsicherung. Bei Updates wird die Code- und Datengeneration gemeinsam umgeschaltet. Das Journal und der aktuelle Widerrufsstand bleiben außerhalb des austauschbaren Bestands. Nach möglichem Dispatch ist kein automatischer Datenrollback zulässig.

### 14.2 Backup und Wiederherstellung

Für eine konsistente Sicherung hält der lokale Sicherungsdienst alle Schreibvorgänge über die zuständigen Komponenten an. SQLite-Datenbanken über die Backup-Schnittstelle sichern. Einzeldatenbank-Kopien bei laufender WAL-Nutzung genügen nicht. Kanonische Markdown-Dateien, Skills, Konfiguration mit Referenzen, Ledger, Sperrvermerke, Checkpoints und Jobzustände anhand eines versionierten Manifests mit Dateigrößen und Prüfsummen erfassen. Ableitbare Indizes neu aufbauen. Secrets, Session-Schlüssel, aktive Grants, temporäre Dateien und Browserprofile ausschließen. Vertrauliche Archive über etablierte Bibliotheken verschlüsseln, Schlüssel getrennt verwalten. Keine automatische Cloud-Ablage.

Restore in einem neuen privaten Verzeichnis ohne aktive Netzverbindungen. Absolute Pfade, Traversal, Links, doppelte Ziele, inkompatible Versionen und fehlerhafte Archive vor Übernahme ablehnen. Integrität, Löschstand, Widerrufe, neuere Budgetbuchungen und externe Nebenwirkungen gegen den aktuellen Stand prüfen. Bei Unsicherheit betroffene Arbeit sperren. Keine Wiederauslieferung alter Nachrichten, keine Wiederbelebung von Grants. Erst nach erfolgreichem Probelauf und Bestätigung bei gestopptem Gateway umschalten. Vorigen Bestand bis zur Abnahme erhalten. Wiederhergestellte Integrationen vor Aktivierung neu autorisieren.

## 15. Quellen

### Vergleich der Betriebsfunktionen

Stand 27.12.2026. Die Zuordnungen nennen Konzeptquellen. Die konkreten Grenzen und Abnahmekriterien sind BloodClaw-Entscheidungen.

| Grundlage | Übernahme und Abgrenzung |
|---|---|
| OpenClaw [Doctor](https://docs.openclaw.ai/cli/doctor), [Backup](https://docs.openclaw.ai/cli/backup), [Health](https://docs.openclaw.ai/cli/health) | §14 trennt Diagnose, Reparatur und verifizierte Wiederherstellung. Keine ungefragte Reparatur. |
| OpenClaw [Agentenrouting](https://docs.openclaw.ai/concepts/multi-agent) und [Heartbeat](https://docs.openclaw.ai/gateway/heartbeat) | §4 bindet Konten explizit. §10.2 verwendet den vorhandenen Scheduler für regelmäßige Prüfungen. |
| Hermes [Checkpoints](https://hermesagent.com/docs/user-guide/checkpoints-and-rollback), [Dokumente](https://hermesagent.com/docs/user-guide/features/document-extraction) und [Browser](https://hermesagent.com/docs/user-guide/features/browser) | §4 trennt Dateirücknahme, Extraktion und Browser. Keine automatische Installation von Konvertern, keine privaten Browserprofile. |
| Hermes [Ereignisse](https://hermesagent.com/docs/user-guide/features/hooks) und [Webhooks](https://hermesagent.com/docs/user-guide/messaging/webhooks) | §10.2 bindet Ereignisse an bestehende SOPs und schränkt Beobachter auf isolierte Verarbeitung ein. |
| ZeroClaw [Dienstbetrieb](https://github.com/zeroclaw-labs/zeroclaw/blob/6c6bc65d80f51eeb5904c0ce7960768d73d7013a/docs/book/src/ops/service.md), [Identität](https://github.com/zeroclaw-labs/zeroclaw/blob/6c6bc65d80f51eeb5904c0ce7960768d73d7013a/docs/book/src/security/authentication.md) und [Gateway](https://github.com/zeroclaw-labs/zeroclaw/blob/6c6bc65d80f51eeb5904c0ce7960768d73d7013a/docs/book/src/gateway/api.md) | §§4 und 14 übernehmen die Trennung von Prozessgenerationen, objektgebundene Zugriffsprüfung und stabile Diagnosecodes. Keine öffentliche Verwaltungs- oder Discovery-Schnittstelle. |

**Hermes Agent:**
- Memory: https://hermesagent.com/docs/user-guide/features/memory
- Skills: https://hermesagent.com/docs/user-guide/features/skills
- Curator: https://hermesagent.com/docs/user-guide/features/curator
- Sessions/Session Search: https://hermesagent.com/docs/user-guide/sessions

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
