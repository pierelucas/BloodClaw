"""Exercise deadline behavior through the real CLI process."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES = REPO_ROOT / "tests" / "manual" / "fixtures"
SITECUSTOMIZE = REPO_ROOT / "tests" / "manual" / "deadline_sitecustomize.py"


def _run_case(
    fixture_name: str,
    *,
    deadline_enabled: bool,
    expected_returncode: int,
    expect_tool_call: bool,
) -> None:
    with tempfile.TemporaryDirectory(prefix="bloodclaw-deadline-") as temporary:
        root = Path(temporary)
        suite = root / "suite"
        suite.mkdir()
        shutil.copyfile(FIXTURES / fixture_name, suite / fixture_name)
        shutil.copyfile(SITECUSTOMIZE, root / "sitecustomize.py")
        marker = root / "tool-called"
        env = os.environ.copy()
        env["PYTHONPATH"] = os.pathsep.join((str(root), str(REPO_ROOT / "src")))
        env["BLOODCLAW_TEST_DEADLINE_CLOCK"] = "1" if deadline_enabled else "0"
        env["BLOODCLAW_TEST_TOOL_MARKER"] = str(marker)

        # The interpreter and module arguments are fixed; no shell is used.
        result = subprocess.run(  # noqa: S603
            [
                sys.executable,
                "-m",
                "bloodclaw.cli",
                "eval",
                "run",
                "--suite",
                str(suite),
            ],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        output = result.stdout + result.stderr
        print(f"case={fixture_name} deadline={deadline_enabled}")
        print(output, end="")

        if result.returncode != expected_returncode:
            raise RuntimeError(
                f"unexpected exit {result.returncode}, expected {expected_returncode}"
            )
        if marker.exists() != expect_tool_call:
            raise RuntimeError(f"unexpected tool marker state for {fixture_name}")
        if deadline_enabled and fixture_name == "deadline_final.json":
            if "deadline_exceeded" not in output:
                raise RuntimeError("deadline_exceeded was not reported")
        if deadline_enabled and "Traceback" in output:
            raise RuntimeError("deadline escaped as a traceback")
        if not deadline_enabled and "1/1 fixtures passed" not in output:
            raise RuntimeError("positive control did not pass")


def main() -> int:
    try:
        _run_case(
            "deadline_final.json",
            deadline_enabled=True,
            expected_returncode=1,
            expect_tool_call=False,
        )
        _run_case(
            "deadline_tool.json",
            deadline_enabled=True,
            expected_returncode=1,
            expect_tool_call=False,
        )
        _run_case(
            "deadline_tool.json",
            deadline_enabled=False,
            expected_returncode=0,
            expect_tool_call=True,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"deadline_smoke_failed: {exc}", file=sys.stderr)
        return 1
    print("deadline_smoke_ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
