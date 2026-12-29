"""Test-only clock and tool-call observation for deadline_smoke.py."""

from __future__ import annotations

import os
from pathlib import Path

from bloodclaw.tools.runtime_info import RuntimeInfoHandler

_original_call = RuntimeInfoHandler.call


async def _marked_call(self, arguments):
    marker = os.environ.get("BLOODCLAW_TEST_TOOL_MARKER")
    if marker:
        with Path(marker).open("a", encoding="utf-8") as stream:
            stream.write("called\n")
    return await _original_call(self, arguments)


RuntimeInfoHandler.call = _marked_call

if os.environ.get("BLOODCLAW_TEST_DEADLINE_CLOCK") == "1":
    import bloodclaw.eval.replay as replay

    class _DeadlineClock:
        def __init__(self) -> None:
            self._calls = 0

        def now(self) -> float:
            self._calls += 1
            return 100.0 if self._calls >= 3 else 0.0

        def advance(self, seconds: float) -> None:
            return None

    replay._FixedClock = _DeadlineClock
