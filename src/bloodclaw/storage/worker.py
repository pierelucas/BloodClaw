"""Serial SQLite storage with migrations, principal scopes, and FTS5.

All database access goes through one connection and short transactions.
Data methods require an authoritative principal. Open/close, schema version,
global pause reads, and the identity-row primitives are trusted lifecycle or
authentication substrate, not general-purpose data APIs.
"""

from __future__ import annotations

import json
import sqlite3
import unicodedata
from dataclasses import dataclass
from enum import IntEnum
from pathlib import Path
from typing import Any

from bloodclaw.storage.migrations import MIGRATIONS, MigrationError, apply_migrations

SCHEMA_VERSION = 5


class StorageError(RuntimeError):
    """Stable storage error code."""


class IdentityError(StorageError):
    """Stable identity error; also catchable as a storage failure."""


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
class PrincipalRef:
    """Trusted gateway identity; policy projections never reconstruct it."""

    principal_id: str
    subject: str
    role: str
    channel: str
    owner_scope: str


@dataclass(frozen=True)
class SessionRecord:
    """Session metadata used by the explicit scope-authorization API."""

    session_id: str
    key: SessionKey
    session_type: str
    parent_session_id: str | None
    provenance: str
    owner_principal: str
    created_at: int
    updated_at: int


@dataclass(frozen=True)
class IncomingMessage:
    """A normalized incoming message pending deduplication and dispatch."""

    message_id: str
    session: SessionKey
    sender: str
    content: str


def validate_identity_component(value: object) -> str:
    """Validate one canonical identity or owner-scope component."""
    if (
        not isinstance(value, str)
        or not value.strip()
        or value != value.strip()
        or len(value) > 128
        or any(
            unicodedata.category(char) in {"Cc", "Cf", "Cs", "Co", "Cn"}
            for char in value
        )
    ):
        raise IdentityError("invalid_owner_scope")
    return value


def make_owner_scope(owner: str, agent: str) -> str:
    """Return the canonical, collision-resistant owner/agent scope."""
    pair = [validate_identity_component(owner), validate_identity_component(agent)]
    return "v1:" + json.dumps(pair, ensure_ascii=False, separators=(",", ":"))


