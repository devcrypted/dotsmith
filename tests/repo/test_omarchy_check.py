"""The weekly look at Omarchy's newest source (spec 0035)."""

from __future__ import annotations

import re

from dotsmith.core.config import load
from dotsmith.host import layout
from tools import omarchy_check

OMARCHY = load(layout.config_file(layout.REPO), repo=layout.REPO, family="omarchy").omarchy


def _source(tmp_path, *, without=""):
    for name in OMARCHY.relies_on:
        if name != without:
            path = tmp_path / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
    return tmp_path


def test_a_complete_source_passes_and_a_missing_file_is_named(tmp_path, capsys):
    assert omarchy_check.main([str(_source(tmp_path / "ok"))]) == 0
    assert omarchy_check.main([str(_source(tmp_path / "gone", without="config/hypr/hyprland.lua"))]) == 1
    assert "config/hypr/hyprland.lua" in capsys.readouterr().out


def test_it_says_how_to_use_it_when_there_is_no_source(tmp_path):
    assert omarchy_check.main([]) == 2
    assert omarchy_check.main([str(tmp_path / "nowhere")]) == 2


def test_every_omarchy_command_dotsmith_runs_is_watched():
    """`omarchy pkg add` is bin/omarchy-pkg-add."""
    code = "\n".join(p.read_text() for p in layout.code_dir(layout.REPO).rglob("*.py"))
    used = [
        re.findall(r'"([a-z-]+)"', words)
        for words in re.findall(r'\["omarchy", ((?:"[a-z-]+"(?:, )?)+)', code)
    ]
    used += [list(argv[1:]) for argv in OMARCHY.remove.run.values()]
    assert len(used) >= 6
    for words in used:
        words = [w for w in words if not w.startswith("-")]
        names = ["bin/omarchy-" + "-".join(words[:n]) for n in range(1, len(words) + 1)]
        watched = [
            n
            for n in names
            if n in OMARCHY.relies_on or any(r.startswith(n + "-") for r in OMARCHY.relies_on)
        ]
        assert watched, f"add the command {words} to omarchy.relies_on"


def test_every_file_that_gets_a_block_is_watched():
    for overlay in OMARCHY.overlays.values():
        if overlay.into.startswith(".config/"):
            assert overlay.into.removeprefix(".") in OMARCHY.relies_on
