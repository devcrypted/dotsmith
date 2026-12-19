"""The order of work as code (spec 0020): which spec is active, which docs it lists, what changed.

Shared by the edit hook (`.claude/hooks/guard.py`), the session hook and CI (`docs_first`).
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

ACTIVE = Path(".claude") / "active-spec"
BASES = ("origin/main", "main", "master")


def git(root: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False)
    return done.stdout if done.returncode == 0 else ""


def branch(root: Path) -> str:
    return git(root, "rev-parse", "--abbrev-ref", "HEAD").strip() or "(no branch)"


def active_spec(root: Path) -> str | None:
    """The repo-relative path in `.claude/active-spec`, if the marker exists."""
    try:
        text = (root / ACTIVE).read_text().strip()
    except OSError:
        return None
    return text or None


def status(spec: Path) -> str:
    match = re.search(r"^Status:\s*(\w+)", spec.read_text(), re.M)
    return match.group(1) if match else ""


def listed_docs(spec: Path) -> list[str]:
    """The backticked repo paths in the spec's `## Docs to update` section."""
    parts = re.split(r"^## Docs to update\s*$", spec.read_text(), maxsplit=1, flags=re.M)
    if len(parts) < 2:
        return []
    section = re.split(r"^## ", parts[1], maxsplit=1, flags=re.M)[0]
    return [t for t in re.findall(r"`([^`\s]+)`", section) if "/" in t or "." in t]


def changed(root: Path) -> set[str]:
    """Files changed in the work tree (staged, unstaged, untracked) or on this branch since its base."""
    out = {
        line[3:].split(" -> ")[-1].strip('"')
        for line in git(root, "status", "--porcelain", "-uall").splitlines()
        if line.strip()
    }
    for base in BASES:
        if git(root, "rev-parse", "--verify", "--quiet", base).strip():
            out |= set(git(root, "diff", "--name-only", f"{base}...HEAD").split())
            break
    return out


def pending_docs(root: Path, spec: Path) -> list[str]:
    done = changed(root)
    return [doc for doc in listed_docs(spec) if doc not in done]
