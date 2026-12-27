"""First real tool handler: local runtime information only.

Reads exclusively in-process runtime information (Python version, platform,
implementation). No file, network, or shell access. All other capabilities
remain locked until their own etappe wires them through the dispatcher.
"""

from __future__ import annotations

import platform
import sys
from dataclasses import dataclass


@dataclass(frozen=True)
class RuntimeInfo:
    """Local runtime information exposed by the handler."""

    python_version: str
    python_implementation: str
    platform: str
    machine: str

    def as_dict(self) -> dict[str, str]:
        return {
            "python_version": self.python_version,
            "python_implementation": self.python_implementation,
            "platform": self.platform,
            "machine": self.machine,
        }


class RuntimeInfoHandler:
    """Returns local runtime information. No I/O beyond process state."""

    name = "runtime_info"
    description = "Liefert lokale Laufzeitinformationen (Python-Version, Plattform)."

    async def call(self, arguments: dict[str, object]) -> dict[str, str]:
        if arguments:
            raise ValueError("invalid_input")
        info = RuntimeInfo(
            python_version=platform.python_version(),
            python_implementation=platform.python_implementation(),
            platform=sys.platform,
            machine=platform.machine(),
        )
        return info.as_dict()

    def definition(self) -> dict[str, object]:
        return {
            "name": self.name,
            "description": self.description,
            "parameters": {"type": "object", "properties": {}},
        }
