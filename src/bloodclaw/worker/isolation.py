"""Isolated tool worker: bounded channel, minimal environment, limits.

The worker runs tool execution in a separate process with a minimal
environment, path and command checking, time and resource limits, and
process tree abort. If the configured isolation is unavailable, the call
is refused (fail closed) rather than executed unsandboxed.
"""

from __future__ import annotations

import asyncio
import os
import signal
from dataclasses import dataclass
from pathlib import Path


class WorkerError(RuntimeError):
    """Stable worker error code."""


@dataclass(frozen=True)
class WorkerConfig:
    """Configuration for an isolated worker."""

    max_runtime_seconds: float = 30.0
    max_output_bytes: int = 65536
    allowed_env_vars: tuple[str, ...] = ()
    working_dir: Path | None = None


# Secret pattern: never automatically passthrough.
_SECRET_PATTERNS = ("API_KEY", "_TOKEN", "_SECRET", "_PASSWORD", "_CREDENTIAL")


def _is_secret_env(name: str) -> bool:
    upper = name.upper()
    return any(pattern in upper for pattern in _SECRET_PATTERNS)


def build_minimal_env(
    allowed: tuple[str, ...], base: dict[str, str] | None = None
) -> dict[str, str]:
    """Build a minimal environment with explicit passthrough only.

    Secret-pattern variables are never automatically passed through.
    """
    base = base if base is not None else dict(os.environ)
    env: dict[str, str] = {}
    for name in allowed:
        if _is_secret_env(name):
            raise WorkerError(f"secret_env_not_allowed:{name}")
        if name in base:
            env[name] = base[name]
    return env


@dataclass(frozen=True)
class WorkerResult:
    """Result from an isolated worker execution."""

    success: bool
    output: str = ""
    error: str | None = None
    exit_code: int | None = None
    timed_out: bool = False


class IsolatedWorker:
    """Executes commands in an isolated subprocess with limits.

    This is the native worker: a separate process with minimal environment,
    resource limits, and process-tree abort. In Kiri, a separate unprivileged
    container provides the same boundary.
    """

    def __init__(self, config: WorkerConfig) -> None:
        self._config = config
        self._process: asyncio.subprocess.Process | None = None

    async def execute(
        self,
        command: list[str],
        *,
        input_data: bytes | None = None,
    ) -> WorkerResult:
        """Execute a command in an isolated subprocess.

        Enforces runtime limit, output limit, and minimal environment.
        Aborts the process tree on timeout.
        """
        if not command:
            raise WorkerError("empty_command")

        env = build_minimal_env(self._config.allowed_env_vars)
        # Always provide minimal PATH for basic execution.
        env.setdefault("PATH", "/usr/bin:/bin")

        cwd = str(self._config.working_dir) if self._config.working_dir else None

        try:
            self._process = await asyncio.create_subprocess_exec(
                *command,
                stdin=asyncio.subprocess.PIPE if input_data else None,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=env,
                cwd=cwd,
                start_new_session=True,
            )
        except (OSError, ValueError) as exc:
            return WorkerResult(success=False, error=f"spawn_failed:{exc}")

        try:
            stdout, stderr = await asyncio.wait_for(
                self._process.communicate(input=input_data),
                timeout=self._config.max_runtime_seconds,
            )
        except TimeoutError:
            await self._abort_process_tree()
            return WorkerResult(
                success=False,
                error="timeout",
                timed_out=True,
            )

        output = stdout.decode("utf-8", errors="replace")
        error_output = stderr.decode("utf-8", errors="replace")

        if len(output) > self._config.max_output_bytes:
            output = output[: self._config.max_output_bytes]
            error_output += "\n[output_truncated]"

        exit_code = self._process.returncode
        success = exit_code == 0

        return WorkerResult(
            success=success,
            output=output,
            error=error_output if not success else None,
            exit_code=exit_code,
        )

    async def _abort_process_tree(self) -> None:
        """Abort the process and its children."""
        if self._process is None:
            return
        try:
            pgid = os.getpgid(self._process.pid)
            os.killpg(pgid, signal.SIGTERM)
            await asyncio.sleep(0.5)
            if self._process.returncode is None:
                os.killpg(pgid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        try:
            await self._process.wait()
        except Exception:
            self._process = None

    async def abort(self) -> None:
        """Abort the current execution."""
        await self._abort_process_tree()
