"""Fail-closed versioned storage-worker handshake primitives.

The dedicated-worker boundary is specified in
``first_build/ap-02-06b-storage-boundary.md``. Version 1 remains available for
the recorded spike tests. Version 2 is explicit, advertises only the handshake
capability in Slice 1, and never falls back to version 1 or in-process Storage.
This module never opens SQLite; the listener module owns worker startup.
"""

from __future__ import annotations

import json
import math
import os
import secrets
import socket
import stat
import struct
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from bloodclaw.config.loader import PathSecurityError, open_private_directory

PROTOCOL_NAME = "bloodclaw-storage-v1"
PROTOCOL_NAME_V2 = "bloodclaw-storage-v2"
V2_CAPABILITIES = ("handshake",)
MAX_MESSAGE_BYTES = 4096
DEFAULT_TIMEOUT_SECONDS = 2.0
_MAX_UID = 2_147_483_647
_PRIVATE_DIRECTORY_MODE = 0o700


class StorageBoundaryError(RuntimeError):
    """Stable storage-boundary error without paths or OS error text."""


class StorageCleanupError(StorageBoundaryError):
    """Cleanup failed; do not retry after listener state was cleared."""


@dataclass(frozen=True)
class HandshakeResult:
    """Authenticated protocol result; a handshake grants no mutation rights."""

    protocol: str
    capabilities: tuple[str, ...] = ()


type CredentialProvider = Callable[[socket.socket], tuple[int, int, int]]
type IdentityProvider = Callable[[], int]
type NonceProvider = Callable[[int], str]
type ClockProvider = Callable[[], float]


def _peer_credentials(conn: socket.socket) -> tuple[int, int, int]:
    """Return Linux ucred (pid, uid, gid), failing closed when unavailable."""
    option = getattr(socket, "SO_PEERCRED", None)
    if not isinstance(option, int):
        raise StorageBoundaryError("isolation_unavailable")
    try:
        raw = conn.getsockopt(socket.SOL_SOCKET, option, struct.calcsize("3i"))
        if len(raw) != struct.calcsize("3i"):
            raise StorageBoundaryError("isolation_unavailable")
        pid, uid, gid = struct.unpack("3i", raw)
    except StorageBoundaryError:
        raise
    except (OSError, struct.error, TypeError, ValueError):
        raise StorageBoundaryError("isolation_unavailable") from None
    return int(pid), int(uid), int(gid)


def _validated_uid(value: int) -> int:
    if (
        not isinstance(value, int)
        or isinstance(value, bool)
        or value <= 0
        or value > _MAX_UID
    ):
        raise StorageBoundaryError("isolation_unavailable")
    return value


def _validated_identity_pair(
    gateway_uid: int,
    storage_uid: int,
    own_uid: int,
    expected_own_uid: int,
) -> tuple[int, int]:
    gateway = _validated_uid(gateway_uid)
    storage = _validated_uid(storage_uid)
    own = _validated_uid(own_uid)
    if gateway == storage or own != expected_own_uid:
        raise StorageBoundaryError("isolation_unavailable")
    return gateway, storage


def _validated_path(path: Path) -> Path:
    if not path.is_absolute() or ".." in path.parts or "\x00" in str(path):
        raise StorageBoundaryError("isolation_unavailable")
    return path


def _validated_timeout(timeout: float) -> float:
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        raise StorageBoundaryError("isolation_unavailable")
    try:
        value = float(timeout)
    except (OverflowError, ValueError):
        raise StorageBoundaryError("isolation_unavailable") from None
    if not math.isfinite(value) or value <= 0:
        raise StorageBoundaryError("isolation_unavailable")
    return value


