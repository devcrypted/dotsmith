"""CI's copy of the order of work (spec 0020): code never lands without its docs and its tests.

    python -m tools.docs_first [BASE]     # files and messages between BASE (default origin/main) and HEAD

A hook only sees an agent's own edit tools; this sees the diff. Per scope with gate `spec` or `tdd`,
some file in the scope's `docs` must change; for `tdd`, some file under its `test_dir` too.
A trailer in any commit of the range waives one check, and needs a reason:
`Docs-Impact: none - <why>` or `Tests-Impact: none - <why>`.
"""

from __future__ import annotations

import re
import subprocess
import sys

from tools import scopes


def _waived(messages: list[str], name: str) -> bool:
    return any(re.search(rf"^{name}:\s*none\s+-\s+\S", m, re.M) for m in messages)


def problems(files: list[str], messages: list[str], data: dict) -> list[str]:
    touched: dict[str, dict] = {}
    for rel in files:
        scope = scopes.scope_of(rel, data)
        is_a_test = any(scopes.in_test_dir(rel, s) for s in data["scope"])  # a scope's tests ride along
        if scope and scope["gate"] != "free" and not is_a_test:
            touched[scope["id"]] = scope
    found = []
    for scope in touched.values():
        if not any(doc in files for doc in scope["docs"]) and not _waived(messages, "Docs-Impact"):
            found.append(
                f"{scope['id']}: changed without docs: update one of {', '.join(scope['docs'])} "
                "(or add `Docs-Impact: none - <why>` to a commit message)"
            )
        tested = any(scopes.in_test_dir(rel, scope) for rel in files)
        if scope["gate"] == "tdd" and not tested and not _waived(messages, "Tests-Impact"):
            found.append(
                f"{scope['id']}: changed without a test: change one under {scope['test_dir']} "
                "(or add `Tests-Impact: none - <why>` to a commit message)"
            )
    return found


def _git(*args: str) -> str:
    done = subprocess.run(["git", *args], capture_output=True, text=True, check=True)
    return done.stdout


def main(argv: list[str]) -> int:
    base = argv[0] if argv else "origin/main"
    files = _git("diff", "--name-only", f"{base}...HEAD").split()
    messages = [m for m in _git("log", "--format=%B%x00", f"{base}..HEAD").split("\0") if m.strip()]
    found = problems(files, messages, scopes.load())
    for problem in found:
        print(f"docs-first: {problem}", file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
