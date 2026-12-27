"""Serial SQLite storage worker with FTS5, versioned migrations, and sessions.

All database access goes through a single worker connection. Transactions
are short. Sessions are separated by account, channel, conversation, and
topic. Incoming messages are deduplicated before dispatch. A global pause
is persisted and survives restarts.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from enum import IntEnum
from pathlib import Path
from typing import Any

from bloodclaw.storage.migrations import MIGRATIONS, MigrationError, apply_migrations

SCHEMA_VERSION = 5


class StorageError(RuntimeError):
    """Stable storage error code."""


class PauseState(IntEnum):
    RUNNING = 0
    PAUSED = 1


@dataclass(frozen=True)
class SessionKey:
    """Separates sessions by account, channel, conversation, and topic."""

    account: str
    channel: str
    conversation: str
    topic: str = ""


@dataclass(frozen=True)
class IncomingMessage:
    """A normalized incoming message pending deduplication and dispatch."""

    message_id: str
    session: SessionKey
    sender: str
    content: str


def _require_message_session(session_id: object, seq: object) -> None:
    """Reject orphaned legacy rows; new rows receive seq in AP-2.3."""
    if session_id is None and seq is not None:
        raise StorageError("invalid_session")


class Storage:
    """Serial SQLite storage. One connection, short transactions."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._conn: sqlite3.Connection | None = None

    def _require_conn(self) -> sqlite3.Connection:
        """Return the active connection or fail closed."""
        if self._conn is None:
            raise StorageError("not_open")
        return self._conn

    def open(self) -> None:
        """Open the database and run pending migrations."""
        if self._conn is not None:
            raise StorageError("already_open")
        if SCHEMA_VERSION != len(MIGRATIONS):
            raise StorageError("schema_register_mismatch")
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self._db_path))
        try:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA foreign_keys=ON")
            self._migrate()
        except BaseException:
            self._conn.close()
            self._conn = None
            raise

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    @property
    def is_open(self) -> bool:
        return self._conn is not None

    def _migrate(self) -> None:
        """Apply the canonical register and preserve its stable error code."""
        try:
            apply_migrations(self._require_conn(), MIGRATIONS)
        except MigrationError as exc:
            raise StorageError(str(exc)) from exc

    def schema_version(self) -> int:
        conn = self._require_conn()
        row = conn.execute("SELECT version FROM schema_version").fetchone()
        return int(row[0]) if row else 0

    # --- Global pause state (persisted, survives restarts) ---

    def is_paused(self) -> bool:
        conn = self._require_conn()
        row = conn.execute(
            "SELECT value FROM gateway_state WHERE key = 'paused'"
        ).fetchone()
        return row is not None and row[0] == "1"

    def set_paused(self, paused: bool) -> None:
        conn = self._require_conn()
        with conn:
            conn.execute(
                "INSERT INTO gateway_state (key, value) VALUES ('paused', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                ("1" if paused else "0",),
            )

    # --- Session management ---

    def ensure_session(self, session: SessionKey, created_at: int = 0) -> None:
        conn = self._require_conn()
        with conn:
            conn.execute(
                "INSERT OR IGNORE INTO sessions "
                "(account, channel, conversation, topic, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    session.account,
                    session.channel,
                    session.conversation,
                    session.topic,
                    created_at,
                ),
            )

    def list_sessions(self) -> list[SessionKey]:
        conn = self._require_conn()
        rows = conn.execute(
            "SELECT account, channel, conversation, topic FROM sessions"
        ).fetchall()
        return [
            SessionKey(account=r[0], channel=r[1], conversation=r[2], topic=r[3])
            for r in rows
        ]

    # --- Message deduplication and storage ---

    def accept_message(self, message: IncomingMessage, created_at: int = 0) -> bool:
        """Store a message if not already seen. Returns True if newly accepted.

        Deduplication happens before dispatch: a duplicate message_id is
        rejected and produces exactly zero additional turns.
        """
        conn = self._require_conn()
        with conn:
            cursor = conn.execute(
                "INSERT OR IGNORE INTO messages "
                "(message_id, account, channel, conversation, topic, sender, "
                "content, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    message.message_id,
                    message.session.account,
                    message.session.channel,
                    message.session.conversation,
                    message.session.topic,
                    message.sender,
                    message.content,
                    created_at,
                ),
            )
            return cursor.rowcount > 0

    def get_message(self, message_id: str) -> IncomingMessage | None:
        conn = self._require_conn()
        row = conn.execute(
            "SELECT message_id, account, channel, conversation, topic, sender, "
            "content, session_id, seq FROM messages WHERE message_id = ?",
            (message_id,),
        ).fetchone()
        if row is None:
            return None
        _require_message_session(row[7], row[8])
        return IncomingMessage(
            message_id=row[0],
            session=SessionKey(
                account=row[1], channel=row[2], conversation=row[3], topic=row[4]
            ),
            sender=row[5],
            content=row[6],
        )

    def search_messages(self, query: str, limit: int = 20) -> list[IncomingMessage]:
        """Full-text search over message content via FTS5."""
        conn = self._require_conn()
        rows = conn.execute(
            "SELECT m.message_id, m.account, m.channel, m.conversation, m.topic, "
            "m.sender, m.content, m.session_id, m.seq FROM messages_fts f "
            "JOIN messages m ON m.rowid = f.rowid "
            "WHERE messages_fts MATCH ? LIMIT ?",
            (query, limit),
        ).fetchall()
        messages: list[IncomingMessage] = []
        for row in rows:
            _require_message_session(row[7], row[8])
            messages.append(
                IncomingMessage(
                    message_id=row[0],
                    session=SessionKey(
                        account=row[1],
                        channel=row[2],
                        conversation=row[3],
                        topic=row[4],
                    ),
                    sender=row[5],
                    content=row[6],
                )
            )
        return messages

    # --- Diagnostics ---

    def stats(self) -> dict[str, Any]:
        conn = self._require_conn()
        msg_count = conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
        session_count = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
        return {
            "schema_version": self.schema_version(),
            "paused": self.is_paused(),
            "messages": msg_count,
            "sessions": session_count,
        }
