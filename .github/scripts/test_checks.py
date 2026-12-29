"""Test repository checks and context generation through the CLI."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class BranchTests(unittest.TestCase):
    def test_branch_names(self):
        for name in ("feat/job-1", "security/check-paths", "ci/quality-checks"):
            with self.subTest(name=name):
                subprocess.run(
                    [sys.executable, ".github/scripts/check.py", name], check=True
                )

        for name in ("main", "unknown/foo", "fix/A", "fix/a--b", "fix/", "ci/a/b"):
            with self.subTest(name=name):
                result = subprocess.run(
                    [sys.executable, ".github/scripts/check.py", name],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(result.returncode, 1)
                self.assertIn("invalid_branch", result.stderr)


class ContextTests(unittest.TestCase):
    def test_checklist_drift(self):
        script = Path(".github/scripts/context.py")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / script
            target.parent.mkdir(parents=True)
            target.write_bytes(script.read_bytes())
            (root / "tools").mkdir()
            for name in ("plan.py", "__init__.py"):
                (root / "tools" / name).write_bytes((Path("tools") / name).read_bytes())
            plan = root / "first_build"
            plan.mkdir()
            for phase in range(1, 17):
                path = plan / f"phase-{phase:02d}-example.md"
                path.write_text(
                    f"### AP-{phase}.1 Example\n## 12. Checklist\n"
                    f"- [ ] AP-{phase}.1\n## 13. PE-{phase}-1\n",
                    encoding="utf-8",
                )
            command = [sys.executable, str(target)]
            subprocess.run([*command, "--write"], check=True)
            subprocess.run(command, check=True)
            state = (root / "PROJECT_STATE.md").read_text(encoding="utf-8")
            self.assertIn("0/1 | AP-16.1", state)
            self.assertIn("PE-16-1", (root / "DECISIONS.md").read_text())
            path.write_text(
                "### AP-16.1 Example\n## 12. Checklist\n- [x] AP-16.1\n## 13. End\n"
            )
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("stale_index", result.stderr)


if __name__ == "__main__":
    unittest.main()