def validate_owner_scope(value: str) -> tuple[str, str]:
    """Validate and decode one canonical owner scope, fail closed."""
    if not isinstance(value, str) or not value.startswith("v1:"):
        raise IdentityError("invalid_owner_scope")
    try:
        raw = json.loads(value[3:])
    except json.JSONDecodeError as exc:
        raise IdentityError("invalid_owner_scope") from exc
    if not isinstance(raw, list) or len(raw) != 2:
        raise IdentityError("invalid_owner_scope")
    owner = validate_identity_component(raw[0])
    agent = validate_identity_component(raw[1])
    if make_owner_scope(owner, agent) != value:
        raise IdentityError("invalid_owner_scope")
    return owner, agent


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
        """Read schema metadata in the trusted lifecycle context."""
        conn = self._require_conn()
        row = conn.execute("SELECT version FROM schema_version").fetchone()
        return int(row[0]) if row else 0

    # --- Trusted identity substrate: sole caller is PrincipalRegistry ---

    @staticmethod
    def _principal_from_row(row: tuple[Any, ...]) -> PrincipalRef:
        return PrincipalRef(
            principal_id=row[0],
            subject=row[1],
            role=row[2],
            channel=row[3],
            owner_scope=row[4],
        )

    def require_principal(self, principal_id: str) -> PrincipalRef:
        """Load and validate the authoritative principal row."""
        conn = self._require_conn()
        row = conn.execute(
            "SELECT principal_id, subject, role, channel, owner_scope, revoked_at "
            "FROM principals WHERE principal_id = ?",
            (principal_id,),
        ).fetchone()
        if row is None:
            raise IdentityError("unknown_principal")
        if row[5] is not None:
            raise IdentityError("principal_revoked")
        principal = self._principal_from_row(row)
        validate_owner_scope(principal.owner_scope)
        return principal

    def insert_principal(self, principal: PrincipalRef, created_at: int) -> None:
        """Validate and insert one principal; trusted identity substrate."""
        if principal.role not in {"owner", "admin", "agent", "channel"}:
            raise IdentityError("invalid_principal")
        try:
            for value in (
                principal.principal_id,
                principal.subject,
                principal.channel,
            ):
                validate_identity_component(value)
            validate_owner_scope(principal.owner_scope)
        except IdentityError as exc:
            raise IdentityError("invalid_principal") from exc
        conn = self._require_conn()
        try:
            with conn:
                duplicate = conn.execute(
                    "SELECT 1 FROM principals WHERE principal_id = ? "
                    "OR (subject = ? AND channel = ? AND owner_scope = ?) LIMIT 1",
                    (
                        principal.principal_id,
                        principal.subject,
                        principal.channel,
                        principal.owner_scope,
                    ),
                ).fetchone()
                if duplicate is not None:
                    raise IdentityError("duplicate_principal")
                conn.execute(
                    "INSERT INTO principals "
                    "(principal_id, subject, role, channel, owner_scope, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        principal.principal_id,
                        principal.subject,
                        principal.role,
                        principal.channel,
                        principal.owner_scope,
                        created_at,
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise IdentityError("invalid_principal") from exc

    def find_principal(
        self, subject: str, channel: str, owner_scope: str
    ) -> PrincipalRef | None:
        """Find one exact local binding; trusted identity substrate."""
        validate_owner_scope(owner_scope)
        conn = self._require_conn()
        row = conn.execute(
            "SELECT principal_id FROM principals "
            "WHERE subject = ? AND channel = ? AND owner_scope = ?",
            (subject, channel, owner_scope),
        ).fetchone()
        return None if row is None else self.require_principal(row[0])

    def count_principals(self, channel: str) -> int:
        """Count all local bindings, including revoked rows; identity substrate."""
        conn = self._require_conn()
        row = conn.execute(
            "SELECT COUNT(*) FROM principals WHERE channel = ?", (channel,)
        ).fetchone()
        return int(row[0])

    def count_local_owners(self, channel: str) -> int:
        """Count owner bindings, including revoked rows; identity substrate."""
        conn = self._require_conn()
        row = conn.execute(
            "SELECT COUNT(*) FROM principals WHERE channel = ? AND role = 'owner'",
            (channel,),
        ).fetchone()
        return int(row[0])

    def revoke_principal(self, principal_id: str, revoked_at: int) -> None:
        """Revoke one principal once; trusted identity substrate."""
        conn = self._require_conn()
        with conn:
            cursor = conn.execute(
                "UPDATE principals SET revoked_at = ? "
                "WHERE principal_id = ? AND revoked_at IS NULL",
                (revoked_at, principal_id),
            )
            if cursor.rowcount == 1:
                return
            row = conn.execute(
                "SELECT 1 FROM principals WHERE principal_id = ?", (principal_id,)
            ).fetchone()
            if row is None:
                raise IdentityError("unknown_principal")
            raise IdentityError("principal_revoked")

    def _require_current(self, principal: PrincipalRef) -> PrincipalRef:
        """Use only the ID from the caller and re-read every authoritative field."""
        return self.require_principal(principal.principal_id)

    def _authorize_owner(
        self, current: PrincipalRef, owner_principal: str | None
    ) -> None:
        if owner_principal is None:
            raise IdentityError("scope_denied")
        try:
            owner = self.require_principal(owner_principal)
        except IdentityError as exc:
            raise IdentityError("scope_denied") from exc
        if owner.owner_scope != current.owner_scope:
            raise IdentityError("scope_denied")

    def authorize_scope(self, principal: PrincipalRef, session: SessionRecord) -> None:
        """Verify a stored session row, then authorize its owner scope."""
        current = self._require_current(principal)
        conn = self._require_conn()
        row = conn.execute(
            "SELECT session_id, owner_principal FROM sessions "
            "WHERE account = ? AND channel = ? AND conversation = ? AND topic = ?",
            (
                session.key.account,
                session.key.channel,
                session.key.conversation,
                session.key.topic,
            ),
        ).fetchone()
        if row is None:
            raise StorageError("invalid_session")
        database_id, database_owner = row
        if database_owner != session.owner_principal:
            raise IdentityError("scope_denied")
        if database_id is None:
            if session.session_id:
                raise IdentityError("scope_denied")
        elif session.session_id != database_id:
            raise IdentityError("scope_denied")
        self._authorize_owner(current, database_owner)

    # --- Global pause state (persisted, survives restarts) ---

    def is_paused(self) -> bool:
        """Read the global operations flag in the trusted lifecycle context."""
        conn = self._require_conn()
        row = conn.execute(
            "SELECT value FROM gateway_state WHERE key = 'paused'"
        ).fetchone()
        return row is not None and row[0] == "1"

    def set_paused(self, paused: bool, principal: PrincipalRef) -> None:
        """Change global pause only as an owner or admin principal."""
        current = self._require_current(principal)
        if current.role not in {"owner", "admin"}:
            raise IdentityError("scope_denied")
        conn = self._require_conn()
        with conn:
            conn.execute(
                "INSERT INTO gateway_state (key, value) VALUES ('paused', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                ("1" if paused else "0",),
            )

    # --- Session management ---

    def _session_access_row(
        self, conn: sqlite3.Connection, session: SessionKey
    ) -> tuple[Any, ...] | None:
        row: tuple[Any, ...] | None = conn.execute(
            "SELECT s.account, s.owner_principal, op.owner_scope, op.revoked_at "
            "FROM sessions s "
            "LEFT JOIN principals op ON op.principal_id = s.owner_principal "
            "WHERE s.account = ? AND s.channel = ? "
            "AND s.conversation = ? AND s.topic = ?",
            (session.account, session.channel, session.conversation, session.topic),
        ).fetchone()
        return row

    def ensure_session(
        self, session: SessionKey, principal: PrincipalRef, created_at: int = 0
    ) -> None:
        """Create or reuse a session only inside the caller's owner scope."""
        current = self._require_current(principal)
        conn = self._require_conn()
        with conn:
            row = self._session_access_row(conn, session)
            if row is None:
                orphan = conn.execute(
                    "SELECT 1 FROM messages WHERE account = ? AND channel = ? "
                    "AND conversation = ? AND topic = ? LIMIT 1",
                    (
                        session.account,
                        session.channel,
                        session.conversation,
                        session.topic,
                    ),
                ).fetchone()
                if orphan is not None:
                    raise StorageError("invalid_session")
                conn.execute(
                    "INSERT INTO sessions "
                    "(account, channel, conversation, topic, created_at, "
                    "owner_principal) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        session.account,
                        session.channel,
                        session.conversation,
                        session.topic,
                        created_at,
                        current.principal_id,
                    ),
                )
                return
            self._authorize_owner(current, row[1])

    def list_sessions(self, principal: PrincipalRef) -> list[SessionKey]:
        """List only sessions whose owner row matches the caller's scope in SQL."""
        current = self._require_current(principal)
        conn = self._require_conn()
        rows = conn.execute(
            "SELECT s.account, s.channel, s.conversation, s.topic "
            "FROM sessions s "
            "JOIN principals op ON op.principal_id = s.owner_principal "
            "AND op.owner_scope = ? AND op.revoked_at IS NULL",
            (current.owner_scope,),
        ).fetchall()
        return [
            SessionKey(
                account=row[0], channel=row[1], conversation=row[2], topic=row[3]
            )
            for row in rows
        ]

    # --- Message deduplication and storage ---

    def _message_access_row(
        self, conn: sqlite3.Connection, message_id: str
    ) -> tuple[Any, ...] | None:
        row: tuple[Any, ...] | None = conn.execute(
            "SELECT m.message_id, m.account, m.channel, m.conversation, m.topic, "
            "m.sender, m.content, s.account AS session_account, s.owner_principal, "
            "op.owner_scope, op.revoked_at "
            "FROM messages m "
            "LEFT JOIN sessions s ON s.account = m.account AND s.channel = m.channel "
            "AND s.conversation = m.conversation AND s.topic = m.topic "
            "LEFT JOIN principals op ON op.principal_id = s.owner_principal "
            "WHERE m.message_id = ?",
            (message_id,),
        ).fetchone()
        return row

    @staticmethod
    def _message_from_row(row: tuple[Any, ...]) -> IncomingMessage:
        return IncomingMessage(
            message_id=row[0],
            session=SessionKey(
                account=row[1], channel=row[2], conversation=row[3], topic=row[4]
            ),
            sender=row[5],
            content=row[6],
        )

    def accept_message(
        self,
        message: IncomingMessage,
        principal: PrincipalRef,
        created_at: int = 0,
    ) -> bool:
        """Deduplicate and insert only after session and scope authorization."""
        current = self._require_current(principal)
        conn = self._require_conn()
        with conn:
            session_row = self._session_access_row(conn, message.session)
            if session_row is None:
                raise StorageError("invalid_session")
            self._authorize_owner(current, session_row[1])

            existing = self._message_access_row(conn, message.message_id)
            if existing is not None:
                if existing[7] is None:
                    raise StorageError("invalid_session")
                self._authorize_owner(current, existing[8])
                return False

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

    def get_message(
        self, message_id: str, principal: PrincipalRef
    ) -> IncomingMessage | None:
        """Return a message only in scope; true orphans fail closed."""
        current = self._require_current(principal)
        conn = self._require_conn()
        row = self._message_access_row(conn, message_id)
        if row is None:
            return None
        if row[7] is None:
            raise StorageError("invalid_session")
        if row[8] is None or row[9] != current.owner_scope or row[10] is not None:
            return None
        owner = self.require_principal(row[8])
        if owner.owner_scope != current.owner_scope:
            return None
        return self._message_from_row(row)

    def search_messages(
        self, query: str, principal: PrincipalRef, limit: int = 20
    ) -> list[IncomingMessage]:
        """Search in SQL scope order while rejecting true FTS orphans."""
        if (
            isinstance(limit, bool)
            or not isinstance(limit, int)
            or not 1 <= limit <= 100
        ):
            raise StorageError("invalid_limit")
        current = self._require_current(principal)
        conn = self._require_conn()
        orphan = conn.execute(
            "SELECT m.message_id FROM messages_fts f "
            "JOIN messages m ON m.rowid = f.rowid "
            "LEFT JOIN sessions s ON s.account = m.account AND s.channel = m.channel "
            "AND s.conversation = m.conversation AND s.topic = m.topic "
            "WHERE messages_fts MATCH ? AND s.account IS NULL LIMIT 1",
            (query,),
        ).fetchone()
        if orphan is not None:
            raise StorageError("invalid_session")

        rows = conn.execute(
            "SELECT m.message_id, m.account, m.channel, m.conversation, m.topic, "
            "m.sender, m.content FROM messages_fts f "
            "JOIN messages m ON m.rowid = f.rowid "
            "JOIN sessions s ON s.account = m.account AND s.channel = m.channel "
            "AND s.conversation = m.conversation AND s.topic = m.topic "
            "JOIN principals op ON op.principal_id = s.owner_principal "
            "AND op.owner_scope = ? AND op.revoked_at IS NULL "
            "WHERE messages_fts MATCH ? LIMIT ?",
            (current.owner_scope, query, limit),
        ).fetchall()
        return [self._message_from_row(row) for row in rows]

    # --- Diagnostics ---

    def stats(self, principal: PrincipalRef) -> dict[str, Any]:
        """Return schema/pause metadata and counts filtered to the caller's scope."""
        current = self._require_current(principal)
        conn = self._require_conn()
        msg_count = conn.execute(
            "SELECT COUNT(*) FROM messages m "
            "JOIN sessions s ON s.account = m.account AND s.channel = m.channel "
            "AND s.conversation = m.conversation AND s.topic = m.topic "
            "JOIN principals op ON op.principal_id = s.owner_principal "
            "AND op.owner_scope = ? AND op.revoked_at IS NULL",
            (current.owner_scope,),
        ).fetchone()[0]
        session_count = conn.execute(
            "SELECT COUNT(*) FROM sessions s "
            "JOIN principals op ON op.principal_id = s.owner_principal "
            "AND op.owner_scope = ? AND op.revoked_at IS NULL",
            (current.owner_scope,),
        ).fetchone()[0]
        return {
            "schema_version": self.schema_version(),
            "paused": self.is_paused(),
            "messages": msg_count,
            "sessions": session_count,
        }
