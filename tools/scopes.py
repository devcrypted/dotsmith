"""Read `.github/scopes.toml`, the one map of what lives where (spec 0020).

python tools/scopes.py codeowners > .github/CODEOWNERS
"""

from __future__ import annotations

import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAP = Path(".github") / "scopes.toml"


def load(root: Path | None = None) -> dict:
    return tomllib.loads(((root or ROOT) / MAP).read_text())


def scope_of(rel: str, data: dict) -> dict | None:
    """The scope that owns a repo-relative path: the longest listed path that contains it."""
    best, best_len = None, -1
    for scope in data["scope"]:
        for path in scope["paths"]:
            hit = rel.startswith(path) if path.endswith("/") else rel == path
            if hit and len(path) > best_len:
                best, best_len = scope, len(path)
    return best


def by_prefix(data: dict) -> dict[str, dict]:
    return {scope["commit_prefix"]: scope for scope in data["scope"]}


def in_test_dir(rel: str, scope: dict) -> bool:
    return rel.startswith(scope["test_dir"])


def codeowners(data: dict) -> str:
    lines = [
        "# Generated from .github/scopes.toml: python tools/scopes.py codeowners > .github/CODEOWNERS",
        "# Do not edit; tests/repo/ fails when this file and the map disagree.",
        "",
    ]
    for scope in data["scope"]:
        lines.append(f"# {scope['id']}: {scope['title']}")
        lines += [f"/{path} {scope['owner']}" for path in scope["paths"]]
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    if argv != ["codeowners"]:
        print("usage: python tools/scopes.py codeowners", file=sys.stderr)
        return 2
    sys.stdout.write(codeowners(load()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
