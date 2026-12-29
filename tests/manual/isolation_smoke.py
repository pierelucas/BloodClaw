"""One disposable Linux v2 handshake probe. No database or production listener."""

from __future__ import annotations

import os
import re
import secrets
import socket
import stat
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from bloodclaw.storage.boundary import (  # noqa: E402
    PROTOCOL_NAME_V2,
    StorageBoundaryError,
    StorageV2GatewayClient,
    StorageV2WorkerBoundary,
)


def worker(name: str, gateway: int) -> None:
    if not re.fullmatch(r"bc-[a-f0-9]{24}", name):
        raise RuntimeError("invalid_unit_name")
    data = Path("/run") / name
    storage = os.geteuid()
    if not storage or storage == gateway or os.getuid() != storage:
        raise RuntimeError("invalid_worker_identity")
    marker = data / "marker"
    info = data.lstat()
    if info.st_uid != storage or info.st_mode != (stat.S_IFDIR | 0o700):
        raise RuntimeError("unsafe_worker_root")
    with marker.open("xb") as stream:
        stream.write(b"synthetic")
    wrong = gateway + 1 if gateway + 1 != storage else gateway + 2
    for expected in (wrong, gateway):
        boundary = StorageV2WorkerBoundary(
            gateway_uid=expected, storage_uid=storage, data_root=data
        )
        with socket.socket(socket.AF_UNIX) as conn:
            conn.settimeout(10)
            conn.connect("\0" + name)
            try:
                result = boundary.serve_connected(conn, timeout=10)
            except StorageBoundaryError as exc:
                if expected == gateway or str(exc) != "storage:peer_denied":
                    raise
                continue
            if expected != gateway or result.protocol != PROTOCOL_NAME_V2:
                raise RuntimeError("unexpected_handshake")
    if marker.read_bytes() != b"synthetic":
        raise RuntimeError("marker_changed")


def gateway(name: str, server: socket.socket) -> None:
    data = Path("/run") / name
    server.settimeout(25)
    first, _ = server.accept()
    with first:
        info = data.lstat()
        if info.st_mode != (stat.S_IFDIR | 0o700) or info.st_uid in (0, os.getuid()):
            raise RuntimeError("unsafe_runtime_directory")
        first.settimeout(10)
        if first.recv(1):
            raise RuntimeError("unexpected_peer_response")
    second, _ = server.accept()
    with second:
        try:
            with (data / "marker").open("r+b"):
                raise RuntimeError("gateway_write_access")
        except PermissionError:
            pass
        client = StorageV2GatewayClient(
            socket_path=data / "unused",
            gateway_uid=os.getuid(),
            storage_uid=info.st_uid,
            timeout=10,
        )
        if client.handshake_connected(second).protocol != PROTOCOL_NAME_V2:
            raise RuntimeError("wrong_protocol")


def smoke() -> None:
    if os.environ.get("GITHUB_ACTIONS") != "true" or os.getuid() == 0:
        raise RuntimeError("requires_disposable_runner")
    name = "bc-" + secrets.token_hex(12)
    target = "/opt/bc-probe"
    if os.path.lexists(Path("/run") / name) or os.path.lexists(target):
        raise RuntimeError("target_conflict")
    helper = f"{target}/tests/manual/isolation_smoke.py"
    command = [
        "/usr/bin/sudo",
        "-n",
        "/usr/bin/systemd-run",
        "--quiet",
        "--wait",
        "--collect",
        "--pipe",
        f"--unit={name}",
        "--property=DynamicUser=yes",
        "--property=NoNewPrivileges=yes",
        "--property=ProtectSystem=strict",
        "--property=ProtectHome=yes",
        "--property=RestrictAddressFamilies=AF_UNIX",
        "--property=CapabilityBoundingSet=",
        "--property=RuntimeMaxSec=45",
        "--property=MemoryMax=256M",
        f"--property=RuntimeDirectory={name}",
        "--property=RuntimeDirectoryMode=0700",
        f"--property=BindReadOnlyPaths={ROOT}/src:{target}/src",
        f"--property=BindReadOnlyPaths={Path(__file__).resolve()}:{helper}",
        "/usr/bin/python3",
        "-I",
        "-B",
        helper,
        name,
        str(os.getuid()),
    ]
    with socket.socket(socket.AF_UNIX) as server:
        server.bind("\0" + name)
        server.listen(2)
        # Fixed test helper, generated unit name and current numeric identity.
        with subprocess.Popen(  # noqa: S603
            command,
            stdin=subprocess.DEVNULL,
            env={"PATH": os.defpath, "LC_ALL": "C"},
        ) as process:
            gateway(name, server)
            if process.wait(timeout=50):
                raise RuntimeError("worker_failed")
    if os.path.lexists(Path("/run") / name):
        raise RuntimeError("runtime_directory_retained")
    print("v2_peer_denied_ok private_marker_denied_ok v2_handshake_ok")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        smoke()
    else:
        worker(sys.argv[1], int(sys.argv[2]))
