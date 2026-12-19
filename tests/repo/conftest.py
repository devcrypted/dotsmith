"""Fixtures for the governance tests (spec 0020): they read the repo itself, not a fixture tree."""

from __future__ import annotations

import subprocess
import tomllib
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="session")
def repo() -> Path:
    return REPO


@pytest.fixture(scope="session")
def scopes_data() -> dict:
    return tomllib.loads((REPO / ".github" / "scopes.toml").read_text())


@pytest.fixture(scope="session")
def files() -> list[str]:
    """Every file git knows or would add: tracked, plus untracked but not ignored."""
    out = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=REPO,
        capture_output=True,
        check=True,
    ).stdout
    return sorted(p for p in out.decode().split("\0") if p and (REPO / p).is_file())
