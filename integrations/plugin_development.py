"""Gateway-Baustein für Pluginvorschläge. Aufrufe im seriellen Storage-Worker."""

import os
import re
import sqlite3
import tempfile
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Iterator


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


class DevelopmentQueue:
    """Ein Gateway-eigener Store je Agent und Eigentümer. Keine Modell-Schnittstelle."""

    def __init__(
        self,
        db: sqlite3.Connection,
        private_dir: Path,
        policy: Callable[[], Policy],
        authorize: Callable[[Proposal, str], bool],
    ):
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
        self.reconcile()

    def get(self, slug: str) -> Proposal | None:
        row = self.db.execute(
            "SELECT slug,revision,summary,token_limit,state FROM plugin_proposals WHERE slug=?",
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
                if (previous.summary, previous.token_limit) == (summary, token_limit):
                    return previous
                if previous.state in ("ready", "running", "rejected"):
                    raise ValueError("proposal_closed")
            revision = previous.revision + 1 if previous else 1
            state = (
                "ready"
                if mode == Mode.AUTO and (not previous or previous.state == "done")
                else "pending"
            )
            self.db.execute(
                "INSERT OR REPLACE INTO plugin_proposals VALUES(?,?,?,?,?,?)",
                (slug, revision, summary, token_limit, state, mode.value),
            )
            return Proposal(slug, revision, summary, token_limit, state)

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
            self.db.execute(
                "UPDATE plugin_proposals SET state=?,origin='approval' WHERE slug=?",
                ("ready" if action == "go" else "rejected", slug),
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
        rows = self.db.execute(
            "SELECT slug,revision,summary,token_limit FROM plugin_proposals WHERE state='pending' ORDER BY slug"
        ).fetchall()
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
        for slug, revision, summary, limit in rows:
            lines.extend(
                [
                    f"## {slug} · Revision {revision}",
                    "",
                    f"    {summary}",
                    "",
                    f"Tokenlimit {limit}",
                    "",
                    f"`/plugins go {slug} {revision}` · `/plugins reject {slug} {revision}`",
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
