"""Which folders of the repo a user needs (spec 0018). Standard library only: the PyPI launcher
uses it before anything else is installed.

`runtime-paths.txt` at the repo root is the one place that says what a user's checkout holds.
The folders are checked out with `git sparse-checkout`: nothing is ever deleted, the rest
(web/, tests/, specs/, ...) is simply not materialized.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

FILE = "runtime-paths.txt"
ALWAYS = ("dotkit", "user")  # the code, and the user's own layer (git refuses files outside the checkout)
SAFE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9._-]*(/[A-Za-z0-9_][A-Za-z0-9._-]*)*$")


class SparseError(Exception):
    pass


def read(repo: Path) -> list[str]:
    """The folders to check out: the file's lines (comments and blanks dropped), then ALWAYS."""
    path = repo / FILE
    try:
        lines = path.read_text().splitlines()
    except OSError:
        raise SparseError(f"{path} is missing: it lists the folders a checkout needs") from None
    names: list[str] = []
    for raw in lines:
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if not SAFE.match(line) or ".git" in line.split("/"):
            raise SparseError(f"{FILE}: {line!r} is not a plain folder name")
        if line not in names:
            names.append(line)
    return names + [name for name in ALWAYS if name not in names]


def checkout(repo: Path, folders: list[str]) -> None:
    done = subprocess.run(
        ["git", "sparse-checkout", "set", *folders], cwd=repo, capture_output=True, text=True, check=False
    )
    if done.returncode != 0:
        raise SparseError(f"git sparse-checkout failed: {(done.stderr or done.stdout).strip()}")


def apply(repo: Path) -> None:
    """Check out exactly the folders in the repo's own list."""
    checkout(repo, read(repo))


def is_sparse(repo: Path) -> bool:
    done = subprocess.run(
        ["git", "config", "--get", "core.sparseCheckout"],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    return done.stdout.strip() == "true"
