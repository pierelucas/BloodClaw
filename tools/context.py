"""Shortcut for the package context command."""

import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.dev import main

if __name__ == "__main__":
    if sys.argv[1:2] != ["package"]:
        sys.exit("Usage: python3 tools/context.py package AP-2.6B")
    sys.exit(main(["context", *sys.argv[2:]]))
