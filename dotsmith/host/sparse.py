"""Which folders of the repo a machine needs (specs 0018, 0020). Standard library only: the PyPI
launcher and `install.sh` use it before anything is installed.

`RUNTIME` is the one place that says what a user's checkout holds: the code, the data and the
user's own layer. The folders are checked out with `git sparse-checkout`: nothing is ever deleted,
the rest (web/, tests/, docs/, windows/, …) is simply not materialized.
`python -m dotsmith.host.sparse REPO` applies it; `install.sh` runs exactly that.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from . import layout

RUNTIME = (layout.CODE, layout.CONFIG, layout.USER)


class SparseError(Exception):
    pass


def checkout(repo: Path, folders: list[str] | tuple[str, ...]) -> None:
    done = subprocess.run(
        ["git", "sparse-checkout", "set", *folders], cwd=repo, capture_output=True, text=True, check=False
    )
    if done.returncode != 0:
        raise SparseError(f"git sparse-checkout failed: {(done.stderr or done.stdout).strip()}")


def apply(repo: Path) -> None:
    """Check out exactly the runtime folders."""
    checkout(repo, RUNTIME)


def is_pinned(repo: Path) -> bool:
    """On a tag or commit (`--ref v1.2.3`) instead of a branch: it is meant to stay there."""
    return (
        subprocess.run(["git", "symbolic-ref", "-q", "HEAD"], cwd=repo, capture_output=True).returncode != 0
    )


def is_sparse(repo: Path) -> bool:
    done = subprocess.run(
        ["git", "config", "--get", "core.sparseCheckout"],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    return done.stdout.strip() == "true"


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: python -m dotsmith.host.sparse REPO", file=sys.stderr)
        return 2
    try:
        apply(Path(argv[0]))
    except SparseError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
