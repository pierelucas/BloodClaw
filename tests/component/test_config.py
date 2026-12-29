"""Component tests for typed configuration loading and atomic writes."""

from __future__ import annotations

import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import bloodclaw.config.loader as config_loader
from bloodclaw.config.loader import (
    ConfigError,
    GatewayConfig,
    GatewaySettings,
    QueueConfig,
    StorageConfig,
    load_config,
    prepare_config_cleanup,
    save_config,
)


class ConfigTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._old_umask = os.umask(0o077)
        self.addCleanup(os.umask, self._old_umask)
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
        self.assertIsNone(config.paused_legacy)
        self.assertEqual(config.gateway.queue.max_depth, 32)

    def test_queue_depth_round_trip(self) -> None:
        for value in (1, 64, 1024):
            with self.subTest(value=value):
                config = GatewayConfig(
                    storage=StorageConfig(data_root=self.data_root),
                    gateway=GatewaySettings(
                        queue=QueueConfig(max_depth=value)
                    ),
                )
                save_config(self.config_path, config)
                content = self.config_path.read_bytes()
                self.assertIn(b"[gateway.queue]", content)
                self.assertIn(f"max_depth = {value}".encode(), content)
                loaded = load_config(self.config_path, env={})
                self.assertEqual(loaded.gateway.queue.max_depth, value)

    def test_default_queue_depth_rendering_remains_minimal(self) -> None:
        save_config(
            self.config_path,
            GatewayConfig(storage=StorageConfig(data_root=self.data_root)),
        )
        self.assertNotIn(b"[gateway.queue]", self.config_path.read_bytes())

    def test_invalid_queue_depth_blocked(self) -> None:
        for raw in ("true", "0", "1025", "1.5", '"32"'):
            with self.subTest(raw=raw):
                self._write_config(
                    f'[storage]\ndata_root = "{self.data_root}"\n'
                    f"[gateway.queue]\nmax_depth = {raw}\n"
                )
                with self.assertRaises(ConfigError) as ctx:
                    load_config(self.config_path, env={})
                self.assertIn("max_depth", str(ctx.exception))

        config = GatewayConfig(
            storage=StorageConfig(data_root=self.data_root),
            gateway=GatewaySettings(queue=QueueConfig(max_depth=0)),
        )
        self.config_path.unlink()
        with self.assertRaises(ConfigError):
            save_config(self.config_path, config)
        self.assertFalse(self.config_path.exists())

    def test_unknown_queue_keys_blocked(self) -> None:
        for block in ("[gateway]\nunknown = true", "[gateway.queue]\nunknown = 1"):
            with self.subTest(block=block):
                self._write_config(
                    f'[storage]\ndata_root = "{self.data_root}"\n{block}\n'
                )
                with self.assertRaises(ConfigError) as ctx:
                    load_config(self.config_path, env={})
                self.assertIn("unknown_keys", str(ctx.exception))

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

    def test_save_config_omits_paused(self) -> None:
        config = GatewayConfig(
            storage=StorageConfig(data_root=self.data_root),
            paused_legacy=True,
        )
        save_config(self.config_path, config)
        self.assertNotIn(b"paused", self.config_path.read_bytes())
        loaded = load_config(self.config_path, env={})
        self.assertEqual(loaded.storage.data_root, config.storage.data_root)
        self.assertIsNone(loaded.paused_legacy)

    def test_load_legacy_paused_flag(self) -> None:
        for value in (True, False):
            with self.subTest(value=value):
                self._write_config(
                    f"paused = {str(value).lower()}\n[storage]\n"
                    f'data_root = "{self.data_root}"\n'
                )
                config = load_config(self.config_path, env={})
                self.assertIs(config.paused_legacy, value)

    def test_toml_escaping_and_directory_fsync(self) -> None:
        config = GatewayConfig(
            storage=StorageConfig(
                data_root=self.root
                / ('quote"slash\\line\nbreak' + chr(0x7F) + chr(0x85)),
                database_name='db"name.sqlite',
            )
        )
        events: list[tuple[str, ...]] = []
        real_fsync = os.fsync
        real_rename = config_loader._rename_config

        def tracked_fsync(fd: int) -> None:
            events.append(("fsync", os.readlink(f"/proc/self/fd/{fd}")))
            real_fsync(fd)

        def tracked_rename(
            parent_fd: int,
            source: str,
            destination: str,
            *,
            exchange: bool,
        ) -> None:
            events.append(("replace", source, destination))
            real_rename(parent_fd, source, destination, exchange=exchange)

        with (
            mock.patch("bloodclaw.config.loader.os.fsync", tracked_fsync),
            mock.patch("bloodclaw.config.loader._rename_config", tracked_rename),
        ):
            save_config(self.config_path, config)
        self.assertEqual([event[0] for event in events], ["fsync", "replace", "fsync"])
        self.assertIn(".tmp-config-", events[0][1])
        self.assertEqual(events[2][1], str(self.root))
        content = self.config_path.read_bytes()
        self.assertIn(b"\\u007F", content)
        self.assertIn(b"\\u0085", content)
        self.assertNotIn(chr(0x7F).encode(), content)
        self.assertNotIn(chr(0x85).encode("utf-8"), content)
        loaded = load_config(self.config_path, env={})
        self.assertEqual(loaded.storage, config.storage)

    def test_toml_surrogate_rejected(self) -> None:
        surrogate = "bad" + chr(0xD800)
        config = GatewayConfig(storage=StorageConfig(data_root=Path(surrogate)))
        with self.assertRaisesRegex(ConfigError, "config:string_encoding"):
            save_config(self.config_path, config)
        self.assertFalse(self.config_path.exists())
        with self.assertRaisesRegex(ConfigError, "config:string_encoding"):
            load_config(
                self.root / "missing.toml",
                env={"BLOODCLAW_DATA_ROOT": surrogate},
            )

    def test_prepare_cleanup_escapes_legacy_del(self) -> None:
        self._write_config(
            'paused = true\n[storage]\ndata_root = "/legacy\\u007Froot"\n'
        )
        cleanup = prepare_config_cleanup(self.config_path)
        cleaned = cleanup.cleaned
        self.assertIn(b"/legacy\\u007Froot", cleaned)
        self.assertNotIn(chr(0x7F).encode(), cleaned)
        self.config_path.write_bytes(cleaned)
        loaded = load_config(self.config_path, env={})
        self.assertEqual(str(loaded.storage.data_root), "/legacy" + chr(0x7F) + "root")

    def test_prepare_cleanup_preserves_nondefault_queue_depth(self) -> None:
        self._write_config(
            f'paused = true\n[storage]\ndata_root = "{self.data_root}"\n'
            "[gateway.queue]\nmax_depth = 64\n"
        )
        cleanup = prepare_config_cleanup(self.config_path)
        self.assertNotIn(b"paused", cleanup.cleaned)
        self.assertIn(b"[gateway.queue]", cleanup.cleaned)
        self.assertIn(b"max_depth = 64", cleanup.cleaned)
        self.config_path.write_bytes(cleanup.cleaned)
        loaded = load_config(self.config_path, env={})
        self.assertEqual(loaded.gateway.queue.max_depth, 64)

    def test_prepare_cleanup_uses_original_disk_bytes(self) -> None:
        original_text = (
            "paused = true\n\n[storage]\n"
            f'data_root = "{self.data_root}"\n'
            'database_name = "gateway.sqlite"\n'
        )
        self._write_config(original_text)
        override = self.root / "override-must-not-be-published"
        with mock.patch.dict(os.environ, {"BLOODCLAW_DATA_ROOT": str(override)}):
            cleanup = prepare_config_cleanup(self.config_path)
        self.assertEqual(cleanup.original, original_text.encode())
        self.assertNotEqual(
            hashlib.sha256(cleanup.original).digest(),
            hashlib.sha256(cleanup.cleaned).digest(),
        )
        self.assertIn(str(self.data_root).encode(), cleanup.cleaned)
        self.assertNotIn(str(override).encode(), cleanup.cleaned)
        self.assertNotIn(b"paused", cleanup.cleaned)
        self.assertIs(cleanup.config.paused_legacy, True)
        self.assertEqual(cleanup.config.storage.data_root, self.data_root)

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
