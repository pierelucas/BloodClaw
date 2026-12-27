# BloodClaw installieren, aktualisieren und prüfen

Dieser verbindliche Teil von [Phase 16](phase-16-operations-recovery.md) beschreibt geplante Funktionen. Die Befehle sind Abnahmeziele. [Phase 2](phase-02-gateway-storage.md) liefert vorher die Besitz- und Diagnosegrenzen. Die lokale Betreiber-CLI bleibt auch bei defekter Konfiguration und gestopptem Gateway erreichbar. Sie importiert weder Plugins noch Kanaladapter und startet keine Migration beim Parsen von Argumenten.

## Bedienung

| Geplanter Aufruf | Wirkung |
|---|---|
| `bloodclaw install --target native --dry-run` | Voraussetzungen, Quelle, Zielpfade, Dienstkonten, benötigten Platz und Änderungen anzeigen |
| `bloodclaw install --target native` | Nach lokaler Bestätigung installieren. Danach mit `bloodclaw onboard` die Identität einrichten |
| `bloodclaw install --target kiri` | Auf dem Betreiberhost geprüfte Definitionen für zwei Container vorbereiten. Den Import führt der Betreiber in Kiri aus |
| `bloodclaw update status` | Installierte, aktive und gegebenenfalls ausstehende Generation lokal anzeigen |
| `bloodclaw update check [--json]` | Kompatibilität der konfigurierten Quelle prüfen. Ohne Quelle lokal `update_source_unset` melden |
| `bloodclaw update --dry-run --version <Version>` | Ziel, Herkunft, Migrationsbedarf, Dienstunterbrechung und möglichen Rückweg anzeigen |
| `bloodclaw update apply --version <Version>` | Exaktes geprüftes Ziel nach eigener Bestätigung vorbereiten und kontrolliert wechseln |
| `bloodclaw doctor [--deep] [--json]` | Lokal untersuchen. Ohne Deep nur schnelle, begrenzte Prüfungen |
| `bloodclaw doctor --fix --dry-run` | Konkrete Reparaturen mit Folgen und nicht behebbaren Befunden auflisten |
| `bloodclaw doctor --fix` | Ausgewählte, erlaubte Reparaturen nach Bestätigung und geprüfter Sicherung ausführen |

Ohne Unterbefehl zeigt `update` die Hilfe. `--json` schreibt genau ein redigiertes Objekt auf stdout. Fortschritt gehört auf stderr. JSON ist für Abfragen und Vorschauen vorgesehen. Mutationen ohne interaktiven lokalen Betreiber, über Slash-Befehle, Agententools oder Hintergrundjobs ablehnen. Kein globaler Bestätigungsschalter. Ein Dry-Run ändert weder Installation noch Betriebsdaten, startet keine Dienste und lädt keine Pakete. Nur explizite Quellenprüfungen dürfen Metadaten über die konfigurierte Netzwerkpolicy abrufen.

## Implementierungsfolge

| Paket | Dateien unter `src/bloodclaw/` | Lieferumfang und Abhängigkeit |
|---|---|---|
| T1 | `ops/release.py`, `ops/maintenance.py` | Nach AP-16.1 die gemeinsame Releaseprüfung, das Journal und den lokalen Autorisierungsweg erstellen |
| T2 | `ops/doctor.py`, `cli.py` | AP-16.5 nach Health. Nur lesende Prüfungen unabhängig von Backup implementieren |
| T3 | `ops/backup.py`, `ops/restore.py`, `ops/doctor.py` | AP-16.6 und 16.7 abschließen, dann den Fix-Pfad freischalten. Keine Attrappe für die Sicherung |
| T4 | `ops/install.py`, `ops/service.py`, `cli.py` | Nach Dienstdefinitionen und Wiederanlauf aus AP-16.9/10 den Einstieg von außerhalb des Checkouts nachweisen |
| T5 | `ops/update.py`, `cli.py` | AP-16.8 liefert früh die Prüfung. Erst nach T1–T4 folgt der Wechsel für beide Betriebsarten |

Jedes Paket registriert Befehle und i18n-Schlüssel zusammen mit dem ausführbaren Handler. AP-16.3 liefert Routing und verfügbare Dienstaktionen. Spätere Aliase werden erst mit ihrem jeweiligen Ziel registriert.

## Erstinstallation

