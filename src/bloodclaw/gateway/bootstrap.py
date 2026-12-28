"""Gateway bootstrap: startup sequence with exclusive ownership.

Start order: configuration, data root, exclusive ownership, migrations,
identity, legacy pause migration, readiness. A second gateway generation on
the same data root is rejected. Unknown safety values block startup. Env
overrides are never written back.
"""

from __future__ import annotations

import hashlib
import os
import sqlite3
import time
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from bloodclaw.config.loader import (
    ConfigError,
    GatewayConfig,
    load_config,
    prepare_config_cleanup,
    write_config_bytes,
)
from bloodclaw.core.turn import PauseHook
from bloodclaw.gateway.identity import PrincipalRegistry
from bloodclaw.storage.worker import PrincipalRef, Storage, StorageError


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
    principal: PrincipalRef | None = None
    error: str | None = None


class GatewayBootstrap:
    """Manages the gateway startup sequence and exclusive data-root ownership."""

    def __init__(self, config_path: Path) -> None:
        self._config_path = config_path
        self._lock_path: Path | None = None
        self._lock_fd: int | None = None
        self._storage: Storage | None = None
        self._config: GatewayConfig | None = None
        self._principal: PrincipalRef | None = None
        self._pause_hooks: list[PauseHook] = []

    @property
    def storage(self) -> Storage | None:
        return self._storage

    @property
    def config(self) -> GatewayConfig | None:
        return self._config

    @property
    def principal(self) -> PrincipalRef | None:
        return self._principal

    def register_pause_hook(self, hook: PauseHook) -> None:
        """Register one post-commit pause hook; duplicates are ignored."""
        if not callable(getattr(hook, "on_pause", None)):
            raise TypeError("invalid_pause_hook")
        if hook not in self._pause_hooks:
            self._pause_hooks.append(hook)

    def start(self, env: dict[str, str] | None = None) -> BootstrapResult:
        """Start with lookup-only identity resolution; never mint an owner."""
        return self._start(env, create_owner=False)

    def initialize(self, env: dict[str, str] | None = None) -> BootstrapResult:
        """Explicitly initialize the first local owner, then start."""
        return self._start(env, create_owner=True)

    def _start(
        self, env: dict[str, str] | None, *, create_owner: bool
    ) -> BootstrapResult:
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
        registry = PrincipalRegistry(storage)
        try:
            if create_owner:
                principal = registry.initialize_local_owner(
                    uid=os.getuid(), created_at=int(time.time())
                )
            else:
                principal = registry.resolve_local_owner(uid=os.getuid())
        except StorageError as exc:
            return self._startup_failure(storage, config, f"identity:{exc}")
        except sqlite3.Error as exc:
            return self._startup_failure(
                storage, config, f"identity:{type(exc).__name__}"
            )
        self._principal = principal
        try:
            self._migrate_legacy_pause(config)
        except StorageError as exc:
            return self._startup_failure(storage, config, f"storage:{exc}")
        except ConfigError as exc:
            return self._startup_failure(storage, config, f"config:{exc}")
        except OSError as exc:
            return self._startup_failure(
                storage, config, f"config:{type(exc).__name__}"
            )
        except sqlite3.Error as exc:
            return self._startup_failure(
                storage, config, f"storage:{type(exc).__name__}"
            )

        try:
            paused = storage.is_paused()
        except StorageError as exc:
            return self._startup_failure(storage, config, f"storage:{exc}")
        except sqlite3.Error as exc:
            return self._startup_failure(
                storage, config, f"storage:{type(exc).__name__}"
            )
        readiness = Readiness.PAUSED if paused else Readiness.READY
        return BootstrapResult(
            readiness=readiness,
            config=config,
            storage=storage,
            principal=principal,
        )

    def _migrate_legacy_pause(self, config: GatewayConfig) -> None:
        """Normalize every cleanup validation failure to one stable code."""
        try:
            self._migrate_legacy_pause_file(config)
        except ConfigError as exc:
            raise StorageError("legacy_pause_conflict") from exc

    def _migrate_legacy_pause_file(self, config: GatewayConfig) -> None:
        """Migrate legacy pause once, resuming file cleanup by digest."""
        storage, principal = self._require_started()
        marker, original, cleaned = storage.legacy_pause_migration_state(principal)
        if marker == "1":
            if config.paused_legacy is not None:
                raise StorageError("legacy_pause_conflict")
            return
        if marker == "0":
            if config.paused_legacy is None:
                storage.begin_legacy_pause_migration(principal, False, None, None)
                return
            original_bytes, cleaned_bytes, disk_config = prepare_config_cleanup(
                self._config_path
            )
            legacy_paused = disk_config.paused_legacy
            if legacy_paused is None:
                raise StorageError("legacy_pause_conflict")
            original = hashlib.sha256(original_bytes).hexdigest()
            cleaned = hashlib.sha256(cleaned_bytes).hexdigest()
            storage.begin_legacy_pause_migration(
                principal, legacy_paused, original, cleaned
            )
            self._finish_legacy_cleanup(original, cleaned)
            return

        if original is None or cleaned is None:
            raise StorageError("legacy_pause_conflict")
        current_digest = hashlib.sha256(self._config_path.read_bytes()).hexdigest()
        if current_digest == cleaned:
            storage.complete_legacy_pause_migration(principal)
            return
        if current_digest != original:
            raise StorageError("legacy_pause_conflict")
        self._finish_legacy_cleanup(original, cleaned)

    def _finish_legacy_cleanup(self, original: str, cleaned: str) -> None:
        """Verify original bytes, replace with cleaned bytes, then finish."""
        storage, principal = self._require_started()
        original_bytes, cleaned_bytes, _ = prepare_config_cleanup(self._config_path)
        if hashlib.sha256(original_bytes).hexdigest() != original:
            raise StorageError("legacy_pause_conflict")
        if hashlib.sha256(cleaned_bytes).hexdigest() != cleaned:
            raise StorageError("legacy_pause_conflict")
        write_config_bytes(
            self._config_path,
            cleaned_bytes,
            expected_sha256=original,
        )
        if hashlib.sha256(self._config_path.read_bytes()).hexdigest() != cleaned:
            raise StorageError("legacy_pause_conflict")
        storage.complete_legacy_pause_migration(principal)

    def _startup_failure(
        self, storage: Storage, config: GatewayConfig, error: str
    ) -> BootstrapResult:
        storage.close()
        self._storage = None
        self._principal = None
        self._release_lock()
        return BootstrapResult(
            readiness=Readiness.FAILED,
            config=config,
            error=error,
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

    def _require_started(self) -> tuple[Storage, PrincipalRef]:
        if self._storage is None or self._principal is None:
            raise BootstrapError("not_started")
        return self._storage, self._principal

    def stop(self) -> None:
        """Controlled shutdown: close storage, release exclusive ownership."""
        if self._storage is not None:
            self._storage.close()
            self._storage = None
        self._principal = None
        self._release_lock()

    def pause(self) -> list[str]:
        """Commit pause/epoch, then return type-only post-commit warnings."""
        storage, principal = self._require_started()
        epoch = storage.set_paused(True, principal)
        warnings: list[str] = []
        for hook in tuple(self._pause_hooks):
            try:
                hook.on_pause(epoch)
            except Exception as exc:  # noqa: BLE001
                warnings.append(f"pause_hook_failed:{type(exc).__name__}")
        return warnings

    def resume(self) -> None:
        """Lift new-work pause without reviving aborted work or epochs."""
        storage, principal = self._require_started()
        storage.set_paused(False, principal)

    def is_paused(self) -> bool:
        storage, _ = self._require_started()
        return storage.is_paused()

    def diagnose(self) -> dict[str, object]:
        """Read-only local diagnostics. No model call."""
        if self._storage is None or self._principal is None:
            return {"readiness": Readiness.FAILED, "error": "not_started"}
        try:
            stats = self._storage.stats(self._principal)
        except StorageError as exc:
            return {
                "readiness": Readiness.FAILED,
                "error": f"storage:{exc}",
            }
        except sqlite3.Error as exc:
            return {
                "readiness": Readiness.FAILED,
                "error": f"storage:{type(exc).__name__}",
            }
        return {
            "readiness": (Readiness.PAUSED if stats["paused"] else Readiness.READY),
            **stats,
        }
