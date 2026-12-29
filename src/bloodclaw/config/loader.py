"""Typed gateway configuration.

The canonical configuration is the single source of truth. It is validated
at load time; unknown keys, invalid values, and safety errors block startup
rather than silently falling back to defaults. Environment overrides apply
only at load time and are never written back to the file. Writes are atomic
(temp file + fsync + replace + directory fsync) and owner-only.
"""

from __future__ import annotations

import ctypes
import errno
import hashlib
import os
import stat
import sys
import tomllib
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class ConfigError(ValueError):
    """Configuration is invalid; startup must be blocked."""


class PathSecurityError(RuntimeError):
    """Stable private-path failure without paths or operating-system text."""


def _config_path_error(exc: PathSecurityError) -> ConfigError:
    error = ConfigError(f"config:{exc}")
    for note in getattr(exc, "__notes__", []):
        error.add_note(note)
    return error


def _config_os_error(exc: BaseException, *, parent: bool) -> ConfigError:
    error = ConfigError(f"config:{_path_failure(exc, parent=parent)}")
    for note in getattr(exc, "__notes__", []):
        error.add_note(note)
    return error


MAX_CONFIG_BYTES = 1_048_576
_PRIVATE_FILE_MODE = 0o600
_PRIVATE_DIRECTORY_MODE = 0o700


def _require_open_flags() -> None:
    if not all(
        hasattr(os, name) for name in ("O_NOFOLLOW", "O_CLOEXEC", "O_DIRECTORY")
    ):
        raise PathSecurityError("unsafe_path")


def _validated_path(path: Path) -> Path:
    if not path.is_absolute() or ".." in path.parts or "\x00" in str(path):
        raise PathSecurityError("unsafe_path")
    return path


def _validated_name(name: str) -> str:
    if (
        not name
        or name in {".", ".."}
        or Path(name).name != name
        or "/" in name
        or (os.altsep is not None and os.altsep in name)
        or "\x00" in name
    ):
        raise PathSecurityError("unsafe_path")
    return name


def _path_failure(exc: BaseException, *, parent: bool) -> PathSecurityError:
    if isinstance(exc, PathSecurityError):
        return exc
    if isinstance(exc, ValueError) and not isinstance(exc, OSError):
        return PathSecurityError("unsafe_path")
    if isinstance(exc, FileExistsError):
        return PathSecurityError("unsafe_file")
    if isinstance(exc, FileNotFoundError):
        return PathSecurityError("missing")
    if isinstance(exc, OSError):
        if exc.errno in {errno.ELOOP, errno.ENOTDIR, errno.EACCES, errno.EPERM}:
            return PathSecurityError("unsafe_parent" if parent else "unsafe_file")
    return PathSecurityError("unreadable")


def _validate_directory_info(info: os.stat_result, *, private: bool) -> None:
    if not stat.S_ISDIR(info.st_mode):
        raise PathSecurityError("unsafe_parent")
    mode = stat.S_IMODE(info.st_mode)
    if private:
        if info.st_uid != os.geteuid() or mode != _PRIVATE_DIRECTORY_MODE:
            raise PathSecurityError("unsafe_parent")
        return
    if info.st_uid not in {0, os.geteuid()}:
        raise PathSecurityError("unsafe_parent")
    if mode & 0o022 and not (info.st_uid == 0 and mode & stat.S_ISVTX):
        raise PathSecurityError("unsafe_parent")


def validate_private_directory(path: Path, fd: int) -> None:
    """Revalidate a pinned private directory and its current path inode."""
    try:
        path = _validated_path(path)
        info = os.fstat(fd)
        _validate_directory_info(info, private=True)
        path_info = os.stat(path, follow_symlinks=False)
        if (info.st_dev, info.st_ino) != (path_info.st_dev, path_info.st_ino):
            raise PathSecurityError("unsafe_parent")
    except (OSError, ValueError, PathSecurityError) as exc:
        raise _path_failure(exc, parent=True) from None


type DirectoryPolicy = Callable[[int, os.stat_result], None]


