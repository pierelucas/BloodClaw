"""Read-only target preflight and retained-helper post-cleanup verification."""

from __future__ import annotations

import argparse
import os
import stat
from pathlib import Path

from common import (
    APPROVAL_ROOT,
    EVIDENCE_ROOT,
    RETAINED_SOURCE_ROOT,
    REVIEW_LOG_ROOT,
    ROGUE_SOCKET_RECORD,
    RUNTIME_ROOT,
    SOURCE_ROOT,
    STATE_ROOT,
    TEMP_ROOT,
    WORKER_ROOT,
    EvidenceError,
    Ids,
    assert_identities_absent,
    load_ids,
    open_directory,
    path_lstat,
    quarantine_path,
    read_regular,
    require_absent,
    verify_source,
)
from mount_guard import MountGuardError, assert_not_mounted_fd


def unit_path(ids: Ids) -> Path:
    return Path("/etc/systemd/system") / f"{ids.unit_name}.service"


def _require_directory(path: Path, *, mode: int) -> None:
    info = path_lstat(path, error_code="unsafe_directory")
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != 0
        or stat.S_IMODE(info.st_mode) != mode
    ):
        raise EvidenceError("unsafe_directory")
    fd = open_directory(path, owner=0, mode=mode, error_code="unsafe_directory")
    try:
        assert_not_mounted_fd(fd)
    finally:
        os.close(fd)


def _require_empty_directory(path: Path, *, mode: int) -> None:
    _require_directory(path, mode=mode)
    fd = open_directory(path, owner=0, mode=mode, error_code="unsafe_directory")
    try:
        if os.listdir(fd):
            raise EvidenceError("target_not_fresh")
    finally:
        os.close(fd)


def _check_retained_absence(ids: Ids) -> None:
    for path in (RUNTIME_ROOT, STATE_ROOT, SOURCE_ROOT, WORKER_ROOT, unit_path(ids)):
        require_absent(path)
    for root in (RUNTIME_ROOT, STATE_ROOT, SOURCE_ROOT, WORKER_ROOT):
        _require_directory(quarantine_path(root, ids), mode=0o755)
    retained_unit = quarantine_path(unit_path(ids), ids)
    read_regular(
        retained_unit,
        owner=0,
        modes={0o644},
        max_bytes=65_536,
        error_code="unsafe_retained_unit",
        reject_writable=True,
    )


def check_target(
    ids: Ids,
    source_root: Path,
    *,
    manifest_digest: str,
    expect_absent: bool,
) -> dict[str, str]:
    """Validate identity, exact files, mounts, processes, and target state."""
    assert_identities_absent(ids)
    _require_directory(APPROVAL_ROOT, mode=0o755)
    _require_directory(EVIDENCE_ROOT, mode=0o700)
    _require_directory(REVIEW_LOG_ROOT, mode=0o700)
    _require_directory(TEMP_ROOT, mode=0o700)
    if expect_absent:
        if source_root != RETAINED_SOURCE_ROOT:
            raise EvidenceError("unexpected_retained_source_root")
        package_hashes = verify_source(
            source_root,
            expected_manifest_digest=manifest_digest,
            exact=True,
        )
        _check_retained_absence(ids)
        return package_hashes
    if source_root != SOURCE_ROOT:
        raise EvidenceError("unexpected_source_root")
    package_hashes = verify_source(
        source_root,
        expected_manifest_digest=manifest_digest,
        exact=True,
    )
    unit = unit_path(ids)
    for path in (RUNTIME_ROOT, STATE_ROOT, WORKER_ROOT, unit):
        require_absent(path)
    for path in (
        RETAINED_SOURCE_ROOT,
        ROGUE_SOCKET_RECORD,
        APPROVAL_ROOT / "unit.sha256",
        APPROVAL_ROOT / "cleanup-plan.json",
        APPROVAL_ROOT / "rogue.pid",
        APPROVAL_ROOT / "rogue-server.pid",
    ):
        require_absent(path)
    for root in (RUNTIME_ROOT, STATE_ROOT, WORKER_ROOT, SOURCE_ROOT, unit):
        require_absent(quarantine_path(root, ids))
    _require_empty_directory(EVIDENCE_ROOT, mode=0o700)
    _require_empty_directory(TEMP_ROOT, mode=0o700)
    return package_hashes


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ids", required=True, type=Path)
    parser.add_argument("--ids-sha256", required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--source-root", type=Path, default=SOURCE_ROOT)
    parser.add_argument("--expect-absent", action="store_true")
    args = parser.parse_args()
    try:
        ids = load_ids(args.ids, expected_digest=args.ids_sha256)
        check_target(
            ids,
            args.source_root,
            manifest_digest=args.manifest_sha256,
            expect_absent=args.expect_absent,
        )
    except (EvidenceError, MountGuardError) as exc:
        print(f"r4_preflight_error:{exc}")
        return 1
    except Exception as exc:
        print(f"r4_preflight_error:{type(exc).__name__}")
        return 1
    print("r4_absent_ok" if args.expect_absent else "r4_preflight_ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
