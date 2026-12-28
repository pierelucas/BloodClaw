"""Command-line entry point for BloodClaw."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sqlite3
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path

from bloodclaw.config.loader import (
    ConfigError,
    GatewayConfig,
    StorageConfig,
    save_config,
)
from bloodclaw.core.turn import ToolHandler
from bloodclaw.eval.replay import FixtureError, resolve_default_suite, run_suite
from bloodclaw.gateway.bootstrap import (
    BootstrapError,
    GatewayBootstrap,
    Readiness,
)
from bloodclaw.storage.worker import StorageError
from bloodclaw.tools.runtime_info import RuntimeInfoHandler

DEFAULT_CONFIG = Path("~/.bloodclaw/config.toml").expanduser()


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


# --- eval ---


def _resolve_eval_suite(args: argparse.Namespace, stack: ExitStack) -> Path:
    if args.suite is not None:
        return Path(args.suite)
    env_suite = os.environ.get("BLOODCLAW_EVAL_SUITE")
    if env_suite is not None:
        suite = Path(env_suite)
        if not suite.is_absolute():
            raise FixtureError(env_suite, "<suite>", "suite_not_found")
        return suite
    return resolve_default_suite(stack)


def _cmd_eval_run(args: argparse.Namespace) -> int:
    registry = _default_registry()
    try:
        with ExitStack() as stack:
            suite = _resolve_eval_suite(args, stack)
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


# --- gateway ---


def _resolve_config_path(args: argparse.Namespace) -> Path:
    if args.config:
        return Path(args.config).expanduser()
    return DEFAULT_CONFIG


def _cmd_gateway_init(args: argparse.Namespace) -> int:
    """Explicitly initialize config and the first owner. Never overwrites."""
    config_path = _resolve_config_path(args).resolve()
    if config_path.exists():
        print("config_exists", file=sys.stderr)
        return 1
    data_root = (
        Path(args.data_root).expanduser().resolve()
        if args.data_root
        else (config_path.parent / "data")
    )
    config = GatewayConfig(storage=StorageConfig(data_root=data_root))
    try:
        config_path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix=".gateway-init-", dir=config_path.parent
        ) as temp_dir:
            temp_config = Path(temp_dir) / "config.toml"
            save_config(temp_config, config)
            bootstrap = GatewayBootstrap(temp_config)
            init_env = dict(os.environ)
            init_env["BLOODCLAW_DATA_ROOT"] = str(data_root)
            try:
                result = bootstrap.initialize(env=init_env)
            finally:
                bootstrap.stop()
            if result.readiness == Readiness.FAILED:
                print(f"init_failed:{result.error}", file=sys.stderr)
                return 1
            try:
                os.link(temp_config, config_path)
            except FileExistsError:
                print("config_exists", file=sys.stderr)
                return 1
    except ConfigError as exc:
        print(f"write_failed:{exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"write_failed:{exc}", file=sys.stderr)
        return 1
    print(f"created:{config_path}")
    return 0


def _cmd_gateway_status(args: argparse.Namespace) -> int:
    """Read-only status. Starts bootstrap to check ownership and readiness."""
    config_path = _resolve_config_path(args)
    bootstrap = GatewayBootstrap(config_path)
    result = bootstrap.start()
    if result.readiness == Readiness.FAILED:
        print(f"status:failed:{result.error}", file=sys.stderr)
        return 1
    try:
        if result.storage is None:
            print("status:failed:no_storage", file=sys.stderr)
            return 1
        diag = bootstrap.diagnose()
        if diag["readiness"] == Readiness.FAILED:
            print(f"status:failed:{diag['error']}", file=sys.stderr)
            return 1
        print(json.dumps(diag, indent=2, default=str))
        return 0
    finally:
        bootstrap.stop()


def _cmd_gateway_pause(args: argparse.Namespace) -> int:
    config_path = _resolve_config_path(args)
    bootstrap = GatewayBootstrap(config_path)
    result = bootstrap.start()
    if result.readiness == Readiness.FAILED:
        print(f"pause_failed:{result.error}", file=sys.stderr)
        return 1
    try:
        for warning in bootstrap.pause():
            print(warning, file=sys.stderr)
        print("paused")
        return 0
    finally:
        bootstrap.stop()


def _cmd_gateway_resume(args: argparse.Namespace) -> int:
    config_path = _resolve_config_path(args)
    bootstrap = GatewayBootstrap(config_path)
    result = bootstrap.start()
    if result.readiness == Readiness.FAILED:
        print(f"resume_failed:{result.error}", file=sys.stderr)
        return 1
    try:
        bootstrap.resume()
        print("resumed")
        return 0
    finally:
        bootstrap.stop()


def _cmd_gateway_claim_legacy(args: argparse.Namespace) -> int:
    """Claim NULL-owner sessions only through the verified local owner."""
    config_path = _resolve_config_path(args)
    bootstrap = GatewayBootstrap(config_path)
    result = bootstrap.start()
    if result.readiness == Readiness.FAILED:
        print(f"claim_failed:{result.error}", file=sys.stderr)
        return 1
    try:
        try:
            claimed = bootstrap.claim_legacy_sessions()
        except (BootstrapError, StorageError) as exc:
            print(f"claim_failed:{exc}", file=sys.stderr)
            return 1
        except sqlite3.Error as exc:
            print(f"claim_failed:{type(exc).__name__}", file=sys.stderr)
            return 1
        print(claimed)
    finally:
        bootstrap.stop()
    return 0


def _cmd_gateway_diagnose(args: argparse.Namespace) -> int:
    """Read-only diagnostics. No model call, no mutation."""
    config_path = _resolve_config_path(args)
    bootstrap = GatewayBootstrap(config_path)
    result = bootstrap.start()
    if result.readiness == Readiness.FAILED:
        print(json.dumps({"readiness": "failed", "error": result.error}))
        return 1
    try:
        diag = bootstrap.diagnose()
        print(json.dumps(diag, indent=2, default=str))
        return 1 if diag["readiness"] == Readiness.FAILED else 0
    finally:
        bootstrap.stop()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bloodclaw")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # eval
    eval_parser = subparsers.add_parser("eval", help="Evaluation harness")
    eval_sub = eval_parser.add_subparsers(dest="eval_command", required=True)
    run_parser = eval_sub.add_parser("run", help="Replay trace fixtures")
    run_parser.add_argument(
        "--suite",
        default=None,
        help="Fixture directory (default: packaged bloodclaw/eval/default_suite)",
    )
    run_parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format (default: text)",
    )
    run_parser.set_defaults(func=_cmd_eval_run)

    # gateway
    gw_parser = subparsers.add_parser("gateway", help="Gateway control")
    gw_parser.add_argument(
        "--config",
        default=None,
        help=f"Config file path (default: {DEFAULT_CONFIG})",
    )
    gw_sub = gw_parser.add_subparsers(dest="gateway_command", required=True)

    init_parser = gw_sub.add_parser("init", help="Create initial configuration")
    init_parser.add_argument("--data-root", default=None, help="Data root directory")
    init_parser.set_defaults(func=_cmd_gateway_init)

    status_parser = gw_sub.add_parser("status", help="Show gateway status")
    status_parser.set_defaults(func=_cmd_gateway_status)

    pause_parser = gw_sub.add_parser("pause", help="Pause all dispatches")
    pause_parser.set_defaults(func=_cmd_gateway_pause)

    resume_parser = gw_sub.add_parser("resume", help="Resume dispatches")
    resume_parser.set_defaults(func=_cmd_gateway_resume)

    claim_parser = gw_sub.add_parser(
        "claim-legacy", help="Claim NULL-owner legacy sessions"
    )
    claim_parser.set_defaults(func=_cmd_gateway_claim_legacy)

    diag_parser = gw_sub.add_parser("diagnose", help="Read-only diagnostics")
    diag_parser.set_defaults(func=_cmd_gateway_diagnose)

    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (BootstrapError, StorageError) as exc:
        print(f"gateway_failed:{exc}", file=sys.stderr)
        return 1
    except sqlite3.Error as exc:
        print(f"gateway_failed:{type(exc).__name__}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
