"""The `commit-msg` hook (spec 0020): `scope: summary`, and every staged file in that one scope.

A scope's own tests may ride along. A mechanical move across scopes says so in a trailer,
`Scopes: all - <reason>`; the reason is required.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

from tools import scopes

SUBJECT = re.compile(r"^([a-z]+): \S")
LEFT_ALONE = ("Merge ", 'Revert "', "fixup! ", "squash! ", "amend! ")
EXEMPT = re.compile(r"^Scopes:\s*all\b(?:\s+-\s+(\S.*))?\s*$", re.M)


def problems(message: str, files: list[str], data: dict) -> list[str]:
    subject = next((line for line in message.splitlines() if line.strip()), "")
    if subject.startswith(LEFT_ALONE):
        return []
    prefixes = scopes.by_prefix(data)
    match = SUBJECT.match(subject)
    if not match or match.group(1) not in prefixes:
        return [f"start the message with `scope: summary`, scope one of: {', '.join(sorted(prefixes))}"]
    exempt = EXEMPT.search(message)
    if exempt:
        return [] if exempt.group(1) else ["`Scopes: all` needs a reason: `Scopes: all - <why>`"]
    own = prefixes[match.group(1)]
    stray = []
    for rel in files:
        owner = scopes.scope_of(rel, data)
        if owner is not None and owner is not own and not scopes.in_test_dir(rel, own):
            stray.append(f"{rel} belongs to the {owner['id']} scope")
    if stray:
        return [
            f"a `{own['commit_prefix']}:` commit holds only the {own['id']} scope (and its tests): "
            + "; ".join(stray)
            + ". Split it into one commit per scope."
        ]
    return []


def staged_files() -> list[str]:
    done = subprocess.run(
        ["git", "diff", "--cached", "--name-only"], capture_output=True, text=True, check=False
    )
    return done.stdout.split()


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: python -m tools.check_commit_msg COMMIT_MSG_FILE", file=sys.stderr)
        return 2
    lines = Path(argv[0]).read_text().splitlines()
    message = "\n".join(line for line in lines if not line.startswith("#"))
    found = problems(message, staged_files(), scopes.load())
    for problem in found:
        print(f"commit message: {problem}", file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
