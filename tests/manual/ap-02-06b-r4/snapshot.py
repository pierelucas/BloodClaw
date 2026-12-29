"""Gateway-owned, no-atime raw outside-tree snapshot emitter."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

from common import (
    OUTSIDE_ROOT,
    EvidenceError,
    assert_process_identity,
    read_regular,
    scan_tree,
)

_PREFIX = "BLOODCLAW_R4_SNAPSHOT="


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


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--outside-root", type=Path, default=OUTSIDE_ROOT)
    parser.add_argument("--gateway-uid", required=True, type=int)
    parser.add_argument("--gateway-gid", required=True, type=int)
    parser.add_argument("--ipc-gid", required=True, type=int)
    parser.add_argument("--label", required=True, choices=("before", "after"))
    args = parser.parse_args()
    try:
        if args.outside_root != OUTSIDE_ROOT or args.gateway_uid != args.gateway_gid:
            raise EvidenceError("unexpected_snapshot_configuration")
        credentials = assert_process_identity(
            os.getpid(),
            uid=args.gateway_uid,
            gid=args.gateway_gid,
            groups=(args.ipc_gid,),
        )
        first = scan_tree(
            args.outside_root,
            owner=args.gateway_uid,
            mode=0o755,
            reject_writable=True,
        )
        files: dict[str, object] = {}
        for relative, info in sorted(first.files.items()):
            payload = read_regular(
                args.outside_root / relative,
                owner=args.gateway_uid,
                gid=args.gateway_gid,
                modes={0o644},
                max_bytes=1_048_576,
                error_code="snapshot_file_unavailable",
                reject_writable=True,
                parent_owner=args.gateway_uid,
            )
            files[relative] = {
                "sha256": hashlib.sha256(payload).hexdigest(),
                "metadata": _metadata(info),
            }
        second = scan_tree(
            args.outside_root,
            owner=args.gateway_uid,
            mode=0o755,
            reject_writable=True,
        )
        if {key: _metadata(value) for key, value in first.files.items()} != {
            key: _metadata(value) for key, value in second.files.items()
        } or {key: _metadata(value) for key, value in first.directories.items()} != {
            key: _metadata(value) for key, value in second.directories.items()
        }:
            raise EvidenceError("snapshot_changed_during_read")
        report = {
            "schema": 1,
            "label": args.label,
            "root": str(args.outside_root),
            "credentials": {
                "pid": credentials.pid,
                "uids": credentials.uids,
                "gids": credentials.gids,
                "groups": credentials.groups,
            },
            "files": files,
            "directories": {
                key: _metadata(value)
                for key, value in sorted(second.directories.items())
            },
        }
    except Exception as exc:
        print(f"r4_snapshot_error:{type(exc).__name__}")
        return 1
    print(_PREFIX + json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
