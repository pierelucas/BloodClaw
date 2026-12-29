"""Generate English navigation from the phase checklists and decision owners."""

import argparse
import json
import re
from dataclasses import asdict, dataclass
from graphlib import TopologicalSorter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AP = r"AP-\d+\.\d+[A-Z]?"
ID = re.compile(AP)
FIELDS = {
    "Revision": "revision",
    "Befehl": "command",
    "Beobachtetes Ergebnis": "result",
    "User-Boundary-Nachweis": "boundary",
}


@dataclass
class Package:
    plan: str
    start: int
    end: int
    dependencies: list[str]
    paths: list[str]
    missing: list[str]
    checked: bool | None


@dataclass
class Phase:
    number: int
    path: Path
    source: str
    items: list[tuple[str, str]]
    packages: dict[str, Package]

    @property
    def pending(self) -> list[str]:
        return [line for mark, line in self.items if mark == " "]


def evidence(body: str) -> list[str]:
    body = body.replace("| Boundary |", "| User-Boundary-Nachweis |")
    missing = []
    for field, key in FIELDS.items():
        rows = [
            line
            for line in body.splitlines()
            if re.match(rf"^\| {field} \|", line)
            or (re.match(r"^\s*- \[[ xX]\]", line) and field + ":" in line)
        ]
        if not rows or any(
            "[ ]" in row or not re.search(r"\[[xX]\]", row) or "___" in row
            for row in rows
        ):
            missing.append(key)
    return missing


def dependencies(body: str) -> list[str]:
    header = next(
        (
            s
            for s in body.splitlines()
            if s.startswith(("- **Voraussetzungen", "- **Prerequisites"))
        ),
        "",
    )
    header = re.split(
        r"Dateien: | Files: |\. Die stabile Sperre|; AP-2\.3B ist", header
    )[0]
    header = header.split("nicht von AP-")[0]
    header = re.sub(r"/(\d+\.\d+)", r"/AP-\1", header)
    refs: list[str] = []
    for match in re.finditer(
        r"AP-(\d+)\.(\d+)([A-Z]?)(?:[–-](?:AP-)?\1\.(\d+))?", header
    ):
        phase, first, suffix, last = match.groups()
        if last and not suffix:
            if not 0 <= int(last) - int(first) <= 100:
                raise ValueError("invalid_dependency_range")
            refs.extend(f"AP-{phase}.{n}" for n in range(int(first), int(last) + 1))
        else:
            refs.append(f"AP-{phase}.{first}{suffix}")
    return list(dict.fromkeys(refs))


def read_phase(number: int, path: Path) -> Phase:
    source = path.read_text(encoding="utf-8")
    section = re.search(r"^## 12\..*?(?=^## 13\.)", source, re.M | re.S)
    if not section:
        raise ValueError(f"missing_checklist: {path.name}")
    items = re.findall(r"^- \[([ xX])\] (.*)$", section[0], re.M)
    if not items:
        raise ValueError(f"empty_checklist: {path.name}")
    states: dict[str, bool] = {}
    for mark, line in items:
        label = re.match(rf"\**({AP}(?:/{AP})?)", line)
        if label:
            for ref in ID.findall(label[1]):
                if ref in states:
                    raise ValueError(f"duplicate_checklist: {ref}")
                states[ref] = mark != " "
    packages: dict[str, Package] = {}
    lines = source.splitlines()
    headings = [i for i, line in enumerate(lines) if re.match(r"^#{2,3} ", line)]
    for start, end in zip(headings, headings[1:], strict=False):
        heading = re.match(rf"^### ({AP})\b", lines[start])
        if not heading:
            continue
        key = heading[1]
        if key in packages or not key.startswith(f"AP-{number}."):
            raise ValueError(f"invalid_package: {key}")
        body = "\n".join(lines[start:end])
        paths = sorted(
            set(
                re.findall(
                    r"(?<![\w/.-])(?:src/bloodclaw|tests|integrations|bloodclaw_plugin_sdk)/[\w./-]+\.py\b",
                    body,
                )
            )
        )
        if not paths:
            paths = sorted(
                set(re.findall(r"`((?:ARCHITECTURE|DESIGN|COMMANDS)\.md)`", body))
            )
        packages[key] = Package(
            path.name,
            start + 1,
            end,
            dependencies(body),
            paths,
            evidence(body),
            states.get(key),
        )
    if set(packages) != set(states):
        raise ValueError(f"heading_checklist_mismatch: {path.name}")
    # Section 12 encodes the explicit resequencing and joint contract in phase 2.
    if number == 2 and "AP-2.6B" in packages:
        order = list(states)
        for key, pkg in packages.items():
            pos = order.index(key)
            previous = order[max(0, pos - 1) : pos]
            if key == "AP-2.5":
                # Owner decision 14 removes only the development sequencing gate.
                previous = ["AP-2.6"]
            pkg.dependencies = list(
                dict.fromkeys(
                    [ref for ref in pkg.dependencies if ref in order[:pos]] + previous
                )
            )
        contract = packages["AP-2.3B"]
        joint = packages["AP-2.8"]
        joint.dependencies = contract.dependencies.copy()
        contract.missing = joint.missing.copy()
    return Phase(number, path, source, items, packages)


