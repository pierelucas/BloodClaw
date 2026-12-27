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
        self.data_root = self.root / "data"

    def _write_config(self, content: str) -> None:
        self.config_path.write_text(content, encoding="utf-8")

    def test_load_minimal_config(self) -> None:
        self._write_config(f'[storage]\ndata_root = "{self.data_root}"\n')
        config = load_config(self.config_path, env={})
        self.assertEqual(config.storage.data_root, self.data_root)
        self.assertEqual(config.storage.database_name, "gateway.sqlite")
        self.assertFalse(config.paused)

    def test_missing_storage_blocked(self) -> None:
        self._write_config("paused = false\n")
        with self.assertRaises(ConfigError) as ctx:
            load_config(self.config_path, env={})
        self.assertIn("storage", str(ctx.exception))

    def test_unknown_top_level_key_blocked(self) -> None:
        self._write_config(
            f'[storage]\ndata_root = "{self.data_root}"\nunknown_key = true\n'
        )
        with self.assertRaises(ConfigError) as ctx:
            load_config(self.config_path, env={})
        self.assertIn("unknown_keys", str(ctx.exception))

    def test_unknown_storage_key_blocked(self) -> None:
        self._write_config(
            f'[storage]\ndata_root = "{self.data_root}"\nsecret_key = "abc"\n'
        )
        with self.assertRaises(ConfigError) as ctx:
            load_config(self.config_path, env={})
        self.assertIn("unknown_keys", str(ctx.exception))

    def test_empty_data_root_blocked(self) -> None:
        self._write_config('[storage]\ndata_root = ""\n')
        with self.assertRaises(ConfigError) as ctx:
            load_config(self.config_path, env={})
        self.assertIn("data_root", str(ctx.exception))

    def test_invalid_toml_blocked(self) -> None:
        self._write_config("{not toml")
        with self.assertRaises(ConfigError) as ctx:
            load_config(self.config_path, env={})
        self.assertIn("unreadable", str(ctx.exception))

    def test_env_override_data_root(self) -> None:
        override = self.root / "override"
        self._write_config(f'[storage]\ndata_root = "{self.data_root}"\n')
        config = load_config(
            self.config_path, env={"BLOODCLAW_DATA_ROOT": str(override)}
        )
        self.assertEqual(config.storage.data_root, override)

    def test_env_override_not_written_back(self) -> None:
        override = self.root / "override"
        self._write_config(f'[storage]\ndata_root = "{self.data_root}"\n')
        original_content = self.config_path.read_text(encoding="utf-8")
        load_config(self.config_path, env={"BLOODCLAW_DATA_ROOT": str(override)})
        self.assertEqual(self.config_path.read_text(encoding="utf-8"), original_content)

    def test_save_and_reload_roundtrip(self) -> None:
        config = GatewayConfig(
            storage=StorageConfig(data_root=self.data_root),
            paused=True,
        )
        save_config(self.config_path, config)
        loaded = load_config(self.config_path, env={})
        self.assertEqual(loaded.storage.data_root, config.storage.data_root)
        self.assertEqual(loaded.paused, config.paused)

    def test_save_is_atomic_no_tmp_left(self) -> None:
        config = GatewayConfig(storage=StorageConfig(data_root=self.data_root))
        save_config(self.config_path, config)
        tmp_files = list(self.root.glob(".tmp-config-*"))
        self.assertEqual(tmp_files, [])

    def test_nonexistent_config_with_env_root(self) -> None:
        env_root = self.root / "from-env"
        config = load_config(
            self.root / "nonexistent.toml",
            env={"BLOODCLAW_DATA_ROOT": str(env_root)},
        )
        self.assertEqual(config.storage.data_root, env_root)

    def test_nonexistent_config_without_env_blocked(self) -> None:
        with self.assertRaises(ConfigError) as ctx:
            load_config(self.root / "nonexistent.toml", env={})
        self.assertIn("storage", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
