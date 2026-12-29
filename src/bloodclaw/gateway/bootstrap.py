"""Gateway bootstrap: startup sequence with exclusive ownership.

Start order: configuration, data root, stable exclusive flock and boot
metadata, migrations, identity, boot registration, recovery, legacy pause
migration, readiness. A second gateway generation on the same data root is
rejected without unlinking the stable lock file. Unknown safety values block
startup. Env overrides are never written back.
"""

from __future__ import annotations

import errno
import fcntl
import json
import os
import sqlite3
import stat
import sys
import tempfile
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from bloodclaw.config.loader import (
    ConfigError,
    GatewayConfig,
    PathSecurityError,
    digest_config_file,
    ensure_private_directory,
    load_config,
    open_private_directory,
    open_private_file,
    prepare_config_cleanup,
    write_config_bytes,
)
from bloodclaw.core.turn import PauseHook
from bloodclaw.gateway.identity import PrincipalRegistry
from bloodclaw.storage.worker import (
    SCHEMA_VERSION,
    IdentityError,
    PrincipalRef,
    RecoveryReport,
    Storage,
    StorageError,
)


class BootstrapError(RuntimeError):
    """Startup failed; the gateway must not accept work."""


def _merge_failure(current: str | None, code: str) -> str:
    """Preserve every distinct stable failure code in occurrence order."""
    if current is None:
        return code
    if code in current.split(";"):
        return current
    return f"{current};{code}"


@contextmanager
def _diagnostic_fd(fd: int) -> Iterator[int]:
    """Close one diagnostic fd without masking an active primary failure."""
    try:
        yield fd
    finally:
        active = sys.exc_info()[1]
        try:
            os.close(fd)
        except OSError as exc:
            if active is None:
                raise
            active.add_note(f"diagnostic_fd_close:{type(exc).__name__}")


@contextmanager
def _diagnostic_storage(storage: Storage) -> Iterator[Storage]:
    """Close diagnostic SQLite state while preserving the primary failure."""
    try:
        yield storage
    finally:
        active = sys.exc_info()[1]
        try:
            storage.close()
        except BaseException as exc:
            if active is None:
                raise
            active.add_note(f"diagnostic_storage_close:{type(exc).__name__}")


def _cleanup_diagnostic_tempdir(path: Path, database_name: str) -> None:
    """Remove only known snapshot leaves; never recursively delete unknown data."""
    parent_fd = open_private_directory(path, create=False)
    try:
        names = os.listdir(path)
        allowed = {
            database_name,
            f"{database_name}-wal",
            f"{database_name}-shm",
            f"{database_name}-journal",
        }
        if any(name not in allowed for name in names):
            raise OSError("unexpected_diagnostic_temp_file")
        for name in sorted(names):
            try:
                os.unlink(name, dir_fd=parent_fd)
            except FileNotFoundError:
                pass
    finally:
        active = sys.exc_info()[1]
        try:
            os.close(parent_fd)
        except OSError as exc:
            if active is None:
                raise
            active.add_note(f"diagnostic_parent_close:{type(exc).__name__}")
    os.rmdir(path)


