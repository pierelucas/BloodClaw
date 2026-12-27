# BloodClaw installieren, aktualisieren und prüfen

## 1. Metadaten

| Feld | Festlegung |
|---|---|
| Basis | `45befcc`, [Phase 16](phase-16-operations-recovery.md), AP-16.1 bis AP-16.10 |
| Stand | Geplant. Vorhandenes Python-Paket, CLI und SQLite v4, noch keine installierbare Dienstgeneration |
| Voraussetzungen | Vor produktiver Aktivierung Phasen 1–15 abnehmen. T2 verwendet die Diagnosegrenze aus AP-2.5. T3 benötigt die echte Sicherung aus AP-16.6 und den Restore-Probelauf aus AP-16.7 |
| Daten | Migration 19 für Backup und Restore. Kein zweiter Migrationsstrang für Wartung |
| Nachweise | Installiertes Wheel, CLI-Prozess außerhalb des Checkouts, echter Dienstwechsel nativ und in Kiri, SQLite mit aktiver WAL |

## 2. Ziele und Grenzen

Ein Betreiber kann auf einem leeren Host installieren, eine vorhandene Installation untersuchen, eine konkrete Version prüfen und wechseln sowie genau einen klar abgegrenzten Defekt beheben. Ein abgebrochener Schritt darf weder Doppelbetrieb noch Datenverlust auslösen. Die CLI muss bei defekter Konfiguration und gestopptem Gateway eine verwertbare Diagnose liefern. Kein Selbstupdate durch den Agenten, keine ferngesteuerte Reparatur, keine Paketinstallation beim Dienststart und kein Betrieb mit ungeprüftem Altbestand.

## 3. Verbindliche Quellen

- [Arbeitsregeln](../AGENTS.md), besonders Regeln 1, 5, 11–18 und High-Throughput Mode.
- [Architektur](../ARCHITECTURE.md) §§3, 11.3 und 14 sowie [Design](../DESIGN.md) §§2, 13 und 14 für Besitzgrenzen, CLI und Abnahme.
- [Befehle](../COMMANDS.md), [Roadmap](../BUILD_PLAN.md) Etappe 16, [Migrationsregister](README.md) und [Phase 16](phase-16-operations-recovery.md) §§6–8 für Backup, Recovery und Health.

## 4. Bestand und Lücken

`src/bloodclaw/cli.py:main` registriert bisher `eval run` und `gateway init/status/pause/resume/diagnose`. Der bestehende Diagnosepfad nutzt den schreibenden Bootstrap. `GatewayBootstrap.start()` darf in der neuen Diagnose weder direkt noch über Imports erreicht werden. `Storage.open()` führt Migrationen aus und bleibt für lesende Befunde gesperrt. `pyproject.toml` liefert bereits das Konsolenskript. Den vorhandenen Einstieg erweitern. Ein zweiter CLI-Parser würde Aliase, Fehler und Rechte auseinanderlaufen lassen.

## 5. Dateien und Zuständigkeiten

Aktionen beziehen sich auf den Stand nach den jeweils genannten Vorgängern. AP-16 und T-Pakete teilen dieselben Dateien. Ein in der zugehörigen AP-Änderung bereits angelegter Pfad wird dort erweitert. Vor dem Anlegen auf lokale Entwürfe prüfen.

| Aktion | Pfad | Zuständigkeit |
|---|---|---|
| MODIFY | `src/bloodclaw/cli.py` | Argumente, lokal verifizierter Betreiber, JSON-Ausgabe, Exit-Codes, Alias-Tests |
| MODIFY | `src/bloodclaw/config/{schema,loader,validation}.py` | Typisierte Quelle, Pfadgrenzen, schreibfreie Prüfung über bestehende Validierung |
| MODIFY | `src/bloodclaw/i18n/locales/de.ftl` | Hilfen, Rückfragen, Befundtexte und Maßnahmen über `ops-*` |
| ADD | `src/bloodclaw/ops/release.py` | Strikte Manifestprüfung, versionsgenaue Auflösung und Kompatibilität |
| ADD | `src/bloodclaw/ops/maintenance.py` | Wartungssperre, Planbindung, Journal, Generationenauswahl und Recovery |
| ADD | `src/bloodclaw/ops/{install,update}.py` | Zielprüfung, Installation, Prüfung und kontrollierter Wechsel |
| ADD | `src/bloodclaw/ops/{health,doctor,service,onboard}.py` | AP-16.2–5, getrennte Abfragen, Dienststeuerung und Reparatur |
| ADD | `src/bloodclaw/storage/backup.py`, `src/bloodclaw/ops/{backup,restore}.py` | AP-16.6/7, bereinigte Sicherung und Restore-Probe |
| MODIFY | `src/bloodclaw/gateway/bootstrap.py`, `src/bloodclaw/storage/worker.py` | Besitzprüfung und Dispatch-Sperre vor Migration oder Scheduler-Start |
| MODIFY | `src/bloodclaw/commands/{registry,dispatcher}.py` | Lokale Statusansichten ohne Mutationsargumente |
| ADD | `deploy/build_bundle.py`, `deploy/README.md` | Offline-Bundle aus Lockfile erzeugen, getrennte Signaturübergabe und Erstprüfung dokumentieren |
| ADD | `deploy/native/bloodclaw-{gateway,worker}.service`, `deploy/kiri/{gateway.container,worker.container,bloodclaw.compose.yaml}` | Getrennte Prozessrollen und überprüfbare Versionsbindung aus AP-16.9 |
| MODIFY | `pyproject.toml`, `uv.lock` | Genutzte Laufzeitbibliotheken für Versionsprüfung, Signaturprüfung und Backup explizit sperren |

