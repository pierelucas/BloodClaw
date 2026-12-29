"""Independent live-proc, snapshot, journal, and denial evidence collector."""

from __future__ import annotations

import argparse
import errno
import hashlib
import json
import os
import re
import select
import stat
import subprocess
import sys
import time
from pathlib import Path

from common import (
    ACK_PATH,
    CLOSED_PATH,
    CONTROL_ROOT,
    DATA_ROOT,
    EVIDENCE_ROOT,
    OUTSIDE_ROOT,
    RELEASE_PATH,
    RUNTIME_ROOT,
    STATE_ROOT,
    EvidenceError,
    ProcessCredentials,
    assert_process_identity,
    load_ids,
    open_directory,
    path_lstat,
    process_start_time,
    read_regular,
    require_absent,
    write_new,
)
from mount_guard import assert_not_mounted_fd

_MONITOR_PREFIX = "BLOODCLAW_R4_MONITOR="
_ACK_PREFIX = "BLOODCLAW_R4_MONITOR_ACK="
_CLOSED_PREFIX = "BLOODCLAW_R4_MONITOR_CLOSED="
_SNAPSHOT_PREFIX = "BLOODCLAW_R4_SNAPSHOT="
_CONTROL_PREFIX = "BLOODCLAW_R4_CONTROL="
_LIVE_PREFIX = "BLOODCLAW_R4_LIVE="
_TEMPORARY = DATA_ROOT / ".tmp"
_SOCKET = RUNTIME_ROOT / "storage" / "storage.sock"
_OPERATIONS = ("create", "write", "symlink", "hardlink", "rename")


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise EvidenceError("duplicate_json_key")
        result[key] = value
    return result


def _json(text: str) -> dict[str, object]:
    try:
        value = json.loads(text, object_pairs_hook=_pairs)
    except (json.JSONDecodeError, EvidenceError):
        raise EvidenceError("invalid_json") from None
    if not isinstance(value, dict):
        raise EvidenceError("invalid_json")
    return value


def _marked(payload: bytes, prefix: str, *, label: str) -> dict[str, object]:
    try:
        lines = payload.decode("utf-8").splitlines()
    except UnicodeError:
        raise EvidenceError(f"invalid_{label}") from None
    marked = [line for line in lines if line.startswith(prefix)]
    if len(marked) != 1:
        raise EvidenceError(f"invalid_{label}_count")
    return _json(marked[0][len(prefix) :])


def _root_file(path: Path, *, maximum: int = 1_048_576) -> bytes:
    return read_regular(
        path,
        owner=0,
        modes={0o600, 0o640},
        max_bytes=maximum,
        error_code="unsafe_evidence_file",
        reject_writable=True,
    )


def _credentials(
    uid: int, gid: int, groups: tuple[int, ...], pid: int
) -> dict[str, object]:
    return {
        "pid": pid,
        "uids": [uid, uid, uid, uid],
        "gids": [gid, gid, gid, gid],
        "groups": list(groups),
    }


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


def _live_descriptors(
    pid: int, *, expect_open: bool = True
) -> tuple[list[str], dict[str, object]]:
    root = Path(f"/proc/{pid}/fd")
    try:
        names = os.listdir(root)
    except OSError:
        raise EvidenceError("live_fd_unavailable") from None
    if len(names) > 4096:
        raise EvidenceError("live_fd_limit")
    targets: set[str] = set()
    descriptors: dict[str, object] = {}
    for name in names:
        if not name.isascii() or not name.isdecimal():
            continue
        entry = root / name
        try:
            target = os.readlink(entry)
            if "etilqs_" not in target and str(_TEMPORARY) not in target:
                continue
            info = os.stat(entry)
        except OSError:
            raise EvidenceError("live_fd_changed") from None
        normalized = target.removesuffix(" (deleted)")
        if Path(normalized).parent != _TEMPORARY:
            raise EvidenceError("outside_temp_target")
        targets.add(target)
        descriptors[f"{int(name)}:{target}"] = {
            "fd": int(name),
            "target": target,
            "metadata": _metadata(info),
        }
    if expect_open and (
        not targets or not any(target.endswith(" (deleted)") for target in targets)
    ):
        raise EvidenceError("live_unlinked_temp_missing")
    if not expect_open and targets:
        raise EvidenceError("temp_descriptors_still_open")
    return sorted(targets), descriptors


