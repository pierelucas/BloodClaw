"""Read-only verification immediately before each approved worker start."""

from __future__ import annotations

import argparse
import hashlib
import os
import stat
from pathlib import Path

from common import (
    ACK_PATH,
    APPROVAL_ROOT,
    CLOSED_PATH,
    CONTROL_ROOT,
    DATA_ROOT,
    OUTSIDE_ROOT,
    RELEASE_PATH,
    RUNTIME_ROOT,
    SOURCE_ROOT,
    STATE_ROOT,
    WORKER_ROOT,
    EvidenceError,
    Ids,
    load_ids,
    open_directory,
    path_lstat,
    process_rows,
    read_regular,
    require_absent,
    verify_source,
    verify_worker,
)
from mount_guard import assert_not_mounted_fd
from provision import _unit, _verify_identities

SOCKET = RUNTIME_ROOT / "storage" / "storage.sock"
DONE = DATA_ROOT / ".monitor-done"
REPORT = DATA_ROOT / "monitor-report.json"


def _directory(path: Path, *, uid: int, gid: int, mode: int) -> None:
    info = path_lstat(path, error_code="runtime_directory_unavailable")
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != uid
        or info.st_gid != gid
        or stat.S_IMODE(info.st_mode) != mode
    ):
        raise EvidenceError("runtime_directory_conflict")
    fd = open_directory(
        path, owner=uid, mode=mode, error_code="runtime_directory_unavailable"
    )
    try:
        assert_not_mounted_fd(fd)
    finally:
        os.close(fd)


def _entries(path: Path, *, uid: int, mode: int) -> set[str]:
    fd = open_directory(
        path, owner=uid, mode=mode, error_code="runtime_directory_unavailable"
    )
    try:
        assert_not_mounted_fd(fd)
        return set(os.listdir(fd))
    finally:
        os.close(fd)


def _file(
    path: Path,
    *,
    uid: int,
    gid: int,
    mode: int,
    parent_owner: int,
    max_bytes: int,
) -> bytes:
    return read_regular(
        path,
        owner=uid,
        gid=gid,
        modes={mode},
        max_bytes=max_bytes,
        error_code="runtime_file_unavailable",
        reject_writable=True,
        parent_owner=parent_owner,
    )


