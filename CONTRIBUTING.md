# An BloodClaw mitarbeiten

Vor Änderungen [AGENTS.md](AGENTS.md) lesen. Nach der Ersteinrichtung ist `main` der Integrationsbranch. Änderungen gehen per Pull Request nach `main`. Kein direkter Push, kein eigenmächtiger Merge.

## Branch-Namen

Pro Aufgabe einen Branch nach dem Muster `typ/kurze-beschreibung` verwenden. Englische Kleinbuchstaben, Ziffern und einzelne Bindestriche sind erlaubt. Genau ein Schrägstrich trennt Typ und Beschreibung. Die CI liest die gültigen Präfixe aus dieser Tabelle.

| Präfix | Zweck | Beispiel |
|---|---|---|
| `feat/` | Funktion | `feat/idle-review` |
| `fix/` | Fehlerbehebung | `fix/job-recovery` |
| `security/` | Sicherheitskorrektur | `security/isolate-workers` |
| `docs/` | Dokumentation | `docs/kiri-setup` |
| `chore/` | Wartung | `chore/clean-assets` |
| `refactor/` | Umbau ohne Verhaltensänderung | `refactor/tool-dispatch` |
| `perf/` | Leistung | `perf/fts5-search` |
| `test/` | Tests und Fixtures | `test/approval-timeout` |
| `ci/` | GitHub Actions | `ci/check-links` |
| `build/` | Paketierung und Build | `build/python-wheel` |

Vorbild sind die [Beitragsregeln von 0x1337Claw](https://github.com/pierelucas/0x1337Claw/blob/master/CONTRIBUTING.md). BloodClaw ist eigenständig und übernimmt keinen Fork-Synchronisationsprozess.

## Worktrees

Vor Beginn Branch, Worktrees, Remotes, Index und lokale Änderungen prüfen. Jede parallele Sitzung erhält einen eigenen Worktree außerhalb des Projektordners. Beispiel für eine neue Aufgabe aus dem Hauptverzeichnis des Klons

```bash
git status --short --branch
git worktree list
git remote -v
git fetch --prune origin
git worktree add -b feat/idle-review ../BloodClaw-feat-idle-review origin/main
cd ../BloodClaw-feat-idle-review
```

Fremde Änderungen und Staging erhalten. Bestehende Branches nur mit Zustimmung umbenennen. Keine fremden Änderungen stashen, zurücksetzen oder veröffentlichen. Vor dem Commit konkrete Pfade stagen und mit `git diff --cached` prüfen. Vor dem Push den vollständigen Branch prüfen

```bash
git branch --show-current
git status --short --branch
git diff --check origin/main...HEAD
git diff origin/main...HEAD
git push -u origin HEAD
```

Im PR Verhalten, Tests, Risiken und Rollback dokumentieren. Nach dem Merge nur den eigenen sauberen Worktree aus dem Hauptverzeichnis mit `git worktree remove ../BloodClaw-feat-idle-review` entfernen. Kein `--force`.

## Automatische Prüfungen

Bei Push, Pull Request und manuellem Start laufen die folgenden Prüfungen mit Leserechten.

- **Repository** prüft Dokumentationsziele und Branch-Namen.
- **Lint** prüft Python mit Ruff und Workflows mit actionlint.
- **Testing** testet die Branch-Regeln. Ab `pyproject.toml` sind Lockfile, Typprüfung, Offline-Tests und Eval-Replay erforderlich. Live-Tests bleiben ausgeschlossen.
- **Security** prüft Python mit den Sicherheitsregeln von Ruff und bei vorhandenem `uv.lock` die exportierten Abhängigkeiten mit pip-audit.
- **Containers** prüft Dockerfiles und Containerfiles mit Hadolint sowie Compose-Dateien mit dem Compose-Parser. Jede Datei wird einzeln ohne Variablenauflösung, Dienststart oder projektübergreifende Konsistenzprüfung validiert, damit auch Override-Dateien möglich sind. Die Anzahl geprüfter Projektdateien steht in der Job-Zusammenfassung. Diese statische Prüfung belegt keine Kiri-Kompatibilität.

Lokale Kurzprüfung mit `python3 .github/scripts/test_checks.py` und `uvx ruff@0.14.10 check . .github/scripts`.