Die unter T1–T5 benannten Testpfade sind ADD, vorhandene AP-Tests werden erweitert. Die Produktionsmodule dürfen Tests oder Testschlüssel nicht importieren.

## 6. Datenmodelle und Schnittstellen

### 6.1 Typverträge

Die folgenden Signaturen sind Zielverträge in Python 3.12. Datenklassen sind immutable. Pfade, Digests und Handles in internen Typen gelangen nur über explizite Ausgabeprojektionen an die CLI. `HealthState`, `CheckResult`, `DoctorFinding` und `DoctorReport` kommen einmalig aus Phase 16 §6.3.

```python
type Target = Literal["native", "kiri"]
type Action = Literal["install", "update", "repair", "restore"]
type Step = Literal["staged", "quiesced", "secured", "verified", "switched", "committed"]

@dataclass(frozen=True, slots=True)
class Artifact:
    path: str
    size_bytes: int
    sha256: str

@dataclass(frozen=True, slots=True)
class StoreRange:
    name: Literal["gateway", "cron", "sop", "protection"]
    minimum: int
    target: int

@dataclass(frozen=True, slots=True)
class ReleaseManifest:
    format_version: int
    version: str
    python_requires: str
    platform: str
    lock_sha256: str
    stores: tuple[StoreRange, ...]
    artifacts: tuple[Artifact, ...]
    gateway_image: str | None
    worker_image: str | None
    worker_protocol: int
    plugin_sdk: str

@dataclass(frozen=True, slots=True)
class Generation:
    code_id: str
    data_id: str
    release_digest: str

@dataclass(frozen=True, slots=True)
class PlanBinding:
    action: Action
    installation_id: str
    previous: Generation | None
    target_digest: str
    config_revision: str
    plan_digest: str

@dataclass(frozen=True, slots=True, repr=False)
class LocalApproval:
    binding: PlanBinding
    operator_uid: int
    deadline_monotonic: float
    nonce: str

@dataclass(frozen=True, slots=True)
class InstallPlan:
    binding: PlanBinding
    target: Target
    root: Path
    required_bytes: int
    actions: tuple[str, ...]

@dataclass(frozen=True, slots=True)
class UpdatePlan:
    binding: PlanBinding
    candidate: Generation
    migrations: tuple[StoreRange, ...]
    was_paused: bool
    required_bytes: int
    actions: tuple[str, ...]

@dataclass(frozen=True, slots=True)
class RepairPlan:
    binding: PlanBinding
    actions: tuple[Literal["fts_rebuild"], ...]
    source_revision: str
    requires_offline: bool

@dataclass(frozen=True, slots=True)
class JournalEntry:
    operation_id: str
    binding: PlanBinding
    candidate: Generation | None
    step: Step
    phase: Literal["intent", "done"]
    backup_ref: str | None
    was_paused: bool
    was_running: bool

def verify_release(bundle: Path, target: Target, trust_root: Path) -> ReleaseManifest: ...
def plan_install(bundle: Path, target: Target, root: Path) -> InstallPlan: ...
def apply_install(plan: InstallPlan, approval: LocalApproval) -> int: ...
def plan_update(current: Generation, manifest: ReleaseManifest, target: Target) -> UpdatePlan: ...
def apply_update(plan: UpdatePlan, approval: LocalApproval) -> int: ...
def recover_operation(entry: JournalEntry, active: Generation | None) -> str: ...
```

Der lokale Wartungskontext hält verifizierte Bundle-Handles, aufgelöste Zielpfade, Uhr, Dienstadapter, Store-Adapter und eine Einmalbestätigung. `plan_repairs(report)` arbeitet nur auf dem frisch im selben Kontext erstellten Bericht. Niemals einen vom Nutzer gelieferten Bericht als Autorisierung lesen. Nach einer Vorschau stets neu planen.

### 6.2 Prüfung vor dem ersten Schreibzugriff

