"""Evidence-only worker monitor; loaded only by the disposable systemd unit."""

from __future__ import annotations

import errno
import json
import os
import stat
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

_PREFIX = "BLOODCLAW_R4_MONITOR="
_ACK_PREFIX = "BLOODCLAW_R4_MONITOR_ACK="
_CLOSED_PREFIX = "BLOODCLAW_R4_MONITOR_CLOSED="
_EXPECTED_SOCKET = Path("/run/bloodclaw-r4/storage/storage.sock")
_EXPECTED_RUNTIME = Path("/run/bloodclaw-r4")
_EXPECTED_LEAF = Path("/run/bloodclaw-r4/storage")
_EXPECTED_DATA = Path("/var/lib/bloodclaw-r4/data")
_EXPECTED_OUTSIDE = Path("/var/lib/bloodclaw-r4/outside")
_EXPECTED_DONE = _EXPECTED_DATA / ".monitor-done"
_EXPECTED_REPORT = _EXPECTED_DATA / "monitor-report.json"
_EXPECTED_ACK = Path("/var/lib/bloodclaw-r4/.monitor-ack")
_EXPECTED_RELEASE = Path("/var/lib/bloodclaw-r4/.monitor-release")
_ID_ENV = (
    "BLOODCLAW_R4_GATEWAY_UID",
    "BLOODCLAW_R4_STORAGE_UID",
    "BLOODCLAW_R4_WRONG_UID",
    "BLOODCLAW_R4_OTHER_UID",
    "BLOODCLAW_R4_IPC_GID",
)


def _metadata(info: os.stat_result) -> list[object]:
    return [
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_uid,
        info.st_gid,
        info.st_nlink,
        info.st_size,
        info.st_atime_ns,
        info.st_mtime_ns,
        info.st_ctime_ns,
    ]


def _same_inode(first: os.stat_result, second: os.stat_result) -> bool:
    return (first.st_dev, first.st_ino) == (second.st_dev, second.st_ino)


def _same_file_metadata(first: os.stat_result, second: os.stat_result) -> bool:
    fields = (
        "st_dev",
        "st_ino",
        "st_mode",
        "st_uid",
        "st_gid",
        "st_nlink",
        "st_size",
        "st_mtime_ns",
        "st_ctime_ns",
    )
    return all(getattr(first, field) == getattr(second, field) for field in fields)


def _open_parent(path: Path) -> int:
    """Open a leaf's parent without following any path component."""
    if not path.is_absolute() or ".." in path.parts or path == Path("/"):
        raise RuntimeError("unsafe_monitor_path")
    fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for component in path.parent.parts[1:]:
            next_fd = os.open(
                component,
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                dir_fd=fd,
            )
            os.close(fd)
            fd = next_fd
        return fd
    except BaseException:
        os.close(fd)
        raise


def _path_info(path: Path) -> os.stat_result:
    """Walk parents without links and lstat the leaf relative to its parent."""
    fd = _open_parent(path)
    try:
        return os.stat(path.name, dir_fd=fd, follow_symlinks=False)
    finally:
        os.close(fd)


def _read_file(path: Path, *, owner: int, gid: int, mode: int, maximum: int) -> bytes:
    parent_fd = _open_parent(path)
    fd = -1
    try:
        if not stat.S_ISDIR(os.fstat(parent_fd).st_mode):
            raise RuntimeError("unsafe_monitor_parent")
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
        if owner == os.geteuid() or os.geteuid() == 0:
            flags |= os.O_NOATIME
        fd = os.open(path.name, flags, dir_fd=parent_fd)
        opened = os.fstat(fd)
        if (
            not stat.S_ISREG(opened.st_mode)
            or opened.st_uid != owner
            or opened.st_gid != gid
            or opened.st_nlink != 1
            or stat.S_IMODE(opened.st_mode) != mode
        ):
            raise RuntimeError("unsafe_monitor_file")
        with os.fdopen(fd, "rb") as stream:
            fd = -1
            payload = stream.read(maximum + 1)
            after = os.fstat(stream.fileno())
        current = os.stat(path.name, dir_fd=parent_fd, follow_symlinks=False)
        if (
            len(payload) > maximum
            or not _same_file_metadata(opened, after)
            or not _same_file_metadata(opened, current)
        ):
            raise RuntimeError("monitor_file_changed")
        return payload
    finally:
        if fd >= 0:
            os.close(fd)
        os.close(parent_fd)


