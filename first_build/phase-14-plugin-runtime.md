# Phase 14 — Plugin-Laufzeit und Hot-Reload

## 1. Metadaten

| Feld | Wert |
|---|---|
| Phase | 14 — Plugin-Laufzeit und Hot-Reload |
| Ist-Status | Roadmap offen ([BUILD_PLAN.md](../BUILD_PLAN.md) Umsetzungsstand, Zeile „14 · Plugin-Laufzeit und Hot-Reload“). Versionierter Bestand: `bloodclaw_plugin_sdk/` (SDK-Vorschau), `examples/plugins/word-count/` (Beispielpaket), `skills/plugin-author/SKILL.md` (Autorenskill), `tests/component/test_plugin_sdk.py`. `src/bloodclaw/extensions/` ist unversioniert und enthält nur `__init__.py` — keine Baseline ([README §1](README.md)). |
| Voraussetzungen (erwartete Nachweise) | Phasen 1→13 in Reihenfolge ([README §3](README.md)). Verbindlich insbesondere: Phase 3 (Worker-Isolation `worker/isolation.py` und `worker/protocol.py`, Dispatcher, Approvals, Migration 6), Phase 5 (Command-Registry, TUI, Migration 8; ADD-Owner von `config/schema.py`/`config/validation.py`), Phase 6 (Web-UI optional, Migration 9), Phase 8 (Skill-Engine mit Index/Versionen, Migration 11 — Abhängigkeit laut `BUILD_PLAN.md`: „Erweiterungen: 14 nach 6 und 8“), Phase 13 (MCP-Namensräume, damit Plugin-Toolnamen konfliktfrei neben `<server>__<tool>` koexistieren; sowie der generische persistente Worker-Kanal aus `worker/protocol.py`/`worker/isolation.py` gemäß PE-13-8 unter Phase-13-Ownership, den der Plugin-Host unverändert wiederverwendet; finalisierte Einstiegssignatur `ToolHandler.call(arguments, *, call_id, model_output_context)` aus Phase 3). Nachweis je Vorgänger: erfüllte Definition of Done der jeweiligen Phasendatei. |
| Reservierte Migration | **17** in `gateway.sqlite`: „Plugin-Pakete, unveränderliche Generationsverweise und Aktivierungsnachweise“ ([README §6](README.md)). Keine zweite Datenbank. |
| Äußerste Produktionsgrenze | (a) Plugin-Worker-Prozesse (Drittcode außerhalb des Gateway-Prozesses) und deren persistenter Worker-Kanal aus Phase 13 (`worker/protocol.py`/`worker/isolation.py`, unverändert wiederverwendet); (b) Tool-Dispatch `<slug>__<tool>` und Skill-Aufruf `<slug>` im laufenden Gateway ohne Neustart; (c) Bediengrenzen `/plugins`-Dialoge in TUI (80×24, 120×40) und aktivierter Web-UI. |

## 2. Ziel und Nicht-Ziele

**Messbarer Endzustand.**

1. Ein direktes Unterverzeichnis von `~/.bloodclaw/plugins/` ist genau ein Paket mit `plugin.toml`, `main.py`, `skills/<slug>/SKILL.md` und `tests/test_plugin.py`; die Erkennung erzeugt zunächst nur einen Kandidaten.
2. Das vorhandene `bloodclaw_plugin_sdk` und das `word-count`-Beispiel sind geprüft und erweitert (Abschnitt 4, AP-14.1), nicht dupliziert; der SDK-Vertrag `api_version = 1` (Text → vorzeichenbehaftete 64-Bit-Ganzzahl) bleibt unverändert gültig.
3. Der Gateway-Prozess importiert niemals Plugin-Code und niemals Plugin-Tests; Drittcode läuft ausschließlich im isolierten Worker über den generischen persistenten Worker-Kanal aus Phase 13 (`worker/protocol.py`/`worker/isolation.py`, Vertrag `PersistentWorkerChannel` mit `start`/`write`/`read`/`close`, Ready-Signal, Timeout/Cancel und Memory-Limit, Phase-13-Ownership) mit minimalen Capabilities, Zeit-/Speicherlimits und ohne Umgebungs-Credentials. Die Phase verwendet denselben Kanal unverändert und definiert keinen zweiten.
4. Kandidaten werden unveränderlich eingefroren (Generationsverzeichnis außerhalb des Watch-Ordners, Digest über die kanonische Dateimenge); Änderungen während des Einlesens verwerfen den Kandidaten.
5. Tests laufen nur im kurzlebigen isolierten Sandbox-Worker ohne Produktionszugänge und ohne Netzwerk; host-seitige Negativtests ergänzen die Plugin-Tests; fehlende Isolation oder fehlende Testergebnisse verhindern die Aktivierung.
6. Die Betreiberfreigabe ist an Paketdigest, Revision, Rechte, Abhängigkeiten und Testnachweis gebunden und unabhängig vom Ersteller (PE-14-5); ein geändertes Byte einschließlich Skill erfordert erneute Prüfung.
7. Vor dem Wechsel steht der neue Worker nachweislich bereit (Readiness); Toolregister, Befehle und Skill-Index stammen aus derselben Generation; der Wechsel erfolgt per Compare-and-Set auf `plugin_runtime_state` ohne Gateway-Neustart.
8. Laufende Aufrufe der alten Generation dürfen bei fortbestehender Berechtigung bis zur Drain-Frist (Default 30 s, PE-14-4) zu Ende laufen; danach wird der alte Worker gestoppt und späte Ergebnisse verworfen.
9. Rollback und Widerruf sperren neue Aufrufe, Befehle und Skill-Zugriff sofort, brechen laufende Arbeit ab und erfordern keinen Gateway-Neustart; Rollback revalidiert den alten Stand gegen die heutige Policy.
10. Migration 17 ist integriert und an einer Kopie mit Neustart geprobt.

**Ausdrücklich ausgeschlossen (Nicht-Ziele).**