1. `manifest.json` als UTF-8 mit maximal 1 MiB und höchstens 4096 Artefakten einlesen. Signatur der unveränderten Bytes mit der etablierten Ed25519-Implementierung aus `cryptography` und einem außerhalb des Bundles installierten öffentlichen Schlüssel prüfen. Ein Release signiert der Herausgeber getrennt vom Build. Kein privater Schlüssel im Checkout oder auf dem Zielhost.
2. Nur Format 1 akzeptieren. Doppelte JSON-Schlüssel, unbekannte Felder, boolesche Zahlenwerte, negative Größen und ungültige Digests ablehnen. Jeder Store genau einmal, `0 <= minimum <= target`. Für Kiri beide Image-Referenzen mit festem SHA-256-Digest verlangen. Für Native beide Image-Felder null. Plattform, Python-Version und Wheel-Tags mit der Ziellaufzeit vergleichen.
3. Artefaktliste muss alle Nutzdateien genau einmal enthalten. Nur normalisierte relative POSIX-Pfade unter der geprüften Wurzel zulassen. Absolute Namen, leere Komponenten, Punktsegmente, Backslashes, doppelte Ziele, Links und Spezialdateien ablehnen. Größe beim Streamen begrenzen. Vor Nutzung Inhalt und Größe über denselben geöffneten Dateideskriptor prüfen. Bei Austausch zwischen Planung und Anwendung abbrechen.
4. Version mit `packaging.version.Version` vergleichen. Gleiche Version und gleicher Digest ergibt keine Änderung. Gleiche Version mit fremdem Digest sperren. Fehlende oder ältere Version, unpassende Plattform, fehlende Migration oder nicht verifizierbarer Schutzstore blockiert die Anwendung. Für die gemeinsame Schutzdatenbank nur exakt kompatible Versionen akzeptieren. Sie wird beim Wechsel weder geklont noch zurückgestuft.
5. Pro betroffenem Dateisystem die Summen aus Artefaktgrößen, entpackter Installation, Probekopie, endgültiger Datenkopie und Sicherung vorab prüfen. Platz vor der Umschaltung erneut prüfen. Unbekannte Obergrenze oder Platzmangel blockiert die Mutation. Niemals automatisch alte Generationen löschen, um Platz zu schaffen.
6. Plan aus validierten, deterministisch sortierten Feldern einschließlich Aktion, Zielart, aufgelösten Wurzeln, Quell- und Zielstand, Maßnahmen und relevanten Revisionen bilden. Den Plan-Digest selbst aus der Berechnung ausnehmen. Bestätigung nur vom lokal verifizierten Betreiber am TTY, Standardantwort Abbruch. Einmalig, 120 Sekunden ab Bestätigung, gebunden an den aktuellen Prozess. Vor Ausführung unter Wartungssperre erneut vergleichen und konsumieren. Kein Warten auf Benutzereingaben unter einer Sperre. Fortsetzung nach Prozesswechsel braucht neue Zustimmung.

### 6.3 CLI und Fehlervertrag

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

`install` verwendet im Bootstrap-Beispiel ausschließlich das verifizierte Bundle im aktuellen Verzeichnis. Nach der Installation liest der stabile Einstieg den aktiven Deskriptor. `update status` braucht weder Quelle noch funktionierendes Gateway. `--fix` impliziert Deep. `--dry-run` bei Doctor setzt `--fix` voraus. `--json` ist für lesende Operationen einschließlich Vorschauen zulässig. Unvollständige Ziele, widersprüchliche Optionen und zusätzliche Argumente vor jedem Store-Zugriff ablehnen. Der Alias `gateway diagnose` akzeptiert keine Reparaturoptionen.

| Exit | Bedeutung | Beispiele |
|---|---|---|
| 0 | vollständig, auch unveränderter Stand oder verfügbares Update | `ok`, `unchanged`, `update_available` |
| 1 | verwertbarer Befund mit Handlungsbedarf | `update_source_unset`, `setup_required`, `operator_action_required`, `fts_index_mismatch` bei nachweislich intakter Quelle |
| 2 | ungültiger Aufruf, abgelehnte Änderung, Blocker oder nicht beweisbare Pflichtprüfung | `invalid_arguments`, `release_untrusted`, `schema_incompatible`, `space_insufficient`, `maintenance_busy`, `plan_stale`, `doctor_confirmation_missing`, `backup_verification_failed`, `recovery_required` |

Bei mehreren Befunden gilt die höchste Stufe. Die Integritätsprüfung unterscheidet einen nachgewiesenen Indexfehler von einer nicht abschließbaren Prüfung. Letztere blockiert jeden Fix. Health behält seine eigenen Codes nach AP-16.4. Bei JSON auch Parserfehler als genau ein Objekt ausgeben. Beispiel für eine abgeschlossene Einzelprüfung mit Warnung im Doctor-Bericht

```json
{
  "schema_version": 1,
  "status": "warning",
  "checks": [{"component":"messages_fts","status":"warning","reason_code":"fts_index_mismatch"}],
  "findings": [{"component":"messages_fts","severity":"warn","code":"fts_index_mismatch","message_key":"ops-fts-mismatch","repair_id":"fts_rebuild"}]
}
```

Der vollständige Lauf enthält alle registrierten Prüfungen. Für Installations- und Updatevorschauen lautet die Projektion `schema_version, action, status, code, target, current_version, target_version, required_bytes, actions, restart_required`. Fehlende Werte explizit null. Keine Serialisierung der internen Planobjekte.

## 7. Persistenz und Migration

Keine zusätzliche Migration. Die drei operativen Datenbanken verwenden die Register aus [README §6](README.md), das Schutzregister bleibt außerhalb der wechselbaren Daten. AP-16.1 besitzt Version 19. Ein Wartungsjournal in der zu wechselnden Datenbank ginge bei einem Rollback verloren. Deshalb verwaltet ausschließlich der lokale Wartungsprozess die folgenden Dateien.

