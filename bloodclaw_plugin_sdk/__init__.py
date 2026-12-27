"""Kleine Werkzeugschnittstelle ausschließlich für den isolierten Worker."""

import re
from collections.abc import Callable


class Toolset:
    def __init__(self) -> None:
        self._handlers: dict[str, Callable[[str], int]] = {}

    def register(
        self, name: str
    ) -> Callable[[Callable[[str], int]], Callable[[str], int]]:
        def bind(handler: Callable[[str], int]) -> Callable[[str], int]:
            if (
                name in self._handlers
                or not re.fullmatch(r"[a-z][a-z0-9_]{0,31}", name)
                or "__" in name
            ):
                raise ValueError("invalid_tool_name")
            self._handlers[name] = handler
            return handler

        return bind

    def call(self, name: str, arguments: dict[str, object]) -> int:
        if name not in self._handlers:
            raise ValueError("unknown_tool")
        text = arguments.get("text")
        if (
            set(arguments) != {"text"}
            or not isinstance(text, str)
            or len(text.encode()) > 32768
        ):
            raise ValueError("invalid_input")
        result = self._handlers[name](text)
        if type(result) is not int or not -(2**63) <= result < 2**63:
            raise ValueError("invalid_output")
        return result
