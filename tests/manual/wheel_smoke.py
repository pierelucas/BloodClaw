"""Build and exercise the wheel outside the source checkout."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

EXPECTED_FIXTURES = {
    "bloodclaw/eval/default_suite/01_runtime_info.json",
    "bloodclaw/eval/default_suite/02_locked_tool.json",
    "bloodclaw/eval/default_suite/03_two_tool_calls.json",
}


def _run(
    command: list[str],
    *,
    cwd: Path,
    env: dict[str, str] | None = None,
) -> str:
    print(f"+ {' '.join(command)}", flush=True)
    # Callers use fixed executable and argument vectors; no shell is involved.
    result = subprocess.run(  # noqa: S603
        command,
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.stdout:
        print(result.stdout, end="")
    if result.stderr:
        print(result.stderr, end="", file=sys.stderr)
    if result.returncode != 0:
        raise RuntimeError(f"command exited {result.returncode}: {command[0]}")
    return result.stdout


def _installed_env() -> dict[str, str]:
    env = os.environ.copy()
    for key in ("PYTHONPATH", "PYTHONHOME", "BLOODCLAW_EVAL_SUITE", "VIRTUAL_ENV"):
        env.pop(key, None)
    return env


def _smoke() -> None:
    repo = Path(__file__).resolve().parents[2]
    uv = shutil.which("uv")
    if uv is None:
        raise RuntimeError("uv_not_found")

    with tempfile.TemporaryDirectory(prefix="bloodclaw-wheel-smoke-") as temporary:
        root = Path(temporary)
        dist = root / "dist"
        foreign = root / "foreign"
        foreign.mkdir()
        _run([uv, "build", "--wheel", "--out-dir", str(dist)], cwd=repo)

        wheels = sorted(dist.glob("*.whl"))
        if len(wheels) != 1:
            raise RuntimeError(f"expected_one_wheel, found {len(wheels)}")
        wheel = wheels[0]
        with zipfile.ZipFile(wheel) as archive:
            names = set(archive.namelist())
        missing = EXPECTED_FIXTURES - names
        if missing:
            raise RuntimeError(f"wheel_fixtures_missing: {sorted(missing)}")
        print("wheel_fixture_check=3/3")

        zip_env = _installed_env()
        zip_env["PYTHONPATH"] = str(wheel)
        zip_output = _run(
            [sys.executable, "-S", "-m", "bloodclaw.cli", "eval", "run"],
            cwd=foreign,
            env=zip_env,
        )
        if "3/3 fixtures passed" not in zip_output:
            raise RuntimeError("zipped resource eval did not pass all three fixtures")
        print("zipped_resource_check=3/3")

        venv = root / "venv"
        _run(
            [
                uv,
                "venv",
                "--no-python-downloads",
                "--python",
                sys.executable,
                str(venv),
            ],
            cwd=root,
        )
        python = venv / "bin" / "python"
        executable = venv / "bin" / "bloodclaw"
        _run(
            [
                uv,
                "pip",
                "install",
                "--no-index",
                "--no-deps",
                "--python",
                str(python),
                str(wheel),
            ],
            cwd=root,
        )

        env = _installed_env()
        _run([str(python), "-c", "import bloodclaw.cli"], cwd=foreign, env=env)
        output = _run([str(executable), "eval", "run"], cwd=foreign, env=env)
        if "3/3 fixtures passed" not in output:
            raise RuntimeError("installed eval did not pass all three fixtures")
        system_env = env.copy()
        system_env["BLOODCLAW_TEST_INSTALLED_CLI"] = str(executable)
        _run(
            [
                str(python),
                "-m",
                "unittest",
                "discover",
                "-s",
                str(repo / "tests" / "system"),
                "-p",
                "test_installed_cli.py",
            ],
            cwd=repo,
            env=system_env,
        )
        print("wheel_smoke_ok")


def main() -> int:
    try:
        _smoke()
    except Exception as exc:  # noqa: BLE001
        print(f"wheel_smoke_failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