| Relativ zum stabilen Installationsstamm | Eigentümer und Invariante |
|---|---|
| `maintenance/operation.lock` | Dauerhafter regulärer Sperrpfad für Install, Update, Fix und Restore. Ein exklusiver Besitzer. Niemals per Löschen übernehmen |
| `maintenance/active.json` | Einzige Zuordnung von Code und Daten. Formatversion, Installationskennung, Zielart und ein `Generation`-Paar. Dienstidentitäten dürfen nur die benötigte Zuordnung lesen |
| `maintenance/operation.json` | Formatversion und letzter `JournalEntry`. Nur der Betreiber schreibt. Keine wiederverwendbare Freigabe |
| `releases/<code_id>/` | Unveränderliche verifizierte Release-Dateien. Der Worker erhält nur seine Laufzeit |
| `data/<data_id>/` | Eindeutige Generation der Gateway-Daten mit Manifest. Extern konfigurierte Workspaces vor einem automatischen Wechsel auf vollständige Abdeckung prüfen |

IDs sind lokal erzeugte opake Verzeichnisnamen ohne Separatoren. Root, Sperrdateien und Journal dürfen nicht über Symlinks erreichbar sein. Verzeichnisse privat anlegen, Betreiberdateien mit 0600. Rollenbezogene Lesezugriffe für Dienste gezielt einrichten. Die Gateway-Besitzsperre aus AP-2.6 bleibt separat und über alle Generationen stabil. Reihenfolge bei Wartung ist Operation sperren, laufenden Besitzer kontrolliert stoppen, Freigabe der Gateway-Sperre nachweisen, dann offline schreiben. Beim Start unter Besitzsperre das Journal vor jedem Dispatch prüfen. Ein gesperrter Kandidat darf nur die lokale Bereitschaftsprobe durchführen. Er darf keine externen Aktionen starten.

**Upgrade aus einem Checkout ohne Deskriptor.** Vorhandene Daten ohne verifizierbare Installationszuordnung als `unmanaged_installation` melden. Kein automatischer Import oder Löschen. Bei Neuinstallation ohne Daten zuerst das Schutzregister erzeugen. Bei vorhandenem Datenbestand ohne Schutzregister gilt `revocation_store_missing`. Ein erfolgloses Onboarding ist keine Berechtigung, ein fehlendes Schutzregister zu ersetzen.

## 8. Ausführungspakete

| Paket | Dateien unter `src/bloodclaw/` | Lieferumfang und Abhängigkeit |
|---|---|---|
| T1 | `ops/release.py`, `ops/maintenance.py` | Nach AP-16.1 die gemeinsame Releaseprüfung, das Journal und den lokalen Autorisierungsweg erstellen |
| T2 | `ops/doctor.py`, `cli.py` | AP-16.5 nach Health. Nur lesende Prüfungen unabhängig von Backup implementieren |
| T3 | `ops/backup.py`, `ops/restore.py`, `ops/doctor.py` | AP-16.6 und 16.7 abschließen, dann den Fix-Pfad freischalten. Keine Attrappe für die Sicherung |
| T4 | `ops/install.py`, `ops/service.py`, `cli.py` | Nach Dienstdefinitionen und Wiederanlauf aus AP-16.9/10 den Einstieg von außerhalb des Checkouts nachweisen |
| T5 | `ops/update.py`, `cli.py` | AP-16.8 liefert früh die Prüfung. Erst nach T1–T4 folgt der Wechsel für beide Betriebsarten |

Jedes Paket registriert Befehle und i18n-Schlüssel zusammen mit dem ausführbaren Handler. AP-16.3 liefert Routing und verfügbare Dienstaktionen. Spätere Aliase werden erst mit ihrem jeweiligen Ziel registriert.

### T1 · Release verifizieren und Wartung koordinieren

- **T1.1** — In `deploy/build_bundle.py` aus einem sauberen Stand für genau eine Plattform Wheel, vollständige Abhängigkeiten und Manifest erzeugen. Build ohne Signaturschlüssel durchführen. Das extern signierte Ergebnis nochmals mit `ops/release.py` prüfen. Erst ein vollständig verifiziertes Paket darf als Quelle erscheinen.
- **T1.2** — In `ops/maintenance.py` Planbindung, exklusiven Besitz und atomare Deskriptorwechsel implementieren. Journalversion und Dateifelder vor Interpretation prüfen. Einen Abbruch nach jeder Dateisystemwirkung injizierbar machen. Den ersten Nutzer über den lesenden Pfad von `update status` und `update check` anbinden. Wartende Schreibpfade erst im Paket ihres Aufrufers liefern.
- **Nachweis** — `tests/component/test_release_manifest.py` prüft falsche Plattform, fremden Schlüssel, doppelten Eintrag, geändertes Wheel und manipulierte Größen. `tests/integration/test_maintenance_lock.py` startet zwei Prozesse gegen denselben Stamm. Genau einer erhält die Sperre. Beendigung des ersten Prozesses darf den Pfad nicht ersetzen.

