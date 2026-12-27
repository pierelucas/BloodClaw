"""Component tests for the serial SQLite storage worker.

Runs against a real SQLite database (never a mock) per AGENTS.md rule 12.
"""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from bloodclaw.storage.worker import (
    SCHEMA_VERSION,
    IncomingMessage,
    SessionKey,
    Storage,
    StorageError,
)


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
            content="Hallo",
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
                content=f"Versuch {i}",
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
            content="Testinhalt",
        )
        storage.accept_message(msg)
        loaded = storage.get_message("msg-042")
        assert loaded is not None
        self.assertEqual(loaded.message_id, "msg-042")
        self.assertEqual(loaded.session.account, "a1")
        self.assertEqual(loaded.session.topic, "t1")
        self.assertEqual(loaded.content, "Testinhalt")

    def test_get_nonexistent_message(self) -> None:
        storage = self._open()
        self.assertIsNone(storage.get_message("nonexistent"))

    def test_fts5_search(self) -> None:
        storage = self._open()
        session = SessionKey(account="a1", channel="cli", conversation="c1")
        storage.accept_message(
            IncomingMessage("m1", session, "user", "Python ist eine Programmiersprache")
        )
        storage.accept_message(
            IncomingMessage("m2", session, "user", "Rust ist eine andere Sprache")
        )
        storage.accept_message(
            IncomingMessage("m3", session, "user", "Kochen macht Spaß")
        )
        results = storage.search_messages("Programmiersprache")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].message_id, "m1")

    def test_stats_reflect_state(self) -> None:
        storage = self._open()
        session = SessionKey(account="a1", channel="cli", conversation="c1")
        storage.ensure_session(session)
        storage.accept_message(IncomingMessage("m1", session, "user", "Hallo"))
        stats = storage.stats()
        self.assertEqual(stats["schema_version"], SCHEMA_VERSION)
        self.assertFalse(stats["paused"])
        self.assertEqual(stats["messages"], 1)
        self.assertEqual(stats["sessions"], 1)


if __name__ == "__main__":
    unittest.main()