@contextmanager
def _diagnostic_tempdir(database_name: str) -> Iterator[Path]:
    """Create one private snapshot root and clean only its known files once."""
    path = Path(tempfile.mkdtemp(prefix="bloodclaw-diagnose-"))
    try:
        yield path
    finally:
        active = sys.exc_info()[1]
        try:
            _cleanup_diagnostic_tempdir(path, database_name)
        except BaseException as exc:
            if active is None:
                raise
            active.add_note(f"diagnostic_temp_cleanup:{type(exc).__name__}")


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
        self._config_path = config_path.absolute()
        self._lock_path: Path | None = None
        self._lock_fd: int | None = None
        self._storage: Storage | None = None
        self._config: GatewayConfig | None = None
        self._principal: PrincipalRef | None = None
        self._pause_hooks: list[PauseHook] = []
        self._boot_id: str | None = None
        self._boot_registered = False
        self._lock_acquired = False
        self._stale_lock_recovered = False
        self._last_recovery: RecoveryReport | None = None

    @property
    def storage(self) -> Storage | None:
        return self._storage

    @property
    def config(self) -> GatewayConfig | None:
        return self._config

    @property
    def principal(self) -> PrincipalRef | None:
        return self._principal

    @property
    def boot_id(self) -> str | None:
        return self._boot_id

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

    def _validate_lock_fd(self, fd: int, path: Path) -> None:
        """Require one stable, private regular lock file at the same inode."""
        info = os.fstat(fd)
        path_info = os.stat(path, follow_symlinks=False)
        if info.st_uid != os.geteuid() or path_info.st_uid != os.geteuid():
            raise BootstrapError("identity:scope_denied")
        if (
            not stat.S_ISREG(info.st_mode)
            or not stat.S_ISREG(path_info.st_mode)
            or info.st_dev != path_info.st_dev
            or info.st_ino != path_info.st_ino
            or info.st_nlink != 1
            or stat.S_IMODE(info.st_mode) != 0o600
        ):
            raise BootstrapError("lock:unsafe_file")

    def _check_existing_lock_metadata(self, fd: int) -> bool:
        """Reject ambiguous files and legacy live PIDs; return stale recovery."""
        os.lseek(fd, 0, os.SEEK_SET)
        content = bytearray()
        while len(content) <= 4096:
            chunk = os.read(fd, 4097 - len(content))
            if not chunk:
                break
            content.extend(chunk)
        if not content or len(content) > 4096:
            raise BootstrapError("lock:metadata_conflict")
        try:
            text = content.decode("utf-8").strip()
        except UnicodeDecodeError:
            raise BootstrapError("lock:metadata_conflict") from None
        if not text.startswith("{"):
            if not text.isascii() or not text.isdigit() or len(text) > 20:
                raise BootstrapError("lock:metadata_conflict")
            pid = int(text)
            if pid <= 0 or pid > 2_147_483_647:
                raise BootstrapError("lock:metadata_conflict")
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return True
            except PermissionError:
                raise BootstrapError("already_running") from None
            except OverflowError:
                raise BootstrapError("lock:metadata_conflict") from None
            raise BootstrapError("already_running") from None
        try:
            metadata = json.loads(text)
        except json.JSONDecodeError:
            raise BootstrapError("lock:metadata_conflict") from None
        if (
            not isinstance(metadata, dict)
            or set(metadata) != {"boot_id", "pid", "started_at"}
            or not isinstance(metadata["boot_id"], str)
            or not metadata["boot_id"].startswith("boot-")
            or metadata["boot_id"].strip() != metadata["boot_id"]
            or len(metadata["boot_id"]) > 128
            or any(ord(character) < 0x20 for character in metadata["boot_id"])
            or type(metadata["pid"]) is not int
            or metadata["pid"] <= 0
            or metadata["pid"] > 2_147_483_647
            or type(metadata["started_at"]) is not int
            or metadata["started_at"] < 0
        ):
            raise BootstrapError("lock:metadata_conflict")
        return False

    def _try_acquire_lock(self, data_root: Path) -> None:
        """Open and flock the stable lock path without following symlinks."""
        lock_path = data_root / "gateway.lock"
        fd: int | None = None
        try:
            flags = os.O_RDWR | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
            try:
                fd = os.open(lock_path, flags | os.O_CREAT | os.O_EXCL, 0o600)
                created = True
            except FileExistsError:
                fd = os.open(lock_path, flags, 0o600)
                created = False
            os.set_inheritable(fd, False)
            self._validate_lock_fd(fd, lock_path)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                if exc.errno in {errno.EACCES, errno.EAGAIN}:
                    raise BootstrapError("already_running") from None
                raise
            self._validate_lock_fd(fd, lock_path)
            if not created:
                self._stale_lock_recovered = self._check_existing_lock_metadata(fd)
        except (OSError, BootstrapError) as exc:
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    raise BootstrapError("lock_close") from None
            if isinstance(exc, BootstrapError):
                raise
            if exc.errno == errno.EACCES:
                raise BootstrapError("identity:scope_denied") from None
            if exc.errno == errno.EAGAIN:
                raise BootstrapError("already_running") from None
            if exc.errno == errno.ELOOP:
                raise BootstrapError("lock:unsafe_file") from None
            raise BootstrapError(f"lock:{type(exc).__name__}") from None
        if fd is None:
            raise BootstrapError("lock:unsafe_file")
        self._lock_path = lock_path
        self._lock_fd = fd
        self._lock_acquired = True

    def _lock_is_held(self) -> bool:
        """Revalidate both the inode and the exclusive flock without unlocking."""
        fd, path = self._lock_fd, self._lock_path
        if not self._lock_acquired or fd is None or path is None:
            return False
        try:
            self._validate_lock_fd(fd, path)
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (OSError, BootstrapError):
            return False
        return True

    def _write_lock_metadata(self, boot_id: str, started_at: int) -> None:
        """Publish redacted boot metadata only while holding the exclusive lock."""
        fd, path = self._lock_fd, self._lock_path
        if fd is None or path is None or not self._lock_is_held():
            raise BootstrapError("already_running")
        payload = (
            json.dumps(
                {"boot_id": boot_id, "pid": os.getpid(), "started_at": started_at},
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
            + b"\n"
        )
        try:
            self._validate_lock_fd(fd, path)
            os.ftruncate(fd, 0)
            os.lseek(fd, 0, os.SEEK_SET)
            remaining = memoryview(payload)
            while remaining:
                written = os.write(fd, remaining)
                if written <= 0:
                    raise OSError("short lock metadata write")
                remaining = remaining[written:]
            os.fsync(fd)
        except BootstrapError:
            raise
        except OSError:
            raise BootstrapError("lock_write") from None

    def _start(
        self, env: dict[str, str] | None, *, create_owner: bool
    ) -> BootstrapResult:
        """Run the full startup sequence. Fail closed on any error."""
        boot_id = f"boot-{uuid.uuid4()}"
        self._boot_id = boot_id
        self._stale_lock_recovered = False
        self._last_recovery = None
        try:
            config = load_config(self._config_path, env)
        except ConfigError as exc:
            self._boot_id = None
            return BootstrapResult(readiness=Readiness.FAILED, error=str(exc))
        self._config = config

        data_root = config.storage.data_root.absolute()
        try:
            ensure_private_directory(data_root, create=True)
        except PathSecurityError as exc:
            self._boot_id = None
            return BootstrapResult(
                readiness=Readiness.FAILED,
                config=config,
                error=f"data_root:{exc}",
            )

        started_at = int(time.time())
        try:
            self._try_acquire_lock(data_root)
            self._write_lock_metadata(boot_id, started_at)
        except BootstrapError as exc:
            failure = str(exc)
            try:
                self._release_lock()
            except OSError as close_exc:
                failure = _merge_failure(failure, f"lock:{type(close_exc).__name__}")
            self._boot_id = None
            return BootstrapResult(
                readiness=Readiness.FAILED,
                config=config,
                error=failure,
            )

        db_path = data_root / config.storage.database_name
        storage = Storage(db_path)
        try:
            storage.open()
        except StorageError as exc:
            return self._startup_failure(storage, config, f"storage:{exc}")
        except Exception as exc:
            return self._startup_failure(
                storage, config, f"storage:{type(exc).__name__}"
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
            storage.register_boot(boot_id, os.getpid(), started_at)
            self._boot_registered = True
            report = storage.recover_incomplete(
                boot_id,
                int(time.time()),
                lock_held=self._lock_is_held,
            )
            self._last_recovery = report
            if report.pending:
                return self._startup_failure(
                    storage, config, "storage:recovery_required"
                )
        except StorageError as exc:
            return self._startup_failure(storage, config, f"storage:{exc}")
        except sqlite3.Error as exc:
            return self._startup_failure(
                storage, config, f"storage:{type(exc).__name__}"
            )
        except BootstrapError as exc:
            return self._startup_failure(storage, config, str(exc))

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
            cleanup = prepare_config_cleanup(self._config_path)
            legacy_paused = cleanup.config.paused_legacy
            if legacy_paused is None:
                raise StorageError("legacy_pause_conflict")
            storage.begin_legacy_pause_migration(
                principal,
                legacy_paused,
                cleanup.original_sha256,
                cleanup.cleaned_sha256,
            )
            self._finish_legacy_cleanup(
                cleanup.original_sha256,
                cleanup.cleaned_sha256,
            )
            return

        if original is None or cleaned is None:
            raise StorageError("legacy_pause_conflict")
        current_digest = digest_config_file(self._config_path)
        if current_digest == cleaned:
            storage.complete_legacy_pause_migration(principal)
            return
        if current_digest != original:
            raise StorageError("legacy_pause_conflict")
        self._finish_legacy_cleanup(original, cleaned)

    def _finish_legacy_cleanup(self, original: str, cleaned: str) -> None:
        """Verify original bytes, replace with cleaned bytes, then finish."""
        storage, principal = self._require_started()
        cleanup = prepare_config_cleanup(self._config_path)
        if cleanup.original_sha256 != original:
            raise StorageError("legacy_pause_conflict")
        if cleanup.cleaned_sha256 != cleaned:
            raise StorageError("legacy_pause_conflict")
        write_config_bytes(
            self._config_path,
            cleanup.cleaned,
            expected_sha256=original,
        )
        if digest_config_file(self._config_path) != cleaned:
            raise StorageError("legacy_pause_conflict")
        storage.complete_legacy_pause_migration(principal)

    def _startup_failure(
        self, storage: Storage, config: GatewayConfig, error: str
    ) -> BootstrapResult:
        """Close boot, storage, and lock while preserving a stable error."""
        failure = error
        if self._boot_registered and self._boot_id is not None:
            try:
                storage.finish_boot(
                    self._boot_id,
                    int(time.time()),
                    clean_shutdown=True,
                )
            except (StorageError, sqlite3.Error):
                failure = _merge_failure(failure, "stop_failed")
            finally:
                self._boot_registered = False
        try:
            storage.close()
        except sqlite3.Error as exc:
            failure = _merge_failure(failure, f"storage:{type(exc).__name__}")
        self._storage = None
        self._principal = None
        try:
            self._release_lock()
        except OSError as exc:
            failure = _merge_failure(failure, f"lock:{type(exc).__name__}")
        self._boot_id = None
        return BootstrapResult(
            readiness=Readiness.FAILED,
            config=config,
            error=failure,
        )

    def _release_lock(self) -> None:
        """Release only the flock FD; the stable lock file is never unlinked."""
        fd = self._lock_fd
        self._lock_fd = None
        self._lock_path = None
        self._lock_acquired = False
        if fd is not None:
            os.close(fd)

    def _require_started(self) -> tuple[Storage, PrincipalRef]:
        if self._storage is None or self._principal is None:
            raise BootstrapError("not_started")
        return self._storage, self._principal

    def stop(self) -> None:
        """Finish the boot before closing storage and releasing the flock."""
        failure: str | None = None
        storage = self._storage
        if storage is not None:
            if self._boot_registered and self._boot_id is not None:
                try:
                    storage.finish_boot(
                        self._boot_id,
                        int(time.time()),
                        clean_shutdown=True,
                    )
                except (StorageError, sqlite3.Error):
                    failure = _merge_failure(failure, "stop_failed")
                finally:
                    self._boot_registered = False
            try:
                storage.close()
            except sqlite3.Error:
                failure = _merge_failure(failure, "stop_failed")
        self._storage = None
        self._principal = None
        try:
            self._release_lock()
        except OSError:
            failure = _merge_failure(failure, "lock_close")
        self._boot_id = None
        if failure is not None:
            active = sys.exc_info()[1]
            if active is not None:
                active.add_note(f"bootstrap_stop:{failure}")
                return
            raise BootstrapError(failure) from None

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

    def claim_legacy_sessions(self) -> int:
        """Re-verify local owner and held flock before the NULL-only claim."""
        storage, started = self._require_started()
        if not self._lock_is_held():
            raise BootstrapError("already_running")
        try:
            current = PrincipalRegistry(storage).resolve_local_owner(uid=os.getuid())
        except IdentityError:
            raise IdentityError("scope_denied") from None
        if current != started or current.role != "owner" or current.channel != "cli":
            raise IdentityError("scope_denied")
        if not self._lock_is_held():
            raise BootstrapError("already_running")
        return storage.claim_legacy_sessions(
            current,
            claimed_at=int(time.time()),
            lock_held=self._lock_is_held,
        )

    def is_paused(self) -> bool:
        storage, _ = self._require_started()
        return storage.is_paused()

    @staticmethod
    def _diagnostic_failure(status: str, error: str) -> dict[str, object]:
        return {
            "readiness": Readiness.FAILED,
            "status": status,
            "error": error,
        }

    def _diagnostic_lock_metadata(self, fd: int) -> tuple[dict[str, Any], bool]:
        """Validate current JSON lock metadata and report PID liveness only."""
        self._check_existing_lock_metadata(fd)
        os.lseek(fd, 0, os.SEEK_SET)
        content = bytearray()
        while len(content) <= 4096:
            chunk = os.read(fd, 4097 - len(content))
            if not chunk:
                break
            content.extend(chunk)
        if len(content) > 4096:
            raise BootstrapError("lock:metadata_conflict")
        text = content.decode("utf-8").strip()
        if not text.startswith("{"):
            raise BootstrapError("lock:metadata_conflict")
        metadata: dict[str, Any] = json.loads(text)
        pid = metadata["pid"]
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return metadata, False
        except PermissionError:
            raise IdentityError("scope_denied") from None
        return metadata, True

    def diagnose_readonly(self, env: dict[str, str] | None = None) -> dict[str, object]:
        """Diagnose a private snapshot without starting or migrating the original."""
        try:
            config = load_config(self._config_path, env)
            data_root = config.storage.data_root.absolute()
            database_name = config.storage.database_name
            try:
                parent_fd = open_private_directory(data_root, create=False)
            except PathSecurityError as exc:
                if str(exc) == "missing":
                    return self._diagnostic_failure(
                        "uninitialized", "identity:uninitialized"
                    )
                raise
            with _diagnostic_fd(parent_fd):
                try:
                    database_info = os.stat(
                        database_name,
                        dir_fd=parent_fd,
                        follow_symlinks=False,
                    )
                except FileNotFoundError:
                    return self._diagnostic_failure(
                        "uninitialized", "identity:uninitialized"
                    )
                if not stat.S_ISREG(database_info.st_mode):
                    raise StorageError("unsafe_file")
                lock_fd = open_private_file(
                    parent_fd, "gateway.lock", write=False, create=False
                )
                with _diagnostic_fd(lock_fd):
                    online = False
                    try:
                        fcntl.flock(lock_fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
                    except OSError as exc:
                        if exc.errno not in {errno.EACCES, errno.EAGAIN}:
                            raise
                        online = True
                    metadata, pid_alive = self._diagnostic_lock_metadata(lock_fd)
                    if online and not pid_alive:
                        raise BootstrapError("incomplete_snapshot")
                    snapshot = "online" if online else "offline"
                    lock_report = {
                        "present": True,
                        "boot_id": metadata["boot_id"],
                        "pid": metadata["pid"],
                        "pid_alive": pid_alive,
                        "mode": snapshot,
                    }
                    online_principal: PrincipalRef | None = None
                    with _diagnostic_tempdir(database_name) as temporary_root:
                        if online:
                            online_principal = Storage.backup_online_snapshot(
                                data_root,
                                database_name,
                                parent_fd,
                                temporary_root,
                                uid=os.getuid(),
                            )
                        else:
                            Storage.copy_offline_snapshot(
                                data_root,
                                database_name,
                                parent_fd,
                                temporary_root,
                            )
                        diagnostic_path = temporary_root / database_name
                        with _diagnostic_storage(
                            Storage(diagnostic_path)
                        ) as diagnostic:
                            diagnostic.open_readonly()
                            schema_version = diagnostic.schema_version()
                            if schema_version < SCHEMA_VERSION:
                                return self._diagnostic_failure(
                                    "migration_pending",
                                    "storage:migration_pending",
                                )
                            if schema_version > SCHEMA_VERSION:
                                return self._diagnostic_failure(
                                    "corrupt", "storage:schema_version_conflict"
                                )
                            transition = diagnostic.diagnostic_transition_status()
                            if transition == "transition_pending":
                                return self._diagnostic_failure(
                                    "transition_pending",
                                    "storage:transition_pending",
                                )
                            if transition != "complete":
                                return self._diagnostic_failure(
                                    "corrupt", "storage:corrupt"
                                )
                            principal = PrincipalRegistry(
                                diagnostic
                            ).resolve_local_owner(uid=os.getuid())
                            if (
                                online_principal is not None
                                and principal != online_principal
                            ):
                                raise IdentityError("scope_denied")
                            stats = diagnostic.stats(principal)
                            last_boot = diagnostic.last_boot()
                            recovery_pending = diagnostic.recovery_pending()
                            diagnostic.revalidate_readonly()
                            return {
                                "readiness": (
                                    Readiness.PAUSED
                                    if stats["paused"]
                                    else Readiness.READY
                                ),
                                "status": "ok",
                                **stats,
                                "last_boot": (
                                    None if last_boot is None else asdict(last_boot)
                                ),
                                "recovery_pending": recovery_pending,
                                "lock": lock_report,
                                "snapshot": snapshot,
                            }
        except ConfigError as exc:
            return self._diagnostic_failure("config_error", str(exc))
        except IdentityError as exc:
            status = "uninitialized" if str(exc) == "uninitialized" else "denied"
            return self._diagnostic_failure(status, f"identity:{exc}")
        except PathSecurityError as exc:
            return self._diagnostic_failure("incomplete", f"storage:{exc}")
        except StorageError as exc:
            incomplete = {
                "unsafe_file",
                "unsafe_parent",
                "snapshot_changed",
                "missing",
                "not_open",
                "already_open",
                "read_only",
            }
            status = "incomplete" if str(exc) in incomplete else "corrupt"
            return self._diagnostic_failure(status, f"storage:{exc}")
        except BootstrapError as exc:
            status = "corrupt" if str(exc) == "lock:metadata_conflict" else "incomplete"
            return self._diagnostic_failure(status, str(exc))
        except sqlite3.Error as exc:
            return self._diagnostic_failure("corrupt", f"storage:{type(exc).__name__}")
        except OSError as exc:
            return self._diagnostic_failure(
                "incomplete", f"storage:{type(exc).__name__}"
            )

    def diagnose(self) -> dict[str, object]:
        """Read-only local diagnostics. No model call."""
        if self._storage is None or self._principal is None:
            return {"readiness": Readiness.FAILED, "error": "not_started"}
        try:
            stats = self._storage.stats(self._principal)
            last_boot = self._storage.last_boot()
            recovery_pending = self._storage.recovery_pending()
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
            "boot_id": self._boot_id,
            "stale_lock_recovered": self._stale_lock_recovered,
            "recovery_pending": recovery_pending,
            "last_boot": None if last_boot is None else asdict(last_boot),
            "recovery": (
                None if self._last_recovery is None else asdict(self._last_recovery)
            ),
        }
