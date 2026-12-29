"""Serial SQLite storage with migrations, principal scopes, and FTS5.

All database access goes through one connection and short transactions.
Data methods require an authoritative principal. Open/close, schema version,
global pause reads, identity-row primitives, and boot/recovery methods are
trusted lifecycle or authentication substrate, not general-purpose data APIs.
Boot/recovery methods require the bootstrap caller's exclusive OS lock.
"""

from __future__ import annotations

import json
import os
import sqlite3
import unicodedata
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from enum import IntEnum
from pathlib import Path
from typing import Any
from urllib.parse import quote

from bloodclaw.config.loader import (
    PathSecurityError,
    open_private_directory,
    open_private_file,
    validate_private_directory,
    validate_private_file,
)
from bloodclaw.core.turn import validate_session_id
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
class BootRecord:
    """Persistent gateway boot lifecycle metadata."""

    boot_id: str
    pid: int
    started_at: int
    ended_at: int | None
    clean_shutdown: bool


@dataclass(frozen=True)
class RecoveryReport:
    """Atomic recovery outcome; pending counts block readiness."""

    recovered_boots: int
    requeued: int
    outcome_unknown: int
    boot_lost: int
    pending: int


@dataclass(frozen=True)
class _FileVersion:
    """Metadata used to detect diagnostic source replacement or mutation."""

    device: int
    inode: int
    size: int
    mtime_ns: int
    ctime_ns: int
    mode: int
    uid: int
    links: int

    @classmethod
    def from_stat(cls, info: os.stat_result) -> _FileVersion:
        return cls(
            device=info.st_dev,
            inode=info.st_ino,
            size=info.st_size,
            mtime_ns=info.st_mtime_ns,
            ctime_ns=info.st_ctime_ns,
            mode=info.st_mode,
            uid=info.st_uid,
            links=info.st_nlink,
        )

    def matches(self, other: _FileVersion, *, read_marks: bool) -> bool:
        identity = (self.device, self.inode, self.mode, self.uid, self.links)
        other_identity = (
            other.device,
            other.inode,
            other.mode,
            other.uid,
            other.links,
        )
        if identity != other_identity:
            return False
        return read_marks or (
            self.size == other.size
            and self.mtime_ns == other.mtime_ns
            and self.ctime_ns == other.ctime_ns
        )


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
    """A normalized message with explicit turn and provenance metadata."""

    message_id: str
    session: SessionKey
    sender: str
    content: str
    role: str = "user"
    provenance: str = "untrusted"
    turn_id: str | None = None


@dataclass(frozen=True)
class QueueItem:
    """A validated queue row and its dispatch lifecycle metadata."""

    queue_id: str
    session_id: str
    message_id: str
    lane: str
    state: str
    enqueued_at: int
    dispatch_started: int = 0
    started_at: int | None = None
    finished_at: int | None = None
    boot_id: str | None = None
    error_code: str | None = None