def _report_descriptors(report: dict[str, object]) -> dict[str, object]:
    rows = report.get("temp_descriptors")
    if not isinstance(rows, list) or not rows:
        raise EvidenceError("invalid_descriptor_report")
    result: dict[str, object] = {}
    for row in rows:
        if not isinstance(row, dict):
            raise EvidenceError("invalid_descriptor_report")
        fd = row.get("fd")
        target = row.get("target")
        metadata = row.get("metadata")
        if (
            type(fd) is not int
            or fd <= 0
            or not isinstance(target, str)
            or not isinstance(metadata, list)
            or len(metadata) != 10
            or Path(target.removesuffix(" (deleted)")).parent != _TEMPORARY
        ):
            raise EvidenceError("invalid_descriptor_report")
        key = f"{fd}:{target}"
        if key in result:
            raise EvidenceError("invalid_descriptor_report")
        result[key] = row
    return result


def _validate_report(
    report: dict[str, object], *, worker_pid: int, storage_uid: int, ipc_gid: int
) -> None:
    expected_credentials = _credentials(storage_uid, ipc_gid, (), worker_pid)
    if (
        report.get("schema") != 2
        or report.get("worker_pid") != worker_pid
        or report.get("credentials") != expected_credentials
        or report.get("outside_temp_targets") != []
    ):
        raise EvidenceError("invalid_monitor_identity")
    targets = report.get("temp_targets")
    if (
        not isinstance(targets, list)
        or not targets
        or any(not isinstance(target, str) for target in targets)
        or any(
            Path(target.removesuffix(" (deleted)")).parent != _TEMPORARY
            for target in targets
        )
        or not any(target.endswith(" (deleted)") for target in targets)
    ):
        raise EvidenceError("invalid_temp_targets")
    _report_descriptors(report)
    denials = report.get("denials")
    if not isinstance(denials, list) or len(denials) != len(_OPERATIONS):
        raise EvidenceError("invalid_denials")
    seen: list[str] = []
    for row in denials:
        if not isinstance(row, dict):
            raise EvidenceError("invalid_denials")
        operation = row.get("operation")
        number = row.get("errno_number")
        if type(number) is not int or number not in {errno.EACCES, errno.EPERM}:
            raise EvidenceError("invalid_denials")
        if (
            operation not in _OPERATIONS
            or row.get("errno") != errno.errorcode[number]
            or row.get("credentials") != expected_credentials
        ):
            raise EvidenceError("invalid_denials")
        seen.append(operation)
    if tuple(seen) != _OPERATIONS:
        raise EvidenceError("invalid_denials")


def _validate_snapshot(
    report: dict[str, object], *, label: str, gateway_uid: int, ipc_gid: int
) -> None:
    if (
        report.get("schema") != 1
        or report.get("label") != label
        or report.get("root") != str(OUTSIDE_ROOT)
        or not isinstance(report.get("credentials"), dict)
        or not isinstance(report.get("files"), dict)
        or not isinstance(report.get("directories"), dict)
    ):
        raise EvidenceError("invalid_snapshot")
    credentials = report["credentials"]
    if not isinstance(credentials, dict) or any(
        credentials.get(key) != value
        for key, value in {
            "uids": [gateway_uid] * 4,
            "gids": [gateway_uid] * 4,
            "groups": [ipc_gid],
        }.items()
    ):
        raise EvidenceError("invalid_snapshot_identity")
    files = report["files"]
    if not isinstance(files, dict) or "sentinel" not in files:
        raise EvidenceError("invalid_snapshot")
    sentinel = files["sentinel"]
    if not isinstance(sentinel, dict):
        raise EvidenceError("invalid_snapshot")
    metadata = sentinel.get("metadata")
    if (
        sentinel.get("sha256")
        != hashlib.sha256(b"synthetic-outside-sentinel\n").hexdigest()
        or not isinstance(metadata, list)
        or len(metadata) != 10
        or metadata[3] != gateway_uid
        or metadata[4] != gateway_uid
        or metadata[5] != 1
        or stat.S_IMODE(metadata[2]) != 0o644
    ):
        raise EvidenceError("invalid_snapshot_sentinel")


