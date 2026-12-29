"""Individually approved, mount-checked quarantine for the disposable r4 target."""

from __future__ import annotations

import argparse
import grp
import hashlib
import json
import os
import pwd
import stat
from pathlib import Path
from typing import Callable

from common import (
    APPROVAL_ROOT,
    GROUP_NAMES,
    RETAINED_SOURCE_ROOT,
    ROGUE_SOCKET_RECORD,
    RUNTIME_ROOT,
    SOURCE_ROOT,
    STATE_ROOT,
    USER_NAMES,
    WORKER_ROOT,
    EvidenceError,
    Ids,
    MissingEvidenceError,
    load_ids,
    open_directory,
    path_lstat,
    process_rows,
    quarantine_path,
    read_regular,
    require_absent,
    run_checked,
    verify_source,
    verify_worker,
    write_new,
)
from mount_guard import MountGuardError, Runner, assert_not_mounted_fd, default_runner
from provision import _unit, _verify_identities


class CleanupError(RuntimeError):
    """Cleanup state is unsafe or ambiguous."""


Rename = Callable[..., None]


def _same_inode(first: os.stat_result, second: os.stat_result) -> bool:
    return (first.st_dev, first.st_ino) == (second.st_dev, second.st_ino)


def assert_tree_safe(
    root: Path,
    ids: Ids,
    *,
    runner: Runner = default_runner,
    allow_socket: bool = False,
    socket_identity: tuple[int, int] | None = None,
) -> None:
    """Inspect every opened node without following links or crossing mounts."""
    allowed_uids = {0, *ids.all_uids}
    allowed_gids = {0, *ids.all_ids}
    root_fd = -1
    try:
        root_fd = open_directory(
            root, owner=0, mode=0o755, error_code="unsafe_cleanup_root"
        )
        assert_not_mounted_fd(root_fd, runner=runner)

        def walk(fd: int, prefix: str = "") -> None:
            try:
                names = os.listdir(fd)
            except OSError:
                raise CleanupError("tree_unavailable") from None
            for name in names:
                if name in {"", ".", ".."} or "/" in name or "\x00" in name:
                    raise CleanupError("unsafe_tree_entry")
                relative = f"{prefix}/{name}" if prefix else name
                try:
                    info = os.stat(name, dir_fd=fd, follow_symlinks=False)
                except OSError:
                    raise CleanupError("tree_unavailable") from None
                if (
                    stat.S_ISLNK(info.st_mode)
                    or info.st_uid not in allowed_uids
                    or info.st_gid not in allowed_gids
                    or stat.S_IMODE(info.st_mode) & 0o022
                ):
                    raise CleanupError("unsafe_tree_entry")
                if stat.S_ISREG(info.st_mode):
                    if info.st_nlink != 1:
                        raise CleanupError("link_count_conflict")
                    try:
                        child = os.open(
                            name,
                            os.O_RDONLY
                            | os.O_NOFOLLOW
                            | os.O_NONBLOCK
                            | os.O_CLOEXEC
                            | os.O_NOATIME,
                            dir_fd=fd,
                        )
                        try:
                            assert_not_mounted_fd(child, runner=runner)
                            if not _same_inode(info, os.fstat(child)):
                                raise CleanupError("tree_inode_changed")
                        finally:
                            os.close(child)
                    except CleanupError:
                        raise
                    except MountGuardError as exc:
                        raise CleanupError(str(exc)) from None
                    except OSError:
                        raise CleanupError("tree_unavailable") from None
                elif stat.S_ISDIR(info.st_mode):
                    try:
                        child = os.open(
                            name,
                            os.O_RDONLY
                            | os.O_DIRECTORY
                            | os.O_NOFOLLOW
                            | os.O_CLOEXEC
                            | os.O_NOATIME,
                            dir_fd=fd,
                        )
                        try:
                            assert_not_mounted_fd(child, runner=runner)
                            if not _same_inode(info, os.fstat(child)):
                                raise CleanupError("tree_inode_changed")
                            walk(child, relative)
                            current = os.stat(name, dir_fd=fd, follow_symlinks=False)
                            if not _same_inode(info, current):
                                raise CleanupError("tree_inode_changed")
                        finally:
                            os.close(child)
                    except CleanupError:
                        raise
                    except MountGuardError as exc:
                        raise CleanupError(str(exc)) from None
                    except OSError:
                        raise CleanupError("tree_unavailable") from None
                elif (
                    allow_socket
                    and root == RUNTIME_ROOT
                    and relative == "storage/storage.sock"
                    and stat.S_ISSOCK(info.st_mode)
                    and info.st_uid == ids.storage_uid
                    and info.st_gid == ids.ipc_gid
                    and info.st_nlink == 1
                    and stat.S_IMODE(info.st_mode) == 0o660
                    and (
                        socket_identity is None
                        or (info.st_dev, info.st_ino) == socket_identity
                    )
                ):
                    try:
                        child = os.open(
                            name,
                            os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC,
                            dir_fd=fd,
                        )
                        try:
                            assert_not_mounted_fd(child, runner=runner)
                            if not _same_inode(info, os.fstat(child)):
                                raise CleanupError("tree_inode_changed")
                        finally:
                            os.close(child)
                    except CleanupError:
                        raise
                    except MountGuardError as exc:
                        raise CleanupError(str(exc)) from None
                    except OSError:
                        raise CleanupError("tree_unavailable") from None
                    continue
                else:
                    raise CleanupError("special_file_conflict")

        walk(root_fd)
    except CleanupError:
        raise
    except MountGuardError as exc:
        raise CleanupError(str(exc)) from None
    except (OSError, EvidenceError):
        raise CleanupError("tree_unavailable") from None
    finally:
        if root_fd >= 0:
            os.close(root_fd)