def open_directory_with_policy(
    path: Path,
    *,
    policy: DirectoryPolicy,
    create: bool = False,
) -> int:
    """Walk one absolute path without links and enforce a caller policy.

    The callback receives the zero-based component index and the opened
    inode's metadata. Missing components are created mode 0700 only when
    ``create`` is true; the policy still has to accept every resulting inode.
    The final path is compared with the pinned dirfd before it is returned.
    """
    if not callable(policy):
        raise PathSecurityError("unsafe_path")
    path = _validated_path(path)
    _require_open_flags()
    parts = path.parts[1:]
    if not parts:
        raise PathSecurityError("unsafe_parent")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        fd = os.open("/", flags)
    except (OSError, ValueError) as exc:
        raise _path_failure(exc, parent=True) from None
    try:
        for index, component in enumerate(parts):
            try:
                next_fd = os.open(component, flags, dir_fd=fd)
            except FileNotFoundError:
                if not create:
                    raise PathSecurityError("missing") from None
                try:
                    os.mkdir(component, _PRIVATE_DIRECTORY_MODE, dir_fd=fd)
                except FileExistsError:
                    pass
                next_fd = os.open(component, flags, dir_fd=fd)
            try:
                policy(index, os.fstat(next_fd))
            except BaseException:
                os.close(next_fd)
                raise
            previous = fd
            fd = next_fd
            os.close(previous)
        info = os.fstat(fd)
        path_info = os.stat(path, follow_symlinks=False)
        if (info.st_dev, info.st_ino) != (path_info.st_dev, path_info.st_ino):
            raise PathSecurityError("unsafe_parent")
        return fd
    except (OSError, ValueError, PathSecurityError) as exc:
        os.close(fd)
        raise _path_failure(exc, parent=True) from None


def open_private_directory(path: Path, *, create: bool) -> int:
    """Walk every component without symlinks and return a private dirfd."""
    path = _validated_path(path)
    parts = path.parts[1:]
    if not parts:
        raise PathSecurityError("unsafe_parent")

    def policy(index: int, info: os.stat_result) -> None:
        _validate_directory_info(info, private=index == len(parts) - 1)

    return open_directory_with_policy(path, policy=policy, create=create)


def _ensure_private_directory_impl(path: Path, *, create: bool) -> None:
    fd = open_private_directory(path, create=create)
    try:
        validate_private_directory(path, fd)
    finally:
        os.close(fd)


def ensure_private_directory(path: Path, *, create: bool) -> None:
    """Validate a complete private directory tree with stable failures."""
    try:
        _ensure_private_directory_impl(path, create=create)
    except PathSecurityError:
        raise
    except (OSError, ValueError) as exc:
        raise _path_failure(exc, parent=True) from None


def validate_private_file(parent_fd: int, name: str, fd: int) -> os.stat_result:
    """Require one stable, private, single-link regular file at a dirfd."""
    try:
        name = _validated_name(name)
        info = os.fstat(fd)
        path_info = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
        for candidate in (info, path_info):
            if (
                not stat.S_ISREG(candidate.st_mode)
                or candidate.st_nlink != 1
                or candidate.st_uid != os.geteuid()
                or stat.S_IMODE(candidate.st_mode) != _PRIVATE_FILE_MODE
            ):
                raise PathSecurityError("unsafe_file")
        if (info.st_dev, info.st_ino) != (path_info.st_dev, path_info.st_ino):
            raise PathSecurityError("unsafe_file")
        return info
    except (OSError, ValueError, PathSecurityError) as exc:
        raise _path_failure(exc, parent=False) from None


def open_private_file(
    parent_fd: int,
    name: str,
    *,
    write: bool,
    create: bool,
) -> int:
    """Open one final component relative to a pinned parent without links."""
    name = _validated_name(name)
    _require_open_flags()
    flags = (os.O_RDWR if write else os.O_RDONLY) | os.O_NOFOLLOW
    flags |= os.O_CLOEXEC | getattr(os, "O_NONBLOCK", 0)
    if create:
        flags |= os.O_CREAT
    fd: int | None = None
    try:
        fd = os.open(name, flags, _PRIVATE_FILE_MODE, dir_fd=parent_fd)
        os.set_inheritable(fd, False)
        validate_private_file(parent_fd, name, fd)
        return fd
    except (OSError, ValueError, PathSecurityError) as exc:
        if fd is not None:
            os.close(fd)
        raise _path_failure(exc, parent=False) from None


@dataclass(frozen=True)
class StorageConfig:
    """Storage settings for the gateway."""

    data_root: Path
    database_name: str = "gateway.sqlite"


@dataclass(frozen=True)
class QueueConfig:
    """Bounded normal-lane queue settings."""

    max_depth: int = 32


