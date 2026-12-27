"""Gateway-Baustein für Pluginvorschläge. Aufrufe im seriellen Storage-Worker."""

import os
import re
import sqlite3
import tempfile
import time
from datetime import UTC, datetime
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Iterator


DAY = 86400


def _now() -> int:
    return int(time.time())


def _date(value: int) -> str:
    return datetime.fromtimestamp(value, UTC).strftime("%Y-%m-%d %H:%M UTC")


class Mode(StrEnum):
    AUTO = "auto"
    APPROVAL = "approval"
    OFF = "off"


@dataclass(frozen=True)
class Policy:
    enabled: bool = False
    mode: Mode = Mode.APPROVAL

    def effective(self) -> Mode:
        if type(self.enabled) is not bool or not isinstance(self.mode, Mode):
            raise ValueError("invalid_plugin_policy")
        return self.mode if self.enabled else Mode.OFF


@dataclass(frozen=True)
class Proposal:
    slug: str
    revision: int
    summary: str
    token_limit: int
    state: str
    created: int
    deferred_until: int
    last_reminder: int
    reason: str


class DevelopmentQueue:
    """Ein Gateway-eigener Store je Agent und Eigentümer. Keine Modell-Schnittstelle."""

    def __init__(
        self,
        db: sqlite3.Connection,
        private_dir: Path,
        policy: Callable[[], Policy],
        authorize: Callable[[Proposal, str], bool],
        clock: Callable[[], int] = _now,
    ):
        self.clock = clock
        self.db = db
        self.directory = private_dir
        self.policy = policy
        self.authorize = authorize
        if (
            not private_dir.is_absolute()
            or private_dir.resolve(strict=True) != private_dir
            or not private_dir.is_dir()
            or private_dir.stat().st_uid != os.geteuid()
            or private_dir.stat().st_mode & 0o077
        ):
            raise ValueError("unsafe_proposal_directory")
        db.execute("""CREATE TABLE IF NOT EXISTS plugin_proposals (
          slug TEXT PRIMARY KEY, revision INTEGER NOT NULL,
          summary TEXT NOT NULL, token_limit INTEGER NOT NULL,
          state TEXT NOT NULL CHECK(state IN ('pending','ready','running','rejected','cancelled','done')), origin TEXT NOT NULL CHECK(origin IN ('approval','auto'))
        )""")
        # Bestehende Datenbanken der SDK-Vorschau ohne Verlust erweitern.
        db.execute("BEGIN IMMEDIATE")
        try:
            columns = {r[1] for r in db.execute("PRAGMA table_info(plugin_proposals)")}
            if "created" not in columns:
                db.execute(
                    "ALTER TABLE plugin_proposals ADD COLUMN created INTEGER NOT NULL DEFAULT 0"
                )
                db.execute(
                    "ALTER TABLE plugin_proposals ADD COLUMN deferred_until INTEGER NOT NULL DEFAULT 0"
                )
                db.execute(
                    "ALTER TABLE plugin_proposals ADD COLUMN last_reminder INTEGER NOT NULL DEFAULT 0"
                )
                db.execute(
                    "ALTER TABLE plugin_proposals ADD COLUMN reason TEXT NOT NULL DEFAULT ''"
                )
                db.execute(
                    "ALTER TABLE plugin_proposals ADD COLUMN evidence_cursor INTEGER NOT NULL DEFAULT 0"
                )
                db.execute(
                    "UPDATE plugin_proposals SET created=? WHERE state!='rejected'",
                    (clock(),),
                )
                db.execute(
                    "UPDATE plugin_proposals SET summary='',token_limit=0 WHERE state='rejected'"
                )
            db.commit()
        except BaseException:
            db.rollback()
            raise
        self.reconcile()

    def get(self, slug: str) -> Proposal | None:
        row = self.db.execute(
            "SELECT slug,revision,summary,token_limit,state,created,deferred_until,last_reminder,reason FROM plugin_proposals WHERE slug=?",
            (slug,),
        ).fetchone()
        return Proposal(*row) if row else None

    @contextmanager
    def _transaction(self) -> Iterator[Mode]:
        self.db.execute("BEGIN IMMEDIATE")
        try:
            mode = self.policy().effective()
            yield mode
            if self.policy().effective() != mode:
                raise RuntimeError("policy_changed")
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise
        self._render()

    def reconcile(self) -> None:
        """Bei Start und jedem Moduswechsel vor der nächsten Einplanung aufrufen."""
        with self._transaction() as mode:
            if mode == Mode.OFF:
                self.db.execute(
                    "UPDATE plugin_proposals SET state='cancelled' WHERE state IN ('pending','ready','running')"
                )
            elif mode == Mode.APPROVAL:
                self.db.execute(
                    "UPDATE plugin_proposals SET state='pending',revision=revision+1 WHERE state IN ('ready','running') AND origin='auto'"
                )

    def propose(self, slug: str, summary: str, token_limit: int) -> Proposal | None:
        """Nur redigierte Kurztexte aus dem autorisierten Bedarfspfad übergeben."""
        with self._transaction() as mode:
            if mode == Mode.OFF:
                return None
            if (
                not re.fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", slug)
                or len(slug) > 63
                or not summary.strip()
                or len(summary) > 400
                or not summary.isprintable()
                or type(token_limit) is not int
                or not 1 <= token_limit <= 2**31 - 1
            ):
                raise ValueError("invalid_proposal")
            previous = self.get(slug)
            if previous:
                if previous.state == "rejected":
                    return None
                if (previous.summary, previous.token_limit) == (summary, token_limit):
                    return previous
                if previous.state in ("ready", "running"):
                    raise ValueError("proposal_closed")
            revision = previous.revision + 1 if previous else 1
            state = (
                "ready"
                if mode == Mode.AUTO and (not previous or previous.state == "done")
                else "pending"
            )
            self.db.execute(
                """INSERT INTO plugin_proposals
                (slug,revision,summary,token_limit,state,origin,created) VALUES(?,?,?,?,?,?,?)
                ON CONFLICT(slug) DO UPDATE SET revision=excluded.revision,
                summary=excluded.summary,token_limit=excluded.token_limit,
                origin=excluded.origin,reason='',state=excluded.state,
                created=CASE WHEN state='pending' THEN created ELSE excluded.created END,
                deferred_until=CASE WHEN state='pending' THEN deferred_until ELSE 0 END,
                last_reminder=CASE WHEN state='pending' THEN last_reminder ELSE 0 END""",
                (slug, revision, summary, token_limit, state, mode.value, self.clock()),
            )
            return self.get(slug)

    def book(self) -> list[Proposal]:
        """Offene und zurückgestellte Einträge in der Reihenfolge der Markdown-Sicht."""
        return [
            Proposal(*row)
            for row in self.db.execute(
                """SELECT slug,revision,summary,token_limit,state,created,deferred_until,last_reminder,reason
               FROM plugin_proposals WHERE state='pending'
               ORDER BY deferred_until > ?, created, slug""",
                (self.clock(),),
            )
        ]

    def defer(self, slug: str, revision: int, days: int = 7) -> None:
        """Die Autorisierung ist an die konkrete Dauer gebunden."""
        with self._transaction() as mode:
            row = self.get(slug)
            if (
                mode == Mode.OFF
                or not row
                or row.state != "pending"
                or type(revision) is not int
                or row.revision != revision
                or type(days) is not int
                or not 1 <= days <= 3650
                or self.authorize(row, f"defer:{days}") is not True
            ):
                raise PermissionError("deferral_denied")
            self.db.execute(
                """UPDATE plugin_proposals SET deferred_until=?,revision=revision+1,
                reason='' WHERE slug=?""",
                (self.clock() + days * DAY, slug),
            )

    def record_need(self, slug: str, revision: int, cursor: int, reason: str) -> bool:
        """Nur neue autorisierte Evidenz aus dem geordneten Lernstrom, kein Modelltext."""
        if (
            type(cursor) is not int
            or not 0 < cursor < 2**63
            or type(revision) is not int
            or not reason.strip()
            or len(reason) > 240
            or not reason.isprintable()
        ):
            raise ValueError("invalid_evidence")
        with self._transaction() as mode:
            if mode != Mode.APPROVAL:
                return False
            return (
                self.db.execute(
                    """UPDATE plugin_proposals SET reason=?, evidence_cursor=?
                WHERE slug=? AND revision=? AND state='pending' AND evidence_cursor<?""",
                    (reason, cursor, slug, revision, cursor),
                ).rowcount
                == 1
            )

    def take_reminder(self) -> Proposal | None:
        """Einmalige Wiedervorlage an den privaten Dialog, niemals eine Freigabe."""
        with self._transaction() as mode:
            if mode != Mode.APPROVAL:
                return None
            now = self.clock()
            row = self.db.execute(
                """SELECT slug FROM plugin_proposals
                WHERE state='pending' AND reason!='' AND deferred_until<=?
                AND (last_reminder=0 OR last_reminder<=?) AND (deferred_until>0 OR created<=?) ORDER BY last_reminder,created,slug LIMIT 1""",
                (now, now - 7 * DAY, now - 7 * DAY),
            ).fetchone()
            if not row:
                return None
            result = self.get(row[0])
            self.db.execute(
                "UPDATE plugin_proposals SET last_reminder=?, reason='' WHERE slug=?",
                (now, row[0]),
            )
            return result

    def decide(self, slug: str, revision: int, action: str) -> None:
        """authorize prüft eine bereits vorliegende interaktive Entscheidung lokal."""
        with self._transaction() as mode:
            row = self.get(slug)
            if (
                mode == Mode.OFF
                or action not in ("go", "reject")
                or not row
                or row.state != "pending"
                or row.revision != revision
                or type(revision) is not int
                or self.authorize(row, action) is not True
            ):
                raise PermissionError("decision_denied")
            if action == "reject":
                self.db.execute(
                    """UPDATE plugin_proposals SET state='rejected',summary='',token_limit=0,
                    created=0,deferred_until=0,last_reminder=0,reason='',evidence_cursor=0,origin='approval'
                    WHERE slug=?""",
                    (slug,),
                )
            else:
                self.db.execute(
                    """UPDATE plugin_proposals SET state='ready',origin='approval',
                    deferred_until=0,reason='' WHERE slug=?""",
                    (slug,),
                )

    def claim(self, slug: str, revision: int) -> Proposal:
        with self._transaction() as mode:
            if mode == Mode.OFF or type(revision) is not int:
                raise PermissionError("development_disabled")
            changed = self.db.execute(
                """UPDATE plugin_proposals SET state='running'
              WHERE slug=? AND revision=? AND state='ready' AND (origin='approval' OR ?='auto')""",
                (slug, revision, mode.value),
            )
            row = self.get(slug)
            if changed.rowcount != 1 or not row:
                raise PermissionError("not_approved")
            return row

    def can_continue(self, slug: str, revision: int) -> bool:
        mode = self.policy().effective()
        return (
            mode != Mode.OFF
            and type(revision) is int
            and self.db.execute(
                """SELECT 1 FROM plugin_proposals WHERE slug=? AND revision=? AND state='running' AND (origin='approval' OR ?='auto')""",
                (slug, revision, mode.value),
            ).fetchone()
            is not None
        )

    def finish(self, slug: str, revision: int) -> None:
        with self._transaction():
            if not self.can_continue(slug, revision):
                raise PermissionError("stale_development")
            self.db.execute(
                "UPDATE plugin_proposals SET state='done' WHERE slug=?", (slug,)
            )

    def _render(self) -> None:
        target = self.directory / "PLUGIN_PROPOSALS.md"
        rows = self.book()
        now = self.clock()
        if not rows and not target.exists():
            return
        lines = [
            "# Offene Plugin-Vorschläge",
            "",
            "Automatisch erstellt. Änderungen erteilen keine Freigabe.",
            "",
        ]
        if not rows:
            lines.append("Keine offenen Vorschläge.")
        for item in rows:
            slug, revision, summary, limit = (
                item.slug,
                item.revision,
                item.summary,
                item.token_limit,
            )
            status = (
                f"Verschoben bis {_date(item.deferred_until)}"
                if item.deferred_until > now
                else "Offen"
            )
            lines.extend(
                [
                    f"## {slug} · Revision {revision}",
                    "",
                    f"    {summary}",
                    "",
                    f"{status} · Erfasst {_date(item.created)} · Tokenlimit {limit}",
                    *(
                        [f"Letzte Wiedervorlage {_date(item.last_reminder)}"]
                        if item.last_reminder
                        else []
                    ),
                    *(
                        ["", "Erneuter Bedarf", "", f"    {item.reason}"]
                        if item.reason
                        else []
                    ),
                    "",
                    f"`/plugins go {slug} {revision}` · `/plugins later {slug} {revision} 7` · `/plugins reject {slug} {revision}`",
                    "",
                ]
            )
        with tempfile.NamedTemporaryFile(
            dir=self.directory, mode="w", encoding="utf-8", delete=False
        ) as tmp:
            path = Path(tmp.name)
            try:
                tmp.write("\n".join(lines) + "\n")
                tmp.flush()
                os.fsync(tmp.fileno())
                os.replace(path, target)
            finally:
                path.unlink(missing_ok=True)
