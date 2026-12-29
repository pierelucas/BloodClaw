"""Component tests for the gateway bootstrap sequence."""

from __future__ import annotations

import asyncio
import errno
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
from unittest import mock

import bloodclaw.gateway.bootstrap as bootstrap_module
from bloodclaw.config.loader import (
    ConfigError,
    GatewayConfig,
    StorageConfig,
    save_config,
)
from bloodclaw.gateway.bootstrap import (
    BootstrapError,
    GatewayBootstrap,
    Readiness,
)
from bloodclaw.gateway.identity import PrincipalRegistry
from bloodclaw.storage.worker import Storage, StorageError

REPO_ROOT = Path(__file__).parents[2]
GATEWAY_PROCESS = Path(__file__).parents[1] / "support" / "gateway_process.py"


class BootstrapTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._old_umask = os.umask(0o077)
        self.addCleanup(os.umask, self._old_umask)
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

    def _process_env(self) -> dict[str, str]:
        return {
            "PYTHONPATH": str(REPO_ROOT / "src"),
            "PATH": "/usr/bin:/bin",
            "HOME": str(self.root),
            "PYTHONDONTWRITEBYTECODE": "1",
        }

    @staticmethod
    def _reap_process(process: subprocess.Popen[str]) -> None:
        if process.poll() is None:
            process.kill()
        try:
            process.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate(timeout=5)

    def _launch_gateway(self, work: str = "none") -> tuple[subprocess.Popen[str], Path]:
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
                work,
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

    def _spawn_gateway(
        self, work: str = "none"
    ) -> tuple[subprocess.Popen[str], dict[str, object]]:
        process, ready = self._launch_gateway(work)
        return process, self._wait_ready(process, ready)

    def _stop_gateway(self, process: subprocess.Popen[str]) -> None:
        stdout, stderr = process.communicate(input="", timeout=10)
        self.assertEqual(process.returncode, 0, stdout + stderr)

    def _dead_pid(self) -> int:
        process = subprocess.Popen(  # noqa: S603
            [sys.executable, str(GATEWAY_PROCESS), "--help"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=self._process_env(),
        )
        process.communicate(timeout=10)
        self.assertEqual(process.returncode, 0)
        try:
            os.kill(process.pid, 0)
        except ProcessLookupError:
            return process.pid
        raise AssertionError("dead PID was reused before the lock fixture")

    def _fresh_gateway(self, name: str) -> tuple[Path, Path]:
        data_root = self.root / name
        data_root.mkdir()
        config_path = self.root / f"{name}.toml"
        save_config(
            config_path,
            GatewayConfig(storage=StorageConfig(data_root=data_root)),
        )
        return config_path, data_root

    def _principal_count(self) -> int:
        conn = sqlite3.connect(str(self.data_root / "gateway.sqlite"))
        try:
            return int(conn.execute("SELECT COUNT(*) FROM principals").fetchone()[0])
        finally:
            conn.close()

    def _rows(
        self, sql: str, parameters: tuple[object, ...] = ()
    ) -> list[tuple[object, ...]]:
        conn = sqlite3.connect(str(self.data_root / "gateway.sqlite"))
        try:
            return conn.execute(sql, parameters).fetchall()
        finally:
            conn.close()

    def _prepare_legacy_pause(
        self,
        config_path: Path,
        config_root: Path,
        paused: bool,
        *,
        db_root: Path | None = None,
        db_paused: bool = False,
    ) -> bytes:
        original = (
            f"paused = {str(paused).lower()}\n\n[storage]\n"
            f'data_root = "{config_root}"\n'
            'database_name = "gateway.sqlite"\n'
        ).encode()
        config_path.write_bytes(original)
        storage = Storage((db_root or config_root) / "gateway.sqlite")
        storage.open()
        try:
            principal = PrincipalRegistry(storage).initialize_local_owner(
                uid=os.getuid(), created_at=1
            )
            if db_paused:
                storage.set_paused(True, principal)
        finally:
            storage.close()
        return original

    def _pause_state(self, data_root: Path) -> dict[str, str]:
        conn = sqlite3.connect(str(data_root / "gateway.sqlite"))
        try:
            rows = conn.execute(
                "SELECT key, value FROM gateway_state WHERE key IN "
                "('legacy_pause_migrated', 'legacy_pause_original_sha256', "
                "'legacy_pause_cleaned_sha256', 'paused', 'pause_epoch')"
            ).fetchall()
            return {row[0]: row[1] for row in rows}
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
        self.assertIsNone(bootstrap.boot_id)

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
        self.assertEqual(diag["queue_depths"], {})

    def test_diagnose_before_start(self) -> None:
        bootstrap = GatewayBootstrap(self.config_path)
        diag = bootstrap.diagnose()
        self.assertEqual(diag["readiness"], Readiness.FAILED)

    def test_diagnose_readonly_before_start(self) -> None:
        config_path, data_root = self._fresh_gateway("readonly-before-start")
        bootstrap = GatewayBootstrap(config_path)
        with mock.patch.object(
            GatewayBootstrap,
            "start",
            side_effect=AssertionError("full bootstrap must not be called"),
        ):
            result = bootstrap.diagnose_readonly(env={})
        self.assertEqual(result["readiness"], Readiness.FAILED)
        self.assertEqual(result["status"], "uninitialized")
        self.assertEqual(list(data_root.iterdir()), [])

    def test_diagnostic_fd_close_errors_propagate_and_preserve_primary(self) -> None:
        with mock.patch.object(
            bootstrap_module.os,
            "close",
            side_effect=OSError("injected-close"),
        ):
            with self.assertRaises(OSError):
                with bootstrap_module._diagnostic_fd(123):
                    pass
            with self.assertRaises(StorageError) as caught:
                with bootstrap_module._diagnostic_fd(123):
                    raise StorageError("primary")
        self.assertEqual(str(caught.exception), "primary")
        self.assertIn(
            "diagnostic_fd_close:OSError",
            getattr(caught.exception, "__notes__", []),
        )

    def test_diagnostic_storage_close_errors_propagate_and_preserve_primary(
        self,
    ) -> None:
        storage = Storage(self.data_root / "gateway.sqlite")
        with mock.patch.object(storage, "close", side_effect=OSError("injected-close")):
            with self.assertRaises(OSError):
                with bootstrap_module._diagnostic_storage(storage):
                    pass
            with self.assertRaises(StorageError) as caught:
                with bootstrap_module._diagnostic_storage(storage):
                    raise StorageError("primary")
        self.assertEqual(str(caught.exception), "primary")
        self.assertIn(
            "diagnostic_storage_close:OSError",
            getattr(caught.exception, "__notes__", []),
        )

    def test_diagnostic_temp_cleanup_errors_propagate_and_preserve_primary(
        self,
    ) -> None:
        with mock.patch.object(
            bootstrap_module,
            "_cleanup_diagnostic_tempdir",
            side_effect=OSError("injected-cleanup"),
        ):
            with self.assertRaises(OSError):
                with bootstrap_module._diagnostic_tempdir("gateway.sqlite") as path:
                    self.addCleanup(path.rmdir)
            with self.assertRaises(StorageError) as caught:
                with bootstrap_module._diagnostic_tempdir("gateway.sqlite") as path:
                    self.addCleanup(path.rmdir)
                    raise StorageError("primary")
        self.assertEqual(str(caught.exception), "primary")
        self.assertIn(
            "diagnostic_temp_cleanup:OSError",
            getattr(caught.exception, "__notes__", []),
        )

    def test_diagnostic_temp_parent_close_preserves_primary(self) -> None:
        with (
            mock.patch.object(
                bootstrap_module, "open_private_directory", return_value=123
            ),
            mock.patch.object(
                bootstrap_module.os,
                "listdir",
                side_effect=OSError("primary"),
            ),
            mock.patch.object(
                bootstrap_module.os,
                "close",
                side_effect=OSError("injected-close"),
            ),
        ):
            with self.assertRaises(OSError) as caught:
                bootstrap_module._cleanup_diagnostic_tempdir(
                    Path("/unused"), "gateway.sqlite"
                )
        self.assertEqual(str(caught.exception), "primary")
        self.assertIn(
            "diagnostic_parent_close:OSError",
            getattr(caught.exception, "__notes__", []),
        )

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
        self.assertTrue((self.data_root / "gateway.lock").exists())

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
        self.assertTrue((fresh_root / "gateway.lock").exists())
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
        self.assertTrue((self.data_root / "gateway.lock").exists())

    def test_repeated_start_stop_cycles(self) -> None:
        """Lookup-only starts can be repeated after clean shutdown."""
        for _ in range(3):
            bootstrap = GatewayBootstrap(self.config_path)
            result = bootstrap.start(env={})
            self.assertEqual(result.readiness, Readiness.READY)
            bootstrap.stop()

    def test_legacy_pause_migrated_once(self) -> None:
        config_path = self.root / "legacy-once.toml"
        data_root = self.root / "legacy-once-data"
        original = self._prepare_legacy_pause(config_path, data_root, True)
        bootstrap = GatewayBootstrap(config_path)
        result = bootstrap.start(env={})
        bootstrap.stop()
        self.assertEqual(result.readiness, Readiness.PAUSED)
        self.assertNotEqual(config_path.read_bytes(), original)
        self.assertNotIn(b"paused", config_path.read_bytes())
        state = self._pause_state(data_root)
        self.assertEqual(state["legacy_pause_migrated"], "1")
        self.assertEqual(state["paused"], "1")
        self.assertNotIn("legacy_pause_original_sha256", state)
        self.assertNotIn("legacy_pause_cleaned_sha256", state)

        restarted = GatewayBootstrap(config_path)
        restart_result = restarted.start(env={})
        restarted.stop()
        self.assertEqual(restart_result.readiness, Readiness.PAUSED)

        config_path.write_bytes(original)
        conflict = GatewayBootstrap(config_path)
        conflict_result = conflict.start(env={})
        conflict.stop()
        self.assertEqual(conflict_result.readiness, Readiness.FAILED)
        self.assertEqual(conflict_result.error, "storage:legacy_pause_conflict")
        self.assertEqual(self._pause_state(data_root)["legacy_pause_migrated"], "1")

        config_path.write_bytes(original.replace(b"paused = true", b"paused = false"))
        false_conflict = GatewayBootstrap(config_path)
        false_result = false_conflict.start(env={})
        false_conflict.stop()
        self.assertEqual(false_result.readiness, Readiness.FAILED)
        self.assertEqual(false_result.error, "storage:legacy_pause_conflict")

    def test_legacy_pause_false_preserves_db_pause(self) -> None:
        config_path = self.root / "legacy-false.toml"
        data_root = self.root / "legacy-false-data"
        self._prepare_legacy_pause(config_path, data_root, False, db_paused=True)
        bootstrap = GatewayBootstrap(config_path)
        result = bootstrap.start(env={})
        bootstrap.stop()
        self.assertEqual(result.readiness, Readiness.PAUSED)
        state = self._pause_state(data_root)
        self.assertEqual(state["legacy_pause_migrated"], "1")
        self.assertEqual(state["paused"], "1")
        self.assertEqual(state["pause_epoch"], "1")
        self.assertNotIn(b"paused", config_path.read_bytes())

    def test_legacy_pause_cleanup_resumes_before_replace(self) -> None:
        config_path = self.root / "legacy-before.toml"
        data_root = self.root / "legacy-before-data"
        original = self._prepare_legacy_pause(config_path, data_root, True)
        bootstrap = GatewayBootstrap(config_path)
        with mock.patch(
            "bloodclaw.config.loader._rename_config",
            side_effect=OSError("injected replace failure"),
        ):
            result = bootstrap.start(env={})
        bootstrap.stop()
        self.assertEqual(result.readiness, Readiness.FAILED)
        self.assertEqual(config_path.read_bytes(), original)
        state = self._pause_state(data_root)
        self.assertEqual(state["legacy_pause_migrated"], "cleanup_pending")
        self.assertEqual(state["paused"], "1")
        self.assertEqual(
            state["legacy_pause_original_sha256"],
            hashlib.sha256(original).hexdigest(),
        )
        self.assertIn("legacy_pause_cleaned_sha256", state)

        restarted = GatewayBootstrap(config_path)
        restart_result = restarted.start(env={})
        restarted.stop()
        self.assertEqual(restart_result.readiness, Readiness.PAUSED)
        self.assertNotIn(b"paused", config_path.read_bytes())
        self.assertEqual(self._pause_state(data_root)["legacy_pause_migrated"], "1")

    def test_legacy_pause_cleanup_resumes_after_replace(self) -> None:
        config_path = self.root / "legacy-after.toml"
        data_root = self.root / "legacy-after-data"
        original = self._prepare_legacy_pause(config_path, data_root, True)
        bootstrap = GatewayBootstrap(config_path)
        with mock.patch.object(
            Storage,
            "complete_legacy_pause_migration",
            side_effect=StorageError("transaction_failed"),
        ):
            result = bootstrap.start(env={})
        bootstrap.stop()
        self.assertEqual(result.readiness, Readiness.FAILED)
        cleaned_bytes = config_path.read_bytes()
        self.assertNotEqual(cleaned_bytes, original)
        self.assertNotIn(b"paused", cleaned_bytes)
        state = self._pause_state(data_root)
        self.assertEqual(state["legacy_pause_migrated"], "cleanup_pending")
        self.assertEqual(
            state["legacy_pause_cleaned_sha256"],
            hashlib.sha256(cleaned_bytes).hexdigest(),
        )

        restarted = GatewayBootstrap(config_path)
        with mock.patch(
            "bloodclaw.config.loader._rename_config",
            side_effect=AssertionError("cleaned file must not be replaced again"),
        ):
            restart_result = restarted.start(env={})
        restarted.stop()
        self.assertEqual(restart_result.readiness, Readiness.PAUSED)
        self.assertEqual(config_path.read_bytes(), cleaned_bytes)
        final_state = self._pause_state(data_root)
        self.assertEqual(final_state["legacy_pause_migrated"], "1")
        self.assertNotIn("legacy_pause_original_sha256", final_state)
        self.assertNotIn("legacy_pause_cleaned_sha256", final_state)

    def test_legacy_pause_cleanup_foreign_change_conflict(self) -> None:
        config_path = self.root / "legacy-foreign.toml"
        data_root = self.root / "legacy-foreign-data"
        original = self._prepare_legacy_pause(config_path, data_root, True)
        bootstrap = GatewayBootstrap(config_path)
        with mock.patch(
            "bloodclaw.config.loader._rename_config",
            side_effect=OSError("injected replace failure"),
        ):
            bootstrap.start(env={})
        bootstrap.stop()
        foreign = original + b"\n# foreign change\n"
        config_path.write_bytes(foreign)

        conflict = GatewayBootstrap(config_path)
        result = conflict.start(env={})
        conflict.stop()
        self.assertEqual(result.readiness, Readiness.FAILED)
        self.assertEqual(result.error, "storage:legacy_pause_conflict")
        self.assertEqual(config_path.read_bytes(), foreign)
        self.assertEqual(
            self._pause_state(data_root)["legacy_pause_migrated"],
            "cleanup_pending",
        )

    def test_legacy_pause_cleanup_ignores_env_root(self) -> None:
        config_path = self.root / "legacy-env.toml"
        published_root = self.root / "published-root"
        override_root = self.root / "override-root"
        self._prepare_legacy_pause(
            config_path,
            published_root,
            True,
            db_root=override_root,
        )
        bootstrap = GatewayBootstrap(config_path)
        result = bootstrap.start(env={"BLOODCLAW_DATA_ROOT": str(override_root)})
        bootstrap.stop()
        self.assertEqual(result.readiness, Readiness.PAUSED)
        cleaned = config_path.read_bytes()
        self.assertIn(str(published_root).encode(), cleaned)
        self.assertNotIn(str(override_root).encode(), cleaned)
        self.assertNotIn(b"paused", cleaned)

    def test_legacy_pause_config_conflict_has_stable_code(self) -> None:
        config_path = self.root / "legacy-config-conflict.toml"
        data_root = self.root / "legacy-config-conflict-data"
        original = self._prepare_legacy_pause(config_path, data_root, True)
        bootstrap = GatewayBootstrap(config_path)
        with mock.patch(
            "bloodclaw.gateway.bootstrap.prepare_config_cleanup",
            side_effect=ConfigError("legacy_pause_conflict"),
        ):
            result = bootstrap.start(env={})
        bootstrap.stop()
        self.assertEqual(result.readiness, Readiness.FAILED)
        self.assertEqual(result.error, "storage:legacy_pause_conflict")
        self.assertEqual(config_path.read_bytes(), original)
        self.assertEqual(self._pause_state(data_root)["legacy_pause_migrated"], "0")

    def test_legacy_pause_foreign_uid_does_not_migrate(self) -> None:
        config_path = self.root / "legacy-foreign-uid.toml"
        data_root = self.root / "legacy-foreign-uid-data"
        original = self._prepare_legacy_pause(config_path, data_root, True)
        bootstrap = GatewayBootstrap(config_path)
        with mock.patch(
            "bloodclaw.gateway.bootstrap.os.getuid",
            return_value=os.getuid() + 1,
        ):
            result = bootstrap.start(env={})
        bootstrap.stop()
        self.assertEqual(result.readiness, Readiness.FAILED)
        self.assertIn("scope_denied", result.error or "")
        self.assertEqual(config_path.read_bytes(), original)
        state = self._pause_state(data_root)
        self.assertEqual(state["legacy_pause_migrated"], "0")
        self.assertNotIn("paused", state)
        self.assertNotIn("legacy_pause_original_sha256", state)
        self.assertNotIn("legacy_pause_cleaned_sha256", state)

    def test_legacy_pause_transaction_rollback_before_marker(self) -> None:
        config_path = self.root / "legacy-rollback.toml"
        data_root = self.root / "legacy-rollback-data"
        original = self._prepare_legacy_pause(config_path, data_root, True)
        conn = sqlite3.connect(str(data_root / "gateway.sqlite"))
        try:
            conn.executescript(
                "CREATE TRIGGER fail_legacy_digest BEFORE INSERT ON gateway_state "
                "WHEN NEW.key = 'legacy_pause_cleaned_sha256' BEGIN "
                "SELECT RAISE(ABORT, 'blocked'); END;"
            )
            conn.commit()
        finally:
            conn.close()
        bootstrap = GatewayBootstrap(config_path)
        result = bootstrap.start(env={})
        bootstrap.stop()
        self.assertEqual(result.readiness, Readiness.FAILED)
        self.assertEqual(result.error, "storage:transaction_failed")
        self.assertEqual(config_path.read_bytes(), original)
        state = self._pause_state(data_root)
        self.assertEqual(state["legacy_pause_migrated"], "0")
        self.assertNotIn("paused", state)
        self.assertNotIn("legacy_pause_original_sha256", state)
        self.assertNotIn("legacy_pause_cleaned_sha256", state)

        conn = sqlite3.connect(str(data_root / "gateway.sqlite"))
        try:
            conn.execute("DROP TRIGGER fail_legacy_digest")
            conn.commit()
        finally:
            conn.close()
        restarted = GatewayBootstrap(config_path)
        restart_result = restarted.start(env={})
        restarted.stop()
        self.assertEqual(restart_result.readiness, Readiness.PAUSED)
        self.assertEqual(self._pause_state(data_root)["legacy_pause_migrated"], "1")

    def test_resume_after_migration(self) -> None:
        config_path = self.root / "legacy-resume.toml"
        data_root = self.root / "legacy-resume-data"
        self._prepare_legacy_pause(config_path, data_root, True)
        first = GatewayBootstrap(config_path)
        self.assertEqual(first.start(env={}).readiness, Readiness.PAUSED)
        first.stop()
        second = GatewayBootstrap(config_path)
        self.assertEqual(second.start(env={}).readiness, Readiness.PAUSED)
        second.stop()

        third = GatewayBootstrap(config_path)
        self.assertEqual(third.start(env={}).readiness, Readiness.PAUSED)
        third.resume()
        third.stop()
        fourth = GatewayBootstrap(config_path)
        fourth_result = fourth.start(env={})
        self.assertEqual(fourth_result.readiness, Readiness.READY)
        self.assertFalse(fourth.is_paused())
        fourth.stop()
        state = self._pause_state(data_root)
        self.assertEqual(state["paused"], "0")
        self.assertEqual(state["pause_epoch"], "0")
        self.assertEqual(state["legacy_pause_migrated"], "1")
        self.assertNotIn(b"paused", config_path.read_bytes())

    def test_pause_hook_failure_is_warning_and_others_run(self) -> None:
        bootstrap = GatewayBootstrap(self.config_path)
        result = bootstrap.start(env={})
        self.addCleanup(bootstrap.stop)
        self.assertEqual(result.readiness, Readiness.READY)
        calls: list[int] = []

        class FailingHook:
            def on_pause(self, epoch: int) -> None:
                raise RuntimeError("injected hook failure")

        class RecordingHook:
            def on_pause(self, epoch: int) -> None:
                calls.append(epoch)

        bootstrap.register_pause_hook(FailingHook())
        bootstrap.register_pause_hook(RecordingHook())
        self.assertEqual(bootstrap.pause(), ["pause_hook_failed:RuntimeError"])
        self.assertEqual(calls, [1])
        self.assertTrue(bootstrap.is_paused())
        self.assertEqual(self._pause_state(self.data_root)["pause_epoch"], "1")

    def test_pause_calls_registered_hooks(self) -> None:
        bootstrap = GatewayBootstrap(self.config_path)
        result = bootstrap.start(env={})
        self.addCleanup(bootstrap.stop)
        self.assertEqual(result.readiness, Readiness.READY)
        epochs: list[int] = []
        abort_event = asyncio.Event()
        test_case = self

        class Hook:
            def on_pause(self, epoch: int) -> None:
                conn = sqlite3.connect(str(test_case.data_root / "gateway.sqlite"))
                try:
                    paused = conn.execute(
                        "SELECT value FROM gateway_state WHERE key = 'paused'"
                    ).fetchone()
                finally:
                    conn.close()
                test_case.assertEqual(paused, ("1",))
                epochs.append(epoch)
                abort_event.set()

        hook = Hook()
        bootstrap.register_pause_hook(hook)
        bootstrap.register_pause_hook(hook)
        self.assertEqual(bootstrap.pause(), [])
        self.assertEqual(epochs, [1])
        self.assertTrue(abort_event.is_set())
        self.assertEqual(bootstrap.pause(), [])
        self.assertEqual(epochs, [1, 2])

    def test_resume_does_not_revive_aborted_turn(self) -> None:
        bootstrap = GatewayBootstrap(self.config_path)
        result = bootstrap.start(env={})
        self.addCleanup(bootstrap.stop)
        self.assertEqual(result.readiness, Readiness.READY)
        abort_event = asyncio.Event()
        epochs: list[int] = []

        class Hook:
            def on_pause(self, epoch: int) -> None:
                epochs.append(epoch)
                abort_event.set()

        bootstrap.register_pause_hook(Hook())
        self.assertEqual(bootstrap.pause(), [])
        self.assertTrue(abort_event.is_set())
        bootstrap.resume()
        self.assertFalse(bootstrap.is_paused())
        self.assertTrue(abort_event.is_set())
        self.assertEqual(epochs, [1])

    def test_boot_history_and_lock_metadata_survive_restart(self) -> None:
        bootstrap = GatewayBootstrap(self.config_path)
        result = bootstrap.start(env={})
        self.assertEqual(result.readiness, Readiness.READY)
        boot_id = bootstrap.boot_id
        self.assertIsNotNone(boot_id)
        lock_path = self.data_root / "gateway.lock"
        inode = lock_path.stat().st_ino
        metadata = json.loads(lock_path.read_text(encoding="utf-8"))
        self.assertEqual(set(metadata), {"boot_id", "pid", "started_at"})
        self.assertEqual(metadata["boot_id"], boot_id)
        self.assertEqual(metadata["pid"], os.getpid())
        self.assertEqual(
            self._rows(
                "SELECT ended_at, clean_shutdown FROM gateway_boots WHERE boot_id = ?",
                (boot_id,),
            ),
            [(None, 0)],
        )
        diagnostic = bootstrap.diagnose()
        self.assertEqual(diagnostic["boot_id"], boot_id)
        self.assertFalse(diagnostic["recovery_pending"])
        self.assertFalse(diagnostic["stale_lock_recovered"])
        self.assertEqual(diagnostic["last_boot"]["boot_id"], boot_id)
        bootstrap.stop()

        self.assertTrue(lock_path.exists())
        self.assertEqual(lock_path.stat().st_ino, inode)
        self.assertEqual(
            self._rows(
                "SELECT ended_at IS NOT NULL, clean_shutdown "
                "FROM gateway_boots WHERE boot_id = ?",
                (boot_id,),
            ),
            [(1, 1)],
        )
        restarted = GatewayBootstrap(self.config_path)
        self.assertEqual(restarted.start(env={}).readiness, Readiness.READY)
        self.assertNotEqual(restarted.boot_id, boot_id)
        restarted.stop()
        self.assertEqual(
            self._rows("SELECT COUNT(*) FROM gateway_boots"),
            [(3,)],
        )

    def test_lock_rejects_symlink_mode_and_empty_metadata(self) -> None:
        config_path, data_root = self._fresh_gateway("lock-symlink")
        target = self.root / "lock-target"
        target.write_text("unchanged", encoding="utf-8")
        os.symlink(target, data_root / "gateway.lock")
        symlink = GatewayBootstrap(config_path)
        result = symlink.start(env={})
        symlink.stop()
        self.assertEqual(result.readiness, Readiness.FAILED)
        self.assertEqual(result.error, "lock:unsafe_file")
        self.assertEqual(target.read_text(encoding="utf-8"), "unchanged")

        config_path, data_root = self._fresh_gateway("lock-mode")
        lock_path = data_root / "gateway.lock"
        lock_path.write_text("", encoding="utf-8")
        lock_path.chmod(0o644)
        unsafe = GatewayBootstrap(config_path)
        result = unsafe.start(env={})
        unsafe.stop()
        self.assertEqual(result.readiness, Readiness.FAILED)
        self.assertEqual(result.error, "lock:unsafe_file")

        config_path, data_root = self._fresh_gateway("lock-empty")
        (data_root / "gateway.lock").write_text("", encoding="utf-8")
        (data_root / "gateway.lock").chmod(0o600)
        empty = GatewayBootstrap(config_path)
        result = empty.start(env={})
        empty.stop()
        self.assertEqual(result.readiness, Readiness.FAILED)
        self.assertEqual(result.error, "lock:metadata_conflict")

    def test_legacy_lock_pid_liveness_guards_mixed_versions(self) -> None:
        config_path, data_root = self._fresh_gateway("legacy-live")
        lock_path = data_root / "gateway.lock"
        lock_path.write_text(str(os.getpid()), encoding="utf-8")
        lock_path.chmod(0o600)
        live = GatewayBootstrap(config_path)
        result = live.start(env={})
        live.stop()
        self.assertEqual(result.readiness, Readiness.FAILED)
        self.assertEqual(result.error, "already_running")
        self.assertEqual(lock_path.read_text(encoding="utf-8"), str(os.getpid()))

        config_path, data_root = self._fresh_gateway("legacy-dead")
        lock_path = data_root / "gateway.lock"
        lock_path.write_text(str(self._dead_pid()), encoding="utf-8")
        lock_path.chmod(0o600)
        recovered = GatewayBootstrap(config_path)
        result = recovered.initialize(env={})
        self.assertEqual(result.readiness, Readiness.READY)
        self.assertTrue(recovered.diagnose()["stale_lock_recovered"])
        recovered.stop()
        metadata = json.loads(lock_path.read_text(encoding="utf-8"))
        self.assertEqual(set(metadata), {"boot_id", "pid", "started_at"})

    def test_lock_held_by_other_process(self) -> None:
        first, metadata = self._spawn_gateway()
        self.assertTrue(str(metadata["boot_id"]).startswith("boot-"))
        second, second_ready = self._launch_gateway()
        stdout, stderr = second.communicate(timeout=10)
        self.assertEqual(second.returncode, 1, stdout + stderr)
        self.assertIn("already_running", stderr)
        self.assertFalse(second_ready.exists())
        self._stop_gateway(first)

        third, _ = self._spawn_gateway()
        self._stop_gateway(third)

    def test_recovery_sigkill_requeues_unstarted_process(self) -> None:
        process, metadata = self._spawn_gateway("unstarted")
        dead_boot_id = metadata["boot_id"]
        process.kill()
        process.communicate(timeout=10)
        self.assertLess(process.returncode, 0)

        restarted, restart_metadata = self._spawn_gateway()
        self.assertEqual(restart_metadata["readiness"], "ready")
        recovery = restart_metadata["recovery"]
        self.assertEqual(recovery["requeued"], 1)
        self.assertEqual(recovery["pending"], 0)
        self.assertEqual(
            self._rows(
                "SELECT state, dispatch_started, boot_id FROM queue_items "
                "WHERE queue_id = 'q-process'"
            ),
            [("queued", 0, None)],
        )
        self.assertEqual(
            self._rows(
                "SELECT ended_at, clean_shutdown FROM gateway_boots WHERE boot_id = ?",
                (dead_boot_id,),
            ),
            [(None, 0)],
        )
        self._stop_gateway(restarted)

    def test_recovery_sigkill_never_replays_dispatched_process(self) -> None:
        process, metadata = self._spawn_gateway("dispatch")
        dead_boot_id = metadata["boot_id"]
        turn_id = metadata["turn_id"]
        process.kill()
        process.communicate(timeout=10)
        self.assertLess(process.returncode, 0)

        restarted, restart_metadata = self._spawn_gateway()
        self.assertEqual(restart_metadata["readiness"], "ready")
        recovery = restart_metadata["recovery"]
        self.assertEqual(recovery["outcome_unknown"], 1)
        self.assertEqual(recovery["boot_lost"], 1)
        self.assertEqual(recovery["pending"], 0)
        self.assertEqual(
            self._rows(
                "SELECT state, error_code, boot_id FROM queue_items "
                "WHERE queue_id = 'q-process'"
            ),
            [("failed", "outcome_unknown", dead_boot_id)],
        )
        self.assertEqual(
            self._rows(
                "SELECT state, error_code FROM turns WHERE turn_id = ?",
                (turn_id,),
            ),
            [("failed", "boot_lost")],
        )
        self.assertEqual(
            self._rows(
                "SELECT COUNT(*) FROM queue_items WHERE state IN ('queued', 'running')"
            ),
            [(0,)],
        )
        self.assertEqual(self._rows("SELECT COUNT(*) FROM messages"), [(1,)])
        self._stop_gateway(restarted)

    def test_claim_legacy_success_and_idempotence(self) -> None:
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
        bootstrap = GatewayBootstrap(self.config_path)
        result = bootstrap.start(env={})
        self.addCleanup(bootstrap.stop)
        self.assertEqual(result.readiness, Readiness.READY)
        principal = result.principal
        assert principal is not None
        self.assertEqual(bootstrap.claim_legacy_sessions(), 1)
        self.assertEqual(bootstrap.claim_legacy_sessions(), 0)
        self.assertEqual(
            self._rows(
                "SELECT owner_principal, provenance FROM sessions "
                "WHERE session_id = 'sess-legacy'"
            ),
            [(principal.principal_id, "untrusted")],
        )

    def test_claim_legacy_denies_foreign_uid_role_change_and_missing_lock(self) -> None:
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
        bootstrap = GatewayBootstrap(self.config_path)
        result = bootstrap.start(env={})
        self.addCleanup(bootstrap.stop)
        self.assertEqual(result.readiness, Readiness.READY)

        with mock.patch(
            "bloodclaw.gateway.bootstrap.os.getuid", return_value=self.uid + 1
        ):
            with self.assertRaises((BootstrapError, StorageError)) as foreign_ctx:
                bootstrap.claim_legacy_sessions()
        self.assertIn(str(foreign_ctx.exception), {"already_running", "scope_denied"})
        with mock.patch.object(bootstrap, "_lock_is_held", return_value=False):
            with self.assertRaises(BootstrapError) as lock_ctx:
                bootstrap.claim_legacy_sessions()
        self.assertEqual(str(lock_ctx.exception), "already_running")

        conn = sqlite3.connect(str(self.data_root / "gateway.sqlite"))
        try:
            conn.execute("UPDATE principals SET role = 'admin'")
            conn.commit()
        finally:
            conn.close()
        with self.assertRaises(StorageError) as role_ctx:
            bootstrap.claim_legacy_sessions()
        self.assertEqual(str(role_ctx.exception), "scope_denied")
        self.assertEqual(
            self._rows(
                "SELECT owner_principal FROM sessions WHERE session_id = 'sess-legacy'"
            ),
            [(None,)],
        )

    def test_lock_permission_and_oversized_pid_are_stable(self) -> None:
        bootstrap = GatewayBootstrap(self.config_path)
        real_acquire = GatewayBootstrap._try_acquire_lock

        def deny_lock_open(instance: GatewayBootstrap, root: Path) -> None:
            with mock.patch(
                "bloodclaw.gateway.bootstrap.os.open",
                side_effect=PermissionError(errno.EACCES, "denied"),
            ):
                real_acquire(instance, root)

        with mock.patch.object(
            GatewayBootstrap, "_try_acquire_lock", new=deny_lock_open
        ):
            result = bootstrap.start(env={})
        bootstrap.stop()
        self.assertEqual(result.readiness, Readiness.FAILED)
        self.assertEqual(result.error, "identity:scope_denied")
        self.assertIsNone(bootstrap.boot_id)

        def foreign_lock_owner(instance: GatewayBootstrap, root: Path) -> None:
            with mock.patch(
                "bloodclaw.gateway.bootstrap.os.geteuid",
                return_value=self.uid + 1,
            ):
                real_acquire(instance, root)

        effective = GatewayBootstrap(self.config_path)
        with mock.patch.object(
            GatewayBootstrap, "_try_acquire_lock", new=foreign_lock_owner
        ):
            result = effective.start(env={})
        effective.stop()
        self.assertEqual(result.readiness, Readiness.FAILED)
        self.assertEqual(result.error, "identity:scope_denied")

        config_path, data_root = self._fresh_gateway("legacy-overflow")
        lock_path = data_root / "gateway.lock"
        lock_path.write_text("3000000000", encoding="utf-8")
        lock_path.chmod(0o600)
        for _ in range(2):
            overflow = GatewayBootstrap(config_path)
            result = overflow.start(env={})
            overflow.stop()
            self.assertEqual(result.readiness, Readiness.FAILED)
            self.assertEqual(result.error, "lock:metadata_conflict")

    def test_live_holder_is_not_displaced_by_corrupt_metadata(self) -> None:
        first, _ = self._spawn_gateway()
        lock_path = self.data_root / "gateway.lock"
        lock_path.write_text("partial", encoding="utf-8")
        second, _ = self._launch_gateway()
        stdout, stderr = second.communicate(timeout=10)
        self.assertEqual(second.returncode, 1, stdout + stderr)
        self.assertIn("already_running", stderr)
        self.assertNotIn("metadata_conflict", stderr)
        self.assertIsNone(first.poll())
        self._stop_gateway(first)

    def test_simultaneous_process_start_has_exactly_one_winner(self) -> None:
        for _ in range(3):
            processes = [self._launch_gateway() for _ in range(2)]
            winner_index: int | None = None
            deadline = time.monotonic() + 10
            while winner_index is None:
                if all(ready.exists() for _, ready in processes):
                    self.fail("both processes became ready while holding the lock")
                for index, (process, ready) in enumerate(processes):
                    other = processes[1 - index][0]
                    if (
                        ready.exists()
                        and process.poll() is None
                        and other.poll() is not None
                    ):
                        winner_index = index
                        break
                if winner_index is not None:
                    break
                if all(process.poll() is not None for process, _ in processes):
                    self.fail("neither process became ready")
                if time.monotonic() >= deadline:
                    self.fail("simultaneous gateway start timeout")
                time.sleep(0.02)

            assert winner_index is not None
            loser_index = 1 - winner_index
            loser = processes[loser_index][0]
            loser_stdout, loser_stderr = loser.communicate(timeout=10)
            self.assertEqual(loser.returncode, 1, loser_stdout + loser_stderr)
            self.assertIn("already_running", loser_stderr)
            winner = processes[winner_index][0]
            winner_stdout, winner_stderr = winner.communicate(input="", timeout=10)
            self.assertEqual(winner.returncode, 0, winner_stdout + winner_stderr)

    def test_stop_failure_preserves_active_error_and_releases_flock(self) -> None:
        bootstrap = GatewayBootstrap(self.config_path)
        self.assertEqual(bootstrap.start(env={}).readiness, Readiness.READY)
        with mock.patch.object(
            Storage,
            "finish_boot",
            side_effect=StorageError("injected finish failure"),
        ):
            with self.assertRaises(RuntimeError) as primary_ctx:
                try:
                    raise RuntimeError("primary failure")
                finally:
                    bootstrap.stop()
        self.assertEqual(str(primary_ctx.exception), "primary failure")
        self.assertIn(
            "bootstrap_stop:stop_failed",
            getattr(primary_ctx.exception, "__notes__", []),
        )

        restarted = GatewayBootstrap(self.config_path)
        result = restarted.start(env={})
        self.addCleanup(restarted.stop)
        self.assertEqual(result.readiness, Readiness.READY)
        restarted.stop()

    def test_claim_legacy_revoked_owner_is_denied_without_update(self) -> None:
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
        bootstrap = GatewayBootstrap(self.config_path)
        result = bootstrap.start(env={})
        self.addCleanup(bootstrap.stop)
        self.assertEqual(result.readiness, Readiness.READY)
        principal = result.principal
        assert principal is not None
        PrincipalRegistry(result.storage).revoke(principal.principal_id, revoked_at=10)
        with self.assertRaises(StorageError) as revoked_ctx:
            bootstrap.claim_legacy_sessions()
        self.assertEqual(str(revoked_ctx.exception), "scope_denied")
        self.assertEqual(
            self._rows(
                "SELECT owner_principal FROM sessions WHERE session_id = 'sess-legacy'"
            ),
            [(None,)],
        )


if __name__ == "__main__":
    unittest.main()
