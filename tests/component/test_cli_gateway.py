"""Component tests for explicit gateway initialization through the CLI."""

from __future__ import annotations

import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from bloodclaw.cli import main
from bloodclaw.config.loader import (
    GatewayConfig,
    StorageConfig,
    load_config,
    save_config,
)
from bloodclaw.gateway.bootstrap import (
    BootstrapError,
    GatewayBootstrap,
    Readiness,
)
from bloodclaw.gateway.identity import PrincipalRegistry
from bloodclaw.storage.worker import Storage

REPO_ROOT = Path(__file__).parents[2]


class CliGatewayTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._old_umask = os.umask(0o077)
        self.addCleanup(os.umask, self._old_umask)
        self.root = Path(self._tmp.name)
        self.config_path = self.root / "config.toml"
        self.data_root = self.root / "data"

    def _run(self, *args: str) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(list(args))
        return code, stdout.getvalue(), stderr.getvalue()

    def _principal_count(self) -> int:
        conn = sqlite3.connect(str(self.data_root / "gateway.sqlite"))
        try:
            return int(conn.execute("SELECT COUNT(*) FROM principals").fetchone()[0])
        finally:
            conn.close()

    def _insert_legacy_session(self) -> None:
        conn = sqlite3.connect(str(self.data_root / "gateway.sqlite"))
        try:
            conn.execute(
                "INSERT INTO sessions "
                "(session_id, account, channel, conversation, topic, created_at, "
                "session_type, provenance, owner_principal, updated_at) "
                "VALUES ('sess-legacy', 'legacy', 'cli', 'one', '', 1, "
                "'primary', 'untrusted', NULL, 0)"
            )
            conn.commit()
        finally:
            conn.close()

    def _run_claim_process(self) -> subprocess.CompletedProcess[str]:
        return subprocess.run(  # noqa: S603
            [
                sys.executable,
                "-m",
                "bloodclaw.cli",
                "gateway",
                "--config",
                str(self.config_path),
                "claim-legacy",
            ],
            capture_output=True,
            text=True,
            cwd=self.root,
            env={
                "PYTHONPATH": str(REPO_ROOT / "src"),
                "PATH": "/usr/bin:/bin",
                "HOME": str(self.root),
                "PYTHONDONTWRITEBYTECODE": "1",
            },
            timeout=10,
        )

    def _null_owner_count(self) -> int:
        conn = sqlite3.connect(str(self.data_root / "gateway.sqlite"))
        try:
            return int(
                conn.execute(
                    "SELECT COUNT(*) FROM sessions WHERE owner_principal IS NULL"
                ).fetchone()[0]
            )
        finally:
            conn.close()

    def test_status_and_diagnose_before_init_create_nothing(self) -> None:
        save_config(
            self.config_path,
            GatewayConfig(storage=StorageConfig(data_root=self.data_root)),
        )
        code, stdout, stderr = self._run(
            "gateway", "--config", str(self.config_path), "status"
        )
        self.assertEqual(code, 1)
        self.assertEqual(stdout, "")
        self.assertIn("status:failed:identity:uninitialized", stderr)
        code, stdout, stderr = self._run(
            "gateway", "--config", str(self.config_path), "diagnose"
        )
        self.assertEqual(code, 1)
        self.assertEqual(stderr, "")
        self.assertEqual(json.loads(stdout)["status"], "uninitialized")
        self.assertFalse((self.data_root / "gateway.sqlite").exists())
        self.assertFalse((self.data_root / "gateway.lock").exists())
        self.assertFalse(self.data_root.exists())

    def test_init_creates_one_owner_and_status_reuses_it(self) -> None:
        code, stdout, stderr = self._run(
            "gateway",
            "--config",
            str(self.config_path),
            "init",
            "--data-root",
            str(self.data_root),
        )
        self.assertEqual(code, 0)
        self.assertIn(f"created:{self.config_path}", stdout)
        self.assertEqual(stderr, "")
        self.assertTrue(self.config_path.exists())
        self.assertEqual(self._principal_count(), 1)

        code, stdout, stderr = self._run(
            "gateway", "--config", str(self.config_path), "status"
        )
        self.assertEqual(code, 0)
        self.assertEqual(stderr, "")
        status = json.loads(stdout)
        self.assertEqual(status["schema_version"], 5)
        self.assertEqual(status["sessions"], 0)
        self.assertEqual(status["messages"], 0)
        self.assertEqual(status["queue_depths"], {})
        self.assertEqual(self._principal_count(), 1)

        code, _, stderr = self._run(
            "gateway",
            "--config",
            str(self.config_path),
            "init",
            "--data-root",
            str(self.data_root),
        )
        self.assertEqual(code, 1)
        self.assertIn("config_exists", stderr)
        self.assertEqual(self._principal_count(), 1)

    def test_failed_init_does_not_publish_config(self) -> None:
        self.data_root.mkdir(parents=True)
        storage = Storage(self.data_root / "gateway.sqlite")
        storage.open()
        try:
            PrincipalRegistry(storage).initialize_local_owner(
                uid=os.getuid() + 1, created_at=1
            )
        finally:
            storage.close()

        code, stdout, stderr = self._run(
            "gateway",
            "--config",
            str(self.config_path),
            "init",
            "--data-root",
            str(self.data_root),
        )
        self.assertEqual(code, 1)
        self.assertEqual(stdout, "")
        self.assertIn("init_failed:identity:scope_denied", stderr)
        self.assertFalse(self.config_path.exists())
        self.assertEqual(self._principal_count(), 1)

    def test_init_pins_published_root_against_environment_override(self) -> None:
        override_root = self.root / "override-data"
        with mock.patch.dict(os.environ, {"BLOODCLAW_DATA_ROOT": str(override_root)}):
            code, _, stderr = self._run(
                "gateway",
                "--config",
                str(self.config_path),
                "init",
                "--data-root",
                str(self.data_root),
            )
        self.assertEqual(code, 0)
        self.assertEqual(stderr, "")
        self.assertFalse(override_root.exists())
        published = load_config(self.config_path, env={})
        self.assertEqual(published.storage.data_root, self.data_root.resolve())
        self.assertEqual(self._principal_count(), 1)
        code, _, stderr = self._run(
            "gateway", "--config", str(self.config_path), "status"
        )
        self.assertEqual(code, 0)
        self.assertEqual(stderr, "")

    def test_state_read_failure_is_stable_and_releases_lock(self) -> None:
        code, _, _ = self._run(
            "gateway",
            "--config",
            str(self.config_path),
            "init",
            "--data-root",
            str(self.data_root),
        )
        self.assertEqual(code, 0)
        conn = sqlite3.connect(str(self.data_root / "gateway.sqlite"))
        try:
            conn.execute("DROP TABLE gateway_state")
            conn.commit()
        finally:
            conn.close()

        for _ in range(2):
            code, stdout, stderr = self._run(
                "gateway", "--config", str(self.config_path), "status"
            )
            self.assertEqual(code, 1)
            self.assertEqual(stdout, "")
            self.assertEqual(stderr.strip(), "status:failed:storage:OperationalError")
            self.assertNotIn("no such table", stderr)
            self.assertTrue((self.data_root / "gateway.lock").exists())

    def test_stats_failure_is_structured_and_releases_lock(self) -> None:
        code, _, _ = self._run(
            "gateway",
            "--config",
            str(self.config_path),
            "init",
            "--data-root",
            str(self.data_root),
        )
        self.assertEqual(code, 0)
        conn = sqlite3.connect(str(self.data_root / "gateway.sqlite"))
        try:
            conn.execute("DROP TABLE messages")
            conn.commit()
        finally:
            conn.close()

        code, stdout, stderr = self._run(
            "gateway", "--config", str(self.config_path), "diagnose"
        )
        self.assertEqual(code, 1)
        self.assertEqual(stderr, "")
        diagnostic = json.loads(stdout)
        self.assertEqual(diagnostic["readiness"], "failed")
        self.assertEqual(diagnostic["error"], "storage:OperationalError")
        self.assertNotIn("no such table", stdout)
        self.assertTrue((self.data_root / "gateway.lock").exists())

    def test_claim_legacy_real_processes_print_only_newly_claimed_count(self) -> None:
        code, _, _ = self._run(
            "gateway",
            "--config",
            str(self.config_path),
            "init",
            "--data-root",
            str(self.data_root),
        )
        self.assertEqual(code, 0)
        self._insert_legacy_session()

        first = self._run_claim_process()
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(first.stdout, "1\n")
        self.assertEqual(first.stderr, "")
        second = self._run_claim_process()
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(second.stdout, "0\n")
        self.assertEqual(second.stderr, "")
        self.assertEqual(self._null_owner_count(), 0)

    def test_claim_legacy_real_process_denied_while_lock_is_held(self) -> None:
        code, _, _ = self._run(
            "gateway",
            "--config",
            str(self.config_path),
            "init",
            "--data-root",
            str(self.data_root),
        )
        self.assertEqual(code, 0)
        self._insert_legacy_session()
        blocker = GatewayBootstrap(self.config_path)
        result = blocker.start(env={})
        self.addCleanup(blocker.stop)
        self.assertEqual(result.readiness, Readiness.READY)

        denied = self._run_claim_process()
        self.assertEqual(denied.returncode, 1)
        self.assertEqual(denied.stdout, "")
        self.assertIn("claim_failed:already_running", denied.stderr)
        self.assertEqual(self._null_owner_count(), 1)

    def test_claim_count_remains_visible_when_stop_fails(self) -> None:
        code, _, _ = self._run(
            "gateway",
            "--config",
            str(self.config_path),
            "init",
            "--data-root",
            str(self.data_root),
        )
        self.assertEqual(code, 0)
        self._insert_legacy_session()
        original_stop = GatewayBootstrap.stop

        def stop_then_fail(bootstrap: GatewayBootstrap) -> None:
            original_stop(bootstrap)
            raise BootstrapError("stop_failed")

        with mock.patch.object(GatewayBootstrap, "stop", new=stop_then_fail):
            code, stdout, stderr = self._run(
                "gateway",
                "--config",
                str(self.config_path),
                "claim-legacy",
            )
        self.assertEqual(code, 1)
        self.assertEqual(stdout, "1\n")
        self.assertIn("gateway_failed:stop_failed", stderr)
        self.assertEqual(self._null_owner_count(), 0)

        code, stdout, stderr = self._run(
            "gateway", "--config", str(self.config_path), "claim-legacy"
        )
        self.assertEqual(code, 0, stderr)
        self.assertEqual(stdout, "0\n")


if __name__ == "__main__":
    unittest.main()
