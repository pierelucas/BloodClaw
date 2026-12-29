"""Synthetic process probes for the dedicated storage launcher."""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
import socket
import stat
import sys
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from unittest import mock


def _metadata(info: os.stat_result) -> tuple[object, ...]:
    return (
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
    )


def _file_digest(parent_fd: int, name: str) -> str:
    flags = os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NOATIME", 0)
    fd = os.open(name, flags, dir_fd=parent_fd)
    with os.fdopen(fd, "rb") as stream:
        digest = hashlib.sha256(stream.read()).hexdigest()
        opened = os.fstat(stream.fileno())
        current = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
    if (opened.st_dev, opened.st_ino) != (current.st_dev, current.st_ino):
        raise RuntimeError("snapshot_inode_changed")
    return digest


def _snapshot(root: Path) -> dict[str, tuple[object, ...]]:
    result: dict[str, tuple[object, ...]] = {}
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_NOATIME", 0)

    def walk(directory: Path, fd: int, prefix: str) -> None:
        for name in os.listdir(fd):
            relative = f"{prefix}/{name}" if prefix else name
            path = directory / name
            info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            if stat.S_ISLNK(info.st_mode):
                target = os.readlink(name, dir_fd=fd)
                current = os.stat(name, dir_fd=fd, follow_symlinks=False)
                result[relative] = ("symlink", target, _metadata(current))
            elif stat.S_ISREG(info.st_mode):
                digest = _file_digest(fd, name)
                current = os.stat(name, dir_fd=fd, follow_symlinks=False)
                result[relative] = ("file", digest, _metadata(current))
            elif stat.S_ISDIR(info.st_mode):
                child_fd = os.open(name, flags, dir_fd=fd)
                try:
                    walk(path, child_fd, relative)
                    opened = os.fstat(child_fd)
                    current = os.stat(name, dir_fd=fd, follow_symlinks=False)
                    if (opened.st_dev, opened.st_ino) != (
                        current.st_dev,
                        current.st_ino,
                    ):
                        raise RuntimeError("snapshot_inode_changed")
                    result[relative] = ("directory", _metadata(current))
                finally:
                    os.close(child_fd)
            else:
                result[relative] = ("other", _metadata(info))
        result[prefix or "."] = ("directory", _metadata(os.fstat(fd)))

    root_fd = os.open(root, flags)
    try:
        walk(root, root_fd, "")
    finally:
        os.close(root_fd)
    return result


def _launcher_probe(args: argparse.Namespace) -> dict[str, object]:
    if args.preload is not None:
        importlib.import_module(args.preload)
    from bloodclaw.storage import launcher

    sqlite_after_import = any(name in sys.modules for name in ("sqlite3", "_sqlite3"))
    exit_code = launcher.main(
        [
            "--runtime-root",
            str(args.runtime_root),
            "--data-root",
            str(args.data_root),
            "--gateway-uid",
            str(args.gateway_uid),
            "--storage-uid",
            str(args.storage_uid),
            "--ipc-gid",
            str(args.ipc_gid),
        ]
    )
    return {
        "launcher_exit": exit_code,
        "sqlite_after_launcher_import": sqlite_after_import,
        "sqlite_after_main": any(
            name in sys.modules for name in ("sqlite3", "_sqlite3")
        ),
        "listener_loaded": "bloodclaw.storage.listener" in sys.modules,
        "tmp_created": os.path.lexists(args.data_root / ".tmp"),
        "database_created": os.path.lexists(args.data_root / "gateway.sqlite"),
        "socket_created": os.path.lexists(
            args.runtime_root / "storage" / "storage.sock"
        ),
        "marker_present": "BLOODCLAW_TEST_LAUNCH_SECRET" in os.environ,
        "temp_environment_present": any(
            name in os.environ for name in ("SQLITE_TMPDIR", "TMPDIR")
        ),
    }


