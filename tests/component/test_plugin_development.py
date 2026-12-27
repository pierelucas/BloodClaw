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
        self.now = 1_800_000_000
        self.queue = self.open_store()

    def open_store(self) -> DevelopmentQueue:
        db = sqlite3.connect(self.root / "state.sqlite")
        self.addCleanup(db.close)
        return DevelopmentQueue(
            db,
            self.root,
            lambda: self.policy,
            lambda proposal, action: self.allowed,
            clock=lambda: self.now,
            authorize_reset=lambda preview: self.allowed,
        )

    def test_reset_rolls_back_if_book_cannot_be_removed(self) -> None:
        self.allowed = True
        self.queue.propose("counter", "Test", 500)
        preview = self.queue.preview_reset()
        self.file.unlink()
        self.file.mkdir()
        with self.assertRaises(IsADirectoryError):
            self.queue.reset(preview, confirmed=True)
        self.assertIsNotNone(self.queue.get("counter"))
        self.file.rmdir()
        self.queue.reconcile()
        self.assertIn("counter", self.file.read_text())

    def test_reset_scope_and_stale_grants(self) -> None:
        q = self.queue
        self.allowed = True
        for slug in ("counter", "hidden", "wait", "ready", "done"):
            q.propose(slug, "Test", 500)
        q.defer("wait", 1)
        q.decide("hidden", 1, "reject")
        for slug in ("counter", "ready", "done"):
            q.decide(slug, 1, "go")
        q.claim("counter", 1)
        q.claim("done", 1)
        q.finish("done", 1)
        q.db.execute("CREATE TABLE unrelated AS SELECT 42 AS value")
        preview = q.preview_reset()
        orphan = self.root / ".PLUGIN_PROPOSALS-crash.tmp"
        orphan.write_text("Test")
        self.assertEqual((preview.total, preview.blocked, preview.active), (5, 1, 2))
        q.reset(preview, confirmed=True)
        self.assertFalse(orphan.exists())
        self.assertFalse(q.can_continue("counter", 1))
        with self.assertRaises(PermissionError):
            q.reset(preview, confirmed=True)
        fresh = self.open_store()
        self.assertFalse(self.file.exists())
        self.assertEqual(
            fresh.db.execute("SELECT count(*) FROM plugin_proposals").fetchone()[0], 0
        )
        self.assertEqual(
            fresh.db.execute("SELECT value FROM unrelated").fetchone()[0], 42
        )
        for slug in ("hidden", "counter", "wait"):
            fresh.propose(slug, "Neu", 500)
            with self.assertRaises(PermissionError):
                fresh.decide(slug, 2 if slug == "wait" else 1, "go")

    def test_reset_requires_fresh_owner_confirmation(self) -> None:
        q = self.queue
        q.propose("counter", "Test", 500)
        with self.assertRaises(PermissionError):
            q.reset(q.preview_reset(), confirmed=True)
        self.allowed = True
        with self.assertRaises(PermissionError):
            q.reset(q.preview_reset(), confirmed=False)
        old = q.preview_reset()
        self.now += 120
        with self.assertRaises(PermissionError):
            q.reset(old, confirmed=True)
        stale = q.preview_reset()
        self.open_store().defer("counter", 1)
        with self.assertRaises(PermissionError):
            q.reset(stale, confirmed=True)
        self.assertIn("counter", self.file.read_text())
        self.policy = Policy()
        q.reconcile()
        q.reset(q.preview_reset(), confirmed=True)
        self.assertIsNone(q.get("counter"))
        self.assertFalse(self.file.exists())

    def test_default_and_restart(self) -> None:
        first = self.queue.propose("counter", "Zählt Wörter", 500)
        self.assertEqual(self.queue.propose("counter", "Zählt Wörter", 500), first)
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.file.read_text().count("## counter"), 1)
        self.file.write_text("go")
        with self.assertRaises(PermissionError):
            self.queue.claim("counter", 1)
        other = self.open_store()
        self.assertIn("/ideas build counter", self.file.read_text())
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
        self.assertIn("/ideas build counter", self.file.read_text())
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

    def test_book_survives_restart_and_manual_go(self) -> None:
        self.allowed = True
        self.queue.propose("counter", "Wörter zählen", 500)
        self.queue.defer("counter", 1, 14)
        self.assertIn("Verschoben bis", self.file.read_text())
        self.assertIn("/ideas later counter", self.file.read_text())
        other = self.open_store()
        self.assertEqual(other.book()[0].deferred_until, self.now + 14 * 86400)
        with self.assertRaises(PermissionError):
            other.decide("counter", 1, "go")
        other.decide("counter", 2, "go")
        self.assertEqual(other.claim("counter", 2).token_limit, 500)
        self.assertEqual(self.queue.book(), [])

    def test_reminder_requires_fresh_need(self) -> None:
        self.queue.propose("counter", "Wörter zählen", 500)
        self.now += 365 * 86400
        self.assertIsNone(self.queue.take_reminder())
        self.assertEqual(self.queue.book()[0].slug, "counter")
        self.assertTrue(
            self.queue.record_need("counter", 1, 4, "Erneute manuelle Zählung")
        )
        self.assertIn("Erneute manuelle Zählung", self.file.read_text())
        other = self.open_store()
        reminder = other.take_reminder()
        self.assertIsNotNone(reminder)
        if reminder:
            self.assertEqual(reminder.reason, "Erneute manuelle Zählung")
        self.assertFalse(self.queue.record_need("counter", 1, 4, "Replay"))
        self.assertIsNone(self.queue.take_reminder())
        self.assertTrue(self.queue.record_need("counter", 1, 5, "Weitere Aufgabe"))
        self.now += 7 * 86400 - 1
        self.assertIsNone(other.take_reminder())
        self.now += 1
        self.assertIsNotNone(other.take_reminder())
        with self.assertRaises(PermissionError):
            self.queue.claim("counter", 1)

    def test_deferral_and_rejection(self) -> None:
        self.queue.propose("counter", "Wörter zählen", 500)
        with self.assertRaises(PermissionError):
            self.queue.defer("counter", 1)
        self.allowed = True
        self.queue.defer("counter", 1, 2)
        self.queue.record_need("counter", 2, 3, "Neue Aufgabe")
        self.now += 2 * 86400 - 1
        self.assertIsNone(self.queue.take_reminder())
        self.now += 1
        self.assertIsNotNone(self.queue.take_reminder())
        self.queue.decide("counter", 2, "reject")
        other = self.open_store()
        self.assertNotIn("counter", self.file.read_text())
        self.assertEqual(other.book(), [])
        self.assertFalse(other.record_need("counter", 2, 4, "Neue Aufgabe"))
        self.assertIsNone(other.propose("counter", "Neue Variante", 700))
        self.assertEqual(
            other.db.execute(
                "SELECT summary,reason,token_limit FROM plugin_proposals"
            ).fetchone(),
            ("", "", 0),
        )
        self.now += 30 * 86400
        self.assertIsNone(other.take_reminder())

    def test_no_nudges_in_other_modes(self) -> None:
        self.queue.propose("counter", "Wörter zählen", 500)
        self.queue.record_need("counter", 1, 1, "Bedarf")
        self.now += 8 * 86400
        for mode in (Mode.AUTO, Mode.OFF):
            self.policy = Policy(True, mode)
            self.queue.reconcile()
            self.assertIsNone(self.queue.take_reminder())
            self.assertFalse(self.queue.record_need("counter", 1, 2, "Noch einmal"))

    def test_upgrade_legacy_store(self) -> None:
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("""
        CREATE TABLE plugin_proposals(slug TEXT PRIMARY KEY, revision INTEGER, summary TEXT,
        token_limit INTEGER,state TEXT,origin TEXT);
        INSERT INTO plugin_proposals VALUES('old',2,'Vorhanden',500,'pending','approval');
        INSERT INTO plugin_proposals VALUES('never',1,'Entfernen',400,'rejected','approval');
        """)
        migrated = DevelopmentQueue(
            db,
            self.root,
            lambda: self.policy,
            lambda row, action: False,
            clock=lambda: self.now,
            authorize_reset=lambda preview: self.allowed,
        )
        self.assertEqual(migrated.book()[0].revision, 2)
        self.assertIn("Vorhanden", self.file.read_text())
        self.assertNotIn("Entfernen", self.file.read_text())