def _validated_protocol(
    protocol: str,
    capabilities: tuple[str, ...] | None,
) -> tuple[str, tuple[str, ...]]:
    if protocol not in {PROTOCOL_NAME, PROTOCOL_NAME_V2}:
        raise StorageBoundaryError("isolation_unavailable")
    if protocol == PROTOCOL_NAME:
        if capabilities is not None and capabilities != ():
            raise StorageBoundaryError("isolation_unavailable")
        return protocol, ()
    selected = V2_CAPABILITIES if capabilities is None else capabilities
    if (
        not isinstance(selected, tuple)
        or not selected
        or selected[0] != "handshake"
        or any(
            not isinstance(capability, str)
            or not capability
            or len(capability) > 64
            or not capability.isascii()
            for capability in selected
        )
        or len(set(selected)) != len(selected)
    ):
        raise StorageBoundaryError("isolation_unavailable")
    return protocol, selected


def _clock_reading(clock: ClockProvider) -> float:
    """Normalize failures from the injectable clock at the trust boundary."""
    try:
        raw = clock()
    except Exception:
        raise StorageBoundaryError("isolation_unavailable") from None
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise StorageBoundaryError("isolation_unavailable")
    try:
        value = float(raw)
    except (OverflowError, ValueError):
        raise StorageBoundaryError("isolation_unavailable") from None
    if not math.isfinite(value):
        raise StorageBoundaryError("isolation_unavailable")
    return value


def _compute_deadline(clock: ClockProvider, timeout: float) -> float:
    deadline = _clock_reading(clock) + _validated_timeout(timeout)
    if not math.isfinite(deadline):
        raise StorageBoundaryError("isolation_unavailable")
    return deadline


