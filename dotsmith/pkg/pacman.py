"""pacman on Omarchy (spec 0034). Omarchy looks after the repositories, the package lists, snapshots
and updates, so everything that changes the system goes through its own commands."""

from __future__ import annotations

import os
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from dotsmith.core.config import Config
from dotsmith.host.system import NO_SUDO, Facts, output, run


class Pacman:
    state_key = "pacman_repos"  # never used: Omarchy's repositories stay as shipped

    def __init__(self, facts: Facts) -> None:
        self.facts = facts

    @staticmethod
    def installed(packages: Iterable[str]) -> set[str]:
        wanted = set(packages)
        return wanted & set(output(["pacman", "-Qq"]).split()) if wanted else set()

    def missing(self, packages: Iterable[str]) -> list[str]:
        """What nothing installed is or provides, in the order given."""
        wanted = list(dict.fromkeys(packages))
        if not wanted:
            return []
        # Exits 127 when something is missing.
        absent = set(output(["pacman", "-T", *wanted], any_exit=True).split())
        return [p for p in wanted if p in absent]

    @staticmethod
    def available(package: str) -> bool:
        return bool(output(["pacman", "-Si", "--", package]).strip())

    @staticmethod
    def repo_managed(package: str) -> bool:
        return True  # there are no downloads here: pacman and yay update everything

    @staticmethod
    def update() -> None:
        """Nothing: new lists without an upgrade (`pacman -Sy`) break an Arch system."""

    @staticmethod
    def install(packages: Iterable[str], reinstall: bool = False) -> None:
        if reinstall:  # Omarchy's command skips what is installed
            run(["pacman", "-S", "--noconfirm", "--", *packages], root=True)
        else:
            run(["omarchy", "pkg", "add", *packages], calls_sudo=True)

    @staticmethod
    def remove(packages: Iterable[str]) -> None:
        run(["omarchy", "pkg", "drop", *packages], calls_sudo=True)

    @staticmethod
    def upgrade() -> None:
        # It moves to a terminal of its own, where sudo asks again: under the status line
        # that prompt is never seen, and it times out. So the terminal stays its own.
        run(["omarchy", "update", "-y"], interactive=True, calls_sudo=bool(os.environ.get(NO_SUDO)))

    # -- why a package is installed: an update removes what only came along as a dependency ----

    @staticmethod
    def leftovers(packages: Iterable[str]) -> list[str]:
        """The installed ones pacman thinks nobody asked for."""
        dependencies = set(output(["pacman", "-Qqd"]).split())
        return [p for p in dict.fromkeys(packages) if p in dependencies]

    @staticmethod
    def mark_wanted(packages: Iterable[str]) -> None:
        run(["pacman", "-D", "--asexplicit", "--", *packages], root=True)

    # -- repositories: Omarchy's are used as shipped --------------------------------------------

    @staticmethod
    def declared(config: Config) -> dict[str, Any]:
        return {}

    @staticmethod
    def current(name: str, repo: Any) -> bool:
        return True

    @staticmethod
    def add(name: str, repo: Any) -> None:
        raise NotImplementedError("Omarchy's package repositories are used as shipped")

    def ensure(self, name: str, repo: Any) -> None:
        self.add(name, repo)

    @staticmethod
    def remove_repo(name: str) -> None:
        raise NotImplementedError("Omarchy's package repositories are used as shipped")

    @staticmethod
    def duplicates() -> dict[str, Path]:
        return {}