def _sort_probe(args: argparse.Namespace) -> dict[str, object]:
    outside_before = _snapshot(args.outside_root)
    import bloodclaw.storage.listener as listener_module
    from bloodclaw.storage import launcher
    from bloodclaw.storage.boundary import StorageBoundaryError

    sqlite_after_listener = any(name in sys.modules for name in ("sqlite3", "_sqlite3"))
    uid = os.geteuid()
    gid = os.getegid()
    policy = listener_module.RuntimePathPolicy(
        leaf_uid=uid,
        leaf_gid=gid,
        ancestor_uids=(0, uid),
        root_uid=uid,
        root_gid=gid,
        root_mode=0o700,
    )
    temporary = args.data_root / ".tmp"
    targets: set[str] = set()
    descriptor_rows: dict[str, object] = {}
    observations: dict[str, object] = {}
    idle_calls = 0
    close_calls = 0
    restore_calls = 0
    check_calls = 0
    serve_calls = 0
    replacements: list[socket.socket] = []
    real_worker_class = listener_module.StorageListenerWorker

    def raise_interrupt(kind: str) -> None:
        if kind == "system":
            raise SystemExit(0)
        raise KeyboardInterrupt

    class ProbeWorker(real_worker_class):
        def _check_temp_directory(self) -> Path:
            nonlocal check_calls
            check_calls += 1
            observations["check_calls"] = check_calls
            temporary = super()._check_temp_directory()
            if args.timeout_temp_check and check_calls > 1:
                raise TimeoutError("synthetic_non_accept_timeout")
            if args.interrupt_prepare is not None:
                raise_interrupt(args.interrupt_prepare)
            return temporary

        def prepare(self) -> None:
            super().prepare()
            temp_info = temporary.lstat()
            observations.update(
                {
                    "sqlite_after_prepare": any(
                        name in sys.modules for name in ("sqlite3", "_sqlite3")
                    ),
                    "temp_mode": stat.S_IMODE(temp_info.st_mode),
                    "temp_uid": temp_info.st_uid,
                }
            )
            if os.environ.get("SQLITE_TMPDIR") != str(temporary):
                raise RuntimeError("sqlite_temp_environment_missing")
            if os.environ.get("TMPDIR") != str(temporary):
                raise RuntimeError("process_temp_environment_missing")

        def _publish_socket(self) -> None:
            super()._publish_socket()
            if args.replace_socket:
                self.socket_path.unlink()
                replacement = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                replacement.bind(str(self.socket_path))
                self.socket_path.chmod(0o660)
                replacements.append(replacement)
            if args.interrupt_start is not None:
                raise_interrupt(args.interrupt_start)

        def _restore_temp_environment(self) -> None:
            nonlocal restore_calls
            restore_calls += 1
            observations["restore_calls"] = restore_calls
            if args.fail_environment_restore or (
                args.fail_environment_restore_once and restore_calls == 1
            ):
                raise OSError("synthetic_environment_restore")
            super()._restore_temp_environment()

        def close(self) -> None:
            nonlocal close_calls
            close_calls += 1
            observations["close_calls"] = close_calls
            if args.fail_close_before and close_calls == 1:
                raise StorageBoundaryError("storage:isolation_unavailable")
            super().close()
            if args.fail_close:
                raise StorageBoundaryError("storage:isolation_unavailable")

        def serve_once(self, *, timeout: float = 2.0) -> None:
            nonlocal idle_calls, serve_calls
            serve_calls += 1
            observations["serve_calls"] = serve_calls
            if args.fail_handshake:
                raise StorageBoundaryError("storage:handshake_failed")
            if args.timeout_temp_check:
                if serve_calls > 1:
                    raise KeyboardInterrupt
                super().serve_once(timeout=0.05)
                return
            if args.mode == "idle":
                idle_calls += 1
                observations["idle_calls"] = idle_calls
                if idle_calls > 2:
                    raise KeyboardInterrupt
                super().serve_once(timeout=0.05)
                return

            import sqlite3

            connection = sqlite3.connect(":memory:")
            try:
                connection.execute("PRAGMA temp_store=FILE")
                connection.execute("PRAGMA cache_size=10")
                connection.execute("CREATE TABLE items(payload TEXT NOT NULL)")
                connection.executemany(
                    "INSERT INTO items(payload) VALUES (?)",
                    ((f"{index:08d}-" + ("x" * 1000),) for index in range(10_000)),
                )

                def inspect_descriptors() -> int:
                    for entry in Path("/proc/self/fd").iterdir():
                        try:
                            target = os.readlink(entry)
                            if "etilqs_" not in target and str(temporary) not in target:
                                continue
                            info = os.stat(entry)
                        except OSError:
                            continue
                        targets.add(target)
                        key = f"{entry.name}:{target}"
                        descriptor_rows[key] = {
                            "fd": int(entry.name),
                            "target": target,
                            "metadata": _metadata(info),
                        }
                    return 0

                connection.set_progress_handler(inspect_descriptors, 100)
                row = connection.execute(
                    "SELECT payload FROM items ORDER BY payload DESC"
                ).fetchone()
                connection.set_progress_handler(None, 0)
                if row is None or not row[0].startswith("00009999-"):
                    raise RuntimeError("file_backed_sort_did_not_run")
            finally:
                connection.close()
            raise KeyboardInterrupt

    def worker_factory(
        settings: listener_module.ListenerSettings,
    ) -> ProbeWorker:
        return ProbeWorker(
            settings,
            path_policy=policy,
            processes=lambda: [(os.getpid(), uid)],
        )

    errors = StringIO()
    with (
        mock.patch.object(
            listener_module,
            "StorageListenerWorker",
            worker_factory,
        ),
        redirect_stderr(errors),
    ):
        exit_code = launcher.main(
            [
                "--runtime-root",
                str(args.runtime_root),
                "--data-root",
                str(args.data_root),
                "--gateway-uid",
                str(args.gateway_uid),
                "--storage-uid",
                str(args.storage_uid),
                "--ipc-gid",
                str(args.ipc_gid),
            ]
        )
    if exit_code != 0:
        code = errors.getvalue().strip()
        if code not in {
            "storage:handshake_failed",
            "storage:isolation_unavailable",
            "storage:peer_denied",
        }:
            code = "storage:isolation_unavailable"
        error = StorageBoundaryError(code)
        error.probe_observations = observations
        raise error

    normalized = [target.removesuffix(" (deleted)") for target in targets]
    outside_targets = sorted(
        target for target in normalized if Path(target).parent != temporary
    )
    return {
        "launcher_exit": exit_code,
        "sqlite_after_listener": sqlite_after_listener,
        **observations,
        "temp_targets": sorted(targets),
        "temp_descriptors": list(descriptor_rows.values()),
        "unlinked_temp_observed": any(
            target.endswith(" (deleted)") for target in targets
        ),
        "outside_temp_targets": outside_targets,
        "outside_unchanged": outside_before == _snapshot(args.outside_root),
        "marker_present": "BLOODCLAW_TEST_LAUNCH_SECRET" in os.environ,
        "temp_environment_present": any(
            name in os.environ for name in ("SQLITE_TMPDIR", "TMPDIR")
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("launcher", "sort", "idle"))
    parser.add_argument("--runtime-root", required=True, type=Path)
    parser.add_argument("--data-root", required=True, type=Path)
    parser.add_argument("--outside-root", required=True, type=Path)
    parser.add_argument("--gateway-uid", required=True, type=int)
    parser.add_argument("--storage-uid", required=True, type=int)
    parser.add_argument("--ipc-gid", required=True, type=int)
    parser.add_argument("--preload", choices=("sqlite3", "_sqlite3"))
    parser.add_argument("--fail-close", action="store_true")
    parser.add_argument("--fail-close-before", action="store_true")
    parser.add_argument("--fail-environment-restore", action="store_true")
    parser.add_argument("--fail-environment-restore-once", action="store_true")
    parser.add_argument("--fail-handshake", action="store_true")
    parser.add_argument("--timeout-temp-check", action="store_true")
    parser.add_argument("--interrupt-prepare", choices=("keyboard", "system"))
    parser.add_argument("--interrupt-start", choices=("keyboard", "system"))
    parser.add_argument("--replace-socket", action="store_true")
    args = parser.parse_args()
    try:
        result = _launcher_probe(args) if args.mode == "launcher" else _sort_probe(args)
    except Exception as exc:
        from bloodclaw.storage.boundary import StorageBoundaryError

        code = str(exc) if isinstance(exc, StorageBoundaryError) else type(exc).__name__
        result = {
            "error": code,
            "observations": getattr(exc, "probe_observations", {}),
            "sqlite_loaded": any(
                name in sys.modules for name in ("sqlite3", "_sqlite3")
            ),
            "temp_environment_present": any(
                name in os.environ for name in ("SQLITE_TMPDIR", "TMPDIR")
            ),
            "tmp_created": os.path.lexists(args.data_root / ".tmp"),
            "database_created": os.path.lexists(args.data_root / "gateway.sqlite"),
            "socket_created": os.path.lexists(
                args.runtime_root / "storage" / "storage.sock"
            ),
        }
        print(json.dumps(result, sort_keys=True))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
