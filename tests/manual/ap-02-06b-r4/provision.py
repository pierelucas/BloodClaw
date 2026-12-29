"""One-shot privileged provisioning; never starts the worker or rolls back."""

from __future__ import annotations

import argparse
import grp
import hashlib
import os
import pwd
from pathlib import Path

from common import (
    ACK_PATH,
    APPROVAL_ROOT,
    CONTROL_ROOT,
    DATA_ROOT,
    GROUP_NAMES,
    OUTSIDE_ROOT,
    PACKAGE_RELATIVE,
    RELEASE_PATH,
    RETAINED_SOURCE_ROOT,
    RUNTIME_ROOT,
    SOURCE_HASHES,
    SOURCE_ROOT,
    STATE_ROOT,
    USER_NAMES,
    WORKER_ROOT,
    EvidenceError,
    Ids,
    load_ids,
    make_directory,
    read_regular,
    require_absent,
    run_checked,
    verify_source,
    verify_worker,
    write_new,
)
from preflight import check_target, unit_path


def _unit(ids: Ids) -> bytes:
    socket = RUNTIME_ROOT / "storage" / "storage.sock"
    done = DATA_ROOT / ".monitor-done"
    report = DATA_ROOT / "monitor-report.json"
    ack = ACK_PATH
    release = RELEASE_PATH
    worker = WORKER_ROOT
    return f"""[Unit]
Description=BloodClaw r4 disposable evidence worker

[Service]
Type=simple
User={USER_NAMES['storage']}
Group={GROUP_NAMES['ipc']}
SupplementaryGroups=
NoNewPrivileges=yes
CapabilityBoundingSet=
AmbientCapabilities=
RestrictAddressFamilies=AF_UNIX
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=no
UMask=0077
ReadOnlyPaths={worker}
ReadWritePaths={DATA_ROOT} {RUNTIME_ROOT / 'storage'} {OUTSIDE_ROOT} {CONTROL_ROOT}
InaccessiblePaths={APPROVAL_ROOT} {SOURCE_ROOT}
Environment=PYTHONPATH={worker}:{worker / 'src'}
Environment=PYTHONNOUSERSITE=1
Environment=BLOODCLAW_R4_MONITOR=1
Environment=BLOODCLAW_R4_SOCKET={socket}
Environment=BLOODCLAW_R4_DATA_ROOT={DATA_ROOT}
Environment=BLOODCLAW_R4_OUTSIDE_ROOT={OUTSIDE_ROOT}
Environment=BLOODCLAW_R4_DONE={done}
Environment=BLOODCLAW_R4_REPORT={report}
Environment=BLOODCLAW_R4_ACK={ack}
Environment=BLOODCLAW_R4_RELEASE={release}
Environment=BLOODCLAW_R4_GATEWAY_UID={ids.gateway_uid}
Environment=BLOODCLAW_R4_STORAGE_UID={ids.storage_uid}
Environment=BLOODCLAW_R4_WRONG_UID={ids.wrong_uid}
Environment=BLOODCLAW_R4_OTHER_UID={ids.other_uid}
Environment=BLOODCLAW_R4_IPC_GID={ids.ipc_gid}
ExecStart=/usr/bin/python3 -B -s -m bloodclaw.storage.launcher \
    --runtime-root {RUNTIME_ROOT} \
    --data-root {DATA_ROOT} \
    --gateway-uid {ids.gateway_uid} \
    --storage-uid {ids.storage_uid} \
    --ipc-gid {ids.ipc_gid}
MemoryMax=1G
TasksMax=64
Restart=no

[Install]
WantedBy=multi-user.target
""".encode()


def _create_identities(ids: Ids) -> None:
    for name, gid in (
        (GROUP_NAMES["gateway"], ids.gateway_uid),
        (GROUP_NAMES["ipc"], ids.ipc_gid),
        (GROUP_NAMES["wrong"], ids.wrong_uid),
        (GROUP_NAMES["other"], ids.other_uid),
    ):
        run_checked(
            ["/usr/sbin/groupadd", "-g", str(gid), name],
            action="groupadd",
        )
    for role in ("gateway", "storage", "wrong", "other"):
        argv = [
            "/usr/sbin/useradd",
            "-u",
            str(getattr(ids, f"{role}_uid")),
            "-g",
            str(ids.primary_gid(role)),
        ]
        supplementary = ids.supplementary_groups(role)
        if supplementary:
            argv.extend(["-G", ",".join(str(gid) for gid in supplementary)])
        argv.extend(
            [
                "-M",
                "-d",
                "/nonexistent",
                "-s",
                "/usr/sbin/nologin",
                USER_NAMES[role],
            ]
        )
        run_checked(argv, action="useradd")


def _verify_identities(ids: Ids) -> None:
    for role in ("gateway", "storage", "wrong", "other"):
        name = USER_NAMES[role]
        account = pwd.getpwnam(name)
        expected_uid = getattr(ids, f"{role}_uid")
        expected_gid = ids.primary_gid(role)
        expected_groups = {expected_gid, *ids.supplementary_groups(role)}
        if (
            account.pw_uid != expected_uid
            or account.pw_gid != expected_gid
            or set(os.getgrouplist(name, expected_gid)) != expected_groups
        ):
            raise EvidenceError("identity_verification_failed")
    for role, gid in (
        ("gateway", ids.gateway_uid),
        ("ipc", ids.ipc_gid),
        ("wrong", ids.wrong_uid),
        ("other", ids.other_uid),
    ):
        if grp.getgrnam(GROUP_NAMES[role]).gr_gid != gid:
            raise EvidenceError("identity_verification_failed")


