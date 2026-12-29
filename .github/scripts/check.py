"""Check local documentation targets and branch names."""

import re
import sys
from pathlib import Path

guide = Path("CONTRIBUTING.md").read_text(encoding="utf-8")
prefixes = re.findall(r"^\| `([a-z]+)/` \|", guide, re.M)
if not prefixes or len(set(prefixes)) != len(prefixes):
    sys.exit("invalid_prefix_table")
pattern = re.compile(r"(?:" + "|".join(prefixes) + r")/[a-z0-9]+(?:-[a-z0-9]+)*")
if len(sys.argv) > 1 and not pattern.fullmatch(sys.argv[1]):
    sys.exit("invalid_branch: see CONTRIBUTING.md")

for name in (
    "README",
    "AGENTS",
    "ARCHITECTURE",
    "DESIGN",
    "COMMANDS",
    "CONTRIBUTING",
    "PROJECT_STATE",
    "DECISIONS",
    "PRODUCT_REQUIREMENTS",
    "DEVELOPMENT",
):
    doc = Path(name + ".md").read_text(encoding="utf-8")
    if not doc.strip():
        sys.exit(f"empty_document: {name}")
    for link in re.findall(r'(?:\]\(|(?:src|href)=")([^")\s]+)', doc):
        path = link.split("#")[0]
        if path and not path.startswith(("https://", "http://")):
            if not Path(path).is_file():
                sys.exit(f"missing_target: {name}: {path}")