@dataclass(frozen=True)
class GatewaySettings:
    """Settings beneath the optional ``[gateway]`` document path."""

    queue: QueueConfig = field(default_factory=QueueConfig)


@dataclass(frozen=True)
class GatewayConfig:
    """Root configuration for the gateway."""

    storage: StorageConfig
    paused_legacy: bool | None = None
    extra: dict[str, Any] = field(default_factory=dict)
    gateway: GatewaySettings = field(default_factory=GatewaySettings)


@dataclass(frozen=True)
class ConfigCleanup:
    """One verified config read and its canonical cleanup digests."""

    original: bytes
    cleaned: bytes
    config: GatewayConfig
    original_sha256: str
    cleaned_sha256: str


_KNOWN_TOP_LEVEL = frozenset({"storage", "paused", "gateway"})
_KNOWN_STORAGE = frozenset({"data_root", "database_name"})
_KNOWN_GATEWAY = frozenset({"queue"})
_KNOWN_QUEUE = frozenset({"max_depth"})


def _check_keys(obj: dict[str, Any], allowed: frozenset[str], context: str) -> None:
    unknown = set(obj) - allowed
    if unknown:
        raise ConfigError(f"{context}: unknown_keys:{sorted(unknown)}")


def _validate_unicode(value: str) -> None:
    if any(0xD800 <= ord(character) <= 0xDFFF for character in value):
        raise ConfigError("config:string_encoding")


def _parse_storage(raw: Any) -> StorageConfig:
    if not isinstance(raw, dict):
        raise ConfigError("storage: not_an_object")
    _check_keys(raw, _KNOWN_STORAGE, "storage")
    data_root = raw.get("data_root")
    if not isinstance(data_root, str) or not data_root:
        raise ConfigError("storage.data_root: empty_or_missing")
    database_name = raw.get("database_name", "gateway.sqlite")
    if not isinstance(database_name, str) or not database_name:
        raise ConfigError("storage.database_name: empty_or_invalid")
    _validate_unicode(data_root)
    _validate_unicode(database_name)
    data_root_path = Path(data_root)
    if (
        not data_root_path.is_absolute()
        or ".." in data_root_path.parts
        or "\x00" in data_root
    ):
        raise ConfigError("storage.data_root: unsafe_path")
    try:
        _validated_name(database_name)
    except PathSecurityError:
        raise ConfigError("storage.database_name: empty_or_invalid") from None
    return StorageConfig(
        data_root=data_root_path,
        database_name=database_name,
    )


def _validate_max_depth(value: object) -> int:
    if type(value) is not int or not 1 <= value <= 1024:
        raise ConfigError("gateway.queue.max_depth: empty_or_invalid")
    return value


def _parse_gateway(raw: Any) -> GatewaySettings:
    if raw is None:
        return GatewaySettings()
    if not isinstance(raw, dict):
        raise ConfigError("gateway: not_an_object")
    _check_keys(raw, _KNOWN_GATEWAY, "gateway")
    raw_queue = raw.get("queue")
    if raw_queue is None:
        return GatewaySettings()
    if not isinstance(raw_queue, dict):
        raise ConfigError("gateway.queue: not_an_object")
    _check_keys(raw_queue, _KNOWN_QUEUE, "gateway.queue")
    return GatewaySettings(
        queue=QueueConfig(
            max_depth=_validate_max_depth(raw_queue.get("max_depth", 32))
        )
    )


def _parse_config(raw: dict[str, Any], env: dict[str, str]) -> GatewayConfig:
    """Validate one raw document and apply load-time-only overrides."""
    if not isinstance(raw, dict):
        raise ConfigError("<root>: not_an_object")
    _check_keys(raw, _KNOWN_TOP_LEVEL, "<root>")
    raw = dict(raw)

    env_root = env.get("BLOODCLAW_DATA_ROOT")
    if env_root and "storage" in raw and isinstance(raw["storage"], dict):
        raw["storage"] = {**raw["storage"], "data_root": env_root}
    elif env_root:
        raw["storage"] = {"data_root": env_root}

    if "storage" not in raw:
        raise ConfigError("storage: missing")
    storage = _parse_storage(raw["storage"])

    paused_legacy = raw.get("paused") if "paused" in raw else None
    if paused_legacy is not None and not isinstance(paused_legacy, bool):
        raise ConfigError("paused: not_a_bool")
    return GatewayConfig(
        storage=storage,
        paused_legacy=paused_legacy,
        gateway=_parse_gateway(raw.get("gateway")),
    )