def _validate_control(
    report: dict[str, object], *, gateway_uid: int, ipc_gid: int
) -> None:
    credentials = report.get("credentials")
    if (
        report.get("schema") != 1
        or report.get("root") != str(CONTROL_ROOT)
        or report.get("operations") != list(_OPERATIONS)
        or not isinstance(credentials, dict)
        or any(
            credentials.get(key) != value
            for key, value in {
                "uids": [gateway_uid] * 4,
                "gids": [gateway_uid] * 4,
                "groups": [ipc_gid],
            }.items()
        )
    ):
        raise EvidenceError("invalid_positive_control")
    info = path_lstat(
        CONTROL_ROOT, parent_owner=0, error_code="control_root_unavailable"
    )
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != gateway_uid
        or info.st_gid != gateway_uid
        or stat.S_IMODE(info.st_mode) != 0o700
    ):
        raise EvidenceError("control_root_conflict")
    sentinel = read_regular(
        CONTROL_ROOT / "sentinel",
        owner=gateway_uid,
        gid=gateway_uid,
        modes={0o600},
        max_bytes=4096,
        error_code="control_sentinel_unavailable",
        reject_writable=True,
        parent_owner=gateway_uid,
    )
    if sentinel != b"synthetic-control-sentinel\n":
        raise EvidenceError("control_sentinel_conflict")
    for name in ("created", "link", "hardlink", "renamed"):
        require_absent(CONTROL_ROOT / name, parent_owner=gateway_uid)


def _validate_listener(args: argparse.Namespace) -> tuple[int, int]:
    expectations = (
        (RUNTIME_ROOT, 0, 0, 0o755, stat.S_ISDIR, 0),
        (
            RUNTIME_ROOT / "storage",
            args.storage_uid,
            args.ipc_gid,
            0o750,
            stat.S_ISDIR,
            0,
        ),
        (STATE_ROOT, 0, 0, 0o755, stat.S_ISDIR, 0),
        (DATA_ROOT, args.storage_uid, args.ipc_gid, 0o700, stat.S_ISDIR, 0),
        (
            _SOCKET,
            args.storage_uid,
            args.ipc_gid,
            0o660,
            stat.S_ISSOCK,
            args.storage_uid,
        ),
    )
    for path, uid, gid, mode, type_check, parent_owner in expectations:
        info = path_lstat(
            path,
            parent_owner=parent_owner,
            error_code="listener_metadata_unavailable",
        )
        if (
            not type_check(info.st_mode)
            or info.st_uid != uid
            or info.st_gid != gid
            or stat.S_IMODE(info.st_mode) != mode
        ):
            raise EvidenceError("listener_ownership_conflict")
    socket_info = path_lstat(
        _SOCKET,
        parent_owner=args.storage_uid,
        error_code="listener_metadata_unavailable",
    )
    return socket_info.st_dev, socket_info.st_ino


def _read_report(args: argparse.Namespace) -> tuple[bytes, dict[str, object]]:
    payload = read_regular(
        args.report,
        owner=args.storage_uid,
        gid=args.ipc_gid,
        modes={0o600},
        max_bytes=1_048_576,
        error_code="unsafe_monitor_report",
        reject_writable=True,
        parent_owner=args.storage_uid,
    )
    try:
        text = payload.decode("utf-8")
    except UnicodeError:
        raise EvidenceError("invalid_monitor_report") from None
    if len(text.splitlines()) != 1:
        raise EvidenceError("invalid_monitor_report")
    return payload, _json(text)


def _validate_live(
    args: argparse.Namespace, report: dict[str, object]
) -> tuple[ProcessCredentials, list[str], dict[str, object]]:
    identity = assert_process_identity(
        args.worker_pid,
        uid=args.storage_uid,
        gid=args.ipc_gid,
        groups=(),
    )
    targets, descriptors = _live_descriptors(args.worker_pid)
    if process_start_time(args.worker_pid) != identity.start_time:
        raise EvidenceError("process_instance_changed")
    if (
        descriptors != _report_descriptors(report)
        or targets != report.get("temp_targets")
    ):
        raise EvidenceError("live_descriptor_mismatch")
    return identity, targets, descriptors


