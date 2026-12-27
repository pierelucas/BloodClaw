# Phase 16 — Betrieb, Wiederherstellung und Freigabe

## 1. Metadaten

| Feld | Wert |
|---|---|
| Phase | 16 — Betrieb, Wiederherstellung und Freigabe |
| Ist-Status | Roadmap offen ([BUILD_PLAN.md](../BUILD_PLAN.md) Umsetzungsstand, Zeile „16 · Betrieb, Wiederherstellung und Freigabe“). Versionierter Bestand: `src/bloodclaw/cli.py` (`main`, `_cmd_gateway_init/status/pause/resume/diagnose`, `DEFAULT_CONFIG`), `src/bloodclaw/gateway/bootstrap.py` (`GatewayBootstrap` mit Lockfile-Besitznahme, `Readiness`, `diagnose`), `src/bloodclaw/storage/worker.py` (WAL-Modus). `deploy/` und `src/bloodclaw/ops/` existieren nicht. `BUILD_PLAN.md` bleibt bei allen zukünftigen Implementierungs-PRs unverändert; Fortschritt wird ausschließlich in den first_build-Checklisten und PR-Nachweisen geführt. |
| Voraussetzungen (erwartete Nachweise) | **Alle** Phasen 1→15 abgeschlossen ([README §3](README.md); `BUILD_PLAN.md`: „Betriebsfreigabe: 16 nach allen Etappen“). Diese Phase ist die Gesamtabnahme: Sie setzt die Definition of Done jeder Vorgängerphase voraus und führt fehlende Live-/Kiri-Nachweise als blockierend. Nachweis je Vorgänger: erfüllte Definition of Done der jeweiligen Phasendatei. |
| Reservierte Migration | **19** in `gateway.sqlite`: „Backup-/Restore-Manifeste und Wiederherstellungsentscheidungen“ ([README §6](README.md)). |
| Äußerste Produktionsgrenze | (a) Betriebssystem-Dienste (systemd-Units bzw. Kiri-Container) für Gateway und Worker; (b) CLI-Prozesse `bloodclaw install/onboard/service/health/doctor/backup/update` inklusive Exit-Codes; (c) Backup-Archive und isolierte Restore-Verzeichnisse; (d) die getrennte Schutzdatenbank `protection/revocations.sqlite` außerhalb der Restore-Wurzel. |

## 2. Ziel und Nicht-Ziele

**Verbindlicher Teilplan** — [Installation, Update und BloodClaw Doctor](tooling.md) konkretisiert die Pakete und die Reihenfolge T1–T5. Die Nummern der Arbeitspakete sind Referenzen. Erst die lesende Diagnose, dann Sicherung und Restore, danach Reparatur und Update-Anwendung implementieren. Abnahmematrix und Betriebsfreigabe umfassen die dortigen Tests.

**Messbarer Endzustand.**

