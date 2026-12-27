"""Component tests for typed configuration loading and atomic writes."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from bloodclaw.config.loader import (
    ConfigError,
    GatewayConfig,
    StorageConfig,
    load_config,
    save_config,
)


class ConfigTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.config_path = self.root / "config.toml"

    def test_load_minimal_config(self) -> None:
        self.config_path.write_text(
            '[storage]\ndata_root = "/tmp/bloodclaw-test"\n', encoding="utf-8"
        )
        config = load_config(self.config_path, env={})
        self.assertEqual(config.storage.data_root, Path("/tmp/bloodclaw-test"))
        self.assertEqual(config.storage.database_name, "gateway.sqlite")
        self.assertFalse(config.paused)

    def test_missing_storage_blocked(self) -> None:
        self.config_path.write_text("paused = false\n", encoding="utf-8")
        with self.assertRaises(ConfigError) as ctx:
            load_config(self.config_path, env={})
        self.assertIn("storage", str(ctx.exception))

    def test_unknown_top_level_key_blocked(self) -> None:
        self.config_path.write_text(
            '[storage]\ndata_root = "/tmp/x"\nunknown_key = true\n', encoding="utf-8"
        )
        with self.assertRaises(ConfigError) as ctx:
            load_config(self.config_path, env={})
        self.assertIn("unknown_keys", str(ctx.exception))

    def test_unknown_storage_key_blocked(self) -> None:
        self.config_path.write_text(
            '[storage]\ndata_root = "/tmp/x"\nsecret_key = "abc"\n', encoding="utf-8"
        )
        with self.assertRaises(ConfigError) as ctx:
            load_config(self.config_path, env={})
        self.assertIn("unknown_keys", str(ctx.exception))

    def test_empty_data_root_blocked(self) -> None:
        self.config_path.write_text('[storage]\ndata_root = ""\n', encoding="utf-8")
        with self.assertRaises(ConfigError) as ctx:
            load_config(self.config_path, env={})
        self.assertIn("data_root", str(ctx.exception))

    def test_invalid_toml_blocked(self) -> None:
        self.config_path.write_text("{not toml", encoding="utf-8")
        with self.assertRaises(ConfigError) as ctx:
            load_config(self.config_path, env={})
        self.assertIn("unreadable", str(ctx.exception))

    def test_env_override_data_root(self) -> None:
        self.config_path.write_text(
            '[storage]\ndata_root = "/tmp/original"\n', encoding="utf-8"
        )
        config = load_config(
            self.config_path, env={"BLOODCLAW_DATA_ROOT": "/tmp/override"}
        )
        self.assertEqual(config.storage.data_root, Path("/tmp/override"))

    def test_env_override_not_written_back(self) -> None:
        self.config_path.write_text(
            '[storage]\ndata_root = "/tmp/original"\n', encoding="utf-8"
        )
        original_content = self.config_path.read_text(encoding="utf-8")
        load_config(self.config_path, env={"BLOODCLAW_DATA_ROOT": "/tmp/override"})
        self.assertEqual(self.config_path.read_text(encoding="utf-8"), original_content)

    def test_save_and_reload_roundtrip(self) -> None:
        config = GatewayConfig(
            storage=StorageConfig(data_root=Path("/tmp/bloodclaw-roundtrip")),
            paused=True,
        )
        save_config(self.config_path, config)
        loaded = load_config(self.config_path, env={})
        self.assertEqual(loaded.storage.data_root, config.storage.data_root)
        self.assertEqual(loaded.paused, config.paused)

    def test_save_is_atomic_no_tmp_left(self) -> None:
        config = GatewayConfig(storage=StorageConfig(data_root=Path("/tmp/x")))
        save_config(self.config_path, config)
        tmp_files = list(self.root.glob(".tmp-config-*"))
        self.assertEqual(tmp_files, [])

    def test_nonexistent_config_with_env_root(self) -> None:
        config = load_config(
            self.root / "nonexistent.toml",
            env={"BLOODCLAW_DATA_ROOT": "/tmp/from-env"},
        )
        self.assertEqual(config.storage.data_root, Path("/tmp/from-env"))

    def test_nonexistent_config_without_env_blocked(self) -> None:
        with self.assertRaises(ConfigError) as ctx:
            load_config(self.root / "nonexistent.toml", env={})
        self.assertIn("storage", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
