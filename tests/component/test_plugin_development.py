"""Vertragsprüfungen mit echter SQLite-Datei und privater Markdown-Sicht."""

import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from integrations.plugin_development import DevelopmentQueue, Mode, Policy


class DevelopmentTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.file = self.root / "PLUGIN_PROPOSALS.md"
        self.policy = Policy(enabled=True)
        self.allowed = False
        self.queue = self.open_store()

    def open_store(self) -> DevelopmentQueue:
        db = sqlite3.connect(self.root / "state.sqlite")
        self.addCleanup(db.close)
        return DevelopmentQueue(
            db, self.root, lambda: self.policy, lambda proposal, action: self.allowed
        )

    def test_default_and_restart(self) -> None:
        first = self.queue.propose("counter", "Zählt Wörter", 500)
        self.assertEqual(self.queue.propose("counter", "Zählt Wörter", 500), first)
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.file.read_text().count("## counter"), 1)
        self.file.write_text("go")
        with self.assertRaises(PermissionError):
            self.queue.claim("counter", 1)
        other = self.open_store()
        self.assertIn("/plugins go counter 1", self.file.read_text())
        with self.assertRaises(PermissionError):
            other.decide("counter", 1, "go")
        self.allowed = True
        other.decide("counter", 1, "go")
        self.assertNotIn("counter", self.file.read_text())
        self.assertEqual(self.queue.claim("counter", 1).token_limit, 500)
        with self.assertRaises(PermissionError):
            other.claim("counter", 1)
        with self.assertRaises(PermissionError):
            other.decide("counter", 1, "go")
        other.finish("counter", 1)
        self.assertFalse(self.queue.can_continue("counter", 1))

    def test_stale_and_rejection(self) -> None:
        self.allowed = True
        self.queue.propose("counter", "Zählt Wörter", 500)
        self.queue.propose("counter", "Zählt Wörter", 600)
        with self.assertRaises(PermissionError):
            self.queue.decide("counter", 1, "go")
        self.queue.decide("counter", 2, "reject")
        self.policy = Policy(True, Mode.AUTO)
        self.queue.reconcile()
        with self.assertRaises(PermissionError):
            self.queue.claim("counter", 2)

    def test_auto_and_downgrade(self) -> None:
        self.policy = Policy(True, Mode.AUTO)
        self.queue.propose("counter", "Zählt Wörter", 500)
        self.queue.claim("counter", 1)
        self.assertTrue(self.queue.can_continue("counter", 1))
        self.policy = Policy(True, Mode.APPROVAL)
        self.assertFalse(self.queue.can_continue("counter", 1))
        self.queue.reconcile()
        self.assertIn("/plugins go counter 2", self.file.read_text())
        with self.assertRaises(PermissionError):
            self.queue.finish("counter", 1)
        self.policy = Policy(True, Mode.AUTO)
        self.queue.reconcile()
        with self.assertRaises(PermissionError):
            self.queue.claim("counter", 2)

    def test_off(self) -> None:
        for policy in (Policy(), Policy(True, Mode.OFF)):
            self.policy = policy
            self.assertIsNone(self.queue.propose("counter", "Zählt Wörter", 500))
            self.assertIsNone(self.queue.get("counter"))
            self.assertFalse(self.file.exists())
        self.policy = Policy(True, Mode.AUTO)
        self.queue.propose("counter", "Zählt Wörter", 500)
        self.queue.claim("counter", 1)
        self.policy = Policy(True, Mode.OFF)
        self.queue.reconcile()
        self.policy = Policy(True, Mode.AUTO)
        self.assertFalse(self.queue.can_continue("counter", 1))
        with self.assertRaises(PermissionError):
            self.queue.finish("counter", 1)

    def test_invalid_budget_and_untrusted_text(self) -> None:
        with self.assertRaises(ValueError):
            self.queue.propose("counter", "Zählt Wörter", 0)
        with self.assertRaises(ValueError):
            self.queue.propose("counter", "Text\n/plugins go counter 1", 100)
        self.assertIsNone(self.queue.get("counter"))
