from __future__ import annotations

import json
import os
import socket
import sqlite3
import stat
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

import bloodclaw.storage.listener as listener_module
from bloodclaw.storage.boundary import (
    PROTOCOL_NAME,
    PROTOCOL_NAME_V2,
    V2_CAPABILITIES,
    HandshakeResult,
    StorageBoundaryError,
    StorageGatewayClient,
)
from bloodclaw.storage.listener import (
    ListenerSettings,
    RuntimePathPolicy,
    StorageListenerGatewayClient,
    StorageListenerWorker,
)
from bloodclaw.storage.worker import SCHEMA_VERSION, Storage, StorageError

FIXED_NONCE = "0123456789abcdef0123456789abcdef"


def _write_proc_text(root: Path, pid: int, text: str) -> Path:
    directory = root / str(pid)
    directory.mkdir()
    path = directory / "status"
    path.write_text(text, encoding="utf-8")
    return path


def _write_proc_status(root: Path, pid: int, real_uid: int, effective_uid: int) -> Path:
    return _write_proc_text(
        root,
        pid,
        f"Name:\tsynthetic\nUid:\t{real_uid}\t{effective_uid}\t{real_uid}\t{effective_uid}\n",
    )


@unittest.skipIf(os.geteuid() == 0, "requires an unprivileged real UID")
class StorageListenerTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._old_umask = os.umask(0o077)
        self.addCleanup(os.umask, self._old_umask)
        self._old_environment = {
            name: os.environ.get(name) for name in ("SQLITE_TMPDIR", "TMPDIR")
        }
        self.addCleanup(self._restore_environment)
        base = Path(self._tmp.name)
        self.runtime_root = base / "runtime"
        self.storage_leaf = self.runtime_root / "storage"
        self.data_root = base / "data"
        self.runtime_root.mkdir(mode=0o700)
        self.storage_leaf.mkdir(mode=0o750)
        self.storage_leaf.chmod(0o750)
        self.data_root.mkdir(mode=0o700)
        self.uid = os.geteuid()
        self.gid = os.getegid()
        self.gateway_uid = self.uid + 1
        self.settings = ListenerSettings(
            runtime_root=self.runtime_root,
            data_root=self.data_root,
            gateway_uid=self.gateway_uid,
            storage_uid=self.uid,
            ipc_gid=self.gid,
        )
        self.policy = RuntimePathPolicy(
            leaf_uid=self.uid,
            leaf_gid=self.gid,
            ancestor_uids=(0, self.uid),
            root_uid=self.uid,
            root_gid=self.gid,
            root_mode=0o700,
        )

    def _restore_environment(self) -> None:
        for name, value in self._old_environment.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value

    def _worker(
        self,
        *,
        processes: Any = None,
        credentials: Any = None,
        storage_factory: Any = None,
        identity_uid: int | None = None,
        real_uid: int | None = None,
        group_gid: int | None = None,
        path_policy: RuntimePathPolicy | None = None,
    ) -> StorageListenerWorker:
        effective = self.uid if identity_uid is None else identity_uid
        real = effective if real_uid is None else real_uid
        worker = StorageListenerWorker(
            self.settings,
            path_policy=self.policy if path_policy is None else path_policy,
            identity=lambda: effective,
            real_identity=lambda: real,
            group_identity=lambda: self.gid if group_gid is None else group_gid,
            processes=processes or (lambda: [(os.getpid(), self.uid)]),
            credentials=credentials
            or (lambda _conn: (1234, self.gateway_uid, self.gid)),
            storage_factory=storage_factory,
        )
        self.addCleanup(worker.close)
        return worker

    def _client(self, *, peer_uid: int | None = None) -> StorageListenerGatewayClient:
        return StorageListenerGatewayClient(
            self.settings,
            path_policy=self.policy,
            identity=lambda: self.gateway_uid,
            real_identity=lambda: self.gateway_uid,
            credentials=lambda _conn: (
                4321,
                self.uid if peer_uid is None else peer_uid,
                self.gid,
            ),
            nonce_factory=lambda _size: FIXED_NONCE,
            timeout=1.0,
        )

    def _serve_in_thread(
        self,
        worker: StorageListenerWorker,
    ) -> tuple[threading.Thread, list[HandshakeResult], list[BaseException]]:
        results: list[HandshakeResult] = []
        errors: list[BaseException] = []

        def serve() -> None:
            try:
                results.append(worker.serve_once(timeout=1.0))
            except BaseException as exc:
                errors.append(exc)

        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        return thread, results, errors

    def _join(self, thread: threading.Thread) -> None:
        thread.join(timeout=3.0)
        self.assertFalse(thread.is_alive())

    def test_migration_precedes_publication_and_v2_handshake(self) -> None:
        events: list[tuple[str, object]] = []
        socket_path = self.settings.socket_path
        created: list[Storage] = []

        class RecordingStorage:
            def __init__(self, path: Path) -> None:
                self.inner = Storage(path)
                created.append(self.inner)

            @property
            def is_open(self) -> bool:
                return self.inner.is_open

            def open(self) -> None:
                events.append(("open", socket_path.exists()))
                self.inner.open()
                events.append(("migrated", socket_path.exists()))

            def close(self) -> None:
                self.inner.close()

            def schema_version(self) -> int:
                return self.inner.schema_version()

        worker = self._worker(storage_factory=RecordingStorage)
        worker.start()
        self.addCleanup(worker.close)
        self.assertEqual(events, [("open", False), ("migrated", False)])
        self.assertTrue(worker.is_published)
        self.assertEqual(created[0].schema_version(), SCHEMA_VERSION)
        temporary = self.data_root / ".tmp"
        self.assertEqual(os.environ["SQLITE_TMPDIR"], str(temporary))
        self.assertEqual(os.environ["TMPDIR"], str(temporary))
        self.assertEqual(stat.S_IMODE(temporary.stat().st_mode), 0o700)
        socket_info = socket_path.lstat()
        self.assertTrue(stat.S_ISSOCK(socket_info.st_mode))
        self.assertEqual(stat.S_IMODE(socket_info.st_mode), 0o660)
        self.assertEqual(socket_info.st_uid, self.uid)
        self.assertEqual(socket_info.st_gid, self.gid)
        self.assertEqual(socket_info.st_nlink, 1)

        thread, results, errors = self._serve_in_thread(worker)
        client_result = self._client().connect_and_handshake()
        self._join(thread)
        self.assertEqual(errors, [])
        self.assertEqual(len(results), 1)
        self.assertEqual(client_result.protocol, PROTOCOL_NAME_V2)
        self.assertEqual(client_result.capabilities, V2_CAPABILITIES)
        self.assertEqual(results[0], client_result)

        worker.close()
        self.assertFalse(socket_path.exists())
        self.assertFalse(created[0].is_open)
        for name, value in self._old_environment.items():
            self.assertEqual(os.environ.get(name), value)

    def test_stale_socket_is_preserved_for_operator_action(self) -> None:
        socket_path = self.settings.socket_path
        stale = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        stale.bind(str(socket_path))
        socket_path.chmod(0o660)
        self.addCleanup(socket_path.unlink, missing_ok=True)
        self.addCleanup(stale.close)
        before = socket_path.lstat()
        factory = mock.Mock()
        worker = self._worker(storage_factory=factory)
        with self.assertRaisesRegex(
            StorageBoundaryError,
            "^storage:isolation_unavailable$",
        ):
            worker.start()
        after = socket_path.lstat()
        self.assertEqual((after.st_dev, after.st_ino), (before.st_dev, before.st_ino))
        factory.assert_called_once()

    def test_existing_regular_file_is_not_replaced(self) -> None:
        socket_path = self.settings.socket_path
        socket_path.write_bytes(b"operator-sentinel")
        worker = self._worker()
        with self.assertRaisesRegex(
            StorageBoundaryError,
            "^storage:isolation_unavailable$",
        ):
            worker.start()
        self.assertEqual(socket_path.read_bytes(), b"operator-sentinel")

    def test_publication_race_never_overwrites_new_destination(self) -> None:
        socket_path = self.settings.socket_path
        real_rename = listener_module.rename_noreplace

        def create_then_rename(
            source_fd: int,
            source: str,
            destination_fd: int,
            destination: str,
        ) -> None:
            socket_path.write_bytes(b"foreign-sentinel")
            real_rename(source_fd, source, destination_fd, destination)

        worker = self._worker()
        with mock.patch(
            "bloodclaw.storage.listener.rename_noreplace",
            side_effect=create_then_rename,
        ):
            with self.assertRaisesRegex(
                StorageBoundaryError,
                "^storage:isolation_unavailable$",
            ):
                worker.start()
        self.assertEqual(socket_path.read_bytes(), b"foreign-sentinel")
        self.assertEqual(list(self.storage_leaf.glob(".*.sock")), [])

    def test_wrong_runtime_leaf_mode_stops_before_storage_open(self) -> None:
        self.storage_leaf.chmod(0o755)
        factory = mock.Mock()
        worker = self._worker(storage_factory=factory)
        with self.assertRaisesRegex(
            StorageBoundaryError,
            "^storage:isolation_unavailable$",
        ):
            worker.start()
        factory.assert_not_called()
        self.assertFalse(self.settings.socket_path.exists())

    def test_runtime_symlink_stops_before_storage_open(self) -> None:
        real_leaf = self.runtime_root / "real-leaf"
        self.storage_leaf.rename(real_leaf)
        self.storage_leaf.symlink_to(real_leaf, target_is_directory=True)
        factory = mock.Mock()
        worker = self._worker(storage_factory=factory)
        with self.assertRaisesRegex(
            StorageBoundaryError,
            "^storage:isolation_unavailable$",
        ):
            worker.start()
        factory.assert_not_called()

    def test_unsafe_temp_directory_stops_before_storage_open(self) -> None:
        temporary = self.data_root / ".tmp"
        temporary.mkdir(mode=0o755)
        temporary.chmod(0o755)
        factory = mock.Mock()
        worker = self._worker(storage_factory=factory)
        with self.assertRaisesRegex(
            StorageBoundaryError,
            "^storage:isolation_unavailable$",
        ):
            worker.start()
        factory.assert_not_called()

    def test_rogue_same_uid_process_stops_before_storage_open(self) -> None:
        factory = mock.Mock()
        worker = self._worker(
            processes=lambda: [(os.getpid(), self.uid), (os.getpid() + 1, self.uid)],
            storage_factory=factory,
        )
        with self.assertRaisesRegex(
            StorageBoundaryError,
            "^storage:isolation_unavailable$",
        ):
            worker.start()
        factory.assert_not_called()

    def test_real_proc_scanner_uses_no_subprocess_and_sees_own_pid(self) -> None:
        with mock.patch("subprocess.run") as run:
            rows = listener_module._process_ids()
        run.assert_not_called()
        self.assertIn((os.getpid(), self.uid), rows)
        self.assertIn((os.getpid(), os.getuid()), rows)

    def test_proc_scanner_emits_real_and_effective_uid_rows(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _write_proc_status(root, 12345, self.uid + 10, self.uid + 20)
            self.assertEqual(
                listener_module._process_ids(root),
                [(12345, self.uid + 10), (12345, self.uid + 20)],
            )

    def test_proc_scanner_own_row_allows_start(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _write_proc_status(root, os.getpid(), self.uid, self.uid)
            worker = self._worker(processes=lambda: listener_module._process_ids(root))
            worker.start()
            self.assertTrue(worker.is_published)
            worker.close()

    def test_proc_scanner_real_and_effective_rogue_rows_are_denied(self) -> None:
        for name, real_uid, effective_uid in (
            ("real", self.uid, self.uid + 1),
            ("effective", self.uid + 1, self.uid),
        ):
            with self.subTest(name=name):
                with tempfile.TemporaryDirectory() as temporary:
                    root = Path(temporary)
                    _write_proc_status(root, os.getpid(), self.uid, self.uid)
                    _write_proc_status(root, os.getpid() + 1, real_uid, effective_uid)
                    factory = mock.Mock()
                    worker = self._worker(
                        processes=lambda: listener_module._process_ids(root),
                        storage_factory=factory,
                    )
                    with self.assertRaisesRegex(
                        StorageBoundaryError,
                        "^storage:isolation_unavailable$",
                    ):
                        worker.start()
                    factory.assert_not_called()

    def test_proc_scanner_live_same_uid_child_is_denied(self) -> None:
        child = subprocess.Popen(
            ["/usr/bin/sleep", "30"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            rows = listener_module._process_ids()
            self.assertIn((child.pid, self.uid), rows)
            selected = [row for row in rows if row[0] in {os.getpid(), child.pid}]
            factory = mock.Mock()
            worker = self._worker(
                processes=lambda: selected,
                storage_factory=factory,
            )
            with self.assertRaisesRegex(
                StorageBoundaryError,
                "^storage:isolation_unavailable$",
            ):
                worker.start()
            factory.assert_not_called()
        finally:
            if child.poll() is None:
                child.terminate()
            child.wait(timeout=3)

    def test_proc_scanner_skips_vanished_entry_only(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _write_proc_status(root, os.getpid(), self.uid, self.uid)
            rogue_pid = os.getpid() + 1
            _write_proc_status(root, rogue_pid, self.uid, self.uid)
            real_read = listener_module._read_process_status

            def read_with_exit(path: Path) -> str:
                if path.parent.name == str(rogue_pid):
                    raise FileNotFoundError
                return real_read(path)

            with mock.patch(
                "bloodclaw.storage.listener._read_process_status",
                side_effect=read_with_exit,
            ):
                self.assertEqual(
                    listener_module._process_ids(root),
                    [(os.getpid(), self.uid)],
                )

    def test_proc_scanner_permission_error_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _write_proc_status(root, os.getpid(), self.uid, self.uid)
            with mock.patch(
                "bloodclaw.storage.listener._read_process_status",
                side_effect=PermissionError,
            ):
                with self.assertRaises(StorageBoundaryError) as caught:
                    listener_module._process_ids(root)
            self.assertEqual(
                str(caught.exception),
                "storage:isolation_unavailable",
            )

    def test_proc_scanner_rejects_malformed_and_oversized_status(self) -> None:
        cases = {
            "missing": "Name:\tsynthetic\n",
            "fields": "Uid:\t1\t2\n",
            "nonnumeric": "Uid:\t1\tnope\t1\t1\n",
            "negative": "Uid:\t-1\t1\t1\t1\n",
            "duplicate": "Uid:\t1\t1\t1\t1\nUid:\t1\t1\t1\t1\n",
            "oversized": "X" * (listener_module._MAX_PROCESS_STATUS_BYTES + 1),
        }
        for name, text in cases.items():
            with self.subTest(name=name):
                with tempfile.TemporaryDirectory() as temporary:
                    root = Path(temporary)
                    _write_proc_text(root, 12345, text)
                    with self.assertRaises(StorageBoundaryError) as caught:
                        listener_module._process_ids(root)
                    self.assertEqual(
                        str(caught.exception),
                        "storage:isolation_unavailable",
                    )

    def test_rogue_process_after_start_is_denied_before_accept(self) -> None:
        rows = [(os.getpid(), self.uid)]
        worker = self._worker(processes=lambda: rows)
        worker.start()
        rows.append((os.getpid() + 1, self.uid))
        with self.assertRaisesRegex(
            StorageBoundaryError,
            "^storage:isolation_unavailable$",
        ):
            worker.serve_once(timeout=1.0)

    def test_rogue_process_after_accept_is_denied_before_handshake(self) -> None:
        calls = 0

        def processes() -> list[tuple[int, int]]:
            nonlocal calls
            calls += 1
            rows = [(os.getpid(), self.uid)]
            if calls == 3:
                rows.append((os.getpid() + 1, self.uid))
            return rows

        worker = self._worker(processes=processes)
        worker.start()
        thread, results, errors = self._serve_in_thread(worker)
        with self.assertRaises(StorageBoundaryError):
            self._client().connect_and_handshake()
        self._join(thread)
        self.assertEqual(calls, 3)
        self.assertEqual(results, [])
        self.assertEqual(len(errors), 1)
        self.assertEqual(str(errors[0]), "storage:isolation_unavailable")

    def test_identity_mismatch_stops_before_storage_open(self) -> None:
        for name, kwargs in (
            ("effective", {"identity_uid": self.uid + 2}),
            ("real", {"real_uid": self.uid + 2}),
            ("group", {"group_gid": self.gid + 1}),
        ):
            with self.subTest(name=name):
                factory = mock.Mock()
                worker = self._worker(storage_factory=factory, **kwargs)
                with self.assertRaisesRegex(
                    StorageBoundaryError,
                    "^storage:isolation_unavailable$",
                ):
                    worker.start()
                factory.assert_not_called()

    def test_migration_failure_is_stable_and_never_publishes(self) -> None:
        closed: list[bool] = []

        class FailingStorage:
            def __init__(self, path: Path) -> None:
                self.path = path

            @property
            def is_open(self) -> bool:
                return False

            def open(self) -> None:
                raise StorageError("sensitive-database-text")

            def close(self) -> None:
                closed.append(True)

            def schema_version(self) -> int:
                return 0

        worker = self._worker(storage_factory=FailingStorage)
        with self.assertRaises(StorageBoundaryError) as caught:
            worker.start()
        self.assertEqual(str(caught.exception), "storage:isolation_unavailable")
        self.assertNotIn("sensitive-database-text", str(caught.exception))
        self.assertEqual(closed, [True])
        self.assertFalse(self.settings.socket_path.exists())

    def test_worker_rejects_wrong_peer_before_request_data(self) -> None:
        worker = self._worker(
            credentials=lambda _conn: (1234, self.gateway_uid + 1, self.gid)
        )
        worker.start()
        thread, results, errors = self._serve_in_thread(worker)
        with self.assertRaises(StorageBoundaryError):
            self._client().connect_and_handshake()
        self._join(thread)
        self.assertEqual(results, [])
        self.assertEqual(len(errors), 1)
        self.assertEqual(str(errors[0]), "storage:peer_denied")

    def test_v1_handshake_has_no_silent_fallback(self) -> None:
        worker = self._worker()
        worker.start()
        thread, results, errors = self._serve_in_thread(worker)
        client = StorageGatewayClient(
            socket_path=self.settings.socket_path,
            gateway_uid=self.gateway_uid,
            storage_uid=self.uid,
            identity=lambda: self.gateway_uid,
            real_identity=lambda: self.gateway_uid,
            credentials=lambda _conn: (4321, self.uid, self.gid),
            nonce_factory=lambda _size: FIXED_NONCE,
            timeout=1.0,
        )
        with self.assertRaises(StorageBoundaryError):
            client.connect_and_handshake()
        self._join(thread)
        self.assertEqual(results, [])
        self.assertEqual(len(errors), 1)
        self.assertEqual(str(errors[0]), "storage:handshake_failed")
        self.assertNotEqual(PROTOCOL_NAME, PROTOCOL_NAME_V2)

    def test_handshake_connection_closes_after_one_response(self) -> None:
        worker = self._worker()
        worker.start()
        raw = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.addCleanup(raw.close)
        raw.settimeout(1.0)
        raw.connect(str(self.settings.socket_path))
        request = {
            "protocol": PROTOCOL_NAME_V2,
            "command": "handshake",
            "nonce": FIXED_NONCE,
        }
        raw.sendall(json.dumps(request, separators=(",", ":")).encode() + b"\n")
        thread, results, errors = self._serve_in_thread(worker)
        payload = bytearray()
        while True:
            chunk = raw.recv(4096)
            if not chunk:
                break
            payload.extend(chunk)
        self._join(thread)
        self.assertEqual(errors, [])
        self.assertEqual(len(results), 1)
        self.assertEqual(payload.count(b"\n"), 1)
        response = json.loads(payload.decode("utf-8"))
        self.assertEqual(response["capabilities"], ["handshake"])

    def test_close_does_not_unlink_a_replaced_socket(self) -> None:
        worker = self._worker()
        worker.start()
        socket_path = self.settings.socket_path
        socket_path.unlink()
        replacement = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        replacement.bind(str(socket_path))
        socket_path.chmod(0o660)
        self.addCleanup(socket_path.unlink, missing_ok=True)
        self.addCleanup(replacement.close)
        replacement_inode = socket_path.lstat().st_ino
        with self.assertRaisesRegex(
            StorageBoundaryError,
            "^storage:isolation_unavailable$",
        ):
            worker.close()
        self.assertEqual(socket_path.lstat().st_ino, replacement_inode)

    def test_missing_client_socket_fails_without_sqlite_fallback(self) -> None:
        with mock.patch("bloodclaw.storage.worker.sqlite3.connect") as connect:
            with self.assertRaisesRegex(
                StorageBoundaryError,
                "^storage:isolation_unavailable$",
            ):
                self._client().connect_and_handshake()
        connect.assert_not_called()

    def test_client_rejects_wrong_socket_mode_before_connect(self) -> None:
        socket_path = self.settings.socket_path
        raw = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        raw.bind(str(socket_path))
        socket_path.chmod(0o600)
        self.addCleanup(socket_path.unlink, missing_ok=True)
        self.addCleanup(raw.close)
        with mock.patch("bloodclaw.storage.boundary.socket.socket") as factory:
            with self.assertRaisesRegex(
                StorageBoundaryError,
                "^storage:isolation_unavailable$",
            ):
                self._client().connect_and_handshake()
        factory.assert_not_called()


class StorageTempPragmaTests(unittest.TestCase):
    def test_temp_store_file_precedes_wal_and_migrations(self) -> None:
        statements: list[str] = []
        real_connect = sqlite3.connect

        class RecordingConnection(sqlite3.Connection):
            def execute(self, sql: str, parameters: Any = ()) -> sqlite3.Cursor:
                statements.append(sql)
                return super().execute(sql, parameters)

        def connect(*args: Any, **kwargs: Any) -> sqlite3.Connection:
            kwargs["factory"] = RecordingConnection
            return real_connect(*args, **kwargs)

        with tempfile.TemporaryDirectory() as temporary:
            storage = Storage(Path(temporary) / "gateway.sqlite")
            with mock.patch(
                "bloodclaw.storage.worker.sqlite3.connect",
                side_effect=connect,
            ):
                storage.open()
            self.addCleanup(storage.close)
        self.assertEqual(
            statements[:3],
            [
                "PRAGMA temp_store=FILE",
                "PRAGMA journal_mode=WAL",
                "PRAGMA foreign_keys=ON",
            ],
        )


if __name__ == "__main__":
    unittest.main()