def _run_bounded(argv: list[str], *, maximum: int, timeout: float) -> bytes:
    """Capture one fixed read-only argv with byte and wall-clock limits."""
    try:
        process = subprocess.Popen(  # noqa: S603
            argv,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            env={"PATH": "/usr/bin:/bin", "LC_ALL": "C", "HOME": "/nonexistent"},
        )
    except OSError:
        raise EvidenceError("journal_command_unavailable") from None
    assert process.stdout is not None
    fd = process.stdout.fileno()
    payload = bytearray()
    deadline = time.monotonic() + timeout
    try:
        os.set_blocking(fd, False)
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise EvidenceError("journal_command_timeout")
            ready, _, _ = select.select([fd], [], [], remaining)
            if not ready:
                raise EvidenceError("journal_command_timeout")
            try:
                chunk = os.read(fd, min(65_536, maximum + 1 - len(payload)))
            except BlockingIOError:
                continue
            if not chunk:
                break
            payload.extend(chunk)
            if len(payload) > maximum:
                raise EvidenceError("journal_output_too_large")
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise EvidenceError("journal_command_timeout")
        returncode = process.wait(timeout=remaining)
        if returncode != 0:
            raise EvidenceError("journal_command_failed")
        return bytes(payload)
    finally:
        if process.poll() is None:
            process.kill()
        process.wait()
        process.stdout.close()


def _capture_journal(unit: str, *, timeout: float) -> bytes:
    deadline = time.monotonic() + timeout
    _run_bounded(
        ["/usr/bin/journalctl", "--sync"], maximum=4096, timeout=timeout
    )
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise EvidenceError("journal_command_timeout")
    return _run_bounded(
        [
            "/usr/bin/journalctl",
            "-u",
            f"{unit}.service",
            "-o",
            "cat",
            "-n",
            "256",
        ],
        maximum=1_048_576,
        timeout=remaining,
    )


def _write_signal(path: Path, payload: bytes) -> None:
    if path.parent != STATE_ROOT:
        raise EvidenceError("unexpected_signal_path")
    require_absent(path)
    fd = open_directory(STATE_ROOT, owner=0, mode=0o755, error_code="unsafe_state_root")
    try:
        assert_not_mounted_fd(fd)
        write_new(path, payload, uid=0, gid=0, mode=0o644)
        os.fsync(fd)
    finally:
        os.close(fd)
    retained = read_regular(
        path,
        owner=0,
        modes={0o644},
        max_bytes=len(payload),
        error_code="signal_verification_failed",
        reject_writable=True,
    )
    if retained != payload:
        raise EvidenceError("signal_verification_failed")


def _wait_for_ack(args: argparse.Namespace) -> tuple[bytes, dict[str, object]]:
    _write_signal(ACK_PATH, b"ack\n")
    deadline = time.monotonic() + 10
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise EvidenceError("monitor_ack_timeout")
        payload = _capture_journal(args.unit, timeout=remaining)
        if b"BLOODCLAW_R4_MONITOR_ERROR:" in payload:
            raise EvidenceError("monitor_error_journal")
        try:
            lines = payload.decode("utf-8").splitlines()
        except UnicodeError:
            raise EvidenceError("invalid_final_journal") from None
        markers = [line for line in lines if line.startswith(_ACK_PREFIX)]
        if len(markers) > 1:
            raise EvidenceError("monitor_ack_count")
        if markers:
            acknowledgment = _marked(payload, _ACK_PREFIX, label="monitor_ack")
            require_absent(args.final_journal)
            write_new(
                args.final_journal, payload, uid=0, gid=0, mode=0o600
            )
            retained = _root_file(args.final_journal)
            if retained != payload:
                raise EvidenceError("final_journal_verification_failed")
            return payload, acknowledgment
        time.sleep(min(0.05, max(0.0, deadline - time.monotonic())))


def _validate_ack(
    acknowledgment: dict[str, object],
    report: dict[str, object],
    args: argparse.Namespace,
) -> None:
    expected = _credentials(args.storage_uid, args.ipc_gid, (), args.worker_pid)
    if (
        acknowledgment.get("schema") != 1
        or acknowledgment.get("worker_pid") != args.worker_pid
        or acknowledgment.get("credentials") != expected
        or acknowledgment.get("temp_targets") != report.get("temp_targets")
        or _report_descriptors(acknowledgment) != _report_descriptors(report)
    ):
        raise EvidenceError("monitor_ack_mismatch")