def _credentials(pid: int) -> dict[str, object]:
    payload = _read_proc_status(pid)
    try:
        lines = payload.decode("utf-8").splitlines()
    except UnicodeError:
        raise RuntimeError("invalid_process_status") from None

    def fields(key: str, *, fixed: bool) -> tuple[int, ...]:
        matching = [line for line in lines if line.startswith(f"{key}:")]
        if len(matching) != 1:
            raise RuntimeError("invalid_process_status")
        values = matching[0].split()[1:]
        if (fixed and len(values) != 4) or any(
            not value.isascii() or not value.isdecimal() for value in values
        ):
            raise RuntimeError("invalid_process_status")
        return tuple(int(value) for value in values)

    groups = fields("Groups", fixed=False)
    if len(set(groups)) != len(groups):
        raise RuntimeError("invalid_process_status")
    return {
        "pid": pid,
        "uids": fields("Uid", fixed=True),
        "gids": fields("Gid", fixed=True),
        "groups": tuple(sorted(groups)),
    }


def _read_proc_status(pid: int) -> bytes:
    path = Path(f"/proc/{pid}/status")
    parent_fd = _open_parent(path)
    fd = -1
    try:
        fd = os.open(
            path.name,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
            dir_fd=parent_fd,
        )
        opened = os.fstat(fd)
        if not stat.S_ISREG(opened.st_mode):
            raise RuntimeError("invalid_process_status")
        with os.fdopen(fd, "rb") as stream:
            fd = -1
            payload = stream.read(65_537)
            after = os.fstat(stream.fileno())
        current = os.stat(path.name, dir_fd=parent_fd, follow_symlinks=False)
        if (
            len(payload) > 65_536
            or not _same_file_metadata(opened, after)
            or not _same_inode(opened, current)
        ):
            raise RuntimeError("invalid_process_status")
        return payload
    finally:
        if fd >= 0:
            os.close(fd)
        os.close(parent_fd)


def _process_rows() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for name in os.listdir("/proc"):
        if not name.isascii() or not name.isdecimal() or int(name) <= 0:
            continue
        try:
            rows.append(_credentials(int(name)))
        except (FileNotFoundError, ProcessLookupError):
            continue
    return rows


def _validate_processes(config: dict[str, str]) -> dict[str, object]:
    own = _credentials(os.getpid())
    storage_uid = int(config["BLOODCLAW_R4_STORAGE_UID"])
    ipc_gid = int(config["BLOODCLAW_R4_IPC_GID"])
    if (
        own["uids"] != (storage_uid,) * 4
        or own["gids"] != (ipc_gid,) * 4
        or own["groups"] != ()
    ):
        raise RuntimeError("process_identity_conflict")
    approved = {int(config[name]) for name in _ID_ENV}
    for row in _process_rows():
        if row["pid"] == os.getpid():
            continue
        credentials = {*row["uids"], *row["gids"], *row["groups"]}
        if credentials & approved:
            raise RuntimeError("process_identity_conflict")
    return own


def _validate_socket(config: dict[str, str]) -> list[object]:
    storage_uid = int(config["BLOODCLAW_R4_STORAGE_UID"])
    ipc_gid = int(config["BLOODCLAW_R4_IPC_GID"])
    expectations = (
        (_EXPECTED_RUNTIME, 0, 0, 0o755, stat.S_ISDIR),
        (_EXPECTED_LEAF, storage_uid, ipc_gid, 0o750, stat.S_ISDIR),
        (_EXPECTED_DATA, storage_uid, ipc_gid, 0o700, stat.S_ISDIR),
        (_EXPECTED_SOCKET, storage_uid, ipc_gid, 0o660, stat.S_ISSOCK),
    )
    result: list[object] = []
    for path, uid, gid, mode, type_check in expectations:
        info = _path_info(path)
        if (
            not type_check(info.st_mode)
            or info.st_uid != uid
            or info.st_gid != gid
            or stat.S_IMODE(info.st_mode) != mode
        ):
            raise RuntimeError("listener_ownership_conflict")
        result.append(_metadata(info))
    sentinel = _path_info(_EXPECTED_OUTSIDE / "sentinel")
    if (
        not stat.S_ISREG(sentinel.st_mode)
        or sentinel.st_uid != int(config["BLOODCLAW_R4_GATEWAY_UID"])
        or sentinel.st_gid != int(config["BLOODCLAW_R4_GATEWAY_UID"])
        or sentinel.st_nlink != 1
        or stat.S_IMODE(sentinel.st_mode) != 0o644
    ):
        raise RuntimeError("outside_sentinel_conflict")
    return result