def _assert_no_processes(ids: Ids) -> None:
    allowed = set(ids.all_ids)
    for row in process_rows():
        if {*row.uids, *row.gids, *row.groups} & allowed:
            raise CleanupError("process_conflict")


def _verify_unit(ids: Ids) -> tuple[Path, bytes]:
    unit = Path("/etc/systemd/system") / f"{ids.unit_name}.service"
    unit_payload = read_regular(
        unit,
        owner=0,
        modes={0o644},
        max_bytes=65_536,
        error_code="unsafe_unit_state",
        reject_writable=True,
    )
    record = read_regular(
        APPROVAL_ROOT / "unit.sha256",
        owner=0,
        modes={0o600},
        max_bytes=4096,
        error_code="unsafe_unit_state",
        reject_writable=True,
    )
    try:
        lines = record.decode("utf-8").splitlines()
    except UnicodeError:
        raise CleanupError("unit_state_unavailable") from None
    if len(lines) != 1:
        raise CleanupError("unit_state_unavailable")
    digest, separator, name = lines[0].partition("  ")
    if (
        not separator
        or name != str(unit)
        or digest != hashlib.sha256(unit_payload).hexdigest()
        or unit_payload != _unit(ids)
    ):
        raise CleanupError("unit_digest_mismatch")
    return unit, unit_payload


def _identity_plan(ids: Ids) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    _verify_identities(ids)
    users: list[dict[str, object]] = []
    for role in ("gateway", "storage", "wrong", "other"):
        name = USER_NAMES[role]
        account = pwd.getpwnam(name)
        users.append(
            {
                "role": role,
                "name": name,
                "uid": account.pw_uid,
                "gid": account.pw_gid,
                "groups": sorted(os.getgrouplist(name, account.pw_gid)),
            }
        )
    groups: list[dict[str, object]] = []
    for role, gid in (
        ("gateway", ids.gateway_uid),
        ("ipc", ids.ipc_gid),
        ("wrong", ids.wrong_uid),
        ("other", ids.other_uid),
    ):
        name = GROUP_NAMES[role]
        group = grp.getgrnam(name)
        if group.gr_gid != gid:
            raise CleanupError("identity_conflict")
        primary = [user["name"] for user in users if user["gid"] == gid]
        members = set(group.gr_mem)
        same_name_user = name in USER_NAMES.values()
        auto_absent = (
            same_name_user
            and primary == [name]
            and members <= {name}
        )
        groups.append(
            {
                "role": role,
                "name": name,
                "gid": gid,
                "members": sorted(members),
                "primary": primary,
                "auto_absent_allowed": auto_absent,
            }
        )
    return users, groups


