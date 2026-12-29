"""System boundary test for an explicitly installed BloodClaw CLI."""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

INSTALLED_CLI = os.environ.get("BLOODCLAW_TEST_INSTALLED_CLI")


@unittest.skipUnless(INSTALLED_CLI, "BLOODCLAW_TEST_INSTALLED_CLI is not set")
class InstalledCliTests(unittest.TestCase):
    def test_installed_eval_uses_packaged_suite_outside_checkout(self) -> None:
        assert INSTALLED_CLI is not None
        executable = Path(INSTALLED_CLI).expanduser()
        self.assertTrue(executable.is_absolute(), "installed CLI path must be absolute")
        env = os.environ.copy()
        for key in ("PYTHONPATH", "PYTHONHOME", "BLOODCLAW_EVAL_SUITE"):
            env.pop(key, None)

        with tempfile.TemporaryDirectory(prefix="bloodclaw-installed-cli-") as tmp:
            # The opt-in gate intentionally names the installed test executable.
            # The argument vector is fixed and no shell is used.
            result = subprocess.run(  # noqa: S603
                [str(executable), "eval", "run"],
                cwd=Path(tmp),
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )

        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("3/3 fixtures passed", result.stdout)


if __name__ == "__main__":
    unittest.main()