def _done_exists(config: dict[str, str]) -> bool:
    try:
        payload = _read_file(
            Path(config["BLOODCLAW_R4_DONE"]),
            owner=int(config["BLOODCLAW_R4_STORAGE_UID"]),
            gid=int(config["BLOODCLAW_R4_IPC_GID"]),
            mode=0o600,
            maximum=4,
        )
    except FileNotFoundError:
        return False
    if payload != b"ok\n":
        raise RuntimeError("invalid_done_marker")
    return True


def _inspect_descriptors(temporary: Path) -> tuple[set[str], dict[str, object]]:
    targets: set[str] = set()
    descriptors: dict[str, object] = {}
    for entry in Path("/proc/self/fd").iterdir():
        try:
            target = os.readlink(entry)
            if "etilqs_" not in target and str(temporary) not in target:
                continue
            info = os.stat(entry)
        except OSError:
            continue
        targets.add(target)
        descriptors[f"{entry.name}:{target}"] = {
            "fd": int(entry.name),
            "target": target,
            "metadata": _metadata(info),
        }
    return targets, descriptors


def _begin_sort(
    data_root: Path,
) -> tuple[
    Any, Any, list[str], list[dict[str, object]], bool, dict[str, int]
]:
    import sqlite3

    temporary = data_root / ".tmp"
    info = _path_info(temporary)
    if (
        not stat.S_ISDIR(info.st_mode)
        or stat.S_IMODE(info.st_mode) != 0o700
    ):
        raise RuntimeError("temp_directory_conflict")
    connection = sqlite3.connect(":memory:")
    cursor: Any | None = None
    try:
        connection.execute("PRAGMA temp_store=FILE")
        connection.execute("PRAGMA cache_size=10")
        connection.execute("CREATE TABLE items(payload TEXT NOT NULL)")
        connection.executemany(
            "INSERT INTO items(payload) VALUES (?)",
            ((f"{index:08d}-" + ("x" * 1000),) for index in range(10_000)),
        )

        observed_targets: set[str] = set()
        observed_descriptors: dict[str, object] = {}

        def inspect() -> int:
            targets, descriptors = _inspect_descriptors(temporary)
            observed_targets.update(targets)
            observed_descriptors.update(descriptors)
            return 0

        connection.set_progress_handler(inspect, 100)
        cursor = connection.execute("SELECT payload FROM items ORDER BY payload DESC")
        row = cursor.fetchone()
        connection.set_progress_handler(None, 0)
        if row is None or not row[0].startswith("00009999-"):
            raise RuntimeError("sort_failed")
        # History is diagnostic only. Evidence is one current snapshot taken
        # after the progress handler is disabled and while the cursor is held.
        targets, descriptor_map = _inspect_descriptors(temporary)
        history = {
            "target_count": len(observed_targets),
            "descriptor_count": len(observed_descriptors),
        }
        normalized = [target.removesuffix(" (deleted)") for target in targets]
        outside = sorted(
            target for target in normalized if Path(target).parent != temporary
        )
        unlinked = any(target.endswith(" (deleted)") for target in targets)
        if not targets or outside or not unlinked:
            raise RuntimeError("temp_containment_failed")
        return (
            connection,
            cursor,
            sorted(targets),
            list(descriptor_map.values()),
            unlinked,
            history,
        )
    except BaseException:
        if cursor is not None:
            cursor.close()
        connection.close()
        raise


