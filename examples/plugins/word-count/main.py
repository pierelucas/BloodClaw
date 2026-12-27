"""Lokales Beispiel ohne externe Ressourcen."""

from bloodclaw_plugin_sdk import Toolset

tools = Toolset()


@tools.register("count_words")
def count_words(text: str) -> int:
    return len(text.split())
