"""One version for the package, the website and the docs (spec 0022). `pyproject.toml` holds it.

python -m tools.release check [BASE]   # did a change users get raise the version? (CI)
python -m tools.release version        # the version
python -m tools.release notes          # its CHANGELOG.md entry, for the GitHub release
"""

from __future__ import annotations

import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHIPPED = ("dotsmith/", "config/", "windows/", "web/", "install.sh", "README.md", "docs/", "pyproject.toml")
# In docs/, but for people working on dotsmith itself.
INTERNAL = ("docs/specs/", "docs/architecture.md", "docs/contributing.md", "docs/README.md")


def version(pyproject: str) -> str:
    return tomllib.loads(pyproject)["project"]["version"]


def _key(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split("."))


def notes(changelog: str, wanted: str) -> str:
    """The text under `## <wanted>`, or "" when there is no such entry."""
    lines = changelog.splitlines()
    for i, line in enumerate(lines):
        if line.split()[:2] == ["##", wanted]:
            rest = lines[i + 1 :]
            end = next((n for n, text in enumerate(rest) if text.startswith("## ")), len(rest))
            return "\n".join(rest[:end]).strip()
    return ""


def problems(files: list[str], before: str, now: str, changelog: str) -> list[str]:
    shipped = [f for f in files if f.startswith(SHIPPED) and not f.startswith(INTERNAL)]
    if not shipped:
        return []
    if _key(now) < _key(before):
        return [f"version {now} is older than {before}"]
    if now == before:
        more = f" and {len(shipped) - 1} more" if len(shipped) > 1 else ""
        return [
            f"{shipped[0]}{more} changed, but the version is still {now}: raise `version` in "
            "pyproject.toml and add its entry to CHANGELOG.md, so the change is released"
        ]
    if not notes(changelog, now):
        return [f"CHANGELOG.md has no entry for {now}: add `## {now}` and what changed"]
    return []


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True, cwd=ROOT).stdout


def main(argv: list[str]) -> int:
    command = argv[0] if argv else ""
    now = version((ROOT / "pyproject.toml").read_text())
    changelog = (ROOT / "CHANGELOG.md").read_text()
    if command == "version":
        print(now)
        return 0
    if command == "notes":
        text = notes(changelog, now)
        print(text)
        return 0 if text else 1
    if command != "check":
        print(__doc__, file=sys.stderr)
        return 2
    base = argv[1] if len(argv) > 1 else "origin/main"
    files = _git("diff", "--name-only", f"{base}...HEAD").splitlines()
    found = problems(files, version(_git("show", f"{base}:pyproject.toml")), now, changelog)
    for problem in found:
        print(f"release: {problem}", file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