def _default_id_factory(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4()}"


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

    def __init__(
        self,
        db_path: Path,
        *,
        id_factory: Callable[[str], str] | None = None,
    ) -> None:
        self._db_path = db_path
        self._id_factory = id_factory or _default_id_factory
        self._conn: sqlite3.Connection | None = None
        self._readonly_versions: dict[str, _FileVersion] | None = None
        self._readonly_root: Path | None = None

    def _require_conn(self) -> sqlite3.Connection:
        """Return the active connection or fail closed."""
        if self._conn is None:
            raise StorageError("not_open")
        return self._conn

    def open(self) -> None:
        """Open the database, select file temp storage, and run migrations."""
        if self._conn is not None:
            raise StorageError("already_open")
        if SCHEMA_VERSION != len(MIGRATIONS):
            raise StorageError("schema_register_mismatch")
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self._db_path))
        try:
            self._conn.execute("PRAGMA temp_store=FILE")
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA foreign_keys=ON")
            self._migrate()
            self._transition_session_metadata()
        except StorageError as exc:
            self._conn.close()
            self._conn = None
            # Preserve the established type-only CLI boundary for SQLite
            # failures; bootstrap never exposes the database error text.
            if str(exc) == "transaction_failed" and isinstance(
                exc.__cause__, sqlite3.Error
            ):
                raise exc.__cause__
            raise
        except BaseException:
            self._conn.close()
            self._conn = None
            raise

    @staticmethod
    def _close_diagnostic_fds(fds: list[int]) -> OSError | None:
        first_error: OSError | None = None
        for fd in fds:
            try:
                os.close(fd)
            except OSError as exc:
                if first_error is None:
                    first_error = exc
        return first_error

    @staticmethod
    def _require_disjoint_roots(source: Path, destination: Path) -> None:
        for path in (source, destination):
            if not path.is_absolute() or ".." in path.parts or "\x00" in str(path):
                raise StorageError("unsafe_parent")
        if (
            source == destination
            or source in destination.parents
            or destination in source.parents
        ):
            raise StorageError("unsafe_parent")

    @staticmethod
    def _optional_diagnostic_fd(parent_fd: int, name: str) -> int | None:
        try:
            return open_private_file(parent_fd, name, write=False, create=False)
        except PathSecurityError as exc:
            if str(exc) == "missing":
                return None
            raise

    @staticmethod
    def _descriptor_present(version: _FileVersion, excluded: set[int]) -> bool:
        """Find an open inode by metadata only; never open a proc-fd path."""
        try:
            names = os.listdir("/proc/self/fd")
        except OSError as exc:
            raise StorageError("unsafe_file") from exc
        for name in names:
            if not name.isascii() or not name.isdecimal():
                continue
            fd = int(name)
            if fd in excluded:
                continue
            try:
                info = os.stat(f"/proc/self/fd/{fd}")
            except FileNotFoundError:
                continue
            except OSError as exc:
                raise StorageError("unsafe_file") from exc
            if (info.st_dev, info.st_ino) == (version.device, version.inode):
                return True
        return False

    @classmethod
    def _validate_descriptor_set(
        cls,
        parent_fd: int,
        fds: dict[str, int],
        versions: dict[str, _FileVersion],
    ) -> None:
        for name, fd in fds.items():
            actual = _FileVersion.from_stat(validate_private_file(parent_fd, name, fd))
            if not versions[name].matches(actual, read_marks=name.endswith("-shm")):
                raise StorageError("snapshot_changed")
        excluded = {parent_fd, *fds.values()}
        for version in versions.values():
            if not cls._descriptor_present(version, excluded):
                raise StorageError("unsafe_file")

    def _open_readonly(self, parent_fd: int, *, require_live_sidecars: bool) -> None:
        """Open one validated read-only inode and retain its expected versions."""
        root = self._db_path.parent
        main_name = self._db_path.name
        fds: dict[str, int] = {}
        versions: dict[str, _FileVersion] = {}
        conn: sqlite3.Connection | None = None
        try:
            validate_private_directory(root, parent_fd)
            fds[main_name] = open_private_file(
                parent_fd, main_name, write=False, create=False
            )
            versions[main_name] = _FileVersion.from_stat(
                validate_private_file(parent_fd, main_name, fds[main_name])
            )
            if require_live_sidecars:
                wal_name = f"{main_name}-wal"
                fds[wal_name] = open_private_file(
                    parent_fd, wal_name, write=False, create=False
                )
                versions[wal_name] = _FileVersion.from_stat(
                    validate_private_file(parent_fd, wal_name, fds[wal_name])
                )
                shm_name = f"{main_name}-shm"
                fds[shm_name] = open_private_file(
                    parent_fd, shm_name, write=False, create=False
                )
                versions[shm_name] = _FileVersion.from_stat(
                    validate_private_file(parent_fd, shm_name, fds[shm_name])
                )
            uri = f"file:{quote(str(self._db_path), safe='/')}?mode=ro"
            conn = sqlite3.connect(uri, uri=True)
            conn.execute("PRAGMA query_only=ON")
            conn.execute("SELECT COUNT(*) FROM sqlite_schema").fetchone()
            for suffix in ("-wal", "-shm"):
                sidecar_name = f"{main_name}{suffix}"
                if sidecar_name in fds:
                    continue
                sidecar_fd = self._optional_diagnostic_fd(parent_fd, sidecar_name)
                if sidecar_fd is None:
                    continue
                fds[sidecar_name] = sidecar_fd
                if require_live_sidecars:
                    raise StorageError("snapshot_changed")
                versions[sidecar_name] = _FileVersion.from_stat(
                    validate_private_file(parent_fd, sidecar_name, sidecar_fd)
                )
            self._validate_descriptor_set(parent_fd, fds, versions)
        except BaseException as exc:
            if conn is not None:
                try:
                    conn.close()
                except BaseException as close_exc:
                    exc.add_note(f"readonly_close:{type(close_exc).__name__}")
            close_error = self._close_diagnostic_fds([parent_fd, *fds.values()])
            if close_error is not None:
                exc.add_note(f"readonly_fd_close:{type(close_error).__name__}")
            raise
        close_error = self._close_diagnostic_fds([parent_fd, *fds.values()])
        if close_error is not None:
            if conn is not None:
                try:
                    conn.close()
                except BaseException as exc:
                    close_error.add_note(f"readonly_close:{type(exc).__name__}")
            raise close_error
        if conn is None:
            raise StorageError("not_open")
        self._conn = conn
        self._readonly_versions = versions
        self._readonly_root = root

    def open_readonly(self) -> None:
        """Open a private diagnostic copy without migration or original writes."""
        if self._conn is not None:
            raise StorageError("already_open")
        parent_fd = open_private_directory(self._db_path.parent, create=False)
        self._open_readonly(parent_fd, require_live_sidecars=False)

    def revalidate_readonly(self) -> None:
        """Reprove source identity and the live SQLite inode after diagnostics."""
        versions = self._readonly_versions
        root = self._readonly_root
        if self._conn is None or versions is None or root is None:
            raise StorageError("not_open")
        main_name = self._db_path.name
        parent_fd = open_private_directory(root, create=False)
        fds: dict[str, int] = {}
        try:
            validate_private_directory(root, parent_fd)
            for name in versions:
                fds[name] = open_private_file(
                    parent_fd, name, write=False, create=False
                )
            for suffix in ("-wal", "-shm"):
                sidecar_name = f"{main_name}{suffix}"
                if sidecar_name in fds:
                    continue
                sidecar_fd = self._optional_diagnostic_fd(parent_fd, sidecar_name)
                if sidecar_fd is not None:
                    fds[sidecar_name] = sidecar_fd
                    raise StorageError("snapshot_changed")
            self._validate_descriptor_set(parent_fd, fds, versions)
        except BaseException as exc:
            close_error = self._close_diagnostic_fds([parent_fd, *fds.values()])
            if close_error is not None:
                exc.add_note(f"readonly_fd_close:{type(close_error).__name__}")
            raise
        close_error = self._close_diagnostic_fds([parent_fd, *fds.values()])
        if close_error is not None:
            raise close_error

    @classmethod
    def _copy_diagnostic_file(
        cls, source_parent_fd: int, destination_parent_fd: int, name: str
    ) -> None:
        source_fd = open_private_file(source_parent_fd, name, write=False, create=False)
        destination_fd: int | None = None
        try:
            before = _FileVersion.from_stat(
                validate_private_file(source_parent_fd, name, source_fd)
            )
            flags = os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
            destination_fd = os.open(name, flags, 0o600, dir_fd=destination_parent_fd)
            os.set_inheritable(destination_fd, False)
            validate_private_file(destination_parent_fd, name, destination_fd)
            while True:
                chunk = os.read(source_fd, 1024 * 1024)
                if not chunk:
                    break
                remaining = memoryview(chunk)
                while remaining:
                    written = os.write(destination_fd, remaining)
                    if written <= 0:
                        raise OSError("short_diagnostic_write")
                    remaining = remaining[written:]
            os.fsync(destination_fd)
            after = _FileVersion.from_stat(
                validate_private_file(source_parent_fd, name, source_fd)
            )
            if not before.matches(after, read_marks=False):
                raise StorageError("snapshot_changed")
            destination = os.fstat(destination_fd)
            if destination.st_size != after.size:
                raise StorageError("snapshot_changed")
        except BaseException as exc:
            fds = [source_fd]
            if destination_fd is not None:
                fds.append(destination_fd)
            close_error = cls._close_diagnostic_fds(fds)
            if close_error is not None:
                exc.add_note(f"copy_close:{type(close_error).__name__}")
            raise
        fds = [source_fd]
        if destination_fd is not None:
            fds.append(destination_fd)
        close_error = cls._close_diagnostic_fds(fds)
        if close_error is not None:
            raise close_error

    @classmethod
    def copy_offline_snapshot(
        cls,
        source_root: Path,
        database_name: str,
        source_parent_fd: int,
        destination_root: Path,
    ) -> None:
        """Copy DB and optional WAL under the caller's shared flock, never SHM."""
        cls._require_disjoint_roots(source_root, destination_root)
        destination_parent_fd = open_private_directory(destination_root, create=False)
        try:
            validate_private_directory(source_root, source_parent_fd)
            validate_private_directory(destination_root, destination_parent_fd)
            source_info = os.fstat(source_parent_fd)
            destination_info = os.fstat(destination_parent_fd)
            if (source_info.st_dev, source_info.st_ino) == (
                destination_info.st_dev,
                destination_info.st_ino,
            ):
                raise StorageError("unsafe_parent")
            cls._copy_diagnostic_file(
                source_parent_fd, destination_parent_fd, database_name
            )
            wal_name = f"{database_name}-wal"
            try:
                os.stat(wal_name, dir_fd=source_parent_fd, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                cls._copy_diagnostic_file(
                    source_parent_fd, destination_parent_fd, wal_name
                )
            validate_private_directory(source_root, source_parent_fd)
            validate_private_directory(destination_root, destination_parent_fd)
            os.fsync(destination_parent_fd)
        except BaseException as exc:
            close_error = cls._close_diagnostic_fds([destination_parent_fd])
            if close_error is not None:
                exc.add_note(f"copy_close:{type(close_error).__name__}")
            raise
        close_error = cls._close_diagnostic_fds([destination_parent_fd])
        if close_error is not None:
            raise close_error

    @classmethod
    def backup_online_snapshot(
        cls,
        source_root: Path,
        database_name: str,
        source_parent_fd: int,
        destination_root: Path,
        *,
        uid: int,
    ) -> PrincipalRef:
        """Back up a live validated source for the exact local owner only."""
        cls._require_disjoint_roots(source_root, destination_root)
        validate_private_directory(source_root, source_parent_fd)
        destination_parent_fd = open_private_directory(destination_root, create=False)
        storage = cls(source_root / database_name)
        destination_conn: sqlite3.Connection | None = None
        destination_fd: int | None = None
        principal: PrincipalRef | None = None
        try:
            validate_private_directory(destination_root, destination_parent_fd)
            source_info = os.fstat(source_parent_fd)
            destination_info = os.fstat(destination_parent_fd)
            if (source_info.st_dev, source_info.st_ino) == (
                destination_info.st_dev,
                destination_info.st_ino,
            ):
                raise StorageError("unsafe_parent")
            parent_fd = os.dup(source_parent_fd)
            os.set_inheritable(parent_fd, False)
            storage._open_readonly(parent_fd, require_live_sidecars=True)
            # Imported lazily to avoid the identity/worker module cycle.
            from bloodclaw.gateway.identity import PrincipalRegistry

            principal = PrincipalRegistry(storage).resolve_local_owner(uid=uid)
            flags = os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
            destination_fd = os.open(
                database_name,
                flags,
                0o600,
                dir_fd=destination_parent_fd,
            )
            os.set_inheritable(destination_fd, False)
            validate_private_file(destination_parent_fd, database_name, destination_fd)
            destination_conn = sqlite3.connect(str(destination_root / database_name))
            storage._require_conn().backup(destination_conn)
            destination_conn.close()
            destination_conn = None
            os.fsync(destination_fd)
            validate_private_file(destination_parent_fd, database_name, destination_fd)
            os.fsync(destination_parent_fd)
            storage.revalidate_readonly()
        except BaseException as exc:
            if destination_conn is not None:
                try:
                    destination_conn.close()
                except BaseException as close_exc:
                    exc.add_note(f"backup_close:{type(close_exc).__name__}")
            fds = [destination_parent_fd]
            if destination_fd is not None:
                fds.append(destination_fd)
            close_error = cls._close_diagnostic_fds(fds)
            try:
                storage.close()
            except BaseException as close_exc:
                exc.add_note(f"backup_source_close:{type(close_exc).__name__}")
            if close_error is not None:
                exc.add_note(f"backup_fd_close:{type(close_error).__name__}")
            raise
        if destination_conn is not None:
            destination_conn.close()
        fds = [destination_parent_fd]
        if destination_fd is not None:
            fds.append(destination_fd)
        close_error = cls._close_diagnostic_fds(fds)
        storage.close()
        if close_error is not None:
            raise close_error
        if principal is None:
            raise StorageError("scope_denied")
        return principal

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None
        self._readonly_versions = None
        self._readonly_root = None

    @property
    def is_open(self) -> bool:
        return self._conn is not None

    def _migrate(self) -> None:
        """Apply the canonical register and preserve its stable error code."""
        try:
            apply_migrations(self._require_conn(), MIGRATIONS)
        except MigrationError as exc:
            raise StorageError(str(exc)) from exc

    @contextmanager
    def _immediate(self) -> Iterator[sqlite3.Connection]:
        """Run one short unit of work under a SQLite immediate lock."""
        conn = self._require_conn()
        if conn.in_transaction:
            raise StorageError("transaction_failed")
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.commit()
        except StorageError:
            conn.rollback()
            raise
        except sqlite3.Error as exc:
            conn.rollback()
            raise StorageError("transaction_failed") from exc
        except BaseException:
            conn.rollback()
            raise

    def _new_id(self, prefix: str, error_code: str) -> str:
        """Create one validated ID only while its insert transaction is open."""
        try:
            value = self._id_factory(prefix)
            normalized = validate_session_id(value)
        except (TypeError, ValueError) as exc:
            raise StorageError(error_code) from exc
        if normalized != value or not value.startswith(f"{prefix}-"):
            raise StorageError(error_code)
        return value

    @staticmethod
    def _parse_sequence_counter(value: object) -> int:
        if (
            not isinstance(value, str)
            or not value.isascii()
            or not value.isdigit()
            or (len(value) > 1 and value.startswith("0"))
        ):
            raise StorageError("sequence_conflict")
        parsed = int(value)
        if parsed < 1:
            raise StorageError("sequence_conflict")
        return parsed

    def _read_next_message_seq(self, conn: sqlite3.Connection) -> int:
        row = conn.execute(
            "SELECT value FROM gateway_state WHERE key = 'next_message_seq'"
        ).fetchone()
        if row is None:
            raise StorageError("sequence_conflict")
        return self._parse_sequence_counter(row[0])

    @staticmethod
    def _max_message_seq(conn: sqlite3.Connection) -> int:
        row = conn.execute("SELECT COALESCE(MAX(seq), 0) FROM messages").fetchone()
        value = row[0]
        if type(value) is not int or value < 0:
            raise StorageError("sequence_conflict")
        return value

    @staticmethod
    def _validate_sequence_values(
        conn: sqlite3.Connection, *, allow_null: bool
    ) -> None:
        if allow_null:
            invalid = conn.execute(
                "SELECT 1 FROM messages WHERE seq IS NOT NULL "
                "AND (typeof(seq) != 'integer' OR seq <= 0) LIMIT 1"
            ).fetchone()
        else:
            invalid = conn.execute(
                "SELECT 1 FROM messages WHERE seq IS NULL "
                "OR typeof(seq) != 'integer' OR seq <= 0 LIMIT 1"
            ).fetchone()
        if invalid is not None:
            raise StorageError("sequence_conflict")
        duplicate = conn.execute(
            "SELECT 1 FROM messages WHERE seq IS NOT NULL "
            "GROUP BY seq HAVING COUNT(*) > 1 LIMIT 1"
        ).fetchone()
        if duplicate is not None:
            raise StorageError("sequence_conflict")

    def _validate_complete_transition(self, conn: sqlite3.Connection) -> None:
        invalid_session = conn.execute(
            "SELECT 1 FROM sessions WHERE session_id IS NULL "
            "OR typeof(session_id) != 'text' OR session_id = '' LIMIT 1"
        ).fetchone()
        if invalid_session is not None:
            raise StorageError("transition_conflict")
        unjoined = conn.execute(
            "SELECT 1 FROM messages m WHERE m.session_id IS NULL AND EXISTS "
            "(SELECT 1 FROM sessions s WHERE s.account = m.account "
            "AND s.channel = m.channel AND s.conversation = m.conversation "
            "AND s.topic = m.topic) LIMIT 1"
        ).fetchone()
        if unjoined is not None:
            raise StorageError("transition_conflict")
        self._validate_sequence_values(conn, allow_null=False)
        if self._read_next_message_seq(conn) <= self._max_message_seq(conn):
            raise StorageError("sequence_conflict")

    def _transition_session_metadata(self) -> None:
        """Backfill AP-2.2 NULL metadata and its marker in one transaction."""
        with self._immediate() as conn:
            marker_row = conn.execute(
                "SELECT value FROM gateway_state "
                "WHERE key = 'session_metadata_transition'"
            ).fetchone()
            marker = None if marker_row is None else marker_row[0]
            if marker not in {None, "pending", "complete"}:
                raise StorageError("transition_conflict")
            if marker == "complete":
                self._validate_complete_transition(conn)
                return

            missing_sessions = conn.execute(
                "SELECT rowid FROM sessions WHERE session_id IS NULL ORDER BY rowid"
            ).fetchall()
            for row in missing_sessions:
                session_id = self._new_id("sess", "transition_conflict")
                try:
                    cursor = conn.execute(
                        "UPDATE sessions SET session_id = ? "
                        "WHERE rowid = ? AND session_id IS NULL",
                        (session_id, row[0]),
                    )
                except sqlite3.IntegrityError as exc:
                    raise StorageError("duplicate_session") from exc
                if cursor.rowcount != 1:
                    raise StorageError("transition_conflict")

            conn.execute(
                "UPDATE messages SET session_id = "
                "(SELECT s.session_id FROM sessions s "
                "WHERE s.account = messages.account AND s.channel = messages.channel "
                "AND s.conversation = messages.conversation "
                "AND s.topic = messages.topic) WHERE session_id IS NULL"
            )
            self._validate_sequence_values(conn, allow_null=True)
            next_seq = self._max_message_seq(conn) + 1
            missing_sequences = conn.execute(
                "SELECT rowid FROM messages WHERE seq IS NULL ORDER BY rowid"
            ).fetchall()
            for row in missing_sequences:
                cursor = conn.execute(
                    "UPDATE messages SET seq = ? WHERE rowid = ? AND seq IS NULL",
                    (next_seq, row[0]),
                )
                if cursor.rowcount != 1:
                    raise StorageError("sequence_conflict")
                next_seq += 1

            required_counter = self._max_message_seq(conn) + 1
            counter_row = conn.execute(
                "SELECT value FROM gateway_state WHERE key = 'next_message_seq'"
            ).fetchone()
            if counter_row is None:
                conn.execute(
                    "INSERT INTO gateway_state (key, value) "
                    "VALUES ('next_message_seq', ?)",
                    (str(required_counter),),
                )
            else:
                counter = self._parse_sequence_counter(counter_row[0])
                if counter < required_counter:
                    conn.execute(
                        "UPDATE gateway_state SET value = ? "
                        "WHERE key = 'next_message_seq'",
                        (str(required_counter),),
                    )
            self._validate_complete_transition(conn)
            conn.execute(
                "INSERT INTO gateway_state (key, value) "
                "VALUES ('session_metadata_transition', 'complete') "
                "ON CONFLICT(key) DO UPDATE SET value = 'complete'"
            )

    def schema_version(self) -> int:
        """Read exactly one integer schema version or fail closed."""
        conn = self._require_conn()
        rows = conn.execute(
            "SELECT version, typeof(version) FROM schema_version"
        ).fetchall()
        if len(rows) != 1:
            raise StorageError("schema_version_conflict")
        value, storage_type = rows[0]
        if storage_type != "integer" or type(value) is not int or value < 0:
            raise StorageError("schema_version_conflict")
        return value

    def diagnostic_transition_status(self) -> str:
        """Return transition readiness without writing or taking a write lock."""
        conn = self._require_conn()
        row = conn.execute(
            "SELECT value FROM gateway_state WHERE key = 'session_metadata_transition'"
        ).fetchone()
        marker: object = None if row is None else row[0]
        if marker is None or marker == "pending":
            return "transition_pending"
        if marker != "complete":
            return "corrupt"
        try:
            self._validate_complete_transition(conn)
        except StorageError:
            return "corrupt"
        return "complete"

    # --- Trusted boot lifecycle substrate: caller must hold the OS lock ---

    @staticmethod
    def _validate_boot_id(value: object, error_code: str) -> str:
        if not isinstance(value, str):
            raise StorageError(error_code)
        try:
            normalized = validate_session_id(value)
        except ValueError as exc:
            raise StorageError(error_code) from exc
        if normalized != value or not value.startswith("boot-"):
            raise StorageError(error_code)
        return value

    @staticmethod
    def _boot_record_from_row(row: tuple[Any, ...]) -> BootRecord:
        boot_id = Storage._validate_boot_id(row[0], "recovery_required")
        pid, started_at, ended_at, clean_shutdown = row[1:]
        if type(pid) is not int or pid <= 0:
            raise StorageError("recovery_required")
        if type(started_at) is not int or started_at < 0:
            raise StorageError("recovery_required")
        if ended_at is not None and (type(ended_at) is not int or ended_at < 0):
            raise StorageError("recovery_required")
        if type(clean_shutdown) is not int or clean_shutdown not in {0, 1}:
            raise StorageError("recovery_required")
        return BootRecord(
            boot_id=boot_id,
            pid=pid,
            started_at=started_at,
            ended_at=ended_at,
            clean_shutdown=bool(clean_shutdown),
        )

    def _require_active_boot(
        self, conn: sqlite3.Connection, boot_id: str, error_code: str
    ) -> None:
        """Require the presented boot to be the latest active generation."""
        boot_id = self._validate_boot_id(boot_id, error_code)
        row = conn.execute(
            "SELECT boot_id, pid, started_at, ended_at, clean_shutdown "
            "FROM gateway_boots ORDER BY rowid DESC LIMIT 1"
        ).fetchone()
        if row is None:
            raise StorageError(error_code)
        record = self._boot_record_from_row(row)
        if (
            record.boot_id != boot_id
            or record.ended_at is not None
            or record.clean_shutdown
        ):
            raise StorageError(error_code)

    def register_boot(self, boot_id: str, pid: int, started_at: int) -> None:
        """Register one open boot while the caller holds exclusive ownership."""
        boot_id = self._validate_boot_id(boot_id, "recovery_required")
        if type(pid) is not int or pid <= 0:
            raise StorageError("recovery_required")
        started_at = self._validate_timestamp(started_at, "recovery_required")
        with self._immediate() as conn:
            try:
                conn.execute(
                    "INSERT INTO gateway_boots "
                    "(boot_id, pid, started_at, ended_at, clean_shutdown) "
                    "VALUES (?, ?, ?, NULL, 0)",
                    (boot_id, pid, started_at),
                )
            except sqlite3.IntegrityError as exc:
                raise StorageError("recovery_required") from exc

    def finish_boot(self, boot_id: str, ended_at: int, *, clean_shutdown: bool) -> None:
        """Close one open boot once, before the caller releases its lock."""
        boot_id = self._validate_boot_id(boot_id, "recovery_required")
        ended_at = self._validate_timestamp(ended_at, "recovery_required")
        if not isinstance(clean_shutdown, bool):
            raise StorageError("recovery_required")
        with self._immediate() as conn:
            cursor = conn.execute(
                "UPDATE gateway_boots SET ended_at = ?, clean_shutdown = ? "
                "WHERE boot_id = ? AND ended_at IS NULL",
                (ended_at, int(clean_shutdown), boot_id),
            )
            if cursor.rowcount != 1:
                raise StorageError("recovery_required")

    def last_boot(self) -> BootRecord | None:
        """Return the newest persistent boot record for redacted diagnosis."""
        row = self._require_conn()
        record = row.execute(
            "SELECT boot_id, pid, started_at, ended_at, clean_shutdown "
            "FROM gateway_boots ORDER BY rowid DESC LIMIT 1"
        ).fetchone()
        return None if record is None else self._boot_record_from_row(record)

    def recovery_pending(self) -> bool:
        """Read the validated recovery blocker without changing it."""
        conn = self._require_conn()
        record = conn.execute(
            "SELECT value FROM gateway_state WHERE key = 'recovery_pending'"
        ).fetchone()
        value: object = None if record is None else record[0]
        if not isinstance(value, str) or value not in {"0", "1"}:
            raise StorageError("recovery_required")
        return value == "1"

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
        """Verify ID, key, and owner against the canonical stored row."""
        current = self._require_current(principal)
        conn = self._require_conn()
        row = self._session_by_id_row(conn, session.session_id)
        if row is None:
            raise StorageError("invalid_session")
        stored_key = SessionKey(
            account=row[1], channel=row[2], conversation=row[3], topic=row[4]
        )
        if stored_key != session.key or row[8] != session.owner_principal:
            raise IdentityError("scope_denied")
        self._authorize_session_row(current, row)

    # --- Global pause state (persisted, survives restarts) ---

    def is_paused(self) -> bool:
        """Read the canonical pause flag, rejecting unknown values."""
        conn = self._require_conn()
        row = conn.execute(
            "SELECT value FROM gateway_state WHERE key = 'paused'"
        ).fetchone()
        if row is None or row[0] == "0":
            return False
        if row[0] == "1":
            return True
        raise StorageError("pause_state_conflict")

    def _pause_epoch(self, conn: sqlite3.Connection) -> int:
        row = conn.execute(
            "SELECT value FROM gateway_state WHERE key = 'pause_epoch'"
        ).fetchone()
        if row is None:
            raise StorageError("pause_state_conflict")
        value = row[0]
        if (
            not isinstance(value, str)
            or not value.isascii()
            or not value.isdigit()
            or (len(value) > 1 and value.startswith("0"))
        ):
            raise StorageError("pause_state_conflict")
        return int(value)

    def _require_pause_principal(self, principal: PrincipalRef) -> PrincipalRef:
        current = self._require_current(principal)
        if current.role not in {"owner", "admin"}:
            raise IdentityError("scope_denied")
        return current

    @staticmethod
    def _fence_normal_work(conn: sqlite3.Connection, finished_at: int) -> None:
        """Invalidate queued and running normal work in the pause transaction."""
        Storage._validate_timestamp(finished_at, "pause_state_conflict")
        conn.execute(
            "UPDATE queue_items SET state = 'discarded', finished_at = ?, "
            "error_code = 'gateway_paused' WHERE state = 'queued' "
            "AND lane = 'normal' AND dispatch_started = 0 AND boot_id IS NULL "
            "AND started_at IS NULL AND finished_at IS NULL AND error_code IS NULL",
            (finished_at,),
        )
        conn.execute(
            "UPDATE queue_items SET state = 'failed', finished_at = ?, "
            "error_code = 'outcome_unknown' WHERE state = 'running' "
            "AND lane = 'normal' AND dispatch_started = 1 "
            "AND started_at IS NOT NULL AND boot_id IS NOT NULL "
            "AND finished_at IS NULL AND error_code IS NULL",
            (finished_at,),
        )

    def set_paused(
        self, paused: bool, principal: PrincipalRef, *, paused_at: int = 0
    ) -> int:
        """Set pause/epoch and atomically fence queued and running normal work."""
        if not isinstance(paused, bool):
            raise StorageError("pause_state_conflict")
        valid_paused_at = self._validate_timestamp(paused_at, "pause_state_conflict")
        with self._immediate() as conn:
            self._require_pause_principal(principal)
            epoch = self._pause_epoch(conn)
            if paused:
                epoch += 1
                conn.execute(
                    "INSERT INTO gateway_state (key, value) "
                    "VALUES ('pause_epoch', ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (str(epoch),),
                )
                self._fence_normal_work(conn, valid_paused_at)
            conn.execute(
                "INSERT INTO gateway_state (key, value) VALUES ('paused', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                ("1" if paused else "0",),
            )
            return epoch

    @staticmethod
    def _validate_pause_digest(value: object) -> str:
        if (
            not isinstance(value, str)
            or len(value) != 64
            or any(character not in "0123456789abcdef" for character in value)
        ):
            raise StorageError("legacy_pause_conflict")
        return value

    def _legacy_pause_state(
        self, conn: sqlite3.Connection
    ) -> tuple[str, str | None, str | None]:
        rows = conn.execute(
            "SELECT key, value FROM gateway_state WHERE key IN "
            "('legacy_pause_migrated', 'legacy_pause_original_sha256', "
            "'legacy_pause_cleaned_sha256')"
        ).fetchall()
        values = {row[0]: row[1] for row in rows}
        marker = values.get("legacy_pause_migrated")
        original = values.get("legacy_pause_original_sha256")
        cleaned = values.get("legacy_pause_cleaned_sha256")
        if marker not in {"0", "1", "cleanup_pending"}:
            raise StorageError("legacy_pause_conflict")
        if marker == "cleanup_pending":
            return (
                marker,
                self._validate_pause_digest(original),
                self._validate_pause_digest(cleaned),
            )
        if original is not None or cleaned is not None:
            raise StorageError("legacy_pause_conflict")
        return marker, None, None

    def legacy_pause_migration_state(
        self, principal: PrincipalRef
    ) -> tuple[str, str | None, str | None]:
        """Read validated legacy marker and optional cleanup digests."""
        self._require_pause_principal(principal)
        return self._legacy_pause_state(self._require_conn())

    def begin_legacy_pause_migration(
        self,
        principal: PrincipalRef,
        paused: bool,
        original_sha256: str | None,
        cleaned_sha256: str | None,
    ) -> None:
        """Take over legacy pause and persist cleanup state in one commit."""
        if not isinstance(paused, bool):
            raise StorageError("legacy_pause_conflict")
        with self._immediate() as conn:
            self._require_pause_principal(principal)
            marker, _, _ = self._legacy_pause_state(conn)
            if marker != "0":
                raise StorageError("legacy_pause_conflict")
            if original_sha256 is None:
                if cleaned_sha256 is not None:
                    raise StorageError("legacy_pause_conflict")
                cursor = conn.execute(
                    "UPDATE gateway_state SET value = '1' "
                    "WHERE key = 'legacy_pause_migrated' AND value = '0'"
                )
                if cursor.rowcount != 1:
                    raise StorageError("legacy_pause_conflict")
                return
            original = self._validate_pause_digest(original_sha256)
            cleaned = self._validate_pause_digest(cleaned_sha256)
            effective_pause = self.is_paused() or paused
            conn.execute(
                "INSERT INTO gateway_state (key, value) VALUES ('paused', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                ("1" if effective_pause else "0",),
            )
            if effective_pause:
                self._fence_normal_work(conn, 0)
            cursor = conn.execute(
                "UPDATE gateway_state SET value = 'cleanup_pending' "
                "WHERE key = 'legacy_pause_migrated' AND value = '0'"
            )
            if cursor.rowcount != 1:
                raise StorageError("legacy_pause_conflict")
            conn.execute(
                "INSERT INTO gateway_state (key, value) "
                "VALUES ('legacy_pause_original_sha256', ?), "
                "('legacy_pause_cleaned_sha256', ?)",
                (original, cleaned),
            )

    def complete_legacy_pause_migration(self, principal: PrincipalRef) -> None:
        """Mark cleanup complete and delete both digests in one commit."""
        with self._immediate() as conn:
            self._require_pause_principal(principal)
            marker, _, _ = self._legacy_pause_state(conn)
            if marker != "cleanup_pending":
                raise StorageError("legacy_pause_conflict")
            cursor = conn.execute(
                "UPDATE gateway_state SET value = '1' "
                "WHERE key = 'legacy_pause_migrated' AND value = 'cleanup_pending'"
            )
            if cursor.rowcount != 1:
                raise StorageError("legacy_pause_conflict")
            conn.execute(
                "DELETE FROM gateway_state WHERE key IN "
                "('legacy_pause_original_sha256', 'legacy_pause_cleaned_sha256')"
            )

    # --- Session management ---

    @staticmethod
    def _session_record_from_row(row: tuple[Any, ...]) -> SessionRecord:
        return SessionRecord(
            session_id=row[0],
            key=SessionKey(
                account=row[1], channel=row[2], conversation=row[3], topic=row[4]
            ),
            session_type=row[5],
            parent_session_id=row[6],
            provenance=row[7],
            owner_principal=row[8],
            created_at=row[9],
            updated_at=row[10],
        )

    def _session_access_row(
        self, conn: sqlite3.Connection, session: SessionKey
    ) -> tuple[Any, ...] | None:
        row: tuple[Any, ...] | None = conn.execute(
            "SELECT s.session_id, s.account, s.channel, s.conversation, s.topic, "
            "s.session_type, s.parent_session_id, s.provenance, s.owner_principal, "
            "s.created_at, s.updated_at, op.owner_scope, op.revoked_at "
            "FROM sessions s "
            "LEFT JOIN principals op ON op.principal_id = s.owner_principal "
            "WHERE s.account = ? AND s.channel = ? "
            "AND s.conversation = ? AND s.topic = ?",
            (session.account, session.channel, session.conversation, session.topic),
        ).fetchone()
        return row

    def _session_by_id_row(
        self, conn: sqlite3.Connection, session_id: str
    ) -> tuple[Any, ...] | None:
        row: tuple[Any, ...] | None = conn.execute(
            "SELECT s.session_id, s.account, s.channel, s.conversation, s.topic, "
            "s.session_type, s.parent_session_id, s.provenance, s.owner_principal, "
            "s.created_at, s.updated_at, op.owner_scope, op.revoked_at "
            "FROM sessions s "
            "LEFT JOIN principals op ON op.principal_id = s.owner_principal "
            "WHERE s.session_id = ?",
            (session_id,),
        ).fetchone()
        return row

    def _authorize_session_row(
        self, current: PrincipalRef, row: tuple[Any, ...]
    ) -> None:
        if row[0] is None:
            raise StorageError("invalid_session")
        self._authorize_owner(current, row[8])

    @staticmethod
    def _validate_session_key(session: SessionKey) -> None:
        try:
            for value in (session.account, session.channel, session.conversation):
                validate_identity_component(value)
            if session.topic:
                validate_identity_component(session.topic)
            elif not isinstance(session.topic, str):
                raise IdentityError("invalid_owner_scope")
        except IdentityError as exc:
            raise StorageError("invalid_session") from exc

    @staticmethod
    def _validate_timestamp(value: object, error_code: str) -> int:
        if type(value) is not int or value < 0:
            raise StorageError(error_code)
        return value

    def ensure_session(
        self,
        session: SessionKey,
        principal: PrincipalRef,
        created_at: int = 0,
        session_type: str = "primary",
        parent_session_id: str | None = None,
        provenance: str = "owner",
    ) -> SessionRecord:
        """Create or reuse a session and return its stable stored metadata."""
        self._validate_session_key(session)
        with self._immediate() as conn:
            current = self._require_current(principal)
            row = self._session_access_row(conn, session)
            if row is not None:
                self._authorize_session_row(current, row)
                return self._session_record_from_row(row)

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
            self._validate_timestamp(created_at, "invalid_session")
            if session_type not in {"primary", "side", "fork"}:
                raise StorageError("invalid_session")
            if provenance not in {"owner", "agent", "untrusted", "system"}:
                raise StorageError("invalid_session")
            if parent_session_id is not None:
                try:
                    normalized_parent = validate_session_id(parent_session_id)
                except ValueError as exc:
                    raise StorageError("invalid_session") from exc
                if normalized_parent != parent_session_id:
                    raise StorageError("invalid_session")
                parent = self._session_by_id_row(conn, parent_session_id)
                if parent is None:
                    raise StorageError("invalid_session")
                self._authorize_session_row(current, parent)

            session_id = self._new_id("sess", "invalid_session")
            try:
                conn.execute(
                    "INSERT INTO sessions "
                    "(session_id, account, channel, conversation, topic, "
                    "session_type, parent_session_id, provenance, owner_principal, "
                    "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        session_id,
                        session.account,
                        session.channel,
                        session.conversation,
                        session.topic,
                        session_type,
                        parent_session_id,
                        provenance,
                        current.principal_id,
                        created_at,
                        created_at,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise StorageError("duplicate_session") from exc
            return SessionRecord(
                session_id=session_id,
                key=session,
                session_type=session_type,
                parent_session_id=parent_session_id,
                provenance=provenance,
                owner_principal=current.principal_id,
                created_at=created_at,
                updated_at=created_at,
            )

    def get_session(
        self, session_id: str, principal: PrincipalRef
    ) -> SessionRecord:
        """Return one existing session only after exact owner-scope checks."""
        session_id = self._existing_id(session_id, "invalid_session")
        current = self._require_current(principal)
        row = self._session_by_id_row(self._require_conn(), session_id)
        if row is None:
            raise StorageError("invalid_session")
        self._authorize_session_row(current, row)
        return self._session_record_from_row(row)

    def list_sessions(self, principal: PrincipalRef) -> list[SessionKey]:
        """List only active owned sessions in the caller's scope in SQL."""
        current = self._require_current(principal)
        conn = self._require_conn()
        rows = conn.execute(
            "SELECT s.account, s.channel, s.conversation, s.topic "
            "FROM sessions s "
            "JOIN principals op ON op.principal_id = s.owner_principal "
            "AND op.owner_scope = ? AND op.revoked_at IS NULL "
            "WHERE s.session_id IS NOT NULL",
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
            "m.sender, m.content, m.role, m.provenance, m.turn_id, m.seq, "
            "m.session_id, s.session_id AS joined_session_id, s.owner_principal, "
            "op.owner_scope, op.revoked_at "
            "FROM messages m "
            "LEFT JOIN sessions s ON s.session_id = m.session_id "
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
            role=row[7],
            provenance=row[8],
            turn_id=row[9],
        )

    @staticmethod
    def _message_key_from_row(row: tuple[Any, ...]) -> SessionKey:
        return SessionKey(
            account=row[1], channel=row[2], conversation=row[3], topic=row[4]
        )

    def _authorize_message_row(
        self, current: PrincipalRef, row: tuple[Any, ...]
    ) -> None:
        if row[12] is None:
            raise StorageError("invalid_session")
        self._authorize_owner(current, row[13])

    def _validate_message(self, message: IncomingMessage, *, inbound: bool) -> None:
        if not isinstance(message, IncomingMessage):
            raise StorageError("invalid_message")
        try:
            normalized_id = validate_session_id(message.message_id)
            validate_identity_component(message.sender)
        except (IdentityError, ValueError) as exc:
            raise StorageError("invalid_message") from exc
        if normalized_id != message.message_id:
            raise StorageError("invalid_message")
        if not isinstance(message.content, str):
            raise StorageError("invalid_message")
        if message.role not in {"user", "assistant", "tool", "system"}:
            raise StorageError("invalid_message")
        if message.provenance not in {"owner", "agent", "untrusted", "system"}:
            raise StorageError("invalid_message")
        self._validate_session_key(message.session)
        if inbound and (message.role != "user" or message.turn_id is not None):
            raise StorageError("invalid_message")

    def _allocate_message_seq(self, conn: sqlite3.Connection) -> int:
        next_seq = self._read_next_message_seq(conn)
        if next_seq <= self._max_message_seq(conn):
            raise StorageError("sequence_conflict")
        row = conn.execute(
            "UPDATE gateway_state "
            "SET value = CAST(CAST(value AS INTEGER) + 1 AS TEXT) "
            "WHERE key = 'next_message_seq' AND value = ? "
            "RETURNING CAST(value AS INTEGER) - 1",
            (str(next_seq),),
        ).fetchone()
        if row is None or type(row[0]) is not int:
            raise StorageError("sequence_conflict")
        return row[0]

    @staticmethod
    def _insert_message(
        conn: sqlite3.Connection,
        message: IncomingMessage,
        session_id: str,
        seq: int,
        created_at: int,
    ) -> None:
        conn.execute(
            "INSERT INTO messages "
            "(message_id, account, channel, conversation, topic, sender, content, "
            "created_at, session_id, seq, role, turn_id, provenance) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                message.message_id,
                message.session.account,
                message.session.channel,
                message.session.conversation,
                message.session.topic,
                message.sender,
                message.content,
                created_at,
                session_id,
                seq,
                message.role,
                message.turn_id,
                message.provenance,
            ),
        )

    def _accept_message(
        self,
        conn: sqlite3.Connection,
        message: IncomingMessage,
        current: PrincipalRef,
        created_at: int,
    ) -> tuple[bool, int]:
        """Internal unit-of-work helper; the caller owns the transaction."""
        self._validate_message(message, inbound=True)
        self._validate_timestamp(created_at, "invalid_message")
        session_row = self._session_access_row(conn, message.session)
        if session_row is None:
            raise StorageError("invalid_session")
        self._authorize_session_row(current, session_row)
        session_id = session_row[0]

        existing = self._message_access_row(conn, message.message_id)
        if existing is not None:
            self._authorize_message_row(current, existing)
            if (
                existing[11] == session_id
                and self._message_key_from_row(existing) == message.session
            ):
                existing_seq = existing[10]
                if type(existing_seq) is not int or existing_seq < 1:
                    raise StorageError("sequence_conflict")
                return False, existing_seq
            raise StorageError("duplicate_message")

        seq = self._allocate_message_seq(conn)
        try:
            self._insert_message(conn, message, session_id, seq, created_at)
        except sqlite3.IntegrityError as exc:
            raise StorageError("invalid_message") from exc
        return True, seq

    def accept_message(
        self,
        message: IncomingMessage,
        principal: PrincipalRef,
        created_at: int = 0,
    ) -> tuple[bool, int]:
        """Deduplicate and insert with one atomic global sequence allocation."""
        with self._immediate() as conn:
            current = self._require_current(principal)
            return self._accept_message(conn, message, current, created_at)

    # --- Queue persistence units of work; dispatch belongs to SessionScheduler ---

    @staticmethod
    def _queue_columns() -> str:
        return (
            "queue_id, session_id, message_id, lane, state, enqueued_at, "
            "dispatch_started, started_at, finished_at, boot_id, error_code"
        )

    @staticmethod
    def _candidate_queue_columns() -> str:
        return (
            "q.queue_id, q.session_id, q.message_id, q.lane, q.state, "
            "q.enqueued_at, q.dispatch_started, q.started_at, q.finished_at, "
            "q.boot_id, q.error_code"
        )

    @staticmethod
    def _validate_lane(value: object) -> str:
        if not isinstance(value, str) or value not in {"normal", "control"}:
            raise StorageError("invalid_queue")
        return value

    @staticmethod
    def _validate_queue_error(value: object) -> str | None:
        if value is None:
            return None
        try:
            return validate_identity_component(value)
        except IdentityError as exc:
            raise StorageError("invalid_queue") from exc

    def _queue_row(
        self, conn: sqlite3.Connection, queue_id: str
    ) -> tuple[Any, ...] | None:
        row: tuple[Any, ...] | None = conn.execute(
            f"SELECT {self._queue_columns()} FROM queue_items WHERE queue_id = ?",
            (queue_id,),
        ).fetchone()
        return row

    @classmethod
    def _queue_item_from_row(cls, row: tuple[Any, ...]) -> QueueItem:
        queue_id = cls._existing_id(row[0], "invalid_queue")
        session_id = cls._existing_id(row[1], "invalid_session")
        message_id = cls._existing_id(row[2], "invalid_message")
        lane = cls._validate_lane(row[3])
        state = row[4]
        if state not in {"queued", "running", "done", "failed", "discarded"}:
            raise StorageError("queue_state_conflict")
        enqueued_at = cls._validate_timestamp(row[5], "invalid_queue")
        dispatch = row[6]
        if type(dispatch) is not int or dispatch not in {0, 1}:
            raise StorageError("queue_state_conflict")
        started_at = (
            None
            if row[7] is None
            else cls._validate_timestamp(row[7], "queue_state_conflict")
        )
        finished_at = (
            None
            if row[8] is None
            else cls._validate_timestamp(row[8], "queue_state_conflict")
        )
        boot_id = (
            None
            if row[9] is None
            else cls._validate_boot_id(row[9], "queue_state_conflict")
        )
        error_code = cls._validate_queue_error(row[10])
        if state == "queued" and (
            dispatch != 0
            or started_at is not None
            or finished_at is not None
            or boot_id is not None
            or error_code is not None
        ):
            raise StorageError("queue_state_conflict")
        if state == "running" and (
            dispatch != 1
            or started_at is None
            or finished_at is not None
            or boot_id is None
            or error_code is not None
        ):
            raise StorageError("queue_state_conflict")
        if state in {"done", "failed", "discarded"} and (
            finished_at is None
            or (dispatch == 1 and (started_at is None or boot_id is None))
            or (dispatch == 0 and (started_at is not None or boot_id is not None))
        ):
            raise StorageError("queue_state_conflict")
        return QueueItem(
            queue_id=queue_id,
            session_id=session_id,
            message_id=message_id,
            lane=lane,
            state=state,
            enqueued_at=enqueued_at,
            dispatch_started=dispatch,
            started_at=started_at,
            finished_at=finished_at,
            boot_id=boot_id,
            error_code=error_code,
        )

    def _require_queue_item(
        self, conn: sqlite3.Connection, queue_id: str, current: PrincipalRef
    ) -> QueueItem:
        row = self._queue_row(conn, queue_id)
        if row is None:
            raise StorageError("invalid_queue")
        item = self._queue_item_from_row(row)
        session_row = self._session_by_id_row(conn, item.session_id)
        if session_row is None:
            raise StorageError("invalid_session")
        self._authorize_session_row(current, session_row)
        return item

    @staticmethod
    def _check_queue_capacity(
        conn: sqlite3.Connection,
        session_id: str,
        lane: str,
        max_depth: int,
    ) -> None:
        if type(max_depth) is not int or not 1 <= max_depth <= 1024:
            raise StorageError("invalid_limit")
        if lane == "control":
            return
        count = conn.execute(
            "SELECT COUNT(*) FROM queue_items WHERE session_id = ? AND lane = ? "
            "AND state IN ('queued', 'running')",
            (session_id, lane),
        ).fetchone()[0]
        if type(count) is not int or count < 0:
            raise StorageError("queue_state_conflict")
        if count >= max_depth:
            raise StorageError("queue_full")

    def _insert_queue_item(
        self,
        conn: sqlite3.Connection,
        item_session_id: str,
        message_id: str,
        lane: str,
        current: PrincipalRef,
        enqueued_at: int,
        max_depth: int,
    ) -> QueueItem:
        item_session_id = self._existing_id(item_session_id, "invalid_session")
        message_id = self._existing_id(message_id, "invalid_message")
        lane = self._validate_lane(lane)
        enqueued_at = self._validate_timestamp(enqueued_at, "invalid_queue")
        session_row = self._session_by_id_row(conn, item_session_id)
        if session_row is None:
            raise StorageError("invalid_session")
        self._authorize_session_row(current, session_row)
        session = self._session_record_from_row(session_row)
        message_row = self._message_access_row(conn, message_id)
        if message_row is None:
            raise StorageError("invalid_message")
        self._authorize_message_row(current, message_row)
        if (
            message_row[11] != item_session_id
            or self._message_key_from_row(message_row) != session.key
            or message_row[7] != "user"
            or message_row[9] is not None
        ):
            raise StorageError("invalid_message")
        duplicate = conn.execute(
            "SELECT 1 FROM queue_items WHERE session_id = ? AND message_id = ?",
            (item_session_id, message_id),
        ).fetchone()
        if duplicate is not None:
            raise StorageError("duplicate_message")
        self._check_queue_capacity(conn, item_session_id, lane, max_depth)
        queue_id = self._new_id("queue", "invalid_queue")
        try:
            conn.execute(
                "INSERT INTO queue_items "
                "(queue_id, dispatch_started, session_id, message_id, lane, "
                "state, enqueued_at) VALUES (?, 0, ?, ?, ?, 'queued', ?)",
                (queue_id, item_session_id, message_id, lane, enqueued_at),
            )
        except sqlite3.IntegrityError as exc:
            raise StorageError("invalid_queue") from exc
        return self._require_queue_item(conn, queue_id, current)

    def insert_queue_item(
        self,
        item_session_id: str,
        message_id: str,
        lane: str,
        principal: PrincipalRef,
        enqueued_at: int,
        max_depth: int,
    ) -> QueueItem:
        """Insert one already accepted user message in a short transaction."""
        with self._immediate() as conn:
            current = self._require_current(principal)
            return self._insert_queue_item(
                conn,
                item_session_id,
                message_id,
                lane,
                current,
                enqueued_at,
                max_depth,
            )

    def submit_queue_item(
        self,
        session_id: str,
        message: IncomingMessage,
        lane: str,
        principal: PrincipalRef,
        enqueued_at: int,
        max_depth: int,
    ) -> QueueItem | None:
        """Accept/deduplicate a message and enqueue it in one immediate UoW."""
        session_id = self._existing_id(session_id, "invalid_session")
        lane = self._validate_lane(lane)
        self._validate_message(message, inbound=True)
        enqueued_at = self._validate_timestamp(enqueued_at, "invalid_message")
        if type(max_depth) is not int or not 1 <= max_depth <= 1024:
            raise StorageError("invalid_limit")
        with self._immediate() as conn:
            current = self._require_current(principal)
            session_row = self._session_by_id_row(conn, session_id)
            if session_row is None:
                raise StorageError("invalid_session")
            self._authorize_session_row(current, session_row)
            if self._session_record_from_row(session_row).key != message.session:
                raise StorageError("invalid_session")
            if lane == "normal" and self.is_paused():
                raise StorageError("gateway_paused")
            accepted, _ = self._accept_message(
                conn, message, current, enqueued_at
            )
            if not accepted:
                return None
            return self._insert_queue_item(
                conn,
                session_id,
                message.message_id,
                lane,
                current,
                enqueued_at,
                max_depth,
            )

    def next_queue_item(
        self, session_id: str, lane: str, principal: PrincipalRef
    ) -> QueueItem | None:
        """Read the oldest queued item in one authorized session and lane."""
        session_id = self._existing_id(session_id, "invalid_session")
        lane = self._validate_lane(lane)
        current = self._require_current(principal)
        conn = self._require_conn()
        session_row = self._session_by_id_row(conn, session_id)
        if session_row is None:
            raise StorageError("invalid_session")
        self._authorize_session_row(current, session_row)
        row = conn.execute(
            f"SELECT {self._queue_columns()} FROM queue_items "
            "WHERE session_id = ? AND lane = ? AND state = 'queued' "
            "ORDER BY enqueued_at, queue_id LIMIT 1",
            (session_id, lane),
        ).fetchone()
        return None if row is None else self._queue_item_from_row(row)

    def claim_next_queue_item(
        self,
        active_session_ids: set[str],
        principal: PrincipalRef,
        boot_id: str,
        started_at: int,
        after_session_id: str | None,
    ) -> QueueItem | None:
        """Claim control-first or rotating normal work with one scoped CAS."""
        if not isinstance(active_session_ids, set):
            raise StorageError("invalid_session")
        active = sorted(
            self._existing_id(value, "invalid_session")
            for value in active_session_ids
        )
        boot_id = self._validate_boot_id(boot_id, "recovery_required")
        started_at = self._validate_timestamp(started_at, "invalid_queue")
        if after_session_id is not None:
            after_session_id = self._existing_id(
                after_session_id, "invalid_session"
            )
        with self._immediate() as conn:
            current = self._require_current(principal)
            self._require_active_boot(conn, boot_id, "recovery_required")
            placeholders = ",".join("?" for _ in active)
            active_sql = (
                f" AND q.session_id NOT IN ({placeholders})" if active else ""
            )
            running_sql = (
                " AND NOT EXISTS (SELECT 1 FROM queue_items running_q "
                "WHERE running_q.session_id = q.session_id "
                "AND running_q.state = 'running')"
            )
            parameters: list[Any] = [current.owner_scope, *active]

            def candidate(
                lane: str, session_id: str | None = None
            ) -> QueueItem | None:
                session_sql = (
                    " AND q.session_id = ?" if session_id is not None else ""
                )
                query_parameters: list[Any] = [
                    current.owner_scope,
                    lane,
                    *active,
                ]
                if session_id is not None:
                    query_parameters.append(session_id)
                row = conn.execute(
                    f"SELECT {self._candidate_queue_columns()} FROM queue_items q "
                    "JOIN sessions s ON s.session_id = q.session_id "
                    "JOIN principals op ON op.principal_id = s.owner_principal "
                    "AND op.owner_scope = ? AND op.revoked_at IS NULL "
                    f"WHERE q.lane = ? AND q.state = 'queued' "
                    f"AND q.dispatch_started = 0 AND q.boot_id IS NULL{running_sql}"
                    f"{active_sql}{session_sql} "
                    "ORDER BY q.enqueued_at, q.queue_id LIMIT 1",
                    query_parameters,
                ).fetchone()
                if row is None:
                    return None
                item = self._queue_item_from_row(row)
                session_row = self._session_by_id_row(conn, item.session_id)
                if session_row is None:
                    raise StorageError("invalid_session")
                self._authorize_session_row(current, session_row)
                return item

            item = candidate("control")
            if item is None and not self.is_paused():
                rows = conn.execute(
                    "SELECT q.session_id, MIN(q.enqueued_at) AS first_enqueued "
                    "FROM queue_items q "
                    "JOIN sessions s ON s.session_id = q.session_id "
                    "JOIN principals op ON op.principal_id = s.owner_principal "
                    "AND op.owner_scope = ? AND op.revoked_at IS NULL "
                    "WHERE q.lane = 'normal' AND q.state = 'queued' "
                    "AND q.dispatch_started = 0 AND q.boot_id IS NULL"
                    f"{running_sql}{active_sql} GROUP BY q.session_id "
                    "ORDER BY first_enqueued, q.session_id",
                    parameters,
                ).fetchall()
                session_ids = [
                    self._existing_id(row[0], "invalid_session") for row in rows
                ]
                if session_ids:
                    start = 0
                    if (
                        after_session_id is not None
                        and after_session_id in session_ids
                    ):
                        start = (session_ids.index(after_session_id) + 1) % len(
                            session_ids
                        )
                    ordered = session_ids[start:] + session_ids[:start]
                    for candidate_session_id in ordered:
                        item = candidate("normal", candidate_session_id)
                        if item is not None:
                            break
            if item is None:
                return None
            cursor = conn.execute(
                "UPDATE queue_items SET state = 'running', dispatch_started = 1, "
                "started_at = ?, boot_id = ? WHERE queue_id = ? "
                "AND state = 'queued' AND dispatch_started = 0 AND boot_id IS NULL",
                (started_at, boot_id, item.queue_id),
            )
            if cursor.rowcount != 1:
                raise StorageError("queue_state_conflict")
            return self._require_queue_item(conn, item.queue_id, current)

    def assert_queue_runnable(
        self, queue_id: str, principal: PrincipalRef, boot_id: str
    ) -> None:
        """Recheck normal queue state, generation, and pause before model entry."""
        queue_id = self._existing_id(queue_id, "invalid_queue")
        boot_id = self._validate_boot_id(boot_id, "recovery_required")
        with self._immediate() as conn:
            current = self._require_current(principal)
            item = self._require_queue_item(conn, queue_id, current)
            if (
                item.lane != "normal"
                or item.state != "running"
                or item.boot_id != boot_id
            ):
                raise StorageError("queue_state_conflict")
            self._require_active_boot(conn, boot_id, "recovery_required")
            if self.is_paused():
                raise StorageError("gateway_paused")

    def set_queue_item_state(
        self,
        queue_id: str,
        state: str,
        principal: PrincipalRef,
        *,
        boot_id: str | None = None,
        error_code: str | None = None,
        finished_at: int = 0,
    ) -> QueueItem:
        """Terminally complete one running item without an open turn."""
        queue_id = self._existing_id(queue_id, "invalid_queue")
        if not isinstance(state, str) or state not in {
            "done",
            "failed",
            "discarded",
        }:
            raise StorageError("queue_state_conflict")
        finished_at = self._validate_timestamp(finished_at, "invalid_queue")
        if boot_id is not None:
            boot_id = self._validate_boot_id(boot_id, "invalid_queue")
        error_code = self._validate_queue_error(error_code)
        with self._immediate() as conn:
            current = self._require_current(principal)
            item = self._require_queue_item(conn, queue_id, current)
            if item.state != "running" or (
                boot_id is not None and item.boot_id != boot_id
            ):
                raise StorageError("queue_state_conflict")
            if item.boot_id is None:
                raise StorageError("queue_state_conflict")
            if item.lane == "normal" and self.is_paused():
                raise StorageError("gateway_paused")
            self._require_active_boot(conn, item.boot_id, "recovery_required")
            open_turn = conn.execute(
                "SELECT 1 FROM messages m JOIN turns t ON t.turn_id = m.turn_id "
                "WHERE m.message_id = ? AND t.state = 'open' LIMIT 1",
                (item.message_id,),
            ).fetchone()
            if open_turn is not None:
                raise StorageError("queue_state_conflict")
            cursor = conn.execute(
                "UPDATE queue_items SET state = ?, finished_at = ?, error_code = ? "
                "WHERE queue_id = ? AND state = 'running' AND dispatch_started = 1",
                (state, finished_at, error_code, queue_id),
            )
            if cursor.rowcount != 1:
                raise StorageError("queue_state_conflict")
            return self._require_queue_item(conn, queue_id, current)

    def pending_count(self, session_id: str, principal: PrincipalRef) -> int:
        """Count queued plus running work in one authorized session."""
        session_id = self._existing_id(session_id, "invalid_session")
        current = self._require_current(principal)
        conn = self._require_conn()
        session_row = self._session_by_id_row(conn, session_id)
        if session_row is None:
            raise StorageError("invalid_session")
        self._authorize_session_row(current, session_row)
        count = conn.execute(
            "SELECT COUNT(*) FROM queue_items WHERE session_id = ? "
            "AND state IN ('queued', 'running')",
            (session_id,),
        ).fetchone()[0]
        if type(count) is not int or count < 0:
            raise StorageError("queue_state_conflict")
        return count

    def get_message(
        self, message_id: str, principal: PrincipalRef
    ) -> IncomingMessage | None:
        """Return a message only in scope; true orphans fail closed."""
        current = self._require_current(principal)
        conn = self._require_conn()
        row = self._message_access_row(conn, message_id)
        if row is None:
            return None
        if row[12] is None:
            raise StorageError("invalid_session")
        if row[13] is None or row[14] != current.owner_scope or row[15] is not None:
            return None
        owner = self.require_principal(row[13])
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
        try:
            orphan = conn.execute(
                "SELECT m.message_id FROM messages_fts f "
                "JOIN messages m ON m.rowid = f.rowid "
                "LEFT JOIN sessions s ON s.session_id = m.session_id "
                "WHERE messages_fts MATCH ? AND s.session_id IS NULL LIMIT 1",
                (query,),
            ).fetchone()
            if orphan is not None:
                raise StorageError("invalid_session")

            rows = conn.execute(
                "SELECT m.message_id, m.account, m.channel, m.conversation, m.topic, "
                "m.sender, m.content, m.role, m.provenance, m.turn_id "
                "FROM messages_fts f "
                "JOIN messages m ON m.rowid = f.rowid "
                "JOIN sessions s ON s.session_id = m.session_id "
                "JOIN principals op ON op.principal_id = s.owner_principal "
                "AND op.owner_scope = ? AND op.revoked_at IS NULL "
                "WHERE messages_fts MATCH ? LIMIT ?",
                (current.owner_scope, query, limit),
            ).fetchall()
        except StorageError:
            raise
        except sqlite3.Error as exc:
            raise StorageError("invalid_query") from exc
        return [self._message_from_row(row) for row in rows]

    # --- Turn persistence primitives; productive caller arrives in AP-2.7 ---

    @staticmethod
    def _existing_id(value: object, error_code: str) -> str:
        if not isinstance(value, str):
            raise StorageError(error_code)
        try:
            normalized = validate_session_id(value)
        except ValueError as exc:
            raise StorageError(error_code) from exc
        if normalized != value:
            raise StorageError(error_code)
        return value

    def _turn_row(
        self, conn: sqlite3.Connection, turn_id: str
    ) -> tuple[Any, ...] | None:
        row: tuple[Any, ...] | None = conn.execute(
            "SELECT turn_id, session_id, seq, state, started_at, ended_at, "
            "error_code, boot_id FROM turns WHERE turn_id = ?",
            (turn_id,),
        ).fetchone()
        return row

    def begin_turn(
        self,
        session_id: str,
        principal: PrincipalRef,
        boot_id: str | None,
        started_at: int,
        *,
        message_id: str,
        expected_content: str | None = None,
        queue_id: str | None = None,
    ) -> str:
        """Bind exactly one existing user message and open one session turn."""
        session_id = self._existing_id(session_id, "invalid_session")
        message_id = self._existing_id(message_id, "invalid_message")
        if expected_content is not None and not isinstance(expected_content, str):
            raise StorageError("invalid_message")
        if queue_id is not None:
            queue_id = self._existing_id(queue_id, "invalid_queue")
        self._validate_timestamp(started_at, "invalid_turn")
        valid_boot_id = (
            None if boot_id is None else self._validate_boot_id(boot_id, "invalid_turn")
        )
        with self._immediate() as conn:
            current = self._require_current(principal)
            session_row = self._session_by_id_row(conn, session_id)
            if session_row is None:
                raise StorageError("invalid_session")
            self._authorize_session_row(current, session_row)
            active = conn.execute(
                "SELECT 1 FROM turns WHERE session_id = ? AND state = 'open' LIMIT 1",
                (session_id,),
            ).fetchone()
            if active is not None:
                raise StorageError("turn_active")

            message_row = self._message_access_row(conn, message_id)
            if message_row is None:
                raise StorageError("invalid_message")
            self._authorize_message_row(current, message_row)
            if (
                message_row[11] != session_id
                or self._message_key_from_row(message_row)
                != self._session_record_from_row(session_row).key
                or message_row[7] != "user"
                or message_row[9] is not None
                or (
                    expected_content is not None
                    and message_row[6] != expected_content
                )
            ):
                raise StorageError("invalid_message")

            if queue_id is not None:
                if valid_boot_id is None:
                    raise StorageError("queue_state_conflict")
                item = self._require_queue_item(conn, queue_id, current)
                if (
                    item.lane != "normal"
                    or item.state != "running"
                    or item.session_id != session_id
                    or item.message_id != message_id
                    or item.boot_id != valid_boot_id
                ):
                    raise StorageError("queue_state_conflict")
                if self.is_paused():
                    raise StorageError("gateway_paused")
                self._require_active_boot(
                    conn, valid_boot_id, "recovery_required"
                )

            seq_row = conn.execute(
                "SELECT COALESCE(MAX(seq), 0) FROM turns WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            if type(seq_row[0]) is not int or seq_row[0] < 0:
                raise StorageError("sequence_conflict")
            turn_id = self._new_id("turn", "invalid_turn")
            try:
                conn.execute(
                    "INSERT INTO turns "
                    "(turn_id, session_id, seq, state, started_at, boot_id) "
                    "VALUES (?, ?, ?, 'open', ?, ?)",
                    (
                        turn_id,
                        session_id,
                        seq_row[0] + 1,
                        started_at,
                        valid_boot_id,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise StorageError("duplicate_turn") from exc
            cursor = conn.execute(
                "UPDATE messages SET turn_id = ? WHERE message_id = ? "
                "AND session_id = ? AND role = 'user' AND turn_id IS NULL",
                (turn_id, message_id, session_id),
            )
            if cursor.rowcount != 1:
                raise StorageError("invalid_message")
            return turn_id

    @staticmethod
    def _validate_terminal_state(
        state: object, ended_at: object, error_code: object
    ) -> tuple[str, int, str | None]:
        if not isinstance(state, str) or state not in {
            "completed",
            "aborted",
            "failed",
        }:
            raise StorageError("invalid_turn_state")
        valid_ended_at = Storage._validate_timestamp(ended_at, "invalid_turn_state")
        valid_error: str | None = None
        if error_code is not None:
            try:
                valid_error = validate_identity_component(error_code)
            except IdentityError as exc:
                raise StorageError("invalid_turn_state") from exc
        return state, valid_ended_at, valid_error

    def _finish_turn(
        self,
        conn: sqlite3.Connection,
        turn_id: str,
        current: PrincipalRef,
        state: str,
        ended_at: int,
        error_code: str | None,
    ) -> None:
        turn = self._turn_row(conn, turn_id)
        if turn is None:
            raise StorageError("invalid_turn")
        session_row = self._session_by_id_row(conn, turn[1])
        if session_row is None:
            raise StorageError("invalid_session")
        self._authorize_session_row(current, session_row)
        if turn[3] != "open":
            raise StorageError("turn_state_conflict")
        cursor = conn.execute(
            "UPDATE turns SET state = ?, ended_at = ?, error_code = ? "
            "WHERE turn_id = ? AND state = 'open'",
            (state, ended_at, error_code, turn_id),
        )
        if cursor.rowcount != 1:
            raise StorageError("turn_state_conflict")

    def finish_turn(
        self,
        turn_id: str,
        principal: PrincipalRef,
        state: str,
        ended_at: int,
        error_code: str | None = None,
    ) -> None:
        """Finish an open turn once, after rechecking its owner scope."""
        turn_id = self._existing_id(turn_id, "invalid_turn")
        valid_state, valid_ended_at, valid_error = self._validate_terminal_state(
            state, ended_at, error_code
        )
        with self._immediate() as conn:
            current = self._require_current(principal)
            self._finish_turn(
                conn,
                turn_id,
                current,
                valid_state,
                valid_ended_at,
                valid_error,
            )

    def record_turn(
        self,
        turn_id: str,
        session_id: str,
        messages: tuple[IncomingMessage, ...],
        principal: PrincipalRef,
        *,
        state: str | None = None,
        ended_at: int | None = None,
        error_code: str | None = None,
        queue_id: str | None = None,
        created_at: int | None = None,
    ) -> None:
        """Record assistant/tool rows and optional completion in one commit.

        Non-terminal rows require an injected ``created_at``. Terminal rows
        default their message timestamp to ``ended_at``.
        """
        turn_id = self._existing_id(turn_id, "invalid_turn")
        session_id = self._existing_id(session_id, "invalid_session")
        if not isinstance(messages, tuple):
            raise StorageError("invalid_message")
        if queue_id is not None:
            queue_id = self._existing_id(queue_id, "invalid_queue")
        valid_created_at = (
            None
            if created_at is None
            else self._validate_timestamp(created_at, "invalid_turn_state")
        )
        if state is None:
            if ended_at is not None or error_code is not None:
                raise StorageError("invalid_turn_state")
            valid_state: str | None = None
            valid_ended_at: int | None = None
            valid_error: str | None = None
        else:
            valid_state, valid_ended_at, valid_error = self._validate_terminal_state(
                state, ended_at, error_code
            )
        if queue_id is not None and valid_state is None:
            raise StorageError("invalid_turn_state")
        message_created_at = (
            valid_created_at if valid_created_at is not None else valid_ended_at
        )
        if message_created_at is None:
            if messages:
                raise StorageError("invalid_turn_state")
            message_created_at = 0

        with self._immediate() as conn:
            current = self._require_current(principal)
            session_row = self._session_by_id_row(conn, session_id)
            if session_row is None:
                raise StorageError("invalid_session")
            self._authorize_session_row(current, session_row)
            session = self._session_record_from_row(session_row)
            turn = self._turn_row(conn, turn_id)
            if turn is None:
                raise StorageError("invalid_turn")
            turn_session_row = self._session_by_id_row(conn, turn[1])
            if turn_session_row is None:
                raise StorageError("invalid_session")
            self._authorize_session_row(current, turn_session_row)
            if turn[1] != session_id:
                raise StorageError("invalid_turn")
            if turn[3] != "open":
                raise StorageError("turn_state_conflict")

            if queue_id is not None:
                if turn[7] is None:
                    raise StorageError("queue_state_conflict")
                turn_boot_id = turn[7]
                item = self._require_queue_item(conn, queue_id, current)
                user_rows = conn.execute(
                    "SELECT message_id FROM messages WHERE turn_id = ? "
                    "AND role = 'user'",
                    (turn_id,),
                ).fetchall()
                if len(user_rows) != 1:
                    raise StorageError("invalid_message")
                if (
                    item.lane != "normal"
                    or item.state != "running"
                    or item.session_id != session_id
                    or item.message_id != user_rows[0][0]
                    or item.boot_id != turn_boot_id
                ):
                    raise StorageError("queue_state_conflict")
                if self.is_paused():
                    raise StorageError("gateway_paused")
                self._require_active_boot(
                    conn, turn_boot_id, "recovery_required"
                )

            seen: set[str] = set()
            for message in messages:
                self._validate_message(message, inbound=False)
                if message.message_id in seen:
                    raise StorageError("duplicate_message")
                if (
                    message.role not in {"assistant", "tool"}
                    or message.turn_id != turn_id
                    or message.session != session.key
                ):
                    raise StorageError("invalid_message")
                seen.add(message.message_id)
                existing = self._message_access_row(conn, message.message_id)
                if existing is not None:
                    self._authorize_message_row(current, existing)
                    raise StorageError("duplicate_message")

            for message in messages:
                seq = self._allocate_message_seq(conn)
                try:
                    self._insert_message(
                        conn, message, session_id, seq, message_created_at
                    )
                except sqlite3.IntegrityError as exc:
                    raise StorageError("invalid_message") from exc

            if valid_state is not None:
                if valid_ended_at is None:
                    raise StorageError("invalid_turn_state")
                self._finish_turn(
                    conn,
                    turn_id,
                    current,
                    valid_state,
                    valid_ended_at,
                    valid_error,
                )
                if queue_id is not None:
                    queue_state = {
                        "completed": "done",
                        "aborted": "discarded",
                        "failed": "failed",
                    }[valid_state]
                    cursor = conn.execute(
                        "UPDATE queue_items SET state = ?, finished_at = ?, "
                        "error_code = ? WHERE queue_id = ? AND state = 'running' "
                        "AND dispatch_started = 1",
                        (
                            queue_state,
                            valid_ended_at,
                            valid_error,
                            queue_id,
                        ),
                    )
                    if cursor.rowcount != 1:
                        raise StorageError("queue_state_conflict")

    # --- Explicit legacy claim primitive; local UID/lock wiring is AP-2.6 ---

    def claim_legacy_sessions(
        self,
        principal: PrincipalRef,
        claimed_at: int = 0,
        *,
        lock_held: Callable[[], bool] | None = None,
    ) -> int:
        """Claim NULL-owner rows as an active owner, never adopting orphans.

        Only ``owner_principal`` and ``updated_at`` change; IDs and provenance
        remain stable, and already-owned or revoked-owned rows are untouched.
        Production callers supply a lock check inside this same transaction.
        """
        self._validate_timestamp(claimed_at, "invalid_session")
        if lock_held is not None and not callable(lock_held):
            raise StorageError("already_running")
        with self._immediate() as conn:
            if lock_held is not None and not lock_held():
                raise StorageError("already_running")
            current = self._require_current(principal)
            if current.role != "owner":
                raise IdentityError("scope_denied")
            cursor = conn.execute(
                "UPDATE sessions SET owner_principal = ?, updated_at = ? "
                "WHERE owner_principal IS NULL",
                (current.principal_id, claimed_at),
            )
            if lock_held is not None and not lock_held():
                raise StorageError("already_running")
            return cursor.rowcount

    def recover_incomplete(
        self,
        current_boot_id: str,
        recovered_at: int,
        *,
        lock_held: Callable[[], bool],
    ) -> RecoveryReport:
        """Recover proven dead work without replaying uncertain dispatch.

        The caller must hold the exclusive OS lock. Only unstarted queue rows
        from unclean predecessor boots are requeued. Started dispatches become
        ``failed/outcome_unknown`` and open turns become ``failed/boot_lost``.
        Every remaining active or contradictory ownership row blocks readiness.
        """
        current_boot_id = self._validate_boot_id(current_boot_id, "recovery_required")
        recovered_at = self._validate_timestamp(recovered_at, "recovery_required")
        if not callable(lock_held):
            raise StorageError("recovery_required")
        with self._immediate() as conn:
            if not lock_held():
                raise StorageError("recovery_required")
            current_row = conn.execute(
                "SELECT boot_id, pid, started_at, ended_at, clean_shutdown "
                "FROM gateway_boots WHERE boot_id = ?",
                (current_boot_id,),
            ).fetchone()
            if current_row is None:
                raise StorageError("recovery_required")
            current = self._boot_record_from_row(current_row)
            if current.ended_at is not None or current.clean_shutdown:
                raise StorageError("recovery_required")
            marker = conn.execute(
                "SELECT value FROM gateway_state WHERE key = 'recovery_pending'"
            ).fetchone()
            if marker is None or marker[0] not in {"0", "1"}:
                raise StorageError("recovery_required")

            dead_rows = conn.execute(
                "SELECT boot_id, pid, started_at, ended_at, clean_shutdown "
                "FROM gateway_boots "
                "WHERE clean_shutdown = 0 AND boot_id <> ? ORDER BY rowid",
                (current_boot_id,),
            ).fetchall()
            dead_boots = [self._boot_record_from_row(row) for row in dead_rows]
            requeued = 0
            outcome_unknown = 0
            boot_lost = 0

            for boot in dead_boots:
                queue_rows = conn.execute(
                    "SELECT queue_id, dispatch_started, state, started_at, "
                    "finished_at, error_code FROM queue_items "
                    "WHERE boot_id = ? ORDER BY rowid",
                    (boot.boot_id,),
                ).fetchall()
                for row in queue_rows:
                    queue_id, dispatch, state, started, finished, error = row
                    if (
                        type(dispatch) is not int
                        or dispatch not in {0, 1}
                        or not isinstance(state, str)
                    ):
                        continue
                    if state in {"done", "failed", "discarded"}:
                        continue
                    if state not in {"queued", "running"}:
                        continue
                    if dispatch == 0:
                        if (
                            started is not None
                            or finished is not None
                            or error is not None
                        ):
                            continue
                        cursor = conn.execute(
                            "UPDATE queue_items SET state = 'queued', "
                            "dispatch_started = 0, boot_id = NULL, "
                            "started_at = NULL, finished_at = NULL, "
                            "error_code = NULL WHERE queue_id = ? AND boot_id = ? "
                            "AND dispatch_started = 0 "
                            "AND state IN ('queued', 'running')",
                            (queue_id, boot.boot_id),
                        )
                        if cursor.rowcount != 1:
                            raise StorageError("recovery_required")
                        requeued += 1
                    else:
                        if started is None or finished is not None or error is not None:
                            continue
                        cursor = conn.execute(
                            "UPDATE queue_items SET state = 'failed', "
                            "error_code = 'outcome_unknown', finished_at = ? "
                            "WHERE queue_id = ? AND boot_id = ? "
                            "AND dispatch_started = 1 "
                            "AND state IN ('queued', 'running')",
                            (recovered_at, queue_id, boot.boot_id),
                        )
                        if cursor.rowcount != 1:
                            raise StorageError("recovery_required")
                        outcome_unknown += 1

                turn_rows = conn.execute(
                    "SELECT turn_id, ended_at, error_code FROM turns "
                    "WHERE boot_id = ? AND state = 'open' ORDER BY rowid",
                    (boot.boot_id,),
                ).fetchall()
                for turn_id, ended_at, error_code in turn_rows:
                    if ended_at is not None or error_code is not None:
                        continue
                    cursor = conn.execute(
                        "UPDATE turns SET state = 'failed', ended_at = ?, "
                        "error_code = 'boot_lost' "
                        "WHERE turn_id = ? AND boot_id = ? AND state = 'open'",
                        (recovered_at, turn_id, boot.boot_id),
                    )
                    if cursor.rowcount != 1:
                        raise StorageError("recovery_required")
                    boot_lost += 1

            pending = int(
                conn.execute(
                    "SELECT COUNT(*) FROM queue_items WHERE "
                    "state IS NULL "
                    "OR state NOT IN "
                    "('queued', 'running', 'done', 'failed', 'discarded') "
                    "OR dispatch_started IS NULL "
                    "OR dispatch_started NOT IN (0, 1) "
                    "OR state = 'running' "
                    "OR (state = 'queued' AND (boot_id IS NOT NULL "
                    "OR dispatch_started <> 0 OR started_at IS NOT NULL "
                    "OR finished_at IS NOT NULL OR error_code IS NOT NULL)) "
                    "OR (state IN ('done', 'failed', 'discarded') AND "
                    "(finished_at IS NULL "
                    "OR (dispatch_started = 1 AND started_at IS NULL)))"
                ).fetchone()[0]
            )
            pending += int(
                conn.execute(
                    "SELECT COUNT(*) FROM turns WHERE state IS NULL "
                    "OR state NOT IN ('open', 'completed', 'aborted', 'failed') "
                    "OR state = 'open' "
                    "OR (state IN ('completed', 'aborted', 'failed') "
                    "AND ended_at IS NULL)"
                ).fetchone()[0]
            )
            pending += int(
                conn.execute(
                    "SELECT COUNT(*) FROM gateway_boots WHERE boot_id <> ? "
                    "AND (clean_shutdown IS NULL "
                    "OR clean_shutdown NOT IN (0, 1) "
                    "OR (clean_shutdown = 1 AND ended_at IS NULL))",
                    (current_boot_id,),
                ).fetchone()[0]
            )
            cursor = conn.execute(
                "UPDATE gateway_state SET value = ? WHERE key = 'recovery_pending'",
                ("1" if pending else "0",),
            )
            if cursor.rowcount != 1:
                raise StorageError("recovery_required")
            if not lock_held():
                raise StorageError("recovery_required")
            return RecoveryReport(
                recovered_boots=len(dead_boots),
                requeued=requeued,
                outcome_unknown=outcome_unknown,
                boot_lost=boot_lost,
                pending=pending,
            )

    # --- Diagnostics ---

    def stats(self, principal: PrincipalRef) -> dict[str, Any]:
        """Return scoped counts plus the canonical global sequence counters."""
        current = self._require_current(principal)
        conn = self._require_conn()
        msg_count = conn.execute(
            "SELECT COUNT(*) FROM messages m "
            "JOIN sessions s ON s.session_id = m.session_id "
            "JOIN principals op ON op.principal_id = s.owner_principal "
            "AND op.owner_scope = ? AND op.revoked_at IS NULL",
            (current.owner_scope,),
        ).fetchone()[0]
        session_count = conn.execute(
            "SELECT COUNT(*) FROM sessions s "
            "JOIN principals op ON op.principal_id = s.owner_principal "
            "AND op.owner_scope = ? AND op.revoked_at IS NULL "
            "WHERE s.session_id IS NOT NULL",
            (current.owner_scope,),
        ).fetchone()[0]
        turn_count = conn.execute(
            "SELECT COUNT(*) FROM turns t "
            "JOIN sessions s ON s.session_id = t.session_id "
            "JOIN principals op ON op.principal_id = s.owner_principal "
            "AND op.owner_scope = ? AND op.revoked_at IS NULL",
            (current.owner_scope,),
        ).fetchone()[0]
        max_seq_row = conn.execute(
            "SELECT COALESCE(MAX(m.seq), 0) FROM messages m "
            "JOIN sessions s ON s.session_id = m.session_id "
            "JOIN principals op ON op.principal_id = s.owner_principal "
            "AND op.owner_scope = ? AND op.revoked_at IS NULL",
            (current.owner_scope,),
        ).fetchone()
        max_message_seq = max_seq_row[0]
        if type(max_message_seq) is not int or max_message_seq < 0:
            raise StorageError("sequence_conflict")
        schema_version = self.schema_version()
        paused = self.is_paused()
        next_message_seq = self._read_next_message_seq(conn)
        queue_depths: dict[str, dict[str, dict[str, int]]] = {}
        queue_rows = conn.execute(
            "SELECT q.session_id, s.session_id, op.principal_id, "
            "q.lane, q.state, COUNT(*) FROM queue_items q "
            "LEFT JOIN sessions s ON s.session_id = q.session_id "
            "LEFT JOIN principals op ON op.principal_id = s.owner_principal "
            "AND op.owner_scope = ? AND op.revoked_at IS NULL "
            "GROUP BY q.session_id, s.session_id, op.principal_id, q.lane, q.state "
            "ORDER BY q.session_id, q.lane, q.state",
            (current.owner_scope,),
        ).fetchall()
        for session_id, joined_id, owner_id, lane, state, depth in queue_rows:
            if joined_id is None:
                raise StorageError("invalid_session")
            if owner_id is None:
                continue
            session_id = self._existing_id(session_id, "invalid_session")
            lane = self._validate_lane(lane)
            if not isinstance(state, str) or state not in {
                "queued",
                "running",
                "done",
                "failed",
                "discarded",
            }:
                raise StorageError("queue_state_conflict")
            if type(depth) is not int or depth < 0:
                raise StorageError("queue_state_conflict")
            if state not in {"queued", "running"}:
                continue
            lanes = queue_depths.setdefault(
                session_id,
                {
                    "normal": {"queued": 0, "running": 0},
                    "control": {"queued": 0, "running": 0},
                },
            )
            lanes[lane][state] += depth
        return {
            "schema_version": schema_version,
            "paused": paused,
            "messages": msg_count,
            "sessions": session_count,
            "turns": turn_count,
            "next_message_seq": next_message_seq,
            "max_message_seq": max_message_seq,
            "queue_depths": queue_depths,
        }