def _read_source(path: Path) -> bytes:
    return read_regular(
        path,
        owner=0,
        modes={0o644},
        max_bytes=2_097_152,
        error_code="unsafe_source_file",
        reject_writable=True,
    )


def _create_copy(root: Path, payloads: dict[str, bytes]) -> None:
    require_absent(root)
    make_directory(root, uid=0, gid=0, mode=0o755)
    directories: set[str] = set()
    for relative in payloads:
        parent = Path(relative).parent
        while parent != Path("."):
            directories.add(parent.as_posix())
            parent = parent.parent
    for relative in sorted(directories, key=lambda value: (value.count("/"), value)):
        make_directory(root / relative, uid=0, gid=0, mode=0o755)
    for relative, payload in sorted(payloads.items()):
        write_new(root / relative, payload, uid=0, gid=0, mode=0o644)


def _retained_payloads(
    source_root: Path, package_hashes: dict[str, str]
) -> dict[str, bytes]:
    relatives = set(SOURCE_HASHES)
    relatives |= {
        (PACKAGE_RELATIVE / relative).as_posix()
        for relative in {*package_hashes, "MANIFEST.sha256"}
    }
    return {relative: _read_source(source_root / relative) for relative in relatives}


def _worker_payloads(source_root: Path) -> dict[str, bytes]:
    payloads = {
        relative: _read_source(source_root / relative)
        for relative in SOURCE_HASHES
        if relative.startswith("src/")
    }
    payloads["sitecustomize.py"] = _read_source(
        source_root / PACKAGE_RELATIVE / "sitecustomize.py"
    )
    if set(payloads) - set(SOURCE_HASHES) != {"sitecustomize.py"}:
        raise EvidenceError("worker_file_register_mismatch")
    return payloads


def provision(ids: Ids, source_root: Path, *, manifest_digest: str) -> None:
    if os.geteuid() != 0:
        raise EvidenceError("root_required")
    package_hashes = check_target(
        ids,
        source_root,
        manifest_digest=manifest_digest,
        expect_absent=False,
    )
    retained_payloads = _retained_payloads(source_root, package_hashes)
    worker_payloads = _worker_payloads(source_root)
    _create_identities(ids)
    _verify_identities(ids)
    make_directory(RUNTIME_ROOT, uid=0, gid=0, mode=0o755)
    make_directory(
        RUNTIME_ROOT / "storage",
        uid=ids.storage_uid,
        gid=ids.ipc_gid,
        mode=0o750,
    )
    make_directory(STATE_ROOT, uid=0, gid=0, mode=0o755)
    make_directory(DATA_ROOT, uid=ids.storage_uid, gid=ids.ipc_gid, mode=0o700)
    make_directory(OUTSIDE_ROOT, uid=ids.gateway_uid, gid=ids.gateway_uid, mode=0o755)
    make_directory(CONTROL_ROOT, uid=ids.gateway_uid, gid=ids.gateway_uid, mode=0o700)
    write_new(
        OUTSIDE_ROOT / "sentinel",
        b"synthetic-outside-sentinel\n",
        uid=ids.gateway_uid,
        gid=ids.gateway_uid,
        mode=0o644,
        parent_owner=ids.gateway_uid,
    )
    write_new(
        CONTROL_ROOT / "sentinel",
        b"synthetic-control-sentinel\n",
        uid=ids.gateway_uid,
        gid=ids.gateway_uid,
        mode=0o600,
        parent_owner=ids.gateway_uid,
    )
    _create_copy(WORKER_ROOT, worker_payloads)
    verify_worker(WORKER_ROOT, package_hashes)
    _create_copy(RETAINED_SOURCE_ROOT, retained_payloads)
    verify_source(
        RETAINED_SOURCE_ROOT,
        expected_manifest_digest=manifest_digest,
        exact=True,
    )
    unit = unit_path(ids)
    unit_payload = _unit(ids)
    write_new(unit, unit_payload, uid=0, gid=0, mode=0o644)
    digest = hashlib.sha256(unit_payload).hexdigest()
    write_new(
        APPROVAL_ROOT / "unit.sha256",
        f"{digest}  {unit}\n".encode(),
        uid=0,
        gid=0,
        mode=0o600,
    )
    run_checked(["/usr/bin/systemctl", "daemon-reload"], action="daemon_reload")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ids", required=True, type=Path)
    parser.add_argument("--ids-sha256", required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--source-root", type=Path, default=SOURCE_ROOT)
    args = parser.parse_args()
    try:
        ids = load_ids(args.ids, expected_digest=args.ids_sha256)
        provision(
            ids,
            args.source_root,
            manifest_digest=args.manifest_sha256,
        )
    except EvidenceError as exc:
        print(f"r4_provision_error:{exc}")
        return 1
    except Exception as exc:
        print(f"r4_provision_error:{type(exc).__name__}")
        return 1
    print("r4_provision_ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
