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
