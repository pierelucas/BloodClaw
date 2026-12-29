"""Integration proofs for the packaged default eval suite."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import bloodclaw.eval.replay as replay_module
from bloodclaw.cli import _default_registry
from bloodclaw.eval.replay import FixtureError, resolve_default_suite, run_suite

REPO_ROOT = Path(__file__).parents[2]
REPO_SUITE = REPO_ROOT / "tests" / "fixtures" / "traces"
PACKAGE_SUITE = REPO_ROOT / "src" / "bloodclaw" / "eval" / "default_suite"


class PackageSuiteTests(unittest.IsolatedAsyncioTestCase):
    def test_package_fixtures_match_repo_fixtures(self) -> None:
        repo_fixtures = sorted(REPO_SUITE.glob("*.json"))
        package_fixtures = sorted(PACKAGE_SUITE.glob("*.json"))

        self.assertEqual(
            [path.name for path in package_fixtures],
            [path.name for path in repo_fixtures],
        )
        for source in repo_fixtures:
            with self.subTest(fixture=source.name):
                self.assertEqual(
                    (PACKAGE_SUITE / source.name).read_bytes(),
                    source.read_bytes(),
                )

    async def test_package_suite_passes_through_real_loop(self) -> None:
        outcomes = await run_suite(resolve_default_suite(), _default_registry())

        self.assertEqual(len(outcomes), 3)
        for outcome in outcomes:
            self.assertTrue(outcome.passed, outcome.failures)

    async def test_missing_package_resource_fails_closed(self) -> None:
        with patch.object(
            replay_module.resources,
            "files",
            side_effect=FileNotFoundError("missing test resource"),
        ):
            with self.assertRaises(FixtureError) as context:
                resolve_default_suite()

        self.assertEqual(context.exception.reason, "suite_not_found")

    async def test_empty_package_suite_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "default_suite").mkdir()
            with patch.object(replay_module.resources, "files", return_value=root):
                suite = resolve_default_suite()
                with self.assertRaises(FixtureError) as context:
                    await run_suite(suite, _default_registry())

        self.assertEqual(context.exception.reason, "empty_suite")


if __name__ == "__main__":
    unittest.main()
