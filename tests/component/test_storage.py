"""Component tests for the serial SQLite storage worker.

Runs against real SQLite databases (never a mock database) per AGENTS.md rule 12.
"""

from __future__ import annotations

import hashlib
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from bloodclaw.storage.migrations import MIGRATIONS, MigrationError, apply_migrations
from bloodclaw.storage.worker import (
    SCHEMA_VERSION,
    IncomingMessage,
    SessionKey,
    Storage,
    StorageError,
)


class _MigrationInterruptError(Exception):
    """Injected progress-handler interruption."""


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
        self.root = Path(self._tmp.name)
        self.db_path = self.root / "test.sqlite"

    def _open(self) -> Storage:
        storage = Storage(self.db_path)
        storage.open()
        self.addCleanup(storage.close)
        return storage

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
        self.assertEqual(
            {message.message_id for message in storage.search_messages("programming")},
            {"m1", "m3"},
        )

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
                storage.get_message("orphan")
            self.assertEqual(str(ctx.exception), "invalid_session")
            with self.assertRaises(StorageError) as search_ctx:
                storage.search_messages("orphan")
            self.assertEqual(str(search_ctx.exception), "invalid_session")
            self.assertEqual(
                {
                    message.message_id
                    for message in storage.search_messages("programming")
                },
                {"m1", "m3"},
            )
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
        storage.set_paused(True)
        self.assertTrue(storage.is_paused())
        storage.close()

        storage2 = Storage(self.db_path)
        storage2.open()
        self.addCleanup(storage2.close)
        self.assertTrue(storage2.is_paused())

    def test_resume_clears_pause(self) -> None:
        storage = self._open()
        storage.set_paused(True)
        storage.set_paused(False)
        self.assertFalse(storage.is_paused())

    def test_session_separation(self) -> None:
        storage = self._open()
        s1 = SessionKey(account="a1", channel="telegram", conversation="c1")
        s2 = SessionKey(account="a1", channel="telegram", conversation="c2")
        s3 = SessionKey(account="a2", channel="telegram", conversation="c1")
        s4 = SessionKey(account="a1", channel="telegram", conversation="c1", topic="t1")
        for s in (s1, s2, s3, s4):
            storage.ensure_session(s)
        sessions = storage.list_sessions()
        self.assertEqual(len(sessions), 4)

    def test_message_deduplication(self) -> None:
        """A duplicate message_id is accepted exactly once."""
        storage = self._open()
        session = SessionKey(account="a1", channel="cli", conversation="c1")
        msg = IncomingMessage(
            message_id="msg-001",
            session=session,
            sender="user",
            content="Hello",
        )
        self.assertTrue(storage.accept_message(msg))
        self.assertFalse(storage.accept_message(msg))
        self.assertFalse(storage.accept_message(msg))

    def test_duplicate_produces_exactly_one_record(self) -> None:
        storage = self._open()
        session = SessionKey(account="a1", channel="cli", conversation="c1")
        for i in range(5):
            msg = IncomingMessage(
                message_id="msg-dup",
                session=session,
                sender="user",
                content=f"Attempt {i}",
            )
            storage.accept_message(msg)
        stats = storage.stats()
        self.assertEqual(stats["messages"], 1)

    def test_get_message_roundtrip(self) -> None:
        storage = self._open()
        session = SessionKey(account="a1", channel="cli", conversation="c1", topic="t1")
        msg = IncomingMessage(
            message_id="msg-042",
            session=session,
            sender="user",
            content="Test content",
        )
        storage.accept_message(msg)
        loaded = storage.get_message("msg-042")
        assert loaded is not None
        self.assertEqual(loaded.message_id, "msg-042")
        self.assertEqual(loaded.session.account, "a1")
        self.assertEqual(loaded.session.topic, "t1")
        self.assertEqual(loaded.content, "Test content")

    def test_get_nonexistent_message(self) -> None:
        storage = self._open()
        self.assertIsNone(storage.get_message("nonexistent"))

    def test_fts5_search(self) -> None:
        storage = self._open()
        session = SessionKey(account="a1", channel="cli", conversation="c1")
        storage.accept_message(
            IncomingMessage("m1", session, "user", "Python is a programming language")
        )
        storage.accept_message(
            IncomingMessage("m2", session, "user", "Java is another language")
        )
        storage.accept_message(IncomingMessage("m3", session, "user", "Cooking is fun"))
        results = storage.search_messages("programming")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].message_id, "m1")

    def test_stats_reflect_state(self) -> None:
        storage = self._open()
        session = SessionKey(account="a1", channel="cli", conversation="c1")
        storage.ensure_session(session)
        storage.accept_message(IncomingMessage("m1", session, "user", "Hello"))
        stats = storage.stats()
        self.assertEqual(stats["schema_version"], SCHEMA_VERSION)
        self.assertFalse(stats["paused"])
        self.assertEqual(stats["messages"], 1)
        self.assertEqual(stats["sessions"], 1)


if __name__ == "__main__":
    unittest.main()
