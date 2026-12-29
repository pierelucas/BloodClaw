"""One-shot identity-checked client, fixture, readiness, and process helpers."""

from __future__ import annotations

import argparse
import json
import os
import socket
import stat
import time
from pathlib import Path

from common import (
    CONTROL_ROOT,
    DATA_ROOT,
    RUNTIME_ROOT,
    EvidenceError,
    MissingEvidenceError,
    assert_process_identity,
    path_lstat,
    process_command,
    read_regular,
    require_absent,
)

_PREFIX = "BLOODCLAW_R4_CONTROL="
_SOCKET_PREFIX = "BLOODCLAW_R4_SOCKET="
_SOCKET = RUNTIME_ROOT / "storage" / "storage.sock"
_DONE = DATA_ROOT / ".monitor-done"
_REPORT = DATA_ROOT / "monitor-report.json"
_STABLE_ERRORS = {
    "storage:handshake_failed",
    "storage:isolation_unavailable",
    "storage:peer_denied",
}


def _groups(value: str) -> tuple[int, ...]:
    if not value:
        return ()
    fields = value.split(",")
    if any(not field.isascii() or not field.isdecimal() for field in fields):
        raise EvidenceError("invalid_groups")
    result = tuple(sorted(int(field) for field in fields))
    if len(set(result)) != len(result):
        raise EvidenceError("invalid_groups")
    return result


def _identity(args: argparse.Namespace) -> dict[str, object]:
    row = assert_process_identity(
        os.getpid(),
        uid=args.expected_uid,
        gid=args.expected_gid,
        groups=_groups(args.expected_groups),
    )
    return {
        "pid": row.pid,
        "uids": row.uids,
        "gids": row.gids,
        "groups": row.groups,
    }


def _gateway(args: argparse.Namespace) -> int:
    if args.runtime_root != RUNTIME_ROOT or args.data_root != DATA_ROOT:
        raise EvidenceError("unexpected_client_paths")
    if args.expected_uid != args.gateway_uid:
        raise EvidenceError("client_identity_mismatch")
    _identity(args)
    from bloodclaw.storage.boundary import StorageBoundaryError
    from bloodclaw.storage.listener import (
        ListenerSettings,
        StorageListenerGatewayClient,
    )

    try:
        settings = ListenerSettings(
            runtime_root=args.runtime_root,
            data_root=args.data_root,
            gateway_uid=args.gateway_uid,
            storage_uid=args.storage_uid,
            ipc_gid=args.ipc_gid,
        )
        result = StorageListenerGatewayClient(settings).connect_and_handshake()
    except StorageBoundaryError as exc:
        code = (
            str(exc)
            if str(exc) in _STABLE_ERRORS
            else "storage:isolation_unavailable"
        )
        print(f"r4_client_error:{code}")
        return 1
    except (OSError, TypeError, ValueError):
        print("r4_client_error:storage:isolation_unavailable")
        return 1
    print(f"r4_handshake_ok:{result.protocol}")
    return 0


def _wait(args: argparse.Namespace) -> int:
    if (args.socket, args.done, args.report) != (_SOCKET, _DONE, _REPORT):
        raise EvidenceError("unexpected_wait_paths")
    deadline = time.monotonic() + args.timeout
    while time.monotonic() < deadline:
        try:
            socket_info = path_lstat(
                args.socket,
                parent_owner=args.storage_uid,
                error_code="wait_socket_unavailable",
            )
            socket_ready = (
                stat.S_ISSOCK(socket_info.st_mode)
                and socket_info.st_uid == args.storage_uid
                and socket_info.st_gid == args.ipc_gid
                and stat.S_IMODE(socket_info.st_mode) == 0o660
            )
            if not socket_ready:
                print("r4_wait_error:socket_conflict")
                return 1
            done = read_regular(
                args.done,
                owner=args.storage_uid,
                gid=args.ipc_gid,
                modes={0o600},
                max_bytes=4,
                error_code="wait_done_unavailable",
                reject_writable=True,
                parent_owner=args.storage_uid,
            )
            read_regular(
                args.report,
                owner=args.storage_uid,
                gid=args.ipc_gid,
                modes={0o600},
                max_bytes=1_048_576,
                error_code="wait_report_unavailable",
                reject_writable=True,
                parent_owner=args.storage_uid,
            )
            if socket_ready and done == b"ok\n":
                print("r4_ready")
                return 0
        except MissingEvidenceError:
            pass
        except EvidenceError as exc:
            print(f"r4_wait_error:{exc}")
            return 1
        time.sleep(0.05)
    print("r4_wait_timeout")
    return 1


