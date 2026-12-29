"""Process-boundary regressions for dedicated storage launch preparation."""

from __future__ import annotations

import hashlib
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).parents[2]
PROBE = REPO_ROOT / "tests" / "support" / "storage_launch_probe.py"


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


@unittest.skipIf(os.geteuid() == 0, "requires an unprivileged real UID")
class StorageLauncherTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._old_umask = os.umask(0o077)
        self.addCleanup(os.umask, self._old_umask)
        base = Path(self._tmp.name)
        self.runtime_root = base / "runtime"
        self.storage_leaf = self.runtime_root / "storage"
        self.data_root = base / "data"
        self.outside_root = base / "outside"
        self.runtime_root.mkdir(mode=0o700)
        self.storage_leaf.mkdir(mode=0o750)
        self.storage_leaf.chmod(0o750)
        self.data_root.mkdir(mode=0o700)
        self.outside_root.mkdir(mode=0o700)
        self.uid = os.geteuid()
        self.gid = os.getegid()

    def _run_probe(self, mode: str, *extra: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(  # noqa: S603
            [
                sys.executable,
                str(PROBE),
                mode,
                "--runtime-root",
                str(self.runtime_root),
                "--data-root",
                str(self.data_root),
                "--outside-root",
                str(self.outside_root),
                "--gateway-uid",
                str(self.uid + 1),
                "--storage-uid",
                str(self.uid),
                "--ipc-gid",
                str(self.gid),
                *extra,
            ],
            cwd=self.outside_root,
            env={
                "PATH": os.defpath,
                "PYTHONPATH": str(REPO_ROOT / "src"),
                "PYTHONDONTWRITEBYTECODE": "1",
                "BLOODCLAW_TEST_LAUNCH_SECRET": "synthetic-marker",
            },
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )

    def _payload(self, result: subprocess.CompletedProcess[str]) -> dict[str, object]:
        self.assertTrue(result.stdout, result.stderr)
        return json.loads(result.stdout.splitlines()[-1])

    def test_real_launcher_fail_closed_before_sqlite_and_clears_environment(
        self,
    ) -> None:
        result = self._run_probe("launcher")
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = self._payload(result)
        self.assertEqual(payload["launcher_exit"], 1)
        self.assertFalse(payload["sqlite_after_launcher_import"])
        self.assertFalse(payload["sqlite_after_main"])
        self.assertFalse(payload["marker_present"])
        self.assertFalse(payload["temp_environment_present"])
        self.assertIn("storage:isolation_unavailable", result.stderr)
        self.assertNotIn("synthetic-marker", result.stdout + result.stderr)

    def test_preloaded_sqlite_modules_fail_before_any_preparation(self) -> None:
        for module in ("sqlite3", "_sqlite3"):
            with self.subTest(module=module):
                result = self._run_probe("launcher", "--preload", module)
                self.assertEqual(result.returncode, 0, result.stderr)
                payload = self._payload(result)
                self.assertEqual(payload["launcher_exit"], 1)
                self.assertTrue(payload["sqlite_after_launcher_import"])
                self.assertTrue(payload["sqlite_after_main"])
                self.assertFalse(payload["listener_loaded"])
                self.assertFalse(payload["tmp_created"])
                self.assertFalse(payload["database_created"])
                self.assertFalse(payload["socket_created"])
                self.assertFalse(payload["marker_present"])
                self.assertFalse(payload["temp_environment_present"])
                self.assertIn("storage:isolation_unavailable", result.stderr)

    def test_file_backed_sort_uses_unlinked_descriptor_in_private_temp(self) -> None:
        outside_before = _snapshot(self.outside_root)
        result = self._run_probe("sort")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        payload = self._payload(result)
        self.assertEqual(payload["launcher_exit"], 0)
        self.assertFalse(payload["sqlite_after_listener"])
        self.assertFalse(payload["sqlite_after_prepare"])
        self.assertEqual(payload["temp_mode"], 0o700)
        self.assertEqual(payload["temp_uid"], self.uid)
        targets = payload["temp_targets"]
        self.assertIsInstance(targets, list)
        self.assertTrue(targets)
        descriptors = payload["temp_descriptors"]
        self.assertIsInstance(descriptors, list)
        self.assertTrue(descriptors)
        for row in descriptors:
            self.assertIsInstance(row["fd"], int)
            self.assertEqual(len(row["metadata"]), 10)
        self.assertTrue(payload["unlinked_temp_observed"])
        self.assertEqual(payload["outside_temp_targets"], [])
        self.assertTrue(payload["outside_unchanged"])
        self.assertFalse(payload["marker_present"])
        self.assertFalse(payload["temp_environment_present"])
        self.assertEqual(_snapshot(self.outside_root), outside_before)
        self.assertTrue((self.data_root / "gateway.sqlite").is_file())

    def test_temp_symlink_fails_before_sqlite_without_outside_changes(self) -> None:
        target = self.outside_root / "temp-target"
        target.mkdir(mode=0o700)
        (self.data_root / ".tmp").symlink_to(target, target_is_directory=True)
        outside_before = _snapshot(self.outside_root)
        result = self._run_probe("sort")
        self.assertEqual(result.returncode, 2, result.stderr + result.stdout)
        payload = self._payload(result)
        self.assertEqual(payload["error"], "storage:isolation_unavailable")
        self.assertFalse(payload["sqlite_loaded"])
        self.assertEqual(_snapshot(self.outside_root), outside_before)
        self.assertFalse((self.data_root / "gateway.sqlite").exists())

    def test_invalid_runtime_root_fails_before_temp_or_sqlite(self) -> None:
        self.storage_leaf.chmod(0o700)
        result = self._run_probe("sort")
        self.assertEqual(result.returncode, 2, result.stderr + result.stdout)
        payload = self._payload(result)
        self.assertEqual(payload["error"], "storage:isolation_unavailable")
        self.assertFalse(payload["sqlite_loaded"])
        self.assertFalse(payload["temp_environment_present"])
        self.assertFalse(payload["tmp_created"])
        self.assertFalse(payload["database_created"])
        self.assertFalse(payload["socket_created"])

    def test_idle_accept_timeouts_continue_until_interrupt(self) -> None:
        result = self._run_probe("idle")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        payload = self._payload(result)
        self.assertEqual(payload["launcher_exit"], 0)
        self.assertEqual(payload["idle_calls"], 3)
        self.assertEqual(payload["serve_calls"], 3)
        self.assertFalse(payload["temp_environment_present"])
        self.assertFalse((self.storage_leaf / "storage.sock").exists())

    def test_close_failure_during_interrupt_is_not_success(self) -> None:
        result = self._run_probe("sort", "--fail-close")
        self.assertEqual(result.returncode, 2, result.stderr + result.stdout)
        payload = self._payload(result)
        self.assertEqual(payload["error"], "storage:isolation_unavailable")
        self.assertFalse(payload["temp_environment_present"])

    def test_environment_restore_failure_during_interrupt_is_not_success(self) -> None:
        result = self._run_probe("sort", "--fail-environment-restore")
        self.assertEqual(result.returncode, 2, result.stderr + result.stdout)
        payload = self._payload(result)
        self.assertEqual(payload["error"], "storage:isolation_unavailable")
        self.assertTrue(payload["temp_environment_present"])

    def test_nested_prepare_cleanup_failure_is_not_retried(self) -> None:
        for kind in ("keyboard", "system"):
            with self.subTest(kind=kind):
                result = self._run_probe(
                    "sort",
                    "--interrupt-prepare",
                    kind,
                    "--fail-close-before",
                )
                self.assertEqual(result.returncode, 2, result.stderr + result.stdout)
                payload = self._payload(result)
                self.assertEqual(payload["error"], "storage:isolation_unavailable")
                self.assertFalse(payload["sqlite_loaded"])
                self.assertEqual(payload["observations"]["close_calls"], 1)
                self.assertFalse(payload["socket_created"])

    def test_start_system_exit_with_replaced_socket_is_not_success(self) -> None:
        result = self._run_probe(
            "sort",
            "--interrupt-start",
            "system",
            "--replace-socket",
        )
        self.assertEqual(result.returncode, 2, result.stderr + result.stdout)
        payload = self._payload(result)
        self.assertEqual(payload["error"], "storage:isolation_unavailable")
        self.assertEqual(payload["observations"]["close_calls"], 1)
        self.assertTrue(payload["socket_created"])
        self.assertTrue((self.storage_leaf / "storage.sock").exists())

    def test_start_one_shot_restore_failure_is_not_retried(self) -> None:
        result = self._run_probe(
            "sort",
            "--interrupt-start",
            "keyboard",
            "--fail-environment-restore-once",
        )
        self.assertEqual(result.returncode, 2, result.stderr + result.stdout)
        payload = self._payload(result)
        self.assertEqual(payload["error"], "storage:isolation_unavailable")
        self.assertEqual(payload["observations"]["close_calls"], 1)
        self.assertEqual(payload["observations"]["restore_calls"], 1)
        self.assertTrue(payload["temp_environment_present"])

    def test_non_accept_timeout_is_not_retried(self) -> None:
        result = self._run_probe("sort", "--timeout-temp-check")
        self.assertEqual(result.returncode, 2, result.stderr + result.stdout)
        payload = self._payload(result)
        self.assertEqual(payload["error"], "storage:handshake_failed")
        self.assertEqual(payload["observations"]["check_calls"], 2)
        self.assertEqual(payload["observations"]["serve_calls"], 1)
        self.assertEqual(payload["observations"]["close_calls"], 1)

    def test_handshake_failure_is_not_retried(self) -> None:
        result = self._run_probe("sort", "--fail-handshake")
        self.assertEqual(result.returncode, 2, result.stderr + result.stdout)
        payload = self._payload(result)
        self.assertEqual(payload["error"], "storage:handshake_failed")
        self.assertEqual(payload["observations"]["serve_calls"], 1)
        self.assertEqual(payload["observations"]["close_calls"], 1)


if __name__ == "__main__":
    unittest.main()
