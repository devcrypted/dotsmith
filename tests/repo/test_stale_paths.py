"""Spec 0020: nothing may still name a path the layout retired. Old specs are history and are skipped."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

# A retired name, written as a path. `/home/…`, `~/…` and `$HOME/…` are other things: the lookbehind.
RETIRED = {
    "dotkit": r"\bdotkit\b",
    "runtime-paths.txt": r"runtime-paths\.txt",
    "scopes.yaml": r"scopes\.yaml",
    "the old home/ folder": (
        r"(?<![\w./~$-])home/(?:atuin|bash|cloud|fish|gh|ghostty|git|herdr|kind|lazygit|nvim|shell"
        r"|starship|sway|tmux|zsh|<)"
    ),
    "a root-level data folder": r"(?<![\w./~$<{-])(?:seed|presets|etc|data|desktop)/[\w<{.-]",
    "the root skills/ folder": r"(?<![\w./~$<{-])skills/dotsmith",
    "scripts/": r"(?<![\w./~$<{-])scripts/(?:mint|nvidia)",
    "windows data in windows/": (
        r"(?<![\w./\\-])windows[/\\](?:packages|personas|presets|harden)\.json"
        r"|(?<![\w./\\-])windows[/\\]home"
    ),
    "a root doc": r"(?<![\w./-])(?:USAGE|MANAGING|FEATURES|CLOUD|TESTING)\.md",
    "the old specs/ folder": r"(?<![\w./(-])specs/(?:\d|N{4}|README)",
    "the old test file layout": r"tests/test_\w+\.py|tests/(?:rules_cases|data/)",
    "a root config file": r"(?<![\w./\"-])cloud\.yaml",
}
SKIP_DIRS = ("docs/specs/", "config/desktop/cinnamon/spices/", "config/modules/", "config/seed/")
SKIP_FILES = {"tests/repo/test_stale_paths.py", "uv.lock", "specs/0020-repo-layout.md"}


def _text_files(repo: Path, files: list[str]):
    for rel in files:
        if rel in SKIP_FILES or rel.startswith(SKIP_DIRS):
            continue
        try:
            yield rel, (repo / rel).read_text()
        except (UnicodeDecodeError, OSError):
            continue


@pytest.mark.parametrize("what", sorted(RETIRED))
def test_nothing_names_a_retired_path(repo, files, what):
    pattern = re.compile(RETIRED[what])
    hits = []
    for rel, text in _text_files(repo, files):
        for number, line in enumerate(text.splitlines(), 1):
            if pattern.search(line):
                hits.append(f"{rel}:{number}: {line.strip()[:100]}")
    assert not hits, f"{what}:\n" + "\n".join(hits[:25])