def _rogue_server(args: argparse.Namespace) -> int:
    if args.socket != _SOCKET:
        raise EvidenceError("unexpected_rogue_socket")
    _identity(args)
    leaf = args.socket.parent
    leaf_info = path_lstat(leaf, error_code="rogue_leaf_unavailable")
    if (
        not stat.S_ISDIR(leaf_info.st_mode)
        or leaf_info.st_uid != args.expected_uid
        or leaf_info.st_gid != args.expected_gid
        or stat.S_IMODE(leaf_info.st_mode) != 0o750
    ):
        raise EvidenceError("rogue_leaf_conflict")
    require_absent(args.socket, parent_owner=args.expected_uid)
    listener: socket.socket | None = None
    try:
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        previous = os.umask(0o117)
        try:
            listener.bind(str(args.socket))
        finally:
            os.umask(previous)
        info = path_lstat(
            args.socket,
            parent_owner=args.expected_uid,
            error_code="rogue_socket_unavailable",
        )
        if (
            not stat.S_ISSOCK(info.st_mode)
            or info.st_uid != args.expected_uid
            or info.st_gid != args.expected_gid
            or stat.S_IMODE(info.st_mode) != 0o660
        ):
            raise EvidenceError("rogue_socket_conflict")
        listener.listen(1)
        listener.settimeout(args.timeout)
        print("r4_rogue_ready", flush=True)
        connection, _ = listener.accept()
        connection.close()
        print("r4_rogue_closed", flush=True)
        return 0
    except OSError as exc:
        print(f"r4_rogue_error:{type(exc).__name__}")
        return 1
    finally:
        if listener is not None:
            listener.close()


def _process_check(args: argparse.Namespace) -> int:
    row = assert_process_identity(
        args.pid,
        uid=args.expected_uid,
        gid=args.expected_gid,
        groups=_groups(args.expected_groups),
    )
    command = process_command(args.pid, expected_start_time=row.start_time)
    try:
        expected = json.loads(args.expected_argv_json)
    except json.JSONDecodeError:
        raise EvidenceError("invalid_expected_argv") from None
    if (
        not isinstance(expected, list)
        or any(not isinstance(value, str) for value in expected)
        or command != expected
    ):
        raise EvidenceError("process_command_conflict")
    print(
        "r4_process_ok:"
        + json.dumps(
            {
                "pid": row.pid,
                "uids": row.uids,
                "gids": row.gids,
                "groups": row.groups,
                "start_time": row.start_time,
                "argv": command,
            },
            sort_keys=True,
        )
    )
    return 0


def _outside_control(args: argparse.Namespace) -> int:
    if args.expected_uid != args.gateway_uid or args.expected_gid != args.gateway_uid:
        raise EvidenceError("control_identity_mismatch")
    credentials = _identity(args)
    root_info = path_lstat(CONTROL_ROOT, error_code="control_root_unavailable")
    if (
        not stat.S_ISDIR(root_info.st_mode)
        or root_info.st_uid != args.gateway_uid
        or root_info.st_gid != args.gateway_uid
        or stat.S_IMODE(root_info.st_mode) != 0o700
    ):
        raise EvidenceError("control_root_conflict")
    sentinel = read_regular(
        CONTROL_ROOT / "sentinel",
        owner=args.gateway_uid,
        gid=args.gateway_uid,
        modes={0o600},
        max_bytes=4096,
        error_code="control_sentinel_unavailable",
        reject_writable=True,
        parent_owner=args.gateway_uid,
    )
    if sentinel != b"synthetic-control-sentinel\n":
        raise EvidenceError("control_sentinel_conflict")
    created = CONTROL_ROOT / "created"
    link = CONTROL_ROOT / "link"
    hardlink = CONTROL_ROOT / "hardlink"
    renamed = CONTROL_ROOT / "renamed"
    for path in (created, link, hardlink, renamed):
        require_absent(path, parent_owner=args.gateway_uid)
    operations: list[str] = []
    fd = os.open(
        created,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
        0o600,
    )
    os.close(fd)
    operations.append("create")
    fd = os.open(created, os.O_WRONLY | os.O_NOFOLLOW)
    try:
        os.write(fd, b"X")
    finally:
        os.close(fd)
    operations.append("write")
    os.symlink(created, link)
    fd = os.open(link, os.O_WRONLY)
    try:
        os.write(fd, b"Y")
    finally:
        os.close(fd)
    operations.append("symlink")
    os.link(created, hardlink)
    operations.append("hardlink")
    os.rename(created, renamed)
    operations.append("rename")
    hardlink.unlink()
    link.unlink()
    renamed.unlink()
    report = {
        "schema": 1,
        "root": str(CONTROL_ROOT),
        "credentials": credentials,
        "operations": operations,
    }
    print(_PREFIX + json.dumps(report, sort_keys=True))
    return 0


