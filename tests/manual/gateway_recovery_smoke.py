#!/usr/bin/python3
"""Real CLI/process smoke for AP-2.6 with synthetic UID 1000 only."""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

REPO_ROOT = Path(__file__).parents[2]
GATEWAY_PROCESS = REPO_ROOT / "tests" / "support" / "gateway_process.py"


def _environment(wrapper: Path) -> dict[str, str]:
    return {
        "PYTHONPATH": os.pathsep.join((str(wrapper), str(REPO_ROOT / "src"))),
        "PATH": "/usr/bin:/bin",
    }


def _run_cli(
    config: Path, cwd: Path, wrapper: Path, *args: str
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        [
            sys.executable,
            "-m",
            "bloodclaw.cli",
            "gateway",
            "--config",
            str(config),
            *args,
        ],
        capture_output=True,
        text=True,
        cwd=cwd,
        env=_environment(wrapper),
        timeout=10,
    )


def _init_profile(root: Path, wrapper: Path, name: str) -> tuple[Path, Path, Path]:
    profile = root / name
    profile.mkdir(mode=0o700)
    config = profile / "config.toml"
    data = profile / "data"
    result = _run_cli(config, profile, wrapper, "init", "--data-root", str(data))
    if result.returncode != 0:
        raise RuntimeError(f"init failed: {result.stdout} {result.stderr}")
    subjects = _query(data, "SELECT subject FROM principals")
    if subjects != [("uid:1000",)]:
        raise RuntimeError("synthetic UID wrapper was not applied")
    return profile, config, data


def _query(
    data: Path, sql: str, parameters: tuple[object, ...] = ()
) -> list[tuple[object, ...]]:
    conn = sqlite3.connect(data / "gateway.sqlite")
    try:
        return conn.execute(sql, parameters).fetchall()
    finally:
        conn.close()


def _insert_legacy(data: Path) -> None:
    conn = sqlite3.connect(data / "gateway.sqlite")
    try:
        conn.execute(
            "INSERT INTO sessions "
            "(session_id, account, channel, conversation, topic, created_at, "
            "session_type, provenance, owner_principal, updated_at) "
            "VALUES ('sess-legacy', 'legacy', 'cli', 'one', '', 1, "
            "'primary', 'untrusted', NULL, 0)"
        )
        conn.commit()
    finally:
        conn.close()


def _start_hold(
    profile: Path,
    config: Path,
    wrapper: Path,
    work: str,
    processes: list[subprocess.Popen[str]],
) -> tuple[subprocess.Popen[str], dict[str, object]]:
    ready = profile / f"ready-{uuid.uuid4().hex}.json"
    process = subprocess.Popen(  # noqa: S603
        [
            sys.executable,
            str(GATEWAY_PROCESS),
            "hold",
            "--config",
            str(config),
            "--ready",
            str(ready),
            "--work",
            work,
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        cwd=profile,
        env=_environment(wrapper),
    )
    processes.append(process)
    deadline = time.monotonic() + 10
    while not ready.exists():
        if process.poll() is not None:
            stdout, stderr = process.communicate(timeout=5)
            raise RuntimeError(f"hold exited early: {stdout} {stderr}")
        if time.monotonic() >= deadline:
            raise RuntimeError("hold ready timeout")
        time.sleep(0.02)
    return process, json.loads(ready.read_text(encoding="utf-8"))


def _stop_hold(process: subprocess.Popen[str]) -> None:
    stdout, stderr = process.communicate(input="", timeout=10)
    if process.returncode != 0:
        raise RuntimeError(f"clean stop failed: {stdout} {stderr}")


def _kill_hold(process: subprocess.Popen[str]) -> None:
    process.kill()
    process.communicate(timeout=10)
    if process.returncode is None or process.returncode >= 0:
        raise RuntimeError("SIGKILL did not terminate holder")


def main() -> int:
    processes: list[subprocess.Popen[str]] = []
    with tempfile.TemporaryDirectory(prefix="bloodclaw-ap26-smoke-") as temporary:
        root = Path(temporary)
        wrapper = root / "wrapper"
        wrapper.mkdir()
        (wrapper / "sitecustomize.py").write_text(
            "import os\n\n\n"
            "def _synthetic_uid() -> int:\n"
            "    return 1000\n\n\n"
            "os.getuid = _synthetic_uid\n",
            encoding="utf-8",
        )
        try:
            profile, config, data = _init_profile(root, wrapper, "claim")
            _insert_legacy(data)
            first = _run_cli(config, profile, wrapper, "claim-legacy")
            second = _run_cli(config, profile, wrapper, "claim-legacy")
            if (first.returncode, first.stdout, second.returncode, second.stdout) != (
                0,
                "1\n",
                0,
                "0\n",
            ):
                raise RuntimeError("claim boundary mismatch")

            profile, config, data = _init_profile(root, wrapper, "unstarted")
            holder, _ = _start_hold(profile, config, wrapper, "unstarted", processes)
            _kill_hold(holder)
            restarted, metadata = _start_hold(
                profile, config, wrapper, "none", processes
            )
            recovery = metadata["recovery"]
            if metadata["readiness"] != "ready" or recovery["requeued"] != 1:
                raise RuntimeError("unstarted restart mismatch")
            if recovery["pending"] != 0:
                raise RuntimeError("unstarted recovery remained pending")
            queue = _query(
                data,
                "SELECT state, dispatch_started, boot_id FROM queue_items "
                "WHERE queue_id = 'q-process'",
            )
            if queue != [("queued", 0, None)]:
                raise RuntimeError("unstarted queue was not requeued")
            _stop_hold(restarted)

            profile, config, data = _init_profile(root, wrapper, "dispatch")
            holder, metadata = _start_hold(
                profile, config, wrapper, "dispatch", processes
            )
            turn_id = metadata["turn_id"]
            _kill_hold(holder)
            restarted, metadata = _start_hold(
                profile, config, wrapper, "none", processes
            )
            recovery = metadata["recovery"]
            if metadata["readiness"] != "ready":
                raise RuntimeError("dispatch restart was not ready")
            if (recovery["outcome_unknown"], recovery["boot_lost"]) != (1, 1):
                raise RuntimeError("dispatch recovery outcomes mismatch")
            if recovery["pending"] != 0:
                raise RuntimeError("dispatch recovery remained pending")
            queue = _query(
                data,
                "SELECT state, error_code FROM queue_items "
                "WHERE queue_id = 'q-process'",
            )
            turn = _query(
                data,
                "SELECT state, error_code FROM turns WHERE turn_id = ?",
                (turn_id,),
            )
            active = _query(
                data,
                "SELECT COUNT(*) FROM queue_items WHERE state IN ('queued', 'running')",
            )
            if queue != [("failed", "outcome_unknown")]:
                raise RuntimeError("dispatch was replayed or not marked unknown")
            if turn != [("failed", "boot_lost")] or active != [(0,)]:
                raise RuntimeError("dispatch turn/active state mismatch")
            _stop_hold(restarted)
        finally:
            for process in processes:
                if process.poll() is None:
                    process.kill()
                process.communicate(timeout=5)
    print(
        "ap26_recovery_cli_smoke_ok uid=1000 claim=1/0 "
        "unstarted=requeued dispatch=outcome_unknown+boot_lost restarts=2"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
