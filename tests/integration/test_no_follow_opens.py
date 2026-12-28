"""Real-file negative boundaries for canonical Config reads and publication."""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import bloodclaw.config.loader as config_loader
from bloodclaw.config.loader import (
    MAX_CONFIG_BYTES,
    ConfigError,
    GatewayConfig,
    StorageConfig,
    load_config,
    prepare_config_cleanup,
    publish_config_file,
    save_config,
    write_config_bytes,
)
from bloodclaw.gateway.bootstrap import GatewayBootstrap, Readiness

REPO_ROOT = Path(__file__).parents[2]


class NoFollowOpenTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._old_umask = os.umask(0o077)
        self.addCleanup(os.umask, self._old_umask)
        base = Path(self._tmp.name)
        self.root = base / "approved"
        self.outside = base / "outside"
        self.root.mkdir(mode=0o700)
        self.outside.mkdir(mode=0o700)

    def _roots(self, name: str) -> tuple[Path, Path]:
        approved = self.root / name
        outside = self.outside / name
        approved.mkdir(mode=0o700)
        outside.mkdir(mode=0o700)
        return approved, outside

    @staticmethod
    def _write(path: Path, content: bytes) -> None:
        path.write_bytes(content)
        path.chmod(0o600)

    @staticmethod
    def _config(approved: Path, database_name: str = "gateway.sqlite") -> Path:
        config = approved / "config.toml"
        save_config(
            config,
            GatewayConfig(
                storage=StorageConfig(
                    data_root=approved / "data",
                    database_name=database_name,
                )
            ),
        )
        return config

    def _run_cli(self, config: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run(  # noqa: S603
            [
                sys.executable,
                "-m",
                "bloodclaw.cli",
                "gateway",
                "--config",
                str(config),
                "status",
            ],
            capture_output=True,
            text=True,
            cwd=config.parent,
            env={
                "PYTHONPATH": str(REPO_ROOT / "src"),
                "PATH": "/usr/bin:/bin",
            },
            timeout=10,
        )

    @staticmethod
    def _snapshot(root: Path) -> dict[str, tuple[object, ...]]:
        result: dict[str, tuple[object, ...]] = {}
        for path in (root, *root.rglob("*")):
            info = path.lstat()
            relative = str(path.relative_to(root))
            if stat.S_ISLNK(info.st_mode):
                result[relative] = ("symlink", os.readlink(path))
            elif stat.S_ISREG(info.st_mode):
                result[relative] = (
                    "file",
                    stat.S_IMODE(info.st_mode),
                    info.st_nlink,
                    path.read_bytes(),
                )
            elif stat.S_ISDIR(info.st_mode):
                result[relative] = ("dir", stat.S_IMODE(info.st_mode))
            else:
                result[relative] = ("other", info.st_mode)
        return result

    def test_config_symlink_and_broken_symlink_fail_closed(self) -> None:
        approved, outside = self._roots("config-links")
        target = outside / "target.toml"
        save_config(
            target,
            GatewayConfig(storage=StorageConfig(data_root=outside / "data")),
        )
        config = approved / "config.toml"
        os.symlink(target, config)
        before = self._snapshot(outside)

        with self.assertRaises(ConfigError) as caught:
            load_config(config, env={})
        self.assertEqual(str(caught.exception), "config:unsafe_file")
        result = self._run_cli(config)
        self.assertEqual(result.returncode, 1)
        self.assertIn("config:unsafe_file", result.stderr)
        self.assertNotIn(str(target), result.stderr)
        self.assertNotIn("data_root", result.stderr)
        self.assertEqual(self._snapshot(outside), before)

        broken = approved / "broken.toml"
        os.symlink(outside / "missing.toml", broken)
        with self.assertRaises(ConfigError) as caught:
            load_config(broken, env={})
        self.assertEqual(str(caught.exception), "config:unsafe_file")

        parent = approved / "linked-parent"
        os.symlink(outside, parent)
        with self.assertRaises(ConfigError) as caught:
            load_config(parent / "target.toml", env={})
        self.assertEqual(str(caught.exception), "config:unsafe_parent")
        self.assertEqual(self._snapshot(outside), before)

    def test_config_nofollow_mode_hardlink_and_size(self) -> None:
        approved, outside = self._roots("config-metadata")
        config = self._config(approved)
        config.chmod(0o644)
        with self.assertRaises(ConfigError) as caught:
            load_config(config, env={})
        self.assertEqual(str(caught.exception), "config:unsafe_file")
        config.chmod(0o600)

        os.link(config, outside / "config-hardlink")
        before = self._snapshot(outside)
        with self.assertRaises(ConfigError) as caught:
            load_config(config, env={})
        self.assertEqual(str(caught.exception), "config:unsafe_file")
        self.assertEqual(self._snapshot(outside), before)
        os.unlink(outside / "config-hardlink")

        self._write(config, b"x" * (MAX_CONFIG_BYTES + 1))
        with self.assertRaises(ConfigError) as caught:
            load_config(config, env={})
        self.assertEqual(str(caught.exception), "config:too_large")

        other = self._roots("unsafe-data-root")[0]
        other_config = self._config(other)
        data = other / "data"
        data.mkdir()
        data.chmod(0o755)
        bootstrap = GatewayBootstrap(other_config)
        result = bootstrap.start(env={})
        bootstrap.stop()
        self.assertEqual(result.readiness, Readiness.FAILED)
        self.assertEqual(result.error, "data_root:unsafe_parent")
        self.assertFalse((data / "gateway.lock").exists())

    def test_nofollow_parent_and_database_name_escape(self) -> None:
        for index, database_name in enumerate(
            ("../escape.sqlite", str(self.outside / "escape.sqlite"))
        ):
            with self.subTest(database_name=database_name):
                approved, outside = self._roots(f"escape-{index}")
                config = approved / "config.toml"
                self._write(
                    config,
                    (
                        f'[storage]\ndata_root = "{approved / "data"}"\n'
                        f'database_name = "{database_name}"\n'
                    ).encode(),
                )
                with self.assertRaises(ConfigError) as caught:
                    load_config(config, env={})
                self.assertEqual(
                    str(caught.exception),
                    "storage.database_name: empty_or_invalid",
                )
                self.assertEqual(self._snapshot(outside), {".": ("dir", 0o700)})

        approved, outside = self._roots("data-root-link")
        config = self._config(approved)
        os.symlink(outside, approved / "data")
        before = self._snapshot(outside)
        bootstrap = GatewayBootstrap(config)
        result = bootstrap.start(env={})
        bootstrap.stop()
        self.assertEqual(result.readiness, Readiness.FAILED)
        self.assertEqual(result.error, "data_root:unsafe_parent")
        self.assertEqual(self._snapshot(outside), before)

    def test_config_nofollow_inode_swap_before_replace(self) -> None:
        approved, outside = self._roots("config-replace-swap")
        config = approved / "config.toml"
        self._write(
            config,
            (
                f'paused = true\n[storage]\ndata_root = "{approved / "data"}"\n'
                'database_name = "gateway.sqlite"\n'
            ).encode(),
        )
        cleanup = prepare_config_cleanup(config)
        foreign = outside / "foreign.toml"
        self._write(foreign, b"foreign-sentinel")
        backup = approved / "original-backup"
        before = self._snapshot(outside)
        real_replace = os.replace
        real_rename = config_loader._rename_config

        def swap_before_replace(
            parent_fd: int,
            source: str,
            destination: str,
            *,
            exchange: bool,
        ) -> None:
            real_replace(config, backup)
            shutil.copyfile(foreign, config)
            config.chmod(0o600)
            real_rename(parent_fd, source, destination, exchange=exchange)

        with mock.patch(
            "bloodclaw.config.loader._rename_config",
            side_effect=swap_before_replace,
        ):
            with self.assertRaises(ConfigError) as caught:
                write_config_bytes(
                    config,
                    cleanup.cleaned,
                    expected_sha256=cleanup.original_sha256,
                )
        self.assertEqual(str(caught.exception), "config:unsafe_file")
        # The retired inode was swapped, so rollback must not exchange that
        # unverified file back into the canonical path. The verified new bytes
        # remain there and the foreign inode is preserved for operator review.
        self.assertEqual(config.read_bytes(), cleanup.cleaned)
        self.assertEqual(backup.read_bytes(), cleanup.original)
        artifacts = list(approved.rglob(".tmp-config-*"))
        self.assertEqual(len(artifacts), 1)
        self.assertEqual(artifacts[0].read_bytes(), b"foreign-sentinel")
        self.assertIn(
            "config_rollback:PathSecurityError",
            getattr(caught.exception, "__notes__", []),
        )
        self.assertEqual(self._snapshot(outside), before)

    def test_config_nofollow_parent_swap_before_replace(self) -> None:
        approved, _ = self._roots("config-parent-swap")
        parent = approved / "parent"
        parent.mkdir(mode=0o700)
        config = parent / "config.toml"
        self._write(
            config,
            (
                f'paused = true\n[storage]\ndata_root = "{approved / "data"}"\n'
                'database_name = "gateway.sqlite"\n'
            ).encode(),
        )
        cleanup = prepare_config_cleanup(config)
        original = config.read_bytes()
        moved = approved / "moved"
        real_replace = os.replace
        real_rename = config_loader._rename_config
        swapped = False

        def swap_parent_once(
            parent_fd: int,
            source: str,
            destination: str,
            *,
            exchange: bool,
        ) -> None:
            nonlocal swapped
            if not swapped:
                swapped = True
                real_replace(parent, moved)
                parent.mkdir(mode=0o700)
            real_rename(parent_fd, source, destination, exchange=exchange)

        with mock.patch(
            "bloodclaw.config.loader._rename_config",
            side_effect=swap_parent_once,
        ):
            with self.assertRaises(ConfigError) as caught:
                write_config_bytes(
                    config,
                    cleanup.cleaned,
                    expected_sha256=cleanup.original_sha256,
                )
        self.assertEqual(str(caught.exception), "config:unsafe_parent")
        self.assertFalse(config.exists())
        self.assertEqual((moved / "config.toml").read_bytes(), original)
        self.assertEqual(list(approved.rglob(".tmp-config-*")), [])

    def test_config_nofollow_create_race_before_replace(self) -> None:
        approved, outside = self._roots("config-create-race")
        config = approved / "config.toml"
        attacker = outside / "attacker.toml"
        self._write(attacker, b"attacker-sentinel")
        real_rename = config_loader._rename_config

        def create_before_rename(
            parent_fd: int,
            source: str,
            destination: str,
            *,
            exchange: bool,
        ) -> None:
            self.assertFalse(exchange)
            shutil.copyfile(attacker, config)
            config.chmod(0o600)
            real_rename(parent_fd, source, destination, exchange=exchange)

        with mock.patch(
            "bloodclaw.config.loader._rename_config",
            side_effect=create_before_rename,
        ):
            with self.assertRaises(ConfigError) as caught:
                write_config_bytes(
                    config,
                    f'[storage]\ndata_root = "{approved / "data"}"\n'.encode(),
                )
        self.assertEqual(str(caught.exception), "config:unsafe_file")
        self.assertEqual(config.read_bytes(), b"attacker-sentinel")
        self.assertEqual(list(approved.rglob(".tmp-config-*")), [])

    def test_config_nofollow_rollback_preserves_original_error(self) -> None:
        approved, outside = self._roots("config-rollback-error")
        config = approved / "config.toml"
        self._write(
            config,
            (
                f'paused = true\n[storage]\ndata_root = "{approved / "data"}"\n'
                'database_name = "gateway.sqlite"\n'
            ).encode(),
        )
        cleanup = prepare_config_cleanup(config)
        original = config.read_bytes()
        attacker = outside / "attacker.toml"
        self._write(attacker, b"attacker-sentinel")
        new_backup = approved / "new-backup"
        real_replace = os.replace
        real_read = config_loader._read_private_bytes
        reads = 0

        def swap_during_post_read(
            parent_fd: int, name: str, *, missing_ok: bool
        ) -> object:
            nonlocal reads
            reads += 1
            if reads == 3:
                real_replace(config, new_backup)
                shutil.copyfile(attacker, config)
                config.chmod(0o600)
            return real_read(parent_fd, name, missing_ok=missing_ok)

        with mock.patch(
            "bloodclaw.config.loader._read_private_bytes",
            side_effect=swap_during_post_read,
        ):
            with self.assertRaises(ConfigError) as caught:
                write_config_bytes(
                    config,
                    cleanup.cleaned,
                    expected_sha256=cleanup.original_sha256,
                )
        self.assertEqual(str(caught.exception), "config:unsafe_file")
        self.assertEqual(config.read_bytes(), original)
        artifacts = list(approved.rglob(".tmp-config-*"))
        self.assertEqual(len(artifacts), 1)
        self.assertEqual(artifacts[0].read_bytes(), b"attacker-sentinel")
        self.assertIn(
            "config_rollback_artifact",
            getattr(caught.exception, "__notes__", []),
        )

    def test_config_nofollow_rollback_preserves_oserror_notes(self) -> None:
        approved, _ = self._roots("config-rollback-oserror")
        config = approved / "config.toml"
        self._write(
            config,
            (
                f'paused = true\n[storage]\ndata_root = "{approved / "data"}"\n'
                'database_name = "gateway.sqlite"\n'
            ).encode(),
        )
        cleanup = prepare_config_cleanup(config)
        real_unlink = os.unlink
        attempts = 0

        def fail_retired_unlink(name: str, *, dir_fd: int | None = None) -> None:
            nonlocal attempts
            if name.startswith(".tmp-config-"):
                attempts += 1
                raise OSError("injected unlink failure")
            real_unlink(name, dir_fd=dir_fd)

        with mock.patch(
            "bloodclaw.config.loader.os.unlink",
            side_effect=fail_retired_unlink,
        ):
            with self.assertRaises(ConfigError) as caught:
                write_config_bytes(
                    config,
                    cleanup.cleaned,
                    expected_sha256=cleanup.original_sha256,
                )
        self.assertEqual(str(caught.exception), "config:unreadable")
        self.assertNotIn("injected unlink failure", str(caught.exception))
        self.assertEqual(attempts, 2)
        self.assertEqual(config.read_bytes(), cleanup.original)
        artifacts = list(approved.rglob(".tmp-config-*"))
        self.assertEqual(len(artifacts), 1)
        self.assertEqual(artifacts[0].read_bytes(), cleanup.cleaned)
        self.assertIn(
            "config_rollback:OSError",
            getattr(caught.exception, "__notes__", []),
        )

    def test_config_publication_rolls_back_after_fsync_failure(self) -> None:
        approved, _ = self._roots("config-publication-rollback")
        source_dir = approved / "source"
        destination_dir = approved / "destination"
        source_dir.mkdir(mode=0o700)
        destination_dir.mkdir(mode=0o700)
        source = source_dir / "config.toml"
        destination = destination_dir / "config.toml"
        payload = (
            f'[storage]\ndata_root = "{approved / "publication-root"}"\n'
        ).encode()
        self._write(source, payload)
        real_fsync = os.fsync
        calls = 0

        def fail_first_fsync(fd: int) -> None:
            nonlocal calls
            calls += 1
            if calls == 1:
                raise OSError("injected fsync failure")
            real_fsync(fd)

        with mock.patch(
            "bloodclaw.config.loader.os.fsync",
            side_effect=fail_first_fsync,
        ):
            with self.assertRaises(ConfigError) as caught:
                publish_config_file(source, destination)
        self.assertEqual(str(caught.exception), "config:unreadable")
        self.assertNotIn("injected fsync failure", str(caught.exception))
        self.assertEqual(calls, 3)
        self.assertEqual(source.read_bytes(), payload)
        self.assertFalse(destination.exists())


if __name__ == "__main__":
    unittest.main()
