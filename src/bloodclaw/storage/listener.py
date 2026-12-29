"""Dedicated storage-worker listener and version-2 handshake (Slice 1).

Trusted provisioning owns the root-owned runtime parent and the separate
gateway/storage leaves. This module validates that topology, prepares the
worker-private SQLite temp directory, completes migrations before publication,
and publishes one mode-0660 socket without replacing an existing path.

Only the version-2 handshake is exposed. Typed Storage commands, bootstrap
cutover, recovery/claim, and automatic stale-socket removal are later slices.
The process scan is a prerequisite, not a lock proof: production recovery uses
the separately specified dual-lock and requester-bound PID proof. A dedicated
single-purpose UID and the absence of every other process under that UID are
therefore mandatory at startup and before each accepted connection.
"""

from __future__ import annotations

import math
import os
import socket
import stat
import sys
import time
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from bloodclaw.config.loader import (
    PathSecurityError,
    open_directory_with_policy,
    open_private_directory,
    rename_noreplace,
)
from bloodclaw.storage.boundary import (
    DEFAULT_TIMEOUT_SECONDS,
    ClockProvider,
    CredentialProvider,
    HandshakeResult,
    IdentityProvider,
    StorageBoundaryError,
    StorageCleanupError,
    StorageV2GatewayClient,
    StorageV2WorkerBoundary,
)

_RUNTIME_ROOT_MODE = 0o755
_RUNTIME_LEAF_MODE = 0o750
_SOCKET_MODE = 0o660
_PRIVATE_DIRECTORY_MODE = 0o700
_MAX_SOCKET_PATH_BYTES = 107
_MAX_UID = 2_147_483_647


class WorkerStorage(Protocol):
    """The canonical Storage lifecycle used before listener publication."""

    @property
    def is_open(self) -> bool: ...

    def open(self) -> None: ...

    def close(self) -> None: ...

    def schema_version(self) -> int: ...


type ProcessProvider = Callable[[], Iterable[tuple[int, int]]]
type GroupProvider = Callable[[], int]
type StorageFactory = Callable[[Path], WorkerStorage]


def _error(code: str, original: BaseException | None = None) -> StorageBoundaryError:
    prefixed = code if code.startswith("storage:") else f"storage:{code}"
    error = StorageBoundaryError(prefixed)
    if original is not None:
        for note in getattr(original, "__notes__", []):
            error.add_note(note)
    return error


def _translated(exc: BaseException) -> StorageBoundaryError:
    if isinstance(exc, StorageBoundaryError):
        return _error(str(exc), exc)
    return _error("isolation_unavailable", exc)


def _absolute_path(path: Path) -> Path:
    if (
        not isinstance(path, Path)
        or not path.is_absolute()
        or ".." in path.parts
        or "\x00" in str(path)
        or path == Path("/")
    ):
        raise _error("isolation_unavailable")
    return path


def _component(value: str) -> str:
    if (
        not isinstance(value, str)
        or not value
        or value in {".", ".."}
        or Path(value).name != value
        or "/" in value
        or (os.altsep is not None and os.altsep in value)
        or "\x00" in value
    ):
        raise _error("isolation_unavailable")
    return value


def _identity_value(value: int, *, allow_root: bool = False) -> int:
    minimum = 0 if allow_root else 1
    if (
        not isinstance(value, int)
        or isinstance(value, bool)
        or value < minimum
        or value > _MAX_UID
    ):
        raise _error("isolation_unavailable")
    return value


def _same_inode(first: os.stat_result, second: os.stat_result) -> bool:
    return (first.st_dev, first.st_ino) == (second.st_dev, second.st_ino)


def _default_storage_factory(path: Path) -> WorkerStorage:
    from bloodclaw.storage.worker import Storage

    return Storage(path)


_MAX_PROCESS_STATUS_BYTES = 64 * 1024