1. **Start ohne vorhandene CLI.** Im Release-Build aus dem geprüften Commit mit gesperrten Laufzeitabhängigkeiten ein Wheel, plattformspezifische Offline-Wheels, eine gehashte Anforderungsliste und ein Manifest erzeugen. Das Manifest enthält Plattform, Python-Bereich, Versionsnummer, Dateigrößen, Digests, Lockfile-Digest, unterstützte Quell- und Zielschemata je Store sowie die beiden Kiri-Image-Digests. Die erforderlichen Backup-Abhängigkeiten mitliefern. Keine Dev-Gruppen oder veränderlichen Image-Tags. Unter `deploy/` die Prüfung mit einem unabhängig bezogenen Vertrauensanker und die folgenden Bootstrap-Schritte dokumentieren. Ohne verifizierten Herausgeber keinen Code aus dem Bundle ausführen.
2. **Lokaler Einstieg.** In einem leeren privaten Arbeitsverzeichnis des Betreibers das verifizierte Bundle bereitstellen. Python ≥3.12 und `uv` voraussetzen. Das folgende Beispiel setzt ein signiertes, bereits geprüftes Offline-Bundle mit vollständiger gepinnter Liste einschließlich BloodClaw voraus. Im Release-Test Netzwerk sperren.

   ```bash
   uv venv --offline --python 3.12 .bootstrap
   uv pip install --python .bootstrap/bin/python --offline --no-index --only-binary :all: --find-links wheels --require-hashes -r runtime.txt
   .bootstrap/bin/bloodclaw install --target native --dry-run
   .bootstrap/bin/bloodclaw install --target native
   ```

3. **Plan.** `plan_install(bundle, target, root) -> InstallPlan` ermittelt Ist-Zustand, Schreibrechte, Platz, FTS5, Zeitzone, Dienstmanager und Isolation. Nur bekannte Zieltypen akzeptieren. Bestehende fremde Dateien, Symlinks oder Mischinstallationen blockieren. Gleicher verifizierter Stand ergibt `unchanged`, andere Version verweist auf Update. Ein fehlender Schutzstore bei vorhandenem Bestand ist keine Neuinstallation.
4. **Anwenden.** `apply_install(plan, approval)` prüft Ziel und Artefakte erneut. Nativ eine private, versionierte Umgebung direkt am endgültigen Pfad aufbauen, da CLI-Skripte absolute Interpreterpfade enthalten können. Erst nach erfolgreichem Smoke-Test den stabilen Programmeinstieg aktivieren. Nur der Betreiber darf Release und Units ändern. Systemweite Dienstkonten und Units als gesonderte, vorab sichtbare Administrationsschritte einrichten. Keine implizite Rechteerhöhung. Ohne vollständige Einrichtung den Zustand `setup_required` anzeigen.
5. **Dienststart.** `service start` steuert den Dienstmanager. Die Units starten jeweils den absoluten, vorinstallierten Einstieg `bloodclaw serve gateway` bzw. `bloodclaw serve worker` im Vordergrund. Keine Rekursion über `service start`, kein Paketmanager beim Start. Kiri verwendet dieselben Rollen in getrennten Images. Erst nach Onboarding, Authentisierung, Recovery und Worker-Handshake bereit melden. Erneuter Aufruf erhält vorhandene Konfiguration, Schlüssel, Skills, Pause und Workspace.

## Wartung und Updates

`plan_update(current, manifest, target) -> UpdatePlan` prüft die tatsächliche Installation, die explizite Zielversion, Plattform, alle Datenbankschemata, Plugin-SDK und Worker-Protokoll. `ops.update.source` ist standardmäßig ungesetzt. Zulässig sind ein lokales, geprüftes Bundle oder ein explizit erlaubtes HTTPS-Ziel. Den Vertrauensanker getrennt von der Quelle verwalten. Fehlende Signatur, unbekannte Herkunft, Versionsrückschritt, ungültige Dateipfade oder nicht unterstützte Migrationssprünge blockieren. Keine Ausführung von Installationshooks aus dem Manifest.

`apply_update(plan, approval)` läuft als separater lokaler Wartungsprozess außerhalb der zu ersetzenden Dienste. Die Bestätigung ist einmalig an Betreiber, Aktion, Installationskennung, Ist- und Ziel-Digest, Konfigurationsrevision und Ablaufzeit gebunden. Bei Drift neu planen. Nur eine Wartungsoperation pro Installation. Keine Datenbanksperre über Download oder Bestätigungsdialog halten.