def _socket_record(args: argparse.Namespace) -> int:
    if args.socket != _SOCKET:
        raise EvidenceError("unexpected_socket_path")
    _identity(args)
    info = path_lstat(
        args.socket,
        parent_owner=args.storage_uid,
        error_code="socket_record_unavailable",
    )
    if (
        not stat.S_ISSOCK(info.st_mode)
        or info.st_uid != args.storage_uid
        or info.st_gid != args.ipc_gid
        or info.st_nlink != 1
        or stat.S_IMODE(info.st_mode) != 0o660
    ):
        raise EvidenceError("socket_record_conflict")
    metadata = [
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
    print(
        _SOCKET_PREFIX
        + json.dumps(
            {"schema": 1, "path": str(args.socket), "metadata": metadata},
            sort_keys=True,
        )
    )
    return 0


def _add_identity(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--expected-uid", required=True, type=int)
    parser.add_argument("--expected-gid", required=True, type=int)
    parser.add_argument("--expected-groups", required=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    gateway = subparsers.add_parser("gateway")
    gateway.add_argument("--runtime-root", required=True, type=Path)
    gateway.add_argument("--data-root", required=True, type=Path)
    gateway.add_argument("--gateway-uid", required=True, type=int)
    gateway.add_argument("--storage-uid", required=True, type=int)
    gateway.add_argument("--ipc-gid", required=True, type=int)
    _add_identity(gateway)
    wait = subparsers.add_parser("wait")
    wait.add_argument("--socket", required=True, type=Path)
    wait.add_argument("--done", required=True, type=Path)
    wait.add_argument("--report", required=True, type=Path)
    wait.add_argument("--storage-uid", required=True, type=int)
    wait.add_argument("--ipc-gid", required=True, type=int)
    wait.add_argument("--timeout", type=float, default=30)
    rogue = subparsers.add_parser("rogue-server")
    rogue.add_argument("--socket", required=True, type=Path)
    rogue.add_argument("--timeout", type=float, default=30)
    _add_identity(rogue)
    process = subparsers.add_parser("process-check")
    process.add_argument("--pid", required=True, type=int)
    process.add_argument("--expected-argv-json", required=True)
    _add_identity(process)
    record = subparsers.add_parser("socket-record")
    record.add_argument("--socket", required=True, type=Path)
    record.add_argument("--storage-uid", required=True, type=int)
    record.add_argument("--ipc-gid", required=True, type=int)
    _add_identity(record)
    control = subparsers.add_parser("outside-control")
    control.add_argument("--gateway-uid", required=True, type=int)
    _add_identity(control)
    args = parser.parse_args()
    try:
        if args.command == "gateway":
            return _gateway(args)
        if args.command == "wait":
            return _wait(args)
        if args.command == "rogue-server":
            return _rogue_server(args)
        if args.command == "process-check":
            return _process_check(args)
        if args.command == "socket-record":
            return _socket_record(args)
        return _outside_control(args)
    except Exception as exc:
        print(f"r4_client_error:{type(exc).__name__}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
