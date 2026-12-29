"""Offline harness tests; no test in this file has been executed at checkpoints."""

from __future__ import annotations

import hashlib
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cleanup import CleanupError, assert_tree_safe, quarantine_tree
from common import (
    DATA_ROOT,
    PACKAGE_RELATIVE,
    SOURCE_HASHES,
    TEMP_ROOT,
    EvidenceError,
    Ids,
    _parse_credentials,
    load_ids,
    read_regular,
    run_checked,
    verify_source,
)
from evidence import _report_descriptors, _validate_report
from mount_guard import (
    MountGuardError,
    assert_not_mounted,
    assert_private_mount_namespace,
    mount_status,
    mount_status_fd,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
VALID_IDS = """R4_GATEWAY_UID=24080
R4_STORAGE_UID=24081
R4_WRONG_UID=24082
R4_OTHER_UID=24083
R4_IPC_GID=24084
R4_UNIT_NAME=bc4-0123456789abcdef01234567
"""
IDS = Ids(24080, 24081, 24082, 24083, 24084, "bc4-0123456789abcdef01234567")


def _result(code: int, output: str) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(["findmnt"], code, stdout=output)


def _clear(_argv: list[str]) -> subprocess.CompletedProcess[str]:
    return _result(1, "")


def _file_digest(path: Path) -> str:
    payload = read_regular(
        path,
        owner=os.geteuid(),
        modes=None,
        max_bytes=4096,
        error_code="unsafe_test_file",
        reject_writable=False,
        parent_owner=os.geteuid(),
    )
    return hashlib.sha256(payload).hexdigest()


class HarnessEnvironmentTests(unittest.TestCase):
    def test_approved_temp_root(self) -> None:
        self.assertEqual(Path(tempfile.gettempdir()), TEMP_ROOT)
        info = TEMP_ROOT.lstat()
        self.assertTrue(stat.S_ISDIR(info.st_mode))
        self.assertEqual(info.st_uid, 0)
        self.assertEqual(stat.S_IMODE(info.st_mode), 0o700)


class MountGuardTests(unittest.TestCase):
    def test_exit_and_output_matrix(self) -> None:
        path = Path("/tmp/example")
        cases = (
            (0, str(path), True, False),
            (0, f"{path}\n", True, False),
            (0, "/tmp/other", False, True),
            (0, f"{path}\n/tmp/other\n", False, True),
            (1, "", False, False),
            (1, "error", False, True),
            (32, "", False, True),
        )
        for code, output, expected, fails in cases:
            with self.subTest(code=code, output=output):
                runner = lambda _argv: _result(code, output)
                if fails:
                    with self.assertRaises(MountGuardError):
                        mount_status(path, runner=runner)
                else:
                    self.assertEqual(mount_status(path, runner=runner), expected)

    def test_runner_failure_fails_closed(self) -> None:
        def runner(_argv: list[str]) -> subprocess.CompletedProcess[str]:
            raise subprocess.TimeoutExpired("findmnt", 10)

        with self.assertRaises(MountGuardError):
            mount_status(Path("/tmp/example"), runner=runner)

    def test_opened_fd_mount_check(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "target"
            path.write_bytes(b"synthetic")
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
            try:
                mounted = lambda _argv: _result(0, str(path))
                self.assertTrue(mount_status_fd(fd, runner=mounted))
                with self.assertRaises(MountGuardError):
                    assert_not_mounted(path, runner=mounted)
            finally:
                os.close(fd)

    def test_tree_mount_and_symlink_conflicts(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            root.chmod(0o755)
            target = root / "sentinel"
            target.write_bytes(b"synthetic")
            target.chmod(0o644)
            assert_tree_safe(root, IDS, runner=_clear)

            def mounted(argv: list[str]) -> subprocess.CompletedProcess[str]:
                if Path(argv[2]) == target:
                    return _result(0, str(target))
                return _result(1, "")

            with self.assertRaisesRegex(CleanupError, "^mount_conflict$"):
                assert_tree_safe(root, IDS, runner=mounted)
            target.unlink()
            target.symlink_to(root / "other")
            with self.assertRaises(CleanupError):
                assert_tree_safe(root, IDS, runner=_clear)

    def test_rename_race_fails_without_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "root"
            root.mkdir(mode=0o755)
            calls = 0

            def raced(argv: list[str]) -> subprocess.CompletedProcess[str]:
                nonlocal calls
                if Path(argv[2]) == root:
                    calls += 1
                    if calls >= 2:
                        return _result(0, str(root))
                return _result(1, "")

            rename = mock.Mock()
            with self.assertRaises(CleanupError):
                quarantine_tree(root, IDS, runner=raced, rename_fn=rename)
            rename.assert_not_called()
            self.assertTrue(stat.S_ISDIR(root.lstat().st_mode))

    def test_shared_or_initial_namespace_rejected(self) -> None:
        identity = os.stat("/")
        with mock.patch("mount_guard.os.stat", return_value=identity):
            with self.assertRaises(MountGuardError):
                assert_private_mount_namespace()

    def _real_bind(self, *, directory: bool) -> None:
        namespace = assert_private_mount_namespace()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            root.chmod(0o755)
            source = root / "source"
            target = root / "target"
            if directory:
                source.mkdir(mode=0o755)
                target.mkdir(mode=0o755)
                (source / "sentinel").write_bytes(b"synthetic")
            else:
                source.write_bytes(b"synthetic")
                target.write_bytes(b"")
            mounted = False
            run_checked(
                ["/usr/bin/mount", "--bind", str(source), str(target)],
                action="test_mount",
            )
            mounted = True
            try:
                self.assertTrue(mount_status(target))
                rename = mock.Mock()
                with self.assertRaisesRegex(CleanupError, "^mount_conflict$"):
                    quarantine_tree(root, IDS, rename_fn=rename)
                rename.assert_not_called()
                self.assertEqual(source.lstat().st_uid, os.geteuid())
                self.assertEqual(target.lstat().st_uid, os.geteuid())
            finally:
                if mounted:
                    run_checked(["/usr/bin/umount", str(target)], action="test_umount")
            self.assertEqual(assert_private_mount_namespace(), namespace)

    @unittest.skipUnless(
        os.geteuid() == 0
        and os.environ.get("BLOODCLAW_R4_APPROVED_MOUNT_TEST") == "1",
        "requires separate root approval inside a private mount namespace",
    )
    def test_real_file_bind_mount(self) -> None:
        self._real_bind(directory=False)

    @unittest.skipUnless(
        os.geteuid() == 0
        and os.environ.get("BLOODCLAW_R4_APPROVED_MOUNT_TEST") == "1",
        "requires separate root approval inside a private mount namespace",
    )
    def test_real_directory_bind_mount(self) -> None:
        self._real_bind(directory=True)


class IdTests(unittest.TestCase):
    def _write(self, root: Path, text: str = VALID_IDS) -> Path:
        path = root / "ids.env"
        path.write_text(text, encoding="utf-8")
        path.chmod(0o600)
        return path

    def _load(self, path: Path) -> Ids:
        digest = _file_digest(path)
        return load_ids(path, expected_digest=digest, expected_owner=os.geteuid())

    def test_valid_data_file(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            ids = self._load(self._write(Path(temporary)))
            self.assertEqual(ids.gateway_uid, 24080)
            self.assertEqual(ids.ipc_gid, 24084)
            self.assertEqual(ids.supplementary_groups("gateway"), (24084,))
            self.assertEqual(ids.supplementary_groups("other"), ())

    def test_invalid_data_files(self) -> None:
        cases = (
            VALID_IDS.replace("24081", "24080"),
            VALID_IDS + "R4_UNKNOWN=1\n",
            VALID_IDS + "R4_IPC_GID=24084\n",
            VALID_IDS.replace("bc4-0123456789abcdef01234567", "invalid"),
        )
        for text in cases:
            with self.subTest(text=text):
                with tempfile.TemporaryDirectory() as temporary:
                    with self.assertRaises(EvidenceError):
                        self._load(self._write(Path(temporary), text))

    def test_digest_mode_and_symlink_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = self._write(root)
            digest = _file_digest(path)
            with self.assertRaises(EvidenceError):
                load_ids(
                    path,
                    expected_digest="0" * 64,
                    expected_owner=os.geteuid(),
                )
            path.chmod(0o644)
            with self.assertRaises(EvidenceError):
                load_ids(path, expected_digest=digest, expected_owner=os.geteuid())
            path.chmod(0o600)
            link = root / "link"
            link.symlink_to(path)
            with self.assertRaises(EvidenceError):
                load_ids(link, expected_digest=digest, expected_owner=os.geteuid())


class SafeReadTests(unittest.TestCase):
    def test_fifo_and_parent_symlink_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            fifo = root / "fifo"
            os.mkfifo(fifo, 0o600)
            with self.assertRaises(EvidenceError):
                read_regular(
                    fifo,
                    owner=os.geteuid(),
                    modes={0o600},
                    max_bytes=10,
                    error_code="unsafe",
                    reject_writable=True,
                    parent_owner=os.geteuid(),
                )
            real = root / "real"
            real.mkdir()
            payload = real / "payload"
            payload.write_bytes(b"synthetic")
            link = root / "link"
            link.symlink_to(real, target_is_directory=True)
            with self.assertRaises(EvidenceError):
                read_regular(
                    link / "payload",
                    owner=os.geteuid(),
                    modes=None,
                    max_bytes=10,
                    error_code="unsafe",
                    reject_writable=False,
                    parent_owner=os.geteuid(),
                )

    def test_opened_current_inode_race_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "payload"
            path.write_bytes(b"synthetic")
            real_stat = os.stat

            def raced(
                target: object, *args: object, **kwargs: object
            ) -> os.stat_result:
                info = real_stat(target, *args, **kwargs)
                if Path(target).name == "payload" and "dir_fd" in kwargs:
                    fields = list(info)
                    fields[1] = int(fields[1]) + 1
                    return os.stat_result(fields)
                return info

            with mock.patch("common.os.stat", side_effect=raced):
                with self.assertRaises(EvidenceError):
                    read_regular(
                        path,
                        owner=os.geteuid(),
                        modes=None,
                        max_bytes=100,
                        error_code="unsafe",
                        reject_writable=False,
                        parent_owner=os.geteuid(),
                    )


class ProcessCredentialTests(unittest.TestCase):
    def test_full_credentials_and_groups(self) -> None:
        row = _parse_credentials(
            42,
            b"Uid:\t1\t2\t3\t4\nGid:\t5\t6\t7\t8\nGroups:\t9 10\n",
        )
        self.assertEqual(row.uids, (1, 2, 3, 4))
        self.assertEqual(row.gids, (5, 6, 7, 8))
        self.assertEqual(row.groups, (9, 10))
        for payload in (
            b"Uid:\t1\t1\t1\t1\nGid:\t2\t2\t2\t2\n",
            b"Uid:\t1\t1\t1\t1\nGid:\t2\t2\t2\t2\nGroups:\t3 3\n",
        ):
            with self.assertRaises(EvidenceError):
                _parse_credentials(42, payload)


class EvidenceValidationTests(unittest.TestCase):
    def _report(self) -> dict[str, object]:
        target = str(DATA_ROOT / ".tmp" / "etilqs_synthetic") + " (deleted)"
        credentials = {
            "pid": 123,
            "uids": [24081] * 4,
            "gids": [24084] * 4,
            "groups": [],
        }
        return {
            "schema": 2,
            "worker_pid": 123,
            "credentials": credentials,
            "outside_temp_targets": [],
            "temp_targets": [target],
            "temp_descriptors": [
                {"fd": 3, "target": target, "metadata": [0] * 10}
            ],
            "denials": [
                {
                    "operation": operation,
                    "errno": "EACCES",
                    "errno_number": 13,
                    "credentials": credentials,
                }
                for operation in ("create", "write", "symlink", "hardlink", "rename")
            ],
        }

    def test_synthetic_descriptor_and_erofs_rejected(self) -> None:
        report = self._report()
        _validate_report(report, worker_pid=123, storage_uid=24081, ipc_gid=24084)
        report["temp_descriptors"] = [{"metadata": list(range(10))}]
        with self.assertRaises(EvidenceError):
            _report_descriptors(report)
        report = self._report()
        denials = report["denials"]
        assert isinstance(denials, list)
        denials[0]["errno"] = "EROFS"
        with self.assertRaises(EvidenceError):
            _validate_report(report, worker_pid=123, storage_uid=24081, ipc_gid=24084)
        report = self._report()
        denials = report["denials"]
        assert isinstance(denials, list)
        denials[0]["errno_number"] = 1
        with self.assertRaises(EvidenceError):
            _validate_report(report, worker_pid=123, storage_uid=24081, ipc_gid=24084)


class SourcePinTests(unittest.TestCase):
    def test_reviewed_source_and_package_manifest(self) -> None:
        owner = os.geteuid()

        def payload(relative: str) -> bytes:
            return read_regular(
                REPO_ROOT / relative,
                owner=owner,
                modes=None,
                max_bytes=2_097_152,
                error_code="unsafe_test_source",
                reject_writable=False,
                parent_owner=owner,
            )

        for relative, expected in SOURCE_HASHES.items():
            self.assertEqual(hashlib.sha256(payload(relative)).hexdigest(), expected)
        manifest_relative = (PACKAGE_RELATIVE / "MANIFEST.sha256").as_posix()
        manifest = payload(manifest_relative)
        verify_source(
            REPO_ROOT,
            expected_manifest_digest=hashlib.sha256(manifest).hexdigest(),
            expected_owner=owner,
            reject_writable=False,
            exact=False,
        )


if __name__ == "__main__":
    unittest.main()
