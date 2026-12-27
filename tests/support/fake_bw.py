#!/usr/bin/python3
"""Process stub with an isolated test profile."""

import json
import os
import sys
import time
from pathlib import Path

args = sys.argv[1:]
if (
    args[-1:] != ["--nointeraction"]
    or "BW_SESSION" not in os.environ
    or "UNRELATED" in os.environ
    or os.environ["BW_SESSION"] in args
):
    sys.exit(2)
mode = Path("mode").read_text()
if args[0] == "sync":
    if mode == "fail":
        sys.exit("private diagnostic")
    if mode == "slow":
        Path("started").touch()
        time.sleep(10)
    Path("synced").touch()
elif args[:2] == ["get", "item"] and Path("synced").exists():
    print(
        json.dumps(
            {
                "id": args[2] if mode == "ok" else "wrong",
                "type": 1,
                "login": {"password": "synthetic"},
            }
        )
    )
else:
    sys.exit(3)