def _read_process_status(path: Path) -> str:
    """Read one bounded proc-status file without following a replaced path."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        with os.fdopen(fd, "rb") as stream:
            fd = -1
            payload = stream.read(_MAX_PROCESS_STATUS_BYTES + 1)
    finally:
        if fd >= 0:
            os.close(fd)
    if len(payload) > _MAX_PROCESS_STATUS_BYTES:
        raise ValueError("invalid_process_status")
    return payload.decode("utf-8")


def _process_ids(proc_root: Path | None = None) -> list[tuple[int, int]]:
    """Return PID and real/effective UID rows directly from Linux procfs."""
    root = Path("/proc") if proc_root is None else proc_root
    if not root.is_absolute() or ".." in root.parts:
        raise _error("isolation_unavailable")
    rows: list[tuple[int, int]] = []
    try:
        for entry in root.iterdir():
            if not entry.name.isascii() or not entry.name.isdecimal():
                continue
            pid = int(entry.name)
            if pid <= 0:
                raise ValueError("invalid_process_id")
            try:
                text = _read_process_status(entry / "status")
            except (FileNotFoundError, ProcessLookupError):
                continue
            uid_lines = [line for line in text.splitlines() if line.startswith("Uid:")]
            if len(uid_lines) != 1:
                raise ValueError("invalid_process_status")
            fields = uid_lines[0].split()
            if len(fields) != 5 or fields[0] != "Uid:":
                raise ValueError("invalid_process_status")
            raw_uids = fields[1:]
            if any(not value.isascii() or not value.isdecimal() for value in raw_uids):
                raise ValueError("invalid_process_status")
            uids = [int(value) for value in raw_uids]
            if any(uid < 0 or uid > _MAX_UID for uid in uids):
                raise ValueError("invalid_process_status")
            real_uid, effective_uid = uids[:2]
            rows.append((pid, real_uid))
            if effective_uid != real_uid:
                rows.append((pid, effective_uid))
    except (OSError, UnicodeError, TypeError, ValueError):
        raise _error("isolation_unavailable") from None
    rows.sort()
    return rows


@dataclass(frozen=True)
class ListenerSettings:
    """Trusted worker topology; provisioning creates the runtime directories."""

    runtime_root: Path
    data_root: Path
    gateway_uid: int
    storage_uid: int
    ipc_gid: int
    database_name: str = "gateway.sqlite"
    storage_directory: str = "storage"
    socket_name: str = "storage.sock"

    def __post_init__(self) -> None:
        runtime_root = _absolute_path(self.runtime_root)
        data_root = _absolute_path(self.data_root)
        if (
            runtime_root == data_root
            or runtime_root in data_root.parents
            or data_root in runtime_root.parents
        ):
            raise _error("isolation_unavailable")
        _identity_value(self.gateway_uid)
        _identity_value(self.storage_uid)
        _identity_value(self.ipc_gid)
        if self.gateway_uid == self.storage_uid:
            raise _error("isolation_unavailable")
        _component(self.database_name)
        _component(self.storage_directory)
        _component(self.socket_name)
        if len(os.fsencode(str(self.socket_path))) > _MAX_SOCKET_PATH_BYTES:
            raise _error("isolation_unavailable")

    @property
    def storage_leaf(self) -> Path:
        return self.runtime_root / self.storage_directory

    @property
    def socket_path(self) -> Path:
        return self.storage_leaf / self.socket_name

    @property
    def database_path(self) -> Path:
        return self.data_root / self.database_name


@dataclass(frozen=True)
class RuntimePathPolicy:
    """Exact runtime ownership policy; leaf identity always comes from settings."""

    leaf_uid: int
    leaf_gid: int
    ancestor_uids: tuple[int, ...] = (0,)
    root_uid: int = 0
    root_gid: int = 0
    root_mode: int = _RUNTIME_ROOT_MODE
    leaf_mode: int = _RUNTIME_LEAF_MODE


def _selected_path_policy(
    settings: ListenerSettings,
    policy: RuntimePathPolicy | None,
) -> RuntimePathPolicy:
    selected = policy or RuntimePathPolicy(
        leaf_uid=settings.storage_uid,
        leaf_gid=settings.ipc_gid,
    )
    if (
        selected.leaf_uid != settings.storage_uid
        or selected.leaf_gid != settings.ipc_gid
        or selected.leaf_mode != _RUNTIME_LEAF_MODE
        or not selected.ancestor_uids
    ):
        raise _error("isolation_unavailable")
    for value in (
        selected.leaf_uid,
        selected.leaf_gid,
        selected.root_uid,
        selected.root_gid,
        *selected.ancestor_uids,
    ):
        _identity_value(value, allow_root=True)
    for mode in (selected.root_mode, selected.leaf_mode):
        if (
            not isinstance(mode, int)
            or isinstance(mode, bool)
            or mode < 0
            or mode & ~0o7777
            or mode & 0o022
        ):
            raise _error("isolation_unavailable")
    return selected


def _runtime_policy(
    settings: ListenerSettings,
    path_policy: RuntimePathPolicy,
    index: int,
    info: os.stat_result,
) -> None:
    if not stat.S_ISDIR(info.st_mode):
        raise PathSecurityError("unsafe_parent")
    root_index = len(settings.runtime_root.parts[1:]) - 1
    leaf_index = len(settings.storage_leaf.parts[1:]) - 1
    if root_index < 0 or leaf_index != root_index + 1:
        raise PathSecurityError("unsafe_parent")
    mode = stat.S_IMODE(info.st_mode)
    if index == leaf_index:
        expected = (settings.storage_uid, settings.ipc_gid, _RUNTIME_LEAF_MODE)
    elif index == root_index:
        expected = (
            path_policy.root_uid,
            path_policy.root_gid,
            path_policy.root_mode,
        )
    else:
        if info.st_uid not in path_policy.ancestor_uids:
            raise PathSecurityError("unsafe_parent")
        if mode & 0o022 and not (info.st_uid == 0 and info.st_mode & stat.S_ISVTX):
            raise PathSecurityError("unsafe_parent")
        return
    if (info.st_uid, info.st_gid, mode) != expected:
        raise PathSecurityError("unsafe_parent")


def _open_runtime_directory(
    settings: ListenerSettings,
    path_policy: RuntimePathPolicy,
) -> int:
    try:
        return open_directory_with_policy(
            settings.storage_leaf,
            policy=lambda index, info: _runtime_policy(
                settings,
                path_policy,
                index,
                info,
            ),
            create=False,
        )
    except (OSError, ValueError, PathSecurityError):
        raise _error("isolation_unavailable") from None


def _validate_socket_info(settings: ListenerSettings, info: os.stat_result) -> None:
    if (
        not stat.S_ISSOCK(info.st_mode)
        or info.st_uid != settings.storage_uid
        or info.st_gid != settings.ipc_gid
        or stat.S_IMODE(info.st_mode) != _SOCKET_MODE
        or info.st_nlink != 1
    ):
        raise _error("isolation_unavailable")


class StorageListenerWorker:
    """Own migrated Storage and one socket; start before creating worker threads."""

    def __init__(
        self,
        settings: ListenerSettings,
        *,
        path_policy: RuntimePathPolicy | None = None,
        identity: IdentityProvider | None = None,
        real_identity: IdentityProvider | None = None,
        group_identity: GroupProvider | None = None,
        processes: ProcessProvider | None = None,
        credentials: CredentialProvider | None = None,
        clock: ClockProvider | None = None,
        storage_factory: StorageFactory | None = None,
    ) -> None:
        self._settings = settings
        self._path_policy = _selected_path_policy(settings, path_policy)
        self._identity = identity or os.geteuid
        self._real_identity = real_identity or os.getuid
        self._group_identity = group_identity or os.getegid
        self._processes = processes or _process_ids
        self._clock = clock or time.monotonic
        self._storage_factory = storage_factory or _default_storage_factory
        self._boundary = StorageV2WorkerBoundary(
            data_root=settings.data_root,
            gateway_uid=settings.gateway_uid,
            storage_uid=settings.storage_uid,
            identity=identity,
            real_identity=real_identity,
            credentials=credentials,
            clock=clock,
        )
        self._directory_fd: int | None = None
        self._listener: socket.socket | None = None
        self._storage: WorkerStorage | None = None
        self._temp_name: str | None = None
        self._socket_inode: tuple[int, int] | None = None
        self._published = False
        self._prepared = False
        self._old_environment: dict[str, str | None] | None = None

    @property
    def socket_path(self) -> Path:
        return self._settings.socket_path

    @property
    def is_published(self) -> bool:
        return self._published

    def _validate_identity_and_processes(self) -> None:
        settings = self._settings
        try:
            effective = _identity_value(self._identity())
            real = _identity_value(self._real_identity())
            group = _identity_value(self._group_identity())
            rows = list(self._processes())
        except StorageBoundaryError:
            raise
        except Exception:
            raise _error("isolation_unavailable") from None
        if (
            effective != settings.storage_uid
            or real != effective
            or group != settings.ipc_gid
        ):
            raise _error("isolation_unavailable")
        own_pid = os.getpid()
        own_seen = False
        try:
            for pid, uid in rows:
                if (
                    not isinstance(pid, int)
                    or isinstance(pid, bool)
                    or pid <= 0
                    or not isinstance(uid, int)
                    or isinstance(uid, bool)
                    or uid < 0
                ):
                    raise _error("isolation_unavailable")
                if uid == settings.storage_uid:
                    if pid == own_pid and not own_seen:
                        own_seen = True
                    else:
                        raise _error("isolation_unavailable")
        except StorageBoundaryError:
            raise
        except (TypeError, ValueError):
            raise _error("isolation_unavailable") from None
        if not own_seen:
            raise _error("isolation_unavailable")

    def _check_temp_directory(self) -> Path:
        self._boundary.validate_prerequisites()
        temporary = self._settings.data_root / ".tmp"
        fd: int | None = None
        try:
            fd = open_private_directory(temporary, create=True)
            info = os.fstat(fd)
            if (
                not stat.S_ISDIR(info.st_mode)
                or info.st_uid != self._settings.storage_uid
                or stat.S_IMODE(info.st_mode) != _PRIVATE_DIRECTORY_MODE
            ):
                raise _error("isolation_unavailable")
            return temporary
        except StorageBoundaryError:
            raise
        except (OSError, ValueError, PathSecurityError):
            raise _error("isolation_unavailable") from None
        finally:
            active = sys.exc_info()[1]
            if fd is not None:
                try:
                    os.close(fd)
                except OSError as close_error:
                    if active is not None:
                        active.add_note(
                            f"storage_listener_close:{type(close_error).__name__}"
                        )
                    else:
                        raise _error("isolation_unavailable") from None

    def _set_temp_environment(self, temporary: Path) -> None:
        if self._old_environment is None:
            self._old_environment = {
                name: os.environ.get(name) for name in ("SQLITE_TMPDIR", "TMPDIR")
            }
        os.environ["SQLITE_TMPDIR"] = str(temporary)
        os.environ["TMPDIR"] = str(temporary)

    def _restore_temp_environment(self) -> None:
        if self._old_environment is None:
            return
        for name, value in self._old_environment.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        self._old_environment = None

    def _open_runtime_directory(self) -> int:
        return _open_runtime_directory(self._settings, self._path_policy)

    def _revalidate_runtime_directory(self) -> None:
        if self._directory_fd is None:
            raise _error("isolation_unavailable")
        fd = self._open_runtime_directory()
        try:
            if not _same_inode(os.fstat(fd), os.fstat(self._directory_fd)):
                raise _error("isolation_unavailable")
        finally:
            os.close(fd)

    def _validate_socket_info(self, info: os.stat_result) -> None:
        _validate_socket_info(self._settings, info)

    def _publish_socket(self) -> None:
        if self._directory_fd is None or self._listener is not None:
            raise _error("isolation_unavailable")
        directory_fd = self._directory_fd
        final_name = self._settings.socket_name
        temporary_name = f".{uuid.uuid4().hex}.sock"
        temporary_path = self._settings.storage_leaf / temporary_name
        if len(os.fsencode(str(temporary_path))) > _MAX_SOCKET_PATH_BYTES:
            raise _error("isolation_unavailable")
        try:
            os.stat(final_name, dir_fd=directory_fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        except OSError:
            raise _error("isolation_unavailable") from None
        else:
            # Stale and foreign sockets require an operator decision. Never
            # auto-unlink an existing destination during publication.
            raise _error("isolation_unavailable")

        listener: socket.socket | None = None
        try:
            listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self._listener = listener
            self._temp_name = temporary_name
            os.set_inheritable(listener.fileno(), False)
            # Startup is single-threaded. A bind-time umask creates the
            # filesystem socket as 0660 without a followable chmod path.
            previous_umask = os.umask(0o117)
            try:
                listener.bind(str(temporary_path))
            finally:
                os.umask(previous_umask)
            temporary_info = os.stat(
                temporary_name,
                dir_fd=directory_fd,
                follow_symlinks=False,
            )
            self._validate_socket_info(temporary_info)
            self._socket_inode = (temporary_info.st_dev, temporary_info.st_ino)
            listener.listen(8)
            self._revalidate_runtime_directory()
            rename_noreplace(
                directory_fd,
                temporary_name,
                directory_fd,
                final_name,
            )
            self._temp_name = None
            self._published = True
            published_info = os.stat(
                final_name,
                dir_fd=directory_fd,
                follow_symlinks=False,
            )
            self._validate_socket_info(published_info)
            if not _same_inode(temporary_info, published_info):
                raise _error("isolation_unavailable")
            self._revalidate_runtime_directory()
        except StorageBoundaryError:
            raise
        except FileExistsError:
            raise _error("isolation_unavailable") from None
        except (OSError, ValueError, PathSecurityError):
            raise _error("isolation_unavailable") from None

    def prepare(self) -> None:
        """Validate runtime paths and prepare temp before any SQLite import."""
        if self._prepared:
            return
        if (
            self._listener is not None
            or self._storage is not None
            or self._directory_fd is not None
        ):
            raise _error("isolation_unavailable")
        try:
            self._validate_identity_and_processes()
            self._directory_fd = self._open_runtime_directory()
            temporary = self._check_temp_directory()
            self._set_temp_environment(temporary)
            self._prepared = True
        except StorageCleanupError:
            raise
        except BaseException as exc:
            try:
                self.close()
            except BaseException as close_error:
                exc.add_note(f"storage_listener_cleanup:{type(close_error).__name__}")
                raise StorageCleanupError("storage:isolation_unavailable") from exc
            if isinstance(exc, (KeyboardInterrupt, SystemExit)):
                raise
            raise _translated(exc) from None

    def start(self) -> None:
        """Validate, migrate, and only then publish the handshake socket."""
        if self._listener is not None or self._storage is not None:
            raise _error("isolation_unavailable")
        try:
            self.prepare()
            if self._directory_fd is None:
                raise _error("isolation_unavailable")
            # SQLite caches its temp directory at import time. Keep this import
            # after runtime and temp preparation to prevent the r3 failure.
            from bloodclaw.storage.worker import SCHEMA_VERSION

            storage = self._storage_factory(self._settings.database_path)
            self._storage = storage
            storage.open()
            if not storage.is_open or storage.schema_version() != SCHEMA_VERSION:
                raise _error("isolation_unavailable")
            self._publish_socket()
        except StorageCleanupError:
            raise
        except BaseException as exc:
            try:
                self.close()
            except BaseException as close_error:
                exc.add_note(f"storage_listener_cleanup:{type(close_error).__name__}")
                raise StorageCleanupError("storage:isolation_unavailable") from exc
            if isinstance(exc, (KeyboardInterrupt, SystemExit)):
                raise
            raise _translated(exc) from None

    def _deadline(self, timeout: float) -> float:
        try:
            if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
                raise ValueError("invalid_timeout")
            value = float(timeout)
            now = float(self._clock())
            deadline = now + value
        except Exception:
            raise _error("isolation_unavailable") from None
        if not math.isfinite(value) or value <= 0 or not math.isfinite(deadline):
            raise _error("isolation_unavailable")
        return deadline

    def _remaining(self, deadline: float) -> float:
        try:
            remaining = deadline - float(self._clock())
        except Exception:
            raise _error("handshake_failed") from None
        if not math.isfinite(remaining) or remaining <= 0:
            raise _error("handshake_failed")
        return remaining

    def serve_once(
        self,
        *,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> HandshakeResult | None:
        """Return None only for an idle accept; keep every other failure stable."""
        if not self._published or self._listener is None:
            raise _error("isolation_unavailable")
        conn: socket.socket | None = None
        try:
            deadline = self._deadline(timeout)
            self._validate_identity_and_processes()
            temporary = self._check_temp_directory()
            if os.environ.get("SQLITE_TMPDIR") != str(temporary) or os.environ.get(
                "TMPDIR"
            ) != str(temporary):
                raise _error("isolation_unavailable")
            self._revalidate_runtime_directory()
            self._listener.settimeout(self._remaining(deadline))
            try:
                conn, _address = self._listener.accept()
            except TimeoutError:
                return None
            # A rogue same-UID process may start while accept() blocks. Deny it
            # before runtime revalidation, peer processing, or any response.
            self._validate_identity_and_processes()
            self._revalidate_runtime_directory()
            return self._boundary.serve_connected(conn, deadline=deadline)
        except StorageBoundaryError:
            raise
        except OSError:
            raise _error("handshake_failed") from None
        except (TypeError, ValueError):
            raise _error("handshake_failed") from None
        finally:
            active = sys.exc_info()[1]
            if conn is not None:
                try:
                    conn.close()
                except OSError as close_error:
                    if active is not None:
                        active.add_note(
                            f"storage_listener_close:{type(close_error).__name__}"
                        )
                    else:
                        raise _error("handshake_failed") from None

    def close(self) -> None:
        """Unlink only the exact created socket inode and release all resources."""
        first_error: BaseException | None = None
        listener = self._listener
        directory_fd = self._directory_fd
        target_name = self._settings.socket_name if self._published else self._temp_name
        try:
            if listener is not None and directory_fd is not None and target_name:
                try:
                    path_info = os.stat(
                        target_name,
                        dir_fd=directory_fd,
                        follow_symlinks=False,
                    )
                    if (
                        self._socket_inode is None
                        or (
                            path_info.st_dev,
                            path_info.st_ino,
                        )
                        != self._socket_inode
                    ):
                        raise _error("isolation_unavailable")
                    self._validate_socket_info(path_info)
                    os.unlink(target_name, dir_fd=directory_fd)
                except FileNotFoundError:
                    if self._published or self._socket_inode is not None:
                        raise _error("isolation_unavailable") from None
                except BaseException as exc:
                    raise _translated(exc) from None
        except BaseException as exc:
            first_error = exc
        finally:
            self._published = False
            self._prepared = False
            self._temp_name = None
            self._socket_inode = None
            self._listener = None
            self._directory_fd = None
            if listener is not None:
                try:
                    listener.close()
                except BaseException as exc:
                    if first_error is None:
                        first_error = _translated(exc)
                    else:
                        first_error.add_note(
                            f"storage_listener_close:{type(exc).__name__}"
                        )
            if self._storage is not None:
                try:
                    self._storage.close()
                except BaseException as exc:
                    if first_error is None:
                        first_error = _translated(exc)
                    else:
                        first_error.add_note(
                            f"storage_listener_close:{type(exc).__name__}"
                        )
                self._storage = None
            if directory_fd is not None:
                try:
                    os.close(directory_fd)
                except BaseException as exc:
                    if first_error is None:
                        first_error = _translated(exc)
                    else:
                        first_error.add_note(
                            f"storage_listener_close:{type(exc).__name__}"
                        )
            try:
                self._restore_temp_environment()
            except BaseException as exc:
                if first_error is None:
                    first_error = _translated(exc)
                else:
                    first_error.add_note(f"storage_listener_close:{type(exc).__name__}")
        if first_error is not None:
            raise first_error

    def __enter__(self) -> StorageListenerWorker:
        self.start()
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()


def validate_listener_socket_path(
    settings: ListenerSettings,
    *,
    path_policy: RuntimePathPolicy | None = None,
) -> None:
    """Validate the published path independently before a gateway connect."""
    selected_policy = _selected_path_policy(settings, path_policy)
    fd: int | None = None
    try:
        fd = _open_runtime_directory(settings, selected_policy)
        info = os.stat(
            settings.socket_name,
            dir_fd=fd,
            follow_symlinks=False,
        )
        _validate_socket_info(settings, info)
    except StorageBoundaryError:
        raise
    except (OSError, ValueError, PathSecurityError):
        raise _error("isolation_unavailable") from None
    finally:
        active = sys.exc_info()[1]
        if fd is not None:
            try:
                os.close(fd)
            except OSError as close_error:
                if active is not None:
                    active.add_note(
                        f"storage_listener_close:{type(close_error).__name__}"
                    )
                else:
                    raise _error("isolation_unavailable") from None


class StorageListenerGatewayClient:
    """Gateway client that validates the runtime path, then requires v2 peer auth."""

    def __init__(
        self,
        settings: ListenerSettings,
        *,
        path_policy: RuntimePathPolicy | None = None,
        **kwargs: Any,
    ) -> None:
        self._settings = settings
        self._path_policy = path_policy
        self._client = StorageV2GatewayClient(
            socket_path=settings.socket_path,
            gateway_uid=settings.gateway_uid,
            storage_uid=settings.storage_uid,
            **kwargs,
        )

    def connect_and_handshake(self) -> HandshakeResult:
        validate_listener_socket_path(
            self._settings,
            path_policy=self._path_policy,
        )
        return self._client.connect_and_handshake()


__all__ = [
    "ListenerSettings",
    "RuntimePathPolicy",
    "StorageListenerGatewayClient",
    "StorageListenerWorker",
    "WorkerStorage",
    "validate_listener_socket_path",
]
