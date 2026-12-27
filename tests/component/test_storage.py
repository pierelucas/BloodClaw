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

from bloodclaw.gateway.identity import PrincipalRegistry
from bloodclaw.storage.migrations import MIGRATIONS, MigrationError, apply_migrations
from bloodclaw.storage.worker import (
    SCHEMA_VERSION,
    IdentityError,
    IncomingMessage,
    PrincipalRef,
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
        self.principal: PrincipalRef

    def _open(self) -> Storage:
        storage = Storage(self.db_path)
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
        self.assertTrue(storage.accept_message(msg, self.principal))
        self.assertFalse(storage.accept_message(msg, self.principal))
        self.assertFalse(storage.accept_message(msg, self.principal))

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
            storage.accept_message(msg, self.principal)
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
        storage.accept_message(msg, self.principal)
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
        storage.accept_message(
            IncomingMessage("m1", session, "user", "Python is a programming language"),
            self.principal,
        )
        storage.accept_message(
            IncomingMessage("m2", session, "user", "Java is another language"),
            self.principal,
        )
        storage.accept_message(
            IncomingMessage("m3", session, "user", "Cooking is fun"), self.principal
        )
        results = storage.search_messages("programming", self.principal)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].message_id, "m1")

    def test_stats_reflect_state(self) -> None:
        storage = self._open()
        session = SessionKey(account="a1", channel="cli", conversation="c1")
        storage.ensure_session(session, self.principal)
        storage.accept_message(
            IncomingMessage("m1", session, "user", "Hello"), self.principal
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
        storage.accept_message(
            IncomingMessage("m1", session, "user", "Hello"), self.principal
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
            storage.accept_message(
                IncomingMessage("foreign-write", session, "user", "Denied"), other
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
                lambda: storage.accept_message(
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
            storage.accept_message(message, self.principal)
        self.assertEqual(str(missing_ctx.exception), "invalid_session")

        conn = sqlite3.connect(str(self.db_path))
        try:
            conn.execute(
                "INSERT INTO sessions "
                "(account, channel, conversation, topic, created_at) "
                "VALUES ('missing', 'cli', 'none', '', 1)"
            )
            conn.commit()
        finally:
            conn.close()
        with self.assertRaises(IdentityError) as unowned_ctx:
            storage.accept_message(message, self.principal)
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
            storage.accept_message(
                IncomingMessage("orphan", valid, "user", "replacement"), self.principal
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
        storage.accept_message(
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
            storage.accept_message(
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
            storage.accept_message(
                IncomingMessage("shared-id", own_session, "user", "original"),
                self.principal,
            )
        )
        with self.assertRaises(IdentityError) as ctx:
            storage.accept_message(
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
            storage.accept_message(
                IncomingMessage("forged-write", session, "user", "Denied"), forged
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
            storage.accept_message(
                IncomingMessage(message_id, session, "user", "Hello"), self.principal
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


if __name__ == "__main__":
    unittest.main()
