"""Clean-process launcher for the dedicated storage worker.

The launcher is deliberately unwired from the gateway. Trusted provisioning
supplies the complete listener topology; this module only resets the process
environment, prepares the worker-private temp directory, and starts the
existing listener. SQLite must not be imported before that preparation.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Never

_STABLE_ERRORS = {
    "storage:handshake_failed",
    "storage:isolation_unavailable",
    "storage:peer_denied",
}
_SQLITE_MODULES = ("sqlite3", "_sqlite3")


class _LaunchError(RuntimeError):
    """Invalid launcher input without echoing supplied values."""


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> Never:
        raise _LaunchError("invalid_launcher_arguments") from None


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = _ArgumentParser(
        prog="bloodclaw-storage",
        description=(
            "Unwired AP-2.6B development preview; not approved for production."
        ),
    )
    parser.add_argument("--runtime-root", required=True, type=Path)
    parser.add_argument("--data-root", required=True, type=Path)
    parser.add_argument("--gateway-uid", required=True, type=int)
    parser.add_argument("--storage-uid", required=True, type=int)
    parser.add_argument("--ipc-gid", required=True, type=int)
    parser.add_argument("--database-name", default="gateway.sqlite")
    parser.add_argument("--storage-directory", default="storage")
    parser.add_argument("--socket-name", default="storage.sock")
    return parser.parse_args(argv)


def _reset_environment() -> None:
    """Discard inherited secrets and pin the minimal process environment."""
    os.environ.clear()
    os.environ.update(
        {
            "PATH": "/usr/local/bin:/usr/bin:/bin",
            "LANG": "C",
            "LC_ALL": "C",
            "TZ": "UTC",
        }
    )


def _require_sqlite_absent() -> None:
    """Reject cached SQLite before any listener or filesystem preparation."""
    if any(name in sys.modules for name in _SQLITE_MODULES):
        raise _LaunchError("sqlite_import_before_prepare")


def _run(args: argparse.Namespace) -> None:
    _require_sqlite_absent()
    # Keep these imports inside the clean launch path and recheck immediately
    # afterward: neither module may import SQLite before preparation.
    from bloodclaw.storage.boundary import StorageCleanupError
    from bloodclaw.storage.listener import ListenerSettings, StorageListenerWorker

    _require_sqlite_absent()
    settings = ListenerSettings(
        runtime_root=args.runtime_root,
        data_root=args.data_root,
        gateway_uid=args.gateway_uid,
        storage_uid=args.storage_uid,
        ipc_gid=args.ipc_gid,
        database_name=args.database_name,
        storage_directory=args.storage_directory,
        socket_name=args.socket_name,
    )
    worker = StorageListenerWorker(settings)
    _require_sqlite_absent()
    try:
        worker.prepare()
        _require_sqlite_absent()
        worker.start()
        while True:
            worker.serve_once()
    except StorageCleanupError:
        # Listener cleanup already ran and failed. A second close can clear or
        # hide the failed unlink after listener state was reset.
        raise
    except BaseException as exc:
        try:
            worker.close()
        except BaseException as close_error:
            exc.add_note(f"storage_launcher_cleanup:{type(close_error).__name__}")
            if isinstance(exc, (KeyboardInterrupt, SystemExit)):
                raise _LaunchError("storage_cleanup_failed") from exc
        raise


def _stable_error(exc: BaseException) -> str:
    from bloodclaw.storage.boundary import StorageBoundaryError

    if isinstance(exc, StorageBoundaryError):
        code = str(exc)
        if code in _STABLE_ERRORS:
            return code
    return "storage:isolation_unavailable"


def main(argv: Sequence[str] | None = None) -> int:
    """Run the unwired development preview without an in-process fallback."""
    try:
        args = _parse_args(argv)
        _reset_environment()
        _run(args)
    except KeyboardInterrupt:
        return 0
    except BaseException as exc:
        if isinstance(exc, SystemExit):
            raise
        print(_stable_error(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["main"]
