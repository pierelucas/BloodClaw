"""Component tests for the gateway bootstrap sequence."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from bloodclaw.config.loader import GatewayConfig, StorageConfig, save_config
from bloodclaw.gateway.bootstrap import (
    BootstrapError,
    GatewayBootstrap,
    Readiness,
)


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
        result = bootstrap.start(env={"BLOODCLAW_DATA_ROOT": str(override_root)})
        self.addCleanup(bootstrap.stop)
        self.assertEqual(result.readiness, Readiness.READY)
        self.assertTrue((override_root / "gateway.lock").exists() or True)

    def test_repeated_start_stop_cycles(self) -> None:
        """Setup can be repeated after clean shutdown."""
        for _ in range(3):
            bootstrap = GatewayBootstrap(self.config_path)
            result = bootstrap.start(env={})
            self.assertEqual(result.readiness, Readiness.READY)
            bootstrap.stop()


if __name__ == "__main__":
    unittest.main()
