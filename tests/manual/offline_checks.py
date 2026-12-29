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


PROFILES = ("remote.md", "local.md", "lokal.md")


def location(root: Path, selected: str | None = None) -> int:
    """Route the agent without disclosing or executing private profile contents."""
    found = {}
    for name in PROFILES:
        try:
            found[name] = (root / name).lstat()
        except FileNotFoundError:
            continue
        except OSError:
            print("Cannot inspect test profiles. Stop and ask the owner.")
            return 3
    if selected is not None and selected not in found:
        print("Selected profile unavailable. Stop and ask the owner.")
        return 3
    if not found:
        print("Use local.md on this host or remote.md for SSH.")
        print("No test profile. May I run this package's tests locally?")
        return 2
    if len(found) > 1 and selected is None:
        print("Which test profile should I use: " + " or ".join(found) + "?")
        return 2
    name = selected or next(iter(found))
    info = found[name]
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_nlink != 1
        or info.st_size == 0
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
        or not info.st_mode & stat.S_IRUSR
    ):
        print(f"Unsafe or empty {name}. Stop and ask the owner.")
        return 3
    print(f"Read {name} privately and follow its test settings.")
    return 0


# The two dedicated stdlib workflows run these TestCase classes on automatic
# events. Keep new standalone functions and all manual checks in pytest.
DEDICATED_CASES = {
    "plugin-sdk": (
        "test_plugin_sdk.py::BundleTests",
        "test_plugin_development.py::DevelopmentTests",
    ),
    "secret-manager": ("test_secret_manager.py::SecretTests",),
}


def checks(*, partition: bool = False) -> dict[str, list[str]]:
    tools = Path(sys.executable).parent
    checker = tools / "pyright"
    types = [str(checker)] if checker.is_file() else [str(tools / "mypy"), "."]
    pytest = [sys.executable, "-m", "pytest", "-m", "not live", "--ignore=tests/live"]
    dedicated = (
        [
            f"--deselect=tests/component/{case}::"
            for cases in DEDICATED_CASES.values()
            for case in cases
        ]
        if partition
        else []
    )
    return {
        "offline": [
            *pytest,
            *dedicated,
            "--ignore=tests/unit",
            "-p",
            "no:cacheprovider",
        ],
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
    mode.add_argument("--profile", choices=PROFILES)
    mode.add_argument("--ci", action="store_true")
    mode.add_argument("--approved-local", action="store_true")
    mode.add_argument("--approved-host", action="store_true")
    args = parser.parse_args()
    if args.ci:
        if os.environ.get("GITHUB_ACTIONS") != "true":
            parser.error("CI mode requires GitHub Actions")
    elif not (args.approved_local or args.approved_host):
        return location(ROOT, args.profile)
    if os.geteuid() == 0:
        parser.error("Use an unprivileged test environment")
    partition = args.ci and os.getenv("GITHUB_EVENT_NAME") in {
        "pull_request",
        "merge_group",
        "push",
    }
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(run_check, checks(partition=partition).items()))
    return int(any(results))


if __name__ == "__main__":
    sys.exit(main())