def _write_plan(
    ids: Ids,
    *,
    ids_digest: str,
    manifest_digest: str,
    unit: Path,
    unit_payload: bytes,
    users: list[dict[str, object]],
    groups: list[dict[str, object]],
    socket_identity: tuple[int, int] | None,
) -> None:
    roots = (RUNTIME_ROOT, STATE_ROOT, WORKER_ROOT, SOURCE_ROOT)
    plan = {
        "schema": 1,
        "ids_sha256": ids_digest,
        "manifest_sha256": manifest_digest,
        "unit": str(unit),
        "unit_sha256": hashlib.sha256(unit_payload).hexdigest(),
        "unit_quarantine": str(quarantine_path(unit, ids)),
        "rogue_socket_record": str(ROGUE_SOCKET_RECORD),
        "socket_identity": (
            list(socket_identity) if socket_identity is not None else None
        ),
        "users": users,
        "groups": groups,
        "roots": [
            {"source": str(root), "quarantine": str(quarantine_path(root, ids))}
            for root in roots
        ],
        "retained_source": str(RETAINED_SOURCE_ROOT),
        "approval_root": str(APPROVAL_ROOT),
    }
    payload = json.dumps(plan, sort_keys=True).encode("utf-8") + b"\n"
    path = APPROVAL_ROOT / "cleanup-plan.json"
    require_absent(path)
    write_new(path, payload, uid=0, gid=0, mode=0o600)
    retained = read_regular(
        path,
        owner=0,
        modes={0o600},
        max_bytes=65_536,
        error_code="cleanup_plan_unavailable",
        reject_writable=True,
    )
    if retained != payload:
        raise CleanupError("cleanup_plan_mismatch")


