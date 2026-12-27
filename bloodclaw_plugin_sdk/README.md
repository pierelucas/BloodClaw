# BloodClaw Plugin SDK – Vorschau

Das Modul lässt sich im ausgecheckten Repository unter Linux mit Python ab 3.12 ohne zusätzliche Pakete verwenden. Der [Autorenskill](../skills/plugin-author/SKILL.md) erklärt die Entwicklung. Jedes erzeugte Plugin enthält zusätzlich seine eigene Bedienanleitung.

## Ersten Entwurf erstellen

Aus dem Repository-Stamm in einen neuen, privaten Arbeitsordner wechseln. Der Entwurf bleibt dort zur Bearbeitung erhalten.

```bash
export PYTHONPATH="$PWD"
mkdir -m 700 plugin-drafts
cd plugin-drafts
python3 -B -m bloodclaw_plugin_sdk create text-stat
python3 -B -m bloodclaw_plugin_sdk check text-stat
```

Der erste Aufruf erzeugt einen Wortzähler mit dem neuen Namen. Der zweite gibt bei Erfolg einen Inhaltsdigest aus. Bei Fehler endet der Prozess mit einem Exit-Code ungleich null. Ein bestehender Ordner wird nicht überschrieben. Verwende einen eigenen vertrauenswürdigen Arbeitsordner und starte Python nie aus einem fremden Plugin-Ordner.

| Datei | Vertrag der Vorschau |
|---|---|
| [plugin.toml](../examples/plugins/word-count/plugin.toml) | SDK-Version 1, Versionsnummer mit drei Zahlen, leere Liste zusätzlicher Rechte. Der Name beginnt mit einem Kleinbuchstaben, enthält höchstens 63 Zeichen und trennt Segmente durch einzelne Bindestriche. |
| [main.py](../examples/plugins/word-count/main.py) | Synchrone Funktionen mit `@tools.register("name")`. Der Worker übergibt genau ein Textfeld mit maximal 32.768 UTF-8-Bytes und erwartet eine Ganzzahl im vorzeichenbehafteten 64-Bit-Bereich. |
| [tests/test_plugin.py](../examples/plugins/word-count/tests/test_plugin.py) | Vertragsfälle für die Funktion. Tests aus fremden Paketen niemals direkt auf dem Host starten. |
| [skills/word-count/SKILL.md](../examples/plugins/word-count/skills/word-count/SKILL.md) | Ordner und Name folgen dem Plugin. Die Vorschau akzeptiert den gezeigten YAML-Teilumfang mit zwei doppelt zitierten Feldern in fester Reihenfolge und fünf deutschen Abschnittsüberschriften. Werkzeugverweise in Backticks setzen. |

## Prüfumfang

`check` akzeptiert ausschließlich die vier Dateien und prüft Struktur, Größen, Manifest, Skill-Überschriften, Tool-Verweise und syntaktisch erkennbare Registrierungen. Es importiert keine Handler und führt keine Tests aus. Der Digest dient dem Versionsvergleich. Er bestätigt weder Herkunft noch Sicherheit. Die inhaltliche Richtigkeit der Anleitung, tatsächliche Nebenwirkungen und Berechtigungen müssen separat geprüft werden.

Die Worker-Schnittstelle `Toolset.call` ist keine Sandbox. Das SDK enthält weder Plugin-Host noch Zugriff auf das Gateway. Der spätere Lebenszyklus steht in [ARCHITECTURE.md](../ARCHITECTURE.md), Abschnitt 12.2.
