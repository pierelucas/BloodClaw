"""Command-line entry point for BloodClaw."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from bloodclaw.core.turn import ToolHandler
from bloodclaw.eval.replay import FixtureError, run_suite
from bloodclaw.tools.runtime_info import RuntimeInfoHandler

DEFAULT_SUITE = Path("tests/fixtures/traces")


class _Registry:
    """Tool registry for eval runs. Only registered handlers may execute."""

    def __init__(self, handlers: dict[str, ToolHandler]) -> None:
        self._handlers = handlers

    def get(self, name: str) -> ToolHandler | None:
        return self._handlers.get(name)

    def definitions(self) -> list[dict[str, object]]:
        return [
            h.definition() for h in self._handlers.values() if hasattr(h, "definition")
        ]


def _default_registry() -> _Registry:
    """Only the local runtime info handler. All other capabilities stay locked."""
    handler = RuntimeInfoHandler()
    return _Registry({handler.name: handler})


def _cmd_eval_run(args: argparse.Namespace) -> int:
    suite = Path(args.suite) if args.suite else DEFAULT_SUITE
    registry = _default_registry()
    try:
        outcomes = asyncio.run(run_suite(suite, registry))
    except FixtureError as exc:
        print(f"fixture_error: {exc}", file=sys.stderr)
        return 1

    all_passed = all(o.passed for o in outcomes)

    if args.format == "json":
        report = {
            "passed": all_passed,
            "suite": str(suite),
            "cases": [
                {
                    "fixture": o.fixture,
                    "passed": o.passed,
                    "failures": o.failures,
                }
                for o in outcomes
            ],
        }
        print(json.dumps(report, indent=2))
    else:
        for outcome in outcomes:
            status = "PASS" if outcome.passed else "FAIL"
            print(f"{status} {outcome.fixture}")
            for failure in outcome.failures:
                print(f"  - {failure}")
        total = len(outcomes)
        passed = sum(1 for o in outcomes if o.passed)
        print(f"{passed}/{total} fixtures passed")

    return 0 if all_passed else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bloodclaw")
    subparsers = parser.add_subparsers(dest="command", required=True)

    eval_parser = subparsers.add_parser("eval", help="Evaluation harness")
    eval_sub = eval_parser.add_subparsers(dest="eval_command", required=True)
    run_parser = eval_sub.add_parser("run", help="Replay trace fixtures")
    run_parser.add_argument(
        "--suite",
        default=None,
        help=f"Fixture directory (default: {DEFAULT_SUITE})",
    )
    run_parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format (default: text)",
    )
    run_parser.set_defaults(func=_cmd_eval_run)

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
