"""Component tests for the serial SQLite storage worker.

Runs against real SQLite databases (never a mock database) per AGENTS.md rule 12.
"""

from __future__ import annotations

import concurrent.futures
import hashlib
import os
import sqlite3
import tempfile
import threading
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest import mock

from bloodclaw.gateway.identity import PrincipalRegistry
from bloodclaw.storage.migrations import MIGRATIONS, MigrationError, apply_migrations
from bloodclaw.storage.worker import (
    SCHEMA_VERSION,
    IdentityError,
    IncomingMessage,
    PrincipalRef,
    SessionKey,
    SessionRecord,
    Storage,
    StorageError,
)


class _MigrationInterruptError(Exception):
    """Injected progress-handler interruption."""


class _TransitionInterruptError(Exception):
    """Injected transition-factory interruption."""


def _sequential_id_factory(
    calls: list[str] | None = None,
) -> Callable[[str], str]:
    counts: dict[str, int] = {}

    def factory(prefix: str) -> str:
        counts[prefix] = counts.get(prefix, 0) + 1
        if calls is not None:
            calls.append(prefix)
        return f"{prefix}-{counts[prefix]}"

    return factory


def _legacy_session_id(
    account: str, channel: str, conversation: str, topic: str
) -> str:
    encoded = (
        part.encode("utf-8").hex().upper()
        for part in (account, channel, conversation, topic)
    )
    return "legacy-" + "-".join(encoded)


class StorageTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._old_umask = os.umask(0o077)
        self.addCleanup(os.umask, self._old_umask)
        self.root = Path(self._tmp.name)
        self.db_path = self.root / "test.sqlite"
        self.principal: PrincipalRef

    def _open(self, *, id_factory: Callable[[str], str] | None = None) -> Storage:
        storage = Storage(self.db_path, id_factory=id_factory)
        storage.open()
        self.principal = PrincipalRegistry(storage).initialize_local_owner(
            uid=1000, created_at=1
        )
        self.addCleanup(storage.close)
        return storage

    def _create_owner(self, storage: Storage, subject: str) -> PrincipalRef:
        registry = PrincipalRegistry(storage)
        owner_scope = registry.make_owner_scope(subject, "local")
        return registry.ensure_owner(subject, "cli", owner_scope, created_at=1)

    def _accept(
        self,
        storage: Storage,
        message: IncomingMessage,
        principal: PrincipalRef,
        created_at: int = 0,
    ) -> bool:
        return storage.accept_message(message, principal, created_at)[0]

    def _query(
        self, sql: str, parameters: tuple[Any, ...] = ()
    ) -> list[tuple[Any, ...]]:
        conn = sqlite3.connect(str(self.db_path))
        try:
            return conn.execute(sql, parameters).fetchall()
        finally:
            conn.close()

    def _execute(self, sql: str, parameters: tuple[Any, ...] = ()) -> None:
        conn = sqlite3.connect(str(self.db_path))
        try:
            conn.execute(sql, parameters)
            conn.commit()
        finally:
            conn.close()

    def _create_v4(self, *, orphan: bool = False) -> None:
        """Create a v4 database with the superseded migration mechanics."""
        conn = sqlite3.connect(str(self.db_path))
        try:
            conn.execute("CREATE TABLE schema_version (version INTEGER NOT NULL)")
            conn.execute("INSERT INTO schema_version (version) VALUES (0)")
            conn.commit()
            for version, script in enumerate(MIGRATIONS[:4], start=1):
                with conn:
                    conn.executescript(script)
                    conn.execute("UPDATE schema_version SET version = ?", (version,))
            conn.executemany(
                "INSERT INTO sessions "
                "(account, channel, conversation, topic, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                [
                    ("account-a", "cli", "one", "", 1),
                    ("account-b", "cli", "two", "", 2),
                ],
            )
            messages = [
                ("m1", "account-a", "cli", "one", "", "user", "alpha programming", 10),
                ("m2", "account-a", "cli", "one", "", "user", "beta", 11),
                ("m3", "account-b", "cli", "two", "", "user", "gamma programming", 12),
            ]
            if orphan:
                messages.append(
                    (
                        "orphan",
                        "missing",
                        "cli",
                        "none",
                        "",
                        "user",
                        "orphan content",
                        13,
                    )
                )
            conn.executemany(
                "INSERT INTO messages "
                "(message_id, account, channel, conversation, topic, sender, "
                "content, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                messages,
            )
            conn.commit()
        finally:
            conn.close()

    def _create_ap22_null(self) -> None:
        """Create schema v5 with the NULL metadata written by AP-2.2."""
        conn = sqlite3.connect(str(self.db_path))
        try:
            apply_migrations(conn, MIGRATIONS)
            owner_scope = PrincipalRegistry.make_owner_scope("uid:1000", "local")
            conn.execute(
                "INSERT INTO principals "
                "(principal_id, subject, role, channel, owner_scope, created_at) "
                "VALUES ('owner-a', 'uid:1000', 'owner', 'cli', ?, 1)",
                (owner_scope,),
            )
            conn.executemany(
                "INSERT INTO sessions "
                "(account, channel, conversation, topic, created_at, session_id, "
                "session_type, parent_session_id, provenance, owner_principal, "
                "updated_at) VALUES (?, ?, ?, ?, ?, NULL, ?, NULL, ?, ?, ?)",
                [
                    (
                        "account-a",
                        "cli",
                        "one",
                        "",
                        1,
                        "primary",
                        "agent",
                        "owner-a",
                        1,
                    ),
                    (
                        "account-b",
                        "cli",
                        "two",
                        "",
                        2,
                        "side",
                        "untrusted",
                        None,
                        2,
                    ),
                ],
            )
            conn.executemany(
                "INSERT INTO messages "
                "(message_id, account, channel, conversation, topic, sender, "
                "content, created_at, provenance) "
                "VALUES (?, ?, ?, ?, ?, 'user', ?, ?, ?)",
                [
                    ("m1", "account-a", "cli", "one", "", "alpha", 10, "untrusted"),
                    ("m2", "account-a", "cli", "one", "", "beta", 11, "system"),
                    ("m3", "account-b", "cli", "two", "", "gamma", 12, "untrusted"),
                    ("orphan", "missing", "cli", "none", "", "lost", 13, "untrusted"),
                ],
            )
            conn.commit()
        finally:
            conn.close()

    def _migration_state(self) -> dict[str, object]:
        conn = sqlite3.connect(str(self.db_path))
        try:
            return {
                "version": conn.execute(
                    "SELECT version FROM schema_version"
                ).fetchone()[0],
                "sessions": conn.execute(
                    "SELECT account, channel, conversation, topic, session_id "
                    "FROM sessions ORDER BY account, channel, conversation, topic"
                ).fetchall(),
                "messages": conn.execute(
                    "SELECT message_id, session_id, seq FROM messages ORDER BY rowid"
                ).fetchall(),
                "next_message_seq": conn.execute(
                    "SELECT value FROM gateway_state WHERE key = 'next_message_seq'"
                ).fetchone()[0],
                "principals": conn.execute(
                    "SELECT COUNT(*) FROM principals"
                ).fetchone()[0],
                "turns": conn.execute("SELECT COUNT(*) FROM turns").fetchone()[0],
                "queue_items": conn.execute(
                    "SELECT COUNT(*) FROM queue_items"
                ).fetchone()[0],
                "gateway_boots": conn.execute(
                    "SELECT COUNT(*) FROM gateway_boots"
                ).fetchone()[0],
            }
        finally:
            conn.close()

    def test_open_creates_schema(self) -> None:
        storage = self._open()
        self.assertEqual(storage.schema_version(), SCHEMA_VERSION)

    def test_double_open_rejected(self) -> None:
        storage = self._open()
        with self.assertRaises(StorageError) as ctx:
            storage.open()
        self.assertIn("already_open", str(ctx.exception))

    def test_reopen_after_close(self) -> None:
        storage = Storage(self.db_path)
        storage.open()
        storage.close()
        storage2 = Storage(self.db_path)
        storage2.open()
        self.addCleanup(storage2.close)
        self.assertEqual(storage2.schema_version(), SCHEMA_VERSION)

    def test_migration_is_idempotent(self) -> None:
        """Opening an already-migrated database runs zero new migrations."""
        storage = self._open()
        version_first = storage.schema_version()
        storage.close()
        storage2 = Storage(self.db_path)
        storage2.open()
        self.addCleanup(storage2.close)
        self.assertEqual(storage2.schema_version(), version_first)

    def test_interrupted_migration_resumes(self) -> None:
        """Simulate a crash mid-migration: schema_version table exists at v0.

        The next open must resume from the recorded version and reach the
        current schema version.
        """
        # Manually create a database stuck at version 0 (only the first
        # migration applied, schema_version says 0).
        conn = sqlite3.connect(str(self.db_path))
        conn.executescript(
            """
            CREATE TABLE schema_version (version INTEGER NOT NULL);
            INSERT INTO schema_version (version) VALUES (0);
            """
        )
        conn.commit()
        conn.close()

        storage = Storage(self.db_path)
        storage.open()
        self.addCleanup(storage.close)
        self.assertEqual(storage.schema_version(), SCHEMA_VERSION)

    def test_legacy_migration_scripts_are_byte_identical(self) -> None:
        expected = [
            (117, "1244e32c2d3e74957b34f685666ab98fb710e9d78ec8729cd1cc8b1624fa509e"),
            (299, "e66fea0c981d3ac8efe665844367e3ebdcc94c6c33ac8ac41d412ed797cf6b71"),
            (449, "f83ca8621eba5bf5b77709c7272356365e418a614116f090a2b5da641979b4b0"),
            (784, "038247a5062e18093c7e704ff6a3ffc76d724db92af0f7d6c8efd0fc980dd4d7"),
        ]
        actual = [
            (len(script.encode()), hashlib.sha256(script.encode()).hexdigest())
            for script in MIGRATIONS[:4]
        ]
        self.assertEqual(actual, expected)

    def test_schema_version_is_5(self) -> None:
        storage = self._open()
        self.assertEqual(SCHEMA_VERSION, 5)
        self.assertEqual(len(MIGRATIONS), SCHEMA_VERSION)
        self.assertEqual(storage.schema_version(), 5)

    def test_schema_register_mismatch_blocks_before_create(self) -> None:
        storage = Storage(self.db_path)
        with mock.patch("bloodclaw.storage.worker.SCHEMA_VERSION", 4):
            with self.assertRaises(StorageError) as ctx:
                storage.open()
        self.assertEqual(str(ctx.exception), "schema_register_mismatch")
        self.assertFalse(storage.is_open)
        self.assertFalse(self.db_path.exists())

    def test_migration_5_from_v4_with_data(self) -> None:
        self._create_v4()
        storage = self._open()
        self.assertEqual(storage.schema_version(), 5)

        conn = sqlite3.connect(str(self.db_path))
        try:
            counts = (
                conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0],
                conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0],
            )
            rows = conn.execute(
                "SELECT message_id, session_id, seq FROM messages ORDER BY rowid"
            ).fetchall()
            next_seq = conn.execute(
                "SELECT value FROM gateway_state WHERE key = 'next_message_seq'"
            ).fetchone()[0]
            integrity = conn.execute("PRAGMA integrity_check").fetchall()
            foreign_keys = conn.execute("PRAGMA foreign_key_check").fetchall()
            fts_rows = conn.execute(
                "SELECT m.message_id FROM messages_fts f "
                "JOIN messages m ON m.rowid = f.rowid "
                "WHERE messages_fts MATCH 'programming' ORDER BY m.message_id"
            ).fetchall()
        finally:
            conn.close()

        legacy_a = _legacy_session_id("account-a", "cli", "one", "")
        legacy_b = _legacy_session_id("account-b", "cli", "two", "")
        self.assertEqual(counts, (2, 3))
        self.assertEqual(
            rows,
            [("m1", legacy_a, 1), ("m2", legacy_a, 2), ("m3", legacy_b, 3)],
        )
        self.assertEqual(next_seq, "4")
        self.assertEqual(integrity, [("ok",)])
        self.assertEqual(foreign_keys, [])
        self.assertEqual(fts_rows, [("m1",), ("m3",)])

    def test_migration_5_idempotent(self) -> None:
        self._create_v4()
        storage = Storage(self.db_path)
        storage.open()
        storage.close()
        before = self._migration_state()

        storage2 = Storage(self.db_path)
        storage2.open()
        storage2.close()
        after = self._migration_state()

        self.assertEqual(before["version"], 5)
        self.assertEqual(after, before)

    def test_migration_5_interrupted_resumes(self) -> None:
        self._create_v4()
        conn = sqlite3.connect(str(self.db_path))
        calls = 0
        fired = False

        def interrupt() -> None:
            nonlocal calls, fired
            if fired or not conn.in_transaction:
                return
            calls += 1
            if calls >= 20:
                fired = True
                raise _MigrationInterruptError

        try:
            conn.set_progress_handler(interrupt, 1)
            with self.assertRaises(MigrationError) as ctx:
                apply_migrations(conn, MIGRATIONS)
            self.assertEqual(str(ctx.exception), "migration_failed:5")
            self.assertTrue(fired)
            self.assertGreaterEqual(calls, 20)
            self.assertEqual(
                conn.execute("SELECT version FROM schema_version").fetchone()[0],
                4,
            )
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0],
                3,
            )
            columns = {
                row[1] for row in conn.execute("PRAGMA table_info(sessions)").fetchall()
            }
            self.assertNotIn("session_id", columns)
            self.assertIsNone(
                conn.execute(
                    "SELECT name FROM sqlite_master "
                    "WHERE type = 'table' AND name = 'principals'"
                ).fetchone()
            )
        finally:
            conn.set_progress_handler(None, 0)
            conn.close()

        storage = self._open()
        state = self._migration_state()
        self.assertEqual(storage.schema_version(), 5)
        self.assertEqual(state["version"], 5)
        self.assertEqual(len(state["sessions"]), 2)
        self.assertEqual(len(state["messages"]), 3)
        self.assertEqual(state["next_message_seq"], "4")

    def test_migration_5_orphan_message_rejected(self) -> None:
        self._create_v4(orphan=True)
        storage = self._open()
        conn = sqlite3.connect(str(self.db_path))
        try:
            orphan = conn.execute(
                "SELECT session_id, seq FROM messages WHERE message_id = 'orphan'"
            ).fetchone()
            self.assertEqual(orphan, (None, 4))
            with self.assertRaises(StorageError) as ctx:
                storage.get_message("orphan", self.principal)
            self.assertEqual(str(ctx.exception), "invalid_session")
            with self.assertRaises(StorageError) as search_ctx:
                storage.search_messages("orphan", self.principal)
            self.assertEqual(str(search_ctx.exception), "invalid_session")
            self.assertEqual(storage.search_messages("programming", self.principal), [])
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0],
                4,
            )
        finally:
            conn.close()

    def test_migration_failure_is_atomic_with_stable_error(self) -> None:
        self._create_v4()
        conn = sqlite3.connect(str(self.db_path))
        try:
            conn.execute("ALTER TABLE sessions ADD COLUMN session_id TEXT")
            conn.commit()
        finally:
            conn.close()

        storage = Storage(self.db_path)
        with self.assertRaises(StorageError) as ctx:
            storage.open()
        self.assertEqual(str(ctx.exception), "migration_failed:5")
        self.assertFalse(storage.is_open)

        conn = sqlite3.connect(str(self.db_path))
        try:
            self.assertEqual(
                conn.execute("SELECT version FROM schema_version").fetchone()[0],
                4,
            )
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0],
                3,
            )
            self.assertIsNone(
                conn.execute(
                    "SELECT name FROM sqlite_master "
                    "WHERE type = 'table' AND name = 'principals'"
                ).fetchone()
            )
        finally:
            conn.close()

    def test_invalid_version_schema_has_stable_storage_error(self) -> None:
        conn = sqlite3.connect(str(self.db_path))
        try:
            conn.execute("CREATE TABLE schema_version (wrong TEXT)")
            conn.execute("INSERT INTO schema_version VALUES ('4')")
            conn.commit()
        finally:
            conn.close()

        storage = Storage(self.db_path)
        with self.assertRaises(StorageError) as ctx:
            storage.open()
        self.assertEqual(str(ctx.exception), "schema_version_conflict")
        self.assertFalse(storage.is_open)

    def test_apply_migrations_rejects_active_transaction(self) -> None:
        conn = sqlite3.connect(str(self.db_path))
        try:
            conn.execute("CREATE TABLE caller_data (value TEXT)")
            conn.execute("INSERT INTO caller_data VALUES ('uncommitted')")
            self.assertTrue(conn.in_transaction)

            with self.assertRaises(MigrationError) as ctx:
                apply_migrations(conn, MIGRATIONS)

            self.assertEqual(str(ctx.exception), "migration_transaction_active")
            self.assertTrue(conn.in_transaction)
            self.assertIsNone(
                conn.execute(
                    "SELECT name FROM sqlite_master "
                    "WHERE type = 'table' AND name = 'schema_version'"
                ).fetchone()
            )
            conn.rollback()
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM caller_data").fetchone()[0],
                0,
            )
        finally:
            conn.close()

    def test_pause_persists_across_reopen(self) -> None:
        storage = self._open()
        self.assertFalse(storage.is_paused())
        storage.set_paused(True, self.principal)
        self.assertTrue(storage.is_paused())
        storage.close()

        storage2 = Storage(self.db_path)
        storage2.open()
        self.addCleanup(storage2.close)
        self.assertTrue(storage2.is_paused())

    def test_resume_clears_pause(self) -> None:
        storage = self._open()
        storage.set_paused(True, self.principal)
        storage.set_paused(False, self.principal)
        self.assertFalse(storage.is_paused())

    def test_pause_epoch_and_invalid_state(self) -> None:
        storage = self._open()
        self.assertEqual(storage.set_paused(True, self.principal), 1)
        self.assertEqual(storage.set_paused(True, self.principal), 2)
        self.assertEqual(storage.set_paused(False, self.principal), 2)
        self.assertEqual(storage.set_paused(True, self.principal), 3)
        self.assertEqual(
            self._query("SELECT value FROM gateway_state WHERE key = 'pause_epoch'"),
            [("3",)],
        )
        self._execute(
            "UPDATE gateway_state SET value = 'invalid' WHERE key = 'pause_epoch'"
        )
        with self.assertRaises(StorageError) as epoch_ctx:
            storage.set_paused(False, self.principal)
        self.assertEqual(str(epoch_ctx.exception), "pause_state_conflict")
        self._execute(
            "UPDATE gateway_state SET value = 'unexpected' WHERE key = 'paused'"
        )
        with self.assertRaises(StorageError) as pause_ctx:
            storage.is_paused()
        self.assertEqual(str(pause_ctx.exception), "pause_state_conflict")

    def test_legacy_pause_state_machine_and_conflicts(self) -> None:
        storage = self._open()
        original = "a" * 64
        cleaned = "b" * 64
        self.assertEqual(
            storage.legacy_pause_migration_state(self.principal), ("0", None, None)
        )
        agent = PrincipalRef(
            principal_id="agent-1",
            subject="agent-1",
            role="agent",
            channel="cli",
            owner_scope=self.principal.owner_scope,
        )
        storage.insert_principal(agent, created_at=1)
        with self.assertRaises(IdentityError) as agent_ctx:
            storage.begin_legacy_pause_migration(agent, True, original, cleaned)
        self.assertEqual(str(agent_ctx.exception), "scope_denied")
        with self.assertRaises(IdentityError) as read_ctx:
            storage.legacy_pause_migration_state(agent)
        self.assertEqual(str(read_ctx.exception), "scope_denied")
        self.assertFalse(storage.is_paused())
        storage.begin_legacy_pause_migration(self.principal, True, original, cleaned)
        self.assertEqual(
            storage.legacy_pause_migration_state(self.principal),
            ("cleanup_pending", original, cleaned),
        )
        self.assertTrue(storage.is_paused())
        storage.complete_legacy_pause_migration(self.principal)
        self.assertEqual(
            storage.legacy_pause_migration_state(self.principal), ("1", None, None)
        )
        with self.assertRaises(StorageError) as repeat_ctx:
            storage.complete_legacy_pause_migration(self.principal)
        self.assertEqual(str(repeat_ctx.exception), "legacy_pause_conflict")
        with self.assertRaises(IdentityError) as complete_agent_ctx:
            storage.complete_legacy_pause_migration(agent)
        self.assertEqual(str(complete_agent_ctx.exception), "scope_denied")

        self._execute(
            "INSERT INTO gateway_state (key, value) "
            "VALUES ('legacy_pause_original_sha256', ?)",
            (original,),
        )
        with self.assertRaises(StorageError) as digest_ctx:
            storage.legacy_pause_migration_state(self.principal)
        self.assertEqual(str(digest_ctx.exception), "legacy_pause_conflict")
        self._execute(
            "DELETE FROM gateway_state WHERE key = 'legacy_pause_original_sha256'"
        )
        self._execute(
            "UPDATE gateway_state SET value = 'unknown' "
            "WHERE key = 'legacy_pause_migrated'"
        )
        with self.assertRaises(StorageError) as marker_ctx:
            storage.legacy_pause_migration_state(self.principal)
        self.assertEqual(str(marker_ctx.exception), "legacy_pause_conflict")

    def test_session_separation(self) -> None:
        storage = self._open()
        s1 = SessionKey(account="a1", channel="telegram", conversation="c1")
        s2 = SessionKey(account="a1", channel="telegram", conversation="c2")
        s3 = SessionKey(account="a2", channel="telegram", conversation="c1")
        s4 = SessionKey(account="a1", channel="telegram", conversation="c1", topic="t1")
        for s in (s1, s2, s3, s4):
            storage.ensure_session(s, self.principal)
        sessions = storage.list_sessions(self.principal)
        self.assertEqual(len(sessions), 4)

    def test_message_deduplication(self) -> None:
        """A duplicate message_id is accepted exactly once."""
        storage = self._open()
        session = SessionKey(account="a1", channel="cli", conversation="c1")
        storage.ensure_session(session, self.principal)
        msg = IncomingMessage(
            message_id="msg-001",
            session=session,
            sender="user",
            content="Hello",
        )
        self.assertTrue(self._accept(storage, msg, self.principal))
        self.assertFalse(self._accept(storage, msg, self.principal))
        self.assertFalse(self._accept(storage, msg, self.principal))

    def test_duplicate_produces_exactly_one_record(self) -> None:
        storage = self._open()
        session = SessionKey(account="a1", channel="cli", conversation="c1")
        storage.ensure_session(session, self.principal)
        for i in range(5):
            msg = IncomingMessage(
                message_id="msg-dup",
                session=session,
                sender="user",
                content=f"Attempt {i}",
            )
            self._accept(storage, msg, self.principal)
        stats = storage.stats(self.principal)
        self.assertEqual(stats["messages"], 1)

    def test_get_message_roundtrip(self) -> None:
        storage = self._open()
        session = SessionKey(account="a1", channel="cli", conversation="c1", topic="t1")
        storage.ensure_session(session, self.principal)
        msg = IncomingMessage(
            message_id="msg-042",
            session=session,
            sender="user",
            content="Test content",
        )
        self._accept(storage, msg, self.principal)
        loaded = storage.get_message("msg-042", self.principal)
        assert loaded is not None
        self.assertEqual(loaded.message_id, "msg-042")
        self.assertEqual(loaded.session.account, "a1")
        self.assertEqual(loaded.session.topic, "t1")
        self.assertEqual(loaded.content, "Test content")

    def test_get_nonexistent_message(self) -> None:
        storage = self._open()
        self.assertIsNone(storage.get_message("nonexistent", self.principal))

    def test_fts5_search(self) -> None:
        storage = self._open()
        session = SessionKey(account="a1", channel="cli", conversation="c1")
        storage.ensure_session(session, self.principal)
        self._accept(
            storage,
            IncomingMessage("m1", session, "user", "Python is a programming language"),
            self.principal,
        )
        self._accept(
            storage,
            IncomingMessage("m2", session, "user", "Java is another language"),
            self.principal,
        )
        self._accept(
            storage,
            IncomingMessage("m3", session, "user", "Cooking is fun"),
            self.principal,
        )
        results = storage.search_messages("programming", self.principal)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].message_id, "m1")

    def test_stats_reflect_state(self) -> None:
        storage = self._open()
        session = SessionKey(account="a1", channel="cli", conversation="c1")
        storage.ensure_session(session, self.principal)
        self._accept(
            storage, IncomingMessage("m1", session, "user", "Hello"), self.principal
        )
        stats = storage.stats(self.principal)
        self.assertEqual(stats["schema_version"], SCHEMA_VERSION)
        self.assertFalse(stats["paused"])
        self.assertEqual(stats["messages"], 1)
        self.assertEqual(stats["sessions"], 1)

    def test_foreign_scope_invisible(self) -> None:
        storage = self._open()
        other = self._create_owner(storage, "owner-b")
        session = SessionKey(account="a1", channel="cli", conversation="c1")
        storage.ensure_session(session, self.principal)
        self._accept(
            storage, IncomingMessage("m1", session, "user", "Hello"), self.principal
        )

        self.assertEqual(len(storage.list_sessions(self.principal)), 1)
        self.assertEqual(storage.list_sessions(other), [])
        self.assertIsNone(storage.get_message("m1", other))
        self.assertEqual(storage.search_messages("Hello", other), [])
        other_stats = storage.stats(other)
        self.assertEqual(other_stats["messages"], 0)
        self.assertEqual(other_stats["sessions"], 0)

        with self.assertRaises(IdentityError) as ensure_ctx:
            storage.ensure_session(session, other)
        self.assertEqual(str(ensure_ctx.exception), "scope_denied")
        with self.assertRaises(IdentityError) as accept_ctx:
            self._accept(
                storage,
                IncomingMessage("foreign-write", session, "user", "Denied"),
                other,
            )
        self.assertEqual(str(accept_ctx.exception), "scope_denied")

    def test_revoked_principal_rejected(self) -> None:
        storage = self._open()
        session = SessionKey(account="a1", channel="cli", conversation="c1")
        storage.ensure_session(session, self.principal)
        PrincipalRegistry(storage).revoke(self.principal.principal_id, revoked_at=2)
        operations = [
            ("list", lambda: storage.list_sessions(self.principal)),
            ("get", lambda: storage.get_message("m1", self.principal)),
            ("search", lambda: storage.search_messages("Hello", self.principal)),
            ("stats", lambda: storage.stats(self.principal)),
            ("ensure", lambda: storage.ensure_session(session, self.principal)),
            (
                "accept",
                lambda: self._accept(
                    storage,
                    IncomingMessage("after-revoke", session, "user", "Denied"),
                    self.principal,
                ),
            ),
            ("pause", lambda: storage.set_paused(True, self.principal)),
        ]
        for name, operation in operations:
            with self.subTest(operation=name):
                with self.assertRaises(IdentityError) as ctx:
                    operation()
                self.assertEqual(str(ctx.exception), "principal_revoked")

    def test_unknown_principal_rejected(self) -> None:
        storage = self._open()
        forged = PrincipalRef(
            principal_id="missing",
            subject=self.principal.subject,
            role="owner",
            channel="cli",
            owner_scope=self.principal.owner_scope,
        )
        with self.assertRaises(IdentityError) as ctx:
            storage.list_sessions(forged)
        self.assertEqual(str(ctx.exception), "unknown_principal")

    def test_forged_principal_fields_are_ignored(self) -> None:
        storage = self._open()
        session = SessionKey(account="a1", channel="cli", conversation="c1")
        storage.ensure_session(session, self.principal)
        forged = PrincipalRef(
            principal_id=self.principal.principal_id,
            subject="forged",
            role="admin",
            channel="other",
            owner_scope=PrincipalRegistry.make_owner_scope("forged", "local"),
        )
        self.assertEqual(
            storage.list_sessions(forged), storage.list_sessions(self.principal)
        )

    def test_legacy_sessions_invisible_until_claimed(self) -> None:
        self._create_v4()
        storage = self._open()

        self.assertEqual(storage.list_sessions(self.principal), [])
        self.assertIsNone(storage.get_message("m1", self.principal))
        self.assertEqual(storage.search_messages("programming", self.principal), [])
        stats = storage.stats(self.principal)
        self.assertEqual(stats["messages"], 0)
        self.assertEqual(stats["sessions"], 0)

        conn = sqlite3.connect(str(self.db_path))
        try:
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0], 2
            )
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0], 3
            )
            self.assertEqual(
                conn.execute(
                    "SELECT COUNT(*) FROM sessions WHERE owner_principal IS NULL"
                ).fetchone()[0],
                2,
            )
        finally:
            conn.close()

    def test_accept_message_requires_owned_session(self) -> None:
        storage = self._open()
        session = SessionKey(account="missing", channel="cli", conversation="none")
        message = IncomingMessage("m1", session, "user", "Hello")
        with self.assertRaises(StorageError) as missing_ctx:
            self._accept(storage, message, self.principal)
        self.assertEqual(str(missing_ctx.exception), "invalid_session")

        conn = sqlite3.connect(str(self.db_path))
        try:
            conn.execute(
                "INSERT INTO sessions "
                "(session_id, account, channel, conversation, topic, created_at) "
                "VALUES ('legacy-missing', 'missing', 'cli', 'none', '', 1)"
            )
            conn.commit()
        finally:
            conn.close()
        with self.assertRaises(IdentityError) as unowned_ctx:
            self._accept(storage, message, self.principal)
        self.assertEqual(str(unowned_ctx.exception), "scope_denied")

        conn = sqlite3.connect(str(self.db_path))
        try:
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0], 0
            )
        finally:
            conn.close()

    def test_set_paused_requires_owner(self) -> None:
        storage = self._open()
        agent = PrincipalRef(
            principal_id="agent-1",
            subject="agent-1",
            role="agent",
            channel="cli",
            owner_scope=self.principal.owner_scope,
        )
        storage.insert_principal(agent, created_at=1)
        with self.assertRaises(IdentityError) as ctx:
            storage.set_paused(True, agent)
        self.assertEqual(str(ctx.exception), "scope_denied")
        forged_admin = PrincipalRef(
            principal_id=agent.principal_id,
            subject=agent.subject,
            role="admin",
            channel=agent.channel,
            owner_scope=agent.owner_scope,
        )
        with self.assertRaises(IdentityError) as forged_ctx:
            storage.set_paused(True, forged_admin)
        self.assertEqual(str(forged_ctx.exception), "scope_denied")
        self.assertFalse(storage.is_paused())

        storage.set_paused(True, self.principal)
        self.assertTrue(storage.is_paused())

    def test_ensure_session_rejects_orphan_key(self) -> None:
        self._create_v4(orphan=True)
        storage = self._open()
        orphan_key = SessionKey("missing", "cli", "none", "")
        conn = sqlite3.connect(str(self.db_path))
        try:
            before = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
        finally:
            conn.close()

        with self.assertRaises(StorageError) as ctx:
            storage.ensure_session(orphan_key, self.principal)
        self.assertEqual(str(ctx.exception), "invalid_session")
        with self.assertRaises(StorageError) as get_ctx:
            storage.get_message("orphan", self.principal)
        self.assertEqual(str(get_ctx.exception), "invalid_session")
        with self.assertRaises(StorageError) as search_ctx:
            storage.search_messages("orphan", self.principal)
        self.assertEqual(str(search_ctx.exception), "invalid_session")

        conn = sqlite3.connect(str(self.db_path))
        try:
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0], before
            )
            self.assertEqual(
                conn.execute(
                    "SELECT COUNT(*) FROM sessions WHERE account = 'missing'"
                ).fetchone()[0],
                0,
            )
        finally:
            conn.close()

    def test_existing_orphan_id_is_rejected_before_insert(self) -> None:
        self._create_v4(orphan=True)
        storage = self._open()
        valid = SessionKey("valid", "cli", "session", "")
        storage.ensure_session(valid, self.principal)
        with self.assertRaises(StorageError) as ctx:
            self._accept(
                storage,
                IncomingMessage("orphan", valid, "user", "replacement"),
                self.principal,
            )
        self.assertEqual(str(ctx.exception), "invalid_session")
        conn = sqlite3.connect(str(self.db_path))
        try:
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0], 4
            )
            self.assertEqual(
                conn.execute(
                    "SELECT content FROM messages WHERE message_id = 'orphan'"
                ).fetchone()[0],
                "orphan content",
            )
        finally:
            conn.close()

    def test_legacy_unowned_session_cannot_be_claimed(self) -> None:
        self._create_v4()
        storage = self._open()
        legacy = SessionKey("account-a", "cli", "one", "")
        with self.assertRaises(IdentityError) as ctx:
            storage.ensure_session(legacy, self.principal)
        self.assertEqual(str(ctx.exception), "scope_denied")
        self.assertIsNone(storage.get_message("m1", self.principal))
        self.assertEqual(storage.search_messages("programming", self.principal), [])
        conn = sqlite3.connect(str(self.db_path))
        try:
            self.assertEqual(
                conn.execute(
                    "SELECT COUNT(*) FROM sessions WHERE owner_principal IS NULL"
                ).fetchone()[0],
                2,
            )
        finally:
            conn.close()

    def test_shared_scope_channel_principal_and_owner_revocation(self) -> None:
        storage = self._open()
        registry = PrincipalRegistry(storage)
        other_channel = registry.ensure_owner(
            self.principal.subject,
            "other",
            self.principal.owner_scope,
            created_at=1,
        )
        session = SessionKey("shared", "cli", "session", "")
        storage.ensure_session(session, self.principal)
        self._accept(
            storage,
            IncomingMessage("shared-message", session, "user", "Hello"),
            self.principal,
        )
        self.assertEqual(len(storage.list_sessions(other_channel)), 1)
        self.assertIsNotNone(storage.get_message("shared-message", other_channel))

        registry.revoke(self.principal.principal_id, revoked_at=2)
        self.assertEqual(storage.list_sessions(other_channel), [])
        self.assertIsNone(storage.get_message("shared-message", other_channel))
        self.assertEqual(storage.search_messages("Hello", other_channel), [])
        self.assertEqual(storage.stats(other_channel)["messages"], 0)
        with self.assertRaises(IdentityError) as ensure_ctx:
            storage.ensure_session(session, other_channel)
        self.assertEqual(str(ensure_ctx.exception), "scope_denied")
        with self.assertRaises(IdentityError) as accept_ctx:
            self._accept(
                storage,
                IncomingMessage("after-owner-revoke", session, "user", "Denied"),
                other_channel,
            )
        self.assertEqual(str(accept_ctx.exception), "scope_denied")

    def test_cross_scope_duplicate_is_denied_without_insert(self) -> None:
        storage = self._open()
        other = self._create_owner(storage, "owner-b")
        own_session = SessionKey("own", "cli", "session", "")
        other_session = SessionKey("other", "cli", "session", "")
        storage.ensure_session(own_session, self.principal)
        storage.ensure_session(other_session, other)
        self.assertTrue(
            self._accept(
                storage,
                IncomingMessage("shared-id", own_session, "user", "original"),
                self.principal,
            )
        )
        with self.assertRaises(IdentityError) as ctx:
            self._accept(
                storage,
                IncomingMessage("shared-id", other_session, "user", "replacement"),
                other,
            )
        self.assertEqual(str(ctx.exception), "scope_denied")
        conn = sqlite3.connect(str(self.db_path))
        try:
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0], 1
            )
            self.assertEqual(
                conn.execute(
                    "SELECT COUNT(*) FROM messages WHERE account = 'other'"
                ).fetchone()[0],
                0,
            )
        finally:
            conn.close()

    def test_forged_principal_cannot_write_in_another_scope(self) -> None:
        storage = self._open()
        other = self._create_owner(storage, "owner-b")
        session = SessionKey("own", "cli", "session", "")
        storage.ensure_session(session, self.principal)
        forged = PrincipalRef(
            principal_id=other.principal_id,
            subject=self.principal.subject,
            role="owner",
            channel="cli",
            owner_scope=self.principal.owner_scope,
        )
        with self.assertRaises(IdentityError) as ctx:
            self._accept(
                storage,
                IncomingMessage("forged-write", session, "user", "Denied"),
                forged,
            )
        self.assertEqual(str(ctx.exception), "scope_denied")
        self.assertEqual(storage.stats(self.principal)["messages"], 0)

    def test_search_limit_is_bounded(self) -> None:
        storage = self._open()
        for limit in (0, -1, 101, True):
            with self.subTest(limit=limit):
                with self.assertRaises(StorageError) as ctx:
                    storage.search_messages("Hello", self.principal, limit=limit)
                self.assertEqual(str(ctx.exception), "invalid_limit")
        session = SessionKey("own", "cli", "session", "")
        storage.ensure_session(session, self.principal)
        for message_id in ("m1", "m2"):
            self._accept(
                storage,
                IncomingMessage(message_id, session, "user", "Hello"),
                self.principal,
            )
        self.assertEqual(len(storage.search_messages("Hello", self.principal, 1)), 1)
        self.assertEqual(len(storage.search_messages("Hello", self.principal, 100)), 2)

    def test_data_method_requires_principal_argument(self) -> None:
        storage = self._open()
        with self.assertRaises(TypeError):
            getattr(storage, "list_sessions")()

    def test_revoke_nonexistent_principal_is_unknown(self) -> None:
        storage = self._open()
        with self.assertRaises(IdentityError) as ctx:
            storage.revoke_principal("missing", revoked_at=1)
        self.assertEqual(str(ctx.exception), "unknown_principal")

    def test_ap22_null_transition_preserves_ownership_and_orphans(self) -> None:
        self._create_ap22_null()
        calls: list[str] = []
        storage = Storage(self.db_path, id_factory=_sequential_id_factory(calls))
        storage.open()
        self.addCleanup(storage.close)

        self.assertEqual(calls, ["sess", "sess"])
        self.assertEqual(
            self._query(
                "SELECT session_id, owner_principal, provenance, updated_at "
                "FROM sessions ORDER BY rowid"
            ),
            [
                ("sess-1", "owner-a", "agent", 1),
                ("sess-2", None, "untrusted", 2),
            ],
        )
        self.assertEqual(
            self._query(
                "SELECT message_id, session_id, seq, provenance "
                "FROM messages ORDER BY rowid"
            ),
            [
                ("m1", "sess-1", 1, "untrusted"),
                ("m2", "sess-1", 2, "system"),
                ("m3", "sess-2", 3, "untrusted"),
                ("orphan", None, 4, "untrusted"),
            ],
        )
        self.assertEqual(
            self._query(
                "SELECT value FROM gateway_state "
                "WHERE key = 'session_metadata_transition'"
            ),
            [("complete",)],
        )
        self.assertEqual(
            self._query(
                "SELECT value FROM gateway_state WHERE key = 'next_message_seq'"
            ),
            [("5",)],
        )

        owner = PrincipalRegistry(storage).get("owner-a")
        self.assertIsNotNone(storage.get_message("m1", owner))
        self.assertIsNone(storage.get_message("m3", owner))
        with self.assertRaises(StorageError) as orphan_ctx:
            storage.get_message("orphan", owner)
        self.assertEqual(str(orphan_ctx.exception), "invalid_session")
        self.assertEqual(
            storage.list_sessions(owner),
            [SessionKey("account-a", "cli", "one", "")],
        )

        storage.close()

        def fail_factory(prefix: str) -> str:
            raise AssertionError(f"unexpected ID allocation for {prefix}")

        reopened = Storage(self.db_path, id_factory=fail_factory)
        reopened.open()
        self.addCleanup(reopened.close)
        self.assertEqual(
            self._query("SELECT session_id FROM sessions ORDER BY rowid"),
            [("sess-1",), ("sess-2",)],
        )

    def test_transition_pending_marker_is_completed(self) -> None:
        self._create_ap22_null()
        self._execute(
            "INSERT INTO gateway_state (key, value) "
            "VALUES ('session_metadata_transition', 'pending')"
        )
        storage = Storage(self.db_path, id_factory=_sequential_id_factory())
        storage.open()
        self.addCleanup(storage.close)
        self.assertEqual(
            self._query(
                "SELECT value FROM gateway_state "
                "WHERE key = 'session_metadata_transition'"
            ),
            [("complete",)],
        )

    def test_transition_unknown_marker_fails_without_writes(self) -> None:
        self._create_ap22_null()
        self._execute(
            "INSERT INTO gateway_state (key, value) "
            "VALUES ('session_metadata_transition', 'unknown')"
        )
        storage = Storage(self.db_path, id_factory=_sequential_id_factory())
        with self.assertRaises(StorageError) as ctx:
            storage.open()
        self.assertEqual(str(ctx.exception), "transition_conflict")
        self.assertFalse(storage.is_open)
        self.assertEqual(
            self._query("SELECT COUNT(*) FROM sessions WHERE session_id IS NULL"),
            [(2,)],
        )
        self.assertEqual(
            self._query("SELECT COUNT(*) FROM messages WHERE seq IS NULL"),
            [(4,)],
        )

    def test_transition_failure_rolls_back_data_and_marker(self) -> None:
        self._create_ap22_null()
        calls = 0

        def interrupted_factory(prefix: str) -> str:
            nonlocal calls
            calls += 1
            if calls == 2:
                raise _TransitionInterruptError
            return f"{prefix}-{calls}"

        storage = Storage(self.db_path, id_factory=interrupted_factory)
        with self.assertRaises(_TransitionInterruptError):
            storage.open()
        self.assertFalse(storage.is_open)
        self.assertEqual(
            self._query("SELECT COUNT(*) FROM sessions WHERE session_id IS NULL"),
            [(2,)],
        )
        self.assertEqual(
            self._query(
                "SELECT COUNT(*) FROM messages WHERE session_id IS NULL OR seq IS NULL"
            ),
            [(4,)],
        )
        self.assertEqual(
            self._query(
                "SELECT value FROM gateway_state "
                "WHERE key = 'session_metadata_transition'"
            ),
            [],
        )
        self.assertEqual(
            self._query(
                "SELECT value FROM gateway_state WHERE key = 'next_message_seq'"
            ),
            [("1",)],
        )

        restarted = Storage(self.db_path, id_factory=_sequential_id_factory())
        restarted.open()
        self.addCleanup(restarted.close)
        self.assertEqual(restarted.schema_version(), 5)

    def test_ensure_session_returns_stable_record_and_validates_metadata(self) -> None:
        calls: list[str] = []
        storage = self._open(id_factory=_sequential_id_factory(calls))
        key = SessionKey("stable", "cli", "session", "")
        record = storage.ensure_session(
            key,
            self.principal,
            created_at=7,
            session_type="primary",
            provenance="agent",
        )
        self.assertEqual(record.session_id, "sess-1")
        self.assertEqual(record.created_at, 7)
        self.assertEqual(record.updated_at, 7)
        self.assertEqual(record.provenance, "agent")
        self.assertEqual(
            storage.ensure_session(
                key,
                self.principal,
                created_at=99,
                session_type="fork",
                provenance="system",
            ),
            record,
        )
        self.assertEqual(calls, ["sess"])

        for kwargs in (
            {"session_type": "invalid"},
            {"provenance": "invalid"},
            {"parent_session_id": "sess-missing"},
        ):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(StorageError) as ctx:
                    storage.ensure_session(
                        SessionKey("invalid", "cli", str(kwargs), ""),
                        self.principal,
                        **kwargs,
                    )
                self.assertEqual(str(ctx.exception), "invalid_session")
        self.assertEqual(calls, ["sess"])

        child = storage.ensure_session(
            SessionKey("child", "cli", "session", ""),
            self.principal,
            created_at=8,
            session_type="side",
            parent_session_id=record.session_id,
            provenance="agent",
        )
        self.assertEqual(child.session_id, "sess-2")
        self.assertEqual(child.parent_session_id, record.session_id)
        self.assertEqual(calls, ["sess", "sess"])

    def test_seq_monotonic_per_insert(self) -> None:
        storage = self._open(id_factory=_sequential_id_factory())
        session = storage.ensure_session(
            SessionKey("seq", "cli", "session", ""), self.principal
        )
        for expected_seq in range(1, 101):
            accepted, seq = storage.accept_message(
                IncomingMessage(
                    f"m-{expected_seq}",
                    session.key,
                    "user",
                    f"content-{expected_seq}",
                ),
                self.principal,
                created_at=expected_seq,
            )
            self.assertTrue(accepted)
            self.assertEqual(seq, expected_seq)
        stats = storage.stats(self.principal)
        self.assertEqual(stats["messages"], 100)
        self.assertEqual(stats["sessions"], 1)
        self.assertEqual(stats["turns"], 0)
        self.assertEqual(stats["next_message_seq"], 101)
        self.assertEqual(stats["max_message_seq"], 100)

    def test_accept_message_returns_seq_and_dedup(self) -> None:
        storage = self._open(id_factory=_sequential_id_factory())
        first = storage.ensure_session(
            SessionKey("first", "cli", "session", ""), self.principal
        )
        second = storage.ensure_session(
            SessionKey("second", "cli", "session", ""), self.principal
        )
        original = IncomingMessage("shared", first.key, "user", "original")
        self.assertEqual(storage.accept_message(original, self.principal), (True, 1))
        self.assertEqual(
            storage.accept_message(
                IncomingMessage("shared", first.key, "user", "replacement"),
                self.principal,
            ),
            (False, 1),
        )
        with self.assertRaises(StorageError) as duplicate_ctx:
            storage.accept_message(
                IncomingMessage("shared", second.key, "user", "replacement"),
                self.principal,
            )
        self.assertEqual(str(duplicate_ctx.exception), "duplicate_message")
        with self.assertRaises(StorageError) as role_ctx:
            storage.accept_message(
                IncomingMessage(
                    "assistant-inbound",
                    first.key,
                    "assistant",
                    "not inbound",
                    role="assistant",
                    provenance="agent",
                ),
                self.principal,
            )
        self.assertEqual(str(role_ctx.exception), "invalid_message")

        other = self._create_owner(storage, "owner-b")
        other_session = storage.ensure_session(
            SessionKey("other", "cli", "session", ""), other
        )
        with self.assertRaises(IdentityError) as scope_ctx:
            storage.accept_message(
                IncomingMessage("shared", other_session.key, "user", "foreign"),
                other,
            )
        self.assertEqual(str(scope_ctx.exception), "scope_denied")
        self.assertEqual(
            self._query(
                "SELECT value FROM gateway_state WHERE key = 'next_message_seq'"
            ),
            [("2",)],
        )
        self.assertEqual(
            self._query("SELECT message_id, content FROM messages"),
            [("shared", "original")],
        )

    def test_sequence_counter_corruption_fails_closed(self) -> None:
        for case in ("missing", "corrupt", "behind"):
            with self.subTest(case=case):
                path = self.root / f"counter-{case}.sqlite"
                storage = Storage(path)
                storage.open()
                self.addCleanup(storage.close)
                principal = PrincipalRegistry(storage).initialize_local_owner(
                    uid=1000, created_at=1
                )
                session = storage.ensure_session(
                    SessionKey("counter", "cli", "session", ""), principal
                )
                self.assertEqual(
                    storage.accept_message(
                        IncomingMessage("m1", session.key, "user", "one"), principal
                    ),
                    (True, 1),
                )
                conn = sqlite3.connect(str(path))
                try:
                    if case == "missing":
                        conn.execute(
                            "DELETE FROM gateway_state WHERE key = 'next_message_seq'"
                        )
                    elif case == "corrupt":
                        conn.execute(
                            "UPDATE gateway_state SET value = 'not-a-number' "
                            "WHERE key = 'next_message_seq'"
                        )
                    else:
                        conn.execute(
                            "UPDATE gateway_state SET value = '1' "
                            "WHERE key = 'next_message_seq'"
                        )
                    conn.commit()
                finally:
                    conn.close()
                with self.assertRaises(StorageError) as ctx:
                    storage.accept_message(
                        IncomingMessage("m2", session.key, "user", "two"), principal
                    )
                self.assertEqual(str(ctx.exception), "sequence_conflict")
                conn = sqlite3.connect(str(path))
                try:
                    self.assertEqual(
                        conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0],
                        1,
                    )
                finally:
                    conn.close()
                storage.close()

    def test_sequence_counter_rolls_back_with_failed_insert(self) -> None:
        storage = self._open(id_factory=_sequential_id_factory())
        session = storage.ensure_session(
            SessionKey("rollback", "cli", "session", ""), self.principal
        )
        conn = sqlite3.connect(str(self.db_path))
        try:
            conn.executescript(
                "CREATE TRIGGER fail_message BEFORE INSERT ON messages "
                "WHEN NEW.message_id = 'explode' BEGIN "
                "SELECT RAISE(ABORT, 'blocked'); END;"
            )
            conn.commit()
        finally:
            conn.close()
        with self.assertRaises(StorageError) as ctx:
            storage.accept_message(
                IncomingMessage("explode", session.key, "user", "blocked"),
                self.principal,
            )
        self.assertEqual(str(ctx.exception), "invalid_message")
        self.assertEqual(
            self._query(
                "SELECT value FROM gateway_state WHERE key = 'next_message_seq'"
            ),
            [("1",)],
        )
        self._execute("DROP TRIGGER fail_message")
        self.assertEqual(
            storage.accept_message(
                IncomingMessage("after", session.key, "user", "ok"), self.principal
            ),
            (True, 1),
        )

    def test_two_connections_serialize_sequence_allocation(self) -> None:
        storage = self._open(id_factory=_sequential_id_factory())
        session = storage.ensure_session(
            SessionKey("concurrent", "cli", "session", ""), self.principal
        )
        principal = self.principal
        storage.close()
        barrier = threading.Barrier(2)

        def writer(worker: int) -> list[tuple[bool, int]]:
            local = Storage(self.db_path)
            local.open()
            try:
                barrier.wait(timeout=10)
                results = []
                for item in range(10):
                    results.append(
                        local.accept_message(
                            IncomingMessage(
                                f"m-{worker}-{item}",
                                session.key,
                                "user",
                                "concurrent",
                            ),
                            principal,
                            created_at=item,
                        )
                    )
                return results
            finally:
                local.close()

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(writer, range(2)))
        flattened = [result for worker_results in results for result in worker_results]
        self.assertTrue(all(accepted for accepted, _ in flattened))
        self.assertEqual(sorted(seq for _, seq in flattened), list(range(1, 21)))
        self.assertEqual(self._query("SELECT COUNT(*) FROM messages"), [(20,)])
        self.assertEqual(
            self._query(
                "SELECT value FROM gateway_state WHERE key = 'next_message_seq'"
            ),
            [("21",)],
        )

    def test_dangling_orphan_and_invalid_fts_query(self) -> None:
        storage = self._open(id_factory=_sequential_id_factory())
        session = storage.ensure_session(
            SessionKey("valid", "cli", "session", ""), self.principal
        )
        self._execute(
            "INSERT INTO messages "
            "(message_id, account, channel, conversation, topic, sender, content, "
            "created_at, session_id, seq) VALUES "
            "('dangling', 'missing', 'cli', 'none', '', 'user', 'dangling', "
            "1, 'sess-missing', 99)"
        )
        self._execute(
            "UPDATE gateway_state SET value = '100' WHERE key = 'next_message_seq'"
        )
        with self.assertRaises(StorageError) as get_ctx:
            storage.get_message("dangling", self.principal)
        self.assertEqual(str(get_ctx.exception), "invalid_session")
        with self.assertRaises(StorageError) as search_ctx:
            storage.search_messages("dangling", self.principal)
        self.assertEqual(str(search_ctx.exception), "invalid_session")
        with self.assertRaises(StorageError) as query_ctx:
            storage.search_messages('"unterminated', self.principal)
        self.assertEqual(str(query_ctx.exception), "invalid_query")
        with self.assertRaises(StorageError) as duplicate_ctx:
            storage.accept_message(
                IncomingMessage("dangling", session.key, "user", "replacement"),
                self.principal,
            )
        self.assertEqual(str(duplicate_ctx.exception), "invalid_session")
        self.assertEqual(
            storage.accept_message(
                IncomingMessage("fresh", session.key, "user", "fresh"), self.principal
            ),
            (True, 100),
        )

    def _open_turn(
        self,
        storage: Storage,
        session: SessionRecord,
        principal: PrincipalRef,
        message_id: str,
        started_at: int = 10,
    ) -> str:
        accepted, _ = storage.accept_message(
            IncomingMessage(message_id, session.key, "user", message_id),
            principal,
            created_at=started_at,
        )
        self.assertTrue(accepted)
        return storage.begin_turn(
            session.session_id,
            principal,
            None,
            started_at,
            message_id=message_id,
        )

    def test_begin_finish_turn_cas(self) -> None:
        calls: list[str] = []
        storage = self._open(id_factory=_sequential_id_factory(calls))
        session = storage.ensure_session(
            SessionKey("turn", "cli", "session", ""), self.principal
        )
        self.assertEqual(
            storage.accept_message(
                IncomingMessage("user-1", session.key, "user", "one"),
                self.principal,
            ),
            (True, 1),
        )
        turn_id = storage.begin_turn(
            session.session_id,
            self.principal,
            "boot-1",
            10,
            message_id="user-1",
        )
        self.assertEqual(turn_id, "turn-1")
        self.assertEqual(
            self._query(
                "SELECT seq, state, boot_id FROM turns WHERE turn_id = 'turn-1'"
            ),
            [(1, "open", "boot-1")],
        )
        with self.assertRaises(StorageError) as boot_ctx:
            storage.begin_turn(
                session.session_id,
                self.principal,
                "not-a-boot",
                10,
                message_id="user-1",
            )
        self.assertEqual(str(boot_ctx.exception), "invalid_turn")
        self.assertEqual(
            self._query("SELECT turn_id FROM messages WHERE message_id = 'user-1'"),
            [("turn-1",)],
        )

        self.assertEqual(
            storage.accept_message(
                IncomingMessage("user-2", session.key, "user", "two"),
                self.principal,
            ),
            (True, 2),
        )
        with self.assertRaises(StorageError) as active_ctx:
            storage.begin_turn(
                session.session_id,
                self.principal,
                None,
                11,
                message_id="user-2",
            )
        self.assertEqual(str(active_ctx.exception), "turn_active")
        self.assertEqual(calls, ["sess", "turn"])
        self.assertEqual(
            self._query("SELECT turn_id FROM messages WHERE message_id = 'user-2'"),
            [(None,)],
        )

        storage.finish_turn(turn_id, self.principal, "completed", 20)
        with self.assertRaises(StorageError) as cas_ctx:
            storage.finish_turn(turn_id, self.principal, "completed", 21)
        self.assertEqual(str(cas_ctx.exception), "turn_state_conflict")
        with self.assertRaises(StorageError) as state_ctx:
            storage.finish_turn(turn_id, self.principal, "open", 21)
        self.assertEqual(str(state_ctx.exception), "invalid_turn_state")
        with self.assertRaises(StorageError) as unknown_ctx:
            storage.finish_turn("turn-missing", self.principal, "completed", 21)
        self.assertEqual(str(unknown_ctx.exception), "invalid_turn")

        second_turn = storage.begin_turn(
            session.session_id, self.principal, None, 22, message_id="user-2"
        )
        self.assertEqual(second_turn, "turn-2")
        self.assertEqual(
            self._query("SELECT seq FROM turns WHERE turn_id = 'turn-2'"),
            [(2,)],
        )
        storage.finish_turn(second_turn, self.principal, "aborted", 23)
        with self.assertRaises(StorageError) as bound_ctx:
            storage.begin_turn(
                session.session_id,
                self.principal,
                None,
                24,
                message_id="user-1",
            )
        self.assertEqual(str(bound_ctx.exception), "invalid_message")

    def test_turn_seq_per_session_and_user_binding(self) -> None:
        storage = self._open(id_factory=_sequential_id_factory())
        first = storage.ensure_session(
            SessionKey("first", "cli", "turn", ""), self.principal
        )
        second = storage.ensure_session(
            SessionKey("second", "cli", "turn", ""), self.principal
        )
        for message_id, session in (
            ("a1", first),
            ("b1", second),
            ("a2", first),
        ):
            storage.accept_message(
                IncomingMessage(message_id, session.key, "user", message_id),
                self.principal,
            )
        with self.assertRaises(StorageError) as wrong_ctx:
            storage.begin_turn(
                first.session_id, self.principal, None, 10, message_id="b1"
            )
        self.assertEqual(str(wrong_ctx.exception), "invalid_message")
        with self.assertRaises(StorageError) as missing_ctx:
            storage.begin_turn(
                first.session_id, self.principal, None, 10, message_id="missing"
            )
        self.assertEqual(str(missing_ctx.exception), "invalid_message")

        first_turn = storage.begin_turn(
            first.session_id, self.principal, None, 10, message_id="a1"
        )
        storage.finish_turn(first_turn, self.principal, "completed", 11)
        second_turn = storage.begin_turn(
            second.session_id, self.principal, None, 12, message_id="b1"
        )
        self.assertEqual(
            self._query("SELECT turn_id, seq FROM turns ORDER BY turn_id"),
            [(first_turn, 1), (second_turn, 1)],
        )

        self._execute(
            "INSERT INTO messages "
            "(message_id, account, channel, conversation, topic, sender, content, "
            "created_at, session_id, seq, role, provenance) VALUES "
            "('assistant-raw', 'first', 'cli', 'turn', '', 'assistant', 'raw', "
            "1, ?, 4, 'assistant', 'agent')",
            (first.session_id,),
        )
        self._execute(
            "UPDATE gateway_state SET value = '5' WHERE key = 'next_message_seq'"
        )
        with self.assertRaises(StorageError) as role_ctx:
            storage.begin_turn(
                first.session_id,
                self.principal,
                None,
                13,
                message_id="assistant-raw",
            )
        self.assertEqual(str(role_ctx.exception), "invalid_message")
        third_turn = storage.begin_turn(
            first.session_id, self.principal, None, 14, message_id="a2"
        )
        self.assertEqual(
            self._query("SELECT seq FROM turns WHERE turn_id = ?", (third_turn,)),
            [(2,)],
        )

    def test_turn_scope_and_unknown_session_denied_without_writes(self) -> None:
        storage = self._open(id_factory=_sequential_id_factory())
        own = storage.ensure_session(
            SessionKey("own", "cli", "turn", ""), self.principal
        )
        turn_id = self._open_turn(storage, own, self.principal, "user-1")
        other = self._create_owner(storage, "owner-b")
        foreign = storage.ensure_session(
            SessionKey("foreign", "cli", "turn", ""), other
        )
        own_other = storage.ensure_session(
            SessionKey("own-other", "cli", "turn", ""), self.principal
        )
        assistant = IncomingMessage(
            "assistant-1",
            own.key,
            "assistant",
            "answer",
            role="assistant",
            provenance="agent",
            turn_id=turn_id,
        )
        with self.assertRaises(IdentityError) as begin_ctx:
            storage.begin_turn(own.session_id, other, None, 11, message_id="user-1")
        self.assertEqual(str(begin_ctx.exception), "scope_denied")
        with self.assertRaises(IdentityError) as finish_ctx:
            storage.finish_turn(turn_id, other, "completed", 12)
        self.assertEqual(str(finish_ctx.exception), "scope_denied")
        with self.assertRaises(IdentityError) as record_ctx:
            storage.record_turn(
                turn_id,
                own.session_id,
                (assistant,),
                other,
                state="completed",
                ended_at=12,
            )
        self.assertEqual(str(record_ctx.exception), "scope_denied")
        with self.assertRaises(StorageError) as missing_ctx:
            storage.record_turn(
                turn_id,
                "sess-missing",
                (assistant,),
                self.principal,
                state="completed",
                ended_at=12,
            )
        self.assertEqual(str(missing_ctx.exception), "invalid_session")
        with self.assertRaises(IdentityError) as foreign_ctx:
            storage.record_turn(
                turn_id,
                foreign.session_id,
                (assistant,),
                self.principal,
                state="completed",
                ended_at=12,
            )
        self.assertEqual(str(foreign_ctx.exception), "scope_denied")
        with self.assertRaises(StorageError) as mismatch_ctx:
            storage.record_turn(
                turn_id,
                own_other.session_id,
                (assistant,),
                self.principal,
                state="completed",
                ended_at=12,
            )
        self.assertEqual(str(mismatch_ctx.exception), "invalid_turn")
        self.assertEqual(self._query("SELECT COUNT(*) FROM messages"), [(1,)])
        self.assertEqual(self._query("SELECT state FROM turns"), [("open",)])
        self.assertEqual(
            self._query(
                "SELECT value FROM gateway_state WHERE key = 'next_message_seq'"
            ),
            [("2",)],
        )

    def test_record_turn_nonterminal_requires_injected_timestamp(self) -> None:
        storage = self._open(id_factory=_sequential_id_factory())
        session = storage.ensure_session(
            SessionKey("nonterminal", "cli", "turn", ""), self.principal
        )
        turn_id = self._open_turn(storage, session, self.principal, "user-1")
        message = IncomingMessage(
            "assistant-1",
            session.key,
            "assistant",
            "partial",
            role="assistant",
            provenance="agent",
            turn_id=turn_id,
        )
        with self.assertRaises(StorageError) as missing_time_ctx:
            storage.record_turn(turn_id, session.session_id, (message,), self.principal)
        self.assertEqual(str(missing_time_ctx.exception), "invalid_turn_state")
        self.assertEqual(self._query("SELECT COUNT(*) FROM messages"), [(1,)])

        storage.record_turn(
            turn_id,
            session.session_id,
            (message,),
            self.principal,
            created_at=7,
        )
        self.assertEqual(
            self._query(
                "SELECT seq, created_at FROM messages WHERE message_id = 'assistant-1'"
            ),
            [(2, 7)],
        )
        self.assertEqual(
            self._query("SELECT state FROM turns WHERE turn_id = ?", (turn_id,)),
            [("open",)],
        )
        self.assertEqual(storage.stats(self.principal)["next_message_seq"], 3)
        storage.finish_turn(turn_id, self.principal, "completed", 8)

    def test_record_turn_atomic_rollback(self) -> None:
        storage = self._open(id_factory=_sequential_id_factory())
        session = storage.ensure_session(
            SessionKey("record", "cli", "turn", ""), self.principal
        )
        first_turn = self._open_turn(storage, session, self.principal, "user-1")
        first_messages = (
            IncomingMessage(
                "assistant-1",
                session.key,
                "assistant",
                "working",
                role="assistant",
                provenance="agent",
                turn_id=first_turn,
            ),
            IncomingMessage(
                "tool-1",
                session.key,
                "echo",
                "result",
                role="tool",
                provenance="agent",
                turn_id=first_turn,
            ),
        )
        with self.assertRaises(StorageError) as shape_ctx:
            storage.record_turn(
                first_turn,
                session.session_id,
                list(first_messages),
                self.principal,
            )
        self.assertEqual(str(shape_ctx.exception), "invalid_message")
        with self.assertRaises(StorageError) as repeated_ctx:
            storage.record_turn(
                first_turn,
                session.session_id,
                (first_messages[0], first_messages[0]),
                self.principal,
                created_at=20,
            )
        self.assertEqual(str(repeated_ctx.exception), "duplicate_message")
        with self.assertRaises(StorageError) as queue_ctx:
            storage.record_turn(
                first_turn,
                session.session_id,
                first_messages,
                self.principal,
                state="completed",
                ended_at=20,
                queue_id="queue-1",
            )
        self.assertEqual(str(queue_ctx.exception), "invalid_queue")
        storage.record_turn(
            first_turn,
            session.session_id,
            first_messages,
            self.principal,
            state="completed",
            ended_at=20,
        )
        self.assertEqual(
            self._query(
                "SELECT message_id, seq, role, turn_id FROM messages ORDER BY seq"
            ),
            [
                ("user-1", 1, "user", first_turn),
                ("assistant-1", 2, "assistant", first_turn),
                ("tool-1", 3, "tool", first_turn),
            ],
        )
        loaded = storage.get_message("assistant-1", self.principal)
        self.assertIsNotNone(loaded)
        assert loaded is not None
        self.assertEqual(loaded.role, "assistant")
        self.assertEqual(loaded.provenance, "agent")
        self.assertEqual(loaded.turn_id, first_turn)
        stats = storage.stats(self.principal)
        self.assertEqual(stats["messages"], 3)
        self.assertEqual(stats["turns"], 1)
        self.assertEqual(stats["next_message_seq"], 4)
        self.assertEqual(stats["max_message_seq"], 3)
        with self.assertRaises(StorageError) as repeat_ctx:
            storage.record_turn(
                first_turn,
                session.session_id,
                first_messages,
                self.principal,
                state="completed",
                ended_at=21,
            )
        self.assertEqual(str(repeat_ctx.exception), "turn_state_conflict")

        second_turn = self._open_turn(storage, session, self.principal, "user-2")
        second_messages = (
            IncomingMessage(
                "assistant-2",
                session.key,
                "assistant",
                "working",
                role="assistant",
                provenance="agent",
                turn_id=second_turn,
            ),
            IncomingMessage(
                "tool-2",
                session.key,
                "echo",
                "result",
                role="tool",
                provenance="agent",
                turn_id=second_turn,
            ),
        )
        conn = sqlite3.connect(str(self.db_path))
        try:
            conn.executescript(
                "CREATE TRIGGER fail_tool BEFORE INSERT ON messages "
                "WHEN NEW.message_id = 'tool-2' BEGIN "
                "SELECT RAISE(ABORT, 'blocked'); END;"
            )
            conn.commit()
        finally:
            conn.close()
        with self.assertRaises(StorageError) as insert_ctx:
            storage.record_turn(
                second_turn,
                session.session_id,
                second_messages,
                self.principal,
                state="completed",
                ended_at=30,
            )
        self.assertEqual(str(insert_ctx.exception), "invalid_message")
        self.assertEqual(
            self._query(
                "SELECT COUNT(*) FROM messages WHERE message_id IN "
                "('assistant-2', 'tool-2')"
            ),
            [(0,)],
        )
        self.assertEqual(
            self._query("SELECT state FROM turns WHERE turn_id = ?", (second_turn,)),
            [("open",)],
        )
        self.assertEqual(
            self._query(
                "SELECT value FROM gateway_state WHERE key = 'next_message_seq'"
            ),
            [("5",)],
        )
        self._execute("DROP TRIGGER fail_tool")

        conn = sqlite3.connect(str(self.db_path))
        try:
            conn.executescript(
                "CREATE TRIGGER fail_completion BEFORE UPDATE ON turns "
                "WHEN NEW.turn_id = 'turn-2' BEGIN "
                "SELECT RAISE(ABORT, 'blocked'); END;"
            )
            conn.commit()
        finally:
            conn.close()
        with self.assertRaises(StorageError) as completion_ctx:
            storage.record_turn(
                second_turn,
                session.session_id,
                second_messages,
                self.principal,
                state="completed",
                ended_at=30,
            )
        self.assertEqual(str(completion_ctx.exception), "transaction_failed")
        self.assertEqual(
            self._query(
                "SELECT COUNT(*) FROM messages WHERE message_id IN "
                "('assistant-2', 'tool-2')"
            ),
            [(0,)],
        )
        self.assertEqual(
            self._query(
                "SELECT value FROM gateway_state WHERE key = 'next_message_seq'"
            ),
            [("5",)],
        )
        self._execute("DROP TRIGGER fail_completion")
        storage.record_turn(
            second_turn,
            session.session_id,
            second_messages,
            self.principal,
            state="completed",
            ended_at=30,
        )
        self.assertEqual(
            self._query(
                "SELECT message_id, seq FROM messages "
                "WHERE message_id IN ('assistant-2', 'tool-2') ORDER BY seq"
            ),
            [("assistant-2", 5), ("tool-2", 6)],
        )

    def test_claim_legacy_sessions_null_only_idempotent_and_role_checked(self) -> None:
        self._create_ap22_null()
        storage = Storage(self.db_path, id_factory=_sequential_id_factory())
        storage.open()
        self.addCleanup(storage.close)
        registry = PrincipalRegistry(storage)
        owner = registry.get("owner-a")
        for role in ("agent", "admin"):
            principal = PrincipalRef(
                principal_id=f"{role}-1",
                subject=f"{role}-1",
                role=role,
                channel="cli",
                owner_scope=owner.owner_scope,
            )
            storage.insert_principal(principal, created_at=1)
            with self.subTest(role=role):
                with self.assertRaises(IdentityError) as ctx:
                    storage.claim_legacy_sessions(principal, claimed_at=50)
                self.assertEqual(str(ctx.exception), "scope_denied")
        self.assertEqual(
            self._query("SELECT COUNT(*) FROM sessions WHERE owner_principal IS NULL"),
            [(1,)],
        )

        revoked_owner = self._create_owner(storage, "owner-b")
        registry.revoke(revoked_owner.principal_id, revoked_at=2)
        self._execute(
            "INSERT INTO sessions "
            "(session_id, account, channel, conversation, topic, created_at, "
            "session_type, provenance, owner_principal, updated_at) VALUES "
            "('sess-revoked', 'account-c', 'cli', 'three', '', 3, "
            "'primary', 'system', ?, 5)",
            (revoked_owner.principal_id,),
        )
        self.assertEqual(storage.claim_legacy_sessions(owner, claimed_at=99), 1)
        self.assertEqual(storage.claim_legacy_sessions(owner, claimed_at=100), 0)
        self.assertEqual(
            self._query(
                "SELECT account, session_id, owner_principal, provenance, updated_at "
                "FROM sessions ORDER BY rowid"
            ),
            [
                ("account-a", "sess-1", "owner-a", "agent", 1),
                ("account-b", "sess-2", "owner-a", "untrusted", 99),
                (
                    "account-c",
                    "sess-revoked",
                    revoked_owner.principal_id,
                    "system",
                    5,
                ),
            ],
        )
        self.assertEqual(
            self._query("SELECT session_id FROM messages WHERE message_id = 'orphan'"),
            [(None,)],
        )
        self.assertIsNotNone(storage.get_message("m3", owner))
        registry.revoke(owner.principal_id, revoked_at=101)
        with self.assertRaises(IdentityError) as revoked_ctx:
            storage.claim_legacy_sessions(owner, claimed_at=102)
        self.assertEqual(str(revoked_ctx.exception), "principal_revoked")

    def test_boot_register_finish_last_and_validation(self) -> None:
        storage = self._open()
        self.assertFalse(storage.recovery_pending())
        storage.register_boot("boot-1", 123, 10)
        record = storage.last_boot()
        assert record is not None
        self.assertEqual(
            (record.boot_id, record.pid, record.started_at, record.ended_at),
            ("boot-1", 123, 10, None),
        )
        self.assertFalse(record.clean_shutdown)
        with self.assertRaises(StorageError) as duplicate_ctx:
            storage.register_boot("boot-1", 123, 11)
        self.assertEqual(str(duplicate_ctx.exception), "recovery_required")
        with self.assertRaises(StorageError) as invalid_ctx:
            storage.register_boot("invalid", 123, 11)
        self.assertEqual(str(invalid_ctx.exception), "recovery_required")

        storage.finish_boot("boot-1", 20, clean_shutdown=True)
        finished = storage.last_boot()
        assert finished is not None
        self.assertEqual(finished.ended_at, 20)
        self.assertTrue(finished.clean_shutdown)
        with self.assertRaises(StorageError) as repeat_ctx:
            storage.finish_boot("boot-1", 21, clean_shutdown=True)
        self.assertEqual(str(repeat_ctx.exception), "recovery_required")

    def test_recovery_transitions_are_atomic_and_idempotent(self) -> None:
        storage = self._open(id_factory=_sequential_id_factory())
        session = storage.ensure_session(
            SessionKey("recovery", "cli", "session", ""), self.principal
        )
        storage.register_boot("boot-dead", 123, 1)
        for message_id in ("user-1", "user-2", "user-3", "user-4"):
            storage.accept_message(
                IncomingMessage(message_id, session.key, "user", message_id),
                self.principal,
                created_at=1,
            )
        turn_id = storage.begin_turn(
            session.session_id,
            self.principal,
            "boot-dead",
            2,
            message_id="user-1",
        )
        storage.register_boot("boot-current", 456, 3)

        def insert_queue(
            queue_id: str,
            message_id: str,
            dispatch: int,
            state: str,
            started_at: int | None,
            boot_id: str | None,
        ) -> None:
            self._execute(
                "INSERT INTO queue_items "
                "(queue_id, dispatch_started, session_id, message_id, lane, "
                "state, enqueued_at, started_at, finished_at, boot_id, error_code) "
                "VALUES (?, ?, ?, ?, 'normal', ?, 1, ?, NULL, ?, NULL)",
                (
                    queue_id,
                    dispatch,
                    session.session_id,
                    message_id,
                    state,
                    started_at,
                    boot_id,
                ),
            )

        insert_queue("q-requeue", "user-2", 0, "running", None, "boot-dead")
        insert_queue("q-unknown", "user-3", 1, "running", 5, "boot-dead")
        insert_queue("q-normal", "user-4", 0, "queued", None, None)

        report = storage.recover_incomplete("boot-current", 99, lock_held=lambda: True)
        self.assertEqual(
            (
                report.recovered_boots,
                report.requeued,
                report.outcome_unknown,
                report.boot_lost,
                report.pending,
            ),
            (1, 1, 1, 1, 0),
        )
        self.assertEqual(
            self._query(
                "SELECT queue_id, state, dispatch_started, started_at, "
                "finished_at, boot_id, error_code FROM queue_items ORDER BY queue_id"
            ),
            [
                ("q-normal", "queued", 0, None, None, None, None),
                ("q-requeue", "queued", 0, None, None, None, None),
                (
                    "q-unknown",
                    "failed",
                    1,
                    5,
                    99,
                    "boot-dead",
                    "outcome_unknown",
                ),
            ],
        )
        self.assertEqual(
            self._query(
                "SELECT state, ended_at, error_code FROM turns WHERE turn_id = ?",
                (turn_id,),
            ),
            [("failed", 99, "boot_lost")],
        )
        dead = self._query(
            "SELECT ended_at, clean_shutdown FROM gateway_boots "
            "WHERE boot_id = 'boot-dead'"
        )
        self.assertEqual(dead, [(None, 0)])
        self.assertFalse(storage.recovery_pending())

        repeated = storage.recover_incomplete(
            "boot-current", 100, lock_held=lambda: True
        )
        self.assertEqual(
            (repeated.requeued, repeated.outcome_unknown, repeated.boot_lost),
            (0, 0, 0),
        )
        self.assertEqual(repeated.pending, 0)
        self.assertEqual(
            self._query(
                "SELECT finished_at FROM queue_items WHERE queue_id = 'q-unknown'"
            ),
            [(99,)],
        )

    def test_recovery_unclear_owner_blocks_without_adoption(self) -> None:
        storage = self._open(id_factory=_sequential_id_factory())
        storage.register_boot("boot-current", 456, 3)
        session = storage.ensure_session(
            SessionKey("unclear", "cli", "session", ""), self.principal
        )
        storage.accept_message(
            IncomingMessage("user-1", session.key, "user", "one"),
            self.principal,
            created_at=1,
        )
        turn_id = storage.begin_turn(
            session.session_id,
            self.principal,
            None,
            2,
            message_id="user-1",
        )

        report = storage.recover_incomplete("boot-current", 99, lock_held=lambda: True)
        self.assertEqual(report.pending, 1)
        self.assertTrue(storage.recovery_pending())
        self.assertEqual(
            self._query(
                "SELECT state, boot_id FROM turns WHERE turn_id = ?", (turn_id,)
            ),
            [("open", None)],
        )

        storage.finish_turn(turn_id, self.principal, "completed", 100)
        resolved = storage.recover_incomplete(
            "boot-current", 101, lock_held=lambda: True
        )
        self.assertEqual(resolved.pending, 0)
        self.assertFalse(storage.recovery_pending())

    def test_recovery_lock_and_marker_guards_roll_back(self) -> None:
        storage = self._open(id_factory=_sequential_id_factory())
        session = storage.ensure_session(
            SessionKey("guard", "cli", "session", ""), self.principal
        )
        storage.accept_message(
            IncomingMessage("user-1", session.key, "user", "one"),
            self.principal,
            created_at=1,
        )
        storage.register_boot("boot-dead", 123, 1)
        storage.register_boot("boot-current", 456, 2)
        self._execute(
            "INSERT INTO queue_items "
            "(queue_id, dispatch_started, session_id, message_id, lane, state, "
            "enqueued_at, started_at, finished_at, boot_id, error_code) "
            "VALUES ('q-1', 0, ?, 'user-1', 'normal', 'running', 1, "
            "NULL, NULL, 'boot-dead', NULL)",
            (session.session_id,),
        )

        with self.assertRaises(StorageError) as lock_ctx:
            storage.recover_incomplete("boot-current", 99, lock_held=lambda: False)
        self.assertEqual(str(lock_ctx.exception), "recovery_required")
        self.assertEqual(
            self._query(
                "SELECT state, boot_id FROM queue_items WHERE queue_id = 'q-1'"
            ),
            [("running", "boot-dead")],
        )
        self.assertFalse(storage.recovery_pending())

        lock_checks = iter((True, False))
        with self.assertRaises(StorageError) as commit_ctx:
            storage.recover_incomplete(
                "boot-current", 100, lock_held=lambda: next(lock_checks)
            )
        self.assertEqual(str(commit_ctx.exception), "recovery_required")
        self.assertEqual(
            self._query(
                "SELECT state, boot_id FROM queue_items WHERE queue_id = 'q-1'"
            ),
            [("running", "boot-dead")],
        )
        self.assertFalse(storage.recovery_pending())

        self._execute(
            "UPDATE gateway_state SET value = 'invalid' WHERE key = 'recovery_pending'"
        )
        with self.assertRaises(StorageError) as marker_ctx:
            storage.recover_incomplete("boot-current", 100, lock_held=lambda: True)
        self.assertEqual(str(marker_ctx.exception), "recovery_required")
        self.assertEqual(
            self._query(
                "SELECT state, boot_id FROM queue_items WHERE queue_id = 'q-1'"
            ),
            [("running", "boot-dead")],
        )

    def test_recovery_preserves_contradictory_dispatch_metadata(self) -> None:
        storage = self._open(id_factory=_sequential_id_factory())
        session = storage.ensure_session(
            SessionKey("contradictory", "cli", "session", ""), self.principal
        )
        storage.accept_message(
            IncomingMessage("user-1", session.key, "user", "one"),
            self.principal,
            created_at=1,
        )
        storage.register_boot("boot-dead", 123, 1)
        turn_id = storage.begin_turn(
            session.session_id,
            self.principal,
            "boot-dead",
            2,
            message_id="user-1",
        )
        storage.register_boot("boot-current", 456, 3)
        self._execute(
            "INSERT INTO queue_items "
            "(queue_id, dispatch_started, session_id, message_id, lane, state, "
            "enqueued_at, started_at, finished_at, boot_id, error_code) "
            "VALUES ('q-bad', 1, ?, 'user-1', 'normal', 'running', 1, "
            "NULL, NULL, 'boot-dead', NULL)",
            (session.session_id,),
        )
        self._execute(
            "UPDATE turns SET ended_at = 7, error_code = 'existing' WHERE turn_id = ?",
            (turn_id,),
        )

        report = storage.recover_incomplete("boot-current", 99, lock_held=lambda: True)
        self.assertEqual(report.outcome_unknown, 0)
        self.assertEqual(report.boot_lost, 0)
        self.assertEqual(report.pending, 2)
        self.assertTrue(storage.recovery_pending())
        self.assertEqual(
            self._query(
                "SELECT state, started_at, finished_at, error_code "
                "FROM queue_items WHERE queue_id = 'q-bad'"
            ),
            [("running", None, None, None)],
        )
        self.assertEqual(
            self._query(
                "SELECT state, ended_at, error_code FROM turns WHERE turn_id = ?",
                (turn_id,),
            ),
            [("open", 7, "existing")],
        )

    def test_claim_legacy_sessions_lock_guard_rolls_back(self) -> None:
        self._create_ap22_null()
        storage = Storage(self.db_path)
        storage.open()
        self.addCleanup(storage.close)
        owner = PrincipalRegistry(storage).get("owner-a")
        with self.assertRaises(StorageError) as lock_ctx:
            storage.claim_legacy_sessions(owner, claimed_at=50, lock_held=lambda: False)
        self.assertEqual(str(lock_ctx.exception), "already_running")
        self.assertEqual(
            self._query("SELECT COUNT(*) FROM sessions WHERE owner_principal IS NULL"),
            [(1,)],
        )
        lock_checks = iter((True, False))
        with self.assertRaises(StorageError) as commit_ctx:
            storage.claim_legacy_sessions(
                owner, claimed_at=51, lock_held=lambda: next(lock_checks)
            )
        self.assertEqual(str(commit_ctx.exception), "already_running")
        self.assertEqual(
            self._query("SELECT COUNT(*) FROM sessions WHERE owner_principal IS NULL"),
            [(1,)],
        )
        self.assertEqual(
            storage.claim_legacy_sessions(owner, claimed_at=52, lock_held=lambda: True),
            1,
        )

    def test_open_readonly_is_query_only_and_revalidates(self) -> None:
        storage = self._open()
        storage.close()
        copy_root = self.root / "readonly-copy"
        copy_root.mkdir(mode=0o700)
        copy_path = copy_root / self.db_path.name
        copy_path.write_bytes(self.db_path.read_bytes())
        copy_path.chmod(0o600)
        original_bytes = self.db_path.read_bytes()
        readonly = Storage(copy_path)
        readonly.open_readonly()
        self.addCleanup(readonly.close)
        self.assertEqual(readonly.schema_version(), SCHEMA_VERSION)
        self.assertEqual(readonly.diagnostic_transition_status(), "complete")
        with self.assertRaises(sqlite3.Error) as caught:
            readonly._require_conn().execute("CREATE TABLE forbidden (id INTEGER)")
        self.assertIn("readonly", str(caught.exception).lower())
        readonly.revalidate_readonly()
        self.assertEqual(self.db_path.read_bytes(), original_bytes)

    def test_readonly_revalidation_detects_inode_replacement(self) -> None:
        storage = self._open()
        storage.close()
        copy_root = self.root / "readonly-swap"
        copy_root.mkdir(mode=0o700)
        copy_path = copy_root / self.db_path.name
        copy_path.write_bytes(self.db_path.read_bytes())
        copy_path.chmod(0o600)
        alternate = self.root / "alternate.sqlite"
        alternate_storage = Storage(alternate)
        alternate_storage.open()
        alternate_storage.close()
        readonly = Storage(copy_path)
        readonly.open_readonly()
        self.addCleanup(readonly.close)
        os.replace(alternate, copy_path)
        with self.assertRaises(StorageError) as caught:
            readonly.revalidate_readonly()
        self.assertEqual(str(caught.exception), "snapshot_changed")


if __name__ == "__main__":
    unittest.main()
