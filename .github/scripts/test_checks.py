"""Regressionstests für die Branch-Prüfung am CLI-Einstiegspunkt."""

import subprocess
import sys
import unittest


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


if __name__ == "__main__":
    unittest.main()
