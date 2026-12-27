"""Vertragsprüfung ohne Import fremder Plugins."""

import os
import unittest
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory

from bloodclaw_plugin_sdk import Toolset
from bloodclaw_plugin_sdk.bundle import check, create


class BundleTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(chdir(tmp.name))
        self.root = create("text-stat")
        self.skill = self.root / "skills/text-stat/SKILL.md"

    def test_scaffold_and_digest(self) -> None:
        digest = check(self.root)
        self.assertIn("text-stat__count_words", self.skill.read_text())
        self.skill.write_text(self.skill.read_text() + "\nNeue Anleitung.\n")
        self.assertNotEqual(digest, check(self.root))

    def test_never_execute(self) -> None:
        code = self.root / "main.py"
        code.write_text("raise RuntimeError('not imported')\n" + code.read_text())
        check(self.root)

    def test_missing_and_stale_skill(self) -> None:
        self.skill.write_text(self.skill.read_text().replace("count_words", "old_tool"))
        with self.assertRaisesRegex(ValueError, "skill_tool_mismatch"):
            check(self.root)
        self.skill.unlink()
        with self.assertRaisesRegex(ValueError, "incomplete_bundle"):
            check(self.root)

    def test_old_handler(self) -> None:
        code = self.root / "main.py"
        code.write_text(code.read_text().replace("count_words", "removed"))
        with self.assertRaisesRegex(ValueError, "handler_mismatch"):
            check(self.root)

    def test_denied_permissions(self) -> None:
        manifest = self.root / "plugin.toml"
        manifest.write_text(
            manifest.read_text().replace("grants = []", 'grants = ["network"]')
        )
        with self.assertRaisesRegex(ValueError, "invalid_manifest"):
            check(self.root)

    def test_invalid_paths(self) -> None:
        with self.assertRaises(ValueError):
            create("../outside")
        with self.assertRaises(FileExistsError):
            create("text-stat")
        self.skill.rename("outside")
        self.skill.symlink_to(Path.cwd() / "outside")
        with self.assertRaises((ValueError, OSError)):
            check(self.root)
        self.skill.unlink()
        os.link("outside", self.skill)
        with self.assertRaises(ValueError):
            check(self.root)

    def test_unexpected_content(self) -> None:
        (self.root / "unexpected").touch()
        with self.assertRaises(ValueError):
            check(self.root)

    def test_worker_contract(self) -> None:
        tools = Toolset()
        tools.register("count")(len)
        with self.assertRaises(ValueError):
            tools.register("count")(len)
        with self.assertRaises(ValueError):
            tools.call("other", {})
        for args in ({"text": "x" * 32769}, {"text": "input", "other": "extra"}):
            with self.assertRaises(ValueError):
                tools.call("count", dict(args))
        tools.register("bad")(lambda text: True)
        with self.assertRaisesRegex(ValueError, "invalid_output"):
            tools.call("bad", {"text": "ok"})
