#!/usr/bin/python3
"""Reviewable gateway process helper for lock and recovery integration tests."""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path

from bloodclaw.gateway.bootstrap import GatewayBootstrap, Readiness
from bloodclaw.storage.worker import IncomingMessage, SessionKey


def _prepare_work(bootstrap: GatewayBootstrap, work: str) -> dict[str, object]:
    result_storage = bootstrap.storage
    principal = bootstrap.principal
    config = bootstrap.config
    boot_id = bootstrap.boot_id
    if result_storage is None or principal is None or config is None or boot_id is None:
        raise RuntimeError("started gateway is incomplete")
    if work == "none":
        return {"boot_id": boot_id, "pid": os.getpid(), "work": work}
    session = result_storage.ensure_session(
        SessionKey("recovery", "cli", "process", ""),
        principal,
        created_at=1,
    )
    result_storage.accept_message(
        IncomingMessage("user-1", session.key, "user", "synthetic"),
        principal,
        created_at=1,
    )
    turn_id: str | None = None
    dispatch = 0
    started_at: int | None = None
    if work == "dispatch":
        turn_id = result_storage.begin_turn(
            session.session_id,
            principal,
            boot_id,
            2,
            message_id="user-1",
        )
        dispatch = 1
        started_at = 2

    db_path = config.storage.data_root.resolve() / config.storage.database_name
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "INSERT INTO queue_items "
            "(queue_id, dispatch_started, session_id, message_id, lane, state, "
            "enqueued_at, started_at, finished_at, boot_id, error_code) "
            "VALUES ('q-process', ?, ?, 'user-1', 'normal', 'running', 1, "
            "?, NULL, ?, NULL)",
            (dispatch, session.session_id, started_at, boot_id),
        )
        conn.commit()
    finally:
        conn.close()
    return {
        "boot_id": boot_id,
        "pid": os.getpid(),
        "work": work,
        "queue_id": "q-process",
        "turn_id": turn_id,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("hold",))
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--ready", required=True, type=Path)
    parser.add_argument(
        "--work", choices=("none", "unstarted", "dispatch"), default="none"
    )
    args = parser.parse_args()

    bootstrap = GatewayBootstrap(args.config)
    result = bootstrap.start(env={})
    if result.readiness == Readiness.FAILED:
        print(f"start_failed:{result.error}", file=sys.stderr)
        return 1
    try:
        metadata = _prepare_work(bootstrap, args.work)
        diagnostic = bootstrap.diagnose()
        metadata["readiness"] = str(diagnostic["readiness"])
        metadata["recovery"] = diagnostic.get("recovery")
        metadata["recovery_pending"] = diagnostic.get("recovery_pending")
        temporary = args.ready.with_suffix(".tmp")
        temporary.write_text(json.dumps(metadata), encoding="utf-8")
        os.replace(temporary, args.ready)
        print(f"ready:{bootstrap.boot_id}", flush=True)
        sys.stdin.read()
    except Exception as exc:
        print(f"process_failed:{type(exc).__name__}", file=sys.stderr)
        return 1
    finally:
        bootstrap.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
