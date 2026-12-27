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

SCHEMA_VERSION = 4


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


_MIGRATIONS: list[str] = [
    # Version 1: gateway state key-value store
    """
    CREATE TABLE IF NOT EXISTS gateway_state (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    """,
    # Version 2: session separation
    """
    CREATE TABLE IF NOT EXISTS sessions (
        account TEXT NOT NULL,
        channel TEXT NOT NULL,
        conversation TEXT NOT NULL,
        topic TEXT NOT NULL DEFAULT '',
        created_at INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (account, channel, conversation, topic)
    );
    """,
    # Version 3: message store with deduplication
    """
    CREATE TABLE IF NOT EXISTS messages (
        message_id TEXT PRIMARY KEY,
        account TEXT NOT NULL,
        channel TEXT NOT NULL,
        conversation TEXT NOT NULL,
        topic TEXT NOT NULL DEFAULT '',
        sender TEXT NOT NULL,
        content TEXT NOT NULL,
        created_at INTEGER NOT NULL DEFAULT 0
    );
    CREATE INDEX IF NOT EXISTS idx_messages_session
        ON messages (account, channel, conversation, topic);
    """,
    # Version 4: FTS5 full-text search with sync triggers
    """
    CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts
        USING fts5(content, content='messages', content_rowid='rowid');
    CREATE TRIGGER IF NOT EXISTS messages_ai AFTER INSERT ON messages BEGIN
        INSERT INTO messages_fts(rowid, content) VALUES (new.rowid, new.content);
    END;
    CREATE TRIGGER IF NOT EXISTS messages_ad AFTER DELETE ON messages BEGIN
        INSERT INTO messages_fts(messages_fts, rowid, content)
            VALUES ('delete', old.rowid, old.content);
    END;
    CREATE TRIGGER IF NOT EXISTS messages_au AFTER UPDATE ON messages BEGIN
        INSERT INTO messages_fts(messages_fts, rowid, content)
            VALUES ('delete', old.rowid, old.content);
        INSERT INTO messages_fts(rowid, content) VALUES (new.rowid, new.content);
    END;
    """,
]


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
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self._db_path))
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._migrate()

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    @property
    def is_open(self) -> bool:
        return self._conn is not None

    def _migrate(self) -> None:
        """Apply versioned migrations. Interrupted migrations resume safely."""
        conn = self._require_conn()
        # schema_version is managed outside the migration list so that an
        # interrupted migration never duplicates its bookkeeping row.
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)"
        )
        row = conn.execute("SELECT version FROM schema_version").fetchone()
        if row is None:
            conn.execute("INSERT INTO schema_version (version) VALUES (0)")
            conn.commit()
            current = 0
        else:
            current = int(row[0])
        for version in range(current + 1, len(_MIGRATIONS) + 1):
            script = _MIGRATIONS[version - 1]
            with conn:
                conn.executescript(script)
                conn.execute("UPDATE schema_version SET version = ?", (version,))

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
            "content FROM messages WHERE message_id = ?",
            (message_id,),
        ).fetchone()
        if row is None:
            return None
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
            "m.sender, m.content FROM messages_fts f "
            "JOIN messages m ON m.rowid = f.rowid "
            "WHERE messages_fts MATCH ? LIMIT ?",
            (query, limit),
        ).fetchall()
        return [
            IncomingMessage(
                message_id=r[0],
                session=SessionKey(
                    account=r[1], channel=r[2], conversation=r[3], topic=r[4]
                ),
                sender=r[5],
                content=r[6],
            )
            for r in rows
        ]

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
