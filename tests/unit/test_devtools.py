"""Plan interpretation and command boundary regressions for development tools."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tools import dev, plan


def test_plan_navigation_and_evidence() -> None:
    phases = plan.phases(dev.ROOT)
    tasks = dev.packages(phases)
    assert "AP-2.6B" in tasks["AP-2.5"].dependencies
    assert "AP-2.7" in tasks["AP-2.3B"].dependencies
    assert tasks["AP-2.3B"].dependencies == tasks["AP-2.8"].dependencies
    assert "AP-14.8" not in tasks["AP-14.4"].dependencies
    assert "AP-6.6" in tasks["AP-6.4"].dependencies
    assert "tests/component/test_storage_listener.py" in tasks["AP-2.6B"].paths
    assert not tasks["AP-2.3A"].missing
    assert plan.evidence("| Revision | [x] old [ ] new |") == list(plan.FIELDS.values())
    assert plan.dependencies("- **Voraussetzungen/Dateien:** AP-5.1–5.3.") == [
        "AP-5.1",
        "AP-5.2",
        "AP-5.3",
    ]


def test_next_follows_open_forward_dependency() -> None:
    phases = plan.phases(dev.ROOT)
    phase = phases[5]
    phase.items = [(" ", "AP-6.4")]
    for item in phase.packages.values():
        item.checked = True
    phase.packages["AP-6.6"].checked = False
    assert dev.candidate([phase]) == "AP-6.6"


def test_affected_tests_never_includes_live_or_private_files() -> None:
    paths = {
        "tests/live/test_service.py",
        "remote.md",
        "src/bloodclaw/storage/listener.py",
    }
    result = dev.affected(plan.phases(dev.ROOT), paths)
    assert "tests/component/test_storage_listener.py" in result
    assert not any("remote.md" in line or "tests/live" in line for line in result)


def test_cli_context_and_unknown_package() -> None:
    def run(package: str) -> subprocess.CompletedProcess[str]:
        # Fixed local CLI with synthetic package names.
        return subprocess.run(  # noqa: S603
            [sys.executable, str(dev.ROOT / "tools/dev.py"), "context", package],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
            env={"PATH": os.defpath, "PYTHONDONTWRITEBYTECODE": "1"},
        )

    result = run("AP-2.6B")
    assert result.returncode == 0
    assert "ARCHITECTURE.md:" in result.stdout
    assert "Akzeptanzkriterien" in result.stdout
    assert len(result.stdout.splitlines()) <= 100
    assert len(result.stdout) <= 12001
    unknown = run("../../remote.md")
    assert unknown.returncode != 0
    assert not unknown.stdout


def test_handoff_protects_manual_files_and_links(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    phases = plan.phases(dev.ROOT)
    monkeypatch.setattr(dev, "ROOT", tmp_path)
    monkeypatch.setattr(dev, "summary", lambda _: ["Synthetic state"])
    target = tmp_path / "SESSION_HANDOFF.md"
    manual = tmp_path / "active_goal.md"
    manual.write_text("private fixture")
    target.symlink_to(manual)
    with pytest.raises(ValueError):
        dev.handoff(phases)
    target.unlink()
    target.write_text("manual notes")
    with pytest.raises(ValueError):
        dev.handoff(phases)
    target.unlink()
    dev.handoff(phases)
    dev.handoff(phases)
    assert target.stat().st_mode & 0o777 == 0o600
    assert "private fixture" not in target.read_text()
    assert manual.read_text() == "private fixture"


def test_ci_does_not_reuse_other_revisions(monkeypatch: pytest.MonkeyPatch) -> None:
    def query(tool: str, *args: str) -> str:
        if tool == "git":
            return "a" * 40
        return json.dumps([{"headSha": "b" * 40}])

    monkeypatch.setattr(dev, "command", query)
    with pytest.raises(ValueError, match="ci_revision_mismatch"):
        dev.ci()
