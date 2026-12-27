"""Gateway bootstrap: startup sequence with exclusive ownership.

Start order: configuration, data root, exclusive ownership, migrations,
recovery, readiness. A second gateway generation on the same data root is
rejected. Unknown safety values block startup. Env overrides are never
written back.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from bloodclaw.config.loader import ConfigError, GatewayConfig, load_config
from bloodclaw.storage.worker import Storage, StorageError


class BootstrapError(RuntimeError):
    """Startup failed; the gateway must not accept work."""


class Readiness(StrEnum):
    STARTING = "starting"
    READY = "ready"
    PAUSED = "paused"
    FAILED = "failed"


@dataclass(frozen=True)
class BootstrapResult:
    """Outcome of a bootstrap attempt."""

    readiness: Readiness
    config: GatewayConfig | None = None
    storage: Storage | None = None
    error: str | None = None


class GatewayBootstrap:
    """Manages the gateway startup sequence and exclusive data-root ownership."""

    def __init__(self, config_path: Path) -> None:
        self._config_path = config_path
        self._lock_path: Path | None = None
        self._lock_fd: int | None = None
        self._storage: Storage | None = None
        self._config: GatewayConfig | None = None

    @property
    def storage(self) -> Storage | None:
        return self._storage

    @property
    def config(self) -> GatewayConfig | None:
        return self._config

    def start(self, env: dict[str, str] | None = None) -> BootstrapResult:
        """Run the full startup sequence. Fail closed on any error."""
        try:
            config = load_config(self._config_path, env)
        except ConfigError as exc:
            return BootstrapResult(readiness=Readiness.FAILED, error=str(exc))
        self._config = config

        data_root = config.storage.data_root
        try:
            data_root.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            return BootstrapResult(
                readiness=Readiness.FAILED,
                config=config,
                error=f"data_root:{exc}",
            )

        # Exclusive ownership: exactly one writing gateway generation per data root.
        lock_path = data_root / "gateway.lock"
        try:
            lock_fd = os.open(
                str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600
            )
        except FileExistsError:
            return BootstrapResult(
                readiness=Readiness.FAILED,
                config=config,
                error="already_running",
            )
        except OSError as exc:
            return BootstrapResult(
                readiness=Readiness.FAILED,
                config=config,
                error=f"lock:{exc}",
            )
        self._lock_path = lock_path
        self._lock_fd = lock_fd
        try:
            os.write(lock_fd, str(os.getpid()).encode())
        except OSError:
            self._release_lock()
            return BootstrapResult(
                readiness=Readiness.FAILED,
                config=config,
                error="lock_write",
            )

        # Open storage and run migrations.
        db_path = data_root / config.storage.database_name
        storage = Storage(db_path)
        try:
            storage.open()
        except StorageError as exc:
            self._release_lock()
            return BootstrapResult(
                readiness=Readiness.FAILED,
                config=config,
                error=f"storage:{exc}",
            )
        except Exception as exc:
            self._release_lock()
            return BootstrapResult(
                readiness=Readiness.FAILED,
                config=config,
                error=f"storage:{type(exc).__name__}",
            )
        self._storage = storage

        readiness = Readiness.PAUSED if storage.is_paused() else Readiness.READY
        return BootstrapResult(
            readiness=readiness,
            config=config,
            storage=storage,
        )

    def _release_lock(self) -> None:
        if self._lock_fd is not None:
            try:
                os.close(self._lock_fd)
            except OSError:
                pass
            self._lock_fd = None
        if self._lock_path is not None:
            try:
                self._lock_path.unlink()
            except OSError:
                pass
            self._lock_path = None

    def stop(self) -> None:
        """Controlled shutdown: close storage, release exclusive ownership."""
        if self._storage is not None:
            self._storage.close()
            self._storage = None
        self._release_lock()

    def pause(self) -> None:
        """Persist global pause. Survives restarts."""
        if self._storage is None:
            raise BootstrapError("not_started")
        self._storage.set_paused(True)

    def resume(self) -> None:
        """Lift global pause."""
        if self._storage is None:
            raise BootstrapError("not_started")
        self._storage.set_paused(False)

    def is_paused(self) -> bool:
        if self._storage is None:
            raise BootstrapError("not_started")
        return self._storage.is_paused()

    def diagnose(self) -> dict[str, object]:
        """Read-only local diagnostics. No model call."""
        if self._storage is None:
            return {"readiness": Readiness.FAILED, "error": "not_started"}
        stats = self._storage.stats()
        return {
            "readiness": (Readiness.PAUSED if stats["paused"] else Readiness.READY),
            **stats,
        }
