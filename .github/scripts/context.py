"""Compatibility entry point for generated repository indexes."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.plan import main  # noqa: E402

if __name__ == "__main__":
    main()
