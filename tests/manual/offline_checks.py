"""Run independent offline checks on an already approved execution target."""

from __future__ import annotations

import argparse
import os
import stat
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def location(root: Path) -> int:
    """Inspect metadata only. Never interpret private notes as commands."""
    try:
        info = (root / "remote.md").lstat()
    except FileNotFoundError:
        print("remote.md is missing. May I run this package's tests locally?")
        return 2
    except OSError:
        print("Cannot inspect remote.md. Stop and ask the owner.")
        return 3
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_nlink != 1
        or info.st_size == 0
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
        or not info.st_mode & stat.S_IRUSR
    ):
        print("Unsafe or empty remote.md. Stop and ask the owner.")
        return 3
    print("Review remote.md privately and confirm the target before connecting.")
    return 0


def checks() -> dict[str, list[str]]:
    tools = Path(sys.executable).parent
    checker = tools / "pyright"
    types = [str(checker)] if checker.is_file() else [str(tools / "mypy"), "."]
    pytest = [sys.executable, "-m", "pytest", "-m", "not live", "--ignore=tests/live"]
    return {
        "offline": [*pytest, "--ignore=tests/unit", "-p", "no:cacheprovider"],
        "types": types,
        "unit": [*pytest, "tests/unit", "-p", "no:cacheprovider"],
        "replay": [
            str(tools / "bloodclaw"),
            "eval",
            "run",
            "--suite",
            "tests/fixtures/traces",
        ],
        "deadline": [sys.executable, "tests/manual/deadline_smoke.py"],
        "recovery": [sys.executable, "tests/manual/gateway_recovery_smoke.py"],
    }


def run_check(item: tuple[str, list[str]]) -> int:
    name, argv = item
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix=f"bc-{name}-") as private:
        env = {
            "HOME": private,
            "TMPDIR": private,
            "PATH": os.pathsep.join((str(Path(sys.executable).parent), os.defpath)),
            "PYTHONDONTWRITEBYTECODE": "1",
            "LC_ALL": "C.UTF-8",
        }
        try:
            # Only fixed argument lists from checks() are dispatched.
            result = subprocess.run(  # noqa: S603
                argv,
                env=env,
                cwd=ROOT,
                stdin=subprocess.DEVNULL,
                timeout=600,
                check=False,
            )
            code = result.returncode
        except subprocess.TimeoutExpired:
            code = 124
        except OSError:
            code = 126
    elapsed = round(1000 * (time.monotonic() - start))
    print(f"check={name} exit={code} duration_ms={elapsed}", flush=True)
    return code


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--ci", action="store_true")
    mode.add_argument("--approved-local", action="store_true")
    mode.add_argument("--approved-host", action="store_true")
    args = parser.parse_args()
    if args.ci:
        if os.environ.get("GITHUB_ACTIONS") != "true":
            parser.error("CI mode requires GitHub Actions")
    elif not (args.approved_local or args.approved_host):
        return location(ROOT)
    if os.geteuid() == 0:
        parser.error("Use an unprivileged test environment")
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(run_check, checks().items()))
    return int(any(results))


if __name__ == "__main__":
    sys.exit(main())
