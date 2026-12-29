"""Real-file and real-CLI proof for AP-2.5 read-only diagnosis."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from pathlib import Path

from bloodclaw.config.loader import GatewayConfig, StorageConfig, save_config
from bloodclaw.gateway.bootstrap import GatewayBootstrap, Readiness
from bloodclaw.gateway.identity import PrincipalRegistry
from bloodclaw.storage.migrations import MIGRATIONS, apply_migrations
from bloodclaw.storage.worker import IncomingMessage, SessionKey, Storage

REPO_ROOT = Path(__file__).parents[2]
GATEWAY_PROCESS = Path(__file__).parents[1] / "support" / "gateway_process.py"


class DiagnoseReadonlyTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._old_umask = os.umask(0o077)
        self.addCleanup(os.umask, self._old_umask)
        self.root = Path(self._tmp.name)
        self.config_path = self.root / "config.toml"
        self.data_root = self.root / "data"
        self.db_path = self.data_root / "gateway.sqlite"
        self.lock_path = self.data_root / "gateway.lock"

    def _save_config(self) -> None:
        save_config(
            self.config_path,
            GatewayConfig(storage=StorageConfig(data_root=self.data_root)),
        )

    def _use_case_root(self, name: str) -> None:
        root = self.root / name
        root.mkdir(mode=0o700)
        self.root = root
        self.config_path = root / "config.toml"
        self.data_root = root / "data"
        self.db_path = self.data_root / "gateway.sqlite"
        self.lock_path = self.data_root / "gateway.lock"

    def _initialize(self) -> None:
        self._save_config()
        bootstrap = GatewayBootstrap(self.config_path)
        try:
            result = bootstrap.initialize(env={})
        finally:
            bootstrap.stop()
        self.assertEqual(result.readiness, Readiness.READY)

    def _write_lock(self) -> None:
        self.data_root.mkdir(mode=0o700, exist_ok=True)
        payload = (
            json.dumps(
                {
                    "boot_id": "boot-diagnostic",
                    "pid": os.getpid(),
                    "started_at": 1,
                },
                separators=(",", ":"),
            ).encode()
            + b"\n"
        )
        self.lock_path.write_bytes(payload)
        self.lock_path.chmod(0o600)

    def _create_v4(self) -> None:
        self._save_config()
        self.data_root.mkdir(mode=0o700)
        conn = sqlite3.connect(self.db_path)
        try:
            apply_migrations(conn, MIGRATIONS[:4])
        finally:
            conn.close()
        self.db_path.chmod(0o600)
        self._write_lock()

    @staticmethod
    def _file_state(path: Path) -> tuple[object, ...] | None:
        try:
            info = path.lstat()
        except FileNotFoundError:
            return None
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        return (
            info.st_dev,
            info.st_ino,
            info.st_mode,
            info.st_uid,
            info.st_nlink,
            info.st_size,
            info.st_mtime_ns,
            info.st_ctime_ns,
            digest,
        )

    @staticmethod
    def _file_identity(path: Path) -> tuple[object, ...] | None:
        try:
            info = path.lstat()
        except FileNotFoundError:
            return None
        return (
            info.st_dev,
            info.st_ino,
            info.st_mode,
            info.st_uid,
            info.st_nlink,
        )

    def _states(self) -> dict[str, tuple[object, ...] | None]:
        return {
            name: self._file_state(self.data_root / name)
            for name in (
                "gateway.lock",
                "gateway.sqlite",
                "gateway.sqlite-wal",
                "gateway.sqlite-shm",
            )
        }

    def _assert_original_unchanged(
        self, before: dict[str, tuple[object, ...] | None]
    ) -> None:
        after = self._states()
        for name in ("gateway.lock", "gateway.sqlite", "gateway.sqlite-wal"):
            self.assertEqual(after[name], before[name], name)
        before_shm = before["gateway.sqlite-shm"]
        self.assertEqual(
            self._file_identity(self.data_root / "gateway.sqlite-shm"),
            None if before_shm is None else before_shm[:5],
        )

    def _process_env(self) -> dict[str, str]:
        return {
            "PYTHONPATH": str(REPO_ROOT / "src"),
            "PATH": "/usr/bin:/bin",
            "HOME": str(self.root),
            "PYTHONDONTWRITEBYTECODE": "1",
        }

    def _run_cli(self, command: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(  # noqa: S603
            [
                sys.executable,
                "-m",
                "bloodclaw.cli",
                "gateway",
                "--config",
                str(self.config_path),
                command,
            ],
            capture_output=True,
            text=True,
            cwd=self.root,
            env=self._process_env(),
            timeout=15,
        )

    @staticmethod
    def _reap_process(process: subprocess.Popen[str]) -> None:
        if process.poll() is None:
            process.kill()
        try:
            process.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate(timeout=5)

    def _launch_gateway(self) -> tuple[subprocess.Popen[str], Path]:
        ready = self.root / f"ready-{uuid.uuid4().hex}.json"
        process = subprocess.Popen(  # noqa: S603
            [
                sys.executable,
                str(GATEWAY_PROCESS),
                "hold",
                "--config",
                str(self.config_path),
                "--ready",
                str(ready),
                "--work",
                "none",
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            cwd=self.root,
            env=self._process_env(),
        )
        self.addCleanup(self._reap_process, process)
        return process, ready

    def _wait_ready(
        self, process: subprocess.Popen[str], ready: Path
    ) -> dict[str, object]:
        deadline = time.monotonic() + 10
        while not ready.exists():
            if process.poll() is not None:
                stdout, stderr = process.communicate(timeout=5)
                self.fail(f"gateway exited early: {stdout} {stderr}")
            if time.monotonic() >= deadline:
                self.fail("gateway ready timeout")
            time.sleep(0.02)
        return json.loads(ready.read_text(encoding="utf-8"))

    def _stop_gateway(self, process: subprocess.Popen[str]) -> None:
        stdout, stderr = process.communicate(input="", timeout=10)
        self.assertEqual(process.returncode, 0, stdout + stderr)

    def test_diagnose_creates_no_lock(self) -> None:
        self._save_config()
        result = GatewayBootstrap(self.config_path).diagnose_readonly(env={})
        self.assertEqual(result["readiness"], Readiness.FAILED)
        self.assertEqual(result["status"], "uninitialized")
        self.assertFalse(self.data_root.exists())

    def test_diagnose_does_not_migrate(self) -> None:
        self._create_v4()
        before = self._states()
        result = GatewayBootstrap(self.config_path).diagnose_readonly(env={})
        self.assertEqual(result["status"], "migration_pending")
        self._assert_original_unchanged(before)

    def test_diagnose_does_not_write_wal(self) -> None:
        self._initialize()
        before = self._states()
        result = GatewayBootstrap(self.config_path).diagnose_readonly(env={})
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["snapshot"], "offline")
        self._assert_original_unchanged(before)

    def test_diagnose_uninitialized_without_creating_db(self) -> None:
        self._save_config()
        self.data_root.mkdir(mode=0o700)
        result = GatewayBootstrap(self.config_path).diagnose_readonly(env={})
        self.assertEqual(result["status"], "uninitialized")
        self.assertEqual(list(self.data_root.iterdir()), [])

    def test_diagnose_transition_pending_without_writes(self) -> None:
        self._initialize()
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute(
                "UPDATE gateway_state SET value = 'pending' "
                "WHERE key = 'session_metadata_transition'"
            )
            conn.commit()
        finally:
            conn.close()
        before = self._states()
        result = GatewayBootstrap(self.config_path).diagnose_readonly(env={})
        self.assertEqual(result["status"], "transition_pending")
        self._assert_original_unchanged(before)

    def test_diagnose_counters_match_storage(self) -> None:
        self._initialize()
        storage = Storage(self.db_path)
        storage.open()
        try:
            principal = PrincipalRegistry(storage).resolve_local_owner(uid=os.getuid())
            session = storage.ensure_session(
                SessionKey("account", "cli", "one", ""),
                principal,
                created_at=1,
            )
            storage.accept_message(
                IncomingMessage("message-1", session.key, "user", "synthetic"),
                principal,
                created_at=2,
            )
            storage.insert_queue_item(
                session.session_id,
                "message-1",
                "normal",
                principal,
                enqueued_at=2,
                max_depth=32,
            )
            expected = storage.stats(principal)
        finally:
            storage.close()
        before = self._states()
        result = GatewayBootstrap(self.config_path).diagnose_readonly(env={})
        self.assertEqual(result["status"], "ok")
        for key in (
            "schema_version",
            "paused",
            "messages",
            "sessions",
            "turns",
            "next_message_seq",
            "max_message_seq",
            "queue_depths",
        ):
            self.assertEqual(result[key], expected[key], key)
        self.assertEqual(result["messages"], 1)
        self.assertEqual(result["sessions"], 1)
        self.assertEqual(
            result["queue_depths"],
            {
                session.session_id: {
                    "normal": {"queued": 1, "running": 0},
                    "control": {"queued": 0, "running": 0},
                }
            },
        )
        self._assert_original_unchanged(before)

    def test_diagnose_while_other_generation_running(self) -> None:
        self._initialize()
        process, ready_path = self._launch_gateway()
        ready = self._wait_ready(process, ready_path)
        before = self._states()
        completed = self._run_cli("diagnose")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(completed.stderr, "")
        result = json.loads(completed.stdout)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["snapshot"], "online")
        self.assertEqual(result["queue_depths"], {})
        self.assertEqual(result["lock"]["mode"], "online")
        self.assertEqual(result["lock"]["pid"], ready["pid"])
        self.assertIsNone(process.poll())
        self._assert_original_unchanged(before)
        self._stop_gateway(process)

    def test_diagnose_corrupt_db_is_stable(self) -> None:
        self._save_config()
        self.data_root.mkdir(mode=0o700)
        self.db_path.write_bytes(b"not-a-sqlite-database")
        self.db_path.chmod(0o600)
        self._write_lock()
        before = self._states()
        result = GatewayBootstrap(self.config_path).diagnose_readonly(env={})
        self.assertEqual(result["status"], "corrupt")
        self.assertNotIn("not-a-sqlite-database", str(result))
        self._assert_original_unchanged(before)

    def test_diagnose_existing_db_requires_lock(self) -> None:
        self._initialize()
        self.lock_path.unlink()
        before = self._states()
        result = GatewayBootstrap(self.config_path).diagnose_readonly(env={})
        self.assertEqual(result["status"], "incomplete")
        self.assertFalse(self.lock_path.exists())
        self._assert_original_unchanged(before)

    def test_diagnose_rejects_malformed_schema_version(self) -> None:
        values: tuple[object, ...] = (
            "raw-version",
            1.5,
            None,
            "multiple",
            "empty",
        )
        for index, value in enumerate(values):
            with self.subTest(value=value):
                self._use_case_root(f"schema-{index}")
                self._initialize()
                conn = sqlite3.connect(self.db_path)
                try:
                    conn.execute("DROP TABLE schema_version")
                    conn.execute("CREATE TABLE schema_version (version)")
                    if value == "empty":
                        pass
                    elif value == "multiple":
                        conn.executemany(
                            "INSERT INTO schema_version (version) VALUES (?)",
                            [(5,), (5,)],
                        )
                    else:
                        conn.execute(
                            "INSERT INTO schema_version (version) VALUES (?)",
                            (value,),
                        )
                    conn.commit()
                finally:
                    conn.close()
                before = self._states()
                result = GatewayBootstrap(self.config_path).diagnose_readonly(env={})
                self.assertEqual(result["status"], "corrupt")
                self.assertEqual(result["error"], "storage:schema_version_conflict")
                self.assertNotIn("raw-version", str(result))
                self._assert_original_unchanged(before)

    def test_diagnose_corrupt_state_uses_corrupt_status(self) -> None:
        cases = (
            ("paused", "invalid"),
            ("recovery_pending", "invalid"),
            ("next_message_seq", "invalid"),
        )
        for index, (key, value) in enumerate(cases):
            with self.subTest(key=key):
                self._use_case_root(f"state-{index}")
                self._initialize()
                conn = sqlite3.connect(self.db_path)
                try:
                    conn.execute(
                        "INSERT INTO gateway_state (key, value) VALUES (?, ?) "
                        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                        (key, value),
                    )
                    conn.commit()
                finally:
                    conn.close()
                before = self._states()
                result = GatewayBootstrap(self.config_path).diagnose_readonly(env={})
                self.assertEqual(result["status"], "corrupt")
                self._assert_original_unchanged(before)

    def test_diagnose_online_missing_wal_is_not_created(self) -> None:
        self._initialize()
        process, ready_path = self._launch_gateway()
        self._wait_ready(process, ready_path)
        wal_path = self.data_root / "gateway.sqlite-wal"
        held_path = self.data_root / "gateway.sqlite-wal-held"
        self.assertTrue(wal_path.exists())
        os.replace(wal_path, held_path)
        try:
            before = self._states()
            held_before = self._file_state(held_path)
            completed = self._run_cli("diagnose")
            self.assertEqual(completed.returncode, 1)
            result = json.loads(completed.stdout)
            self.assertEqual(result["status"], "incomplete")
            self.assertEqual(result["error"], "storage:missing")
            self.assertFalse(wal_path.exists())
            self.assertEqual(self._file_state(held_path), held_before)
            self._assert_original_unchanged(before)
        finally:
            if held_path.exists():
                os.replace(held_path, wal_path)
            self._stop_gateway(process)

    def test_diagnose_online_requires_live_shm(self) -> None:
        self._initialize()
        process, ready_path = self._launch_gateway()
        self._wait_ready(process, ready_path)
        shm_path = self.data_root / "gateway.sqlite-shm"
        held_path = self.data_root / "gateway.sqlite-shm-held"
        os.replace(shm_path, held_path)
        try:
            before = self._states()
            completed = self._run_cli("diagnose")
            self.assertEqual(completed.returncode, 1)
            result = json.loads(completed.stdout)
            self.assertEqual(result["status"], "incomplete")
            self._assert_original_unchanged(before)
        finally:
            if held_path.exists():
                os.replace(held_path, shm_path)
            self._stop_gateway(process)


if __name__ == "__main__":
    unittest.main()
