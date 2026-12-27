"""Component tests for the gateway bootstrap sequence."""

from __future__ import annotations

import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from bloodclaw.config.loader import GatewayConfig, StorageConfig, save_config
from bloodclaw.gateway.bootstrap import (
    BootstrapError,
    GatewayBootstrap,
    Readiness,
)
from bloodclaw.gateway.identity import PrincipalRegistry
from bloodclaw.storage.worker import Storage


class BootstrapTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.config_path = self.root / "config.toml"
        self.data_root = self.root / "data"
        save_config(
            self.config_path,
            GatewayConfig(storage=StorageConfig(data_root=self.data_root)),
        )
        self.uid = os.getuid()
        bootstrap = GatewayBootstrap(self.config_path)
        try:
            result = bootstrap.initialize(env={})
        finally:
            bootstrap.stop()
        self.assertEqual(result.readiness, Readiness.READY)

    def _principal_count(self) -> int:
        conn = sqlite3.connect(str(self.data_root / "gateway.sqlite"))
        try:
            return int(conn.execute("SELECT COUNT(*) FROM principals").fetchone()[0])
        finally:
            conn.close()

    def test_successful_start_is_ready(self) -> None:
        bootstrap = GatewayBootstrap(self.config_path)
        result = bootstrap.start(env={})
        self.addCleanup(bootstrap.stop)
        self.assertEqual(result.readiness, Readiness.READY)
        self.assertIsNotNone(result.storage)

    def test_second_generation_rejected(self) -> None:
        """Exactly one writing gateway generation per data root."""
        first = GatewayBootstrap(self.config_path)
        result = first.start(env={})
        self.addCleanup(first.stop)
        self.assertEqual(result.readiness, Readiness.READY)

        second = GatewayBootstrap(self.config_path)
        result2 = second.start(env={})
        self.assertEqual(result2.readiness, Readiness.FAILED)
        self.assertEqual(result2.error, "already_running")

    def test_stop_releases_ownership(self) -> None:
        first = GatewayBootstrap(self.config_path)
        first.start(env={})
        first.stop()

        second = GatewayBootstrap(self.config_path)
        result = second.start(env={})
        self.addCleanup(second.stop)
        self.assertEqual(result.readiness, Readiness.READY)

    def test_pause_survives_restart(self) -> None:
        """Global pause is persisted and survives a gateway restart."""
        bootstrap = GatewayBootstrap(self.config_path)
        bootstrap.start(env={})
        bootstrap.pause()
        self.assertTrue(bootstrap.is_paused())
        bootstrap.stop()

        bootstrap2 = GatewayBootstrap(self.config_path)
        result = bootstrap2.start(env={})
        self.addCleanup(bootstrap2.stop)
        self.assertEqual(result.readiness, Readiness.PAUSED)
        self.assertTrue(bootstrap2.is_paused())

    def test_resume_after_restart(self) -> None:
        bootstrap = GatewayBootstrap(self.config_path)
        bootstrap.start(env={})
        bootstrap.pause()
        bootstrap.stop()

        bootstrap2 = GatewayBootstrap(self.config_path)
        bootstrap2.start(env={})
        self.addCleanup(bootstrap2.stop)
        bootstrap2.resume()
        self.assertFalse(bootstrap2.is_paused())

    def test_invalid_config_blocks_start(self) -> None:
        self.config_path.write_text("{invalid toml", encoding="utf-8")
        bootstrap = GatewayBootstrap(self.config_path)
        result = bootstrap.start(env={})
        self.assertEqual(result.readiness, Readiness.FAILED)
        self.assertIsNotNone(result.error)

    def test_unknown_config_key_blocks_start(self) -> None:
        self.config_path.write_text(
            f'[storage]\ndata_root = "{self.data_root}"\nunsafe = true\n',
            encoding="utf-8",
        )
        bootstrap = GatewayBootstrap(self.config_path)
        result = bootstrap.start(env={})
        self.assertEqual(result.readiness, Readiness.FAILED)

    def test_diagnose_readonly(self) -> None:
        bootstrap = GatewayBootstrap(self.config_path)
        bootstrap.start(env={})
        self.addCleanup(bootstrap.stop)
        diag = bootstrap.diagnose()
        self.assertIn("readiness", diag)
        self.assertIn("schema_version", diag)
        self.assertIn("paused", diag)

    def test_diagnose_before_start(self) -> None:
        bootstrap = GatewayBootstrap(self.config_path)
        diag = bootstrap.diagnose()
        self.assertEqual(diag["readiness"], Readiness.FAILED)

    def test_pause_before_start_raises(self) -> None:
        bootstrap = GatewayBootstrap(self.config_path)
        with self.assertRaises(BootstrapError):
            bootstrap.pause()

    def test_env_override_data_root(self) -> None:
        override_root = self.root / "override-data"
        bootstrap = GatewayBootstrap(self.config_path)
        result = bootstrap.initialize(env={"BLOODCLAW_DATA_ROOT": str(override_root)})
        self.addCleanup(bootstrap.stop)
        self.assertEqual(result.readiness, Readiness.READY)
        self.assertTrue((override_root / "gateway.lock").exists())
        self.assertTrue((override_root / "gateway.sqlite").exists())
        self.assertEqual(self._principal_count(), 1)

    def test_restart_reuses_one_owner(self) -> None:
        first = GatewayBootstrap(self.config_path)
        self.addCleanup(first.stop)
        result = first.start(env={})
        self.assertEqual(result.readiness, Readiness.READY)
        self.assertIsNotNone(result.principal)
        principal_id = result.principal.principal_id
        self.assertEqual(self._principal_count(), 1)
        first.stop()

        second = GatewayBootstrap(self.config_path)
        self.addCleanup(second.stop)
        restarted = second.start(env={})
        self.assertEqual(restarted.readiness, Readiness.READY)
        self.assertIsNotNone(restarted.principal)
        self.assertEqual(restarted.principal.principal_id, principal_id)
        self.assertEqual(self._principal_count(), 1)

    def test_foreign_uid_is_denied_without_insert(self) -> None:
        with mock.patch(
            "bloodclaw.gateway.bootstrap.os.getuid", return_value=self.uid + 1
        ):
            foreign = GatewayBootstrap(self.config_path)
            self.addCleanup(foreign.stop)
            result = foreign.start(env={})

        self.assertEqual(result.readiness, Readiness.FAILED)
        self.assertIn("scope_denied", result.error or "")
        self.assertEqual(self._principal_count(), 1)

    def test_revoked_owner_blocks_start(self) -> None:
        first = GatewayBootstrap(self.config_path)
        result = first.start(env={})
        self.assertIsNotNone(result.principal)
        self.assertIsNotNone(result.storage)
        PrincipalRegistry(result.storage).revoke(
            result.principal.principal_id, revoked_at=2
        )
        first.stop()

        second = GatewayBootstrap(self.config_path)
        self.addCleanup(second.stop)
        restarted = second.start(env={})
        self.assertEqual(restarted.readiness, Readiness.FAILED)
        self.assertIn("principal_revoked", restarted.error or "")
        self.assertEqual(self._principal_count(), 1)

    def test_corrupt_principal_store_blocks_start_without_traceback(self) -> None:
        conn = sqlite3.connect(str(self.data_root / "gateway.sqlite"))
        try:
            conn.execute("DROP TABLE principals")
            conn.execute("CREATE TABLE principals (wrong TEXT)")
            conn.commit()
        finally:
            conn.close()

        second = GatewayBootstrap(self.config_path)
        self.addCleanup(second.stop)
        result = second.start(env={})

        self.assertEqual(result.readiness, Readiness.FAILED)
        self.assertEqual(result.error, "identity:OperationalError")
        self.assertFalse((self.data_root / "gateway.lock").exists())

    def test_start_is_lookup_only_and_initialize_creates_owner(self) -> None:
        fresh_root = self.root / "fresh-data"
        fresh_config = self.root / "fresh.toml"
        save_config(
            fresh_config,
            GatewayConfig(storage=StorageConfig(data_root=fresh_root)),
        )
        lookup = GatewayBootstrap(fresh_config)
        result = lookup.start(env={})
        self.assertEqual(result.readiness, Readiness.FAILED)
        self.assertEqual(result.error, "identity:uninitialized")
        self.assertFalse((fresh_root / "gateway.lock").exists())
        conn = sqlite3.connect(str(fresh_root / "gateway.sqlite"))
        try:
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM principals").fetchone()[0], 0
            )
        finally:
            conn.close()

        initializer = GatewayBootstrap(fresh_config)
        initialized = initializer.initialize(env={})
        self.addCleanup(initializer.stop)
        self.assertEqual(initialized.readiness, Readiness.READY)
        conn = sqlite3.connect(str(fresh_root / "gateway.sqlite"))
        try:
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM principals").fetchone()[0], 1
            )
        finally:
            conn.close()

    def test_ambiguous_owner_registry_blocks_start(self) -> None:
        storage = Storage(self.data_root / "gateway.sqlite")
        storage.open()
        try:
            registry = PrincipalRegistry(storage)
            registry.ensure_owner(
                "another-owner",
                "cli",
                registry.make_owner_scope("another-owner", "local"),
                created_at=1,
            )
        finally:
            storage.close()
        bootstrap = GatewayBootstrap(self.config_path)
        result = bootstrap.start(env={})
        self.assertEqual(result.readiness, Readiness.FAILED)
        self.assertEqual(result.error, "identity:ambiguous_principal")
        self.assertFalse((self.data_root / "gateway.lock").exists())

    def test_repeated_start_stop_cycles(self) -> None:
        """Lookup-only starts can be repeated after clean shutdown."""
        for _ in range(3):
            bootstrap = GatewayBootstrap(self.config_path)
            result = bootstrap.start(env={})
            self.assertEqual(result.readiness, Readiness.READY)
            bootstrap.stop()


if __name__ == "__main__":
    unittest.main()