1. Migration 19 ist integriert und an einer Kopie mit Neustart geprobt; `backup_manifests`, `backup_manifest_files`, `restore_decisions`, `restore_file_decisions` existieren mit den Constraints aus Abschnitt 7.
2. Native systemd-Definitionen (`deploy/native/bloodclaw-gateway.service`, `deploy/native/bloodclaw-worker.service`) und Kiri-Definitionen (`deploy/kiri/gateway.container`, `deploy/kiri/worker.container`, `deploy/kiri/bloodclaw.compose.yaml`) trennen Gateway und Worker; beide Betriebsarten verwenden aus `uv.lock` gebaute und geprüfte Releases; der Worker erhält keine Gateway-Volumes, kein Host-Netzwerk und keinen Runtime-Socket.
3. Die kanonische CLI heißt `bloodclaw install|onboard|service|health|doctor|backup|update`; die alten `bloodclaw gateway <init|status|pause|resume|diagnose>`-Aufrufe bleiben als **Aliase auf denselben Handlern** funktionsfähig (PE-16-5) — mit präziser Zuordnung: `gateway init` → `onboard`, `gateway status` → `health` (read-only Diagnose), `gateway diagnose` → `doctor` (read-only), `gateway pause` → `service pause`, `gateway resume` → `service resume`. **`gateway status` (read-only Diagnose) und `service status` (Dienstmanager) sind verschiedene Handler und werden nicht miteinander aliasiert.** Kanonischer Ort für Pause/Resume ist die CLI `bloodclaw service pause|resume` (Schreibpfade über `GatewayBootstrap.pause()/resume()`, persistiert in `gateway_state['paused']` gemäß Phase 2); der Chat-Befehl `/pause` (Phase 5, Laufsteuerung) wirkt auf denselben Zustand über dieselben Methoden. `bloodclaw plugins migrate-proposals` (Phase 15, AP-15.3) bleibt als owner-only CLI-Befehl erhalten und wird in die kanonische Oberfläche aufgenommen.
4. `bloodclaw health` liefert Exit 0 (Bereitschaft), 1 (eingeschränkter Betrieb), 2 (blockierter Start oder unerreichbares Gateway); `bloodclaw doctor` ist standardmäßig read-only und verändert ohne `--fix` keine Daten; `--fix` erfordert Plan, Bestätigung und geprüfte Sicherung.
5. Pause, Recovery und Shutdown sind verdrahtet: globale Pause überlebt Neustarts, Bereitschaft wird erst nach Recovery gemeldet, es gibt niemals eine zweite schreibende Gateway-Generation pro Datenwurzel (Lockfile aus Phase 2 plus Startprüfung).
6. Backups nutzen die konsistente SQLite-Backup-API bei aktivem WAL (keine Einzeldatei-Kopien), ein versioniertes Manifest mit Dateigrößen und SHA-256-Hashes, kanonische Dateien/Checkpoints (keine Tombstones-Dateien); ausgeschlossen sind Secrets und Session-Schlüssel (über `secrets/`), die geschützte `protection/revocations.sqlite` (über `protection/`), temporäre Browserprofile und flüchtige Dateien. Nur die nach [T3](tooling.md#t3--sichere-sicherung-und-eng-begrenzter-fix) bereinigte Datenbankkopie archivieren. Keine aktiven Grants. Inhaltsarchive mit getrennt verwaltetem Schlüssel verschlüsseln.
7. Restore läuft isoliert in einem neuen privaten Verzeichnis ohne aktive Netzverbindungen, prüft Traversal, Links, doppelte Ziele und Versionen vor Übernahme und gleicht Löschstand und Widerrufe gegen die **live** `protection/revocations.sqlite` ab; **Grant-Zeilen aus Altarchiven werden geprüft und aus der Restore-Kopie entfernt** — vergessene Quellen und widerrufene Grants werden niemals reaktiviert; fehlt der Abgleichnachweis, bleibt der Bestand isoliert (nur Dry-Run). Die Schutzdatenbank wird beim Restore **niemals still neu als leerer Stand angelegt**: `RevocationService.initialize()` darf nur bei nachweislich frischer Installation ohne `gateway.sqlite` neu anlegen, bei vorhandenem Gateway-Bestand und fehlender Schutz-DB blockiert `revocation_store_missing` (Phase 3).
8. Die vollständige Abnahmematrix für **alle** Zeilen und Aufzählungspunkte aus `DESIGN.md` §14 (71 Zeilen, Abschnitt 12.3) ist mit Testpfad oder manuellem Protokoll, Umgebung, Aktion, Soll, Revision und Ist hinterlegt; fehlende Live-/Kiri-Nachweise sind ausdrücklich als Blocker markiert.

**Ausdrücklich ausgeschlossen (Nicht-Ziele).**

- Automatische Cloud-Ablage von Backups.
- Automatische Schema-Rückmigrationen oder eigenmächtige Paketinstallationen durch `doctor`/`update`.
- Ein öffentlicher Diagnosedaten-Endpunkt; Statusabfragen bleiben lokal.
- Statische Containerdatei-Prüfungen als Ersatz für den Kiri-Laufzeitsnachweis ([README §7](README.md): ohne echten Kiri-Wiederanlauf bleibt die Betriebsfreigabe blockiert).
- Wiederherstellung bereits extern zugestellter Kopien (außerhalb der Reichweite des Restore).
- Eine zweite Gateway-Generation oder ein zweites Backup-Tool neben `ops/backup.py`.

## 3. Verbindliche Quellen

| Quelle | Abschnitte |
|---|---|
| `AGENTS.md` | Muss-Anforderung „Betrieb und Datenschutz“ (Pause/Widerruf über Neustarts, nach Restore Löschstand und Widerrufe erneut prüfen, Betriebsabläufe gemäß ARCHITECTURE §14 und DESIGN §14); Muss-Anforderung „Deployment“ (nativ oder Kiri, Gateway und Worker getrennt); Arbeitsregeln 2, 3, 9, 11, 12, 14, 15, 16, 20. |
| `ARCHITECTURE.md` | §14 „Speicherung, Betrieb und Sicherheit“ (Workspace-Tabelle, Deployment und Datenbesitz, Persistenz-Aufzählung), §14.1 „Start, Wartung und Wiederanlauf“ (fünf nummerierte Punkte: Einrichtung, Dienst, Zustand, Pause/Shutdown, Diagnose/Updates), §14.2 „Backup und Wiederherstellung“ (konsistente Sicherung, Manifest, Ausschlüsse, Verschlüsselung, Restore-Prüfungen), §3.10 (Secret-Widerruf und Backup-Bezug), §7.6 „Inkognito und Vergessen“ (getrennte geschützte Quelle für Löschstand/Widerrufe). |
| `DESIGN.md` | §2 „Ersteinrichtung und Betrieb“ (CLI-Tabelle `service/health/doctor/backup/update`, Exit-Codes), §13 (Config), §14 „Akzeptanzkriterien“ — **vollständig**, inklusive Tabelle „Betriebs- und Wiederherstellungsprüfungen“ (10 Zeilen), „Plugin-Abnahme“ (6 Punkte), „Weitere Akzeptanzkriterien“ (18 fette + 35 freie Aufzählungspunkte). |
| `COMMANDS.md` | Block „Betrieb, Diagnose und lokale Oberfläche“ (`/health`, `/doctor`, `/backup`, `/update`, `/restart`), „Kompatibilitätsgrenzen“. |
| `BUILD_PLAN.md` | Etappe 16 „Betrieb, Wiederherstellung und Freigabe“ (vier nummerierte Punkte inkl. Abnahmematrix-Pflicht), „Prüfungen und Rückweg je PR“ (Rückweg-Absatz), Abhängigkeit „16 nach allen Etappen“. **Historische Roadmap-Terminologie:** Etappe 16 Punkt 1 nennt „Dockerfile- und Compose-Prüfungen“ — das sind historische Begriffe der Roadmap; das verbindliche Ziel bleibt `deploy/kiri/gateway.container`, `deploy/kiri/worker.container`, `deploy/kiri/bloodclaw.compose.yaml` gemäß [README §4](README.md). `BUILD_PLAN.md` selbst wird nicht geändert. |
| `first_build/README.md` | §4 Zielstruktur (`ops/{onboard,service,health,doctor,backup,restore,update}.py`, `storage/backup.py`, `deploy/native/*`, `deploy/kiri/*`), §5 Datenbesitz („Lösch- und Widerrufsstand: Getrennter geschützter `protection/revocations.sqlite` außerhalb der Restore-Wurzel“), §6 Migrationsregister (Version 19), §7 Querschnittsentscheidungen (CLI-Aliase; Kiri-Freigabe; Speicherfehler fail closed), §11 Gesamtabnahme (Matrix-Pflicht aus DESIGN.md §14). |

## 4. Bestand und Lücken

Beleglage: vollständiges Lesen der versionierten Dateien bei Commit `bd8eaed`.

| Vorhandener Bestand (Beleg) | Zu schließende Lücke |
|---|---|
| `src/bloodclaw/cli.py`: `main(argv)`, `_cmd_eval_run`, `_cmd_gateway_init/status/pause/resume/diagnose`, `_resolve_config_path`, `DEFAULT_CONFIG = ~/.bloodclaw/config.toml`. | Kanonische Befehlsgruppe `install/onboard/service/health/doctor/backup/update` fehlt; alte `gateway`-Aufrufe sind derzeit die einzigen Handler (Alias-Richtung ist umzukehren: kanonisch neu, alt = Alias, PE-16-5). |
| `src/bloodclaw/gateway/bootstrap.py`: `GatewayBootstrap.start/stop/pause/resume/is_paused/diagnose`, `Readiness`, Lockfile-basierte exklusive Besitznahme, `BootstrapError`. | Startreihenfolge vorhanden; health Exit-Codes, doctor read-only, Recovery-vor-Bereitschaft und Shutdown-Grace fehlen als eigene `ops/`-Module. |
| `src/bloodclaw/storage/worker.py`: `Storage.open` setzt `PRAGMA journal_mode=WAL`; Ist `bd8eaed` mit inline Migrationsliste und `_migrate` in dieser Datei — **verbindlicher Zielzustand ab Phase 2 (PE-2-1):** zentrales Register `MIGRATIONS: list[str]` und `apply_migrations` in `src/bloodclaw/storage/migrations.py`, von `worker.py` importiert; je Version ein `executescript` mit `BEGIN IMMEDIATE`, DDL, `schema_version`-Update und `COMMIT`, bei Fehler Rollback. | Keine Backup-API-Nutzung (`sqlite3.Connection.backup`), kein Manifest, keine Restore-Logik; Migration 19 fehlt. |
| `src/bloodclaw/storage/revocations.py` + `protection/revocations.sqlite` | **ADD-Owner Phase 3** (inzwischen in `phase-03-policy-worker.md` präzisiert): `RevocationService` mit `initialize()`/`record()`/`is_revoked()`/`assert_active()`, separates Register `REVOCATION_MIGRATIONS: list[str]` über `apply_migrations`; Datei unter `data_root.parent/protection/revocations.sqlite`, niemals in data_root/Restore-Wurzel. `initialize()` legt die Schutz-DB **nur** bei nachweislich frischer Installation ohne `gateway.sqlite` neu an; bei vorhandenem Gateway-Bestand und fehlender Schutz-DB blockiert `revocation_store_missing` den Start; `is_revoked` wirft bei fehlender/unlesbarer DB `RevocationError` statt `False`. | Diese Phase konsumiert die Datei lesend über denselben `RevocationService` (Restore-Gate, Betriebsstart); sie legt niemals einen leeren Schutzstand still an und führt `memory_tombstones` in `gateway.sqlite` nicht als zweite Wahrheit. |
| `src/bloodclaw/config/loader.py`: `load_config`/`save_config` (atomar, owner-only). | Config-Bereiche `ops.*` (Backup-Ziele, Schlüsseldatei, Retention) fehlen. |
| `integrations/secret_manager.py`: `SecretManager` (versioniert). | Backup-Schlüsselverwaltung (getrennt vom Secret-Store der Laufzeit, PE-16-2) und Restore-Autorisierung fehlen. |
| `deploy/` | Existiert nicht; systemd- und Kiri-Definitionen kompletter Neuaufbau. |
| `src/bloodclaw/ops/` | Existiert nicht; sieben Module kompletter Neuaufbau nach Zielstruktur. |
| `tests/` | Keine Ops-/Backup-/Restore-/Deployment-Tests; keine Abnahmematrix. |

## 5. Datei- und Änderungstabelle

| Pfad | Aktion | Verantwortung |
|---|---|---|
| `src/bloodclaw/ops/__init__.py` | ADD | Paketmarker. |
| `src/bloodclaw/ops/onboard.py` | ADD | `bloodclaw onboard`: geführter Einrichtungsdialog (Python-Version, Lockfile, SQLite/FTS5, Zeitzone, Rechte, Isolation, Eigentümer, Workspace, Modell, optional Kanal); Vorschau vor atomarem Speichern; überschreibt keine Nutzerdateien. |
| `src/bloodclaw/ops/service.py` | ADD | `bloodclaw service status/start/stop/restart`: native Dienstmanager-Ansprache; unter Kiri Status und Betreiberanleitung ohne Runtime-Socket. |
| `src/bloodclaw/ops/health.py` | ADD | `bloodclaw health [--json]`: Exit 0/1/2 gemäß `DESIGN.md` §2; trennt Lebenszeichen, Bereitschaft und Teilausfälle. |
| `src/bloodclaw/ops/doctor.py` | ADD | `bloodclaw doctor [--deep] [--json]`: standardmäßig read-only (Config, Speicherplatz, SQLite-Integrität, FTS5, Rechte, Sandbox, Bindungen, verwaiste Jobs); `--fix` nur mit Plan, Vorabsicherung und Bestätigung. |
| `src/bloodclaw/ops/backup.py` | ADD | `bloodclaw backup create/verify/restore --dry-run`: CLI-Verdrahtung auf `storage/backup.py` und `ops/restore.py`. |
| `src/bloodclaw/ops/restore.py` | ADD | Isolierter Restore mit Traversal-/Link-/Versionsprüfung, Abgleich gegen `protection/revocations.sqlite`, Dry-Run und Bestätigung vor Umschaltung. |
| `src/bloodclaw/ops/install.py` | ADD | Erstinstallation aus geprüftem Offline-Bundle, Zielprüfung und wiederholbarer Installationsplan |
| `src/bloodclaw/ops/release.py`, `ops/maintenance.py` | ADD | Vertrauensanker, Versionsvergleich, Wartungsjournal und generationsübergreifende Sperren |
| `src/bloodclaw/ops/update.py` | ADD | Lokaler Status, Quellenprüfung, Vorschau und separat bestätigter Wechsel nach T5 |
| `src/bloodclaw/storage/backup.py` | ADD | Konsistente Sicherung: SQLite-Backup-API bei WAL, versioniertes Manifest mit SHA-256, kanonische Dateien/Checkpoints (keine Tombstones-Dateien — der Löschfakt liegt ausschließlich in `protection/revocations.sqlite`), Ausschlussregeln, verschlüsselte Archive (PE-16-2). |
| `src/bloodclaw/storage/migrations.py` | MODIFY | Migration 19 als Eintrag im Register `MIGRATIONS: list[str]` anhängen (PE-16-1: Host ausschließlich dieses Modul, Abschnitt 7). |
| `src/bloodclaw/storage/worker.py` | MODIFY | Ausschließlich `SCHEMA_VERSION` auf 19 heben; importiert `MIGRATIONS`/`apply_migrations` aus `storage/migrations.py` (Phase 2) — keine DDL in dieser Datei. |
| `src/bloodclaw/cli.py` | MODIFY | Kanonische Unterbefehle `install/onboard/service/health/doctor/backup/update` plus `service pause|resume` (kanonischer Pause/Resume-Ort, PE-16-5); Aliase mit präziser Zuordnung: `gateway init`→`onboard`, `gateway status`→`health` (read-only), `gateway diagnose`→`doctor` (read-only), `gateway pause`→`service pause`, `gateway resume`→`service resume` — jeweils auf **denselben Handler-Funktionen**; `service status/start/stop/restart` bleiben Dienstmanager-Aktionen ohne `gateway`-Alias. `plugins migrate-proposals` (Phase 15) bleibt als owner-only Befehl in der kanonischen Oberfläche erhalten. |
| `src/bloodclaw/commands/registry.py` | MODIFY | Registrierung der Phase-16-Befehle gemäß Phase-5-Matrix §4a zusammen mit ihren Handlern im jeweiligen Fachpaket: Betrieb (`/health`, `/doctor`, `/login`, `/connectors`, `/restart`, `/update`, `/debug`, `/diagnostics`, `/egress`, `/dashboard`) und Vollständige Sicherung (`/backup`, `/snapshot`, `/snap`, `/import`). ADD-Owner Phase 5; Phase 16 nur MODIFY. |
| `src/bloodclaw/commands/dispatcher.py` | MODIFY | Handler für die Phase-16-Befehle (Abschnitt 6.3, AP-16.3/16.4/16.5/16.6/16.8). ADD-Owner Phase 5; Phase 16 nur MODIFY. |
| `src/bloodclaw/tui/app.py`, `tui/settings.py`, `tui/chat.py`, `tui/status.py`, `tui/widgets.py` | MODIFY | Betriebs-/Diagnose-Ansichten: `/health` und `/doctor` lesend mit denselben Codes wie die CLI; `/login`, `/connectors`, `/restart`, `/update`, `/debug`, `/diagnostics`, `/egress`, `/dashboard`; `/backup`, `/snapshot`, `/snap`, `/import` als Vorbereitung mit Verweis auf die Betreiber-CLI. ADD-Owner Phase 5; Phase 16 nur MODIFY. |
| `src/bloodclaw/gateway/bootstrap.py` | MODIFY | Bereitschaft erst nach Recovery; Shutdown-Grace; Startprüfung gegen zweite Generation; Health-/Doctor-Datenlieferanten. |
| `src/bloodclaw/config/schema.py`, `loader.py`, `validation.py` | MODIFY | Config-Bereiche `ops.backup` (Zielverzeichnis, `key_file`, Retention), `ops.health`, `ops.doctor`. ADD-Owner von `schema.py`/`validation.py` ist Phase 5; Phase 16 nur MODIFY. |
| `deploy/native/bloodclaw-gateway.service` | ADD | systemd-Unit Gateway: unprivilegierter Dienst, geprüftes Offline-Bundle aus dem gesperrten Build, Datenwurzel aus Config. |
| `deploy/native/bloodclaw-worker.service` | ADD | systemd-Unit Worker: separater OS-Benutzer, erzwungene Sandbox, begrenztes Arbeitsverzeichnis, kein Zugriff auf Gateway-Daten. |
| `deploy/kiri/gateway.container` | ADD | Kiri-Gateway-Container: unprivilegiert, persistentes Datenverzeichnis. |
| `deploy/kiri/worker.container` | ADD | Kiri-Worker-Container: unprivilegiert, ohne Gateway-Volume, ohne Host-Netzwerk, ohne Runtime-Socket. |
| `deploy/kiri/bloodclaw.compose.yaml` | ADD | Compose-Verbund beider Container mit getrennten Identitäten. |
| `pyproject.toml`, `uv.lock` | MODIFY | Optionale Abhängigkeitgruppe `ops-backup` mit `cryptography` (PE-16-2); Lockfile im selben Paket. |
| `tests/component/test_ops_health.py` | ADD | Exit-Codes 0/1/2 und JSON-Ausgabe. |
| `tests/component/test_ops_doctor.py` | ADD | Read-only-Nachweis (Datei-Hashes vorher/nachher), `--fix`-Gating. |
| `tests/component/test_backup_manifest.py` | ADD | Manifest-Versionierung, Hashes, Ausschlüsse, Verschlüsselung. |
| `tests/component/test_restore_guards.py` | ADD | Traversal/Link/Version/Revocation/Forgotten-Prüfungen. |
| `tests/component/test_migration19.py` | ADD | Migration 19 gegen echte SQLite. |
| `tests/component/test_cli_aliases.py` | ADD | Kanonische Befehle und `gateway`-Aliase auf denselben Handlern. |
| `tests/integration/test_backup_restore.py` | ADD | Realer WAL-Backup → vergessen/widerrufen → Restore reaktiviert nichts. |
| `tests/integration/test_service_pause_recovery.py` | ADD | Pause über Neustart, Recovery vor Bereitschaft, keine zweite Generation. |
| `tests/system/test_ops_cli.py` | ADD | CLI-Prozesse für alle kanonischen Befehle inkl. Exit-Codes. |
| `tests/system/test_deploy_native.py` | ADD | systemd-Unit-Prüfung (statisch + Dienstlauf nativ). |
| `tests/live/test_kiri_runtime.py` | ADD | Opt-in Kiri-Laufzeitsnachweis (Container ersetzen, Wiederanlauf); nie Standard, nie CI. |
| `tests/manual/ops_acceptance_protokolle.md` | ADD | Manuelle Protokolle für Matrix-Zeilen ohne Automatisierung (Viewport, Kiri, Live). |

## 6. Datenmodelle und Schnittstellen

**Uhrenverband:** Backup-, Restore-, Lease- und Revocation-Zeitstempel verwenden `WallClock`/`SystemWallClock` aus Phase 3 (Unix UTC); die monotonic `Clock` aus Phase 1 bleibt für Turn-Deadlines. Restore- und Health-Tests injizieren feste Unix-Zeitwerte einschließlich Neustart.

Zielverträge gemäß [README §8](README.md); keine Stub-Rümpfe.

### 6.1 Backup (`storage/backup.py`)

```python
MANIFEST_FORMAT_VERSION = 1

class BackupError(RuntimeError):
    """Trägt einen stabilen Fehlercode als alleiniges Argument."""

@dataclass(frozen=True)
class ManifestFileEntry:
    relpath: str
    kind: str                 # sqlite|file|checkpoint|ledger (kein 'tombstone':
                              # es gibt keine Tombstones-Dateien; der Löschfakt liegt
                              # ausschließlich in protection/revocations.sqlite)
    size_bytes: int
    sha256: str
    included: bool
    exclusion_reason: str | None

@dataclass(frozen=True)
class BackupManifest:
    manifest_id: str
    created_at: int
    format_version: int       # MANIFEST_FORMAT_VERSION
    gateway_schema_version: int
    app_version: str
    files: tuple[ManifestFileEntry, ...]
    archive_sha256: str
    archive_bytes: int
    encryption: str           # "aes-256-gcm" | "none"
    key_handle: str | None    # nur Handle, niemals Schlüsselmaterial

def create_backup(config: OpsBackupConfig, storage: Storage, clock: Callable[[], int]) -> BackupManifest: ...
"""Hält über die zuständigen Komponenten alle Schreibvorgänge an, sichert jede
SQLite-Datenbank über sqlite3.Connection.backup (konsistent bei WAL), erfasst die
kanonische Dateimenge (Abschnitt 6.1, `OPS_BACKUP_INCLUDE`) mit Größen und SHA-256, schließt die
Ausschlussmenge (Abschnitt 6.1, `OPS_BACKUP_EXCLUDE`) aus, verschlüsselt das Archiv (PE-16-2) und
schreibt Manifestzeilen in backup_manifests/backup_manifest_files."""

def verify_backup(archive: Path, manifest_id: str, storage: Storage) -> tuple[str, ...]: ...
"""Prüft Archiv-Hash, Manifest-Hashes je Datei und Formatversion; liefert Fehlercodes."""

OPS_BACKUP_INCLUDE = (
    "gateway.sqlite", "cron/jobs.db", "sop/runs.db", "costs.jsonl", "config.toml",
    "workspace/BOOTSTRAP.md", "workspace/BOOT.md", "workspace/HEARTBEAT.md",
    "workspace/AGENTS.md", "workspace/SOUL.md", "workspace/IDENTITY.md",
    "workspace/USER.md", "workspace/MEMORY.md", "workspace/memory/", "workspace/skills/",
    "workspace/DREAMS.md", "checkpoints/", "plugin_generations/",
)
OPS_BACKUP_EXCLUDE = (
    "secrets/", "protection/", "browser_profiles/",
    "tmp/", ".venv/", "logs/", "__pycache__/",
)
"""PE-16-3: kanonische Einschluss- und Ausschlussmenge, widerspruchsfrei:
**ausgeschlossen** werden `protection/` (darin die geschützte
`protection/revocations.sqlite`) sowie Secrets und Session-Schlüssel (über
`secrets/`; es existiert keine separate Datei `sessions.keys`), dazu
Browserprofile, `tmp/`, `.venv/`, Logs. **Eingeschlossen** wird `gateway.sqlite`
nach Bereinigung der privaten Kopie gemäß T3. Keine aktiven Grants, OTPs
oder nutzbaren Freigabeverweise sichern. Altarchive gesondert bereinigen.
Vergessene Inhalte werden nie reaktiviert (AP-16.7). Es gibt **keine Tombstones-Dateien**
und keine `memory_tombstones`-Tabelle als Sicherungsgegenstand: Der
Lösch-/Widerrufsfakt liegt ausschließlich in der geschützten
`protection/revocations.sqlite` (Owner `src/bloodclaw/storage/revocations.py`,
ADD Phase 3) außerhalb der Restore-Wurzel und wird nie gesichert;
`memory_tombstones` in `gateway.sqlite` ist keine zweite Wahrheit. Die
früher genannten Pfade `grants/`, `sessions.keys`, `tombstones/` sind
undefiniert und aus den Mengen entfernt. Logs sind Diagnose und nicht Teil der
Sicherung; ableitbare Indizes (z. B. Embedding) werden nach Restore neu
aufgebaut."""
```

### 6.2 Restore (`ops/restore.py`)

```python
@dataclass(frozen=True)
class RestorePlan:
    restore_id: str
    manifest_id: str
    target_root: Path
    dry_run: bool
    file_actions: tuple[FileAction, ...]
    revocation_check: str        # "ok" | "missing" | "conflict"
    forgotten_skipped: int
    revoked_skipped: int

@dataclass(frozen=True)
class FileAction:
    relpath: str
    action: str                  # restored|skipped_traversal|skipped_link|skipped_version|
                                 # skipped_forgotten|skipped_revoked|skipped_conflict|failed
    reason: str

def plan_restore(archive: Path, target_root: Path, revocations_db: Path,
                 storage: Storage, dry_run: bool) -> RestorePlan: ...
"""Prüft vor Übernahme: absolute Pfade, Traversal (.., absolute Ziele), Symlinks/
Links, doppelte Ziele, Format- und Schema-Versionen, Archiv-Hashes; gleicht jede
Datei gegen die **live** protection/revocations.sqlite (Löschstand/Widerrufe) und
den aktuellen Bestand ab — **kandidatenbasiert** über den keyword-only
Phase-3-Vertrag: die Restore-Kandidaten (bzw. die lokalen Zeilen aus
`memory_index`/`memory_meta`/`knowledge_edges`/Sessions) werden iteriert und für
jeden Memory-Kandidaten `revocations.is_revoked(*, kind="memory_source",
subject_kind=<lokaler Typ>, subject_ref=<Kandidaten-Ref>,
owner_scope=PrincipalRegistry.make_owner_scope(owner, agent), now=now)`
aufgerufen. Jede Grant-Zeile wird getrennt mit `kind="grant"`,
`subject_kind="plugin_development_grant"` und `subject_ref=grant_ref` aus
Phase 15 geprüft (gleicher Hash-Raum wie beim Widerruf, kein MODIFY;
`owner_scope` niemals als `owner + ':' + agent`).
**Niemals Rohreferenzen aus der Schutz-DB listen** — die Schutz-DB enthält keine
Rohreferenzen und keine Listenfunktion; fail closed: fehlende/unlesbare
Schutz-DB → `RevocationError` statt `False`. Eventuelle Grant-Zeilen aus
Altarchiven nach Prüfung immer aus der isolierten Kopie entfernen.
Widerrufene Grants als `skipped_revoked` zählen. Fehlt revocations_db →
revocation_check='missing' und der Plan ist nicht anwendbar (nur Dry-Run-
Darstellung); die Schutzdatenbank wird dabei **niemals** still als leerer Stand
neu angelegt (`RevocationService.initialize()` darf nur bei nachweislich
frischer Installation ohne `gateway.sqlite` neu anlegen, sonst
`revocation_store_missing`)."""

def apply_restore(plan: RestorePlan, confirmed_by: str, storage: Storage) -> None:
    ...
"""Nur bei gestopptem Gateway, nach Probelauf und expliziter Bestätigung; schreibt
restore_decisions/restore_file_decisions; vergessene Quellen und widerrufene Grants
werden übersprungen (skipped_forgotten/skipped_revoked), niemals reaktiviert;
der vorherige Bestand bleibt bis zur Abnahme erhalten."""
```

### 6.3 Health/Doctor/Service (`ops/health.py`, `ops/doctor.py`, `ops/service.py`)

```python
class HealthState(IntEnum):
    READY = 0        # Exit 0: Bereitschaft
    DEGRADED = 1     # Exit 1: eingeschränkter Betrieb (z. B. defekter optionaler Kanal)
    BLOCKED = 2      # Exit 2: blockierter Start oder unerreichbares Gateway

def check_health(config_path: Path) -> tuple[HealthState, dict[str, object]]: ...
"""Lokale Statusabfrage ohne Modellaufruf; trennt Event-Loop-Lebenszeichen,
Bereitschaft für neue Arbeit und optionale Teilausfälle; keine öffentlichen Diagnosedaten."""

@dataclass(frozen=True)
class CheckResult:
    component: str
    status: str            # ok|warning|error|skipped
    reason_code: str

@dataclass(frozen=True)
class DoctorFinding:
    code: str
    severity: str          # info|warn|error
    message_key: str       # i18n-Schlüssel
    component: str
    repair_id: str | None

@dataclass(frozen=True)
class DoctorReport:
    schema_version: int
    status: str
    checks: tuple[CheckResult, ...]
    findings: tuple[DoctorFinding, ...]

def run_doctor(config_path: Path, *, deep: bool = False) -> DoctorReport: ...
def plan_repairs(report: DoctorReport) -> RepairPlan: ...
def apply_repairs(plan: RepairPlan, approval: LocalApproval) -> DoctorReport: ...
# Typen und Ablauf nach tooling.md. Die Diagnose hat keinen Schreibschalter.

def service_action(action: str, config_path: Path) -> int:
    ...
"""status/start/stop/restart; nativ systemd ansprechen; unter Kiri nur Status und
Betreiberanleitung anzeigen, niemals einen Runtime-Socket einbinden."""
```

### 6.4 Fehlercodes (stabil, englisch)

`health_blocked`, `health_degraded`, `doctor_readonly_violation`, `doctor_confirmation_missing`, `backup_failed`, `backup_verification_failed`, `backup_encryption_unavailable`, `backup_key_missing`, `manifest_hash_mismatch`, `manifest_version_unsupported`, `restore_traversal_denied`, `restore_link_denied`, `restore_version_incompatible`, `restore_revocation_present`, `restore_forgotten_source`, `restore_confirmation_missing`, `restore_target_not_empty`, `restore_revocations_missing`, `revocation_store_missing` (Phase 3: vorhandenes `gateway.sqlite` ohne Schutz-DB blockiert den Start), `unsafe_protection_path` (Phase 3), `service_already_running`, `service_second_generation`, `update_check_failed`, `onboard_existing_config`, `migration_failed`.

## 7. SQLite-Schema und Migration 19

**Planungsentscheidung PE-16-1 (Register-Host — verbindlich aufgelöst):** Die DDL wird als Migration 19 ausschließlich an das Register `MIGRATIONS: list[str]` in `src/bloodclaw/storage/migrations.py` angehängt; `src/bloodclaw/storage/worker.py` importiert Register und `apply_migrations` (Phase 2, PE-2-1) und hebt nur `SCHEMA_VERSION`. Es gibt **keine** `_MIGRATIONS`-Alternativen, **keine** `MIGRATION_x_SQL`-Register und **kein** Oder/bzw.-Owner. Die Anwendung erfolgt ausschließlich über `apply_migrations` aus Phase 2: je Version umschließt **ein** `executescript` nacheinander `BEGIN IMMEDIATE`, die DDL und `UPDATE schema_version SET version=19` sowie `COMMIT`; bei Exception folgt `rollback()` und `MigrationError("migration_failed:19")`, das `worker.py` in `StorageError` mit demselben stabilen Code übersetzt.

**DDL (vollständig):**

```sql
-- Migration 19: Backup-/Restore-Manifeste und Wiederherstellungsentscheidungen

CREATE TABLE backup_manifests (
    manifest_id            TEXT PRIMARY KEY,
    created_at             INTEGER NOT NULL,
    format_version         INTEGER NOT NULL,       -- MANIFEST_FORMAT_VERSION = 1
    gateway_schema_version INTEGER NOT NULL,
    app_version            TEXT NOT NULL,
    archive_path           TEXT NOT NULL,          -- Ziel außerhalb der Datenwurzel
    archive_sha256         TEXT NOT NULL,
    archive_bytes          INTEGER NOT NULL,
    encryption             TEXT NOT NULL CHECK (encryption IN ('aes-256-gcm','none')),
    key_handle             TEXT,                   -- nur Handle, nie Schlüsselmaterial
    state                  TEXT NOT NULL CHECK (state IN
                           ('created','verified','superseded','failed')),
    verified_at            INTEGER,
    note                   TEXT NOT NULL DEFAULT ''
);

CREATE TABLE backup_manifest_files (
    manifest_id      TEXT NOT NULL,
    relpath          TEXT NOT NULL,
    kind             TEXT NOT NULL CHECK (kind IN
                       ('sqlite','file','checkpoint','ledger')),  -- kein 'tombstone'
    size_bytes       INTEGER NOT NULL,
    sha256           TEXT NOT NULL,
    included         INTEGER NOT NULL DEFAULT 1 CHECK (included IN (0,1)),
    exclusion_reason TEXT,
    PRIMARY KEY (manifest_id, relpath)
);

CREATE TABLE restore_decisions (
    restore_id               TEXT PRIMARY KEY,
    manifest_id              TEXT NOT NULL,
    started_at               INTEGER NOT NULL,
    target_root              TEXT NOT NULL,        -- isoliertes neues Verzeichnis
    dry_run                  INTEGER NOT NULL CHECK (dry_run IN (0,1)),
    decision                 TEXT NOT NULL CHECK (decision IN
                           ('pending','aborted','applied','rejected')),
    decided_by               TEXT,
    decided_at               INTEGER,
    revocation_check         TEXT NOT NULL CHECK (revocation_check IN
                           ('ok','missing','conflict')),
    forgotten_sources_skipped INTEGER NOT NULL DEFAULT 0,
    revoked_grants_skipped   INTEGER NOT NULL DEFAULT 0,
    reason                   TEXT NOT NULL DEFAULT ''
);

CREATE TABLE restore_file_decisions (
    restore_id TEXT NOT NULL,
    relpath    TEXT NOT NULL,
    action     TEXT NOT NULL CHECK (action IN
               ('restored','skipped_traversal','skipped_link','skipped_version',
                'skipped_forgotten','skipped_revoked','skipped_conflict','failed')),
    reason     TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (restore_id, relpath)
);

CREATE INDEX idx_backup_manifests_created
    ON backup_manifests (created_at);
CREATE INDEX idx_restore_decisions_manifest
    ON restore_decisions (manifest_id, started_at);
```

**Upgrade-Pfad:** Transaktional über das Register; Bestandsdatenbanken ab Version 18 werden auf 19 gehoben; leere Tabellen sind der Normalfall (noch keine Backups/Restores).

**Interrupt-Pfad:** Ausschließlich über `apply_migrations` (Phase 2): je Version **ein** `executescript` mit `BEGIN IMMEDIATE`, DDL, `UPDATE schema_version SET version=19` und `COMMIT` in einem Script — DDL und Versionsbuchung sind atomar (keine externe `schema_version`-Buchung mehr); ein Interrupt hinterlässt genau die letzte committed Version. Bei Exception `rollback()` und `MigrationError("migration_failed:19")` (von `worker.py` in `StorageError` übersetzt); der Wiederanlauf setzt ab der letzten gebuchten Version fort.

**Rollback-Pfad:** Keine automatische Rückmigration. Schreibzugriffe stoppen, Bestand samt WAL sichern, Schema-18-Version mit verifizierter Sicherung isoliert starten. Vorhandene Backup-Archive und Manifeste bleiben auf der Platte erhalten; die alte Version wertet die Tabellen nicht aus und reaktiviert nichts. Ein Restore, der vor dem Rollback bereits angewendet wurde, wird nicht zurückgedreht — er ist über `restore_decisions` dokumentiert und wird manuell abgeglichen.

**Probe:** An einer Kopie mit Neustart; Zeilenzahlen und `schema_version = 19` vergleichen; Constraint-Negativtests. Test: `tests/component/test_migration19.py` gegen echte SQLite.

## 8. Arbeitspakete

### AP-16.1 — Migration 19 und Config `ops.*`

- **Voraussetzungen und Dateien:** Alle Phasen 1–15 integriert. Dateien: `src/bloodclaw/storage/migrations.py` (MODIFY: Register-Eintrag 19 in `MIGRATIONS: list[str]`), `src/bloodclaw/storage/worker.py` (MODIFY: ausschließlich `SCHEMA_VERSION = 19`), `src/bloodclaw/config/schema.py`, `loader.py`, `validation.py` (MODIFY; ADD-Owner von `schema.py`/`validation.py` ist Phase 5), `tests/component/test_migration19.py`, `tests/component/test_config.py` (MODIFY).
- **Implementierungsschritte (Reihenfolge):**
  1. DDL aus Abschnitt 7 wörtlich als 19. Eintrag in `MIGRATIONS: list[str]` in `src/bloodclaw/storage/migrations.py` anhängen; `src/bloodclaw/storage/worker.py` hebt ausschließlich `SCHEMA_VERSION` auf 19; Anwendung ausschließlich über `apply_migrations` (je Version BEGIN IMMEDIATE + DDL + schema_version-Update in einem executescript, COMMIT, bei Fehler Rollback und `MigrationError("migration_failed:19")`).
  2. Config-Bereich `ops.backup` einführen: `target_dir` (absolut, außerhalb der Datenwurzel), `key_file` (absolut, außerhalb Datenwurzel und Backup-Ziel, Default `~/.config/bloodclaw/backup.key`), `retention_count` (Default 7), `retention_days` (Default 35); `ops.health` und `ops.doctor` mit Defaults. `ops.update.source` als optionales lokales Bundle oder HTTPS-Ziel validieren, standardmäßig ungesetzt. Die Quelle darf den Vertrauensanker nicht bestimmen.
  3. Validierung: `target_dir` und `key_file` absolut und disjunkt zur Datenwurzel; unbekannte Schlüssel blockieren den Start.
  4. Upgrade 18→19 an einer Kopie proben inkl. Unterbruch; Constraint-Negativtests.
- **Produktive Verdrahtung (Eingang → Senke):** `Storage.open()` → `apply_migrations` → Migration 19 → `storage/backup.py` und `ops/restore.py` schreiben Manifest-/Restore-Zeilen ausschließlich über denselben Storage-Worker und denselben Thread wie Phase 2 (Phase-9-`StorageRouter` delegiert an denselben Worker, kein zweiter Writer-Thread).
- **Fehlercodes und Sicherheitsgrenzen:** `StorageError("migration_failed:19")` (aus `MigrationError` übersetzt), `ConfigError`; fail closed bei Schema-Konflikt.
- **Tests (exakte Pfade, Negativfälle):** `tests/component/test_migration19.py`: Frischinstallation → 19; Upgrade 18→19; Unterbruch/Wiederanlauf über `apply_migrations` (injizierter Fehler im executescript → Rollback auf Version 18, `MigrationError("migration_failed:19")`, Neustart konvergiert zu 19 ohne Doppelbuchung); alle CHECK-Constraints (ungültige `encryption`-, `state`-, `decision`-, `action`-, `revocation_check`-Werte scheitern). `tests/component/test_config.py` (MODIFY): `target_dir` innerhalb der Datenwurzel → `ConfigError`; relativer `key_file` → `ConfigError`.
- **Akzeptanzkriterien (messbar):** (1) `schema_version() == 19`; (2) unterbrochene Migration konvergiert; (3) jede Constraint-Verletzung scheitert nachweislich.
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_migration19.py tests/component/test_config.py` | Ergebnis: ____ | Boundary-Nachweis: echte SQLite + Config-Ladepfad ____

### AP-16.2 — Kanonisches `bloodclaw onboard`

- **Voraussetzungen und Dateien:** AP-16.1, Phase 2 (`GatewayBootstrap`, `save_config`). Dateien: `src/bloodclaw/ops/__init__.py`, `src/bloodclaw/ops/onboard.py`, `src/bloodclaw/cli.py` (MODIFY), `tests/system/test_ops_cli.py` (ADD, Anteil onboard).
- **Implementierungsschritte (Reihenfolge):**
  1. `run_onboard(config_path: Path, args) -> int` implementieren gemäß ARCHITECTURE §14.1 Punkt 1: prüft Python-Version (≥ 3.12), Lockfile-Gültigkeit (`uv lock --check`), SQLite mit FTS5, Zeitzone, Verzeichnisrechte und Isolation (Sandbox-Verfügbarkeit); bindet Betreiberidentität lokal; wählt Workspace; prüft Modell und optional einen Kanal mit synthetischen Eingaben ohne kostenpflichtigen Provider.
  2. Zeigt vor dem Speichern die geplanten Änderungen und fehlende Voraussetzungen als Vorschau; speichert erst nach Bestätigung atomar über `save_config`; Unterbrechung lässt die letzte gültige Konfiguration intakt.
  3. Erneuter Aufruf zeigt bestehende Werte redigiert und überschreibt keine Nutzerdateien (`onboard_existing_config` bei Konflikt ohne Bestätigung); bei leerem Workspace wird der [Einrichtungsdialog W1–W2](coverage.md#w--workspace-und-identität) aus Phase 2 fortgesetzt, nicht wiederholt.
  4. CLI-Verdrahtung: `bloodclaw onboard` als kanonischer Befehl; der bisherige `_cmd_gateway_init` wird in AP-16.3 zum Alias.
- **Produktive Verdrahtung (Eingang → Senke):** CLI-Prozess → `run_onboard` → Prüfschritte → Vorschau → `save_config` (atomar, owner-only) → `GatewayBootstrap.start`-Probe.
- **Fehlercodes und Sicherheitsgrenzen:** `onboard_existing_config`, `ConfigError`; ohne Provider bleibt lokale Diagnose möglich; keine stillschweigenden Defaults bei Sicherheitsfehlern.
- **Tests (exakte Pfade, Negativfälle):** `tests/system/test_ops_cli.py`: Erstaufruf in frischer Umgebung erzeugt Config und Datenwurzel; zweite Ausführung desselben Bestands erhält bestehende Dateien (Hash-Vergleich vorher/nachher); unterbrochener Lauf (injizierter Abbruch vor `save_config`) hinterlässt keine halbe Config; fehlende Sandbox blockiert die Bereitschaftsmeldung, nicht die Diagnose; Aufruf ohne Provider endet mit lokaler Diagnose statt Fehler.
- **Akzeptanzkriterien (messbar):** (1) `DESIGN.md` §14 Zeile „Einrichtung und Diagnose“ („CLI zweimal auf demselben Bestand ausführen. Bestehende Dateien erhalten.“) automatisiert grün; (2) `BUILD_PLAN.md` Etappe 16 Punkt 2 „saubere Installation“ nativ belegt.
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/system/test_ops_cli.py -k onboard` | Ergebnis: ____ | Boundary-Nachweis: echter CLI-Prozess in frischer Umgebung ____

### AP-16.3 — `bloodclaw service` und gateway-Aliase auf denselben Handlern

- **Voraussetzungen und Dateien:** AP-16.2. Dateien: `src/bloodclaw/ops/service.py`, `src/bloodclaw/cli.py` (MODIFY), `src/bloodclaw/commands/registry.py` und `src/bloodclaw/commands/dispatcher.py` (MODIFY; ADD-Owner Phase 5 — Registrierung der Phase-16-Befehle gemäß Phase-5-Matrix §4a zusammen mit den Handlern), `tests/component/test_cli_aliases.py`, `tests/system/test_ops_cli.py` (MODIFY).
- **Implementierungsschritte (Reihenfolge):**
  1. `service_action(action, config_path)` gemäß Abschnitt 6.3 implementieren: nativ systemd ansprechen (`systemctl --user` bzw. System-Service je Installation) für `status/start/stop/restart`; unter Kiri (Erkennung über Config/Umgebung `ops.runtime = "kiri"`) nur Status und Betreiberanleitung ausgeben, niemals einen Runtime-Socket einbinden.
  2. CLI umbauen (PE-16-5) mit **präziser Alias-Zuordnung** — kanonische Unterbefehle `onboard`, `service status|start|stop|restart|pause|resume`, `health`, `doctor`, `backup …`, `update check` erhalten die Handler-Funktionen als gemeinsame Implementierung; die alten `gateway`-Aufrufe werden auf **dieselben Handler-Funktionen** registriert (Alias-Richtung: alt → kanonisch), mit identischem Exit-Code und identischer Ausgabe:
     - `gateway init` → Alias auf den `onboard`-Handler (`run_onboard`-Bestandsteil),
     - `gateway status` → Alias auf den `health`-Handler (`check_health`, **read-only Diagnose**),
     - `gateway diagnose` → Alias auf den `doctor`-Handler (`run_doctor` ohne Reparaturpfad, **read-only**),
     - `gateway pause` → Alias auf `service pause`,
     - `gateway resume` → Alias auf `service resume`.
  3. **Unterscheidung verbindlich:** `service status` ist eine **Dienstmanager**-Aktion (`service_action`, systemd/Kiri) und hat **keinen** `gateway`-Alias — `gateway status` ist read-only Diagnose (`check_health`) und wird nicht auf `service status` abgebildet. Kanonischer Ort für Pause/Resume: CLI `bloodclaw service pause|resume` als Schreibpfade über `GatewayBootstrap.pause()/resume()` (persistiert in `gateway_state['paused']` gemäß Phase 2); der Chat-Befehl `/pause` (Phase 5, Laufsteuerung) wirkt auf denselben Zustand über dieselben Methoden; `service stop` fährt kontrolliert herunter (AP-16.10).
  4. **`bloodclaw plugins migrate-proposals` bleibt erhalten**: der owner-only Befehl aus Phase 15 (AP-15.3) wird in die kanonische CLI-Oberfläche aufgenommen (Unterbefehl `plugins migrate-proposals`, unveränderter Handler `import_legacy`-Verdrahtung) — kein Alias, keine zweite Implementierung; `tests/component/test_cli_aliases.py` weist Handler-Identität mit dem Phase-15-Handler nach.
  5. Befehls-Ownership auflösend: die slash-Befehle `/health`, `/doctor`, `/login`, `/connectors`, `/restart`, `/update`, `/debug`, `/diagnostics`, `/egress`, `/dashboard` (Betrieb) sowie `/backup`, `/snapshot`, `/snap`, `/import` (Vollständige Sicherung) sind gemäß **Phase-5-Matrix §4a ownend Phase 16** und werden jeweils erst bei Fertigstellung zusammen mit ihren Handlern in `commands/registry.py`/`commands/dispatcher.py` registriert (`CommandDispatcher.assert_complete()` blockiert Einträge ohne Handler).
- **Produktive Verdrahtung (Eingang → Senke):** CLI-Prozess → argparse-Subparser → gemeinsame Handler-Funktion → `GatewayBootstrap`/Dienstmanager → Exit-Code; beide Befehlsformen durchlaufen denselben Codepfad.
- **Fehlercodes und Sicherheitsgrenzen:** `service_already_running`, `service_second_generation`; kein direkter Push-/Start-Mechanismus am Lockfile vorbei.
- **Tests (exakte Pfade, Negativfälle):** `tests/component/test_cli_aliases.py`: für jedes Alias-Paar (`gateway init` ↔ `onboard`, `gateway status` ↔ `health`, `gateway diagnose` ↔ `doctor`, `gateway pause` ↔ `service pause`, `gateway resume` ↔ `service resume`) identische Handler-Identität (Funktionsobjekt-Vergleich) und identisches Ergebnis bei gleichem Eingang; **Negativ:** `gateway status` und `service status` sind **verschiedene** Handler (Funktionsungleichheit nachweisbar; `gateway status` öffnet die DB read-only, `service status` fragt den Dienstmanager); `plugins migrate-proposals` zeigt Handler-Identität mit dem Phase-15-Handler. `tests/system/test_ops_cli.py`: beide Aufrufformen als echte Prozesse mit identischem Exit-Code und identischer stdout (bis auf den Befehlsnamen in der Usage-Zeile); zweiter Gateway-Start bei gehaltener Lockfile → `service_second_generation` und Exit 2.
- **Akzeptanzkriterien (messbar):** (1) [README §7](README.md) „alte `gateway`-Aufrufe bleiben Aliase auf denselben Handlern“ strukturell nachgewiesen (Identität der Handler-Funktionen, nicht nur ähnliches Verhalten) — mit der präzisen Zuordnung aus Schritt 2 und der ausdrücklichen Nicht-Aliasierung von `gateway status`/`service status`; (2) `DESIGN.md` §2 CLI-Tabelle vollständig bedienbar; (3) `plugins migrate-proposals` ist in der kanonischen Oberfläche vorhanden und funktionsfähig.
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_cli_aliases.py tests/system/test_ops_cli.py` | Ergebnis: ____ | Boundary-Nachweis: echte CLI-Prozesse beider Befehlsformen ____

### AP-16.4 — `bloodclaw health` mit Exit 0/1/2

- **Voraussetzungen und Dateien:** AP-16.3, Phase 2 (`Readiness`). Dateien: `src/bloodclaw/ops/health.py`, `src/bloodclaw/gateway/bootstrap.py` (MODIFY: Datenlieferant), `tests/component/test_ops_health.py`, `tests/system/test_ops_cli.py` (MODIFY).
- **Implementierungsschritte (Reihenfolge):**
  1. `check_health(config_path)` gemäß Abschnitt 6.3 implementieren: prüft Lockfile-Besitz, Erreichbarkeit des Gateways (lokaler Socket/Loopback), Event-Loop-Lebenszeichen, Bereitschaft für neue Arbeit (Recovery abgeschlossen, Pflichtreferenzen gültig, Kernisolation aktiv) und optionale Teilausfälle (einzelne Kanäle/Integrationen).
  2. Mapping auf Exit-Codes: alles bereit → 0; optionaler Teilausfall bei sonst bereit → 1 (`health_degraded`); blockierter Start, fehlende Kernisolation, inkonsistente Daten, unklare Besitzlage, unerreichbares Gateway **oder vorhandenes `gateway.sqlite` bei fehlender `protection/revocations.sqlite`** (`revocation_store_missing`, Phase-3-Schutzregister-Grenze) → 2 (`health_blocked`).
  3. `--json` liefert dieselbe Entscheidung maschinenlesbar mit Fehlercodes; lokale Abfrage ohne Modellaufruf; keine öffentlichen Diagnosedaten.
  4. `/health` in TUI und aktivierter Web-UI zeigt dieselbe Sicht (nur lesen).
- **Produktive Verdrahtung (Eingang → Senke):** CLI-Prozess → `check_health` → `GatewayBootstrap`-Zustand + Storage-Diagnose → Exit-Code/stdout; TUI `/health` → dieselbe Funktion.
- **Fehlercodes und Sicherheitsgrenzen:** `health_blocked`, `health_degraded`; defekter optionaler Kanal beeinträchtigt nur seine Route (Exit 1, nicht 2); fehlende Kernisolation blockiert (Exit 2).
- **Tests (exakte Pfade, Negativfälle):** `tests/component/test_ops_health.py`: bereit → 0; gestörter optionaler Kanal → 1; fehlende Sandbox → 2; unerreichbares Gateway (gestoppter Prozess) → 2; inkonsistente SQLite (korrupte Kopie) → 2; **vorhandenes `gateway.sqlite` mit gelöschter `protection/revocations.sqlite` → 2 mit `revocation_store_missing`** (niemals still ein leerer Schutzstand); Pause aktiv → 1 mit sichtbarem Pause-Grund (Pause ist eingeschränkter Betrieb, kein Startfehler); `tests/system/test_ops_cli.py`: Exit-Codes als echte Prozess-Rückgabewerte.
- **Akzeptanzkriterien (messbar):** (1) `DESIGN.md` §2 „Exit 0 bei Bereitschaft, 1 bei eingeschränktem Betrieb, 2 bei blockiertem Start oder unerreichbarem Gateway“ als Prozess-Exit-Codes nachgewiesen; (2) `DESIGN.md` §14 „Einrichtung und Diagnose“ („Fehlende Sandbox blockiert Bereitschaft, gestörter optionaler Kanal nur seine Route“) grün.
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_ops_health.py tests/system/test_ops_cli.py -k health` | Ergebnis: ____ | Boundary-Nachweis: echte Prozess-Exit-Codes ____

### AP-16.5 — `bloodclaw doctor` standardmäßig read-only

- **Voraussetzungen und Dateien:** AP-16.4. Dateien: `src/bloodclaw/ops/doctor.py`, `tests/component/test_ops_doctor.py`.
- **Implementierungsschritte (Reihenfolge):**
  1. `run_doctor` und `collect_findings` nach [Diagnosevertrag](tooling.md#diagnose) implementieren. Schnelle lokale Befunde von tiefer Integritätsprüfung trennen. Auch bei unlesbarer Konfiguration sichere unabhängige Befunde liefern.
  2. Jede Feststellung wird als `DoctorFinding` mit stabilem Code, Severity, i18n-Schlüssel und optionaler `repair_id` ausgegeben; `--json` für maschinenlesbare Ausgabe; getrennte Fehlercodes.
  3. Tiefe Prüfungen nur auf geschützter Diagnosekopie. WAL berücksichtigen und bei externem FTS5-Inhalt den Abgleich mit `rank=1` ausführen.
  4. In T3 nach AP-16.6/7 den gesonderten Fix-Pfad mit frischer, plangebundener Betreiberbestätigung und geprüfter Sicherung ergänzen. Kein boolescher Freigabeparameter.
- **Produktive Verdrahtung:** CLI → `run_doctor` → Bericht. Separat Plan → Bestätigung → Sicherung und Prüfung → gezielte Reparatur → erneute Diagnose.
- **Fehlercodes und Sicherheitsgrenzen:** `doctor_readonly_violation`, `doctor_confirmation_missing`, `backup_failed` (im Fix-Pfad); Reparatur nur nach explizitem Plan, Bestätigung und Vorabsicherung (ARCHITECTURE §14.1 Punkt 5).
- **Tests (exakte Pfade, Negativfälle):** `tests/component/test_ops_doctor.py`: Read-only-Lauf auf präpariertem Bestand mit absichtlich eingebauten Fehlern (verwaiste Lease-Zeile, fehlende Bindung, Rechtefehler) findet jede Feststellung mit Code; Datei-Hashes aller Daten vorher/nachher identisch (Read-only-Beweis); `--fix` ohne Bestätigung → `doctor_confirmation_missing` und keine Änderung; `--fix` mit Bestätigung, aber fehlgeschlagener Sicherung → Abbruch ohne Änderung; Korruptionsfall: doctor meldet, verändert nichts.
- **Akzeptanzkriterien (messbar):** (1) `DESIGN.md` §14 „Einrichtung und Diagnose“ („Doctor ohne Fix verändert keine Daten“) durch Hash-Vergleich automatisiert bewiesen; (2) `DESIGN.md` §2 „Nur prüfen oder Reparaturplan mit Folgen, Sicherung und Bestätigung anbieten. Keine automatische Änderung an Berechtigungen oder Konten.“ grün.
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_ops_doctor.py` | Ergebnis: ____ | Boundary-Nachweis: Hash-Vergleich aller Datendateien vorher/nachher ____

### AP-16.6 — Konsistente Sicherung mit Manifest und Verschlüsselung

- **Voraussetzungen und Dateien:** AP-16.1 und T1. Die Sicherung ist unabhängig vom Fix-Pfad. Dateien: `src/bloodclaw/storage/backup.py`, `src/bloodclaw/ops/backup.py`, `pyproject.toml`, `uv.lock`, `tests/component/test_backup_manifest.py`, `tests/integration/test_backup_restore.py` (ADD, Sicherungsanteil).
- **Implementierungsschritte (Reihenfolge):**
  1. `create_backup` gemäß Abschnitt 6.1 implementieren: über die zuständigen Komponenten alle Schreibvorgänge kurz anhalten (Pause der Schreibpfade, keine Locks über Netzwerk/Modell); jede SQLite-Datenbank (`gateway.sqlite`, `cron/jobs.db`, `sop/runs.db`) über `sqlite3.Connection.backup()` in eine Zieldatei sichern — konsistent bei aktivem WAL, keine Einzeldatei-Kopien. Die Schreibbarriere gilt über alle Stores und Dateiänderungen hinweg bis ein gemeinsamer, unveränderlicher Stand bereitliegt. Bei unerwarteten externen Änderungen abbrechen. Archivierung und Verschlüsselung anschließend außerhalb der Barriere ausführen. Für offline gestoppte Dienste direkte Snapshot-Erstellung unter exklusivem Wartungsbesitz ohne Bootstrap ermöglichen.
  2. Kanonische Dateimenge gemäß `OPS_BACKUP_INCLUDE` erfassen (Workspace-Steuerdateien, `memory/`, `skills/`, `DREAMS.md`, `costs.jsonl`, `config.toml` mit ausschließlich Referenzen/Handles, Checkpoints, `plugin_generations/`) mit Dateigröße und SHA-256 je Datei in `backup_manifest_files`; Ausschlussmenge `OPS_BACKUP_EXCLUDE` (PE-16-3, bereinigt um die undefinierten Pfade `grants/`, `sessions.keys`, `tombstones/`) wird mit `included=0` und `exclusion_reason` dokumentiert, nie mit Inhalt gesichert: Secrets, `protection/` (darin die geschützte `protection/revocations.sqlite`), temporäre Browserprofile, `tmp/`, `.venv/`, Logs. Vor Hashbildung ausschließlich die bereinigte, kompakte Kopie gemäß T3 verwenden. Live-Daten unverändert lassen.
  3. Optional angelegte Workspace-Dateien nur bei tatsächlichem Vorhandensein aufnehmen. Bei mehreren Eigentümern und Agenten den Workspace-Teil je registrierter Wurzel getrennt und über opake Archivpfade abbilden. Ungeprüfte Fremd-Checkouts niemals rekursiv übernehmen. Manifest mit `format_version = 1`, `gateway_schema_version`, `app_version` in `backup_manifests` schreiben; Archiv aus den gesicherten Dateien bauen.
  4. Verschlüsselung (PE-16-2): AES-256-GCM über die `cryptography`-Bibliothek (PyCA) als explizite Abhängigkeitgruppe `ops-backup` in `pyproject.toml`/`uv.lock`; Schlüssel aus separater Datei `ops.backup.key_file` (Standard `~/.config/bloodclaw/backup.key`, Rechte 0600, außerhalb Datenwurzel und Backup-Ziel), zufällig generiert bei Ersteinrichtung, niemals im Archiv, Manifest oder in der Config als Wert (nur `key_handle`); fehlt die Gruppe oder der Schlüssel bei inhaltshaltigem Backup → `backup_encryption_unavailable`/`backup_key_missing` (fail closed); `encryption='none'` ist nur für reine Metadaten-Manifeste ohne Workspace-Inhalte zulässig.
  5. `verify_backup` implementieren: Archiv-Hash, je-Datei-Hashes gegen das Manifest, Formatversion; Ergebnis setzt `state='verified'` mit `verified_at`; Abweichung → `manifest_hash_mismatch` und `state='failed'`.
  6. CLI: `bloodclaw backup create`, `bloodclaw backup verify <Archiv>`, `bloodclaw backup restore <Archiv> --dry-run` (Restore-Logik in AP-16.7); Retention nach `retention_count`/`retention_days` markiert alte Manifeste als `superseded` (Archive werden nicht automatisch gelöscht).
- **Produktive Verdrahtung (Eingang → Senke):** CLI-Prozess → `ops/backup.py` → `storage/backup.py:create_backup` → SQLite-Backup-API + Dateisystem → verschlüsseltes Archiv in `ops.backup.target_dir` → Manifestzeilen über Storage-Worker.
- **Fehlercodes und Sicherheitsgrenzen:** `backup_failed`, `backup_verification_failed`, `backup_encryption_unavailable`, `backup_key_missing`, `manifest_hash_mismatch`, `manifest_version_unsupported`; keine automatische Cloud-Ablage; Schlüssel getrennt vom Laufzeit-Secret-Store verwaltet.
- **Tests (exakte Pfade, Negativfälle):** `tests/component/test_backup_manifest.py`: Manifest mit allen Include-Dateien und korrekten Hashes; jede Exclude-Kategorie fehlt nachweislich im Archiv (Dateiliste durchsucht) und ist mit Grund in `backup_manifest_files` dokumentiert; Keine aktiven Grants, OTPs oder beantwortbaren Freigaben im archivierten Store, unveränderte Live-Daten, und es existieren keine Archiv-Einträge unter `grants/`, `sessions.keys` oder `tombstones/`; `config.toml` im Archiv enthält keinen Secret-Wert (Marker-Suche); Manipuliertes Archiv (ein Byte geändert) → `manifest_hash_mismatch`; unbekannte `format_version` → `manifest_version_unsupported`; fehlende `cryptography`-Gruppe → `backup_encryption_unavailable`; Schlüsseldatei mit falschen Rechten (0644) → Ablehnung. `tests/integration/test_backup_restore.py` (Sicherungsanteil): Backup bei laufendem Gateway mit aktivem WAL und gleichzeitigem Schreiber → danach `PRAGMA integrity_check` auf der Sicherungskopie ok und Zeilenzahlen konsistent (kein torn write).
- **Akzeptanzkriterien (messbar):** (1) ARCHITECTURE §14.2 „SQLite-Datenbanken über die Backup-Schnittstelle sichern. Einzeldatenbank-Kopien bei laufender WAL-Nutzung genügen nicht.“ durch den Integritätstest bei gleichzeitigem Schreiber bewiesen; (2) `DESIGN.md` §14 „Datensicherung“ („Mit realer SQLite-WAL sichern“) grün; (3) kein Secret-Marker und keine Datei aus der Ausschlussmenge im Archiv.
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_backup_manifest.py tests/integration/test_backup_restore.py -k backup` | Ergebnis: ____ | Boundary-Nachweis: echtes Archiv, Hash-/Marker-Prüfung, WAL-Integritätstest ____

### AP-16.7 — Isolierter Restore mit Schutzabgleich

- **Voraussetzungen und Dateien:** AP-16.6, Schreibpfad für `protection/revocations.sqlite` aus den Phasen 3/8/12 (Voraussetzung; diese Phase konsumiert lesend). Dateien: `src/bloodclaw/ops/restore.py`, `tests/component/test_restore_guards.py`, `tests/integration/test_backup_restore.py` (MODIFY, Restore-Anteil).
- **Implementierungsschritte (Reihenfolge):**
  1. `plan_restore` gemäß Abschnitt 6.2 implementieren: Archiv in ein **neues, privates** Zielverzeichnis (`restore_target_not_empty` bei vorhandenem Inhalt) entpacken — ohne aktive Netzverbindungen; vor Übernahme je Eintrag prüfen: absolute Pfade und `..`-Traversal → `skipped_traversal`/`restore_traversal_denied`; Symlinks/Hardlinks → `skipped_link`/`restore_link_denied`; doppelte Ziele → `skipped_conflict`; Format- und Schema-Versionen (Manifest ↔ aktueller Code) → `skipped_version`/`restore_version_incompatible`; Hash je Datei gegen Manifest.
  2. Schutzabgleich: `protection/revocations.sqlite` (außerhalb der Restore-Wurzel, [README §5](README.md)) **kandidatenbasiert über den keyword-only Phase-3-Vertrag** prüfen: die Memory-Restore-Kandidaten aus `memory_index`/`memory_meta`/`knowledge_edges`/Sessions werden iteriert und je Memory-Kandidat `revocations.is_revoked(*, kind="memory_source", subject_kind=<lokaler Typ>, subject_ref=<Kandidaten-Ref>, owner_scope=PrincipalRegistry.make_owner_scope(owner, agent), now=now)` aufgerufen; jede Grant-Zeile wird gesondert mit `is_revoked(*, kind="grant", subject_kind="plugin_development_grant", subject_ref=grant_ref, owner_scope=PrincipalRegistry.make_owner_scope(owner, agent), now=now)` geprüft — konkrete Klasse `RevocationService` aus `src/bloodclaw/storage/revocations.py` importieren (ADD-Owner Phase 3), kein MODIFY, keine neue `kind`-Vokabel, `owner_scope` niemals als `owner + ':' + agent`; **niemals Rohreferenzen aus der Schutz-DB listen** (keine Listenfunktion, keine Rohreferenzen in der Schutz-DB). Fail closed: fehlende/unlesbare Schutz-DB → `RevocationError` statt `False`. Vergessene Quellen → `skipped_forgotten` mit Zähler `forgotten_sources_skipped`; Grant-Zeilen aus Altarchiven gegen den aktuellen Schutzstand prüfen und unabhängig vom Ergebnis entfernen — widerrufene Grants/Bindungen → `skipped_revoked` mit Zähler `revoked_grants_skipped`; fehlt die Datei → `revocation_check='missing'` und **kein** `apply_restore` möglich (nur Dry-Run-Darstellung, `restore_revocations_missing`); Konflikt → `revocation_check='conflict'` und Sperre der betroffenen Arbeit. Der Restore legt die Schutzdatenbank **niemals** still als leeren Stand neu an (`RevocationService.initialize()` nur bei nachweislich frischer Installation ohne `gateway.sqlite`, sonst `revocation_store_missing`).
  3. Vor Übernahme zusätzlich die Buch-Epoche jedes Scopes nach AP-15.7 gegen das aktuelle Schutzregister prüfen. Eine vor einem Reset gesicherte Sicht niemals neu erzeugen. Optionale Bootstrap-Dateien nur bei tatsächlichem Vorhandensein sichern und den abgeschlossenen Dialog nicht erneut auslösen. `apply_restore` implementieren: nur bei gestopptem Gateway, nach erfolgreichem Dry-Run und expliziter Bestätigung (`restore_confirmation_missing` sonst); schreibt `restore_decisions` (`decision='applied'`, `decided_by`) und `restore_file_decisions` je Datei; vergessene Quellen und Widerrufe werden niemals reaktiviert; neuere Budgetbuchungen und externe Nebenwirkungen werden gegen den aktuellen Stand geprüft und bei Unsicherheit gesperrt; der vorherige Bestand bleibt bis zur Abnahme erhalten; wiederhergestellte Integrationen (Kanäle, MCP, GitHub, SSH) müssen vor Aktivierung neu autorisiert werden.
  4. CLI: `bloodclaw backup restore <Archiv> --dry-run` zeigt den Plan (Aktionen je Datei, Zähler, Revocation-Check); ohne `--dry-run` ist die lokale Bestätigung vor Umschaltung erforderlich (`DESIGN.md` §2).
- **Produktive Verdrahtung (Eingang → Senke):** CLI-Prozess → `ops/restore.py:plan_restore` → Archiv + `protection/revocations.sqlite` + aktueller Bestand → `RestorePlan` → bei Bestätigung `apply_restore` → Zieldatenwurzel + `restore_decisions`/`restore_file_decisions`.
- **Fehlercodes und Sicherheitsgrenzen:** `restore_traversal_denied`, `restore_link_denied`, `restore_version_incompatible`, `restore_revocation_present`, `restore_forgotten_source`, `restore_revocations_missing`, `restore_confirmation_missing`, `restore_target_not_empty`, `manifest_hash_mismatch`; bei Unsicherheit betroffene Arbeit sperren; keine Wiederauslieferung alter Nachrichten, keine Wiederbelebung von Grants.
- **Tests (exakte Pfade, Negativfälle):** `tests/component/test_restore_guards.py`: Archiv mit `../`-Eintrag → `skipped_traversal`; Symlink-Eintrag → `skipped_link`; doppeltes Ziel → `skipped_conflict`; Manifest mit älterer/neuerer `format_version` → `skipped_version`; manipulierter Datei-Hash → Plan schlägt fehl; **Negativ Schutzregister:** Restore mit fehlender `protection/revocations.sqlite` legt keine leere Schutz-DB an (Datei existiert danach nachweislich nicht) und blockiert mit `restore_revocations_missing`. `tests/integration/test_backup_restore.py` (Restore-Anteil): realer WAL-Backup erstellen → danach Quelle vergessen und Grant widerrufen (je über den keyword-only Phase-3-Vertrag `revocations.record(*, kind="memory_source", subject_kind=<lokaler Typ>, subject_ref=<ref>, owner_scope=PrincipalRegistry.make_owner_scope(owner, agent), reason_code="forget", created_at=now, expires_at=None)` in der **live** `protection/revocations.sqlite`) → Restore in isoliertes Verzeichnis → vergessene Quelle fehlt nachweislich im Ziel und der widerrufene Grant ist nicht aktiv, da neue Archive keine aktiven Grants enthalten. Zusätzlich Altarchiv mit Grant prüfen (`skipped_forgotten`/`skipped_revoked` in `restore_file_decisions`, Kandidateniteration über `is_revoked`, kein Listen aus der Schutz-DB); fehlendes `protection/revocations.sqlite` → `restore_revocations_missing`, kein Apply; Restore ohne Bestätigung → `restore_confirmation_missing`; manipuliertes Archiv, fehlender Löschstand und fehlgeschlagene Migration lassen den bisherigen Bestand unverändert (Hash-Vergleich).
- **Akzeptanzkriterien (messbar):** (1) `DESIGN.md` §14 „Datensicherung“ vollständig grün („Restore darf beides nicht reaktivieren. Manipuliertes Archiv, fehlender Löschstand und fehlgeschlagene Migration lassen den bisherigen Bestand unverändert.“); (2) `BUILD_PLAN.md` Etappe 16 Punkt 3 („Nach Sicherung vergessene Quellen dürfen nicht wieder erscheinen. Erst nach Prüfung Arbeit freigeben.“) bewiesen; (3) AGENTS.md „Nach Restore Löschstand und Widerrufe erneut prüfen“ strukturell im Code verankert.
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_restore_guards.py tests/integration/test_backup_restore.py` | Ergebnis: ____ | Boundary-Nachweis: echtes Archiv + echte protection/revocations.sqlite ____

### AP-16.8 — `bloodclaw update check`

- **Voraussetzungen und Dateien:** AP-16.3. Dateien: `src/bloodclaw/ops/update.py`, `tests/system/test_ops_cli.py` (MODIFY).
- **Implementierungsschritte (Reihenfolge):**
  1. `check_update(config_path) -> UpdateReport` implementieren: vergleicht installierte Version (Paket-Metadaten) und `gateway_schema_version` gegen die konfigurierte Update-Quelle (Default: keine Quelle konfiguriert → Befund „keine Quelle“, kein Netzwerkzugriff); prüft Herkunft und Version vor jedem Update-Vorschlag.
  2. Ausgabe: verfügbare Version, Kompatibilität (Schema-Migration nötig?), erforderliche Maßnahmen; Installation erfolgt **nicht** durch diesen Befehl — sie erfordert einen separaten Betreiberauftrag (`DESIGN.md` §2).
  3. T5 aus [Wartung und Updates](tooling.md#wartung-und-updates) separat implementieren. Erst nach geprüfter Sicherung und Migrationsprobe wechseln. Den Kandidaten ohne Dispatch testen und nach dem Wechsel vor Freigabe erneut prüfen.
- **Produktive Verdrahtung (Eingang → Senke):** CLI-Prozess → `check_update` → Paket-Metadaten + Config → Befund an stdout; kein Schreibzugriff auf den Bestand.
- **Fehlercodes und Sicherheitsgrenzen:** `update_check_failed`; keine eigenmächtige Paketinstallation; kein Netzwerk ohne konfigurierte Quelle.
- **Tests (exakte Pfade, Negativfälle):** `tests/system/test_ops_cli.py`: ohne konfigurierte Quelle → Befund ohne Netzwerkzugriff (Socket-Zähler == 0); mit simulierter Quelle → Versionsvergleich korrekt; inkompatible Schema-Version → Warnung mit Migrationspflicht statt Installationsangebot.
- **Akzeptanzkriterien (messbar):** (1) `DESIGN.md` §2 „`bloodclaw update check`: Version und Kompatibilität prüfen. Installation erfordert einen separaten Betreiberauftrag.“ grün; (2) ARCHITECTURE §14.1 Punkt 5 „Vor Updates Herkunft und Version prüfen, Migration an einer Kopie proben, Sicherung verifizieren“ als Verfahren dokumentiert und im Update-Auftrag getestet.
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/system/test_ops_cli.py -k update` | Ergebnis: ____ | Boundary-Nachweis: echter CLI-Prozess, Socket-Zähler ____

### AP-16.9 — Native systemd- und Kiri-Definitionen unter `deploy/`

- **Voraussetzungen und Dateien:** AP-16.3. Dateien: `deploy/native/bloodclaw-gateway.service`, `deploy/native/bloodclaw-worker.service`, `deploy/kiri/gateway.container`, `deploy/kiri/worker.container`, `deploy/kiri/bloodclaw.compose.yaml`, `tests/system/test_deploy_native.py`, `tests/live/test_kiri_runtime.py`. **Begriffsklärung (verbindlich):** `BUILD_PLAN.md` Etappe 16 Punkt 1 spricht von „Dockerfile- und Compose-Prüfungen“ — das ist **historische Roadmap-Terminologie**; das verbindliche Ziel bleibt `deploy/kiri/gateway.container`, `deploy/kiri/worker.container` und `deploy/kiri/bloodclaw.compose.yaml` gemäß [README §4](README.md). `BUILD_PLAN.md` selbst wird nicht geändert; Abweichung und Fortschritt werden in dieser Checkliste und im PR-Nachweis geführt.
- **Implementierungsschritte (Reihenfolge):**
  1. `deploy/native/bloodclaw-gateway.service` mit eigener unprivilegierter Identität und absolutem `ExecStart` auf das installierte `bloodclaw serve gateway` im Vordergrund erstellen. Kein Aufruf von `service start` oder `uv` in der Unit. Neustarts begrenzen, keine Umgebungs-Secrets.
  2. `deploy/native/bloodclaw-worker.service` erstellen: **separater** OS-Benutzer (z. B. `bloodclaw-worker`), erzwungene Sandbox (Backend aus Phase 3), begrenztes Arbeitsverzeichnis, kein Leserechte auf die Gateway-Datenwurzel, kein Netzwerk standardmäßig. Absoluter Vordergrund-Einstieg `bloodclaw serve worker`.
  3. `deploy/kiri/gateway.container` und `deploy/kiri/worker.container` sowie `deploy/kiri/bloodclaw.compose.yaml` erstellen: Gateway unprivilegiert mit persistentem Datenverzeichnis; Worker unprivilegiert **ohne** Gateway-Volume, **ohne** Host-Netzwerk, **ohne** Runtime-Socket; beide aus demselben `uv.lock` (Image-Build mit `uv sync --locked`).
  4. `tests/system/test_deploy_native.py`: statische Prüfungen der Unit-Dateien (getrennte Benutzer, keine Secret-Umgebungsvariablen, Restart-Begrenzung) **und** ein echter nativer Dienstlauf (Gateway starten, health 0, Worker startet getrennt, Tool-Aufruf läuft im Worker-Prozess mit anderer UID).
  5. `tests/live/test_kiri_runtime.py` als opt-in Live-Test anlegen (Marker `live`): Container bauen, Session und Job anlegen, Container ersetzen, genau eine Fortsetzung prüfen; Worker-Zugriff auf Secrets, Gateway-Daten und Runtime-Socket muss scheitern. Ohne ausgeführten Live-Lauf bleibt die Kiri-Betriebsfreigabe blockiert ([README §7](README.md)).
- **Produktive Verdrahtung:** T4 → verifizierte Release-Generation → systemd/Kiri → getrennte Vordergrundprozesse → Health und echter Worker-Dispatch. Die Dienstaktionen verwenden den Manager nur von außen.
- **Fehlercodes und Sicherheitsgrenzen:** `service_second_generation`, `health_blocked`; kein Prozess erhält den Kiri-Socket; bei Ausfall der Isolation kein Wechsel auf lokale Ausführung.
- **Tests (exakte Pfade, Negativfälle):** `tests/system/test_deploy_native.py`: Unit-Dateien statisch geprüft; nativer Dienstlauf mit UID-Trennung (Gateway-UID != Worker-UID bei Tool-Aufruf); Worker-Zugriff auf Gateway-Datenwurzel scheitert (Permissions); zweiter Gateway-Start → `service_second_generation`. `tests/live/test_kiri_runtime.py` (opt-in): siehe Schritt 5; statische Compose-Prüfung (kein Gateway-Volume im Worker, kein Runtime-Socket) läuft zusätzlich offline in `tests/system/test_deploy_native.py`.
- **Akzeptanzkriterien (messbar):** (1) `BUILD_PLAN.md` Etappe 16 Punkt 1 („Natives Dienstpaket und Kiri-Definition mit getrenntem Gateway und Worker aus derselben gesperrten Abhängigkeitsbasis“) nativ vollständig grün, Kiri statisch grün; (2) `DESIGN.md` §14 „Deployment“ nativ grün, Kiri-Anteil als **Blocker KIRI** in der Matrix geführt bis `tests/live/test_kiri_runtime.py` tatsächlich ausgeführt wurde; (3) [README §7](README.md) „Statische Containerdateiprüfungen ersetzen keinen Laufzeitsnachweis“ in der Matrix sichtbar.
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/system/test_deploy_native.py` | Ergebnis: ____ | Boundary-Nachweis: echter Dienstlauf mit UID-Trennung ____
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -m live tests/live/test_kiri_runtime.py` (nur expliziter Auftrag) | Ergebnis: ____ | Boundary-Nachweis: Kiri-Laufzeit; bis dahin Blocker KIRI ____

### AP-16.10 — Pause, Recovery, Shutdown und keine zweite Gateway-Generation

- **Voraussetzungen und Dateien:** AP-16.3, AP-16.4, Phase 2 (`GatewayBootstrap`). Dateien: `src/bloodclaw/gateway/bootstrap.py` (MODIFY), `src/bloodclaw/ops/service.py` (MODIFY), `tests/integration/test_service_pause_recovery.py`.
- **Implementierungsschritte (Reihenfolge):**
  1. Startreihenfolge vervollständigen (ARCHITECTURE §14.1 Punkt 2): vor Annahme von Arbeit Besitz (Lockfile), Schemaversion, Pflichtreferenzen, Sicherheitsregeln und **Recovery** prüfen; **`RevocationService.initialize()` läuft vor `Readiness.READY`** (Phase 3): Die Schutzdatenbank `protection/revocations.sqlite` wird **nur** bei nachweislich frischer Installation ohne `gateway.sqlite` neu angelegt; bei vorhandenem Gateway-Bestand und fehlender Schutz-DB blockiert `revocation_store_missing` den Start — niemals still einen leeren Schutzstand erzeugen. Bereitschaft (`Readiness.READY`) erst nach abgeschlossener Recovery melden; ein dauerhaft fehlerhafter Start erzeugt keine schnelle Neustartschleife (Backoff mit Obergrenze).
  2. Pause vervollständigen (Punkt 4): globale Pause in `gateway_state` festschreiben, neue Dispatches und Zeitgeber sperren, laufende Aufrufe abbrechen, ausstehende Bestätigungen entwerten; Status, lokale Reparatur und autorisierte Wiederaufnahme bleiben möglich; Neustart hebt die Pause nicht auf.
  3. Kontrolliertes Herunterfahren implementieren: Eingänge schließen, Checkpoints sichern, Worker innerhalb der Grace-Frist beenden, ungeklärte Arbeit markieren; **keine zweite Generation** bei unbestätigter Beendigung (Lockfile bleibt bis zum bestätigten Stop gehalten; `service_second_generation` beim Gegenversuch).
  4. Recovery-Regeln aus Phase 2/9 scharf schalten: unterbrochene Aufgaben, Checkpoints und gestagte Writes werden wiederaufgenommen oder sauber abgebrochen; Hintergrundtasks nur bei nachweislich fehlendem Besitzer als `lost`/`timed_out`; unklare Besitzverhältnisse bleiben unangetastet; ungeklärte Nebenwirkungen werden vor Wiederholung abgeglichen (keine automatische Wiederholung).
- **Produktive Verdrahtung (Eingang → Senke):** `service start` → Dienstmanager → `serve gateway` → `GatewayBootstrap.start` → Besitz/Schema/Recovery → `Readiness` → `health` Exit 0; `service stop` → Shutdown-Sequenz → Lockfile-Freigabe erst nach bestätigter Beendigung.
- **Fehlercodes und Sicherheitsgrenzen:** `service_second_generation`, `health_blocked`, `revocation_store_missing` (vorhandenes `gateway.sqlite` ohne Schutz-DB blockiert den Start, Phase-3-Grenze); fail closed bei unklarer Besitzlage; keine automatische Wiederholung ungeklärter Wirkungen.
- **Tests (exakte Pfade, Negativfälle):** `tests/integration/test_service_pause_recovery.py` mit echten Prozessen: Pause setzen → Prozess killen → Neustart → Pause weiterhin aktiv und Dispatches gesperrt; Neustart **während** eines Tool-Aufrufs → keine automatische Wiederholung der ungeklärten Wirkung (Aufrufzähler am Mock == 1), Aufgabe als ungeklärt markiert; zweiter Start bei laufender Instanz → `service_second_generation`; Crash mitten in der Recovery → nächster Start schließt Recovery ab, bevor `health` 0 meldet; kontrolliertes `service stop` → Lockfile frei, erneuter Start möglich; Kill -9 ohne Shutdown → Lockfile-Verwaister wird beim nächsten Start geprüft und nur bei nachweislich totem Besitzer übernommen; **Negativ Schutzregister:** Start mit vorhandenem `gateway.sqlite` und gelöschter `protection/revocations.sqlite` → Start blockiert mit `revocation_store_missing`, es wird keine leere Schutz-DB angelegt; Start in frischer Installation ohne `gateway.sqlite` → Schutz-DB wird einmalig neu angelegt (0700/0600).
- **Akzeptanzkriterien (messbar):** (1) `DESIGN.md` §14 „Dienstwechsel“ („Kein zweiter Besitzer, keine automatische Wiederholung einer ungeklärten Wirkung. Pause überlebt Neustart.“) nativ automatisiert grün, Kiri-Anteil Blocker KIRI; (2) `BUILD_PLAN.md` Etappe 16 Punkt 2 („Bereitschaft erst nach Recovery melden“, „keine zweite Gateway-Generation“) bewiesen.
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/integration/test_service_pause_recovery.py` | Ergebnis: ____ | Boundary-Nachweis: echte Prozesse, Kill/Neustart-Szenarien ____

## 9. End-to-End-Abläufe

1. **Hauptpfad Ersteinrichtung:** Offline-Bootstrap → `bloodclaw install` → `bloodclaw onboard` → Prüfungen (Python, Lockfile, SQLite/FTS5, Isolation) → Vorschau → Bestätigung → atomare Config → `service start` → `RevocationService.initialize()` legt die Schutz-DB einmalig neu an (frische Installation ohne `gateway.sqlite`) → Recovery → `health` Exit 0 → erster Turn möglich.
2. **Hauptpfad Backup:** `bloodclaw backup create` → Schreibpfade kurz angehalten → SQLite-Backup-API je Datenbank (WAL-konsistent, `gateway.sqlite` nach T3 ohne aktive Grants) → kanonische Dateien mit SHA-256 → Ausschlussmenge dokumentiert (Secrets/Session-Schlüssel, `protection/`, keine Tombstones-Dateien) → AES-256-GCM-Archiv mit separat verwaltetem Schlüssel → Manifest in `backup_manifests`/`backup_manifest_files` → `bloodclaw backup verify <Archiv>` setzt `state='verified'`.
3. **Hauptpfad Restore:** Gateway gestoppt → `bloodclaw backup restore <Archiv> --dry-run` in neues privates Verzeichnis → Traversal-/Link-/Versions-/Hash-Prüfungen → kandidatenbasierter Abgleich gegen die **live** `protection/revocations.sqlite`: Memory-Kandidaten über `is_revoked(*, kind="memory_source", subject_kind, subject_ref, owner_scope=PrincipalRegistry.make_owner_scope(owner, agent), now)`, jede Grant-Zeile gesondert über `is_revoked(*, kind="grant", subject_kind="plugin_development_grant", subject_ref=grant_ref, owner_scope=PrincipalRegistry.make_owner_scope(owner, agent), now)`; niemals Rohreferenzen aus der Schutz-DB listen → Plan mit `skipped_forgotten`/`skipped_revoked`-Zählern → lokale Bestätigung → `apply_restore` → `restore_decisions` mit `decision='applied'` → Integrationen neu autorisieren → `service start` → `health`.
4. **Fehlerpfad fehlender Löschstand:** `protection/revocations.sqlite` fehlt → `plan_restore` liefert `revocation_check='missing'` → kein Apply möglich (`restore_revocations_missing`), es wird keine leere Schutz-DB angelegt → Bestand bleibt isoliert unverändert; ein anschließender Start mit vorhandenem `gateway.sqlite` blockiert mit `revocation_store_missing`.
5. **Fehlerpfad manipuliertes Archiv:** ein Byte im Archiv geändert → `verify_backup`/`plan_restore` scheitert mit `manifest_hash_mismatch` → bisheriger Bestand unverändert (Hash-Nachweis).
6. **Abbruch/Shutdown:** `service stop` → Eingänge schließen → Checkpoints sichern → Worker innerhalb Grace beenden → ungeklärte Arbeit markieren → Lockfile erst nach bestätigter Beendigung freigeben; Kill -9 dazwischen → nächster Start prüft Lockfile-Verwaistenstand und übernimmt nur bei nachweislich totem Besitzer.
7. **Neustart mit Pause:** Pause aktiv → Prozess neu gestartet → Recovery läuft → Pause weiterhin aktiv → `health` Exit 1 mit Pause-Grund → autorisiertes Resume hebt die Pause auf.

## 10. High-Throughput-Teststrategie

- **Gebündelte Änderungen:** CLI-Umbau (AP-16.3) wird als ein zusammenhängender Satz mit Alias-Tabelle umgesetzt; deploy-Dateien (AP-16.9) in einem Durchgang mit statischer Prüfung.
- **Gezielte Paketprüfungen:** Pro Arbeitspaket genau die genannten Testdateien; keine projektweiten Läufe zwischen Einzeländerungen; Ruff/Typprüfer nur auf betroffene Pfade.
- **Abschlusslauf pro PR:** vollständige Typprüfung, Offline-Suite (`-m "not live"`) und Replay gemäß `BUILD_PLAN.md`; `tests/live/test_kiri_runtime.py` und weitere Live-Tests nur expliziter opt-in mit `BLOODCLAW_TEST_*`-Credentials, nie in CI.
- **Echte SQLite-Nutzung:** Migrations-, Backup- und Restore-Tests gegen echte SQLite-Dateien im WAL-Modus; Integritätstests mit gleichzeitigem Schreiber; nie gegen Mocks.
- **Injizierte Zeit/Zufall/Prozesse:** Uhren für Retention und Fristen, injizierbare Fehler zwischen Backup-Schritten (Abbruchfälle), echte Prozesse für Pause/Recovery/Shutdown und zweite-Generation-Fälle; Cancel-/Timeout-Fälle Pflicht in `test_service_pause_recovery.py`.

## 11. User-Boundary-Matrix

| Nutzeraktion | Äußerste Grenze | Umgebung/Viewport | Erwartung | Erforderlicher Beweis |
|---|---|---|---|---|
| `bloodclaw onboard` zweimal auf demselben Bestand | CLI-Prozess | nativ, frische Umgebung | Bestehende Dateien unverändert (Hash-Vergleich) | `tests/system/test_ops_cli.py -k onboard` |
| `bloodclaw service start` bei laufender Instanz | Lockfile + Dienstmanager | nativ | `service_second_generation`, Exit 2, keine zweite schreibende Generation | `tests/integration/test_service_pause_recovery.py` |
| `bloodclaw health` in vier Zustandsklassen | CLI-Prozess | nativ | Exit 0/1/1(Pause)/2 korrekt je Lage | `tests/component/test_ops_health.py` + `tests/system/test_ops_cli.py` |
| `bloodclaw doctor` ohne `--fix` | CLI-Prozess + Dateisystem | nativ | Keine Datenänderung (Hash-Nachweis), Findings mit Codes | `tests/component/test_ops_doctor.py` |
| `bloodclaw doctor --fix` ohne Bestätigung | CLI-Prozess | nativ | `doctor_confirmation_missing`, keine Änderung | `tests/component/test_ops_doctor.py` |
| `bloodclaw backup create` bei laufendem Gateway mit WAL | CLI-Prozess + SQLite-Backup-API | nativ | Konsistente Kopie (`integrity_check` ok), Manifest mit Hashes, Ausschlüsse dokumentiert | `tests/integration/test_backup_restore.py` |
| `bloodclaw backup restore --dry-run` eines Altarchivs mit vergessener Quelle und widerrufenem Grant | Restore-Planung + `protection/revocations.sqlite` | isoliertes Verzeichnis | Beide werden übersprungen und gezählt; kein Apply ohne Bestätigung | `tests/integration/test_backup_restore.py` |
| Restore ohne `protection/revocations.sqlite` | Restore-Gate | isoliertes Verzeichnis | `restore_revocations_missing`, Bestand unverändert | `tests/component/test_restore_guards.py` |
| Pause über Neustart | Gateway-Prozess | nativ | Pause bleibt aktiv, Dispatches gesperrt, `health` Exit 1 | `tests/integration/test_service_pause_recovery.py` |
| Neustart während Tool-Aufruf | Gateway + Worker | nativ | Keine automatische Wiederholung (Aufrufzähler == 1), Aufgabe ungeklärt markiert | `tests/integration/test_service_pause_recovery.py` |
| Kiri-Container ersetzen mit laufender Session | Kiri-Laufzeit | Kiri | Genau eine Fortsetzung; Worker ohne Gateway-Zugriff | `tests/live/test_kiri_runtime.py` — **Blocker KIRI bis ausgeführt** |
| `/health` und `/doctor` in TUI | TUI-Renderer | TUI 80×24 | Lesende Sicht mit denselben Codes wie CLI | `tests/system/test_ops_cli.py` + TUI-Anteil |
| Installation und Zweitlauf | Lokale CLI ohne Checkout | nativ und Kiri-Host | Bestehende Daten unverändert, kein erneutes Onboarding | `tests/system/test_install_cli.py` |
| Wechsel und Abbruch | Wartungsprozess | vor und nach jedem Commit | Kein Mischbetrieb und kein zweiter Dispatch | `tests/integration/test_maintenance_recovery.py` |
| Deep und Fix | CLI mit defektem FTS | WAL-Datenbank | Defekt erkannt und nur nach Sicherung behoben | `tests/integration/test_doctor_fts.py` |

## 12. Definition of Done und sitzungsübergreifende Checkliste

Zusätzlich zu den jeweiligen Matrixzeilen gelten die [phasenübergreifenden Nachweise](coverage.md). W gehört zu B1/W13, M zu W1–W4, C zu W15–W16 und der Kanalabnahme, L zur Memory-, Skill- und Dreaming-Abnahme, P zu P1–P6, S zu den Sicherheits- und Integrationsfällen. T1–T5 schließen B1, B2 und B10–B12 ab. Fehlende Nachweise bleiben offen, auch wenn ein Teiltest grün ist.

**Definition of Done (Phase 16):** AP-16.1 bis AP-16.10 einschließlich T1–T5 umgesetzt und an der äußersten Grenze nachgewiesen; Migration 19 an einer Kopie mit Neustart geprobt; kanonische CLI mit Alias-Nachweis; Backup/Restore mit WAL-Konsistenz, Manifest, Verschlüsselung und Schutzabgleich bewiesen; native Deployment-Nachweise grün; die vollständige Abnahmematrix aus Abschnitt 12.3 ist für **alle 71 Zeilen** aus `DESIGN.md` §14 mit Revision, Umgebung, Aktion, Soll und Ist gefüllt; jede Zeile ohne Nachweis oder mit offenem Blocker (LIVE/KIRI) ist als blockierend für die betroffene Freigabe geführt ([README §11](README.md)); Dokumentation synchronisiert.

**Sitzungsübergreifende Checkliste:**

- [ ] AP-16.1 Migration 19 und Config — Revision: ____ Ergebnis: ____
- [ ] AP-16.2 onboard — Revision: ____ Ergebnis: ____
- [ ] AP-16.3 service und Aliase — Revision: ____ Ergebnis: ____
- [ ] AP-16.4 health — Revision: ____ Ergebnis: ____
- [ ] AP-16.5 doctor — Revision: ____ Ergebnis: ____
- [ ] AP-16.6 Backup — Revision: ____ Ergebnis: ____
- [ ] AP-16.7 Restore — Revision: ____ Ergebnis: ____
- [ ] AP-16.8 update — Revision: ____ Ergebnis: ____
- [ ] T1–T5 gemäß [Tooling-Abnahme](tooling.md#abnahmenachweise) mit Revision, Umgebung und Ergebnis nachgewiesen.
- [ ] AP-16.9 deploy nativ/Kiri — Revision: ____ Ergebnis: ____ Blocker KIRI: ____
- [ ] AP-16.10 Pause/Recovery/Shutdown — Revision: ____ Ergebnis: ____
- [ ] Matrix Abschnitt 12.3 vollständig ausgefüllt (71/71 Zeilen mit Ist) — Revision: ____ Ergebnis: ____
- [ ] Offene Blocker LIVE/KIRI aufgelöst oder als blockierend dokumentiert — Status: ____
- [ ] Doku-Abgleich durchgeführt (Abschnitt 13) — Revision: ____ Ergebnis: ____

### 12.3 Vollständige Abnahmematrix zu `DESIGN.md` §14

**Legende und Verbindlichkeit (PE-16-8):** Die Matrix enthält **alle** Zeilen und Aufzählungspunkte aus `DESIGN.md` §14: 12 Tabellenzeilen „Betriebs- und Wiederherstellungsprüfungen“ (B1–B12), 6 Aufzählungspunkte „Plugin-Abnahme“ (P1–P6), 18 fette Aufzählungspunkte „Weitere Akzeptanzkriterien“ (W1–W18) und 35 weitere Aufzählungspunkte (F1–F35) — insgesamt **71 Zeilen**. Die Spalte „§14-Nachweis“ übernimmt je Zeile **Aktion und Soll** gekürzt aus der Quelle. „Nachweis“ nennt die **tatsächlich in der ownenden Phase definierten** Testpfade/Protokolle aus den Phasenplänen 1–15 (zeilenweise abgeglichen, Stand dieser Revision) bzw. die eigenen Phase-16-Pfade — **keine pauschale Deferral und keine erfundenen Ersatzpfade**; wo eine Phase für einen Teilaspekt keinen Pfad definiert, ist die Lücke ausdrücklich als Blocker `LIVE`/`KIRI`/`MANUELL` vermerkt. „Phase“ nennt die verantwortliche Phase. **Revision** und **Ist** werden bei der Abnahme eingetragen; eine Zeile mit leerem Ist oder offenem Blocker gilt als **nicht abgenommen** und blockiert die betroffene Freigabe. **Blocker**-Werte: `—` = offline automatisierbar; `LIVE` = echter Dienst/Konto nötig (opt-in, nie CI); `KIRI` = echter Kiri-Wiederanlauf nötig (statische Prüfungen ersetzen ihn nicht, [README §7](README.md)); `MANUELL` = manuelles Protokoll erforderlich.

#### 12.3.1 Betriebs- und Wiederherstellungsprüfungen (Tabelle, B1–B12)

| Nr | §14-Nachweis (Aktion → Soll) | Nachweis (Zielpfad/Protokoll) | Phase | Umgebung | Revision | Ist | Blocker |
|---|---|---|---|---|---|---|---|
| B1 | Einrichtung/Diagnose: CLI zweimal auf demselben Bestand → bestehende Dateien erhalten; fehlende Sandbox blockiert Bereitschaft; gestörter optionaler Kanal nur seine Route; Doctor ohne Fix verändert keine Daten | `tests/system/test_ops_cli.py -k onboard`; `tests/component/test_ops_health.py`; `tests/component/test_ops_doctor.py` (Phase 16); `tests/integration/test_gateway_diagnose_readonly.py` (Phase 2) | 16 (mit 2, 3) | nativ | ____ | ____ | — |
| B2 | Dienstwechsel: nativ und Kiri Neustart während Tool-Aufruf → kein zweiter Besitzer, keine automatische Wiederholung ungeklärter Wirkung; Pause überlebt Neustart | `tests/integration/test_service_pause_recovery.py`; `tests/live/test_kiri_runtime.py` | 16 | nativ + Kiri | ____ | ____ | KIRI |
| B3 | Rechte/Routing: zwei Konten mit gleichem Anzeigenamen und überlappenden Threads → mehrdeutige Bindung ablehnen; nach Widerruf Verbindung, Suche, Export, ausstehende Freigabe prüfen; fremde Objekte unsichtbar | `tests/component/test_channel_identity.py` (Phase 6); `tests/component/test_policy.py` (Phase 3) | 6/7 (mit 3) | simulierte Konten | ____ | ____ | — |
| B4 | Queue: zwei parallele Sessions, volle Warteschlange, doppeltes Event → Reihenfolge je Session, einmalige Verarbeitung, sichtbare Überlast, sofortige Stop-Verarbeitung | `tests/component/test_gateway_queue.py`; `tests/component/test_storage.py` (Phase 2) | 2 | nativ | ____ | ____ | — |
| B5 | Inkognito: synthetischer Marker durch Compaction und Prozessabbruch → kein Treffer in SQLite inkl. WAL, FTS, Memory, Caches, Lernjobs, Logs, Backup; Kostenbuchung ohne Inhalt bleibt | `tests/component/test_incognito.py` (Phase 8); Backup-Anteil `tests/integration/test_backup_restore.py` (Phase 16) | 8 (mit 16) | nativ | ____ | ____ | — |
| B6 | SOP/Subagenten: Store-Ausfall vor Dispatch, Neustart während Freigabe, Fristablauf mit kontrollierter Uhr → ohne persistente Registrierung keine Ausführung; nach Timeout keine Genehmigung/Ausweichroute | `tests/component/test_sop.py`; `tests/component/test_recovery.py` (Phase 9); `tests/integration/test_mcp_subagent_inheritance.py` (Phase 13) | 9 (mit 13) | nativ, injizierte Uhr | ____ | ____ | — |
| B7 | Heartbeat/Webhook: identische Prüfungen, Ruhezeit, Entwarnung, doppelte Ereignisse, ungültige Signatur → nur autorisierte eindeutige Arbeit; fehlgeschlagene Zustellung wiederholt keine Aufgabe | `tests/component/test_heartbeat.py` (Phase 9) | 9 | simuliert | ____ | ____ | — |
| B8 | Projektdateien: nach Agentenänderung Nutzeränderung ergänzen → Rollback verweigert Überschreiben, Staging unverändert; Erfolgsfall mit unveränderter Nachrevision | `tests/component/test_file_checkpoints.py` (Phase 12) | 12 | nativ | ____ | ____ | — |
| B9 | Medien/Browser: gescanntes PDF, übergroßes Archiv, externe Tabellenreferenz; isolierter Browser: Weiterleitung auf nicht erlaubtes Ziel, geändertes Formular, Stopp während Upload → kein unfreigegebener Versand | `tests/component/test_documents.py`; `tests/component/test_browser.py` (Phase 12); Browser-Anteil `tests/manual/ops_acceptance_protokolle.md` (Phase 16) | 12/16 | nativ + MANUELL | ____ | ____ | MANUELL (Browseranteil) |
| B10 | Datensicherung: mit realer SQLite-WAL sichern, danach Quelle vergessen und Grant widerrufen → Restore reaktiviert beides nicht; manipuliertes Archiv, fehlender Löschstand, fehlgeschlagene Migration lassen Bestand unverändert | `tests/integration/test_backup_restore.py`; `tests/component/test_restore_guards.py` (Phase 16); `tests/component/test_revocations.py` (Phase 3: `revocation_store_missing`, kein stiller leerer Schutzstand) | 16 (mit 3, 8) | nativ | ____ | ____ | — |
| B11 | Installation und Update. Zweitlauf erhält Daten, ungeprüftes Ziel stoppt nichts, Wechsel nur mit exklusivem Besitzer | `tests/system/test_install_cli.py`, `tests/system/test_update_cli.py`, `tests/integration/test_maintenance_recovery.py`, `tests/live/test_kiri_runtime.py` | 16 | nativ und Kiri | ____ | ____ | KIRI |
| B12 | Doctor erkennt inkonsistenten externen FTS-Index. Ohne Bestätigung oder bei Backupfehler keine Reparatur | `tests/system/test_doctor_cli.py`, `tests/integration/test_doctor_fts.py` | 16 | nativ | ____ | ____ | — |

#### 12.3.2 Plugin-Abnahme (P1–P6)

| Nr | §14-Nachweis (Aktion → Soll) | Nachweis (Zielpfad/Protokoll) | Phase | Umgebung | Revision | Ist | Blocker |
|---|---|---|---|---|---|---|---|
| P1 | CLI in leerem Verzeichnis, neues Paket prüfen, erneute Anlage ohne Überschreiben ablehnen; veralteter Tool-Verweis, fehlende Anleitung, Link, unzulässige Rechte, unbekannter Handler scheitern ohne Plugin-Import | `tests/component/test_plugin_manifest.py`; `tests/component/test_plugin_sdk.py`; `tests/component/test_plugin_loader.py` | 14 | nativ | ____ | ____ | — |
| P2 | Reale Worker-Isolation und SQLite: fehlerhaftes Update erhält aktive Version; gültiges Update mit parallel laufendem Aufruf und neuem Turn; kein gemischter Stand von Tool und Anleitung, kein Gateway-Neustart; Rollback/Widerruf während Aufruf | `tests/integration/test_plugin_hot_reload.py`; `tests/integration/test_plugin_worker.py`; `tests/component/test_plugin_registry.py` | 14 | nativ, echte Prozesse | ____ | ____ | — |
| P3 | TUI und Web-UI: Entwurf vergleichen, Änderungen ablehnen, erneute Freigabe nach geänderter Anleitung verlangen; nach Entfernung alte Auswahlkarten wirkungslos | `tests/system/test_plugin_manager_ui.py`; `tests/manual/plugin_acceptance_protokoll.md` | 14 | TUI 80×24/120×40 + Web | ____ | ____ | MANUELL (Web-Anteil) |
| P4 | Alte Datenbank übernehmen; Vorschlag ein Jahr unbeantwortet, nach Neustart zurückstellen; vor Frist kein Hinweis, danach nur mit neuer Evidenz; dieselbe Evidenz zweimal → höchstens eine Wiedervorlage; alte Revision, fremde Entscheidung, vorzeitiger autorisierter Start getrennt; nach Ablehnung weder Buchinhalt noch Wiedervorlage | `tests/component/test_proposals_migration18.py`; `tests/integration/test_reminder_flow.py`; `tests/system/test_ideas_dialog.py`; `tests/component/test_plugin_development.py` (Phase 15, 13 portierte Tests inkl. `test_upgrade_legacy_store`) | 15 | nativ, injizierte Uhr | ____ | ____ | — |
| P5 | Dieselbe Ausgangsaufgabe in allen Modi: Auto direkt planbar; Approval vor Go null zusätzliche Modellaufrufe und nur ein Dateieintrag; Off weder Vorschlag noch Entwicklungsaufruf, Skill-Review unverändert; manipulierte Datei, veraltetes Go, Doppelzustellung, Neustart, Moduswechsel im Lauf, erschöpftes Limit | `tests/component/test_development_modes.py`; `tests/integration/test_development_worker.py`; `tests/system/test_ideas_dialog.py` | 15 | nativ, Mock-Provider mit Zähler | ____ | ____ | — |
| P6 | Lerntrace mit wiederholtem Bedarf → höchstens ein Kandidat; abgelehnter Tool-Aufruf erzeugt keinen; Nutzerunterbrechung und Forget verhindern Veröffentlichung; kein Lernjob nutzt eigene Tests als Betreiberfreigabe | `tests/integration/test_development_worker.py`; `tests/integration/test_reminder_flow.py` | 15 (mit 10) | nativ | ____ | ____ | — |

#### 12.3.3 Weitere Akzeptanzkriterien, fette Punkte (W1–W18)

| Nr | §14-Nachweis (Aktion → Soll) | Nachweis (Zielpfad/Protokoll) | Phase | Umgebung | Revision | Ist | Blocker |
|---|---|---|---|---|---|---|---|
| W1 | Modellwahl: TUI, Web-UI, Telegram mit zwei Profilen desselben Anbieters; Alias, Modell-ID mit Schrägstrichen, Runtime-Wechsel, Rollenfilter, veraltete Auswahlkarte, fehlende Rechte für globalen Wechsel, Reset nach geänderter Vorgabe; Herkunft der wirksamen Wahl | `tests/component/test_commands_models.py`; `tests/component/test_command_dispatcher.py`; `tests/system/test_tui_boundary.py` (Phase 5); `tests/component/test_telegram_adapter.py` (Phase 6, Telegram-Anteil); Web-Anteil manuell | 5/6 | TUI/Web/simuliertes Telegram | ____ | ____ | MANUELL (Web-Anteil) |
| W2 | Routing: simulierte APIs mit Auth-Profilwechsel, 429 mit Cooldown, strikter Einzelwahl, Kosten je Versuch, geordnete Fallbacks; bei Cancel/Teilausgabe/ausgeführtem Tool keine zweite Anfrage; fehlende Vision-/Tool-Fähigkeit vor Versand | `tests/component/test_budget_router.py`; `tests/integration/test_provider_end_to_end.py` (Phase 4) | 4 | simulierte APIs | ____ | ____ | — |
| W3 | Lokale Modelle: Decision, Embedding, STT, TTS je ein CPU-Lauf mit kleinem Testartefakt und ein simulierter API-Lauf; gesperrtes Netz inkl. DNS → keine externe Anfrage im lokalen Modus; ungültige Prüfsumme, fehlende Laufzeit, Speichergrenze, Timeout, Abbruch, deaktivierte externe Weitergabe; Decision gibt keine verweigerte Aktion frei | `tests/component/test_local_provider_paths.py` (Phase 5: Decision/Embedding/STT/TTS lokal + simulierte API, `test_local_only_no_network`) | 5 | nativ CPU + simulierte API | ____ | ____ | — |
| W4 | Index/Audio: echte SQLite mit zwei gleich großen inkompatiblen Vektorräumen, unterbrochener Neuindizierung, Forget während Aufbau; Telegram/Signal: Transkription, Textantwort, hörbare Ausgabe, Abbruch, Bereinigung temporärer Medien; nur finales STT löst Turn aus | `tests/component/test_recall.py` (Phase 8, Vektorraum-Fingerprint); `tests/component/test_local_provider_paths.py` (Phase 5, Embedding/STT/TTS); `tests/component/test_telegram_adapter.py`; `tests/component/test_signal_adapter.py` (Phase 6, Audio/STT) | 8/5/6 | nativ + simulierte Kanäle | ____ | ____ | — |
| W5 | MCP-Manager: Textual 80×24 und 120×40 sowie Browser 390/1280 px Profil anlegen, testen, zuweisen, ändern, entfernen; zweite Oberfläche dieselbe Revision; Konkurrenzkonflikt, CSRF, fehlende Rolle, deaktivierte Web-UI, fehlende Sandbox, ungültige URL, Schemawechsel, Timeout, Widerruf bei laufendem Aufruf | `tests/system/test_mcp_manager_tui.py`; `tests/system/test_mcp_manager_web.py`; `tests/manual/mcp_manager_viewport_protokoll.md`; `tests/component/test_mcp_manager.py` | 13 | TUI + Browser + HTTP | ____ | ____ | MANUELL (Browser 390/1280) |
| W6 | GitHub: simulierte API- und MCP-Gegenstellen; denselben Lesezugriff und dieselben Verbote für fremdes Repository, fremden Fork, direkte Änderung von main, fehlende Freigabe; geänderte Head-SHA invalidiert Bestätigung; nach verlorener Antwort auf PR-Erstellung kein zweiter PR; kein automatischer Merge bei grünen Checks; bei deaktiviertem MCP bleibt nativer Adapter nutzbar | `tests/component/test_github_contract.py`; `tests/component/test_github_rest.py`; `tests/integration/test_github_action_paths.py` | 13 | simulierte Gegenstellen | ____ | ____ | — |
| W7 | Suche: fünf simulierte Provider-Antworten Mapping und Quellen; alle Profile über TUI und Telegram; Primärwahl, Tausch, Fallback aus, Default nach Konfigurationswechsel, Isolation zweier Topics; 429 → genau ein erlaubter Wechsel; bei 403, Abbruch, leerer Liste, entzogener Freigabe, fehlendem Budget kein weiterer Versand | `tests/integration/test_web_search.py` (Phase 12) | 12 | simulierte Provider | ____ | ____ | — |
| W8 | Webfetch: Weiterleitung auf gesperrtes Ziel, DNS-Wechsel, ungültiges TLS, Dekompressionsüberschreitung, Timeout ablehnen; HTML mit eingebetteten Instruktionen erzeugt keine Folgeaktion; direkter Abruf bei deaktivierter Suche möglich | `tests/component/test_web_fetch.py` (Phase 12) | 12 | simulierte Ziele | ____ | ____ | — |
| W9 | Bitwarden: ohne CLI funktioniert nativer Leseweg; optionaler Adapter mit simuliertem Prozess auf exakte Eintragskennung, isolierte Umgebung, gesperrte Session, Fehler, Timeout, Abbruch, Widerruf; Live-Test nur explizit mit separatem Testtresor | `tests/component/test_secret_manager.py`; `tests/support/fake_bw.py` (Phase 4, nativ + simulierter Adapter); Live-Anteil: opt-in unter `tests/live/` mit `BLOODCLAW_TEST_*` — Phase 4 definiert keinen festen Dateipfad (Lücke ausdrücklich vermerkt, kein Ersatzpfad erfunden) | 4 | nativ + optional LIVE | ____ | ____ | LIVE (optional) |
| W10 | Geräte: TUI und Telegram mit isoliertem SSH-Testserver und synthetischen Konten; Auswahl, Abbruch, Zielanzeige, Folgeanfrage ohne Ziel; bei Neustart nur persistente Verbindungen; mit injizierter Uhr Backoff, manuelles Trennen, Verbindungsverlust nach Dispatch; keine doppelte Mutation, kein lokaler Ersatzlauf | `tests/integration/test_ssh_devices.py` (Phase 12) | 12 | isolierter SSH-Testserver | ____ | ____ | — |
| W11 | Vertrauensgrenze: abweichender Hostschlüssel, nicht erlaubte Zieladresse, fehlender Worker, Pfadausbruch, falscher Absender, veraltete Freigabe scheitern vor der Aktion; bei Hostwechsel keine Client-Authentifizierung | `tests/integration/test_ssh_devices.py`; `tests/component/test_ssh.py` (Phase 12); `tests/component/test_policy.py` (Phase 3) | 12/3 | nativ | ____ | ____ | — |
| W12 | Secrets: nativ und Kiri mit synthetischem Prüfwert; fehlende Pflichtreferenz, falscher Verbraucher, defekter Mount, gesperrter Speicher, fehlgeschlagene Rotation, Widerruf während Reconnect; nach Wiederherstellung keine erneute Freigabe; Prüfwert in keiner Worker-Umgebung, Chat, Transkript, Prompt, Memory, Export, Fehlertext, Telemetrie | `tests/component/test_secret_manager.py`; `tests/component/test_secret_factory.py` (Phase 4); Kiri-Anteil `tests/live/test_kiri_runtime.py` (Phase 16) | 4/16 | nativ + Kiri | ____ | ____ | KIRI |
| W13 | Workspace: frische und bestehende Installation, unterbrochene Einrichtung, Neustart; privates Testmerkmal nach Wechsel in Gruppe/Topic/Unteragent weder in Prompt noch Suche, Export oder Antwort | `tests/system/test_ops_cli.py -k onboard` (Phase 16); `tests/system/test_memory_skill_boundary.py`; `tests/component/test_session_search.py` (Phase 8, Scope-Grenzen) | 2/8 (mit 16) | nativ | ____ | ____ | — |
| W14 | Skills: über TUI und Telegram anlegen, Entwurf wieder öffnen, veröffentlichen, aufrufen, ändern, zurückrollen; zweiter Editor mit alter Revision, Symlink, ungültiges Frontmatter, gesperrter Skill, abgelaufene Freigabe verändern aktive Version nicht | `tests/component/test_skills_engine.py`; `tests/component/test_skills_versions.py`; `tests/component/test_skills_drafts.py` (Phase 8) | 8 | TUI + simuliertes Telegram | ____ | ____ | — |
| W15 | Telegram: gemockte Bot-API mit Menüfolge, Modellwahl, paginierten Skills, Textfallback, Formatfehler, Stopp vor letztem Edit, zwei getrennten Topics; falscher Absender, Replay, abgelaufene Buttons wirkungslos | `tests/component/test_telegram_adapter.py` (Phase 6) | 6 | gemockte Bot-API | ____ | ____ | — |
| W16 | Befehle: pro registriertem Namen und Alias Dispatch, Argumente, unzulässige Fläche; bei Konflikten aus COMMANDS.md Zielhandler; unbekannte Befehle und Rechteausweitungen starten weder Modell noch Tool | `tests/component/test_commands_models.py`; `tests/component/test_cli_aliases.py`; `tests/component/test_ideas_commands.py` | 5/15/16 | nativ | ____ | ____ | — |
| W17 | Vorschlagsbuch: Kurzbefehle ohne Revision und veraltete Buttons; Abbruch, falsche Route, fremder Benutzer, geänderter Bestand, Timeout, Wiederholung löschen nichts; nach bestätigtem Reset und Neustart bleiben Buch und Sperren leer; alte Freigaben auch bei gleicher Kennung ungültig | `tests/component/test_proposals_store.py`; `tests/system/test_ideas_dialog.py`; `tests/component/test_ideas_commands.py`; `tests/component/test_plugin_development.py` (Phase 15, 13 portierte Tests) | 15 | nativ + simulierter Kanal | ____ | ____ | — |
| W18 | Deployment: in beiden Betriebsarten Session und Job anlegen, neu starten (Kiri: Container ersetzen), genau eine Fortsetzung; Worker-Zugriff auf Secrets, Gateway-Daten, Runtime-Socket scheitert; bei fehlender Isolation Tool-Aufruf ohne Seiteneffekt ablehnen; Wechsel und Rückkehr mit synthetischem Backup | `tests/system/test_deploy_native.py`; `tests/integration/test_service_pause_recovery.py`; `tests/live/test_kiri_runtime.py`; `tests/integration/test_backup_restore.py` | 16 | nativ + Kiri | ____ | ____ | KIRI |

#### 12.3.4 Weitere Akzeptanzkriterien, freie Aufzählungspunkte (F1–F35)

| Nr | §14-Nachweis (Aktion → Soll) | Nachweis (Zielpfad/Protokoll) | Phase | Umgebung | Revision | Ist | Blocker |
|---|---|---|---|---|---|---|---|
| F1 | Always-On: BloodClaw startet als Dauerprozess und bleibt über Neustarts funktionsfähig | `tests/integration/test_service_pause_recovery.py` | 16 (mit 2) | nativ | ____ | ____ | — |
| F2 | Gateway einzige Control Plane; Kanäle, TUI, optionale Web-UI nutzen es; Web-UI standardmäßig aus und nur nach Aktivierung erreichbar | `tests/component/test_web_ui.py` (Phase 6, Listener-Aus-Fall); `tests/component/test_channel_identity.py` (Phase 6) | 6 | nativ | ____ | ____ | — |
| F3 | Alle neun Adapter mit simuliertem Gegenüber: Empfang, Fremdabsender, falsches Zielkonto, doppelte Zustellung, Neustart, redigierte Antwort; E-Mail-Versand nur mit aktiviertem SMTP; ohne Freigaberoute kein geschützter Aufruf | `tests/component/test_channel_contract.py` (Phase 6/7, je Adapter) | 6/7 | simuliert; Echtkonten nur LIVE | ____ | ____ | LIVE (Echtkontenanteil) |
| F4 | Adaptergrenzen: WhatsApp-Signaturfehler/fehlende Vorlage, fremde Slack-Interaktion, Discord-Threadwechsel, XMPP-Nickwechsel, fehlende Matrix-Schlüssel, ungültiger Threema-Callback an der Adaptergrenze ablehnen; echte Konten nur in Live-Tests | `tests/component/test_channel_contract.py` sowie `tests/component/test_whatsapp_adapter.py`, `test_slack_adapter.py`, `test_discord_adapter.py`, `test_xmpp_adapter.py`, `test_matrix_adapter.py`, `test_threema_adapter.py` (Phase 7) | 7 | simuliert; Echtkonten LIVE | ____ | ____ | LIVE (optional) |
| F5 | IMAP: IDLE-Abbruch, UIDVALIDITY-Wechsel, identischer Betreff verschiedener Absender; manipuliertes Reply-To, eingebettetes `/approve`, Trackingpixel, ZIP-Übergröße, geänderter Entwurf, SMTP-Timeout → weder automatische Freigabe noch Doppelversand | `tests/component/test_email_adapter.py` (Phase 7) | 7 | simulierter IMAP/SMTP | ____ | ____ | — |
| F6 | Tool-Ausführung von Gateway-Credentials getrennt; Policy im Code durchgesetzt und protokolliert; Isolationsfehler → Ablehnung statt ungesandboxter Ausführung | `tests/component/test_worker.py`; `tests/component/test_dispatcher.py`; Kiri-Anteil `tests/live/test_kiri_runtime.py` (Phase 16) | 3/16 | nativ + Kiri | ____ | ____ | KIRI (Containeranteil) |
| F7 | Autonomiestufen `readonly`/`supervised`/`full` wirken; `always_ask` sticht `full`, `auto_approve`, Session-Grants; `excluded_tools` blendet vor Prompt und Ausführung aus (auch per Channel, vererbt) | `tests/component/test_policy.py`; `tests/component/test_dispatcher.py` | 3 | nativ | ____ | ____ | — |
| F8 | Freigaben über Ursprungskanal oder `approval_route`; Timeout, fehlender/unerreichbarer Approver, nicht-interaktive Flächen lehnen ab; unbeaufsichtigte Läufe erteilen sich nie selbst Freigaben | `tests/component/test_dispatcher.py`; `tests/component/test_approvals.py` (Phase 3) | 3 | nativ + simulierte Kanäle | ____ | ____ | — |
| F9 | Pfadregeln: spezifischster Prefix, Deny bei Gleichstand, Symlink-Auflösung; Shell-Policy blockiert unbekannte/verbotene Befehle und Inline-Interpreter; minimale Umgebung mit explizitem Passthrough | `tests/component/test_policy.py`; `tests/component/test_worker.py` | 3 | nativ | ____ | ____ | — |
| F10 | OTP-Gates, Prompt-Injection-Guard, Leak-Detector fail closed; Tool-Receipts nur für erfolgreiche Aufrufe mit flüchtigem Key, kein Audit-/Freigabebeweis | `tests/component/test_policy.py`; `tests/component/test_otp.py`; `tests/component/test_injection_leaks.py`; `tests/component/test_receipts.py` (Phase 3) | 3 | nativ | ____ | ____ | — |
| F11 | Tool-Lebenszyklus vollständig (Assembly → Preparation/Policy → Approval → Dispatch → optional Receipt → Logging → History); parallele Ausführung nur ohne Approval-Pflicht und ohne konkurrierende Dateimutationen; Abbruch nur für unfertige Aufrufe | `tests/component/test_dispatcher.py`; `tests/integration/test_mcp_dispatch.py` | 3/13 | nativ | ____ | ____ | — |
| F12 | Alle acht Modellrollen konfigurierbar; Provider-Profile deklarieren Capabilities/Limits; Fallbacks sichtbar und getrennt attribuiert; abgebrochene Aufrufe und Aufrufe nach sichtbarer Ausgabe/Tool-Calls nie wiederholt; Kontextüberlauf vor Dispatch erkannt | `tests/component/test_commands_models.py`; `tests/component/test_budget_router.py`; `tests/integration/test_provider_end_to_end.py` (Phase 4) | 4/5 | simulierte Provider; echte Provider LIVE optional | ____ | ____ | LIVE (optional) |
| F13 | `/uc` und `/uncensored` schalten Uncensored sichtbar und protokolliert um; Standard aus; neue Sessions starten aus | `tests/component/test_commands_models.py`; `tests/component/test_session_overrides.py` (Phase 5) | 5 | nativ | ____ | ____ | — |
| F14 | Alle sechs Thinking Modes wählbar; Auflösungsreihenfolge und Capability-Begrenzung; `Ultra` führt Harness-Modus aus und gewährt keine zusätzlichen Rechte | `tests/component/test_commands_models.py`; `tests/component/test_thinking_controller.py`; `tests/component/test_turn.py` (Phase 5/1) | 5 | nativ | ____ | ____ | — |
| F15 | Memory in vier Tiers; Core-Budgets erzwungen; `untrusted`/`system` nie automatisch in den Curated Core; Herkunft sichtbar; nur explizite Schreibvorgänge erzeugen Memory | `tests/component/test_memory_tiers.py` (Phase 8) | 8 | nativ | ____ | ____ | — |
| F16 | Relationship Memory opt-in, nur explizit befüllbar; `forget` entfernt zugehörige Knoten/Kanten | `tests/component/test_knowledge.py` (Phase 8) | 8 | nativ | ____ | ____ | — |
| F17 | Session-Historie: ganze Turns (Tool-Call/Result nie getrennt), Trim nach Tokenbudget/Turn-Limit, Breadcrumb und `HistoryTrimmed`, Kollabierung nur im Request (`keep_tool_context_turns`), Memory-Flush vor Compaction, Fallback auf sichtbares Whole-Turn-Trimmen | `tests/component/test_history.py`; `tests/component/test_compaction.py` (Phase 8); `tests/component/test_turn.py` (Phase 1) | 8/1 | nativ | ____ | ____ | — |
| F18 | Write-Approval-Gates und `forget` (inkl. Invalidierung von Evidenz/Lernjobs) funktionieren; Session Search liefert echte Nachrichten per Volltextsuche | `tests/component/test_forget.py` (Phase 8); `tests/component/test_learning_pipeline.py` (Phase 10, Invalidierung); `tests/component/test_storage.py` | 8/10 | nativ, echte SQLite | ____ | ____ | — |
| F19 | Skills folgen AgentSkills/`SKILL.md`, progressiv geladen; `/learn`, Idle-Session-Review, `auto`/`propose`/`off`; Skill-Skripte nur als reviewbare Dateien unter Risk-Profil/Sandbox | `tests/component/test_skills_engine.py`; `tests/component/test_skills_scripts.py` (Phase 8) | 8 | nativ | ____ | ____ | — |
| F20 | Gelernte Skills versioniert, draftbar, per Undo/Restore rückrollbar, durch Approval/Pin/Lock geschützt | `tests/component/test_skills_versions.py`; `tests/component/test_skills_drafts.py` (Phase 8) | 8 | nativ | ____ | ____ | — |
| F21 | Curator pflegt nur agent-erstellte/adoptierte Skills, archiviert wiederherstellbar, löscht nie automatisch, protokolliert im Ledger | `tests/component/test_skills_curator.py` (Phase 8); `tests/component/test_curator.py` (Phase 11) | 8/11 | nativ, injizierte Uhr | ____ | ____ | — |
| F22 | Idle Dreaming nur bei echtem Leerlauf, genau eine Mikroarbeit pro Lauf, strikt budgetiert (`Utility`, Thinking `Off`, 1–2 Aufrufe, kein Modellaufruf ohne Arbeit), sofortige Unterbrechung durch Nutzeraktivität, uncommittete Ergebnisse verworfen | `tests/integration/test_idle_dreaming.py` (Phase 11) | 11 | nativ, injizierte Uhr | ____ | ____ | — |
| F23 | Idle-Session-Review prüft inkrementell nur das nicht reviewte Delta, Cursor erst nach erfolgreichem Commit; keine Deep-Promotion/Konsolidierung/Skill Diet/Archivierung dort | `tests/integration/test_idle_dreaming.py` (Phase 11) | 11 | nativ | ____ | ____ | — |
| F24 | Night Dreaming nachts in Light → REM → Deep, fällige Curator-Läufe und Session-Backfill, dauerhaft nur Deep-Promotion in `MEMORY.md`, Preimages, `DREAMS.md` als nicht-indexiertes Diary; IANA-Zeitzone und lokale Nacht-ID (DST-sicher, keine Nachholung außerhalb des Fensters) | `tests/component/test_night.py`; `tests/integration/test_dreaming_e2e.py` (Phase 11) | 11 | nativ, injizierte Uhr | ____ | ____ | — |
| F25 | Night Dreaming gechunkt und checkpointed, blockiert keine Dialoge, respektiert Schwellen, Herkunfts-Gate, Verlustgrenze, Bootstrap-Budget, Quellenangaben | `tests/component/test_night.py`; `tests/integration/test_dreaming_e2e.py` (Phase 11) | 11 | nativ | ____ | ____ | — |
| F26 | Evidenz redigiert/dedupliziert aus tatsächlicher Tool-Evidenz (nicht Modelltext), learner-generierte ausgeschlossen; Lernjobs als persistente State-Machine mit Lease, Cursor, atomarer Reserve/Reconcile, typisierten Adaptern, Revisionsprüfung, Commit-Autorisierung; `NOOP` Erfolg, kein rekursives Lernen | `tests/component/test_evidence.py`; `tests/component/test_learning_jobs.py`; `tests/integration/test_learning_e2e.py` (Phase 10) | 10 | nativ, echte SQLite | ____ | ____ | — |
| F27 | Cron-Jobs und SOP-Läufe mit persistenten Stores/Ownern, Claims gegen Doppelausführung, Catch-up/Jitter/Shutdown, fail-closed-Approvals; SOP-Runtime ohne `sops_dir` aus | `tests/component/test_cron.py`; `tests/component/test_sop.py`; `tests/integration/test_background_stores.py` (Phase 9) | 9 | nativ | ____ | ____ | — |
| F28 | Subagenten Tiefenlimit 1, erben Identität/Policy/Memory-/Provider-Allowlist, erweitern nichts; Delegation standardmäßig verboten, `bounded`/`independent` wirken; Hintergrund-Delegationen mit Task-Zeile, atomarer Ergebnisveröffentlichung mit Digest, Abbruch, besitzergebundener Recovery | `tests/component/test_delegation.py` (Phase 9); `tests/integration/test_mcp_subagent_inheritance.py` (Phase 13) | 9/13 | nativ | ____ | ____ | — |
| F29 | Goals im Control Plane verankert, überleben Neustarts, kontrolliertes Pausieren/Wiederaufnehmen/Abbrechen, explizite Abschlussentscheidung, Budget aus Usage-Ledger abgeleitet | `tests/component/test_goals.py` (Phase 9) | 9 | nativ | ____ | ____ | — |
| F30 | MCP-Server nur über explizite `mcp_bundles`; Plugins/MCP/Drittcode nie im Gateway-Prozess, isolierte Worker mit minimalen Capabilities/Limits ohne Umgebungs-Credentials; unbekannte/denied Namen verengen | `tests/component/test_mcp_manager.py`; `tests/integration/test_mcp_dispatch.py`; `tests/integration/test_plugin_worker.py` (PID-Nachweis) | 13/14 | nativ | ____ | ____ | — |
| F31 | Jeder token-tragende Modellaufruf append-only im Kosten-Ledger inkl. `unpriced_tokens`; keine rückwirkenden Preise; Tages-/Monatsbudgets vor Aufruf mit `block` (Standard) oder `warn`, Warnschwelle 80 %, Overrides nur explizit; Hintergrundarbeit teilt Eigentümerbudget | `tests/component/test_budget_router.py` (Phase 4, inkl. `daily_tokens`/`monthly_tokens`/`token_reservation_exceeded`/`reservation_id_required`); `tests/integration/test_development_worker.py` (Phase 15, Plugin-Budgetanteil mit `max_tokens`/`reference` über `router.for_turn`) | 4/15 | nativ | ____ | ____ | — |
| F32 | Observability: JSONL mit Schema-Version, `trace_id`/`span_id`, Attribution, Kategorien; Rotation/Retention; Tool-I/O standardmäßig redigiert/gekürzt, LLM-Payloads aus, OTLP optional additiv; Logs kein Memory und keine transaktionale Audit-Garantie | `tests/component/test_observability.py` (Phase 4) | 4 | nativ | ____ | ____ | — |
| F33 | `bloodclaw eval run` führt Replay-Fixtures deterministisch durch echten Agent-Loop mit echten Tools/Mock-Provider, validiert Fixtures fail closed, prüft Dispatch-Grenzen, Exit 0/1 als CI-Gate; Live-Modus opt-in | `tests/component/test_eval_replay.py`; `tests/component/test_cli_eval.py` | 1 | nativ | ____ | ____ | — |
| F34 | Typisierte Konfiguration einzige Quelle der Wahrheit; atomare owner-only Writes, Env-Overrides nur beim Laden, Start blockiert bei Sicherheitsfehlern, keine stillen Defaults; Schema-Felder ohne Laufzeitwirkung als reserviert markiert | `tests/component/test_config.py` | 2 (mit allen) | nativ | ____ | ____ | — |
| F35 | Tests nutzen Fünf-Ebenen-Taxonomie, SQLite/FTS5/Migrationen/Transaktionen gegen echte SQLite, injizieren Zeit/Zufall/Provider, decken Cancel/Timeout/verspätete Antworten ab; nutzersichtbare Behauptungen an äußerster Produktionsgrenze belegt (User-Boundary-Proof) | Diese Matrix + `tests/manual/ops_acceptance_protokolle.md`; Nachweis je Zeile in Spalte „Nachweis“ | alle | alle | ____ | ____ | — |

**Matrix-Abschlussregel:** Die Gesamtabnahme ([README §11](README.md)) ist erst erfüllt, wenn alle 71 Zeilen ein eingetragenes Ist mit Revision besitzen und kein Blocker mehr offen ist. Zeilen mit Blocker `KIRI` oder `LIVE` bleiben bis zum tatsächlich ausgeführten Nachweis (z. B. `uv run --locked pytest -m live tests/live/test_kiri_runtime.py`) ausdrücklich **blockierend für die betroffene Freigabe** und werden nicht durch statische Prüfungen ersetzt.

## 13. Rollback, Dokumentationsabgleich und Handoff

**Rollback (konkret):** Ohne Schemaänderung (AP-16.2–AP-16.5, AP-16.8–AP-16.10 ohne Migrationsanteil): Revert des PR; die alten `gateway`-Aufrufe bleiben durch die Alias-Richtung (PE-16-5) in beiden Ständen funktionsfähig. Mit Migration 19: keine automatische Rückmigration; Schreibzugriffe stoppen, Bestand samt WAL sichern, Schema-18-Version mit verifizierter Sicherung isoliert starten; vorhandene Backup-Archive und Manifeste bleiben auf der Platte und werden bei erneutem Vorwärtsgehen verifiziert; ein bereits angewendeter Restore wird nicht automatisch zurückgedreht, sondern über `restore_decisions` dokumentiert und manuell abgeglichen. Backup-Schlüssel: bei Verdacht auf Kompromittierung Schlüsseldatei sofort Sperren (neue Backups fail closed mit `backup_key_missing`), neuen Schlüssel generieren, alte Archive als nicht mehr verifizierbar markieren (`state='failed'`, Grund in `note`); der alte Schlüssel wird zum Lesen alter Archive aufbewahrt, bis deren Retention abgelaufen ist. Deploy-Rollback: vorherige Unit-/Container-Definitionen mit der letzten verifizierten Sicherung isoliert starten (ARCHITECTURE §14 „Beim Wechsel der Betriebsart“); keine zweite Gateway-Generation während des Umschaltens.

**Dokumentationsabgleich (verpflichtend im ersten Implementierungspaket):**

1. `ARCHITECTURE.md` §14.2 um die konkrete Verschlüsselungsfestlegung (AES-256-GCM via `cryptography`, Schlüsseldatei `ops.backup.key_file` außerhalb Datenwurzel und Backup-Ziel, Rechte 0600, nur `key_handle` im Manifest) ergänzen — PE-16-2.
2. `ARCHITECTURE.md` §14.2 um die kanonische Include-/Exclude-Menge (`OPS_BACKUP_INCLUDE`/`OPS_BACKUP_EXCLUDE`, PE-16-3: `gateway.sqlite` ohne aktive Grants sichern, Secrets/Session-Schlüssel und `protection/` ausschließen, keine Tombstones-Dateien) und den kandidatenbasierten Restore-Abgleich über `RevocationService.is_revoked` gegen die live `protection/revocations.sqlite` mit Blockierung bei Fehlen ergänzen — PE-16-4.
3. `DESIGN.md` §2 CLI-Tabelle um die präzise Alias-Regel ergänzen (kanonisch `install/onboard/service/health/doctor/backup/update` plus `service pause|resume`; `gateway init`→`onboard`, `gateway status`→`health`, `gateway diagnose`→`doctor`, `gateway pause`→`service pause`, `gateway resume`→`service resume`; `gateway status` ≠ `service status`; `plugins migrate-proposals` bleibt erhalten) — PE-16-5; `COMMANDS.md` Block „Betrieb, Diagnose und lokale Oberfläche“ entsprechend prüfen.
4. Migrationsregister-Host: verbindlich zentrales Register `MIGRATIONS: list[str]` in `src/bloodclaw/storage/migrations.py` mit `apply_migrations` aus Phase 2 (PE-16-1) — falls `ARCHITECTURE.md` §14 oder `DESIGN.md` §13 noch abweichend nennen, dort synchronisieren; außerdem Abhängigkeitgruppe `ops-backup` ergänzen.
5. `DESIGN.md` §14 bleibt unverändert; die Matrix in Abschnitt 12.3 referenziert sie vollständig, ohne sie zu verändern.
6. Die Matrix in Abschnitt 12.3 ist mit den tatsächlichen Ownern/Testpfaden der Phasen 1–15 abgeglichen (PE-16-8); abweichende Benennungen werden in beiden Richtungen synchronisiert. **`BUILD_PLAN.md` bleibt bei allen zukünftigen Implementierungs-PRs unverändert** — Fortschritt ausschließlich in den first_build-Checklisten und PR-Nachweisen; die Begriffe „Dockerfile/Compose“ in `BUILD_PLAN.md` Etappe 16 Punkt 1 sind historische Roadmap-Terminologie, Ziel bleibt `deploy/kiri/*.container` (PE-16-7).

**Handoff (verpflichtender Abschlussbericht gemäß `AGENTS.md` Regel 20 und [README §11](README.md)):** geänderte Dateien (gegen Abschnitt 5), tatsächlich ausgeführte Befehle und Ergebnisse (aus den Fortschrittschecklisten und der Matrix), Verhalten an den User-Boundaries (Abschnitt 11), Risiken und Nebenwirkungen (Schlüsselverwaltung, laufende Restores, Dienstumschaltung), Rollback-Pfad (oben), offene Punkte und **ausdrückliche Blocker** (jede Matrix-Zeile mit offenem LIVE-/KIRI-/MANUELL-Nachweis). Die Betriebsfreigabe wird nicht erklärt, solange ungeklärter Datenverlust, ungetestete Isolation oder fehlende Wiederherstellung besteht (`BUILD_PLAN.md` Etappe 16 Punkt 4). Keine Behauptung „fertig“ oder „getestet“ ohne Evidenz.

---

**Bewusste Planungsentscheidungen dieser Phase (mit Doku-Abgleich):**

- **PE-16-1:** Migrationsregister-Host ist ausschließlich `src/bloodclaw/storage/migrations.py` mit dem zentralen Register `MIGRATIONS: list[str]`; `storage/worker.py` importiert Register und `apply_migrations` aus Phase 2 (PE-2-1) und hebt nur `SCHEMA_VERSION`. Anwendung ausschließlich über `apply_migrations`: je Version `BEGIN IMMEDIATE` + DDL + `schema_version`-Update in **einem** `executescript` mit `COMMIT`, bei Fehler `rollback()` und `MigrationError("migration_failed:<n>")`. Keine alternativen Register, kein Oder/bzw.-Owner.
- **PE-16-2:** Backup-Verschlüsselung konkret: AES-256-GCM über die `cryptography`-Bibliothek (PyCA) als explizite Abhängigkeitgruppe `ops-backup` in `pyproject.toml`/`uv.lock`; Schlüssel in separater Datei `ops.backup.key_file` (Default `~/.config/bloodclaw/backup.key`, 0600, außerhalb Datenwurzel und Backup-Ziel), nur `key_handle` im Manifest; ohne Gruppe/Schlüssel schlägt inhaltshaltiges Backup fail closed fehl (`backup_encryption_unavailable`/`backup_key_missing`); `encryption='none'` nur für reine Metadaten-Manifeste.
- **PE-16-3:** Kanonische Backup-Mengen als Code-Konstanten `OPS_BACKUP_INCLUDE`/`OPS_BACKUP_EXCLUDE`, widerspruchsfrei: **eingeschlossen** u. a. `gateway.sqlite` nach Bereinigung der Kopie gemäß T3 ohne aktive Grants, `cron/jobs.db`, `sop/runs.db`, `costs.jsonl`, `config.toml` (nur Referenzen), Workspace-Steuerdateien, `memory/`, `skills/`, `DREAMS.md`, Checkpoints, `plugin_generations/`; **ausgeschlossen** Secrets und Session-Schlüssel (über `secrets/`), `protection/` (darin die geschützte `protection/revocations.sqlite`), Browserprofile, `tmp/`, `.venv/`, Logs (Diagnose, nicht Sicherungsgegenstand). Es gibt **keine Tombstones-Dateien** und kein `memory_tombstones` als Sicherungsgegenstand; die undefinierten Pfade `grants/`, `sessions.keys`, `tombstones/` sind entfernt. Beim Restore wird **jede Grant-Zeile aus Altarchiven gegen die live Schutz-DB geprüft und entfernt** (kandidatenbasiert über `is_revoked`), widerrufene/vergessene Inhalte werden nie reaktiviert; ableitbare Indizes werden nach Restore neu aufgebaut.
- **PE-16-4:** Restore blockiert bei fehlender `protection/revocations.sqlite` vollständig (`restore_revocations_missing`, nur Dry-Run-Darstellung); die Prüfung läuft kandidatenbasiert über den keyword-only Phase-3-Vertrag: Memory-Kandidaten mit `is_revoked(*, kind="memory_source", subject_kind, subject_ref, owner_scope=PrincipalRegistry.make_owner_scope(owner, agent), now)`, Grant-Zeilen aus Altarchiven vor dem Entfernen gesondert mit `is_revoked(*, kind="grant", subject_kind="plugin_development_grant", subject_ref=grant_ref, owner_scope=PrincipalRegistry.make_owner_scope(owner, agent), now)` — niemals Rohreferenzen aus der Schutz-DB listen; vergessene Quellen und widerrufene Grants werden als `skipped_forgotten`/`skipped_revoked` gezählt und niemals reaktiviert; die Schutz-DB wird nie still als leerer Stand neu angelegt (`revocation_store_missing` bei vorhandenem `gateway.sqlite`).
- **PE-16-5:** CLI-Alias-Richtung mit präziser Zuordnung: kanonisch sind `install/onboard/service/health/doctor/backup/update` plus `service pause|resume` (kanonischer Pause/Resume-Ort, Schreibpfade über `GatewayBootstrap.pause()/resume()` in `gateway_state['paused']`); Aliase auf **denselben Handler-Funktionen**: `gateway init`→`onboard`, `gateway status`→`health` (read-only Diagnose), `gateway diagnose`→`doctor` (read-only), `gateway pause`→`service pause`, `gateway resume`→`service resume`. **`gateway status` (read-only Diagnose) und `service status` (Dienstmanager) sind verschiedene Handler und werden nicht aliasiert.** `plugins migrate-proposals` (Phase 15) bleibt als owner-only Befehl in der kanonischen Oberfläche erhalten. Nachweis über Funktionsidentität und identische Prozess-Ergebnisse, nicht eine zweite Implementierung.
- **PE-16-6:** `health`-Exit-Codes als Prozess-Vertrag: 0 Bereitschaft, 1 eingeschränkter Betrieb (inkl. aktiver Pause und optionaler Teilausfälle), 2 blockierter Start/unerreichbares Gateway/unklarer Besitz/**`revocation_store_missing`** (vorhandenes `gateway.sqlite` ohne Schutz-DB).
- **PE-16-7:** Kiri-Nachweisführung: statische Prüfungen der Containerdateien laufen offline in `tests/system/test_deploy_native.py`; der Laufzeitsnachweis ist ausschließlich `tests/live/test_kiri_runtime.py` (opt-in) und bleibt bis zur Ausführung ein blockierender Matrix-Blocker `KIRI`. `BUILD_PLAN.md` Etappe 16 Punkt 1 („Dockerfile- und Compose-Prüfungen“) ist historische Roadmap-Terminologie; verbindliches Ziel bleibt `deploy/kiri/*.container` gemäß [README §4](README.md), `BUILD_PLAN.md` bleibt unverändert.
- **PE-16-8:** Die Abnahmematrix in Abschnitt 12.3 ist **zeilenweise mit den tatsächlichen Ownern und Testpfaden der Phasenpläne 1–15 abgeglichen** (Stand dieser Revision): Jede Zeile nennt die in der ownenden Phase tatsächlich definierten Testpfade/Protokolle — keine pauschale Deferral, keine neuen Ersatzpfade. Wo eine Phase für einen Teilaspekt keinen Pfad definiert (z. B. Live-Anteile), ist das ausdrücklich als Blocker `LIVE`/`KIRI`/`MANUELL` mit der begründeten Lücke vermerkt statt einen Pfad zu erfinden. Revision/Ist werden bei der Abnahme eingetragen, leere Pflichtfelder blockieren die Freigabe; spätere Pfadänderungen nur per Doku-Abgleich in beiden Richtungen.
