"""Canonical SQLite migration register and atomic migration runner."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence

MIGRATIONS: list[str] = [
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
    # Version 5: principals, metadata, queues, and boot/recovery state
    """
    CREATE TABLE IF NOT EXISTS principals (
        principal_id  TEXT PRIMARY KEY,
        subject       TEXT NOT NULL,
        role          TEXT NOT NULL CHECK (role IN ('owner','admin','agent','channel')),
        channel       TEXT NOT NULL DEFAULT 'cli',
        owner_scope   TEXT NOT NULL,
        created_at    INTEGER NOT NULL,
        revoked_at    INTEGER
    );
    CREATE UNIQUE INDEX IF NOT EXISTS idx_principals_subject_scope
        ON principals (subject, owner_scope, channel);

    ALTER TABLE sessions ADD COLUMN session_id TEXT;
    ALTER TABLE sessions ADD COLUMN session_type TEXT NOT NULL DEFAULT 'primary';
    ALTER TABLE sessions ADD COLUMN parent_session_id TEXT;
    ALTER TABLE sessions ADD COLUMN provenance TEXT NOT NULL DEFAULT 'untrusted';
    ALTER TABLE sessions ADD COLUMN owner_principal TEXT;
    ALTER TABLE sessions ADD COLUMN updated_at INTEGER NOT NULL DEFAULT 0;

    UPDATE sessions
       SET session_id = 'legacy-' || hex(account) || '-' || hex(channel) || '-' ||
                           hex(conversation) || '-' || hex(topic)
     WHERE session_id IS NULL;
    CREATE UNIQUE INDEX IF NOT EXISTS idx_sessions_session_id ON sessions (session_id);

    ALTER TABLE messages ADD COLUMN session_id TEXT;
    ALTER TABLE messages ADD COLUMN seq INTEGER;
    ALTER TABLE messages ADD COLUMN role TEXT NOT NULL DEFAULT 'user';
    ALTER TABLE messages ADD COLUMN turn_id TEXT;
    ALTER TABLE messages ADD COLUMN provenance TEXT NOT NULL DEFAULT 'untrusted';

    UPDATE messages
       SET session_id = (SELECT s.session_id FROM sessions s
                          WHERE s.account = messages.account
                            AND s.channel = messages.channel
                            AND s.conversation = messages.conversation
                            AND s.topic = messages.topic)
     WHERE session_id IS NULL;
    UPDATE messages SET seq = rowid WHERE seq IS NULL;
    CREATE INDEX IF NOT EXISTS idx_messages_session_seq ON messages (session_id, seq);
    CREATE INDEX IF NOT EXISTS idx_messages_turn ON messages (turn_id);

    INSERT INTO gateway_state (key, value)
    SELECT 'next_message_seq', CAST(COALESCE(MAX(seq), 0) + 1 AS TEXT)
    FROM messages WHERE true
    ON CONFLICT(key) DO UPDATE SET value = CAST(
        max(CAST(gateway_state.value AS INTEGER), CAST(excluded.value AS INTEGER))
        AS TEXT
    );

    CREATE TABLE IF NOT EXISTS turns (
        turn_id     TEXT PRIMARY KEY,
        session_id  TEXT NOT NULL,
        seq         INTEGER NOT NULL,
        state       TEXT NOT NULL DEFAULT 'open',
        started_at  INTEGER NOT NULL,
        ended_at    INTEGER,
        error_code  TEXT,
        boot_id     TEXT
    );
    CREATE INDEX IF NOT EXISTS idx_turns_session ON turns (session_id, seq);

    CREATE TABLE IF NOT EXISTS queue_items (
        queue_id     TEXT PRIMARY KEY,
        dispatch_started INTEGER NOT NULL DEFAULT 0 CHECK(dispatch_started IN (0,1)),
        session_id   TEXT NOT NULL,
        message_id   TEXT NOT NULL,
        lane         TEXT NOT NULL DEFAULT 'normal',
        state        TEXT NOT NULL DEFAULT 'queued',
        enqueued_at  INTEGER NOT NULL,
        started_at   INTEGER,
        finished_at  INTEGER,
        boot_id      TEXT,
        error_code   TEXT
    );
    CREATE UNIQUE INDEX IF NOT EXISTS idx_queue_input
        ON queue_items (session_id, message_id);
    CREATE INDEX IF NOT EXISTS idx_queue_session_state
        ON queue_items (session_id, state, enqueued_at);
    CREATE INDEX IF NOT EXISTS idx_queue_lane
        ON queue_items (lane, state, enqueued_at);

    CREATE TABLE IF NOT EXISTS gateway_boots (
        boot_id         TEXT PRIMARY KEY,
        pid             INTEGER NOT NULL,
        started_at      INTEGER NOT NULL,
        ended_at        INTEGER,
        clean_shutdown  INTEGER NOT NULL DEFAULT 0
    );

    INSERT INTO gateway_state (key, value) VALUES
        ('legacy_pause_migrated', '0'), ('recovery_pending', '0'), ('pause_epoch', '0')
    ON CONFLICT(key) DO NOTHING;
    """,
]


class MigrationError(RuntimeError):
    """Migration failure with a stable, caller-safe error code."""


def _current_version(conn: sqlite3.Connection, script_count: int) -> int:
    try:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)"
        )
        rows = conn.execute("SELECT version FROM schema_version").fetchall()
        if not rows:
            conn.execute("INSERT INTO schema_version (version) VALUES (0)")
            rows = conn.execute("SELECT version FROM schema_version").fetchall()
        conn.commit()
    except sqlite3.Error as exc:
        conn.rollback()
        raise MigrationError("schema_version_conflict") from exc
    if len(rows) != 1 or type(rows[0][0]) is not int:
        raise MigrationError("schema_version_conflict")
    current = rows[0][0]
    if current < 0 or current > script_count:
        raise MigrationError("schema_version_conflict")
    return current


def apply_migrations(conn: sqlite3.Connection, scripts: Sequence[str]) -> None:
    """Apply pending scripts atomically, including their version bookkeeping."""
    if conn.in_transaction:
        raise MigrationError("migration_transaction_active")
    current = _current_version(conn, len(scripts))
    for version in range(current + 1, len(scripts) + 1):
        script = scripts[version - 1]
        try:
            conn.executescript(
                "BEGIN IMMEDIATE;\n"
                + script
                + f"\nUPDATE schema_version SET version = {version};\nCOMMIT;"
            )
        except Exception as exc:
            conn.rollback()
            raise MigrationError(f"migration_failed:{version}") from exc