- Automatische Installation, Aktivierung oder Rechteausweitung durch Agenten, Skills, Lernjobs oder Dreaming (Details in Phase 15).
- Kein stiller Austausch des bestehenden Text→int64-Vertrags. Die zusätzlichen SDK-Verträge sind in [P2a–P2d](coverage.md#p--module-plugin-sdk-und-entwicklung) verbindlich zugeordnet. Unbekannte SDK-Versionen und Rechte bleiben gesperrt.
- Spontane Paketinstallationen zur Laufzeit; Abhängigkeiten nur aus geprüftem `pyproject.toml` mit `uv.lock` je Generation in isolierter Umgebung.
- Eigene HTTP-Zugriffe aus Plugins heraus (nur über kontrollierte Gateway-Operationen mit Zielbindung nach P2b).
- Eine zweite Skill-Kopie im Workspace; der Begleit-Skill wird aus der Generation gelesen.
- Automatische Rücknahme externer Effekte oder inkompatibler Datenmigrationen beim Rollback.

## 3. Verbindliche Quellen

| Quelle | Abschnitte |
|---|---|
| `AGENTS.md` | Muss-Anforderung „Erweiterbarkeit“ (Drittcode nie im Gateway, isolierter Worker, Explizit-Bundles, Deny gewinnt); Muss-Anforderung „Plugin-Entwicklung“ (Aktivierung nie durch den Ersteller); Arbeitsregeln 2, 3, 5, 9, 11, 12, 16, 18. |
| `ARCHITECTURE.md` | §3.1 (Trust Boundary), §3.5/§3.6 (Pfad-/Sandboxregeln für Worker), §4 Tabelle „MCP-/Plugin-Host“, §12.2 (Plugins und Erweiterungen), §12.2.1 (Plugin-SDK und eingebettete Skills: Pakettabelle, Beispiel, SDK-Vorschau; dort auch „Geplante Erweiterungen“ als einzige verbindliche Quelle für zukünftige SDK-Erweiterungen), §12.2.2 (Aktivierung und Hot-Reload: sechs Schritte Erkennen→Prüfen→Testen→Freigeben→Umschalten→Fehler/Rücknahme), §12.2.3 (Lernpfad, Begleit-Skill), §14.2 (Backup-Bezug für Generationsverzeichnisse). |
| `DESIGN.md` | §10.5 (MCP/Plugins/Erweiterbarkeit), §10.5.3 (Plugin-Manager und Begleit-Skills: Erstellen/Prüfen/Benutzen/Aktualisieren), §13 (Config `plugins`: `enabled` Standard aus, Worker-Limits), §14 „Plugin-Abnahme“ (sechs Aufzählungspunkte). |
| `COMMANDS.md` | Block „Plugins · Modus, Installation und Aktivierung“ (`/plugins …`, Alias `/plugin`), Kompatibilitätsblock „ältere Vorschlagsbefehle“ (für Phase 15). |
| `BUILD_PLAN.md` | Etappe 14 „Plugin-Laufzeit und Hot-Reload“ inkl. Abnahme („Wortzähler installieren und während eines laufenden Aufrufs ändern…“); Ausgangslage-Tabelle Zeile „Plugin-SDK und Wortzähler“; Abhängigkeit „14 nach 6 und 8“. Ausschließlich unveränderte Abnahmequelle: `BUILD_PLAN.md` bleibt in allen Implementierungs-PRs unverändert; Fortschritt wird nur in den first_build-Checklisten und PR-Nachweisen geführt. |
| `first_build/README.md` | §4 Zielstruktur (`extensions/plugins/{manifest,host,registry,loader,development,proposals}.py`), §5 Datenbesitz („Plugin-Paketdateien: Unveränderliche Generationsverzeichnisse außerhalb des Watch-Ordners“; „Lösch- und Widerrufsstand: getrennte geschützte `protection/revocations.sqlite`“), §6 Migrationsregister (Version 17), §7 (Bestehender Code erweitern statt duplizieren; Speicherfehler fail closed), §8 Template, §9 Verbotsregeln. |
| `bloodclaw_plugin_sdk/README.md` | SDK-Vertrag der Vorschau: vier Dateien, Größenlimits, `check`/`create`, Digest-Semantik, `Toolset.call`-Grenzen. Nicht Quelle für „geplante Erweiterungen“ — diese stehen ausschließlich in `ARCHITECTURE.md` §12.2.1. |
| `skills/plugin-author/SKILL.md` | Verbindliche Autorenanleitung (für Entwürfe aus Phase 15; in dieser Phase Referenz für die Skill-Strukturprüfung). |

## 4. Bestand und Lücken

Beleglage: vollständiges Lesen der versionierten Dateien bei Commit `bd8eaed`.

| Vorhandener Bestand (Beleg) | Zu schließende Lücke |
|---|---|
| `bloodclaw_plugin_sdk/__init__.py`: `Toolset` mit `register(name)` (Regex `[a-z][a-z0-9_]{0,31}`, `__` verboten) und `call(name, arguments)` (genau ein Textfeld ≤ 32.768 UTF-8-Bytes, Ergebnis int64). | Worker-seitiger Vertrag vorhanden; es fehlt die Worker-Einstiegsschleife, die ein Paket lädt und Aufrufe über den persistenten Worker-Kanal aus Phase 13 entgegennimmt (AP-14.5). |
| `bloodclaw_plugin_sdk/bundle.py`: `check(root) -> str` (Digest), `create(name)`, `_snapshot(root)` mit `os.open`-basierter symlink-sicherer Lektüre, Größenlimits (`plugin.toml` 16 384, `main.py` 262 144, `tests/test_plugin.py` 262 144, `SKILL.md` 40 000 Bytes), Manifest-/Skill-/Handler-Prüfung ohne Import. | Die Lese- und Digest-Funktionen sind privat (`_snapshot`); der Gateway-seitige Manifestprüfer braucht eine öffentliche, wiederverwendbare Variante (PE-14-2). Keine Generations-/Unveränderlichkeitssemantik. |
| `bloodclaw_plugin_sdk/__main__.py`: CLI `create`/`check` mit Exit 1 bei Fehler. | Vorhanden und unverändert weiter gültig; keine Gateway-Integration. |
| `examples/plugins/word-count/`: `plugin.toml` (`api_version = 1`, `entrypoint = "main.py"`, `permissions.grants = []`, `tools.count_words` text→integer), `main.py` (`@tools.register("count_words")`), `skills/word-count/SKILL.md` (fünf Pflichtabschnitte Einsatz/Aufruf/Beispiel/Grenzen/Fehler), `tests/test_plugin.py`. | Referenzpaket für Vertragstests vorhanden; es fehlt die Laufzeit (Kandidat → Generation → Freigabe → aktiver Worker). |
| `skills/plugin-author/SKILL.md`: Autorenanleitung mit Modusprüfung, Bedarfsklärung, Entwurf (vier Dateien), Nutzungsskill, Prüfen/Übergeben („Niemals selbst genehmigen“). | Inhaltlich verbindlich für Phase 15; in dieser Phase Referenz für die strukturelle Skill-Prüfung im Manifestpfad. |
| `tests/component/test_plugin_sdk.py`: Vertragstests ohne Import fremder Plugins (Digest-Änderung, `skill_tool_mismatch`, `handler_mismatch`, `incomplete_bundle`, Rechte-Ablehnung). | Ausgangsregression; wird in AP-14.1 um die neuen öffentlichen SDK-Funktionen erweitert, nicht ersetzt. |
| `src/bloodclaw/worker/isolation.py` und `src/bloodclaw/worker/protocol.py` (ADD-Owner Phase 3; Phase 13 erweiterte beide um den generischen persistenten Worker-Kanal `PersistentWorkerChannel` gemäß PE-13-8). | Kanal ist durch Phase 13 vorhanden und wird in dieser Phase unverändert wiederverwendet; es fehlt nur das Plugin-Worker-Profil (Paketwurzel als Arbeitsverzeichnis, Ready-Abgleich über `describe()`), das `PluginHost` in AP-14.5 auf dem bestehenden Kanal aufsetzt. Kein zweiter Kanal, keine Änderung an `worker/protocol.py`/`worker/isolation.py` in dieser Phase. |
| `src/bloodclaw/config/schema.py` und `src/bloodclaw/config/validation.py` (ADD-Owner Phase 5). | Config-Sektion `plugins` (`PluginsConfig`) fehlt; Phase 14 erweitert beide als MODIFY in AP-14.1. |
| `src/bloodclaw/storage/worker.py`: `Storage`, `SCHEMA_VERSION = 4`, inline Migrationsliste Versionen 1–4 (Ist-Stand `bd8eaed`). | Migration 17 fehlt; kein Plugin-Schema. Verbindlich liegt das Register ausschließlich in `MIGRATIONS: list[str]` in `src/bloodclaw/storage/migrations.py` (ADD-Owner Phase 2), importiert von `worker.py`, ausgeführt über `apply_migrations` aus Phase 2. |
| `src/bloodclaw/commands/registry.py`: `CommandRegistry`, `default_registry()`. | `/plugins` (Alias `/plugin`) nicht registriert. |
| `src/bloodclaw/skills/` (Zielstruktur aus Phase 8). | Skill-Index-Verdrahtung für Begleit-Skills aus derselben Generation fehlt (Phase-8-Voraussetzung). |
| `src/bloodclaw/extensions/` (unversioniert, nur `__init__.py`). | `extensions/plugins/` existiert nicht; Neuaufbau nach Zielstruktur. |

## 5. Datei- und Änderungstabelle

| Pfad | Aktion | Verantwortung |
|---|---|---|
| `bloodclaw_plugin_sdk/bundle.py` | MODIFY | Öffentliche Funktionen `read_bundle(root) -> BundleSnapshot` und `content_digest(files) -> str` (PE-14-2); `check`/`create` bleiben signaturell unverändert und nutzen die neuen Funktionen intern. |
| `bloodclaw_plugin_sdk/__init__.py` | MODIFY | `Toolset` um `describe() -> dict[str, object]` (Worker-seitige Selbstbeschreibung für den Ready-Abgleich) erweitern; `register`/`call`-Vertrag unverändert. |
| `bloodclaw_plugin_sdk/README.md` | MODIFY | Doku der neuen öffentlichen Funktionen; Vertragsaussagen bleiben wahr. |
| `examples/plugins/word-count/` (vier Dateien) | MODIFY (nur tests) | `tests/test_plugin.py` um Fälle für die Worker-Einstiegsschleife ergänzen; `plugin.toml`/`main.py`/`SKILL.md` bleiben Vertragsreferenz unverändert. |
| `src/bloodclaw/extensions/plugins/__init__.py` | ADD | Paketmarker. |
| `src/bloodclaw/extensions/plugins/manifest.py` | ADD | Gateway-seitige Manifestprüfung ohne Import: nutzt `read_bundle`/`content_digest`, prüft Rechte-Diff, Namenskonflikte gegen Kernbefehle, MCP-Tools und Skill-Namen. |
| `src/bloodclaw/extensions/plugins/loader.py` | ADD | Kandidatenerkennung (ein Unterverzeichnis = ein Paket), unveränderliches Einfrieren in Generationsverzeichnisse, Verwerfen bei Änderung während des Einlesens. |
| `src/bloodclaw/extensions/plugins/host.py` | ADD | `PluginHost`: isolierter Worker über den generischen persistenten Worker-Kanal aus Phase 13 (`worker/protocol.py`/`worker/isolation.py`, unverändert wiederverwendet — keine Änderung an diesen Modulen, kein zweiter Kanal), isolierte Testläufe über denselben Kanal, Bereitschaftsprüfung (Ready-Abgleich Manifest ↔ Worker). |
| `src/bloodclaw/extensions/plugins/registry.py` | ADD | `PluginRegistry`: Toolregister + Befehle + Skill-Index aus derselben Generation, CAS-Wechsel auf `plugin_runtime_state`, Drain-Frist, Rollback/Widerruf ohne Gateway-Neustart. |
| `src/bloodclaw/extensions/plugins/development.py` | — (keine Änderung in dieser Phase) | Wird erst in Phase 15 (AP-15.4/AP-15.8) produktiv angelegt; in dieser Phase bewusst nicht angelegt, um unverdrahtete Stub-Module zu vermeiden ([README §9](README.md)). |
| `src/bloodclaw/extensions/plugins/proposals.py` | — (keine Änderung in dieser Phase) | Wird erst in Phase 15 (AP-15.2) produktiv angelegt; in dieser Phase bewusst nicht angelegt, um unverdrahtete Stub-Module zu vermeiden ([README §9](README.md)). |
| `src/bloodclaw/storage/migrations.py` | MODIFY | Migration 17 als siebzehnten Eintrag in `MIGRATIONS: list[str]` anhängen (PE-14-1: genau ein Register, Abschnitt 7). ADD-Owner ist Phase 2; `storage/worker.py` importiert das Register und wird in dieser Phase nicht als Migrations-Owner geführt. Ausführung über `apply_migrations` aus Phase 2 (`BEGIN IMMEDIATE`, DDL und `schema_version`-Update in einem `executescript`, `COMMIT`; bei Fehler `ROLLBACK`). |
| `src/bloodclaw/config/schema.py`, `loader.py`, `validation.py` | MODIFY | Config-Sektion `plugins`: `enabled` (Standard aus), `watch_dir`, `generations_dir`, `runtime.drain_seconds` (Default 30), `runtime.worker_profile`, Worker-Limits. ADD-Owner von `schema.py`/`validation.py` ist Phase 5; die Einführung von `PluginsConfig` erfolgt in AP-14.1. |
| `src/bloodclaw/commands/registry.py` | MODIFY | `/plugins` mit Alias `/plugin` und den Unterbefehlen dieser Phase gemäß `COMMANDS.md` registrieren: `list`, `inspect`, `install`, `update`, `reload`, `audit`, `test`, `enable`, `disable`, `rollback`, `remove`. `mode`, `create`, `drafts` sowie die Kompatibilitätsformen `proposals\|go\|later\|reject` gehören ausschließlich Phase 15 und werden hier nicht registriert — keine display-only/reserved Doppelregistrierungen. |
| `src/bloodclaw/commands/dispatcher.py` | MODIFY | Handler-Verdrahtung auf `PluginRegistry`/Manager-Operationen. |
| `src/bloodclaw/tools/registry.py`, `tools/dispatcher.py` | MODIFY | Plugin-Tools `<slug>__<tool>` aus der aktiven Generation in Assembly und Dispatch; Generationsprüfung vor jedem Dispatch. |
| `src/bloodclaw/skills/engine.py` | MODIFY | Begleit-Skills aus der aktiven Generation in den Skill-Index; veraltete Skill-Verweise neu laden; Curator darf Begleit-Skills nicht einzeln ändern (ARCHITECTURE §12.2.3). |
| `src/bloodclaw/tui/settings.py`, `tui/app.py` | MODIFY | Plugin-Manager-Screen gemäß `DESIGN.md` §10.5.3. |
| `src/bloodclaw/web/server.py`, `web/auth.py` | MODIFY | Plugin-Endpunkte mit CSRF/Origin/Rolle (Muster aus Phase 13 AP-13.10, eigenständig implementiert). |
| `src/bloodclaw/i18n/locales/de.ftl`, `i18n/catalog.py` | MODIFY | Katalogschlüssel `plugins.*`. |
| `tests/component/test_plugin_sdk.py` | MODIFY | Regression + neue Fälle für `read_bundle`/`content_digest`/`describe`. |
| `tests/component/test_plugin_manifest.py` | ADD | Manifestprüfung ohne Import, Rechte-Diff, Namenskonflikte. |
| `tests/component/test_plugin_loader.py` | ADD | Kandidatenerkennung, Unveränderlichkeit, Verwerfen bei Zwischenänderung. |
| `tests/component/test_plugin_registry.py` | ADD | CAS-Wechsel, Drain-Frist, Rollback/Widerruf, generationsgleicher Stand. |
| `tests/component/test_plugin_migration17.py` | ADD | Migration 17 gegen echte SQLite. |
| `tests/integration/test_plugin_worker.py` | ADD | Isolierter Testlauf und produktiver Aufruf über den Worker. |
| `tests/integration/test_plugin_hot_reload.py` | ADD | Update während laufendem Aufruf, kein gemischter Stand, kein Gateway-Neustart. |
| `tests/system/test_plugin_manager_ui.py` | ADD | `/plugins`-Dialoge in TUI (80×24/120×40) und Web-UI (CSRF). |
| `tests/manual/plugin_acceptance_protokoll.md` | ADD | Manuelles Protokoll für die `DESIGN.md` §14 Plugin-Abnahme (Abgleich mit Matrix in Phase 16). |

## 6. Datenmodelle und Schnittstellen

Zielverträge gemäß [README §8](README.md); keine Stub-Rümpfe. Fehlercodes stabil und englisch.

### 6.1 SDK-Erweiterung (`bloodclaw_plugin_sdk/`, PE-14-2)

```python
@dataclass(frozen=True)
class BundleSnapshot:
    root: Path
    files: dict[str, str]          # relpath → UTF-8-Inhalt, symlink-sicher gelesen
    digest: str                    # SHA-256 über kanonische Dateimenge

def read_bundle(root: Path) -> BundleSnapshot: ...
"""Öffentliche Variante des bisherigen _snapshot; gleiche Sicherheitsprüfungen
(O_NOFOLLOW, nlink==1, Größenlimits, vollständige Vier-Dateien-Menge)."""

def content_digest(files: dict[str, str]) -> str: ...
"""SHA-256 über json.dumps(files, sort_keys=True); identisch zum bisherigen check-Digest."""

# Toolset (bestehend, erweitert):
class Toolset:
    def register(self, name: str) -> Callable[[Callable[[str], int]], Callable[[str], int]]: ...
    def call(self, name: str, arguments: dict[str, object]) -> int: ...
    def describe(self) -> dict[str, object]: ...
    """Liefert {"tools": sorted(self._handlers)} für den Ready-Abgleich des Hosts."""
```

`check(root) -> str` und `create(name) -> Path` behalten ihre Signaturen und ihr bisheriges Verhalten; sie rufen intern `read_bundle`/`content_digest` auf. Der Digest von `check` bleibt bit-identisch zum bisherigen Algorithmus (Bestandsschutz für `tests/component/test_plugin_sdk.py::test_scaffold_and_digest`).

### 6.2 Config (`config/schema.py`)

```python
@dataclass(frozen=True)
class PluginRuntimeConfig:
    drain_seconds: int = 30            # PE-14-4: Frist für laufende alte Aufrufe
    worker_profile: str = "plugin"
    max_call_seconds: float = 60.0
    max_memory_bytes: int = 268_435_456
    max_output_bytes: int = 1_048_576

@dataclass(frozen=True)
class PluginsConfig:
    enabled: bool = False              # Startwert aus (DESIGN.md §13)
    watch_dir: str = "~/.bloodclaw/plugins"
    generations_dir: str = "<data_root>/plugin_generations"   # PE-14-3
    runtime: PluginRuntimeConfig = PluginRuntimeConfig()
    # development.mode kommt in Phase 15 (AP-15.1) hinzu.
```

Validierung: `watch_dir` und `generations_dir` absolut, disjunkt (Generationsverzeichnis liegt nicht innerhalb des Watch-Ordners und umgekehrt), `drain_seconds` 1–3600.

### 6.3 Manifest und Loader (`extensions/plugins/manifest.py`, `loader.py`)

```python
@dataclass(frozen=True)
class PluginManifest:
    slug: str
    version: str                  # [0-9]+\.[0-9]+\.[0-9]+
    api_version: int              # nur 1 akzeptiert
    entrypoint: str               # nur "main.py"
    tools: dict[str, ToolSpec]    # name → {input: "text", output: "integer", description}
    grants: tuple[str, ...]       # beantragte Rechte; unbekannt → Ablehnung
    skill_slug: str               # == slug
    digest: str

@dataclass(frozen=True)
class CandidateInfo:
    slug: str
    source_dir: Path
    snapshot: BundleSnapshot
    manifest: PluginManifest | None
    errors: tuple[str, ...]

class ManifestChecker:
    def check(self, snapshot: BundleSnapshot) -> PluginManifest: ...
    """Wirft PluginError mit Code; importiert keinen Plugin-Code."""
    def rights_diff(self, old: PluginManifest | None, new: PluginManifest) -> tuple[str, ...]: ...
    def name_conflicts(self, manifest: PluginManifest) -> tuple[str, ...]: ...
    """Konflikte mit Kernbefehlen, MCP-Tools (<server>__<tool>) und sichtbaren Skill-Namen."""

class PluginLoader:
    def scan(self) -> list[CandidateInfo]: ...
    """Ein direktes Unterverzeichnis von watch_dir = ein Kandidat; kein Rekursionsimport."""
    def freeze(self, candidate: CandidateInfo, generation: int) -> Path: ...
    """Kopiert den Snapshot nach generations_dir/<slug>/<generation>/ und versiegelt
    (Dateirechte 0444, Verzeichnis 0555); bei Abweichung während des Kopierens verwerfen."""
    def verify_frozen(self, path: Path, expected_digest: str) -> bool: ...
    """Digest-Prüfung bei jedem Laden und vor jedem Dispatch (PE-14-3)."""
```

### 6.4 Host (`extensions/plugins/host.py`)

```python
@dataclass(frozen=True)
class PluginWorkerHandle:
    slug: str
    generation: int
    channel: PersistentWorkerChannel   # aus Phase 13 (PE-13-8, Phase-13-Ownership), unverändert wiederverwendet
    ready: bool
    started_at: float

class PluginHost:
    async def start_worker(self, frozen_dir: Path, manifest: PluginManifest,
                           generation: int, profile: PluginRuntimeConfig) -> PluginWorkerHandle: ...
    """Startet den Worker über PersistentWorkerChannel.start aus Phase 13 mit
    Paketwurzel als Arbeitsverzeichnis, minimaler Umgebung, ohne Netzwerk und
    den Limits aus PluginRuntimeConfig (inkl. Memory-Limit); wartet auf das
    Ready-Signal und gleicht describe() mit dem Manifest ab (Abweichung →
    plugin_not_ready, Worker wird über channel.close beendet)."""
    async def run_tests(self, frozen_dir: Path, manifest: PluginManifest) -> TestEvidence: ...
    """Kurzlebiger Sandbox-Worker ohne Produktionszugänge und ohne Netzwerk,
    ebenfalls über denselben PersistentWorkerChannel (start/write/read/close,
    kein One-shot-Pfad); führt tests/test_plugin.py plus host-seitige
    Negativtests aus."""
    async def call(self, handle: PluginWorkerHandle, tool: str,
                   arguments: dict[str, object], deadline: float) -> int: ...
    """Auftrag über channel.write/channel.read desselben persistenten Kanals."""
    async def stop(self, handle: PluginWorkerHandle, grace_seconds: float) -> None: ...
    """Beendigung über channel.close(grace_seconds)."""

@dataclass(frozen=True)
class TestEvidence:
    digest: str
    passed: int
    failed: int
    negative_host_tests_passed: int
    finished_at: int
    worker_profile: str
```

### 6.5 Registry (`extensions/plugins/registry.py`)

```python
@dataclass(frozen=True)
class ActiveGeneration:
    slug: str
    generation: int
    digest: str
    tools: tuple[str, ...]          # qualifiziert "<slug>__<tool>"
    skill_slug: str
    activated_at: int

class PluginRegistry:
    def active_generation(self, slug: str) -> ActiveGeneration | None: ...
    def list_active(self) -> list[ActiveGeneration]: ...
    async def activate(self, principal: Principal, slug: str, generation: int,
                       approval_ref: str, expected_cas: int) -> None: ...
    """Voraussetzungen: Freigabe vorhanden und unabhängig (PE-14-5), Testnachweis vorhanden,
    Worker bereit; wechselt per CAS auf plugin_runtime_state (expected_cas), setzt
    drain_deadline für die Vorgängergeneration; Konflikt → plugin_revision_conflict."""
    async def rollback(self, principal: Principal, slug: str, target_generation: int,
                       approval_ref: str, expected_cas: int) -> None: ...
    """Revalidiert den alten Stand gegen die heutige Policy vor dem CAS-Wechsel."""
    async def revoke(self, principal: Principal, slug: str, reason: str) -> None: ...
    """Sofortige Sperre neuer Aufrufe/Befehle/Skill-Zugriff; laufende Arbeit abbrechen;
    späte Ergebnisse verwerfen; kein Gateway-Neustart."""
    def tools_for_dispatch(self, slug: str) -> tuple[str, ...]: ...
    """Nur Tools der aktiven Generation; vor jedem Dispatch Generations- und Digestprüfung."""
    def skill_index_entries(self) -> list[SkillIndexEntry]: ...
    """Begleit-Skills ausschließlich aus den aktiven Generationen."""
```

### 6.6 Fehlercodes (stabil, englisch)

`plugin_invalid_manifest`, `plugin_digest_mismatch`, `plugin_generation_immutable`, `plugin_incomplete_bundle`, `plugin_test_failed`, `plugin_isolation_unavailable`, `plugin_approval_missing`, `plugin_self_approval_denied`, `plugin_revision_conflict`, `plugin_not_ready`, `plugin_worker_error`, `plugin_revoked`, `plugin_disabled`, `plugin_name_conflict`, `plugin_rights_escalation`, `plugin_drain_timeout`, `plugin_skill_conflict`, `plugin_command_conflict`, `plugin_api_version_unsupported`.

## 7. SQLite-Schema und Migration 17

**Planungsentscheidung PE-14-1 (Register-Host, Doku-Abgleich erforderlich):** Die DDL wird ausschließlich als siebzehnter Eintrag in `MIGRATIONS: list[str]` in `src/bloodclaw/storage/migrations.py` angehängt (ADD-Owner Phase 2, dort PE-2-1; [README §4](README.md)). `storage/worker.py` importiert ausschließlich dieses Register und besitzt keine eigene Migrationsliste. Die Ausführung erfolgt über `apply_migrations` aus Phase 2: jede Version umschließt `BEGIN IMMEDIATE`, die DDL und das `schema_version`-Update in einem gemeinsamen `executescript` mit `COMMIT`; bei Fehler erfolgt `ROLLBACK`. Ein zweites Register, eine `_MIGRATIONS`- oder `MIGRATION_x_SQL`-Alternative oder eine DDL-Ablage in `worker.py` sind verboten; Dokumentation in `ARCHITECTURE.md` §14 und `DESIGN.md` §13.

**DDL (vollständig):**

```sql
-- Migration 17: Plugin-Pakete, unveränderliche Generationsverweise, Aktivierungsnachweise

CREATE TABLE plugin_packages (
    slug          TEXT PRIMARY KEY,              -- validierter Slug [a-z][a-z0-9-]{0,62}
    source_root   TEXT NOT NULL,                 -- absoluter Pfad im Watch-Ordner
    created_at    INTEGER NOT NULL,
    state         TEXT NOT NULL CHECK (state IN
                    ('candidate','approved','active','disabled','archived','revoked'))
);

CREATE TABLE plugin_generations (
    slug              TEXT NOT NULL,
    generation        INTEGER NOT NULL,
    digest            TEXT NOT NULL,             -- SHA-256 über kanonische Dateimenge
    manifest_json     TEXT NOT NULL,             -- validiertes Manifest (abgeleitete Sicht)
    rights_json       TEXT NOT NULL,             -- beantragte Rechte
    skill_digest      TEXT NOT NULL,
    test_evidence_json TEXT,                     -- Nachweis des isolierten Testlaufs
    frozen_path       TEXT NOT NULL,             -- generations_dir/<slug>/<generation>/
    created_at        INTEGER NOT NULL,
    immutable         INTEGER NOT NULL DEFAULT 1 CHECK (immutable = 1),
    PRIMARY KEY (slug, generation),
    UNIQUE (slug, digest)
);

CREATE TABLE plugin_activations (
    slug            TEXT NOT NULL,
    generation      INTEGER NOT NULL,
    decision        TEXT NOT NULL CHECK (decision IN
                      ('activated','rolled_back','revoked','disabled')),
    decided_by      TEXT NOT NULL,               -- Principal-Handle des unabhängigen Freigebers
    decided_at      INTEGER NOT NULL,
    approval_ref    TEXT,                        -- Referenz auf Approval-Entscheidung (Phase 3)
    base_generation INTEGER,                     -- Vorgängergeneration beim Wechsel
    reason          TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (slug, generation, decided_at, decision)
);

CREATE TABLE plugin_runtime_state (
    slug               TEXT PRIMARY KEY,
    active_generation  INTEGER,                  -- NULL = keine aktive Generation
    desired_generation INTEGER,
    cas_revision       INTEGER NOT NULL DEFAULT 0,
    drain_deadline     INTEGER,                  -- Frist für laufende alte Aufrufe (PE-14-4)
    updated_at         INTEGER NOT NULL
);

CREATE INDEX idx_plugin_generations_slug
    ON plugin_generations (slug, created_at);
```

**Upgrade-Pfad:** Über `apply_migrations` aus Phase 2: Version 17 wird mit `BEGIN IMMEDIATE`, der DDL aus diesem Abschnitt und dem `schema_version`-Update auf 17 in einem gemeinsamen `executescript` ausgeführt und mit `COMMIT` abgeschlossen; bei Fehler erfolgt `ROLLBACK`. Bestandsdatenbanken ab Version 16 werden auf 17 gehoben; leere Tabellen sind der Normalfall (`plugins.enabled = false`).

**Interrupt-Pfad:** Wie bei Migration 16 (Phase 13, Abschnitt 7): Da `BEGIN IMMEDIATE`, DDL und `schema_version`-Update in einem einzigen `executescript` mit `COMMIT` laufen und bei Fehler oder Abbruch `ROLLBACK` erfolgt, hinterlässt ein Abbruch weder halbe Tabellen noch eine gebuchte Version 17; der nächste Start setzt an der letzten committed Version (16) an und wiederholt Version 17 vollständig.

**Rollback-Pfad:** Keine automatische Rückmigration. Schreibzugriffe stoppen, Bestand samt WAL sichern, Schema-16-Version mit verifizierter Sicherung isoliert starten. Generationsverzeichnisse auf der Platte bleiben erhalten und werden bei erneutem Vorwärtsgehen per Digest gegen `plugin_generations` verifiziert; verwaiste Verzeichnisse ohne Datenbankzeile werden nicht geladen (fail closed).

**Probe:** An einer Kopie mit Neustart; Zeilenzahlen und `schema_version = 17` vergleichen. Test: `tests/component/test_plugin_migration17.py` gegen echte SQLite inklusive Unterbruch und Constraint-Verletzungen (`immutable != 1`, ungültiger `state`/`decision`-Wert).

**Datenbesitz und Widerruf:** `plugin_packages`, `plugin_generations`, `plugin_activations` und `plugin_runtime_state` sind operationaler Zustand in `gateway.sqlite`. Der restore-relevante Lösch-/Widerrufsfakt (etwa widerrufene oder entfernte Plugins) wird ausschließlich über `RevocationService` in `src/bloodclaw/storage/revocations.py` (ADD-Owner Phase 3, später nur MODIFY) in der geschützten `protection/revocations.sqlite` außerhalb der Daten-/Restore-Wurzel geführt ([README §5](README.md)); `memory_tombstones` in `gateway.sqlite` ist verboten und wird nicht als zweite Wahrheit geführt.

## 8. Arbeitspakete

### AP-14.1 — SDK-Bestand prüfen und erweitern (nicht duplizieren)

- **Voraussetzungen und Dateien:** Keine Arbeitspaket-Voraussetzungen über Phase 1 hinaus; der Config-Bestand aus Phase 5 (`config/schema.py`, `config/validation.py` als ADD-Owner) wird als MODIFY erweitert. Dateien: `bloodclaw_plugin_sdk/bundle.py`, `bloodclaw_plugin_sdk/__init__.py`, `bloodclaw_plugin_sdk/README.md`, `examples/plugins/word-count/tests/test_plugin.py`, `tests/component/test_plugin_sdk.py`, `src/bloodclaw/config/schema.py` (MODIFY), `src/bloodclaw/config/loader.py` (MODIFY), `src/bloodclaw/config/validation.py` (MODIFY), `tests/component/test_config.py` (MODIFY).
- **Implementierungsschritte (Reihenfolge):**
  1. Bestehende Vertragstests `tests/component/test_plugin_sdk.py` und `python3 -B -m unittest discover -s tests/component -p 'test_plugin_sdk.py'` als Ausgangsregression ausführen und Ergebnis festhalten.
  2. `PluginsConfig` gemäß Abschnitt 6.2 in `config/schema.py` einführen (ADD-Owner Phase 5, hier MODIFY) und in `loader.py`/`validation.py` verdrahten: `_KNOWN_TOP_LEVEL` um `plugins` erweitern, Parsing an typisierte Parser delegieren, Validierung `watch_dir`/`generations_dir` absolut und disjunkt, `drain_seconds` 1–3600; Default `plugins.enabled = false`. `development.mode` wird nicht angelegt (gehört ausschließlich Phase 15). Damit steht die Config ab diesem Paket für AP-14.4 bis AP-14.8 bereit — keine spätere „finale Verdrahtung“ nötig.
  3. In `bundle.py` `_snapshot` in die öffentliche Funktion `read_bundle(root) -> BundleSnapshot` überführen (gleiche `os.open`-Sicherheitsprüfungen: `O_NOFOLLOW`, `nlink == 1`, Größenlimits, vollständige Vier-Dateien-Menge) und `content_digest(files) -> str` als öffentliche Digest-Funktion herauslösen; `check(root)` und `create(name)` rufen intern die neuen Funktionen auf und behalten Signatur und Digest-Algorithmus bit-identisch.
  4. In `__init__.py` `Toolset.describe() -> dict[str, object]` ergänzen (liefert `{"tools": sorted(self._handlers)}`); `register`/`call` unverändert.
  5. `bloodclaw_plugin_sdk/README.md` um die neuen öffentlichen Funktionen ergänzen; bestehende Vertragsaussagen (vier Dateien, Limits, Digest-Semantik) auf Wahrheit prüfen.
  6. `examples/plugins/word-count/tests/test_plugin.py` um Fälle für die Worker-Einstiegsschleife ergänzen (AP-14.5 definiert die Schleife; die Fälle testen `describe()` und Fehler bei unbekanntem Tool).
- **Produktive Verdrahtung (Eingang → Senke):** `ManifestChecker.check` (AP-14.3) und `PluginLoader.freeze` (AP-14.4) rufen `read_bundle`/`content_digest` aus dem versionierten SDK auf; es entsteht keine zweite Leseimplementierung im Gateway.
- **Fehlercodes und Sicherheitsgrenzen:** Bestehende `ValueError`-Codes (`unsafe_file`, `invalid_size`, `incomplete_bundle`, `invalid_manifest`, `skill_tool_mismatch`, `handler_mismatch`) bleiben stabil; keine Aufweichung der Symlink-Sicherheitsprüfungen.
- **Tests (exakte Pfade, Negativfälle):** `tests/component/test_plugin_sdk.py` (MODIFY): bestehende Fälle unverändert grün; neu: `read_bundle` liefert denselben Digest wie `check`; `content_digest` ist reihenfolgeunabhängig bezüglich Dict-Einfügereihenfolge; Symlink im Paket → `unsafe_file`; zusätzliche Datei → `unexpected_entry`; `describe()` nach zwei Registrierungen liefert beide Namen sortiert. `tests/component/test_config.py` (MODIFY): `plugins`-Sektion lädt mit Defaults (`enabled=false`); Negativfälle: `generations_dir` innerhalb `watch_dir` (und umgekehrt) → Validierungsfehler, `drain_seconds` außerhalb 1–3600 → Validierungsfehler, unbekannte Schlüssel → Start blockiert.
- **Akzeptanzkriterien (messbar):** (1) Alle bisherigen SDK-Tests grün ohne Änderung ihrer Assertions; (2) `check(word-count-Beispiel)` liefert vor und nach der Erweiterung denselben Digest (hart kodierter Vergleichswert im Test); (3) kein neuer Import von Plugin-Code im Gateway-Pfad (Test `test_never_execute` bleibt grün); (4) `PluginsConfig` ist ab diesem Paket in `config/schema.py` typisiert, in `loader.py` parsebar und in `validation.py` validiert — AP-14.4 hängt nicht von AP-14.8 ab.
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `python3 -B -m unittest discover -s tests/component -p 'test_plugin_sdk.py'` | Ergebnis: ____ | Boundary-Nachweis: SDK-CLI `python3 -B -m bloodclaw_plugin_sdk check examples/plugins/word-count` ____
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_plugin_sdk.py tests/component/test_config.py` | Ergebnis: ____ | Boundary-Nachweis: ____

### AP-14.2 — Migration 17 (DDL und Register)

- **Voraussetzungen und Dateien:** AP-14.1. Dateien: `src/bloodclaw/storage/migrations.py` (MODIFY, einziger Register-Owner gemäß PE-14-1), `tests/component/test_plugin_migration17.py`.
- **Implementierungsschritte (Reihenfolge):**
  1. DDL aus Abschnitt 7 wörtlich als siebzehnten Eintrag in `MIGRATIONS: list[str]` in `src/bloodclaw/storage/migrations.py` anhängen; `SCHEMA_VERSION` in `storage/worker.py` auf 17 heben (`worker.py` importiert das Register und führt keine eigene Migrationsliste).
  2. Upgrade 16→17 über `apply_migrations` aus Phase 2 an einer Kopie proben; Unterbruch zwischen zwei Statements und Wiederanlauf testen — wegen `BEGIN IMMEDIATE`/`COMMIT` in einem `executescript` und `ROLLBACK` bei Fehler ist Version 17 entweder vollständig gebucht oder gar nicht.
  3. Constraint-Negativtests: `immutable != 1`, ungültige `state`-/`decision`-Werte, doppelte `(slug, digest)`-Kombination müssen mit `sqlite3.IntegrityError` scheitern.
- **Produktive Verdrahtung (Eingang → Senke):** `StorageRouter` (ADD-Owner Phase 9): `open()` migriert über `apply_migrations` aus Phase 2, alle Zugriffe laufen über `run_serial` an denselben `Storage`-Worker und denselben Thread wie Phase 2 — kein zweiter Writer-Thread → `gateway.sqlite` wird auf Version 17 gehoben → `PluginRegistry`/`PluginLoader` greifen ausschließlich über diesen serialisierten Storage-Worker auf die vier Tabellen zu; keine Locks über Worker- oder Modellaufrufe.
- **Fehlercodes und Sicherheitsgrenzen:** `StorageError("migration_failed:17")`; fail closed bei Schema-Konflikt; keine Locks über Worker- oder Modellaufrufe.
- **Tests (exakte Pfade, Negativfälle):** `tests/component/test_plugin_migration17.py`: Frischinstallation → 17; Upgrade 16→17; Unterbruch/Wiederanlauf; alle CHECK-Constraints; `UNIQUE(slug, digest)` verhindert doppelte Generationsinhalte.
- **Akzeptanzkriterien (messbar):** (1) `schema_version() == 17`; (2) unterbrochene Migration konvergiert beim Neustart; (3) jeder Constraint-Verletzungsfall scheitert nachweislich.
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_plugin_migration17.py` | Ergebnis: ____ | Boundary-Nachweis: echte SQLite-Datei mit Neustart-Probe ____

### AP-14.3 — Gateway-seitige Manifestprüfung ohne Import

- **Voraussetzungen und Dateien:** AP-14.1, AP-14.2. Dateien: `src/bloodclaw/extensions/plugins/__init__.py`, `src/bloodclaw/extensions/plugins/manifest.py`, `tests/component/test_plugin_manifest.py`.
- **Implementierungsschritte (Reihenfolge):**
  1. `ManifestChecker.check(snapshot)` implementieren: validiert `plugin.toml` gegen den SDK-Vertrag (api_version == 1, entrypoint == "main.py", Versionsregex, Tool-Specs text→integer, `grants` nur bekannte Werte — in API v1 ausschließlich `[]`), Skill-Frontmatter und Pflichtabschnitte, Tool-Verweise `<slug>__<tool>` im Skill, Handler-Registrierungen per `ast.parse` (ohne Ausführung) gegen die Manifest-Tools.
  2. `rights_diff(old, new)` implementieren: jede Erweiterung der beantragten Rechte gegenüber der freigegebenen Generation wird als `plugin_rights_escalation` gemeldet und blockiert die automatische Wiederverwendung.
  3. `name_conflicts(manifest)` implementieren: Abgleich gegen registrierte Kernbefehle (`commands/registry.py`), qualifizierte MCP-Toolnamen (Phase 13) und sichtbare Skill-Namen (Phase 8); Konflikt → `plugin_name_conflict`/`plugin_command_conflict`/`plugin_skill_conflict`; keine Verdrängung per Suchreihenfolge.
  4. Unbekannte `api_version`, unbekannte Rechte oder Fähigkeiten → `plugin_api_version_unsupported` bzw. `plugin_invalid_manifest` (fail closed).
- **Produktive Verdrahtung (Eingang → Senke):** `PluginLoader.scan` → `read_bundle` → `ManifestChecker.check` → `CandidateInfo` mit Manifest oder Fehlercodes → Anzeige im Manager (AP-14.8); zu keinem Zeitpunkt wird `main.py` oder `tests/test_plugin.py` importiert.
- **Fehlercodes und Sicherheitsgrenzen:** `plugin_invalid_manifest`, `plugin_api_version_unsupported`, `plugin_rights_escalation`, `plugin_name_conflict`, `plugin_command_conflict`, `plugin_skill_conflict`. Statische Prüfung ist kein Sicherheitsnachweis (ARCHITECTURE §12.2.2 Schritt 2) — sie ersetzt weder Testlauf noch Freigabe.
- **Tests (exakte Pfade, Negativfälle):** `tests/component/test_plugin_manifest.py`: valides word-count-Paket akzeptiert; veralteter Tool-Verweis im Skill → `skill_tool_mismatch`-Code; fehlende Anleitung → `plugin_incomplete_bundle`; Symlink → `unsafe_file`; unzulässige Rechte (`grants = ["network"]`) → `plugin_invalid_manifest`; unbekannter Handler → `handler_mismatch`-Code; `api_version = 2` → `plugin_api_version_unsupported`; Namenskonflikt mit Kernbefehl `/plugins` → `plugin_command_conflict`; Importfallen-Test: `main.py` mit `raise RuntimeError` an Modultop wird akzeptiert (kein Import) — Beweis über einen Prozess, der bei Import fehlschlagen würde.
- **Akzeptanzkriterien (messbar):** (1) Alle `DESIGN.md` §14 Plugin-Abnahme-Fälle „Veralteter Tool-Verweis, fehlende Anleitung, Link, unzulässige Rechte und unbekannter Handler scheitern, ohne Plugin-Code zu importieren“ sind automatisiert grün; (2) der Digest des geprüften Pakets stimmt mit `content_digest` überein.
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_plugin_manifest.py` | Ergebnis: ____ | Boundary-Nachweis: Prüfung ohne Import (Prozesszähler) ____

### AP-14.4 — Kandidatenerkennung und unveränderliche Generationen (Loader)

- **Voraussetzungen und Dateien:** AP-14.3 und AP-14.1 (`PluginsConfig` wurde in AP-14.1 eingeführt und verdrahtet — dieses Paket hängt ausdrücklich nicht von AP-14.8 ab). Dateien: `src/bloodclaw/extensions/plugins/loader.py`, `tests/component/test_plugin_loader.py`.
- **Implementierungsschritte (Reihenfolge):**
  1. `PluginLoader.scan()` implementieren: genau die direkten Unterverzeichnisse von `watch_dir` (aus `PluginsConfig` von AP-14.1) sind Kandidaten; Dateien im Watch-Root und tiefere Verschachtelung werden ignoriert bzw. als `unexpected_entry` gemeldet; bei globaler Deaktivierung (`plugins.enabled = false`) kein Scan und kein Worker-Start.
  2. `freeze(candidate, generation)` implementieren: kopiert den mit `read_bundle` eingelesenen Snapshot nach `generations_dir/<slug>/<generation>/`, versiegelt mit Dateirechten 0444/0555 (PE-14-3) und schreibt die Zeile in `plugin_generations`; ändert sich während des Kopierens eine Datei (Digest-Vergleich vor/nach), wird der Kandidat verworfen und neu geprüft.
  3. `verify_frozen(path, expected_digest)` implementieren: Digest-Prüfung bei jedem Laden und vor jedem Dispatch; Abweichung → `plugin_digest_mismatch` und Sperre der Generation.
  4. Periodischer Abgleich und Startabgleich: Bestand von `watch_dir` gegen `plugin_packages`/`plugin_generations`; neue Kandidaten erzeugen nur `state='candidate'`, keine Aktivierung.
- **Produktive Verdrahtung (Eingang → Senke):** Dateisystem `watch_dir` → `scan` → `read_bundle` → `freeze` → `generations_dir` + `plugin_generations` (Storage-Worker) → Manager-Ansicht; der Watch-Ordner wird niemals direkt vom Worker geladen.
- **Fehlercodes und Sicherheitsgrenzen:** `plugin_digest_mismatch`, `plugin_generation_immutable`, `plugin_incomplete_bundle`. Generationszeilen sind unveränderlich (`immutable = 1`-Constraint); Korrekturen erzeugen immer eine neue Generation.
- **Tests (exakte Pfade, Negativfälle):** `tests/component/test_plugin_loader.py` mit echten Verzeichnissen: ein Unterverzeichnis → genau ein Kandidat; verschachtelte Struktur → keine zusätzlichen Kandidaten; Änderung während `freeze` (injizierter Hook zwischen Lesen und Kopieren) → Verwerfen; nach Versiegelung veränderte Datei → `verify_frozen` false und `plugin_digest_mismatch`; `plugins.enabled = false` → `scan` liefert `[]` und startet keinen Worker; Generationsverzeichnis innerhalb des Watch-Ordners → Config-Validierungsfehler.
- **Akzeptanzkriterien (messbar):** (1) Der Fall „Änderungen während des Einlesens verwerfen und neu prüfen“ (ARCHITECTURE §12.2.2 Schritt 1) ist automatisiert grün; (2) nach `freeze` ist das Generationsverzeichnis für den Besitzer schreibgeschützt (Rechte 0444/0555 nachweisbar); (3) kein Kandidat erreicht `state='active'` ohne die Schritte aus AP-14.5–AP-14.7.
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_plugin_loader.py tests/component/test_config.py` | Ergebnis: ____ | Boundary-Nachweis: echte Verzeichnisse, Rechteprüfung ____

### AP-14.5 — Isolierter Plugin-Worker, Testlauf und Bereitschaft (Host)

- **Voraussetzungen und Dateien:** AP-14.4, Phase 13 (generischer persistenter Worker-Kanal aus `worker/protocol.py`/`worker/isolation.py` gemäß PE-13-8 unter Phase-13-Ownership, unverändert wiederverwendet — keine Änderung an diesen Modulen und kein zweiter Kanal in dieser Phase). Dateien: `src/bloodclaw/extensions/plugins/host.py`, `tests/integration/test_plugin_worker.py`, `tests/support/plugin_test_server.py` (ADD, synthetischer Worker-Gegenstelle).
- **Implementierungsschritte (Reihenfolge):**
  1. Worker-Einstiegsschleife implementieren (läuft im isolierten Worker, nicht im Gateway): lädt `main.py` aus dem versiegelten Generationsverzeichnis, registriert die Handler über `Toolset`, meldet `describe()` als Ready-Signal über den persistenten Worker-Kanal (`channel.write`) und bedient danach `call(name, arguments)`-Aufträge über `channel.read` mit Deadline.
  2. `PluginHost.start_worker` implementieren: Start über `PersistentWorkerChannel.start` mit `WorkerChannelConfig` aus Phase 13 (Paketwurzel als Arbeitsverzeichnis, minimale Umgebung über `build_minimal_env`, kein Netzwerk, CPU-/Speicher-/Zeitlimits aus `PluginRuntimeConfig` inklusive `max_memory_bytes`); Ready-Abgleich `describe()` gegen Manifest-Tools; Abweichung → `plugin_not_ready` und Worker-Beendigung über `channel.close`.
  3. `PluginHost.run_tests` implementieren: kurzlebiger Sandbox-Worker ohne Produktionszugänge und ohne Netzwerk, ebenfalls über denselben persistenten Kanal (`start`/`write`/`read`/`close`, kein One-shot-Pfad), führt `tests/test_plugin.py` aus; host-seitige Negativtests (unbekanntes Tool, ungültige Argumente, übergroßer Text > 32.768 Bytes, Ergebnis außerhalb int64) ergänzen die Plugin-Tests; Ergebnis wird als `TestEvidence` mit Digest gespeichert.
  4. `PluginHost.call` implementieren: Auftrag über `channel.write`/`channel.read` desselben persistenten Kanals, Deadline `max_call_seconds`, Ausgabe limitiert auf `max_output_bytes`; Worker-Fehler → `plugin_worker_error`; fehlende Isolation → `plugin_isolation_unavailable` (fail closed, kein ungesandboxter Fallback).
  5. `PluginHost.stop(handle, grace_seconds)` implementieren: Beendigung über `channel.close(grace_seconds)` — kooperative Beendigung innerhalb der Grace-Frist, danach Prozessbaum-Abbruch.
- **Produktive Verdrahtung (Eingang → Senke):** `PluginRegistry.activate` (AP-14.6) → `start_worker` → Ready → Produktivaufrufe aus `tools/dispatcher.py` → `PluginHost.call` → Worker → Ergebnis als `untrusted` zurück; Testpfad: `run_tests` → `TestEvidence` → `plugin_generations.test_evidence_json`.
- **Fehlercodes und Sicherheitsgrenzen:** `plugin_isolation_unavailable`, `plugin_not_ready`, `plugin_worker_error`, `plugin_test_failed`. Drittcode läuft nie im Gateway-Prozess; keine Umgebungs-Credentials im Worker; Tests gelten als fremder Code.
- **Tests (exakte Pfade, Negativfälle):** `tests/integration/test_plugin_worker.py` mit echtem persistenten Worker-Kanal aus Phase 13: word-count-Paket starten → Ready → `call("count_words", {"text": "eins zwei drei"})` == 3; mehrere Aufrufe über denselben Kanal (Persistenznachweis); Ready-Abgleich bei manipuliertem `describe()` → `plugin_not_ready`; Testlauf mit absichtlich fehlschlagendem Plugin-Test → `plugin_test_failed` und `TestEvidence.failed >= 1`; host-seitiger Negativtest übergroßer Text → Ablehnung im Worker; fehlender Worker (Isolation nicht verfügbar) → `plugin_isolation_unavailable` ohne Ausführung; Secret-Marker erreicht die Worker-Umgebung nicht (`/proc/<pid>/environ`).
- **Akzeptanzkriterien (messbar):** (1) Der produktive Aufruf läuft nachweislich in einem vom Gateway getrennten Prozess (PID-Vergleich); (2) `DESIGN.md` §14-Forderung „Mit realer Worker-Isolation … prüfen“ ist mit echtem Worker grün; (3) kein Testergebnis ohne `TestEvidence`-Zeile führt zur Aktivierung (Vorbedingung in AP-14.7 getestet).
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/integration/test_plugin_worker.py` | Ergebnis: ____ | Boundary-Nachweis: echter isolierter Prozess, PID-/environ-Prüfung ____
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_worker.py` (Regression) | Ergebnis: ____ | Boundary-Nachweis: ____

### AP-14.6 — Registry: generationsgleicher Wechsel, Drain-Frist, Rollback/Widerruf

- **Voraussetzungen und Dateien:** AP-14.5, Phase 8 (Skill-Engine). Dateien: `src/bloodclaw/extensions/plugins/registry.py`, `src/bloodclaw/tools/registry.py`, `src/bloodclaw/tools/dispatcher.py`, `src/bloodclaw/skills/engine.py`, `tests/component/test_plugin_registry.py`, `tests/integration/test_plugin_hot_reload.py`.
- **Implementierungsschritte (Reihenfolge):**
  1. `PluginRegistry` gemäß Abschnitt 6.5 implementieren; `activate` prüft alle Vorbedingungen (unabhängige Freigabe aus AP-14.7, `TestEvidence` vorhanden, Worker bereit) und wechselt per CAS: `UPDATE plugin_runtime_state SET active_generation=?, cas_revision=cas_revision+1, drain_deadline=? WHERE slug=? AND cas_revision=?` — bei `rowcount != 1` → `plugin_revision_conflict`.
  2. Generationsgleichheit sicherstellen: `tools_for_dispatch`, die Command-Registrierung der Plugin-Befehle und `skill_index_entries` lesen ausschließlich aus derselben `active_generation`; ein gemischter Stand ist strukturell unmöglich (eine Spalte `active_generation` je Slug).
  3. Drain-Frist implementieren: beim Wechsel bekommt die Vorgängergeneration `drain_deadline = now + drain_seconds` (`now` über die injizierbare `Clock` aus `core/turn.py`, keine eigene Uhr); laufende Aufrufe der alten Generation dürfen bei fortbestehender Berechtigung bis dahin zu Ende laufen; danach `PluginHost.stop` und Verwerfen später Ergebnisse; Überschreitung wird als `plugin_drain_timeout`-Ereignis protokolliert.
  4. `rollback` implementieren: revalidiert die Zielgeneration gegen die heutige Policy (Rechte-Diff, Namenskonflikte, Digest) vor dem CAS-Wechsel; fehlgeschlagene Revalidierung lässt die aktuelle Generation aktiv.
  5. `revoke` implementieren: sofortige Sperre neuer Aufrufe, Befehle und Skill-Zugriff (active_generation auf NULL per CAS), Abbruch laufender Arbeit, Verwerfen später Ergebnisse; alles ohne Gateway-Neustart. Der restore-relevante Widerrufsfakt geht ausschließlich über `RevocationService` (`storage/revocations.py`) in `protection/revocations.sqlite` (Datenbesitz-Hinweis in Abschnitt 7).
  6. Dispatcher-Verdrahtung: `tools/dispatcher.py` prüft vor jedem Plugin-Dispatch `active_generation` und `verify_frozen`-Digest; `tools/registry.py` stellt nur Tools der aktiven Generation in den Provider-Request; `skills/engine.py` lädt Begleit-Skills aus der aktiven Generation und lädt veraltete Skill-Verweise neu. Der Einstieg aus dem Turn erfolgt über die finalisierte Phase-3-Signatur `ToolHandler.call(arguments, *, call_id, model_output_context)` (Adapter aus `DispatcherToolRegistry`): `ToolCall(call_id, name, arguments)` und der flüchtige `model_output_context` werden unverändert an `ToolDispatcher.dispatch` durchgereicht (Injection-Gate), keine optionale Kompatibilitätsvariante. Modellaufrufe bleiben ausschließlich im `run_turn` mit `model=router.for_turn(...)` (`BoundRouterAdapter` aus Phase 4); ein äußerer `execute_with_attribution`-Aufruf um `run_turn` ist verboten und durch `test_no_duplicate_model_call_around_turn` abzusichern — Phase 14 verdrahtet keinen Zusatz-Modellaufruf um Plugin-Dispatches (Negativprüfung über den Aufrufzähler am Mock-Adapter in `tests/integration/test_plugin_hot_reload.py`).
- **Produktive Verdrahtung (Eingang → Senke):** `/plugins enable` (AP-14.8) → Freigabedialog (AP-14.7) → `PluginRegistry.activate` → CAS auf `plugin_runtime_state` → neuer Worker bereit → ab nächstem Dispatch neue Generation in Toolregister, Befehlen und Skill-Index; alter Worker läuft bis Drain-Frist und wird gestoppt.
- **Fehlercodes und Sicherheitsgrenzen:** `plugin_revision_conflict`, `plugin_drain_timeout`, `plugin_revoked`, `plugin_digest_mismatch`, `plugin_not_ready`. Vor jedem Dispatch aktuelle Generation prüfen (ARCHITECTURE §12.2.2 Schritt 6); kein Gateway-Neustart für Wechsel, Rollback oder Widerruf.
- **Tests (exakte Pfade, Negativfälle):** `tests/component/test_plugin_registry.py` mit echter SQLite: CAS-Wechsel erfolgreich; zwei konkurrierende Aktivierungen → genau eine gewinnt, andere `plugin_revision_conflict`; `tools_for_dispatch` nach Wechsel liefert nur neue Generation; Skill-Index und Toolregister stammen nachweislich aus derselben Generation (Digest-Vergleich); Drain-Frist: Aufruf, der über die Frist läuft, wird abgebrochen und sein spätes Ergebnis verworfen. `tests/integration/test_plugin_hot_reload.py`: Wortzähler Generation 1 aktiv, laufender Aufruf startet, Generation 2 aktivieren → neuer Turn nutzt Generation 2, laufender Aufruf beendet mit Generation 1 innerhalb der Frist; defektes Update (Test fehlgeschlagen) lässt Generation 1 aktiv; Rollback auf Generation 1 während laufendem Aufruf von Generation 2; Widerruf während laufendem Aufruf → Abbruch ohne Neustart (Gateway-PID vorher/nachher identisch).
- **Akzeptanzkriterien (messbar):** (1) `BUILD_PLAN.md` Etappe 14 Abnahme „Wortzähler installieren und während eines laufenden Aufrufs ändern. Defektes Paket und erweiterte Rechte ohne Freigabe lassen die bisherige Generation aktiv. Gültiges Update und Rollback wechseln Tool und Skill gemeinsam bei unverändertem Gateway-Prozess.“ vollständig automatisiert grün; (2) `DESIGN.md` §14 „Kein gemischter Stand von Tool und Anleitung, kein Gateway-Neustart“ nachweisbar (PID-Konstanz + Digest-Gleichheit); (3) Rollback und Widerruf während eines Aufrufs geprüft.
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_plugin_registry.py tests/integration/test_plugin_hot_reload.py` | Ergebnis: ____ | Boundary-Nachweis: echter Worker + echte SQLite, PID-Konstanz ____

### AP-14.7 — Digest-/revisionsgebundene unabhängige Freigabe

- **Voraussetzungen und Dateien:** AP-14.5, AP-14.6, Phase 3 (Approval Manager). Dateien: `src/bloodclaw/extensions/plugins/registry.py` (Freigabeprüfung), `src/bloodclaw/policy/approvals.py` (MODIFY, Erweiterung um Plugin-Freigabetyp), `tests/component/test_plugin_registry.py` (MODIFY).
- **Implementierungsschritte (Reihenfolge):**
  1. Freigabetyp `plugin_activation` im Approval-System (Phase 3) einführen: gebunden an `(slug, generation, digest, rights_json, test_evidence_digest, base_generation, deciding_principal, expires_at)`.
  2. Unabhängigkeitsregel (PE-14-5) strukturell durchsetzen: die freigebende Identität muss ein Eigentümer-Principal mit Operator-Rolle sein und von der Ersteller-Identität (Agent-Principal des Entwicklungslaufs) verschieden; Identitätsgleichheit oder fehlende Operator-Rolle → `plugin_self_approval_denied` bzw. `plugin_approval_missing`; eine Session-Dauerfreigabe und jede Freigabe durch das Plugin selbst sind ausgeschlossen.
  3. `PluginRegistry.activate` verlangt eine gültige, nicht abgelaufene Freigabe, deren `digest` mit dem Digest der zu aktivierenden Generation und deren `rights_json` mit dem Manifest übereinstimmt; ein geändertes Byte einschließlich Skill ändert den Digest und invalidiert die Freigabe (`plugin_digest_mismatch`).
  4. Aktivierungsnachweis schreiben: jede Entscheidung (activated/rolled_back/revoked/disabled) wird in `plugin_activations` mit `decided_by`, `approval_ref`, `base_generation` und `reason` protokolliert.
  5. Automatische Wiederverwendung nur für identische bereits freigegebene Pakete bei weiterhin gültigen Rechten (Digest- und Rechtevergleich); jede Änderung erzeugt eine neue Generation und erfordert erneute Prüfung.
- **Produktive Verdrahtung (Eingang → Senke):** Betreiber-Dialog `/plugins enable <Name>` → Approval-Frontdoor (Phase 3) → Freigabezeile → `PluginRegistry.activate` prüft Bindung → CAS-Wechsel → `plugin_activations`-Nachweis.
- **Fehlercodes und Sicherheitsgrenzen:** `plugin_approval_missing`, `plugin_self_approval_denied`, `plugin_digest_mismatch`, `plugin_rights_escalation`. Keine Freigabe durch den Ersteller-Agenten, keine Session-Dauerfreigabe, keine Freigabe durch das Plugin.
- **Tests (exakte Pfade, Negativfälle):** `tests/component/test_plugin_registry.py` (MODIFY): Freigabe durch denselben Principal wie Ersteller → `plugin_self_approval_denied`; Freigabe ohne Operator-Rolle → `plugin_approval_missing`; Freigabe mit abweichendem Digest (ein geändertes Byte im Skill) → `plugin_digest_mismatch`; abgelaufene Freigabe → `plugin_approval_missing`; erweiterte Rechte ohne neue Freigabe → `plugin_rights_escalation` und bisherige Generation bleibt aktiv; gültige unabhängige Freigabe → Aktivierung und Nachweiszeile in `plugin_activations`.
- **Akzeptanzkriterien (messbar):** (1) `DESIGN.md` §14 „erneute Freigabe nach geänderter Anleitung verlangen“ automatisiert grün; (2) `AGENTS.md` „Wechsel der aktiven Revision und Rücknahme erfordern eine unabhängige Freigabe“ strukturell nachgewiesen (Identitätsvergleich im Code, nicht im Prompt); (3) jede Aktivierung hat genau eine zugehörige `plugin_activations`-Zeile.
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/component/test_plugin_registry.py -k "approval or digest or self"` | Ergebnis: ____ | Boundary-Nachweis: Approval-Frontdoor mit zwei Principals ____

### AP-14.8 — Oberflächen: `/plugins`-Befehle, TUI, Web-UI, Skill-Index

**Zusätzliche Abnahme** — Nach AP-14.8 folgen P2a–P2d. Die vollständige Modulabnahme umfasst die zusätzlichen Adapterarten und den Hot-Reload-Nachweis. [Vertrag P](coverage.md#p--module-plugin-sdk-und-entwicklung).

- **Voraussetzungen und Dateien:** AP-14.6, AP-14.7, Phase 5 (TUI), Phase 6 (Web-UI), Phase 8 (Skills). Dateien: `src/bloodclaw/commands/registry.py`, `src/bloodclaw/commands/dispatcher.py`, `src/bloodclaw/tui/settings.py`, `src/bloodclaw/tui/app.py`, `src/bloodclaw/web/server.py`, `src/bloodclaw/web/auth.py`, `src/bloodclaw/i18n/locales/de.ftl`, `src/bloodclaw/i18n/catalog.py`, `tests/system/test_plugin_manager_ui.py`, `tests/manual/plugin_acceptance_protokoll.md`. (`PluginsConfig` wurde bereits in AP-14.1 verdrahtet; hier gibt es keine Config-Änderung mehr.)
- **Implementierungsschritte (Reihenfolge):**
  1. `/plugins` (Alias `/plugin`) mit den Unterbefehlen dieser Phase gemäß `COMMANDS.md` registrieren: `list`, `inspect <Name>`, `install <Name>`, `update <Name>`, `reload <Name>`, `audit <Name>`, `test <Name>`, `enable <Name>`, `disable <Name>`, `rollback <Name> <Revision>`, `remove <Name>`; Verwaltung erfordert eine berechtigte Betreiberoberfläche. `mode`, `create <Aufgabe>` und `drafts` sowie die Kompatibilitätsformen `/plugins proposals|go|later|reject` werden in dieser Phase **nicht** registriert — sie gehören ausschließlich Phase 15 (dort produktiv auf `/ideas`-Handlern); es gibt keine display-only- oder reserved-Doppelregistrierungen.
  2. TUI Plugin-Manager gemäß `DESIGN.md` §10.5.3 implementieren: Unterscheidung lokale Ordner / Agentenentwürfe / aktive Revisionen; pro Paket Herkunft, Agentenzuordnung, Version, Werkzeuge, Begleit-Skill, benötigte Rechte, Teststatus und letzte Änderung sichtbar; Aktiv und zur Prüfung vorgelegt können unterschiedliche Revisionen sein; Entwurfsvergleich zeigt Code und Anleitung nebeneinander mit Beispielaufruf und erwartetem Ergebnis; fehlende Testergebnisse sind als ungeprüft gekennzeichnet.
  3. Web-UI-Endpunkte `/ui/plugins/*` mit demselben Rollen-/CSRF-/Origin-Muster wie in Phase 13 AP-13.10 definiert (eigenständig implementiert und getestet); ohne `ui.web.enabled` kein Listener.
  4. Skill-Index-Verdrahtung finalisieren: `/skill <Name> [Aufgabe]` lädt die Anleitung über den normalen Skill-Pfad aus der aktiven Generation; ein deaktiviertes Plugin taucht weder im Skill-Picker noch im Tool-Angebot auf; der Curator darf den Begleit-Skill nicht einzeln ändern, löschen oder archivieren (Änderung erzeugt eine neue Paketrevision).
  5. `tests/manual/plugin_acceptance_protokoll.md` anlegen: Protokollvorlage für die sechs `DESIGN.md` §14 Plugin-Abnahme-Punkte mit Feldern Revision/Umgebung/Aktion/Soll/Ist (Abgleich mit der Matrix in Phase 16).
- **Produktive Verdrahtung (Eingang → Senke):** Tastatureingabe/HTTPS-Request → Command-Dispatcher bzw. Web-Handler → `PluginRegistry`/Manager-Operationen → SQLite/Config → Renderer; Skill-Aufruf `/skill word-count …` → Skill-Engine → aktive Generation → Tool-Dispatch `<slug>__<tool>` über den Dispatcher.
- **Fehlercodes und Sicherheitsgrenzen:** `surface_forbidden`, `role_missing`, `csrf_token_invalid`, `plugin_disabled`, `plugin_revoked`. Keine Aktivierung durch den Ersteller; keine implizite Aktivierung bei `install`/`update`/`reload`.
- **Tests (exakte Pfade, Negativfälle):** `tests/system/test_plugin_manager_ui.py`: TUI bei 80×24 und 120×40 — Paketliste, Detailansicht mit Teststatus, Enable-Dialog mit Diff, Disable; nach `disable` fehlt das Plugin im Skill-Picker und im Tool-Angebot; Web-UI: schreibender Request ohne CSRF-Token → 403 ohne Zustandsänderung; fehlende Rolle → 403; `tests/component/test_commands_models.py` (MODIFY): `/plugins`-Registrierung mit den Unterbefehlen dieser Phase, Alias `/plugin`, unbekannte Unterbefehle ohne Modellaufruf; Negativfall: `/plugins mode`, `/plugins create` und `/plugins drafts` sind in dieser Phase nicht registriert und lösen keinen Handler aus (ihre Registrierung erfolgt ausschließlich in Phase 15).
- **Akzeptanzkriterien (messbar):** (1) `DESIGN.md` §14 „In TUI und Web-UI Entwurf vergleichen, Änderungen ablehnen und erneute Freigabe nach geänderter Anleitung verlangen. Nach Entfernung sind alte Auswahlkarten wirkungslos.“ automatisiert oder pro Protokolltabelle grün; (2) `BUILD_PLAN.md` Etappe 14 Abnahme vollständig belegt; (3) kein Listener bei deaktivierter Web-UI.
- **Fortschrittscheckliste:**
  - [ ] Revision: ____ | Befehl: `uv run --locked pytest -q tests/system/test_plugin_manager_ui.py tests/component/test_commands_models.py` | Ergebnis: ____ | Boundary-Nachweis: Textual 80×24/120×40 + echter HTTP-Endpunkt ____
  - [ ] Revision: ____ | Befehl: Protokoll `tests/manual/plugin_acceptance_protokoll.md` ausführen | Ergebnis: ____ | Boundary-Nachweis: ____

## 9. End-to-End-Abläufe

1. **Hauptpfad Installation bis Nutzung:** Betreiber kopiert ein Paket nach `~/.bloodclaw/plugins/word-count` → `PluginLoader.scan` erzeugt Kandidat → `ManifestChecker.check` validiert → `/plugins test word-count` startet `run_tests` im Sandbox-Worker → `TestEvidence` wird gespeichert → `/plugins enable word-count` öffnet den Freigabedialog → unabhängige Betreiberfreigabe (Digest-gebunden) → `PluginRegistry.activate` startet den Worker, prüft Ready, CAS-Wechsel auf Generation 1 → Toolregister, Befehle und Skill-Index zeigen Generation 1 → Nutzer ruft `/skill word-count eins zwei drei` → Skill aus Generation 1 → Tool-Dispatch `word-count__count_words` → Worker → Ergebnis 3.
2. **Fehlerpfad defektes Update:** Betreiber legt verändertes Paket in den Watch-Ordner → neue Generation 2 wird Kandidat → Testlauf schlägt fehl → `plugin_test_failed`, keine Freigabe möglich → Generation 1 bleibt aktiv; Diagnose zeigt den Fehler.
3. **Hot-Reload während laufendem Aufruf:** Generation 1 aktiv, Aufruf läuft → Generation 2 wird freigegeben und aktiviert → CAS-Wechsel, `drain_deadline` gesetzt → neue Turns nutzen Generation 2 (Tool und Skill gemeinsam) → laufender Aufruf beendet mit Generation 1 innerhalb der Frist → alter Worker wird gestoppt; Gateway-PID unverändert.
4. **Abbruch/Widerruf:** `/plugins disable word-count` oder Widerruf → `revoke` sperrt sofort neue Aufrufe/Befehle/Skill-Zugriff, bricht laufende Arbeit ab, verwirft späte Ergebnisse → alte Auswahlkarten und Skill-Verweise sind wirkungslos.
5. **Rollback:** `/plugins rollback word-count 1` → Revalidierung von Generation 1 gegen heutige Policy → bei Erfolg CAS-Wechsel zurück; bei geänderter Policy (z. B. neue Namenskonflikte) bleibt Generation 2 aktiv und der Konflikt wird angezeigt.
6. **Neustart:** Gateway startet neu → `plugin_runtime_state` liefert die aktive Generation → Worker werden für aktive Generationen neu gestartet und Ready-geprüft; Digest-Verifikation aller Generationsverzeichnisse; fehlgeschlagene Verifikation sperrt die betroffene Generation (`plugin_digest_mismatch`), andere bleiben nutzbar.

## 10. High-Throughput-Teststrategie

- **Gebündelte Änderungen:** SDK-Erweiterung, Manifestprüfer und Loader werden als zusammenhängender Satz gelesen und in einem Durchgang umgesetzt; die vier Paketdateien des word-count-Beispiels werden nur gelesen, nicht mechanisch verändert.
- **Gezielte Paketprüfungen:** Pro Arbeitspaket genau die genannten Testdateien; SDK-Regression über `python3 -B -m unittest discover -s tests/component -p 'test_plugin_sdk.py'` (Bestehendes Muster aus `BUILD_PLAN.md`); keine projektweiten Läufe zwischen Einzeländerungen.
- **Abschlusslauf pro PR:** vollständige Typprüfung, Offline-Suite (`-m "not live"`) und Replay gemäß `BUILD_PLAN.md`; die gesonderten SDK-Workflows bleiben aktiv.
- **Echte SQLite-Nutzung:** Migrations-, Registry- und Freigabetests gegen echte SQLite-Dateien; CAS-Konflikte mit zwei echten Verbindungen getestet.
- **Injizierte Zeit/Zufall/Worker:** Uhren für Drain-Fristen über die injizierbare `Clock` aus `core/turn.py`, injizierbare Hooks zwischen Lesen und Kopieren (Änderung während `freeze`), echte persistente Worker-Kanäle aus Phase 13 statt Mock-Isolation; Cancel-/Timeout-/Spätantwort-Fälle Pflicht in `test_plugin_worker.py` und `test_plugin_hot_reload.py`.

## 11. User-Boundary-Matrix

| Nutzeraktion | Äußerste Grenze | Umgebung/Viewport | Erwartung | Erforderlicher Beweis |
|---|---|---|---|---|
| Paket in Watch-Ordner kopieren, `/plugins list` | Dateisystem + `PluginLoader` + TUI | TUI 80×24 | Kandidat erscheint mit Prüfstatus; keine Aktivierung | `tests/component/test_plugin_loader.py` + `tests/system/test_plugin_manager_ui.py` |
| `/plugins test <Name>` | Isolierter Sandbox-Worker | Integration | Nur isolierter Testlauf; Ergebnis mit Digest gespeichert | `tests/integration/test_plugin_worker.py` |
| `/plugins enable <Name>` mit Diff | Approval-Frontdoor + `PluginRegistry` | TUI 120×40 | Freigabe an Digest/Revision gebunden; unabhängiger Freigeber | `tests/component/test_plugin_registry.py` |
| Laufender Aufruf während Update | Worker + CAS-Wechsel | Integration | Alter Aufruf endet in alter Generation innerhalb Frist; neue Turns in neuer; kein Neustart | `tests/integration/test_plugin_hot_reload.py` (PID-Konstanz) |
| `/skill word-count …` nach Aktivierung | Skill-Engine + Dispatcher | TUI/Kanal | Anleitung und Tool aus derselben Generation; Ergebnis erst nach erfolgreichem Aufruf | `tests/integration/test_plugin_hot_reload.py` + Systemtest |
| `/plugins disable <Name>` während Aufruf | `PluginRegistry.revoke` | Integration | Sofortige Sperre; Abbruch; späte Ergebnisse verworfen | `tests/component/test_plugin_registry.py` |
| Entfernen mit alten Auswahlkarten | TUI/Web-Renderer | TUI 80×24, Web | Alte Karten wirkungslos; Plugin fehlt in Picker und Tool-Angebot | `tests/system/test_plugin_manager_ui.py` |
| Schreibender Web-Request ohne CSRF-Token | Web-Server | HTTP-Client | 403 ohne Zustandsänderung | `tests/system/test_plugin_manager_ui.py` |
| Defektes Update | Testpfad + Registry | Integration | Bisherige Generation bleibt aktiv; Diagnose sichtbar | `tests/integration/test_plugin_hot_reload.py` |

## 12. Definition of Done und sitzungsübergreifende Checkliste

**Definition of Done (Phase 14):** AP-14.1 bis AP-14.8 umgesetzt und an der äußersten Grenze nachgewiesen; Migration 17 an einer Kopie mit Neustart geprobt; SDK und word-count-Beispiel erweitert statt dupliziert (Digest-Bestandsschutz grün); die Abnahme aus `BUILD_PLAN.md` Etappe 14 und die sechs Plugin-Abnahme-Punkte aus `DESIGN.md` §14 sind mit benannten Tests oder Protokollzeilen belegt und in der Matrix aus Phase 16 hinterlegt; kein Plugin-Code im Gateway-Prozess importiert (Prozessnachweis); Dokumentation synchronisiert.

**Sitzungsübergreifende Checkliste:**

- [ ] AP-14.1 SDK-Erweiterung — Revision: ____ Ergebnis: ____
- [ ] AP-14.2 Migration 17 — Revision: ____ Ergebnis: ____
- [ ] AP-14.3 Manifestprüfung — Revision: ____ Ergebnis: ____
- [ ] AP-14.4 Loader/Generationen — Revision: ____ Ergebnis: ____
- [ ] AP-14.5 Worker/Testlauf/Bereitschaft — Revision: ____ Ergebnis: ____
- [ ] AP-14.6 Registry/Hot-Reload — Revision: ____ Ergebnis: ____
- [ ] AP-14.7 Unabhängige Freigabe — Revision: ____ Ergebnis: ____
- [ ] AP-14.8 Oberflächen — Revision: ____ Ergebnis: ____
- [ ] `BUILD_PLAN.md`-Abnahme Etappe 14 vollständig belegt — Revision: ____ Ergebnis: ____
- [ ] `DESIGN.md` §14 Plugin-Abnahme (6 Punkte) in Matrix Phase 16 hinterlegt — Revision: ____ Ergebnis: ____
- [ ] Doku-Abgleich durchgeführt (Abschnitt 13) — Revision: ____ Ergebnis: ____

## 13. Rollback, Dokumentationsabgleich und Handoff

**Rollback (konkret):** Ohne Schemaänderung: Revert des PR; bereits aktivierte Plugins bleiben über `plugin_runtime_state` aus der vorherigen Version nicht bekannt — vor einem Revert, der Migration 17 betrifft, zuerst alle Plugins über `/plugins disable` deaktivieren. Mit Migration 17: keine automatische Rückmigration; Schreibzugriffe stoppen, Bestand samt WAL sichern, Schema-16-Version mit verifizierter Sicherung isoliert starten; Generationsverzeichnisse bleiben auf der Platte und werden bei erneutem Vorwärtsgehen per Digest verifiziert; verwaiste Verzeichnisse ohne Datenbankzeile werden nicht geladen. Laufende Plugin-Aufrufe beim Rollback: Worker kontrollierter stoppen (Grace-Frist), ungeklärte externe Effekte (falls ein Plugin solche über Gateway-Operationen hatte) werden nicht automatisch zurückgenommen, sondern als offen geführt.

**Dokumentationsabgleich (verpflichtend im ersten Implementierungspaket):**

1. `ARCHITECTURE.md` §12.2.1 um die öffentlichen SDK-Funktionen `read_bundle`/`content_digest`/`describe` ergänzen — PE-14-2.
2. `ARCHITECTURE.md` §12.2.2 Schritt 5 um die konkrete Drain-Frist (`plugins.runtime.drain_seconds`, Default 30 s) und den CAS auf `plugin_runtime_state.cas_revision` ergänzen — PE-14-4.
3. `ARCHITECTURE.md` §12.2.1/§14 um den Ort der Generationsverzeichnisse (`<data_root>/plugin_generations/<slug>/<generation>/`, versiegelt 0444/0555, außerhalb des Watch-Ordners) ergänzen — PE-14-3.
4. `ARCHITECTURE.md` §12.2.2 Schritt 4 um die strukturelle Unabhängigkeitsregel der Freigabe (Eigentümer-Principal mit Operator-Rolle ≠ Ersteller-Agent) ergänzen — PE-14-5.
5. `ARCHITECTURE.md` §12.2.2 (Schritte 3 und 5) um den Verweis auf den generischen persistenten Worker-Kanal aus Phase 13 (`worker/protocol.py`/`worker/isolation.py`, PE-13-8) ergänzen, den der Plugin-Host unverändert wiederverwendet; kein zweiter Kanal.
6. `DESIGN.md` §13 Config-Bereich `plugins` um `watch_dir`, `generations_dir`, `runtime.drain_seconds` ergänzen.
7. `bloodclaw_plugin_sdk/README.md` ist in AP-14.1 bereits Teil der Änderung; „geplante Erweiterungen“ werden ausschließlich aus `ARCHITECTURE.md` §12.2.1 zitiert, nicht aus dem SDK-README.
8. `BUILD_PLAN.md` bleibt in diesem und allen zukünftigen Implementierungs-PRs unverändert und wird ausschließlich als Abnahmequelle zitiert; Fortschritt wird nur in den first_build-Checklisten (Abschnitt 12) und den PR-Nachweisen geführt.

**Handoff (verpflichtender Abschlussbericht gemäß `AGENTS.md` Regel 20):** geänderte Dateien (gegen Abschnitt 5), tatsächlich ausgeführte Befehle mit Ergebnissen, Verhalten an den User-Boundaries (Abschnitt 11), Risiken (laufende Worker bei Wechsel, Digest-Verifikation beim Start), Nebenwirkungen, Rollback-Pfad, offene Punkte und Blocker. Keine Behauptung „fertig“ oder „getestet“ ohne Evidenz.

---

**Bewusste Planungsentscheidungen dieser Phase (mit Doku-Abgleich):**

- **PE-14-1:** Migrationsregister-Hostmodul ist verbindlich `storage/migrations.py` mit `MIGRATIONS: list[str]` (ADD-Owner Phase 2, dort PE-2-1); `storage/worker.py` importiert ausschließlich dieses Register. Ausführung über `apply_migrations` aus Phase 2: jede Version mit `BEGIN IMMEDIATE`, DDL und `schema_version`-Update in einem `executescript`, `COMMIT`; bei Fehler `ROLLBACK`. Genau ein Register — keine `_MIGRATIONS`-, `MIGRATION_x_SQL`- oder sonstigen Alternativablagen, kein Owner-Wechsel zu `worker.py`.
- **PE-14-2:** SDK-Erweiterung ohne Vertragsbruch: `read_bundle`/`content_digest` werden öffentlich, `check`/`create` behalten Signatur und Digest-Algorithmus bit-identisch; `Toolset.describe()` ergänzt den Ready-Abgleich; `api_version = 1` (Text→int64) bleibt der einzige akzeptierte Vertrag.
- **PE-14-3:** Generationsverzeichnisse unter `<data_root>/plugin_generations/<slug>/<generation>/` außerhalb des Watch-Ordners; Versiegelung mit 0444/0555 plus Digest-Prüfung bei jedem Laden und vor jedem Dispatch.
- **PE-14-4:** Drain-Frist für laufende Aufrufe der alten Generation: `plugins.runtime.drain_seconds`, Default 30 s, Bereich 1–3600; danach Worker-Stopp und Verwerfen später Ergebnisse.
- **PE-14-5:** Unabhängige Freigabe strukturell: freigebende Identität = Eigentümer-Principal mit Operator-Rolle und verschieden vom Ersteller-Agent-Principal; Session-Dauerfreigaben und Plugin-Selbstfreigaben sind ausgeschlossen.
