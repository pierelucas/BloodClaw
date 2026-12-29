"""Regression cases for test routing and offline execution."""

import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from tests.manual import offline_checks as runner


def test_missing_profile_asks_before_any_dispatch(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["offline_checks.py"])
    with patch.object(runner, "run_check") as dispatch:
        assert runner.main() == 2
        dispatch.assert_not_called()
    assert "locally?" in capsys.readouterr().out


@pytest.mark.parametrize("name", ["remote.md", "local.md", "lokal.md"])
def test_notes_are_private_data(
    name: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    profile = tmp_path / name
    profile.touch(mode=0o600)
    assert runner.location(tmp_path) == 3
    profile.write_text("private fixture", encoding="utf-8")
    assert runner.location(tmp_path) == 0
    output = capsys.readouterr().out
    assert f"Read {name}" in output
    assert "private fixture" not in output
    profile.chmod(0o640)
    assert runner.location(tmp_path) == 3
    profile.chmod(0o600)
    alias = tmp_path / "alias"
    alias.hardlink_to(profile)
    assert runner.location(tmp_path) == 3
    profile.unlink()
    profile.symlink_to(alias)
    assert runner.location(tmp_path) == 3
    alias.unlink()
    assert runner.location(tmp_path) == 3


def test_ci_requires_ci_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setattr(sys, "argv", ["offline_checks.py", "--ci"])
    with pytest.raises(SystemExit) as error:
        runner.main()
    assert error.value.code == 2


def test_failure_propagates_from_parallel_checks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setattr(sys, "argv", ["offline_checks.py", "--ci"])
    monkeypatch.setattr(os, "geteuid", lambda: 1)
    with patch.object(
        runner, "run_check", side_effect=lambda item: int(item[0] == "unit")
    ) as dispatch:
        assert runner.main() == 1
        assert dispatch.call_count == len(runner.checks())


def test_offline_partition_and_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    tasks = runner.checks()
    assert "--ignore=tests/unit" in tasks["offline"]
    assert "tests/unit" in tasks["unit"]
    for key in ("unit", "offline"):
        assert "--ignore=tests/live" in tasks[key]
        assert "not live" in tasks[key]
    monkeypatch.setenv("PRIVATE_FIXTURE", "never forward")
    with patch.object(
        runner.subprocess, "run", side_effect=subprocess.TimeoutExpired("probe", 1)
    ) as call:
        assert runner.run_check(("unit", tasks["unit"])) == 124
        assert "PRIVATE_FIXTURE" not in call.call_args.kwargs["env"]
        call.assert_called_once()


def test_only_dedicated_unittest_cases_are_partitioned() -> None:
    automatic = runner.checks(partition=True)["offline"]
    complete = runner.checks()["offline"]
    workflows = runner.ROOT / ".github" / "workflows"
    triggers = (workflows / "testing.yml").read_text().split("concurrency:")[0]
    for workflow, cases in runner.DEDICATED_CASES.items():
        spec = (workflows / f"{workflow}.yml").read_text()
        assert (
            spec.split("concurrency:")[0].split("on:", 1)[1]
            == triggers.split("on:", 1)[1]
        )
        for case in cases:
            filename, cls = case.split("::")
            path = f"tests/component/{filename}"
            option = f"--deselect={path}::{cls}::"
            assert option in automatic
            assert option not in complete
            assert f"unittest discover -s tests/component -p {filename} " in spec
            assert f"class {cls}(unittest." in (runner.ROOT / path).read_text()


@pytest.mark.parametrize(
    "names",
    [
        ("remote.md", "lokal.md"),
        ("remote.md", "local.md"),
        ("local.md", "lokal.md"),
        ("remote.md", "local.md", "lokal.md"),
    ],
)
def test_multiple_profiles_wait_for_choice(
    names: tuple[str, ...],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    for name in names:
        path = tmp_path / name
        path.touch(mode=0o600)
        path.write_text("private fixture")
    with patch.object(runner, "run_check") as dispatch:
        monkeypatch.setattr(sys, "argv", ["offline_checks.py"])
        assert runner.main() == 2
        prompt = capsys.readouterr().out
        assert " or ".join(names) + "?" in prompt
        assert "private fixture" not in prompt
        for name in names:
            monkeypatch.setattr(sys, "argv", ["offline_checks.py", "--profile", name])
            assert runner.main() == 0
            assert (
                capsys.readouterr().out
                == f"Read {name} privately and follow its test settings.\n"
            )
        (tmp_path / names[-1]).unlink()
        assert runner.main() == 3
        dispatch.assert_not_called()