def phases(root: Path) -> list[Phase]:
    result = []
    for number in range(1, 17):
        (path,) = (root / "first_build").glob(f"phase-{number:02d}-*.md")
        result.append(read_phase(number, path))
    graph = {
        key: pkg.dependencies for phase in result for key, pkg in phase.packages.items()
    }
    for key, refs in graph.items():
        if any(ref not in graph for ref in refs):
            raise ValueError(f"unknown_dependency: {key}")
    TopologicalSorter(graph).prepare()
    return result


def indexes(root: Path) -> dict[str, str]:
    mapping = {}
    state = [
        "# Project state",
        "",
        "Generated by `python3 .github/scripts/context.py --write`. "
        "Edit the linked sources instead.",
        "",
        "Counts cover top-level checklist entries in section 12. "
        "They measure neither time nor production acceptance. "
        "Read each phase's boundary evidence and the [coverage matrix]"
        "(first_build/coverage.md) before closing it.",
        "",
        "[Audit](first_build/phase-00-audit.md) · [Decisions](DECISIONS.md) · "
        "[Test routing](CONTRIBUTING.md#test-location)",
        "",
        "| Phase | Checked | First unchecked entry, if labeled |",
        "| --- | ---: | --- |",
    ]
    decisions = [
        "# Decision index",
        "",
        "Generated by `python3 .github/scripts/context.py --write`. "
        "The linked documents own the decisions. IDs are references, "
        "not approval records.",
        "",
        "Resolve conflicts in order: [Agent rules](AGENTS.md), "
        "[Architecture](ARCHITECTURE.md), [Design](DESIGN.md).",
        "",
        "- [Command catalog](COMMANDS.md)",
        "- [Integration order and migration register](first_build/README.md)",
        "- [Storage boundary and owner decisions]"
        "(first_build/ap-02-06b-storage-boundary.md#owner-decisions) — "
        "**Production real-UID proof DEFERRED by owner waiver (2026-12-29); "
        "not accepted/done. R4 execution prohibited; accepted static plus "
        "limited synthetic two-UID evidence remains the checkpoint. "
        "Waiver-limited planning approved (decision 14); AP-2.5 corrected "
        "rootless validation passed (168 passed, 50 subtests) and independent "
        "turn 8 accepted limited development evidence only; AP-2.7 component "
        "evidence is tracked in the phase plan; AP-2.6B and production "
        "real-UID proof remain DEFERRED/open; live dispatch and the joint "
        "package remain blocked.**",
        "- [Operational tooling](first_build/tooling.md)",
        "",
        "| Phase plan | Planning decision references |",
        "| --- | --- |",
    ]
    for phase in phases(root):
        path, number, items, source, pending = (
            phase.path,
            phase.number,
            phase.items,
            phase.source,
            phase.pending,
        )
        mapping.update(
            {key: asdict(package) for key, package in phase.packages.items()}
        )
        label = "None"
        if pending:
            match = re.match(r"\**(AP-[\d.]+[A-Z]?(?:/AP-[\d.]+[A-Z]?)?)", pending[0])
            label = match[1] if match else "See section 12"
        link = f"[{number:02d} · {path.stem[9:]}](first_build/{path.name})"
        state.append(f"| {link} | {len(items) - len(pending)}/{len(items)} | {label} |")
        ids = set(re.findall(rf"\bPE-{number}-(\d+)\b", source))
        refs = ", ".join(f"PE-{number}-{i}" for i in sorted(ids, key=int))
        decisions.append(f"| {link} | {refs or 'See section 13'} |")
    return {
        "CONTEXT_MAP.json": "{\n"
        + ",\n".join(
            f'  "{key}": ' + json.dumps(value, ensure_ascii=True)
            for key, value in mapping.items()
        )
        + "\n}\n",
        "PROJECT_STATE.md": "\n".join(state) + "\n",
        "DECISIONS.md": "\n".join(decisions) + "\n",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    for name, body in indexes(ROOT).items():
        target = ROOT / name
        if target.is_symlink():
            raise SystemExit(f"unsafe_index: {name}")
        if args.write:
            target.write_text(body, encoding="utf-8")
        elif not target.is_file() or target.read_bytes() != body.encode():
            raise SystemExit(
                f"stale_index: {name}. Run python3 .github/scripts/context.py --write"
            )


if __name__ == "__main__":
    main()
