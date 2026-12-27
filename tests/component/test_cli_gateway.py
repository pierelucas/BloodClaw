"""Component tests for explicit gateway initialization through the CLI."""

from __future__ import annotations

import io
import json
import os
import sqlite3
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
from bloodclaw.gateway.identity import PrincipalRegistry
from bloodclaw.storage.worker import Storage


class CliGatewayTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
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

    def test_status_before_init_is_uninitialized_and_creates_no_owner(self) -> None:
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
        self.assertEqual(self._principal_count(), 0)
        self.assertFalse((self.data_root / "gateway.lock").exists())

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
            self.assertFalse((self.data_root / "gateway.lock").exists())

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
        self.assertFalse((self.data_root / "gateway.lock").exists())


if __name__ == "__main__":
    unittest.main()
