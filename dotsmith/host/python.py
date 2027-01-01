"""Notice when a system upgrade replaces the Python this program runs on.

A running Python loads parts of its library late. After an upgrade those come from the new version and
may not work with the running one, so the program has to start again.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def stamp() -> tuple[int, int] | None:
    """What identifies the installed standard library; None when it is gone."""
    try:
        found = Path(os.__file__).stat()
    except OSError:
        return None
    return found.st_ino, found.st_mtime_ns


def usable() -> bool:
    """Whether this interpreter's path still starts and has what dotsmith needs (not after 3.14 -> 3.15)."""
    try:
        return (
            subprocess.run([sys.executable, "-c", "import yaml, click"], capture_output=True).returncode == 0
        )
    except OSError:
        return False


def start_again(args: list[str], env: dict[str, str]) -> None:
    """Replace this process with the same program on the new Python."""
    safe = ["-P"] if sys.flags.safe_path else []
    sys.stdout.flush()
    sys.stderr.flush()
    os.execve(sys.executable, [sys.executable, *safe, "-m", "dotsmith", *args], {**os.environ, **env})
