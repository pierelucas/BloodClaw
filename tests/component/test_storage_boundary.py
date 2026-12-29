from __future__ import annotations

import json
import os
import socket
import stat
import tempfile
import threading
import unittest
from collections.abc import Callable
from pathlib import Path
from unittest import mock

from bloodclaw.storage.boundary import (
    MAX_MESSAGE_BYTES,
    PROTOCOL_NAME,
    HandshakeResult,
    StorageBoundaryError,
    StorageGatewayClient,
    StorageV2GatewayClient,
    StorageWorkerBoundary,
    _peer_credentials,
    _recv_message,
    _validate_data_root,
)

GATEWAY_UID = 41001
STORAGE_UID = 41002
FIXED_NONCE = "0123456789abcdef0123456789abcdef"


def _identity(uid: int) -> Callable[[], int]:
    return lambda: uid


def _credentials(
    uid: int,
) -> Callable[[socket.socket], tuple[int, int, int]]:
    return lambda _conn: (1234, uid, 1234)


class StorageBoundaryTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._old_umask = os.umask(0o077)
        self.addCleanup(os.umask, self._old_umask)
        self.root = Path(self._tmp.name)
        self.data_root = self.root / "data"
        self.data_root.mkdir(mode=0o700)
        self.socket_path = self.root / "storage.sock"

    def _worker(
        self,
        *,
        identity_uid: int = STORAGE_UID,
        peer_uid: int = GATEWAY_UID,
        data_root: Path | None = None,
    ) -> StorageWorkerBoundary:
        return StorageWorkerBoundary(
            data_root=data_root or self.data_root,
            gateway_uid=GATEWAY_UID,
            storage_uid=STORAGE_UID,
            identity=_identity(identity_uid),
            real_identity=_identity(identity_uid),
            credentials=_credentials(peer_uid),
        )

    def _client(
        self,
        *,
        identity_uid: int = GATEWAY_UID,
        peer_uid: int = STORAGE_UID,
        socket_path: Path | None = None,
        timeout: float = 1.0,
        nonce_factory: Callable[[int], str] | None = None,
    ) -> StorageGatewayClient:
        return StorageGatewayClient(
            socket_path=socket_path or self.socket_path,
            gateway_uid=GATEWAY_UID,
            storage_uid=STORAGE_UID,
            identity=_identity(identity_uid),
            real_identity=_identity(identity_uid),
            credentials=_credentials(peer_uid),
            nonce_factory=nonce_factory or (lambda _size: FIXED_NONCE),
            timeout=timeout,
        )

    def _socket_pair(self) -> tuple[socket.socket, socket.socket]:
        server, client = socket.socketpair()
        self.addCleanup(server.close)
        self.addCleanup(client.close)
        return server, client

    def test_handshake_success_over_real_unix_socket(self) -> None:
        server, client = self._socket_pair()
        worker = self._worker()
        server_results: list[HandshakeResult] = []
        errors: list[BaseException] = []

        def serve() -> None:
            try:
                server_results.append(worker.serve_connected(server, timeout=1.0))
            except BaseException as exc:
                errors.append(exc)

        with mock.patch("bloodclaw.storage.boundary._validate_data_root"):
            thread = threading.Thread(target=serve, daemon=True)
            thread.start()
            result = self._client().handshake_connected(client)
            thread.join(timeout=2.0)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(result.protocol, PROTOCOL_NAME)
        self.assertEqual(len(server_results), 1)
        self.assertEqual(server_results[0].protocol, PROTOCOL_NAME)

    @unittest.skipUnless(hasattr(socket, "SO_PEERCRED"), "requires Linux ucred")
    def test_real_peer_credentials_match_current_identity(self) -> None:
        first, second = self._socket_pair()
        pid, uid, gid = _peer_credentials(first)
        self.assertGreater(pid, 0)
        self.assertEqual(uid, os.geteuid())
        self.assertEqual(gid, os.getegid())
        self.assertEqual(_peer_credentials(second)[1], os.geteuid())

    def test_worker_rejects_wrong_gateway_before_reading(self) -> None:
        server, client = self._socket_pair()
        worker = self._worker(peer_uid=GATEWAY_UID + 1)
        with mock.patch("bloodclaw.storage.boundary._validate_data_root"):
            with self.assertRaisesRegex(StorageBoundaryError, "peer_denied"):
                worker.serve_connected(server)
        client.setblocking(False)
        with self.assertRaises(BlockingIOError):
            client.recv(1)

    def test_client_rejects_wrong_storage_before_sending(self) -> None:
        server, client = self._socket_pair()
        with self.assertRaisesRegex(StorageBoundaryError, "peer_denied"):
            self._client(peer_uid=STORAGE_UID + 1).handshake_connected(client)
        server.setblocking(False)
        with self.assertRaises(BlockingIOError):
            server.recv(1)

    def test_same_identity_pair_is_rejected(self) -> None:
        with self.assertRaisesRegex(StorageBoundaryError, "isolation_unavailable"):
            StorageWorkerBoundary(
                data_root=self.data_root,
                gateway_uid=GATEWAY_UID,
                storage_uid=GATEWAY_UID,
            )
        with self.assertRaisesRegex(StorageBoundaryError, "isolation_unavailable"):
            StorageGatewayClient(
                socket_path=self.socket_path,
                gateway_uid=GATEWAY_UID,
                storage_uid=GATEWAY_UID,
            )

    def test_worker_own_identity_mismatch_stops_before_root_or_peer(self) -> None:
        server, _client = self._socket_pair()
        worker = self._worker(identity_uid=STORAGE_UID + 1)
        with (
            mock.patch("bloodclaw.storage.boundary._validate_data_root") as root_check,
            mock.patch("bloodclaw.storage.boundary._require_peer") as peer_check,
        ):
            with self.assertRaisesRegex(StorageBoundaryError, "isolation_unavailable"):
                worker.serve_connected(server)
        root_check.assert_not_called()
        peer_check.assert_not_called()

    @unittest.skipIf(os.geteuid() == 0, "requires an unprivileged real UID")
    def test_real_data_root_prerequisites(self) -> None:
        uid = os.geteuid()
        worker = StorageWorkerBoundary(
            data_root=self.data_root,
            gateway_uid=uid + 1,
            storage_uid=uid,
            identity=_identity(uid),
            real_identity=_identity(uid),
            credentials=_credentials(uid + 1),
        )
        worker.validate_prerequisites()
        self.data_root.chmod(0o755)
        with self.assertRaisesRegex(StorageBoundaryError, "isolation_unavailable"):
            worker.validate_prerequisites()

    def test_missing_worker_fails_without_sqlite_fallback(self) -> None:
        client = self._client(socket_path=self.root / "missing.sock")
        with mock.patch("sqlite3.connect") as connect:
            with self.assertRaisesRegex(StorageBoundaryError, "isolation_unavailable"):
                client.connect_and_handshake()
        connect.assert_not_called()

    def test_response_nonce_mismatch_is_rejected(self) -> None:
        server, client = self._socket_pair()
        errors: list[BaseException] = []

        def respond_with_wrong_nonce() -> None:
            try:
                payload = bytearray()
                while not payload.endswith(b"\n"):
                    payload.extend(server.recv(1024))
                request = json.loads(payload.decode("utf-8"))
                response = {
                    "protocol": PROTOCOL_NAME,
                    "command": "handshake",
                    "nonce": "f" * 32,
                    "status": "ready",
                }
                self.assertNotEqual(request["nonce"], response["nonce"])
                server.sendall(
                    json.dumps(response, separators=(",", ":")).encode() + b"\n"
                )
            except BaseException as exc:
                errors.append(exc)

        thread = threading.Thread(target=respond_with_wrong_nonce, daemon=True)
        thread.start()
        with self.assertRaisesRegex(StorageBoundaryError, "handshake_failed"):
            self._client().handshake_connected(client)
        thread.join(timeout=2.0)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])

    def test_oversized_request_is_rejected(self) -> None:
        server, client = self._socket_pair()
        client.sendall(b"x" * (MAX_MESSAGE_BYTES + 1))
        with mock.patch("bloodclaw.storage.boundary._validate_data_root"):
            with self.assertRaisesRegex(StorageBoundaryError, "handshake_failed"):
                self._worker().serve_connected(server)

    def test_unknown_request_key_is_rejected(self) -> None:
        server, client = self._socket_pair()
        request = {
            "protocol": PROTOCOL_NAME,
            "command": "handshake",
            "nonce": FIXED_NONCE,
            "unexpected": True,
        }
        client.sendall(json.dumps(request).encode() + b"\n")
        with mock.patch("bloodclaw.storage.boundary._validate_data_root"):
            with self.assertRaisesRegex(StorageBoundaryError, "handshake_failed"):
                self._worker().serve_connected(server)

    def test_invalid_nonce_is_rejected_before_sending(self) -> None:
        server, client = self._socket_pair()
        client_boundary = self._client(nonce_factory=lambda _size: "invalid")
        with self.assertRaisesRegex(StorageBoundaryError, "handshake_failed"):
            client_boundary.handshake_connected(client)
        server.setblocking(False)
        with self.assertRaises(BlockingIOError):
            server.recv(1)

    def test_handshake_timeout_fails_closed(self) -> None:
        _server, client = self._socket_pair()
        with self.assertRaisesRegex(StorageBoundaryError, "isolation_unavailable"):
            self._client(timeout=0.05).handshake_connected(client)

    def test_real_effective_uid_mismatch_is_rejected(self) -> None:
        server, client = self._socket_pair()
        worker = StorageWorkerBoundary(
            data_root=self.data_root,
            gateway_uid=GATEWAY_UID,
            storage_uid=STORAGE_UID,
            identity=_identity(STORAGE_UID),
            real_identity=_identity(STORAGE_UID + 1),
            credentials=_credentials(GATEWAY_UID),
        )
        with (
            mock.patch("bloodclaw.storage.boundary._validate_data_root") as root_check,
            mock.patch("bloodclaw.storage.boundary._require_peer") as peer_check,
        ):
            with self.assertRaisesRegex(StorageBoundaryError, "isolation_unavailable"):
                worker.serve_connected(server)
        root_check.assert_not_called()
        peer_check.assert_not_called()

        gateway = StorageGatewayClient(
            socket_path=self.socket_path,
            gateway_uid=GATEWAY_UID,
            storage_uid=STORAGE_UID,
            identity=_identity(GATEWAY_UID),
            real_identity=_identity(GATEWAY_UID + 1),
            credentials=_credentials(STORAGE_UID),
            nonce_factory=lambda _size: FIXED_NONCE,
        )
        with self.assertRaisesRegex(StorageBoundaryError, "isolation_unavailable"):
            gateway.handshake_connected(client)

    def test_absolute_deadline_stops_slow_drip(self) -> None:
        now = [0.0]

        def clock() -> float:
            return now[0]

        conn = mock.Mock(spec=socket.socket)

        def drip(_size: int) -> bytes:
            now[0] += 0.06
            return b"x"

        conn.recv.side_effect = drip
        with self.assertRaisesRegex(StorageBoundaryError, "isolation_unavailable"):
            _recv_message(conn, deadline=0.1, clock=clock)
        self.assertEqual(conn.recv.call_count, 2)

    def test_invalid_timeouts_have_stable_errors(self) -> None:
        values = (True, 0, -1, float("nan"), float("inf"), 10**10000)
        for index, value in enumerate(values):
            with self.subTest(index=index):
                with self.assertRaisesRegex(
                    StorageBoundaryError, "isolation_unavailable"
                ):
                    StorageGatewayClient(
                        socket_path=self.socket_path,
                        gateway_uid=GATEWAY_UID,
                        storage_uid=STORAGE_UID,
                        timeout=value,
                    )

    def test_credential_provider_failure_is_stable(self) -> None:
        server, client = self._socket_pair()

        def broken_credentials(
            _conn: socket.socket,
        ) -> tuple[int, int, int]:
            raise TypeError("synthetic credential failure")

        boundary = StorageGatewayClient(
            socket_path=self.socket_path,
            gateway_uid=GATEWAY_UID,
            storage_uid=STORAGE_UID,
            identity=_identity(GATEWAY_UID),
            real_identity=_identity(GATEWAY_UID),
            credentials=broken_credentials,
            nonce_factory=lambda _size: FIXED_NONCE,
        )
        with self.assertRaisesRegex(StorageBoundaryError, "isolation_unavailable"):
            boundary.handshake_connected(client)
        server.setblocking(False)
        with self.assertRaises(BlockingIOError):
            server.recv(1)

    def test_malformed_json_and_eof_are_rejected(self) -> None:
        for name, payload, eof in (
            ("malformed", b"{not-json}\n", False),
            ("eof", b"", True),
        ):
            with self.subTest(name=name):
                server, client = self._socket_pair()
                if payload:
                    client.sendall(payload)
                if eof:
                    client.shutdown(socket.SHUT_WR)
                with mock.patch("bloodclaw.storage.boundary._validate_data_root"):
                    with self.assertRaisesRegex(
                        StorageBoundaryError, "handshake_failed"
                    ):
                        self._worker().serve_connected(server)

    def test_deeply_nested_json_is_rejected(self) -> None:
        server, client = self._socket_pair()
        payload = b"[" * 1100 + b"0" + b"]" * 1100 + b"\n"
        client.sendall(payload)
        with mock.patch("bloodclaw.storage.boundary._validate_data_root"):
            with self.assertRaisesRegex(StorageBoundaryError, "handshake_failed"):
                self._worker().serve_connected(server)

    def test_pipelined_frames_are_rejected(self) -> None:
        conn = mock.Mock(spec=socket.socket)
        conn.recv.side_effect = [b"{}\n{}\n"]
        with self.assertRaisesRegex(StorageBoundaryError, "handshake_failed"):
            _recv_message(conn)

    def test_data_root_close_failure_is_stable(self) -> None:
        info = os.stat_result(
            (stat.S_IFDIR | 0o700, 0, 0, 1, STORAGE_UID, 0, 0, 0, 0, 0)
        )
        with (
            mock.patch(
                "bloodclaw.storage.boundary.open_private_directory",
                return_value=123,
            ),
            mock.patch("bloodclaw.storage.boundary.os.fstat", return_value=info),
            mock.patch(
                "bloodclaw.storage.boundary.os.close",
                side_effect=OSError("synthetic close failure"),
            ),
        ):
            with self.assertRaisesRegex(StorageBoundaryError, "isolation_unavailable"):
                _validate_data_root(self.data_root, STORAGE_UID)

    def test_client_close_failure_is_not_swallowed(self) -> None:
        boundary = self._client()
        conn = mock.Mock(spec=socket.socket)
        conn.close.side_effect = OSError("synthetic close failure")
        with (
            mock.patch(
                "bloodclaw.storage.boundary.socket.socket",
                return_value=conn,
            ),
            mock.patch.object(
                boundary,
                "_handshake_connected",
                return_value=HandshakeResult(PROTOCOL_NAME),
            ),
        ):
            with self.assertRaisesRegex(StorageBoundaryError, "isolation_unavailable"):
                boundary.connect_and_handshake()

    def test_data_root_close_note_preserves_primary_error(self) -> None:
        info = os.stat_result(
            (stat.S_IFDIR | 0o700, 0, 0, 1, STORAGE_UID + 1, 0, 0, 0, 0, 0)
        )
        with (
            mock.patch(
                "bloodclaw.storage.boundary.open_private_directory",
                return_value=123,
            ),
            mock.patch("bloodclaw.storage.boundary.os.fstat", return_value=info),
            mock.patch(
                "bloodclaw.storage.boundary.os.close",
                side_effect=OSError("synthetic close failure"),
            ),
        ):
            with self.assertRaises(StorageBoundaryError) as caught:
                _validate_data_root(self.data_root, STORAGE_UID)
        self.assertEqual(str(caught.exception), "isolation_unavailable")
        self.assertIn(
            "storage_boundary_close:OSError",
            getattr(caught.exception, "__notes__", []),
        )

    def test_client_close_note_preserves_primary_error(self) -> None:
        boundary = self._client()
        conn = mock.Mock(spec=socket.socket)
        conn.connect.side_effect = OSError("synthetic primary failure")
        conn.close.side_effect = OSError("synthetic close failure")
        with mock.patch(
            "bloodclaw.storage.boundary.socket.socket",
            return_value=conn,
        ):
            with self.assertRaises(StorageBoundaryError) as caught:
                boundary.connect_and_handshake()
        self.assertEqual(str(caught.exception), "isolation_unavailable")
        self.assertIn(
            "storage_boundary_close:OSError",
            getattr(caught.exception, "__notes__", []),
        )

    def test_non_finite_json_constants_are_rejected(self) -> None:
        for constant in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(constant=constant):
                conn = mock.Mock(spec=socket.socket)
                conn.recv.side_effect = [
                    b'{"value":' + constant.encode("ascii") + b"}\n"
                ]
                with self.assertRaisesRegex(
                    StorageBoundaryError,
                    "handshake_failed",
                ):
                    _recv_message(conn)

    def test_clock_failure_during_deadline_computation_is_stable(self) -> None:
        _server, client = self._socket_pair()
        boundary = self._client()
        with mock.patch.object(
            boundary,
            "_clock",
            side_effect=RuntimeError("synthetic clock failure"),
        ):
            with self.assertRaises(StorageBoundaryError) as caught:
                boundary.handshake_connected(client)
        self.assertEqual(str(caught.exception), "isolation_unavailable")
        self.assertNotIn("synthetic clock failure", str(caught.exception))

    def test_v2_timeout_has_stable_production_error(self) -> None:
        _server, client = self._socket_pair()
        boundary = StorageV2GatewayClient(
            socket_path=self.socket_path,
            gateway_uid=GATEWAY_UID,
            storage_uid=STORAGE_UID,
            identity=_identity(GATEWAY_UID),
            real_identity=_identity(GATEWAY_UID),
            credentials=_credentials(STORAGE_UID),
            nonce_factory=lambda _size: FIXED_NONCE,
            timeout=0.05,
        )
        with self.assertRaises(StorageBoundaryError) as caught:
            boundary.handshake_connected(client)
        self.assertEqual(str(caught.exception), "storage:handshake_failed")


if __name__ == "__main__":
    unittest.main()