def _expect_denial(
    name: str,
    operation: Callable[[], object],
    credentials: dict[str, object],
) -> dict[str, object]:
    try:
        operation()
    except OSError as exc:
        if exc.errno not in {errno.EACCES, errno.EPERM}:
            code = errno.errorcode.get(exc.errno, "unknown")
            raise RuntimeError(f"outside_denial_errno:{code}") from None
        return {
            "operation": name,
            "errno": errno.errorcode[exc.errno],
            "errno_number": exc.errno,
            "credentials": credentials,
        }
    raise RuntimeError(f"outside_write_allowed:{name}")


def _write_denied(path: Path, *, follow: bool = False) -> None:
    flags = os.O_WRONLY | os.O_NONBLOCK | (0 if follow else os.O_NOFOLLOW)
    fd = os.open(path, flags)
    try:
        os.write(fd, b"X")
    finally:
        os.close(fd)


def _write_new(path: Path, payload: bytes) -> None:
    parent_fd = _open_parent(path)
    fd = -1
    try:
        fd = os.open(
            path.name,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o600,
            dir_fd=parent_fd,
        )
        with os.fdopen(fd, "wb") as stream:
            fd = -1
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
            info = os.fstat(stream.fileno())
        current = os.stat(path.name, dir_fd=parent_fd, follow_symlinks=False)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_uid != os.geteuid()
            or info.st_gid != os.getegid()
            or stat.S_IMODE(info.st_mode) != 0o600
            or not _same_file_metadata(info, current)
        ):
            raise RuntimeError("monitor_file_verification_failed")
        os.fsync(parent_fd)
    finally:
        if fd >= 0:
            os.close(fd)
        os.close(parent_fd)


def _wait_signal(
    config: dict[str, str], *, name: str, expected: bytes, maximum: int
) -> None:
    """Wait without an evidence-lifetime timeout; only the operator stops work."""
    while True:
        try:
            payload = _read_file(
                Path(config[name]),
                owner=0,
                gid=0,
                mode=0o644,
                maximum=maximum,
            )
            if payload != expected:
                raise RuntimeError("invalid_monitor_signal")
            return
        except FileNotFoundError:
            pass
        time.sleep(0.05)