| Dauerhafter Schritt | Ausführung | Verhalten nach Abbruch |
|---|---|---|
| `staged` | Bundle begrenzt laden, erneut verifizieren, Generation separat bereitstellen. Migration auf isolierter Kopie ohne externe Wirkung proben | Aktive Version bleibt unverändert |
| `quiesced` | Frühere Pause merken, Eingänge und Zeitgeber sperren, Arbeit abbrechen, unklare Wirkungen markieren. Neustart durch Supervisor verhindern und beide Dienste kontrolliert stoppen | Keine ungeklärten Aufträge wiederholen |
| `secured` | Unter exklusivem Besitz frische Sicherung aller Stores und Dateien erzeugen und prüfen. Den endgültigen Kandidaten aus genau diesem Stand migrieren, nie die frühere Probekopie aktivieren | Bei Fehler nur alten, verifizierten Stand starten |
| `verified` | Doctor Deep, Schema-, FTS-, Schutzregister- und Handshake-Prüfung in isolierter Generation. Kein Dispatch, keine echten Kanalverbindungen | Fehler blockiert den Wechsel |
| `switched` | Aktives Paar aus Code und Daten über einen atomar ersetzten Deskriptor wählen. Worker und Gateway mit identischer Generation starten. Betriebsbereitschaft bei weiterhin gesperrten Eingängen prüfen | Vor erster Freigabe auf das vollständige alte Paar zurück, sofern dessen Unverändertheit bewiesen ist |
| `committed` | Commit dauerhaft vermerken, ursprüngliche Pause erhalten. Erst jetzt Eingänge freigeben, Health kontrollieren | Nach möglicher neuer Wirkung niemals automatisch alte Daten zurückspielen. Anhalten und mit Abgleich von Änderungen und Widerrufen wiederherstellen |

Das owner-only Journal unter `maintenance/` liegt außerhalb austauschbarer Generationen und Backups. Es hält Operationskennung, geplanten Schritt, vorheriges und neues Paar sowie letzten bestätigten Schritt, keine Secrets. Vor der Wirkung Absicht und danach Ergebnis atomar mit Datei- und Verzeichnis-fsync sichern. Beim Neustart zuerst Journal und tatsächlichen Deskriptor vergleichen. Widerspruch blockiert Dispatch bis zur lokalen Klärung. Schutzregister und Besitzsperre bleiben generationsübergreifend gleich. Kein Restore einer älteren Widerrufsliste.

**Kiri** — Der Host erstellt einen geprüften Wechselplan für beide Image-Digests und das neue Datenvolume. Bei erforderlicher externer Bedienung `operator_action_required` ausgeben. Nach dem Wechsel setzt derselbe explizite Apply-Aufruf mit erneuter Bestätigung am verifizierten Journalstand fort. Ohne Nachweis des gestoppten Altbestands, korrekter Mounts, passender Generationen und erfolgreicher Health-Prüfung kein Erfolg. Kein Runtime-Socket im Gateway oder Worker.

## Diagnose

`collect_findings(context, deep) -> DoctorReport` funktioniert ohne schreibenden Bootstrap. Jeder Prüfer hat eine Frist. `DoctorReport` enthält `schema_version`, `status`, `checks[]` und `findings[]`. Pro Prüfung `ok|warning|error|skipped` sowie stabilen Grund ausgeben. Befunde enthalten Code, Schweregrad, Komponente, lokalisierten Hinweis und zulässige Reparatur-ID. Keine vollständigen Pfade, Nutzdaten, Konto-IDs, Secret-Werte oder Rohfehler. Exit 0 bei erfolgreicher Prüfung, 1 bei Warnungen, 2 bei blockierenden oder nicht abschließbaren Pflichtprüfungen. Nicht konfigurierte optionale Module dürfen begründet entfallen.

| Bereich | Standard | Zusätzlich mit `--deep` |
|---|---|---|
| Installation | Version, Herkunft, aktives Paar, unvollständiges Journal, freier Platz | Artefakte und Abhängigkeitsbestand mit Manifest vergleichen |
| Gateway | Konfiguration, Rechte, Besitz, Pause, lokaler Dienststatus, Sandbox-Bereitschaft | Tatsächliche Dienstdefinitionen und Isolation gegen das Profil prüfen |
| Speicher | Existenz und Schemastand je Store, WAL-Zustand, Schutzregister | SQLite-Integrität, Fremdschlüssel und tatsächlicher FTS-Inhalt |
| Fähigkeiten | Bindungsmetadaten, lokale Modellpfade, aktive Plugin- und Skill-Generation | Abweichende Paketdigests, inkompatible Indizes, verwaiste Leases und blockierte Jobs |
| Verbindungen | Letzten lokalen Zustand von Kanälen, MCP, SSH und Providern auswerten | Zuordnungen und veraltete Referenzen lokal prüfen. Keine Probeversände, Modellaufrufe, Tresorentsperrungen oder Pluginstarts |