### T2 · Doctor ohne Bootstrap

- **T2.1** — `cli.py` verzweigt vor `GatewayBootstrap.start` zu `ops/doctor.py`. Prüfer in fester Reihenfolge nach dem [Diagnosevertrag](#diagnose) ausführen. Timeout je lokaler Schnellprüfung 2 Sekunden, Deep je Store 60 Sekunden als anfängliche Planwerte. Zeit über injizierte monotone Uhr messen. SQLite-Prüfungen im getrennten Worker mit Abbruchsignal ausführen.
- **T2.2** — Wenn Config ungültig ist, keine daraus abgeleiteten Pfade öffnen. Installationsprüfung trotzdem fortsetzen. Fehlende Voraussetzungen pro abhängiger Prüfung mit `prerequisite_failed` melden. Einen unerreichbaren Dienst niemals automatisch starten. Keine vollständigen Exceptions ausgeben. `/doctor` und `gateway diagnose` sehen ausschließlich den lesenden Handler.
- **Nachweis** — `tests/component/test_ops_doctor.py` prüft Timeout, fehlenden Treiber, ungültige Quelle und sichere Redaktion. `tests/system/test_doctor_cli.py` startet das installierte Skript bei gestopptem und laufendem Gateway. Dieselben Fehlercodes in Text und JSON, genau ein JSON-Objekt, keine ausgehenden Netzwerkverbindungen.

### T3 · Sichere Sicherung und eng begrenzter Fix

- **T3.1** — `storage/backup.py` sichert den eingefrorenen Stand nach AP-16.6. Nur die private Arbeitskopie bereinigen. Für die Buch-Epoche gilt zusätzlich [AP-15.7](phase-15-plugin-development.md). Für den Zielstand v19 müssen mindestens die folgenden Operationen in einer Transaktion stattfinden. Andere Schemaversionen nur über einen geprüften versionsspezifischen Projektor verarbeiten. Keine Übernahme unbekannter Berechtigungstabellen.

```sql
UPDATE approval_requests SET status='expired' WHERE status IN ('pending','granted');
DELETE FROM channel_approvals;
DELETE FROM otp_challenges;
DELETE FROM plugin_development_grants;
UPDATE plugin_proposals SET state='cancelled', revision=revision+1
WHERE state IN ('ready','running');
```

- Nur unveränderliche Entscheidungsnachweise dürfen verbleiben. Der Dispatcher darf daraus keine Berechtigung rekonstruieren. Laufende Freigaben, Verbindungsdaten und andere Einmalnachweise nach dem jeweiligen Fachvertrag ausschließen. Nach Commit in eine frische, kompakte SQLite-Datei exportieren, damit gelöschte Werte nicht auf freien Seiten der Kopie mitreisen. Nur diese Datei ohne WAL/SHM hashen und archivieren. Bei einer tatsächlich erkannten defekten Indexstruktur keine ungesicherte Reparatur erzwingen.
- **T3.2** — `ops/restore.py` prüft das Archiv in einer leeren privaten Wurzel. Bei älteren Archiven mit Grant-Zeilen diese gegen das aktuelle Schutzregister prüfen und anschließend auch nicht widerrufene Grants aus der Restore-Kopie entfernen. Offene Freigaben dürfen nach Restore weder ausführbar noch beantwortbar sein. Bei fehlender Schutz-DB keine Anwendung.
- **T3.3** — `ops/doctor.py` prüft vor der Freigabe, ob ausschließlich der externe FTS-Index betroffen ist. Nach Bestätigung über den Wartungsprozess Schreibzugriffe sperren. Quelle und Trigger erneut prüfen. Die Sicherung muss entschlüsselbar sein, mit dem Manifest übereinstimmen und den vollständigen Quelltextbestand enthalten. Bei einer bekannten FTS-Abweichung die Wiederherstellbarkeit durch Neuaufbau ausschließlich in der isolierten Restore-Probe belegen. Erst danach das Original im exklusiven Wartungsfenster reparieren.
- **T3.4** — Unter Transaktion `INSERT INTO messages_fts(messages_fts) VALUES('rebuild')` und den vollständigen [Inhaltsabgleich](#diagnose) ausführen. Bei Fehler zurückrollen. Ein unterbrochener Fix startet mit neuer Diagnose. Ist das Ergebnis sauber, nur den Abschluss nachholen. Andernfalls neue Zustimmung einholen. Vorherigen Pause- und Dienstzustand erhalten.
- **Nachweis** — `tests/integration/test_backup_restore.py` prüft unveränderte Live-Grants, keine aktiven Grant-Zeilen im Archiv und null reaktivierte Grants nach Restore. `tests/integration/test_doctor_fts.py` vergleicht Quellzeilen vor und nach Fix, erzwingt einen Abbruch vor Commit und weist beim zweiten erfolgreichen Lauf null Änderungen nach.

### T4 · Installation und Dienststart

- **T4.1** — `ops/install.py` stellt bei der [Erstinstallation](#erstinstallation) die unveränderliche Generation bereit. Die Zielumgebung mit denselben Offline- und Hash-Bedingungen wie das Bootstrap-Paket erzeugen. Keine Übernahme der temporären Bootstrap-Umgebung. Der dauerhafte Einstieg wählt über den Deskriptor die installierte CLI. Nach Entfernen des Bootstrap-Verzeichnisses müssen `--help`, `doctor` und `onboard` funktionieren.
- **T4.2** — `ops/service.py` trennt Vordergrundprozesse von Manager-Aktionen. `serve` ist ein interner CLI-Einstieg für die konfigurierte Dienstidentität, kein Slash-Befehl. Worker darf weder Betreiberjournal noch Datenvolume benötigen. Der Host wählt seine Version und prüft beim Handshake Protokoll und Digest. Bindung des ersten Betreibers nur lokal.
- **T4.3** — Erstinstallation durchläuft `staged → verified → switched → committed` mit leerem Vorgänger. Bei Abbruch ohne aktiven Deskriptor ausschließlich eigene unvollständige Generation nach Bestätigung verwerfen oder neu verifizieren. Bei bestehendem Deskriptor niemals neu initialisieren. Dienst und Onboarding separat abschließen.
- **Nachweis** — `tests/system/test_install_cli.py` prüft unbekanntes Ziel, Dry-Run, fehlende Rechte, Wiederholung und Installation ohne Checkout. `tests/system/test_deploy_native.py` prüft getrennte UIDs, kein rekursives Starten und fehlende Isolation. Fehlende Dienstumgebung als offenen Nachweis ausweisen.

### T5 · Update und Wiederanlauf

- **T5.1** — `ops/update.py` nutzt T1 für Quelle und Kompatibilität. `status` meldet ausschließlich den lokal belegten Zustand. Für `check` und Vorschau kein Paket herunterladen. Für `apply` das Ziel erneut auflösen und die Identität des Artefakts vor dem Dienststopp prüfen.
- **T5.2** — Die Schritte aus [Wartung und Updates](#wartung-und-updates) in `ops/maintenance.py` ausführen. Jede Migration über den zentralen Registry-Pfad. Keine neue Gesamt-DB und kein Upgrade auf dem aktiven Quellbestand. Zustände laufender Tools und ausstehender Kostenbuchungen konservativ behandeln. Der Schutzstand hat Vorrang vor allen Kopien.
- **T5.3** — `gateway/bootstrap.py` prüft beim Neustart zuerst den aktiven Deskriptor, das Journal und den Auftrag des Dienstmanagers. Ein wartendes Journal erlaubt keinen normalen Dispatch. Bei `was_running=false` nach lokaler Probe kontrolliert stoppen. Bei `was_paused=true` die Pause auch nach erfolgreichem Wechsel beibehalten.
- **Nachweis** — `tests/system/test_update_cli.py` überprüft Herkunft und Kompatibilität, `tests/integration/test_maintenance_recovery.py` die Abbruchmatrix in §9, `tests/live/test_kiri_runtime.py` die Übergabe an die echte Laufzeit.

## 9. End-to-End-Abläufe

### 9.1 Erfolgsfall und Fehlerfälle

1. **Neuer Host** — Unabhängig geprüftes Bundle → temporäre CLI → Vorschau → Zustimmung → dauerhafter Einstieg → Onboarding → getrennte Dienste → Health. Erneut installieren und bestehende Bindung und Config vergleichen.
2. **Bestehender Host** — Status → Quellenprüfung → Vorschau → erneute Prüfung mit Zustimmung → Wartungsjournal → Dienstwechsel → Health und Doctor. Der alte Dienst bleibt bis zur erfolgreichen Vorprüfung verfügbar.
3. **Fehlerhafte Quelle** — Manifest passt, ein Paket weicht ab. Mit `release_untrusted` vor dem ersten Dienststopp abbrechen. Der vorherige Deskriptor bleibt bytegleich.
4. **Abbruch** — SIGINT vor dem ersten Commit beendet die Vorschau. Danach den aktuellen atomaren Schritt abschließen oder zurückrollen und den letzten nachweisbaren Zustand hinterlassen. Kein automatischer Neustart der zu ersetzenden Generation bei ungeklärtem Besitzer.
5. **Neustart** — Eintrag lesen und mit dem tatsächlich aktiven Paar vergleichen. `intent` bedeutet mögliche Wirkung. Wenn der alte Deskriptor aktiv ist, keinen Wechsel unterstellen. Bei neuem Deskriptor die isolierte Prüfung fortführen. Fremdes Paar oder beschädigtes Journal blockiert beide Dienste mit `recovery_required`.

### Erstinstallation

1. **Start ohne vorhandene CLI.** Im Release-Build aus dem geprüften Commit mit gesperrten Laufzeitabhängigkeiten ein Wheel, plattformspezifische Offline-Wheels, eine gehashte Anforderungsliste und ein Manifest erzeugen. Das Manifest enthält Plattform, Python-Bereich, Versionsnummer, Dateigrößen, Digests, Lockfile-Digest, unterstützte Quell- und Zielschemata je Store sowie die beiden Kiri-Image-Digests. Die erforderlichen Backup-Abhängigkeiten mitliefern. Keine Dev-Gruppen oder veränderlichen Image-Tags. Unter `deploy/` die Prüfung mit einem unabhängig bezogenen Vertrauensanker und die folgenden Bootstrap-Schritte dokumentieren. Ohne verifizierten Herausgeber keinen Code aus dem Bundle ausführen.
2. **Lokaler Einstieg.** In einem leeren privaten Arbeitsverzeichnis des Betreibers das verifizierte Bundle bereitstellen. Python ≥3.12 und `uv` voraussetzen. Vor dem ersten Aufruf mit einem bereits vertrauenswürdigen, extern bereitgestellten Prüfprogramm Signatur, Dateiliste und Hashes einschließlich `runtime.txt` und aller Wheels prüfen. Der Release-Build liefert eine dokumentierte Prüfanweisung und einen negativen Test mit ausgetauschtem Wheel. Das folgende Beispiel setzt ein signiertes, bereits geprüftes Offline-Bundle mit vollständiger gepinnter Liste einschließlich BloodClaw voraus. Im Release-Test Netzwerk sperren.

   ```bash
   uv venv --offline --python 3.12 .bootstrap
   uv pip install --python .bootstrap/bin/python --offline --no-index --only-binary :all: --find-links wheels --require-hashes -r runtime.txt
   .bootstrap/bin/bloodclaw install --target native --dry-run
   .bootstrap/bin/bloodclaw install --target native
   ```

3. **Plan.** `plan_install(bundle, target, root) -> InstallPlan` ermittelt Ist-Zustand, Schreibrechte, Platz, FTS5, Zeitzone, Dienstmanager und Isolation. Nur bekannte Zieltypen akzeptieren. Bestehende fremde Dateien, Symlinks oder Mischinstallationen blockieren. Gleicher verifizierter Stand ergibt `unchanged`, andere Version verweist auf Update. Ein fehlender Schutzstore bei vorhandenem Bestand ist keine Neuinstallation.
4. **Anwenden.** `apply_install(plan, approval)` prüft Ziel und Artefakte erneut. Nativ eine private, versionierte Umgebung direkt am endgültigen Pfad aufbauen, da CLI-Skripte absolute Interpreterpfade enthalten können. Erst nach erfolgreichem Smoke-Test den stabilen Programmeinstieg aktivieren. Nur der Betreiber darf Release und Units ändern. Systemweite Dienstkonten und Units als gesonderte, vorab sichtbare Administrationsschritte einrichten. Keine implizite Rechteerhöhung. Ohne vollständige Einrichtung den Zustand `setup_required` anzeigen.
5. **Dienststart.** `service start` steuert den Dienstmanager. Die Units starten jeweils den absoluten, vorinstallierten Einstieg `bloodclaw serve gateway` bzw. `bloodclaw serve worker` im Vordergrund. Keine Rekursion über `service start`, kein Paketmanager beim Start. Kiri verwendet dieselben Rollen in getrennten Images. Erst nach Onboarding, Authentisierung, Recovery und Worker-Handshake bereit melden. Erneuter Aufruf erhält vorhandene Konfiguration, Schlüssel, Skills, Pause und Workspace.

### Wartung und Updates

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

### Diagnose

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

## 10. Prüfstrategie

Am Paketende nur die im jeweiligen Nachweis genannten Fälle laufen lassen. Beispiel für die Reparaturgrenze

```bash
uv run --locked pytest -q -m "not live" tests/integration/test_doctor_fts.py
```

SQLite mit echten Dateien und WAL betreiben, zweimal öffnen und danach Fremdschlüssel und Integrität prüfen. Für zuverlässige Fehlersimulationen Uhr, Transport, freien Platz und Abbruchpunkt injizieren. Externe Dienste simulieren. Native Dienstkonten nur in isolierter Testumgebung verwenden. Kiri bleibt opt-in. Die vollständige Offline-Suite, Typprüfung und Replay bei PR-Abschluss gemäß [Prüfmatrix](../BUILD_PLAN.md#prüfungen-und-rückweg-je-pr) der CI überlassen. Keine Erfolgsmeldung für nicht ausgeführte Live-Prüfungen.

## 11. Nachweise an der Nutzergrenze

| Nutzeraktion | Grenze und Umgebung | Erwartung | Beleg |
|---|---|---|---|
| Paket lokal installieren | Wheel außerhalb des Repos, offline | Unabhängig vom Bootstrap-Verzeichnis lauffähig. Zweitlauf unverändert | Prozessstatus, Digestvergleich und Startpfad |
| Aus TUI `/doctor --fix` oder `/update apply` senden | Textual 80×24 und 120×40 | Kein schreibender Aufruf, lokalisierter Hinweis | Renderertext und null Aufrufe des Wartungsprozesses |
| Doctor bei ungültiger Konfiguration ausführen | Installierte CLI, kein Gateway | Exit 2, JSON ohne Rohdaten, keine Dateianlage im Bestand | stdout parsen und Dateibaum vergleichen |
| FTS reparieren | CLI und reale WAL-Datenbank | Nur nach Zustimmung und Sicherungsprobe. Kein geänderter Quelltext | MATCH, Quellhash und neuer Deep-Bericht |
| Defektes Release anwenden | Dienst läuft, falscher Digest | Kein Stop und kein Wechsel | Manager-Ereignisse und aktive Generation |
| Während Wechsel abbrechen | Echte Subprozesse, jede Kombination aus Schritt und intent/done | Eindeutiger Zustand oder gesperrter Dispatch | Journal, aktive Zuordnung und Startzähler |
| Kiri-Paar wechseln | Betreiberhost und echte Container | Zwei passende Digests, nur eine Gateway-Generation, keine Freigabe bei Mischstand | Redigiertes Start- und Health-Protokoll |

## 12. Definition of Done

### Abnahmenachweise

- [ ] `tests/system/test_install_cli.py` startet aus einem leeren Verzeichnis ohne Checkout und ohne globale CLI. Zweitinstallation, abgebrochene Erstinstallation und fremdes Ziel prüfen. Dry-Run hinterlässt keine Änderungen.
- [ ] `tests/system/test_update_cli.py` liefert manipuliertes Bundle, unerreichbare Quelle, identische Version, Downgrade und zu wenig Platz. Vor erfolgreicher Validierung null Dienststopps.
- [ ] `tests/integration/test_maintenance_recovery.py` bricht vor und nach jedem Journalschritt ab. Bei zuvor pausiertem Dienst kein einziger Dispatch. Bei konkurrierendem Restore oder Doctor nur ein Besitzer. Nach Commit keine automatische Rückkehr auf alte Daten.
- [ ] `tests/system/test_doctor_cli.py` prüft Exit-Codes, JSON-Redaktion, Abbruch, fehlende Bestätigung, defekte Config und fehlgeschlagene Sicherung. Bei gestopptem Dienst Dateiliste, Hashes und Änderungszeiten samt WAL vor und nach Diagnose vergleichen. Bei laufendem Dienst unveränderten logischen Zustand und fehlende zusätzliche Schreibaufträge prüfen.
- [ ] `tests/integration/test_doctor_fts.py` erzeugt einen absichtlich veralteten Index bei gleicher Zeilenzahl. Deep meldet den Fehler, Vorschau schreibt nichts, bestätigter Fix stellt MATCH-Treffer wieder her. Fehlende Trigger oder beschädigte Quelle blockieren den Fix.
- [ ] Dienstwechsel nativ und über `tests/live/test_kiri_runtime.py` mit echten getrennten Identitäten nachweisen. Der Kiri-Lauf bleibt opt-in. Ohne Nachweis bleibt die Betriebsfreigabe offen.

Die Abnahme verlangt alle Nachweise T1–T5 sowie B1, B2 und B10–B12 in Phase 16. Jede Zeile erst nach einer Prüfung am genannten Eingang ausfüllen.

| Paket | Revision | Befehl und Umgebung | Erwartung und beobachtetes Ergebnis | Beleg oder Blocker |
|---|---|---|---|---|
| T1 Release und Besitz | offen | offen | offen | offen |
| T2 Diagnose | offen | offen | offen | offen |
| T3 Sicherung und Fix | offen | offen | offen | offen |
| T4 Installation | offen | offen | offen | offen |
| T5a nativer Wechsel | offen | offen | offen | offen |
| T5b Kiri-Wechsel | offen | offen | offen | Live-Nachweis erforderlich |

**Offene Freigabevoraussetzungen** — Der Projektbetreiber muss den unabhängigen Vertrauensanker, das Herausgabeverfahren und die unterstützten Zielplattformen vor dem ersten echten Release bereitstellen. Testschlüssel eignen sich ausschließlich für isolierte Test-Bundles. Kiri-Definitionen und Hostübergabe bleiben bis zum ausgeführten Lauf auf der Zielversion offen.

## 13. Rückweg und Übergabe

Planänderungen per Revert zurücknehmen. Bei der späteren Implementierung vor dem ersten Dispatch nur auf ein nachweislich unverändertes, kompatibles Paar zurückschalten. Nach möglicher Wirkung beide Stände sichern, Schreibzugriffe sperren und AP-16.7 mit aktuellem Widerrufs- und Löschstand anwenden. Keine automatische Rückmigration. Bei ausgelassenen Nachweisen die betroffene Betriebsart offen lassen.

Bei Übergabe die geänderten Module, tatsächlich ausgeführten Befehle, Revision, Umgebung, erwartete und beobachtete Ergebnisse, Restrisiko und Rückweg je Paket nennen. CLI-Hilfe, deutsche Katalogtexte, [Phase 16](phase-16-operations-recovery.md), Architektur §14, Design §§2 und 14 sowie die englische README nur für nachgewiesene Funktionen aktualisieren.

### Externe Quellen

Bedienvorbilder sind [OpenClaw Installation](https://docs.openclaw.ai/install), [Update](https://docs.openclaw.ai/cli/update) und [Doctor](https://docs.openclaw.ai/cli/doctor). BloodClaw behält seine strikt lesende Standarddiagnose. Technische Referenzen sind [SQLite WAL](https://www.sqlite.org/wal.html) und [FTS5 integrity-check](https://www.sqlite.org/fts5.html#the_integrity_check_command).