def _load_bytes(content: bytes) -> dict[str, Any]:
    try:
        raw = tomllib.loads(content.decode("utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise ConfigError(f"<file>: unreadable:{exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError("<root>: not_an_object")
    return raw


def load_config(path: Path, env: dict[str, str] | None = None) -> GatewayConfig:
    """Load and validate configuration. Env overrides apply at load only.

    Raises ConfigError on any validation failure (fail closed).
    """
    env = env if env is not None else dict(os.environ)
    content = read_config_bytes(path, missing_ok=True) or b""
    raw = _load_bytes(content) if content else {}
    return _parse_config(raw, env)


def _toml_string(value: str) -> str:
    """Encode one TOML basic string without changing its value."""
    _validate_unicode(value)
    escapes = {
        '"': '\\"',
        "\\": "\\\\",
        "\b": "\\b",
        "\t": "\\t",
        "\n": "\\n",
        "\f": "\\f",
        "\r": "\\r",
    }
    encoded = ['"']
    for character in value:
        codepoint = ord(character)
        if character in escapes:
            encoded.append(escapes[character])
        elif codepoint <= 0x1F or 0x7F <= codepoint <= 0x9F:
            encoded.append(f"\\u{codepoint:04X}")
        else:
            encoded.append(character)
    encoded.append('"')
    return "".join(encoded)


def render_config(config: GatewayConfig) -> bytes:
    """Return the canonical cleaned configuration bytes, without legacy pause."""
    max_depth = _validate_max_depth(config.gateway.queue.max_depth)
    lines = [
        "[storage]",
        f"data_root = {_toml_string(str(config.storage.data_root))}",
        f"database_name = {_toml_string(config.storage.database_name)}",
        "",
    ]
    if max_depth != 32:
        lines.extend(["[gateway.queue]", f"max_depth = {max_depth}", ""])
    return "\n".join(lines).encode("utf-8")


def _read_private_bytes(
    parent_fd: int,
    name: str,
    *,
    missing_ok: bool,
) -> tuple[bytes, os.stat_result] | None:
    """Read at most the config bound from one verified inode."""
    fd: int | None = None
    try:
        fd = open_private_file(parent_fd, name, write=False, create=False)
        before = os.fstat(fd)
        if before.st_size > MAX_CONFIG_BYTES:
            raise PathSecurityError("too_large")
        content = bytearray()
        while len(content) <= MAX_CONFIG_BYTES:
            chunk = os.read(fd, min(65_536, MAX_CONFIG_BYTES + 1 - len(content)))
            if not chunk:
                break
            content.extend(chunk)
        if len(content) > MAX_CONFIG_BYTES:
            raise PathSecurityError("too_large")
        after = validate_private_file(parent_fd, name, fd)
        if (
            (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino)
            or before.st_size != after.st_size
            or before.st_mtime_ns != after.st_mtime_ns
            or before.st_ctime_ns != after.st_ctime_ns
        ):
            raise PathSecurityError("unsafe_file")
        return bytes(content), after
    except PathSecurityError as exc:
        if missing_ok and str(exc) == "missing":
            return None
        raise
    except (OSError, ValueError) as exc:
        raise _path_failure(exc, parent=False) from None
    finally:
        if fd is not None:
            os.close(fd)


def _read_config_bytes_impl(path: Path, *, missing_ok: bool) -> bytes | None:
    """Read config bytes through the canonical no-follow owner."""
    parent_fd: int | None = None
    try:
        path = _validated_path(path)
        parent_fd = open_private_directory(path.parent, create=False)
        result = _read_private_bytes(parent_fd, path.name, missing_ok=missing_ok)
        return None if result is None else result[0]
    except PathSecurityError as exc:
        if missing_ok and str(exc) == "missing":
            return None
        raise _config_path_error(exc) from None
    except (OSError, ValueError) as exc:
        raise _config_os_error(exc, parent=True) from None
    finally:
        if parent_fd is not None:
            os.close(parent_fd)


def read_config_bytes(path: Path, *, missing_ok: bool = False) -> bytes | None:
    """Read config bytes with stable errors, including cleanup failures."""
    try:
        return _read_config_bytes_impl(path, missing_ok=missing_ok)
    except ConfigError:
        raise
    except PathSecurityError as exc:
        raise _config_path_error(exc) from None
    except (OSError, ValueError) as exc:
        raise _config_os_error(exc, parent=True) from None


def digest_config_file(path: Path) -> str:
    """Digest one canonical config read without exposing file content."""
    content = read_config_bytes(path)
    if content is None:
        raise ConfigError("config:missing")
    return hashlib.sha256(content).hexdigest()


def prepare_config_cleanup(path: Path) -> ConfigCleanup:
    """Read once and return original/cleaned bytes, config, and digests.

    No environment override is accepted here: cleanup must never publish a
    load-time data-root override into the canonical file.
    """
    original = read_config_bytes(path)
    if original is None:
        raise ConfigError("config:missing")
    config = _parse_config(_load_bytes(original), {})
    if config.paused_legacy is None:
        raise ConfigError("legacy_pause_conflict")
    cleaned = render_config(config)
    return ConfigCleanup(
        original=original,
        cleaned=cleaned,
        config=config,
        original_sha256=hashlib.sha256(original).hexdigest(),
        cleaned_sha256=hashlib.sha256(cleaned).hexdigest(),
    )


def _verify_digest_at(
    parent_fd: int,
    name: str,
    expected_sha256: str,
) -> os.stat_result:
    result = _read_private_bytes(parent_fd, name, missing_ok=False)
    if result is None:
        raise PathSecurityError("missing")
    content, info = result
    if hashlib.sha256(content).hexdigest() != expected_sha256:
        raise ConfigError("legacy_pause_conflict")
    return info


def _destination_info_at(parent_fd: int, name: str) -> os.stat_result | None:
    fd: int | None = None
    try:
        fd = open_private_file(parent_fd, name, write=False, create=False)
        return validate_private_file(parent_fd, name, fd)
    except PathSecurityError as exc:
        if str(exc) == "missing":
            return None
        raise
    finally:
        if fd is not None:
            os.close(fd)


def _same_inode(first: os.stat_result, second: os.stat_result) -> bool:
    return (first.st_dev, first.st_ino) == (second.st_dev, second.st_ino)


def _rename_config(
    parent_fd: int,
    source: str,
    destination: str,
    *,
    exchange: bool,
) -> None:
    """Atomically exchange or no-replace two names in one pinned directory."""
    _rename_config_between(
        parent_fd,
        source,
        parent_fd,
        destination,
        exchange=exchange,
    )


def _rename_config_between(
    source_parent_fd: int,
    source: str,
    destination_parent_fd: int,
    destination: str,
    *,
    exchange: bool,
) -> None:
    """Atomically move or exchange names between two pinned directories."""
    source = _validated_name(source)
    destination = _validated_name(destination)
    if not sys.platform.startswith("linux"):
        raise PathSecurityError("unsafe_path")
    try:
        libc = ctypes.CDLL(None, use_errno=True)
        renameat2 = libc.renameat2
    except (OSError, AttributeError):
        raise PathSecurityError("unsafe_path") from None
    renameat2.argtypes = [
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_uint,
    ]
    renameat2.restype = ctypes.c_int
    flags = 2 if exchange else 1  # RENAME_EXCHANGE / RENAME_NOREPLACE
    result = renameat2(
        source_parent_fd,
        os.fsencode(source),
        destination_parent_fd,
        os.fsencode(destination),
        flags,
    )
    if result != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))


def rename_noreplace(
    source_parent_fd: int,
    source: str,
    destination_parent_fd: int,
    destination: str,
) -> None:
    """Publish one name atomically without replacing an existing destination."""
    _rename_config_between(
        source_parent_fd,
        source,
        destination_parent_fd,
        destination,
        exchange=False,
    )


def _write_config_bytes_impl(
    path: Path,
    content: bytes,
    *,
    expected_sha256: str | None = None,
) -> None:
    """Atomically exchange verified config bytes through pinned dirfds."""
    parent_fd: int | None = None
    temp_fd: int | None = None
    temp_name: str | None = None
    retired_name: str | None = None
    renamed = False
    rollback_possible = False
    try:
        path = _validated_path(path)
        if len(content) > MAX_CONFIG_BYTES:
            raise PathSecurityError("too_large")
        parent_fd = open_private_directory(path.parent, create=True)
        first = (
            _verify_digest_at(parent_fd, path.name, expected_sha256)
            if expected_sha256 is not None
            else _destination_info_at(parent_fd, path.name)
        )
        temp_name = f".tmp-config-{uuid.uuid4().hex}.toml"
        temp_fd = os.open(
            temp_name,
            os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            _PRIVATE_FILE_MODE,
            dir_fd=parent_fd,
        )
        os.set_inheritable(temp_fd, False)
        remaining = memoryview(content)
        while remaining:
            written = os.write(temp_fd, remaining)
            if written <= 0:
                raise OSError("short config write")
            remaining = remaining[written:]
        os.fsync(temp_fd)
        validate_private_file(parent_fd, temp_name, temp_fd)
        validate_private_directory(path.parent, parent_fd)
        second = (
            _verify_digest_at(parent_fd, path.name, expected_sha256)
            if expected_sha256 is not None
            else _destination_info_at(parent_fd, path.name)
        )
        if (first is None) != (second is None):
            raise PathSecurityError("unsafe_file")
        if first is not None and second is not None and not _same_inode(first, second):
            if expected_sha256 is not None:
                raise ConfigError("legacy_pause_conflict")
            raise PathSecurityError("unsafe_file")
        _rename_config(
            parent_fd,
            temp_name,
            path.name,
            exchange=second is not None,
        )
        renamed = True
        rollback_possible = True
        if second is not None:
            retired_name = temp_name
        temp_name = None
        try:
            if retired_name is not None and second is not None:
                retired_fd = open_private_file(
                    parent_fd, retired_name, write=False, create=False
                )
                try:
                    retired = os.fstat(retired_fd)
                    if not _same_inode(retired, second):
                        raise PathSecurityError("unsafe_file")
                finally:
                    os.close(retired_fd)
            validate_private_directory(path.parent, parent_fd)
            validate_private_file(parent_fd, path.name, temp_fd)
            published = _read_private_bytes(parent_fd, path.name, missing_ok=False)
            if published is None or published[0] != content:
                raise PathSecurityError("unsafe_file")
            if retired_name is not None:
                os.unlink(retired_name, dir_fd=parent_fd)
                retired_name = None
                rollback_possible = False
            os.fsync(parent_fd)
            rollback_possible = False
        except BaseException as original:
            if (
                renamed
                and rollback_possible
                and parent_fd is not None
                and temp_fd is not None
            ):
                if retired_name is not None:
                    try:
                        guard_fd = open_private_file(
                            parent_fd,
                            retired_name,
                            write=False,
                            create=False,
                        )
                        try:
                            if second is None or not _same_inode(
                                os.fstat(guard_fd), second
                            ):
                                raise PathSecurityError("unsafe_file")
                        finally:
                            os.close(guard_fd)
                        _rename_config(
                            parent_fd,
                            retired_name,
                            path.name,
                            exchange=True,
                        )
                    except BaseException as rollback_error:
                        original.add_note(
                            f"config_rollback:{type(rollback_error).__name__}"
                        )
                    else:
                        try:
                            retired_fd = open_private_file(
                                parent_fd,
                                retired_name,
                                write=False,
                                create=False,
                            )
                            try:
                                matches = _same_inode(
                                    os.fstat(retired_fd), os.fstat(temp_fd)
                                )
                            finally:
                                os.close(retired_fd)
                            if matches:
                                os.unlink(retired_name, dir_fd=parent_fd)
                            else:
                                original.add_note("config_rollback_artifact")
                        except BaseException as rollback_error:
                            original.add_note(
                                f"config_rollback:{type(rollback_error).__name__}"
                            )
                else:
                    try:
                        current_fd = open_private_file(
                            parent_fd, path.name, write=False, create=False
                        )
                        try:
                            matches = _same_inode(
                                os.fstat(current_fd), os.fstat(temp_fd)
                            )
                        finally:
                            os.close(current_fd)
                        if matches:
                            os.unlink(path.name, dir_fd=parent_fd)
                        else:
                            original.add_note("config_rollback_artifact")
                    except BaseException as rollback_error:
                        original.add_note(
                            f"config_rollback:{type(rollback_error).__name__}"
                        )
                try:
                    os.fsync(parent_fd)
                except BaseException as rollback_error:
                    original.add_note(
                        f"config_rollback:{type(rollback_error).__name__}"
                    )
            raise
    except ConfigError:
        raise
    except PathSecurityError as exc:
        raise _config_path_error(exc) from None
    except (OSError, ValueError) as exc:
        raise _config_os_error(exc, parent=True) from None
    finally:
        if temp_fd is not None:
            os.close(temp_fd)
        if temp_name is not None and parent_fd is not None:
            try:
                os.unlink(temp_name, dir_fd=parent_fd)
            except FileNotFoundError:
                pass
        if parent_fd is not None:
            os.close(parent_fd)


def write_config_bytes(
    path: Path,
    content: bytes,
    *,
    expected_sha256: str | None = None,
) -> None:
    """Write config with stable errors, including cleanup failures."""
    try:
        _write_config_bytes_impl(
            path,
            content,
            expected_sha256=expected_sha256,
        )
    except ConfigError:
        raise
    except PathSecurityError as exc:
        raise _config_path_error(exc) from None
    except (OSError, ValueError) as exc:
        raise _config_os_error(exc, parent=True) from None


def save_config(path: Path, config: GatewayConfig) -> None:
    """Atomically write canonical configuration without the legacy pause key."""
    write_config_bytes(path, render_config(config))


def _ensure_absent_at(parent_fd: int, name: str) -> None:
    fd: int | None = None
    try:
        fd = open_private_file(parent_fd, name, write=False, create=False)
    except PathSecurityError as exc:
        if str(exc) == "missing":
            return
        raise
    finally:
        if fd is not None:
            os.close(fd)
    raise ConfigError("config_exists")


def _ensure_config_absent_impl(path: Path) -> None:
    """Prepare a private parent and reject every existing destination."""
    parent_fd: int | None = None
    try:
        path = _validated_path(path)
        parent_fd = open_private_directory(path.parent, create=True)
        _ensure_absent_at(parent_fd, path.name)
    except ConfigError:
        raise
    except PathSecurityError as exc:
        raise _config_path_error(exc) from None
    except (OSError, ValueError) as exc:
        raise _config_os_error(exc, parent=True) from None
    finally:
        if parent_fd is not None:
            os.close(parent_fd)


def ensure_config_absent(path: Path) -> None:
    """Prepare a private parent with stable cleanup-error translation."""
    try:
        _ensure_config_absent_impl(path)
    except ConfigError:
        raise
    except PathSecurityError as exc:
        raise _config_path_error(exc) from None
    except (OSError, ValueError) as exc:
        raise _config_os_error(exc, parent=True) from None


def _publish_config_file_impl(source: Path, destination: Path) -> None:
    source_parent: int | None = None
    destination_parent: int | None = None
    source_fd: int | None = None
    moved = False
    try:
        source = _validated_path(source)
        destination = _validated_path(destination)
        if source == destination:
            raise ConfigError("config_exists")
        source_parent = open_private_directory(source.parent, create=False)
        destination_parent = open_private_directory(destination.parent, create=False)
        source_fd = open_private_file(
            source_parent, source.name, write=False, create=False
        )
        source_info = validate_private_file(source_parent, source.name, source_fd)
        _ensure_absent_at(destination_parent, destination.name)
        validate_private_directory(source.parent, source_parent)
        validate_private_directory(destination.parent, destination_parent)
        try:
            _rename_config_between(
                source_parent,
                source.name,
                destination_parent,
                destination.name,
                exchange=False,
            )
        except FileExistsError:
            raise ConfigError("config_exists") from None
        moved = True
        try:
            published_info = validate_private_file(
                destination_parent, destination.name, source_fd
            )
            if not _same_inode(source_info, published_info):
                raise PathSecurityError("unsafe_file")
            validate_private_directory(source.parent, source_parent)
            validate_private_directory(destination.parent, destination_parent)
            os.fsync(source_parent)
            os.fsync(destination_parent)
        except BaseException as original:
            if moved:
                try:
                    _rename_config_between(
                        destination_parent,
                        destination.name,
                        source_parent,
                        source.name,
                        exchange=False,
                    )
                    os.fsync(source_parent)
                    os.fsync(destination_parent)
                except BaseException as rollback_error:
                    original.add_note(
                        f"config_publish_rollback:{type(rollback_error).__name__}"
                    )
            raise
    finally:
        if source_fd is not None:
            os.close(source_fd)
        if source_parent is not None:
            os.close(source_parent)
        if destination_parent is not None:
            os.close(destination_parent)


def publish_config_file(source: Path, destination: Path) -> None:
    """Publish one verified config without overwrite and leave one link."""
    try:
        _publish_config_file_impl(source, destination)
    except ConfigError:
        raise
    except PathSecurityError as exc:
        raise _config_path_error(exc) from None
    except (OSError, ValueError) as exc:
        raise _config_os_error(exc, parent=True) from None
