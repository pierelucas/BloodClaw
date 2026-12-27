"""CLI für lokale Plugin-Entwürfe."""

import argparse
from pathlib import Path

from .bundle import check, create


def main() -> None:
    parser = argparse.ArgumentParser(prog="python3 -m bloodclaw_plugin_sdk")
    parser.add_argument("action", choices=("create", "check"))
    parser.add_argument("target")
    args = parser.parse_args()
    try:
        if args.action == "create":
            print(create(args.target))
        else:
            print(check(Path(args.target)))
    except (OSError, ValueError, SyntaxError, RecursionError, OverflowError):
        parser.exit(1, "plugin_check_failed\n")


if __name__ == "__main__":
    main()