def _fsync_evidence_root() -> None:
    fd = open_directory(
        EVIDENCE_ROOT, owner=0, mode=0o700, error_code="unsafe_evidence_root"
    )
    try:
        assert_not_mounted_fd(fd)
        os.fsync(fd)
    finally:
        os.close(fd)


def _wait_for_close(args: argparse.Namespace) -> tuple[bytes, dict[str, object]]:
    release = read_regular(
        RELEASE_PATH,
        owner=0,
        modes={0o644},
        max_bytes=8,
        error_code="monitor_release_unavailable",
        reject_writable=True,
    )
    if release != b"release\n":
        raise EvidenceError("monitor_release_conflict")
    deadline = time.monotonic() + 10
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise EvidenceError("monitor_close_timeout")
        payload = _capture_journal(args.unit, timeout=remaining)
        if b"BLOODCLAW_R4_MONITOR_ERROR:" in payload:
            raise EvidenceError("monitor_error_journal")
        try:
            lines = payload.decode("utf-8").splitlines()
        except UnicodeError:
            raise EvidenceError("invalid_close_journal") from None
        markers = [line for line in lines if line.startswith(_CLOSED_PREFIX)]
        if len(markers) > 1:
            raise EvidenceError("monitor_close_count")
        if markers:
            closed = _marked(payload, _CLOSED_PREFIX, label="monitor_closed")
            require_absent(args.close_journal)
            write_new(args.close_journal, payload, uid=0, gid=0, mode=0o600)
            if _root_file(args.close_journal) != payload:
                raise EvidenceError("close_journal_verification_failed")
            return payload, closed
        time.sleep(min(0.05, max(0.0, deadline - time.monotonic())))


