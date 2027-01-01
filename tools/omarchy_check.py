"""Does the newest Omarchy still have every command and file dotsmith uses? (spec 0035)

python -m tools.omarchy_check FOLDER   # a checkout of Omarchy's source

The list is `omarchy.relies_on` in config/omarchy/config.yaml. .github/workflows/omarchy.yml runs this weekly.
"""

from __future__ import annotations

import sys
from pathlib import Path

from dotsmith.core.config import load
from dotsmith.host import layout


def main(argv: list[str]) -> int:
    source = Path(argv[0]) if len(argv) == 1 else None
    if source is None or not source.is_dir():
        print(__doc__, file=sys.stderr)
        return 2
    names = load(layout.config_file(layout.REPO), repo=layout.REPO, family="omarchy").omarchy.relies_on
    gone = [name for name in names if not (source / name).exists()]
    for name in gone:
        print(f"gone from Omarchy: {name}")
    if not gone:
        print(f"Omarchy still has all {len(names)} commands and files dotsmith uses")
    return 1 if gone else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