def _rename_node(
    source: Path, destination: Path, *, runner: Runner, rename_fn: Rename
) -> None:
    """Rename one pinned node within the same parent, with no recursive delete."""
    if source.parent != destination.parent:
        raise CleanupError("cross_filesystem_quarantine")
    require_absent(destination)
    parent_fd = -1
    node_fd = -1
    try:
        parent_fd = open_directory(
            source.parent, owner=0, error_code="unsafe_quarantine_parent"
        )
        flags = (
            os.O_RDONLY
            | os.O_NOFOLLOW
            | os.O_NONBLOCK
            | os.O_CLOEXEC
            | os.O_NOATIME
        )
        if stat.S_ISDIR(path_lstat(source).st_mode):
            flags |= os.O_DIRECTORY
        node_fd = os.open(source.name, flags, dir_fd=parent_fd)
        assert_not_mounted_fd(node_fd, runner=runner)
        opened = os.fstat(node_fd)
        current = os.stat(source.name, dir_fd=parent_fd, follow_symlinks=False)
        if not _same_inode(opened, current):
            raise CleanupError("quarantine_inode_changed")
        try:
            os.stat(destination.name, dir_fd=parent_fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise CleanupError("quarantine_destination_conflict")
        rename_fn(
            source.name,
            destination.name,
            src_dir_fd=parent_fd,
            dst_dir_fd=parent_fd,
        )
        os.fsync(parent_fd)
    except CleanupError:
        raise
    except (OSError, EvidenceError, MountGuardError):
        raise CleanupError("quarantine_failed") from None
    finally:
        if node_fd >= 0:
            os.close(node_fd)
        if parent_fd >= 0:
            os.close(parent_fd)


def quarantine_tree(
    root: Path,
    ids: Ids,
    *,
    runner: Runner = default_runner,
    rename_fn: Rename = os.rename,
    allow_socket: bool = False,
    socket_identity: tuple[int, int] | None = None,
) -> None:
    assert_tree_safe(
        root,
        ids,
        runner=runner,
        allow_socket=allow_socket,
        socket_identity=socket_identity,
    )
    _rename_node(
        root,
        quarantine_path(root, ids),
        runner=runner,
        rename_fn=rename_fn,
    )


def _remove_identities(
    users: list[dict[str, object]], groups: list[dict[str, object]]
) -> None:
    for user in users:
        name = user["name"]
        try:
            account = pwd.getpwnam(str(name))
        except KeyError:
            raise CleanupError("identity_conflict") from None
        if account.pw_uid != user["uid"] or account.pw_gid != user["gid"]:
            raise CleanupError("identity_conflict")
        run_checked(["/usr/sbin/userdel", str(name)], action="userdel")
    for group in groups:
        name = str(group["name"])
        try:
            current = grp.getgrnam(name)
        except KeyError:
            if group["auto_absent_allowed"] is True:
                continue
            raise CleanupError("identity_conflict") from None
        if current.gr_gid != group["gid"]:
            raise CleanupError("identity_conflict")
        run_checked(["/usr/sbin/groupdel", name], action="groupdel")


def _validated_rogue_socket(ids: Ids) -> tuple[int, int] | None:
    socket = RUNTIME_ROOT / "storage" / "storage.sock"
    try:
        info = path_lstat(
            socket,
            parent_owner=ids.storage_uid,
            error_code="cleanup_socket_unavailable",
        )
    except MissingEvidenceError:
        try:
            read_regular(
                ROGUE_SOCKET_RECORD,
                owner=0,
                modes={0o600},
                max_bytes=65_536,
                error_code="stale_socket_record",
                reject_writable=True,
            )
        except MissingEvidenceError:
            return None
        raise CleanupError("socket_state_changed") from None
    if (
        not stat.S_ISSOCK(info.st_mode)
        or info.st_uid != ids.storage_uid
        or info.st_gid != ids.ipc_gid
        or info.st_nlink != 1
        or stat.S_IMODE(info.st_mode) != 0o660
    ):
        raise CleanupError("cleanup_socket_conflict")
    payload = read_regular(
        ROGUE_SOCKET_RECORD,
        owner=0,
        modes={0o600},
        max_bytes=65_536,
        error_code="socket_record_unavailable",
        reject_writable=True,
    )

    def unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise CleanupError("duplicate_socket_record_key")
            result[key] = value
        return result

    try:
        lines = payload.decode("utf-8").splitlines()
        if len(lines) != 1 or not lines[0].startswith("BLOODCLAW_R4_SOCKET="):
            raise CleanupError("invalid_socket_record")
        record = json.loads(
            lines[0][len("BLOODCLAW_R4_SOCKET=") :], object_pairs_hook=unique
        )
    except (UnicodeError, json.JSONDecodeError):
        raise CleanupError("invalid_socket_record") from None
    if not isinstance(record, dict):
        raise CleanupError("invalid_socket_record")
    metadata = record.get("metadata")
    current = [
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
    if (
        record.get("schema") != 1
        or record.get("path") != str(socket)
        or not isinstance(metadata, list)
        or len(metadata) != 10
        or any(type(value) is not int for value in metadata)
        or metadata != current
    ):
        raise CleanupError("socket_record_mismatch")
    return info.st_dev, info.st_ino


def _unit_active_state(ids: Ids) -> str:
    result = run_checked(
        [
            "/usr/bin/systemctl",
            "show",
            "-u",
            f"{ids.unit_name}.service",
            "-p",
            "ActiveState",
            "--value",
        ],
        action="unit_state",
    )
    if result.stdout not in {"active\n", "inactive\n", "failed\n"}:
        raise CleanupError("unit_state_ambiguous")
    return result.stdout


def cleanup(
    ids: Ids,
    source_root: Path,
    *,
    ids_digest: str,
    manifest_digest: str,
    runner: Runner = default_runner,
) -> None:
    if os.geteuid() != 0 or source_root != SOURCE_ROOT:
        raise CleanupError("root_and_source_required")
    package_hashes = verify_source(
        source_root, expected_manifest_digest=manifest_digest, exact=True
    )
    verify_worker(WORKER_ROOT, package_hashes)
    verify_source(
        RETAINED_SOURCE_ROOT,
        expected_manifest_digest=manifest_digest,
        exact=True,
    )
    unit, unit_payload = _verify_unit(ids)
    users, groups = _identity_plan(ids)
    try:
        path_lstat(ROGUE_SOCKET_RECORD, error_code="socket_record_unavailable")
    except MissingEvidenceError:
        initial_socket_identity = None
        try:
            path_lstat(
                RUNTIME_ROOT / "storage" / "storage.sock",
                parent_owner=ids.storage_uid,
                error_code="cleanup_socket_unavailable",
            )
        except MissingEvidenceError:
            pass
        else:
            if _unit_active_state(ids) != "active\n":
                raise CleanupError("socket_record_required") from None
    else:
        initial_socket_identity = _validated_rogue_socket(ids)
    roots = (RUNTIME_ROOT, STATE_ROOT, WORKER_ROOT, SOURCE_ROOT)
    for root in roots:
        assert_tree_safe(
            root,
            ids,
            runner=runner,
            allow_socket=root == RUNTIME_ROOT,
            socket_identity=initial_socket_identity,
        )
        require_absent(quarantine_path(root, ids))
    require_absent(quarantine_path(unit, ids))
    _write_plan(
        ids,
        ids_digest=ids_digest,
        manifest_digest=manifest_digest,
        unit=unit,
        unit_payload=unit_payload,
        users=users,
        groups=groups,
        socket_identity=initial_socket_identity,
    )
    run_checked(
        ["/usr/bin/systemctl", "stop", f"{ids.unit_name}.service"],
        action="service_stop",
        timeout=45,
    )
    _assert_no_processes(ids)
    socket_identity = _validated_rogue_socket(ids)
    if socket_identity != initial_socket_identity:
        raise CleanupError("socket_state_changed")
    for root in roots:
        assert_tree_safe(
            root,
            ids,
            runner=runner,
            allow_socket=root == RUNTIME_ROOT and socket_identity is not None,
            socket_identity=socket_identity,
        )
    verify_source(source_root, expected_manifest_digest=manifest_digest, exact=True)
    verify_worker(WORKER_ROOT, package_hashes)
    _verify_unit(ids)
    _rename_node(unit, quarantine_path(unit, ids), runner=runner, rename_fn=os.rename)
    run_checked(["/usr/bin/systemctl", "daemon-reload"], action="daemon_reload")
    for root in roots:
        quarantine_tree(
            root,
            ids,
            runner=runner,
            allow_socket=root == RUNTIME_ROOT and socket_identity is not None,
            socket_identity=socket_identity,
        )
    _remove_identities(users, groups)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ids", required=True, type=Path)
    parser.add_argument("--ids-sha256", required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--source-root", type=Path, default=SOURCE_ROOT)
    args = parser.parse_args()
    try:
        ids = load_ids(args.ids, expected_digest=args.ids_sha256)
        cleanup(
            ids,
            args.source_root,
            ids_digest=args.ids_sha256,
            manifest_digest=args.manifest_sha256,
        )
    except (EvidenceError, CleanupError, MountGuardError) as exc:
        print(f"r4_cleanup_error:{exc}")
        return 1
    except Exception as exc:
        print(f"r4_cleanup_error:{type(exc).__name__}")
        return 1
    print("r4_cleanup_ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