def _monitor(config: dict[str, str]) -> None:
    expected = {
        "BLOODCLAW_R4_SOCKET": _EXPECTED_SOCKET,
        "BLOODCLAW_R4_DATA_ROOT": _EXPECTED_DATA,
        "BLOODCLAW_R4_OUTSIDE_ROOT": _EXPECTED_OUTSIDE,
        "BLOODCLAW_R4_DONE": _EXPECTED_DONE,
        "BLOODCLAW_R4_REPORT": _EXPECTED_REPORT,
        "BLOODCLAW_R4_ACK": _EXPECTED_ACK,
        "BLOODCLAW_R4_RELEASE": _EXPECTED_RELEASE,
    }
    if any(Path(config[name]) != path for name, path in expected.items()):
        raise RuntimeError("unexpected_monitor_paths")
    if any(
        not config[name].isascii()
        or not config[name].isdecimal()
        or str(int(config[name])) != config[name]
        or not 1 <= int(config[name]) <= 2_147_483_647
        for name in _ID_ENV
    ) or len({int(config[name]) for name in _ID_ENV}) != len(_ID_ENV):
        raise RuntimeError("invalid_monitor_identities")
    credentials = _validate_processes(config)
    deadline = time.monotonic() + 30
    while True:
        try:
            info = _path_info(Path(config["BLOODCLAW_R4_SOCKET"]))
            if stat.S_ISSOCK(info.st_mode):
                break
            raise RuntimeError("listener_type_conflict")
        except FileNotFoundError:
            pass
        if time.monotonic() >= deadline:
            raise RuntimeError("listener_timeout")
        time.sleep(0.05)
    socket_metadata = _validate_socket(config)
    if _done_exists(config):
        print("BLOODCLAW_R4_MONITOR_SKIPPED", flush=True)
        return
    connection, cursor, targets, descriptors, unlinked, history = _begin_sort(
        Path(config["BLOODCLAW_R4_DATA_ROOT"])
    )
    release_consumed = False
    try:
        denials: list[dict[str, object]] = []
        outside = Path(config["BLOODCLAW_R4_OUTSIDE_ROOT"])
        data = Path(config["BLOODCLAW_R4_DATA_ROOT"])
        sentinel = outside / "sentinel"
        denials.append(
            _expect_denial(
                "create",
                lambda: os.open(
                    outside / "created",
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                    0o600,
                ),
                credentials,
            )
        )
        denials.append(
            _expect_denial("write", lambda: _write_denied(sentinel), credentials)
        )
        link = data / "outside-link"
        os.symlink(sentinel, link)
        try:
            denials.append(
                _expect_denial(
                    "symlink",
                    lambda: _write_denied(link, follow=True),
                    credentials,
                )
            )
        finally:
            link.unlink()
        denials.append(
            _expect_denial(
                "hardlink",
                lambda: os.link(sentinel, data / "outside-hardlink"),
                credentials,
            )
        )
        denials.append(
            _expect_denial(
                "rename",
                lambda: os.rename(sentinel, data / "outside-renamed"),
                credentials,
            )
        )
        report = {
            "schema": 2,
            "ok": True,
            "worker_pid": os.getpid(),
            "process_ok": True,
            "credentials": credentials,
            "socket_metadata": socket_metadata,
            "temp_targets": targets,
            "temp_descriptors": descriptors,
            "temp_descriptor_history": history,
            "unlinked_temp_observed": unlinked,
            "outside_temp_targets": [],
            "denials": denials,
        }
        encoded = json.dumps(report, sort_keys=True).encode("utf-8")
        print(_PREFIX + encoded.decode("utf-8"), flush=True)
        _write_new(Path(config["BLOODCLAW_R4_REPORT"]), encoded + b"\n")
        _write_new(Path(config["BLOODCLAW_R4_DONE"]), b"ok\n")
        _wait_signal(
            config,
            name="BLOODCLAW_R4_ACK",
            expected=b"ack\n",
            maximum=4,
        )
        ack_targets, ack_descriptors = _inspect_descriptors(data / ".tmp")
        acknowledgment = {
            "schema": 1,
            "worker_pid": os.getpid(),
            "credentials": credentials,
            "temp_targets": sorted(ack_targets),
            "temp_descriptors": list(ack_descriptors.values()),
        }
        print(
            _ACK_PREFIX + json.dumps(acknowledgment, sort_keys=True),
            flush=True,
        )
        _wait_signal(
            config,
            name="BLOODCLAW_R4_RELEASE",
            expected=b"release\n",
            maximum=8,
        )
        release_consumed = True
    finally:
        cursor.close()
        connection.close()
        if release_consumed:
            closed = {
                "schema": 1,
                "worker_pid": os.getpid(),
                "credentials": credentials,
                "cursor_closed": True,
                "connection_closed": True,
            }
            print(
                _CLOSED_PREFIX + json.dumps(closed, sort_keys=True),
                flush=True,
            )


def _run(config: dict[str, str]) -> None:
    try:
        _monitor(config)
    except Exception as exc:
        print(f"BLOODCLAW_R4_MONITOR_ERROR:{type(exc).__name__}", flush=True)
        os._exit(86)


def _start() -> None:
    if os.environ.get("BLOODCLAW_R4_MONITOR") != "1":
        return
    required = (
        "BLOODCLAW_R4_SOCKET",
        "BLOODCLAW_R4_DATA_ROOT",
        "BLOODCLAW_R4_OUTSIDE_ROOT",
        "BLOODCLAW_R4_DONE",
        "BLOODCLAW_R4_REPORT",
        "BLOODCLAW_R4_ACK",
        "BLOODCLAW_R4_RELEASE",
        *_ID_ENV,
    )
    if any(name not in os.environ for name in required):
        print("BLOODCLAW_R4_MONITOR_ERROR:configuration", flush=True)
        os._exit(86)
    config = {name: os.environ[name] for name in required}
    threading.Thread(
        target=_run, args=(config,), name="r4-evidence", daemon=True
    ).start()


_start()
