"""Read-only development navigation with an optional private handoff."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.plan import ID, ROOT, Package, Phase, phases

LIMIT = 100
HANDOFF = "# BloodClaw generated session handoff"


def command(tool: str, *args: str) -> str:
    binary = shutil.which(tool)
    if not binary:
        raise ValueError(f"{tool}_unavailable")
    # Internal callers provide fixed operations and Git-derived commit hashes.
    result = subprocess.run(  # noqa: S603
        [binary, *args],
        cwd=ROOT,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=20,
        text=True,
        check=False,
        env={
            k: os.environ[k]
            for k in ("PATH", "HOME", "XDG_CONFIG_HOME", "GH_CONFIG_DIR")
            if k in os.environ
        }
        | {
            "GH_PROMPT_DISABLED": "1",
            "GIT_OPTIONAL_LOCKS": "0",
            "GIT_TERMINAL_PROMPT": "0",
        },
    )
    if result.returncode:
        raise ValueError(f"{tool}_query_failed")
    return result.stdout


def changes() -> set[str]:
    modified = command("git", "diff", "--name-only", "--no-renames", "-z", "HEAD", "--")
    new = command("git", "ls-files", "--others", "--exclude-standard", "-z")
    return set((modified + new).split("\0")) - {""}


def ci() -> list[str]:
    head = command("git", "rev-parse", "HEAD").strip()
    if not re.fullmatch("[a-f0-9]{40,64}", head):
        raise ValueError("invalid_revision")
    data = json.loads(
        command(
            "gh",
            "run",
            "list",
            "--commit",
            head,
            "--limit",
            "50",
            "--json",
            "workflowName,headSha,status,conclusion,event",
        )
    )
    if not isinstance(data, list):
        raise ValueError("invalid_ci_response")
    rows = [f"CI for {head[:12]} (committed files only)"]
    for row in data:
        if row["headSha"] != head:
            raise ValueError("ci_revision_mismatch")
        name = row["workflowName"]
        if not re.fullmatch(r"[a-zA-Z0-9 _.-]{1,60}", name):
            name = "Other workflow"
        rows.append(f"{name} ({row['event']}): {row['conclusion'] or row['status']}")
    return rows if data else rows + ["No workflow runs found. Verification pending."]


def packages(plan: list[Phase]) -> dict[str, Package]:
    return {k: v for phase in plan for k, v in phase.packages.items()}


def candidate(plan: list[Phase]) -> str:
    tasks = packages(plan)
    for phase in plan:
        if phase.pending:
            match = ID.match(phase.pending[0].lstrip("*"))
            if not match or match[0] not in phase.packages:
                return f"Review phase {phase.number} section 12"
            key = match[0]
            while True:
                waiting = [
                    ref for ref in tasks[key].dependencies if not tasks[ref].checked
                ]
                if not waiting:
                    return key
                key = waiting[0]
    return "Review final acceptance"


def summary(plan: list[Phase]) -> list[str]:
    tasks = packages(plan)
    head = command("git", "rev-parse", "--short", "HEAD").strip()
    done = sum(p.checked is True for p in tasks.values())
    return [
        f"HEAD {head} | changed files: {len(changes())}",
        f"Package markers: {done}/{len(tasks)} checked "
        "(joint sections counted separately)",
        f"Next checklist candidate: {candidate(plan)}",
        "Checklist markers are not acceptance or permission to resume.",
    ]


def gates(plan: list[Phase], key: str) -> list[str]:
    all_tasks = packages(plan)
    pkg = all_tasks[key]
    number = int(key.split("-")[1].split(".")[0])
    rows = [f"{key} | first_build/{pkg.plan}:{pkg.start}-{pkg.end}"]
    if number > 1:
        pending = [p.number for p in plan[: number - 1] if p.pending]
        rows.append(
            f"Earlier phases through {number - 1}: "
            + (f"open {pending}" if pending else "checklists marked, verify acceptance")
        )
    for ref in pkg.dependencies:
        other = all_tasks.get(ref)
        state = (
            "unknown"
            if not other
            else "marked"
            if other.checked and not other.missing
            else "open or evidence incomplete"
        )
        rows.append(f"Requires {ref}: {state}")
    if key in ("AP-2.8", "AP-2.3B"):
        rows.append("Joint delivery: AP-2.3B/AP-2.8")
    rows.append(
        "Open or missing evidence: "
        + (", ".join(pkg.missing) or "none detected, verify manually")
    )
    rows.append(
        "Review prerequisite prose, negative cases and section 11 before execution."
    )
    return rows


def context(plan: list[Phase], key: str) -> list[str]:
    phase = next(p for p in plan if key in p.packages)
    pkg = phase.packages[key]
    rows = gates(plan, key)
    rows.extend(
        [
            "Sources: AGENTS.md, PRODUCT_REQUIREMENTS.md, first_build/coverage.md",
            "Scope (includes planned paths): " + ", ".join(pkg.paths),
        ]
    )
    if key == "AP-2.6B":
        rows.append(
            "Decision: first_build/ap-02-06b-storage-boundary.md "
            "(Owner decisions, Decision, Verification boundaries)"
        )
    lines = phase.source.splitlines()
    body = lines[pkg.start - 1 : pkg.end]
    for title in ("ARCHITECTURE.md", "DESIGN.md"):
        sources = phase.source.split("## 3.", 1)[-1].split("## 4.", 1)[0]
        refs = [s for s in sources.splitlines() if title in s]
        sections = list(dict.fromkeys(re.findall(r"§(\d+(?:\.\d+)*)", " ".join(refs))))
        spec = (ROOT / title).read_text(encoding="utf-8").splitlines()
        for section in sections[:6]:
            for i, line in enumerate(spec):
                if re.match(rf"^#+ {re.escape(section)}\.? ", line):
                    rows.append(f"{title}:{i + 1} {line.lstrip('# ')}")
                    break
    rows.append(
        "Source excerpts (abridged). Read the complete cited sections for decisions."
    )
    priority = (
        "Akzeptanz",
        "Sicherheits",
        "Negativtest",
        "Current production",
        "Owner-selected",
        "Voraussetzungen",
        "Produktive Verdrahtung",
        "Fehler",
        "Tests",
        "Implementierung",
        "R3 execution",
    )
    excerpts = [
        (i, s)
        for i, s in enumerate(body, pkg.start)
        if s.strip() and not s.startswith("|")
    ]

    def rank(item: tuple[int, str]) -> int:
        return next(
            (n for n, word in enumerate(priority) if word in item[1][:75]),
            len(priority),
        )

    for i, line in sorted(excerpts, key=rank):
        if line.startswith(
            ("**Implementation and test scope:", "- **Fortschrittscheckliste:")
        ):
            continue
        if line.startswith("- **") and any(
            word in line[:55]
            for word in (
                "evidence:",
                "evidence draft",
                "Historical",
                "Cleanup defect",
                "Real synthetic result",
                "Replanned r2",
                "Recovery review",
                "R2 real execution",
                "Slice 1 local evidence",
                "Status (",
            )
        ):
            continue
        rows.append(f"{i} {line[:600]}" + (" …" if len(line) > 600 else ""))
    return rows


def affected(plan: list[Phase], changed: set[str]) -> list[str]:
    found = set()
    for pkg in packages(plan).values():
        if any(path.endswith(".py") for path in changed.intersection(pkg.paths)):
            found.update(pkg.paths)
    for path in changed:
        if path.startswith("tests/"):
            found.add(path)
        if path.startswith(
            ("tools/", ".github/", "tests/manual/", "first_build/")
        ) or path in {
            "AGENTS.md",
            "DEVELOPMENT.md",
            "PRODUCT_REQUIREMENTS.md",
            "CONTEXT_MAP.json",
        }:
            found.update(
                [
                    ".github/scripts/test_checks.py",
                    "tests/unit/test_devtools.py",
                    "tests/unit/test_development_checks.py",
                ]
            )
        if path.endswith(".py") and path.startswith(
            ("src/", "tests/", "integrations/", "bloodclaw_plugin_sdk/")
        ):
            found.update(
                str(p.relative_to(ROOT))
                for p in (ROOT / "tests").glob("*/test_*.py")
                if p.stem == "test_" + Path(path).stem
            )
    selected = sorted(
        p
        for p in found
        if re.fullmatch(
            r"(?:tests/(?:unit|component|integration|system)|\.github/scripts)/test_[\w]+\.py",
            p,
        )
        and (ROOT / p).is_file()
    )
    return [
        "Suggestions only. No tests run. Full CI still required.",
        *(selected or ["No direct mapping. Review the diff and boundary manually."]),
    ]


def handoff(plan: list[Phase]) -> list[str]:
    target = ROOT / "SESSION_HANDOFF.md"
    if target.is_symlink() or (
        target.exists()
        and (
            not target.is_file()
            or target.stat().st_nlink != 1
            or not target.read_text(encoding="utf-8").startswith(HANDOFF + "\n")
        )
    ):
        raise ValueError("unsafe_or_manual_handoff")
    key = candidate(plan)
    rows = [
        HANDOFF,
        "",
        "Private snapshot. Refresh Git and CI before use. No authorization.",
        *summary(plan),
    ]
    if key in packages(plan):
        rows.extend(gates(plan, key))
    rows.append("Read active_goal.md privately. Use tools/dev.py ci for live checks.")
    with tempfile.TemporaryDirectory(dir=ROOT) as folder:
        tmp = Path(folder) / "snapshot"
        tmp.touch(mode=0o600)
        tmp.write_text("\n\n".join(rows) + "\n", encoding="utf-8")
        os.replace(tmp, target)
    return ["Private SESSION_HANDOFF.md updated."]


def main(args: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="action", required=True)
    for action in (
        "status",
        "next",
        "affected-tests",
        "ci",
        "handoff",
        "context",
        "dependencies",
        "evidence",
    ):
        part = sub.add_parser(action)
        if action in ("context", "dependencies", "evidence"):
            part.add_argument("package")
    opts = parser.parse_args(args)
    try:
        if opts.action == "ci":
            rows = ci()
        else:
            plan = phases(ROOT)
            key = getattr(opts, "package", candidate(plan))
            if hasattr(opts, "package") and key not in packages(plan):
                parser.error("unknown package")
            if opts.action == "evidence":
                pkg = packages(plan)[key]
                rows = [f"{key} | evidence markers, not verification"]
                for field in ("revision", "command", "result", "boundary"):
                    rows.append(
                        f"{field}: "
                        + (
                            "missing or incomplete"
                            if field in pkg.missing
                            else "marked"
                        )
                    )
                rows.append(
                    f"Review first_build/{pkg.plan}:{pkg.start}-{pkg.end} "
                    "and section 11."
                )
            elif opts.action == "status":
                rows = summary(plan)
            elif opts.action == "handoff":
                rows = handoff(plan)
            elif opts.action == "affected-tests":
                rows = affected(plan, changes())
            elif opts.action == "context":
                rows = context(plan, key)
            elif key in packages(plan):
                rows = gates(plan, key)
            else:
                rows = [key]
        text = "\n".join(rows)
        if len(text) > 12000 or len(text.splitlines()) > LIMIT:
            text = (
                "\n".join(text[:11900].splitlines()[: LIMIT - 1])
                + "\n[truncated: open the cited sources]"
            )
        print(text, flush=True)
        return 0
    except BrokenPipeError:
        sys.stdout.close()
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
        print(f"devtools_unavailable: {type(exc).__name__}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