**Snapshot-Vertrag ab Phase 2.** Bei laufendem Gateway für tiefe Prüfungen die SQLite-Backup-API über den autorisierten Besitzer verwenden. Offline nur bei belegtem Stillstand und garantierter Schreibsperre gegen konkurrierenden Start eine private temporäre Kopie einschließlich vorhandener WAL erstellen. Keine kopierte SHM wiederverwenden. Fehlt diese Garantie, Datenprüfung als unvollständig melden. `mode=ro` allein verhindert die Anlage von WAL-Hilfsdateien nicht. Kein `immutable=1` auf veränderlichen Daten. Nur auf der temporären Kopie SQLite-Recovery zulassen. Diagnose erzeugt am Original weder Datenbank noch Lock, Konfiguration, Log oder Migrationsmarker. Temporäre Kopien abschirmen und auch im Fehlerfall entfernen.

**FTS5** — Auf der isolierten, beschreibbaren Kopie `PRAGMA integrity_check` und `PRAGMA foreign_key_check` auswerten. Bei externem Inhalt zusätzlich den echten Abgleich ausführen. Identische Zeilenzahlen beweisen keinen intakten Index.

```sql
INSERT INTO messages_fts(messages_fts, rank) VALUES('integrity-check', 1);
```

**Reparatur** — `plan_repairs(report) -> RepairPlan` zeigt Wirkung, Stillstand, Platzbedarf, Sicherung und Rückweg. Nur explizit ausgewählte Aktionen mit frischer lokaler Bestätigung wie beim Update zulassen. Danach exklusiven Besitz und aktuellen Befund prüfen, Sicherung erstellen und verifizieren. Zunächst ausschließlich einen defekten abgeleiteten FTS-Index bei intakter Quelltabelle und geprüften Triggern per transaktionalem `rebuild` reparieren. Vor Commit denselben FTS-Abgleich wiederholen. Danach neue Diagnose über den regulären Pfad. Zweiter Lauf muss ohne erneute Änderung auskommen. Bei beschädigter Quelldatenbank samt WAL Original bewahren und isolierten Restore empfehlen. Keine automatische Löschung, Änderung von Rechten, Konten, Vertrauensankern oder Freigaben. Kein `--force`.

## Abnahmenachweise

- [ ] `tests/system/test_install_cli.py` startet aus einem leeren Verzeichnis ohne Checkout und ohne globale CLI. Zweitinstallation, abgebrochene Erstinstallation und fremdes Ziel prüfen. Dry-Run hinterlässt keine Änderungen.
- [ ] `tests/system/test_update_cli.py` liefert manipuliertes Bundle, unerreichbare Quelle, identische Version, Downgrade und zu wenig Platz. Vor erfolgreicher Validierung null Dienststopps.
- [ ] `tests/integration/test_maintenance_recovery.py` bricht vor und nach jedem Journalschritt ab. Bei zuvor pausiertem Dienst kein einziger Dispatch. Bei konkurrierendem Restore oder Doctor nur ein Besitzer. Nach Commit keine automatische Rückkehr auf alte Daten.
- [ ] `tests/system/test_doctor_cli.py` prüft Exit-Codes, JSON-Redaktion, Abbruch, fehlende Bestätigung, defekte Config und fehlgeschlagene Sicherung. Bei gestopptem Dienst Dateiliste, Hashes und Änderungszeiten samt WAL vor und nach Diagnose vergleichen. Bei laufendem Dienst unveränderten logischen Zustand und fehlende zusätzliche Schreibaufträge prüfen.
- [ ] `tests/integration/test_doctor_fts.py` erzeugt einen absichtlich veralteten Index bei gleicher Zeilenzahl. Deep meldet den Fehler, Vorschau schreibt nichts, bestätigter Fix stellt MATCH-Treffer wieder her. Fehlende Trigger oder beschädigte Quelle blockieren den Fix.
- [ ] Dienstwechsel nativ und über `tests/live/test_kiri_runtime.py` mit echten getrennten Identitäten nachweisen. Der Kiri-Lauf bleibt opt-in. Ohne Nachweis bleibt die Betriebsfreigabe offen.

## Quellen

Bedienvorbilder sind [OpenClaw Installation](https://docs.openclaw.ai/install), [Update](https://docs.openclaw.ai/cli/update) und [Doctor](https://docs.openclaw.ai/cli/doctor). BloodClaw behält seine strikt lesende Standarddiagnose. Technische Referenzen sind [SQLite WAL](https://www.sqlite.org/wal.html) und [FTS5 integrity-check](https://www.sqlite.org/fts5.html#the_integrity_check_command).