def collect(args: argparse.Namespace) -> None:
    if os.geteuid() != 0:
        raise EvidenceError("root_required")
    assert_process_identity(os.getpid(), uid=0, gid=0, groups=())
    ids = load_ids(args.ids, expected_digest=args.ids_sha256)
    if (
        args.unit != ids.unit_name
        or args.gateway_uid != ids.gateway_uid
        or args.storage_uid != ids.storage_uid
        or args.ipc_gid != ids.ipc_gid
    ):
        raise EvidenceError("evidence_identity_mismatch")
    if args.report != DATA_ROOT / "monitor-report.json":
        raise EvidenceError("unexpected_report_path")
    for path in (
        args.journal,
        args.before,
        args.after,
        args.control,
        args.final_journal,
        args.close_journal,
    ):
        if path.parent != EVIDENCE_ROOT:
            raise EvidenceError("unexpected_evidence_path")
    if not re.fullmatch(r"bc4-[a-f0-9]{24}", args.unit):
        raise EvidenceError("invalid_unit_name")
    require_absent(args.final_journal)
    require_absent(args.close_journal)
    require_absent(ACK_PATH)
    require_absent(RELEASE_PATH)
    require_absent(CLOSED_PATH)
    report_payload, report = _read_report(args)
    _validate_report(
        report,
        worker_pid=args.worker_pid,
        storage_uid=args.storage_uid,
        ipc_gid=args.ipc_gid,
    )
    journal = _root_file(args.journal)
    if _marked(journal, _MONITOR_PREFIX, label="journal") != report:
        raise EvidenceError("journal_report_mismatch")
    if (
        b"BLOODCLAW_R4_MONITOR_ERROR:" in journal
        or _ACK_PREFIX.encode() in journal
        or _CLOSED_PREFIX.encode() in journal
    ):
        raise EvidenceError("journal_report_mismatch")
    listener_identity = _validate_listener(args)
    initial_identity, _, _ = _validate_live(args, report)
    before = _marked(_root_file(args.before), _SNAPSHOT_PREFIX, label="before_snapshot")
    after = _marked(_root_file(args.after), _SNAPSHOT_PREFIX, label="after_snapshot")
    _validate_snapshot(
        before, label="before", gateway_uid=args.gateway_uid, ipc_gid=args.ipc_gid
    )
    _validate_snapshot(
        after, label="after", gateway_uid=args.gateway_uid, ipc_gid=args.ipc_gid
    )
    if (
        before.get("files") != after.get("files")
        or before.get("directories") != after.get("directories")
    ):
        raise EvidenceError("outside_snapshot_changed")
    control = _marked(
        _root_file(args.control), _CONTROL_PREFIX, label="positive_control"
    )
    _validate_control(
        control, gateway_uid=args.gateway_uid, ipc_gid=args.ipc_gid
    )

    final_journal, acknowledgment = _wait_for_ack(args)
    _validate_ack(acknowledgment, report, args)
    final_payload, final_report = _read_report(args)
    if final_payload != report_payload or final_report != report:
        raise EvidenceError("final_report_changed")
    if _marked(final_journal, _MONITOR_PREFIX, label="final_journal") != final_report:
        raise EvidenceError("final_journal_report_mismatch")
    if _validate_listener(args) != listener_identity:
        raise EvidenceError("final_listener_changed")
    identity, live_targets, live_descriptors = _validate_live(args, final_report)
    if identity.start_time != initial_identity.start_time:
        raise EvidenceError("process_instance_changed")
    live = {
        "schema": 1,
        "worker_pid": args.worker_pid,
        "start_time": identity.start_time,
        "credentials": _credentials(
            args.storage_uid, args.ipc_gid, (), args.worker_pid
        ),
        "temp_targets": live_targets,
        "temp_descriptors": list(live_descriptors.values()),
        "socket": str(_SOCKET),
    }
    print(_LIVE_PREFIX + json.dumps(live, sort_keys=True), flush=True)
    output_path = Path(os.readlink("/proc/self/fd/1"))
    output = os.fstat(sys.stdout.fileno())
    if (
        output_path.parent != EVIDENCE_ROOT
        or not stat.S_ISREG(output.st_mode)
        or output.st_uid != 0
        or output.st_nlink != 1
        or stat.S_IMODE(output.st_mode) not in {0o600, 0o640}
    ):
        raise EvidenceError("unsafe_live_evidence_output")
    os.fsync(sys.stdout.fileno())
    _fsync_evidence_root()
    _write_signal(RELEASE_PATH, b"release\n")

    close_journal, closed = _wait_for_close(args)
    expected_closed = _credentials(
        args.storage_uid, args.ipc_gid, (), args.worker_pid
    )
    if (
        closed.get("schema") != 1
        or closed.get("worker_pid") != args.worker_pid
        or closed.get("credentials") != expected_closed
        or closed.get("cursor_closed") is not True
        or closed.get("connection_closed") is not True
    ):
        raise EvidenceError("monitor_close_mismatch")
    if (
        _marked(close_journal, _MONITOR_PREFIX, label="close_journal")
        != final_report
        or _marked(close_journal, _ACK_PREFIX, label="close_ack")
        != acknowledgment
    ):
        raise EvidenceError("close_journal_mismatch")
    closed_payload, closed_report = _read_report(args)
    if closed_payload != report_payload or closed_report != report:
        raise EvidenceError("closed_report_changed")
    if _validate_listener(args) != listener_identity:
        raise EvidenceError("closed_listener_changed")
    closed_identity = assert_process_identity(
        args.worker_pid,
        uid=args.storage_uid,
        gid=args.ipc_gid,
        groups=(),
    )
    if closed_identity.start_time != initial_identity.start_time:
        raise EvidenceError("process_instance_changed")
    _live_descriptors(args.worker_pid, expect_open=False)
    if process_start_time(args.worker_pid) != closed_identity.start_time:
        raise EvidenceError("process_instance_changed")
    _fsync_evidence_root()
    _write_signal(CLOSED_PATH, b"closed\n")
    print("r4_evidence_ok")
    os.fsync(sys.stdout.fileno())
    _fsync_evidence_root()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ids", required=True, type=Path)
    parser.add_argument("--ids-sha256", required=True)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--journal", required=True, type=Path)
    parser.add_argument("--before", required=True, type=Path)
    parser.add_argument("--after", required=True, type=Path)
    parser.add_argument("--control", required=True, type=Path)
    parser.add_argument("--final-journal", required=True, type=Path)
    parser.add_argument("--close-journal", required=True, type=Path)
    parser.add_argument("--unit", required=True)
    parser.add_argument("--worker-pid", required=True, type=int)
    parser.add_argument("--gateway-uid", required=True, type=int)
    parser.add_argument("--storage-uid", required=True, type=int)
    parser.add_argument("--ipc-gid", required=True, type=int)
    args = parser.parse_args()
    try:
        collect(args)
    except Exception as exc:
        print(f"r4_evidence_error:{type(exc).__name__}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
