"""Start the command line, adding a library this version needs and the installed environment lacks.

`dotsmith update` brings new code, but the Python environment around it stays the one it was installed
with (spec 0037). Standard library only: this runs before anything else can be imported.
"""

from __future__ import annotations

import importlib
import importlib.util
import os
import shlex
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

from dotsmith.core import completion
from dotsmith.host import layout


def start(argv: list[str] | None = None) -> int:
    if "_ARGCOMPLETE" in os.environ:  # a completion file from before Click; it must never start a command
        return 0
    if lacking():
        if completion.ASKING in os.environ:
            return 0
        if not _add():
            return 2
    from . import main as cli

    return cli.main(argv)


def lacking() -> bool:
    return importlib.util.find_spec("click") is None


def _add() -> bool:
    """Put what pyproject.toml asks for into the environment `uv tool install` made."""
    if not (Path(sys.prefix) / "uv-receipt.toml").is_file():  # the system's Python: install.sh's business
        _say(f"{sys.executable} has no Click: run ./install.sh in {layout.REPO} once, which installs it")
        return False
    argv = [*_uv(), "pip", "install", "--quiet", "--python", sys.executable, *_needs()]
    print("Adding a library this version of dotsmith needs…", file=sys.stderr)
    try:
        subprocess.run(argv, stdout=sys.stderr, check=True)
    except (OSError, subprocess.CalledProcessError):
        _say(f"could not add it. Nothing was changed. Check the network, then run: {shlex.join(argv)}")
        return False
    importlib.invalidate_caches()
    return not lacking()


def _needs() -> list[str]:
    return tomllib.loads(layout.pyproject(layout.REPO).read_text())["project"]["dependencies"]


def _uv() -> list[str]:
    local = Path.home() / ".local/bin/uv"
    if found := shutil.which("uv"):
        return [found]
    if not local.is_file() and shutil.which("mise"):
        return ["mise", "exec", "--", "uv"]
    return [str(local)]


def _say(problem: str) -> None:
    print(f"error: {problem}", file=sys.stderr)
