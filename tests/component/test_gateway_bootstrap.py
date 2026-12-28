"""Component tests for the gateway bootstrap sequence."""

from __future__ import annotations

import asyncio
import hashlib
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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
            "bloodclaw.config.loader.os.replace",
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
            "bloodclaw.config.loader.os.replace",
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
            "bloodclaw.config.loader.os.replace",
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


if __name__ == "__main__":
    unittest.main()