def _validated_nonce(value: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 32
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise StorageBoundaryError("handshake_failed")
    return value


def _require_peer(
    conn: socket.socket,
    expected_uid: int,
    credentials: CredentialProvider | None,
) -> None:
    provider = credentials or _peer_credentials
    try:
        _pid, uid, _gid = provider(conn)
    except StorageBoundaryError:
        raise
    except (OSError, TypeError, ValueError, struct.error):
        raise StorageBoundaryError("isolation_unavailable") from None
    if _validated_uid(uid) != expected_uid:
        raise StorageBoundaryError("peer_denied")


def _validate_data_root(path: Path, storage_uid: int) -> None:
    """Validate the worker-owned root through the canonical dirfd walk."""
    path = _validated_path(path)
    fd: int | None = None
    try:
        fd = open_private_directory(path, create=False)
        info = os.fstat(fd)
        if (
            info.st_uid != storage_uid
            or stat.S_IMODE(info.st_mode) != _PRIVATE_DIRECTORY_MODE
        ):
            raise StorageBoundaryError("isolation_unavailable")
    except StorageBoundaryError:
        raise
    except (OSError, ValueError, PathSecurityError):
        raise StorageBoundaryError("isolation_unavailable") from None
    finally:
        active = sys.exc_info()[1]
        if fd is not None:
            try:
                os.close(fd)
            except OSError as close_error:
                if active is not None:
                    active.add_note(
                        f"storage_boundary_close:{type(close_error).__name__}"
                    )
                else:
                    raise StorageBoundaryError("isolation_unavailable") from None


def _encode_message(message: dict[str, object]) -> bytes:
    payload = json.dumps(
        message,
        ensure_ascii=True,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("ascii")
    if len(payload) > MAX_MESSAGE_BYTES:
        raise StorageBoundaryError("handshake_failed")
    return payload + b"\n"


def _apply_deadline(
    conn: socket.socket,
    deadline: float,
    clock: ClockProvider,
    *,
    error_code: str = "isolation_unavailable",
) -> None:
    remaining = deadline - _clock_reading(clock)
    if not math.isfinite(remaining) or remaining <= 0:
        raise StorageBoundaryError(error_code)
    conn.settimeout(remaining)


def _reject_json_constant(_value: str) -> None:
    """Reject NaN and infinities instead of accepting Python extensions."""
    raise ValueError("non_finite_json_number")


def _recv_message(
    conn: socket.socket,
    *,
    deadline: float | None = None,
    clock: ClockProvider | None = None,
    timeout_error: str = "isolation_unavailable",
) -> dict[str, object]:
    if (deadline is None) != (clock is None):
        raise StorageBoundaryError("isolation_unavailable")
    payload = bytearray()
    while True:
        if deadline is not None and clock is not None:
            _apply_deadline(
                conn,
                deadline,
                clock,
                error_code=timeout_error,
            )
        chunk = conn.recv(1024)
        if not chunk:
            raise StorageBoundaryError("handshake_failed")
        newline = chunk.find(b"\n")
        if newline >= 0:
            if chunk[newline + 1 :]:
                raise StorageBoundaryError("handshake_failed")
            payload.extend(chunk[:newline])
            break
        payload.extend(chunk)
        if len(payload) > MAX_MESSAGE_BYTES:
            raise StorageBoundaryError("handshake_failed")
    if not payload or len(payload) > MAX_MESSAGE_BYTES:
        raise StorageBoundaryError("handshake_failed")
    try:
        value: object = json.loads(
            payload.decode("utf-8"),
            parse_constant=_reject_json_constant,
        )
    except (UnicodeError, ValueError, RecursionError):
        raise StorageBoundaryError("handshake_failed") from None
    if not isinstance(value, dict):
        raise StorageBoundaryError("handshake_failed")
    message: dict[str, object] = {}
    for key, item in value.items():
        if not isinstance(key, str):
            raise StorageBoundaryError("handshake_failed")
        message[key] = item
    return message


def _request_nonce(
    message: dict[str, object],
    *,
    protocol: str = PROTOCOL_NAME,
) -> str:
    if set(message) != {"protocol", "command", "nonce"}:
        raise StorageBoundaryError("handshake_failed")
    if message["protocol"] != protocol or message["command"] != "handshake":
        raise StorageBoundaryError("handshake_failed")
    nonce = message["nonce"]
    if not isinstance(nonce, str):
        raise StorageBoundaryError("handshake_failed")
    return _validated_nonce(nonce)


def _validate_response(
    message: dict[str, object],
    nonce: str,
    *,
    protocol: str = PROTOCOL_NAME,
    capabilities: tuple[str, ...] = (),
) -> None:
    expected_keys = {"protocol", "command", "nonce", "status"}
    if capabilities:
        expected_keys.add("capabilities")
    if set(message) != expected_keys:
        raise StorageBoundaryError("handshake_failed")
    if (
        message["protocol"] != protocol
        or message["command"] != "handshake"
        or message["status"] != "ready"
        or message["nonce"] != nonce
    ):
        raise StorageBoundaryError("handshake_failed")
    if capabilities and message["capabilities"] != list(capabilities):
        raise StorageBoundaryError("handshake_failed")


def _response(
    nonce: str,
    *,
    protocol: str = PROTOCOL_NAME,
    capabilities: tuple[str, ...] = (),
) -> dict[str, object]:
    message: dict[str, object] = {
        "protocol": protocol,
        "command": "handshake",
        "nonce": nonce,
        "status": "ready",
    }
    if capabilities:
        message["capabilities"] = list(capabilities)
    return message


class StorageWorkerBoundary:
    """Worker-side prerequisite and connected-socket handshake boundary."""

    _timeout_error = "isolation_unavailable"
    _transport_error = "isolation_unavailable"

    def __init__(
        self,
        *,
        data_root: Path,
        gateway_uid: int,
        storage_uid: int,
        identity: IdentityProvider | None = None,
        real_identity: IdentityProvider | None = None,
        credentials: CredentialProvider | None = None,
        clock: ClockProvider | None = None,
        protocol: str = PROTOCOL_NAME,
        capabilities: tuple[str, ...] | None = None,
    ) -> None:
        self._data_root = _validated_path(data_root)
        self._gateway_uid = _validated_uid(gateway_uid)
        self._storage_uid = _validated_uid(storage_uid)
        if self._gateway_uid == self._storage_uid:
            raise StorageBoundaryError("isolation_unavailable")
        self._identity = identity or os.geteuid
        self._real_identity = real_identity or os.getuid
        self._credentials = credentials
        self._clock = clock or time.monotonic
        self._protocol, self._capabilities = _validated_protocol(
            protocol,
            capabilities,
        )

    def validate_prerequisites(self) -> None:
        """Require one non-setuid dedicated identity and its private root."""
        own_uid = self._identity()
        if _validated_uid(self._real_identity()) != own_uid:
            raise StorageBoundaryError("isolation_unavailable")
        _validated_identity_pair(
            self._gateway_uid,
            self._storage_uid,
            own_uid,
            self._storage_uid,
        )
        _validate_data_root(self._data_root, self._storage_uid)

    def serve_connected(
        self,
        conn: socket.socket,
        *,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        deadline: float | None = None,
    ) -> HandshakeResult:
        """Authenticate one connected gateway and answer one handshake."""
        try:
            active_deadline = (
                _compute_deadline(self._clock, timeout)
                if deadline is None
                else deadline
            )
            self.validate_prerequisites()
            _require_peer(conn, self._gateway_uid, self._credentials)
            _apply_deadline(
                conn,
                active_deadline,
                self._clock,
                error_code=self._timeout_error,
            )
            nonce = _request_nonce(
                _recv_message(
                    conn,
                    deadline=active_deadline,
                    clock=self._clock,
                    timeout_error=self._timeout_error,
                ),
                protocol=self._protocol,
            )
            _apply_deadline(
                conn,
                active_deadline,
                self._clock,
                error_code=self._timeout_error,
            )
            conn.sendall(
                _encode_message(
                    _response(
                        nonce,
                        protocol=self._protocol,
                        capabilities=self._capabilities,
                    )
                )
            )
            return HandshakeResult(self._protocol, self._capabilities)
        except StorageBoundaryError:
            raise
        except OSError:
            raise StorageBoundaryError(self._transport_error) from None
        except (TypeError, ValueError):
            raise StorageBoundaryError("handshake_failed") from None


class StorageGatewayClient:
    """Gateway-side client with exact peer checks and no local fallback."""

    _timeout_error = "isolation_unavailable"
    _transport_error = "isolation_unavailable"

    def __init__(
        self,
        *,
        socket_path: Path,
        gateway_uid: int,
        storage_uid: int,
        identity: IdentityProvider | None = None,
        real_identity: IdentityProvider | None = None,
        credentials: CredentialProvider | None = None,
        nonce_factory: NonceProvider | None = None,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        clock: ClockProvider | None = None,
        protocol: str = PROTOCOL_NAME,
        capabilities: tuple[str, ...] | None = None,
    ) -> None:
        self._socket_path = _validated_path(socket_path)
        self._gateway_uid = _validated_uid(gateway_uid)
        self._storage_uid = _validated_uid(storage_uid)
        if self._gateway_uid == self._storage_uid:
            raise StorageBoundaryError("isolation_unavailable")
        self._timeout = _validated_timeout(timeout)
        self._identity = identity or os.geteuid
        self._real_identity = real_identity or os.getuid
        self._credentials = credentials
        self._nonce_factory = nonce_factory or secrets.token_hex
        self._clock = clock or time.monotonic
        self._protocol, self._capabilities = _validated_protocol(
            protocol,
            capabilities,
        )

    def _validate_own_identity(self) -> None:
        own_uid = self._identity()
        if _validated_uid(self._real_identity()) != own_uid:
            raise StorageBoundaryError("isolation_unavailable")
        _validated_identity_pair(
            self._gateway_uid,
            self._storage_uid,
            own_uid,
            self._gateway_uid,
        )

    def handshake_connected(self, conn: socket.socket) -> HandshakeResult:
        """Authenticate an already-connected Unix socket and handshake once."""
        try:
            deadline = _compute_deadline(self._clock, self._timeout)
            return self._handshake_connected(conn, deadline)
        except StorageBoundaryError:
            raise
        except (OSError, TypeError, ValueError):
            raise StorageBoundaryError("isolation_unavailable") from None

    def _handshake_connected(
        self,
        conn: socket.socket,
        deadline: float,
    ) -> HandshakeResult:
        try:
            _apply_deadline(
                conn,
                deadline,
                self._clock,
                error_code=self._timeout_error,
            )
            self._validate_own_identity()
            _require_peer(conn, self._storage_uid, self._credentials)
            nonce = _validated_nonce(self._nonce_factory(16))
            request: dict[str, object] = {
                "protocol": self._protocol,
                "command": "handshake",
                "nonce": nonce,
            }
            _apply_deadline(
                conn,
                deadline,
                self._clock,
                error_code=self._timeout_error,
            )
            conn.sendall(_encode_message(request))
            _validate_response(
                _recv_message(
                    conn,
                    deadline=deadline,
                    clock=self._clock,
                    timeout_error=self._timeout_error,
                ),
                nonce,
                protocol=self._protocol,
                capabilities=self._capabilities,
            )
            return HandshakeResult(self._protocol, self._capabilities)
        except StorageBoundaryError:
            raise
        except OSError:
            raise StorageBoundaryError(self._transport_error) from None
        except (TypeError, ValueError):
            raise StorageBoundaryError("handshake_failed") from None

    def connect_and_handshake(self) -> HandshakeResult:
        """Connect to the explicit worker socket or fail without SQLite."""
        conn: socket.socket | None = None
        try:
            deadline = _compute_deadline(self._clock, self._timeout)
            self._validate_own_identity()
            conn = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            _apply_deadline(conn, deadline, self._clock)
            conn.connect(str(self._socket_path))
            return self._handshake_connected(conn, deadline)
        except StorageBoundaryError:
            raise
        except (OSError, ValueError):
            raise StorageBoundaryError("isolation_unavailable") from None
        finally:
            active = sys.exc_info()[1]
            if conn is not None:
                try:
                    conn.close()
                except OSError as close_error:
                    if active is not None:
                        active.add_note(
                            f"storage_boundary_close:{type(close_error).__name__}"
                        )
                    else:
                        raise StorageBoundaryError(self._transport_error) from None


def _production_error(exc: StorageBoundaryError) -> StorageBoundaryError:
    """Add the production error prefix without exposing causes or paths."""
    code = str(exc)
    if code.startswith("storage:"):
        return exc
    error = StorageBoundaryError(f"storage:{code}")
    for note in getattr(exc, "__notes__", []):
        error.add_note(note)
    return error


class StorageV2WorkerBoundary(StorageWorkerBoundary):
    """Explicit version-2 worker handshake with production error codes."""

    _timeout_error = "handshake_failed"
    _transport_error = "handshake_failed"

    def __init__(self, **kwargs: Any) -> None:
        kwargs["protocol"] = PROTOCOL_NAME_V2
        kwargs["capabilities"] = V2_CAPABILITIES
        super().__init__(**kwargs)

    def serve_connected(
        self,
        conn: socket.socket,
        *,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        deadline: float | None = None,
    ) -> HandshakeResult:
        try:
            return super().serve_connected(
                conn,
                timeout=timeout,
                deadline=deadline,
            )
        except StorageBoundaryError as exc:
            raise _production_error(exc) from None


class StorageV2GatewayClient(StorageGatewayClient):
    """Explicit version-2 gateway client; version 1 is never a fallback."""

    _timeout_error = "handshake_failed"
    _transport_error = "handshake_failed"

    def __init__(self, **kwargs: Any) -> None:
        kwargs["protocol"] = PROTOCOL_NAME_V2
        kwargs["capabilities"] = V2_CAPABILITIES
        super().__init__(**kwargs)

    def handshake_connected(self, conn: socket.socket) -> HandshakeResult:
        try:
            return super().handshake_connected(conn)
        except StorageBoundaryError as exc:
            raise _production_error(exc) from None

    def connect_and_handshake(self) -> HandshakeResult:
        try:
            return super().connect_and_handshake()
        except StorageBoundaryError as exc:
            raise _production_error(exc) from None


__all__ = [
    "DEFAULT_TIMEOUT_SECONDS",
    "MAX_MESSAGE_BYTES",
    "PROTOCOL_NAME",
    "PROTOCOL_NAME_V2",
    "V2_CAPABILITIES",
    "HandshakeResult",
    "StorageBoundaryError",
    "StorageGatewayClient",
    "StorageV2GatewayClient",
    "StorageV2WorkerBoundary",
    "StorageWorkerBoundary",
]