def check_runtime(
    ids: Ids, source_root: Path, *, manifest_digest: str, restart: bool
) -> None:
    if os.geteuid() != 0 or source_root != SOURCE_ROOT:
        raise EvidenceError("runtime_preflight_required")
    package_hashes = verify_source(
        source_root, expected_manifest_digest=manifest_digest, exact=True
    )
    verify_worker(WORKER_ROOT, package_hashes)
    _verify_identities(ids)
    allowed = set(ids.all_ids)
    for row in process_rows():
        if {*row.uids, *row.gids, *row.groups} & allowed:
            raise EvidenceError("process_conflict")
    _directory(RUNTIME_ROOT, uid=0, gid=0, mode=0o755)
    _directory(
        RUNTIME_ROOT / "storage",
        uid=ids.storage_uid,
        gid=ids.ipc_gid,
        mode=0o750,
    )
    _directory(STATE_ROOT, uid=0, gid=0, mode=0o755)
    _directory(DATA_ROOT, uid=ids.storage_uid, gid=ids.ipc_gid, mode=0o700)
    _directory(OUTSIDE_ROOT, uid=ids.gateway_uid, gid=ids.gateway_uid, mode=0o755)
    _directory(CONTROL_ROOT, uid=ids.gateway_uid, gid=ids.gateway_uid, mode=0o700)
    if _file(
        OUTSIDE_ROOT / "sentinel",
        uid=ids.gateway_uid,
        gid=ids.gateway_uid,
        mode=0o644,
        parent_owner=ids.gateway_uid,
        max_bytes=4096,
    ) != b"synthetic-outside-sentinel\n":
        raise EvidenceError("outside_sentinel_conflict")
    if _file(
        CONTROL_ROOT / "sentinel",
        uid=ids.gateway_uid,
        gid=ids.gateway_uid,
        mode=0o600,
        parent_owner=ids.gateway_uid,
        max_bytes=4096,
    ) != b"synthetic-control-sentinel\n":
        raise EvidenceError("control_sentinel_conflict")
    unit = Path("/etc/systemd/system") / f"{ids.unit_name}.service"
    unit_payload = _file(
        unit, uid=0, gid=0, mode=0o644, parent_owner=0, max_bytes=65_536
    )
    if unit_payload != _unit(ids):
        raise EvidenceError("unit_content_mismatch")
    record = _file(
        APPROVAL_ROOT / "unit.sha256",
        uid=0,
        gid=0,
        mode=0o600,
        parent_owner=0,
        max_bytes=4096,
    )
    try:
        lines = record.decode("utf-8").splitlines()
    except UnicodeError:
        raise EvidenceError("unit_record_invalid") from None
    if len(lines) != 1:
        raise EvidenceError("unit_record_invalid")
    digest, separator, name = lines[0].partition("  ")
    if (
        not separator
        or name != str(unit)
        or digest != hashlib.sha256(unit_payload).hexdigest()
    ):
        raise EvidenceError("unit_digest_mismatch")
    require_absent(SOCKET, parent_owner=ids.storage_uid)
    if _entries(RUNTIME_ROOT, uid=0, mode=0o755) != {"storage"}:
        raise EvidenceError("runtime_state_not_fresh")
    if _entries(RUNTIME_ROOT / "storage", uid=ids.storage_uid, mode=0o750):
        raise EvidenceError("runtime_state_not_fresh")
    expected_state = {"data", "outside", "control"}
    if restart:
        expected_state |= {".monitor-ack", ".monitor-release", ".monitor-closed"}
    if _entries(STATE_ROOT, uid=0, mode=0o755) != expected_state:
        raise EvidenceError("runtime_state_not_fresh")
    if _entries(OUTSIDE_ROOT, uid=ids.gateway_uid, mode=0o755) != {"sentinel"}:
        raise EvidenceError("outside_state_not_fresh")
    if _entries(CONTROL_ROOT, uid=ids.gateway_uid, mode=0o700) != {"sentinel"}:
        raise EvidenceError("control_state_not_fresh")
    data_entries = _entries(DATA_ROOT, uid=ids.storage_uid, mode=0o700)
    if restart:
        required_data = {
            ".monitor-done",
            "monitor-report.json",
            ".tmp",
            "gateway.sqlite",
        }
        if not required_data <= data_entries:
            raise EvidenceError("runtime_state_not_fresh")
        for name in ("outside-link", "outside-hardlink", "outside-renamed"):
            require_absent(DATA_ROOT / name, parent_owner=ids.storage_uid)
        if _file(
            DONE,
            uid=ids.storage_uid,
            gid=ids.ipc_gid,
            mode=0o600,
            parent_owner=ids.storage_uid,
            max_bytes=4,
        ) != b"ok\n":
            raise EvidenceError("monitor_done_conflict")
        _file(
            REPORT,
            uid=ids.storage_uid,
            gid=ids.ipc_gid,
            mode=0o600,
            parent_owner=ids.storage_uid,
            max_bytes=1_048_576,
        )
        if _file(
            ACK_PATH, uid=0, gid=0, mode=0o644, parent_owner=0, max_bytes=4
        ) != b"ack\n":
            raise EvidenceError("monitor_ack_conflict")
        if _file(
            RELEASE_PATH, uid=0, gid=0, mode=0o644, parent_owner=0, max_bytes=8
        ) != b"release\n":
            raise EvidenceError("monitor_release_conflict")
        if _file(
            CLOSED_PATH, uid=0, gid=0, mode=0o644, parent_owner=0, max_bytes=7
        ) != b"closed\n":
            raise EvidenceError("monitor_closed_conflict")
    else:
        if data_entries:
            raise EvidenceError("runtime_state_not_fresh")
        require_absent(DONE, parent_owner=ids.storage_uid)
        require_absent(REPORT, parent_owner=ids.storage_uid)
        require_absent(ACK_PATH)
        require_absent(RELEASE_PATH)
        require_absent(CLOSED_PATH)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ids", required=True, type=Path)
    parser.add_argument("--ids-sha256", required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--source-root", type=Path, default=SOURCE_ROOT)
    parser.add_argument("--restart", action="store_true")
    args = parser.parse_args()
    try:
        ids = load_ids(args.ids, expected_digest=args.ids_sha256)
        check_runtime(
            ids,
            args.source_root,
            manifest_digest=args.manifest_sha256,
            restart=args.restart,
        )
    except Exception as exc:
        print(f"r4_runtime_error:{type(exc).__name__}")
        return 1
    print(f"r4_runtime_ok:{'restart' if args.restart else 'initial'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
